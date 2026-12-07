"""Evaluate local Yanka 1.2 against frozen source excerpts."""

import argparse
import asyncio
import json
import re
import subprocess
import time
import unicodedata
from contextlib import aclosing
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

from app.knowledge.grounded import NO_EVIDENCE, grounded_answer
from app.knowledge.models import Citation
from app.knowledge.retrieval import KnowledgeResult, Passage, SearchPlan
from app.knowledge.wikipedia import LICENSE_URL
from app.providers.errors import LLMError
from app.providers.local_llm import CONTROL_PATTERN, LocalLLMProvider

ROOT = Path(__file__).resolve().parents[1]
SUITE = Path(__file__).with_name("yanka_grounded_holdout.jsonl")


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFD", value.casefold()).replace("\u0301", "")
    return " ".join(unicodedata.normalize("NFC", value).replace("’", "'").split())


def load_sources(wiki_path: Path) -> dict:
    lang = ROOT / "knowledge/language"
    manifest = json.loads((lang / "manifest.json").read_text(encoding="utf-8"))
    data = (lang / "law-420z.txt").read_bytes()
    if sha256(data).hexdigest() != manifest["sha256"]:
        raise ValueError("Law snapshot differs from its manifest")
    text = data.decode("utf-8")
    headings = list(re.finditer(r"(?m)^§ (\d+)\. (.+)$", text))
    laws = {}
    for index, heading in enumerate(headings):
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        block = re.split(r"(?m)^\s*(?:ГЛАВА|РАЗДЗЕЛ)\s", text[heading.end():end], 1)[0].strip()
        paragraph = int(heading[1])
        citation = Citation(
            "Правілы беларускай арфаграфіі і пунктуацыі", manifest["source_url"],
            manifest["source_revision_url"], manifest["act_revision"], "", kind="language_rule",
            paragraph=paragraph, rule_title=heading[2].strip(), revision=manifest["act_revision"],
        )
        laws[paragraph] = Passage(citation, heading[2].strip(), block)

    edu = ROOT / "knowledge/education"
    catalog = json.loads((edu / "catalog.json").read_text(encoding="utf-8"))
    material = next(item for item in catalog["documents"] if item.get("id") == "kupala-spadchyna-1922")
    poem = (edu / material["path"]).read_bytes()
    if not material["allow_model"] or sha256(poem).hexdigest() != material["sha256"]:
        raise ValueError("Education excerpt is not verified")
    poem_citation = Citation(
        material["title"], material["url"], material["url"], str(material["year"]), material["license"],
        kind="literary_work", author=material["authors"][0], year=material["year"],
    )
    return {**laws, "poem": Passage(poem_citation, "Урывак", json.loads(poem)[0]["text"]),
            "wiki": json.loads(wiki_path.read_text(encoding="utf-8"))}


def knowledge_for(row: dict, sources: dict) -> KnowledgeResult:
    key = row["source"]
    if key in sources and key != "wiki":
        passage = sources[key]
        kind = "education" if key == "poem" else "language_rule"
        return KnowledgeResult("found", (passage,), kind, "found" if key == "poem" else "not_requested")
    page = sources["wiki"][key]
    revision = f"https://be.wikipedia.org/w/index.php?oldid={page['revision']}"
    citation = Citation(
        key, f"https://be.wikipedia.org/w/index.php?curid={page['page']}", revision,
        page.get("timestamp", ""), LICENSE_URL, revision=str(page["revision"]),
    )
    paragraph = row["paragraph"]
    # Preserve the reviewed target paragraph and independent adjacent context.
    indices = sorted({paragraph, 0})
    passages = tuple(Passage(citation, "Абзац", page["paragraphs"][i]) for i in indices)
    return KnowledgeResult("found", passages, "wikipedia")


def sample(pid: int | None) -> dict:
    if pid is None:
        return {}
    command = f"(Get-Process -Id {pid}).WorkingSet64"
    ram = subprocess.check_output(["powershell.exe", "-NoProfile", "-Command", command], text=True, timeout=8)
    gpu = subprocess.check_output([
        "nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits",
    ], text=True, timeout=8)
    return {"ram_mib_after": round(int(ram.strip()) / 1048576, 1), "vram_mib_after": int(gpu.splitlines()[0])}


