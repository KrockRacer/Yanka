import argparse
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.knowledge.education_query import SUBJECT_MIN_GRADE, Subject
from app.knowledge.language_query import normalize

SCHEMA_VERSION = 1
MAX_FILE_BYTES = 24 * 1024 * 1024
MAX_DB_BYTES = 500 * 1024 * 1024
MAX_FRAGMENT_CHARS = 1400
MAX_DOCUMENTS = 1000
MAX_FRAGMENTS = 2500
Kind = Literal["textbook", "literary_work", "curriculum", "educational_resource"]
ShortText = Annotated[str, Field(min_length=1, max_length=400)]
Grade = Annotated[int, Field(ge=1, le=11)]
Page = Annotated[int, Field(ge=1, le=10000)]
ALLOWED_HOSTS = frozenset({
    "adu.by", "e-padruchnik.adu.by", "e-vedy.adu.by", "eior.by", "padruchnik.com",
    "knihi.com", "files.knihi.com", "be.wikisource.org", "github.com", "akademy.by",
})


def permitted_url(value: str) -> bool:
    try:
        url = urlsplit(value)
        return (
            0 < len(value) <= 1500 and all(ord(char) > 32 for char in value)
            and url.scheme == "https" and url.netloc in ALLOWED_HOSTS
            and not any(char in value for char in ("\\", "<", ">", "(", ")"))
        )
    except ValueError:
        return False


class Fragment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(max_length=MAX_FRAGMENT_CHARS)
    title: ShortText | None = None
    chapter: ShortText | None = None
    paragraph: int | None = Field(default=None, ge=1, le=999)
    exercise: int | None = Field(default=None, ge=1, le=9999)
    pdf_page: Page | None = None
    printed_page: Page | None = None
    kind: Literal["text", "definition", "example", "exercise"] = "text"
    status: Literal["ok", "unreadable"] = "ok"
    period: ShortText | None = None
    dates: list[ShortText] = Field(default_factory=list, max_length=12)
    events: list[ShortText] = Field(default_factory=list, max_length=12)
    people: list[ShortText] = Field(default_factory=list, max_length=12)


class CatalogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    title: ShortText
    kind: Kind
    subject: Subject
    grade: Grade | None = None
    authors: list[ShortText] = Field(default_factory=list, max_length=24)
    language: Literal["be", "ru"]
    publisher: ShortText | None = None
    year: int | None = Field(default=None, ge=1400, le=2100)
    school_year: str | None = Field(default=None, pattern=r"^20[0-9]{2}/20[0-9]{2}$")
    isbn: str | None = Field(default=None, pattern=r"^[0-9X-]{10,20}$")
    part: ShortText | None = None
    url: str
    official_url: str | None = None
    license: ShortText | None = None
    rights_holder: ShortText | None = None
    rights: Literal["metadata_only", "verified", "synthetic"] = "metadata_only"
    rights_evidence: ShortText | None = None
    allow_indexing: bool = False
    allow_model: bool = False
    currency: Literal["unknown", "current", "archived"] = "unknown"
    path: str | None = Field(default=None, max_length=240)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    printed_pages: dict[Page, Page] = Field(default_factory=dict, max_length=450)

    @model_validator(mode="after")
    def validate_entry(self):
        if not permitted_url(self.url) or (self.official_url is not None and not permitted_url(self.official_url)):
            raise ValueError("Unapproved source URL")
        if self.grade and self.grade < SUBJECT_MIN_GRADE[self.subject]:
            raise ValueError("Grade is outside the subject range")
        if self.kind in {"textbook", "curriculum"} and self.grade is None:
            raise ValueError("Textbooks and programmes require a grade")
        if self.path or self.rights != "metadata_only":
            if not all((self.path, self.sha256, self.license, self.rights_evidence,
                        self.allow_indexing, self.allow_model)) or self.rights == "metadata_only":
                raise ValueError("Content requires documented indexing and model rights")
            if self.rights == "verified" and not self.rights_holder:
                raise ValueError("Verified content requires a named rights holder or public-domain statement")
        return self


class TextbookCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")
    documents: list[CatalogEntry] = Field(max_length=MAX_DOCUMENTS)


