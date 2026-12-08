"""Audit Yanka Dataset JSONL and build assistant-only training examples."""

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from app.providers.local_prompts import CONTROL_MARKERS

CORPUS = Path(__file__).with_name("yanka_dataset_1_0.jsonl")
EVIDENCE = Path(__file__).with_name("yanka_dataset_evidence_1_0.jsonl")
HOLDOUTS = tuple(Path(__file__).with_name(name) for name in (
    "yanka_grounded_holdout.jsonl", "yanka_integration_holdout.jsonl", "yanka_adaptation_holdout.jsonl",
))


def read_rows(path):
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def fingerprint(text):
    return re.sub(r"[^\w]+", " ", unicodedata.normalize("NFKC", text).casefold()).strip()


def check_text(text):
    if not isinstance(text, str) or not text.strip() or text != unicodedata.normalize("NFC", text):
        raise ValueError(f"Empty or non-NFC text: {text!r}")
    if any(token in text for token in CONTROL_MARKERS) or any(
        unicodedata.category(char).startswith("C") and char not in "\n\t" for char in text
    ):
        raise ValueError("Content contains unsupported control characters")


def audit(rows, *, evidence=False, heldout=()):
    identifiers = set()
    groups = {}
    questions = {}
    for row in rows:
        ident, split, group = (row[key] for key in ("id", "split", "group"))
        if ident in identifiers or split not in {"train", "validation", "test"}:
            raise ValueError(f"Invalid record ID or split: {ident}")
        if groups.setdefault(group, split) != split:
            raise ValueError(f"Group appears in more than one split: {group}")
        if not row.get("origin") or not row.get("license") or not row.get("review"):
            raise ValueError(f"Missing provenance: {ident}")
        if evidence:
            question = row["question"]
            candidates = row["candidates"]
            ids = {candidate["id"] for candidate in candidates}
            target = row["expected_ids"]
            if not isinstance(target, list) or not row["source"] or not row["revision"]:
                raise ValueError(f"Missing candidate provenance: {ident}")
            if len(ids) != len(candidates) or len(target) != len(set(target)):
                raise ValueError(f"Duplicate evidence ID: {ident}")
            if bool(target) != row["evidence_available"] or not set(target) <= ids:
                raise ValueError(f"Inconsistent evidence labels: {ident}")
            for candidate in candidates:
                check_text(candidate["text"])
            answer = target
        else:
            messages = row["messages"]
            if [message["role"] for message in messages] != ["user", "assistant"]:
                raise ValueError(f"Invalid role order: {ident}")
            question, answer = [message["content"] for message in messages]
            check_text(answer)
        check_text(question)
        key = fingerprint(question)
        if key in questions:
            kind = "contradiction" if questions[key] != answer else "duplicate"
            raise ValueError(f"{kind}: {ident}")
        if split == "train" and key in heldout:
            raise ValueError(f"Training question appears in a benchmark: {ident}")
        identifiers.add(ident)
        questions[key] = answer


def encode_dialogue(tokenizer, row, limit):
    messages = row["messages"]
    prefix = tokenizer.apply_chat_template(
        messages[:1], tokenize=False, add_generation_prompt=True, enable_thinking=False,
    )
    text = tokenizer.apply_chat_template(messages, tokenize=False, enable_thinking=False)
    if not text.startswith(prefix):
        # For a completed assistant turn the Qwen template does not insert
        # its empty reasoning prefill into the stored answer.
        open_turn = prefix.removesuffix("<think>\n\n</think>\n\n")
        if not text.startswith(open_turn):
            raise ValueError(f"Assistant boundary differs from the training template: {row['id']}")
        text = prefix + text[len(open_turn):]
    context = tokenizer.encode(prefix, add_special_tokens=False)
    full = tokenizer.encode(text, add_special_tokens=False)
    if not 0 < len(context) < len(full) <= limit or full[:len(context)] != context:
        raise ValueError(f"Invalid token boundary or length: {row['id']} ({len(full)})")
    return full, [-100] * len(context) + full[len(context):]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path)
    parser.add_argument("--limit", type=int, default=256)
    args = parser.parse_args()
    heldout = {fingerprint(row["question"]) for path in HOLDOUTS if path.exists() for row in read_rows(path)}
    for path in (CORPUS, EVIDENCE):
        rows = read_rows(path)
        audit(rows, evidence=path == EVIDENCE, heldout=heldout)
        print(path.name, dict(Counter(row["split"] for row in rows)))
        if args.weights and path == CORPUS:
            from transformers import AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(args.weights, local_files_only=True, trust_remote_code=False)
            maximum = max(len(encode_dialogue(tokenizer, row, args.limit)[0]) for row in rows)
            print("vocabulary", len(tokenizer), "maximum_tokens", maximum)
            if len(tokenizer) != 32768:
                raise ValueError("Unexpected vocabulary size")


if __name__ == "__main__":
    main()
