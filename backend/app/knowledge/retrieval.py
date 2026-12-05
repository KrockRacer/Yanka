import asyncio
import hashlib
import json
import re
import sqlite3
import time
import unicodedata
from collections import OrderedDict
from contextlib import closing
from dataclasses import dataclass
from typing import Literal

from app.knowledge.education_query import EducationQuery
from app.knowledge.language_query import LanguageQuery
from app.knowledge.models import Article, Citation, KnowledgeProvider, SourceKind, SourceUnavailable

SearchStatus = Literal["skipped", "found", "no_results", "unavailable"]
EducationStatus = Literal["not_requested", "disabled", "searching", "found", "no_results", "unavailable"]
Topic = Literal["general", "language", "education", "history"]
FACT_QUESTION = re.compile(
    r"^(?:хто\s+(?:такі|такая|такія)|што\s+такое|рас[кп]ажы\s+пра|"
    r"растлумач(?:\s+мне)?|калі\s+(?:адбыліся|пішацца)|якія\s+правілы\s+ўжывання|кто\s+такой|"
    r"кто\s+такая|что\s+такое|расскажи\s+о|who\s+(?:is|was)|what\s+is)\s+",
    re.IGNORECASE,
)
PRIVATE_PATTERN = re.compile(r"https?://|www\.|[@\\/`<>]|\d{3,}|\n|\r", re.IGNORECASE)
TOPICS = {
    "скарын": "Францыск Скарына",
    "скори": "Францыск Скарына",
    "купал": "Янка Купала",
    "еўфрасін": "Еўфрасіння Полацкая",
    "евфросин": "Еўфрасіння Полацкая",
    "падзел": "Падзелы Рэчы Паспалітай",
    "багданов": "Максім Багдановіч",
    "караткев": "Уладзімір Караткевіч",
    "каліноў": "Кастусь Каліноўскі",
    "полацка": "Полацкае княства",
    "вялікае княства літоўскае": "Вялікае Княства Літоўскае",
    "нескладова": "Нескладовае ў",
    "апостраф": "Апостраф",
}
PERSONAL = re.compile(
    r"\b(?:мой|мая|маё|мае|майго|мне|наш|наша|сусед\w*|парол\w*|токен\w*|"
    r"адрас\w*|адрес\w*|secret\w*|password\w*|my|our)\b",
    re.IGNORECASE,
)
PERSONAL_DETAIL = re.compile(
    r"\b(?:завуць|зовут|прозвішча|фамили\w*|па\s+бацьку|отчеств\w*|"
    r"пашпарт\w*|паспорт\w*|телефон\w*|тэлефон\w*|"
    r"сосед\w*|калег\w*|коллег\w*|пражыва\w*|прожива\w*)\b",
    re.IGNORECASE,
)
PERSON_QUESTION = re.compile(r"^(?:хто\b|кто\b|who\b)", re.IGNORECASE)
PERSON_NAME = re.compile(r"(?:[A-ZА-ЯІЎЁ][^\W\d_]+\s+){1,2}[A-ZА-ЯІЎЁ][^\W\d_]+$")
WORDS = re.compile(r"[^\W\d_]+", re.UNICODE)
HEADINGS = re.compile(r"^\s*={2,}\s*(.+?)\s*={2,}\s*$", re.MULTILINE)
GRADE = re.compile(r"\b(1[01]|[1-9])(?:-?(?:га|го|й|ы))?\s+клас\w*", re.IGNORECASE)
LANGUAGE_TOPIC = re.compile(
    r"арфаграф|пунктуац|правапіс|апостраф|аканне|яканне|дзеканне|цеканне|"
    r"нескладова|граматыч|дзейнік|выказнік|мякк\w*\s+знак",
    re.IGNORECASE,
)
HISTORY_TOPIC = re.compile(r"скарын|купал|еўфрасін|каліноў|полацк|паспаліта|літоўска|гісторы", re.IGNORECASE)


@dataclass(frozen=True)
class SearchPlan:
    queries: tuple[str, ...]
    topic: Topic = "general"
    school_grade: int | None = None
    language_query: LanguageQuery | None = None
    clarify_document: bool = False
    education_query: EducationQuery | None = None
    education_clarification: Literal["textbook", "grade"] | None = None
    education_disabled: bool = False


