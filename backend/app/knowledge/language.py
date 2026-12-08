import asyncio
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from app.knowledge.language_import import (
    ACT_REVISION,
    ARCHIVE_URL,
    DOCUMENT_TITLE,
    OFFICIAL_URL,
    SCHEMA_VERSION,
)
from app.knowledge.language_query import (
    WORD,
    LanguageQuery,
    normalize,
    route_language,
    search_prefix,
)
from app.knowledge.models import Article, Citation, SourceUnavailable
from app.knowledge.retrieval import KnowledgeResult, Passage

MAX_DATABASE_BYTES = 16 * 1024 * 1024
MAX_LANGUAGE_CONTEXT = 7200
LEGAL_TERMS = "https://www.wipo.int/wipolex/ru/legislation/details/22302"
SPECIFIC_HEADINGS = frozenset({
    "суфікс", "прыстаўк", "лічэбнік", "прыслоў", "дуж", "двукосс",
    "працяжнік", "абрэвіят", "двукроп", "шматкроп",
})


def _prefixes(keywords: tuple[str, ...]) -> tuple[str, ...]:
    # Each token comes from the fixed alphabet regex and is quoted. The SQL
    # value is bound separately; syntax never comes from raw user text.
    words = [word for word in keywords[:10] if WORD.fullmatch(word) and 3 <= len(word) <= 35]
    return tuple(dict.fromkeys(search_prefix(word) for word in words))


def _hits(text: str, terms: tuple[str, ...]) -> set[str]:
    words = set(WORD.findall(text))
    return {term for term in terms if any(word.startswith(term) for word in words)}


def _open_database(path: Path) -> sqlite3.Connection:
    size = path.stat().st_size
    if not 0 < size <= MAX_DATABASE_BYTES:
        raise SourceUnavailable()
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
    db.row_factory = sqlite3.Row
    return db


def _rank(db: sqlite3.Connection, query: LanguageQuery) -> list[int]:
    if query.exact_words:
        # The existing snapshot has 66 short paragraphs. Whole-word comparison
        # keeps apostrophes and ignores only stress marks in normative examples.
        words = set(query.exact_words)
        matches = []
        for row in db.execute("SELECT number, body FROM rules ORDER BY number"):
            lines = normalize(row["body"]).replace("\u0301", "").splitlines()
            score = max((
                len(words.intersection(WORD.findall(line))) * (2 if "але:" in line or "выключэнне" in line else 1)
                for line in lines
            ), default=0)
            if not score and row["number"] in query.paragraphs:
                # The contrast can be illustrated by an inflected form of the same word.
                score = len(words.intersection(search_prefix(word) for word in WORD.findall(" ".join(lines))))
            if score:
                matches.append((row["number"] in query.paragraphs, score, row["number"]))
        return [number for _, _, number in sorted(matches, key=lambda match: (-match[0], -match[1], match[2]))[:3]]
    if query.paragraphs:
        return list(query.paragraphs)
    terms = _prefixes(query.keywords)
    if not terms:
        return []
    expression = " OR ".join(f'"{term}"*' for term in terms)
    rows = db.execute(
        "SELECT rowid, title, body, bm25(rules_fts, 6.0, 0.6) AS relevance "
        "FROM rules_fts WHERE rules_fts MATCH ? ORDER BY relevance, rowid",
        (expression,),
    )
    matches = [
        (row, _hits(row["title"], terms), _hits(row["body"], terms)) for row in rows
    ]
    frequency = Counter(term for _, title, body in matches for term in title | body)
    title_frequency = Counter(term for _, title, _ in matches for term in title)
    scored = []
    for row, title, body in matches:
        found = title | body
        coverage = len(found) / len(terms)
        if coverage < 0.5:
            continue
        if len(found) == 1:
            term = next(iter(found))
            distinctive_title = term in title and (
                term in SPECIFIC_HEADINGS or len(term) >= 5 and title_frequency[term] == 1
            )
            two_named_topics = len(terms) == 2 and all(value in SPECIFIC_HEADINGS for value in terms)
            rare_body = len(terms) == 1 and len(term) >= 5 and frequency[term] <= 2
            if not (rare_body or distinctive_title and (len(terms) == 1 or two_named_topics)):
                continue
        # BM25 and topic coverage favour relevant body matches, with extra
        # weight for the heading and terms that co-occur within a block.
        close = max((len(_hits(block, terms)) for block in row["body"].splitlines()), default=0)
        score = 3 * coverage + 1.4 * len(title) + 0.55 * close - row["relevance"]
        scored.append((score, row["rowid"]))
    scored.sort(key=lambda hit: (-hit[0], hit[1]))
    return [number for _, number in scored[:3]]


