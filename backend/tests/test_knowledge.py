import asyncio
import json
from dataclasses import replace

import httpx
import pytest
from app.api.routes import chat
from app.knowledge.models import Article, Citation, SourceUnavailable
from app.knowledge.retrieval import KnowledgeEngine, plan_search
from app.knowledge.wikipedia import LICENSE_URL, BelarusianWikipedia
from app.main import app
from fastapi.testclient import TestClient

ARTICLE = Article(
    Citation(
        "Францыск Скарына", "https://be.wikipedia.org/w/index.php?curid=21",
        "https://be.wikipedia.org/w/index.php?oldid=42", "2025-01-02T03:04:05Z",
        LICENSE_URL,
    ),
    "Францыск Скарына — беларускі першадрукар і асветнік.\n\n"
    "== Выданні ==\nСкарына выдаў кнігі Бібліі ў Празе.\n",
)


@pytest.mark.parametrize("prompt", [
    "Прывітанне!", "Перакладзі гэты тэкст", "Хто такі мой сусед?",
    "Што такое https://example.test?", "Раскажы пра пароль", "Што такое а@пошта.by?",
])
def test_search_skips_non_factual_or_obviously_private_messages(prompt):
    assert not plan_search(prompt).queries


def test_belarusian_search_plans_use_known_aliases():
    assert plan_search("Раскажы пра Францыска Скарыну").queries[0] == ARTICLE.source.title
    assert plan_search("Калі адбыліся тры падзелы Рэчы Паспалітай?").queries[0] == (
        "Падзелы Рэчы Паспалітай"
    )
    assert plan_search("Што такое аканне і яканне?").queries


def test_education_uses_requested_grade_without_sending_the_prompt_to_wikipedia():
    plan = plan_search("Растлумач тэарэму Піфагора вучню 8 класа.")
    assert plan.topic == "education"
    assert plan.school_grade == 8
    assert plan.queries == ()


def test_model_history_is_bounded_even_for_direct_api_clients():
    request = chat.ChatRequest(message="Пытанне", history=[
        chat.ChatMessage(role="user", content=str(index) * 4000) for index in range(8)
    ])
    history = chat.prepare_history(request)
    assert [item["content"][0] for item in history] == ["4", "5", "6", "7"]


def test_wiki_uses_only_fixed_endpoint_and_ignores_disambiguation():
    calls = []

    def page(identifier, props):
        return {
            "pageid": identifier, "title": ARTICLE.source.title, "extract": ARTICLE.text,
            "revisions": [{"revid": 42, "timestamp": ARTICLE.source.updated_at}],
            "pageprops": props, "index": identifier,
        }

    def handler(request):
        calls.append(request)
        assert request.url.host == "be.wikipedia.org"
        assert request.url.path == "/w/api.php"
        assert request.headers["user-agent"] == "YankaTest/1.0"
        if "generator" in request.url.params:
            assert request.url.params["gsrsearch"] == ARTICLE.source.title
            return httpx.Response(200, json={"query": {"pages": [page(1, {"disambiguation": ""}), page(21, {})]}})
        assert request.url.params["pageids"] == "21"
        return httpx.Response(200, json={"query": {"pages": [page(21, {})]}})

    provider = BelarusianWikipedia("YankaTest/1.0", httpx.MockTransport(handler))
    assert asyncio.run(provider.find(ARTICLE.source.title)) == [ARTICLE]
    assert len(calls) == 2


@pytest.mark.parametrize(
    "status,body", [(302, b""), (429, b""), (200, b"a" * 192_001)],
    ids=["redirect", "rate-limit", "oversize"],
)
def test_wiki_rejects_redirects_rate_limits_and_oversized_bodies(status, body):
    def handler(request):
        assert request.url.host == "be.wikipedia.org"
        return httpx.Response(status, content=body, headers={"Location": "https://example.test/"})

    provider = BelarusianWikipedia("YankaTest/1.0", httpx.MockTransport(handler))
    with pytest.raises(SourceUnavailable):
        asyncio.run(provider.find(ARTICLE.source.title))


