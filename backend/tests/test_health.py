import asyncio
import sqlite3

import pytest
from app.core import auth
from app.core.config import settings
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_root_returns_running_status() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "running"


def test_health_endpoint() -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.fixture
def configured_store(tmp_path, monkeypatch):
    path = tmp_path / "лимиты чата.sqlite3"
    monkeypatch.setattr(auth, "_limit_store", None)
    for name, value in {
        "rate_limit_salt": "private-salt",
        "guest_db_path": str(path),
        "firebase_project_id": "demo-yanka",
        "gemini_api_key": "private-key",
        "gemini_model": "local-model",
        "chat_kill_switch": False,
        "kill_switch_file": "",
        "knowledge_enabled": False,
        "language_rules_enabled": False,
    }.items():
        monkeypatch.setattr(settings, name, value)
    asyncio.run(auth.get_limit_store().initialize())
    return path


def test_ready_without_optional_sources(configured_store) -> None:
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"status": "ready", "issues": []}


@pytest.mark.parametrize(
    ("key", "value", "issue"),
    [
        ("firebase_project_id", "", "firebase_project_missing"),
        ("gemini_api_key", "  ", "model_key_missing"),
        ("gemini_model", " ", "model_missing"),
        ("chat_kill_switch", True, "service_paused"),
    ],
)
def test_not_ready_does_not_change_health(configured_store, monkeypatch, key, value, issue):
    monkeypatch.setattr(settings, key, value)
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready", "issues": [issue]}
    assert client.get("/api/v1/health").json()["status"] == "ok"


def test_ready_does_not_recreate_missing_database(configured_store):
    configured_store.unlink()
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["issues"] == ["limit_store_unavailable"]
    assert not configured_store.exists()


def test_ready_rejects_broken_store(configured_store):
    db = sqlite3.connect(configured_store)
    try:
        db.execute("DROP TABLE provider_calls_daily")
    finally:
        db.close()
    assert client.get("/api/v1/ready").status_code == 503


@pytest.mark.parametrize("salt", ["", "  "])
def test_startup_rejects_missing_salt(monkeypatch, salt):
    monkeypatch.setattr(auth, "_limit_store", None)
    monkeypatch.setattr(settings, "rate_limit_salt", salt)
    with pytest.raises(RuntimeError, match="RATE_LIMIT_SALT"), TestClient(app):
        pass
