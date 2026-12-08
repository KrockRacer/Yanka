"""Fit Qwen3.5's separate QKV LoRA projection to an already fused QKV+gate base."""

import argparse
from pathlib import Path


def align(base_path, adapter_path, output):
    import gguf
    import numpy as np

    base = gguf.GGUFReader(base_path)
    adapter = gguf.GGUFReader(adapter_path)
    for reader in (base, adapter):
        if reader.fields["general.architecture"].contents() != "qwen35":
            raise ValueError("Both input files must use the Qwen3.5 GGUF architecture")
    if adapter.fields["adapter.type"].contents() != "lora":
        raise ValueError("Expected a LoRA GGUF")
    if len(base.fields["tokenizer.ggml.tokens"].data) != 32768:
        raise ValueError("Expected the pinned Belarusian vocabulary")
    base_tensors = {tensor.name: tuple(int(size) for size in tensor.shape) for tensor in base.tensors}
    pairs = {}
    for tensor in adapter.tensors:
        name, sep, part = tensor.name.rpartition(".lora_")
        if not sep or part not in {"a", "b"} or tensor.data.dtype != np.float16:
            raise ValueError(f"Unexpected adapter tensor: {tensor.name}")
        pairs.setdefault(name, {})[part] = tensor.data
    padded = 0
    tensors = {}
    for name, pair in pairs.items():
        if set(pair) != {"a", "b"}:
            raise ValueError(f"Missing LoRA factor for {name}")
        a, b = pair["a"], pair["b"]
        if name not in base_tensors and name.endswith(".attn_qkv.weight"):
            fused = name.removesuffix(".attn_qkv.weight") + ".attn_qkv_gate.weight"
            if fused not in base_tensors or fused in pairs:
                raise ValueError(f"No unique fused companion for {name}")
            out_features = base_tensors[fused][1]
            padding = out_features - b.shape[0]
            if (b.shape[0], padding) != (8192, 4096):
                raise ValueError(f"Unexpected fused projection sizes for {name}")
            # llama.cpp stores [QKV; gate]. The pilot only trains QKV.
            b = np.pad(b, ((0, padding), (0, 0)))
            name = fused
            padded += 1
        if name not in base_tensors or (a.shape[1], b.shape[0]) != base_tensors[name] or a.shape[0] != b.shape[1]:
            raise ValueError(f"LoRA factors do not match {name}")
        tensors[f"{name}.lora_a"] = a
        tensors[f"{name}.lora_b"] = b
    if padded != 24:
        raise ValueError(f"Expected 24 fused GDN blocks in the 4B model, found {padded}")
    writer = gguf.GGUFWriter(output, "qwen35")
    writer.add_type(gguf.GGUFType.ADAPTER)
    writer.add_string(gguf.Keys.Adapter.TYPE, "lora")
    writer.add_float32(gguf.Keys.Adapter.LORA_ALPHA, float(adapter.fields["adapter.lora.alpha"].contents()))
    for name, data in tensors.items():
        writer.add_tensor(name, np.ascontiguousarray(data))
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()
    print(f"Aligned {padded} fused QKV projections and preserved {len(tensors)} adapter tensors.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--adapter", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.output.resolve() in {args.base.resolve(), args.adapter.resolve()}:
        parser.error("Choose a new adapter output")
    align(args.base, args.adapter, args.output)


if __name__ == "__main__":
    main()
