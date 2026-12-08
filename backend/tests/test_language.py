import asyncio
import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from app.api.routes import chat
from app.core.auth import authorize_chat
from app.core.config import settings
from app.knowledge.language import LanguageRulesProvider, _excerpt
from app.knowledge.language_import import import_rules
from app.knowledge.language_output import verified_references
from app.knowledge.language_query import LanguageQuery, normalize, route_language
from app.knowledge.service import plan_for_chat
from app.main import app
from fastapi.testclient import TestClient

SNAPSHOT = Path(__file__).resolve().parents[2] / "knowledge" / "language"
CASES = json.loads(Path(__file__).with_name("language_cases.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    database = tmp_path_factory.mktemp("rules") / "language.sqlite3"
    assert import_rules(SNAPSHOT / "law-420z.txt", SNAPSHOT / "manifest.json", database)
    return database


@pytest.mark.parametrize(("question", "expected", "word"), [
    ("Як правільна пісаць слова траур?", 15, "але: траур"),
    ("Чаму траур, а не траўр?", 15, "але: траур"),
    ("Як правільна: універсітэт ці ўніверсітэт?", 15, "ва ўніверсітэце"),
    ("Як правільна пісаць слова «кансіліум»?", 15, "кансіліум"),
    ("Як правільна пісаць слова «дзьмухавец»?", 18, "дзьмухавец"),
    ("Как правильно написать слово соус по-белорусски?", 15, "соус"),
])
def test_short_spelling_questions_use_normative_examples(index, question, expected, word):
    query = route_language(question)
    assert query and query.exact_words
    result = asyncio.run(LanguageRulesProvider(index).lookup(query))
    assert result.passages[0].source.paragraph == expected
    assert word in result.passages[0].text


@pytest.mark.parametrize("question", [
    "Правер правапіс гэтага слова.",
    "Ці правільна напісана гэтае слова?",
    "Как правильно написать это слово по-белорусски?",
])
def test_spelling_questions_without_a_word_do_not_guess_a_rule(question):
    assert route_language(question) == LanguageQuery((), ())


@pytest.mark.parametrize("question", [
    "Как правильно написать слово кофе по-русски?",
    "Чаму гэта аўтобус, а не цягнік?",
    "Як правільна: падключыць ці адключыць?",
])
def test_spelling_router_leaves_unrelated_questions_alone(question):
    assert route_language(question) is None


def test_full_local_paragraph_uses_the_indexed_body(index):
    query = route_language("Прывядзі § 23 Правілаў беларускай арфаграфіі і пунктуацыі даслоўна.")
    assert query is not None
    result = asyncio.run(LanguageRulesProvider(index).lookup(query, full_paragraph=True))
    with closing(sqlite3.connect(index)) as database:
        body = database.execute("SELECT body FROM rules WHERE number=23").fetchone()[0]
    assert len(body) > 7200
    assert result.passages[0].text == body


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
    ("Пакажы § 66 закона 420-З", 66),
    ("Закон Рэспублікі Беларусь Правілы беларускай арфаграфіі і пунктуацыі назови кратко что в 15 пораграфе", 15),
    ("Что в 15-м параграфе закона № 420-З?", 15),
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
    assert asyncio.run(provider.lookup(route_language("§ 100 закона 420-З"))).status == "no_results"
    assert normalize("У\u0306, І, Ё, аб’езд") == "ў, і, ё, аб'езд"
    input_with_fts_syntax = route_language('Беларуская арфаграфія \" NEAR(*); DROP TABLE rules;')
    assert asyncio.run(provider.lookup(input_with_fts_syntax)).status in {"found", "no_results"}


@pytest.mark.parametrize("case", CASES, ids=[f"case-{i}" for i in range(len(CASES))])
def test_language_control_set(case, index, monkeypatch):
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    monkeypatch.setattr(settings, "knowledge_enabled", True)
    plan = plan_for_chat(case["q"], case.get("previous", ""))
    route = (
        "language" if plan.language_query else
        "clarify" if plan.clarify_document else
        "wikipedia" if plan.queries else "direct"
    )
    assert route == case["route"]
    if plan.language_query:
        result = asyncio.run(LanguageRulesProvider(index).lookup(plan.language_query))
        if case["rules"]:
            assert result.status == "found"
            assert set(case["rules"]) & {source.paragraph for source in result.sources()}
        else:
            assert result.status == "no_results"


def test_corrupt_database_is_unavailable(tmp_path):
    bad = tmp_path / "corrupt.sqlite3"
    bad.write_bytes(b"not a sqlite database")
    provider = LanguageRulesProvider(bad)
    assert asyncio.run(provider.lookup(LanguageQuery((15,), ()))).status == "unavailable"


def test_number_before_paragraph_still_requires_the_right_document(monkeypatch):
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    assert plan_for_chat("Покажи 15-й параграф").clarify_document
    assert not plan_for_chat("Что в 15-м параграфе учебника?").language_query


def test_rank_uses_body_and_keeps_exception_with_rule(index):
    query = route_language("Беларуская арфаграфія: чаму траур, а не траўр?")
    assert query is not None
    result = asyncio.run(LanguageRulesProvider(index).lookup(query))
    assert result.passages[0].source.paragraph == 15
    assert "траур" not in result.passages[0].source.rule_title
    assert "але: траур" in result.passages[0].text
    assert "у сярэдзіне слова пасля галосных" in result.passages[0].text


def test_bounded_excerpt_contains_complete_adjacent_points(index):
    with closing(sqlite3.connect(index)) as database:
        database.row_factory = sqlite3.Row
        paragraph = 64
        body = database.execute("SELECT body FROM rules WHERE number=?", (paragraph,)).fetchone()[0]
        blocks = database.execute(
            "SELECT point, text FROM blocks WHERE paragraph=? ORDER BY ordinal", (paragraph,),
        ).fetchall()
        text = _excerpt(database, paragraph, body, 2400, LanguageQuery((64,), ("цытатах",)))
    assert 0 < len(text) <= 2400
    assert text in body
    lines = text.splitlines()
    start = next(index for index, row in enumerate(blocks) if row["text"] == lines[0])
    stop = start + len(lines)
    assert start == 0 or blocks[start - 1]["point"] != blocks[start]["point"]
    assert stop == len(blocks) or blocks[stop - 1]["point"] != blocks[stop]["point"]


def test_match_does_not_consume_raw_fts_syntax(index):
    query = LanguageQuery((), ('\" OR body:*', "NEAR(суфікс, 4)", "x; DROP TABLE rules"))
    result = asyncio.run(LanguageRulesProvider(index).lookup(query))
    assert result.status == "no_results"
    with closing(sqlite3.connect(index)) as database:
        assert database.execute("SELECT COUNT(*) FROM rules").fetchone() == (66,)


def test_paragraph_clarification_does_not_use_model_or_assistant_history(monkeypatch):
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    monkeypatch.setitem(app.dependency_overrides, authorize_chat, lambda: None)

    def forbidden(*_args):
        pytest.fail("A clarification must not generate or retrieve")

    monkeypatch.setattr(chat, "build_llm", forbidden)
    monkeypatch.setattr(chat, "language_provider", forbidden)
    request = {
        "message": "Покажи § 15",
        "history": [{"role": "assistant", "content": "Закон 420-З"}],
    }
    client = TestClient(app)
    streamed = client.post("/api/v1/chat/stream", json=request)
    assert streamed.status_code == 200
    assert "з якога дакумента" in streamed.text
    assert "event: done" in streamed.text
    assert "searching_language" not in streamed.text
    assert client.post("/api/v1/chat", json=request).json() == {
        "answer": chat.DOCUMENT_CLARIFICATION, "education_status": "not_requested",
    }


def test_language_chat_stream_sends_actual_citations(index, monkeypatch):
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    monkeypatch.setattr(chat, "language_provider", lambda: LanguageRulesProvider(index))
    monkeypatch.setitem(app.dependency_overrides, authorize_chat, lambda: None)

    class Model:
        async def stream(self, message, _history, *, response_language="be"):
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
        return "".join([
            chunk async for chunk in verified_references(stream(), source_count=0, allowed_paragraphs=frozenset({15}))
        ])

    assert asyncio.run(collect()) == "Спасылкі: § 15 і § …"
def test_local_short_paragraph_requests_require_document_context():
    from app.knowledge.language_query import (
        ambiguous_paragraph,
        local_paragraph_question,
        route_language,
    )

    previous = "Што гаворыцца ў § 14 Правілаў беларускай арфаграфіі і пунктуацыі?"
    for number, question in ((15, "Прывядзі § 15 даслоўна"), (16, "Пакажы § 16"), (17, "А што ў § 17?")):
        normalized = local_paragraph_question(question)
        assert ambiguous_paragraph(normalized)
        assert route_language(normalized) is None
        assert route_language(normalized, previous).paragraphs == (number,)
