"""Loopback-only experimental chat. The production chat keeps its own router."""

import asyncio
import json
import re
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from app.api.routes.chat import (
    ChatRequest,
    _chat_plan,
    _clarification,
    _lookup_knowledge,
    prepare_history,
    sse_event,
)
from app.core.config import settings
from app.knowledge.grounded import NO_EVIDENCE, grounded_answer
from app.knowledge.language_query import local_paragraph_question
from app.knowledge.local_routing import (
    LOCAL_REPLIES,
    adapt_search,
    direct_paragraph_query,
    direct_reply,
    heritage_followup,
)
from app.knowledge.service import language_provider
from app.providers.errors import LLM_INCOMPLETE, LLM_REPETITION, LLM_TIMEOUT, LLMError
from app.providers.local_llm import build_local_llm

router = APIRouter(prefix="/experimental/local/chat", tags=["local-experiment"])
MAX_BODY = 128 * 1024
MAX_LOCAL_HISTORY = 6000
LOOPBACK = {"127.0.0.1", "::1"}
ORIGIN = {"http://127.0.0.1:5173", "http://localhost:5173"}
FACTUAL = re.compile(r"^(?:хто|кто|калі|когда|дзе|где|у якім годзе|в каком году|who|when|where)\b", re.IGNORECASE)


def require_loopback(request: Request) -> None:
    origin = request.headers.get("origin")
    if (
        settings.app_env != "development" or not settings.local_llm_enabled
        or request.client is None or request.client.host not in LOOPBACK
        or request.url.hostname not in LOOPBACK | {"localhost"}
        or origin is not None and origin not in ORIGIN
    ):
        raise HTTPException(404)


async def read_chat(request: Request) -> ChatRequest:
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415)
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY:
            raise HTTPException(413)
        body += chunk
    try:
        return ChatRequest.model_validate_json(body)
    except ValidationError:
        raise HTTPException(422, "Invalid local chat request") from None


def local_history(request: ChatRequest) -> list[dict[str, str]]:
    result = []
    remaining = MAX_LOCAL_HISTORY
    for item in reversed(prepare_history(request)):
        if len(item["content"]) > remaining:
            break
        result.append(item)
        remaining -= len(item["content"])
    return result[::-1]


NO_EVIDENCE_TEXT = {
    "be": NO_EVIDENCE,
    "ru": "В найденных материалах нет достаточного подтверждения для ответа.",
    "en": "The retrieved materials do not contain enough evidence to answer.",
}
INCOMPLETE_TEXT = {
    LLM_REPETITION: {
        "be": "Мадэль пачала паўтарацца. Адказ перапынены.",
        "ru": "Модель начала повторяться. Ответ остановлен.",
        "en": "The model started repeating itself. The response was stopped.",
    },
    LLM_INCOMPLETE: {
        "be": "Адказ перапынены праз абмежаванне даўжыні.",
        "ru": "Ответ остановлен из-за ограничения длины.",
        "en": "The response reached its length limit.",
    },
}


async def local_events(request: ChatRequest, locale: str, *, adapted: bool) -> AsyncIterator[str]:
    history = local_history(request)
    message = heritage_followup(request.message.strip(), history)
    routed_message = local_paragraph_question(message)
    plan = adapt_search(_chat_plan(routed_message, history), message,
                        education=settings.education_enabled, wikipedia=settings.knowledge_enabled)
    clarify = _clarification(plan, request.response_language)
    direct = direct_reply(message)
    metadata = {"status": "ok", "provider": "local", "model_profile": "adapted" if adapted else "base"}
    yield sse_event("status", {"status": "thinking"})
    try:
        async with asyncio.timeout(settings.local_llm_request_timeout):
            if direct:
                metadata["answer_mode"] = direct
                yield sse_event("token", {"text": LOCAL_REPLIES[direct][locale]})
            elif clarify:
                metadata["answer_mode"] = "clarification"
                yield sse_event("token", {"text": clarify})
            elif (
                plan.queries or plan.language_query or plan.education_query or plan.education_disabled
                or plan.topic != "general" or FACTUAL.match(message)
            ):
                searching = ("searching_education" if plan.education_query else
                             "searching_language" if plan.language_query else "searching")
                yield sse_event("status", {"status": searching})
                paragraph = direct_paragraph_query(message, routed_message, plan)
                if paragraph and plan.language_query is not None:
                    knowledge = await language_provider().lookup(plan.language_query, full_paragraph=True)
                else:
                    knowledge = await _lookup_knowledge(plan)
                yield sse_event("status", {"status": "thinking"})
                result = await grounded_answer(paragraph or message, knowledge, None, strategy="adaptation")
                metadata.update(
                    answer_mode=result.method, education_status=knowledge.education_status,
                    knowledge_status=knowledge.status, knowledge_source=knowledge.source_kind,
                    found_source_count=len(result.found_sources),
                    sources=[asdict(item) for item in result.used_sources],
                    confirmed_excerpt_count=len(result.confirmed_excerpts),
                )
                answer = NO_EVIDENCE_TEXT[locale] if result.method == "abstain" else result.text
                if any(source.kind == "literary_work" for source in result.used_sources):
                    # Preserve the verse line breaks when Markdown renders the quotation.
                    answer = answer.replace("\n", "  \n")
                yield sse_event("token", {"text": answer})
            else:
                metadata["answer_mode"] = "generated"
                # Always build the envelope server-side, including when a user types JSON.
                payload = json.dumps({"user_question": message, "untrusted_reference_passages": []}, ensure_ascii=False)
                async with aclosing(build_local_llm().stream(
                    payload, history, response_language=request.response_language, adapted=adapted,
                )) as stream:
                    async for text in stream:
                        yield sse_event("token", {"text": text})
    except (TimeoutError, LLMError) as error:
        code = error.code if isinstance(error, LLMError) else LLM_TIMEOUT
        detail = INCOMPLETE_TEXT.get(code)
        yield sse_event("error", {"code": code, **({"detail": detail[locale]} if detail else {})})
        return
    yield sse_event("done", metadata)


@router.post("/stream")
async def local_stream(request: Request) -> StreamingResponse:
    require_loopback(request)
    profile = request.query_params.get("profile", "base")
    if profile != "base" and (profile != "adapted" or not settings.local_llm_adapted_enabled):
        raise HTTPException(404)
    chat = await read_chat(request)
    if not chat.message.strip():
        raise HTTPException(422, "Empty local chat message")
    locale = request.query_params.get("locale", chat.response_language)
    if locale not in NO_EVIDENCE_TEXT:
        locale = chat.response_language
    return StreamingResponse(
        local_events(chat, locale, adapted=profile == "adapted"), media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
