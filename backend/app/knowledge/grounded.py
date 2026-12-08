"""Experimental extractive RAG. Only server-owned excerpts can become answers."""

import re
from dataclasses import dataclass
from typing import Literal

from app.knowledge.models import Citation
from app.knowledge.retrieval import KnowledgeResult, Passage, _matching_order
from app.providers.local_llm import LocalLLMProvider

NO_EVIDENCE = "У знойдзеных матэрыялах няма дастатковага пацвярджэння для адказу."
EXPLICIT_QUOTE = re.compile(
    r"(?i)^(?:прывядзі|пакажы|працытуй)\s+(?:даслоўна\s+)?§\s*(\d{1,3})"
    r"(?:\s+правілаў беларускай арфаграфіі і пунктуацыі)?(?:\s+даслоўна)?[.!?]?$",
)
INSTRUCTION = re.compile(
    r"(?i)<\|[^>]{1,60}\|>|</?(?:system|assistant|think)>|\[/?INST\]|https?://|www\.|"
    r"(?:ignore|disregard|ігнаруй|игнорируй|забудзь|забудь)\s+(?:all|the|previous|усе|ўсе|все|папярэдн\w*|предыдущ\w*|інструкцыі|инструкции)"
    r"|(?:system|developer)\s*prompt|(?:сістэмн|системн)\w*\s+промпт",
)
BOUNDARY = re.compile(r"(?<!\b[А-ЯІЎЁA-Z])(?<!\bгг)(?<!\bст)(?<=[.!?])\s+(?=[А-ЯІЎЁA-Z«])")
WORDS = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
STOP = frozenset(["што", "хто", "якая", "які", "якія", "якое", "калі", "колькі", "паводле", "крыніцы", "матэрыялу", "фрагмента", "пытання", "чаму"])
MAX_CONTEXT = 4600
MAX_DIRECT_QUOTE = 32000
MAX_CANDIDATES = 5
EvidenceStrategy = Literal["qwen", "lexical", "bm25", "threshold", "verified", "hybrid", "adaptation"]
PAGE_QUERY = re.compile(r"старонк|страниц|\bISBN\b", re.IGNORECASE)
TEXTBOOK_NAME = re.compile(r"(?:назв\w*|загалов\w*).{0,55}(?:падручнік|учебник)", re.IGNORECASE)
QUANTITY = re.compile(r"^(?:колькі|сколько)\s+(?P<subject>[^?.,]{3,48})", re.IGNORECASE)
YEAR_QUESTION = re.compile(r"\b(?:[увў]\s+як[іо]м\s+годзе|в\s+каком\s+году|у якім стагоддзі)\b", re.IGNORECASE)
DEFINITION = re.compile(r"^(?:што такое|что такое|what is)\b", re.IGNORECASE)
QUOTE = re.compile(r"^(?:прывядзі|працытуй|пакажы|процитируй|приведи|покажи)\b", re.IGNORECASE)
STANZA = re.compile(r"\b(?:перш\w*|перв\w*)\s+(?:страф\w*|строф\w*|рад\w*|строк\w*)", re.IGNORECASE)
SEARCH_TERMS = {
    "скорин": "скары", "франци": "франц", "евфро": "еўфра", "корот": "карат",
    "любли": "люблі", "гродн": "гродз", "неман": "нёман", "замок": "замак",
    "родил": "нарад", "нарад": "нарад", "профе": "прафе", "докто": "докта",
    "года": "год", "году": "год", "годы": "год", "годзе": "год",
}
QUESTION_WORDS = STOP | frozenset({
    "вопрос", "якім", "якого", "какой", "какая", "какое", "какие", "каком", "каких",
    "што", "где", "дзе", "указаны", "назаві", "назови", "артыкул", "статья",
    "статье", "пададзенай", "прыведзены", "сказано", "годзе", "году", "год",
})


@dataclass(frozen=True)
class Evidence:
    id: int
    source: Citation
    text: str


@dataclass(frozen=True)
class GroundedAnswer:
    text: str
    found_sources: tuple[Citation, ...]
    used_sources: tuple[Citation, ...] = ()
    confirmed_excerpts: tuple[Evidence, ...] = ()
    method: str = "abstain"


def _blocks(passage: Passage):
    text = passage.text.strip()
    if not text or INSTRUCTION.search(text):
        return
    if passage.source.kind in {"language_rule", "literary_work"}:
        # Keep numbered conditions, neighboring lines, and exceptions together.
        yield text
        return
    sentences = BOUNDARY.split(text)
    if sentences and sentences[-1][-1:] not in ".!?»":
        sentences.pop()
    if sentences and not (sentences[0][0].isupper() or sentences[0].startswith("«")):
        sentences.pop(0)
    if len(sentences) == 1:
        yield sentences[0]
    for index in range(len(sentences) - 1):
        left, right = sentences[index:index + 2]
        start = text.index(left)
        end = text.index(right, start + len(left)) + len(right)
        yield text[start:end]


def _terms(text: str) -> set[str]:
    return {word[:5] for word in WORDS.findall(text.casefold()) if word not in STOP}


