import asyncio
import logging

import app.api.routes.chat as chat_module
import app.core.auth as auth_module
import pytest
from app.core.auth import (
    AuthenticatedUser,
    ChatLimitError,
    authorize_chat,
    get_limit_store,
)
from app.core.config import settings
from app.main import app
from app.providers.errors import LLM_UNAVAILABLE, LLMError
from app.providers.llm import CircuitBreaker, GeminiLLM
from fastapi.testclient import TestClient
from starlette.requests import Request

GUEST = True
USER = False


class FailingLLM:
    async def stream(self, message, history=None):
        raise LLMError(LLM_UNAVAILABLE, reason="test failure")
        yield ""  # pragma: no cover


class StreamingLLM:
    def __init__(self, *chunks: str) -> None:
        self.chunks = chunks

    async def stream(self, message, history=None):
        for chunk in self.chunks:
            yield chunk


class HookLLM:
    def __init__(self) -> None:
        self.hook = None

    def set_provider_call_hook(self, hook) -> None:
        self.hook = hook

    async def stream(self, message, history=None):
        if self.hook is not None:
            await self.hook()
        yield "hello"


class HookProvider:
    def __init__(self, model: str, *, chunks=(), error=None) -> None:
        self.model = model
        self.chunks = chunks
        self.error = error
        self.hook = None

    def set_provider_call_hook(self, hook) -> None:
        self.hook = hook

    async def stream(self, message, history=None):
        if self.hook is not None:
            await self.hook()
        if self.error is not None:
            raise self.error
        for chunk in self.chunks:
            yield chunk


@pytest.fixture(autouse=True)
def limit_environment(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "guest_db_path", str(tmp_path / "limits.sqlite3"))
    monkeypatch.setattr(settings, "rate_limit_salt", "test-salt")
    monkeypatch.setattr(settings, "daily_reset_tz", "Europe/Minsk")
    monkeypatch.setattr(settings, "chat_kill_switch", False)
    monkeypatch.setattr(settings, "kill_switch_file", "")
    monkeypatch.setattr(settings, "chat_rate_limit_window_seconds", 60)
    monkeypatch.setattr(settings, "guest_message_limit", 7)
    monkeypatch.setattr(settings, "guest_rate_per_minute", 100)
    monkeypatch.setattr(settings, "user_rate_per_minute", 100)
    monkeypatch.setattr(settings, "guest_ip_rate_per_minute", 100)
    monkeypatch.setattr(settings, "user_ip_rate_per_minute", 100)
    monkeypatch.setattr(settings, "user_daily_limit", 150)
    monkeypatch.setattr(settings, "guest_ip_daily_limit", 30)
    monkeypatch.setattr(settings, "global_daily_limit", 1500)
    monkeypatch.setattr(auth_module, "_limit_store", None)
    monkeypatch.setattr(auth_module, "_minute_limiters", {})
    monkeypatch.setattr(auth_module, "_active_uids", set())
    yield
    app.dependency_overrides.pop(auth_module.verify_firebase_id_token, None)


def make_request(ip: str = "10.0.0.1", headers: list | None = None) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/chat",
            "headers": headers or [],
            "client": (ip, 12345),
        }
    )


async def authorize(
    uid: str,
    is_guest: bool,
    ip: str = "10.0.0.1",
    headers: list | None = None,
):
    return await authorize_chat(
        make_request(ip, headers),
        AuthenticatedUser(uid=uid, is_guest=is_guest),
    )


def run_allow(uid: str, is_guest: bool, ip: str = "10.0.0.1"):
    access = asyncio.run(authorize(uid, is_guest, ip))
    access.release()
    return access


def test_guest_gets_seven_messages_then_guest_limit() -> None:
    for _ in range(7):
        run_allow("guest-7", GUEST)

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("guest-7", GUEST))

    assert info.value.code == "guest_limit"
    assert info.value.http_status == 403
    assert info.value.retry_after is None
    assert asyncio.run(get_limit_store().guest_usage("guest-7")) == 7


def test_registered_user_is_not_limited_by_guest_quota(monkeypatch) -> None:
    monkeypatch.setattr(settings, "guest_message_limit", 0)

    run_allow("user-1", USER)

    assert asyncio.run(get_limit_store().guest_usage("user-1")) == 0


