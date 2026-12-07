"""Prepare the audited Qwen3.5 chat template for the local experiment."""

import argparse
from pathlib import Path

HISTORY_BRANCH = "{%- if loop.index0 > ns.last_query_index %}"
GUARDED_HISTORY = (
    "{%- if loop.index0 > ns.last_query_index "
    "and (enable_thinking is not defined or enable_thinking) %}"
)
CLOSED_PREFILL = r"{{- '<think>\n\n</think>\n\n' }}"


def prepare(source: str) -> str:
    if source.count(HISTORY_BRANCH) != 1 or source.count(CLOSED_PREFILL) != 1:
        raise ValueError("Unexpected Qwen3.5 template")
    return source.replace(HISTORY_BRANCH, GUARDED_HISTORY)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    args.destination.write_text(prepare(args.source.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()
