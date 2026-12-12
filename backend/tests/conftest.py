import os

import pytest

os.environ.setdefault("GEMINI_MODEL", "gemini-test-model")


@pytest.fixture
def no_chat_limits(monkeypatch):
    from app.api.routes import chat
    from app.core.auth import AuthenticatedUser, verify_firebase_id_token
    from app.main import app

    async def skip_limits(_request, _user):
        return None

    monkeypatch.setitem(
        app.dependency_overrides, verify_firebase_id_token, lambda: AuthenticatedUser("test", False)
    )
    monkeypatch.setattr(chat, "authorize_chat", skip_limits)
