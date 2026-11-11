
from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Yanka"
    app_env: Literal["development", "test", "production"] = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000
    log_level: str = "INFO"
    firebase_project_id: str = ""
    chat_rate_limit_requests: int = Field(default=10, ge=1)
    chat_rate_limit_window_seconds: int = Field(default=60, ge=1)
    cors_allowed_origins: str = "http://localhost:5173"

    # API keys
    gemini_api_key: str = ""
    mistral_api_key: str = ""
    elevenlabs_api_key: str = ""

    # Gemini models
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.8-flash"
    gemini_gemma_model: str = "gemma-4-31b-it"
    mistral_model: str = "mistral-medium-latest"

    # LLM settings
    llm_default_provider: Literal["gemini", "mistral"] = "gemini"
    llm_fallback_enabled: bool = True
    llm_timeout_seconds: float = 45.0
    llm_max_output_tokens: int = 2048
    llm_max_retries: int = 1

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
