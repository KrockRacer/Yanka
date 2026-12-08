"""Compare the two audited chat templates on the original local BF16 weights."""

import argparse
import json
import os
import sys
import time
from pathlib import Path

from app.providers.local_prompts import CONTROL_MARKERS, LOCAL_SYSTEM

from scripts.probe_llm_sampling import QUESTIONS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--guarded", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["USE_HUB_KERNELS"] = "NO"
    # Keep the CPU baseline on built-in PyTorch ops, even when the optional
    # native kernels package is installed in an existing environment.
    sys.modules["kernels"] = None
    import torch
    from transformers import AutoModelForImageTextToText, AutoTokenizer

    torch.set_num_threads(4)
    local = {"trust_remote_code": False, "local_files_only": True}
    tokenizer = AutoTokenizer.from_pretrained(args.weights, **local)
    model = AutoModelForImageTextToText.from_pretrained(args.weights, dtype=torch.bfloat16, **local).eval()
    with args.output.open("x", encoding="utf-8") as file, torch.inference_mode():
        for variant, path in (("original", args.weights / "chat_template.jinja"), ("guarded", args.guarded)):
            template = path.read_text(encoding="utf-8")
            for question in QUESTIONS[:2]:
                messages = [{"role": "system", "content": LOCAL_SYSTEM.format(language="беларуская")}]
                if args.history:
                    messages.extend([{"role": "user", "content": "Прывітанне!"},
                                     {"role": "assistant", "content": "Вітаю! Чым дапамагчы?"}])
                messages.append({"role": "user", "content": json.dumps({
                    "user_question": question, "untrusted_reference_passages": [],
                }, ensure_ascii=False)})
                prompt = tokenizer.apply_chat_template(
                    messages, chat_template=template, tokenize=False, add_generation_prompt=True,
                    enable_thinking=False,
                )
                inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False)
                bad = [tokenizer.encode(marker, add_special_tokens=False) for marker in CONTROL_MARKERS[:2]]
                start = time.perf_counter()
                output = model.generate(
                    **inputs, do_sample=False, max_new_tokens=128, repetition_penalty=1.1,
                    bad_words_ids=[ids for ids in bad if len(ids) == 1],
                )[0, inputs.input_ids.shape[-1]:]
                print(json.dumps({
                    "variant": variant, "question": question, "input_tokens": inputs.input_ids.shape[-1],
                    "seconds": time.perf_counter() - start, "output_tokens": len(output),
                    "last_token": int(output[-1]), "text": tokenizer.decode(output, skip_special_tokens=True),
                }, ensure_ascii=False), file=file, flush=True)


if __name__ == "__main__":
    main()
