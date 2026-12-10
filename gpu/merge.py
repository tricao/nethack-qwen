#!/usr/bin/env python3
"""Merge a LoRA adapter into the base model and save a plain Hugging Face model (for GGUF conversion).

    python gpu/merge.py --adapter models/nethack-qwen/1.0.0/adapter --out /tmp/merged
"""
import argparse

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer

from train import BASE, BASE_REVISION


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--revision", default=BASE_REVISION)
    ap.add_argument("--dtype", default="bfloat16", choices=["bfloat16", "float32"])
    args = ap.parse_args()
    model = AutoModelForCausalLM.from_pretrained(args.base, revision=args.revision, dtype=getattr(torch, args.dtype))
    model = PeftModel.from_pretrained(model, args.adapter).merge_and_unload()
    model.save_pretrained(args.out)
    AutoTokenizer.from_pretrained(args.base, revision=args.revision).save_pretrained(args.out)
    print(f"merged {args.adapter} into {args.base}@{args.revision[:12]} -> {args.out}")


if __name__ == "__main__":
    main()
