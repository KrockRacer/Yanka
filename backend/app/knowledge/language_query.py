import re
import unicodedata
from dataclasses import dataclass

APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "‘": "'", "`": "'"})
WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*", re.UNICODE)
PARAGRAPH_WORD = r"\bп[ао]раграф\w*\b"
PARAGRAPH_NUMBER = r"(?<!\d)(\d{1,3})(?!\d)(?:[-–]?(?:ым|ом|ім|га|го|й|м|ы|і)\b)?"
PARAGRAPH = re.compile(
    rf"(?:§\s*|{PARAGRAPH_WORD}\s+){PARAGRAPH_NUMBER}|"
    rf"{PARAGRAPH_NUMBER}\s+{PARAGRAPH_WORD}",
)
ACT_420 = re.compile(r"(?<!\d)420\s*[-–—]?\s*[з3]\b")
OTHER_DOCUMENT = re.compile(
    r"\b(?:кодэкс\w*|кодекс\w*|договора?\w*|дагавор\w*|канстытуц\w*|конституц\w*|"
    r"падручнік\w*|учебник\w*|статут\w*|устав\w*|інструкцы\w*|инструкци\w*|"
    r"грама[ддз]+янск\w*|гражданск\w*)\b|\bзакон\w*\s*(?:№\s*)?\d",
)
BARE_PARAGRAPH = re.compile(
    r"^(?:(?:а\s+)?(?:што|что)\s+(?:в|у|ў)\s+|"
    r"(?:пакажы(?:це)?|покажи(?:те)?|растлумач|объясни|прывядзі|приведи)\s+)?"
    rf"(?:(?:§\s*|{PARAGRAPH_WORD}\s+){PARAGRAPH_NUMBER}|"
    rf"{PARAGRAPH_NUMBER}\s+{PARAGRAPH_WORD})[\s?.!]*$",
)
LOCAL_VERBATIM = re.compile(r"\s+(?:даслоўна|дословно)(?=[\s?.!]*$)")
FOREIGN_LANGUAGE = re.compile(r"\b(?:русск\w*|английск\w*|англійск\w*|польск\w*|украинск\w*|украінск\w*)\s+(?:язык\w*|мов\w*)")
EXPLICIT_BELARUSIAN = re.compile(r"бел[ао]рус[кс]")
ANSWER_LANGUAGE = re.compile(r"\b(?:ответь|адкажы|ответьте|адкажыце)\s+(?:на|па)\b")
TOPICS = (
    (r"нескладова\w*\s+[«\"']?й\b|\bй\s+нескладова", (16,)),
    (r"нескладова\w*\s+[«\"']?ў\b|\bў\s+нескладова|неслогов|\b(?:літар\w*|букв\w*)\s+[«\"']?ў\b", (15,)),
    (r"акан[нья]|акання", (4,)),
    (r"якан[нья]|якання", (6,)),
    (r"апостраф|апостроф", (19,)),
    (r"мякк\w*\s+знак|мягк\w*\s+знак", (18, 19)),
    (r"вялі\w*\s+літар|(?:больш|заглавн|прописн)\w*\s+букв", (24,)),
    (r"(?:коск\w*|запят\w*).{0,55}(?:перад|перед)\s+[«\"']?[іи]\b", (46, 56, 58)),
    (r"дзека|цека|дзекан|цекан", (12,)),
)
LANGUAGE_INTENT = re.compile(
    r"арфаграф|орфограф|пунктуац|правапіс|правописан|"
    r"правіл\w*\s+беларускай\s+мовы|правил\w*\s+белорусского\s+языка|"
    r"калі\s+пішацца|когда\s+пишется|пастаноўк\w*\s+коск|"
    r"коск\w*\s+перад|запят\w*\s+перед|"
    r"(?:выпраў|выпраўце|исправь|исправьте|проверь|правер)\s+.*"
    r"(?:памыл|ошиб|прапан|предлож|тэкст|текст)",
    re.IGNORECASE | re.DOTALL,
)
SPELLING_WORD = r"[«\"']?([^\W\d_]+(?:'[^\W\d_]+)*)[»\"']?"
SPELLING_REQUEST = re.compile(
    r"(?:^|[.!?]\s+)(?:як\s+правільна\s+пісаць|как\s+правильно\s+(?:на)?писать)"
    rf"\s+(?:слов[ао]\s+)?{SPELLING_WORD}(?=[.?!,:;]|\s+па-беларуску|\s+по-белорусски|$)"
)
SPELLING_CHOICE = re.compile(
    rf"^(?:чаму|почему|як\s+правільна\s*:|как\s+правильно\s*:)\s*{SPELLING_WORD}"
    rf"\s*(?:,\s*а\s+не|\s+ці|\s+или)\s*{SPELLING_WORD}[?.!]*$"
)
SPELLING_CLARIFICATION = re.compile(
    r"^(?:правер\s+правапіс\s+гэтага\s+слова|ці\s+правільна\s+напісана\s+гэтае\s+слова|"
    r"как\s+правильно\s+написать\s+это\s+слово\s+по-белорусски)[?.!]*$"
)
STOPWORDS = frozenset(
    ["калі", "што", "такое", "як", "правіла", "правілы", "растлумач", "пішацца", "ставіцца", "трэба", "правільна", "ўжываць", "беларускай", "мовы", "калі", "перад", "когда", "что", "как", "правило", "правила", "пишется", "ставится", "правильно", "перед", "белорусском", "языке", "буква", "выпраў", "памылкі", "исправь", "ошибки", "беларускім", "белорусском", "сказе", "предложении"]
)
STOPWORDS |= frozenset(
    ["арфаграфія", "арфаграфіі", "арфаграфічнае", "орфография", "орфографии", "пунктуацыя", "пунктуацыі", "пунктуация", "пунктуации", "правапіс", "правописание", "беларуская", "беларускае", "белорусская", "белорусского", "беларускай", "беларускаю", "напісанне", "написание", "ўжыванне", "употребление", "растолкуй", "объясни", "пакажы", "покажи", "частка", "пример", "примеры", "прыклад", "прыклады", "слова", "словах", "слове", "словы", "буквы", "літара", "літаратура", "дапамажы", "дапамажы", "тэкст", "текст"]
)
SYNONYMS = {
    "кавыч": "двукосс",
    "двукосс": "двукосс",
    "дзеепрысл": "дзеепрысл",
    "деепричас": "дзеепрысл",
    "пристав": "прыстаўк",
    "окончан": "канчат",
    "суффик": "суфікс",
    "ударен": "націск",
    "запят": "коск",
    "предложен": "сказ",
    "однород": "аднарод",
    "согласн": "зычн",
    "гласн": "галосн",
    "перенос": "перанос",
    "восклиц": "клічн",
    "многоточ": "шматкроп",
    "двоеточ": "двукроп",
    "тире": "працяжнік",
    "дефис": "злучок",
    "скобк": "дуж",
    "дужк": "дуж",
    "дужак": "дуж",
    "обращен": "зварот",
    "междомет": "выклічнік",
    "аббреви": "абрэвіят",
    "чередован": "чаргаван",
    "заимствован": "запазычан",
    "звонк": "звонк",
    "глух": "глух",
    "заглавн": "вялі",
    "мягк": "мякк",
    "сокращен": "скарачэн",
    "числител": "лічэбнік",
    "прыслоў": "прыслоў",
    "прям": "прост",
    "реч": "мов",
    "траур": "траур",
    "траўр": "траур",
    "ёдапір": "ёдапір",
    "ётава": "ётава",
}
TYPOS = {"апостарф": "апостраф", "апосторф": "апостроф", "пунткуацыя": "пунктуацыя", "арфагрфія": "арфаграфія"}
ENDINGS = ("амі", "ямі", "ымі", "імі", "ого", "ему", "ага", "аму", "ае", "ое", "ую", "ыя", "ых", "ах", "ях", "ам", "ям", "ом", "ем", "аў", "оў", "ай", "ой", "і", "ы", "а", "я", "у", "ю", "е")


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(APOSTROPHES).casefold()


