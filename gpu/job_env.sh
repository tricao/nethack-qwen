# Sourced on the box before every job. Caches on the instance disk (survives a restart).
export HF_HOME="$VASTGPU_BOX_ROOT/.cache/huggingface"
export UV_CACHE_DIR="$VASTGPU_BOX_ROOT/.cache/uv"
export PATH="$VASTGPU_BOX_ROOT/.local/bin:$HOME/.local/bin:$PATH"
export TRAIN_PY="$VASTGPU_BOX_ROOT/venv-train/bin/python"      # gpu/requirements-train.txt
export CONVERT_PY="$VASTGPU_BOX_ROOT/venv-convert/bin/python"  # llama.cpp's converter requirements
export LLAMA_CPP_DIR="$VASTGPU_BOX_ROOT/llama.cpp"
export EXPORT_WORK="$VASTGPU_BOX_ROOT/export-tmp"              # ~16 GB of intermediates, on the instance disk
export PYTHONUNBUFFERED=1
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True                  # sequences vary in length: less fragmentation
export USE_HUB_KERNELS=NO                                                 # never download kernels from the hub (see train.py)
