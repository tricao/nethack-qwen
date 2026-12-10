#!/usr/bin/env bash
# Qwen plays game after game (seed 7, 8, 9, ...) until each one dies. Create runs/STOP to end after the current game.
cd "$(dirname "$0")"
seed=${1:-7}
while [ ! -f runs/STOP ]; do
  echo "=== qwen seed $seed started $(date '+%F %T') ==="
  .venv/bin/python agent.py --steps 0 --seed "$seed" --quiet 2>&1 | tail -3
  seed=$((seed + 1))
done
