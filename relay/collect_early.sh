#!/usr/bin/env bash
# Early-game teacher data: Opus plays the first LEGS legs (80 moves each) of new seeds, PAR games at a time.
#   relay/collect_early.sh [first seed=401] [games=50] [legs=4] [parallel=5]
# Create runs/STOP_COLLECT to start no further games. Finished or already started games are skipped on a re-run
# only when they are dead or have reached legs*80 moves.
P=/home/tcao/projects/workspace/nethack-qwen; PY="$P/.venv/bin/python"; cd "$P" || exit 1
FIRST=${1:-401}; N=${2:-50}; LEGS=${3:-4}; PAR=${4:-5}
one() {
  seed=$1; g=opus-g$seed
  [ -e runs/STOP_COLLECT ] && return
  [ -f "runs/$g.state.json" ] || "$PY" play_cli.py new "$g" --seed "$seed" --model opus --role val --race hum \
      --align law --harness 3 > /dev/null || return
  read -r moves alive < <("$PY" play_cli.py status "$g" | python3 -I -c 'import json,sys; s=json.load(sys.stdin); print(s["moves"], s["alive"])')
  left=$(( (LEGS * 80 - moves + 79) / 80 ))
  if [ "$alive" = "True" ] && [ "$left" -gt 0 ]; then
    relay/relay_loop.sh "$g" "$left" >> "runs/$g-relay.log" 2>&1
  fi
  pkill -f "play_cli.py serve $g\$" 2>/dev/null
  echo "$g done $(date +%T): $(grep -c '^=== ' "runs/$g-relay.log" 2>/dev/null) leg(s) run"
}
export -f one; export P PY LEGS
{ [ -n "${SEEDS:-}" ] && printf "%s\n" $SEEDS || seq "$FIRST" $((FIRST + N - 1)); } | xargs -P "$PAR" -I{} bash -c 'one {}'
