#!/usr/bin/env python3
"""Merge a LoRA adapter into the base model and save a plain Hugging Face model (for GGUF conversion).

    python gpu/merge.py --adapter models/nethack-qwen/1.0.0/adapter --out /tmp/merged
"""
import argparse
import os
import shutil

import torch
from huggingface_hub import snapshot_download
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from train import BASE, BASE_REVISION

BASE_FILES = ("config.json", "tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt", "generation_config.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--revision", default=BASE_REVISION)
    ap.add_argument("--dtype", default="bfloat16", choices=["bfloat16", "float32"])
    args = ap.parse_args()
    model = AutoModelForCausalLM.from_pretrained(args.base, revision=args.revision, dtype=getattr(torch, args.dtype), use_kernels=False)
    model = PeftModel.from_pretrained(model, args.adapter).merge_and_unload()
    model.save_pretrained(args.out)
    # Copy the base model's own config and tokenizer files over what transformers 5 saved: it writes them in
    # newer formats (tokenizer_config.json, rope settings in config.json) that llama.cpp's converter
    # (transformers 4.57) cannot read or would misread. Merging changes only weights, never the architecture.
    src = args.base if os.path.isdir(args.base) else snapshot_download(args.base, revision=args.revision)
    for f in BASE_FILES:
        if os.path.exists(os.path.join(src, f)):
            shutil.copy(os.path.join(src, f), args.out)
    AutoTokenizer.from_pretrained(args.out)  # the copied files load
    AutoModelForCausalLM.from_pretrained(args.out)  # and the weights still match the original config
    print(f"merged {args.adapter} into {args.base}@{args.revision[:12]} -> {args.out}")


if __name__ == "__main__":
    main()
