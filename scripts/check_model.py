"""Quick health check for a Gemini model.

Usage:
    python scripts/check_model.py [model]

Sends one short request. Configuration (including secrets) is read from the
root .env file; nothing sensitive is printed.
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import settings
from app.providers.errors import LLMError
from app.providers.gemini import GeminiProvider

PROMPT = "Reply with the single word: ok"


def emit(line: str) -> None:
    sys.stdout.write(f"{line}\n")
    sys.stdout.flush()


async def check(model: str) -> int:
    provider = GeminiProvider(model)
    started = time.monotonic()
    length = 0

    try:
        async for chunk in provider.stream(PROMPT):
            length += len(chunk)
    except LLMError as exc:
        emit(f"FAIL {model}: {exc.code} ({exc.reason})")
        return 1

    elapsed = time.monotonic() - started
    emit(f"OK {model}: {length} chars in {elapsed:.2f}s")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send one short request to a Gemini model.",
    )
    parser.add_argument(
        "model",
        nargs="?",
        default=None,
        help="model name; defaults to GEMINI_MODEL",
    )
    args = parser.parse_args()

    model = args.model or settings.gemini_model
    return asyncio.run(check(model))


if __name__ == "__main__":
    raise SystemExit(main())
