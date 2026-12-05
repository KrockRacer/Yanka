import argparse
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.knowledge.language_query import normalize

MAX_SOURCE_BYTES = 500_000
SCHEMA_VERSION = 1
OFFICIAL_URL = "https://etalonline.by/document/?regnum=h10800420"
ARCHIVE_URL = "https://libelli.narod.ru/misc/rules.htm"
DOCUMENT_TITLE = "Аб Правілах беларускай арфаграфіі і пунктуацыі — Закон № 420-З"
ACT_REVISION = "2008-07-23"
SECTION = re.compile(r"^РАЗДЗЕЛ\s+([ІIVX]+)\.\s+(.+)$", re.IGNORECASE)
CHAPTER = re.compile(r"^ГЛАВА\s+(\d+)\.\s+(.+)$", re.IGNORECASE)
RULE = re.compile(r"^§\s*(\d+)\.\s+(.+)$")
POINT = re.compile(r"^(\d+)[.)]\s+")
MARKER = re.compile(r"(напрыклад\s*:|выключэнн\w*\s*:|\bакрамя\b|\bале\s*:)", re.IGNORECASE)
NOTES = "ЗАЎВАГІ ДА ДАКУМЕНТА"


@dataclass(frozen=True)
class Rule:
    number: int
    title: str
    section: str
    chapter: int
    chapter_title: str
    lines: tuple[str, ...]


def parse_rules(raw: bytes) -> list[Rule]:
    if not raw or len(raw) > MAX_SOURCE_BYTES:
        raise ValueError("Invalid size for the rules snapshot")
    text = raw.decode("utf-8-sig")
    if any(ord(character) < 32 and character not in "\r\n\t" for character in text):
        raise ValueError("Unexpected control characters in the rules")
    sections: list[str] = []
    chapters: list[int] = []
    rules: list[Rule] = []
    section, chapter, heading = "", 0, ""
    current: tuple[int, str] | None = None
    body: list[str] = []

    def finish() -> None:
        if current:
            if not body or sum(map(len, body)) < 32:
                raise ValueError(f"Missing body in paragraph {current[0]}")
            rules.append(Rule(*current, section, chapter, heading, tuple(body)))

    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line == NOTES:
            break
        if match := SECTION.fullmatch(line):
            finish()
            current, body = None, []
            section = line
            sections.append(match[1].upper().replace("І", "I"))
            chapter = 0
        elif match := CHAPTER.fullmatch(line):
            finish()
            current, body = None, []
            if not section:
                raise ValueError("Chapter before section")
            chapter, heading = int(match[1]), match[2]
            chapters.append(chapter)
        elif match := RULE.fullmatch(line):
            finish()
            if not chapter:
                raise ValueError("Paragraph before chapter")
            current, body = (int(match[1]), match[2]), []
        elif current:
            body.append(line)
    finish()
    if sections != ["I", "II"] or chapters != list(range(1, 23)):
        raise ValueError("Incomplete or incorrectly ordered sections and chapters")
    if [rule.number for rule in rules] != list(range(1, 67)):
        raise ValueError("Expected paragraphs 1–66 in order, exactly once")
    if {rule.chapter for rule in rules} != set(chapters):
        raise ValueError("Empty chapter")
    return rules


def _read_bounded(path: Path, limit: int) -> bytes:
    with path.open("rb") as file:
        content = file.read(limit + 1)
    if len(content) > limit:
        raise ValueError(f"{path.name} exceeds its size limit")
    return content


