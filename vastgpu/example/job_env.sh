# Example [box].job_env: sourced by run.sh before every job, after the VASTGPU_* layout is set.
# Put caches on the instance disk (it survives a restart) and give your code its own names.
export HF_HOME="$VASTGPU_BOX_ROOT/.cache/huggingface"
export PATH="$VASTGPU_BOX_ROOT/.local/bin:$PATH"
export DEMO_SESSION="$VASTGPU_SESSION"
