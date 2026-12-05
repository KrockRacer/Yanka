from dataclasses import dataclass
from typing import Literal, Protocol

SourceKind = Literal["wikipedia", "language_rule", "education"]
CitationKind = Literal[
    "wikipedia", "language_rule", "textbook", "literary_work", "curriculum", "educational_resource",
]


@dataclass(frozen=True)
class Citation:
    title: str
    url: str
    revision_url: str
    updated_at: str
    license_url: str
    kind: CitationKind = "wikipedia"
    paragraph: int | None = None
    rule_title: str | None = None
    revision: str | None = None
    subject: str | None = None
    grade: int | None = None
    author: str | None = None
    year: int | None = None
    chapter: str | None = None
    part: str | None = None
    printed_page: int | None = None
    pdf_page: int | None = None
    exercise: int | None = None


@dataclass(frozen=True)
class Article:
    source: Citation
    text: str


class KnowledgeProvider(Protocol):
    async def find(self, topic: str) -> list[Article]: ...


class SourceUnavailable(Exception):
    """Source could not return a usable response."""