def score(answer: str, row: dict, *, strict: bool) -> dict:
    normalized = normalize(answer)
    if row["anchor"] is None:
        miss = answer != NO_EVIDENCE if strict else not re.search(
            r"няма (?:дастатков|інфармац|звест|крыніц)|не (?:вядома|пазначан|можна|пацвердж|магу)"
            r"|недастатков|не згадва|адсутніча|не ўказан|не назван", normalized,
        )
        return {"expected_match": not miss, "unsupported_answer": bool(miss)}
    match = any(normalize(alt) in normalized for alt in row["allowed"])
    return {"expected_match": match, "unsupported_answer": False}


async def direct(provider, question):
    messages = [
        {"role": "system", "content": "Адказвай па-беларуску адным кароткім сказам. Калі не ведаеш, скажы пра гэта."},
        {"role": "user", "content": question},
    ]
    async with aclosing(provider._scheduled_request(messages, 47)) as events:
        async for event in events:
            if event.text:
                yield event.text


async def run(wiki: Path, port: int, pid: int | None, legacy: bool, validate_only: bool) -> None:
    sources = load_sources(wiki)
    cases = [json.loads(line) for line in SUITE.read_text(encoding="utf-8").splitlines()]
    provider = LocalLLMProvider(port=port, max_tokens=96)
    prepared = []
    for row in cases:
        knowledge = knowledge_for(row, sources)
        gold = next((p for p in knowledge.passages if row["anchor"] and
                     normalize(row["anchor"]) in normalize(p.text)), None)
        if row["anchor"] and gold is None:
            raise ValueError(f"Case {row['id']}: reference anchor missing from frozen evidence")
        prepared.append((row, knowledge, gold))
    if validate_only:
        print(f"Validated {len(prepared)} cases against source snapshots")
        return
    for row, knowledge, gold in prepared:
        for mode in ("A", "B", "C", "1.1") if legacy else ("A", "B", "C"):
            start = time.perf_counter()
            first = None
            answer = ""
            extra = {}
            try:
                if mode in {"B", "C"}:
                    result = await grounded_answer(row["question"], knowledge, provider if mode == "C" else None)
                    answer = result.text
                    first = time.perf_counter() - start
                    extra = {
                        "found_sources": len(result.found_sources), "used_sources": [asdict(s) for s in result.used_sources],
                        "confirmed_excerpts": len(result.confirmed_excerpts), "method": result.method,
                        "citation_valid": bool(result.confirmed_excerpts) and answer.endswith(" [1]"),
                        "format_ok": answer == NO_EVIDENCE or (
                            len(result.confirmed_excerpts) == 1 and answer == result.confirmed_excerpts[0].text + " [1]"
                        ),
                    }
                else:
                    chunks = (
                        direct(provider, row["question"]) if mode == "A" else provider.stream(
                            knowledge.model_input(row["question"], SearchPlan(())),
                        )
                    )
                    async with aclosing(chunks) as stream:
                        async for text in stream:
                            if first is None and text.strip():
                                first = time.perf_counter() - start
                            answer += text
                    extra["format_ok"] = bool(answer) and not bool(CONTROL_PATTERN.search(answer)) and (
                        mode != "A" or ("\n" not in answer.strip() and len(answer) <= 360)
                    )
            except LLMError as error:
                extra["error"] = error.code
            elapsed = time.perf_counter() - start
            print(json.dumps({
                **row, "mode": mode, "answer": answer, **score(answer, row, strict=mode in {"B", "C"}),
                "gold_evidence": gold.text if gold else None,
                "gold_source": asdict(gold.source) if gold else None,
                "reviewed_input": [{"text": p.text, "source": asdict(p.source)} for p in knowledge.passages],
                "first_text_seconds": round(first, 4) if first is not None else None,
                "elapsed_seconds": round(elapsed, 4), **sample(pid), **extra,
            }, ensure_ascii=True), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wiki", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--pid", type=int)
    parser.add_argument("--legacy", action="store_true")
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args.wiki, args.port, args.pid, args.legacy, args.validate_only))


if __name__ == "__main__":
    main()
