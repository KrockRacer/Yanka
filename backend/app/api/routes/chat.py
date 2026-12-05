import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator
from dataclasses import asdict
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from app.core.auth import ChatAccess, authorize_chat, get_limit_store
from app.core.config import settings
from app.core.limits import LimitExceeded
from app.knowledge.language_output import verified_paragraphs
from app.knowledge.models import Citation, SourceKind
from app.knowledge.retrieval import KnowledgeResult, SearchPlan, SearchStatus
from app.knowledge.service import (
    education_provider,
    knowledge_engine,
    language_provider,
    plan_for_chat,
)
from app.providers.errors import (
    DAILY_CAPACITY_REACHED,
    LLM_TIMEOUT,
    LLM_UNAVAILABLE,
    QUOTA_EXCEEDED,
    LLMError,
    message_for,
)
from app.providers.llm import build_llm
from app.providers.prompts import ResponseLanguage

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])
MAX_HISTORY_CHARS = 16_000
DOCUMENT_CLARIFICATION = "Удакладні, калі ласка, з якога дакумента гэты параграф."
EDUCATION_CLARIFICATIONS = {
    "textbook": "Удакладні назву, клас або ISBN падручніка і, калі можаш, дадай умову практыкавання.",
    "grade": "Для гэтага класа няма асобнага курса па гэтым прадмеце ў маёй школьнай базе. Удакладні клас або тэму.",
}
RUSSIAN_EDUCATION_CLARIFICATIONS = {
    "textbook": "Уточни название, класс или ISBN учебника и, если можешь, пришли условие упражнения.",
    "grade": "Для этого класса в моей школьной базе нет отдельного курса по этому предмету. Уточни класс или тему.",
}


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)
    response_language: ResponseLanguage = "be"


class ChatResponse(BaseModel):
    answer: str
    knowledge_status: SearchStatus | None = None
    knowledge_source: SourceKind | None = None
    sources: list[Citation] | None = None


def prepare_history(request: ChatRequest) -> list[dict[str, str]]:
    history = []
    remaining = MAX_HISTORY_CHARS
    for item in reversed(request.history):
        content = item.content.strip()
        if not content:
            continue
        if len(content) > remaining:
            break
        history.append({"role": item.role, "content": content})
        remaining -= len(content)
    return history[::-1]


def sse_event(event: str, data: dict[str, object]) -> str:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n"


def _chat_plan(message: str, history: list[dict[str, str]]) -> SearchPlan:
    previous = next((item["content"] for item in reversed(history) if item["role"] == "user"), "")
    return plan_for_chat(message, previous)

async def _lookup_knowledge(plan: SearchPlan) -> KnowledgeResult:
    language = KnowledgeResult()
    if plan.language_query:
        language = await language_provider().lookup(plan.language_query)
    if plan.education_query:
        budget = 12000 - sum(len(passage.text) for passage in language.passages)
        education = await education_provider().lookup(plan.education_query, budget)
        if education.passages:
            return KnowledgeResult("found", (language.passages + education.passages)[:5], "education")
        if language.passages:
            return language
        if plan.queries:
            wikipedia = await knowledge_engine().lookup(plan)
            if wikipedia.passages:
                return wikipedia
        return education
    if plan.language_query:
        return language
    if plan.queries:
        return await knowledge_engine().lookup(plan)
    return KnowledgeResult()


def _clarification(plan: SearchPlan, response_language: ResponseLanguage) -> str | None:
    if plan.education_clarification:
        clarifications = RUSSIAN_EDUCATION_CLARIFICATIONS if response_language == "ru" else EDUCATION_CLARIFICATIONS
        return clarifications[plan.education_clarification]
    if plan.clarify_document:
        return "Уточни, пожалуйста, из какого документа этот параграф." if response_language == "ru" else DOCUMENT_CLARIFICATION
    return None


def _verified_stream(chunks: AsyncIterator[str], knowledge: KnowledgeResult) -> AsyncIterator[str]:
    if knowledge.source_kind not in {"language_rule", "education"}:
        return chunks
    allowed = frozenset(
        source.paragraph for source in knowledge.sources() if source.paragraph is not None
    )
    return verified_paragraphs(chunks, allowed)


def _retry_after(exc: LLMError) -> int | None:
    if exc.retry_after is not None:
        return exc.retry_after

    if exc.code in (LLM_UNAVAILABLE, QUOTA_EXCEEDED):
        return int(settings.llm_breaker_window_seconds)

    return None


def _attach_provider_call_hook(llm: object, access: ChatAccess | None) -> None:
    if access is None:
        return

    async def reserve_provider_call() -> None:
        try:
            await get_limit_store().reserve_provider_call(settings.global_daily_limit)
        except LimitExceeded as exc:
            raise LLMError(
                DAILY_CAPACITY_REACHED,
                retry_after=exc.retry_after,
                reason="global provider call limit reached",
            ) from None

    setter = getattr(llm, "set_provider_call_hook", None)

    if callable(setter):
        setter(reserve_provider_call)


def _error_response(exc: LLMError) -> JSONResponse:
    headers: dict[str, str] = {}
    retry_after = _retry_after(exc)

    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)

    return JSONResponse(
        status_code=exc.http_status,
        content={"code": exc.code, "message": exc.message},
        headers=headers or None,
    )


async def _release_access(access: ChatAccess | None, *, refund: bool) -> None:
    if access is None:
        return

    try:
        if refund:
            await access.refund()
    finally:
        access.release()


class _StreamGuard:
    """Release the slot and refund only on server errors before the first token."""

    def __init__(self, access: ChatAccess | None) -> None:
        self.access = access
        self.answered = False
        self.refund_allowed = False
        self._closed = False

    def mark_answered(self) -> None:
        self.answered = True

    def mark_server_error(self) -> None:
        if not self.answered:
            self.refund_allowed = True

    async def close(self) -> None:
        if self._closed:
            return

        self._closed = True
        await _release_access(self.access, refund=self.refund_allowed)


