#!/usr/bin/env bash
# Runs one job on the rented box, detached from SSH, with a log and a heartbeat.
# Called by vastgpu (`setup`, `run`); uploaded to $VASTGPU_BOX_DIR/bin/.
#
#   run.sh start --name <job> --session <id> --workdir <dir under the checkout> --cmd-file <file>
#
# Layout (the checkout's runs directory must be gitignored, so the tree stays clean):
#   $VASTGPU_REPO_DIR/$VASTGPU_RUNS_REL/<session>/jobs/<job>/
#                         cmd.sh, job.log, heartbeat.json, pid, exit_code, started_utc,
#                         finished_utc, gpu_mem_peak_mib
#   $VASTGPU_BOX_DIR/current -> that directory   (what `status` and `guard` read)
#
# heartbeat.json is rewritten every $VASTGPU_HEARTBEAT_S seconds (default 60) while the job
# runs: seq, time, job, pid, log size, GPU utilisation and memory, done, exit_code. `guard`
# destroys the instance when seq stops moving for [guard].stale_min while done is false.
#
# Environment for every job: VASTGPU_SESSION, VASTGPU_BOX_ROOT, VASTGPU_BOX_DIR,
# VASTGPU_REPO_DIR, VASTGPU_RUNS_REL, VASTGPU_IMAGE_REF, and VASTGPU_JOURNAL (a JSON-lines
# file outside the checkout that `pull` brings back and `journal` appends to the project's
# log). Then the project's own job_env.sh ([box].job_env), if any, is sourced.
set -euo pipefail

R="${VASTGPU_BOX_ROOT:-/workspace}"
B="${VASTGPU_BOX_DIR:?VASTGPU_BOX_DIR unset (run through vastgpu)}"
REPO="${VASTGPU_REPO_DIR:?VASTGPU_REPO_DIR unset (run through vastgpu)}"
RUNS_REL="${VASTGPU_RUNS_REL:-runs/gpu}"
HB_S="${VASTGPU_HEARTBEAT_S:-60}"

mode="${1:-}"; shift || true
name="" session="" workdir="." cmd_file=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --name) name="$2"; shift 2 ;;
    --session) session="$2"; shift 2 ;;
    --workdir) workdir="$2"; shift 2 ;;
    --cmd-file) cmd_file="$2"; shift 2 ;;
    *) echo "run.sh: unknown argument $1" >&2; exit 2 ;;
  esac
