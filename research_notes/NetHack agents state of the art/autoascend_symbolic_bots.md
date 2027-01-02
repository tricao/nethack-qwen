# AutoAscend and other symbolic (hand-coded) NetHack bots (state as of December 2026)

Provenance key used below:
- **[P]** primary source (the paper, repo or page itself, fetched during this research)
- **[P-code]** read directly from a clone of the AutoAscend repo (commit `8527910`, dated 2022-03-09) during this research
- **[S]** second-hand (a paper or page reporting on someone else's system, or a search-result snippet not opened)

## 1. What AutoAscend is: authors, architecture, NLE version, code, licence

### Takeaway
AutoAscend is a ~12,000-line pure-Python, fully hand-coded NetHack bot by Maciej and Michał Sypetkowski that won the NeurIPS 2021 NetHack Challenge (overall, symbolic and independent/academic tracks). It is MIT-licensed, pinned to NLE v0.7.3 / NetHack 3.6.6, and built as a priority-ordered tree of interruptible "strategies" on top of a rich parsed game state; its global plan only covers the early game (Dlvl 1 until XL 8, Gnomish Mines, Minetown, Sokoban, Mines' End, then "go down").

### Cited Findings
Identity, code, licence
- Canonical repo is `maciej-sypetkowski/autoascend`, described as "The first place solution for the NeurIPS 2021 Nethack Challenge"; MIT licence; 65 stars, 15 forks, 254 commits at time of fetch. [P] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- LICENSE reads "Copyright © 2022 Maciej Sypetkowski, Michał Sypetkowski" (MIT). Last commit on master is dated 2022-03-09, i.e. the code has not been updated since release. [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- Source release was announced by michal_sypetkowski on the AIcrowd forum on 2022-04-08 under the title "The 1st place (3/4 tracks) solution source code". [P] — [AIcrowd forum post](https://discourse.aicrowd.com/t/the-1st-place-3-4-tracks-solution-source-code/7580)
- Both Maciej Sypetkowski and Michał Sypetkowski are co-authors of the official challenge report. [P] — [Hambro et al. 2022, arXiv 2203.11889](https://arxiv.org/abs/2203.11889)
- Forks/mirrors exist (`cdmatters/autoascend`, `skbly7/autoascend`); `cdmatters` is the handle of an NLE/NLD author, and that fork is the likely base for the NLD-AA / HiHack work (inference, not stated on the page). [P] — [cdmatters fork](https://github.com/cdmatters/autoascend)

NLE version and dependencies
- The Dockerfile clones `facebookresearch/nle` at tag `v0.7.3`, patches `include/nleobs.h` to define `NLE_ALLOW_SEEDING 1`, and deletes the seeding restrictions for `NetHackChallenge` in `nle/env/tasks.py`. Base image `nvcr.io/nvidia/pytorch:21.08-py3`. [P] — [Dockerfile](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/Dockerfile)
- `requirements.txt` pins 2021-era versions: gym 0.19.0, numba 0.52.0, numpy 1.21.2, ray 1.8.0, opencv-python 4.5.4.58, nevergrad, scikit-learn, torch 1.10 (torch/muzero only for an experimental RL side-branch). [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- The challenge itself ran NLE v0.7.0, frozen at v0.7.3 for evaluation, on NetHack 3.6.6, `NetHackChallenge` task with a 113-action space and randomly rotating role/race/alignment/gender. So AutoAscend does not choose its role: it must play whatever it is dealt. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Later papers ran AutoAscend unmodified in behaviour on NLE v0.9.0 (NLD-AA and HiHack generation). [P] — [Dungeons and Data](https://arxiv.org/html/2211.00539v3); [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240)

Code layout (line counts from the clone, excluding `muzero/`; ~12,400 lines of Python in total) [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- `autoascend/agent.py` (1,567 lines): the agent, state update from observations, atomic actions (pray, engrave, fire, open door, etc.), emergency strategy, eating, the fight loop.
- `autoascend/global_logic.py` (644): milestones, Sokoban driver, altar identify, Excalibur dip, sacrifice, vault-guard following, composition of the global strategy.
- `autoascend/exploration_logic.py` (517): level graph DFS, path to a target (dungeon, level), stairs exploration, `explore1` (visit / open doors / search for hidden passages by priority), trap search and untrapping, altar check, patrol.
- `autoascend/item/inventory.py` (1,334), `item_manager.py` (640), `item.py` (277): inventory parsing, item-identity possibility tracking, pick-up/drop/wear/wield logic, bag contents.
- `autoascend/objects/data.py` (1,514): object data tables; `autoascend/glyph/` glyph constants and monster flags.
- `autoascend/character.py` (631): role/race/alignment, skills, intrinsics ("Property").
- `autoascend/combat/fight_heur.py` (356), `movement_priority.py`, `rl_scoring.py`, `monster_utils.py`: heuristic combat scoring.
- `autoascend/soko_solver/` (`maps.py` 953 lines of hard-coded maps/solutions, `__init__.py` 62).
- `autoascend/strategy.py` (198): the `Strategy` combinator class; `autoascend/utils.py` (237): numba BFS, `isin`, `dilate`, DPS calc.
- `autoascend/env_wrapper.py` (388), `autoascend/visualization/` (tile-based visualiser), `bin/main.py` with modes `simulate` (Ray-parallel, JSON output), `run` (single visualised episode), `profile`.

Architecture
- The agent parses ASCII pop-ups/menus and maintains knowledge of game state including non-current levels, monsters, inventory and bag contents; behaviour is a custom behaviour tree with dynamic expansion (including recursion), organised as interruptible "strategies" (level exploration, combat, emergency healing, ...). [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- HiHack's authors describe it as a directed acyclic graph of hand-coded strategies with shared sub-strategies, maximum depth 5 from the root, with a global controller switching between strategies via strategy-specific predicates; 11 explicit strategies (plus an init routine) were logged, "solve sokoban" being the least frequent. [S about AutoAscend, P for HiHack] — [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240)
- A `Strategy` is a generator-based object with an entering condition (`yield True/False`) and combinators `.preempt(...)`, `.before(...)`, `.until(...)`, `.every(n)`, `.condition(...)`, `.repeat()`. [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- Global priority order in `global_strategy()` (highest first, as read from the code via a fetch-model summary; verify before relying on exact order): emergency strategy; engulfed fight; `fight2`; follow vault guard; eat corpses from the ground / eat from inventory; cure disease (lycanthropy: wolfsbane, holy water, prayer); wait out blind/confused/stunned/hallucinating/polymorphed states; offer corpses at an altar; Sokoban solving; base "current milestone" strategy. [P-code, summarised] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)

Milestones (the whole long-term plan) [P-code] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)
- `Milestone` enum in order: `BE_ON_FIRST_LEVEL`, `FIND_GNOMISH_MINES`, `FIND_MINETOWN`, `FIND_SOKOBAN`, `SOLVE_SOKOBAN`, `FIND_MINES_END`, `GO_DOWN`.
- `BE_ON_FIRST_LEVEL` targets (Dungeons of Doom, 1) and only completes when `experience_level >= 8`; i.e. the bot deliberately farms experience near the top before moving on.
- `FIND_MINETOWN` targets Mines level 4 and `FIND_MINES_END` targets Mines level 9, both marked `# TODO` (hard-coded guesses rather than detected levels). Minetown is detected by seeing a shopkeeper glyph in the Mines.
- `GO_DOWN` is marked `# TODO`: condition `lambda: False`, target (Dungeons of Doom, 100). There is no Quest, Medusa, Castle, Gehennom or Amulet logic anywhere in the file. Two "farm light Gnomish Mines level until XL 11" milestones are commented out.

Specific behaviours
- Combat: simplified action space of 4x8+2 = 34 actions (per-direction melee/move/ranged variants plus two non-directional ones), scored by a hand-written heuristic; highest-scoring action is taken. The authors suggested training an RL model on this reduced action space as future work. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Elbereth: `'elbereth'` and `'wait'` (stand on an existing Elbereth square) are actions inside the fight heuristic; a separate low-HP "engrave Elbereth and wait" emergency block exists but is commented out. [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- Emergency strategy, exact thresholds: quaff an identified healing potion if HP < 1/3 max or HP < 8; quaff fruit juice if Fainting; pray if `is_safe_to_pray(500)` and (HP < 1/5 max when XL < 6, else < 1/6 max, or HP < 6), or if `is_safe_to_pray(400)` and hunger is Fainting. `is_safe_to_pray(limit)` is true if never prayed and turn > 300, or last prayer more than `limit` turns ago. Prayer timeout is tracked only by this turn counter (no Luck/alignment modelling). [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- Nutrition, as summarised in the report: eat fresh corpses until satiated; eat food rations when hungry; pray when fainting, at most about every 500 turns. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Other behaviours listed in the report: trap and chest handling, vault avoidance, map-specific logic such as not kicking doors in Minetown, item identification, Excalibur via fountain dipping, corpse sacrifice on altars, Elbereth, Sokoban solving with safety checks. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Excalibur: only for lawful characters with a long sword; `dip_for_excalibur` is gated at XL >= 7 in the strategy tree (function itself returns early below XL 5). [P-code, summarised] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)
- Altars: drops unidentified items on a reachable altar to learn BUC (every 100 steps or when standing on one); sacrifices corpses on a co-aligned altar until it gets an artifact gift (`_got_artifact`), excluding pets and same-race corpses. [P-code, summarised] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)
- Sokoban: not a search-based solver at run time; it matches the current map against precomputed maps/solutions in `soko_solver/maps.py`, pushes boulders, searches for mimics, can break a stuck boulder with a pick-axe, and raises `AgentPanic('sokomap unsolvable')` and skips the milestone if the state diverges. (`bin/solve_sokoban.py` exists as an offline tool.) [P-code, summarised] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)
- Vault guards: drops gold and suppresses gold pick-up for 100 turns, then follows the guard. Door kicking is disabled in the Gnomish Mines branch (`kick_doors = dungeon_number != GNOMISH_MINES`), which is how Minetown's watch is kept peaceful. [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- Role-specific logic is thin: Rangers, Rogues, Samurai and Tourists keep launchers/projectiles; lawfuls prefer a long sword; starting pets are recognised so they are not attacked/sacrificed. [P-code, summarised] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)
- The authors' own explanation of the approach is in the challenge overview video (youtu.be/fVkXE330Bh0, roughly 1:14:00 to 1:21:21), linked from the README. [P] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)

### Inferences
- AutoAscend is an early-game specialist tuned to the challenge's metric (median in-game score over random roles), not an ascension attempt: the hard-coded plan ends at Mines' End and a TODO "go down".
- "Stay on Dlvl 1 until XL 8" is a score-maximising/safety choice; it explains the low mean depth figures reported later (section 2) and is probably the wrong policy for an agent scored on BALROG-style progression (max of depth- and XL-based progress).
- Role choice is not something AutoAscend handles; it was forced to be role-agnostic by the challenge.

### Gaps
- No written design document from the authors beyond the README, the video segment and the paragraph in the challenge report; I did not watch/transcribe the video.
- The exact names of the 11 strategies logged by HiHack were not extracted (they are in the HiHack paper appendix / repo).
- The priority ordering and a few role-specific details above come from a model summary of `global_logic.py`; thresholds quoted for milestones, prayer and potions were verified directly against the cloned source, the rest should be re-read before being relied on.

## 2. How well AutoAscend did

### Takeaway
AutoAscend's median score is about 5,000 (challenge: ~5,300; later reruns 4,900 to 5,400) with a mean of 8,000 to 10,000, mean maximum depth of about 3 to 4, and it has never ascended or come close; it essentially never reaches Medusa, the Castle or Gehennom and completes Sokoban in a fraction of a percent of games. No source reports its BALROG progression number.

### Cited Findings
Challenge result
- Winner's median score was about 5,300 over the 4,096-episode test evaluation (the challenge web report says "~5,000"); the report calls this only just above a "Beginner" score (<2,000). [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889); [nethackchallenge.com report](https://nethackchallenge.com/report.html)
- No agent ascended: "In over half a million evaluation games, no agent managed to ascend." Minimum possible ascension score is noted as 12,200; average ascending human run about 6.98 million points. [P] — [nethackchallenge.com report](https://nethackchallenge.com/report.html); [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- About 1 in 20 of the winner's Valkyrie games scored above 30,000, or reached dungeon level 10, or experience level 10 (usually not all in one run). [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Easy roles (Barbarian, Monk, Samurai, Valkyrie) had clearly higher median and top scores than hard roles (Healer, Rogue, Tourist, Wizard) across entries. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)

Later independent reruns (all NLE v0.9.0 unless noted, random roles unless noted)
- NLD-AA: 109,545 games, 3,481,605,009 transitions; mean score 10,105, median 5,422; median 28,181 transitions and 20,414 game turns per episode; NLD-AA-Monk subset average 17,274. [P] — [Dungeons and Data](https://arxiv.org/html/2211.00539v3)
- NLD-AA milestones: Sokoban finished in 0.17% of episodes; no Gehennom, Amulet or Medusa achievements appear at all. [P] — [Dungeons and Data](https://arxiv.org/html/2211.00539v3)
- Versus humans on nethack.alt.org (NLD-NAO, 1.5M games, mean 127,218, median 836): AutoAscend's mean is top 15% and its median top 7% of all NAO players (distorted by many players with few games); among players who ever got past Beginner it is top 33% by mean, top 15% by median. It exceeds the Beginner threshold in >75% of games for every role (~95% for Monk). Versus winning NAO games it is "orders of magnitude short". [P] — [Dungeons and Data](https://arxiv.org/html/2211.00539v3)
- HiHack rerun (109,907 games, NLE timeout setting 1000): mean 8,166, median 5,147. HiHack Table 2 standard evaluation of AutoAscend: score mean 8,556 ± 187, median 4,918; dungeon level mean 3.10 ± 0.04; turns mean 19,586, median 19,710. [P] — [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240)
- NetPlay paper, Valkyrie only, 100 AutoAscend runs (mean ± reported spread): score 11,341.94 ± 11,625.39; depth 4.01 ± 3.04; experience level 3.34 ± 7.69 (as printed; the XL figure looks odd given the bot farms to XL 8, treat with caution); game time 21,169.81 ± 9,155.59 turns. [P for the table, S about AutoAscend] — [NetPlay, arXiv 2403.00690](https://ar5iv.labs.arxiv.org/html/2403.00690)

Causes of death / weaknesses
- Across challenge entries, "fainted of starvation" was a very common death, likely linked to limited exploration; many deaths occurred while praying or were aggravated by hunger. Detailed per-team depth/death distributions are only in figures 5 to 9 of the report. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Many entrants chose to "camp" in the early dungeon grinding score; most runs did not descend deep. [P] — [nethackchallenge.com report](https://nethackchallenge.com/report.html)
- Structural weaknesses visible in the code: no plan beyond Mines' End (`GO_DOWN` is a TODO), no Quest/Castle/Gehennom logic, hard-coded Minetown = Mines 4 and Mines' End = Mines 9 guesses, prayer safety tracked only by a turn counter, a known-fragile Sokoban completion test ("TODO: fix the condition, monster can destroy doors"). [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)

BALROG progression
- BALROG's NetHack progression metric is built from human NLD-NAO games: progress = probability a human who reached that dungeon level / experience level went on to ascend, taking the max of the two; Dlvl 1 / XL 1 = 0%, ascension = 100%. The BALROG paper reports no AutoAscend number; its best LLM (o1-preview) scored 1.57% average progression. [P] — [BALROG, arXiv 2411.13543v2](https://arxiv.org/html/2411.13543v2)
- BALROG's NLE docs state that the state-of-the-art NetHack agent "still remains a hand-coded symbolic policy" (search-result snippet; page not opened). [S] — [BALROG NLE docs](https://balrog-ai.github.io/docs/envs/nle.html)
- For scale, CodeHack (Sept 2026) reports progression of 1.98 ± 0.33% (14-model zero-shot average with skills) and up to 5.25% (Qwen-3.5-4B, RL from SFT, skills) on the same metric, again with no AutoAscend reference value. [P] — [CodeHack, arXiv 2609.31076](https://arxiv.org/html/2609.31076)

### Inferences
- With mean max depth around 3 to 4 and XL farmed to 8 before leaving Dlvl 1, AutoAscend's BALROG progression would be driven mainly by its experience level rather than depth; the actual value would have to be measured (run AutoAscend under BALROG's scorer, or apply the BALROG lookup table to NLD-AA's final-state fields). Do not quote a number without doing that.
- "Reaches Sokoban" and "reaches Minetown/Mines' End" rates are not published; the 0.17% Sokoban-completion rate implies that even its own later milestones are reached in a small minority of games.
- Scores are not comparable across papers without care: challenge median ~5,300 (NLE 0.7.3, 4,096 games) vs 5,422 (NLD-AA) vs 4,918 to 5,147 (HiHack, different timeout) are consistent with one another within setup differences.

### Gaps
- Exact challenge leaderboard mean score, and per-team medians, were not retrievable as text (figure only in the paper; AIcrowd leaderboard page not fetched). "~5,300" vs "~5,000" are the only primary figures found.
- No published fraction of games reaching Mines' End, Sokoban entry, the Oracle, the Quest, or the Castle; only "Sokoban finished 0.17%" and "no Medusa/Gehennom/Amulet achievements". NLD-AA's Table 5 has conduct/achievement percentages but was not present in the fetched text.
- No published per-cause death breakdown specific to AutoAscend in text form.
- No BALROG progression figure for AutoAscend found anywhere.

## 3. NeurIPS 2021 NetHack Challenge overall

### Takeaway
Symbolic bots took the top three overall places; the best symbolic bot beat the best neural entry by almost 3x in median score (about 5x on best episode), and even the "neural" winner (RAPH) was a hybrid with hand-coded skills. Nobody ascended in over half a million evaluation games.

### Cited Findings
- 483 entrants, 631 submissions over 144 days. Phase 1 (June to October): 512 episodes per submission; 28 entrants beat the IMPALA baseline. Phase 2 (late October): three submissions per finalist, 4,096 episodes each. Ranking: number of ascensions, then median score, then mean score. $20,000 prizes over 4 tracks, sponsored by Meta AI and DeepMind. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Track results: Overall, Symbolic, and Independent/Academic: winner AutoAscend, runner-up Students of Stone. Neural: winner RAPH, runner-up Kakao Brain NetHack. The top three overall were all symbolic. [P] — [nethackchallenge.com report](https://nethackchallenge.com/report.html)
- Gap: top symbolic beat top neural by "a factor of almost 3 in the median score", and about 5x on the best single episode. Deep-RL entries still improved nearly 5x in median over the NeurIPS 2020 NLE baseline. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- Conflicting restatements: Dungeons and Data says AutoAscend beat the winning deep-RL bot by almost 3x median and close to 5x *mean*; a search snippet (source not opened) says "over four times in median". The official report's own wording is ~3x median, ~5x top episode. [P/S] — [Dungeons and Data](https://arxiv.org/html/2211.00539v3); [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- RAPH: rule-based high-level policy running hard-coded skills (eating, exploration, inventory) first-fit, with a deep-RL fighting skill (19 actions) used when monsters are near; described as "the only highly hybrised model in the competition". Kakao Brain: end-to-end IMPALA/V-trace with factored action space and role-specific policies, 10B steps per policy. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- The best purely data-driven neural agent is usually named as Chaotic-Dwarven-GPT-5 (CDGPT5) in later work. [S, search snippet of the HiHack NeurIPS paper] — [NetHack is Hard to Hack (NeurIPS 2023)](https://proceedings.nips.cc/paper_files/paper/2023/file/764ba7236fb63743014fafbd87dd4f0e-Paper-Conference.pdf)
- Report conclusions: symbolic bots win through explicit strategy coding, long-term game relationships and human-readable state; neural agents struggle with hierarchy, sparse reward, the large action space and injecting prior knowledge; NetHack remains unsolved (best median orders of magnitude below a typical human ascension); score is a flawed target since teams optimised score rather than ascension, so future metrics could reward achievement checkpoints (Junethack-style); suggested directions are external knowledge (wiki, source), human ttyrec data and skill acquisition. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)
- The report states that, to the authors' knowledge, no bot had ever ascended on NetHack 3.6.6, and that earlier bots (BotHack, SWAGGINZZZ, TAEB are named) often relied on bugs/exploits in older versions that have since been removed. [P] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)

### Inferences
- The metric shaped the bots: median score over random roles rewards safe early-game grinding, so the challenge-winning behaviour is not evidence about what a depth/progression-oriented symbolic bot could do.

### Gaps
- Per-team numeric leaderboard (medians/means for Students of Stone, RAPH, Kakao Brain) not retrieved in text form.
- Whether any follow-up NetHack Challenge was run after 2021: none found in this research.

## 4. Other symbolic bots: BotHack, TAEB, Saiph and others

### Takeaway
BotHack (Clojure, by krajj7, GPL-2.0, archived) is the only bot documented as having ascended: first on 2015-01-25 on a public server on NetHack 3.4.3-era servers, leaning on pudding farming, and again as Samurai and Knight in Junethack 2015. Saiph and TAEB reached Medusa/the Castle but never ascended. None of these run on NLE; no bot is documented as ascending on NetHack 3.6.6.

### Cited Findings
BotHack
- "BotHack: A NetHack Bot Framework", author krajj7, Clojure with a Java API, GPL-2.0, 1,198 commits, 239 stars; repo archived read-only on 2021-05-04. It drives the unmodified game through a terminal emulator over Telnet/SSH, so it plays on public servers. [P] — [BotHack repo](https://github.com/krajj7/BotHack)
- Timeline from the README: 2014-10-23 wizard-mode full-auto ascension with pre-equipped gear; 2014-12-27 regularly reaching the Castle, finishing the Quest and clearing Gehennom levels in normal play; 2015-01-25 pudding farming implemented and the bot won without wizard mode; 2015-06-22 (Junethack) slightly modified versions ascended a Samurai and a Knight. [P] — [BotHack repo](https://github.com/krajj7/BotHack)
- NetHack wiki: first bot ascension was on 2015-01-25 by "smartbot3, based on BotHack" on acehack.de (dumplog hosted at nethack.xd.cm). [P] — [NetHack wiki: Bot](https://nethackwiki.com/wiki/Bot)
- TAEB's bot list credits BotHack with "first bot ascension; first NAO ascension". [P] — [TAEB bot list](https://taeb.github.io/bots.html)
- The ascension relied heavily on pudding farming (farming black puddings for sacrifices/items), which later authors call arguably exploitative. [S, search snippets from a Manifold market and a 2018 Earlham paper, not opened] — [Manifold question](https://manifold.markets/NLeseul/will-an-artificial-agent-ascend-in-b37b7340675d)
- Features: level mapping, A* pathfinding and exploration, monster/item recognition, price- and engrave-identification, shop handling, hidden-passage search, branch/special-level navigation, corpse-safety tracking, solving all Sokoban levels, early-game strategy (Elbereth, dwarvish armour, Excalibur). [P] — [BotHack repo](https://github.com/krajj7/BotHack)

Earlier bots (all from the TAEB project's table) [P] — [TAEB bot list](https://taeb.github.io/bots.html)
- saiph (canidae, C++, 2008 to 2012): high score 645,039, max Dlvl 29; reached the Castle, killed Medusa, finished the Quest. Code: github.com/canidae/saiph.
- TAEB "Behavioral" AI (Eidolos, doy, arcanehl; Perl; 2007 to 2013): high score 417,613, max Dlvl 28, reached Medusa. TAEB Planar (ais523, sorear): 137,086, Dlvl 22. TAEB Magus (2013): Mines' End, sacrificed for Magicbane.
- Others with code mirrors under github.com/TAEB: moomaster/april (C, max Dlvl 23, score up to 154,669), roomba (Python), nHackBot (C#), demonia (Perl), Megaman (Haskell), Bottie (Python, 2004), etc. None ascended.
- SWAGGINZZZ is named in the challenge report as another earlier bot (it is an x86 NetHack 3.4.3 speedrun/RNG-manipulation bot by pellsson; details from a search-result title only, not opened). [S] — [Challenge report (ar5iv)](https://ar5iv.labs.arxiv.org/html/2203.11889)

Challenge-era symbolic bots
- Students of Stone was the runner-up symbolic bot in 2021. [P] — [nethackchallenge.com report](https://nethackchallenge.com/report.html)

### Inferences
- BotHack is the stronger "whole-game" design (it actually has Quest/Castle/Gehennom/ascension-run logic) but is on the wrong stack for an NLE project: JVM/Clojure, terminal scraping, NetHack 3.4.3 servers, GPL-2.0, and an ascension strategy (pudding farming) that depends on 3.4.3 behaviour. It is useful as a design reference and knowledge source, not as a library.
- AutoAscend is the only strong symbolic bot that is native to NLE/3.6.6 and permissively licensed.

### Gaps
- BotHack README does not state the NetHack version; that it was 3.4.3 is inferred from the 2015 date and servers (3.6.0 was released December 2015), not from a primary statement.
- Role and exact conditions of the 2015-01-25 ascension were not extracted (the dumplog would show them).
- No evidence found, either way, of any bot ascending on NetHack 3.6.x between 2022 and December 2026. Unverified leads not opened: an emergent.sh article titled "LLM beats NetHack ... historic", and a NeurIPS 2026 paper "Benchmarking Long-Horizon Agents with Checkpointed Exploration in NetHack" (neurips.cc/virtual/2026/161943).
- No source found for Students of Stone's code or architecture.

## 5. Later work building on AutoAscend

### Takeaway
AutoAscend's main afterlife is as a data generator and upper baseline: NLD-AA (3.5B transitions), HiHack (same scale with per-step strategy labels), and LangHack-style derivatives; imitation of it tops out at roughly a fifth of its score. LLM-agent work mostly re-implements skills rather than calling AutoAscend: NetPlay reuses only its exploration routine, and CodeHack (Sept 2026) does not mention AutoAscend as a source at all.

### Cited Findings
- NLD-AA (Hambro et al., NeurIPS 2022): 109,545 AutoAscend games on `NetHackChallenge-v0`, NLE v0.9.0, ttyrec3 recordings with states, keypress actions and scores; 96.7 GB compressed. Baselines after 1.5B frames (mean return): BC 554, APPO 868, APPO+BC 1,282, vs dataset average 10,105; pure offline RL (CQL 33, IQL 160) far worse. [P] — [Dungeons and Data](https://arxiv.org/html/2211.00539v3)
- HiHack (Piterbarg, Pinto, Fergus, NeurIPS 2023): added about a dozen lines to AutoAscend to log the active strategy at each step, extended the ttyrec writer and NLE to carry that label; 109,907 games / 3,244,729,367 transitions; 13 labels (11 explicit strategies + init + write-error). Best results: BC Transformer-LSTM mean 1,318 / median 914; APPO+BC hierarchical LSTM mean 1,551 / median 972, vs AutoAscend mean ~8,556 / median 4,918. Conclusion: data scaling alone will not close the gap. Code: github.com/upiterbarg/hihack. [P] — [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240)
- "Scaling Laws for Imitation Learning in Single-Agent Games" (Tuyls et al.) trains on NLD-AA; not fetched in this research, so no numbers quoted here. [S]
- NetPlay (Jeurissen et al., 2024, GPT-4-Turbo, github.com/CommanderCero/NetPlay): "inspired by autoascend"; it reuses AutoAscend's exploration strategy for its `explore_level` skill, otherwise has its own isolated skills. Valkyrie results: NetPlay unguided score 284.85 (20 runs), guided 405.00 (10 runs), vs AutoAscend 11,341.94 (100 runs). [P] — [NetPlay](https://ar5iv.labs.arxiv.org/html/2403.00690)
- CodeHack ("Up and Down the Abstraction Ladder: Code-Based Skills for Language Agents", Cupiał, Tuyls, Wołczyk, Paglieri, Klissarov, Eysenbach, Miłoś, Narasimhan; arXiv 2609.31076): 78 curated Python skills (explore, goto_room, descend_stairs, fight_melee, fight_ranged, engrave_elbereth, open_doors, push_boulder_*, pickup_*, wear_*, eat_corpse_floor, pray, emergency_escape, ...), "developed iteratively, drawing on human NetHack knowledge" and tested with end-to-end tests, human and GPT-5 playthroughs. The first 100k characters of the paper do not mention AutoAscend as the origin of the skills; it cites NetPlay as the closest prior work. Skills nearly triple zero-shot progression vs primitives (0.69% to 1.98%) and cut inference cost per episode by 86%. Project page: bartekcupial.github.io/abstraction-ladder/. [P] — [CodeHack, arXiv 2609.31076](https://arxiv.org/html/2609.31076)
- BALROG (Paglieri et al.) uses NLD-NAO human data for its progression metric and does not use or score AutoAscend in the paper. [P] — [BALROG](https://arxiv.org/html/2411.13543v2)
- A PyPI package `nethackers` lists AutoAscend as a "tracked root solution", and a `liujonathan24/NetHackHarness` skill registry for LLM agents exists (both seen only as search results, not verified). [S] — [nethackers on PyPI](https://pypi.org/project/nethackers/); [NetHackHarness deepwiki](https://deepwiki.com/liujonathan24/NetHackHarness/4.2-skill-registry-and-tool-interface)

### Inferences
- The premise in the task brief that CodeHack's bot code "derives from" AutoAscend is not supported by what was read; treat it as unconfirmed (the last ~41k characters of the paper, including part of the appendix, were not read, and the code repo was not inspected).
- No one appears to have published an LLM agent that calls AutoAscend's actual strategies as tools. The HiHack strategy labels are the closest thing to a ready-made "skill vocabulary" for it.
- For a fine-tuning project, NLD-AA/HiHack are large sources of competent early-game Valkyrie-and-other-role play with exact actions, but they encode AutoAscend's policy (camp on Dlvl 1 to XL 8, no late game), so imitating them caps at early-game behaviour.

### Gaps
- CodeHack code licence, repo URL, NLE version, and whether any file borrows from AutoAscend: not established.
- Did not verify other AutoAscend-derived datasets (e.g. LangHack / diff-history work by Piterbarg et al.) or the Scaling Laws paper's numbers.
- Did not check the NeurIPS 2026 checkpointed-exploration NetHack benchmark for AutoAscend usage.

## 6. What in AutoAscend is realistically reusable as a skill library

### Takeaway
Licence is not an obstacle (MIT), but the code is a tightly coupled monolith pinned to NLE 0.7.3 and 2021 dependencies: strategies are generator methods on one `Agent` object that owns the environment loop. The realistic options are (a) run AutoAscend whole as a sub-policy and expose its strategies as callable skills (the HiHack hook shows where), or (b) lift the mostly self-contained pieces: data tables, BFS/pathing utilities, the Sokoban maps/solutions, item-identification bookkeeping, and the fight scoring heuristic as a reference.

### Cited Findings
- MIT licence, copyright Maciej and Michał Sypetkowski: reuse, modification and redistribution are permitted with attribution. [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- It is built against NLE v0.7.3 with a source patch to allow seeding, and the README says running outside Docker needs a seeding-capable NLE, a downloaded tileset, an edited hard-coded path and a real `glyph2tile.py` in place of a symlink. [P] — [Dockerfile](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/Dockerfile); [cdmatters fork README](https://github.com/cdmatters/autoascend)
- It has been run successfully on NLE v0.9.0 by two independent groups (NLD-AA and HiHack), so porting off 0.7.3 is demonstrated. [P] — [Dungeons and Data](https://arxiv.org/html/2211.00539v3); [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240)
- HiHack needed only about a dozen lines to expose which strategy is active at each step. [P] — [NetHack is Hard to Hack](https://ar5iv.labs.arxiv.org/html/2305.19240)
- NetPlay successfully lifted AutoAscend's exploration strategy into its own agent as a single `explore_level` skill and found that LLM-driven navigation was otherwise a weakness. [P] — [NetPlay](https://ar5iv.labs.arxiv.org/html/2403.00690)
- Module sizes and coupling: `utils.py` (numba BFS, `isin`, `dilate`, DPS) imports only numpy/numba/cv2/plotting; `soko_solver` imports only numpy and `utils`; `objects/data.py` and `glyph/` are data tables; whereas exploration, inventory, fight and global logic are methods taking/owning the `agent` object and its `blstats`, `current_level()`, `inventory` and `step()` loop. [P-code] — [AutoAscend repo](https://github.com/maciej-sypetkowski/autoascend)
- Sokoban is solved from hard-coded per-map solutions (953-line `maps.py`) with divergence handling (mimic search, boulder breaking, panic and skip). [P-code, summarised] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)
- A summariser flagged a probable bug in the starting-pet check (comparing a role to a list, always false); the code also contains several `# TODO` markers on milestone conditions. [P-code, summarised, unverified] — [global_logic.py](https://raw.githubusercontent.com/maciej-sypetkowski/autoascend/master/autoascend/global_logic.py)

### Inferences (reusability assessment; my judgement, not from a source)
- Easiest to reuse nearly as-is: `utils.bfs` and friends (pathfinding primitives), glyph/monster-flag constants, object data tables, Sokoban maps + solutions (as data for any Sokoban skill), and the concrete thresholds (prayer, potion, hunger) as starting defaults.
- Reusable with an adapter layer: `ExplorationLogic` (level graph, explore/search/door logic, go-to-level) and the item manager (identity-possibility tracking, BUC via altar). These need an object exposing AutoAscend's `agent` interface (blstats, level maps, message, `step`), so the practical route is to keep AutoAscend's `Agent` as the state tracker and wrap it, as NetPlay did for exploration.
- Reusable mainly as reference: `fight_heur.py` (34-action scoring; tuned for score-farming and for all roles) and `global_logic.py` (its long-term plan is the weakest part and is exactly what an LLM planner would replace).
- "AutoAscend as sub-policy" design: run its strategies as bounded skills (`explore1`, `go_to_level_strategy`, `fight2`, `emergency_strategy`, `eat_*`, `solve_sokoban_strategy`, `dip_for_excalibur`, `offer_corpses`, `identify_items_on_altar`) and let the LLM pick the milestone/skill. The `Strategy` combinators (`.until`, `.preempt`, `.condition`) already give interruptibility. Main engineering costs: dependency modernisation (gym 0.19, numba 0.52, numpy 1.21), control inversion (AutoAscend expects to drive `env.step` itself), and its use of `AgentPanic` exceptions for unexpected states.
- Not there at all, so must come from elsewhere: Quest, Medusa crossing, Castle (wand of wishing), Gehennom, Vlad/Wizard, ascension run, wish/spell/polymorph logic, price identification in shops (BotHack has several of these, in Clojure under GPL-2.0, useful as a specification).
- Because AutoAscend farms XL on Dlvl 1 before descending, wrapping its top-level policy unchanged would score poorly on depth-oriented metrics relative to its competence; use the skills, not the milestone policy.

### Gaps
- I did not run AutoAscend or test it against current NLE (1.x) / gymnasium; compatibility beyond v0.9.0 is unverified.
- Whether CodeHack's released skills (Sept 2026) are a better-maintained, already-LLM-facing alternative for the same NLE stack could not be assessed without its repo and licence; it should be evaluated alongside AutoAscend before committing to either.
- No published per-skill success rates for AutoAscend's components (e.g. how often its Sokoban routine succeeds once started, or its exploration completeness).
