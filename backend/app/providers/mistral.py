import json
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings
from app.providers.base import BaseAIProvider
from app.providers.prompts import SYSTEM_INSTRUCTION

MISTRAL_API_URL = "https://api.mistral.ai/v1/chat/completions"


class MistralProvider(BaseAIProvider):
    """Mistral fallback provider with streaming support."""

    name = "mistral"

    def __init__(self) -> None:
        if not settings.mistral_api_key:
            raise RuntimeError("MISTRAL_API_KEY не зададзены ў .env")

        self.last_used_model: str | None = None

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {settings.mistral_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _messages(
        self,
        message: str,
        history: list[dict[str, str]] | None,
    ) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": SYSTEM_INSTRUCTION}]

        for item in history or []:
            content = item["content"].strip()
            if not content:
                continue
            role = "assistant" if item["role"] == "assistant" else "user"
            messages.append({"role": role, "content": content})

        messages.append({"role": "user", "content": message})
        return messages

    def _payload(
        self,
        message: str,
        history: list[dict[str, str]] | None,
        *,
        stream: bool,
    ) -> dict[str, object]:
        return {
            "model": settings.mistral_model,
            "messages": self._messages(message, history),
            "max_tokens": settings.llm_max_output_tokens,
            "stream": stream,
        }

    @staticmethod
    def _error_detail(status_code: int, body: bytes) -> str:
        try:
            payload = json.loads(body)
        except (TypeError, ValueError):
            payload = None

        detail = ""
        if isinstance(payload, dict):
            message = payload.get("message")
            if isinstance(message, str):
                detail = message
            else:
                error = payload.get("error")
                if isinstance(error, dict) and isinstance(error.get("message"), str):
                    detail = error["message"]

        if not detail:
            detail = body.decode("utf-8", errors="replace").strip()[:500]

        return f"Mistral API ({status_code}): {detail or 'unknown error'}"

    async def generate(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(settings.llm_timeout_seconds)
            ) as client:
                response = await client.post(
                    MISTRAL_API_URL,
                    headers=self._headers(),
                    json=self._payload(message, history, stream=False),
                )

                if response.status_code >= 400:
                    raise RuntimeError(
                        self._error_detail(response.status_code, response.content)
                    )

                data = response.json()
        except httpx.HTTPError as exc:
            raise RuntimeError("Не ўдалося атрымаць адказ ад Mistral") from exc
        except ValueError as exc:
            raise RuntimeError("Mistral вярнуў некарэктны адказ") from exc

        choices = data.get("choices") if isinstance(data, dict) else None
        choice = choices[0] if isinstance(choices, list) and choices else None
        answer = choice.get("message", {}).get("content") if isinstance(choice, dict) else None

        if not isinstance(answer, str) or not answer.strip():
            raise RuntimeError("Mistral вярнуў пусты адказ")

        self.last_used_model = settings.mistral_model
        return answer

    async def generate_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        received_text = False

        try:
            async with (
                httpx.AsyncClient(
                    timeout=httpx.Timeout(settings.llm_timeout_seconds)
                ) as client,
                client.stream(
                    "POST",
                    MISTRAL_API_URL,
                    headers=self._headers(),
                    json=self._payload(message, history, stream=True),
                ) as response,
            ):
                if response.status_code >= 400:
                    body = await response.aread()
                    raise RuntimeError(
                        self._error_detail(response.status_code, body)
                    )

                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue

                    raw = line[5:].strip()
                    if not raw or raw == "[DONE]":
                        continue

                    try:
                        event = json.loads(raw)
                    except ValueError:
                        continue

                    choices = event.get("choices")
                    if not isinstance(choices, list) or not choices:
                        continue

                    choice = choices[0]
                    delta = choice.get("delta") if isinstance(choice, dict) else None
                    text = delta.get("content") if isinstance(delta, dict) else None

                    if isinstance(text, str) and text:
                        received_text = True
                        yield text

        except httpx.HTTPError as exc:
            raise RuntimeError("Не ўдалося атрымаць патокавы адказ ад Mistral") from exc

        if not received_text:
            raise RuntimeError("Mistral вярнуў пусты адказ")

        self.last_used_model = settings.mistral_model
