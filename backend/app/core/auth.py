import hashlib
import logging
import os
import time
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Annotated

import firebase_admin
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from firebase_admin import auth, exceptions
from firebase_admin import credentials as firebase_credentials
from google.auth.credentials import AnonymousCredentials
from google.auth.exceptions import DefaultCredentialsError

from app.core.config import settings
from app.core.limits import LimitExceeded, LimitStore, Reservation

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


class TokenVerifierCredentials(firebase_credentials.Base):
    """Firebase public-key verification needs no service account."""

    def get_credential(self) -> AnonymousCredentials:
        return AnonymousCredentials()


@lru_cache
def firebase_token_verifier() -> firebase_admin.App:
    if not settings.firebase_project_id:
        raise RuntimeError("FIREBASE_PROJECT_ID is not configured")
    name = "yanka-token-verifier"
    try:
        return firebase_admin.get_app(name)
    except ValueError:
        return firebase_admin.initialize_app(
            credential=TokenVerifierCredentials(),
            options={"projectId": settings.firebase_project_id},
            name=name,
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
        claims = auth.verify_id_token(credentials.credentials, app=firebase_token_verifier())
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

    def check_limits(self, limits_by_key: dict[str, int]) -> int | None:
        """Check several keys with individual limits, then increment all of them."""
        now = time.monotonic()
        self._windows = {
            key: window
            for key, window in self._windows.items()
            if now - window[0] < self.window_seconds
        }

        current = {
            key: self._windows.get(key)
            for key in limits_by_key
        }
        for key, limit in limits_by_key.items():
            window = current[key]
            if window is not None and window[1] >= limit:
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


_minute_limiters: dict[int, ChatRateLimiter] = {}
_active_uids: set[str] = set()
_limit_store: LimitStore | None = None


def get_limit_store() -> LimitStore:
    global _limit_store

    if _limit_store is None:
        _limit_store = LimitStore(
            settings.guest_db_path,
            settings.rate_limit_salt,
            settings.daily_reset_tz,
        )
    return _limit_store


def _minute_limiter(window_seconds: int) -> ChatRateLimiter:
    limiter = _minute_limiters.get(window_seconds)

    if limiter is None:
        limiter = ChatRateLimiter(limit=1, window_seconds=window_seconds)
        _minute_limiters[window_seconds] = limiter
    return limiter


def _uid_tag(uid: str) -> str:
    return hashlib.sha256(uid.encode("utf-8")).hexdigest()[:8]


def is_chat_paused() -> bool:
    if settings.chat_kill_switch:
        return True

    flag_path = settings.kill_switch_file.strip()
    return bool(flag_path) and os.path.exists(flag_path)


_CHAT_LIMIT_MESSAGES = {
    "guest_limit": "Гостевые сообщения закончились. Зарегистрируйся, чтобы продолжить.",
    "rate_limited": "Слишком много запросов. Попробуй позже.",
    "daily_limit_reached": "Дневной лимит сообщений исчерпан.",
    "guest_ip_limit": "Лимит гостевых сообщений с этой сети на сегодня исчерпан.",
    "daily_capacity_reached": "Чат временно недоступен: дневной лимит сервиса исчерпан.",
    "service_paused": "Чат временно приостановлен.",
    "concurrent_request": "Дождись ответа на предыдущее сообщение.",
    "service_unavailable": "Сервис временно недоступен. Попробуй позже.",
}


class ChatLimitError(Exception):
    def __init__(
        self,
        code: str,
        *,
        http_status: int,
        retry_after: int | None = None,
        limit: int | None = None,
    ) -> None:
        super().__init__(code)
        self.code = code
        self.message = _CHAT_LIMIT_MESSAGES.get(
            code, _CHAT_LIMIT_MESSAGES["service_unavailable"]
        )
        self.http_status = http_status
        self.retry_after = retry_after
        self.limit = limit


class ChatLease:
    def __init__(self, uid: str) -> None:
        self.uid = uid
        self._released = False

    def release(self) -> None:
        if not self._released:
            self._released = True
            _active_uids.discard(self.uid)


@dataclass
class ChatAccess:
    uid: str
    is_guest: bool
    reservation: Reservation
    remaining: int | None
    lease: ChatLease
    _refunded: bool = field(default=False, init=False, repr=False)

    def release(self) -> None:
        self.lease.release()

    async def refund(self) -> None:
        if self._refunded:
            return

        self._refunded = True
        try:
            await get_limit_store().refund(self.reservation)
        except Exception:
            logger.exception("chat limit refund failed")


def _log_denied(code: str, role: str, uid: str) -> None:
    logger.info(
        "chat_denied code=%s role=%s uid_hash=%s",
        code,
        role,
        _uid_tag(uid),
    )


async def authorize_chat(
    request: Request,
    user: Annotated[AuthenticatedUser, Depends(verify_firebase_id_token)],
) -> ChatAccess:
    role = "guest" if user.is_guest else "user"

    if is_chat_paused():
        _log_denied("service_paused", role, user.uid)
        raise ChatLimitError("service_paused", http_status=503)

    client_ip = request.client.host if request.client else "unknown"
    window_seconds = settings.chat_rate_limit_window_seconds

    if user.is_guest:
        minute_limits = {
            f"uid:{user.uid}": settings.guest_rate_per_minute,
            f"ip:{client_ip}": settings.guest_ip_rate_per_minute,
        }
    else:
        minute_limits = {
            f"uid:{user.uid}": settings.user_rate_per_minute,
            f"ip:{client_ip}": settings.user_ip_rate_per_minute,
        }

    retry_after = _minute_limiter(window_seconds).check_limits(minute_limits)
    if retry_after is not None:
        _log_denied("rate_limited", role, user.uid)
        raise ChatLimitError(
            "rate_limited",
            http_status=429,
            retry_after=retry_after,
        )

    if user.uid in _active_uids:
        _log_denied("concurrent_request", role, user.uid)
        raise ChatLimitError("concurrent_request", http_status=429)

    _active_uids.add(user.uid)
    lease = ChatLease(user.uid)

    try:
        reservation = await get_limit_store().reserve(
            user.uid,
            client_ip,
            is_guest=user.is_guest,
            guest_limit=settings.guest_message_limit,
            user_daily_limit=settings.user_daily_limit,
            guest_ip_daily_limit=settings.guest_ip_daily_limit,
        )
    except LimitExceeded as exc:
        lease.release()
        _log_denied(exc.code, role, user.uid)
        http_status = (
            403
            if exc.code == "guest_limit"
            else 503
            if exc.code == "daily_capacity_reached"
            else 429
        )
        raise ChatLimitError(
            exc.code,
            http_status=http_status,
            retry_after=exc.retry_after,
            limit=exc.limit,
        ) from None
    except Exception:
        lease.release()
        logger.exception("chat limit storage failure")
        raise ChatLimitError("service_unavailable", http_status=503) from None

    access = ChatAccess(
        uid=user.uid,
        is_guest=user.is_guest,
        reservation=reservation,
        remaining=reservation.remaining_guest,
        lease=lease,
    )
    logger.info(
        "chat_allowed role=%s uid_hash=%s remaining=%s",
        role,
        _uid_tag(user.uid),
        reservation.remaining_guest if user.is_guest else "-",
    )
    return access
