#!/usr/bin/env bash
# Set a rented box up and start a job on it, without ever waiting silently on a failed setup.
#   gpu/start_job.sh <session> <job>
# Runs `./gpu.sh setup`, reads the setup job's exit code from the heartbeat, retries a failed setup once,
# then starts the job. Exits non-zero, with the end of the status output, if setup fails twice,
# is still running after 60 minutes, or the job does not start. Spends nothing itself: the box is already rented.
set -uo pipefail
S=${1:?session}; JOB=${2:?job}
cd "$(dirname "$0")/.."
for try in 1 2; do
  ./gpu.sh setup --session "$S" --execute >/dev/null 2>&1
  sleep 45   # let the new setup job write its first heartbeat
  state=timeout
  for _ in $(seq 1 60); do
    out=$(./gpu.sh status --session "$S" 2>&1)
    hb=$(grep '^heartbeat' <<<"$out" | grep '"job":"setup"' || true)
    if grep -q '"done":true,"exit_code":0' <<<"$hb"; then state=pass; break; fi
    if grep -q '"done":true' <<<"$hb"; then state=fail; break; fi
    grep -q "status running" <<<"$out" || { echo "start_job: box is no longer running"; tail -n 8 <<<"$out"; exit 3; }
    sleep 60
  done
  [ "$state" = pass ] && break
  echo "start_job: setup $state (try $try)"; tail -n 12 <<<"$out" | cut -c1-220
  [ "$state" = timeout ] && exit 2
  [ "$try" = 2 ] && exit 1
done
echo "start_job: setup passed"
./gpu.sh run "$JOB" --session "$S" --execute 2>&1 | grep -v "Welcome\|Have fun" | tail -n 3
sleep 90
./gpu.sh status --session "$S" 2>&1 | grep '^heartbeat' | grep -q "\"job\":\"$JOB\"" || { echo "start_job: $JOB did not start"; exit 4; }
echo "start_job: $JOB is running"
