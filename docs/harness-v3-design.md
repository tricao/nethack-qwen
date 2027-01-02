# Harness v3: action design

Status: approved by the owner (decisions in section 10) and implemented in `harness3.py`, revision 47, behind
`--harness 3` on `agent.py` and `play_cli.py`. Sections 3-9 describe the harness as built; section 12 lists the
changes made during review, and section 13 how the build differs from the reviewed design and what is not built yet.

## 1. Purpose

The harness sits between NetHack (NLE, NetHack 3.6.6) and the model. Each turn it shows the model a text view of the
game and a list of allowed actions; the model picks one action (constrained JSON: `reason`, `action`, `note`), and
the harness turns it into keypresses.

The action set decides what the model has to learn. Harness v1 offered raw commands (single steps, item commands
followed by item-letter and direction prompts). Harness v2 added seven multi-step actions (`fight_<dir>`,
`explore_auto`, `rest_full`, `descend`, `eat_food`, `search_hidden`, `kick_door`) and hard safety rules. v3 is a
redesign of the whole list so that it sits at one consistent level of abstraction.

## 2. Evidence from harness v2

3,136 decisions by Claude Opus across six Valkyrie games (`opus-g70` to `opus-g75`):

| Share | Action |
|---|---|
| 20.6% | `move_<dir>` (single steps) |
| 13.0% | `explore_auto` |
| 12.9% | `run_<dir>` |
| 9.7% | `explore_<n>` (walk to a listed unexplored exit) |
| 9.1% | `fight_<dir>` |
| 11.3% | `search` / `search_10` |
| 8.1% | answering prompts: `key_<letter>` 5.0%, `dir_<dir>` 2.6%, `confirm_enter` 0.4% |
| 2.5% | `rest_full` |
| 1.5% | `descend` |
| < 2% each | `pick_up`, `throw`, `eat`, `look_here`, `kick`, `zap`, `search_hidden`, `pray`, ... |

The players' one-sentence reasons show what the low-level moves were for:

- single steps and runs (1,050): positioning at doors and in corridors 309, closing in on a monster 223, walking to an
  item 104, retreating 55, other 359;
- searches (354): waiting for monsters to gain XP under the depth limit 110, searching dead ends by hand 94, waiting
  on stairs 44;
- prompt answers (253): after `throw` 43, `eat` 27, `kick` 22, `zap` 16, `apply` 12, `pick_up` 11, `wear` 9.

