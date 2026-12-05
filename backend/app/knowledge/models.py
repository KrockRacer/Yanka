from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Citation:
    title: str
    url: str
    revision_url: str
    updated_at: str
    license_url: str


@dataclass(frozen=True)
class Article:
    source: Citation
    text: str


class KnowledgeProvider(Protocol):
    async def find(self, topic: str) -> list[Article]: ...


class SourceUnavailable(Exception):
    """Source could not return a usable response."""
