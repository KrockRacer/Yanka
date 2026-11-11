from app.providers.base import BaseAIProvider
from app.providers.gemini import GeminiProvider


def build_providers() -> list[BaseAIProvider]:
    """Build the configured provider chain, primary first."""
    try:
        return [GeminiProvider()]
    except RuntimeError as exc:
        raise RuntimeError("Няма наладкаваных AI-правайдараў") from exc