@router.post("", response_model=ChatResponse, response_model_exclude_none=True)
async def chat(
    request: ChatRequest,
    access: Annotated[ChatAccess | None, Depends(authorize_chat)],
) -> ChatResponse | JSONResponse:
    answered = False
    refund_allowed = False
    received_token = False

    try:
        message = request.message.strip()

        if not message:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Сообщение не должно быть пустым.",
            )

        history = prepare_history(request)
        plan = _chat_plan(message, history)
        if clarification := _clarification(plan, request.response_language):
            return ChatResponse(answer=clarification)

        try:
            llm = build_llm()
        except LLMError as exc:
            logger.error("llm is not available: %s", exc.reason)
            refund_allowed = True
            return _error_response(exc)

        _attach_provider_call_hook(llm, access)
        knowledge = await _lookup_knowledge(plan)
        parts: list[str] = []

        try:
            async with asyncio.timeout(settings.llm_timeout_seconds):
                chunks = llm.stream(
                    knowledge.model_input(message, plan), history, response_language=request.response_language,
                )
                async for chunk in _verified_stream(chunks, knowledge):
                    received_token = True
                    parts.append(chunk)
        except LLMError as exc:
            refund_allowed = not received_token
            return _error_response(exc)
        except TimeoutError:
            refund_allowed = not received_token
            return _error_response(LLMError(LLM_TIMEOUT))
        except Exception:
            refund_allowed = not received_token
            raise

        answer = "".join(parts)

        if not answer:
            refund_allowed = not received_token
            return _error_response(LLMError(LLM_UNAVAILABLE, reason="empty answer"))

        answered = True
        if knowledge.status != "skipped":
            return ChatResponse(
                answer=answer, knowledge_status=knowledge.status, knowledge_source=knowledge.source_kind,
                sources=list(knowledge.sources()),
            )
        return ChatResponse(answer=answer)
    finally:
        await _release_access(access, refund=refund_allowed and not answered)


@router.post("/stream", response_model=None)
async def chat_stream(
    request: ChatRequest,
    access: Annotated[ChatAccess | None, Depends(authorize_chat)],
) -> StreamingResponse | JSONResponse:
    message = request.message.strip()

    if not message:
        await _release_access(access, refund=False)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Сообщение не должно быть пустым.",
        )

    history = prepare_history(request)
    plan = _chat_plan(message, history)
    clarification = _clarification(plan, request.response_language)
    try:
        llm = None if clarification else build_llm()
    except LLMError as exc:
        logger.error("llm is not available: %s", exc.reason)
        await _release_access(access, refund=True)
        return _error_response(exc)

    if llm is not None:
        _attach_provider_call_hook(llm, access)
    guard = _StreamGuard(access)

    def usage_fields() -> dict[str, object]:
        if access is None or not access.is_guest:
            return {}

        return {
            "remaining": access.remaining,
            "limit": settings.guest_message_limit,
        }

    async def generate() -> AsyncIterator[str]:
        if llm is None:
            try:
                guard.mark_answered()
                yield sse_event("token", {"text": clarification})
                yield sse_event("done", {"status": "ok", **usage_fields()})
            finally:
                await guard.close()
            return
        queue: asyncio.Queue[tuple[str, str | LLMError | KnowledgeResult]] = asyncio.Queue(16)

        async def pump() -> None:
            try:
                if plan.education_query:
                    await queue.put(("status", "searching_education"))
                elif plan.language_query:
                    await queue.put(("status", "searching_language"))
                elif plan.queries:
                    await queue.put(("status", "searching"))
                knowledge = await _lookup_knowledge(plan)
                await queue.put(("status", "thinking"))
                chunks = llm.stream(
                    knowledge.model_input(message, plan), history, response_language=request.response_language,
                )
                async for chunk in _verified_stream(chunks, knowledge):
                    await queue.put(("token", chunk))
            except LLMError as exc:
                await queue.put(("error", exc))
            except Exception:  # noqa: BLE001 - safety net, details stay internal
                logger.error("unexpected llm stream failure")
                await queue.put(("error", LLMError(LLM_UNAVAILABLE)))
            else:
                await queue.put(("done", knowledge))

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

                    if kind == "status":
                        yield sse_event("status", {"status": payload, **usage_fields()})
                    elif kind == "token":
                        first_token = False
                        guard.mark_answered()
                        yield sse_event("token", {"text": payload})
                    elif kind == "error":
                        assert isinstance(payload, LLMError)
                        error_data: dict[str, object] = {
                            "code": payload.code,
                            "message": message_for(payload.code),
                        }
                        retry_after = _retry_after(payload)

                        if retry_after is not None:
                            error_data["retry_after"] = retry_after

                        yield sse_event("error", error_data)
                        guard.mark_server_error()
                        return
                    else:
                        assert isinstance(payload, KnowledgeResult)
                        sources: dict[str, object] = {}
                        if payload.status != "skipped":
                            sources = {
                                "knowledge_status": payload.status,
                                "knowledge_source": payload.source_kind,
                                "sources": [asdict(source) for source in payload.sources()],
                            }
                        yield sse_event(
                            "done",
                            {"status": "ok", **usage_fields(), **sources},
                        )
                        return
        except TimeoutError:
            yield sse_event(
                "error",
                {"code": LLM_TIMEOUT, "message": message_for(LLM_TIMEOUT)},
            )
            guard.mark_server_error()
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await task
            await guard.close()

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
        background=BackgroundTask(guard.close),
    )
