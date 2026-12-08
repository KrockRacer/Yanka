"""Compare local grounders and generators against a frozen 300-question suite."""

import argparse
import ast
import asyncio
import json
import re
import sqlite3
import time
from pathlib import Path

import httpx
from app.knowledge.grounded import NO_EVIDENCE, grounded_answer
from app.knowledge.retrieval import KnowledgeResult
from app.providers.local_llm import CONTROL_PATTERN
from app.providers.repetition import ProseRepetition

from scripts.evaluate_grounded_llm import knowledge_for, load_sources, normalize
from scripts.probe_llm_sampling import request
from scripts.yanka_dataset import HOLDOUTS, fingerprint, read_rows

SUITE = Path(__file__).with_name("yanka_adaptation_holdout.jsonl")
PROGRAM = re.compile(r"\A\s*```[^\n]*\n(.*?)\n```\s*\Z", re.DOTALL)
EXPRESSION = (
    ast.Expression, ast.Name, ast.Load, ast.Constant, ast.BinOp, ast.UnaryOp, ast.Compare, ast.BoolOp, ast.IfExp,
    ast.Call, ast.Add, ast.Sub, ast.Mult, ast.USub, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.And, ast.Or,
)


def code_grade(code, row):
    """Evaluate only the AST of a bounded pure return expression."""
    name = row["name"]
    if row["language"] == "python":
        tree = ast.parse(code)
        if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
            return False
        fn = tree.body[0]
        if fn.name != name or fn.decorator_list or len(fn.body) != 1 or not isinstance(fn.body[0], ast.Return):
            return False
        if fn.args.vararg or fn.args.kwarg or fn.args.defaults or fn.args.kwonlyargs:
            return False
        parameters = [item.arg for item in fn.args.args]
        expr = ast.Expression(fn.body[0].value)
        ast.fix_missing_locations(expr)
    else:
        match = re.fullmatch(
            rf"(?:function|int|bool|long)\s+{name}\(([^)]{{1,60}})\)\s*\{{\s*return\s+([^;]{{1,120}});\s*\}}",
            code.strip(), re.DOTALL,
        )
        if not match:
            return False
        parameters = [part.split()[-1] for part in match[1].split(",")]
        value = match[2].replace("Math.min", "min").replace("std::min", "min")
        value = value.replace("!==", "!=").replace("===", "==").replace("&&", " and ").replace("||", " or ")
        if ternary := re.fullmatch(r"([^?]+)\?([^:]+):(.+)", value):
            value = f"{ternary[2]} if {ternary[1]} else {ternary[3]}"
        expr = ast.parse(value.strip(), mode="eval")
    if len(parameters) != len(row["cases"][0][0]) or len(set(parameters)) != len(parameters):
        return False
    for node in ast.walk(expr):
        if not isinstance(node, EXPRESSION):
            return False
        if isinstance(node, ast.Name) and node.id not in (*parameters, "min", "max"):
            return False
        if isinstance(node, ast.Constant) and (type(node.value) not in (int, bool) or abs(node.value) > 10_000):
            return False
        if isinstance(node, ast.Call) and (
            not isinstance(node.func, ast.Name) or node.func.id not in {"min", "max"} or node.keywords
        ):
            return False
    # No names beyond the integer parameters and pure min/max calls are reachable.
    program = compile(expr, "<validated return expression>", "eval")
    return all(
        eval(program, {"__builtins__": {}, "min": min, "max": max}, dict(zip(parameters, inputs, strict=True)))
        == expected
        for inputs, expected in row["cases"]
    )


def sql_grade(code, row):
    table, column, op = row["table"], row["column"], row["op"]
    expected = f"distinct {column}" if op == "distinct" else rf"{op}\s*\(\s*{column}\s*\)"
    if not re.fullmatch(rf"\s*select\s+{expected}\s+from\s+{table}\s*;?\s*", code, re.IGNORECASE):
        return False
    with sqlite3.connect(":memory:") as db:
        db.execute(f"CREATE TABLE {table} ({column} INTEGER)")
        db.executemany(f"INSERT INTO {table} VALUES (?)", [(3,), (5,), (3,)])
        results = db.execute(code).fetchall()
    targets = {"min": [(3,)], "max": [(5,)], "avg": [(11 / 3,)], "sum": [(11,)],
               "count": [(3,)], "distinct": [(3,), (5,)]}
    return results == targets[op]


