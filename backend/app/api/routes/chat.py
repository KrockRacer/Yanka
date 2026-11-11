import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.auth import authorize_chat
from app.providers.factory import build_providers

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    provider: Literal["gemini", "mistral"]
    model: str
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
        providers = build_providers()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI-провайдеры не настроены. Проверьте API-ключи в .env.",
        ) from exc

    history = prepare_history(request)
    last_error: Exception | None = None

    for provider in providers:
        try:
            answer = await provider.generate(message, history)
            return ChatResponse(
                provider=provider.name,
                model=provider.last_used_model or "",
                answer=answer,
            )
        except (RuntimeError, ValueError) as exc:
            last_error = exc
            logger.warning(
                "Провайдер %s не смог ответить (%s)",
                provider.name,
                type(exc).__name__,
            )

    logger.error(
        "Все AI-провайдеры недоступны (%s)",
        type(last_error).__name__ if last_error else "unknown",
    )
    raise HTTPException(
        status_code=status.HTTP_502_BAD_GATEWAY,
        detail="Не удалось получить ответ от AI-провайдера.",
    ) from None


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
        providers = build_providers()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI-провайдеры не настроены. Проверьте API-ключи в .env.",
        ) from exc

    history = prepare_history(request)

    async def generate() -> AsyncIterator[str]:
        last_error: Exception | None = None

        for provider in providers:
            received_text = False

            try:
                async for chunk in provider.generate_stream(message, history):
                    received_text = True
                    yield sse_event("token", {"text": chunk})

                if provider.last_used_model:
                    yield sse_event(
                        "model",
                        {"model": provider.last_used_model},
                    )

                yield sse_event("done", {"status": "ok"})
                return

            except (RuntimeError, ValueError) as exc:
                last_error = exc
                logger.warning(
                    "Провайдер %s не смог завершить поток (%s)",
                    provider.name,
                    type(exc).__name__,
                )

                if received_text:
                    yield sse_event(
                        "error",
                        {"message": "Поток ответа прерван. Попробуй ещё раз."},
                    )
                    return

        logger.error(
            "Все AI-провайдеры недоступны (%s)",
            type(last_error).__name__ if last_error else "unknown",
        )
        yield sse_event(
            "error",
            {"message": "Не удалось получить ответ от AI-провайдеров."},
        )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
