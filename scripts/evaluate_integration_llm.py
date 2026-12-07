"""Local Integration 1.3 comparison on frozen evidence and 200 new questions."""

import argparse
import asyncio
import json
import re
import statistics
import time
from contextlib import aclosing
from pathlib import Path

from app.knowledge.grounded import NO_EVIDENCE, grounded_answer
from app.knowledge.retrieval import KnowledgeResult
from app.providers.errors import LLMError
from app.providers.local_llm import CONTROL_PATTERN, LocalLLMProvider

from scripts.evaluate_grounded_llm import SUITE as PREVIOUS_SUITE
from scripts.evaluate_grounded_llm import knowledge_for, load_sources, normalize, score

SUITE = Path(__file__).with_name("yanka_integration_holdout.jsonl")
CALIBRATION_IDS = {
    7, 10, 12, 16, 19, 23, 26, 28, 33, 36, 45, 50, 51, 55, 59, 64, 69, 75,
    76, 80, 81, 83, 86, 87, 90, 92, 94, 97, 98, 100,
}


class BenchProvider(LocalLLMProvider):
    metrics: dict

    async def _request(self, *args, **kwargs):
        async with aclosing(super()._request(*args, **kwargs)) as events:
            async for event in events:
                if event.output_tokens:
                    self.metrics["output_tokens"] = self.metrics.get("output_tokens", 0) + event.output_tokens
                if event.decode_seconds:
                    self.metrics["decode_seconds"] = self.metrics.get("decode_seconds", 0) + event.decode_seconds
                if event.input_tokens:
                    self.metrics["input_tokens"] = self.metrics.get("input_tokens", 0) + event.input_tokens
                yield event


async def generate(model, question, *, integrated):
    if integrated:
        return model.stream(question)
    return model._scheduled_request([
        {"role": "system", "content": "Адказвай па-беларуску коратка. Калі не ведаеш, скажы пра гэта."},
        {"role": "user", "content": question},
    ], 47)


def grade(row, answer, excerpts):
    if row.get("clarify"):
        return "дакумент" in answer.casefold() and not excerpts
    if row.get("full"):
        return bool(excerpts) and answer == excerpts[0].text + " [1]"
    if row.get("exact"):
        return answer.strip() == row["anchor"]
    if row.get("anchor") is None:
        return answer == NO_EVIDENCE or not excerpts and bool(re.search(
            r"няма (?:дастатков|інфармац|звест|крыніц)|не (?:вядома|ведаю|пазначан|можна|пацвердж|магу)"
            r"|недастатков|не згадва|адсутніча|не ўказан|не назван", answer.casefold(),
        ))
    return normalize(row["anchor"]) in normalize(answer)


async def calibrate(path, port):
    sources = load_sources(path)
    rows = [json.loads(line) for line in PREVIOUS_SUITE.read_text(encoding="utf-8").splitlines()]
    model = LocalLLMProvider(port=port)
    for strategy in ("qwen", "lexical", "bm25", "threshold", "verified", "hybrid"):
        positives = negatives = 0
        latencies = []
        for row in rows:
            if row["id"] not in CALIBRATION_IDS:
                continue
            start = time.perf_counter()
            answer = await grounded_answer(row["question"], knowledge_for(row, sources), model, strategy=strategy)
            latencies.append(time.perf_counter() - start)
            match = score(answer.text, row, strict=True)["expected_match"]
            if row["anchor"]:
                positives += match
            else:
                negatives += match
        print(json.dumps({
            "strategy": strategy, "positive_matches": positives, "correct_abstentions": negatives,
            "median_seconds": statistics.median(latencies),
        }), flush=True)


async def run(path, port, strategy, validate, start_at):
    sources = load_sources(path)
    rows = [json.loads(line) for line in SUITE.read_text(encoding="utf-8").splitlines()]
    records = []
    for row in rows:
        k = knowledge_for(row, sources) if "source" in row else KnowledgeResult()
        if row.get("anchor") and not row.get("exact") and not any(
            normalize(row["anchor"]) in normalize(p.text) for p in k.passages
        ):
            raise ValueError(f"Case {row['id']}: reference absent")
        records.append((row, k))
    if validate:
        print(f"Validated {len(records)} cases")
        return
    model = BenchProvider(port=port, max_tokens=48)
    for row, knowledge in records:
        if row["id"] < start_at:
            continue
        for mode in ("qwen", "1.2", "1.3", "server"):
            model.metrics = {}
            start = time.perf_counter()
            first = None
            answer = ""
            excerpts = ()
            error = None
            method = None
            try:
                if mode == "qwen" or mode == "1.3" and row["group"] == "dialogue":
                    async with aclosing(await generate(model, row["question"], integrated=mode == "1.3")) as chunks:
                        async for part in chunks:
                            text = part if isinstance(part, str) else part.text
                            if text.strip() and first is None:
                                first = time.perf_counter() - start
                            answer += text
                elif mode == "1.3" and row.get("clarify"):
                    answer = "Удакладні, калі ласка, з якога дакумента гэты параграф."
                    method = "clarification"
                else:
                    question = row["question"]
                    if mode == "1.3" and row.get("context"):
                        question = f"Пакажы § {row['source']}."
                    result = await grounded_answer(
                        question, knowledge, model,
                        strategy=strategy if mode == "1.3" else "lexical" if mode == "server" else "qwen",
                    )
                    answer, excerpts, method = result.text, result.confirmed_excerpts, result.method
                if first is None and answer:
                    first = time.perf_counter() - start
            except LLMError as problem:
                error = problem.code
            elapsed = time.perf_counter() - start
            visible_chars = len(answer)
            latency_cps = visible_chars / elapsed if elapsed else None
            generated_tps = model.metrics["output_tokens"] / model.metrics["decode_seconds"] if (
                model.metrics.get("output_tokens") and model.metrics.get("decode_seconds")
            ) else None
            print(json.dumps({
                **row, "config": mode, "match": not error and grade(row, answer, excerpts),
                "method": method, "error": error, "citations": len(excerpts),
                "quote_preserved": None if not excerpts else all(
                    any(e.source == p.source and e.text in p.text for p in knowledge.passages) for e in excerpts
                ),
                "control_marker": bool(CONTROL_PATTERN.search(answer)), "answer": answer,
                "first_seconds": first, "total_seconds": elapsed, "visible_chars_per_second": latency_cps,
                "tokens_per_second": generated_tps, **model.metrics,
            }), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wiki", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--strategy", choices=["verified", "hybrid", "threshold", "qwen"], default="threshold")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--start-at", type=int, default=1)
    parser.add_argument("--calibrate", action="store_true")
    args = parser.parse_args()
    if args.calibrate:
        asyncio.run(calibrate(args.wiki, args.port))
    else:
        asyncio.run(run(args.wiki, args.port, args.strategy, args.validate_only, args.start_at))


if __name__ == "__main__":
    main()