def grade_generated(row, text):
    rubric = row["rubric"]
    if rubric == "exact":
        return normalize(text) == normalize(row["expected"])
    if rubric == "sentences":
        return len(re.findall(r"[^.?!]+[.?!]+", text.strip())) == row["count"] and not text.startswith(("#", "-"))
    if rubric == "list":
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        return all(re.match(r"^(?:[-*+]\s|\d+\.\s)", line) for line in lines) and [
            re.sub(r"^(?:[-*+]\s|\d+\.\s)", "", line) for line in lines
        ] == row["expected"]
    if rubric == "json":
        try:
            return json.loads(text) == row["expected"]
        except ValueError:
            return False
    if match := PROGRAM.fullmatch(text):
        try:
            return code_grade(match[1], row) if rubric == "code" else sql_grade(match[1], row)
        except (ArithmeticError, KeyError, SyntaxError, TypeError, ValueError, sqlite3.Error):
            return False
    return False


def load_cases(snapshot):
    sources = load_sources(snapshot)
    rows = read_rows(SUITE)
    known = {fingerprint(data["question"]) for path in HOLDOUTS[:-1] for data in read_rows(path)}
    assert len(rows) == 300 and len({fingerprint(row["question"]) for row in rows}) == 300
    for row in rows:
        if fingerprint(row["question"]) in known:
            raise ValueError(f"{row['id']} appeared in an earlier holdout")
        knowledge = knowledge_for(row, sources) if "source" in row else KnowledgeResult()
        if row["rubric"] == "evidence" and not any(
            normalize(row["expected"]) in normalize(p.text) for p in knowledge.passages
        ):
            raise ValueError(f"Unverified anchor {row['id']}: {row['expected']}")
        yield row, knowledge


async def evaluate(args):
    cases = list(load_cases(args.wiki))
    if args.validate:
        print(f"Verified {len(cases)} frozen cases")
        return
    done = {
        (record["id"], record["mode"]) for record in read_rows(args.output)
    } if args.resume and args.output.exists() else set()
    with (
        httpx.Client(base_url=f"http://127.0.0.1:{args.port}", trust_env=False, timeout=100) as client,
        args.output.open("a" if args.resume else "x", encoding="utf-8") as output,
    ):
        for row, knowledge in cases:
            if args.knowledge_only and row["rubric"] not in {"evidence", "full_quote", "abstain"}:
                continue
            for mode in args.modes:
                if (row["id"], mode) in done:
                    continue
                rubric = row["rubric"]
                if rubric in {"full_quote", "abstain", "evidence"}:
                    question = f"Пакажы § {row['source']}." if rubric == "full_quote" else row["question"]
                    started = time.perf_counter()
                    result = await grounded_answer(
                        question, knowledge, None, strategy="adaptation" if mode in {"1.4", "adapted"} else "threshold",
                    )
                    supported = all(
                        any(p.source == e.source and e.text in p.text for p in knowledge.passages)
                        for e in result.confirmed_excerpts
                    )
                    if rubric == "full_quote":
                        match = result.text == f"{knowledge.passages[0].text} [1]"
                    elif rubric == "evidence":
                        match = bool(result.confirmed_excerpts) and normalize(row["expected"]) in normalize(result.text)
                    else:
                        match = result.text == NO_EVIDENCE
                    record = {"match": bool(match), "supported": supported, "method": result.method,
                              "source_count": len(result.used_sources), "text": result.text,
                              "seconds": time.perf_counter() - started}
                else:
                    options = {"lora": [{"id": 0, "scale": 1.0}]} if mode == "adapted" else {}
                    record = request(client, row["question"], 47, options, args.limit,
                                     profile="prompt" if mode == "1.4" else "baseline")
                    loop = ProseRepetition().feed(record["text"], final=True)
                    record.update(match=not loop and record["finish"] == "stop" and grade_generated(row, record["text"]),
                                  repetition=loop, markers=bool(CONTROL_PATTERN.search(record["text"])))
                print(json.dumps({**row, "mode": mode, **record}, ensure_ascii=False), file=output, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wiki", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--limit", type=int, default=160)
    parser.add_argument("--modes", nargs="+", choices=("1.3", "1.4", "base", "adapted"), default=("1.3", "1.4"))
    parser.add_argument("--validate", action="store_true")
    parser.add_argument("--knowledge-only", action="store_true")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    if not args.validate and args.output is None:
        parser.error("--output is required")
    if not 1 <= args.port <= 65535:
        parser.error("invalid loopback port")
    asyncio.run(evaluate(args))


if __name__ == "__main__":
    main()
