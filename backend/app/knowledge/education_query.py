import re
from dataclasses import dataclass
from typing import Literal

from app.knowledge.language_query import WORD, normalize, search_prefix

Subject = Literal["belarusian_language", "belarusian_literature", "belarusian_history"]
SUBJECT_MIN_GRADE: dict[Subject, int] = {
    "belarusian_language": 1, "belarusian_literature": 5, "belarusian_history": 6,
}
GRADE = re.compile(r"\b([1-9]\d?)(?:[-–]?(?:га|го|й|ы|ым|м|ом))?\s+клас\w*")
EXERCISE = re.compile(r"\b(?:упражнени\w*|практыкаванн\w*)\s*(?:№\s*)?(\d{1,4})\b")
ED_PARAGRAPH = re.compile(r"(?:§\s*|параграф\w*\s+)(\d{1,3})(?!\d)")
SCHOOL = re.compile(r"школьн|школ[ьые]|школьнік|праграм|программ|падручнік|учебник|урок|занят")
FOREIGN = re.compile(
    r"матэматы|математи|алгебр|геаметры|геометри|фізік|физик|хімі|хими|"
    r"інфарматы|информати|закон\w*\s+ома|\b(?:русск\w*|англійск\w*|английск\w*)\s+"
    r"(?:мов\w*|язык\w*|літаратур\w*|литератур\w*)|сусветн\w*\s+гісторы|всемирн\w*\s+истори"
)
LANGUAGE = re.compile(
    r"бел[ао]рус[кс]\w*\s+(?:мов\w*|язык\w*)|"
    r"дзеепрымет|причасти|дзеепрысл|деепричаст|фанет|фонет|сінтакс|синтакс|"
    r"марфалог|морфолог|граматы|граммат|скланен|склонен|спражэн|спряжен|"
    r"дзейнік|выказнік|подлежащ|сказуем|арфаграф|орфограф|пунктуац|правапіс|"
    r"правопис|аканн|яканн|апостраф|мякк\w*\s+знак"
)
LITERATURE = re.compile(
    r"бел[ао]рус[кс]\w*\s+(?:літаратур\w*|литератур\w*)|"
    r"новая\s+зямл|новай\s+зямл|паўлінк|павлинк|тутэйш|бандароўн|"
    r"купал\w*|багдановіч|богданович|колас\w*|караткевіч|короткевич|"
    r"рэха|песняр|сымон|быкаў|быков"
)
LITERARY_INTENT = re.compile(
    r"прааналіз|проанализ|паэм|поэм|персанаж|персонаж|геро[яўев]|твор\b|твора|"
    r"произведен|верш|стих|пісьмен|писател|сачынен|сочинен|літаратур|литератур|"
    r"цытат|цитат|п'ес|пьес|апавядан|рассказ|біяграф|биограф"
)
HISTORY = re.compile(
    r"гісторы\w*\s+беларус|истори\w*\s+беларус|"
    r"скарын\w*|скорин\w*|каліноў|калинов|полацк|полoцк|"
    r"рэч\s+паспаліта|реч\w*\s+посполит|княств\w*|уні[яі]|уни[яи]|"
    r"падзел|раздел|1579|1569|1772|1793|1795|1812|1863|1918|1921|1939|1944|1991"
)
STOP = frozenset(["растлумач", "растолкуй", "объясни", "расскажи", "раскажы", "што", "такое", "такое", "для", "клас", "класа", "классе", "белорусского", "белорусская", "беларуская", "беларускай", "беларусі", "беларуси", "мова", "мове", "языке", "язык", "літаратура", "литература", "гісторыя", "история", "тэму", "тема", "школьнай", "школьной", "школьная", "праграме", "программе", "школьника", "школьніка", "урок", "падручнік", "учебник", "пакажы", "покажи", "пра", "па", "або", "як", "які", "разбор", "аналіз", "прааналізуй", "проанализируй", "характарыстыка", "характеристика", "герояў", "героев", "персанажаў", "персонажей", "біяграфія", "биография"])
ALIASES = {
    "причаст": "дзеепрымет", "подлежащ": "дзейнік", "сказуем": "выказнік",
    "морфолог": "марфалог", "синтакс": "сінтакс", "павлин": "паўлін",
    "скорин": "скарын", "калинов": "каліноў", "полиц": "полац",
    "курган": "курган", "восстан": "паўстан", "присоедин": "далучэн",
    "янк": "янк", "быкав": "быка", "быков": "быка", "быкаў": "быка",
    "богдан": "багдан", "короткев": "караткев", "франциск": "францыск",
    "существител": "назоўнік", "глагол": "дзеясл", "спряжен": "спражэн",
    "склонен": "скланен", "согласн": "зычн", "гласн": "галосн",
    "метафор": "метафар", "эпитет": "эпітэт", "баллад": "балад",
    "романтиз": "рамантыз", "композиц": "кампазіц", "сюжет": "сюжэт",
    "полоц": "полац", "княже": "княств", "литовск": "літоўск",
    "евфросин": "еўфрасін", "люблин": "люблін", "брест": "брэсц",
    "магдебург": "магдэбург", "посполит": "паспаліта", "реч": "рэч",
    "падзел": "раздзел", "раздел": "раздзел",
    "алфавит": "алфавіт", "звук": "гук", "максим": "максім", "васил": "васіл",
    "уни": "уні", "право": "прав",
}
BROAD = (
    "беларус", "белорус", "школь", "падруч", "учеб", "урок", "фанет", "фонет",
    "граматы", "граммат", "паэм", "поэм", "карактер", "охарактер", "твор",
    "произвед", "персанаж", "персонаж", "геро", "падзе", "событ", "года", "гадо",
    "праграм", "программ",
)


