#!/usr/bin/env bash
# Play LEGS more legs of each listed game, PAR at a time.  SEEDS="401 406" RELAY_MODEL=claude-opus-5-5 relay/more_legs.sh [legs=4] [parallel=5]
P=/home/tcao/projects/workspace/nethack-qwen; cd "$P" || exit 1
LEGS=${1:-4}; PAR=${2:-5}
one() {
  g=opus-g$1
  [ -e runs/STOP_COLLECT ] && return
  relay/relay_loop.sh "$g" "$LEGS" >> "runs/$g-relay.log" 2>&1
  pkill -f "play_cli.py serve $g\$" 2>/dev/null
  echo "$g done $(date +%T): $(tail -n 1 "runs/$g-relay.log" | cut -c1-90)"
}
export -f one; export P LEGS RELAY_MODEL
printf "%s\n" $SEEDS | xargs -P "$PAR" -I{} bash -c 'one {}'
