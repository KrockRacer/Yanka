import re
from collections.abc import AsyncIterator

PARAGRAPH = re.compile(r"(§[ \t]{0,8})([0-9]+)")
PENDING = re.compile(r"§[ \t]{0,8}[0-9]{0,8}$")


async def verified_paragraphs(
    chunks: AsyncIterator[str], allowed: frozenset[int],
) -> AsyncIterator[str]:
    """Keep numeric § references tied to the retrieved paragraphs."""
    pending = ""

    def replace(match: re.Match[str]) -> str:
        number = match[2]
        return match[0] if len(number) <= 2 and int(number) in allowed else f"{match[1]}…"

    async for chunk in chunks:
        ready = pending + chunk
        pending = ""
        if match := PENDING.search(ready):
            pending, ready = ready[match.start():], ready[:match.start()]
        if ready:
            yield PARAGRAPH.sub(replace, ready)
    if pending:
        yield PARAGRAPH.sub(replace, pending)
