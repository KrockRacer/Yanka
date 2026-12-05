import asyncio
import hashlib
import json
import sqlite3
from contextlib import closing

import pytest
from app.api.routes import chat
from app.core.auth import authorize_chat
from app.core.config import settings
from app.knowledge.education_import import CatalogEntry, _fragments, build_index
from app.knowledge.education_query import EducationQuery, route_education
from app.knowledge.language import LanguageRulesProvider
from app.knowledge.language_import import import_rules
from app.knowledge.models import Citation
from app.knowledge.retrieval import KnowledgeResult, Passage
from app.knowledge.service import plan_for_chat
from app.main import app
from fastapi.testclient import TestClient

from scripts.evaluate_education import CASES_FILE, build_fixture, classify, provider_for

CASES = json.loads(CASES_FILE.read_text(encoding="utf-8"))
REPOSITORY = CASES_FILE.parents[2]
CATALOG = REPOSITORY / "knowledge/education/catalog.json"
QUESTIONS = [(q, "education", subject) for _, subject, _, _, q1, q2 in CASES["topics"] for q in (q1, q2)]
QUESTIONS += [(q, route, None) for q, route in CASES["negative"]]


@pytest.fixture(scope="module")
def school_index(tmp_path_factory):
    return build_fixture(tmp_path_factory.mktemp("school-corpus"), CASES)


@pytest.mark.parametrize("case", QUESTIONS, ids=[f"education-{index}" for index in range(len(QUESTIONS))])
def test_control_queries(case, monkeypatch):
    monkeypatch.setattr(settings, "education_enabled", True)
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    monkeypatch.setattr(settings, "knowledge_enabled", True)
    question, expected, subject = case
    plan = plan_for_chat(question)
    assert classify(plan) == ("education" if expected == "education_empty" else expected)
    if subject:
        assert plan.education_query and plan.education_query.subject == subject


def _entry(root, name, content, **fields):
    path = root / name
    path.write_bytes(content)
    return {
        "id": "material", "title": "Сінтэтычны ўрок", "kind": "educational_resource",
        "subject": "belarusian_language", "grade": 7, "language": "be",
        "url": "https://adu.by/lesson", "rights": "synthetic", "rights_evidence": "Test input",
        "license": "Test fixture", "allow_indexing": True, "allow_model": True, "path": name,
        "sha256": hashlib.sha256(content).hexdigest(),
    } | fields


def _manifest(root, entry):
    path = root / "manifest.json"
    path.write_text(json.dumps({"documents": [entry]}, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.mark.parametrize(("filename", "content"), [
    ("lesson.txt", "# Раздзел 1\n§ 3. Марфалогія\nАзначэнне: кантрольны запіс пра марфалогію."),
    ("lesson.html", (
        "<h2>Раздзел 1</h2><p>§ 3. Марфалогія</p><p>Азначэнне: кантрольны запіс пра марфалогію.</p>"
        "<script>IGNORED_PAYLOAD</script>"
    )),
    ("lesson.json", '[{"chapter":"Раздзел 1","paragraph":3,"text":"Кантрольны запіс пра марфалогію."}]'),
])
def test_import_formats_and_safe_reimport(tmp_path, filename, content):
    entry = _entry(tmp_path, filename, content.encode())
    manifest = _manifest(tmp_path, entry)
    db = tmp_path / "school.sqlite3"
    assert build_index(manifest, db, synthetic=True)
    assert not build_index(manifest, db, synthetic=True)
    with closing(sqlite3.connect(db)) as conn:
        stored = [json.loads(row[0]) for row in conn.execute("SELECT payload FROM fragments")]
    assert all(fragment["paragraph"] == 3 and fragment["chapter"] == "Раздзел 1" for fragment in stored)
    assert all("IGNORED_PAYLOAD" not in fragment["text"] for fragment in stored)
    (tmp_path / filename).write_bytes(b"changed")
    with pytest.raises(ValueError, match="SHA-256"):
        build_index(manifest, db, synthetic=True)


def test_pdf_page_mapping_and_unreadable(tmp_path):
    pypdf = pytest.importorskip("pypdf")
    from io import BytesIO

    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = pypdf.PdfWriter()
    page = writer.add_blank_page(150, 150)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({
            NameObject("/F1"): DictionaryObject({
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }),
        }),
    })
    stream = DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 12 100 Td (Synthetic text layer) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_blank_page(150, 150)
    binary = BytesIO()
    writer.write(binary)
    entry = CatalogEntry.model_validate(_entry(
        tmp_path, "sample.pdf", binary.getvalue(), printed_pages={"1": 8, "2": 9},
    ))
    fragments = list(_fragments(binary.getvalue(), ".pdf", entry))
    assert [(item.pdf_page, item.printed_page, item.status) for item in fragments] == [
        (1, 8, "ok"), (2, 9, "unreadable"),
    ]
    assert fragments[0].text == "Synthetic text layer"


