import asyncio
import json
import re

import httpx

from app.knowledge.models import Article, Citation, SourceUnavailable

API_URL = "https://be.wikipedia.org/w/api.php"
MAX_RESPONSE_BYTES = 192_000
MAX_DOCUMENT_CHARS = 15_000
LICENSE_URL = "https://creativecommons.org/licenses/by-sa/4.0/"


class BelarusianWikipedia:
    def __init__(self, user_agent: str, transport: httpx.AsyncBaseTransport | None = None):
        self.user_agent = user_agent
        self.transport = transport

    async def _query(self, client: httpx.AsyncClient, **params: str) -> list[dict]:
        for attempt in range(2):
            try:
                async with client.stream(
                    "GET",
                    API_URL,
                    params={
                        "action": "query", "format": "json", "formatversion": "2",
                        "maxlag": "5", **params,
                    },
                ) as response:
                    # Leave rate-limited Wikimedia endpoints alone for a later request.
                    if response.status_code in {429, 503}:
                        raise SourceUnavailable()
                    response.raise_for_status()
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise SourceUnavailable()
                    content_length = response.headers.get("content-length")
                    if content_length and content_length.isdecimal() and int(content_length) > MAX_RESPONSE_BYTES:
                        raise SourceUnavailable()
                    raw = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        if len(raw) + len(chunk) > MAX_RESPONSE_BYTES:
                            raise SourceUnavailable()
                        raw.extend(chunk)
                data = json.loads(raw)
                if not isinstance(data, dict) or "error" in data:
                    raise SourceUnavailable()
                query = data.get("query", {})
                pages = query.get("pages", []) if isinstance(query, dict) else None
                if not isinstance(pages, list):
                    raise SourceUnavailable()
                return [page for page in pages if isinstance(page, dict)]
            except httpx.TransportError:
                if attempt:
                    raise SourceUnavailable() from None
                await asyncio.sleep(0.2)
            except (httpx.HTTPStatusError, ValueError):
                raise SourceUnavailable() from None
        return []

    @staticmethod
    def _article(page: dict) -> Article | None:
        props = page.get("pageprops")
        if page.get("missing") or (isinstance(props, dict) and "disambiguation" in props):
            return None
        title, text, page_id = page.get("title"), page.get("extract"), page.get("pageid")
        revisions = page.get("revisions")
        revision = revisions[0] if isinstance(revisions, list) and revisions else None
        if not isinstance(revision, dict):
            return None
        revision_id, updated = revision.get("revid"), revision.get("timestamp")
        if (
            type(page_id) is not int or page_id <= 0
            or type(revision_id) is not int or revision_id <= 0
            or not isinstance(updated, str)
            or not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", updated)
            or not isinstance(title, str)
            or not isinstance(text, str)
            or not text.strip()
        ):
            return None
        return Article(
            Citation(
                title=" ".join(title.split())[:180],
                url=f"https://be.wikipedia.org/w/index.php?curid={page_id}",
                revision_url=f"https://be.wikipedia.org/w/index.php?oldid={revision_id}",
                updated_at=updated,
                license_url=LICENSE_URL,
            ),
            text[:MAX_DOCUMENT_CHARS],
        )

    async def find(self, topic: str) -> list[Article]:
        properties = {
            "prop": "extracts|pageprops|revisions",
            "rvprop": "ids|timestamp",
            "explaintext": "1",
            "redirects": "1",
        }
        async with httpx.AsyncClient(
            headers={"User-Agent": self.user_agent, "Accept-Encoding": "identity"},
            timeout=httpx.Timeout(2.5),
            follow_redirects=False,
            trust_env=False,
            transport=self.transport,
        ) as client:
            pages = await self._query(
                client, **properties, generator="search", gsrsearch=topic,
                gsrnamespace="0", gsrlimit="4", exintro="1", exlimit="4", exchars="1200",
            )
            pages.sort(key=lambda page: page["index"] if type(page.get("index")) is int else 99)
            found = [(page["pageid"], article) for page in pages if (article := self._article(page))]
            if not found:
                return []
            found.sort(key=lambda hit: hit[1].source.title.casefold() != topic.casefold())
            page_id = found[0][0]
            articles = [article for _, article in found]
            try:
                detail = await self._query(
                    client, **properties, pageids=str(page_id),
                    exsectionformat="wiki",
                )
            except SourceUnavailable:
                return articles
            if detail and detail[0].get("pageid") == page_id and (full := self._article(detail[0])):
                articles[0] = full
            return articles
