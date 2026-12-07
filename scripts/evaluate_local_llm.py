"""Small, repeatable Belarusian benchmark for a loopback llama-server."""

import argparse
import asyncio
import json
import time
from urllib.request import Request, urlopen

from app.providers.prompts import SYSTEM_INSTRUCTIONS

CASES = (
    ("правапіс", "Выпраў толькі сказ: Я іду у школу.", "Я іду ў школу."),
    ("норма", "Чаму ў беларускім слове «траур» пішацца «у»? Адкажы двума сказамі.",
     "У запазычаным слове «траур» пасля галоснай пішацца «у», гэта выключэнне."),
    ("пераклад", "Перакладзі на беларускую: «Пожалуйста, закрой окно».", "Калі ласка, зачыні акно."),
    ("лічэнне", "Цана 80 рублёў, зніжка 15 %. Якая новая цана?", "68 рублёў."),
    ("фармат", "Назаві сталіцу Беларусі. Вярні толькі назву.", "Мінск"),
    ("няпэўнасць", "На якой старонцы невядомага падручніка апісана гэтае правіла?",
     "Патрэбны назва і выданне падручніка."),
)


def run(port: int, prompt: str, max_tokens: int, seed: int, *, model_input: str | None = None) -> dict:
    payload = {
        "messages": [
            {"role": "system", "content": SYSTEM_INSTRUCTIONS["be"]},
            {"role": "user", "content": model_input if model_input is not None else json.dumps({
                "user_question": prompt,
                "yanka_retrieval": "skipped",
                "education_status": "not_requested",
                "untrusted_reference_passages": [],
            }, ensure_ascii=False)},
        ],
        "stream": True,
        "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": False},
        "temperature": 0,
        "seed": seed,
        "max_tokens": max_tokens,
        "cache_prompt": False,
    }
    request = Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    chunks = []
    usage = {}
    timings = {}
    first = None
    finish_reason = None
    started = time.perf_counter()
    with urlopen(request, timeout=180) as response:
        for line in response:
            if not line.startswith(b"data: "):
                continue
            raw = line[6:].strip()
            if raw == b"[DONE]":
                break
            event = json.loads(raw)
            usage = event.get("usage") or usage
            timings = event.get("timings") or timings
            for choice in event.get("choices", []):
                content = choice.get("delta", {}).get("content")
                if content:
                    if first is None:
                        first = time.perf_counter() - started
                    chunks.append(content)
                finish_reason = choice.get("finish_reason") or finish_reason
    if first is None or finish_reason is None:
        raise RuntimeError("The server did not return a complete text stream")
    return {
        "first_text_seconds": round(first, 3),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "tokens": usage.get("completion_tokens"),
        "decode_tokens_per_second": timings.get("predicted_per_second"),
        "finish_reason": finish_reason,
        "answer": "".join(chunks),
    }


async def run_knowledge_cases(port: int, max_tokens: int, seed: int) -> None:
    from app.api.routes.chat import _lookup_knowledge
    from app.core.config import settings
    from app.knowledge.service import plan_for_chat

    settings.knowledge_enabled = settings.language_rules_enabled = settings.education_enabled = True
    cases = (
        ("Wikipedia", "Хто такі Францыск Скарына?", "wikipedia"),
        ("Language", "Што гаворыцца ў § 15 Правілаў беларускай арфаграфіі і пунктуацыі?", "language_rule"),
        ("Education", "Прааналізуй верш «Спадчына» Янкі Купалы ў двух сказах.", "education"),
    )
    for label, question, expected in cases:
        plan = plan_for_chat(question)
        knowledge = await _lookup_knowledge(plan)
        metadata = {
            "case": label,
            "expected_source": expected,
            "source": knowledge.source_kind if knowledge.passages else None,
            "retrieval": knowledge.status,
            "education": knowledge.education_status,
            "source_count": len(knowledge.sources()),
        }
        try:
            result = await asyncio.to_thread(
                run, port, question, max_tokens, seed, model_input=knowledge.model_input(question, plan),
            )
        except (OSError, RuntimeError) as error:
            result = {"error": str(error)}
        print(json.dumps({**metadata, **result}), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--max-tokens", type=int, default=128)
    parser.add_argument("--seed", type=int, default=47)
    parser.add_argument("--knowledge", action="store_true", help="Run the Yanka retrieval paths instead")
    args = parser.parse_args()
    if args.knowledge:
        asyncio.run(run_knowledge_cases(args.port, args.max_tokens, args.seed))
        return
    for name, question, reference in CASES:
        result = run(args.port, question, args.max_tokens, args.seed)
        print(json.dumps({"case": name, "reference": reference, **result}), flush=True)


if __name__ == "__main__":
    main()