def test_guest_minute_limit(monkeypatch) -> None:
    monkeypatch.setattr(settings, "guest_rate_per_minute", 1)

    run_allow("guest-minute", GUEST)

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("guest-minute", GUEST))

    assert info.value.code == "rate_limited"
    assert info.value.http_status == 429
    assert info.value.retry_after is not None
    assert 1 <= info.value.retry_after <= 60


def test_user_minute_limit(monkeypatch) -> None:
    monkeypatch.setattr(settings, "user_rate_per_minute", 1)

    run_allow("user-minute", USER)

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("user-minute", USER))

    assert info.value.code == "rate_limited"
    assert info.value.http_status == 429


def test_user_daily_limit(monkeypatch) -> None:
    monkeypatch.setattr(settings, "user_daily_limit", 1)

    run_allow("user-daily", USER)

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("user-daily", USER))

    assert info.value.code == "daily_limit_reached"
    assert info.value.http_status == 429
    assert info.value.retry_after is not None
    assert info.value.retry_after > 0


def test_guest_ip_daily_limit_shared_between_guests(monkeypatch) -> None:
    monkeypatch.setattr(settings, "guest_message_limit", 100)
    monkeypatch.setattr(settings, "guest_ip_daily_limit", 2)

    run_allow("guest-ip-a", GUEST, ip="10.0.0.5")
    run_allow("guest-ip-b", GUEST, ip="10.0.0.5")

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("guest-ip-c", GUEST, ip="10.0.0.5"))

    assert info.value.code == "guest_ip_limit"
    assert info.value.http_status == 429
    assert info.value.retry_after is not None


def test_provider_call_limit_is_returned_as_sse_error(monkeypatch) -> None:
    monkeypatch.setattr(settings, "global_daily_limit", 1)
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: (
        AuthenticatedUser(uid="guest-provider-limit", is_guest=True)
    )
    monkeypatch.setattr(chat_module, "build_llm", lambda: HookLLM())
    client = TestClient(app)

    first = client.post("/api/v1/chat/stream", json={"message": "ping"})
    second = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert first.status_code == 200
    assert "event: token" in first.text
    assert second.status_code == 200
    assert '"code": "daily_capacity_reached"' in second.text
    assert '"retry_after":' in second.text
    store = get_limit_store()
    assert asyncio.run(store.provider_calls()) == 1
    assert asyncio.run(store.guest_usage("guest-provider-limit")) == 1


def test_provider_calls_count_retries_and_fallback() -> None:
    store = get_limit_store()
    asyncio.run(store.initialize())
    async def hook() -> None:
        await store.reserve_provider_call(10)

    primary = HookProvider(
        "primary",
        error=LLMError(
            LLM_UNAVAILABLE,
            transient=True,
            breaker_failure=True,
        ),
    )
    fallback = HookProvider("fallback", chunks=("ok",))
    llm = GeminiLLM(
        primary,
        fallback,
        CircuitBreaker(threshold=100, window_seconds=60),
        first_token_budget_seconds=1,
        retry_pause_max_seconds=0,
    )
    llm.set_provider_call_hook(hook)

    async def collect() -> list[str]:
        return [chunk async for chunk in llm.stream("ping")]

    assert asyncio.run(collect()) == ["ok"]
    assert asyncio.run(store.provider_calls()) == 3


def test_concurrent_request_and_slot_release() -> None:
    async def run() -> None:
        first = await authorize("guest-slot", GUEST)

        with pytest.raises(ChatLimitError) as info:
            await authorize("guest-slot", GUEST)
        assert info.value.code == "concurrent_request"
        assert info.value.http_status == 429

        first.release()
        next_access = await authorize("guest-slot", GUEST)
        next_access.release()

    asyncio.run(run())


def test_slot_is_released_after_storage_error(monkeypatch) -> None:
    class BrokenStore:
        async def reserve(self, *args, **kwargs):
            raise RuntimeError("db is down")

    monkeypatch.setattr(auth_module, "_limit_store", BrokenStore())

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("guest-broken", GUEST))

    assert info.value.code == "service_unavailable"
    assert "guest-broken" not in auth_module._active_uids


