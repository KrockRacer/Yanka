import logging
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
from firebase_admin import auth, exceptions, firestore
from google.api_core.exceptions import AlreadyExists, GoogleAPICallError
from google.auth.exceptions import GoogleAuthError
from google.cloud.firestore_v1.base_query import FieldFilter

from app.core.auth import bearer_scheme, firebase_app
from app.core.config import settings

router = APIRouter(tags=["account"])
logger = logging.getLogger(__name__)
RECENT_LOGIN_SECONDS = 300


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


def _complete(marker) -> None:
    marker.update({
        "completed": True, "stage": "completed", "updatedAt": firestore.SERVER_TIMESTAMP,
    })


def reconcile_deletions() -> None:
    """Only confirm deletions whose Firestore cleanup is durable and Auth user is gone."""
    app = firebase_app()
    database = firestore.client(app=app, database_id=settings.firestore_database_id)
    pending = database.collection("accountDeletions").where(
        filter=FieldFilter("stage", "==", "auth_pending")
    ).order_by("__name__").limit(50)
    cursor = None
    while True:
        batch = list((pending.start_after(cursor) if cursor else pending).stream())
        for snapshot in batch:
            try:
                try:
                    auth.get_user(snapshot.id, app=app)
                except auth.UserNotFoundError:
                    _complete(snapshot.reference)
            except (exceptions.FirebaseError, GoogleAPICallError, GoogleAuthError, ValueError) as exc:
                logger.warning("Account status reconciliation deferred (%s)", type(exc).__name__)
        if len(batch) < 50:
            break
        cursor = batch[-1]


def delete_account_data(token: str, uid: str) -> None:
    app = firebase_app()
    database = firestore.client(app=app, database_id=settings.firestore_database_id)
    marker = database.collection("accountDeletions").document(uid)
    state = marker.get()
    if state.exists and state.get("completed"):
        return
    if not state.exists:
        # Check revocation before authorizing a new deletion. Once accepted,
        # the same UID can retry even if Auth deletion already succeeded.
        auth.verify_id_token(token, app=app, check_revoked=True)
        try:
            marker.create({
                "completed": False, "stage": "cleanup", "createdAt": firestore.SERVER_TIMESTAMP,
                "updatedAt": firestore.SERVER_TIMESTAMP,
            })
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
    try:
        database.recursive_delete(database.collection("users").document(uid), bulk_writer=writer)
    finally:
        writer.close()
    if failed:
        raise RuntimeError("Firestore deletion did not finish")

    # Persist proof of cleanup before the last step that requires an existing user.
    marker.update({
        "stage": "auth_pending", "updatedAt": firestore.SERVER_TIMESTAMP,
    })
    try:
        auth.delete_user(uid, app=app)
    except auth.UserNotFoundError:
        pass
    try:
        _complete(marker)
    except (exceptions.FirebaseError, GoogleAPICallError, GoogleAuthError) as exc:
        # Both deletions succeeded. The background check will finalize the marker.
        logger.warning("Account completion status deferred (%s)", type(exc).__name__)


@router.delete("/account", status_code=204)
def remove_account(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    x_yanka_database: Annotated[str | None, Header()] = None,
) -> Response:
    if credentials is None:
        raise HTTPException(401, detail="Authentication required")

    if x_yanka_database != (settings.firestore_database_id or "(default)"):
        raise HTTPException(409, detail="database_mismatch")

    try:
        uid = verify_delete_token(credentials.credentials)
        delete_account_data(credentials.credentials, uid)
    except (
        auth.InvalidIdTokenError, auth.ExpiredIdTokenError, auth.RevokedIdTokenError,
        auth.UserDisabledError, auth.UserNotFoundError, ValueError,
    ):
        raise HTTPException(401, detail="Invalid authentication token") from None
    except (exceptions.FirebaseError, GoogleAPICallError, GoogleAuthError, RuntimeError) as exc:
        logger.warning("Account deletion unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, detail="account_cleanup_incomplete") from None
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
