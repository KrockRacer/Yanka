import logging
import time
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
from firebase_admin import auth, exceptions, firestore
from google.api_core.exceptions import AlreadyExists, GoogleAPICallError, PermissionDenied
from google.auth.exceptions import GoogleAuthError

from app.core.auth import bearer_scheme, firebase_app
from app.core.config import settings

router = APIRouter(tags=["account"])
logger = logging.getLogger(__name__)
RECENT_LOGIN_SECONDS = 300
FIRESTORE_RETRY_DELAY_SECONDS = 0.25


def verify_delete_token(token: str) -> str:
    claims = auth.verify_id_token(token, app=firebase_app())
    firebase_claim = claims.get("firebase")
    provider = firebase_claim.get("sign_in_provider") if isinstance(firebase_claim, dict) else None
    uid, auth_time = claims.get("uid"), claims.get("auth_time")
    if not isinstance(uid, str) or not uid or "/" in uid or uid in {".", ".."}:
        raise HTTPException(401, detail="Invalid authentication token")
    if not isinstance(provider, str) or not provider or provider == "anonymous":
        raise HTTPException(403, detail="Registered account required")
    if type(auth_time) is not int or not 0 <= time.time() - auth_time <= RECENT_LOGIN_SECONDS:
        raise HTTPException(403, detail="recent_login_required")
    return uid


@contextmanager
def firestore_stage(stage: str):
    try:
        yield
    except GoogleAPICallError as exc:
        logger.warning("Account cleanup Firestore stage=%s error=%s", stage, type(exc).__name__)
        raise


def queue_document_tree(document, writer) -> None:
    # list_documents includes missing parent documents with live descendants.
    # Traverse each collection directly because recursive queries can omit documents.
    for collection in document.collections():
        for child in collection.list_documents():
            queue_document_tree(child, writer)
    writer.delete(document)


def _delete_account_data_once(token: str, uid: str) -> None:
    app = firebase_app()
    database = firestore.client(app=app, database_id=settings.firestore_database_id)
    marker = database.collection("accountDeletions").document(uid)
    with firestore_stage("read_marker"):
        state = marker.get()
    if state.exists and state.get("completed"):
        return
    if not state.exists:
        # Check revocation before authorizing a new deletion. Once accepted,
        # the same UID can retry even if Auth deletion already succeeded.
        auth.verify_id_token(token, app=app, check_revoked=True)
        with firestore_stage("create_marker"):
            try:
                marker.create({"completed": False})
            except AlreadyExists:
                pass

    failed = []
    writer = database.bulk_writer()

    def on_write_error(error, _writer):
        if error.attempts < 3:
            return True
        failed.append(error)
        return False

    writer.on_write_error(on_write_error)
    with firestore_stage("delete_documents"):
        try:
            queue_document_tree(database.collection("users").document(uid), writer)
        finally:
            writer.close()
    if failed:
        raise RuntimeError("Firestore deletion did not finish")

    try:
        auth.delete_user(uid, app=app)
    except auth.UserNotFoundError:
        pass
    with firestore_stage("complete_marker"):
        marker.update({"completed": True})


def delete_account_data(token: str, uid: str) -> None:
    try:
        _delete_account_data_once(token, uid)
    except PermissionDenied:
        # A retry starts by reading the marker again and uses the same UID and credentials.
        time.sleep(FIRESTORE_RETRY_DELAY_SECONDS)
        _delete_account_data_once(token, uid)


@router.delete("/account", status_code=204)
def remove_account(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> Response:
    if credentials is None:
        raise HTTPException(401, detail="Authentication required")

    deletion_started = False
    try:
        uid = verify_delete_token(credentials.credentials)
        deletion_started = True
        delete_account_data(credentials.credentials, uid)
    except (
        auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError,
        auth.UserDisabledError, auth.UserNotFoundError, ValueError,
    ):
        raise HTTPException(401, detail="Invalid authentication token") from None
    except (exceptions.FirebaseError, GoogleAPICallError, GoogleAuthError, RuntimeError) as exc:
        logger.warning("Account deletion unavailable (%s)", type(exc).__name__)
        detail = "account_cleanup_incomplete" if deletion_started else "account_cleanup_unavailable"
        raise HTTPException(503, detail=detail) from None
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
