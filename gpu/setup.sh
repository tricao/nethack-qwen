#!/usr/bin/env bash
# vastgpu [setup].script: prepares the rented box, as job "setup", in the checkout `push` made.
# Every step is idempotent, so a rerun after a failure is safe. Pinned: uv, Python 3.12, the
# training packages (gpu/requirements-train.txt), llama.cpp (tag and commit), the base model revision.
set -euo pipefail
sha=""
while [[ $# -gt 0 ]]; do case "$1" in --sha) sha="$2"; shift 2 ;; *) echo "setup: unknown argument $1" >&2; exit 2 ;; esac; done
cd "$VASTGPU_REPO_DIR"
UV_VERSION=0.13.14
LLAMA_TAG=v1.1.1
LLAMA_COMMIT=1579b02545274244eb159d204218d8dfab37baf0

if [[ -z "${VASTGPU_BOX_NO_TMUX:-}" ]]; then   # skipped in vastgpu's mock mode
  echo "setup: apt packages"
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends git curl ca-certificates build-essential cmake python3.12-dev > /dev/null   # Python.h: triton (inside torch) compiles a helper on the first training step
fi

if ! command -v uv >/dev/null || [[ "$(uv --version | cut -d' ' -f2)" != "$UV_VERSION" ]]; then
  echo "setup: uv $UV_VERSION"
  mkdir -p "$VASTGPU_BOX_ROOT/.local/bin"
  curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" | env UV_INSTALL_DIR="$VASTGPU_BOX_ROOT/.local/bin" UV_NO_MODIFY_PATH=1 sh
fi

echo "setup: training venv"
[[ -x "$TRAIN_PY" ]] || uv venv -q --python 3.12 "$(dirname "$(dirname "$TRAIN_PY")")"
uv pip install -q --python "$TRAIN_PY" -r gpu/requirements-train.txt

echo "setup: llama.cpp $LLAMA_TAG"
if [[ ! -d "$LLAMA_CPP_DIR/.git" ]]; then
  git clone -q --depth 1 --branch "$LLAMA_TAG" https://github.com/ggml-org/llama.cpp.git "$LLAMA_CPP_DIR"
fi
[[ "$(git -C "$LLAMA_CPP_DIR" rev-parse HEAD)" == "$LLAMA_COMMIT" ]] || { echo "setup: llama.cpp is not at $LLAMA_COMMIT" >&2; exit 1; }
if [[ ! -x "$LLAMA_CPP_DIR/build/bin/llama-quantize" ]]; then
  cmake -S "$LLAMA_CPP_DIR" -B "$LLAMA_CPP_DIR/build" -DGGML_CUDA=OFF -DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_BUILD_SERVER=OFF -DCMAKE_BUILD_TYPE=Release > /dev/null
  cmake --build "$LLAMA_CPP_DIR/build" --target llama-quantize -j "$(nproc)" > /dev/null
fi
[[ -x "$CONVERT_PY" ]] || uv venv -q --python 3.12 "$(dirname "$(dirname "$CONVERT_PY")")"
uv pip install -q --python "$CONVERT_PY" --index-strategy unsafe-best-match \
  -r "$LLAMA_CPP_DIR/requirements/requirements-convert_hf_to_gguf.txt"

echo "setup: base model"
"$TRAIN_PY" - <<'EOF'
import sys
sys.path.insert(0, "gpu")
from huggingface_hub import snapshot_download
from train import BASE, BASE_REVISION
import time
for attempt in range(1, 6):  # the hub drops connections now and then; finished files are kept between tries
    try:
        print("  ", snapshot_download(BASE, revision=BASE_REVISION))
        break
    except Exception as e:
        if attempt == 5:
            raise
        print(f"  download attempt {attempt} failed ({e!r}); retrying in {30 * attempt}s", flush=True)
        time.sleep(30 * attempt)
EOF

echo "setup: checks"
"$TRAIN_PY" - <<'EOF'
import torch, transformers, peft
assert torch.cuda.is_available(), "CUDA not available to torch"
x = torch.randn(4096, 4096, device="cuda", dtype=torch.bfloat16)
torch.cuda.synchronize(); assert torch.isfinite(x @ x).all()
p = torch.cuda.get_device_properties(0)
print(f"   {p.name}, {p.total_memory / 2**30:.0f} GiB, torch {torch.__version__} (CUDA {torch.version.cuda}), "
      f"transformers {transformers.__version__}, peft {peft.__version__}")
EOF
"$CONVERT_PY" -c "import sys; sys.path.insert(0, '$LLAMA_CPP_DIR/gguf-py'); import gguf, transformers; print('   converter: transformers', transformers.__version__)"
[[ -z "$sha" || "$(git rev-parse HEAD)" == "$sha" ]] || { echo "setup: HEAD is not $sha" >&2; exit 1; }
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || { echo "setup: tree dirty" >&2; exit 1; }
echo "setup: PASS"
