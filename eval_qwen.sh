#!/usr/bin/env bash
# The fixed yardstick: one model plays the held-out seeds on a pinned harness v3 revision, each game capped.
# usage: ./eval_qwen.sh <ollama model> [first seed=301] [games=20] [moves=500] [revision=33]
# Results: runs/eval/<model>-rev<revision>/seed<N>.jsonl (finished seeds are skipped, so a stopped run can be resumed).
cd "$(dirname "$0")"
model=$1; first=${2:-301}; games=${3:-20}; moves=${4:-500}; rev=${5:-33}
out="runs/eval/${model//:/-}-rev$rev"; mkdir -p "$out"
for seed in $(seq "$first" $((first + games - 1))); do
  [ -f runs/STOP_EVAL ] && break
  [ -f "$out/seed$seed.jsonl" ] && continue
  echo "=== $model seed $seed started $(date '+%F %T') ==="
  log=$(.venv/bin/python agent.py --model "$model" --seed "$seed" --role val --race hum --align law --harness 3 \
        --h3-rev "$rev" --steps "$moves" --quiet 2>&1 | tee /dev/stderr | sed -n 's/^log: //p')
  [ -n "$log" ] && mv "$log" "$out/seed$seed.jsonl"
done
