from app.core.config import settings
from app.providers.base import BaseAIProvider
from app.providers.gemini import GeminiProvider
from app.providers.mistral import MistralProvider


def build_providers() -> list[BaseAIProvider]:
    """Build the configured provider chain, primary first."""
    if settings.llm_default_provider == "mistral":
        provider_classes: list[type[BaseAIProvider]] = [MistralProvider, GeminiProvider]
    else:
        provider_classes = [GeminiProvider, MistralProvider]

    if not settings.llm_fallback_enabled:
        provider_classes = provider_classes[:1]

    available: list[BaseAIProvider] = []
    for provider_class in provider_classes:
        try:
            available.append(provider_class())
        except RuntimeError:
            continue

    if not available:
        raise RuntimeError("Няма наладкаваных AI-правайдараў")

    return available