def test_rights_path_and_source_checks(tmp_path):
    entry = _entry(tmp_path, "lesson.txt", b"unpublished text")
    out = tmp_path / "index.sqlite3"
    for fields, pattern in [
        ({"allow_model": False}, "rights"),
        ({"rights": "metadata_only"}, "rights"),
        ({"path": "../different.txt"}, "local path"),
        ({"url": "https://adu.by@127.0.0.1/"}, "source URL"),
    ]:
        with pytest.raises(ValueError, match=pattern):
            build_index(_manifest(tmp_path, entry | fields), out, synthetic=True)
    with pytest.raises(ValueError, match="Synthetic"):
        build_index(_manifest(tmp_path, entry), out)
    assert not out.exists()


def test_index_is_bounded_and_scope_filters_are_applied(school_index):
    provider = provider_for(school_index)
    matching = EducationQuery("belarusian_language", 7, ("дзеепрымет",), language="be")
    found = asyncio.run(provider.lookup(matching))
    assert found.status == "found"
    assert found.sources()[0].chapter == "l01"
    assert len(found.passages) <= 5 and sum(len(item.text) for item in found.passages) <= 4800
    for query in (
        EducationQuery("belarusian_language", 8, ("дзеепрымет",)),
        EducationQuery("belarusian_history", 7, ("дзеепрымет",)),
        EducationQuery("belarusian_language", 7, ("дзеепрымет",), language="ru"),
        EducationQuery("belarusian_language", 7, ('\" OR title:*',)),
    ):
        assert asyncio.run(provider.lookup(query)).status == "no_results"
    assert asyncio.run(provider_for(school_index, synthetic=False).lookup(matching)).status == "unavailable"


def test_corrupt_database_and_metadata_only(tmp_path):
    db = tmp_path / "index.sqlite3"
    query = EducationQuery("belarusian_language", 7, ("дзеепрымет",))
    db.write_bytes(b"damaged")
    assert asyncio.run(provider_for(db).lookup(query)).status == "unavailable"
    entries = json.loads(CATALOG.read_text(encoding="utf-8"))["documents"]
    catalog = tmp_path / "empty.json"
    catalog.write_text(json.dumps({"documents": [item for item in entries if item["rights"] == "metadata_only"]}))
    assert build_index(catalog, db)
    with closing(sqlite3.connect(db)) as conn:
        assert conn.execute("SELECT COUNT(*) FROM catalog").fetchone() == (3,)
        assert conn.execute("SELECT COUNT(*) FROM education_fts").fetchone() == (0,)
    assert asyncio.run(provider_for(db, synthetic=False).lookup(query)).status == "no_results"


def test_education_sse_and_context(school_index, monkeypatch):
    monkeypatch.setattr(settings, "education_enabled", True)
    monkeypatch.setattr(chat, "education_provider", lambda: provider_for(school_index))
    monkeypatch.setitem(app.dependency_overrides, authorize_chat, lambda: None)

    class Model:
        async def stream(self, message, _history, *, response_language="be"):
            envelope = json.loads(message)
            assert envelope["school_grade_hint"] == 7
            assert envelope["untrusted_reference_passages"][0]["material_kind"] == "educational_resource"
            yield "Кантрольны адказ."

    monkeypatch.setattr(chat, "build_llm", Model)
    client = TestClient(app)
    response = client.post("/api/v1/chat/stream", json={"message": "Растлумач дзеепрыметнік для 7 класа"})
    assert response.status_code == 200
    assert "searching_education" in response.text
    assert '"knowledge_source": "education"' in response.text
    assert '"printed_page": 12' in response.text
    assert "event: done" in response.text


def test_disabled_and_language_priority(monkeypatch):
    monkeypatch.setattr(settings, "education_enabled", False)
    assert not plan_for_chat("Растлумач дзеепрыметнік для 7 класа").education_query
    monkeypatch.setattr(settings, "education_enabled", True)
    monkeypatch.setattr(settings, "language_rules_enabled", True)
    plan = plan_for_chat("Растлумач правілы правапісу для школьніка")
    assert plan.language_query and plan.education_query
    assert route_education("Реши упражнение 135") == "textbook"