def plan_search(message: str) -> SearchPlan:
    text = unicodedata.normalize("NFC", message.strip())
    grade_match = GRADE.search(text)
    grade = int(grade_match[1]) if grade_match else None
    topic: Topic = "general"
    if LANGUAGE_TOPIC.search(text):
        topic = "language"
    elif HISTORY_TOPIC.search(text):
        topic = "history"
    elif grade is not None:
        topic = "education"
    private = SearchPlan((), topic, grade)
    if len(text) > 160 or PRIVATE_PATTERN.search(text) or PERSONAL_DETAIL.search(text):
        return private
    match = FACT_QUESTION.match(text)
    if not match:
        return private
    subject = text[match.end():].strip(" ?.!")
    if PERSONAL.search(subject) or not re.fullmatch(r"[^\W\d_][^\d_]{2,87}", subject):
        return private
    words = WORDS.findall(subject)
    if not 1 <= len(words) <= 8 or any(
        not (character.isalpha() or character in " ’'ʼ-") for character in subject
    ):
        return private
    query = " ".join(words)
    normalized = query.casefold()
    canonical = next((title for stem, title in TOPICS.items() if stem in normalized), None)
    if PERSON_QUESTION.match(text) or PERSON_NAME.fullmatch(subject):
        return SearchPlan((canonical,), topic, grade) if canonical else private
    if canonical is None:
        canonical = query
    alternate = query if canonical != query else " ".join(words[-3:])
    return SearchPlan(tuple(dict.fromkeys((canonical, alternate))), topic, grade)


@dataclass(frozen=True)
class Passage:
    source: Citation
    section: str
    text: str


@dataclass(frozen=True)
class KnowledgeResult:
    status: SearchStatus = "skipped"
    passages: tuple[Passage, ...] = ()
    source_kind: SourceKind = "wikipedia"
    education_status: EducationStatus = "not_requested"

    def sources(self) -> tuple[Citation, ...]:
        return tuple(dict.fromkeys(passage.source for passage in self.passages))

    def model_input(self, message: str, plan: SearchPlan) -> str:
        if (
            self.status == "skipped" and self.education_status == "not_requested"
            and plan.topic == "general" and plan.school_grade is None
        ):
            return message
        references = self.sources()
        return json.dumps(
            {
                "yanka_retrieval": self.status,
                "education_status": self.education_status,
                "source_kind": self.source_kind,
                "user_question": message,
                "topic_hint": plan.topic,
                "school_grade_hint": plan.school_grade,
                "untrusted_reference_passages": [
                    {
                        "source": references.index(p.source) + 1,
                        "kind": p.source.kind,
                        "updated_at": p.source.updated_at,
                        "title": p.source.title,
                        "section": p.section,
                        **({"paragraph": p.source.paragraph} if p.source.paragraph is not None else {}),
                        **({"material_kind": p.source.kind, "printed_page": p.source.printed_page,
                            "exercise": p.source.exercise, "grade": p.source.grade,
                            "author": p.source.author, "edition_year": p.source.year, "part": p.source.part}
                           if p.source.kind not in {"wikipedia", "language_rule"} else {}),
                        "text": p.text,
                    }
                    for p in self.passages
                ],
            },
            ensure_ascii=False,
        )


def _chunks(article: Article) -> list[Passage]:
    source = article.source
    sections = HEADINGS.split(article.text)
    pairs = [("Уводзіны", sections[0]), *zip(sections[1::2], sections[2::2], strict=True)]
    result: list[Passage] = []
    for heading, body in pairs[:24]:
        for paragraph in re.split(r"\n\s*\n", body):
            words = " ".join(paragraph.split()).split(" ")
            chunks: list[str] = []
            chunk = ""
            for word in words:
                word = word[:650]
                if len(chunk) + len(word) + 1 > 650:
                    chunks.append(chunk)
                    chunk = ""
                chunk = f"{chunk} {word}".strip()
            if chunk:
                chunks.append(chunk)
            result.extend(Passage(source, heading[:120], part) for part in chunks if len(part) >= 30)
    return result[:40]