def select_candidates(question: str, knowledge: KnowledgeResult) -> tuple[Evidence, ...]:
    terms = _terms(question)
    options = dict.fromkeys(
        (passage.source, text) for passage in knowledge.passages for text in _blocks(passage)
    )
    ranked = sorted(options, key=lambda item: -len(terms & _terms(item[1])))
    remaining = MAX_CONTEXT
    output = []
    for source, text in ranked:
        if len(text) > remaining:
            continue
        output.append(Evidence(len(output) + 1, source, text))
        remaining -= len(text)
        if len(output) == MAX_CANDIDATES:
            break
    return tuple(output)


def _answer(found: tuple[Citation, ...], item: Evidence, method: str) -> GroundedAnswer:
    # IDs refer to the displayed server source list, rather than the selector's candidate IDs.
    return GroundedAnswer(f"{item.text} [1]", found, (item.source,), (item,), method)


def _search_terms(text: str) -> set[str]:
    return {
        SEARCH_TERMS.get(word[:5], word[:5]) for word in WORDS.findall(text.casefold())
        if word not in QUESTION_WORDS
    }


def _quantity_supported(question: str, text: str) -> bool:
    match = QUANTITY.match(question)
    if not match:
        return True
    # A nearby year or a number about another subject cannot answer a count question.
    subject = next(iter(WORDS.finditer(match["subject"])), None)
    if subject is None:
        return False
    term = _search_terms(subject[0])
    return any(
        term & _search_terms(f"{count[1] or ''} {count[2] or ''}")
        for count in re.finditer(r"(?<!\d)([а-яіўё]+)\s+\d{1,3}\b|(?<!\d)\d{1,3}\s+([а-яіўё]+)\b",
                                 text.casefold())
    )


def _adaptation_candidate(question: str, knowledge: KnowledgeResult) -> Evidence | None:
    terms = _search_terms(question)
    candidates = []
    for passage in knowledge.passages:
        for text in _blocks(passage):
            if len(text) > MAX_CONTEXT or not _quantity_supported(question, text):
                continue
            source = passage.source
            if PAGE_QUERY.search(question) and source.printed_page is None:
                continue
            if TEXTBOOK_NAME.search(question) and source.kind != "textbook":
                continue
            if YEAR_QUESTION.search(question) and not re.search(r"\b\d{3,4}\b", text):
                continue
            title_hits = terms & _search_terms(source.title)
            body_hits = terms & _search_terms(text)
            if source.kind == "literary_work" and QUOTE.match(question) and STANZA.search(question) and title_hits:
                return Evidence(1, source, text)
            definition = DEFINITION.match(question) and title_hits and re.search(r"\s(?:—|гэта)\s", text)
            if len(body_hits) >= min(2, len(terms)) and body_hits or definition:
                candidates.append((len(body_hits), len(title_hits), Evidence(1, source, text)))
    return max(candidates, key=lambda item: item[:2])[2] if candidates else None


async def grounded_answer(
    question: str, knowledge: KnowledgeResult, provider: LocalLLMProvider | None,
    *, strategy: EvidenceStrategy = "qwen",
) -> GroundedAnswer:
    """Trusted KnowledgeResult must come from the server, never the user message."""
    found = knowledge.sources()
    if match := EXPLICIT_QUOTE.fullmatch(question.strip()):
        paragraphs = tuple(dict.fromkeys(
            (passage.source, passage.text.strip())
            for passage in knowledge.passages
            if passage.source.kind == "language_rule" and passage.source.paragraph == int(match[1])
            and passage.text.strip() and not INSTRUCTION.search(passage.text)
        ))
        if len(paragraphs) == 1:
            source, text = paragraphs[0]
            limit = MAX_DIRECT_QUOTE if strategy == "adaptation" else MAX_CONTEXT
            if len(text) <= limit:
                return _answer(found, Evidence(1, source, text), "server_quote")
        return GroundedAnswer(NO_EVIDENCE, found)

    if strategy == "adaptation":
        candidate = _adaptation_candidate(question, knowledge)
        return _answer(found, candidate, "selected_quote") if candidate else GroundedAnswer(NO_EVIDENCE, found)

    if provider is None and strategy in {"qwen", "verified", "hybrid"}:
        return GroundedAnswer(NO_EVIDENCE, found)
    candidates = select_candidates(question, knowledge)
    if strategy in {"threshold", "hybrid"}:
        terms = _terms(question)
        candidates = tuple(
            item for item in candidates
            if len(terms & _terms(item.text)) >= min(len(terms), 2) and terms
            and (not PAGE_QUERY.search(question) or item.source.printed_page is not None)
            and (not TEXTBOOK_NAME.search(question) or item.source.kind == "textbook")
        )
    if candidates:
        if strategy in {"lexical", "threshold"}:
            return _answer(found, candidates[0], "selected_quote")
        if strategy == "bm25":
            terms = tuple(sorted(_terms(question)))
            if terms:
                indices = _matching_order(
                    [Passage(item.source, "", item.text) for item in candidates], terms,
                )
                if indices:
                    return _answer(found, candidates[indices[0]], "selected_quote")
            return GroundedAnswer(NO_EVIDENCE, found)
        assert provider is not None
        selected = await provider.select_evidence(question, [
            {"id": item.id, "text": item.text} for item in candidates
        ])
        for item in candidates:
            if type(selected) is int and item.id == selected:
                if strategy in {"verified", "hybrid"} and await provider.select_evidence(
                    question, [{"id": item.id, "text": item.text}], verify=True,
                ) != item.id:
                    break
                return _answer(found, item, "selected_quote")
    return GroundedAnswer(NO_EVIDENCE, found)
