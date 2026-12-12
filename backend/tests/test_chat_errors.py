import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import app.api.routes.chat as chat_module
import pytest
from app.core.config import settings
from app.main import app
from app.providers.errors import (
    LLM_TIMEOUT,
    LLM_UNAVAILABLE,
    MODEL_UNAVAILABLE,
    PROVIDER_AUTH_ERROR,
    PROVIDER_REQUEST_ERROR,
    QUOTA_EXCEEDED,
    LLMError,
    message_for,
)
from app.providers.gemini import GeminiProvider
from app.providers.llm import CircuitBreaker, GeminiLLM
from fastapi.testclient import TestClient
from google.genai import errors

client = TestClient(app)


pytestmark = pytest.mark.usefixtures("no_chat_limits")


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeProvider:
    def __init__(
        self,
        model: str = "fake",
        chunks: tuple[str, ...] = (),
        error: LLMError | None = None,
        error_after: int | None = None,
    ) -> None:
        self.model = model
        self.chunks = list(chunks)
        self.error = error
        self.error_after = error_after
        self.calls = 0
        self.closed = False

    async def stream(self, message, history=None):
        self.calls += 1

        try:
            if self.error is not None and self.error_after is None:
                raise self.error

            limit = (
                self.error_after
                if self.error_after is not None
                else len(self.chunks)
            )

            for index, chunk in enumerate(self.chunks):
                if index >= limit:
                    raise self.error
                yield chunk

            if self.error is not None and self.error_after is not None:
                raise self.error
        finally:
            self.closed = True


class HangingProvider:
    def __init__(self, model: str = "hanging") -> None:
        self.model = model
        self.closed = False

    async def stream(self, message, history=None):
        try:
            await asyncio.sleep(5)
            yield "late"
        finally:
            self.closed = True


class FakeChunk:
    def __init__(self, text: str | None) -> None:
        self.text = text


def chunked(*texts: str | None):
    async def generate():
        for text in texts:
            yield FakeChunk(text)

    return generate()