class PlainHTML(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored: list[str] = []

    def handle_starttag(self, tag, _attrs):
        if tag in {"script", "style", "template", "iframe", "nav", "footer", "noscript"}:
            self.ignored.append(tag)
        elif not self.ignored:
            if re.fullmatch(r"h[1-6]", tag):
                self.parts.append("\n# ")
            elif tag in {"p", "li", "br", "section", "article", "tr"}:
                self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.ignored:
            if self.ignored[-1] == tag:
                self.ignored.pop()
        elif tag in {"p", "li", "div", "section", "article", "tr"} or re.fullmatch(r"h[1-6]", tag):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def _read(path: Path, limit: int) -> bytes:
    with path.open("rb") as file:
        raw = file.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Input file size limit exceeded")
    return raw


def _text_fragments(text: str, *, pdf_page=None, printed_page=None) -> Iterator[Fragment]:
    chapter = None
    paragraph = None
    for raw in text.splitlines():
        line = " ".join(raw.split()).strip()
        if not line:
            continue
        if re.match(r"^(?:# |(?:глава|раздзел|раздел|частка|часть)\s+\d)", line, re.IGNORECASE):
            chapter = line.removeprefix("# ")[:400]
            paragraph = None
            continue
        if match := re.match(r"^§\s*(\d{1,3})(?:[. ]|$)", line):
            paragraph = int(match[1]) or None
        exercise = re.match(r"^(?:практыкаванн\w*|упражнени\w*)\s*(?:№\s*)?(\d{1,4})", line, re.IGNORECASE)
        kind = (
            "exercise" if exercise else "definition" if re.match(r"^(?:азначэнне|определение)\s*:", line, re.IGNORECASE)
            else "example" if re.match(r"^(?:прыклад|пример|напрыклад)\s*:", line, re.IGNORECASE)
            else "text"
        )
        while line:
            end = min(len(line), MAX_FRAGMENT_CHARS)
            if end < len(line):
                end = line.rfind(" ", 0, end) + 1 or end
            yield Fragment(
                text=line[:end].strip(), chapter=chapter, paragraph=paragraph, kind=kind,
                exercise=int(exercise[1]) if exercise and int(exercise[1]) else None,
                pdf_page=pdf_page, printed_page=printed_page,
            )
            line = line[end:].lstrip()


def _fragments(raw: bytes, suffix: str, entry: CatalogEntry) -> Iterator[Fragment]:
    if suffix == ".pdf":
        from io import BytesIO

        try:
            from pypdf import PdfReader
            from pypdf.errors import PdfReadError
        except ImportError:
            raise ValueError("Install the optional education-import dependencies on the import machine") from None
        try:
            pdf = PdfReader(BytesIO(raw), strict=True)
        except PdfReadError:
            raise ValueError("Unreadable PDF container") from None
        if pdf.is_encrypted or len(pdf.pages) > 450:
            raise ValueError("Encrypted or oversized PDF")
        if any(page > len(pdf.pages) for page in entry.printed_pages):
            raise ValueError("Page mapping references a page outside the PDF")
        for index, page in enumerate(pdf.pages, start=1):
            try:
                content = page.extract_text().strip()
            except (PdfReadError, TypeError, ValueError, KeyError):
                content = ""
            printed = entry.printed_pages.get(index)
            if not content or len(content) > 40_000:
                yield Fragment(text="", status="unreadable", pdf_page=index, printed_page=printed)
                continue
            yield from _text_fragments(content, pdf_page=index, printed_page=printed)
        return
    if suffix == ".json":
        data = json.loads(raw)
        if not isinstance(data, list) or len(data) > MAX_FRAGMENTS:
            raise ValueError("Expected a bounded JSON array of fragments")
        yield from (Fragment.model_validate(item) for item in data)
        return
    text = raw.decode("utf-8-sig")
    if suffix == ".html":
        parser = PlainHTML()
        parser.feed(text)
        parser.close()
        text = "".join(parser.parts)
    elif suffix != ".txt":
        raise ValueError("Unsupported content format")
    yield from _text_fragments(text)


@contextmanager
def _exclusive(path: Path):
    lock = path.with_suffix(path.suffix + ".lock")
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.close(descriptor)
        yield
    finally:
        lock.unlink(missing_ok=True)


def _verified_file(root: Path, entry: CatalogEntry) -> tuple[bytes, str] | None:
    if entry.path is None:
        return None
    relative = Path(entry.path)
    source = (root / relative).resolve()
    if relative.is_absolute() or "\\" in entry.path or ":" in entry.path or not source.is_relative_to(root):
        raise ValueError("Source must be a local path inside the manifest directory")
    raw = _read(source, MAX_FILE_BYTES)
    if hashlib.sha256(raw).hexdigest() != entry.sha256:
        raise ValueError(f"SHA-256 mismatch: {entry.id}")
    return raw, source.suffix.lower()


def _same_index(path: Path, sha: str, synthetic: bool, max_bytes: int) -> bool:
    try:
        if not path.is_file() or path.stat().st_size > max_bytes:
            return False
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            return (
                db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
                and db.execute("PRAGMA quick_check").fetchone() == ("ok",)
                and db.execute("SELECT digest, synthetic FROM metadata").fetchone() == (sha, int(synthetic))
            )
    except sqlite3.Error:
        return False


def build_index(manifest: Path, output: Path, *, synthetic: bool = False, max_bytes: int = MAX_DB_BYTES) -> bool:
    if not 1024 * 1024 <= max_bytes <= MAX_DB_BYTES:
        raise ValueError("Invalid database size limit")
    root = manifest.resolve().parent
    raw = _read(manifest, 1024 * 1024)
    digest = hashlib.sha256(raw).hexdigest()
    catalog = TextbookCatalog.model_validate_json(raw)
    if len({entry.id for entry in catalog.documents}) != len(catalog.documents):
        raise ValueError("Duplicate catalogue IDs")
    if not synthetic and any(entry.rights == "synthetic" for entry in catalog.documents):
        raise ValueError("Synthetic content requires --synthetic and cannot be served by the live provider")
    output.parent.mkdir(parents=True, exist_ok=True)
    with _exclusive(output):
        if _same_index(output, digest, synthetic, max_bytes):
            for entry in catalog.documents:
                _verified_file(root, entry)
            return False
        descriptor, name = tempfile.mkstemp(prefix=".education-", suffix=".sqlite3", dir=output.parent)
        os.close(descriptor)
        staging = Path(name)
        try:
            with closing(sqlite3.connect(staging)) as db, db:
                db.execute(f"PRAGMA max_page_count={max_bytes // 4096}")
                db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
                db.executescript("""
                    CREATE TABLE metadata(digest TEXT, synthetic INTEGER, imported_at TEXT);
                    CREATE TABLE catalog(
                      id TEXT PRIMARY KEY, subject TEXT NOT NULL, grade INTEGER, language TEXT NOT NULL,
                      kind TEXT NOT NULL, rights TEXT NOT NULL, title_key TEXT NOT NULL,
                      payload TEXT NOT NULL, imported_at TEXT NOT NULL
                    );
                    CREATE INDEX catalog_scope ON catalog(subject, grade, language);
                    CREATE TABLE fragments(
                      id INTEGER PRIMARY KEY, doc TEXT NOT NULL, paragraph INTEGER, exercise INTEGER,
                      status TEXT NOT NULL, payload TEXT NOT NULL
                    );
                    CREATE INDEX fragments_location ON fragments(doc, paragraph, exercise);
                    CREATE VIRTUAL TABLE education_fts USING fts5(title, body, tokenize='unicode61 remove_diacritics 0');
                """)
                now = datetime.now(UTC).isoformat()
                db.execute("INSERT INTO metadata VALUES (?, ?, ?)", (digest, int(synthetic), now))
                for entry in catalog.documents:
                    stored = entry.model_dump_json(exclude={"path", "printed_pages"})
                    db.execute("INSERT INTO catalog VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
                        entry.id, entry.subject, entry.grade, entry.language, entry.kind, entry.rights,
                        normalize(entry.title), stored, now,
                    ))
                    if not (verified := _verified_file(root, entry)):
                        continue
                    for count, item in enumerate(_fragments(*verified, entry), 1):
                        if count > MAX_FRAGMENTS:
                            raise ValueError("Document fragment limit exceeded")
                        if item.status == "ok" and not item.text.strip():
                            item.status = "unreadable"
                        cursor = db.execute("INSERT INTO fragments(doc, paragraph, exercise, status, payload) VALUES (?, ?, ?, ?, ?)", (
                            entry.id, item.paragraph, item.exercise, item.status, item.model_dump_json(),
                        ))
                        if item.status == "ok":
                            heading = " ".join(filter(None, (item.title, item.chapter, entry.title, *entry.authors)))
                            body = " ".join((item.text, item.period or "", *item.dates, *item.events, *item.people))
                            db.execute("INSERT INTO education_fts(rowid,title,body) VALUES (?, ?, ?)", (
                                cursor.lastrowid, normalize(heading), normalize(body),
                            ))
                db.execute("INSERT INTO education_fts(education_fts) VALUES ('integrity-check')")
                if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise ValueError("SQLite integrity check failed")
            if staging.stat().st_size > max_bytes:
                raise ValueError("Database size limit exceeded")
            os.chmod(staging, 0o640)
            os.replace(staging, output)
        finally:
            staging.unlink(missing_ok=True)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Build an offline Education index.")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    try:
        changed = build_index(args.manifest, args.output, synthetic=args.synthetic)
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Import failed: {error}\n")
    print("Index built." if changed else "Index already current.")


if __name__ == "__main__":
    main()
