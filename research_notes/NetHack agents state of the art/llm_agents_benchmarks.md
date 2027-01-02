# LLM agents that play NetHack, and the benchmarks that score them (as of 24 Dec 2026)

Reading note on reliability. "Primary" means the authors' own paper, repo, leaderboard or blog. Paper numbers below were extracted from the arXiv HTML versions through a fetch-and-summarise tool, not by reading the PDFs by eye, so individual table cells should be spot-checked before being quoted in anything formal. The BALROG lookup table was downloaded directly from the BALROG GitHub repo and is exact.

## 1. BALROG: metric definition, leaderboard, harness

### Takeaway
BALROG's NetHack "progression" is a monotone lookup table (derived from human win probabilities) applied to the maximum dungeon depth and maximum experience level reached, taking the larger of the two; the best single-life leaderboard entry is GPT-6-Astra-Max at 13.2 ± 2.7%, with Claude-Opus-5-Max second at 7.3 ± 1.6%. BALROG's harness is deliberately thin (text + ASCII map, named primitive commands, 16-observation history, no skills, no notes), which later work identifies as the main reason scores are so low.

### Cited Findings

Metric definition
- Primary. The metric is built from the human-play dataset of Hambro et al. (2022): for each dungeon level and each experience level, the value is the probability that a human game which reached that level ended in ascension. Dlvl 1 and XL 1 are defined as 0%, ascension as 100%. An agent's progress is "the highest progression achieved between the dungeon level and experience level attained", i.e. the max of the two. — [BALROG paper, Appendix F.2](https://arxiv.org/html/2411.13543v1)
- Primary (code). Each step the code reads experience level and depth from `blstats`, forms the keys `Xp:<n>` and `Dlvl:<n>`, and raises `progression` to the table value if larger. Progression never decreases. — [BALROG progress.py](https://raw.githubusercontent.com/balrog-ai/BALROG/main/balrog/environments/nle/progress.py)
- Primary (data, downloaded verbatim). The full table, as fractions (multiply by 100 for percent) — [BALROG achievements.json](https://raw.githubusercontent.com/balrog-ai/BALROG/main/balrog/environments/nle/achievements.json):

| Dlvl | value | Dlvl | value | Dlvl | value | Dlvl | value | Dlvl | value |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.0000 | 11 | 0.1613 | 21 | 0.3929 | 31 | 0.7101 | 41 | 0.7674 |
| 2 | 0.0154 | 12 | 0.2061 | 22 | 0.4083 | 32 | 0.7176 | 42 | 0.7725 |
| 3 | 0.0175 | 13 | 0.2566 | 23 | 0.4258 | 33 | 0.7232 | 43 | 0.7772 |
| 4 | 0.0212 | 14 | 0.2925 | 24 | 0.4452 | 34 | 0.7284 | 44 | 0.7813 |
| 5 | 0.0265 | 15 | 0.3088 | 25 | 0.4664 | 35 | 0.7328 | 45 | 0.7859 |
| 6 | 0.0354 | 16 | 0.3249 | 26 | 0.5068 | 36 | 0.7369 | 46 | 0.7890 |
| 7 | 0.0485 | 17 | 0.3401 | 27 | 0.5544 | 37 | 0.7421 | 47 | 0.7930 |
| 8 | 0.0696 | 18 | 0.3526 | 28 | 0.6016 | 38 | 0.7471 | 48 | 0.7967 |
| 9 | 0.0977 | 19 | 0.3655 | 29 | 0.6465 | 39 | 0.7537 | 49 | 0.8018 |
| 10 | 0.1256 | 20 | 0.3790 | 30 | 0.6913 | 40 | 0.7610 | 50 | 0.8068 |

| XL | value | XL | value | XL | value |
|---|---|---|---|---|---|
| 1 | 0.0000 | 11 | 0.2548 | 21 | 0.7287 |
| 2 | 0.0185 | 12 | 0.3326 | 22 | 0.7371 |
| 3 | 0.0208 | 13 | 0.4144 | 23 | 0.7443 |
| 4 | 0.0242 | 14 | 0.4940 | 24 | 0.7513 |
| 5 | 0.0291 | 15 | 0.5779 | 25 | 0.7586 |
| 6 | 0.0369 | 16 | 0.6261 | 26 | 0.7642 |
| 7 | 0.0508 | 17 | 0.6563 | 27 | 0.7703 |
| 8 | 0.0745 | 18 | 0.6810 | 28 | 0.7760 |
| 9 | 0.1170 | 19 | 0.7015 | 29 | 0.7783 |
| 10 | 0.1791 | 20 | 0.7174 | 30 | 0.7805 |

  Other keys in the same file: `Home 1` 0.3661, `Home 2` 0.5462, `Home 3` 0.5493, `Home 4` 0.5611, `Home 5` 0.5656, `Astral Plane` 0.8746, `You ascend t…` 1.0. The step code shown above only builds `Xp:` and `Dlvl:` keys, so whether the Home / Astral / ascend keys are ever awarded by the current code was not confirmed.
- Primary. NetHack+ renames this metric BAL_max and defines BAL_min(d, x) = min(p_d(d), p_x(x)) over the same two human-derived mappings, arguing BAL_max rewards diving without gaining experience ("reward hacking": agents "descend rapidly but die early"). — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)

Leaderboard (balrogai.com, fetched 24 Dec 2026; latest submission shown 2026-09-20; page says it updates weekly on Mondays). Primary. — [balrogai.com](https://balrogai.com)

| Rank on NetHack | Model | NetHack % ± SE | Avg % over all BALROG envs | Submitted | Tags |
|---|---|---|---|---|---|
| 1 | GPT-6-Astra-Max | 13.2 ± 2.7 | 68.3 ± 2.0 | 2026-09-18 | Open (not "Checked") |
| 2 | Claude-Opus-5-Max | 7.3 ± 1.6 | 63.4 ± 1.8 | 2026-09-20 | Open |
| 3 | Gemini-3-Pro | 6.8 ± 3.2 | 58.1 ± 2.1 | 2026-02-03 | Checked, Open |
| 4 | Gemini-3-Flash | 4.0 ± 0.8 | 48.1 ± 2.4 | 2026-02-13 | Checked, Open |
| 5 | GPT-5.6-Terra-Max | 3.3 ± 1.9 | 53.2 ± 2.0 | 2026-09-20 | Open |
| 6 | GPT-5.6-Sol-Max | 3.2 ± 0.4 | 60.0 ± 2.0 | 2026-09-18 | Open |
| 7 | Gemini-3.1-Pro | 3.0 ± 0.5 | 56.9 ± 2.0 | 2026-02-21 | Checked, Open |
| 8 | Gemini-3.1-Pro-Thinking | 2.6 ± 0.3 | 57.0 ± 2.0 | 2026-02-25 | Checked, Open |
| 9 | Claude-Opus-4.5-Thinking | 2.4 ± 0.3 | 43.0 ± 2.3 | 2026-02-24 | Checked, Open |
| 10 | Claude-Opus-4.5 | 2.0 ± 0.5 | 43.5 ± 2.3 | 2026-02-24 | Checked, Open |
| 11 | Grok-4 | 1.8 ± 0.8 | 43.6 ± 2.2 | 2025-07-23 | Checked, Open |
| 12 | GPT-5.6-Luna-Max | 1.7 ± 0.4 | 45.6 ± 1.7 | 2026-09-18 | Open |

  "Checked" means the BALROG team reproduced the result; the September 2026 entries (the top two) carry only "Open".
- Primary. Original paper results (Nov 2024, 5 seeds): o1-preview 1.57 ± 0.40%, Claude-3.5-Sonnet 0.58 ± 0.52% (text) and 1.16 ± 0.42% (vision), GPT-4o 0.37 ± 0.37%; best individual run reached Dlvl 3 / XL 4. — [BALROG paper](https://arxiv.org/html/2411.13543v1)
- Primary. NetHack+ reports the Gemini-3 Pro BALROG entry in more detail: n=5, mean Dlvl 5.60 ± 1.94, mean XL 3.40 ± 0.81, BAL_max 6.77 ± 3.59 (median 2.12), BAL_min 1.84 ± 0.60; and gives GPT-6 Astra's leaderboard entry as BAL_max 13.24, BAL_min 4.03, calling it "the strongest single-life BALROG leaderboard entry". — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Primary. Human baseline on the same metric, from 46,796 NAO games: mean BAL_min 5.41 ± 0.06 (median 2.12), mean BAL_max 8.05 (median 2.91), mean Dlvl 6.48, mean XL 5.04; 1.8% of those human games end in ascension. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)

What BALROG's harness gives the model
- Primary. Observation: the NLE language wrapper's text description plus a 2-D ASCII map (text mode), or an RGB tile image (vision mode). History: 16 past observations; only the game message and language observation are kept in history, stats and inventory are not retained for past steps. — [BALROG paper](https://arxiv.org/html/2411.13543v1)
- Primary. Action space: named primitive commands, one per step (north/south/east/west, diagonals, "far" moves, up, down, wait, more, apply, cast, close, open, fight, force, search, throw, travel, wield, wear, zap, etc.). No skills, no auto-explore, no notes. — [BALROG paper](https://arxiv.org/html/2411.13543v1)
- Primary. Failure modes reported: a "knowing-doing gap" (models walk up the Dlvl 1 stairs and end the game, eat rotten food, overeat, despite knowing these are fatal when asked); getting cornered in corridors; image input performs worse than text for most models. — [BALROG paper](https://arxiv.org/html/2411.13543v1)
- Primary. NetHack+ names "the fixed history of 16 observations and the lack of agent skills for action chunking" as the largest limits of the BALROG harness. — [NetHack+ paper](https://arxiv.org/pdf/2612.06161)

### Inferences
- On this table, the project's best game maps to roughly 79–81% BALROG progression if scored by depth (bottom of Gehennom is in the Dlvl 45–50 band, values 0.786–0.807), versus 13.2% for the top leaderboard entry. This is not an apples-to-apples comparison: the leaderboard number is a mean over seeds under BALROG's thin harness, single life, while the project's figure is a best game under a rich custom harness. The fair statement is "best single game far beyond anything on the leaderboard; mean over seeds unknown".
- The table is very flat at the top: Dlvl 31 to Dlvl 50 moves only 0.71 to 0.81, and XL 20 to XL 30 only 0.72 to 0.78. Past the Castle, the metric barely distinguishes runs; only ascension (1.0) and possibly Astral Plane (0.875) add much.
- Round numbers elsewhere in these notes decode through this table: 12.56% = exactly Dlvl 10, 6.96% = exactly Dlvl 8, 2.91% = exactly XL 5, 9.77% = exactly Dlvl 9.
- If the project wants one comparable number, it should report mean and median BAL_max and BAL_min over a fixed set of seeds, single life.

### Gaps
- Step limit, number of episodes per model and the character role used in BALROG's NetHack evaluation were not stated in the part of the paper read.
- What agent scaffolding the "-Max" leaderboard entries (GPT-6-Astra-Max, Claude-Opus-5-Max) used is not described on the leaderboard page; whether they are the stock BALROG harness with maximum reasoning effort was not confirmed.
- Whether a newer leaderboard entry exists after 2026-09-20 could not be determined; none was shown.

## 2. Other LLM NetHack agents and their best results

### Takeaway
Published single-life LLM results cluster at Dlvl 3–10 and BALROG progression of 1–13%; only checkpointed search (Prime-Agent-Explore, Dlvl 23–26) and one supervised, spoiler-assisted GPT-6 Astra campaign (ascension) go far beyond that. No published agent other than Astra is reported anywhere near Gehennom.

### Cited Findings

NetPlay (Jeurissen et al., March 2024) — primary — [NetPlay paper](https://arxiv.org/html/2403.00690v1)
- Model: GPT-4-Turbo (gpt-4-1106-preview), temperature 0. Role: Valkyrie only.
- Harness: predefined parameterised skills (explore_level, set_avoid_monster_flag, press_key, position / inventory / direction skills, finish_task); observation is a text description of rooms and corridors with IDs, step distances and contents, not a raw map; short-term memory capped at 500 tokens; an event tracker (new message, monster, level change, low health) interrupts running skills.
- Results (mean ± SE): unguided, 20 runs, score 284.85 ± 222.10, depth 2.60 ± 1.39, XL 2.40 ± 1.23, 1,292 turns; guided, 10 runs, score 405.00 ± 216.38, depth 2.00, XL 3.30. AutoAscend in the same setup, 100 runs: score 11,341.94 ± 11,625.39, depth 4.01, 21,170 turns.

diff history / LangHack (Piterbarg, Pinto, Fergus, 2023–24) — primary — [diff History paper](https://arxiv.org/html/2312.07540v3)
- Not an LLM-prompting agent: GPT-2 (127M parameters) fine-tuned by imitation on LangHack, a text dataset generated by the AutoAscend symbolic bot over 10,000 seeds (500,000 chunks with a 64-step history, about 32M expert actions; LangHack-2x has 1M chunks, about 64M actions).
- Results (mean score ± SE, median): diff history, pretrained GPT-2, 1,885 ± 213 (median 1,081); with LangHack-2x, 2,766 ± 481 (median 1,802); full-text history without diffs 31 ± 5; trained from scratch 1,203 ± 214. Prior neural state of the art: Transformer-LSTM on 3.2B actions 1,318; XL-LSTM CDGPT5 on 115B actions 2,740.
- Ablations: removing the diff observation format cuts score by about 98%; removing language pretraining cuts it 36%. Best agent exceeds 15,000 points and passes Dlvl 6 in several test games.

BRAID (BALROG fork, Dec 2025) — second-hand only
- Described as a BALROG fork with a more modern agentic loop that reached 6.96% progression with Claude Opus 4.5, the previous high for an LLM as of January 2026. — [Kenny, "It's 2026. Can LLMs Play Nethack Yet?"](https://kenforthewin.github.io/blog/posts/nethack-agent)

glyphbox (Kenny, January 30, 2026) — primary — [blog post](https://kenforthewin.github.io/blog/posts/nethack-agent); repo github.com/kenforthewin/glyphbox
- Harness over NLE: a single `execute_code` tool that runs agent-written Python in a sandbox against a game API (code mode, so loops run without model calls). Each turn shows full ASCII map, status bar, messages, adjacent tiles, visible monsters, inventory. API includes NetHack's travel command, an auto-explore ported from NetHack4, `move_to`, and a list of map features with coordinates. Context management: old maps dropped, tool arguments compacted after 10 turns, sliding window of 100 turns. Persistent notes and timed reminders were available but "saw little use".
- Results:

| Model | Runs | Avg depth | Max depth | Avg XL | Max XL | Avg BALROG | Max BALROG |
|---|---|---|---|---|---|---|---|
| GPT-5.2 | 37 | 3.5 | 10 | 2.8 | 6 | 2.56% | 12.56% |
| Gemini 3 Flash preview | 140 | 2.1 | 9 | 1.8 | 6 | 1.15% | 9.77% |
| Gemini 3 Pro preview | 11 | 1.6 | 5 | 1.6 | 5 | 0.51% | 2.91% |
| Claude Opus 4.5 | 48 | 1.3 | 5 | 1.2 | 5 | 0.34% | 2.91% |

- The author notes early runs were made during development (averages understated) and that Opus 4.5's poor showing may be an OpenRouter or agent-loop quirk.

CodeHack — "Up and Down the Abstraction Ladder: Code-Based Skills for Language Agents" (Cupiał, Tuyls, Wołczyk, Paglieri, Klissarov, Eysenbach, Miłoś, Narasimhan; arXiv 2609.31076) — primary — [paper](https://arxiv.org/html/2609.31076v1)
- Harness: a hand-written, fixed library of 78 code-based skills over NLE/MiniHack (explore, hidden-door search, descend_stairs, fight_melee, fight_ranged, open_doors, pickup_weapon, …). The model does not write skills; LLM-written skills are listed as future work. Three interfaces compared: primitives only, skills only, mixed. A persistent Level object stores seen tiles, objects, visited positions, traps, doors; an InventoryManager tracks items; panic handlers `lost_hp` and `enemy_appeared` interrupt skills. Observation is the NLE language wrapper text plus ASCII map; history is five turns with the two most recent observations.
- Setting: NetHackScore-v0, human lawful female Valkyrie, 5,000-step episode limit, 150-step no-progress timeout; 64 episodes per interface per model (32 for GPT-5).
- Average over 14 models: primitives 0.69 ± 0.16% progression, score 83.9, Dlvl 1.19, $4.35/episode, 6.72M tokens; mixed 1.88 ± 0.33%, score 291.0, Dlvl 2.79, $1.36; skills 1.98 ± 0.33%, score 318.3, Dlvl 2.88, $0.59, 1.74M tokens. Skills vs primitives: 2.9x progression, 3.8x score, 2.4x depth, 86% lower cost, 5.1x fewer model calls.
- Best model, GPT-5: skills 4.64% progression, score 1,279, mean Dlvl 5.73, $6.44/episode; mixed 3.99%, score 923, Dlvl 5.25, $14.88; primitives 1.78%, score 233, Dlvl 1.50, $50.41. GPT-5 reached Dlvl 4 in 84% of skill episodes vs 3% of primitive episodes, and the Gnomish Mines in 47% vs 3%.
- Other models (skills / mixed / primitives progression %): Qwen-3.5-27B 3.41 / 3.65 / 1.31; Gemma-4-31B 3.21 / 3.16 / 1.45; GPT-OSS-120B 2.88 / 3.17 / 1.39; Qwen-3.5-9B 2.37 / 2.25 / 1.12; Llama-3.3-70B 2.24 / 1.79 / 0.76; Qwen-3.5-4B 1.80 / 1.77 / 0.51; Llama-3.1-8B 1.59 / 0.90 / 0.12.
- The authors' own conclusion: the skill library is incomplete and the agent "does not get close to solving NetHack".

NetHack+ / NetCore / Prime-Agent-Explore (Liu, Zhang, Karten; arXiv 2612.06161, Dec 2026; NeurIPS 2026 as "Benchmarking Long-Horizon Agents with Checkpointed Exploration in NetHack") — primary — [paper](https://arxiv.org/html/2612.06161v1), [NeurIPS page](https://neurips.cc/virtual/2026/161943)
- Engine: refactor of NLE with O(1) save/restore (more than 20x faster than NLE), 2.1x NLE throughput at 64 games per thread, 17 difficulty knobs (6 at generation: room_density, room_size, corridor_connectivity, trap_density, locked_door, mob_spawn; 11 live: vision_radius, reveal_map, damage to/by player, player HP, HP regen, hunger rate, XP gain, ongoing spawn, monster speed, monster difficulty), 12 observation formats, 3 action surfaces (keys, NetPlay, NetCore) plus sandboxed Python code mode.
- NetCore harness: 8 skills — np_explore_level(), np_move_to(x, y) with A* pathing, np_melee_attack(x, y), np_kick(x, y), np_press_key(key), np_apply(item), np_rest(count), np_pray(). One skill call compresses up to 50 key presses; unlike NetPlay, a skill aborts at the first game message so the model keeps control. Full observation history is kept (not 16). The ASCII map is sent only on request, because about 5 glyphs change per turn.
- Single-life results with Prime Agent + NetCore, n=15 each (BAL_min mean / BAL_max mean / mean Dlvl / mean XL): GLM-5.2 1.32 / 9.96 / 8.00 / 2.33; GPT-5.6 Sol 1.65 / 5.28 / 6.47 / 2.67; GPT-5.6 Luna 1.50 / 3.79 / 5.53 / 2.27; Gemini-3.7 Flash 1.47 / 9.80 / 8.33 / 2.20; Qwen-3.8 Max 1.74 / 4.56 / 4.73 / 3.40.
- BALROG harness vs NetHack+ harness, same model, median: DeepSeek V4.1 Flash BAL_max 2.27 → 6.66, cost $0.99 → $0.03 per game; GLM-5.2 BAL_max 2.42 → 5.90, cost $82.61 → $0.90; Gemini-3.1 Pro BAL_max 2.42 → 12.56, cost $75.49 → $10.87. BAL_min moves only 1.75–1.81 → 1.97–2.42. The abstract summarises interface and harness tuning as "approximately 1.5x baseline".
- Claude Code as the agent loop instead of Prime Agent (same model GLM-5.2, n=15): BAL_min 1.57 ± 0.31 vs 1.32 ± 0.30; BAL_max 11.05 ± 2.50 vs 9.96 ± 2.19; max Dlvl 8.40 vs 8.0; at 3.40M vs 1.28M uncached input tokens and 96.0M vs 57.3M cached input tokens per game.
- Prime-Agent-Explore (PAE): Go-Explore-style search in which an orchestrator selects saved checkpoints to resume from and writes guidance for the next attempt. Model GLM-5.2, full vision unless stated.

| Condition | n | BAL_min | BAL_max | Dlvl | XL |
|---|---|---|---|---|---|
| Single life (same seed) | 3 | 1.50 ± 0.76 | 16.31 ± 6.98 | 10.0 ± 2.5 | 2.7 ± 0.9 |
| Best of 30 independent lives | 3 | 4.15 ± 0.46 | 25.86 ± 7.60 | 15.0 ± 3.5 | 6.3 ± 0.3 |
| PAE, 30 attempts, 5 seeds | 7 | 11.38 ± 1.33 | 34.66 ± 3.19 | 18.4 ± 1.5 | 8.6 ± 0.3 |
| PAE, 100 attempts, 1 seed | 3 | 20.43 ± 2.52 | 44.18 ± 3.38 | 23.3 ± 1.5 | 10.3 ± 0.3 |
| PAE, fog-of-war, 30 attempts | 5 | 6.03 ± 0.58 | 30.93 ± 4.93 | not extracted | not extracted |

- Deepest PAE run: Dlvl 26 at XL 10 (BAL_max 50.68); best by BAL_min: 25.48 (Dlvl 23, XL 11). No ascension by the paper's agents.
- PAE also improves Crafter 0.545 → 0.659, TextWorld 0.420 → 0.933, MiniHack 0.150 → 0.325.

GPT-6 Astra on Hardfought (Kenny, September 2026) — primary, single author — [blog post](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/), [repo](https://github.com/kenforthewin/nethack_astra)
- A Codex-style coding-agent session (the author pays for the $200/month Codex plan plus about $300 of extra credits) played vanilla NetHack 3.6.7 on the public Hardfought server through a tmux/SSH terminal (144×36 text pane), not through NLE. The agent wrote its own harness; the author "wrote no code".
- Agent-built tools: `session.py` (persistent terminal session, text observations, compact mode with row numbers and coordinates), `guard.py` ("checked batching": movement batches with pre- and post-step checks on health, nearby monsters, unexpected displacement; combat stays one action at a time), `route.py` (graph search over remembered terrain), `sokoban.py` (puzzle helper), an inventory helper, Markdown and JSON run journals plus a compact emergency reference on disk, and a hash-linked audit recorder.
- Three runs, all dwarven Valkyrie: run 1 died of sliming at turn 33,302 (the post gives the level as "51"); run 2 killed by a death ray at the Castle at turn 12,271; run 3 ascended on 21 September 2026 at turn 37,140 with 1,766,446 points (lawful dwarven Valkyrie "CodexDelver"). The winning game ran 9–21 September in calendar time with pauses and saved-game resumes.

Other leads (not verified, listed so the report writer does not assume they are absent)
- A PyPI project "nethackers" invites users to leave Codex or Claude Code running to help solve NetHack; an openSUSE Hack Week "nethack-agent" project and an EnvCommons/nethack repo also exist. No results were read for any of them. — [search result: pypi.org/project/nethackers](https://pypi.org/project/nethackers/), [hackweek.opensuse.org/projects/nethack-agent](https://hackweek.opensuse.org/projects/nethack-agent)

### Inferences
- Ranking of published results by how far a game got: (1) Astra's supervised, spoiler-assisted ascension and its run 1 deep in Gehennom; (2) PAE's checkpointed search, Dlvl 23–26; (3) single-life agents, all at Dlvl 10 or shallower at best (glyphbox GPT-5.2 max Dlvl 10; NetCore mean Dlvl about 8; CodeHack GPT-5 mean Dlvl 5.7).
- A Claude Opus run with score about 339,000 that reached the bottom of Gehennom and the Quest nemesis is therefore deeper than every published academic result, including search with 100 restores, and second only to the Astra campaign. Astra's failed run 1 (death around turn 33,000 deep in Gehennom) is the closest published analogue to the project's best game.
- No published work reports a Claude model getting far in NetHack: Opus 4.5 was the weakest of four models in glyphbox (max Dlvl 5), 6.96% in BRAID (second-hand), and Claude-Opus-5-Max is 7.3% on BALROG. The project's result appears to be the strongest Claude NetHack result on record, if written up.

### Gaps
- BRAID has no primary source found (no paper or repo located); the 6.96% figure is second-hand.
- No "Claude plays NetHack" stream or write-up with results was found. Absence in two searches is weak evidence; Twitch/YouTube were not searched directly.
- Astra's Hardfought dumplogs were not opened, so score, turn count and death causes rest on the author's blog and README. The "dungeon level 51" for run 1 is as reported by the summary of the post and may be a display quirk; not checked.
- The PAE dollar cost per seed is plotted in the paper but not given as a number in the text that was read.
- NetHack+ code availability: a third-party page says no maintained code is available yet; not checked against the paper's own links.

## 3. Has any LLM agent ascended? Conditions, and deepest unassisted single-life run

### Takeaway
One ascension is claimed: GPT-6 Astra, 21 September 2026, on its third attempt, on a public server with full spoiler and web access, an agent-built harness, and a human starting, stopping and resuming sessions. No ascension has been reported under benchmark conditions (single life, no spoilers, fixed harness), where the deepest published runs are about Dlvl 10.

### Cited Findings
- Primary. The author states this is, to his knowledge, the first recorded LLM-agent ascension, and that "historical priority is open to correction". — [Kenny, "An LLM Beat NetHack"](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)
- Primary. Conditions: vanilla NetHack 3.6.7 on Hardfought (server-side ttyrecs and dumplogs exist independently of the author); spoilers, wiki, web and public NetHack source all allowed, including in the endgame; no access to hidden game state; the human set up the environment, suggested Hardfought, endorsed spoilers and batching, configured the stream, and started, stopped and resumed sessions. Wizard mode is not mentioned. No save-scumming is described; saves were ordinary save-and-resume across pauses. — [Kenny, "An LLM Beat NetHack"](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)
- Primary. The winning game used wishes, genocide and bones. — [nethack_astra README](https://github.com/kenforthewin/nethack_astra)
- Primary. Caveats the author states: one win does not show reliability; it is not a benchmark submission; the contributions of model, compute, memory, reference access and harness evolution cannot be separated; local hash chains do not prove no human intervened. — [Kenny, "An LLM Beat NetHack"](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)
- Primary (independent acknowledgement). NetHack+ footnotes that "GPT-6 Astra ascended one supervised game in September 2026 with an agent-built harness (Kenny, 2026)", and its NeurIPS abstract still calls NetHack unsolved for LLM agents. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1), [NeurIPS page](https://neurips.cc/virtual/2026/161943)
- Second-hand. Korben.info coverage notes the "first LLM victory" claim comes from the experiment's organiser and is not independently verifiable. — [korben.info](https://korben.info/en/ai-finished-nethack-barely.html) (page returned 403; characterisation taken from search snippet)
- Primary. Deepest single-life, no-restore runs in the benchmark-style literature: glyphbox GPT-5.2 Dlvl 10 (12.56%) — [glyphbox post](https://kenforthewin.github.io/blog/posts/nethack-agent); NetCore single-life mean Dlvl 8.0–8.3, one same-seed set averaging 10.0 ± 2.5 — [NetHack+ paper](https://arxiv.org/html/2612.06161v1); best of 30 independent lives, mean Dlvl 15.0 ± 3.5 — [NetHack+ paper](https://arxiv.org/html/2612.06161v1).
- Primary. With snapshots (checkpoint restore, which is save-scumming by NetHack convention): PAE reaches Dlvl 26 at most. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Primary. For reference, the only earlier bot ascension is BotHack (2015, NetHack 3.4.3, hand-coded, pudding farming). — [Kenny, "It's 2026. Can LLMs Play Nethack Yet?"](https://kenforthewin.github.io/blog/posts/nethack-agent)

### Inferences
- "Has an LLM ascended?" has two honest answers: yes once, under permissive conditions (spoilers, multi-day supervised campaign, self-built tools, third try); no under controlled single-life benchmark conditions.
- The ascension did not come from a better fixed harness. It came from a coding agent with a terminal that wrote and repaired its own helpers, kept journals on disk, and looked things up. That is close to the project's "Opus plus custom skills harness" approach, with the difference that Astra owned and edited its harness mid-game.
- Astra's three runs (two deaths at about turns 33k and 12k, then a win at 37k) suggest that at this capability level the remaining gap is survival reliability in the late game, not reaching it.

### Gaps
- No independent third-party audit of the Astra ttyrecs was found.
- Whether any Claude-based agent has ascended: no report found.
- The Astra campaign's total token use and wall-clock inference time are not published.

## 4. Harness design lessons and measured ablations

### Takeaway
The best-measured lever is action abstraction: named skills give roughly 3x progression at one-seventh the cost of raw keys, and keeping a primitive fallback costs little. Map-format changes, wikis and learned memory move single-life scores only slightly; what moves them a lot is search over checkpoints, and (in the one ascension) letting the agent write and maintain its own tools and notes.

### Cited Findings

Skills vs raw keys
- Primary. Across 14 models, skills vs primitives: progression 1.98% vs 0.69%, score 318 vs 84, depth 2.88 vs 1.19, cost $0.59 vs $4.35 per episode. Mixed (skills plus primitive fallback) keeps 95% of the progression at 2.3x the cost of skills-only. — [CodeHack paper](https://arxiv.org/html/2609.31076v1)
- Primary. Skill-family ablation (Gemma-4-31B, 64 episodes per condition): removing exploration/navigation/search skills causes the largest drop; then doors/terrain; then combat. With primitives available as fallback, each removal hurts less. Numbers are only in a figure. Two GPT-5 traces show primitives rescuing cases skills could not handle (dropping gold in a vault; throwing a javelin after `fight_ranged` returned without acting). — [CodeHack paper](https://arxiv.org/html/2609.31076v1)
- Primary. Swapping the BALROG harness for the NetHack+ harness (skills plus full history) raised median BAL_max 2.3–5.2x and cut cost 7–92x depending on model, but raised BAL_min only about 1.1–1.4x. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Primary. NetCore skills abort on the first game message so the model can react; CodeHack uses `lost_hp` and `enemy_appeared` panic handlers; NetPlay interrupts on tracked events; Astra's guard stops a batch on health, monster or displacement checks and never batches combat. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1), [CodeHack paper](https://arxiv.org/html/2609.31076v1), [NetPlay paper](https://arxiv.org/html/2403.00690v1), [Astra post](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)

Map representation
- Primary. NetHack+ interface ablation, GLM-5.2, n=15 (baseline sends the map only on request): baseline BAL_min 1.32 / BAL_max 9.96; ASCII map every turn 1.88 / 8.50; JSON map every turn 1.43 / 5.70. Melee attacks on empty tiles: 9.7% at baseline, 2.4% with the ASCII map every turn, 0% with JSON. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Primary. Image input is worse than text for most models in BALROG. — [BALROG paper](https://arxiv.org/html/2411.13543v1)
- Primary. glyphbox: spatial awareness on ASCII maps was "the biggest obstacle"; a local 7x7 view, a list of map features and map-as-a-tool each gave little help. — [glyphbox post](https://kenforthewin.github.io/blog/posts/nethack-agent)
- Primary. NetPlay replaced the map with a text description of rooms and corridors and automated most navigation because the LLM could not navigate reliably. — [NetPlay paper](https://arxiv.org/html/2403.00690v1)
- Primary. Astra read the raw terminal as text with added row numbers and coordinates, and relied on a route planner over remembered terrain. — [Astra post](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)

Guard rails and game-rule interventions (NetHack+, GLM-5.2, n=15) — primary — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Advisory descent gate (warn before descending under-levelled): BAL_min 1.32 → 1.79 (+36%), BAL_max 9.96 → 5.73, Dlvl 8.0 → 6.5. 44% of warned descents were declined; only 22% of agents gained a level before retrying.
- Locked doors removed: BAL_min 1.76, BAL_max 7.49; kick calls fell from 4.9% to 3.9% of tool calls.
- Forced revive on death: BAL_min 2.64 ± 0.20, BAL_max 15.48, Dlvl 10.3; the paper notes this changes the game, not the harness.

Memory, notes, reflection, wiki
- Primary. NetHack+ "continual harness" (10 learning iterations, held-out evaluation, GLM-5.2): baseline BAL_min 1.32 / BAL_max 9.96; memory-only 1.55 / 8.01; memory + wiki 1.96 / 3.73; skills + wiki (n=5) 1.26 / 2.00. Learned memory and wiki make the agent more cautious (higher XL, shallower) and do not produce a large gain. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Primary. glyphbox: persistent notes and reminders were offered but rarely used by the models. — [glyphbox post](https://kenforthewin.github.io/blog/posts/nethack-agent)
- Primary. Astra: run journals and an emergency reference on disk were used throughout a multi-day campaign; the author's lesson is that external memory helps across pauses and context limits "but state must be kept accurate". — [Astra post](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)

Agent loop and self-written code
- Primary. Claude Code vs Prime Agent as the loop around the same model and skills: within noise (BAL_min 1.57 ± 0.31 vs 1.32 ± 0.30) at about 2.7x the uncached input tokens. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Primary. glyphbox's code-mode (agent writes Python against a game API each turn) reached at most Dlvl 10. — [glyphbox post](https://kenforthewin.github.io/blog/posts/nethack-agent)
- Primary. The Astra author credits the agent's ability to write and maintain its own tools (it extended its status parser mid-game) as part of the win, while stating the factors cannot be separated. — [Astra post](https://kenforthewin.github.io/blog/posts/llm-nethack-ascension/)

Search and planning
- Primary. PAE ablation at 15 attempts: no checkpoint selection and no guidance BAL_min 2.45 / BAL_max 5.28; guidance only 2.81 / 5.50; selection only 4.21 / 15.88; full PAE 9.53 / 21.56; best of 15 independent lives 4.15 / 25.86. PAE vs best-of-k BAL_min: k=5 4.61 vs 2.84; k=10 7.45 vs 3.26; k=15 11.70 vs 4.15. — [NetHack+ paper](https://arxiv.org/html/2612.06161v1)
- Primary. Behavioural failures reported across harnesses: diving too early, not stockpiling food, entering the Mines unprepared, searching for hidden doors in implausible places, looping (one agent waited hundreds of turns while blind), taking losing fights, descending at low health. Proposed fixes: explicit goal management, deterministic goal hooks, sub-agents. — [glyphbox post](https://kenforthewin.github.io/blog/posts/nethack-agent), [NetHack+ paper](https://arxiv.org/html/2612.06161v1)

### Inferences
- The published ablations support the project's design choices in direction: named skills with interrupts, auto-explore and pathing, a primitive fallback, persistent notes. None of the published harnesses has all of these plus a strong frontier model on long games, which is consistent with the project out-running them.
- The measured ablations all sit at Dlvl 3–10, where early-game death dominates. They say little about what matters in Gehennom or the endgame; the only evidence there is the Astra campaign (spoiler access, checked batching, journals, self-repairing tools).
- BAL_max rewards diving; BAL_min rewards balanced growth. Interventions that add caution (descent gate, wiki, memory) raise BAL_min and lower BAL_max. Any comparison should state which one is used.
- Sending the map every turn helped accuracy of targeted actions but not progression much; structured (JSON) maps removed mis-targeted attacks entirely yet scored worse than ASCII. Map format is not the bottleneck at this level.

### Gaps
- No published ablation isolates reflection or explicit planning steps on full NetHack.
- No ablation of spoiler/wiki access with a frontier model on long games; the only wiki ablation uses GLM-5.2 and is short-horizon.
- CodeHack's skill-family ablation numbers are only in a figure and were not extracted.

## 5. Fine-tuning a small open model on a larger LLM teacher's games

### Takeaway
One direct precedent exists: CodeHack fine-tunes Llama-3.1-8B and Qwen-3.5-4B on 1,024 episodes from a Gemma-4-31B teacher, which lifts the students to about the teacher's level (3.4–3.5% progression, Dlvl about 4.6–4.7), and RL on top reaches 4.5–5.25%. No work was found that distils a frontier-model teacher playing deep NetHack into a small model.

### Cited Findings
- Primary. SFT setup: teacher Gemma-4-31B, zero-shot, skills interface; 1,024 teacher trajectories; one epoch; LoRA rank 128, alpha 64 (rank-stabilised), learning rate 5e-5; non-thinking student with at most 32 generated action tokens; 5,000-step episodes; 8×H100 per run. — [CodeHack paper](https://arxiv.org/html/2609.31076v1)
- Primary. Results, skills interface (score / progression % / Dlvl):

| Regime | Llama-3.1-8B | Qwen-3.5-4B |
|---|---|---|
| Zero-shot | 178.4 / 1.59 / 2.48 | 215.9 / 1.49 / 2.45 |
| SFT on teacher | 542.4 / 3.49 / 4.58 | 625.8 / 3.41 / 4.70 |
| RL (PPO) from base | 549.5 / 3.45 / 4.85 | 674.5 / 4.36 / 5.51 |
| RL from SFT | 831.0 / 4.46 / 5.52 | 1015.7 / 5.25 / 5.86 |

  Teacher Gemma-4-31B zero-shot with skills: 568.67 / 3.21 / 4.06. — [CodeHack paper](https://arxiv.org/html/2609.31076v1)
- Primary. With primitives only, RL reaches just 1.54% (Llama) and 1.94% (Qwen) progression at Dlvl about 1.5; skills give about 7.2x the dungeon-level gain of primitives under RL. PPO: learning rate 2e-6, 32 rollouts per GPU, 16 decisions per rollout, 350 gradient steps, 3 seeds. — [CodeHack paper](https://arxiv.org/html/2609.31076v1)
- Primary. Symbolic-teacher precedent: GPT-2 (127M) fine-tuned on AutoAscend games (LangHack) reaches mean score 1,885 (2,766 with double data), against AutoAscend's own 11,342 mean reported in NetPlay's setup. — [diff History paper](https://arxiv.org/html/2312.07540v3), [NetPlay paper](https://arxiv.org/html/2403.00690v1)
- Primary. The observation format matters for small fine-tuned models: without diff-style observations the same GPT-2 scores 31 instead of 1,885. — [diff History paper](https://arxiv.org/html/2312.07540v3)
- Primary. General agent-distillation work (not games): SCoRe has the student act and the teacher correct only the earliest error, and reports a 7B student matching a 72B teacher on 12 benchmarks; "Distilling LLM Agent into Small Models" distils ReAct trajectories into 0.5B–3B students on reasoning tasks. — [SCoRe](https://arxiv.org/html/2509.14257v2), [Distilling LLM Agent into Small Models](https://arxiv.org/html/2505.17612v2)

### Inferences
- In CodeHack, a 4B–8B student trained on about 1,000 teacher games matched or slightly exceeded its 31B teacher's mean under the same skills interface, and SFT then RL beat RL alone by 20–29% progression. That is evidence the "teacher games → small Qwen" route works at shallow depth, and that the skills interface is what makes it tractable (short action outputs, 32 tokens).
- The teacher in that study only reaches Dlvl about 4. A project distilling an Opus teacher that reaches Gehennom would be working far outside the published range: no data on whether a small student can absorb late-game play, and the student would see late-game states rarely in its own rollouts.
- SCoRe's "teacher corrects the student's first error on student-visited states" is the published form of the project's pending idea of having Opus label states that Qwen itself reaches.
- AutoAscend-generated data (LangHack) is a cheap supplementary teacher for early and mid game, with a known ceiling well below the teacher.

### Gaps
- No NetHack, MiniHack, Crafter or TextWorld paper was found that distils a frontier API model's play into a small open model; the search was a single query and is not exhaustive.
- CodeHack's SFT numbers come from its results table; the appendix text read did not restate them, and the per-seed variance of the SFT step alone was not extracted.
- No published result on fine-tuned small models beyond about Dlvl 6 mean on full NetHack.
