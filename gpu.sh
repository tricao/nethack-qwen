#!/usr/bin/env bash
# This project's vastgpu wrapper: loads VASTGPU_KEY (only that line) from .env and fixes the config.
#   ./gpu.sh offers --job smoke        ./gpu.sh whoami        ./gpu.sh up --job smoke [--execute]
# Never run under `bash -x`: the key would reach the trace.
set -euo pipefail
{ set +x; } 2>/dev/null
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ -z "${VASTGPU_KEY:-}" && -f "$here/.env" ]]; then
  VASTGPU_KEY="$(sed -n 's/^VASTGPU_KEY=//p' "$here/.env" | tail -n 1)"
fi
[[ -n "${VASTGPU_KEY:-}" ]] || { echo "gpu.sh: VASTGPU_KEY is not set and not in .env" >&2; exit 1; }
export VASTGPU_KEY VASTGPU_PROG=./gpu.sh
export PATH="$HOME/.local/bin:$PATH"   # uv/uvx
exec "$here/vastgpu/vastgpu" --config "$here/vastgpu.toml" "$@"
