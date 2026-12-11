#!/usr/bin/env bash
# Tests of vastgpu and its box scripts, without an account and without network.
#
#   bash infra/vastgpu/tests/test_vastgpu.sh            (all tests)
#   bash infra/vastgpu/tests/test_vastgpu.sh full_mock  (tests whose name contains "full_mock")
#
# The project is the example in ../example (project "demo"). Every Vast call is answered from
# ../testdata (hand-written fixtures in the documented response shapes), and every box script
# runs locally against a scratch directory standing in for the box's /workspace (mock mode).
# The git bundle round trip is real. bash 3.2 + jq.
set -uo pipefail

TOOL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VAST="$TOOL/vastgpu"
CONF="$TOOL/example/vastgpu.toml"
SID="gpu-20261201T120000-0123abcd"
FAKE_KEYS="FIXTURE-INSTANCE-KEY-NOT-REAL FIXTURE-ACCOUNT-KEY-NOT-REAL FIXTURE-TOKEN-NOT-REAL"
FILTER="${1:-}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/vastgpu-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
export VASTGPU_HEARTBEAT_S=1
unset VASTGPU_KEY VASTGPU_MOCK VASTGPU_RUNS_DIR VASTGPU_FAKE_NOW VASTGPU_CONFIG VASTGPU_MOCK_FIXTURES VASTGPU_MOCK_BOX VASTGPU_PROG 2>/dev/null || true
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.invalid

# ----------------------------------------------------------------------------- helpers
fail() { echo "    FAIL: $*" >&2; exit 1; }
has() { [[ "$1" == *"$2"* ]] || fail "expected to find '$2' in:"$'\n'"$1"; }
hasnt() { [[ "$1" != *"$2"* ]] || fail "did not expect '$2' in:"$'\n'"$1"; }
eq() { [[ "$1" == "$2" ]] || fail "expected '$2', got '$1'"; }
v() { "$VAST" --mock --config "$CONF" --runs-dir "$RUNS" --repo "$REPO" ${JOBS:+--jobs "$JOBS"} "$@" 2>&1; }   # mock run, stdout+stderr
calls() { cat "$RUNS/mock_calls.log" 2>/dev/null || true; }

make_repo() {  # a small git repo standing in for the project; two commits; a package source with a manifest
  REPO="$1"; mkdir -p "$REPO/pkgsrc/reference"
  printf 'not really onnx\n' > "$REPO/pkgsrc/model.onnx"
  printf '{"tok": 1}\n' > "$REPO/pkgsrc/tokenizer.json"
  printf 'parquet-ish\n' > "$REPO/pkgsrc/reference/outputs.parquet"
  local f; for f in model.onnx tokenizer.json reference/outputs.parquet; do
    jq -n --arg f "$f" --arg s "$(shasum -a 256 "$REPO/pkgsrc/$f" | cut -d' ' -f1)" '{file: $f, sha256: $s}'
  done | jq -s '{name: "pkg", version: "1.0.0", files: .}' > "$REPO/pkgsrc/manifest.json"
  printf '/models/\n/runs/\n' > "$REPO/.gitignore"
  git -C "$REPO" init -q -b main && git -C "$REPO" add -A && git -C "$REPO" commit -qm one
  printf 'two\n' > "$REPO/README" && git -C "$REPO" add -A && git -C "$REPO" commit -qm two
}

make_jobs() {  # a jobs file with a job that is safe to run locally
  JOBS="$1"
  cat > "$JOBS" <<'EOF'
[jobs.fake-train]
about = "test job"
gpu_names = ["A100_SXM4", "A100_PCIE"]
min_vram_gb = 40
workdir = "."
cmd = '''
set -euo pipefail
echo "step 1/2 DEMO_SESSION=$DEMO_SESSION"
mkdir -p models/pkg/1.0.0
cp -R pkgsrc/. models/pkg/1.0.0/
echo '{"id":"line-20261201T120500-aaaaaaaa","actor":"test"}' >> "$VASTGPU_JOURNAL"
echo "step 2/2 done"
'''
env = { FAKE_TEST = "1" }
expected_hours = 0.1
max_hours = 1
stall_min = 0
outputs = ["models/pkg/1.0.0", "runs/gpu/{session}"]
packages = ["models/pkg/1.0.0"]
verify = ["echo verify-me"]
EOF
}

setup_case() {  # fresh repo and runs dir for one test
  local d="$WORK/$1"; mkdir -p "$d"
  RUNS="$d/runs"; JOBS=""
  make_repo "$d/repo"
}

# ----------------------------------------------------------------------------- static checks

