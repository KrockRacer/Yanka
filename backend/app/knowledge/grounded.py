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
MAX_CANDIDATES = 5
EvidenceStrategy = Literal["qwen", "lexical", "bm25", "threshold", "verified", "hybrid"]
PAGE_QUERY = re.compile(r"старонк|страниц|\bISBN\b", re.IGNORECASE)
TEXTBOOK_NAME = re.compile(r"(?:назв\w*|загалов\w*).{0,55}(?:падручнік|учебник)", re.IGNORECASE)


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
            if len(text) <= MAX_CONTEXT:
                return _answer(found, Evidence(1, source, text), "server_quote")
        return GroundedAnswer(NO_EVIDENCE, found)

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
