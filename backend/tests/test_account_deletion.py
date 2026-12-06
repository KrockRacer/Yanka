import time
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest
from app.api.routes import account
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from google.api_core.exceptions import PermissionDenied
from google.auth.exceptions import DefaultCredentialsError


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


def test_cleanup_lists_descendants_even_if_parent_document_is_missing():
    root, missing_chat, message = Mock(), Mock(), Mock()
    conversations, messages = Mock(), Mock()
    root.collections.return_value = [conversations]
    conversations.list_documents.return_value = [missing_chat]
    missing_chat.collections.return_value = [messages]
    messages.list_documents.return_value = [message]
    message.collections.return_value = []
    writer = Mock()

    account.queue_document_tree(root, writer)

    assert writer.delete.call_args_list == [call(message), call(missing_chat), call(root)]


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

    queue_tree = Mock()
    monkeypatch.setattr(account, "queue_document_tree", queue_tree)

    def fail_cleanup(_reference, bulk_writer):
        on_error = bulk_writer.on_write_error.call_args.args[0]
        assert not on_error(SimpleNamespace(attempts=3), bulk_writer)

    queue_tree.side_effect = fail_cleanup
    with pytest.raises(RuntimeError, match="Firestore deletion did not finish"):
        account.delete_account_data("verified-token", "account-uid")
    delete_user.assert_not_called()
    marker.create.assert_called_once_with({"completed": False})

    queue_tree.side_effect = None
    account.delete_account_data("verified-token", "account-uid")
    account.delete_account_data("verified-token", "account-uid")
    verify.assert_called_once_with("verified-token", app=app, check_revoked=True)
    delete_user.assert_called_once_with("account-uid", app=app)
    marker.update.assert_called_once_with({"completed": True})


@pytest.mark.parametrize(("stage", "detail"), [
    ("verify_delete_token", "account_cleanup_unavailable"),
    ("delete_account_data", "account_cleanup_incomplete"),
])
def test_delete_distinguishes_unavailable_service_from_possible_partial_cleanup(monkeypatch, stage, detail):
    verify = Mock(return_value="account-uid")
    cleanup = Mock()
    monkeypatch.setattr(account, "verify_delete_token", verify)
    monkeypatch.setattr(account, "delete_account_data", cleanup)
    getattr(account, stage).side_effect = DefaultCredentialsError("private diagnostic detail")

    with pytest.raises(HTTPException) as error:
        account.remove_account(HTTPAuthorizationCredentials(scheme="Bearer", credentials="verified-token"))

    assert (error.value.status_code, error.value.detail) == (503, detail)
    assert cleanup.call_count == int(stage == "delete_account_data")


@pytest.mark.parametrize("permanent", [False, True])
def test_pending_deletion_retries_firestore_denial_once(monkeypatch, caplog, permanent):
    database = Mock()
    marker = database.collection.return_value.document.return_value
    pending = SimpleNamespace(exists=True, get=lambda _field: False)
    marker.get.side_effect = [PermissionDenied("private data"), PermissionDenied("private data") if permanent else pending]
    monkeypatch.setattr(account, "firebase_app", Mock())
    monkeypatch.setattr(account.firestore, "client", Mock(return_value=database))
    monkeypatch.setattr(account.time, "sleep", Mock())
    monkeypatch.setattr(account, "verify_delete_token", Mock(return_value="account-uid"))
    monkeypatch.setattr(account, "queue_document_tree", Mock())
    delete_user = Mock()
    monkeypatch.setattr(account.auth, "delete_user", delete_user)
    creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials="verified-token")

    if permanent:
        with pytest.raises(HTTPException) as error:
            account.remove_account(creds)
        assert error.value.status_code == 503
        delete_user.assert_not_called()
    else:
        assert account.remove_account(creds).status_code == 204
        assert delete_user.call_args.args == ("account-uid",)
        marker.update.assert_called_once_with({"completed": True})

    assert marker.get.call_count == 2
    marker.create.assert_not_called()
    assert "stage=read_marker error=PermissionDenied" in caplog.text
    assert "private data" not in caplog.text
