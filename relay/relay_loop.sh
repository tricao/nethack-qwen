#!/usr/bin/env bash
# Play a relay game leg after leg with Opus until the character dies.
#   relay/relay_loop.sh opus-g82 [max_legs]
# Stop it any time with Ctrl-C, or create runs/STOP_RELAY to stop after the current leg.
# Each leg's report is saved as runs/<game>-leg<N>-report.txt.
set -u
GAME=${1:?game name}; MAX=${2:-30}
P=/home/tcao/projects/workspace/nethack-qwen
PY="$P/.venv/bin/python"
cd "$P" || exit 1
for ((i = 0; i < MAX; i++)); do
  [ -e runs/STOP_RELAY ] && { echo "STOP_RELAY found: stopping"; rm -f runs/STOP_RELAY; break; }
  "$PY" play_cli.py status "$GAME" | tee "runs/.relay_status-$GAME.json" > runs/.relay_status.json || { echo "status failed"; exit 1; }
  eval "$(GAME="$GAME" python3 -I - <<'PYEOF'
import json, os, shlex
s = json.load(open("runs/.relay_status-%s.json" % os.environ["GAME"]))  # per game: two relays can run at once
state = ("a lawful human VALKYRIE, XP level %s, HP %s, on Dlvl %s (deepest so far %s) at game turn %s, move %s. "
         "Read YOUR NOTES first: the last handover says where things stand. Harness v3."
         % (s["xp_level"], s["hp"], s["depth"], s["max_depth"], s["turns"], s["moves"]))
print("MOVES=%d ALIVE=%s STATE=%s" % (s["moves"], s["alive"], shlex.quote(state)))
PYEOF
)"
  [ "$ALIVE" = "True" ] || { echo "$GAME is dead: done"; break; }
  LEG=$((MOVES / 80 + 1)); END=$((LEG * 80))
  [ -f "runs/$GAME-extra.txt" ] && STATE="$STATE $(cat "runs/$GAME-extra.txt")"
  PROMPT=$(GAME="$GAME" END="$END" LEG="$LEG" STATE="$STATE" python3 -I -c '
import os
t = open("relay/leg_prompt_template.txt").read()
for k in ("GAME", "END", "LEG", "STATE"):
    t = t.replace("{" + k + "}", os.environ[k])
print(t)')
  echo "=== $GAME leg $LEG: moves $MOVES -> $END ($(date +%T))"
  claude -p "$PROMPT" --model "${RELAY_MODEL:-opus}" \
    --allowedTools "Bash(NETHACK_LEG_END=$END NETHACK_PLAYER=$GAME-leg$LEG $PY $P/play_cli.py *)" \
    | tee "runs/$GAME-leg$LEG-report.txt"
  NEW=$("$PY" play_cli.py status "$GAME" | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["moves"])')
  [ "$NEW" -gt "$MOVES" ] || { echo "leg $LEG made no moves: stopping (see the report above)"; break; }
done
