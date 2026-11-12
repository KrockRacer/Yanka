import logging
import time
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

import firebase_admin
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, exceptions
from google.auth.exceptions import DefaultCredentialsError

from app.core.config import settings

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


@lru_cache
def firebase_app() -> firebase_admin.App:
    if not settings.firebase_project_id:
        raise RuntimeError("FIREBASE_PROJECT_ID is not configured")

    try:
        return firebase_admin.get_app()
    except ValueError:
        return firebase_admin.initialize_app(
            options={"projectId": settings.firebase_project_id},
        )


@dataclass(frozen=True, slots=True)
class AuthenticatedUser:
    uid: str
    is_guest: bool


def _is_guest_claims(claims: dict[str, object]) -> bool:
    """Guest role from the verified token only; missing or malformed means guest."""
    firebase_claim = claims.get("firebase")
    if not isinstance(firebase_claim, dict):
        return True

    sign_in_provider = firebase_claim.get("sign_in_provider")
    if not isinstance(sign_in_provider, str):
        return True

    return sign_in_provider == "anonymous"


def verify_firebase_id_token(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = auth.verify_id_token(credentials.credentials, app=firebase_app())
    except (auth.InvalidIdTokenError, auth.ExpiredIdTokenError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except (exceptions.FirebaseError, DefaultCredentialsError, RuntimeError) as exc:
        logger.error("Firebase token verification unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service unavailable",
        ) from None

    uid = claims.get("uid")
    if not isinstance(uid, str) or not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return AuthenticatedUser(uid=uid, is_guest=_is_guest_claims(claims))


class ChatRateLimiter:
    def __init__(
        self,
        limit: int,
        window_seconds: int,
        max_clients: int = 20_000,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self.max_clients = max_clients
        self._windows: dict[str, tuple[float, int]] = {}

    def check(self, *client_keys: str) -> int | None:
        now = time.monotonic()
        self._windows = {
            key: window
            for key, window in self._windows.items()
            if now - window[0] < self.window_seconds
        }

        current = {
            key: self._windows.get(key)
            for key in client_keys
        }
        for window in current.values():
            if window is not None and window[1] >= self.limit:
                return min(
                    self.window_seconds,
                    max(1, int(self.window_seconds - (now - window[0])) + 1),
                )

        new_keys = sum(window is None for window in current.values())
        if len(self._windows) + new_keys > self.max_clients:
            return self.window_seconds

        for key, window in current.items():
            if window is None:
                self._windows[key] = (now, 1)
            else:
                self._windows[key] = (window[0], window[1] + 1)
        return None


chat_rate_limiter = ChatRateLimiter(
    settings.chat_rate_limit_requests,
    settings.chat_rate_limit_window_seconds,
)


async def authorize_chat(
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(verify_firebase_id_token)],
) -> str:
    client_ip = request.client.host if request.client else "unknown"
    retry_after = chat_rate_limiter.check(
        f"uid:{user.uid}", f"ip:{client_ip}"
    )
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many chat requests",
            headers={"Retry-After": str(retry_after)},
        )
    return user.uid
