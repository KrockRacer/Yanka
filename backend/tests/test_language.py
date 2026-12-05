import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from app.api.routes import chat
from app.core.auth import authorize_chat
from app.core.config import settings
from app.knowledge.language import LanguageRulesProvider
from app.knowledge.language_import import import_rules
from app.knowledge.language_output import verified_paragraphs
from app.knowledge.language_query import normalize, route_language
from app.knowledge.service import plan_for_chat
from app.main import app
from fastapi.testclient import TestClient

SNAPSHOT = Path(__file__).resolve().parents[2] / "knowledge" / "language"


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    database = tmp_path_factory.mktemp("rules") / "language.sqlite3"
    assert import_rules(SNAPSHOT / "law-420z.txt", SNAPSHOT / "manifest.json", database)
    return database


def test_import_preserves_structure_is_idempotent_and_checks_integrity(index, tmp_path):
    original_mtime = index.stat().st_mtime_ns
    assert not import_rules(SNAPSHOT / "law-420z.txt", SNAPSHOT / "manifest.json", index)
    assert index.stat().st_mtime_ns == original_mtime
    with closing(sqlite3.connect(index)) as database:
        assert database.execute(
            "SELECT count(*), count(DISTINCT section), count(DISTINCT chapter) FROM rules",
        ).fetchone() == (66, 2, 22)
        assert database.execute(
            "SELECT count(*) FROM blocks WHERE kind='exception' AND paragraph=15",
        ).fetchone()[0] > 0
        point_numbers = database.execute(
            "SELECT DISTINCT point FROM blocks WHERE paragraph=15 AND point IS NOT NULL ORDER BY point",
        ).fetchall()
        assert point_numbers == [("1",), ("2",), ("3",), ("4",)]
        assert database.execute(
            "SELECT count(*) FROM blocks WHERE kind='example'",
        ).fetchone()[0] > 0

    corrupted = tmp_path / "altered.txt"
    corrupted.write_bytes((SNAPSHOT / "law-420z.txt").read_bytes() + b"\n")
    with pytest.raises(ValueError, match="SHA-256"):
        import_rules(corrupted, SNAPSHOT / "manifest.json", index)
    assert index.stat().st_mtime_ns == original_mtime
    corrupted.write_bytes(b"x" * 500_001)
    with pytest.raises(ValueError, match="size limit"):
        import_rules(corrupted, SNAPSHOT / "manifest.json", index)


@pytest.mark.parametrize(("question", "expected"), [
    ("Калі пішацца ў нескладовае?", 15),
    ("Што такое аканне?", 4),
    ("Растлумач правіла якання.", 6),
    ("Калі пішацца апостраф?", 19),
    ("Калі пішацца мяккі знак?", 18),
    ("Як правільна ўжываць вялікую літару?", 24),
    ("Калі ставіцца коска перад «і»?", 46),
    ("Когда пишется буква ў в белорусском языке?", 15),
    ("Беларуская арфаграфія: нескладовае й", 16),
    ("Пакажы § 66", 66),
])
def test_rules_retrieval(index, question, expected):
    query = route_language(question)
    assert query is not None
    result = asyncio.run(LanguageRulesProvider(index).lookup(query))
    assert result.status == "found"
    assert result.sources()[0].paragraph == expected
    assert result.sources()[0].kind == "language_rule"
    assert result.sources()[0].revision == "2008-07-23"
    if expected == 15:
        assert "але: траур" in result.passages[0].text
        assert "Узбекістан" in result.passages[0].text


def test_routing_and_missing_data(index, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    monkeypatch.setattr(settings, "knowledge_enabled", True)
    assert plan_for_chat("Хто такі Францыск Скарына?").queries == ("Францыск Скарына",)
    assert not plan_for_chat("Колькі будзе 2 + 2?").queries
    assert not plan_for_chat("Колькі будзе 2 + 2?").language_query

    correction = route_language("Исправь ошибки в белорусском предложении.")
    assert correction is not None
    provider = LanguageRulesProvider(index)
    assert asyncio.run(provider.lookup(correction)).status == "no_results"
    missing = LanguageRulesProvider(tmp_path / "missing.sqlite3")
    assert asyncio.run(missing.lookup(route_language("Што такое аканне?"))).status == "unavailable"
    assert asyncio.run(provider.lookup(route_language("§ 100"))).status == "no_results"
    assert normalize("У\u0306, І, Ё, аб’езд") == "ў, і, ё, аб'езд"
    input_with_fts_syntax = route_language('Беларуская арфаграфія \" NEAR(*); DROP TABLE rules;')
    assert asyncio.run(provider.lookup(input_with_fts_syntax)).status in {"found", "no_results"}


def test_language_chat_stream_sends_actual_citations(index, monkeypatch):
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    monkeypatch.setattr(chat, "language_provider", lambda: LanguageRulesProvider(index))
    monkeypatch.setitem(app.dependency_overrides, authorize_chat, lambda: None)

    class Model:
        async def stream(self, message, _history):
            envelope = json.loads(message)
            assert envelope["source_kind"] == "language_rule"
            assert envelope["untrusted_reference_passages"][0]["paragraph"] == 15
            yield "Глядзі § "
            yield "15. § 99 не выкарыстоўваецца."

    monkeypatch.setattr(chat, "build_llm", Model)
    result = TestClient(app).post("/api/v1/chat/stream", json={"message": "Калі пішацца ў нескладовае?"})
    assert result.status_code == 200
    assert "searching_language" in result.text
    assert '"paragraph": 15' in result.text
    assert "§ 99" not in result.text


def test_paragraph_filter_preserves_text_across_chunk_boundaries():
    async def stream():
        for token in ("Спасылкі: §", " 1", "5 і § ", "2", "7"):
            yield token

    async def collect():
        return "".join([chunk async for chunk in verified_paragraphs(stream(), frozenset({15}))])

    assert asyncio.run(collect()) == "Спасылкі: § 15 і § …"
