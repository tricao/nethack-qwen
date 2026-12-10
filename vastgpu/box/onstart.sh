#!/bin/bash
# Vast.ai onstart script of vastgpu (`vastgpu up` sends it with --onstart-cmd, comment lines
# stripped). In SSH launch mode Vast replaces the image entrypoint and runs this as root at
# every container start (docs.vast.ai, launch modes, seen 2026-12-01).
#
# It does three things and nothing else:
#   1. installs the few tools push and pull need (git, rsync, curl, tmux);
#   2. writes the in-box dead-man: after $VASTGPU_DEADMAN_MIN minutes it DESTROYS this
#      instance through Vast's API with the instance-scoped key Vast injects
#      ($CONTAINER_API_KEY; it can start, stop and destroy only this instance). It runs
#      whatever your machine does, so a closed laptop cannot leave a box billing;
#   3. marks itself done for `push`.
# The scoped key goes to a root-only file on the box (the dead-man reads it there). It is
# never printed, never copied back, and your account key never reaches the box.
B="${VASTGPU_BOX_ROOT:-/workspace}/${VASTGPU_PROJECT:-vastgpu}-box"
mkdir -p "$B/bin"
touch /root/.no_auto_tmux
echo "onstart $(date -u +%FT%TZ) session=${VASTGPU_SESSION:-} container=${CONTAINER_ID:-}" >> "$B/onstart.log"
# Non-secret ids for jobs (Vast does not export them to SSH sessions); box_run.sh sources this.
for v in VASTGPU_SESSION VASTGPU_PROJECT VASTGPU_IMAGE_REF VASTGPU_DEADMAN_MIN CONTAINER_ID VAST_CONTAINERLABEL; do printf 'export %s=%q\n' "$v" "${!v:-}"; done > "$B/ids.env"
( umask 077; printf '%s' "${CONTAINER_API_KEY:-}" > /root/.vastgpu_container_key )
cat > "$B/bin/deadman.sh" <<EOF
#!/bin/bash
sleep "\$(( \${1:-0} * 60 ))"
echo "\$(date -u +%FT%TZ) dead-man: destroying instance ${CONTAINER_ID:-unknown}" >> $B/deadman.log
curl -sS -m 60 --retry 5 -X DELETE -H "Authorization: Bearer \$(cat /root/.vastgpu_container_key)" "https://console.vast.ai/api/v0/instances/${CONTAINER_ID:-unknown}/" >> $B/deadman.log 2>&1
EOF
chmod 700 "$B/bin/deadman.sh"
export DEBIAN_FRONTEND=noninteractive
for i in 1 2 3; do
  apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates curl git rsync tmux >> "$B/onstart.log" 2>&1 && break
  sleep 20
done
if [[ "${VASTGPU_DEADMAN_MIN:-}" =~ ^[0-9]+$ ]] && ! pgrep -f "$B/bin/deadman.sh" >/dev/null; then
  nohup "$B/bin/deadman.sh" "$VASTGPU_DEADMAN_MIN" >/dev/null 2>&1 &
  echo "dead-man armed: $VASTGPU_DEADMAN_MIN min" >> "$B/onstart.log"
else
  echo "DEAD-MAN NOT ARMED (VASTGPU_DEADMAN_MIN='${VASTGPU_DEADMAN_MIN:-}')" >> "$B/onstart.log"
fi
date -u +%FT%TZ > "$B/onstart.done"
