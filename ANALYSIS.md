# NetHack model comparison — round 1 (100 moves, seed 7)

Same character (Caveman "Agent the Troglodyte") and the same Dlvl 1 for every player. Every player got the same
view and the same action list ("smart" agent: navigation hints, prompt detection, filtered actions).
Numbers come from `analyze.py` over the move logs in `runs/` (raw numbers: `runs/analysis-100.json`).

| | Haiku | Sonnet | Opus | Qwen3 4B (game 1) | Qwen3 4B (game 2) |
|---|---|---|---|---|---|
| How it played | subagent | subagent | subagent | local, Ollama | local, Ollama |
| Moves | 100 | 99* | 100 | 100 | 100 |
| Survived | yes | yes | yes | yes (died at move 117) | yes |
| **Deepest level** | **4** | **4** | 2 | 3 | 2 |
| Reached Dlvl 2 / 3 / 4 at move | 36 / 86 / 88 | **29 / 45 / 55** | **17** / – / – | 85 / 96 / – | 57 / – / – |
| Game turns used | 353 | 337 | 278 | 109 | 138 |
| Score (in-game points) | 183 | **220** | 86 | 108 | 54 |
| Monsters killed | **8** | 5 | 5 | 1 | 0 |
| Lowest HP (of 15) | 12 | 10 | 14 | 15 | 15 |
| Pet | killed at move 16 | left behind | left behind | alive | alive |
| `search` used | 0 | 14 | **36** | 26 | 6 |
| No-progress moves | 3 | 3 | 2 | 3 | 5 |
| Wall-clock | ~4.8 min | ~4.7 min | ~5.3 min | ~7 min | ~7 min |
| Tokens used | ~163k | ~138k | ~152k | free (local GPU) | free |

\* Sonnet stopped one move short of 100.

## Caveats

- **Only Dlvl 1 is identical.** NetHack generates each deeper level when you first arrive, from a random state
  that depends on everything that happened before, so each player saw different Dlvl 2+ maps. Opus drew a hard
  Dlvl 2 (a shop, and a downstairs behind hidden passages); Haiku's Dlvl 3 had the stairs in sight on arrival.
- **One game per Claude model.** Differences of one level are within luck.
- **Unequal memory.** The Claude subagents kept the whole game in their conversation; Qwen sees only its last
  8 moves each turn. That is a big advantage for the Claude players. The upcoming API runs fix this:
  every model gets the same stateless prompt plus a notes field.
- The subagents saw a "[move X of at most 100]" counter; Qwen did not.

## Per-model notes

- **Sonnet**: the best descender. Dlvl 4 by move 55 (twice as fast as anyone else), killed a goblin, fox and
  kobold, then spent its last 45 moves on a Dlvl 4 dead end (a hidden door and a locked door it kicked open).
  It took the most damage (down to 10/15) and was fighting an armed hobbit at the end.
- **Haiku**: surprisingly strong. Aggressive: 32 `run` moves, 35 auto-explores, never searched, most kills.
  It ran ahead of its pet, which died to a newt at move 16.
- **Opus**: fastest off Dlvl 1 (move 17, a very efficient route) and its reasoning was the most careful.
  It noted the shop could not lead onward and correctly guessed a hidden passage. But it spent 36 moves
  searching for that passage on its unlucky Dlvl 2 and never found the stairs.
- **Qwen3 4B**: clearly the weakest, but it works. It took 57–85 moves to leave Dlvl 1, rarely fought, and
  favoured single steps (hence few game turns). Even so, one game reached Dlvl 3 within 100 moves. That game died
  at move 117 to a sewer rat it kept fleeing from (before the "fight, don't flee" hint was added).

## Problems found in our harness (shared by every model)

1. `explore_N` sometimes leads back into corridors that turn out to be already known. Every model wasted moves
   on this.