How the games ended: three deaths came from attacking once more when HP was already low (jaguar, dingo, rothe); one
from sleeping after an unknown potion; one from being overwhelmed after opening a door into a throne room; two games
had nymphs steal the main weapon or shield. "You feel more confident in your weapon skills" appeared in three games
and was never acted on (v2 has no #enhance). Three games had a Valkyrie at XL 5+ near a fountain for 78-160
decisions with no way to dip for Excalibur.

## 3. Principle

**One action = one decision a good human player would make.** The harness does the mechanics; the model makes every
choice that matters.

- Harness: paths, item letters, directions, menus, routine prompts, pure bookkeeping (#enhance), interrupting a
  multi-step action when something new happens.
- Model: which monster to fight, when to stop and retreat, when to pray, what to eat/wear/use/throw, where to search,
  when to wait or go down, whether to take the stairs.

"Not too abstract" means no action may chain two such choices. Ruled out: "clear this level", "fight until it dies
whatever happens", "use the best item for this situation", "flee and go upstairs".

### 3.1 Standard interrupts

Every multi-step action stops and returns control when any of these happen:

- a hostile monster comes into view **that was not already listed**, or any hostile becomes adjacent;
- HP drops (except inside `fight_M<n>`, `flee` and `rest_full` on Elbereth, which have their own rules);
- you get hungrier, a new status effect (Stun, Conf, Blind, Hallu, food poisoning, illness, stoning, sliming,
  strangling), a level change;
- a message that is not on the routine list (routine: "You hear ...", swapping places with or being blocked by a
  pet, door and feature descriptions, "You read ...", "Welcome to ..."). Any "You feel ..." message is never
  routine, and a trap announces itself with a message;
- stepping on a pile of items **not reported before**;
- any question or menu the harness does not answer by rule (section 5.7).

## 4. What the model sees

In normal play the v3 prompt has these sections: SCREEN, STATUS, FOOD, DUNGEON MEMORY, the v3 lists below,
NAVIGATION, INVENTORY, YOUR RECENT MOVES, YOUR NOTES, and ACTIONS YOU CAN TAKE NOW (each action with a one-line
description). When the game asks a question, the prompt shows the question instead of the lists (section 5.7). The
system prompt is `SYSTEM_PROMPT_V3` in `agent.py`; `play_cli.py rules <game>` prints it for v3 games.

Actions name things, so the view lists them with ids that are valid for this decision only:

```
MONSTERS IN VIEW (nearest first; the ids are for this move only):
  M1 jackal: 2 east, hostile, speed 12 (you 12), level 0, AC 7, in line. <short danger note>
  M2 floating eye: 3 north, 1 west, hostile, speed 1 (you 12), level 2, AC 9. NEVER MELEE (its gaze paralyzes you ...)
  M3 wood nymph: 4 west, hostile, speed 12 (you 12), level 3, AC 9, in line. STEALS an item and teleports: ...
  M4 little dog: 1 south, tame, speed 18 (you 12), level 2, AC 6, ADJACENT
ITEMS IN VIEW:
  I1 2 daggers: 4 east (12 steps)
FEATURES:
  F1 fountain: 6 west (8 steps)
ON THIS SQUARE: a jackal corpse (fresh, died 2 turns ago)
ENGRAVING HERE: "Elbereth" (you stand on Elbereth: most monsters won't attack you in melee; attacking or firing from
here erases it)
```

- **Lists**: at most 8 monsters, 6 items (only ones you can walk to; revision 3: 8 items, also statues, items a monster
  stands on and items with no known way yet, marked so) and 4 features (fountain, altar, sink, throne),
  nearest first. A remembered invisible monster (`I`) is listed as "unseen monster" with status `unknown`.
- **Peaceful / hostile / tame** comes from the game's own description of each square (NLE's screen descriptions,
  the same text the farlook command `;` gives), read again at every decision, so it is never stale. Pets come from
  the pet glyph. While hallucinating every status is `unknown`. `unknown` monsters are treated as hostile by the
  offer rules. `fight_M` still makes the first blow a plain move, so a monster that turns out to be peaceful
  triggers the game's "Really attack?", which the harness answers no.
- **Speed, level and AC** come from the monster's NetHack data; the player's speed is shown as 12.
- **Threat tags** (not shown for pets): NEVER MELEE (the v2 table: floating eye - lifted while you are blind -, gas
  spore, cockatrice, chickatrice, green/yellow/red mold, spotted jelly; brown mold and blue jelly unless cold
  resistant); PASSIVE (acid blob corrodes your weapon); STEALS (nymphs, monkey; leprechaun: gold); EXPLODES (gas
  spore when killed - kill it from 2+ squares away; yellow light "blinds you if it reaches you: kill it at range or
  before it acts (melee is fine)"; black light: hallucination); FAST (speed > 12); MULTI-ATTACK (a fixed list:
  jaguar, rothe, owlbear, soldier ant, apes, trolls, jabberwock, ...); POISONOUS (its corpse is poisonous);
  IGNORES ELBERETH (every @, minotaurs, shopkeepers, guards, priests, the Riders). A monster with no tag gets a
  short danger note from `monster_info.py` instead.
- **Corpse age**: the harness records the turn it saw each monster die (a kill message, then a corpse of that
  monster on the square where it stood). Shown as fresh (< 30 turns), aging (30-50: "may be rotten, you can pass
  out"), old (> 50: unsafe) or "age unknown: not safe to eat". Lichen and lizard corpses "never rot".
- **ON THIS SQUARE and ENGRAVING HERE** come from looking at the square (`:`, no game time) whenever the harness
  saw an item here or you stand where you engraved Elbereth. Any engraving is shown; the Elbereth note is added
  when the text is exactly Elbereth.
- **DUNGEON MEMORY**: per level, whether the downstairs are found and which shops were seen; experience level and
  the XP needed for the next one; the prayer line ("not used yet - too early until about turn 300", "last prayed
  on turn N - NOT reliable again until about turn N+1000", or "should work again in real trouble"); "Luck may be
  bad" after a Luck-losing event (section 5.3). There is no depth limit (section 10).
- **NAVIGATION**: which branch you are in (Gnomish Mines, Sokoban), where the downstairs are, the unexplored exits
  (`explore_<n>`), "No unexplored exits left: hidden passages are likely (search_hidden)", and how many moves were
  spent on this level once it is over 150.

## 5. The action set

Each action is offered only when its condition holds. "Hostile" below includes `unknown`. Multi-step actions stop
by themselves (the standard interrupts, section 3.1, unless the action lists its own stop rules).

### 5.1 Explore and travel

All walking (revision 3) is step by step along the harness's own shortest path over the known map, re-planned after
every step: around monsters other than pets, boulders, boulders that would not move, locked doors and (when another
way exists) known traps; no diagonal step into or out of an intact door, while doorless and broken doorways allow
diagonal steps as in NetHack. Every square walked is recorded. A walk that cannot go on says why ("a hostile jackal
2 east is in the way", "the door is locked", "no known way there"). Revisions 1-2 used NetHack's travel command.

**Unexplored exit** (revision 3): a known walkable square you have not stood on, next to a blank square you have
never been next to. You always see the 8 squares around you, so a blank square next to one you stood on is rock or a
hidden passage, not an exit.

| Action | What it does | Offered when |
|---|---|---|
| `explore_auto` | walk to unexplored exits one after another (up to 10); an exit a monster blocks is skipped for this action, one that can't be reached at all is left out for 150 moves; stops on the standard interrupts or when a new downstairs is seen | unexplored exits other than locked doors exist, no hostile adjacent that can move (a mold or floating eye next to you doesn't count: speed below 3) |
| `explore_<n>` | walk to unexplored exit n (listed in NAVIGATION) | listed |
| `goto_I<n>` | walk to item n and stop on it | item listed with a known way to it, no monster standing on it |
| `goto_F<n>` | walk to feature n (fountain, altar, sink, throne) and stop on it | feature listed, not standing on it |
| `goto_downstairs` | walk to the known downstairs and stop on them | downstairs known with a known way there, not on them (NAVIGATION says when there is no known way yet) |
| `goto_downstairs_2` | walk to this level's other downstairs (the description names the branch they lead to once known, e.g. the Gnomish Mines) | a second downstairs known |
| `goto_upstairs` | walk to the upstairs and stop on them | Dlvl > 1, upstairs known, not on them |
| `goto_upstairs_2` | walk to the other upstairs ("probably the Sokoban branch") | a second upstairs known |
| `descend` | walk to the downstairs, then go down | downstairs known with a known way there, not on them, HP >= 60%, no hostile adjacent |
| `go_down_stairs` / `go_up_stairs` | take the stairs you stand on (`go_up_stairs` says when they are the other upstairs, probably Sokoban) | standing on them (`go_up_stairs` not on Dlvl 1) |
| `search_hidden` | walk to the nearest good spot for a hidden passage you can reach and search 15 turns there (the result says how many turns really passed). Revision 3 ranks corridor dead ends (at most one orthogonal neighbour you can walk on: a bend is not an end; counted 40 steps nearer), room walls facing unexplored rock, and corridors beside a large unexplored area (a side passage can start anywhere along a corridor); a spot searched 15 turns counts 20-25 steps farther, one searched 30 turns is left out. If monsters block the way to every spot, it searches where you stand | downstairs not known, no unexplored exits except locked doors, no hostile adjacent that can move |
| `search_here` | search 15 turns where you stand (the result says how many turns really passed) | no hostile adjacent that can move, or standing on Elbereth |
| `kick_door` | walk to a square orthogonally next to the nearest locked door and kick until it opens | a door is known to be locked ("This door is locked" from opening it or walking into it), no shop known on this level ("Closed for inventory" seen, or a shop entered), HP >= 60%, no hostile within 3 squares |
| `open_door_<dir>` / `close_door_<dir>` | open or close the door in that direction; revision 3 tries a stuck door ("The door resists!") up to 6 times and says it is stuck, not locked; a locked door is remembered, so `kick_door` is offered | a closed / open (and empty) door orthogonally next to you |
| `move_<dir>` | one step | the square is passable and holds no monster other than a pet (attacking is `fight_M`); no diagonal step into or out of an intact door (revisions 1-2: no diagonal step through any doorway); not into a boulder that would not move |

Dropped from v2: `run_<dir>`, `travel_to_downstairs`, `travel_to_other_downstairs`, `search`, `search_10`, `rest_20`,
`wait`, `look_here`, and the bare item commands (`eat`, `throw`, ... followed by `key_<letter>`).

### 5.2 Fight

| Action | What it does | Offered when |
|---|---|---|
| `fight_M<n>` | attack monster n until a stop condition (below), at most 12 blows | M<n> hostile, adjacent, no NEVER MELEE tag |
| `approach_M<n>` | walk toward monster n (up to 12 steps); stops when next to it, when it is out of sight, when another monster is in the way (it never attacks by walking), or on the standard interrupts | M<n> hostile, 2-12 squares away, not an unseen monster, no NEVER MELEE tag |
| `throw_<x>_at_M<n>` | throw missile x at monster n (one action per missile in the pack) | x is a dagger, knife, stiletto, athame, scalpel, spear, javelin, dart, shuriken or boomerang and not the wielded weapon; M<n> in line (below) |
| `fire_at_M<n>` | fire the quivered ammunition | a bow, crossbow or sling wielded, something quivered, M<n> in line |
| `zap_<x>_at_M<n>` | zap wand x at monster n (unidentified wands say "could be anything") | wand x in the pack, M<n> in line |

**In line** means a straight line (orthogonal or diagonal) within 8 squares with nothing in between: no wall,
closed door, boulder or other monster (pets and peacefuls block it too). At most the 3 nearest hostiles in line
are offered as ranged targets. A gas spore next to you is never a ranged target.

**`fight_M<n>` stop conditions** (instead of the standard interrupts): the monster dies or is no longer there; you
moved; HP < 60% of max; HP < 2 x the biggest damage taken from one blow's exchange in this fight; a new status
effect; a message with "corrode", "rust", "stuck to you", "stole"/"steals", "seduces" or "You feel"; one more
hostile next to you than when the fight started. The first blow is a plain move (peaceful check), later blows use
`F` + direction.

A non-directional wand just takes effect when zapped. A wish prompt ("For what do you wish?") is answered by rule
with "blessed +2 gray dragon scale mail".

### 5.3 Escape and emergency

| Action | What it does | Offered when |
|---|---|---|
| `flee` | step away from the hostiles within 6 squares, preferring steps toward the upstairs, never a step that brings a threat closer and never diagonally through a doorway; up to 10 steps; **stops on the upstairs** (going up is `go_up_stairs`), when no hostile is within 6, when cornered, when you are hit (revision 2), on a new status effect, or on a level change | a hostile within 3 squares |
| `engrave_elbereth` | `E`, `-` (fingers), answer "add to the current engraving?" with `n`, write `Elbereth`; then looks at the square and reports whether the engraving reads exactly "Elbereth" (revision 3: while blind it says the engraving can't be read back, and the description warns that blind letters often come out wrong) | a hostile within 6 squares that respects Elbereth, not already standing on Elbereth, not levitating, not on stairs, an altar or a fountain |
| `pray` | pray; the harness answers "Are you sure you want to pray?" with yes | the prayer rule below |
| `quaff_healing` | drink the best known healing potion | known healing potion in the pack, HP not full |

**Prayer rule** (NetHack 3.6). Prayer fixes *major trouble* when the prayer timeout is at most 200 and Luck is not
negative; the timeout starts at 300, drops by 1 per turn, and a successful prayer resets it to about 350 (sometimes
much more). Praying without trouble, or too early, angers the god or wastes the timeout. So `pray` is offered only
when there is major trouble - HP <= 5 or HP <= 1/7 of max, Weak or worse from hunger, lycanthropy, stoning,
sliming, strangling, food poisoning or illness - **and** either (a) it would be the first prayer and the turn is
> 300, or (b) the last prayer was > 1000 turns ago, or (c) death is otherwise certain: stoning, sliming,
strangling, food poisoning, illness, Fainting, or HP <= 1/7 with a hostile adjacent while you are not on the
upstairs and have no known healing potion. (The timeout allows a first prayer from about turn 100-150; 300 is kept
as a margin because (c) covers real emergencies earlier.) After a Luck-losing event the view warns "Luck may be
bad" and only (c) is offered: for 3000 turns after "You murderer!", "You hear the shrieks..." or "You feel guilty",
and for 1200 turns after a "bad luck" message. A prayer cancelled at the confirmation does not count as a prayer.

**Starving (revision 2).** When you are Weak or worse and `pray` is offered, only `pray` and eating actions are
offered.

**Elbereth** (3.6): scares most monsters while you stand on it; ignored by @ (humans and elves), minotaurs,
shopkeepers, guards and priests; erased when you melee, fire or throw while standing on it; can be engraved blind.
The action text says "attacking from it erases it".

### 5.4 Recover

| Action | What it does | Offered when |
|---|---|---|
| `rest_full` | search in place in batches of 20 turns until HP is full, at most 300 turns; stops when you are hurt or on the standard interrupts | HP not full, no hostile adjacent and no hostile within 6 squares with speed >= 3 (a floating eye or a mold does not count) - **or** you stand on Elbereth and every hostile in view respects it |

**Resting on Elbereth.** On Elbereth, `rest_full` and `search_here` are offered even with hostiles near or
adjacent (searching does not erase the engraving). `rest_full` then searches in 5-turn batches, looks at the
square after each batch (`:`, no game time), and stops when you are hurt, when the engraving no longer reads
Elbereth, when a hostile that ignores Elbereth is within 8 squares, or when you get hungrier.

### 5.5 Items

Item actions carry the inventory letter, and the description names the item: `eat_e` ("eat e - a food ration"),
`wear_g` ("wear g - a +0 banded mail"). Only sensible pairs are offered:

| Action | Offered when |
|---|---|
| `eat_food` | Hungry or worse, not Satiated, and safe food in the pack: eats the most filling safe food (v2's action) |
| `eat_<x>` | Hungry or worse: food items in the pack except tins and corpses (lichen and lizard corpses are allowed) |
| `eat_corpse_here` | not Satiated, a corpse on this square that passes the corpse rules below |
| `pick_up_all` | items on this square (all of them except statues and boulders; picking one item from a pile is not built yet) |
| `loot` | a large box, chest or ice box on this square |
| `pay` | you carry unpaid items |
| `drop_<x>` | Burdened or worse, or standing on an altar (dropping there shows whether an item is cursed): items not worn, wielded or on a hand, not gold |
| `wield_<x>` | weapons not wielded and not known to be cursed; digging tools |
| `wear_<x>` / `take_off_<x>` | armor not known to be cursed whose slot (cloak, helmet, boots, gloves, shield, shirt, body armor) is free / worn armor not known to be cursed |
| `put_on_<x>` / `remove_<x>` | rings (fewer than two worn) and amulets (none worn), not known to be cursed / worn ones; unidentified rings are marked |
| `quaff_<x>` | potions; unidentified ones not while a hostile is within 6 squares |
| `read_<x>` | scrolls and spellbooks; unidentified ones not while a hostile is within 6 squares |
| `apply_<x>` | tools other than digging and unlocking tools |
| `dip_for_excalibur` | dip the wielded long sword into the fountain you stand on, one dip per action; the description gives the odds (about 1 in 6) and the risks (water moccasins, a water nymph, a water demon, the fountain drying up). Offered when lawful, XL >= 5, a long sword (not yet Excalibur) wielded, HP >= 80%, no hostile in view, not in the Gnomish Mines (so never in Minetown, where the Watch turns hostile if a fountain dries up), and (revision 3) prayer available as a fallback: not prayed for 1000 turns (or never, after turn 300) and no bad-Luck message |

**Corpse rules** (`eat_corpse_here`). Never: cockatrice, chickatrice, Medusa, green slime, chameleon (polymorphs
you), bats (stun), violet fungus (hallucination), dogs and cats (aggravate monster), zombies and mummies (created
old), were-creatures (lycanthropy), your own race (cannibalism: human for humans, dwarf for dwarves, elf for elves;
elf corpses are fine for a human). Lichen and lizard corpses are always fine. Otherwise the corpse must have been
seen dying: unknown age or older than 50 turns is refused; 30-50 turns ("aging", you may pass out) is refused with
a hostile within 6 squares; a poisonous corpse is refused below 80% HP. Acidic corpses are allowed.

### 5.6 Done by the harness without a decision

- `#enhance` after "You feel more confident in your ... skills": advances skills until none is left to advance.
- `--More--`, "Really attack?" (no), "Are you sure you want to pray?" (yes), the wish prompt, and the prompts
  inside each action (item letters, directions, "There is ... here; eat it?", "Drink from the fountain?", ring
  hand).
- The "Closed for inventory" sign marks the level as a shop level for `kick_door`.

### 5.7 Fallback

When the game shows a question or menu that no action answers by rule (e.g. a shopkeeper's offer), the prompt shows
the question and offers the v1 answers: `key_<x>`, `dir_<dir>`, `confirm_enter`, `escape_cancel`.

## 6. Safety rules

Never offered: melee on a NEVER MELEE monster (attacking is only `fight_M`, and `move_<dir>` never steps into a
monster); attacking a peaceful (the first blow is a plain move); throwing the wielded weapon; a ranged attack on a
gas spore next to you; quaffing or reading unidentified items with a hostile within 6 squares; eating when
Satiated, eating tins, eating anything the corpse rules refuse; wearing, wielding or putting on items known to be
cursed; resting with a mobile hostile within 6 squares (except on Elbereth); `pray` outside the prayer rule;
`kick_door` on a known shop level, below 60% HP or with a hostile within 3 squares. If no action is left after an
action was blocked for failing, `search_here` is offered.

## 7. Size of the list

Typical list in v3 games: about 12-25 actions (v2: median 24, max 55); the decisions inside it are almost all real
choices. Item actions are the main growth risk and are limited to sensible pairs.

## 8. Compatibility and data

- `--harness 3` on `agent.py` and `play_cli.py new`. Each v3 game saves `harness3_rev` (now 2), so it replays as
  played; v3 also uses v2's bookkeeping at its latest revision. v1 and v2 games replay with identical prompts.
- `build_dataset.py` replays v3 games with their saved `harness3_rev`, role, race and alignment.
- Planned, not built: converting v1/v2 training games to v3 actions when the dataset is rebuilt (`throw` + `key_b`
  + `dir_e` becomes `throw_b_at_M<n>`; `eat` + `key_e` becomes `eat_e`; `fight_<dir>` becomes `fight_M<n>`; a run of
  steps that ends on an item becomes `goto_I<n>`). Decisions that do not convert would be kept out of the v3
  dataset.

## 9. Test plan

1. Unit checks for each new action on recorded game states (offer conditions, keys pressed, interrupts), including
   peaceful detection, Elbereth prompts, non-directional wands, and the prayer rule against the logged prayers.
2. Scripted player on seeds 201-205: v3 must reach at least the v2 depths.
3. Replay check: all v1 and v2 games still produce identical prompts (done for revision 1).
4. Qwen (untuned and tuned 1.0.0) on held-out seeds 201-210, v2 vs v3.
5. Then Opus relay games on v3 (lawful human Valkyries) to collect training data.

## 10. Owner's decisions

1. **No depth limit.** v3 has no harness depth limit; only the game itself limits how deep the player goes.
   `wait_for_monsters` is dropped with it.
2. **Lawful Valkyries.** Games start as lawful human Valkyries (`--role val --race hum --align law`), so
   `dip_for_excalibur` can be offered.
3. **Elbereth is kept.**

## 11. Not in v3

Sokoban puzzle solving, shopping/price identification, altar identification beyond dropping items, polymorph,
pets beyond swapping places. These can come later if games reach them.

## 12. Changes from review

### Round 1

| # | Reviewer issue | Change |
|---|---|---|
| 1 | `fight_M` stopped too late (half HP) | stop conditions in 5.2: 60% HP, 2x biggest hit, status/weapon/theft messages |
| 2 | prayer rule wrong both ways | rule in 5.3: major trouble only, timeout-based, Luck tracking |
| 3 | corpse gaps | corpse rules in 5.5, Satiated ban |
| 4 | gas spore and molds | NEVER MELEE list in section 4 (gas spore was already banned in v2; now explicit) |
| 5 | no Excalibur | `dip_for_excalibur`, `goto_F<n>`, open question 2 |
| 6 | no #enhance | done automatically (5.6) |
| 7 | Elbereth facts | 5.3 and the IGNORES ELBERETH tag |
| 8 | unknown wands/potions | `engrave_test_<x>`, non-directional wands, wish answer, quaff/read restriction, dig down |
| 9 | farlook details | re-check rules, hallucination, plain first blow |
| 10 | interrupts too noisy / missing | 3.1 rewritten; `rest_full` capped at 300 |
| 11 | no manual search | `search_here` |
| 12 | `flee` chained two decisions | stops on the upstairs; speeds shown |
| 13 | no threat tags | tags in section 4 |
| 14 | missile choice | per-missile `throw_<x>_at_M<n>`, range and blockers |
| 15 | `kick_door` | shop sign detection, HP >= 60%, `unlock_door` (note: #force is for boxes, not doors) |
| 16 | depth limit | open question 1 |

### Round 2

| # | Reviewer issue | Change |
|---|---|---|
| 1 | no way to rest on Elbereth (major) | "Resting on Elbereth" in 5.4; `rest_full` no longer blocked by far, slow or immobile monsters |
| 2 | ranged attack on an adjacent gas spore | 2+ squares rule in 5.2; yellow light added to NEVER MELEE |
| 3 | cannibalism wording | own race only; elf corpses allowed for humans |
| 4 | prayer details | "<= 1/7"; Luck values and 600-turn expiry; removed the displacement example |
| 5 | engrave-testing mechanics | full sequence in 5.5 |
| 6 | digging is multi-turn | continue/failed rules in 5.3 |
| 7 | aging corpses | "may pass out" tag |
| 8 | Sokoban upstairs | labelled second staircases; `flee` never heads for Sokoban |
| 9 | Excalibur dip risks | risk text, HP >= 80%, no hostile in view |

### Round 3 (sign-off; minor fixes applied)

| # | Reviewer issue | Change |
|---|---|---|
| 1 | yellow light is not a gas spore | removed from NEVER MELEE and the adjacent-ranged ban; EXPLODES tag reworded |
| 2 | engrave-test prompts vary | answer the prompts that appear, in any order; not levitating |
| 3 | Minetown fountains | `dip_for_excalibur` not offered in Minetown |
| 4 | re-read Elbereth more often | after every 5-turn search batch |
| 5 | `flee` wording | "the upstairs, never the Sokoban branch stairs" |

## 13. Implementation status

`harness3.py`, revision 47 (`HARNESS3_REV`). Each game saves the revision it was played with, and every change is
behind its revision, so older games replay exactly as they were played.

| Revision | Change |
|---|---|
| 1 | first build of this design |
| 2 | `flee` stops when you are hit (revision 1 compared against NLE's live status array, which changes in place, so it never noticed); Weak or worse with a safe prayer offers only `pray` and eating |
| 3 | fixes from the validation game `opus-g76` (`docs/harness-v3-validation.md`): own step-by-step walking (section 5.1) for every walk; the "unexplored exit" rule; `explore_auto` runs harness v3's code (revisions 1-2 sent it to harness v2's, by a pattern match); search spots ranked again and corridors beside unexplored rock added; locked and stuck doors; `descend` and the `goto_` stairs actions only with a known way; ITEMS IN VIEW lists statues, items a monster stands on and items with no known way yet (no `goto_` for those); boulders are never items or targets; smudged engravings are read whole; the tooled horn's "Improvise?" is answered yes; a detection map waiting for a key is closed; interrupted corpse eating goes on when nothing threatens; engraving while blind says it can't be checked; a slow monster next to you doesn't stop exploring; `dip_for_excalibur` only with prayer available; a Dlvl 2-4 note that one downstairs may lead to the Gnomish Mines |
| 4 | from `opus-g77`'s first leg: a walk checks the standard interrupts on the step that arrives too (revision 3 skipped them, so `explore_auto` over targets one step apart never stopped: a fox bit the player from 16 to 3 HP); walks no longer stop for items passed or for the pet's messages (items are listed afterwards); `explore_auto` says when its 10-stretch limit ended it; `pray` offered inside the prayer timeout (certain death otherwise) says it will probably fail |
| 5 | from `opus-g78`: stairs a walk passes are recorded where they are, not where the walk ended (it had put a Dlvl 4 downstairs, and a phantom "Sokoban" upstairs, on corridor squares); the pick-up menu is read at the column where NetHack draws it over the map (pick_up_all had silently picked nothing from small piles); a kill at range dates its corpse even with the missile lying on top; `search_here` searches in 5-turn steps and stops on the standard interrupts; `fight_M` follows a monster that steps aside (bees, ants); exploring prefers exits reachable without passing a monster; a floating eye that drops out of sight in the dark is remembered for 100 moves and never walked into; `pay` answers "Pay?"; `engrave_elbereth` is also offered with no monster near; locked doors on a shop level are not offered as exits; an item shown inside solid rock is not walked into |
| 6 | from `opus-g79`: tins are offered as food when Hungry (a tin of cockatrice meat is refused); a killed floating eye is forgotten; the #enhance menu is read at its column (no skill had ever been advanced); menus offer next/previous page and the ':' entry (look inside a bag); "Call a ... potion", item questions left over after an action, and "trouble lifting... Continue?" (yes when picking up, no when walking) are answered; on an intact Elbereth, `rest_full` and `search_here` stop for any new monster in view, damage or a smudge, but not for scared monsters next to you; a known wand of digging can be zapped down or at an adjacent wall; unworn armor and spare non-missile weapons can be dropped; unknown potions are offered in mortal danger (HP below 1/3, stoning, sliming); `pray` inside the timeout no longer hides the other choices; actions that take no game turn for a fast character (engraving) are no longer hidden as "did nothing" |
| 7 | from `opus-g80`: attacks and other actions naming per-move ids (M1, I1, F1) are never hidden as "did nothing" (a fast character's attack can take no game turn, and the hidden `fight_M1` then blocked attacks on the next monster); `approach_` is offered only when a free way exists; answered questions left on the screen are recognised from NetHack's own prompt flags, and unknown text questions ("Call a scroll ...") are closed; when engulfed, the engulfer is listed and only fighting and emergency actions are offered; in a polymorphed form, wield/wear/ring actions are not offered (nor apply and engrave without hands) and the form's HP is not a prayer trouble; Elbereth is not offered on door squares; boulders with unexplored space beyond, and item piles whose floor was never seen (stairs can hide under them; not on shop levels), are exploration targets; looking on arrival at a square whose floor is unknown finds stairs under items or picked-up gold; a boulder that would not move is listed and not offered as a step again; search spots are ranked by the blank map behind them, and spots with explored map behind them are dropped; walks keep a square away from cockatrices where they can, and remember molds, lichens and cockatrices out of view; hostiles seen in the last 20 moves but out of view are listed; a kill on a square that already held a corpse of its kind leaves that corpse's age unknown; kicking locked doors is refused only in Minetown and at shop doors marked "Closed for inventory"; rocks can be dropped |
| 8 | from `opus-g81`: corridor dead ends rank well above room walls for `search_hidden`, and NAVIGATION names unsearched dead ends when no exits are left; once a diagonal squeeze is refused for a heavy pack, walks avoid tight diagonal gaps; Elbereth is not offered on known stairs, and a misspelled one is retried once at once; monsters that use items (@, orcs, dwarves, gnomes, kobolds, hobbits, centaurs) are tagged USES ITEMS (shoot, throw potions, zap wands); being shot at with no hostile in view is reported; puddings are tagged (iron splits them); `fight_` against weak monsters (level 3 or less, not multi-attack, poisonous or exploding) goes on down to 35% HP; a tin's "Eat it?" is answered; `loot` takes everything out; a dried-up fountain is forgotten; killed monsters leave RECENTLY SEEN; squares where a trap went off are remembered (walks avoid them, item lines say so); CONDITION lists confusion, stunning, blindness and hallucination, and reading is withheld while confused or stunned; NOT OFFERED NOW says why `kick_door` or `dip_for_excalibur` is withheld; rests no longer stop on level flavour messages; a walk never steps onto a monster, and no exploration target lies under one (a walk had attacked a gas spore, which exploded) |
| 9 | from `opus-g82` (Dlvl 26, score 34,626): Medusa is never approached, attacked or zapped while you can see, and is tagged; yellow lights no longer say melee is fine; spheres tagged as exploding; zombies and mummies lose USES ITEMS; baby purple worms lose the swallow warning; tags are dropped while hallucinating; monsters that have not moved for 3+ moves are marked (asleep or waiting?) and sensed ones say so; the monster list holds 12 and keeps the dangerous ones, and RECENTLY SEEN leaves out monsters on the map; a monster that drops out of view and comes back, or one more than 15 squares away, no longer stops actions; psychic waves and "not affected" messages don't stop actions; `fight_` stops at 60% HP or below (35% against weak monsters, now up to level 5); a wielded weapon may hit a cockatrice; lizard corpses are offered while turning to stone; in major trouble prayer is offered 700 turns after the last one; no digging down on the Castle or where it made only a pit, with reasons; empty wands are marked and droppable; a wrested last charge is aimed; known downstairs coming back into view don't stop exploring; a second upstairs no longer takes the main one's label; exploration targets must have a way there, are never inside a shop, and are not all hidden by a monster in the way; diagonal doorways are learned from the game's refusal; pits are shown and walking actions wait until you climb out; failed walks are offered again after you move; `wait_turn`, `pick_up_food` and dropping harmful rings and amulets are new; `rest_full` ignores monsters that stay put; `search_here` says why it is withheld; locked boxes are not offered for looting; Elbereth is retried up to twice; corpses of kills made while blind or hallucinating get an age; long wrapped messages are read whole and not repeated; the HP lost by the last action, a mind flayer's presence and Medusa's level and the Castle below are shown |
| 10 | from `opus-g83` (Dlvl 23, score 21,709): resting or searching on Elbereth no longer stops for monsters that come back into view; melee is not offered where any warning says never melee (yellow and black lights while you can see, ochre and spotted jellies, gelatinous cubes below XL 12; blue jelly still allowed when cold resistant); Elbereth is retried automatically only with nothing next to you; being held is shown, with a drowning warning next to water; while blind, unknown scrolls and spellbooks are not offered, messages are not taken for items ("You feel here" items are), the engraving is shown as unknown, and the blank map is not read as "hidden passages"; "has not moved" only for a lone monster of its kind that is not next to you; `explore_N` follows a corridor or dark area on (up to 12 more short hops) and `explore_auto` counts short hops less; traps are never exploration targets; `unlock_box` and `unlock_door_<dir>` with a key, lock pick or credit card; `flee` is not offered against monsters that can't move; unseen-monster marks nothing attacked from for 5 moves are ignored; your intrinsic speed and slowed monsters are shown; an engulfer is shown as all around you; the Excalibur dip ignores far monsters that stay put and says it waits for a certain prayer; a door that resists closing is explained |
| 11 | the rest of `opus-g83`'s list: walking only picks up gold (NetHack's `pickup_types:$`; potions, scrolls and wands are no longer taken unasked); squares you have stood on count as floor when the map forgets them (the Rogue level, amnesia), so routes to known stairs survive; a slow monster that moves next to you stops a rest or search; `kick_door` is offered for any known locked door you can stand next to; a second kill of the same kind on a corpse pile dates the corpse on top (the newest, which is eaten first); corpse eating is withheld with a mobile hostile next to you unless Weak, and warns of NetHack's 1-in-7 rotten-food chance (passing out) with monsters near; DUNGEON MEMORY shows Luck; STATUS carries AC, Str, Dex, Con, Pw, gold and the score, and the map's two bottom status lines (which lag a turn and cut the score off) are dropped |
| 12 | from `opus-g84` (Dlvl 9, score 1,620): `fight_` goes on to 35% HP only against level 1-3 monsters that use no items (a Woodland-elf took 47 HP to 14 in one action); unpaid items can be given back (`drop_`) in a shop, `pick_up_all` in a shop warns that everything must be paid for, and shop items in view say "for sale"; "orange spellbook" and "orange potion" are not food; `rest_full` on Elbereth is withheld with a monster that shoots or throws in a straight line; a blue jelly is shown as safe to melee for a cold-resistant character and its chill doesn't stop `fight_`; a `move_` that took game time (climbing out of a pit) is never hidden as "did nothing"; more ways of falling into a pit are noticed; `explore_N` says it follows the corridor on; a misspelled Elbereth says why it wasn't retried |
| 13 | the rest of `opus-g84`'s list: `pick_up_<n>` takes one item from a pile; `force_box` (#force with the wielded weapon, warning that a plain blade can break) opens a locked box when you have no key; `pay` redraws the screen so the unpaid tags stay right; a missile that missed is remembered under its target; a walk blocked by a slow monster last seen on the way says so; remembered corpses keep a current age, and a later kill on a corpse's square no longer erases the older corpse's record |
| 14 | from `opus-g85` (Dlvl 12, score 7,847): `loot` no longer submits the take-out menu empty (the "Do what with" menu closes on one key); `pay` answers its own "Itemized billing?"; amnesia clears the harness's map memory too, and its "Who was that Maud person anyway?" is no longer taken for a question; traps found by searching are remembered (under items too) and a KNOWN TRAPS line lists those near; a walk waits up to 3 turns for a peaceful monster in the way; routes offered (descend, goto) respect boulders, and a walk blocked only by boulders says pushing them is the way; thrown missiles are remembered under the target hit or miss; a kill of an unseen monster dates its corpse; walks keep a square away from ochre jellies and gelatinous cubes; near death (HP 1/7 or less) `pray` is offered 300+ turns after the last prayer, marked as a gamble; spare weapons can be thrown at monsters you must not melee; "You see here" from squares already passed is marked as such; floor items must read "a ...", "the ..." or a number (no game messages); `donate` to an adjacent temple priest (400 gold per level: protection); "strange object" warns of mimics; the chickatrice tag says melee with a weapon is safe; an unreachable exploration target is retried after 40 moves or when it changes; a breath attack gets a warning about straight lines; a chosen `pick_up_<n>` accepts a heavy load |
| 15 | from `opus-g86` (Dlvl 7): `pray` gives the real odds from NetHack's prayer timeout (about 6 in 10 at 300 turns since the last prayer, 9 in 10 after 550) and says a failed prayer leaves you helpless for 3 turns, replacing two contradicting texts; `engrave_elbereth` says about 1 dust engraving in 4 is misspelled, and NOT OFFERED NOW explains doorways and stairs; `loot` leaves gray stones (possible loadstones) in the box; STATUS shows Burdened to Overloaded and monster speeds note your load; Overloaded withholds walking, fighting and throwing; a stone that could not be dropped is no longer offered for dropping, and a safe prayer is offered to uncurse it; werecreatures carry a LYCANTHROPY tag; rests stop when you change form; a slow monster that was killed no longer blocks walks; unidentified cloaks and helmets can be worn; `engrave_test_<l>` engraves with an unknown wand to identify it; a walk stops for food on a square only once |
| 16 | from `opus-g87` (Dlvl 7): stairs memory - the first upstairs and downstairs seen stay the main ones, a branch change forgets the old level's upstairs, every known downstairs is listed with where it leads, `descend` prefers the main dungeon's stairs once the other is known to lead to the Mines, "Sokoban" only on Dlvl 6-10; `loot` takes a box's gold and menus with gold offer `key_dollar`; a HITS HARD tag (most damage per turn) and `fight_` stops at or below it; `fight_` says when the monster moved away; NOT OFFERED NOW explains prayer at moderate HP; engrave-test results remembered per wand and shown on its zaps; a stinking cloud is aimed at a monster 3+ squares away; walks go around a newly found locked door; "Closed for inventory" recorded at the door; rust-trap water is not an archer; missiles under a corpse stay listed, slipped throws aren't recorded; `goto_I` says when the item is gone; walks stop once for a wand, ring or amulet; two-wide corridor ends count as dead ends; search spots near monsters or just interrupted are skipped; failed engravings say why |
| 17 | from `opus-g88` (Dlvl 10, killed by water moccasins from an Excalibur dip): `dip_for_excalibur` gives NetHack's own odds and costs (1 in 6 Excalibur; a failed dip rusts the sword a step; 2-6 water moccasins about 1 dip in 36, 1 in 18 once the sword can't rust further; half as often a water demon; the fountain dries up 1 dip in 7 or 4) and its results explain "A feeling of loss", a silent dip and the snakes; snakes carry a HIDES UNDER ITEMS tag, a monster that was hiding gets a line and stops `fight_`; a CROWDED line names the nearest doorway or corridor square where fewer monsters can reach you; half dead with two or more on you and no prayer, unknown potions and scrolls are offered as gambles; NOT OFFERED NOW explains Elbereth on a fountain or altar and `rest_full` near a monster that may be awake; `flee` says when every monster near is faster; `goto_I` no longer reports "a monster must have taken it" about gold or missiles picked up on arrival; results carry no `--More--`, naming prompt or prayer confirmation and a long one is cut between messages, keeping its end; a pit is remembered after the walk that fell into it; traps that went off are in KNOWN TRAPS; a shop's squares are filled in again as more of it is seen; of two exits equally near, the one facing more unexplored squares is listed; a doorway a monster stands on is named instead of "no unexplored exits left"; an exit whose way passes a monster says so, and a treasure zoo gets a line; `zap_<l>_at_self` for a wand known to be speed monster; `throw_<l>_<direction>` at a slow monster that just dropped out of sight in the dark; `wait_long` (up to 200 turns); walks don't stop for gold or missiles picked up, nor for a mold already seen; `wear_` warns when the armor isn't known to be uncursed; a skill message no longer stops `fight_`; two different missiles under one monster are both remembered |
| 18 | from `opus-g89` (Dlvl 29, score 55,944, the deepest game; `explore_1` fell through a known hole to a minotaur): no walk crosses a hole, trap door, level teleporter or magic portal, even as a last resort, and a hole you fell through is remembered on the level you left (the trap was recorded on the level you landed on); `fight_` no longer stops on "thrusts" (the stop pattern matched "rusts" inside it); a zombie's or mummy's corpse is old, never "fresh"; `dig_down` with a pick-axe; `apply_<l>_at_M<n>` aims the camera; `zap_<l>_here` for wands that need no direction (create monster, light, secret door detection, enlightenment, wishing); no `zap_<l>_down` on stairs known by position, a throne or a sink; yellow and black lights can be meleed (they explode only as their own attack); a melee miss is no longer "something out of sight is shooting"; a bear trap is shown and withholds walks; answered prompts ("Dip ... into the fountain?", "What do you want to zap?") and a bare "Things that are here:" are not results; "You kill it!" clears a slow monster from RECENTLY SEEN; `pick_up_<n>` up to 12, and the square is read again after one; incubus, succubus and umber hulk tags; HITS HARD for wargs; body armor is not offered under a cloak; NOT OFFERED NOW explains `descend`; the engrave test recognises enlightenment and closes its pages |
| 19 | from `opus-g90` (Dlvl 20, killed by a captain tagged "up to about 25 HP per turn" that did 31 and 36): HITS HARD counts a monster's full round whatever your own speed and adds half again for monsters that fight with a weapon (the captain now reads 48), and `fight_` stops on the same figure; a `fight_` begun below 60% HP goes on until it has cost another 15% of the maximum or HP reaches 1/3, instead of stopping after every swing; the engrave test knows "bullet holes" (magic missile) and no longer calls a wand silent when the game said something; tins of dog or cat meat are refused; "Some text has been burned into the floor" is not an item; a wand is marked empty by its letter, so a second wand of the same kind is not; a zap after which the monster is gone says so; wands, rings and amulets are listed beyond the 8 nearest items; a monster that stepped aside during `fight_` dates its corpse where it died; corridor dead ends searched less than 15 turns come before any room wall in `search_hidden`, and NAVIGATION lists only dead ends it would still go to; CROWDED says "within 2 squares" |
| 20 | from `opus-g91` (Dlvl 21, Medusa's level; killed on Dlvl 20 by an invisible lieutenant): a wand can be zapped at an unseen monster's mark within 3 squares, and `flee` says it rarely works against one; damage figures for about 70 more monsters (centaurs, ogres, golems, puddings, vampires, dragons, demons), so they get HITS HARD and stop `fight_` (a mountain centaur did 50 HP in one `fight_`; it now reads 55 and the fight stops after one round); `fight_` stops when a different monster takes the target's square (it went on to hit a cockatrice); a fight begun below 1/3 HP no longer stops on a swing that cost nothing; a kill no longer dates another monster's old corpse under it as fresh, and a kill while blind dates only the square fought over; "faded pall" and "coarse mantelet" are cloaks, so they can go on over body armor; `apply_<l>_at_M<n>` aims a fire or frost horn; no `dig_down` in a doorway; "You escape a pit" clears the pit line; a zap says the monster is gone only when none of that name is left in view |
| 21 | from `opus-g92` (alive on Dlvl 23 after 30 legs and 2,400 moves, score 82,724, stuck above Medusa without levitation): `sit_on_throne`, with the odds of each result (asked for in nine legs); `pick_up_<n>` up to 20; no zap at a monster with a wand shown as (0:0); tags for fire elementals (hitting one burns you), pyrolisks and Nazgul; a cockatrice corpse is not offered as a single pick-up without gloves |
| 22 | from `opus-g93` (Dlvl 7, killed while praying) and the end of `opus-g92` (Dlvl 24, score 90,275, starved after a failed prayer): once a prayer is answered in anger, `pray` is never offered again, with the reason, and the Prayer line says so (the harness offered it four times running as the only action, "works about 6 times in 10... safe now"); the odds soon after a prayer are NetHack's real ones (1 in 4 at once, 4 in 10 at 100 turns, half at 200; it said 6 in 10 for all of them); starving leaves `pray` and eating as the only actions only when prayer is safe, not when it is a gamble; a monster killed in `fight_` dates its corpse on its square even when another monster steps on it at once; a vanished throne is forgotten; the unseen-monster `flee` warning needs it adjacent. Second pass over both games' reports: no floor look while blind (it costs a turn; `feel_here` instead), a line for monsters that act unseen, status lines for lycanthropy, Weak hunger and load, nothing the game refuses while Overtaxed, `fight_` stops after a quarter of maximum HP or a were-creature's change of form, `approach_` stops 2 squares from a thief, dead ends searched 30 turns and revisited after 6 moves, gas spores no longer stop walks, the wielded dagger can be thrown, unknown potions and scrolls offered unless a hostile is on you, and a dozen smaller warnings and corrections (see the validation notes) |
| 23 | from `opus-g94` (alive on Dlvl 27 after 30 legs and 2,400 moves, score 85,527; stuck first on Medusa's shore with a ring of levitation the interface would not use, then under a boulder a giant threw onto the stairs): while a levitation item is worn, water and lava count as floor for steps, walks and exploring, with a status line, and nothing that needs the floor is offered; a cursed levitation item is a prayer trouble; the "acted last move" line no longer names what you just killed; the floor is looked at again after every action; `pull_free` for bear traps; `push_<direction>` and `zap_<wand>_<direction>` at a boulder, and a boulder on the stairs is named; `walk_<direction>`; `explore_N` is no longer refused after another target failed; a level's shops, traps and items are forgotten when the same Dlvl of another branch is entered; `dig_down` with a mattock; diagonal attacks across doors are counted; explosions are not breath; Mines' End and stairs-under-items hints; cursed rings and spellbooks, healing at full HP and `descend` under a boulder are withheld |
| 24 | from `opus-g95` (dead on Dlvl 14 at move 660, score 7,261: killed by a winged gargoyle with `pray` refused at HP 15/93). The low-HP line for prayer is now NetHack 3.6's own `critically_low_hp`: 1/5 of maximum at XP level 1-5, 1/6 at 6-13, 1/7 at 14-21, 1/8 at 22-29, with the maximum counted as at most 15 per level (the harness used 1/7 for every character since revision 1). HITS HARD figures and the fight stop come from a table built from the game's `monst.c` (all melee dice at their maximum, +8 per weapon attack, times speed over 12). `engrave_elbereth` is offered in doorways. A fight no longer ends on the word "killer". The view looks at the floor after anything is dropped or falls off. `write_<scroll>` uses a magic marker on a blank scroll for scroll types in the game's discoveries list. `dig_down` handles "You now wield". `drop_` for a pick-axe on a level with a shop. `explore_N` is not blocked after a locked door. An invisible character is drawn as `@` and its polymorph is read from the status line. DUNGEON MEMORY says when only the Mines stairs are known. New tags: HOLDS ON, your own alignment's unicorn. Smaller: thrower named in the list, cockatrice piles, acidic corpses, lizard and lichen corpses, unlabeled scrolls, the mimic warning. |
| 25 | from `opus-g96` (dead on Dlvl 27, the Castle, at move 1,388, score 57,278: put to sleep beside a xorn after leaving a safe square). Every view looks at the floor (`:` takes no game time), and the look reads the full-screen pages the game uses for a long pile. `identify_<letter>` reads a scroll of identify and ticks one item. `climb_out` repeats the step out of a pit. The Castle is recognised by its drawbridge: a status line, and `zap_<wand>_<direction>` for a wand of opening or striking in line with the raised bridge. The Quest branch, Gehennom and Fort Ludios are named in DUNGEON MEMORY, with a line on how to leave the Quest. A shop is the floor rectangle of its room without the square inside the door. A feature the look names (a throne under objects) is remembered. Another monster's trap message is not logged as a trap under you. `fight_` is offered inside any engulfer and withheld, with `approach_`, `throw_` and aimed zaps, while stunned. A refused diagonal squeeze is explained, everything unworn can be dropped, and the gap is tried again after a drop. `wait_long` stops when 1000 turns have passed since the last prayer. Smaller: the teleport question is answered, `kick_door` warns after "Closed for inventory", an amulet versus poison is identified, no `take_off_` of body armor under a cloak, `dig_down` says 15 to 30 turns, damage figures from 10 a turn for weak characters, "asleep or waiting?" not for a monster that just acted, a hit on an unseen "it" is reported. |
| 26 | from `opus-g97` (dead at move 1,096, score 47,794: turned to stone by Medusa after climbing the Castle's upstairs at full HP). `go_up_stairs` is withheld in the Castle unless the character is blind or wears reflection, and Medusa's level is recorded as the one above. An unseen-monster mark older than 5 moves with no attack from it no longer blocks `move_`, paths or walks: a walk strikes at it and re-plans. Monsters next to you are always among the 12 listed. `climb_out_<direction>` replaces `climb_out`. The look keeps a "There is ... here" line printed above an item list (a throne under a pile). Unidentified wands get `zap_<wand>_<direction>` at the raised drawbridge. Smaller: a carrot while blind, a warning on a step onto a known trap, `fight_` stopping when another monster holds you, a confused read of teleportation, piles passed on a walk, no engraving on an altar or fountain hidden by items, "trouble removing" answered no, damage figures of 10-14 only for monsters without a weapon attack. |
| 27 | from `opus-g98` (dead on Dlvl 7 at move 545, score 2,507: killed outright by a water moccasin's poison after an Excalibur dip, right after a prayer had restored full HP). The POISONOUS tag now separates monsters whose bite or sting poisons (from `monst.c`) from those whose corpse is poisonous, and gives the odds from `mhitu.c` and `attrib.c`: 1 hit in 8 poisons, 1 poisoning in 30 kills at any HP without poison resistance. `fight_` stops when a poisoning is reported. Being Weak with a safe prayer leaves only `pray` and `eat_` when no hostile is within 8 squares; otherwise every action stays. `engrave_elbereth` states the odds from `engrave.c` (each letter spoiled 1 in 4 stunned, 1 in 7 confused, 1 in 11 blind) and is withheld while hallucinating. `explore_auto` stops when a wand, ring, amulet, scroll, potion or spellbook outside a shop comes into view. Smaller: `wield_` withheld with a cursed weapon in hand, `descend` says when its stairs lead to the Mines or may, the dip's text names the three deaths, HITS HARD from a quarter of maximum HP, interrupted meals update "last ate" (`agent.py`), the `lookup` command finds capitalised names (`monster_info.py`), and the final view is printed when a leg ends (`play_cli.py`). |
| 28 | from `opus-g99` (dead on Dlvl 4 at move 116, score 451: a wererat summoned sewer rats and three of them killed it from 16/34 HP in three moves). A TOGETHER line gives what the hostile monsters beside you can do in one turn when that is a third of your HP or more. `fight_` stops after each round when HP is at or below 60% and two or more hostiles are adjacent. The were-creature tag names the summoning. `pray` says when HP is above the healing line, so that a prayer offered for lycanthropy is not taken for a heal. A zombie's or mummy's corpse reads "long dead", not "died 1000 turns ago". YOUR NOTES shows 12 notes, not 8 (`agent.py`). |
| 29 | from `opus-g100` (dead on Dlvl 29, the Castle, at move 1,664, score 74,861: a soldier's wand of lightning destroyed its ring of levitation over the moat). Medusa's level is no longer taken to be the level above the Castle: up to three ordinary levels can lie between, and Dlvl 28 was explored blindfolded for about 150 moves. The Castle's upstairs are withheld only when the level above is Medusa's or has not been visited. The poisonous-attack list is read from `monst.c` (revision 27's was wrong for the homunculus, giant beetle and others, and missed the vampire bat). Revision 28's crowded fight stop now needs HP lost in that round, and TOGETHER leaves out monsters that have stood still for 3 moves without acting. Putting on armor no longer resets "last ate" (a revision 27 slip, `agent.py`). Walks ignore a monster picking things up, attribute messages and floating over a pit. `fight_` goes on when the monster "turns to flee" but stays. In a polymorph form with hands, `put_on_`, `remove_` and `wield_` stay. A levitation item can't be taken off over water. `dig_down` is withheld in the Castle and where the game said the floor is too hard. A pit you dug counts as a pit. |
| 30 | from `opus-g101` (alive at the 30-leg limit on Dlvl 25, the Castle, score 63,992; it stood before the raised drawbridge for about 1,200 moves knowing the knock spell, with no action to cast it). `cast_<spell>` actions: the known spells are read from the game's `+` menu (no game time) with the game's own fail rate; attack spells are offered at monsters in line (`cast_<spell>_at_M<n>`), knock and force bolt at an adjacent closed door or a raised drawbridge in line (`cast_knock_<direction>`), healing on yourself, the rest without a direction. A spell that fails 100% in the current armor, or that costs more Pw than you have, is listed under NOT OFFERED NOW with the reason. `wait_long` is offered while Hungry and stops when the Elbereth under you smudges. `fight_` no longer stops for a poisoning you resist. The Castle text names knock. |
| 31 | from `opus-g101`'s last leg on revision 30 (knock lowered the drawbridge on the first cast; dead at move 2,450, score 73,002, stoned by Medusa after climbing the Castle's upstairs at 22/70 HP) | `go_up_stairs` in the Castle is withheld, with the reason, unless Medusa has been seen on another level; revision 29 offered it once the level above had been passed through, even for 3 moves. |
| 32 | from the five-game batch `opus-g102` to `opus-g106` on revision 31 (two alive at the cap with 213,650 and 107,741; dead on Dlvl 8, 26 and 2), limited to what blocked play in more than one game | `drop_<l>` for anything in the pack when no hostile is adjacent, and `drop_gold` (with the vault guard's instructions; gold pick-ups hidden while he leads you out). `put_on_<l>` for a towel or blindfold. The Castle's upstairs are judged by the water seen on the level above (Medusa's shows 300+ water squares at first sight, other levels none), not by whether Medusa was seen; free once she is dead. A recharged wand loses its "empty" mark; an unknown wand can be zapped at an adjacent closed door or boulder. Walks keep one square off water when another way exists and stop in front of a known trap that is the only way on. The engrave test answers a wand of wishing's prompt; a bugle carries a warning. |
| 33 | from `opus-g105` played on to move 3,833 on revision 32 (dead on the Quest's last level, score 339,481, crushed when its own wand of striking destroyed the lowered drawbridge it stood on): a lowered drawbridge is named in the view on any level, and striking or force bolt along a line through it is withheld while you stand on or beside it (warned otherwise); revision 32's own "(stopped: ... crosses a known trap ...)" text no longer marks the square stood on as a trap (fake trap markers followed the player in 10 of 18 legs) |

A running game can move to a newer revision: `"harness3_rev_from": {"21": 2400}` in its state file means revision 21 from its 2,401st move on; the moves before it replay at the revision they were played with. `opus-g92` was moved this way so it could use `sit_on_throne`.

### Differences from the reviewed design

| Design said | Built | Why |
|---|---|---|
| peaceful status by farlook (`;`) keypresses, re-checked after changes | NLE's screen description of each square, read at every decision | the same text as farlook, without keypresses, and never stale |
| action names repeat the monster (`fight_M1 (jackal)`); stale ids refused | `fight_M1`; the name is in the action's description | ids and actions come from the same view, so an id cannot go stale |
| `go_down` / `go_up` | `go_down_stairs` / `go_up_stairs` | kept the v1/v2 names |
| `open_door` / `close_door` when one door is adjacent | always `open_door_<dir>` / `close_door_<dir>`, orthogonal doors only | one form |
| `move_<dir>` always offered | not into a monster other than a pet, not diagonally into or out of an intact door | attacking is `fight_M`; NetHack refuses those diagonal moves |
| throw range "about 8, less for heavy items" | 8 squares for every missile; at most 3 targets offered | simpler; refine if heavy throws fall short |
| `fire_at_M` needs matching ammunition quivered | any quivered item with a bow, crossbow or sling wielded | ammunition matching not checked yet |
| `eat_<x>` for any food | only when Hungry; never tins; corpses in the pack only lichen and lizard; floor corpses through `eat_corpse_here` | corpse ages are only known for floor corpses |
| `drop_<x>` for any non-worn item | only when Burdened or on an altar | keeps the list short |
| prayer case (c): stoning, sliming, strangling, low HP with no escape | also food poisoning, illness and Fainting; "no escape" = not on the upstairs and no known healing potion | these are fatal without help too |
| Luck: per-point values, 600 turns per point | 3000 turns after murder or "You feel guilty", 1200 after a "bad luck" message | the game does not report Luck; messages are what the harness sees |
| `dip_for_excalibur` not in Minetown | not anywhere in the Gnomish Mines | Minetown is not identified separately |
| `kick_door`: no shop sign at that door | no shop known anywhere on the level | the sign's door is not tracked |

### Not built yet

`engrave_test_<x>`, `zap_digging_down` / `apply_pickaxe_down`, `unlock_door`, `cast_<spell>`, `pick_up_<x>` (one
item from a pile), converting v1/v2 games to v3 actions (section 8), and a MULTI-ATTACK list beyond common
monsters.

### Revision 34: three bundled actions (after comparing with CodeHack's skill library)

Additive only: nothing an earlier action does has changed, and revision 33 games replay under 34 without differences.

- `goto_choke_point`: offered when CROWDED names a doorway, open door or corridor square within 5 steps that fewer
  sides can attack. From revision 34 that square must be reachable without passing a monster. The walk goes on
  through hits and stops on arrival, a new status effect, a blocked way, or HP below a third.
- `fix_trouble`: names the best remedy among the actions already offered for the worst trouble (stoning, sliming,
  deadly illness, HP below a third, then stun/confusion/blindness/hallucination) and carries that action out, so every
  existing rule on the underlying action still applies. Prayer is used only when the pray action carries no
  "PROBABLY FAIL" or "A GAMBLE" warning, and for low HP only below the prayer line.
- `altar_check`: on an altar with nothing else on the square, no hostile within 6 and sight intact, drops every
  droppable item whose curse status is unknown (up to 14) and picks them all up again, then reports which are
  cursed or blessed.

## Revision 35: digging and prayer fixes from the revision 34 legs

Three deaths in the first legs on revision 34 (opus-g428, opus-g431, opus-g410) led to four changes, all guarded by
`rev >= 35` and applied in `rev35_actions`, which runs before `rev34_actions` so `fix_trouble` never names a withheld
prayer.

- `dig_down` and `zap_<wand>_down` are withheld when water, a moat, a pool or lava lies within 3 squares east-west
  and 1 north-south. That is the range the game itself checks when deciding whether a dug hole floods.
- With a hostile monster adjacent, the same actions stay offered but say that the monster follows you down.
- `pray` is withheld in Gehennom (dungeon branch 1), and the Prayer line of the dungeon memory says so.
- A wand's "empty" mark now survives a change of its curse-status words (an altar adds "uncursed"), so
  `altar_check` no longer brings an empty wand back as a zap.

## Revision 36: troll and stairs fixes from the revision 35 legs

Four changes, all guarded by `self.rev >= 36`:

- **Troll corpses.** The revive warning now covers Olog-hai corpses and is dropped once a corpse is known to be
  more than 250 turns old. A troll standing on the square of a remembered troll corpse is taken to be that corpse
  revived, and the corpse leaves the item list.
- **Resting beside a troll corpse.** `rest_full` rests one turn at a time when a troll corpse lies within 3 squares,
  so it stops as soon as the troll is back, before the first hit.
- **Stairs with a monster adjacent.** `go_up_stairs` and `go_down_stairs` warn that adjacent monsters follow.
- **`fix_trouble` and a worn blindfold.** Blind only because of a worn blindfold or towel: the remedy is `remove_`.

Not changed: a failed prayer answered "You feel that <god> is displeased" really does anger the god in NetHack 3.6
(anger +1, Luck -3), so the harness's ANGRY line is right.

## Revision 37: stairs and fix_trouble fixes from the revision 36 legs

- **Arrival off the stairs.** Coming down stairs recorded the square you stood on as the level's upstairs. If
  something teleported you as you arrived (a quantum mechanic's hit), that square was wrong: `go_up_stairs` was
  offered there and `engrave_elbereth` refused. Now nothing is recorded when the arrival messages show a teleport,
  and upstairs already known on the level stay the main ones (`Session._arrive_up` in `agent.py`).
- **`fix_trouble` and a worn blindfold.** Revision 36 made it take the blindfold off; that is dangerous on Medusa's
  level. A worn blindfold or towel is now not a trouble at all.
- **`fix_trouble` and hunger.** Weak from hunger with a prayer that should work: it prays.

## Revision 38: wishes

A wish prompt was always answered with "blessed +2 gray dragon scale mail". opus-g109 recharged a wand of wishing
while already wearing one, and the second wish was wasted on a duplicate. `H3.wish_text` now answers with the first
of these the character does not have: gray dragon scale mail (or a cloak of magic resistance counts as having it),
an amulet of reflection (a shield of reflection or silver dragon scale mail counts), +2 speed boots, an amulet of
life saving (skipped while another amulet is worn), then 2 blessed scrolls of charging. The order follows the
wishes of expert human Valkyries in the NAO top-10 recordings.

## Revision 39: the Castle pattern

Five characters died to a minotaur at the Castle (opus-g438, g401, g414, g109, and g432 indirectly); three of
them dug their way into its maze. Four changes:

- **Wishes are remembered.** `wish_text` keeps the list of what it has asked for, so an unidentified wished item
  (the amulet of reflection arrives as "a spherical amulet") is not asked for twice.
- **Digging below Medusa warns.** In the main dungeon at or below Medusa's level (or Dlvl 21 when she is not yet
  known), `dig_down` and zap-down say that a hole can land in the Castle's maze, where nothing teleports or digs.
- **UNDER STRENGTH line.** From Dlvl 10, when max HP or experience level is well below the expert human medians
  for the depth (107 HP / XL 11 at Dlvl 10, 131 / 13 at Dlvl 20, 128 / 13 at the Castle), the view says so with
  both sets of numbers.
- **Minotaur next to you.** `fight_M<n>` on an adjacent minotaur says not to swing and names the prayer, stairs
  or wands offered, unless AC is -15 or better with 150+ HP.

## Revision 40: teleport control

With teleport control the game asks "Where do you want to be teleported?" and the harness left the question open,
so the next actions moved its cursor (opus-g111, moves 2330-2341). `aim_teleport` now answers it: the downstairs
of the level, or the upstairs when HP is under half; with neither known the teleport is cancelled. A level
teleport's "To what level" question is answered with the current level, so the character stays.

## Revision 41: approach stops short of other hostiles

`approach_M<n>` no longer takes a step that would put the character next to a hostile other than its target; it
stops and says which monster. It also refuses to walk toward a target that has four or more other hostiles within
4 squares of it. Ogres, giants, trolls, demons, vampires and liches carry a MAY ZAP WANDS tag, since
their listed damage covers melee only. opus-g111 died at full HP in a throne-room doorway to an ogre king's wand
of sleep; opus-g413 died to an ogre king's wand of death.

## Revision 42: the crowd rule counts awake monsters only

From fable-g112, where revision 41's crowd rule refused walks to sleeping monsters and to a lone awake one near a
sleeping court, and each refusal used up a move.

- `approach_` is refused only when two or more other hostiles within 4 squares of the target are awake (have moved,
  or were first seen, in the last 3 moves). Sleeping ones no longer count, for this rule or for the stop before a
  step beside a second hostile.
- `approach_` is not offered at all when it would be refused.
- Stillness is recorded per square, so several monsters of one name each get their own "has not moved for N moves".
  Before, one record was shared by every monster of a name and a sleeping court was never shown as asleep.
- A monster seen for the first time counts as awake for its first 3 moves in view.
- A square keeps its count for 20 moves after the monster was last seen there.

## Revision 43: the stillness count restarts when a monster leaves

Revision 42 kept a square's count for 20 moves, so in fable-g112 a unicorn pacing between squares was shown as "has
not moved". From revision 43 the count restarts when the monster was not seen on that square on the previous move.

This was first written into revision 42 itself, after fable-g112 had played moves 800 to 1600 on it. That changed
which actions those moves offered, and the game could no longer be replayed (`approach_M1` missing). A revision's
behaviour must not change once a game has played moves on it.

## Revision 44: a monster seen with a wand is tagged

From haiku-g117, killed by a quasit's wand of lightning while resting on Elbereth. The messages had said "The quasit
picks up a wand", but revision 41's MAY ZAP WANDS tag goes by monster type and a quasit is not one of them.

- A monster whose name appears in a "picks up ... wand" or "zaps ... wand" message is remembered for that level and
  tagged HAS A WAND, with the note that Elbereth does not stop a ray.
- The record is by name, so every monster of that name on the level carries the tag.

## Revision 45: under strength from Dlvl 5, and the stairs down held back

Nine of ten Haiku 5.5 games (haiku-g114 to g123) died on Dlvl 6 to 12 at XL 3 to 8, and the fine-tuned Qwen dies the
same way. The revision 39 line started at Dlvl 10, after they were already too deep.

- The UNDER STRENGTH line now also covers Dlvl 5 to 9. Floors (max HP, XL): Dlvl 5: 40, 5; Dlvl 6: 48, 6; Dlvl 7:
  55, 6; Dlvl 8: 62, 7; Dlvl 9: 70, 8. They sit between the 10th and 25th percentile of expert Valkyries on first
  reaching each depth (430 to 500 sessions per depth in the NAO top-10 recordings); the line quotes the 25th
  percentile. Those sessions include returns to a level, so the medians are too high to use as floors.
- When the character would be under strength one level down, `descend` and `go_down_stairs` are withheld while the
  level still has an exploration target, no hostile is in view and the character is not Hungry or worse. The reason
  is given under NOT OFFERED NOW. With a hostile in view the stairs stay, as an escape.
- Otherwise those two actions, and `dig_down` and `zap_<wand>_down`, carry an UNDER STRENGTH note with the numbers.
- `goto_downstairs` is untouched: standing on the stairs is the safe place to fight from.
- Main dungeon only, and not while polymorphed.
- Not covered: a level that is fully explored. The stairs come back there, with the note, since waiting on an empty
  level gains nothing.

## Revision 46: the Castle moat (stuck boulders expire, the drawbridge passtune)

From fable-g113, which stood outside the Castle moat for about 1,180 moves and never got in.

- A boulder that would not move is now closed only in the direction that failed, and only for 40 moves
  (`STUCK_MOVES`). Before, the square was closed for good from every side, so a boulder a monster had blocked once
  could never be pushed again, and a fresh boulder pushed onto that square inherited the flag. The record is also
  dropped as soon as the square no longer holds a boulder. `push_<direction>` says when and which way it failed.
- Squares closed because an item is drawn inside solid rock stay closed, as before.
- A game switched to this revision keeps its old stuck boulders closed for 40 more moves, since their direction
  was never recorded.
- `play_passtune_<letter>`: with a flute, horn, harp or bugle, at the Castle, within one square of the raised
  drawbridge's portcullis or of the moat square it spans. Each call plays one 5-note tune and costs one move. The
  harness keeps the gear and tumbler counts and plays a tune consistent with all of them (NetHack's own counting
  rule, from music.c), so the player does not solve the puzzle. Once the bridge is down the action goes away, as
  the same tune would raise it again.
- The plain `apply_<letter>` still improvises, which is what rouses the garrison with a bugle; its warning stays.
- The Castle text names both routes: the passtune, and a boulder in the moat square in front of the bridge
  followed by striking or force bolt.
- `zap_`/`cast_` "at the raised drawbridge" is no longer offered when a boulder stands in that line.
- Not covered: stairs still give no warning of a monster left waiting on the level they lead to.


## Revision 47: the endgame in Gehennom

From fable-g147, which dug to Dlvl 48 (the bottom of Gehennom) by move 3,280 and then held an Elbereth square there
for about 4,300 moves, judging that nothing more could be done without the invocation items.

- In Gehennom the view carries an ENDGAME line: which of the Bell of Opening, the Candelabrum and the Book of the
  Dead the pack still lacks (unidentified, they show as a silver bell and a papyrus spellbook), and where each one
  is: the Quest portal on Dlvl 11-16 (with the character's XL against the leader's 14), Vlad's Tower stairs about
  8-12 levels below the top of Gehennom (worked out from the Valley's depth), and the Wizard's Tower above the
  bottom. With all three it gives the invocation steps instead.
- A NO PROGRESS line follows once the character has spent 150 moves (`STALL_MOVES`) on one Gehennom level while
  items are missing. It counts from arrival, or from the switch for a game moved onto this revision.
- No action is added or withheld; the lines are advice only.
- The leg prompt's Gehennom paragraph now says the vibrating square is on the bottom level (it said the level
  above), and that holding a square in Gehennom is not progress.
