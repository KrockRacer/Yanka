MODEL_UNAVAILABLE = "model_unavailable"
QUOTA_EXCEEDED = "quota_exceeded"
LLM_UNAVAILABLE = "llm_unavailable"
PROVIDER_AUTH_ERROR = "provider_auth_error"
LLM_TIMEOUT = "llm_timeout"
DAILY_CAPACITY_REACHED = "daily_capacity_reached"
LLM_REPETITION = "llm_repetition"
LLM_INCOMPLETE = "llm_incomplete"

_MESSAGES = {
    MODEL_UNAVAILABLE: "Модель недоступна. Попробуй ещё раз.",
    QUOTA_EXCEEDED: "Лимит запросов временно исчерпан. Попробуй через минуту.",
    LLM_UNAVAILABLE: "Не удалось получить ответ. Попробуй ещё раз.",
    PROVIDER_AUTH_ERROR: "Сервис временно недоступен. Попробуй позже.",
    LLM_TIMEOUT: "Ответ формируется дольше обычного. Попробуй ещё раз.",
    DAILY_CAPACITY_REACHED: "Дневной лимит сервиса исчерпан. Попробуй позже.",
    LLM_REPETITION: "Модель начала повторяться. Ответ остановлен.",
    LLM_INCOMPLETE: "Ответ достиг ограничения длины и остался незавершённым.",
}

_HTTP_STATUS = {
    MODEL_UNAVAILABLE: 503,
    QUOTA_EXCEEDED: 429,
    LLM_UNAVAILABLE: 503,
    PROVIDER_AUTH_ERROR: 503,
    LLM_TIMEOUT: 504,
    DAILY_CAPACITY_REACHED: 503,
    LLM_REPETITION: 503,
    LLM_INCOMPLETE: 503,
}


def message_for(code: str) -> str:
    return _MESSAGES[code]


class LLMError(Exception):
    """LLM failure with a stable public code and a client-safe message."""

    def __init__(
        self,
        code: str,
        *,
        message: str | None = None,
        http_status: int | None = None,
        transient: bool = False,
        breaker_failure: bool = False,
        retry_after: int | None = None,
        reason: str = "",
    ) -> None:
        super().__init__(message or _MESSAGES[code])
        self.code = code
        self.message = message or _MESSAGES[code]
        self.http_status = http_status or _HTTP_STATUS[code]
        self.transient = transient
        self.breaker_failure = breaker_failure
        self.retry_after = retry_after
        self.reason = reason
