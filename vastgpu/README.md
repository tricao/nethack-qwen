# vastgpu

Rent a Vast.ai GPU box for a git project, run jobs on it, bring the results back with every hash checked, and make sure it never keeps billing.

It is one bash script plus three small box-side scripts. It knows nothing about the project that uses it: names, setup, upload rules and the like come from a config file. It was extracted from the ESCI Ads project, where it ran real training and scoring sessions; that project's config (`infra/gpu/vast.toml`) is a full real-world example.

## What it does

```
offers  ->  up  ->  push  ->  [upload]  ->  setup  ->  run JOB  ->  pull  ->  [journal]  ->  down
                       guard (in the background, the whole time)
```

- **offers:** searches Vast for single-GPU offers that pass your filters (GPU names, VRAM, CUDA, datacenter, verified, reliability, region, price, bandwidth price). Every returned offer is re-checked locally.
- **up:** rents the cheapest matching offer, but only if the planned cost (price × hours + bandwidth) is under your session cap and leaves your reserve credit. It also arms an **in-box dead-man** that destroys the instance through Vast's API after the session's hours plus a margin, even if your laptop is closed.
- **push:** sends the repo at one commit as a git bundle. The box gets exactly that commit, with a clean tree.
- **upload:** sends directories matching `[upload].path_re`, for example a model the job needs and the box cannot rebuild. Each is hash-checked here against its manifest and again on the box.
- **setup:** runs your setup script on the box as a job.
- **run JOB:** runs a job from the jobs file in tmux, detached from SSH, with a log and a heartbeat.
- **pull:** brings back the job's outputs and the session records, verifies every SHA-256, and checks each package's manifest.
- **journal:** appends JSON lines the jobs wrote on the box (an audit trail, for example) to a committed log, at most once per line.
- **down:** destroys the instance (never just stops it) and verifies it is gone.
- **guard:** a watchdog to run on your machine. It destroys the instance when:
  - the cost reaches the cap;
  - the session's hours run out;
  - the heartbeat stops;
  - the job log stops growing;
  - or the job is done and pulled but the box is still up.
- **status, list, whoami:** read-only.

Every command that spends money or changes anything **prints its plan and does nothing without `--execute`**.

## Requirements

