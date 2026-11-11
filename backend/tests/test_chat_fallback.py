from collections.abc import AsyncIterator

import app.api.routes.chat as chat_module
import pytest
from app.core.auth import authorize_chat
from app.main import app
from app.providers.base import BaseAIProvider
from fastapi.testclient import TestClient


class FailingProvider(BaseAIProvider):
    name = "gemini"

    async def generate(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        raise RuntimeError("location is not supported")

    async def generate_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        raise RuntimeError("location is not supported")
        yield ""  # pragma: no cover


class GoodProvider(BaseAIProvider):
    name = "mistral"

    async def generate(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        self.last_used_model = "fake-mistral"
        return "fallback answer"

    async def generate_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        self.last_used_model = "fake-mistral"
        yield "fallback "
        yield "answer"


class PartialProvider(BaseAIProvider):
    name = "gemini"

    async def generate(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        raise RuntimeError("unexpected non-stream call")

    async def generate_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        yield "partial"
        raise RuntimeError("stream interrupted")


class UnusedProvider(BaseAIProvider):
    name = "mistral"

    async def generate(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        return "must not appear"

    async def generate_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        yield "must not appear"


client = TestClient(app)


@pytest.fixture(autouse=True)
def authenticated_chat_requests():
    app.dependency_overrides[authorize_chat] = lambda: "test-user"
    yield
    app.dependency_overrides.pop(authorize_chat, None)


def test_stream_falls_back_to_second_provider(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_providers",
        lambda: [FailingProvider(), GoodProvider()],
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert response.status_code == 200
    assert 'event: token\ndata: {"text": "fallback "}' in response.text
    assert 'event: token\ndata: {"text": "answer"}' in response.text
    assert 'event: model\ndata: {"model": "fake-mistral"}' in response.text
    assert 'event: done\ndata: {"status": "ok"}' in response.text
    assert "event: error" not in response.text


def test_stream_does_not_fall_back_after_partial_answer(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_providers",
        lambda: [PartialProvider(), UnusedProvider()],
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert response.status_code == 200
    assert 'event: token\ndata: {"text": "partial"}' in response.text
    assert "must not appear" not in response.text
    assert "event: error" in response.text


def test_non_stream_falls_back_to_second_provider(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_providers",
        lambda: [FailingProvider(), GoodProvider()],
    )

    response = client.post("/api/v1/chat", json={"message": "ping"})

    assert response.status_code == 200
    assert response.json() == {
        "provider": "mistral",
        "model": "fake-mistral",
        "answer": "fallback answer",
    }


def test_stream_returns_503_when_no_providers_are_configured(monkeypatch) -> None:
    def no_providers() -> list[BaseAIProvider]:
        raise RuntimeError("no providers")

    monkeypatch.setattr(chat_module, "build_providers", no_providers)

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert response.status_code == 503
