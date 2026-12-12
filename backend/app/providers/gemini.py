import logging
from collections.abc import AsyncIterator, Awaitable, Callable

import httpx
from google import genai
from google.genai import errors, types

from app.core.config import settings
from app.providers.errors import (
    LLM_UNAVAILABLE,
    MODEL_UNAVAILABLE,
    PROVIDER_AUTH_ERROR,
    PROVIDER_REQUEST_ERROR,
    QUOTA_EXCEEDED,
    LLMError,
)
from app.providers.prompts import SYSTEM_INSTRUCTION

logger = logging.getLogger(__name__)

ProviderCallHook = Callable[[], Awaitable[None]]

_THINKING_LEVELS = {
    "low": types.ThinkingLevel.LOW,
    "medium": types.ThinkingLevel.MEDIUM,
    "high": types.ThinkingLevel.HIGH,
}


class GeminiProvider:
    """Одна модель Gemini: streaming, уровень размышления, разбор ошибок."""

    def __init__(
        self,
        model: str,
        on_provider_call: ProviderCallHook | None = None,
    ) -> None:
        if not settings.gemini_api_key.strip():
            raise LLMError(
                LLM_UNAVAILABLE,
                reason="GEMINI_API_KEY is not configured",
            )

        self.model = model
        self.on_provider_call = on_provider_call
        self._client = genai.Client(
            api_key=settings.gemini_api_key,
            # Each request must pass through the budget hook, including retries.
            http_options=types.HttpOptions(
                retry_options=types.HttpRetryOptions(attempts=1)
            ),
        )

    def set_provider_call_hook(self, hook: ProviderCallHook | None) -> None:
        self.on_provider_call = hook

    def _contents(
        self,
        message: str,
        history: list[dict[str, str]] | None,
    ) -> list[types.Content]:
        contents: list[types.Content] = []

        for item in history or []:
            role = "model" if item["role"] == "assistant" else "user"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=item["content"])],
                )
            )

        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=message)],
            )
        )
        return contents

    def _config(self, *, with_thinking: bool) -> types.GenerateContentConfig:
        config = types.GenerateContentConfig(
            max_output_tokens=settings.llm_max_output_tokens,
            temperature=settings.llm_temperature,
            system_instruction=SYSTEM_INSTRUCTION,
        )

        if with_thinking:
            config.thinking_config = types.ThinkingConfig(
                thinking_level=_THINKING_LEVELS[settings.gemini_thinking_level],
            )

        return config

    @staticmethod
    def _is_thinking_level_error(exc: errors.APIError) -> bool:
        if exc.code != 400:
            return False
        text = (exc.message or str(exc)).lower()
        return "thinkinglevel" in "".join(c for c in text if c.isalnum())

    @staticmethod
    def _llm_error(exc: errors.APIError) -> LLMError:
        if exc.code == 404:
            return LLMError(
                MODEL_UNAVAILABLE,
                reason=f"provider 404 {exc.status}",
            )

        if exc.code == 429:
            return LLMError(
                QUOTA_EXCEEDED,
                transient=True,
                breaker_failure=True,
                reason=f"provider 429 {exc.status}",
            )

        if exc.code == 503:
            return LLMError(
                LLM_UNAVAILABLE,
                transient=True,
                breaker_failure=True,
                reason=f"provider 503 {exc.status}",
            )

        if exc.code >= 500:
            return LLMError(
                LLM_UNAVAILABLE,
                transient=True,
                reason=f"provider {exc.code} {exc.status}",
            )

        details = exc.details if isinstance(exc.details, dict) else {}
        error = details.get("error", details)
        reasons = error.get("details") if isinstance(error, dict) else None
        invalid_key = isinstance(reasons, list) and any(
            isinstance(item, dict) and item.get("reason") == "API_KEY_INVALID"
            for item in reasons
        )
        return LLMError(
            PROVIDER_AUTH_ERROR if exc.code in (401, 403) or invalid_key else PROVIDER_REQUEST_ERROR,
            reason=f"provider {exc.code} {exc.status}",
        )

    async def stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        contents = self._contents(message, history)

        for use_thinking in (True, False):
            yielded = False

            if self.on_provider_call is not None:
                await self.on_provider_call()

            try:
                response = await self._client.aio.models.generate_content_stream(
                    model=self.model,
                    contents=contents,
                    config=self._config(with_thinking=use_thinking),
                )

                async for chunk in response:
                    if chunk.text:
                        yielded = True
                        yield chunk.text

                if yielded:
                    return

                raise LLMError(
                    LLM_UNAVAILABLE,
                    reason="empty response from model",
                )

            except errors.APIError as exc:
                if use_thinking and not yielded and self._is_thinking_level_error(exc):
                    logger.warning(
                        "gemini model %s rejected the thinking level (HTTP %s): "
                        "retrying once without it",
                        self.model,
                        exc.code,
                    )
                    continue

                raise self._llm_error(exc) from exc

            except httpx.HTTPError as exc:
                raise LLMError(
                    LLM_UNAVAILABLE,
                    transient=True,
                    reason=f"network error {type(exc).__name__}",
                ) from exc
