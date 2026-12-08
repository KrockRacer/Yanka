"""Compare one sampling change at a time against the 1.3 local chat payload."""

import argparse
import json
import time
from pathlib import Path

from app.providers.local_prompts import (
    CODE_GUIDANCE,
    CODE_TASK,
    CONTROL_MARKERS,
    LOCAL_SYSTEM,
    PROGRAMMING_SYSTEM,
    STYLE_GUIDANCE,
)

QUESTIONS = (
    "напиши код на c++ сложение матриц",
    "Напішы тры кароткія сказы пра восень.",
    "Вярні толькі наступны лік пасля 8.",
    "Пабудуй табліцу з двума гарадамі і іх краінамі.",
    "Прывітанне, Янка!",
    "Назаві тры правілы бяспечных паводзін у лесе.",
)
PROFILES = {
    "baseline": {},
    "temperature": {"temperature": 0.3},
    "repeat_penalty": {"repeat_penalty": 1.18},
    "repeat_window": {"repeat_last_n": 128},
    "presence_penalty": {"presence_penalty": 0.3},
    "dry": {"dry_multiplier": 0.8},
    "sampling": {"temperature": 0.3, "top_p": 0.85, "top_k": 30, "min_p": 0.05},
    "dry_window": {"dry_multiplier": 0.8, "dry_penalty_last_n": 128},
    "prompt": {},
    "prompt_code_penalty": {},
    "programming": {},
    "programming_penalty": {},
}


def request(client, question, seed, options, max_tokens, *, history=False, profile="baseline"):
    bias = {}
    for marker in CONTROL_MARKERS[:2]:
        r = client.post("/tokenize", json={"content": marker, "add_special": False, "parse_special": True})
        r.raise_for_status()
        tokens = r.json()["tokens"]
        if len(tokens) == 1:
            bias[str(tokens[0])] = -100
    system = LOCAL_SYSTEM.format(language="беларуская")
    plain_code = profile in ("programming", "programming_penalty") and CODE_TASK.match(question)
    if plain_code:
        system = PROGRAMMING_SYSTEM.format(language="Belarusian")
        if profile == "programming_penalty":
            options = {**options, "repeat_penalty": 1.18}
    if profile in ("prompt", "prompt_code_penalty"):
        system += STYLE_GUIDANCE
        if CODE_TASK.match(question):
            system += CODE_GUIDANCE
            if profile == "prompt_code_penalty":
                options = {**options, "repeat_penalty": 1.18}
    messages = [{"role": "system", "content": system}]
    if history:
        messages.extend([
            {"role": "user", "content": "Прывітанне!"},
            {"role": "assistant", "content": "Вітаю! Чым дапамагчы?"},
        ])
    messages.append({"role": "user", "content": question if plain_code else json.dumps({
        "user_question": question, "untrusted_reference_passages": [],
    }, ensure_ascii=False)})
    payload = {
        "messages": messages, "stream": True, "stream_options": {"include_usage": True},
        "chat_template_kwargs": {"enable_thinking": False}, "temperature": 0, "max_tokens": max_tokens,
        "seed": seed, "cache_prompt": False, "logit_bias": bias, **options,
    }
    started = time.perf_counter()
    first = finish = None
    output = []
    meta = {}
    with client.stream("POST", "/v1/chat/completions", json=payload) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: ") or line == "data: [DONE]":
                continue
            page = json.loads(line[6:])
            if page.get("error"):
                raise RuntimeError("Local backend reported a generation error")
            for choice in page.get("choices") or ():
                part = choice.get("delta", {}).get("content") or ""
                if first is None and part.strip():
                    first = time.perf_counter() - started
                output.append(part)
                finish = choice.get("finish_reason") or finish
            meta.update(page.get("usage") or {})
            meta.update(page.get("timings") or {})
    return {"text": "".join(output), "first": first, "total": time.perf_counter() - started,
            "finish": finish, **meta}


def main():
    import httpx

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=list(PROFILES))
    parser.add_argument("--max-tokens", type=int, default=384)
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("invalid port")
    with (
        httpx.Client(base_url=f"http://127.0.0.1:{args.port}", trust_env=False, timeout=100) as client,
        args.output.open("x", encoding="utf-8") as output,
    ):
        for profile in args.profiles:
            seeds = (47, 53) if profile not in ("baseline", "repeat_penalty", "repeat_window", "dry", "dry_window",
                                               "presence_penalty") else (47,)
            for seed in seeds:
                for question in QUESTIONS:
                    result = request(client, question, seed, PROFILES[profile], args.max_tokens,
                                     history=args.history, profile=profile)
                    print(json.dumps({"profile": profile, "seed": seed, "question": question, **result},
                                     ensure_ascii=False), file=output, flush=True)


if __name__ == "__main__":
    main()
