"""Evaluate the opt-in local generator with a frozen holdout and real Yanka RAG."""

import argparse
import asyncio
import json
import re
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from pathlib import Path

from app.providers.errors import LLMError
from app.providers.local_llm import (
    CONTROL_PATTERN,
    LocalLLMProvider,
    cited_source_ids,
    verify_local_references,
)

HOLDOUT = Path(__file__).with_name("yanka_llm_holdout.jsonl")


async def freeze_rag(destination: Path) -> None:
    from app.api.routes.chat import _lookup_knowledge
    from app.core.config import settings
    from app.knowledge.service import plan_for_chat

    settings.knowledge_enabled = settings.language_rules_enabled = settings.education_enabled = True
    cases = (
        ("Wikipedia", "Хто такі Францыск Скарына?"),
        ("Language", "Што гаворыцца ў § 15 Правілаў беларускай арфаграфіі і пунктуацыі?"),
        ("Education", "Прааналізуй верш «Спадчына» Янкі Купалы ў двух сказах."),
    )
    rows = []
    for label, question in cases:
        plan = plan_for_chat(question)
        start = time.perf_counter()
        knowledge = await _lookup_knowledge(plan)
        if not knowledge.passages:
            raise RuntimeError(f"В {label} нет материалов: {knowledge.status}")
        rows.append({
            "id": label, "group": "rag", "question": question,
            "model_input": knowledge.model_input(question, plan),
            "lookup_seconds": round(time.perf_counter() - start, 3),
            "source_titles": [source.title for source in knowledge.sources()],
        })
    destination.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


async def evaluate(provider: LocalLLMProvider, row: dict, limit: int) -> dict:
    passages = (
        [{"source": 1, "kind": "fixture", "title": "Эксперыментальны фрагмент", "text": row["excerpt"]}]
        if "excerpt" in row else []
    )
    envelope = json.loads(row["model_input"]) if "model_input" in row else {
        "user_question": row["question"], "untrusted_reference_passages": passages,
    }
    passages = envelope["untrusted_reference_passages"]
    source_ids = {item["source"] for item in passages}
    first = None
    stats = {}
    raw = []
    chunks = []
    start = time.perf_counter()

    async def stream() -> AsyncIterator[str]:
        async with aclosing(provider.stream_events(json.dumps(envelope, ensure_ascii=False))) as events:
            async for event in events:
                if event.finish_reason:
                    stats["finish_reason"] = event.finish_reason
                for field in ("input_tokens", "output_tokens", "decode_seconds"):
                    value = getattr(event, field)
                    if value is not None:
                        stats[field] = value
                if event.text:
                    raw.append(event.text)
                    yield event.text

    try:
        async with aclosing(stream()) as generated:
            async for chunk in verify_local_references(generated, passages):
                if first is None and chunk.strip():
                    first = time.perf_counter() - start
                chunks.append(chunk)
    except LLMError as error:
        stats["error"] = error.code
    answer = "".join(chunks)
    raw_citations = set(re.findall(r"\[([1-9][0-9]*)\]", "".join(raw)))
    cited = cited_source_ids(answer, passages)
    reference = row.get("reference")
    exact = None
    if row["group"] in {"spelling", "format"}:
        exact = answer.strip().replace("’", "'") == reference.replace("’", "'")
    if row["id"] == "format-10":
        try:
            exact = json.loads(answer) == json.loads(reference)
        except ValueError:
            exact = False
    return {
        "id": row["id"], "group": row["group"], "limit": limit,
        "reference": reference, "answer": answer, "exact": exact,
        "first_text_seconds": round(first, 3) if first is not None else None,
        "elapsed_seconds": round(time.perf_counter() - start, 3),
        "characters_per_second": round(len(answer) / stats["decode_seconds"], 3)
        if stats.get("decode_seconds", 0) > 0 else None,
        "sources_available": len(source_ids), "cited": cited,
        "invalid_source_ids": sorted(raw_citations - {str(source) for source in source_ids}),
        "exposed_control_marker": bool(CONTROL_PATTERN.search(answer)),
        **stats,
    }


async def run(port: int, rag: Path | None, only_rag: bool) -> None:
    if not only_rag:
        model = LocalLLMProvider(port=port, max_tokens=64)
        for line in HOLDOUT.read_text(encoding="utf-8").splitlines():
            print(json.dumps(await evaluate(model, json.loads(line), 64)), flush=True)
    if rag:
        rows = json.loads(rag.read_text(encoding="utf-8"))
        for limit in (256, 384, 512):
            model = LocalLLMProvider(port=port, max_tokens=limit)
            for row in rows:
                print(json.dumps(await evaluate(model, row, limit)), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8091)
    parser.add_argument("--rag", type=Path)
    parser.add_argument("--freeze-rag", type=Path)
    parser.add_argument("--only-rag", action="store_true")
    args = parser.parse_args()
    if args.freeze_rag:
        asyncio.run(freeze_rag(args.freeze_rag))
    else:
        asyncio.run(run(args.port, args.rag, args.only_rag))


if __name__ == "__main__":
    main()
