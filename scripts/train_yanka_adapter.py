"""Reproduce a bounded LoRA or QLoRA experiment on the original local checkpoint."""

import argparse
import gc
import json
import math
import os
import random
import sys
import time
from pathlib import Path

from scripts.yanka_dataset import CORPUS, audit, encode_dialogue, read_rows

TARGETS = ("q_proj", "v_proj", "in_proj_qkv")


def memory(torch, psutil):
    free, total = torch.cuda.mem_get_info()
    return {
        "ram_mib": round(psutil.Process().memory_info().rss / 2**20, 1),
        "system_free_mib": round(psutil.virtual_memory().available / 2**20, 1),
        "gpu_free_mib": round(free / 2**20, 1),
        "gpu_total_mib": round(total / 2**20, 1),
        "cuda_peak_allocated_mib": round(torch.cuda.max_memory_allocated() / 2**20, 1),
        "cuda_peak_reserved_mib": round(torch.cuda.max_memory_reserved() / 2**20, 1),
        "cpu_seconds": round(sum(psutil.Process().cpu_times()[:2]), 2),
    }


def validate_special_tokens(tokenizer, config):
    expected = {"<|im_start|>": 32736, "<|im_end|>": 32737, "<think>": 32759, "</think>": 32760}
    if len(tokenizer) != 32768 or config.vocab_size != 32768 or config.eos_token_id != 32735:
        raise ValueError("Unexpected reduced vocabulary or EOS")
    if any(tokenizer.encode(text, add_special_tokens=False) != [number] for text, number in expected.items()):
        raise ValueError("Unexpected chat or thinking token IDs")


