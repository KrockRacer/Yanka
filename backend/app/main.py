import asyncio
import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app.api.routes.account import reconcile_deletions
from app.api.routes.account import router as account_router
from app.api.routes.chat import router as chat_router
from app.api.routes.chat import sse_event
from app.core.auth import ChatLimitError, get_limit_store, is_chat_paused
from app.core.config import settings

logger = logging.getLogger(__name__)


async def _reconcile_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(reconcile_deletions)
        except Exception as exc:  # noqa: BLE001 - retry transient infrastructure failures
            logger.warning("Account reconciliation unavailable (%s)", type(exc).__name__)
        await asyncio.sleep(300)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    try:
        await get_limit_store().initialize()
    except RuntimeError as exc:
        logger.error("chat limits configuration error: %s", exc)
        raise

    task = asyncio.create_task(_reconcile_loop()) if settings.firebase_project_id else None
    try:
        yield
    finally:
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="API для Янки 2.0",
    lifespan=lifespan,
)


@app.exception_handler(ChatLimitError)
async def chat_limit_error_handler(
    request: Request,
    exc: ChatLimitError,
) -> Response:
    headers: dict[str, str] = {}

    if exc.retry_after is not None:
        headers["Retry-After"] = str(exc.retry_after)

    payload: dict[str, object] = {"code": exc.code, "message": exc.message}

    if exc.retry_after is not None:
        payload["retry_after"] = exc.retry_after

    if exc.limit is not None:
        payload["limit"] = exc.limit

    if request.url.path.endswith("/chat/stream"):
        return Response(
            content=sse_event("error", payload),
            status_code=exc.http_status,
            media_type="text/event-stream",
            headers=headers or None,
        )

    return JSONResponse(
        status_code=exc.http_status,
        content=payload,
        headers=headers or None,
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in settings.cors_allowed_origins.split(",")
        if origin.strip()
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Yanka-Database"],
)


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "status": "running",
        "message": "Сервер Янки запущен.",
    }


@app.get("/api/v1/config", tags=["system"])
async def public_config(response: Response) -> dict[str, str | bool]:
    response.headers["Cache-Control"] = "no-store"
    return {
        "firebase_project_id": settings.firebase_project_id,
        "firestore_database_id": settings.firestore_database_id or "(default)",
        "knowledge_enabled": settings.knowledge_enabled,
        "language_rules_enabled": settings.language_rules_enabled,
    }


@app.get("/api/v1/health", tags=["system"])
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "environment": settings.app_env,
    }


@app.get("/api/v1/ready", tags=["system"])
def ready() -> JSONResponse:
    """Local chat prerequisites only. Never call Firebase or the paid model here."""
    issues = []
    if not settings.firebase_project_id.strip():
        issues.append("firebase_project_missing")
    if not settings.gemini_api_key.strip():
        issues.append("model_key_missing")
    if not settings.gemini_model.strip():
        issues.append("model_missing")
    if is_chat_paused():
        issues.append("service_paused")
    if not settings.rate_limit_salt.strip():
        issues.append("limit_salt_missing")
    else:
        try:
            available = get_limit_store().check_ready()
        except (sqlite3.Error, OSError, RuntimeError, ValueError):
            available = False
        if not available:
            issues.append("limit_store_unavailable")
    return JSONResponse(
        status_code=503 if issues else 200,
        content={"status": "not_ready" if issues else "ready", "issues": issues},
        headers={"Cache-Control": "no-store"},
    )


app.include_router(chat_router, prefix="/api/v1")
app.include_router(account_router, prefix="/api/v1")
