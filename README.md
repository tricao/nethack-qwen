# nethack-qwen

Language models playing NetHack through the [NetHack Learning Environment](https://pypi.org/project/nle/) (NLE).
A small local model (Qwen3 via Ollama) and Claude models play the same game with the same view
and action list, so they can be compared, and the Claude games can be turned into a fine-tuning set for Qwen.

## Setup

Linux, Python 3.10+, a C compiler (`cc`) and [Ollama](https://ollama.com) for the local models.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
ollama pull qwen3:4b
cp .env.example .env   # only needed for the Claude backend (--model haiku/sonnet/opus)
```

`OLLAMA_URL` overrides the Ollama address (default `http://127.0.0.1:11434`).

## Scripts

| File | What it does |
|---|---|
| `agent.py` | One model plays a game: Ollama (`--model qwen3:4b`) or Claude (`--model haiku/sonnet/opus`). `--help` lists the options. |
| `run_qwen_loop.sh [seed]` | Qwen plays game after game (seed, seed+1, …) until `runs/STOP` exists. |
| `play_cli.py` | Plays one move per command, so an outside agent (e.g. a Claude subagent) can be the player. Supports relay play across several players. |
| `harness3.py` | Harness v3 (`--harness 3`): the view and actions described in [docs/harness-v3-design.md](docs/harness-v3-design.md). |
| `relay_status.py` | One-line status for every long game in `runs/`. |
| `analyze.py` | Compares runs over their first N moves. |
| `build_dataset.py` | Replays the Claude relay games into fine-tuning data in `datasets/`. |
| `expert_guide.py`, `monster_info.py` | Expert advice and monster facts shown to the players. |
| `shim/fixedclock.c` | `LD_PRELOAD` shim that freezes the clock so replays stay identical; compiled automatically on first use. |

Results from the first comparison round are in [ANALYSIS.md](ANALYSIS.md).

## Harness versions

The harness is what turns the game into a text view and a list of allowed actions. `agent.py` and
`play_cli.py new` take `--harness N`; each game saves its version and revision, so old games replay exactly.

| Version | Actions |
|---|---|
| 1 (default) | single steps and raw commands; item commands ask for a letter and a direction (`key_<x>`, `dir_<dir>`); a depth limit (Dlvl <= XP level + 2) |
| 2 | adds multi-step actions (`fight_<dir>`, `explore_auto`, `rest_full`, `descend`, `eat_food`, `search_hidden`, `kick_door`), more hard safety rules and DUNGEON MEMORY; same depth limit |
| 3 | one action per decision, naming monsters, items and features (`fight_M1`, `throw_b_at_M2`, `goto_I1`, `eat_e`); no depth limit; see [docs/harness-v3-design.md](docs/harness-v3-design.md) |

New data-collection games are lawful human Valkyries on harness 3:
`play_cli.py new <name> --seed N --role val --race hum --align law --harness 3`.

## Fine-tuning Qwen on the Claude games

LoRA fine-tune of Qwen3-4B-Instruct-2507 on a rented GPU, using the bundled [vastgpu](vastgpu/README.md) tool
through `./gpu.sh` (it reads `VASTGPU_KEY` from `.env`; config in `vastgpu.toml`, jobs in `jobs.toml`).

| File | What it does |
|---|---|
| `gpu/make_sft.py` | Packages `datasets/*.jsonl` as `datasets/sft/<version>/` (split by game, gzipped, SHA-256 manifest). |
| `gpu/train.py` | The training run: prompt exactly as `agent.py` sends it, loss on the JSON answer only, eval of loss and action accuracy, resumable. |
| `gpu/export.sh`, `gpu/merge.py` | Merge the adapter, convert to GGUF with llama.cpp, quantize to Q4_K_M. |
| `gpu/setup.sh`, `gpu/job_env.sh` | Box setup (pinned uv, packages, llama.cpp, base model) and job environment. |
| `gpu/ollama_create.sh` | Registers a pulled model with Ollama, using the stock `qwen3:4b-instruct` template. |

```bash
python3 gpu/make_sft.py --version 1.0.0
./gpu.sh up --job timing --job train          # read the plan; add --execute to rent
./gpu.sh guard --execute &                     # watchdog: destroys the box at the cap or when idle
./gpu.sh push --execute && ./gpu.sh upload datasets/sft/1.0.0 --execute && ./gpu.sh setup --execute
./gpu.sh run timing --execute --wait-min 60    # speed + export check
./gpu.sh run train --execute
./gpu.sh pull --execute && ./gpu.sh down --execute && ./gpu.sh list
gpu/ollama_create.sh models/nethack-qwen/1.0.0 nethack-qwen:1.0.0
.venv/bin/python agent.py --model nethack-qwen:1.0.0 --seed 7
```

## Not in the repo

`runs/` (game logs and saves) and `datasets/` (training data) are generated locally and are git-ignored,
because they are large. The files under `runs/` that ANALYSIS.md refers to are not included.
