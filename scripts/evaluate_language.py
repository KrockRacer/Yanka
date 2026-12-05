"""Reproduce the language benchmark against a chosen backend directory."""

import argparse
import ctypes
import inspect
import json
import statistics
import sys
import time
from pathlib import Path


def rss_mib() -> float:
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD), ("faults", wintypes.DWORD),
                *((name, ctypes.c_size_t) for name in (
                    "peak", "working", "paged_peak", "paged", "nonpaged_peak", "nonpaged",
                    "pagefile", "pagefile_peak",
                )),
            ]

        counters = Counters()
        counters.size = ctypes.sizeof(counters)
        read = ctypes.windll.psapi.GetProcessMemoryInfo
        read.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        if not read(ctypes.c_void_p(-1), ctypes.byref(counters), counters.size):
            raise OSError("Working-set measurement failed")
        return counters.working / 1048576
    status = Path("/proc/self/status").read_text(encoding="ascii")
    return int(next(line.split()[1] for line in status.splitlines() if line.startswith("VmRSS:"))) / 1024


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", type=Path, default=Path("backend"))
    parser.add_argument("--database", type=Path, default=Path("data/knowledge/language.sqlite3"))
    parser.add_argument("--cases", type=Path, default=Path("backend/tests/language_cases.json"))
    parser.add_argument("--rounds", type=int, default=5)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("--rounds must be positive")
    sys.path.insert(0, str(args.backend.resolve()))
    from app.core.config import settings
    from app.knowledge.language import LanguageRulesProvider
    from app.knowledge.service import plan_for_chat

    settings.language_rules_enabled = True
    settings.knowledge_enabled = True
    questions = json.loads(args.cases.read_text(encoding="utf-8"))
    provider = LanguageRulesProvider(args.database)
    contextual = "previous_user_message" in inspect.signature(plan_for_chat).parameters
    positives = 0
    top1 = 0
    recall = []
    negatives = 0
    false_routes = 0
    no_result_total = 0
    correct_empty = 0
    route_matches = 0
    lookup_queries = []
    failures = []
    before = rss_mib()
    for case in questions:
        expected = set(case["rules"])
        q = case["q"]
        plan = plan_for_chat(q, case.get("previous", "")) if contextual else plan_for_chat(q)
        if plan.language_query:
            route = "language"
            lookup_queries.append(plan.language_query)
            found = [article.source.paragraph for article in provider._find(plan.language_query)]
        else:
            route = "clarify" if getattr(plan, "clarify_document", False) else (
                "wikipedia" if plan.queries else "direct"
            )
            found = []
        route_matches += route == case["route"]
        if expected:
            positives += 1
            top1 += bool(found and found[0] in expected)
            recall.append(len(set(found[:3]) & expected) / len(expected))
        elif case["route"] == "language":
            no_result_total += 1
            correct_empty += route == "language" and not found
        if case["route"] != "language":
            negatives += 1
            false_routes += route == "language"
        if route != case["route"] or (
            case["route"] == "language" and (expected and not set(found) & expected or not expected and found)
        ):
            failures.append({"query": q, "route": route, "found": found})

    durations = []
    for _ in range(args.rounds):
        for query in lookup_queries:
            start = time.perf_counter()
            provider._find(query)
            durations.append((time.perf_counter() - start) * 1000)
    print(json.dumps({
        "cases": len(questions), "routing_correct": route_matches,
        "top1": [top1, positives], "recall_at_3": round(statistics.mean(recall), 4),
        "false_language_routes": [false_routes, negatives],
        "no_results_correct": [correct_empty, no_result_total],
        "database_bytes": args.database.stat().st_size,
        "lookups": len(durations), "p50_ms": round(statistics.median(durations), 3),
        "p95_ms": round(statistics.quantiles(durations, n=20, method="inclusive")[18], 3),
        "rss_before_mib": round(before, 2), "rss_after_mib": round(rss_mib(), 2),
        "failures": failures,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
