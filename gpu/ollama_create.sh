#!/usr/bin/env bash
# Register a pulled run with the local Ollama: the stock qwen3:4b-instruct Modelfile (template, stop
# tokens, sampling) with only the weights swapped, so tuned and untuned models differ in nothing else.
#   gpu/ollama_create.sh models/nethack-qwen/1.0.0 nethack-qwen:1.0.0
#   then: .venv/bin/python agent.py --model nethack-qwen:1.0.0 --seed 7
set -euo pipefail
run="${1:?usage: ollama_create.sh RUN_DIR NAME}"; name="${2:?usage: ollama_create.sh RUN_DIR NAME}"
ollama="$(command -v ollama || echo "$HOME/.local/ollama/bin/ollama")"
gguf="$(cd "$run" && pwd)/nethack-qwen-q4_k_m.gguf"
[[ -f "$gguf" ]] || { echo "no $gguf" >&2; exit 1; }
"$ollama" show qwen3:4b-instruct --modelfile > /dev/null || { echo "run: $ollama pull qwen3:4b-instruct" >&2; exit 1; }
"$ollama" show qwen3:4b-instruct --modelfile | awk -v g="$gguf" '/^FROM /{ print "FROM " g; next } { print }' > "$run/Modelfile"
"$ollama" create "$name" -f "$run/Modelfile"
echo "created $name from $gguf"
