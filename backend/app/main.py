import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from app.api.routes.account import router as account_router
from app.api.routes.chat import router as chat_router
from app.api.routes.chat import sse_event
from app.api.routes.local_chat import router as local_chat_router
from app.api.routes.mail import router as mail_router
from app.core.auth import ChatLimitError, get_limit_store
from app.core.config import settings

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    try:
        await get_limit_store().initialize()
    except RuntimeError as exc:
        logger.error("chat limits configuration error: %s", exc)
        raise

    yield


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
    allow_headers=["Content-Type", "Authorization"],
)


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "status": "running",
        "message": "Сервер Янки запущен.",
    }


@app.get("/api/v1/health", tags=["system"])
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "environment": settings.app_env,
    }


app.include_router(chat_router, prefix="/api/v1")
app.include_router(account_router, prefix="/api/v1")
app.include_router(mail_router, prefix="/api/v1")
if settings.app_env == "development" and settings.local_llm_enabled:
    app.include_router(local_chat_router, prefix="/api/v1")
