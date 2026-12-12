import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.api.routes import account
from fastapi import HTTPException


@pytest.mark.parametrize(("provider", "age"), [("anonymous", 0), ("password", 400)])
def test_delete_requires_recent_registered_login(monkeypatch, provider, age):
    claims = {
        "uid": "account-uid",
        "auth_time": int(time.time()) - age,
        "firebase": {"sign_in_provider": provider},
    }
    monkeypatch.setattr(account, "firebase_app", Mock())
    monkeypatch.setattr(account.auth, "verify_id_token", Mock(return_value=claims))

    with pytest.raises(HTTPException) as error:
        account.verify_delete_token("verified-token")

    assert error.value.status_code == 403


def test_retry_preserves_auth_until_firestore_cleanup_succeeds(monkeypatch):
    database = Mock()
    marker = Mock()
    database.collection.return_value.document.return_value = marker
    app = Mock()
    monkeypatch.setattr(account, "firebase_app", lambda: app)
    monkeypatch.setattr(account.firestore, "client", Mock(return_value=database))
    verify = Mock()
    delete_user = Mock()
    monkeypatch.setattr(account.auth, "verify_id_token", verify)
    monkeypatch.setattr(account.auth, "delete_user", delete_user)
    marker.get.side_effect = [
        SimpleNamespace(exists=False),
        SimpleNamespace(exists=True, get=lambda _field: False),
        SimpleNamespace(exists=True, get=lambda _field: True),
    ]

    def fail_cleanup(_reference, *, bulk_writer):
        on_error = bulk_writer.on_write_error.call_args.args[0]
        assert not on_error(SimpleNamespace(attempts=3), bulk_writer)

    database.recursive_delete.side_effect = fail_cleanup
    with pytest.raises(RuntimeError, match="Firestore deletion did not finish"):
        account.delete_account_data("verified-token", "account-uid")
    delete_user.assert_not_called()
    assert marker.create.call_args.args[0]["stage"] == "cleanup"
    marker.update.assert_not_called()

    database.recursive_delete.side_effect = None
    account.delete_account_data("verified-token", "account-uid")
    account.delete_account_data("verified-token", "account-uid")
    verify.assert_called_once_with("verified-token", app=app, check_revoked=True)
    delete_user.assert_called_once_with("account-uid", app=app)
    assert [c.args[0]["stage"] for c in marker.update.call_args_list] == [
        "auth_pending", "completed",
    ]


def test_reconcile_after_multiple_failed_final_writes_requires_no_login(monkeypatch):
    database, marker, app = Mock(), Mock(), Mock()
    monkeypatch.setattr(account, "firebase_app", lambda: app)
    monkeypatch.setattr(account.firestore, "client", Mock(return_value=database))
    monkeypatch.setattr(account.auth, "verify_id_token", Mock())
    monkeypatch.setattr(account.auth, "delete_user", Mock())
    monkeypatch.setattr(account.auth, "get_user", Mock(side_effect=account.auth.UserNotFoundError("gone")))
    collection = database.collection.return_value
    collection.document.return_value = marker
    marker.get.return_value.exists = False
    snapshot = SimpleNamespace(id="uid", reference=marker)
    collection.where.return_value.order_by.return_value.limit.return_value.stream.return_value = [snapshot]
    failure = account.GoogleAPICallError("write unavailable")
    marker.update.side_effect = [None, failure, failure, failure, None]
    account.delete_account_data("original-token", "uid")
    assert marker.update.call_args_list[0].args[0]["stage"] == "auth_pending"
    for _ in range(3):
        account.reconcile_deletions()
    assert marker.update.call_count == 5
    assert marker.update.call_args.args[0]["completed"] is True
    account.auth.verify_id_token.assert_called_once()
    account.auth.delete_user.assert_called_once()
    database.recursive_delete.assert_called_once()
    assert collection.where.call_args.kwargs["filter"].value == "auth_pending"


def test_reconcile_never_deletes_or_completes_an_existing_auth_user(monkeypatch):
    database, marker = Mock(), Mock()
    monkeypatch.setattr(account, "firebase_app", Mock())
    monkeypatch.setattr(account.firestore, "client", Mock(return_value=database))
    monkeypatch.setattr(account.auth, "get_user", Mock())
    monkeypatch.setattr(account.auth, "delete_user", Mock())
    pending = database.collection.return_value.where.return_value.order_by.return_value.limit.return_value
    pending.stream.return_value = [SimpleNamespace(id="uid", reference=marker)]
    account.reconcile_deletions()
    marker.update.assert_not_called()
    account.auth.delete_user.assert_not_called()


@pytest.mark.parametrize("sent", [None, "default", "other"])
def test_account_requires_same_database_before_authentication_or_deletion(monkeypatch, sent):
    from app.main import app
    from fastapi.testclient import TestClient

    monkeypatch.setattr(account.settings, "firestore_database_id", None)
    verify = Mock()
    monkeypatch.setattr(account, "verify_delete_token", verify)
    headers = {"Authorization": "Bearer token"}
    if sent:
        headers["X-Yanka-Database"] = sent
    assert TestClient(app).delete("/api/v1/account", headers=headers).status_code == 409
    verify.assert_not_called()