class FakeModels:
    def __init__(self, responses: list) -> None:
        self.responses = responses
        self.calls: list[dict] = []

    async def generate_content_stream(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        result = self.responses.pop(0)

        if isinstance(result, Exception):
            raise result

        return result


def install_fake_client(monkeypatch, models: FakeModels) -> None:
    fake_client = SimpleNamespace(aio=SimpleNamespace(models=models))

    def client_factory(*, api_key, http_options):
        assert http_options.retry_options.attempts == 1
        return fake_client

    monkeypatch.setattr("app.providers.gemini.genai.Client", client_factory)


def make_llm(
    primary,
    fallback,
    breaker: CircuitBreaker | None = None,
    budget: float = 5.0,
) -> GeminiLLM:
    return GeminiLLM(
        primary,
        fallback,
        breaker or CircuitBreaker(threshold=99, window_seconds=60),
        first_token_budget_seconds=budget,
        retry_pause_max_seconds=0,
    )


def collect(stream) -> list[str]:
    async def run() -> list[str]:
        return [chunk async for chunk in stream]

    return asyncio.run(run())


def collect_until_error(stream) -> tuple[list[str], LLMError]:
    chunks: list[str] = []

    async def run() -> None:
        async for chunk in stream:
            chunks.append(chunk)

    with pytest.raises(LLMError) as info:
        asyncio.run(run())

    return chunks, info.value


OVERLOADED = LLMError(
    LLM_UNAVAILABLE,
    transient=True,
    breaker_failure=True,
    reason="provider 503 UNAVAILABLE",
)


def test_falls_back_after_primary_retry() -> None:
    primary = FakeProvider("primary", error=OVERLOADED)
    fallback = FakeProvider("fallback", chunks=("fallback answer",))
    llm = make_llm(primary, fallback)

    assert collect(llm.stream("ping")) == ["fallback answer"]
    assert primary.calls == 2
    assert fallback.calls == 1


def test_fails_without_fallback_after_retry() -> None:
    primary = FakeProvider("primary", error=OVERLOADED)
    llm = make_llm(primary, None)

    with pytest.raises(LLMError) as info:
        collect(llm.stream("ping"))

    assert info.value.code == LLM_UNAVAILABLE
    assert primary.calls == 2


def test_quota_exceeded_on_both_models() -> None:
    primary = FakeProvider(
        "primary",
        error=LLMError(
            QUOTA_EXCEEDED,
            transient=True,
            breaker_failure=True,
        ),
    )
    fallback = FakeProvider(
        "fallback",
        error=LLMError(QUOTA_EXCEEDED, transient=True, breaker_failure=True),
    )
    llm = make_llm(primary, fallback)

    with pytest.raises(LLMError) as info:
        collect(llm.stream("ping"))

    assert info.value.code == QUOTA_EXCEEDED
    assert fallback.calls == 1


def test_model_not_found_falls_back_to_secondary_model() -> None:
    primary = FakeProvider(
        "primary",
        error=LLMError(MODEL_UNAVAILABLE),
    )
    fallback = FakeProvider("fallback", chunks=("fallback answer",))
    llm = make_llm(primary, fallback)

    assert collect(llm.stream("ping")) == ["fallback answer"]
    assert primary.calls == 1
    assert fallback.calls == 1


def test_model_not_found_on_both_models_reports_model_unavailable() -> None:
    primary = FakeProvider(
        "primary",
        error=LLMError(MODEL_UNAVAILABLE),
    )
    fallback = FakeProvider(
        "fallback",
        error=LLMError(MODEL_UNAVAILABLE),
    )
    llm = make_llm(primary, fallback)

    with pytest.raises(LLMError) as info:
        collect(llm.stream("ping"))

    assert info.value.code == MODEL_UNAVAILABLE
    assert primary.calls == 1
    assert fallback.calls == 1


def test_first_token_timeout_uses_fallback() -> None:
    primary = HangingProvider()
    fallback = FakeProvider("fallback", chunks=("ok",))
    llm = make_llm(primary, fallback, budget=0.05)

    assert collect(llm.stream("ping")) == ["ok"]
    assert fallback.calls == 1
    assert primary.closed


def test_mid_stream_error_is_not_retried_nor_switched() -> None:
    primary = FakeProvider(
        "primary",
        chunks=("part",),
        error=OVERLOADED,
        error_after=1,
    )
    fallback = FakeProvider("fallback", chunks=("must not appear",))
    llm = make_llm(primary, fallback)

    chunks, error = collect_until_error(llm.stream("ping"))

    assert chunks == ["part"]
    assert error.code == LLM_UNAVAILABLE
    assert fallback.calls == 0


def test_breaker_skips_primary_until_window_passes() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(threshold=2, window_seconds=60, clock=clock)
    primary = FakeProvider("primary", error=OVERLOADED)
    fallback = FakeProvider("fallback", chunks=("ok",))
    llm = make_llm(primary, fallback, breaker)

    assert collect(llm.stream("ping")) == ["ok"]
    assert primary.calls == 2

    assert collect(llm.stream("ping")) == ["ok"]
    assert primary.calls == 2

    clock.advance(61)

    assert collect(llm.stream("ping")) == ["ok"]
    assert primary.calls == 4


def test_network_error_does_not_open_breaker() -> None:
    breaker = CircuitBreaker(threshold=1, window_seconds=60)
    primary = FakeProvider(
        "primary",
        error=LLMError(LLM_UNAVAILABLE, transient=True),
    )
    fallback = FakeProvider("fallback", chunks=("ok",))
    llm = make_llm(primary, fallback, breaker)

    assert collect(llm.stream("ping")) == ["ok"]
    assert breaker.allow_primary()


def test_circuit_breaker_opens_and_recovers() -> None:
    clock = FakeClock()
    breaker = CircuitBreaker(threshold=2, window_seconds=60, clock=clock)

    assert breaker.allow_primary()
    assert breaker.record_failure() is False
    assert breaker.record_failure() is True
    assert not breaker.allow_primary()

    clock.advance(59)
    assert not breaker.allow_primary()

    clock.advance(2)
    assert breaker.allow_primary()


def test_provider_retries_without_thinking_level(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    models = FakeModels(
        [
            errors.APIError(
                400,
                {"error": {"message": "thinking_level is not supported"}},
            ),
            chunked("Привет"),
        ]
    )
    install_fake_client(monkeypatch, models)
    hook = AsyncMock()
    provider = GeminiProvider("gemini-test", hook)

    assert collect(provider.stream("ping")) == ["Привет"]
    assert hook.await_count == 2
    assert len(models.calls) == 2
    assert models.calls[0]["config"].thinking_config is not None
    assert models.calls[1]["config"].thinking_config is None


def test_provider_does_not_retry_other_400_errors(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    models = FakeModels(
        [errors.APIError(400, {"error": {"message": "bad request"}})]
    )
    install_fake_client(monkeypatch, models)
    provider = GeminiProvider("gemini-test")

    with pytest.raises(LLMError) as info:
        collect(provider.stream("ping"))

    assert info.value.code == PROVIDER_REQUEST_ERROR
    assert info.value.http_status == 502
    assert len(models.calls) == 1


def test_provider_maps_http_errors(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")

    cases = [
        (503, LLM_UNAVAILABLE),
        (429, QUOTA_EXCEEDED),
        (404, MODEL_UNAVAILABLE),
    ]

    for http_code, expected in cases:
        models = FakeModels(
            [errors.APIError(http_code, {"error": {"message": "boom"}})]
        )
        install_fake_client(monkeypatch, models)
        provider = GeminiProvider("gemini-test")

        with pytest.raises(LLMError) as info:
            collect(provider.stream("ping"))

        assert info.value.code == expected

        if expected == MODEL_UNAVAILABLE:
            assert not info.value.transient
            assert not info.value.breaker_failure


def test_provider_reports_empty_response(monkeypatch) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    models = FakeModels([chunked(None)])
    install_fake_client(monkeypatch, models)
    provider = GeminiProvider("gemini-test")

    with pytest.raises(LLMError) as info:
        collect(provider.stream("ping"))

    assert info.value.code == LLM_UNAVAILABLE


class StreamingLLM:
    def __init__(self, *chunks: str) -> None:
        self.chunks = chunks

    async def stream(self, message, history=None):
        for chunk in self.chunks:
            yield chunk


class FailingLLM:
    def __init__(self, error: LLMError) -> None:
        self.error = error

    async def stream(self, message, history=None):
        raise self.error
        yield ""  # pragma: no cover


class PartialLLM:
    def __init__(self, error: LLMError) -> None:
        self.error = error

    async def stream(self, message, history=None):
        yield "part"
        raise self.error


class HangingLLM:
    async def stream(self, message, history=None):
        await asyncio.sleep(5)
        yield "late"


class SlowFirstTokenLLM:
    def __init__(self, delay: float) -> None:
        self.delay = delay

    async def stream(self, message, history=None):
        await asyncio.sleep(self.delay)
        yield "ok"


class SlowSecondChunkLLM:
    async def stream(self, message, history=None):
        yield "a"
        await asyncio.sleep(0.3)
        yield "b"


def test_stream_returns_tokens_and_done(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: StreamingLLM("Hel", "lo"),
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert 'event: token\ndata: {"text": "Hel"}' in response.text
    assert 'event: token\ndata: {"text": "lo"}' in response.text
    assert 'event: done\ndata: {"status": "ok"}' in response.text
    assert "event: model" not in response.text
    assert "event: error" not in response.text


def test_stream_starts_with_status_event(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: StreamingLLM("x"),
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert response.text.startswith(
        'event: status\ndata: {"status": "thinking"}'
    )


def test_ping_is_sent_while_waiting_for_first_token(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_ping_interval_seconds", 0.05)
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: SlowFirstTokenLLM(0.3),
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert "event: ping" in response.text
    assert response.text.index("event: ping") < response.text.index("event: token")
    assert 'event: done\ndata: {"status": "ok"}' in response.text


def test_no_ping_after_first_token(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_ping_interval_seconds", 0.05)
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: SlowSecondChunkLLM(),
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert "event: ping" not in response.text
    assert 'event: token\ndata: {"text": "a"}' in response.text
    assert 'event: token\ndata: {"text": "b"}' in response.text


def test_non_stream_returns_only_answer(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: StreamingLLM("answer"),
    )

    response = client.post("/api/v1/chat", json={"message": "ping"})

    assert response.status_code == 200
    assert response.json() == {"answer": "answer"}


def test_stream_error_event_has_code(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: FailingLLM(OVERLOADED),
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert response.status_code == 200
    assert "event: error" in response.text
    assert '"code": "llm_unavailable"' in response.text
    assert "event: done" not in response.text


def test_stream_keeps_partial_text_on_error(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: PartialLLM(OVERLOADED),
    )

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert 'event: token\ndata: {"text": "part"}' in response.text
    assert "event: error" in response.text
    assert "event: done" not in response.text


def test_non_stream_quota_error_has_retry_after(monkeypatch) -> None:
    error = LLMError(QUOTA_EXCEEDED, transient=True, breaker_failure=True)
    monkeypatch.setattr(chat_module, "build_llm", lambda: FailingLLM(error))

    response = client.post("/api/v1/chat", json={"message": "ping"})

    assert response.status_code == 429
    assert response.json() == {
        "code": QUOTA_EXCEEDED,
        "message": message_for(QUOTA_EXCEEDED),
    }
    assert response.headers["retry-after"] == str(
        int(settings.llm_breaker_window_seconds)
    )


def test_non_stream_model_error_has_no_retry_after(monkeypatch) -> None:
    error = LLMError(MODEL_UNAVAILABLE)
    monkeypatch.setattr(chat_module, "build_llm", lambda: FailingLLM(error))

    response = client.post("/api/v1/chat", json={"message": "ping"})

    assert response.status_code == 503
    assert response.json() == {
        "code": MODEL_UNAVAILABLE,
        "message": message_for(MODEL_UNAVAILABLE),
    }
    assert "retry-after" not in response.headers


def test_stream_timeout_returns_error_event(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.05)
    monkeypatch.setattr(chat_module, "build_llm", lambda: HangingLLM())

    response = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert f'"code": "{LLM_TIMEOUT}"' in response.text
    assert "event: done" not in response.text


def test_non_stream_timeout_returns_504(monkeypatch) -> None:
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.05)
    monkeypatch.setattr(chat_module, "build_llm", lambda: HangingLLM())

    response = client.post("/api/v1/chat", json={"message": "ping"})

    assert response.status_code == 504
    assert response.json() == {
        "code": LLM_TIMEOUT,
        "message": message_for(LLM_TIMEOUT),
    }


def test_build_llm_failure_returns_503(monkeypatch) -> None:
    def failing_build():
        raise LLMError(LLM_UNAVAILABLE, reason="GEMINI_API_KEY is not configured")

    monkeypatch.setattr(chat_module, "build_llm", failing_build)

    response = client.post("/api/v1/chat", json={"message": "ping"})

    assert response.status_code == 503
    assert response.json()["code"] == LLM_UNAVAILABLE


def test_blank_message_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(
        chat_module,
        "build_llm",
        lambda: StreamingLLM("unused"),
    )

    for path in ("/api/v1/chat", "/api/v1/chat/stream"):
        response = client.post(path, json={"message": "   "})
        assert response.status_code == 422


@pytest.mark.parametrize(
    ("status", "code", "attempts"),
    [
        (400, PROVIDER_REQUEST_ERROR, ["primary"]),
        (401, PROVIDER_AUTH_ERROR, ["primary"]),
        (403, PROVIDER_AUTH_ERROR, ["primary"]),
        (404, MODEL_UNAVAILABLE, ["primary", "fallback"]),
        (429, QUOTA_EXCEEDED, ["primary", "primary", "fallback"]),
        (503, LLM_UNAVAILABLE, ["primary", "primary", "fallback"]),
    ],
)
def test_provider_budget_counts_attempts(monkeypatch, status, code, attempts) -> None:
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    models = FakeModels([
        errors.APIError(status, {"error": {"message": "private provider detail"}})
        for _ in attempts
    ])
    install_fake_client(monkeypatch, models)
    llm = make_llm(GeminiProvider("primary"), GeminiProvider("fallback"))
    hook = AsyncMock()
    llm.set_provider_call_hook(hook)
    with pytest.raises(LLMError) as info:
        collect(llm.stream("ping"))
    assert info.value.code == code
    assert "private" not in info.value.message
    assert [call["model"] for call in models.calls] == attempts
    assert hook.await_count == len(attempts)


def test_api_key_rejected_with_400_is_an_auth_error() -> None:
    exc = errors.APIError(400, {"error": {"details": [{"reason": "API_KEY_INVALID"}]}})
    assert GeminiProvider._llm_error(exc).code == PROVIDER_AUTH_ERROR