def test_chat_logs_do_not_contain_raw_uid_or_ip(caplog) -> None:
    caplog.set_level(logging.INFO, logger="app.core.auth")
    uid = "guest-secret-uid"
    ip = "198.51.100.77"

    for _ in range(7):
        run_allow(uid, GUEST, ip=ip)

    with pytest.raises(ChatLimitError):
        asyncio.run(authorize(uid, GUEST, ip=ip))

    assert uid not in caplog.text
    assert ip not in caplog.text
    assert "uid_hash=" in caplog.text


def test_kill_switch_variable_pauses_chat(monkeypatch) -> None:
    monkeypatch.setattr(settings, "chat_kill_switch", True)
    asyncio.run(get_limit_store().initialize())

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("guest-paused", GUEST))

    assert info.value.code == "service_paused"
    assert info.value.http_status == 503
    assert asyncio.run(get_limit_store().guest_usage("guest-paused")) == 0


def test_kill_switch_file_is_checked_per_request(tmp_path, monkeypatch) -> None:
    flag = tmp_path / "paused"
    monkeypatch.setattr(settings, "kill_switch_file", str(flag))

    flag.write_text("pause", encoding="utf-8")

    with pytest.raises(ChatLimitError) as info:
        asyncio.run(authorize("guest-flag", GUEST))
    assert info.value.code == "service_paused"

    flag.unlink()
    run_allow("guest-flag", GUEST)


def test_route_refunds_reservation_when_llm_fails_before_tokens(monkeypatch) -> None:
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: (
        AuthenticatedUser(uid="guest-refund", is_guest=True)
    )
    monkeypatch.setattr(chat_module, "build_llm", lambda: FailingLLM())

    response = TestClient(app).post(
        "/api/v1/chat/stream",
        json={"message": "ping"},
    )

    assert response.status_code == 200
    assert "event: error" in response.text
    assert asyncio.run(get_limit_store().guest_usage("guest-refund")) == 0


def test_route_keeps_reservation_when_tokens_were_sent(monkeypatch) -> None:
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: (
        AuthenticatedUser(uid="guest-token", is_guest=True)
    )
    monkeypatch.setattr(chat_module, "build_llm", lambda: StreamingLLM("hello"))

    response = TestClient(app).post(
        "/api/v1/chat/stream",
        json={"message": "ping"},
    )

    assert response.status_code == 200
    assert "event: token" in response.text
    assert asyncio.run(get_limit_store().guest_usage("guest-token")) == 1


def test_stream_guard_does_not_refund_client_cancel_before_token() -> None:
    async def run() -> None:
        access = await authorize("guest-cancel-before", GUEST)
        guard = chat_module._StreamGuard(access)
        await guard.close()

    asyncio.run(run())

    assert asyncio.run(get_limit_store().guest_usage("guest-cancel-before")) == 1


def test_stream_guard_does_not_refund_client_cancel_after_token() -> None:
    async def run() -> None:
        access = await authorize("guest-cancel-after", GUEST)
        guard = chat_module._StreamGuard(access)
        guard.mark_answered()
        await guard.close()

    asyncio.run(run())

    assert asyncio.run(get_limit_store().guest_usage("guest-cancel-after")) == 1


def test_stream_guard_refunds_server_error_before_token() -> None:
    async def run() -> None:
        access = await authorize("guest-server-error", GUEST)
        guard = chat_module._StreamGuard(access)
        guard.mark_server_error()
        await guard.close()

    asyncio.run(run())

    assert asyncio.run(get_limit_store().guest_usage("guest-server-error")) == 0


def test_stream_guard_does_not_refund_server_error_after_token() -> None:
    async def run() -> None:
        access = await authorize("guest-error-after", GUEST)
        guard = chat_module._StreamGuard(access)
        guard.mark_answered()
        guard.mark_server_error()
        await guard.close()

    asyncio.run(run())

    assert asyncio.run(get_limit_store().guest_usage("guest-error-after")) == 1