- On your machine:
  - bash 3.2 or later (macOS `/bin/bash` works);
  - `jq`, `git`, `ssh`, `scp`, `rsync`, `awk`;
  - [`uv`](https://docs.astral.sh/uv/): the pinned `vastai` CLI runs through `uvx` in its own cached environment.
- On Vast:
  - an account with prepaid credit (prepaid credit is your hard spending limit);
  - an API key;
  - an SSH key registered in the account.
- The image must have bash and apt. The default config uses NVIDIA's CUDA image, pinned by digest.

## Adopting it in your project

1. **Get the files.** Copy this directory into your repo (for example `tools/vastgpu/`), or add it as a git subtree. Keep `box/` and `testdata/` next to the script.
2. **Write the config.** Copy `example/vastgpu.toml` to your repo root as `vastgpu.toml`, or put it anywhere and pass `--config`. Set at least:
   - `[project].name`: lower-case letters, digits and dashes. It names the box paths `/workspace/<name>` (the checkout) and `/workspace/<name>-box` (the tool's files), and the instance label.
   - `[project].runs_dir` (default `runs/gpu`): where session records live locally, and where jobs write in the box checkout. **Add it to `.gitignore`.** `push` and the jobs need a clean tree.
   - `[auth]`: the *name* of the environment variable holding your API key, and your SSH key paths.
   - `[offers]`, `[session]`, `[budget]`: what to rent and the money limits.
3. **Write the jobs file.** Copy `example/jobs.toml` (next to the config, or set `[project].jobs`). Each job has a command, the hours it may take, the outputs to bring back, and optionally the packages to manifest-check and the commands to run locally afterwards. The file header lists every field.
4. **Optional box scripts**, all relative to the config file:
   - `[setup].script`: run by `setup`. Make every step idempotent. `[setup].args` may use `{stages}`, `{expect}`, `{sha}` and `{session}`.
   - `[box].job_env`: sourced before every job. Use it for caches, toolchain paths, and your code's own names for the variables below.
   - `[box].scripts`: anything else the box needs, sent to `/workspace/<name>-box/bin/`.
5. **Optional rules:**
   - `[upload].path_re` and `manifest_jq`: what `upload` may send, and how to read a manifest's `[file, sha256]` pairs. If `path_re` is unset, uploads are off.
   - `[pull].refuse`: glob patterns that must never come back (for example raw data).
   - `[journal]`: the committed log that journal lines go to, the id field that prevents duplicates, and a check command and commit message to print.
6. **API key.** Create a key in the Vast console and export it in your shell profile under the name from `[auth].api_key_env`. It is never written to disk, never put on a command line, never sent to the box and never printed. **Do not run the tool under `bash -x`.**
7. **Run the tests**, then a short smoke session:

   ```
   bash tools/vastgpu/tests/test_vastgpu.sh
   vastgpu offers --job smoke
   vastgpu up --job smoke                 # read the plan
   vastgpu up --job smoke --execute       # rents: billing starts
   vastgpu guard --session latest --execute &
   vastgpu push --execute && vastgpu setup --execute && vastgpu run smoke --execute --wait-min 30
   vastgpu pull --execute && vastgpu down --execute && vastgpu list
   ```

   `--session` defaults to the latest session. Finish every session with `list`: it must say "nothing billable".

A project can wrap the tool in its own script to fix `--config` and keep its own command names. The ESCI Ads project does this in `infra/gpu/vast.sh`. Set `VASTGPU_PROG` there so messages name your wrapper.

## On the box

| Path or variable | What |
|---|---|
| `/workspace/<name>` (`$VASTGPU_REPO_DIR`) | the checkout, at the pushed commit |
| `/workspace/<name>-box` (`$VASTGPU_BOX_DIR`) | `bin/` (`run.sh` and your scripts), `jobs/`, `uploads/`, `bundles/`, `current` (the running job), `journal.jsonl`, the onstart and dead-man logs |
| `$VASTGPU_REPO_DIR/<runs_dir>/<session>/jobs/<job>/` | `job.log`, `heartbeat.json`, `exit_code`, peak GPU memory |
| `$VASTGPU_SESSION`, `$VASTGPU_BOX_ROOT`, `$VASTGPU_RUNS_REL`, `$VASTGPU_IMAGE_REF` | set for every job |
| `$VASTGPU_JOURNAL` | a JSON-lines file outside the checkout; `pull` brings it back |

Everything is on the instance disk. It survives a restart and is deleted by `down`.

## Environment variables on your machine

| Variable | Effect |
|---|---|
| the one named in `[auth].api_key_env` | your Vast API key |
| `VASTGPU_CONFIG` | config path, when `--config` is not given |
| `VASTGPU_RUNS_DIR` | session records directory, overriding `[project].runs_dir` |
| `VASTGPU_MOCK=1` | mock mode, like `--mock` |
| `VASTGPU_PROG` | the command name used in messages |

## Mock mode and tests

With `--mock`, every Vast call is answered from the hand-written fixtures in `testdata/`, and every box script runs locally against a scratch directory standing in for `/workspace`. Nothing leaves the machine. The fixtures follow the response shapes of the pinned CLI (`vastai 1.12.0`). Re-check them when you re-pin.

`tests/test_vastgpu.sh` runs the whole flow this way on the example project. It also covers:
- the refusals (cap, credit, dirty tree, unlisted uploads, refused pulls, tampered files);
- the guard's decisions;
- destroy when Vast returns an empty reply;
- the API key never reaching argv, disk, output or an `xtrace`.

## Limits

- One GPU per instance, one job at a time per instance, Vast only. Other providers would need their own `vast()` and `onstart`.
- The guard runs on your machine: if your machine is off, only the in-box dead-man (the session's hours plus the margin) stops the box. Keep `max_hours` honest.
- Cost figures are estimates; the Vast billing page is the record.
