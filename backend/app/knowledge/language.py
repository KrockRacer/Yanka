import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path

from app.knowledge.language_import import (
    ACT_REVISION,
    ARCHIVE_URL,
    DOCUMENT_TITLE,
    OFFICIAL_URL,
    SCHEMA_VERSION,
)
from app.knowledge.language_query import WORD, LanguageQuery, normalize, route_language
from app.knowledge.models import Article, Citation, SourceUnavailable
from app.knowledge.retrieval import KnowledgeResult, Passage

MAX_DATABASE_BYTES = 16 * 1024 * 1024
MAX_LANGUAGE_CONTEXT = 7200
LEGAL_TERMS = "https://www.wipo.int/wipolex/ru/legislation/details/22302"


def _fts_query(keywords: tuple[str, ...]) -> str:
    # Each token comes from the fixed alphabet regex and is quoted. The SQL
    # value is bound separately; syntax never comes from raw user text.
    words = [word for word in keywords[:10] if WORD.fullmatch(word) and 3 <= len(word) <= 35]
    return " OR ".join(f'"{word[:-2] if len(word) >= 6 else word}"*' for word in words)


def _open_database(path: Path) -> sqlite3.Connection:
    size = path.stat().st_size
    if not 0 < size <= MAX_DATABASE_BYTES:
        raise SourceUnavailable()
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.25)
    db.row_factory = sqlite3.Row
    return db


def _rank(db: sqlite3.Connection, query: LanguageQuery) -> list[int]:
    if query.paragraphs:
        return list(query.paragraphs)
    expression = _fts_query(query.keywords)
    if not expression:
        return []
    rows = db.execute(
        "SELECT rowid, title FROM rules_fts WHERE rules_fts MATCH ? "
        "ORDER BY bm25(rules_fts, 6.0, 0.6), rowid LIMIT 8",
        (expression,),
    )
    stems = tuple(word[:-2] if len(word) >= 6 else word for word in query.keywords)
    # Require a heading match. A random example mentioning a common word
    # is insufficient for recommending a normative paragraph.
    scored = [
        (sum(any(word.startswith(stem) for word in WORD.findall(row["title"])) for stem in stems),
         row["rowid"])
        for row in rows
    ]
    return [number for hits, number in sorted(scored, key=lambda result: -result[0]) if hits >= 1][:2]


def _excerpt(db: sqlite3.Connection, paragraph: int, body: str, budget: int) -> str:
    if len(body) <= budget:
        return body
    rows = db.execute(
        "SELECT ordinal, kind, text FROM blocks WHERE paragraph=? ORDER BY ordinal", (paragraph,),
    ).fetchall()
    priority = sorted(rows, key=lambda row: (
        row["ordinal"] != 1,
        row["kind"] not in {"exception", "example"},
        row["ordinal"],
    ))
    selected = []
    remaining = budget
    for row in priority:
        line = row["text"]
        if len(line) + 1 <= remaining:
            selected.append(row)
            remaining -= len(line) + 1
    return "\n".join(row["text"] for row in sorted(selected, key=lambda row: row["ordinal"]))


class LanguageRulesProvider:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._slots = asyncio.Semaphore(2)

    def _find(self, query: LanguageQuery) -> list[Article]:
        try:
            with closing(_open_database(self.path)) as db:
                metadata = dict(db.execute("SELECT key, value FROM metadata"))
                if (
                    db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION
                    or metadata.get("source_url") != OFFICIAL_URL
                    or metadata.get("source_revision_url") != ARCHIVE_URL
                    or metadata.get("act_revision") != ACT_REVISION
                ):
                    raise SourceUnavailable()
                numbers = _rank(db, query)
                result = []
                budget = MAX_LANGUAGE_CONTEXT // max(1, len(numbers))
                for number in numbers:
                    row = db.execute("SELECT title, body FROM rules WHERE number=?", (number,)).fetchone()
                    if row is None:
                        continue
                    text = _excerpt(db, number, row["body"], budget)
                    if len(text.strip()) < 32:
                        continue
                    result.append(Article(
                        Citation(
                            title=DOCUMENT_TITLE, url=OFFICIAL_URL, revision_url=ARCHIVE_URL,
                            updated_at=ACT_REVISION, license_url=LEGAL_TERMS,
                            kind="language_rule", paragraph=number, rule_title=row["title"],
                            revision=ACT_REVISION,
                        ),
                        text,
                    ))
                return result
        except (OSError, sqlite3.Error):
            raise SourceUnavailable() from None

    async def find(self, topic: str) -> list[Article]:
        query = route_language(normalize(topic))
        return await self.search(query) if query else []

    async def search(self, query: LanguageQuery) -> list[Article]:
        async with self._slots:
            return await asyncio.to_thread(self._find, query)

    async def lookup(self, query: LanguageQuery) -> KnowledgeResult:
        if not query.paragraphs and not query.keywords:
            return KnowledgeResult("no_results", source_kind="language_rule")
        try:
            async with asyncio.timeout(1.0):
                articles = await self.search(query)
        except (SourceUnavailable, TimeoutError):
            return KnowledgeResult("unavailable", source_kind="language_rule")
        passages = tuple(
            Passage(article.source, article.source.rule_title or "", article.text)
            for article in articles
        )
        return KnowledgeResult("found" if passages else "no_results", passages, "language_rule")
