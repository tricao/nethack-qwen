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
| `relay_status.py` | One-line status for every long game in `runs/`. |
| `analyze.py` | Compares runs over their first N moves. |
| `build_dataset.py` | Replays the Claude relay games into fine-tuning data in `datasets/`. |
| `expert_guide.py`, `monster_info.py` | Expert advice and monster facts shown to the players. |
| `shim/fixedclock.c` | `LD_PRELOAD` shim that freezes the clock so replays stay identical; compiled automatically on first use. |

Results from the first comparison round are in [ANALYSIS.md](ANALYSIS.md).

## Not in the repo

`runs/` (game logs and saves) and `datasets/` (training data) are generated locally and are git-ignored,
because they are large. The files under `runs/` that ANALYSIS.md refers to are not included.
