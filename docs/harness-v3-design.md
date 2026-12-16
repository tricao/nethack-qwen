# Harness v3: action design

Status: approved by the owner (decisions in section 10). Implementation: `harness3.py`, revision 1 (section 13). Applies to `agent.py` / `play_cli.py`, behind `--harness 3`.
Changes from earlier drafts are listed in section 12.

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
- HP drops (except inside `fight_M<n>`, which has its own thresholds, section 5.2);
- a hunger status change, a new status effect (Stun, Conf, Blind, Hallu, Burdened or worse), a level change;
- a message that is not on the routine list (routine: "You hear ...", "You swap places with ...", "You see here
  <item already known>", door/footstep noises). Any "You feel ..." message is never routine;
- stepping on an item **not seen before** or on a trap;
- any question or menu the harness does not answer by rule (section 5.7).

## 4. What the model sees (additions)

Actions name things, so the view lists them with short ids for this decision:

```
MONSTERS IN VIEW:
  M1 jackal          2 east            adjacent: no  in line: yes  hostile  speed 12 (you 12)
  M2 floating eye    3 north, 1 west   adjacent: no  in line: no   hostile  speed 1   NEVER MELEE (paralysis)
  M3 nymph           4 west            adjacent: no  in line: yes  hostile  speed 12  STEALS items: kill fast or Elbereth
  M4 little dog      1 south           adjacent: yes                tame
ITEMS IN VIEW:
  I1 ) 2 daggers      4 east (12 steps)
FEATURES IN VIEW:
  F1 { fountain       6 west (8 steps)
ON THIS SQUARE: a jackal corpse (fresh: killed 2 turns ago)
ENGRAVING HERE: Elbereth (you are standing on it; attacking from here erases it)
```

- **Peaceful / hostile / tame** comes from the game: the harness farlooks (`;`, move the cursor to the monster, `.`;
  no game time) each monster when first seen and re-checks after anything that can change it (you attacked it,
  read/quaff/pray, it was hit by your missile, a level change). While hallucinating, status is shown as `unknown`;
  remembered or invisible-monster markers (`I`) are `unknown`. `fight_M` still makes the first blow a plain move
  (as v2 does), so a stale status cannot attack a peaceful: the game's "Really attack?" is answered no.
- **Speed** is shown next to yours so the model can judge whether running away works.
- **Threat tags** (one phrase each) from a fixed table: NEVER MELEE (floating eye, gas spore - explodes 4d6 over the
  3x3 around it when killed, cockatrice,
  chickatrice, green/yellow/red mold, spotted jelly, brown mold and blue jelly unless cold resistant), STEALS
  (nymphs, leprechauns: gold), EXPLODES (gas spore: when killed; yellow light: "blinds you if it reaches you - kill it at range or before it
  acts", melee is allowed), PASSIVE (acid blob corrodes weapon),
  POISONOUS (bite/sting Str loss), FAST (speed > yours), MULTI-ATTACK (3+ attacks: jaguar, rothe, owlbear, soldier
  ant...), IGNORES ELBERETH (@ humans and elves, minotaurs, shopkeepers, guards, priests).
- **Corpse age**: the harness records the turn it saw each monster die. Shown as fresh (< 30 turns), aging (30-50: "may
  be rotten - you can pass out; not with hostiles near"), old (> 50) or unknown (not seen dying). Lichen and lizard corpses never rot and are shown as "never rots".
- **Floor items** are shown on arrival (no `look_here` needed). **Features** (fountain, altar, sink, throne) get ids.
- Ids are positional per decision (M1 = nearest). The action text repeats the name (`fight_M1 (jackal)`); the
  harness refuses an action whose id no longer matches the named monster.
- **Prayer line** stays as in v2: "Prayer: last prayed N turns ago / not used yet", plus "Luck may be bad" after a
  Luck-losing event (section 5.3).

## 5. The action set

Each action is offered only when its condition holds. Every multi-step action uses the standard interrupts.

### 5.1 Explore and travel

| Action | What it does | Offered when |
|---|---|---|
| `explore_auto` | walk to unexplored exits one after another | unexplored exits exist |
| `explore_<n>` | walk to unexplored exit n (listed in NAVIGATION) | listed |
| `goto_I<n>` | walk to item n and stop on it | item visible and reachable |
| `goto_F<n>` | walk to feature n (fountain, altar, sink, throne) and stop on it | feature known and reachable |
| `goto_downstairs` / `goto_upstairs` | walk to the known stairs and stop on them; on branch levels the second staircase is a separate action with the branch named (`goto_downstairs_2 (Gnomish Mines)`, `goto_upstairs_2 (Sokoban)`) | stairs known |
| `descend` | `goto_downstairs`, then go down | stairs known, HP >= 60% |
| `go_down` / `go_up` | take the stairs you stand on | standing on them |
| `search_hidden` | walk to the best unsearched spot (dead end, else wall facing unexplored rock) and search 15 turns | downstairs not known and few exits left |
| `search_here` | search 15 turns where you stand | no hostile adjacent, or standing on Elbereth (see 5.4) |
| `kick_door` | walk to the nearest locked door and kick until open | locked door known, no shop sign at it ("Closed for inventory" engraving, shopkeeper seen behind it), HP >= 60%, no unlocking tool |
| `unlock_door` | walk to the nearest locked door and apply the unlocking tool (key, lock pick, credit card) until it opens | locked door known, unlocking tool in pack |
| `open_door`, `close_door` | the one adjacent door (or `_<dir>` when several) | door adjacent |
| `move_<dir>` | one step | always (exact positioning: doorways, lining up a throw) |

Dropped: `run_<dir>` (covered by explore/goto), `travel_to_other_downstairs` (becomes `goto_downstairs_2` on branch
levels), `search`, `search_10` (covered by `search_here`, `search_hidden`, `wait_for_monsters`).

### 5.2 Fight

| Action | What it does | Offered when |
|---|---|---|
| `fight_M<n>` | attack monster n until a stop condition (below) | M<n> not peaceful/tame, adjacent, no NEVER MELEE tag |
| `approach_M<n>` | walk toward monster n; stop when adjacent | M<n> not peaceful/tame, not adjacent, reachable |
| `throw_<x>_at_M<n>` | throw missile x (one entry per missile kind) at monster n | M<n> not peaceful/tame, in a straight line, within range (about 8 squares, less for heavy items), no pet, peaceful or boulder in between; for a gas spore only when it is 2+ squares away (applies to `fire_` and `zap_` too) |
| `fire_at_M<n>` | fire quivered ammunition from the wielded launcher | launcher wielded, matching ammo quivered, same line conditions |
| `zap_<x>_at_M<n>` | zap wand x at monster n | wand in pack, M<n> in line |

**`fight_M<n>` stop conditions** (replace "HP drops" from 3.1): the monster dies or moves away; HP < 60% of max; HP
< 2 x the most damage taken in one turn during this fight; another hostile becomes adjacent; a new status effect;
a weapon or theft message ("corrodes", "rusts", "stuck to you", "stole", "seduces you"); any "You feel ..." message.
The first blow is a plain move (peaceful check), later blows use `F` + direction.

Missiles: daggers, knives, spears, javelins, darts, shuriken, boomerangs, and (with a launcher only) arrows, bolts,
sling stones. Never the wielded weapon, never the last melee weapon, never arrows or bolts by hand.

Unidentified wands: `zap_<x>_at_M<n>` is offered only at a hostile monster in line. A non-directional wand (no
direction prompt appears) just takes effect. A wish prompt ("For what do you wish?") is answered by rule with a
fixed wish: "blessed +2 gray dragon scale mail".

### 5.3 Escape and emergency

| Action | What it does | Offered when |
|---|---|---|
| `flee` | move away from the threat along the path that maximises distance, toward the upstairs (never the Sokoban branch stairs) if reachable without passing a hostile; **stops on the upstairs** (going up is `go_up`) | a hostile within 3 squares |
| `engrave_elbereth` | `E`, `-` (fingers), answer "add to the current engraving?" with `n`, type `Elbereth`, Enter | not levitating, not on stairs/altar/fountain/water, at least one near hostile that respects Elbereth |
| `pray` | pray; the harness answers the confirmation | see the rule below |
| `quaff_healing` | drink the best known healing potion | known healing potion in pack |
| `zap_digging_down` / `apply_pickaxe_down` | dig a hole and fall to the next level | digging tool or known wand of digging, not in a shop, not on stairs/altar |

Digging with a pick-axe takes several turns; an interrupt ("You stop digging") ends the action, and
`apply_pickaxe_down` offered again continues the same hole. A failure message (undiggable floor: Sokoban, some
special levels) is reported and the action is not offered again on that level.

**Prayer rule** (NetHack 3.6). Prayer fixes *major trouble* when the prayer timeout is at most 200 and Luck is not
negative; the timeout starts at 300, drops by 1 per turn, and a successful prayer resets it to about 350 (sometimes
much more). Praying without trouble, or too early, angers the god or wastes the timeout. So `pray` is offered only
when there is major trouble - HP <= 5 or HP <= 1/7 of max, Weak or worse from hunger, food poisoning, illness,
stoning, sliming, strangling, lycanthropy - **and** either (a) it would be the first prayer and the turn is > 300,
or (b) the last prayer was > 1000 turns ago, or (c) death is otherwise certain (stoning, sliming, strangling, or
HP <= 1/7 with a hostile adjacent and no other escape). (The timeout allows a first prayer from about turn 100-150;
300 is kept as a margin because (c) covers real emergencies earlier.) After a Luck-losing event (killing a peaceful
-5, murdering an always-peaceful @ -2, breaking a mirror -2) the view warns "Luck may be bad" and only (c) is
offered; the warning expires after 600 turns per point lost (Luck recovers by 1 every 600 turns without a
luckstone).

**Elbereth** (3.6): scares most monsters while you stand on it; ignored by @ (humans and elves), minotaurs,
shopkeepers, guards and priests; erased when you melee, fire or throw while standing on it; can be engraved blind.
The action text says "attacking from here erases it".

### 5.4 Recover and wait

| Action | What it does | Offered when |
|---|---|---|
| `rest_full` | search in place until HP is full, at most 300 turns | HP not full, and no hostile within 6 squares that can move toward you (a floating eye or a mold far away does not count) - **or** you stand on Elbereth and every hostile in view respects it |

**Resting on Elbereth.** When the view shows "ENGRAVING HERE: Elbereth" and every hostile in view respects it,
`rest_full` and `search_here` are offered even with hostiles in view or adjacent (searching does not erase the
engraving). They stop when HP drops, when the engraving changes (the harness re-reads it with `:`, no game time,
after every 5-turn search batch), or when a hostile that ignores Elbereth comes into view.

### 5.5 Items

Item actions name the item: `eat_e (food ration)`, `wear_g (banded mail)`. Only sensible pairs are offered:

| Action | Items offered |
|---|---|
| `eat_<x>` | see the corpse rules below; **no eating at all when Satiated** (choking) |
| `pick_up_<x>` / `pick_up_all` | items on this square |
| `drop_<x>` | non-worn, non-wielded items |
| `wield_<x>` | weapons and digging tools not wielded |
| `wear_<x>` / `take_off_<x>` | armor whose slot is free / worn armor |
| `put_on_<x>` / `remove_<x>` | rings and amulets |
| `quaff_<x>` | potions; **unidentified ones not offered while a hostile is within 6 squares** |
| `read_<x>` | scrolls and spellbooks; same restriction for unidentified ones |
| `apply_<x>` | tools (horn, whistle, mirror, ...); digging and unlocking are separate actions |
| `engrave_test_<x>` | engrave-identify an unidentified wand: if the square has no engraving, first write `x` in the dust with fingers (wands of cancellation, teleportation and make invisible only show a result by changing an existing engraving); then `E`, the wand, and answer the prompts that actually appear, in whatever order: "add to the current engraving?" with `n` only when asked (fire, lightning and digging say "you will overwrite it" instead; a vanished engraving asks nothing), an enlightenment menu is dismissed, then write `Elbereth` (a free burned, permanent Elbereth from fire or lightning). The result text names the wand when the message identifies it. Tag: "lightning blinds you". Not when a hostile is adjacent, not levitating, not on stairs/altar/fountain. A non-directional wand fires when engraved with (create monster; wishing uses the wish rule) |
| `dip_for_excalibur` | dip the wielded long sword into the fountain you stand on (one dip per action; Excalibur about 1 dip in 6). Action text: "risk: water moccasins, a water nymph (steals), a water demon (dangerous), or the fountain dries up - only at high HP with no hostiles near" | lawful, XL >= 5, long sword wielded, no Excalibur yet, HP >= 80%, no hostile in view, not in Minetown (the Watch turns hostile if a fountain dries up) |
| `loot` | box or chest on this square |
| `pay` | in a shop with unpaid items |
| `cast_<spell>` | known spells with enough power |

`eat_food` stays as the shortcut "eat the best safe food in the pack".

**Corpse rules.** Offered only when Not Satiated and the corpse is fresh (seen dying < 50 turns ago), or a lichen or
lizard corpse. Never offered: unknown age; zombie and mummy corpses (created old); cockatrice, chickatrice, Medusa,
green slime; cannibalism (corpses of your own race: human for humans, dwarf for dwarves; plus all were-creatures
and human @ monsters; elf corpses are fine for a human and give sleep resistance);
dogs and cats (aggravate monster); chameleon (polymorph); bats (stun); violet fungus (hallucination). Acidic corpses
are allowed. Poisonous corpses (kobolds, soldier ants, ...) are offered only with poison resistance or HP >= 80%
and are tagged "poisonous: may lose Str".

### 5.6 Done by the harness without a decision

- `#enhance` whenever "You feel more confident in your weapon skills" appears (advances every skill that can be).
- `--More--` and routine yes/no prompts as today.

### 5.7 Fallback

`key_<x>`, `dir_<dir>`, `confirm_enter`, `escape_cancel` are offered only when the game shows a question or menu that
the harness does not answer by rule (e.g. a shopkeeper's offer). Answered by rule: "Really attack?" -> no; "Are you
sure you want to pray?" -> yes; the Elbereth and wish prompts above; "There is <x> here; eat it?" as chosen by the
action.

## 6. Safety rules

Never offered: melee on any NEVER MELEE monster (section 4; the floating eye ban lifts while you are blind);
attacking a peaceful or tame monster; throwing the wielded or last melee weapon; zapping an unidentified wand except
at a hostile; quaffing/reading unidentified items with a hostile within 6 squares; eating anything in the corpse
rules' never list, or when Satiated; resting with a hostile nearby (except on Elbereth, 5.4); `pray` outside the
prayer rule; ranged attacks on a gas spore next to you. If the rules
would leave no way to act, they give way.

## 7. Size of the list

Estimated typical list: 12-25 actions (today median 24, max 55); the decisions inside it are almost all real choices.
Item actions are the main growth risk and are limited to sensible pairs.

## 8. Compatibility and data

- `--harness 3`, with the same revision tracking as v2 (`harness_rev`, `harness_rev_from`), so every old game
  replays exactly.
- v1/v2 training games can be partly converted when the dataset is rebuilt: `throw` + `key_b` + `dir_e` becomes
  `throw_b_at_M<n>`; `eat` + `key_e` becomes `eat_e`; `fight_<dir>` becomes `fight_M<n>`; a run of steps that ends
  on an item becomes `goto_I<n>`. Decisions that do not convert are kept out of the v3 dataset.

## 9. Test plan

1. Unit checks for each new action on recorded game states (offer conditions, keys pressed, interrupts), including
   farlook parsing, Elbereth prompts, non-directional wands, and the prayer rule against the logged prayers.
2. Scripted player on seeds 201-205: v3 must reach at least the v2 depths.
3. Replay check: all v1 and v2 games still produce identical prompts.
4. Qwen (untuned and tuned 1.0.0) on held-out seeds 201-210, v2 vs v3.
5. Then Opus relay games on v3 to collect training data.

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

## 13. Implementation status (revision 1)

`harness3.py`, used by `agent.py` and `play_cli.py` with `--harness 3`; each game saves `harness3_rev` so it replays
as played. v1 and v2 games replay with identical prompts.

Built: the MONSTERS / ITEMS / FEATURES / ON THIS SQUARE / ENGRAVING sections, the prayer and Luck lines, the
standard interrupts, `explore_auto`, `explore_<n>`, `goto_I/F`, `goto_downstairs(_2)`, `goto_upstairs(_2)`,
`descend`, `search_hidden` (own dead-end detection), `search_here`, `kick_door`, `open_door_`/`close_door_`,
`move_<dir>`, `fight_M`, `approach_M`, `throw_<x>_at_M`, `fire_at_M`, `zap_<x>_at_M`, `flee`, `engrave_elbereth`,
`pray`, `quaff_healing`, `rest_full` (also on Elbereth), `eat_food`, `eat_<x>`, `eat_corpse_here` (corpse-age
rules), `pick_up_all`, `loot`, `pay`, `drop_`, `wield_`, `wear_`, `take_off_`, `put_on_`, `remove_`, `quaff_`,
`read_`, `apply_`, `dip_for_excalibur`, automatic #enhance and the wish answer.

Deferred to a later revision: `engrave_test_<x>`, `zap_digging_down` / `apply_pickaxe_down`, `unlock_door`,
`cast_<spell>`, `pick_up_<x>` for one item of a pile, the hand-written MULTI-ATTACK list beyond common monsters.
