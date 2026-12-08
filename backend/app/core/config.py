import logging
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    app_name: str = "Yanka"
    app_env: Literal["development", "test", "production"] = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"
    firebase_project_id: str = ""
    firestore_database_id: str | None = None
    mail_enabled: bool = False
    mail_public_origin: str = ""
    mail_action_host: str = ""
    mail_smtp_host: str = ""
    mail_smtp_port: int = 587
    mail_smtp_user: str = ""
    mail_smtp_password: SecretStr = SecretStr("")
    mail_from: str = ""
    chat_rate_limit_window_seconds: int = Field(default=60, ge=1)
    cors_allowed_origins: str = "http://localhost:5173"

    # Guest and daily limits storage
    guest_db_path: str = "data/limits.sqlite3"
    rate_limit_salt: str = ""
    daily_reset_tz: str = "Europe/Minsk"

    # Chat limits
    guest_message_limit: int = Field(default=7, ge=0)
    guest_rate_per_minute: int = Field(default=3, ge=1)
    user_rate_per_minute: int = Field(default=10, ge=1)
    guest_ip_rate_per_minute: int = Field(default=10, ge=1)
    user_ip_rate_per_minute: int = Field(default=30, ge=1)
    user_daily_limit: int = Field(default=150, ge=1)
    guest_ip_daily_limit: int = Field(default=30, ge=1)
    global_daily_limit: int = Field(default=1500, ge=1)
    chat_kill_switch: bool = False
    kill_switch_file: str = ""

    knowledge_enabled: bool = False
    knowledge_user_agent: str = "YankaAI/0.1 (https://github.com/KrockRacer/Yanka)"
    knowledge_cache_entries: int = Field(default=128, ge=1, le=512)
    knowledge_cache_seconds: int = Field(default=900, ge=1, le=3600)
    knowledge_timeout_seconds: float = Field(default=7, gt=0, le=12)
    language_rules_enabled: bool = False
    language_rules_db_path: str = "data/knowledge/language.sqlite3"
    education_enabled: bool = False
    education_db_path: str = "data/knowledge/education/education.sqlite3"
    education_max_context_chars: int = Field(default=4800, ge=500, le=12000)
    education_search_timeout: float = Field(default=0.25, gt=0, le=2)
    education_max_results: int = Field(default=5, ge=1, le=5)
    education_max_database_bytes: int = Field(default=500 * 1024 * 1024, ge=1048576, le=524288000)

    # Gemini API
    gemini_api_key: str = ""

    # Gemini models. Names live only in the server .env; no code defaults.
    gemini_model: str = Field(min_length=1)
    gemini_fallback_model: str = ""
    gemini_thinking_level: Literal["low", "medium", "high"] = "low"

    # LLM behaviour
    llm_first_token_budget_seconds: float = Field(default=20.0, gt=0)
    llm_first_token_total_seconds: float = Field(default=24.0, gt=0)
    llm_timeout_seconds: float = Field(default=110.0, gt=0)
    llm_max_output_tokens: int = Field(default=2048, ge=1)
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    llm_ping_interval_seconds: float = Field(default=10.0, gt=0)
    llm_breaker_threshold: int = Field(default=3, ge=1)
    llm_breaker_window_seconds: float = Field(default=60.0, gt=0)

    # Experimental local generator. The public chat still builds Gemini.
    local_llm_enabled: bool = False
    local_llm_style_experiment: bool = False
    local_llm_adapted_enabled: bool = False
    local_llm_port: int = Field(default=8091, ge=1, le=65535)
    local_llm_max_waiting: int = Field(default=2, ge=0, le=8)
    local_llm_queue_timeout: float = Field(default=10, gt=0)
    local_llm_first_token_timeout: float = Field(default=45, gt=0)
    local_llm_request_timeout: float = Field(default=180, gt=0)
    local_llm_max_tokens: int = Field(default=384, ge=1, le=2048)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    def model_post_init(self, __context: Any, /) -> None:
        if self.gemini_model.endswith("-latest"):
            logger.warning(
                "GEMINI_MODEL '%s' ends with -latest: the provider can switch such "
                "aliases without notice, pin an exact model version",
                self.gemini_model,
            )

        if self.gemini_fallback_model.endswith("-latest"):
            logger.warning(
                "GEMINI_FALLBACK_MODEL '%s' ends with -latest: the provider can "
                "switch such aliases without notice, pin an exact model version",
                self.gemini_fallback_model,
            )

        if (
            self.gemini_fallback_model
            and self.gemini_fallback_model == self.gemini_model
        ):
            logger.warning(
                "GEMINI_FALLBACK_MODEL equals GEMINI_MODEL '%s': "
                "the fallback model is disabled",
                self.gemini_model,
            )

    @property
    def fallback_model(self) -> str | None:
        """Fallback model name, or None when it is unset or disabled."""
        if self.gemini_fallback_model and self.gemini_fallback_model != self.gemini_model:
            return self.gemini_fallback_model
        return None


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