t_bash_syntax() {
  local f; for f in "$VAST" "$TOOL"/box/*.sh "$TOOL"/tests/*.sh "$TOOL"/example/*.sh; do bash -n "$f" || fail "bash -n $f"; done
  if command -v shellcheck >/dev/null 2>&1; then
    for f in "$VAST" "$TOOL"/box/*.sh "$TOOL"/example/setup.sh; do shellcheck -S warning "$f" || fail "shellcheck $f"; done
  else echo "    (shellcheck not installed: skipped)"; fi
}

t_tool_names_no_project() {   # project-neutral: no project's names, paths or decision ids in the tool
  local hits
  hits="$(grep -nE 'ADS_|ESCI|/ads\b|ads-box|infra/gpu|CT-[0-9]|OD-G|DEC-[0-9]|HW-DEV|HW-TRAIN|touch_log' \
          "$VAST" "$TOOL"/box/*.sh "$TOOL"/testdata/*.json || true)"
  [[ -z "$hits" ]] || fail "project-specific text in the tool:"$'\n'"$hits"
}

t_onstart_is_small_and_valid_without_comments() {
  setup_case onstart
  local s; s="$(v _script onstart)"
  s="${s#*$'\n'}"   # drop the mock banner
  (( ${#s} < 3000 )) || fail "onstart is ${#s} bytes"
  bash -n <(printf '%s\n' "$s") || fail "stripped onstart does not parse"
  has "$s" CONTAINER_API_KEY; has "$s" VASTGPU_DEADMAN_MIN; has "$s" 'VASTGPU_PROJECT'
  [[ "$(printf '%s\n' "$s" | sed 1d | grep -c '^[[:space:]]*#')" == 0 ]] || fail "comments left"
}

t_fixtures_are_marked_as_written_not_recorded() {
  local f; for f in "$TOOL"/testdata/*.json; do
    jq -e '(._fixture | test("WRITTEN BY HAND")) and has("response")' "$f" >/dev/null || fail "$f"
  done
}

t_toml_reader_reads_the_configs() {
  setup_case toml
  local c j
  c="$("$VAST" _toml "$CONF")" || fail "example config"
  j="$("$VAST" _toml "$TOOL/example/jobs.toml")" || fail "example jobs"
  eq "$(jq -r '.["cli.version"]' <<<"$c")" 1.12.0
  eq "$(jq -r '.["cli.wheel_sha256"] | length' <<<"$c")" 64
  has "$(jq -r '.["image.ref"]' <<<"$c")" "@sha256:"
  eq "$(jq -r '[.["offers.datacenter"], .["offers.verified"], .["offers.min_cuda"] >= 13] | all' <<<"$c")" true
  eq "$(jq -r '.["cli.env"].VASTAI_NO_UPDATE_CHECK' <<<"$c")" 1
  eq "$(jq -r '.["project.name"]' <<<"$c")" demo
  eq "$(jq -r '.["setup.describe"]' <<<"$c" | grep -c .)" 1
  eq "$(jq -r '.["jobs.train.cmd"]' <<<"$j")" "python train.py --out models/model/1.0.0"
  eq "$(jq -c '.["jobs.train.packages"]' <<<"$j")" '["models/model/1.0.0"]'
  has "$(jq -r '.["jobs.smoke.cmd"]' <<<"$j")" "smoke: PASS"
  # the reader refuses what it does not understand
  local bad="$WORK/toml/bad.toml" r
  for case in 'x = """a"""' $'a = 1\na = 2' 'x = 2026-12-01' '[[t]]' 'x = "unterminated'; do
    printf '%s\n' "$case" > "$bad"
    r="$("$VAST" _toml "$bad" 2>&1)" && fail "accepted: $case"
  done
  true
}

t_config_is_found_and_checked() {
  setup_case conf
  local o
  o="$("$VAST" --repo "$REPO" offers 2>&1)" && fail "ran without a config"
  has "$o" "no config at "; has "$o" "/conf/repo/vastgpu.toml"
  cp "$CONF" "$REPO/vastgpu.toml"; cp "$TOOL/example/jobs.toml" "$TOOL/example/setup.sh" "$TOOL/example/job_env.sh" "$REPO/"
  o="$(cd "$REPO" && "$VAST" --mock --runs-dir "$RUNS" offers --job train 2>&1)" || fail "$o"   # found at the repo root
  has "$o" 900001
  o="$(VASTGPU_CONFIG="$CONF" "$VAST" --mock --runs-dir "$RUNS" --repo "$REPO" offers --job train 2>&1)" || fail "$o"
  sed 's/^name = "demo"/name = "Bad Name"/' "$CONF" > "$REPO/vastgpu.toml"
  o="$(cd "$REPO" && "$VAST" --mock --runs-dir "$RUNS" offers 2>&1)" && fail "accepted a bad project name"
  has "$o" "[project].name"
  true
}

# ----------------------------------------------------------------------------- offers

t_offer_query_and_local_recheck() {
  setup_case offers
  local o shown
  o="$(v offers --job train)" || fail "$o"
  for term in "cuda_vers>=13.0" "datacenter=True" "verified=True" "cpu_arch=amd64" "gpu_name in [A100_SXM4,A100_PCIE]" "gpu_ram>=40" "dph<=2"; do has "$o" "$term"; done
  shown="$(awk '$1 ~ /^[0-9]+$/ { print $1 }' <<<"$o" | tr '\n' ' ')"
  eq "$shown" "900001 900002 "              # cheapest first; 900003-900008 each fail a re-check
  has "$o" 'credit: $40.00'
  for k in $FAKE_KEYS; do hasnt "$o" "$k"; done
}

t_offer_problems_catch_each_filter() {
  setup_case problems
  local fx="$WORK/problems/fx" base o
  mkdir -p "$fx"; cp "$TOOL"/testdata/*.json "$fx/"
  base="$(jq '.response[1]' "$TOOL/testdata/search_offers.json")"     # 900001, passes
  check() {  # check FIELD JSON-VALUE NEEDLE
    jq --argjson o "$base" --arg k "$1" --argjson v "$2" '.response = [$o + {($k): $v} + (if $k == "reliability" then {reliability2: $v} else {} end)]' \
      "$TOOL/testdata/search_offers.json" > "$fx/search_offers.json"
    o="$(VASTGPU_MOCK_FIXTURES="$fx" v offers --job train --regions SI,DE)"
    has "$o" "(no offer matches)"; has "$o" "$3"
  }
  jq --argjson o "$base" '.response = [$o]' "$TOOL/testdata/search_offers.json" > "$fx/search_offers.json"
  o="$(VASTGPU_MOCK_FIXTURES="$fx" v offers --job train --regions SI,DE)"; has "$o" 900001
  check cuda_max_good 12.8 cuda; check hosting_type 0 datacenter; check verification '"unverified"' verification
  check cpu_arch '"arm64"' cpu_arch; check reliability 0.9 reliability; check gpu_ram 24000 gpu_ram
  check cpu_cores_effective 8 vcpu; check cpu_ram 32000 cpu_ram; check dph_total 3.5 dph_total
  check inet_up_cost 0.2 inet_up_cost; check gpu_name '"RTX 4090"' "gpu RTX 4090"; check geolocation '"Ohio, US"' region
  check num_gpus 2 num_gpus; check disk_space 50 disk; check rented true "not rentable"
}

# ----------------------------------------------------------------------------- the dry-run flow

t_dry_run_flow_offers_up_push_down() {   # offers -> up (plan only) -> push (bundle created locally) -> down (plan only)
  setup_case dry
  local o head
  v offers --job train >/dev/null || fail offers
  o="$(v up --job train --session-id "$SID")" || fail "$o"
  has "$o" "PLAN ONLY"; has "$o" "vastai create instance 900001"; has "$o" "--ssh --direct"; has "$o" "--label demo-$SID"
  has "$o" "nvidia/cuda:13.0.3-cudnn-runtime-ubuntu24.04@sha256:"
  eq "$(jq -r '[.status, (.instance_id // "none"), .offer.id, .max_hours, .deadman_min] | map(tostring) | join(" ")' "$RUNS/$SID/session.json")" "planned none 900001 10 660"
  hasnt "$(calls)" '"create","instance"'
  o="$(v push --session "$SID")" || fail "$o"
  head="$(git -C "$REPO" rev-parse HEAD)"
  has "$o" "PLAN ONLY"; has "$o" "box scripts run.sh, setup.sh, job_env.sh -> "; has "$o" "/mockbox/demo-box/bin/"
  [[ -f "$RUNS/$SID/demo-${head:0:12}.bundle" ]] || fail "no bundle"
  git -C "$REPO" bundle verify -q "$RUNS/$SID/demo-${head:0:12}.bundle" >/dev/null 2>&1 || fail "bundle does not verify"
  [[ ! -e "$RUNS/$SID/mockbox/demo" ]] || fail "something was sent"
  o="$(v down --session "$SID")" || fail "$o"
  has "$o" "nothing to destroy"
  hasnt "$(calls)" '"destroy","instance"'
}

t_up_refuses_above_the_cap_and_without_credit() {
  setup_case refuse
  local o
  o="$(v up --job train --cap 2)" && fail "accepted cap 2"; has "$o" "exceeds the session cap"
  o="$(v up --job train --max-hours 60 --cap 100)" && fail "accepted 60 h"; has "$o" "add credit first"
  o="$(v up --job train --max-dph 0.5)" && fail "accepted max-dph"; has "$o" "no offer matches"
  true
}

t_push_refuses_a_dirty_tree() {
  setup_case dirty
  local o
  v up --job train --session-id "$SID" >/dev/null || fail up
  printf 'changed\n' > "$REPO/README"
  o="$(v push --session "$SID")" && fail "pushed a dirty tree"
  has "$o" "uncommitted changes"
}

# ----------------------------------------------------------------------------- the full mock session

t_full_mock_session() {
  setup_case full
  make_jobs "$WORK/full/jobs.toml"
  local o head box jd hb
  head="$(git -C "$REPO" rev-parse HEAD)"
  o="$(v up --job fake-train --session-id "$SID" --execute)" || fail "$o"
  has "$o" "BILLING HAS STARTED"; has "$o" "running"
  eq "$(jq -r '[.status, .instance_id, .instance.gpu_name] | map(tostring) | join("|")' "$RUNS/$SID/session.json")" "running|7835610|A100 SXM4"
  has "$(calls)" '"--onstart-cmd"'; has "$(calls)" '"--cancel-unavail"'; has "$(calls)" "VASTGPU_SESSION=$SID"; has "$(calls)" "VASTGPU_PROJECT=demo"

  o="$(v push --session "$SID" --execute)" || fail "$o"
  box="$RUNS/$SID/mockbox"
  has "$o" "pushed    $head"
  eq "$(git -C "$box/demo" rev-parse HEAD)" "$head"
  eq "$(git -C "$box/demo" status --porcelain --untracked-files=no)" ""
  for f in run.sh setup.sh job_env.sh; do [[ -f "$box/demo-box/bin/$f" ]] || fail "$f not uploaded"; done

  o="$(v setup --session "$SID")" || fail "$o"
  has "$o" "PLAN ONLY"; has "$o" "--sha $head"; has "$o" "the project's toolchain"
  o="$(v setup --session "$SID" --execute --wait-min 2)" || fail "$o"
  has "$o" "setup: PASS"; has "$o" "job setup: exit 0"

  o="$(v run fake-train --session "$SID" --execute --wait-min 2)" || fail "$o"
  has "$o" "plan      job fake-train (test job)"; has "$o" "step 2/2 done"; has "$o" "exit 0"
  has "$o" "DEMO_SESSION=$SID"                                              # job_env.sh was sourced
  jd="$box/demo/runs/gpu/$SID/jobs/fake-train"
  hb="$(cat "$jd/heartbeat.json")"
  eq "$(jq -r '[.done, .exit_code, (.seq >= 2), (.log_bytes > 0)] | map(tostring) | join(" ")' <<<"$hb")" "true 0 true true"
  [[ -f "$box/demo-box/journal.jsonl" ]] || fail "no journal on the box"
  eq "$(git -C "$box/demo" status --porcelain --untracked-files=no)" ""      # outputs are gitignored

  o="$(v status --session "$SID")" || fail "$o"
  has "$o" '"done":true'; has "$o" "step 2/2 done"; has "$o" "cost"; has "$o" "ssh -i"

  o="$(v pull --session "$SID")" || fail "$o"
  has "$o" "PLAN ONLY"; [[ ! -e "$REPO/models" ]] || fail "pulled without --execute"
  o="$(v pull --session "$SID" --execute)" || fail "$o"
  has "$o" "every sha256 matches the box"; has "$o" "manifest hashes OK"; has "$o" "verify-me"; has "$o" "vastgpu journal --session $SID"
  [[ -f "$REPO/models/pkg/1.0.0/manifest.json" ]] || fail "package not pulled"
  [[ -f "$RUNS/$SID/box/jobs/fake-train/job.log" ]] || fail "job log not pulled"
  eq "$(grep -c '"id"' "$RUNS/$SID/journal.jsonl")" 1
  o="$(v pull --session "$SID" --execute)" && fail "overwrote a package"
  has "$o" "already exists here"

  o="$(v guard --session "$SID" --once)" || fail "$o"
  hasnt "$o" "WOULD DESTROY"

  o="$(v down --session "$SID")" || fail "$o"
  has "$o" "PLAN ONLY"; has "$o" "vastai destroy instance 7835610 -y"
  o="$(v down --session "$SID" --execute)" || fail "$o"
  has "$o" "is gone from 'show instances'"
  eq "$(jq -r .status "$RUNS/$SID/session.json")" destroyed
  o="$(v list)" || fail "$o"; has "$o" "nothing billable"

  local all; all="$(cat $(find "$RUNS/$SID" "$REPO/models" -type f) 2>/dev/null)"
  for k in $FAKE_KEYS; do hasnt "$all" "$k"; done
}

t_upload_sends_only_hash_checked_packages() {
  setup_case upload
  local o box rec
  v up --job train --session-id "$SID" --execute >/dev/null || fail up
  o="$(v upload --session "$SID" models/pkg/1.0.0)" && fail "uploaded before push"
  mkdir -p "$REPO/models/pkg" && cp -R "$REPO/pkgsrc" "$REPO/models/pkg/1.0.0"     # gitignored, like real packages
  o="$(v upload --session "$SID" models/pkg/1.0.0)" || fail "$o"
  has "$o" "PLAN ONLY"; has "$o" "4 files"
  o="$(v upload --session "$SID" models/pkg/1.0.0 --execute)" && fail "uploaded before push"
  has "$o" "push the repo first"
  v push --session "$SID" --execute >/dev/null || fail push
  o="$(v upload --session "$SID" models/pkg/1.0.0/ --execute)" || fail "$o"
  has "$o" "4 files, every sha256 matches"; has "$o" "uploaded  models/pkg/1.0.0"
  box="$RUNS/$SID/mockbox"
  cmp -s "$REPO/models/pkg/1.0.0/model.onnx" "$box/demo/models/pkg/1.0.0/model.onnx" || fail "model.onnx not on the box"
  eq "$(git -C "$box/demo" status --porcelain --untracked-files=no)" ""
  rec="$(jq -c '.uploads[0] | [.paths, .files, (.sums_sha256 | length)]' "$RUNS/$SID/session.json")"
  eq "$rec" '[["models/pkg/1.0.0"],4,64]'
  has "$(jq -r '.events[].what' "$RUNS/$SID/session.json" | tr '\n' ' ')" "uploaded"
  for bad in pkgsrc models/pkg models/pkg/1.0.0/model.onnx models/../pkgsrc/1.0.0 data/esci; do
    o="$(v upload --session "$SID" "$bad")" && fail "accepted $bad"
    has "$o" "not an uploadable path"
  done
  # a package that fails its manifest hashes is refused before anything is sent
  printf 'tampered\n' > "$REPO/models/pkg/1.0.0/tokenizer.json"
  o="$(v upload --session "$SID" models/pkg/1.0.0 --execute)" && fail "uploaded a tampered package"
  has "$o" "manifest hash check failed"
  cp "$REPO/pkgsrc/tokenizer.json" "$REPO/models/pkg/1.0.0/tokenizer.json"
  # no symlinks
  ln -s /etc/hosts "$REPO/models/pkg/1.0.0/extra"
  o="$(v upload --session "$SID" models/pkg/1.0.0)" && fail "accepted a symlink"
  has "$o" "symlink"
}

t_upload_is_off_without_path_re() {
  setup_case uploadoff
  local o conf="$WORK/uploadoff/conf"
  mkdir -p "$conf"; cp "$TOOL"/example/* "$conf/"
  awk '/^\[upload\]/ { skip = 1; next } /^\[/ { skip = 0 } !skip' "$TOOL/example/vastgpu.toml" > "$conf/vastgpu.toml"
  "$VAST" --mock --config "$conf/vastgpu.toml" --runs-dir "$RUNS" --repo "$REPO" up --job train --session-id "$SID" >/dev/null 2>&1 || fail up
  o="$("$VAST" --mock --config "$conf/vastgpu.toml" --runs-dir "$RUNS" --repo "$REPO" upload --session "$SID" models/pkg/1.0.0 2>&1)" && fail "uploaded"
  has "$o" "uploads are off"
}

t_manifest_check() {
  setup_case manifest
  local pkg="$REPO/models/pkg/1.0.0" o
  mkdir -p "$REPO/models/pkg" && cp -R "$REPO/pkgsrc" "$pkg"
  o="$(v _manifest "$pkg")" || fail "$o"; has "$o" "manifest: ok"
  printf 'x\n' > "$pkg/tokenizer.json"
  o="$(v _manifest "$pkg")" && fail "accepted a tampered package"; has "$o" "tokenizer.json: sha256 differs"
  cp "$REPO/pkgsrc/tokenizer.json" "$pkg/"; rm "$pkg/reference/outputs.parquet"
  o="$(v _manifest "$pkg")" && fail "accepted a missing file"; has "$o" "outputs.parquet: missing"
  jq '.files += [{file: "../escape", sha256: "00"}]' "$REPO/pkgsrc/manifest.json" > "$pkg/manifest.json"
  cp "$REPO/pkgsrc/reference/outputs.parquet" "$pkg/reference/"
  o="$(v _manifest "$pkg")" && fail "accepted a path outside"; has "$o" "leaves the directory"
  true
}

t_tampered_box_file_fails_the_pull() {
  setup_case tamper
  make_jobs "$WORK/tamper/jobs.toml"
  v up --job fake-train --session-id "$SID" --execute >/dev/null || fail up
  v push --session "$SID" --execute >/dev/null || fail push
  v run fake-train --session "$SID" --execute --wait-min 2 >/dev/null || fail run
  # corrupt the package after the job, so its manifest no longer matches (the box-side sums still agree)
  printf 'corrupted\n' > "$RUNS/$SID/mockbox/demo/models/pkg/1.0.0/tokenizer.json"
  local o; o="$(v pull --session "$SID" --execute)" && fail "pull accepted a package that does not match its manifest"
  has "$o" "HASH CHECK FAILED"; has "$o" "tokenizer.json: sha256 differs from manifest.json"
}

t_pull_refuses_configured_paths() {
  setup_case refusepull
  make_jobs "$WORK/refusepull/jobs.toml"
  sed -i.bak 's|^outputs = .*|outputs = ["data/raw", "runs/gpu/{session}"]|' "$JOBS"
  v up --job fake-train --session-id "$SID" --execute >/dev/null || fail up
  local o; o="$(v pull --session "$SID")" && fail "planned to pull data/"
  has "$o" "matches [pull].refuse 'data/*'"
}

t_journal_appends_new_lines_once() {
  setup_case journal
  local o log
  v up --job train --session-id "$SID" >/dev/null || fail up
  log="$REPO/gpu-journal.jsonl"
  printf '{"id":"old"}\n' > "$log"
  printf '{"id":"new-1"}\n{"id":"new-2"}\n' > "$RUNS/$SID/journal.jsonl"
  o="$(v journal --session "$SID")" || fail "$o"; has "$o" "PLAN ONLY"; has "$o" "journal lines from GPU session $SID"
  eq "$(grep -c '"id"' "$log")" 1
  v journal --session "$SID" --execute >/dev/null || fail append
  eq "$(sed 1d "$log" | tr '\n' ' ')" '{"id":"new-1"} {"id":"new-2"} '
  o="$(v journal --session "$SID" --execute)" && fail "appended twice"
  has "$o" "already"
}

# ----------------------------------------------------------------------------- guard

t_guard_decisions() {
  setup_case guard
  local s='{"cap_usd": 10, "max_hours": 5, "start_epoch": 1000000, "offer": {"dph_total": 1.0}, "instance": {"dph_total": 1.0}, "credit_at_up": 40, "stall_min": 30}'
  local st='{}' r R hb='{"job": "train", "seq": 1, "done": false, "log_bytes": 10}'
  g() {  # g NOW CREDIT HB [S]: one decision -> $R; keeps the guard state in $st (not in a subshell)
    r="$(jq -n --argjson s "${4:-$s}" --argjson st "$st" --argjson c "$2" --argjson hb "$3" --argjson now "$1" \
         '{s: $s, st: $st, credit: $c, hb: $hb, stale: 20, idle: 45, now: $now}' | "$VAST" _guard_decide)" || fail "$r"
    st="$(jq -c .st <<<"$r")"; R="$(jq -r '.reason // "none"' <<<"$r")"
  }
  g 1000000 40 "$hb"; eq "$R" none
  g $((1000000 + 19*60)) 39.7 '{"job": "train", "seq": 2, "done": false, "log_bytes": 20}'; eq "$R" none
  g $((1000000 + 40*60)) 39.4 '{"job": "train", "seq": 2, "done": false, "log_bytes": 20}'; has "$R" heartbeat   # seq stuck 21 min
  st='{}'; g 1000000 40 "$hb"
  local i; for i in 2 3 4; do g $((1000000 + (i - 1) * 600)) 40 "{\"job\": \"train\", \"seq\": $i, \"done\": false, \"log_bytes\": 10}"; done
  has "$R" "log has not grown"                                            # heartbeats move, the log does not
  st='{}'; g 1000000 29 "$hb"; has "$R" "session cap"                     # credit drop $11 > cap $10
  st='{}'; g $((1000000 + 18036)) 40 "$hb" "$(jq -c '.cap_usd = 100' <<<"$s")"; has "$R" ceiling   # 5.01 h
  st='{}'; local sp; sp="$(jq -c '.pulled = {epoch: 1000660}' <<<"$s")"                           # done, pulled, idle
  g 1000600 40 '{"job": "train", "seq": 9, "done": true, "log_bytes": 10}' "$sp"; eq "$R" none
  g $((1000600 + 51*60)) 40 '{"job": "train", "seq": 9, "done": true, "log_bytes": 10}' "$sp"; has "$R" "pulled"
  st='{}'                                       # done but not pulled; later heartbeat reads fail: keep the box
  g 1000000 40 '{"job": "train", "seq": 9, "done": true, "log_bytes": 10}'; eq "$R" none
  g $((1000000 + 31*60)) 40 null; eq "$R" none
  g $((1000000 + 300*60)) 40 null; has "$R" ceiling                     # the spend limits still apply
  st='{}'                                                                 # no job yet: an hour of grace
  g 1000000 40 '{}'; eq "$R" none
  g $((1000000 + 59*60)) 40 null; eq "$R" none
  g $((1000000 + 61*60)) 40 null; has "$R" heartbeat
}

t_guard_destroys_on_budget() {
  setup_case budget
  make_jobs "$WORK/budget/jobs.toml"
  local o start rc
  v up --job fake-train --session-id "$SID" --execute >/dev/null || fail up
  start="$(jq -r .start_epoch "$RUNS/$SID/session.json")"
  rc=0; o="$(VASTGPU_FAKE_NOW=$((start + 30*3600)) v guard --session "$SID" --once)" || rc=$?   # 30 h x 0.7611 > $20
  eq "$rc" 3; has "$o" "WOULD DESTROY"; hasnt "$(calls)" '"destroy","instance"'
  hasnt "$o" "parse error"; has "$o" "job - seq - done -"   # no heartbeat yet (before push)
  rc=0; o="$(VASTGPU_FAKE_NOW=$((start + 30*3600)) v guard --session "$SID" --once --execute)" || rc=$?
  eq "$rc" 4; has "$o" "DESTROYING"; has "$o" "is gone"
  eq "$(jq -r .status "$RUNS/$SID/session.json")" destroyed
}

t_down_after_the_in_box_dead_man_fired() {
  setup_case deadman
  make_jobs "$WORK/deadman/jobs.toml"
  local o
  v up --job fake-train --session-id "$SID" --execute >/dev/null || fail up
  jq '.instances["7835610"].state = "destroyed"' "$RUNS/mock_state.json" > "$RUNS/x" && mv "$RUNS/x" "$RUNS/mock_state.json"
  o="$(v down --session "$SID" --execute)" || fail "$o"
  has "$o" "already gone"; hasnt "$(calls)" '"destroy","instance"'
  eq "$(jq -r .status "$RUNS/$SID/session.json")" destroyed
  has "$(v list)" "nothing billable"
}

t_down_when_the_destroy_reply_is_empty() {   # regression: the real CLI prints nothing on a successful destroy
  setup_case emptydestroy
  make_jobs "$WORK/emptydestroy/jobs.toml"
  local fx="$WORK/emptydestroy/fx" o
  mkdir -p "$fx"; cp "$TOOL"/testdata/*.json "$fx/"
  jq '.response = null' "$TOOL/testdata/destroy_instance.json" > "$fx/destroy_instance.json"
  v up --job fake-train --session-id "$SID" --execute >/dev/null || fail up
  o="$(VASTGPU_MOCK_FIXTURES="$fx" v down --session "$SID" --execute)" || fail "$o"
  has "$o" "verifying anyway"; has "$o" "verified  instance 7835610 is gone"
  has "$(calls)" '"destroy","instance"'
  eq "$(jq -r .status "$RUNS/$SID/session.json")" destroyed
  has "$(v list)" "nothing billable"
}

# ----------------------------------------------------------------------------- bundle round trip

t_git_bundle_round_trip() {
  setup_case bundle
  local head bundle clone box o
  v up --job train --session-id "$SID" >/dev/null || fail up
  v push --session "$SID" >/dev/null || fail push
  head="$(git -C "$REPO" rev-parse HEAD)"; bundle="$RUNS/$SID/demo-${head:0:12}.bundle"
  clone="$WORK/bundle/clone"
  git clone -q "$bundle" "$clone" || fail "clone from the bundle"
  eq "$(git -C "$clone" rev-parse HEAD)" "$head"
  eq "$(cat "$clone/README")" two
  eq "$(git -C "$clone" rev-list --count HEAD)" 2
  box="$WORK/bundle/box"; mkdir -p "$box/demo-box/bundles"; echo x > "$box/demo-box/onstart.done"
  cp "$bundle" "$box/demo-box/bundles/"
  local script; script="$(v _script push | sed 1d)"
  o="$(VASTGPU_BOX_DIR="$box/demo-box" VASTGPU_REPO_DIR="$box/demo" bash -s -- "$(basename "$bundle")" "$head" HEAD <<<"$script" 2>&1)" || fail "$o"
  has "$o" "push: HEAD=$head clean"
  o="$(VASTGPU_BOX_DIR="$box/demo-box" VASTGPU_REPO_DIR="$box/demo" bash -s -- "$(basename "$bundle")" "$(printf '0%.0s' $(seq 40))" HEAD <<<"$script" 2>&1)" && fail "checked out a commit not in the bundle"
  true
}

# ----------------------------------------------------------------------------- secrets

t_real_cli_path_keeps_the_key_off_argv_disk_and_output() {
  setup_case real
  local bin="$WORK/real/bin" rec="$WORK/real/rec" key o rc
  key="k3y-$(printf 'x%.0s' $(seq 40))"
  mkdir -p "$bin"
  cat > "$bin/uvx" <<EOF
#!/usr/bin/env bash
printf '%s\n' "\$@" > "$rec.argv"
printf 'vast=%s\ncfgkey=%s\nnocheck=%s\n' "\${VAST_API_KEY:-}" "\${VASTGPU_KEY:-}" "\${VASTAI_NO_UPDATE_CHECK:-}" > "$rec.env"
case " \$* " in
  *" user "*) printf '{"credit": 12.5, "echo": "%s"}\n' "\$VAST_API_KEY" ;;
  *" instances "*) printf '{"error": true, "status_code": 401, "msg": "bad key %s"}\n' "\$VAST_API_KEY" >&2 ;;
esac
EOF
  chmod +x "$bin/uvx"
  o="$(PATH="$bin:$PATH" VASTGPU_KEY="$key" "$VAST" --config "$CONF" --runs-dir "$RUNS" --repo "$REPO" whoami 2>&1)" || fail "$o"
  has "$o" "credit: 12.5"; hasnt "$o" "$key"
  hasnt "$(cat "$rec.argv")" "$key"
  eq "$(sed -n 1,5p "$rec.argv" | tr '\n' ' ')" "--exclude-newer 2026-11-25T00:00:00Z --from vastai==1.12.0 vastai "
  eq "$(cat "$rec.env")" "vast=$key"$'\n'"cfgkey="$'\n'"nocheck=1"
  rc=0; o="$(PATH="$bin:$PATH" VASTGPU_KEY="$key" "$VAST" --config "$CONF" --runs-dir "$RUNS" --repo "$REPO" list 2>&1)" || rc=$?
  eq "$rc" 1; has "$o" 401; has "$o" "<redacted>"; hasnt "$o" "$key"
  o="$("$VAST" --config "$CONF" --runs-dir "$RUNS" --repo "$REPO" whoami 2>&1)" && fail "ran without a key"
  has "$o" "VASTGPU_KEY is not set"
  [[ -z "$(grep -rl "$key" "$RUNS" 2>/dev/null)" ]] || fail "the key reached the session records"
}

fake_real_uvx() {  # fake_real_uvx BIN: a uvx answering like the real CLI; search offers is ~200 KB
  mkdir -p "$1"
  jq -c '.response[0]' "$TOOL/testdata/search_offers.json" > "$1/offer.json"
  cat > "$1/uvx" <<UVX
#!/usr/bin/env bash
case " \$* " in
  *" user "*) printf '{"credit": 25.0}\n' ;;
  *" offers "*) jq --slurpfile o "$1/offer.json" -n '[range(30) as \$i | \$o[0] + {id: (1000 + \$i), pad: ("x" * 6000)}]' ;;
esac
UVX
  chmod +x "$1/uvx"
}

t_real_cli_path_handles_a_large_search_response() {   # regression: a ~200 KB search hung the empty check (bash 3.2)
  setup_case big
  local bin="$WORK/big/bin" o p i
  fake_real_uvx "$bin"
  ( PATH="$bin:$PATH" VASTGPU_KEY="k3y-big-not-real" "$VAST" --config "$CONF" --runs-dir "$RUNS" --repo "$REPO" offers --job smoke \
      > "$WORK/big/out" 2>&1 ) & p=$!
  for i in $(seq 1 60); do kill -0 "$p" 2>/dev/null || break; sleep 0.5; done
  if kill -0 "$p" 2>/dev/null; then pkill -P "$p" 2>/dev/null; kill "$p"; fail "offers did not finish in 30 s"; fi
  wait "$p" || fail "$(cat "$WORK/big/out")"
  o="$(cat "$WORK/big/out")"
  has "$o" "credit: \$25.00  (nothing was rented)"
}

t_xtrace_never_shows_the_key() {
  setup_case xtrace
  local bin="$WORK/xtrace/bin" key o
  key="k3y-xtrace-$(printf 'y%.0s' $(seq 30))"
  fake_real_uvx "$bin"
  o="$(PATH="$bin:$PATH" VASTGPU_KEY="$key" bash -x "$VAST" --config "$CONF" --runs-dir "$RUNS" --repo "$REPO" whoami 2>&1)" || fail "$o"
  has "$o" "credit: 25"; hasnt "$o" "$key"
}

# ----------------------------------------------------------------------------- runner
pass=0 failed=0 names=""
for t in $(declare -F | awk '{ print $3 }' | grep '^t_'); do
  [[ -z "$FILTER" || "$t" == *"$FILTER"* ]] || continue
  if out="$( ( set -e; "$t" ) 2>&1 )"; then
    pass=$((pass + 1)); echo "ok    ${t#t_}"; [[ -z "$out" ]] || echo "$out" | grep '^    (' || true
  else
    failed=$((failed + 1)); names="$names ${t#t_}"; echo "FAIL  ${t#t_}"; echo "$out" | tail -n 30 | sed 's/^/      /'
  fi
done
echo "$pass passed, $failed failed${names:+:$names}"
[[ $failed -eq 0 ]]