2. Diagonal moves out of an open-door square were offered ("You can't move diagonally out of an intact
   doorway"), 3 players hit it. **Fixed.**
3. No item actions (Sonnet couldn't zap a found wand, Haiku couldn't drop 26 rocks, Opus couldn't read a
   scroll). **Fixed**: wear/wield/quaff/read/zap/apply/drop/... are now offered when the inventory allows.
4. A locked door stays an exploration target after the first failed attempt in some cases.

## Round 2 — long relay games (play until death)

Status as of 2026-12-09, evening (games still running). Each Claude game is played by a chain of subagents
of one model (one "leg" of 70–150 moves each), sharing only the game's notes; Qwen plays in a local loop.
Every move is in `runs/<game>.jsonl`; `relay_status.py` prints the full table.

| Model | Games ended | Deepest level | Best score | Longest game | Causes of death / end |
|---|---|---|---|---|---|
| **Opus** | 7 (+1 running) | **Dlvl 13** (g13) | 5,062 | **1,932 moves / 5,742 turns** (g13) | Mines (g7), starved behind a floating eye (g8), killer bees (g9), queen bee (g10), stoned by a chickatrice (g11), angry shopkeeper on move 52 (g12), leocrotta on Dlvl 13 at XL7 (g13) |
| **Sonnet** | 6 (+1 running) | **Dlvl 13** (g10) | **5,576** | 1,410 moves / 6,065 turns (g10) | wraith (g7), Mines at XL2 (g8), gargoyle after a fall (g9), invisible troll on Dlvl 13 (g10), giant spider + dust vortex on Dlvl 9 (g11), chameleon-as-xorn in a dead end on Dlvl 9 (g12) |
| **Haiku** | 12 (+1 running) | Dlvl 9 | 1,760 | 1,229 moves / 4,920 turns (g12) | dove too fast (g7–g9, g14), werewolf + wolves (g10), raven (g11), **stuck** 620 moves on one level (g12, retired), gnome crowd in the Mines (g13), lichen + rats on Dlvl 2 (g15), giant bat (g16), werejackal + jackal pack on Dlvl 8 (g17), **stuck** 440 moves on Dlvl 2 (g18, retired) |
| **Qwen 3 4B** | 6 (+1 running) | Dlvl 4 | 276 | 556 moves / 2,492 turns | mostly wanders Dlvl 1–2 until something kills it |

Nobody is close to ascending: the best games die on Dlvl 9–13, where the real game is just starting
(an ascension needs ~50 levels and tens of thousands of turns of careful play).

### What separated the models
- **Sonnet** reached the deepest (Dlvl 13) and found stairs most reliably; it handled food well (ate a yeti
  for cold resistance, found rations) and identified a wand of cold by use. Its weakness is **not retreating**:
  three of four deaths came from going deeper than its level allowed and then staying in melee while losing
  20 HP a turn (it went to Dlvl 13 at XL7 despite being told to level up first).
- **Opus** is the most careful and the best at item play: it read identify on an unknown wand, found it was
  speed monster and zapped itself; it survived a 10-bee swarm by retreating into a corridor (the lesson from
  its two earlier bee deaths). It also makes the strangest unforced errors: resting next to a chickatrice
  after eating a rotten corpse, and kicking open a shop door on move 49 of a new game.
- **Haiku** survives the early game well with coaching but has the weakest **map reasoning**: it spent 620
  moves on one Oracle level without finding the way on, needed explicit routes around floating eyes, and
  repeatedly ignored depth limits (Dlvl 7 at XL2). It follows step-by-step instructions literally — including
  one bad one of mine (see caveats).
- **Qwen 3 4B** (local, no coaching) rarely leaves Dlvl 1–2; two of its games died on Dlvl 1 after 1,300+ turns.

### Fairness caveats
- Claude games are **model + light coach**: between legs I pass on lessons from earlier games and, a few
  times, level-specific hints (e.g. "the unexplored east third is where the stairs must be"). Qwen gets none.
- The harness changed during the run (see below), so later games had better tools than earlier ones.
- Seeds differ per game (dungeons are random), and n is small (4–10 games per model).
- **My coaching caused one death:** I told Haiku g14 (8 HP, giant ant adjacent) to test-zap its unknown wands;
  one was lightning, which bounced off the wall behind the ant and killed it. Haiku g12 was retired alive,
  not killed, after 620 moves stuck on one level; Haiku g18 likewise after ~440 moves on Dlvl 2.
- **My misidentification cost Haiku g18 two legs:** I read its rank title wrong and told it it was a Tourist with
  scrolls of magic mapping; it was a gnomish Ranger and had none, so two legs searched for scrolls that didn't exist.

### Harness bugs found during the long games (all fixed)
1. A level's second downstairs (main vs. Gnomish Mines) wasn't tracked, so `go_down_stairs` wasn't
   offered on it. Now both are tracked, the status line shows the branch, and `travel_to_other_downstairs`
   exists.
2. Attacking a monster counted as a "failed move" and hid that move; the threat hints said to attack
   floating eyes. Now attacks never count as failures, and dangerous-to-melee monsters get a warning.
3. Item prompts only offered the letters the game suggested (e.g. `[$ or ?*]`), so you couldn't throw
   apples. Now every inventory letter is offered.
4. Prayer threshold was stricter than NetHack's real rule (HP ≤ 5 or ≤ 1/7 max), so Sonnet couldn't pray at
   6/45 HP; when about to die, an early prayer is now offered too.
5. Typed answers (genocide, wishes) weren't possible: Opus had a blessed scroll of genocide with a queen bee
   next to it and could only cancel. Now letters and space can be typed.
6. Replays (how a game is reloaded) depended on the computer's clock: NetHack's undead hit harder at
   midnight. Game servers now run with a frozen clock (`shim/fixedclock.so`).
7. Smaller: `throw`/`apply`/`eat` not offered in some valid situations; game-over turn count showed 0.
8. A wrapped prompt ("Continue? [ynq] (q)" split over two lines) wasn't recognized, and Haiku g12 was stuck on
   it for ~30 moves. Wrapped prompts are now rejoined.
9. Prayer ignored some of NetHack's "major trouble" cases: lycanthropy, cursed levitation, and deadly
   conditions (stoning, sliming, strangling, food poisoning, illness). It also wasn't offered before turn 300,
   though an emergency prayer works from about turn 100 — Haiku g15 died at turn 279 without the option.
10. No `loot` action, so chests couldn't be opened; mattocks/pick-axes couldn't be applied.
11. A `--More--` that wrapped onto the next screen line ("--Mor" / "e--") wasn't dismissed, freezing Opus g13
    for ~50 moves. Wrapped `--More--` prompts are now spotted too (replays of older moves keep the old
    behavior so they stay identical).
12. After a prayer, the next one wasn't offered for 1,000 turns, even at 4 HP (Haiku g16 died to a giant bat
    that way). NetHack's timeout is usually safe again after ~500 turns, and when about to die an early
    prayer only costs Luck, so critically low HP now offers prayer after 100 turns.
13. No `cast` action, so spellcasters (Wizards, Priests, Monks with spellbooks) couldn't use spells; gold
    couldn't be chosen at item prompts (needed to pay a vault guard). Both added.

## Next: play to death (API runs)

`agent.py` now calls Claude directly (one request per move, same prompt as Qwen, `--steps 0` = until death,
`--max-cost` cap). Ascension (winning) is realistically out of reach; the measure is depth reached and turns
survived.
