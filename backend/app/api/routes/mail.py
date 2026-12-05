import hashlib
import hmac
import logging
import re
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from firebase_admin import auth
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.core.auth import AuthenticatedUser, ChatRateLimiter, verify_firebase_id_token
from app.core.config import settings
from app.mail.copy import Locale, MailKind
from app.mail.delivery import configured, deliver_action

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/mail", tags=["mail"])
_short = ChatRateLimiter(10, 900, max_clients=2_000)
_daily = ChatRateLimiter(120, 86_400)
_active = 0
EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z0-9-]+\Z")


class MailRequest(BaseModel):
    locale: Locale = "be"


class ResetRequest(MailRequest):
    email: str = Field(max_length=254)


def digest(value: str) -> str:
    return hmac.new(settings.rate_limit_salt.encode(), value.encode(), hashlib.sha256).hexdigest()


async def _deliver(kind: MailKind, target: str, locale: Locale) -> None:
    global _active
    try:
        await run_in_threadpool(deliver_action, kind, target, locale)
    except auth.UserNotFoundError:
        pass
    except Exception as exc:  # noqa: BLE001 - response has already been sent; keep provider details private
        logger.warning("mail delivery failed (%s, %s)", kind, type(exc).__name__)
    finally:
        _active -= 1


def _schedule(
    request: Request, background: BackgroundTasks, kind: MailKind, target: str, locale: Locale,
) -> Response:
    global _active
    if not configured():
        raise HTTPException(503, detail="Mail delivery unavailable")
    ip = request.client.host if request.client else "unknown"
    limits = {"ip:" + digest(ip): 10, kind + ":" + digest(target.casefold()): 3}
    if _active < 2 and _short.check_limits(limits) is None and _daily.check("mail") is None:
        _active += 1
        background.add_task(_deliver, kind, target, locale)
    return Response(status_code=202, headers={"Cache-Control": "no-store"})


@router.post("/reset", status_code=202)
async def reset_password(payload: ResetRequest, request: Request, background: BackgroundTasks) -> Response:
    email = payload.email.strip()
    if not EMAIL.fullmatch(email):
        return Response(status_code=202, headers={"Cache-Control": "no-store"})
    return _schedule(request, background, "reset", email, payload.locale)


@router.post("/verify", status_code=202)
async def verify_email(
    payload: MailRequest, request: Request, background: BackgroundTasks,
    user: Annotated[AuthenticatedUser, Depends(verify_firebase_id_token)],
) -> Response:
    if user.is_guest:
        raise HTTPException(403, detail="A registered Firebase account is required")
    return _schedule(request, background, "verify", user.uid, payload.locale)