@dataclass(frozen=True)
class EducationQuery:
    subject: Subject
    grade: int | None
    terms: tuple[str, ...]
    paragraph: int | None = None
    exercise: int | None = None
    language: Literal["be", "ru"] | None = None
    isbn: str | None = None
    title: str | None = None


def terms_for(text: str) -> tuple[str, ...]:
    normalized = GRADE.sub(" ", normalize(text[:320]))
    words = [word for word in WORD.findall(normalized) if word not in STOP and word != "что" and 3 <= len(word) <= 35]
    narrow = [word for word in words if not word.startswith(BROAD)]
    dates = re.findall(r"(?<!\d)(?:1\d{3}|20\d{2})(?!\d)", normalized)
    if narrow or dates:
        words = narrow
    terms = [next((target for prefix, target in ALIASES.items() if word.startswith(prefix)),
                  search_prefix(word)) for word in words]
    terms.extend(dates)
    return tuple(dict.fromkeys(terms))[:12]


def route_education(message: str) -> EducationQuery | Literal["textbook", "grade"] | None:
    text = normalize(message[:4000])
    language_marker = re.compile(r"\bна (?:беларускай мове|белорусском языке|рускай мове|русском языке)\b")
    if FOREIGN.search(language_marker.sub("", text)):
        return None
    grade_match = GRADE.search(text)
    grade = int(grade_match[1]) if grade_match else None
    school = bool(grade_match or SCHOOL.search(text))
    exercise = EXERCISE.search(text)
    isbn = re.search(r"isbn\s*([\dx-]{10,17})", text)
    title = re.search(r"[«\"]([^»\"]{5,180})[»\"]", text) if exercise else None
    if exercise and not (isbn or title):
        return "textbook"
    subject: Subject
    if LITERATURE.search(text) and LITERARY_INTENT.search(text):
        subject = "belarusian_literature"
    elif school and HISTORY.search(text):
        subject = "belarusian_history"
    elif LANGUAGE.search(text) and (school or re.search(r"дзеепрымет|дзейнік|выказнік|граматы|сінтакс|марфалог", text)):
        subject = "belarusian_language"
    else:
        return None
    if grade is not None and not SUBJECT_MIN_GRADE[subject] <= grade <= 11:
        return "grade"
    paragraph = ED_PARAGRAPH.search(text)
    language = "be" if re.search(r"на беларускай мове|на белорусском языке", text) else (
        "ru" if re.search(r"на рускай мове|на русском языке", text) else None
    )
    return EducationQuery(
        subject, grade, terms_for(text), int(paragraph[1]) if paragraph else None,
        int(exercise[1]) if exercise else None, language,
        isbn[1].replace("-", "") if isbn else None, title[1].strip() if title else None,
    )
