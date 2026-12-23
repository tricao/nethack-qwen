#!/usr/bin/env python3
"""Package datasets/<model>.jsonl (build_dataset.py output) as an upload for the GPU box.

Splits by GAME, not by move: about VAL_FRACTION of each model's games go to validation, so the
validation set never holds near-copies of training moves. The split is deterministic (games are
ordered by the SHA-256 of their name). Files are gzipped with a fixed timestamp, so the same input
gives byte-identical output, and manifest.json lists every file's SHA-256 (vastgpu checks it).

    python3 gpu/make_sft.py --version 1.0.0          # -> datasets/sft/1.0.0/
    python3 gpu/make_sft.py --version 2.0.0 --src datasets/v3   # the harness v3 Opus set -> datasets/sft/2.0.0/
"""
import argparse
import collections
import gzip
import hashlib
import json
import math
import os

MODELS = ("opus", "sonnet", "haiku")
VAL_FRACTION = 0.10


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, help="package version, e.g. 1.0.0")
    ap.add_argument("--src", default="datasets", help="where build_dataset.py wrote <model>.jsonl")
    ap.add_argument("--dest", default="datasets", help="the package goes to <dest>/sft/<version>")
    args = ap.parse_args()
    out = os.path.join(args.dest, "sft", args.version)
    if os.path.exists(out):
        raise SystemExit(f"{out} already exists: packages are immutable, pick a new version")

    rows = collections.defaultdict(list)  # game -> lines
    for m in MODELS:
        if not os.path.exists(os.path.join(args.src, f"{m}.jsonl")):
            continue  # a set built for one teacher only
        for line in open(os.path.join(args.src, f"{m}.jsonl")):
            rows[json.loads(line)["meta"]["game"]].append(line)
    val_games = set()
    for m in MODELS:
        games = sorted((g for g in rows if g.split("-")[0] == m), key=lambda g: hashlib.sha256(g.encode()).hexdigest())
        if games:
            val_games.update(games[:max(1, math.ceil(len(games) * VAL_FRACTION))])

    os.makedirs(out)
    counts = {}
    for split in ("train", "val"):
        games = sorted(g for g in rows if (g in val_games) == (split == "val"))
        path = os.path.join(out, f"{split}.jsonl.gz")
        with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
            for g in games:
                for line in rows[g]:
                    f.write(line.encode())
        counts[split] = {"games": len(games), "examples": sum(len(rows[g]) for g in games)}
    stats = os.path.join(args.src, "stats.json")
    manifest = {
        "package": "nethack-qwen sft data", "version": args.version, "split": "by game",
        "val_fraction": VAL_FRACTION, "val_games": sorted(val_games), "counts": counts,
        "source_stats_sha256": sha256(stats) if os.path.exists(stats) else None,
        "files": [{"file": f, "sha256": sha256(os.path.join(out, f))} for f in ("train.jsonl.gz", "val.jsonl.gz")],
    }
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(json.dumps({"out": out, **counts, "val_games": sorted(val_games)}, indent=1))


if __name__ == "__main__":
    main()
