"""Detect immediate loops in generated prose without rewriting streamed text."""

import re
from collections import deque

WORDS = re.compile(r"[^\W\d_]+", re.UNICODE)
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
MARKDOWN = re.compile(r"^\s*(?:[-*+]\s|\d+[.)]\s|[>|#]|\||\S[^\n]*\|[^\n]*\|)")
VERSE = re.compile(r"\b(?:верш\w*|паэм\w*|рыфм\w*|стих\w*|поэм\w*|poem\w*|verse\w*)\b", re.IGNORECASE)
MAX_LINE = 4096


class ProseRepetition:
    """Track complete lines and reconsider the unfinished line as SSE data arrives."""

    def __init__(self) -> None:
        self._words: deque[str] = deque(maxlen=128)
        self._line = ""
        self._fence = ""
        self._overflow = False

    @staticmethod
    def _repeated(words) -> bool:
        tail = tuple(words)
        for size in range(3, min(len(tail) // 4, 32) + 1):
            part = tail[-size:]
            if len(set(part)) >= 3 and sum(map(len, part)) >= 13 and tail[-4 * size:] == part * 4:
                return True
        return False

    def _check(self, line: str, *, complete: bool) -> bool:
        if match := FENCE.match(line):
            delimiter = match[1]
            if complete:
                if not self._fence:
                    self._fence = delimiter
                elif delimiter.startswith(self._fence) and not line[match.end():].strip():
                    self._fence = ""
                self._words.clear()
            return False
        if self._fence or line.startswith(("    ", "\t")) or MARKDOWN.match(line):
            if complete:
                self._words.clear()
            return False
        window = self._words if complete else self._words.copy()
        for word in WORDS.finditer(line):
            if not complete and word.end() == len(line):
                break
            window.append(word[0].casefold())
            if self._repeated(window):
                return True
        return False

    def feed(self, text: str, *, final: bool = False) -> bool:
        for index, line in enumerate(text.split("\n")):
            if index:
                if not self._overflow and self._check(self._line, complete=True):
                    return True
                self._line = ""
                self._overflow = False
            if not self._overflow:
                self._line += line
                if len(self._line) > MAX_LINE:
                    if self._check(self._line[:MAX_LINE], complete=True):
                        return True
                    self._line = ""
                    self._overflow = True
                    self._words.clear()
        return not self._overflow and self._check(self._line, complete=final)
