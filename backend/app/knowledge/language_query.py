import re
import unicodedata
from dataclasses import dataclass

APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "‘": "'", "`": "'"})
WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*", re.UNICODE)
PARAGRAPH = re.compile(r"(?:§\s*|параграф\w*\s+)(\d{1,3})(?!\d)", re.IGNORECASE)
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
STOPWORDS = frozenset(
    ["калі", "што", "такое", "як", "правіла", "правілы", "растлумач", "пішацца", "ставіцца", "трэба", "правільна", "ўжываць", "беларускай", "мовы", "калі", "перад", "когда", "что", "как", "правило", "правила", "пишется", "ставится", "правильно", "перед", "белорусском", "языке", "буква", "выпраў", "памылкі", "исправь", "ошибки", "беларускім", "белорусском", "сказе", "предложении"]
)


def normalize(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(APOSTROPHES).casefold()


@dataclass(frozen=True)
class LanguageQuery:
    paragraphs: tuple[int, ...]
    keywords: tuple[str, ...]
    explicit: bool = False


def route_language(message: str) -> LanguageQuery | None:
    text = normalize(message[:4000])
    direct = list(dict.fromkeys(int(match) for match in PARAGRAPH.findall(text)))[:3]
    if direct:
        return LanguageQuery(tuple(direct), (), explicit=True)
    paragraphs = tuple(dict.fromkeys(
        number for pattern, numbers in TOPICS if re.search(pattern, text) for number in numbers
    ))[:3]
    if not paragraphs and not LANGUAGE_INTENT.search(text):
        return None
    keywords = tuple(dict.fromkeys(
        word for word in WORD.findall(text[:240])
        if 3 <= len(word) <= 35 and word not in STOPWORDS
    ))[:10]
    return LanguageQuery(paragraphs, keywords)
