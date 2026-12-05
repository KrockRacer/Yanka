import asyncio
import json
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from app.knowledge.education_import import SCHEMA_VERSION, permitted_url
from app.knowledge.education_query import EducationQuery, route_education
from app.knowledge.models import Article, Citation, SourceUnavailable
from app.knowledge.retrieval import KnowledgeResult, Passage

TERM = re.compile(r"(?:[^\W\d_]+(?:'[^\W\d_]+)*|(?:1\d{3}|20\d{2}))\Z", re.UNICODE)
TOKEN = re.compile(r"[^\W_]+(?:'[^\W\d_]+)*", re.UNICODE)
PRIORITY = {"textbook": 1.1, "curriculum": 0.8, "literary_work": 0.6, "educational_resource": 0.3}


def _fts_terms(query: EducationQuery) -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        word for word in query.terms[:12] if isinstance(word, str) and 3 <= len(word) <= 35 and TERM.fullmatch(word)
    ))


def _score(row: sqlite3.Row, terms: tuple[str, ...], query: EducationQuery) -> float | None:
    if not terms:
        return None
    if row["kind"] == "literary_work" and not any(
        word.startswith(term) for word in TOKEN.findall(row["title_key"]) for term in terms
    ):
        return None  # An author match alone does not identify a specific work.
    title = TOKEN.findall(row["title"])
    body = TOKEN.findall(row["body"])
    heading_hits = {term for term in terms if any(word.startswith(term) for word in title)}
    body_hits = {term for term in terms if any(word.startswith(term) for word in body)}
    hits = heading_hits | body_hits
    if len(hits) / len(terms) < 0.5:
        return None
    if len(hits) == 1:
        term = next(iter(hits))
        if len(terms) > 1 or (not term.isdigit() and len(term) < (4 if heading_hits else 5)):
            return None
    return (
        4 * len(hits) / len(terms) + 1.2 * len(heading_hits)
        + PRIORITY.get(row["kind"], 0)
        + (0.5 if query.grade and row["grade"] == query.grade else 0)
        - row["rank"]
    )


class EducationProvider:
    def __init__(
        self, path: str | Path, *, timeout: float, max_results: int, max_bytes: int,
        max_context: int, allow_synthetic: bool = False,
    ):
        self.path = Path(path)
        self.timeout = timeout
        self.max_results = max_results
        self.max_bytes = max_bytes
        self.max_context = max_context
        self.allow_synthetic = allow_synthetic
        self._slots = asyncio.Semaphore(2)
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="yanka-education")

    def _find(self, query: EducationQuery, budget: int | None = None) -> list[Article]:
        terms = _fts_terms(query)
        exact_exercise = query.exercise is not None and (query.isbn or query.title)
        if not terms and not exact_exercise:
            return []
        remaining = min(self.max_context, self.max_context if budget is None else budget)
        if remaining <= 0:
            return []
        try:
            if not 0 < self.path.stat().st_size <= self.max_bytes:
                raise SourceUnavailable()
            deadline = time.monotonic() + self.timeout
            with closing(sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=self.timeout)) as db:
                db.row_factory = sqlite3.Row
                db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 500)
                db.execute("PRAGMA query_only=ON")
                db.execute("PRAGMA cache_size=-2048")
                db.execute("PRAGMA mmap_size=0")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                metadata = db.execute("SELECT synthetic FROM metadata").fetchone()
                if version != SCHEMA_VERSION or not metadata or metadata[0] and not self.allow_synthetic:
                    raise SourceUnavailable()
                match_clause = "education_fts MATCH ? AND" if not exact_exercise else ""
                order = "bm25(education_fts,5,1)" if not exact_exercise else "0"
                rows = db.execute(
                    f"""
                    SELECT f.id, f.payload fragment, c.payload document, c.kind, c.grade, c.title_key,
                           education_fts.title, education_fts.body, {order} rank
                    FROM education_fts
                    JOIN fragments f ON f.id=education_fts.rowid
                    JOIN catalog c ON c.id=f.doc
                    WHERE {match_clause} c.subject=? AND f.status='ok'
                      AND (c.rights='verified' OR (?=1 AND c.rights='synthetic'))
                      AND (? IS NULL OR c.grade=? OR (c.grade IS NULL AND c.kind='literary_work'))
                      AND (? IS NULL OR c.language=?)
                      AND (? IS NULL OR f.paragraph=?)
                      AND (? IS NULL OR f.exercise=?)
                      AND (? IS NULL OR lower(replace(json_extract(c.payload,'$.isbn'),'-',''))=?)
                      AND (? IS NULL OR c.title_key=?)
                    ORDER BY rank, f.id LIMIT 48
                    """,
                    (
                        *(() if exact_exercise else (" OR ".join(f'"{term}"*' for term in terms),)),
                        query.subject, int(self.allow_synthetic),
                        query.grade, query.grade, query.language, query.language,
                        query.paragraph, query.paragraph, query.exercise, query.exercise,
                        query.isbn, query.isbn, query.title, query.title,
                    ),
                ).fetchall()
                if exact_exercise and len({row["document"] for row in rows}) > 1:
                    return []
                ranked = [(score, row) for row in rows
                          if (score := 0.0 if exact_exercise else _score(row, terms, query)) is not None]
                ranked.sort(key=lambda hit: (-hit[0], hit[1]["id"]))
                result: list[Article] = []
                seen: set[str] = set()
                for _, row in ranked:
                    if time.monotonic() >= deadline:
                        raise SourceUnavailable()
                    document, fragment = json.loads(row["document"]), json.loads(row["fragment"])
                    text = fragment["text"]
                    if (
                        text in seen or len(text) > remaining or not permitted_url(document["url"])
                        or not document["allow_model"] or not document["allow_indexing"]
                    ):
                        continue
                    result.append(Article(Citation(
                        title=document["title"], url=document["url"], revision_url=document["url"],
                        updated_at="", license_url="", kind=document["kind"], subject=document["subject"],
                        grade=document["grade"], author=", ".join(document["authors"]) or None,
                        year=document["year"], part=document["part"], chapter=fragment["chapter"],
                        paragraph=fragment["paragraph"], printed_page=fragment["printed_page"],
                        pdf_page=fragment["pdf_page"], exercise=fragment["exercise"],
                    ), text))
                    remaining -= len(text)
                    seen.add(text)
                    if len(result) >= self.max_results:
                        break
                return result
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError):
            raise SourceUnavailable() from None

    async def find(self, topic: str) -> list[Article]:
        query = route_education(topic)
        if not isinstance(query, EducationQuery):
            return []
        return await self._search(query)

    async def _search(self, query: EducationQuery, budget: int | None = None) -> list[Article]:
        async with asyncio.timeout(self.timeout), self._slots:
            return await asyncio.get_running_loop().run_in_executor(self._executor, self._find, query, budget)

    async def lookup(self, query: EducationQuery, budget: int | None = None) -> KnowledgeResult:
        try:
            articles = await self._search(query, budget)
        except (TimeoutError, SourceUnavailable):
            return KnowledgeResult("unavailable", source_kind="education")
        passages = tuple(Passage(
            item.source, item.source.chapter or "", item.text,
        ) for item in articles)
        return KnowledgeResult("found" if passages else "no_results", passages, "education")
