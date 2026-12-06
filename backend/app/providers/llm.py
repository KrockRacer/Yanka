import asyncio
import contextlib
import logging
import random
import time
from collections import deque
from collections.abc import AsyncIterator, Callable

from app.core.config import settings
from app.providers.errors import LLM_TIMEOUT, LLM_UNAVAILABLE, QUOTA_EXCEEDED, LLMError
from app.providers.gemini import GeminiProvider, ProviderCallHook
from app.providers.prompts import ResponseLanguage

logger = logging.getLogger(__name__)

RETRY_PAUSE_MAX_SECONDS = 1.5
FALLBACK_BUDGET_SHARE = 1 / 3


class CircuitBreaker:
    """Предохранитель в памяти процесса.

    После порогового числа отказов основной модели за окно отправляет запросы
    сразу на запасную модель на время окна, затем снова допускает основную.
    """

    def __init__(
        self,
        threshold: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.threshold = threshold
        self.window_seconds = window_seconds
        self._clock = clock
        self._failures: deque[float] = deque()
        self._open_until = 0.0

    def allow_primary(self) -> bool:
        return self._clock() >= self._open_until

    def record_failure(self) -> bool:
        now = self._clock()
        self._failures.append(now)

        while self._failures and now - self._failures[0] >= self.window_seconds:
            self._failures.popleft()

        if len(self._failures) >= self.threshold:
            self._open_until = now + self.window_seconds
            self._failures.clear()
            return True

        return False

    def reset(self) -> None:
        self._failures.clear()
        self._open_until = 0.0


_breaker = CircuitBreaker(
    threshold=settings.llm_breaker_threshold,
    window_seconds=settings.llm_breaker_window_seconds,
)


class GeminiLLM:
    """Основная модель Gemini с одним коротким повтором и быстрой запасной."""

    def __init__(
        self,
        primary: GeminiProvider,
        fallback: GeminiProvider | None,
        breaker: CircuitBreaker,
        *,
        first_token_budget_seconds: float,
        first_token_total_seconds: float = 24.0,
        retry_pause_max_seconds: float = RETRY_PAUSE_MAX_SECONDS,
        on_provider_call: ProviderCallHook | None = None,
    ) -> None:
        self.primary = primary
        self.fallback = fallback
        self.breaker = breaker
        self.first_token_budget_seconds = first_token_budget_seconds
        self.first_token_total_seconds = first_token_total_seconds
        self.retry_pause_max_seconds = retry_pause_max_seconds
        self.set_provider_call_hook(on_provider_call)

    def set_provider_call_hook(self, hook: ProviderCallHook | None) -> None:
        self.on_provider_call = hook

        for provider in (self.primary, self.fallback):
            setter = getattr(provider, "set_provider_call_hook", None)
            if setter is not None:
                setter(hook)

    async def _stream_attempt(
        self,
        provider: GeminiProvider,
        message: str,
        history: list[dict[str, str]] | None,
        response_language: ResponseLanguage,
        first_token_timeout: float,
    ) -> AsyncIterator[str]:
        generator = provider.stream(message, history, response_language=response_language)

        try:
            try:
                first = await asyncio.wait_for(
                    anext(generator),
                    first_token_timeout,
                )
            except TimeoutError:
                raise LLMError(
                    LLM_TIMEOUT,
                    transient=True,
                    breaker_failure=True,
                    reason="first token budget exceeded",
                ) from None
            except StopAsyncIteration:
                raise LLMError(
                    LLM_UNAVAILABLE,
                    reason="empty response from model",
                ) from None

            yield first

            async for chunk in generator:
                yield chunk
        finally:
            with contextlib.suppress(Exception):
                await generator.aclose()

    async def stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
        *,
        response_language: ResponseLanguage = "be",
    ) -> AsyncIterator[str]:
        attempts: list[tuple[str, GeminiProvider]] = []

        if self.breaker.allow_primary() or self.fallback is None:
            attempts.append(("primary", self.primary))
        else:
            logger.info("circuit breaker open: skipping the primary model")

        if self.fallback is not None:
            attempts.append(("fallback", self.fallback))

        last_error: LLMError | None = None
        yielded = False
        deadline = time.monotonic() + self.first_token_total_seconds
        primary_deadline = deadline
        if self.fallback is not None:
            # Keep time for the fallback even after a slow primary retry.
            primary_deadline -= min(
                self.first_token_budget_seconds,
                self.first_token_total_seconds * FALLBACK_BUDGET_SHARE,
            )

        for role, provider in attempts:
            tries = 2 if role == "primary" else 1
            provider_deadline = primary_deadline if role == "primary" else deadline

            for try_number in range(1, tries + 1):
                remaining = provider_deadline - time.monotonic()
                if remaining <= 0:
                    break
                if try_number > 1:
                    pause = random.uniform(0, self.retry_pause_max_seconds)
                    if pause >= remaining:
                        break
                    await asyncio.sleep(pause)

                started = time.monotonic()
                remaining = provider_deadline - started
                if remaining <= 0:
                    break

                try:
                    async for chunk in self._stream_attempt(
                        provider, message, history, response_language,
                        min(remaining, self.first_token_budget_seconds),
                    ):
                        yielded = True
                        yield chunk
                    return
                except LLMError as exc:
                    if yielded:
                        raise

                    last_error = exc

                    if role == "primary" and exc.breaker_failure:
                        self.breaker.record_failure()

                    logger.warning(
                        "llm attempt failed role=%s model=%s attempt=%d "
                        "code=%s elapsed=%.2fs",
                        role,
                        provider.model,
                        try_number,
                        exc.code,
                        time.monotonic() - started,
                    )

                    if not exc.transient:
                        raise
                    if exc.code in {LLM_TIMEOUT, QUOTA_EXCEEDED}:
                        break

        if time.monotonic() >= deadline:
            raise LLMError(LLM_TIMEOUT, reason="shared first token budget exceeded")
        raise last_error if last_error is not None else LLMError(LLM_UNAVAILABLE)


def build_llm() -> GeminiLLM:
    primary = GeminiProvider(settings.gemini_model)
    fallback = (
        GeminiProvider(settings.fallback_model) if settings.fallback_model else None
    )

    return GeminiLLM(
        primary,
        fallback,
        _breaker,
        first_token_budget_seconds=settings.llm_first_token_budget_seconds,
        first_token_total_seconds=settings.llm_first_token_total_seconds,
    )
