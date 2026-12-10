#!/usr/bin/env bash
# Example [setup].script: runs on the box as job "setup" (`vastgpu setup --execute`), in the
# checkout `push` made at $VASTGPU_REPO_DIR. Make every step idempotent: a rerun after a
# failure must be safe. End by checking that HEAD is the pushed commit and the tree is clean.
set -euo pipefail
sha=""
while [[ $# -gt 0 ]]; do case "$1" in --sha) sha="$2"; shift 2 ;; *) echo "setup: unknown argument $1" >&2; exit 2 ;; esac; done
cd "$VASTGPU_REPO_DIR"
if command -v apt-get >/dev/null 2>&1 && [[ -z "${VASTGPU_BOX_NO_TMUX:-}" ]]; then   # not in mock mode
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends build-essential > /dev/null
fi
# ... install the toolchain, build, fetch data ...
[[ -z "$sha" || "$(git rev-parse HEAD)" == "$sha" ]] || { echo "setup: HEAD is not $sha" >&2; exit 1; }
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || { echo "setup: tree dirty" >&2; exit 1; }
echo "setup: PASS"
