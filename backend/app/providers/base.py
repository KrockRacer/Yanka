
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class BaseAIProvider(ABC):
    """Агульны інтэрфейс для AI-правайдараў."""

    name: str
    last_used_model: str | None = None

    @abstractmethod
    async def generate(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        """Генеруе адказ з улікам гісторыі."""
        raise NotImplementedError

    @abstractmethod
    async def generate_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        """Генеруе адказ часткамі."""
        raise NotImplementedError
