"""Intent corrections for the local experimental chat."""

import re
from dataclasses import replace

from app.knowledge.education_query import EducationQuery, terms_for
from app.knowledge.grounded import EXPLICIT_QUOTE, QUOTE, STANZA
from app.knowledge.language_query import ambiguous_paragraph, normalize
from app.knowledge.retrieval import SearchPlan

SPADCHYNA = r"(?:спадчын[аыеу]|спадчин[аыеу]|spadchyna)"
AMBIGUOUS = re.compile(rf'^(?:(?:што такое|что такое|what is)\s+)?[«"]?{SPADCHYNA}[»"]?[.?!]*$')
WORD_MEANING = re.compile(rf'^(?:што значыць|что значит|значэнне слова|значение слова)\s+[«"]?{SPADCHYNA}[»"]?[.?!]*$')
LITERARY = re.compile(rf"\b{SPADCHYNA}\b.*(?:верш|стих|твор|купал|цытат|цитат|страф|строф)"
                      rf"|(?:верш|стих|твор|купал|цытат|цитат|страф|строф).*\b{SPADCHYNA}\b")
EDUCATION_MINISTER = re.compile(
    r"^(?:хто|кто|who)\b[^?]{0,90}\b(?:мінiстр|міністр|министр|minister)\b"
    r"[^?]{0,40}\b(?:адукацы|образовани|education)\w*[^?]{0,40}"
    r"(?:беларус|белорус|belarus|\bрб\b)",
)
CANONICAL = (
    (re.compile(r"\b(?:скарын|скорин)\w*\b"), "Францыск Скарына"),
    (re.compile(r"\b(?:еўфрасін|евфросин)\w*\b"), "Еўфрасіння Полацкая"),
    (re.compile(r"\b(?:грунвальд)\w*\b"), "Грунвальдская бітва"),
    (re.compile(r"\b(?:люблін|люблин)\w*\s+(?:уні|уни)\w*\b"), "Люблінская унія"),
    (re.compile(r"\b(?:нёман|неман|н[её]ман[ауы])\b"), "Нёман"),
    (re.compile(r"\b(?:мірск|мирск)\w*\s+(?:замак|замок)\b"), "Мірскі замак"),
)
FACT = re.compile(
    r"^(?:хто|кто|калі|когда|дзе|где|колькі|сколько|які|какой|у якім годзе|в каком году|"
    r"што такое|что такое|расскажи о|раскажы пра|who|when|where)\b",
)

LOCAL_REPLIES = {
    "heritage_clarification": {
        "be": "Ты маеш на ўвазе значэнне слова «спадчына» ці верш Янкі Купалы «Спадчына»?",
        "ru": "Ты имеешь в виду значение слова «спадчына» или стихотворение Янки Купалы «Спадчына»?",
        "en": "Do you mean the meaning of the word “спадчына” or Yanka Kupala’s poem “Спадчына”?",
    },
    "heritage_definition": {
        "be": "Спадчына — гэта тое, што пераходзіць ад папярэдніх пакаленняў да наступных. Напрыклад, рэчы, творы і традыцыі.",
        "ru": "«Спадчына» означает наследие или наследство. Так называют то, что переходит к следующим поколениям.",
        "en": "“Спадчына” means heritage or inheritance, something passed on to later generations.",
    },
    "current_source_required": {
        "be": "Каб назваць дзейнага міністра, патрэбна актуальнае пацвярджэнне з афіцыйнай крыніцы. Такога пацвярджэння няма.",
        "ru": "Чтобы назвать действующего министра, нужно актуальное подтверждение из официального источника. Его нет.",
        "en": "Naming the current minister requires up-to-date confirmation from an official source.",
    },
}


def direct_reply(question: str) -> str | None:
    normalized = normalize(question)
    if WORD_MEANING.fullmatch(normalized):
        return "heritage_definition"
    if AMBIGUOUS.fullmatch(normalized):
        return "heritage_clarification"
    if EDUCATION_MINISTER.match(normalized):
        return "current_source_required"
    return None


def heritage_followup(question: str, history: list[dict[str, str]]) -> str:
    if not history or history[-1]["role"] != "assistant" or history[-1]["content"] not in (
        LOCAL_REPLIES["heritage_clarification"].values()
    ):
        return question
    text = normalize(question).strip(".!?")
    if text in {"значэнне", "значение", "значэнне слова", "значение слова", "word meaning"}:
        return "Значэнне слова «спадчына»"
    if text in {"верш", "твор", "стих", "стихотворение", "произведение", "poem", "the poem"}:
        return "Прывядзі першую страфу верша «Спадчына» Янкі Купалы."
    return question


def adapt_search(plan: SearchPlan, question: str, *, education: bool, wikipedia: bool) -> SearchPlan:
    normalized = normalize(question)
    if plan.language_query or plan.education_clarification or plan.clarify_document:
        return plan
    if LITERARY.search(normalized):
        if not education:
            return replace(plan, education_disabled=True)
        query = plan.education_query
        # Generic words such as "show", "first" and "stanza" are not
        # part of a poem's title or text. Fetch by its distinctive name.
        if (
            QUOTE.match(normalized) and STANZA.search(normalized) and not plan.school_grade
            and (query is None or query.grade is None and not (
                query.exercise or query.paragraph or query.title or query.isbn
            ))
        ):
            return replace(plan, topic="education", education_query=EducationQuery(
                "belarusian_literature", None, ("спадчын",),
            ))
        if query is None:
            terms = tuple(dict.fromkeys(("спадчын", *terms_for(question))))
            return replace(plan, topic="education", education_query=EducationQuery(
                "belarusian_literature", None, terms,
            ))
    if wikipedia and not plan.education_query and FACT.match(normalized):
        lookup = next((title for pattern, title in CANONICAL if pattern.search(normalized)), None)
        if lookup:
            # Only fixed public article titles leave the server on this route.
            return replace(plan, queries=(lookup,))
    return plan


def direct_paragraph_query(question: str, routed_question: str, plan: SearchPlan) -> str | None:
    query = plan.language_query
    if not query or not query.explicit or len(query.paragraphs) != 1:
        return None
    if EXPLICIT_QUOTE.fullmatch(question) or (
        ambiguous_paragraph(routed_question) and not re.search(r"растлумач|объясни", question, re.IGNORECASE)
    ):
        return f"Пакажы § {query.paragraphs[0]}."
    return None
