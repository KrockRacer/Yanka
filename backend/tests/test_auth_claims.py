from collections.abc import Callable

import app.core.auth as auth_module
import pytest
from app.core.auth import verify_firebase_id_token
from fastapi.security import HTTPAuthorizationCredentials

CREDENTIALS = HTTPAuthorizationCredentials(scheme="Bearer", credentials="token")


def make_verifier(
    monkeypatch: pytest.MonkeyPatch,
    claims: dict[str, object],
) -> Callable[[], object]:
    monkeypatch.setattr(auth_module, "firebase_token_verifier", lambda: object())
    monkeypatch.setattr(
        auth_module.auth,
        "verify_id_token",
        lambda token, app: claims,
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