def _load_snapshot(snapshot: Path, manifest: Path) -> tuple[dict[str, str], list[Rule]]:
    metadata = json.loads(_read_bounded(manifest, 4096))
    if not isinstance(metadata, dict) or set(metadata) != {
        "sha256", "source_url", "source_revision_url", "act_revision", "verified_on",
    } or not all(isinstance(value, str) for value in metadata.values()):
        raise ValueError("Invalid rules manifest")
    if (
        metadata["source_url"] != OFFICIAL_URL
        or metadata["source_revision_url"] != ARCHIVE_URL
        or metadata["act_revision"] != ACT_REVISION
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", metadata["verified_on"])
    ):
        raise ValueError("Unrecognized rules revision")
    raw = _read_bounded(snapshot, MAX_SOURCE_BYTES)
    if hashlib.sha256(raw).hexdigest() != metadata["sha256"]:
        raise ValueError("Rules snapshot SHA-256 mismatch")
    _, _, notes = raw.decode("utf-8-sig").partition(f"\n{NOTES}\n")
    return {**metadata, "document_notes": notes.strip()}, parse_rules(raw)


def _current(path: Path, metadata: dict[str, str]) -> bool:
    if not path.is_file():
        return False
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            stored = dict(db.execute("SELECT key, value FROM metadata"))
            return (
                db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
                and db.execute("PRAGMA quick_check").fetchone() == ("ok",)
                and db.execute("SELECT count(*) FROM rules").fetchone() == (66,)
                and all(stored.get(key) == value for key, value in metadata.items())
            )
    except sqlite3.Error:
        return False


def import_rules(snapshot: Path, manifest: Path, destination: Path) -> bool:
    metadata, rules = _load_snapshot(snapshot, manifest)
    if _current(destination, metadata):
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=".language-", suffix=".sqlite3", dir=destination.parent)
    os.close(descriptor)
    staging = Path(name)
    try:
        with closing(sqlite3.connect(staging)) as db, db:
            db.executescript("""
                CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE rules(
                    number INTEGER PRIMARY KEY, title TEXT NOT NULL, section TEXT NOT NULL,
                    chapter INTEGER NOT NULL, chapter_title TEXT NOT NULL, body TEXT NOT NULL
                );
                CREATE TABLE blocks(
                    paragraph INTEGER NOT NULL REFERENCES rules(number), ordinal INTEGER NOT NULL,
                    point TEXT, kind TEXT NOT NULL, text TEXT NOT NULL,
                    PRIMARY KEY(paragraph, ordinal)
                );
                CREATE VIRTUAL TABLE rules_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 0');
            """)
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            db.executemany("INSERT INTO metadata VALUES (?, ?)", {
                **metadata, "imported_at": datetime.now(UTC).isoformat(),
            }.items())
            for rule in rules:
                body = "\n".join(rule.lines)
                db.execute("INSERT INTO rules VALUES (?, ?, ?, ?, ?, ?)", (
                    rule.number, rule.title, rule.section, rule.chapter, rule.chapter_title, body,
                ))
                db.execute("INSERT INTO rules_fts(rowid, title, body) VALUES (?, ?, ?)", (
                    rule.number, normalize(rule.title), normalize(body),
                ))
                point = None
                for ordinal, line in enumerate(rule.lines, 1):
                    if match := POINT.match(line):
                        point = match[1]
                    marker = MARKER.search(line)
                    kind = "text"
                    if marker:
                        kind = "example" if marker[0].casefold().startswith("напрыклад") else "exception"
                    db.execute("INSERT INTO blocks VALUES (?, ?, ?, ?, ?)", (
                        rule.number, ordinal, point, kind, line,
                    ))
            db.execute("INSERT INTO rules_fts(rules_fts) VALUES ('integrity-check')")
            if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("SQLite integrity check failed")
        os.chmod(staging, 0o640)
        os.replace(staging, destination)
    finally:
        staging.unlink(missing_ok=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a local FTS5 index of law 420-Z.")
    parser.add_argument("--snapshot", type=Path, default=Path("knowledge/language/law-420z.txt"))
    parser.add_argument("--manifest", type=Path, default=Path("knowledge/language/manifest.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        changed = import_rules(args.snapshot, args.manifest, args.output)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Import failed: {error}\n")
    print("Imported 66 paragraphs." if changed else "Already imported: 66 paragraphs.")


if __name__ == "__main__":
    main()