def _excerpt(
    db: sqlite3.Connection, paragraph: int, body: str, budget: int, query: LanguageQuery,
) -> str:
    if len(body) <= budget:
        return body
    rows = db.execute(
        "SELECT ordinal, point, text FROM blocks WHERE paragraph=? ORDER BY ordinal", (paragraph,),
    ).fetchall()
    points: list[tuple[str | None, list[str]]] = []
    for row in rows:
        if not points or row["point"] != points[-1][0]:
            points.append((row["point"], []))
        points[-1][1].append(row["text"])
    terms = _prefixes(query.keywords)
    candidates = [
        (index, "\n".join(lines)) for index, (_, lines) in enumerate(points)
    ]
    fitting = [(index, text) for index, text in candidates if len(text) <= budget]
    if not fitting:
        return ""
    exact = set(query.exact_words)
    anchor, result = max(fitting, key=lambda item: (
        len(exact.intersection(WORD.findall(normalize(item[1]).replace("\u0301", "")))),
        len(_hits(normalize(item[1]), terms)), -item[0],
    ))
    # Include complete adjacent points only. Examples and exceptions stay
    # attached to their point. Never join disconnected lines into a rule.
    for _, text in candidates[anchor + 1:]:
        if len(result) + len(text) + 1 > budget:
            break
        result += "\n" + text
    return result


class LanguageRulesProvider:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._slots = asyncio.Semaphore(2)

    def _find(self, query: LanguageQuery, *, full_paragraph: bool = False) -> list[Article]:
        try:
            with closing(_open_database(self.path)) as db:
                metadata = dict(db.execute("SELECT key, value FROM metadata"))
                if (
                    db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION
                    or metadata.get("source_url") != OFFICIAL_URL
                    or metadata.get("source_revision_url") != ARCHIVE_URL
                    or metadata.get("act_revision") != ACT_REVISION
                ):
                    raise SourceUnavailable()
                numbers = _rank(db, query)
                result = []
                budget = MAX_LANGUAGE_CONTEXT // max(1, len(numbers))
                for number in numbers:
                    row = db.execute("SELECT title, body FROM rules WHERE number=?", (number,)).fetchone()
                    if row is None:
                        continue
                    text = row["body"] if full_paragraph and len(numbers) == 1 else (
                        _excerpt(db, number, row["body"], budget, query)
                    )
                    if len(text.strip()) < 32:
                        continue
                    result.append(Article(
                        Citation(
                            title=DOCUMENT_TITLE, url=OFFICIAL_URL, revision_url=ARCHIVE_URL,
                            updated_at=ACT_REVISION, license_url=LEGAL_TERMS,
                            kind="language_rule", paragraph=number, rule_title=row["title"],
                            revision=ACT_REVISION,
                        ),
                        text,
                    ))
                return result
        except (OSError, sqlite3.Error):
            raise SourceUnavailable() from None

    async def find(self, topic: str) -> list[Article]:
        query = route_language(normalize(topic))
        return await self.search(query) if query else []

    async def search(self, query: LanguageQuery, *, full_paragraph: bool = False) -> list[Article]:
        async with self._slots:
            return await asyncio.to_thread(self._find, query, full_paragraph=full_paragraph)

    async def lookup(self, query: LanguageQuery, *, full_paragraph: bool = False) -> KnowledgeResult:
        if not (query.paragraphs or query.keywords or query.exact_words):
            return KnowledgeResult("no_results", source_kind="language_rule")
        try:
            async with asyncio.timeout(1.0):
                articles = await self.search(query, full_paragraph=full_paragraph)
        except (SourceUnavailable, TimeoutError):
            return KnowledgeResult("unavailable", source_kind="language_rule")
        passages = tuple(
            Passage(article.source, article.source.rule_title or "", article.text)
            for article in articles
        )
        return KnowledgeResult("found" if passages else "no_results", passages, "language_rule")