def training(args):
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["USE_HUB_KERNELS"] = "NO"
    # Use the built-in reference kernels for Qwen, and the installed
    # bitsandbytes CUDA kernels for quantized linear layers.
    sys.modules["kernels"] = None
    import psutil
    import torch
    from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoConfig, AutoTokenizer, BitsAndBytesConfig, Qwen3_5ForCausalLM

    def report(event, **details):
        print(json.dumps({"event": event, **details}, ensure_ascii=False), flush=True)

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is unavailable in this environment")
    torch.manual_seed(args.seed)
    torch.set_num_threads(4)
    free, total = torch.cuda.mem_get_info()
    report("hardware", gpu=torch.cuda.get_device_name(), torch=torch.__version__, cuda=torch.version.cuda,
           **memory(torch, psutil))
    if free < 3000 * 2**20 or psutil.virtual_memory().available < 9 * 2**30:
        raise RuntimeError("Need at least 3000 MiB of free VRAM and 9 GiB available system RAM")
    torch.cuda.set_per_process_memory_fraction(min(0.91, (free - 350 * 2**20) / total))
    local = {"local_files_only": True, "trust_remote_code": False}
    config = AutoConfig.from_pretrained(args.weights, **local).text_config
    tokenizer = AutoTokenizer.from_pretrained(args.weights, **local)
    validate_special_tokens(tokenizer, config)
    if not config.tie_word_embeddings:
        raise ValueError("Expected tied embeddings")
    rows = read_rows(args.dataset)
    audit(rows)
    train = [row for row in rows if row["split"] == "train" and row["category"] not in {"sources", "abstain"}]
    valid = [row for row in rows if row["split"] == "validation"]
    if len(train) < args.steps or not valid:
        raise ValueError("The pilot needs distinct training rows and a validation split")
    random.Random(args.seed).shuffle(train)

    def batch(row):
        tokens, labels = encode_dialogue(tokenizer, row, args.length)
        input_ids = torch.tensor([tokens], device="cuda")
        return {"input_ids": input_ids, "labels": torch.tensor([labels], device="cuda")}

    kwargs = {}
    if args.method == "qlora":
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.bfloat16,
        )
    started = time.perf_counter()
    model, load_info = Qwen3_5ForCausalLM.from_pretrained(
        args.weights, config=config, device_map={"": 0}, dtype=torch.bfloat16,
        key_mapping={r"^model\.language_model\.": "model."}, output_loading_info=True,
        local_files_only=True, **kwargs,
    )
    missing = list(load_info.get("missing_keys", ()))
    if missing:
        raise RuntimeError(f"Missing text tensors: {missing[:8]}")
    model.config.use_cache = False
    embeddings = model.get_input_embeddings().weight
    head = model.get_output_embeddings().weight
    if tuple(embeddings.shape) != (32768, 2560) or embeddings.data_ptr() != head.data_ptr():
        raise RuntimeError("Text weights or tying differ from the original checkpoint")
    report("loaded", seconds=time.perf_counter() - started, embeddings=list(embeddings.shape),
           unused_vision_and_auxiliary=len(load_info.get("unexpected_keys", ())), **memory(torch, psutil))
    if args.method == "qlora":
        if not model.is_loaded_in_4bit:
            raise RuntimeError("Expected real 4-bit layers")
        model = prepare_model_for_kbit_training(
            model, gradient_checkpointing_kwargs={"use_reentrant": False},
        )
    else:
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model = get_peft_model(model, LoraConfig(
        task_type="CAUSAL_LM", r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0,
        target_modules=TARGETS, bias="none",
    ))
    parameters = [p for p in model.parameters() if p.requires_grad]
    if not parameters:
        raise RuntimeError("No trainable adapter tensor found")
    optimizer = torch.optim.AdamW(parameters, lr=args.lr)

    @torch.no_grad()
    def validation(adapter):
        adapter.eval()
        losses = [float(adapter(**batch(row)).loss) for row in valid[:1 if args.steps == 1 else len(valid)]]
        if any(not math.isfinite(loss) for loss in losses):
            raise RuntimeError("Validation loss is not finite")
        return sum(losses) / len(losses)

    report("validation_before", loss=validation(model))
    for step, row in enumerate(train[:args.steps], 1):
        started = time.perf_counter()
        model.train()
        optimizer.zero_grad(set_to_none=True)
        loss = model(**batch(row)).loss
        if not bool(loss.isfinite()):
            raise RuntimeError("Training loss is not finite")
        loss.backward()
        norm = torch.nn.utils.clip_grad_norm_(parameters, 1.0, error_if_nonfinite=True)
        if not float(norm) > 0:
            raise RuntimeError("Missing or zero training gradient")
        optimizer.step()
        report("step", step=step, loss=float(loss.detach()), grad_norm=float(norm),
               seconds=time.perf_counter() - started, **memory(torch, psutil))
        if psutil.virtual_memory().available < 3 * 2**30:
            raise RuntimeError("System RAM reserve fell below 3 GiB")
    report("validation_after", loss=validation(model))
    model.save_pretrained(args.output, safe_serialization=True)
    with torch.no_grad():
        probe = batch(valid[0])
        before = model(**probe).logits[0, -1].float().cpu()
    base = model.unload()
    del model, optimizer, parameters
    gc.collect()
    restored = PeftModel.from_pretrained(base, args.output, is_trainable=False).eval()
    with torch.no_grad():
        after = restored(**probe).logits[0, -1].float().cpu()
    difference = float((before - after).abs().max())
    if difference > 0.02 or not math.isfinite(difference):
        raise RuntimeError(f"Reloaded adapter differs from saved inference: {difference}")
    report("adapter_reloaded", max_logit_delta=difference, rank=args.rank, steps=args.steps,
           **memory(torch, psutil))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, default=CORPUS)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--method", choices=("qlora", "lora"), default="qlora")
    parser.add_argument("--length", type=int, choices=(256, 512), default=256)
    parser.add_argument("--rank", type=int, choices=(4, 8), default=4)
    parser.add_argument("--steps", type=int, default=1)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--seed", type=int, default=47)
    args = parser.parse_args()
    if args.output.exists() or not 1 <= args.steps <= 300:
        parser.error("Use a new output directory and 1–300 steps")
    training(args)


if __name__ == "__main__":
    main()
