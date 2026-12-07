"""Compare the source vocabulary and a local Qwen GGUF before inference."""

import argparse
import json
from pathlib import Path
from urllib.request import Request, urlopen

from gguf import GGUFReader
from tokenizers import Tokenizer

PROBES = (
    "Я іду ў школу. У трауры.",
    "п’еса, п'еса, аб’ём і пад’езд",
    "  Спадчына\n\nФранцыск Скарына",
    "Беларуская мова / русский / English 12345 😊",
    "<|im_start|>user\nПрывітанне!<|im_end|>\n<|im_start|>assistant\n",
)


def strings(reader: GGUFReader, key: str) -> list[str]:
    field = reader.fields[key]
    return [field.parts[index].tobytes().decode("utf-8") for index in field.data]


def expected_vocabulary(path: Path) -> tuple[list[str], list[str]]:
    tokenizer = json.loads(path.read_text(encoding="utf-8"))
    model = tokenizer["model"]
    by_id = {index: text for text, index in model["vocab"].items()}
    by_id.update({item["id"]: item["content"] for item in tokenizer["added_tokens"]})
    if set(by_id) != set(range(32768)):
        raise ValueError("Source vocabulary does not contain every ID from 0 to 32767")
    return [by_id[index] for index in range(32768)], [
        merge if isinstance(merge, str) else " ".join(merge)
        for merge in model["merges"]
    ]


def compare(actual: list[str], expected: list[str], label: str) -> None:
    if len(actual) != len(expected):
        raise ValueError(f"{label}: GGUF has {len(actual)} entries, expected {len(expected)}")
    for index, (left, right) in enumerate(zip(actual, expected, strict=True)):
        if left != right:
            raise ValueError(f"{label}: first difference at {index}: {left!r} != {right!r}")


def check_runtime(path: Path, port: int) -> None:
    tokenizer = Tokenizer.from_file(str(path))
    for text in PROBES:
        request = Request(
            f"http://127.0.0.1:{port}/tokenize",
            json.dumps({"content": text, "add_special": False, "parse_special": True}).encode(),
            {"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=15) as response:
            actual = json.load(response)["tokens"]
        expected = tokenizer.encode(text, add_special_tokens=False).ids
        if actual != expected:
            raise ValueError(f"Tokenization differs for {text!r}: {actual} != {expected}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokenizer", type=Path)
    parser.add_argument("gguf", type=Path)
    parser.add_argument("--port", type=int, help="Compare tokenization with a local llama-server")
    parser.add_argument("--vocab-only", action="store_true", help="Expect a GGUF without tensors")
    args = parser.parse_args()
    vocab, merges = expected_vocabulary(args.tokenizer)
    reader = GGUFReader(args.gguf, "r")
    compare(strings(reader, "tokenizer.ggml.tokens"), vocab, "Token IDs")
    compare(strings(reader, "tokenizer.ggml.merges"), merges, "BPE merges")
    if args.vocab_only:
        if reader.tensors:
            raise ValueError("The vocabulary-only file contains tensors")
    else:
        embeddings = next(tensor for tensor in reader.tensors if tensor.name == "token_embd.weight")
        if tuple(embeddings.shape) != (2560, 32768):
            raise ValueError(f"Unexpected embedding dimensions {embeddings.shape}")
        print("Matched embedding dimensions")
    print(f"Matched {len(vocab)} token IDs and {len(merges)} merges")
    if args.port is not None:
        check_runtime(args.tokenizer, args.port)
        print(f"Matched token IDs for {len(PROBES)} runtime probes")


if __name__ == "__main__":
    main()