done
[[ "$mode" == start || "$mode" == inner ]] || { echo "usage: run.sh start --name N --session S --workdir D --cmd-file F" >&2; exit 2; }
[[ "$name" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "run.sh: bad --name '$name'" >&2; exit 2; }
[[ "$session" =~ ^gpu-[0-9]{8}T[0-9]{6}-[0-9a-f]{8}$ ]] || { echo "run.sh: bad --session '$session'" >&2; exit 2; }
[[ "$workdir" != /* && "$workdir" != *..* ]] || { echo "run.sh: --workdir must be inside the checkout" >&2; exit 2; }
jd="$REPO/$RUNS_REL/$session/jobs/$name"

# Non-secret ids written by onstart.sh (image ref, Vast container id).
# shellcheck disable=SC1091
if [[ -f "$B/ids.env" ]]; then source "$B/ids.env"; fi
export VASTGPU_SESSION="$session" VASTGPU_BOX_ROOT="$R" VASTGPU_BOX_DIR="$B" VASTGPU_REPO_DIR="$REPO"
export VASTGPU_RUNS_REL="$RUNS_REL" VASTGPU_JOURNAL="$B/journal.jsonl"
# The project's environment for its jobs (toolchains, caches, its own names for the above).
# shellcheck disable=SC1091
if [[ -f "$B/bin/job_env.sh" ]]; then source "$B/bin/job_env.sh"; fi

hb_write() {  # hb_write <done:true|false> <exit_code|null>
  local seq=0 bytes=0 gpu="" peak=0 load=""
  [[ -f "$jd/seq" ]] && seq="$(cat "$jd/seq")"
  seq=$((seq + 1)); echo "$seq" > "$jd/seq"
  [[ -f "$jd/job.log" ]] && bytes="$(wc -c < "$jd/job.log" | tr -d ' ')"
  if command -v nvidia-smi >/dev/null 2>&1; then
    gpu="$(nvidia-smi --query-gpu=utilization.gpu,memory.used,memory.total --format=csv,noheader,nounits 2>/dev/null | head -n1 | tr -d ' ' || true)"
    local used="${gpu#*,}"; used="${used%%,*}"
    [[ -f "$jd/gpu_mem_peak_mib" ]] && peak="$(cat "$jd/gpu_mem_peak_mib")"
    if [[ "$used" =~ ^[0-9]+$ ]] && (( used > peak )); then peak="$used"; echo "$peak" > "$jd/gpu_mem_peak_mib"; fi
  fi
  [[ -r /proc/loadavg ]] && load="$(cut -d' ' -f1 /proc/loadavg)"
  printf '{"seq": %d, "ts_utc": "%s", "job": "%s", "session": "%s", "pid": %s, "done": %s, "exit_code": %s, "log_bytes": %d, "gpu_util_mem_used_total": "%s", "gpu_mem_peak_mib": %d, "load1": "%s"}\n' \
    "$seq" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$name" "$session" "$(cat "$jd/pid" 2>/dev/null || echo 0)" \
    "$1" "$2" "$bytes" "$gpu" "$peak" "$load" > "$jd/heartbeat.json.tmp"
  mv -f "$jd/heartbeat.json.tmp" "$jd/heartbeat.json"
}

if [[ "$mode" == start ]]; then
  [[ -f "$cmd_file" ]] || { echo "run.sh: no --cmd-file $cmd_file" >&2; exit 2; }
  [[ -d "$REPO/$workdir" ]] || { echo "run.sh: no directory $REPO/$workdir (push first)" >&2; exit 2; }
  mkdir -p "$B"
  if [[ -L "$B/current" && -f "$B/current/pid" && ! -f "$B/current/exit_code" ]]; then
    pid="$(cat "$B/current/pid")"
    if kill -0 "$pid" 2>/dev/null; then
      echo "run.sh: job $(basename "$(readlink "$B/current")") is still running (pid $pid); not starting $name" >&2
      exit 4
    fi
  fi
  if [[ -d "$jd" ]]; then mv "$jd" "$jd.$(date -u +%Y%m%dT%H%M%S)"; fi   # a rerun (e.g. --resume) keeps the old log
  mkdir -p "$jd"
  cp "$cmd_file" "$jd/cmd.sh"
  ln -sfn "$jd" "$B/current"
  self="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/$(basename "${BASH_SOURCE[0]}")"
  # tmux gives the job the tmux server's environment, not ours: pass the layout explicitly.
  inner=(env VASTGPU_BOX_ROOT="$R" VASTGPU_BOX_DIR="$B" VASTGPU_REPO_DIR="$REPO" VASTGPU_RUNS_REL="$RUNS_REL"
         VASTGPU_HEARTBEAT_S="$HB_S" bash "$self" inner --name "$name" --session "$session" --workdir "$workdir" --cmd-file "$jd/cmd.sh")
  if [[ -z "${VASTGPU_BOX_NO_TMUX:-}" ]] && command -v tmux >/dev/null 2>&1; then
    tmux new-session -d -s "vg-$name-$(date -u +%H%M%S)" "$(printf '%q ' "${inner[@]}")"
    how="tmux"
  else
    nohup "${inner[@]}" > /dev/null 2>&1 &
    how="nohup"
  fi
  for _ in $(seq 1 50); do [[ -f "$jd/heartbeat.json" ]] && break; sleep 0.2; done
  echo "run.sh: started job $name ($how); log $jd/job.log"
  exit 0
fi

# inner: the detached payload
echo $$ > "$jd/pid"
date -u +%Y-%m-%dT%H:%M:%SZ > "$jd/started_utc"
: > "$jd/job.log"
hb_write false null
( while sleep "$HB_S"; do hb_write false null; done ) &
hb=$!
set +e
( cd "$REPO/$workdir" && bash "$jd/cmd.sh" ) >> "$jd/job.log" 2>&1
rc=$?
set -e
kill "$hb" 2>/dev/null || true
wait "$hb" 2>/dev/null || true
echo "$rc" > "$jd/exit_code"
date -u +%Y-%m-%dT%H:%M:%SZ > "$jd/finished_utc"
hb_write true "$rc"
exit 0