def test_guest_stream_reports_remaining_and_limit(monkeypatch) -> None:
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: (
        AuthenticatedUser(uid="guest-remaining", is_guest=True)
    )
    monkeypatch.setattr(chat_module, "build_llm", lambda: StreamingLLM("hello"))

    response = TestClient(app).post(
        "/api/v1/chat/stream",
        json={"message": "ping"},
    )

    assert response.status_code == 200
    assert response.text.count('"remaining": 6') == 2
    assert response.text.count('"limit": 7') == 2


def test_registered_stream_has_no_remaining(monkeypatch) -> None:
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: (
        AuthenticatedUser(uid="user-remaining", is_guest=False)
    )
    monkeypatch.setattr(chat_module, "build_llm", lambda: StreamingLLM("hello"))

    response = TestClient(app).post(
        "/api/v1/chat/stream",
        json={"message": "ping"},
    )

    assert response.status_code == 200
    assert "remaining" not in response.text


def test_guest_limit_is_returned_as_sse_error(monkeypatch) -> None:
    monkeypatch.setattr(settings, "guest_message_limit", 1)
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: (
        AuthenticatedUser(uid="guest-sse-limit", is_guest=True)
    )
    monkeypatch.setattr(chat_module, "build_llm", lambda: StreamingLLM("hello"))
    client = TestClient(app)

    first = client.post("/api/v1/chat/stream", json={"message": "ping"})
    second = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert first.status_code == 200
    assert second.status_code == 403
    assert second.headers["content-type"].startswith("text/event-stream")
    assert "event: error" in second.text
    assert '"code": "guest_limit"' in second.text
    assert '"limit": 1' in second.text


def test_rate_limit_is_returned_with_retry_after(monkeypatch) -> None:
    monkeypatch.setattr(settings, "guest_rate_per_minute", 1)
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: (
        AuthenticatedUser(uid="guest-sse-rate", is_guest=True)
    )
    monkeypatch.setattr(chat_module, "build_llm", lambda: StreamingLLM("hello"))
    client = TestClient(app)

    first = client.post("/api/v1/chat/stream", json={"message": "ping"})
    second = client.post("/api/v1/chat/stream", json={"message": "ping"})

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["retry-after"]) >= 1
    assert '"code": "rate_limited"' in second.text
    assert '"retry_after":' in second.text


def test_raw_forwarded_header_does_not_change_client_ip() -> None:
    request = make_request(
        headers=[(b"x-forwarded-for", b"203.0.113.9")],
    )

    assert request.client.host == "10.0.0.1"


def test_uvicorn_proxy_headers_uses_rightmost_untrusted_address() -> None:
    from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

    captured: dict[str, str] = {}

    async def capture_app(scope, receive, send):
        captured["client"] = scope["client"][0]

    middleware = ProxyHeadersMiddleware(capture_app, trusted_hosts=["127.0.0.1"])
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", b"203.0.113.9, 198.51.100.7")],
        "client": ("127.0.0.1", 40000),
    }

    async def receive():
        return {"type": "http.request"}

    async def send(message):
        return None

    asyncio.run(middleware(scope, receive, send))
    assert captured["client"] == "198.51.100.7"


def test_hashed_ip_is_stable_and_not_plain() -> None:
    store = get_limit_store()
    asyncio.run(store.initialize())
    digest = store.hash_ip("203.0.113.9")

    assert digest == store.hash_ip("203.0.113.9")
    assert "203.0.113.9" not in digest
    assert len(digest) == 64


def test_ipv6_is_bucketed_by_64_prefix() -> None:
    store = get_limit_store()
    asyncio.run(store.initialize())

    first = store.hash_ip("2001:db8:abcd:12::1")
    same_network = store.hash_ip("2001:db8:abcd:12:ffff::9")
    other_network = store.hash_ip("2001:db8:abcd:13::1")

    assert first == same_network
    assert first != other_network


def test_ipv4_mapped_ipv6_is_hashed_as_ipv4() -> None:
    store = get_limit_store()
    asyncio.run(store.initialize())

    assert store.hash_ip("::ffff:203.0.113.9") == store.hash_ip("203.0.113.9")


