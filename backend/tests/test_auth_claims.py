from collections.abc import Callable
from unittest.mock import Mock

import app.core.auth as auth_module
import pytest
from app.core.auth import verify_firebase_id_token
from fastapi.security import HTTPAuthorizationCredentials

CREDENTIALS = HTTPAuthorizationCredentials(scheme="Bearer", credentials="token")


def make_verifier(
    monkeypatch: pytest.MonkeyPatch,
    claims: dict[str, object],
) -> Callable[[], object]:
    monkeypatch.setattr(auth_module, "firebase_app", lambda: object())
    db = Mock()
    db.collection.return_value.document.return_value.get.return_value.exists = False
    monkeypatch.setattr(auth_module.firestore, "client", Mock(return_value=db))
    monkeypatch.setattr(
        auth_module.auth,
        "verify_id_token",
        lambda token, app, check_revoked: claims if check_revoked else {},
    )
    return lambda: verify_firebase_id_token(CREDENTIALS)


@pytest.mark.parametrize(
    ("claims", "expected_guest"),
    [
        ({"uid": "u1", "firebase": {"sign_in_provider": "anonymous"}}, True),
        ({"uid": "u2", "firebase": {"sign_in_provider": "password"}}, False),
        ({"uid": "u3", "firebase": {"sign_in_provider": "google.com"}}, False),
        ({"uid": "u4"}, True),
        ({"uid": "u5", "firebase": {}}, True),
        ({"uid": "u6", "firebase": {"sign_in_provider": 123}}, True),
        ({"uid": "u7", "firebase": "anonymous"}, True),
        ({"uid": "u8", "firebase": {"sign_in_provider": None}}, True),
    ],
)
def test_role_comes_from_verified_claims(
    monkeypatch: pytest.MonkeyPatch,
    claims: dict[str, object],
    expected_guest: bool,
) -> None:
    user = make_verifier(monkeypatch, claims)()

    assert user.uid == claims["uid"]
    assert user.is_guest is expected_guest


@pytest.mark.parametrize("reason, status_code", [
    ("RevokedIdTokenError", 401), ("UserDisabledError", 401), ("UserNotFoundError", 401),
    ("deleting", 403), ("offline", 503),
])
def test_rejected_before_quota_and_model(monkeypatch, reason, status_code):
    from app.api.routes import chat
    from app.main import app
    from fastapi.testclient import TestClient

    make_verifier(monkeypatch, {"uid": "blocked"})
    db = auth_module.firestore.client.return_value
    marker = db.collection.return_value.document.return_value
    if reason == "deleting":
        marker.get.return_value.exists = True
    elif reason == "offline":
        marker.get.side_effect = auth_module.GoogleAPICallError("offline")
    else:
        error = getattr(auth_module.auth, reason)
        monkeypatch.setattr(auth_module.auth, "verify_id_token", Mock(side_effect=error("blocked")))
    reserve, model = Mock(), Mock()
    monkeypatch.setattr(chat, "authorize_chat", reserve)
    monkeypatch.setattr(chat, "build_llm", model)
    for endpoint in ("/api/v1/chat", "/api/v1/chat/stream"):
        response = TestClient(app).post(
            endpoint, json={"message": "test"}, headers={"Authorization": "Bearer token"}
        )
        assert response.status_code == status_code
    reserve.assert_not_called()
    model.assert_not_called()


@pytest.mark.parametrize(("configured", "expected"), [
    ("", "(default)"), (" (default) ", "(default)"), ("default", "default"), ("named", "named")
])
def test_public_config_only_exposes_actual_target_and_features(monkeypatch, configured, expected):
    from app.core.config import Settings, settings
    from app.main import app
    from fastapi.testclient import TestClient

    value = Settings(firestore_database_id=configured).firestore_database_id
    monkeypatch.setattr(settings, "firestore_database_id", value)
    monkeypatch.setattr(settings, "firebase_project_id", "demo-yanka")
    monkeypatch.setattr(settings, "knowledge_enabled", True)
    monkeypatch.setattr(settings, "language_rules_enabled", False)
    response = TestClient(app).get("/api/v1/config")
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "firebase_project_id": "demo-yanka", "firestore_database_id": expected,
        "knowledge_enabled": True, "language_rules_enabled": False,
    }
