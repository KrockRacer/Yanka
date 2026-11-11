import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.core.auth import authorize_chat
from app.core.config import settings
from app.providers.errors import (
    LLM_TIMEOUT,
    LLM_UNAVAILABLE,
    QUOTA_EXCEEDED,
    LLMError,
    message_for,
)
from app.providers.llm import build_llm

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    answer: str


def prepare_history(request: ChatRequest) -> list[dict[str, str]]:
    return [
        {"role": item.role, "content": item.content.strip()}
        for item in request.history
        if item.content.strip()
    ]


def sse_event(event: str, data: dict[str, str]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _retry_after(code: str) -> int | None:
    if code in (LLM_UNAVAILABLE, QUOTA_EXCEEDED):
        return int(settings.llm_breaker_window_seconds)
    return None


def _error_response(exc: LLMError) -> JSONResponse:
    headers: dict[str, str] = {}
    retry_after = _retry_after(exc.code)

    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)

    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "message": exc.message},
        headers=headers or None,
    )


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    _user_id: Annotated[str, Depends(authorize_chat)],
) -> ChatResponse:
    message = request.message.strip()

    if not message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Сообщение не должно быть пустым.",
        )

    try:
        llm = build_llm()
    except LLMError as exc:
        logger.error("llm is not available: %s", exc.reason)
        return _error_response(exc)

    history = prepare_history(request)
    parts: list[str] = []

    try:
        async with asyncio.timeout(settings.llm_timeout_seconds):
            async for chunk in llm.stream(message, history):
                parts.append(chunk)
    except LLMError as exc:
        return _error_response(exc)
    except TimeoutError:
        return _error_response(LLMError(LLM_TIMEOUT))

    answer = "".join(parts)

    if not answer:
        return _error_response(LLMError(LLM_UNAVAILABLE, reason="empty answer"))

    return ChatResponse(answer=answer)


@router.post("/stream")
async def chat_stream(
    request: ChatRequest,
    _user_id: Annotated[str, Depends(authorize_chat)],
) -> StreamingResponse:
    message = request.message.strip()

    if not message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Сообщение не должно быть пустым.",
        )

    try:
        llm = build_llm()
    except LLMError as exc:
        logger.error("llm is not available: %s", exc.reason)
        return _error_response(exc)

    history = prepare_history(request)

    async def generate() -> AsyncIterator[str]:
        yield sse_event("status", {"status": "thinking"})

        queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()

        async def pump() -> None:
            try:
                async for chunk in llm.stream(message, history):
                    await queue.put(("token", chunk))
            except LLMError as exc:
                await queue.put(("error", exc.code))
            except Exception:  # noqa: BLE001 - safety net, details stay internal
                logger.error("unexpected llm stream failure")
                await queue.put(("error", LLM_UNAVAILABLE))
            else:
                await queue.put(("done", ""))

        task = asyncio.create_task(pump())
        first_token = True

        try:
            async with asyncio.timeout(settings.llm_timeout_seconds):
                while True:
                    try:
                        kind, payload = await asyncio.wait_for(
                            queue.get(),
                            settings.llm_ping_interval_seconds
                            if first_token
                            else None,
                        )
                    except TimeoutError:
                        yield sse_event("ping", {"status": "ping"})
                        continue

                    if kind == "token":
                        first_token = False
                        yield sse_event("token", {"text": payload})
                    elif kind == "error":
                        yield sse_event(
                            "error",
                            {"code": payload, "message": message_for(payload)},
                        )
                        return
                    else:
                        yield sse_event("done", {"status": "ok"})
                        return
        except TimeoutError:
            yield sse_event(
                "error",
                {"code": LLM_TIMEOUT, "message": message_for(LLM_TIMEOUT)},
            )
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
