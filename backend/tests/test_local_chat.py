from dataclasses import replace

import pytest
from app.api.routes import local_chat
from app.knowledge.grounded import NO_EVIDENCE
from app.knowledge.models import Citation
from app.knowledge.retrieval import KnowledgeResult, Passage, SearchPlan
from app.providers.errors import LLM_UNAVAILABLE, LLMError
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def local_client(monkeypatch):
    app = FastAPI()
    app.include_router(local_chat.router)
    monkeypatch.setattr(local_chat.settings, "app_env", "development")
    monkeypatch.setattr(local_chat.settings, "local_llm_enabled", True)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 35000)) as client:
        yield client


URL = "/experimental/local/chat/stream"


class Provider:
    async def stream(self, payload, history, *, response_language, adapted=False):
        assert "user_question" in payload
        if adapted:
            yield "Профіль адаптацыі"
            return
        if not history:
            yield "Прывітанне!"
        else:
            yield history[-1]["content"]

    async def select_evidence(self, question, candidates, *, verify=False):
        return candidates[0]["id"]


def test_local_features_are_bound_to_development_loopback(local_client, monkeypatch):
    assert local_client.post(URL, json={"message": "Test"}, headers={"Origin": "https://example.test"}).status_code == 404
    assert local_client.post(URL, json={"message": "Test"}, headers={"Host": "example.test"}).status_code == 404
    monkeypatch.setattr(local_chat.settings, "app_env", "production")
    assert local_client.post(URL, json={"message": "Test"}).status_code == 404


def test_adapted_profile_requires_a_separate_flag(local_client, monkeypatch):
    monkeypatch.setattr(local_chat.settings, "local_llm_adapted_enabled", False)
    request = {"message": "Прывітанне!"}
    assert local_client.post(URL + "?profile=adapted", json=request).status_code == 404
    monkeypatch.setattr(local_chat.settings, "local_llm_adapted_enabled", True)
    monkeypatch.setattr(local_chat, "build_local_llm", Provider)
    result = local_client.post(URL + "?profile=adapted", json=request)
    assert "Профіль адаптацыі" in result.text and '"model_profile": "adapted"' in result.text
    assert "Прывітанне!" in local_client.post(URL + "?profile=base", json=request).text


def test_rejects_large_body_and_wrong_content_type(local_client):
    assert local_client.post(URL, content="{}").status_code == 415
    response = local_client.post(
        URL, content=b"x" * (local_chat.MAX_BODY + 1), headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_local_stream_uses_request_history(local_client, monkeypatch):
    monkeypatch.setattr(local_chat, "_chat_plan", lambda *_: SearchPlan(()))
    monkeypatch.setattr(local_chat, "build_local_llm", Provider)
    response = local_client.post(URL, json={
        "message": "Працягні", "history": [{"role": "user", "content": "Мая гісторыя"}],
    })
    assert response.status_code == 200 and "text/event-stream" in response.headers["content-type"]
    assert 'Мая гісторыя' in response.text and '"answer_mode": "generated"' in response.text
    assert '"provider": "local"' in response.text


def test_experimental_done_exposes_only_used_server_sources(local_client, monkeypatch):
    monkeypatch.setattr(local_chat, "_chat_plan", lambda *_: SearchPlan(("topic",)))
    source = Citation("Article", "https://example.test/1", "https://example.test/2", "2026-01-01", "")
    second = replace(source, title="Unused", url="https://example.test/unused")

    async def lookup(_plan):
        return KnowledgeResult("found", (
            Passage(source, "", "Першы факт звестак. Другі факт."),
            Passage(second, "", "Альтэрнатыўны факт."),
        ))

    monkeypatch.setattr(local_chat, "_lookup_knowledge", lookup)
    monkeypatch.setattr(local_chat, "build_local_llm", Provider)
    response = local_client.post(URL, json={"message": "Першы факт звестак?"})
    assert "Першы факт звестак. Другі факт. [1]" in response.text
    assert '"found_source_count": 2' in response.text
    assert "https://example.test/unused" not in response.text


def test_unavailable_model_returns_sse_error_without_fallback(local_client, monkeypatch):
    monkeypatch.setattr(local_chat, "_chat_plan", lambda *_: SearchPlan(()))

    def fail():
        raise LLMError(LLM_UNAVAILABLE, reason="secret diagnostic")

    monkeypatch.setattr(local_chat, "build_local_llm", fail)
    response = local_client.post(URL, json={"message": "Прывітанне"})
    assert '"code": "llm_unavailable"' in response.text
    assert 'secret diagnostic' not in response.text and 'event: done' not in response.text


def test_local_no_evidence_is_localized(local_client):
    response = local_client.post(URL + "?locale=en", json={"message": "Who wrote the unknown text?"})
    assert local_chat.NO_EVIDENCE_TEXT["en"] in response.text
    assert NO_EVIDENCE not in response.text


def test_heritage_word_is_distinct_from_the_poem(local_client, monkeypatch):
    response = local_client.post(URL, json={"message": "Что такое спадчына"})
    assert "heritage_clarification" in response.text and "верш Янкі Купалы" in response.text
    choice = local_client.post(URL, json={"message": "значение слова", "history": [
        {"role": "assistant", "content": local_chat.LOCAL_REPLIES["heritage_clarification"]["be"]},
    ]})
    assert "heritage_definition" in choice.text

    monkeypatch.setattr(local_chat.settings, "education_enabled", True)
    poem = Citation("Спадчына", "https://example.test/1", "https://example.test/2", "1922", "",
                    kind="literary_work", subject="belarusian_literature")

    async def lookup(plan):
        assert plan.education_query and plan.education_query.subject == "belarusian_literature"
        assert plan.education_query.terms == ("спадчын",)
        return KnowledgeResult("found", (Passage(poem, "", "Ад прадзедаў спакон вякоў"),), "education", "found")

    monkeypatch.setattr(local_chat, "_lookup_knowledge", lookup)
    quoted = local_client.post(URL, json={"message": "Прывядзі першую страфу верша «Спадчына»."})
    assert "Ад прадзедаў спакон вякоў [1]" in quoted.text and '"education_status": "found"' in quoted.text


def test_current_minister_requires_current_evidence(local_client, monkeypatch):
    monkeypatch.setattr(local_chat, "build_local_llm", lambda: pytest.fail("No generator expected"))
    response = local_client.post(URL + "?locale=ru", json={"message": "Кто министр образования РБ"})
    assert "current_source_required" in response.text and "официального источника" in response.text


def test_repetition_is_an_explicit_incomplete_stream(local_client, monkeypatch):
    from app.providers.errors import LLM_REPETITION

    class Repeats:
        async def stream(self, *args, **kwargs):
            yield "Пачатак"
            raise LLMError(LLM_REPETITION)

    monkeypatch.setattr(local_chat, "build_local_llm", Repeats)
    response = local_client.post(URL, json={"message": "Прывітанне!"})
    assert "Пачатак" in response.text and 'event: error' in response.text
    assert "Адказ перапынены" in response.text and 'event: done' not in response.text
