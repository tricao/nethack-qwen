#!/usr/bin/env bash
# The fixed yardstick: one model plays the held-out seeds on a pinned harness v3 revision, each game capped.
# usage: ./eval_qwen.sh <ollama model> [first seed=301] [games=20] [moves=500] [revision=33]
# Results: runs/eval/<model>-rev<revision>/seed<N>.jsonl (finished seeds are skipped, so a stopped run can be resumed).
# FREEZE_CLOCK=1 pins the game's clock like the Opus game server does (the moon phase changes Luck from day to day);
# those results go to runs/eval/<model>-rev<revision>-fc/ so they never mix with games played on the real clock.
cd "$(dirname "$0")"
model=$1; first=${2:-301}; games=${3:-20}; moves=${4:-500}; rev=${5:-33}
out="runs/eval/${model//:/-}-rev$rev"
if [ "${FREEZE_CLOCK:-0}" = 1 ]; then
  out="$out-fc"; shim=$(.venv/bin/python -c "import play_cli; print(play_cli.build_shim())") || exit 1
fi
mkdir -p "$out"
for seed in $(seq "$first" $((first + games - 1))); do
  [ -f runs/STOP_EVAL ] && break
  [ -f "$out/seed$seed.jsonl" ] && continue
  echo "=== $model seed $seed started $(date '+%F %T') ==="
  log=$(LD_PRELOAD="${shim:-${LD_PRELOAD:-}}" .venv/bin/python agent.py --model "$model" --seed "$seed" --role val --race hum --align law --harness 3 \
        --h3-rev "$rev" --steps "$moves" --quiet 2>&1 | tee /dev/stderr | sed -n 's/^log: //p')
  [ -n "$log" ] && mv "$log" "$out/seed$seed.jsonl"
done