@dataclass(frozen=True)
class LanguageQuery:
    paragraphs: tuple[int, ...]
    keywords: tuple[str, ...]
    explicit: bool = False
    exact_words: tuple[str, ...] = ()


def search_prefix(word: str) -> str:
    word = TYPOS.get(word, word)
    if replacement := next((target for prefix, target in SYNONYMS.items() if word.startswith(prefix)), ""):
        return replacement
    for ending in ENDINGS:
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            return word[:-len(ending)]
    return word


def _intent(text: str) -> tuple[bool, tuple[int, ...]]:
    paragraphs = tuple(dict.fromkeys(
        number for pattern, numbers in TOPICS if re.search(pattern, text) for number in numbers
    ))[:3]
    return bool(
        paragraphs or LANGUAGE_INTENT.search(text) or ACT_420.search(text)
        or SPELLING_REQUEST.search(text) or SPELLING_CLARIFICATION.fullmatch(text)
    ), paragraphs


def _spelling_query(text: str) -> LanguageQuery | None:
    if SPELLING_CLARIFICATION.fullmatch(text):
        return LanguageQuery((), ())
    if match := SPELLING_REQUEST.search(text):
        if "как правильно" in match[0] and not EXPLICIT_BELARUSIAN.search(text):
            return None
        if match[1] in STOPWORDS:
            return None
        return LanguageQuery((), (), exact_words=(match[1],))
    if match := SPELLING_CHOICE.fullmatch(text):
        first, second = match.groups()
        if (
            first != second and min(len(first), len(second)) >= 3
            and first.replace("ў", "у") == second.replace("ў", "у")
        ):
            return LanguageQuery((15,), (), exact_words=(first, second))
    return None


def ambiguous_paragraph(message: str) -> bool:
    return bool(BARE_PARAGRAPH.fullmatch(normalize(message.strip())))


def local_paragraph_question(message: str) -> str:
    shortened = LOCAL_VERBATIM.sub("", normalize(message.strip()))
    return shortened if ambiguous_paragraph(shortened) else message


def _foreign_context(text: str) -> bool:
    scope = ANSWER_LANGUAGE.split(text, maxsplit=1)[0]
    return bool(
        OTHER_DOCUMENT.search(ACT_420.sub("", scope))
        or FOREIGN_LANGUAGE.search(scope) and not EXPLICIT_BELARUSIAN.search(scope)
    )


def route_language(message: str, previous_user_message: str = "") -> LanguageQuery | None:
    text = WORD.sub(lambda match: TYPOS.get(match[0], match[0]), normalize(message[:4000])).strip()
    if _foreign_context(text):
        return None
    intent, paragraphs = _intent(text)
    direct = tuple(dict.fromkeys(int(before or after) for before, after in PARAGRAPH.findall(text)))[:3]
    if direct:
        previous = normalize(previous_user_message[:4000])
        contextual = ambiguous_paragraph(message) and _intent(previous)[0] and not _foreign_context(previous)
        if intent or contextual:
            return LanguageQuery(direct, (), explicit=True)
        return None
    if spelling := _spelling_query(text):
        return spelling
    if not intent:
        return None
    keywords = tuple(dict.fromkeys(
        word for word in WORD.findall(text[:240])
        if 3 <= len(word) <= 35 and word not in STOPWORDS
        and word not in {"пры", "при", "чаму", "почему", "пастаноўкі"}
    ))[:10]
    return LanguageQuery(paragraphs, keywords)