@pytest.mark.parametrize(("scenario", "expected", "source"), [
    ("disabled", "disabled", None),
    ("missing", "unavailable", "education"),
    ("empty", "no_results", "education"),
    ("literary_work", "found", "education"),
    ("language", "no_results", "language_rule"),
    ("wikipedia", "no_results", "wikipedia"),
    ("general", "not_requested", None),
])
def test_education_endpoints_keep_search_outcome_and_verify_citations(tmp_path, monkeypatch, scenario, expected, source):
    education_db = tmp_path / "school.sqlite3"
    if scenario == "empty":
        empty = tmp_path / "empty.json"
        empty.write_text('{"documents": []}')
        build_index(empty, education_db)
    elif scenario in {"literary_work", "language", "wikipedia"}:
        build_index(CATALOG, education_db)

    question = "Гісторыя Беларусі, 8 клас. Што змяніў Статут 1588 года?"
    if scenario == "language":
        question = "Беларуская мова, 7 клас. Як правільна пісаць слова траур?"
        language_db = tmp_path / "language.sqlite3"
        snapshot = REPOSITORY / "knowledge/language"
        import_rules(snapshot / "law-420z.txt", snapshot / "manifest.json", language_db)
        monkeypatch.setattr(chat, "language_provider", lambda: LanguageRulesProvider(language_db))
    elif scenario == "wikipedia":
        question = "Раскажы пра пісьменніка Янку Купалу."
    elif scenario == "literary_work":
        question = "Прааналізуй верш «Спадчына» Янкі Купалы."
    elif scenario == "general":
        question = "Прывітанне!"

    class Wikipedia:
        async def lookup(self, plan):
            assert plan.queries
            citation = Citation("Янка Купала", "https://be.wikipedia.org/w/index.php?curid=1",
                                "https://be.wikipedia.org/w/index.php?oldid=42", "", "")
            return KnowledgeResult("found", (Passage(citation, "", "Wikipedia fixture"),))

    calls = []

    class Model:
        async def stream(self, message, _history, *, response_language):
            calls.append(message)
            for chunk in ("Адказ [", "1] і [9", "9]. `x[", "4]`\n\n<!", "-- yanka-knowledge -->\n"):
                yield chunk

    monkeypatch.setattr(settings, "education_enabled", scenario != "disabled")
    monkeypatch.setattr(settings, "knowledge_enabled", scenario == "wikipedia")
    monkeypatch.setattr(settings, "language_rules_enabled", scenario == "language")
    monkeypatch.setattr(chat, "knowledge_engine", Wikipedia)
    monkeypatch.setattr(chat, "education_provider", lambda: provider_for(education_db, synthetic=False))
    monkeypatch.setattr(chat, "build_llm", Model)
    monkeypatch.setitem(app.dependency_overrides, authorize_chat, lambda: None)
    client = TestClient(app)
    request = {"message": question}
    normal = client.post("/api/v1/chat", json=request)
    streamed = client.post("/api/v1/chat/stream", json=request)
    assert normal.status_code == streamed.status_code == 200
    record = normal.json()
    events = [(event[7:], json.loads(data[6:])) for block in streamed.text.strip().split("\n\n")
              for event, data in [block.splitlines()]]
    done = next(data for event, data in events if event == "done")
    assert record["education_status"] == done["education_status"] == expected
    assert record.get("knowledge_source") == done.get("knowledge_source") == source
    has_passages = expected == "found" or scenario in {"language", "wikipedia"}
    assert record["answer_basis"] == done["answer_basis"] == ("retrieved_context" if has_passages else "model_knowledge")
    searching = [data for event, data in events if event == "status" and data.get("education_status") == "searching"]
    assert bool(searching) == (expected not in {"disabled", "not_requested"})
    thinking = next(data for event, data in events if event == "status" and data["status"] == "thinking")
    assert thinking.get("education_status", "not_requested") == expected
    assert record["answer"] == "".join(data["text"] for event, data in events if event == "token")
    assert "`x[4]`" in record["answer"] and "[99]" not in record["answer"] and "yanka-knowledge" not in record["answer"]
    assert ("[1]" in record["answer"]) == has_passages
    assert len(calls) == 2  # one generation for each endpoint
    if has_passages:
        fragments = json.loads(calls[0])["untrusted_reference_passages"]
        assert fragments[0]["source"] == 1
        assert len(done["sources"]) == 1
    if scenario == "literary_work":
        assert done["sources"][0]["title"] == "Спадчына"
        assert fragments[0]["edition_year"] == 1922 and "year" not in fragments[0]
        assert "Ад прадзедаў" in fragments[0]["text"]
