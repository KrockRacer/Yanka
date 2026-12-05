"""Build a synthetic corpus and evaluate Education without calling external services."""

import argparse
import hashlib
import json
import statistics
import time
from pathlib import Path

from app.core.config import settings
from app.knowledge.education import EducationProvider
from app.knowledge.education_import import build_index
from app.knowledge.service import plan_for_chat

from scripts.evaluate_language import rss_mib

CASES_FILE = Path(__file__).resolve().parents[1] / "backend/tests/education_cases.json"


def build_fixture(root: Path, cases: dict, distractors: int = 0) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    buckets: dict[tuple[str, int], list[dict]] = {}
    for identifier, subject, grade, title, *_ in cases["topics"]:
        buckets.setdefault((subject, grade), []).append({
            "title": title,
            "chapter": identifier,
            "text": f"{title}. Сінтэтычны кантрольны фрагмент для праверкі пошуку. "
                    "Гэты тэкст не з'яўляецца часткай сапраўднага падручніка.",
            "printed_page": 12,
        })
    documents = []
    for offset in range(0, distractors, 1000):
        size = min(1000, distractors - offset)
        path = root / f"noise-{offset}.json"
        # A dense set of approximate matches, without target clause IDs.
        raw = json.dumps([
            {
                "title": f"Фанавая тэма {offset + index}",
                "text": ("Марфалогія, гісторыя, фанетыка. Фонавы сінтэтычны запіс. " * 12)
                        + f" Нумар {offset + index}.",
            } for index in range(size)
        ], ensure_ascii=False).encode()
        path.write_bytes(raw)
        subject = ["belarusian_language", "belarusian_literature", "belarusian_history"][offset // 1000 % 3]
        documents.append({
            "id": f"noise-{offset}", "title": "Сінтэтычны шум", "kind": "educational_resource",
            "subject": subject, "grade": 7, "language": "be", "url": "https://github.com/KrockRacer/Yanka",
            "rights": "synthetic", "rights_evidence": "Generated test fixture", "license": "Test fixture",
            "allow_indexing": True, "allow_model": True, "path": path.name,
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
    for (subject, grade), fragments in sorted(buckets.items()):
        identifier = subject.replace("_", "-") + f"-{grade}"
        path = root / (identifier + ".json")
        raw = json.dumps(fragments, ensure_ascii=False).encode()
        path.write_bytes(raw)
        documents.append({
            "id": identifier, "title": "Сінтэтычны матэрыял", "kind": "educational_resource",
            "subject": subject, "grade": grade, "language": "be", "url": "https://github.com/KrockRacer/Yanka",
            "rights": "synthetic", "rights_evidence": "Generated test fixture", "license": "Test fixture",
            "allow_indexing": True, "allow_model": True, "path": path.name,
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({"documents": documents}, ensure_ascii=False), encoding="utf-8")
    db = root / "education.sqlite3"
    build_index(manifest, db, synthetic=True)
    return db


def provider_for(path: Path, *, synthetic: bool = True) -> EducationProvider:
    return EducationProvider(
        path, timeout=0.25, max_results=5, max_bytes=500 * 1024 * 1024,
        max_context=4800, allow_synthetic=synthetic,
    )


def classify(plan) -> str:
    if plan.education_clarification or plan.clarify_document:
        return "clarify"
    if plan.education_query:
        return "education"
    if plan.language_query:
        return "language"
    if plan.queries:
        return "wikipedia"
    return "direct"


def measure(data: dict, provider: EducationProvider, split: int, rounds: int) -> dict:
    rows = [(item[4 + split], "education", item[0], item[1]) for item in data["topics"]]
    rows.extend((q, route, None, None) for q, route in data["negative"][split::2])
    top1 = recall3 = recall5 = correct = subjects = false = no_results = 0
    queries = []
    failures = []
    for question, expected, target, subject in rows:
        plan = plan_for_chat(question)
        route = classify(plan)
        found = []
        if plan.education_query:
            queries.append(plan.education_query)
            found = [item.source.chapter for item in provider._find(plan.education_query)]
        if target:
            subjects += bool(plan.education_query and plan.education_query.subject == subject)
            top1 += bool(found and found[0] == target)
            recall3 += target in found[:3]
            recall5 += target in found[:5]
        if expected == "education_empty":
            no_results += route == "education" and not found
            correct += route == "education" and not found
        else:
            correct += route == expected
            false += expected != "education" and route == "education"
        if (target and target not in found) or (route != expected and expected != "education_empty"):
            failures.append((question, route, found))
    timings = []
    peak_rss = rss_mib()
    for _ in range(rounds):
        for query in queries:
            start = time.perf_counter()
            provider._find(query)
            timings.append((time.perf_counter() - start) * 1000)
        peak_rss = max(peak_rss, rss_mib())
    return {
        "queries": len(rows), "routing_correct": correct, "subjects": [subjects, len(data["topics"])],
        "top1": [top1, len(data["topics"])], "recall_at_3": [recall3, len(data["topics"])],
        "recall_at_5": [recall5, len(data["topics"])],
        "false_education": [false, sum(route not in {"education", "education_empty"} for _, route, _, _ in rows)],
        "no_results": [no_results, sum(route == "education_empty" for _, route, _, _ in rows)],
        "searches": len(timings), "p50_ms": round(statistics.median(timings), 3),
        "p95_ms": round(statistics.quantiles(timings, n=20, method="inclusive")[18], 3),
        "sampled_rss_mib": round(peak_rss, 2),
        "misses": failures,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=Path("data/knowledge/education-benchmark"))
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--distractors", type=int, default=0)
    args = parser.parse_args()
    if args.rounds < 1 or not 0 <= args.distractors <= 20000:
        parser.error("Use positive rounds and 0–20000 distractors")
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    settings.education_enabled = settings.knowledge_enabled = settings.language_rules_enabled = True
    db = build_fixture(args.work_dir, cases, args.distractors)
    provider = provider_for(db)
    before = rss_mib()
    output = {"database_bytes": db.stat().st_size, "indexed_fragments": len(cases["topics"]) + args.distractors}
    for split, name in enumerate(("tuning", "holdout")):
        output[name] = measure(cases, provider, split, args.rounds)
    output["rss_before_mib"] = round(before, 2)
    output["sampled_rss_increase_mib"] = round(max(
        before, output["tuning"]["sampled_rss_mib"], output["holdout"]["sampled_rss_mib"],
    ) - before, 2)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