@pytest.mark.parametrize("endpoint", ["/api/v1/chat", "/api/v1/chat/stream"])
def test_invalid_input_does_not_reserve_or_lock(endpoint, monkeypatch):
    asyncio.run(get_limit_store().initialize())
    uid = "validate"
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: AuthenticatedUser(uid, GUEST)
    monkeypatch.setattr(settings, "guest_rate_per_minute", 1)
    monkeypatch.setattr(chat_module, "build_llm", lambda: StreamingLLM("ok"))
    client = TestClient(app)
    for payload in ({}, {"message": "  "}, {"message": "x" * 4001},
                    {"message": "ok", "history": [{"role": "bad", "content": "x"}]}):
        assert client.post(endpoint, json=payload).status_code == 422
        assert not auth_module._active_uids
        assert not auth_module._minute_limiters
        assert asyncio.run(get_limit_store().guest_usage(uid)) == 0
    assert client.post(endpoint, json={"message": "ok"}).status_code == 200
    assert not auth_module._active_uids
    assert asyncio.run(get_limit_store().guest_usage(uid)) == 1


@pytest.mark.parametrize("partial", [False, True])
def test_error_event_confirms_last_guest_message_balance(monkeypatch, partial):
    class BrokenStream:
        async def stream(self, *args):
            if partial:
                yield "start"
            raise LLMError(LLM_UNAVAILABLE)

    uid = "balance"
    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: AuthenticatedUser(uid, GUEST)
    monkeypatch.setattr(settings, "guest_message_limit", 1)
    monkeypatch.setattr(chat_module, "build_llm", BrokenStream)
    response = TestClient(app).post("/api/v1/chat/stream", json={"message": "ok"})
    balance = asyncio.run(get_limit_store().remaining_guest(uid, 1))
    assert balance == (0 if partial else 1)
    assert f'"remaining": {balance}' in response.text.split("event: error")[1]
    assert not auth_module._active_uids


def test_cancel_during_reservation_releases_lease(monkeypatch):
    async def cancel(*args, **kwargs):
        raise asyncio.CancelledError

    monkeypatch.setattr(get_limit_store(), "reserve", cancel)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(authorize("cancel", GUEST))
    assert not auth_module._active_uids


@pytest.mark.parametrize("endpoint", ["/api/v1/chat", "/api/v1/chat/stream"])
def test_planning_failure_refunds_and_releases(monkeypatch, endpoint):
    def fail(*args):
        raise RuntimeError("planning unavailable")

    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: AuthenticatedUser("p", GUEST)
    monkeypatch.setattr(chat_module, "_chat_plan", fail)
    with pytest.raises(RuntimeError, match="planning unavailable"):
        TestClient(app).post(endpoint, json={"message": "ok"})
    assert not auth_module._active_uids
    assert asyncio.run(get_limit_store().guest_usage("p")) == 0


@pytest.mark.parametrize("disconnect_at", ["http.response.start", "http.response.body"])
def test_disconnect_outside_generator_releases_without_refund(monkeypatch, disconnect_at):
    monkeypatch.setattr(chat_module, "build_llm", lambda: StreamingLLM("answer"))

    async def disconnect(event):
        if event["type"] == disconnect_at:
            raise asyncio.CancelledError

    async def receive():
        await asyncio.sleep(10)

    async def run():
        response = await chat_module.chat_stream(
            chat_module.ChatRequest(message="test"), make_request(), AuthenticatedUser("stop", GUEST)
        )
        with pytest.raises(asyncio.CancelledError):
            await response({"type": "http", "asgi": {"spec_version": "2.4"}}, receive, disconnect)
        assert not auth_module._active_uids
        assert await get_limit_store().guest_usage("stop") == 1

    asyncio.run(run())


def test_stream_timeout_restores_balance_before_sending_error(monkeypatch):
    class Slow:
        async def stream(self, *args):
            await asyncio.sleep(60)
            yield "late"

    app.dependency_overrides[auth_module.verify_firebase_id_token] = lambda: AuthenticatedUser("slow", GUEST)
    monkeypatch.setattr(settings, "llm_timeout_seconds", 0.05)
    monkeypatch.setattr(chat_module, "build_llm", Slow)
    response = TestClient(app).post("/api/v1/chat/stream", json={"message": "test"})
    assert '"remaining": 7' in response.text.split("event: error")[1]
    assert asyncio.run(get_limit_store().guest_usage("slow")) == 0
    assert not auth_module._active_uids
