#!/usr/bin/env bash
# Make sure a training run's model gets home. Run it locally, in the background, next to the guard:
#
#   gpu/capture.sh JOB RUN_DIR OLLAMA_NAME
#   gpu/capture.sh train models/nethack-qwen/1.0.0 nethack-qwen:1.0.0
#
# While JOB runs: every INTERVAL_S (default 600) it copies the run's small files (metrics.jsonl,
# train_config.json, adapter-best/, checkpoint/) from the box to runs/gpu/SESSION/backup/RUN_DIR,
# so a lost box still leaves the best adapter and a resumable checkpoint here.
# When JOB is done: `pull` (every file hash-checked, the package manifest too), retried; then
# registers the GGUF with Ollama; only after both succeed does it destroy the box (`down`).
# If the pull or the check fails it leaves the box up and exits non-zero: the guard's spend
# limits still apply. Never destroys a box whose outputs are not home.
set -uo pipefail
job="${1:?usage: capture.sh JOB RUN_DIR OLLAMA_NAME}"; run="${2:?}"; name="${3:?}"
cd "$(dirname "${BASH_SOURCE[0]}")/.."
interval="${INTERVAL_S:-600}"
gpu=./gpu.sh
ts() { date -u +%FT%TZ; }

sid="${SESSION:-$(ls -t runs/gpu | grep '^gpu-' | head -1)}"   # SESSION=... to pick one
[[ -n "$sid" ]] || { echo "$(ts) capture: no session" >&2; exit 2; }
backup="runs/gpu/$sid/backup/$run"; mkdir -p "$backup"
key="$HOME/.ssh/vastgpu_ed25519"; kh="$HOME/.ssh/vastgpu_known_hosts"
echo "$(ts) capture: session $sid, job $job, run $run, backups to $backup every ${interval}s"

read_status() {  # sets HB (heartbeat JSON or empty) and HOSTPORT ("host port"); not in a subshell
  local out; HB=""; HOSTPORT=""
  out="$($gpu status --session "$sid" 2>/dev/null)" || return 0
  HOSTPORT="$(sed -n 's/^ssh .* -p \([0-9]*\) [^@]*@\([^ ]*\).*/\2 \1/p' <<<"$out" | head -1)"
  HB="$(sed -n 's/^heartbeat //p' <<<"$out" | head -1 | jq -c 'select(type == "object")' 2>/dev/null)"
}

backup_now() {
  [[ -n "${HOSTPORT:-}" ]] || return 0
  local host="${HOSTPORT% *}" port="${HOSTPORT#* }"
  rsync -a --timeout=120 -e "ssh -i $key -o UserKnownHostsFile=$kh -o BatchMode=yes -o ConnectTimeout=20 -p $port" \
    --include='/metrics.jsonl' --include='/train_config.json' --include='/adapter-best/***' --include='/checkpoint/***' \
    --exclude='*' "root@$host:/workspace/nethack-qwen/$run/" "$backup/" 2>/dev/null ||
    { local rc=$?; echo "$(ts) capture: backup failed (rsync exit $rc)"; return 0; }
  echo "$(ts) capture: backup ok ($(du -sh "$backup" | cut -f1); last metric: $(tail -1 "$backup/metrics.jsonl" 2>/dev/null | cut -c1-90))"
}

while :; do
  read_status; hb="$HB"
  if [[ -z "$hb" ]]; then echo "$(ts) capture: no heartbeat this round"; sleep 60; continue; fi
  hj="$(jq -r '.job // ""' <<<"$hb")"; hd="$(jq -r '.done // false' <<<"$hb")"
  if [[ "$hj" == "$job" && "$hd" == true ]]; then break; fi
  [[ "$hj" == "$job" ]] && backup_now
  sleep "$interval"
done

echo "$(ts) capture: job $job is done; final backup, then pull"
backup_now
ok=""
for i in 1 2 3 4 5; do
  if $gpu pull --session "$sid" --job "$job" --execute; then ok=1; break; fi
  echo "$(ts) capture: pull attempt $i failed; retrying in 2 min"; sleep 120
done
[[ -n "$ok" ]] || { echo "$(ts) capture: PULL FAILED 5 times; box left up for a manual pull" >&2; exit 1; }
[[ -f "$run/nethack-qwen-q4_k_m.gguf" && -f "$run/adapter/adapter_model.safetensors" ]] ||
  { echo "$(ts) capture: pulled, but the GGUF or the adapter is missing in $run; box left up" >&2; exit 1; }
gpu/ollama_create.sh "$run" "$name" || { echo "$(ts) capture: ollama create failed; box left up" >&2; exit 1; }
echo "$(ts) capture: model home and registered as $name; destroying the box"
$gpu down --session "$sid" --execute
$gpu list
