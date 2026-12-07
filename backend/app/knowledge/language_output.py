import re
from collections.abc import AsyncIterator

PARAGRAPH = re.compile(r"(§[ \t]{0,8})([0-9]+)")
SOURCE_ID = re.compile(r"\[([0-9]+)\]")
PENDING = re.compile(r"(?:§[ \t]{0,8}[0-9]*|\[[0-9]*|`+)\Z")
CODE_DELIMITER = re.compile(r"`+")
APPENDIX_MARKER = "<!-- yanka-knowledge -->"
PAGE_LABELS = ("старонка", "старонкі", "старонцы", "старонку", "старонкай",
               "страница", "странице", "страницы", "страницу", "стр.", "с.")
PAGE_LABEL = "|".join(re.escape(label) for label in PAGE_LABELS)
PAGE = re.compile(rf"\b({PAGE_LABEL})([ \t]{{0,8}})([0-9]+)\b", re.IGNORECASE)
PAGE_PENDING = re.compile(rf"\b(?:{PAGE_LABEL})[ \t]{{0,8}}[0-9]*\Z", re.IGNORECASE)


async def verified_references(
    chunks: AsyncIterator[str], *, source_count: int,
    allowed_paragraphs: frozenset[int] | None = None,
    allowed_pages: frozenset[int] | None = None,
    allowed_source_ids: frozenset[int] | None = None,
) -> AsyncIterator[str]:
    """Validate identifiers against supplied metadata, without judging factual support."""
    pending = ""
    code_ticks = 0

    def replace_paragraph(match: re.Match[str]) -> str:
        number = match[2]
        return (
            match[0] if allowed_paragraphs is not None and len(number) <= 3 and int(number) in allowed_paragraphs
            else f"{match[1]}…"
        )

    def replace_source(match: re.Match[str]) -> str:
        number = match[1]
        if len(number) != 1:
            return "[…]"
        source_id = int(number)
        allowed = source_id in allowed_source_ids if allowed_source_ids is not None else 1 <= source_id <= source_count
        return match[0] if allowed else "[…]"

    def prose(text: str) -> str:
        text = SOURCE_ID.sub(replace_source, text)
        if allowed_paragraphs is not None:
            text = PARAGRAPH.sub(replace_paragraph, text)
        if allowed_pages is not None:
            text = PAGE.sub(
                lambda m: m[0] if len(m[3]) <= 6 and int(m[3]) in allowed_pages else f"{m[1]}{m[2]}…",
                text,
            )
        return text

    def clean(text: str) -> str:
        nonlocal code_ticks
        text = text.replace(APPENDIX_MARKER, "")
        pieces = []
        cursor = 0
        for delimiter in CODE_DELIMITER.finditer(text):
            part = text[cursor:delimiter.start()]
            pieces.extend((part if code_ticks else prose(part), delimiter[0]))
            ticks = len(delimiter[0])
            if not code_ticks:
                code_ticks = ticks
            elif code_ticks == ticks:
                code_ticks = 0
            cursor = delimiter.end()
        trailing = text[cursor:]
        pieces.append(trailing if code_ticks else prose(trailing))
        return "".join(pieces)

    async for chunk in chunks:
        ready = pending + chunk
        pending = ""
        split = len(ready)
        if match := PENDING.search(ready):
            split = match.start()
        if allowed_pages is not None:
            if match := PAGE_PENDING.search(ready):
                split = min(split, match.start())
            tail = re.search(r"\b[^\W\d_]+\Z", ready)
            if tail and any(label.startswith(tail[0].lower()) for label in PAGE_LABELS):
                split = min(split, tail.start())
        marker_start = ready.rfind("<")
        if marker_start >= 0 and APPENDIX_MARKER.startswith(ready[marker_start:]):
            split = min(split, marker_start)
        pending, ready = ready[split:], ready[:split]
        if ready:
            rendered = clean(ready)
            if rendered:
                yield rendered
    if pending:
        yield clean(pending)
