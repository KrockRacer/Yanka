from app.core.auth import ChatRateLimiter
from app.main import app
from fastapi.testclient import TestClient


def test_chat_rejects_requests_without_authentication() -> None:
    response = TestClient(app).post(
        "/api/v1/chat/stream",
        json={"message": "ping"},
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_rate_limiter_limits_each_client_key() -> None:
    limiter = ChatRateLimiter(limit=2, window_seconds=60)

    assert limiter.check("uid:test", "ip:127.0.0.1") is None
    assert limiter.check("uid:test", "ip:127.0.0.1") is None
    retry_after = limiter.check("uid:test", "ip:127.0.0.1")

    assert retry_after is not None
    assert 1 <= retry_after <= 60


def test_rate_limiter_blocks_when_client_capacity_is_full() -> None:
    limiter = ChatRateLimiter(limit=10, window_seconds=60, max_clients=1)

    assert limiter.check("uid:test") is None
    assert limiter.check("uid:other") == 60
