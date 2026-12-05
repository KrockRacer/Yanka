"""Extract the law's appendix from the archived text edition."""

import argparse
import re
from html.parser import HTMLParser
from pathlib import Path

MAX_HTML_BYTES = 1_000_000
BLOCKS = {"h1", "h2", "h3", "p", "tr"}


class Transcription(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.started = False
        self.finished = False
        self.notes_started = False
        self.block = ""
        self.lines: list[str] = []
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attributes: list[tuple[str, str | None]]) -> None:
        if self.finished:
            return
        if tag in BLOCKS:
            self.block = tag
            self.parts.clear()
        if tag == "br" and self.block:
            self.parts.append(" ")
        if tag == "td" and self.block == "tr":
            self.parts.append(" | ")
        if self.started and tag == "div" and dict(attributes).get("id") == "ftn1":
            self.notes_started = True
            self.lines.append("ЗАЎВАГІ ДА ДАКУМЕНТА")
        if self.notes_started and tag == "hr":
            self.finished = True

    def handle_endtag(self, tag: str) -> None:
        if self.finished or tag != self.block:
            return
        line = " ".join("".join(self.parts).split())
        self.parts.clear()
        self.block = ""
        if tag == "h1" and re.match(r"РАЗДЗЕЛ\s+І\s+АРФАГРАФІЯ", line):
            self.started = True
        if self.started and line:
            if tag in {"h1", "h2"}:
                line = re.sub(r"^((?:РАЗДЗЕЛ|ГЛАВА)\s+\S+?)\.?\s+(?=[^\s.])", r"\1. ", line)
            if tag == "h3":
                line = re.sub(r"^§(?:\[\*\])?\s*(\d+)\.\s*", r"§ \1. ", line)
            self.lines.append(line)

    def handle_data(self, data: str) -> None:
        if self.block and not self.finished:
            self.parts.append(data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.html.open("rb") as file:
        raw = file.read(MAX_HTML_BYTES + 1)
    if len(raw) > MAX_HTML_BYTES:
        parser.error("HTML exceeds the input size limit")
    reader = Transcription()
    reader.feed(raw.decode("utf-8"))
    reader.close()
    if not reader.finished or sum(line.startswith("§ ") for line in reader.lines) != 66:
        parser.error("Incomplete transcription")
    with args.output.open("x", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(reader.lines) + "\n")


if __name__ == "__main__":
    main()
