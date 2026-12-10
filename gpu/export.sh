#!/usr/bin/env bash
# Package a trained run for Ollama: merge the adapter, convert to GGUF, quantize to Q4_K_M (like the
# stock qwen3 model), and write manifest.json with every file's SHA-256 (vastgpu checks it on pull).
#
#   gpu/export.sh RUN_DIR [ADAPTER]      # ADAPTER: adapter (default, the final one) or adapter-best
#
# Needs (set by gpu/job_env.sh on the box): TRAIN_PY (training venv python), CONVERT_PY (llama.cpp
# converter venv python), LLAMA_CPP_DIR (llama.cpp checkout with build/bin/llama-quantize).
set -euo pipefail
run="${1:?usage: export.sh RUN_DIR [adapter|adapter-best]}"; adapter="${2:-adapter}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${TRAIN_PY:?}" "${CONVERT_PY:?}" "${LLAMA_CPP_DIR:?}"
[[ -d "$run/$adapter" ]] || { echo "export: no $run/$adapter" >&2; exit 1; }
work="${EXPORT_WORK:-$(mktemp -d)}"; mkdir -p "$work"
trap 'rm -rf "$work/merged" "$work/model-bf16.gguf"' EXIT   # ~16 GB of intermediates

echo "export: merging $run/$adapter"
"$TRAIN_PY" "$here/merge.py" --adapter "$run/$adapter" --out "$work/merged" ${MERGE_ARGS:-}
echo "export: converting to GGUF"
"$CONVERT_PY" "$LLAMA_CPP_DIR/convert_hf_to_gguf.py" "$work/merged" --outtype bf16 --outfile "$work/model-bf16.gguf"
echo "export: quantizing to Q4_K_M"
"$LLAMA_CPP_DIR/build/bin/llama-quantize" "$work/model-bf16.gguf" "$run/nethack-qwen-q4_k_m.gguf" Q4_K_M

cd "$run"
rm -rf checkpoint
files=()
while IFS= read -r f; do files+=("$f"); done < <(find . -type f ! -name manifest.json | sed 's|^\./||' | LC_ALL=C sort)
{
  printf '{\n "package": "nethack-qwen", "exported_adapter": "%s", "llama_cpp": "%s",\n "files": [\n' \
    "$adapter" "$(git -C "$LLAMA_CPP_DIR" rev-parse HEAD 2>/dev/null || echo unknown)"
  n=0
  for f in "${files[@]}"; do
    n=$((n + 1)); sep=","; [[ $n -lt ${#files[@]} ]] || sep=""
    printf '  {"file": "%s", "sha256": "%s"}%s\n' "$f" "$(sha256sum "$f" | cut -d' ' -f1)" "$sep"
  done
  printf ' ]\n}\n'
} > manifest.json
echo "export: $(du -h nethack-qwen-q4_k_m.gguf | cut -f1) GGUF + ${#files[@]} files in $run, manifest.json written"
