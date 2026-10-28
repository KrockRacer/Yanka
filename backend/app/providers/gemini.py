from collections.abc import AsyncIterator

from google import genai
from google.genai import errors, types

from app.core.config import settings
from app.providers.base import BaseAIProvider
from app.providers.prompts import SYSTEM_INSTRUCTION


class GeminiProvider(BaseAIProvider):
    """Gemini з аўтаматычным выбарам мадэлі і streaming."""

    name = "gemini"

    def __init__(self) -> None:
        if not settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY не зададзены ў .env")

        self.client = genai.Client(api_key=settings.gemini_api_key)
        self.last_used_model: str | None = None
        self.current_model: str | None = None

    def _build_contents(
        self,
        message: str,
        history: list[dict[str, str]] | None,
    ) -> list[types.Content]:
        contents: list[types.Content] = []

        for item in history or []:
            role = "model" if item["role"] == "assistant" else "user"
            contents.append(
                types.Content(
                    role=role,
                    parts=[types.Part.from_text(text=item["content"])],
                )
            )

        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=message)],
            )
        )
        return contents

    def _generation_config(self) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            max_output_tokens=settings.llm_max_output_tokens,
            system_instruction=SYSTEM_INSTRUCTION,
        )

    def _models(self, message: str) -> list[str]:
        """Выбірае мадэль паводле тыпу запыту."""
        text = message.casefold()

        coding_keywords = (
            "python", "javascript", "typescript", "react",
            "fastapi", "sql", "код", "code", "праграм",
            "ошибка", "памылка", "debug", "api", "backend",
        )
        complex_keywords = (
            "проанализируй", "прааналізуй", "сравни", "параўнай",
            "архитектура", "архітэктура", "оптимизируй",
            "аптымізуй", "разработай", "распрацуй",
            "пошагово", "пакрокава", "алгоритм", "алгарытм",
        )

        is_complex = (
            len(message) > 1200
            or any(word in text for word in complex_keywords)
        )
        is_coding = any(word in text for word in coding_keywords)

        lite = settings.gemini_fallback_model
        flash = settings.gemini_model
        gemma = settings.gemini_gemma_model

        if is_complex or is_coding:
            preferred = [flash, gemma, lite]
        else:
            preferred = [lite, flash, gemma]

        models = list(dict.fromkeys(preferred))
        return models if settings.llm_fallback_enabled else models[:1]

    async def generate(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> str:
        last_error: Exception | None = None
        contents = self._build_contents(message, history)

        for model in self._models(message):
            self.current_model = model

            try:
                response = await self.client.aio.models.generate_content(
                    model=model,
                    contents=contents,
                    config=self._generation_config(),
                )
                answer = response.text

                if not answer:
                    raise RuntimeError("Gemini вярнуў пусты адказ")

                self.last_used_model = model
                return answer

            except (errors.APIError, RuntimeError, ValueError) as exc:
                last_error = exc

        self.current_model = None
        raise RuntimeError(
            "Не ўдалося атрымаць адказ ні ад адной мадэлі Gemini"
        ) from last_error

    async def generate_stream(
        self,
        message: str,
        history: list[dict[str, str]] | None = None,
    ) -> AsyncIterator[str]:
        last_error: Exception | None = None
        contents = self._build_contents(message, history)

        for model in self._models(message):
            self.current_model = model
            received_text = False

            try:
                stream = await self.client.aio.models.generate_content_stream(
                    model=model,
                    contents=contents,
                    config=self._generation_config(),
                )

                async for chunk in stream:
                    if chunk.text:
                        received_text = True
                        yield chunk.text

                if received_text:
                    self.last_used_model = model
                    self.current_model = None
                    return

                last_error = RuntimeError(
                    f"Мадэль {model} вярнула пусты адказ"
                )

            except (errors.APIError, RuntimeError, ValueError) as exc:
                if received_text:
                    self.last_used_model = model
                    self.current_model = None
                    raise RuntimeError(
                        "Паток адказу быў перапынены"
                    ) from exc

                last_error = exc

        self.current_model = None
        raise RuntimeError(
            "Не ўдалося атрымаць патокавы адказ ні ад адной мадэлі Gemini"
        ) from last_error