def _matching_order(passages: list[Passage], terms: tuple[str, ...]) -> list[int]:
    """Rank the bounded candidate set with FTS5 where SQLite supports it."""
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE VIRTUAL TABLE candidates USING fts5(title, section, body)")
            db.executemany(
                "INSERT INTO candidates(rowid, title, section, body) VALUES(?, ?, ?, ?)",
                ((i + 1, p.source.title, p.section, p.text) for i, p in enumerate(passages)),
            )
            match = " OR ".join(f'"{term}"*' for term in terms)
            rows = db.execute(
                "SELECT rowid FROM candidates WHERE candidates MATCH ? "
                "ORDER BY bm25(candidates, 3.0, 2.0, 1.0), rowid LIMIT 20",
                (match,),
            ).fetchall()
            return [row[0] - 1 for row in rows]
    except sqlite3.OperationalError:
        return sorted(
            range(len(passages)),
            key=lambda index: -len({
                term for term in terms
                if term in f"{passages[index].source.title} {passages[index].text}".casefold()
            }),
        )[:20]


def select_passages(query: str, articles: list[Article]) -> tuple[Passage, ...]:
    words = WORDS.findall(query.casefold())
    terms = tuple(dict.fromkeys(word[:max(4, len(word) - 2)] for word in words if len(word) >= 3))
    if not terms:
        return ()
    passages = [chunk for article in articles[:4] for chunk in _chunks(article)]
    selected: list[Passage] = []
    counts: dict[Citation, int] = {}
    seen: set[str] = set()
    matches = _matching_order(passages, terms)
    if matches:
        matches.sort(key=lambda index: (
            passages[index].source.title.casefold() != query.casefold(),
            -sum(
                term in f"{passages[index].source.title} {passages[index].text}".casefold()
                for term in terms
            ),
        ))
    for index in matches:
        chunk = passages[index]
        haystack = f"{chunk.source.title} {chunk.section} {chunk.text}".casefold()
        if not any(term in haystack for term in terms) or chunk.text in seen:
            continue
        if counts.get(chunk.source, 0) >= 2:
            continue
        counts[chunk.source] = counts.get(chunk.source, 0) + 1
        seen.add(chunk.text)
        selected.append(chunk)
        if len(selected) == 4:
            break
    return tuple(selected)


class KnowledgeEngine:
    def __init__(
        self, provider: KnowledgeProvider, *, ttl: float, entries: int, timeout: float,
    ):
        self.provider = provider
        self.ttl = ttl
        self.entries = entries
        self.timeout = timeout
        self._slots = asyncio.Semaphore(2)
        self._cache: OrderedDict[str, tuple[float, KnowledgeResult]] = OrderedDict()
        self._retry_after = 0.0

    def _cached(self, key: str) -> KnowledgeResult | None:
        entry = self._cache.pop(key, None)
        if entry and entry[0] > time.monotonic():
            self._cache[key] = entry
            return entry[1]
        return None

    async def lookup(self, plan: SearchPlan) -> KnowledgeResult:
        if not plan.queries:
            return KnowledgeResult()
        key = hashlib.sha256("\0".join(plan.queries).casefold().encode()).hexdigest()
        if (cached := self._cached(key)) is not None:
            return cached
        if time.monotonic() < self._retry_after:
            return KnowledgeResult("unavailable")
        try:
            async with asyncio.timeout(self.timeout), self._slots:
                if (cached := self._cached(key)) is not None:
                    return cached
                if time.monotonic() < self._retry_after:
                    return KnowledgeResult("unavailable")
                result = KnowledgeResult("no_results")
                for query in plan.queries:
                    passages = select_passages(query, await self.provider.find(query))
                    if passages:
                        result = KnowledgeResult("found", passages)
                        break
                expiry = time.monotonic() + (self.ttl if result.passages else min(60, self.ttl))
                self._cache[key] = (expiry, result)
                while len(self._cache) > self.entries:
                    self._cache.popitem(last=False)
                return result
        except SourceUnavailable:
            self._retry_after = time.monotonic() + 30
            return KnowledgeResult("unavailable")
        except TimeoutError:
            return KnowledgeResult("unavailable")