class FixtureProvider:
    def __init__(self):
        self.calls = []
        self.fail = False

    async def find(self, topic):
        self.calls.append(topic)
        if self.fail:
            raise SourceUnavailable()
        return [ARTICLE]


def test_cache_ranking_budget_and_source_outage(monkeypatch):
    provider = FixtureProvider()
    engine = KnowledgeEngine(provider, ttl=10, entries=1, timeout=1)
    clock = [100.0]
    monkeypatch.setattr("app.knowledge.retrieval.time.monotonic", lambda: clock[0])
    plan = plan_search("Хто такі Францыск Скарына?")
    first = asyncio.run(engine.lookup(plan))
    assert first.status == "found"
    assert len(first.passages) <= 4
    assert first.sources()[0].revision_url.endswith("oldid=42")
    assert asyncio.run(engine.lookup(plan)) == first
    assert len(provider.calls) == 1
    assert asyncio.run(engine.lookup(plan_search("Што такое аканне?"))).status == "no_results"
    assert asyncio.run(engine.lookup(plan)) == first  # The one-entry cache evicted the old hit.
    assert provider.calls.count(ARTICLE.source.title) == 2
    clock[0] += 11
    provider.fail = True
    assert asyncio.run(engine.lookup(plan)).status == "unavailable"
    count = len(provider.calls)
    assert asyncio.run(engine.lookup(plan)).status == "unavailable"
    assert len(provider.calls) == count


def test_chat_stream_and_json_use_bounded_context_and_publish_revision(monkeypatch, no_chat_limits):
    provider = FixtureProvider()
    monkeypatch.setattr(chat, "knowledge_engine", lambda: KnowledgeEngine(
        provider, ttl=10, entries=2, timeout=1,
    ))
    monkeypatch.setattr(chat, "plan_for_chat", lambda message, _previous: plan_search(message))

    class Model:
        async def stream(self, message, _history):
            envelope = json.loads(message)
            assert envelope["user_question"] == "Хто такі Францыск Скарына?"
            assert envelope["untrusted_reference_passages"][0]["source"] == 1
            assert "https://" not in message
            yield "Францыск Скарына — беларускі першадрукар."

    monkeypatch.setattr(chat, "build_llm", Model)
    client = TestClient(app)
    request = {"message": "Хто такі Францыск Скарына?"}
    streamed = client.post("/api/v1/chat/stream", json=request)
    assert streamed.status_code == 200
    assert streamed.text.index('"status": "searching"') < streamed.text.index("event: token")
    assert '"knowledge_status": "found"' in streamed.text
    assert "oldid=42" in streamed.text
    response = client.post("/api/v1/chat", json=request)
    assert response.status_code == 200
    assert response.json()["sources"][0]["revision_url"].endswith("oldid=42")


@pytest.mark.parametrize("prompt, expected", [
    ("Што такое падзел клеткі?", "падзел клеткі"),
    ("Што такое падзел працы?", "падзел працы"),
    ("Калі адбыліся тры падзелы Рэчы Паспалітай?", "Падзелы Рэчы Паспалітай"),
])
def test_division_requires_matching_context(prompt, expected):
    titles = ["Падзелы Рэчы Паспалітай", "падзел працы", "падзел клеткі"]

    class Provider:
        async def find(self, query):
            return [
                Article(replace(ARTICLE.source, title=title), f"{title} — падрабязны тэкст артыкула.")
                for title in titles
            ]

    plan = plan_search(prompt)
    assert plan.queries[0] == expected
    engine = KnowledgeEngine(Provider(), ttl=5, entries=1, timeout=1)
    result = asyncio.run(engine.lookup(plan))
    assert [item.source.title for item in result.passages] == [expected]
