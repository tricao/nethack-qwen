# Harness v3 validation games

## opus-g76 (revision 2)

Lawful human Valkyrie, seed 76, played by Opus in 7 relay legs of up to 80 moves. Died on Dlvl 6 (the Oracle level)
at turn 3394, move 533, score 952: a water demon from the third Excalibur dip zapped lightning; blinded, the player's
Elbereth failed and prayer had been used 560 turns earlier. Each leg reported the interface problems it hit.

What worked: monster ids with peaceful/hostile/tame from the game, `fight_M`, Elbereth plus `rest_full` (saved the
character at least five times), prayer for hunger, eating a floating eye for telepathy. `move_<dir>` was still 26% of
the moves (139 of 533): exploring and walking around monsters did not work well enough.

### Problems reported, and what revision 3 does about them

| Leg / move | Problem | Revision 3 |
|---|---|---|
| 2: 92-115; 3: 202-233 | "No unexplored exits left" while a dark corridor was unseen; exploring circled corridors already walked | Walking is step by step, so every square walked is recorded (travel's guessed paths marked the wrong squares); new "unexplored exit" rule (design 5.1) |
| 2: 111; 4: 282-285; 5: 321-361; 6: 448-454 | `search_hidden` picked far, repeated or poor spots (bends that are not dead ends); hidden passages were found by searching by hand | Spots re-ranked: nearest reachable first, dead ends favoured, bends excluded, corridors beside unexplored rock added, the sticky target dropped |
| 3: 161-176; 4: 248-265 | `goto` and `explore` stopped at every step next to a floating eye or mold, or routed through a doorway a monster stood in | Paths go around monsters; a monster slower than speed 3 next to you no longer stops a walk or hides `explore_auto` |
| 1: 77; 6: 418 | Diagonal step out of an intact doorway refused | Own walking knows every door seen, also ones first seen during the walk; doorless doorways allow diagonal steps (they do in NetHack). Found while testing: `explore_auto` had always run harness v2's code |
| 6: 406-408 | After a boulder would not move, no `move_<dir>` was left | The rule above (the square in a doorway was doorless); boulders that would not move are remembered and walked around |
| 1: 65-69 | `descend` failed silently when a shopkeeper blocked the door | Walks say why they stop ("the peaceful shopkeeper ... is in the way") |
| 2: 120; 5: 383 | Locked doors only kickable after `explore` bumped them; "The door resists!" | "This door is locked" from opening or walking into a door makes it kickable; a stuck door is tried up to 6 times and called stuck |
| 2: 136-140; 4: 306; 5: 395-399 | Statues looked like monsters; thrown darts, items under monsters and a corpse missing from ITEMS | Statues listed as items (never picked up); items a monster stands on remembered and listed; 8 items instead of 6 |
| 4: 254 | Gold detection's map waited for a key; detected gold not listed | Escape after reading, drinking or applying; items with no known way are listed without `goto_` |
| 4: 304-305 | A smudged engraving appeared as an item | The engraving is read whole before the line is split |
| 4: 269; 7: 530-532 | The tooled horn asked "Improvise?"; my briefing told the player to answer n (wrong: only y scares) | Answered y by the harness |
| 7: 485 | Eating a corpse stopped after "tastes terrible" | Goes on eating, up to 3 times, when no hostile is within 6 squares |
| 6: 442 | `search_here` said 15 turns when 4 ran | Reports the turns that really passed |
| 7: 533 | `engrave_elbereth` while blind: "(engraving failed)" | Says it can't be read back; the description warns blind letters often come out wrong |
| 7: 528-533 | Excalibur dips with prayer used 560 turns earlier; a water demon killed the character | `dip_for_excalibur` only while prayer is available |
| 1: 13-14 | The first downstairs found on Dlvl 2 led to the Gnomish Mines | DUNGEON MEMORY notes that on Dlvl 2-4 one downstairs may lead to the Mines (they can't be told apart before going down) |

Not changed: shop items show no price in ITEMS IN VIEW (the price shows when you stand on them); the status line's
`T:` can lag the STATUS turn by a few turns (NetHack updates the bottom line lazily); a floating eye that seemed to
keep pace (leg 5) could not be explained from the log; long notes are cut at 200 characters by design; the `$`
character in notes is the shell's, not the harness's.

### Checks before the next game

- A scripted player (fixed rules, not a good player) on held-out seeds 201-208, 250 decisions each: revision 3
  reached deeper than revision 2 on 5 of 8 seeds (deepest levels 5, 4, 8, 3, 7, 4, 12, 3 against 1, 5, 2, 5, 2, 9, 2,
  5); revision 2 stalled on Dlvl 1-2 on four seeds.
- `opus-g76` (revision 2) and `opus-g75` (harness v2) replay with identical screens and actions at every move.
- Revision 3 games replay with identical prompts (two scripted games, 101 and 200 moves).

## opus-g77 (revision 3), first leg

Lawful human Valkyrie, seed 77. After 80 moves: Dlvl 4, XL 2, alive. The leg found a serious revision 3 bug:

| Move | Problem | Revision 4 |
|---|---|---|
| 57 | `explore_auto` kept walking while a fox bit six times (HP 16 to 3) | The walk skipped its interrupt checks on the step that reached each target; with targets one step apart it never checked. Now checked on arrival too |
| 57-58 | `pray` offered 600 turns after the last prayer | By design (offered when death is otherwise likely), but the description now says it will probably fail |
| 40, 64, 10 | Walks stopped for items passed and for the pet's messages | No longer; items are listed afterwards |
| 7-29 | `explore_auto` ended after 10 stretches without saying why | Says so |
| 30 | "The kobold hits!" with no monster shown | Not reproduced; left open |
| 49, 66 | Killed fox and coyote left no corpse in ITEMS | Small monsters often leave no corpse; not a bug |

`opus-g77` stays saved on revision 3; the next validation game runs on revision 4. Scripted player on seeds 201-208:
deepest levels 6, 5, 7, 4, 6, 7, 8, 5 with revision 4. `opus-g77` and `opus-g76` replay identically.

## opus-g78 (revision 4)

Lawful human Valkyrie, seed 78, 8 legs. Died on Dlvl 6 (the Oracle level) at turn 4,363, move 624, XL 6,
score 1,954: a killer bee's poison (the 1-in-30 instant death without poison resistance). The revision 3
walk-interrupt bug did not recur. Problems reported, most serious first (none fixed yet; they go into revision 5):

| Move | Problem |
|---|---|
| 278, 296-299, 395 | Stairs hidden under an item were recorded where the walk ended, not where they were: `go_down_stairs` and `goto_downstairs_2` offered on a corridor square with no stairs |
| 462-477, 516-519 | `pick_up_all` silently did nothing on some 2+ item piles (lost an elven mithril-coat and a cram ration); it worked on others (605, 619) |
| 405, 447, 523 | Floating eye corpses never eatable: pack corpses only get `eat_` when Hungry, and range kills show "age unknown" |
| 443 | `search_here` kept searching while a hostile walked up, until it hit three times |
| 381-389, 467-475, 594-620 | `goto_`/`explore_N` kept choosing a route blocked by a monster, or walked away from the target |
| 584-587 | A floating eye in a dark room vanished from MONSTERS; `goto_I` to the item under it could walk into it |
| 621-624 | `fight_M1` stopped after every attack on a killer bee |
| 241-262 | No `goto` for a boulder; walks and exploring never push boulders; "no unexplored exits" with a boulder-blocked corridor |
| 167, 326 | Keys can't be applied; `pay` doesn't answer "Pay? [yn]" |
| 324+ | A Dlvl 5 upstairs labelled "probably Sokoban" (Sokoban is entered from Dlvl 6-9) |
| 506, 613 | `engrave_elbereth` only offered with a monster in view; `pick_up_all` offered blind on an empty square |
| 4-9, 59-60, 82-84 | `search_hidden` spot choice still weak (corridor bends, one square apart) |

### Revision 5 (fixes for opus-g78's problems 1-5)

- Stairs: the cause was that a walk's messages were joined and checked once, after the walk, so "There is a
  staircase down here" seen mid-walk was recorded at the final square. Walks now record stairs step by step.
  This also explains the Dlvl 5 "probably Sokoban" upstairs.
- `pick_up_all`: a small menu is drawn over the right of the map, and the harness only read menu lines starting
  at the left edge, so it selected nothing. The menu is now read from its own column.
- Corpses: a missile thrown at a monster lands on its corpse, so the square showed the missile; the kill is now
  dated anyway.
- Interrupts: `search_here` (5-turn steps), `fight_M` (follows a monster that steps aside).
- Routing: exploring targets reachable without passing a monster come first; a floating eye seen and then lost in
  the dark is remembered and never stepped onto.
- Smaller: `pay`, Elbereth with no monster near, locked doors on shop levels, items embedded in rock.

Not changed: keys can't be applied, boulders aren't pushed by walks, `search_hidden` ranking, shop prices.
Scripted player, seeds 201-208, deepest levels: 6, 5, 7, 4, 7, 7, 8, 6 (revision 4: 6, 5, 7, 4, 6, 7, 8, 5).
`opus-g76`, `opus-g77` and `opus-g78` replay identically.

## opus-g79 (revision 5)

Lawful human Valkyrie, seed 79, 14 legs. Died on Dlvl 20 at turn 6,333, move 1,089, XL 8, score 11,504: turned to
stone by a cockatrice after a booby-trapped door woke a treasure zoo and a second prayer, 13 turns after the first,
failed. The deepest and highest-scoring game of the project (the previous best was Dlvl 11, score 11,361). Revision
5's fixes held: no wrong stairs, `pick_up_all` worked on piles, no walk into damage. Problems reported, grouped,
most serious first (not fixed yet):

| Moves | Problem |
|---|---|
| 881-909 | Tins are never offered as food: the character fainted from hunger with a tin in the pack |
| 327-329 | My revision 5 floating-eye memory is not cleared when the eye dies: `goto_` refused near it afterwards |
| 372, 814 | "More confident in your weapon skills" but no skill was ever advanced: `enhance` likely has the same menu-column bug `pick_up_all` had |
| 1045, 1054 | Other menus: no next page in the identify menu; no "look inside" for a bag |
| 233, 597, 929, 1067-1070 | Game questions left to the player: "Call a ... potion:", "What do you want to zap?" after a non-directional wand, "trouble lifting... Continue?" for heavy gold |
| 400, 558, 625-640 | Resting: `rest_full` on Elbereth keeps resting while monsters with ranged attacks arrive (a red naga breathed fire); `search_here` stops every few turns next to scared monsters; sleeping monsters aren't marked |
| 161-180, 708-717, 770, 922-956 | Exploring: about 9 squares per call in dark corridors (10-stretch cap); diagonal squeezes too narrow for a heavy pack; locked doors fall off the 4-target list; dark rooms on the Rogue level not explored and doorways there block diagonals |
| 139, 458, 775, 873 | Arrival: items and stairs under items on the arrival square not shown; upstairs recorded one square off once |
| 1001, 663, 1071-1089 | Missing actions: zapping digging at a wall or down; drop; `quaff_` withdrawn with monsters near (an unknown potion could not be tried while turning to stone) |
| 546, 718, 915 | Elbereth not offered again after a misspelled one; `pray` description said both "will probably fail" and "safe now" |

### Revision 6 (fixes for opus-g79's problems)

Fixed: tins, the floating-eye memory, #enhance and other menus, game questions, waiting on Elbereth, digging,
dropping, unknown potions in mortal danger, the pray text, and Elbereth vanishing after a misspelling (the cause:
a fast character can engrave without the turn counter moving, and the harness took that as "did nothing").
Not changed: exploring (dark corridors, tight diagonals when heavy, locked doors falling off the target list, the
Rogue level), boulders, keys, #force, sleeping monsters not marked, single-item pick-up.
Scripted player, seeds 201-208: 6, 5, 7, 4, 7, 7, 8, 5. `opus-g77`, `opus-g78` and `opus-g79` replay identically.

## opus-g80 (revision 6)

Lawful human Valkyrie, seed 80, 18 relay legs. Died on Dlvl 13 at turn 7,870 (move 1,383), killed by soldier
ants while standing in a doorway open on both sides; score 10,383. About 700 moves were spent stuck on Dlvl 9-10:
Dlvl 10's downstairs were at the far east end of a corridor the player only found after a peaceful dwarf lord
dug into it. Revision 6's fixes held up where they came into play: #enhance advanced long sword to Skilled, tins
and the floating-eye memory caused no trouble, prayer cured stoning, lycanthropy and hunger.

Problems found, most serious first (per-leg notes: scratchpad `g80_issues.md`, copied below in summary):

| # | Problem | Moves |
|---|---|---|
| 1 | `fight_M` hidden after an attack that took no game turn (fast character): marked "did nothing"; with `move_` into monsters never offered, sometimes no attack action existed. A second case after a kill that did take time is not yet explained. | 1181-1199, 1228-1230 |
| 2 | Exploring misses visible corridor stubs, corridors ending at boulders, nearby lit rooms and a diagonal closed door; reports "no unexplored exits" with a third of the map blank | 521, 862, 1322, 1340, 1377, many legs on Dlvl 10 |
| 3 | `search_hidden` prefers walls facing explored areas; walls facing blank map are where hidden doors were found | 104-159, 1340-1343 |
| 4 | Walks remember only floating eyes: `explore_auto` walked into an out-of-view panther; walks stop next to a chickatrice | 784, 462-464 |
| 5 | Stairs hidden under items are not detected (Dlvl 3, about 150 moves lost) | 171 |
| 6 | Stale screens: an answered question stays on screen and is offered again (a second `y` became a move); a "Call a scroll" prompt left open; stale "You see here" messages | 700-703, 334, 875, 1299 |
| 7 | Corpse ages wrong when an old corpse lies on the kill square or under a monster; rotten ape eaten as "fresh" | 718, 868, 1209-1236 |
| 8 | Elbereth: offered in a doorway (fails, turn lost - this preceded the death); misspelled often while being hit; smudged by walking onto it; reasons for "smudged" not given | 1383, 1122-1131, 1081, 1237 |
| 9 | Polymorph (lycanthropy): wield/wear/engrave offered in wolf form; wolf HP treated as real HP; worn ring offered to put on | 606-657 |
| 10 | Engulfed: no monster listed, explore offered | 370, 728, 854 |
| 11 | Shops on the level forbid kicking any locked door (a hidden locked door could not be opened) | 88 |
| 12 | Missing actions: walk to a map square, zap at yourself, #force, single-item pick-up, drop rocks, sell | various |
| 13 | Smaller: bag of tricks leaves a stray prompt; dried-up fountain still listed; FOOD counts stacks and gives no fainting warning; eat_food picks old eggs; monsters reported fleeing but not listed | various |
| 14 | `expert_guide.py` still says the game enforces XP level + 2 as a depth limit (out of date since the no-limit decision) | rules text |

## opus-g81 (revision 7)

Lawful human Valkyrie, seed 81, 8 relay legs. Died on Dlvl 12 (deepest 13) at turn 4,530 (move 615), score 2,857:
a Grey-elf threw a potion of paralysis and killed the frozen Valkyrie with a broadsword while it stood on the
downstairs. Earlier it escaped two crowds by zapping a wand of digging down twice, arriving on Dlvl 12 at 1 HP.
Dlvl 11 was the Big Room. Prayer worked twice (Weak hunger at T2648 and T3820).

Revision 7's fixes, where they came into play: no attack was hidden after a fight (the opus-g80 bug); no answered
question was offered again; no "Call a ..." prompt was left open; corpses were dated without a known "fresh but
rotten" case except one shrieker (move 172, not yet explained). No engulfing or polymorph happened, so those fixes
are still untested in play. The level 2 downstairs was found by `search_hidden` at a room wall facing blank map.

Problems found, most serious first (per-leg notes: scratchpad `g81_issues.md`):

| # | Problem | Moves |
|---|---|---|
| 1 | Search ranking: 1-square corridor stubs with known rock all round (real dead ends) rank below room walls; NAVIGATION says only "no unexplored exits" instead of naming them | 55-69 |
| 2 | Walks retry a diagonal squeeze when carrying too much ("You are carrying too much to get through") 3-4 times; explore_N/explore_auto move only 1-3 squares per action in corridor mazes and dark rooms | 116-124, 456, 482, 584-598 |
| 3 | `engrave_elbereth` offered on stairs learned from messages (under_me unknown there); offered while an unseen archer shoots; misspelled engravings need a manual retry | 514-551, 606-608 |
| 4 | No warning for ranged attackers: an unseen archer gave no direction; elves throwing potions (the death) not tagged | 553-555, 615 |
| 5 | Danger tags missing for brown pudding (iron splits it, bite rots armor) | 389-392 |
| 6 | `fight_M` stops every swing below 60% HP even against harmless monsters (rock mole) | 243-253 |
| 7 | Prompts left to the player: a tin's "Eat it?"; looting a chest takes 6 key moves; tin opening interrupted ("You stop opening the tin") | 305, 318, 489, 492-497 |
| 8 | Stale or misleading text: dried-up fountain still listed (and dip offered); killed monsters stay in RECENTLY SEEN; "found a downstairs" on known stairs; old "You see here" lines; "kick_door can open it" when kick_door is withheld; rest stops on flavour messages ("unnaturally quiet") | 71, 98, 241-251, 384-400, 482, 581-583 |
| 9 | Items: traps under item piles not shown; thrown missiles under or behind a monster not listed; autopickup picks a different item on a goto; `pick_up_all` takes heavy corpses | 40, 131-133, 269, 378, 149-160 |
| 10 | Information: confusion not in the STATUS line (read still offered); why `dip_for_excalibur` is withheld (prayer timeout) not said; automatic #enhance not announced | 348, 409, 452-455 |
| 11 | Shape-changers (chameleon) listed as separate monsters, corpse "age unknown" | 449-450 |
| 12 | Missing actions: open a locked box (#force / kick), pick up one item from a pile | 89, 479 |

## Revision 8, local model games (no Opus game)

The Opus relay game `opus-g82` was not played. Revision 8 was checked with two games by the local `qwen3:4b-instruct`
on seed 82 (lawful human Valkyrie), with the log replayed to see which view lines appeared.

- Game 1 (97 moves, died on Dlvl 3): `explore_1` walked onto a gas spore, attacked it and was killed by the
  explosion. A square under a monster could be an exploration target, and a walk always steps onto its goal (since
  revision 3). Fixed in revision 8: no target under a monster, and a walk stops before stepping onto one.
- Game 2 (300 moves, alive on Dlvl 5, turn 889, score 807; replays identically): the new lines appeared where they
  should: CONDITION (blind, 8 views), USES ITEMS on dwarves and gnomes (51), the unseen-shooter warning after
  crossbow bolts from out of sight (6), RECENTLY SEEN (72), a trap remembered under rocks from a falling-rock trap,
  corridor dead ends named when no exits were left, boulders and never-stepped-on item piles as exploration targets.
  No question was left on screen or offered twice.
- Not exercised: `loot`, NOT OFFERED NOW, the Elbereth retry and stairs rule, the heavy-pack squeeze rule, engulfing
  and polymorph (revision 7).

## opus-g82 (revision 8)

A lawful human Valkyrie on seed 82, played in 36 legs of 80 moves. Legs 1-4 were started by hand, legs 5-36 by
`relay/relay_loop.sh`; each leg's report is in `runs/opus-g82-leg<N>-report.txt` (git-ignored). The best game of the
project: 2,805 moves, 12,885 turns, deepest Dlvl 26, score 34,626, Excalibur from a fountain. It died on arriving at
the Castle (Dlvl 26) at 63% HP next to a minotaur; the wand of digging, offered as an escape, only dug a pit there.
About 800 moves (legs 25-34) went on pacing next to the sleeping Medusa, waiting for prayer to be safe again.

Problems found, and what revision 9 does about them:

| Problem (legs) | Revision 9 |
|---|---|
| Medusa approachable, attackable and zappable, with no warning (24-35) | not offered while you can see; tagged |
| No sign that a monster is asleep (28-36) | "has not moved for N moves (asleep or waiting?)" |
| Yellow light tagged "melee is fine" (3, 17, 23) | fixed; spheres tagged as exploding |
| Zombies tagged USES ITEMS (1, 2, 5); baby purple worm "swallows" (21) | fixed |
| Hallucinated names carried real tags (7) | tags dropped, warning shown |
| Monster list capped at 8 by distance; on-map monsters shown as out of view (22, 25-28) | 12, dangerous kept; fixed |
| Same monster in and out of view or telepathy stopped actions again and again (6, 7, 19-24, 3) | not new for 30 moves; ignored beyond 15 squares |
| Psychic waves and "not affected" messages stopped rest and fights (11, 28) | ignored unless HP drops |
| `fight_` stopped at every swing on messages, not at exactly 60% (4, 6, 7, 11) | fixed; weak monsters up to level 5 |
| No melee on a cockatrice with a weapon; no lizard while turning to stone (8, 9) | both offered |
| Prayer withheld at 850 turns while Weak (35) | offered after 700 turns in major trouble |
| `zap_L_down` offered as an escape on the Castle (24, 36); no reason on stairs (24) | withheld with reasons |
| Empty wand still offered; wrested charge asked for a direction (11, 17, 23) | marked empty, droppable; aimed |
| Exits hidden by a monster in view (1, 3, 5, 10, 12) | falls back to all exits |
| Targets offered with no way there (13, 16, 17, 18) | need a path |
| Targets inside a shop; `search_hidden` blocked by them (3, 4) | shops left out |
| Diagonal moves into intact doorways (16, 17) | learned from the refusal |
| Pits not shown; walks failed in them; `explore_auto` missing after (2, 6, 11, 19, 24) | shown; walks withheld; re-offered after moving |
| Second upstairs took the main label (4) | fixed |
| "found a downstairs" for known stairs (1, 5, 22) | fixed |
| No way to wait one turn; no reason for withheld `search_here` (24, 31, 34, 36) | `wait_turn`; reason shown |
| `rest_full` withheld next to a sleeping monster (28) | monsters that stay put don't count |
| Elbereth misspelled often (11, 15, 19, 20) | up to two automatic retries |
| Corpses of kills made while blind or hallucinating had no age (7, 15, 23) | aged |
| Cut-off and repeated messages (4, 10, 29, 31, 34) | wrapped messages read whole, not repeated |
| HP lost not shown; mind flayer unseen (29, 30, 35) | shown |
| Altar lost under dropped items; fountain listed after vanishing (7, 14) | remembered; forgotten |
| `loot` on a locked box (1); no way to take only the food from a pile (11) | withheld; `pick_up_food` |
| Rings of hunger couldn't be dropped (19, 25) | harmful rings and amulets droppable |

Not fixed: exploration that moves one square at a time in corridors and dark rooms, the Rogue level's forgotten
squares, mimics sensed while blind, the identify menu's second page, reading teleportation on the Castle, food counted
by item kind, and a dollar sign in a note being refused by Claude Code's command check (the leg template now says to
avoid it).

## opus-g83 (revision 9)

A lawful human Valkyrie on seed 83, 21 legs by `relay/relay_loop.sh` (reports in `runs/opus-g83-leg<N>-report.txt`).
1,646 moves, 9,560 turns, Dlvl 23, score 21,709; Excalibur on the third dip. It died on Dlvl 23 holding an Elbereth
square among snakes and multiplying gremlins: blinded by a cobra, grabbed by a python next to water, it waited a turn
and drowned. Medusa was not reached, so revision 9's Medusa rules were not tested.

| Problem (legs) | Revision 10 |
|---|---|
| Resting on Elbereth stopped for the same returning monsters (5-12, 21): revision 9 fixed only resting off Elbereth | same 30-move rule on Elbereth |
| Melee offered at a yellow light, ochre jelly, gelatinous cube despite their warnings (8, 10, 13, 14) | withheld |
| Elbereth retried automatically with monsters adjacent, up to 20 HP per action; inconsistent (6, 8, 10, 20) | retried only with nothing adjacent |
| Held by a python next to water: no warning (21, the death) | HELD line, drowning warning |
| Blind: scrolls offered, messages shown as items, no engraving status, "hidden passages" (9, 11, 12, 14, 21) | fixed |
| "Has not moved" on monsters attacking you (12, 18) | only a lone monster not next to you |
| Explore moved about one square per action in corridors and dark rooms (1, 2, 13, 15-19) | explore_N follows on; explore_auto counts short hops less |
| Walked onto a just-found trap; a level teleporter as a target (14, 19) | traps never targets |
| No way to use a key on a locked box or door (1, 6, 15) | unlock_box, unlock_door_<dir> |
| flee offered against a green mold (1) | not against monsters that can't move |
| Stale unseen-monster marks blocked rest and explore (9, 20) | ignored after 5 quiet moves |
| Speed shown as "you 12" after intrinsic speed; slowed monsters at full speed (11, 18-20) | shown |
| Engulfer shown as "1 east" (12, 13) | "all around you" |
| Excalibur dip blocked by a nymph asleep 16 squares away; unclear gate (11) | far still monsters ignored; reason given |
| "The door resists!" unexplained (6, 7, 18) | explained |

Revision 11 took the rest of the list:

| Problem (legs) | Revision 11 |
|---|---|
| Walks picked up potions unasked (12, 2) | only gold is picked up automatically |
| Rogue level: `goto_upstairs` withheld (17) - the level forgets floor once you leave a room, so no route existed | squares you have stood on count as floor (replayed: offered at moves 1290-1315, where rev 9 withheld it) |
| Rest didn't stop when a rock piercer crept up and bit (3) | a slow monster that moves next to you stops rests and searches |
| `kick_door` missing next to a locked door (16) | offered for any known locked door you can reach |
| A just-killed orc's corpse dated "24 turns ago" (18) | the newest corpse on a pile is dated by the new kill |
| "Fresh" corpses that turned out rotten (7, 8, 20) | not a harness error: NetHack gives any corpse a 1-in-7 rotten-food chance; the eat action warns when monsters are near |
| Luck never shown (4) | a Luck line in DUNGEON MEMORY |
| Score cut off, HP one turn out of step between the two displays (16, 21) | the map's bottom lines dropped; STATUS has the fields |
| (found while testing) corpse eating offered with a hostile next to you: the scripted player was interrupted 10 times | withheld unless Weak |

Still not fixed: the corpse age differing by a few turns between ITEMS and ON THIS SQUARE (8), and an ettin corpse
turning "age unknown" when stood on (20).

## opus-g84 (revision 11)

A lawful human Valkyrie on seed 84, 6 legs (reports in `runs/opus-g84-leg<N>-report.txt`). 430 moves, 3,647 turns,
Dlvl 9, score 1,620: much the weakest recent game. A water nymph stole its sword in a shop; killing her there made her
loot shop property, and `pick_up_all` grabbed five more items it couldn't pay for. With no way to give them back it dug
out, and the shopkeeper kept its pack, all its food included. Later one `fight_` against a Woodland-elf took it from 47
HP to 14, and after eating a corpse that came up rotten (the 1-in-7 chance), blind and at 20 HP, it was killed by a
rothe in one turn.

| Problem (legs) | Revision 12 |
|---|---|
| `fight_` vs a Woodland-elf ran to 14/47 HP: the 35% "weak monster" rule covered level 4-5 armed monsters (5) | 35% only vs level 1-3 monsters that use no items |
| No way to give back unpaid items; trapped in the shop (3, 4) | `drop_` for every unpaid item; `pick_up_all` in a shop warns |
| Shop items seen from outside looked free (4) | "(in a shop: for sale)" |
| "Food here" stops and `pick_up_food` on an orange spellbook (4, 5) | colour words before spellbook, potion, gem and the like are not food |
| `rest_full` on Elbereth offered with an archer in line (2) | withheld, with the reason |
| Blue jelly tagged never-melee for a cold-resistant Valkyrie; `fight_` stopped on every chill (4) | shown as safe; the chill doesn't stop |
| In a pit, each `move_` vanished after one try (5) | a step that took game time is never "did nothing" |
| A misspelled Elbereth said "a monster is next to you" with none in view (2) | the real reason given |
| `explore_1` walked 9 squares when it named a doorway 1 west (5) | the description says it follows the corridor on |

Revision 13 took the rest:

| Problem (legs) | Revision 13 |
|---|---|
| No single-item pickup (1) | `pick_up_<n>` for each item of a pile (tested: picks only the chosen item) |
| Locked box with no key (1, 5) | `force_box` with the wielded weapon |
| `pay` and unpaid tags vanished for a move after a partial payment (3, 4) | the screen is redrawn after paying |
| A thrown dagger that missed vanished from ITEMS (2) | remembered under the target |
| "No known way there" with a gray ooze out of sight in the corridor (5) | names the ooze and where it was last seen |
| Remembered corpses kept the age from when last seen (g83 leg 8) | the age is worked out when shown |
| An ettin corpse turned "age unknown" when stood on (g83 leg 20): a raven killed on the same square overwrote its record | earlier corpse records kept per square (replayed: "old, died 91 turns ago") |

Left as game mechanics: a fresh corpse can still be rotten (the action warns with monsters near), and the monsters'
replies to a one-step walk can't be interrupted.

## opus-g85 (revision 13)

A lawful human Valkyrie on seed 85, 8 legs (reports in `runs/opus-g85-leg<N>-report.txt`). 602 moves, 4,735 turns,
Dlvl 12, score 7,847; Excalibur on the first dip at the Oracle. Killed on the Big Room (Dlvl 12) by a blue dragon and a
gray dragon breathing lightning and missiles while it was blind, from 67 HP to 1 in about four moves; prayer was not
offered at HP 1/67, 525 turns after the last one.

| Problem (legs) | Revision 14 |
|---|---|
| `loot` showed "You carefully open the chest..." and took nothing (3, 5): the "Do what with" menu closes on its letter, so the harness's extra Enter submitted the next menu empty | fixed (replayed at move 182: it took a potion, three gems and a spellbook) |
| `pay` answered yes to "Itemized billing?" (capital I) and left every item to be paid by hand (5) | answered no |
| Amnesia: its message taken for a question; forgotten areas still counted as explored, "no unexplored exits" (1, 2) | the message is normal; the harness forgets its map memory too (replayed: exploring offered again at once) |
| A land mine and a polymorph trap found by searching, hidden under items, walked onto (4, 7) | remembered; KNOWN TRAPS listed |
| A shopkeeper in the doorway blocked every route; "no unexplored exits" (5) | the walk waits for it to step aside |
| `descend` offered with boulders blocking every path, then "no known way there" (6) | offers respect boulders; the walk says pushing is the way |
| A thrown dagger that hit the floating eye vanished from ITEMS (6) | remembered under the target, hit or miss |
| Stalker corpses (invisible when killed) "age unknown" (7) | dated from the square attacked |
| explore_auto walked next to an ochre jelly (7) | walks keep a square away from ochre jellies and gelatinous cubes |
| No `pray` at HP 1/67 525 turns after the last prayer (8, the death) | offered near death after 300+ turns, marked as a gamble |
| No way to throw a short sword at a floating eye (8) | spare weapons can be thrown at never-melee monsters |
| "You see here" messages from squares already passed (2, 3, 4, 5, 7) | marked "(passed on the way: ...)" |
| "Valkyrie is about to die." offered as a floor item (8) | floor items must read like items |
| Two east doors dropped from the targets for good (2) | an unreachable target is retried after 40 moves or when it changes |
| No way to donate to a temple priest (4) | `donate` |
| "Strange object" in a shop: no mimic warning (1) | warned |
| Chickatrice "NEVER MELEE" while melee was offered (6) | the tag says a wielded weapon is safe |
| A breath attack gave no direction (8) | a warning that breath travels in straight lines |
| `pick_up_1` refused a heavy item without asking (7) | a chosen item is taken even if heavy |

Tried and dropped: ranking room-wall search spots next to already-searched ones last (6). On a scripted test (seed 206)
it hid the one spot next to a hidden door and left the player searching level 1 for 230 moves.

Not fixed: an eating interruption leaves a partly eaten ration (1, game behaviour); a corridor square under you not drawn
(3); pushing a boulder one square per action (3); attacking an invisible monster (4); a route past a known dragon (8).

## opus-g86 (revision 14)

A lawful human Valkyrie on seed 86, 5 legs (reports in `runs/opus-g86-leg<N>-report.txt`). 352 moves, 3,200 turns,
Dlvl 7, score 1,235. Looting a large box on Dlvl 6 took a cursed loadstone; a wererat on Dlvl 7 gave it lycanthropy
twice (cured once by prayer). Overloaded in rat form it could neither move nor fight; at 5 HP it prayed 304 turns after
its last prayer, which failed (about a 4-in-10 chance), and a rothe and a giant rat killed it while it prayed.

| Problem (legs) | Revision 15 |
|---|---|
| `pray` said both "works more often than not" and "will PROBABLY FAIL"; nothing said a failed prayer leaves you helpless (5, the death) | one text with the odds (from NetHack's prayer timeout) and the 3 helpless turns |
| `loot` took everything, including a loadstone (3) | gray stones are left in the box, with a warning (replayed: the rest was taken) |
| Burdened/Overloaded never shown; speed shown as 12 while Burdened (3, 4) | STATUS shows the load; monster speeds note it |
| Overloaded in rat form: fight, flee, explore, goto all offered but impossible (4, 5) | withheld, with the reason |
| `drop_u` offered every move for the cursed loadstone (4) | withheld after "you cannot drop" (replayed), with the reason |
| `pray` not offered to fix the loadstone, a minor trouble (3) | offered when prayer is safe (replayed) |
| Wererat tagged only POISONOUS (4) | LYCANTHROPY tag |
| `rest_full` went on through the change into a rat (4) | rests stop when you change form |
| `goto_I1` to a lichen corpse refused: "a lichen may still stand there unseen" (1) | a killed slow monster is forgotten |
| No `wear_i` for an ornamental cope (an unidentified cloak) (1) | unidentified cloaks and helmets get their slot |
| No way to engrave-test an unknown wand (3) | `engrave_test_<l>` (tested on `opus-g84`'s wand: "wand of digging") |
| Walks stopped every time at the same pancake (3) | once per square |
| Elbereth misspelled three times running, with no reason given (5); not offered on a doorway, without a reason (5) | the description gives the odds (8 letters, 1 in 25 each); NOT OFFERED NOW explains doorways |
| Thrown spare weapons: no word that they do little damage (2) | said |

Not fixed: `search_hidden` choosing walls far from the unexplored area (2, the same ranking problem as before); no
action to walk to a chosen square; `kick_door` walking to a far side of the door (2); `explore_1` leading away from a
downstairs just found (2); rests stopped every few turns by a wererat in @ form, which ignores Elbereth (4, correct but
costly); a failed boulder push hiding `move_` (1).

## opus-g87 (revision 15)

A lawful human Valkyrie on seed 87, 4 legs (reports in `runs/opus-g87-leg<N>-report.txt`). 301 moves, 2,394 turns,
Dlvl 7, score 2,451. It took the Gnomish Mines stairs on Dlvl 2 by mistake and came back, got Excalibur from the
second fountain dip on Dlvl 4, and reached XL 6. On Dlvl 7 a hostile gray unicorn (speed 24, up to 18 HP per hit pair)
caught it in a corridor: `fight_M1` stopped at 60%, the next swing missed and took it to 15 HP, prayer was not
offered (15 is above 1/7 of 59), and it died while engraving Elbereth.

| Problem (legs) | Revision 16 |
|---|---|
| A speed-24 monster doing up to ~36 HP per turn of yours had only a FAST tag (4, the death) | HITS HARD tag with the most damage per turn; `fight_` stops when HP is at or below that |
| Prayer not offered at 15/59 HP, with no reason (4) | NOT OFFERED NOW says HP is above 1/7 of the maximum and what to do instead |
| `engrave_elbereth` said only "(engraving failed)" (4) | says the game ended, or what interrupted it |
| `goto_upstairs_2` "probably Sokoban" on Dlvl 3, where there is one upstairs (2); the main upstairs called "the OTHER upstairs" on arriving at Dlvl 6 (4) | the Mines level's upstairs were never forgotten on returning to the main dungeon, and every map scan made the last upstairs seen the main ones: now a branch change clears them and the first seen stay main (replayed: both gone); "Sokoban" only on Dlvl 6-10 |
| "Downstairs known" switched between the Mines and main stairs (1); on the other downstairs NAVIGATION gave their offset instead of "standing on" (1) | every known downstairs listed with where it leads; standing on either says so; the main dungeon's stairs are preferred for `descend` once the other is known to lead to the Mines |
| `loot` left a box's 114 gold; the menu offered no way to pick `$` (1) | the menu reader takes gold lines (replayed: the menu shows only "$ - 114 gold pieces"); `key_dollar` offered in menus with gold |
| `fight_M1` stopped after one swing at killer bees, without a reason (4) | says the monster moved out of reach |
| Engrave-testing the steel wand showed the striking message, but the wand stayed "could be anything" (4); a silent result unexplained (1) | results remembered per wand (probably STRIKING, SLOW MONSTER, ...), shown on its zap actions, and the wand isn't offered for testing again; a silent result lists the wands it can be |
| `explore_3` offered a locked door marked "Closed for inventory" as a door to kick (4) | the sign is recorded at the door (it was recorded where the walk ended), and the walk says it is a shop door |
| A stinking cloud scroll's "Where do you want to center the cloud?" was cancelled (3) | aimed at the nearest hostile 3-5 squares away, else cancelled with the reason |
| `descend` stopped at a locked door although another way existed (2) | the walk goes around it |
| A rust trap's water reported as an unseen archer (2) | not counted as shooting |
| Darts under a yellow mold corpse not listed (2); "your thrown darts (probably here)" after a dart slipped and flew elsewhere (3) | missiles thrown at a monster stay listed under its corpse; slipped throws aren't recorded |
| `goto_I2` "arrived" where the dog had carried off the wand (1) | says the item is no longer there |
| `explore_auto` walked past a wand (1) | walks stop once for a wand, ring or amulet |
| `search_hidden` never chose the NE corridor end where the hidden door was (3) | it ended two squares wide, which the dead-end test didn't count: it does now (replayed at move 162: first choice) |
| `search_hidden` kept choosing a spot next to a gas spore and stopping there (2) | spots within 2 of a monster, or just interrupted, are skipped for a while |

No change: `fight_M2` diagonally out of a doorway (3) works in NetHack (attacks are not moves); `goto_F1` stopping on
a door square with items (3) did not reproduce (replayed: it arrives). The leg template's list of known gaps was out of
date (single-item pickup exists) and is corrected.

## opus-g88 (revision 16)

A lawful human Valkyrie on seed 88, 10 legs (reports in `runs/opus-g88-leg<N>-report.txt`). 724 moves, 6,568 turns,
Dlvl 10, score 4,562. It prayed twice (a giant bat on Dlvl 5, a Woodland-elf on Dlvl 7), lost its helm and two wands
of speed monster to a nymph, put on the elf's mithril-coat (cursed -4), failed an Excalibur dip on Dlvl 7, and cleared
a treasure zoo on Dlvl 9 from its doorways to reach XL 7. On Dlvl 10 the fourth dip in a second fountain brought out
five water moccasins. Standing in a corner at AC 5 it fell from 62 HP to 10 in four moves; prayer needed 8 or less,
and a snake that had been hiding under a corpse joined in for the last three bites. It is the second game lost to an
Excalibur dip (`opus-g76`: a water demon).

| Problem (legs) | Revision 17 |
|---|---|
| `dip_for_excalibur` listed its risks without odds and called prayer a fallback (9, 10, the death) | NetHack's numbers (fountain.c): 1 in 6 Excalibur; a failed dip rusts the sword a step; 2-6 water moccasins about 1 dip in 36 (1 in 18 once the sword is thoroughly rusty, as it was); a water demon half as often; and that a pack is a fight to the death under about 80 HP because prayer waits for 1/7 HP. A nymph is not a dip result and is no longer listed |
| "A feeling of loss" read as a curse; a dip with "(no message)" (9) | both explained in the result (replayed: moves 716-718) |
| Nothing said why Elbereth was missing on the fountain, or where to stand (10) | NOT OFFERED NOW explains it; a CROWDED line names the nearest doorway or corridor square fewer monsters can reach (replayed at move 721: the open door 2 north, 1 west, 3 steps) |
| A fifth snake hidden under a corpse (10) | snakes tagged HIDES UNDER ITEMS; a line after "was hidden under"; `fight_` stops on it |
| No `read_H` for the unknown scroll, unknown potions only below 1/3 HP (10) | both offered as gambles at half HP with two or more monsters on you and no prayer (replayed at move 721) |
| "(the item is no longer here: a pet or a monster must have taken it)" after picking up gold or a thrown dagger on arrival (1, 2, 4, 5, 7: 13 times) | not said when the walk picked something up (replayed at move 10) |
| Raw "--More--" in results (2, 3; 50 results); a "Call a scroll labeled ..." prompt left in the result (4, 7) | removed (replayed at move 294) |
| The nymph's thefts cut off mid-word at 400 characters (5) | up to about 900 characters, cut between messages, the end kept |
| `descend` and `goto_downstairs` offered in a pit, then refused (2) | the pit flag was cleared when the walk that fell in ended on a new square: now kept (replayed at move 147) |
| The rock trap that went off was not in KNOWN TRAPS (1) | listed as "a trap that went off" |
| `explore_1` into a potion shop past its shopkeeper; `search_hidden` withheld meanwhile (4) | the shop's squares were filled in once, from the first look through the door: now every view (replayed at move 268: no target, `search_hidden` offered) |
| The corridor toward two rats was not a target; the square beside it was (1) | of two exits equally near, the one facing more unexplored squares is kept (replayed at move 49: "1 east") |
| "No unexplored exits left: hidden passages likely" with a lynx on the zoo's east doorway (9) | the doorway is named with the monster on it (replayed at move 656) |
| `explore_2` walked into the zoo's doorway next to its sleepers (8) | an exit whose way passes within 2 squares of a hostile says so, and a level with a treasure zoo gets a line on how to fight it (replayed at move 580) |
| `rest_full` withheld with zoo monsters in view, without a reason (8) | NOT OFFERED NOW names the monster within 6 squares that may be awake (replayed at move 588) |
| No zap at yourself: two wands of speed monster went unused, then to the nymph (2) | `zap_<l>_at_self` for a wand identified or engrave-tested as speed monster (replayed at move 100) |
| A gas spore 2 squares away in a dark corridor could not be thrown at (2, 3) | `throw_<l>_<direction>` at a slow monster seen in that line in the last 3 moves (replayed at move 105) |
| About 50 `search_here` calls to wait for the dip (6) | `wait_long`: up to 200 turns, with the usual interrupts; the dip's reason gives the turn prayer is safe |
| `explore_N` stopped at every gold pickup (8); walks stopped for a mold already seen (4) | pickup messages don't stop a walk; a monster that can't move, where it was seen before, is not new |
| `wear_w` put on a cursed -4 mithril-coat without a warning (5) | armor not known to be uncursed says so, with the 1-in-10 odds |
| `flee` offered against faster monsters (3) | still offered (stairs may be next to you), but says when every monster near is faster |
| `fight_` stopped on "You feel more confident in your weapon skills" (6) | not a stop |
| Only one of two daggers thrown at a red mold remembered (5, 7) | both are |

No change: `fight_M1` at move 664 did stop on the kill (the jaguar's hits came in the same turn); the corridor squares
at moves 709-711 had been walked before, and a hidden door at their end needed searching (`search_hidden` is withheld
while other exits are known); the red mold's level 1 is NetHack 3.6's own figure; a rotten food ration can't be told
in advance; a floating eye that leaves no corpse and darts that break are game behaviour.

Not fixed: `rest_full` not stopping when the pet died (1); a boulder that won't move as a target, and no way to try
it again later (1, 7); `search_hidden` choosing walls before the listed dead ends (4, the ranking problem from
`opus-g85` and `opus-g86`); a doorway onto blank rock not listed as a spot to search (4); stale "You see here" after
a fight (6); `explore_auto` ending where it started and a locked door it doesn't name (6); "has not moved" for one of
several monsters of a kind (8, they are tracked by name); rests on Elbereth ending each time a fleeing monster smudges
it (8); a fleeing monster's messages while it is out of view (8); ENGRAVING HERE one move late after an attack that
took no game turn (9); a stray ")" at the top left of the map after dipping (9).

## opus-g89 (revision 17)

A lawful human Valkyrie on seed 89, 16 legs (reports in `runs/opus-g89-leg<N>-report.txt`). 1,222 moves, 9,811 turns,
Dlvl 29, score 55,944: the deepest and highest-scoring game so far. It spent 80 moves on Dlvl 1 chained to an iron
ball (a scroll of punishment), got Excalibur on the 7th dip on Dlvl 5, found a cloak of displacement and plate mail,
and went from Dlvl 9 to 28 in about 320 moves with a wand of digging, trap doors and the stairs. Dlvl 29 had a raised
drawbridge and it found nothing to open it. At move 1,216 `explore_1` walked across a hole listed under KNOWN TRAPS;
it fell to Dlvl 29 next to two xorns, an earth elemental and a minotaur, which took it from 94 HP to 24 in two rounds
and killed it as it ran.

Revision 17 in play: 7 dips with the odds shown and no snakes; `wait_long` used 6 times; the CROWDED line, way
warnings and curse warnings appeared without complaints. Two of its additions misfired and are corrected below (the
trap list showed traps recorded on the wrong level; a silent dip sometimes showed the raw prompt).

| Problem (legs) | Revision 18 |
|---|---|
| `explore_1` crossed a listed hole and changed level (16, the death) | a walk's last resort was "any way, traps included": holes, trap doors, level teleporters and magic portals are now never crossed (replayed at move 1216: the exit beyond the hole is no longer offered) |
| Gems on Dlvl 28 tagged "a TRAP went off on that square" after falling through a trap door on Dlvl 27 (11) | the trap was recorded where you landed: now on the square you fell from |
| `fight_M1` stopped after one blow whenever an elf "thrusts" a sword (10, 13) | the stop pattern matched "rusts" inside "thrusts" (replayed at move 781: fights on to the kill) |
| A zombie's corpse "fresh, died 0 turns ago", `eat_corpse_here` offered (3, 9) | zombie and mummy corpses are old (replayed at move 197) |
| A pick-axe could only be wielded (3, 6, 7, 8, 9) | `dig_down` |
| The camera asked for a direction by hand, two moves in an emergency (7, 11, 12, 16) | `apply_<l>_at_M<n>` |
| `zap_O` (create monster) only with a monster in line; its result was the raw prompt (5) | `zap_<l>_here` for wands that need no direction; answered prompts are not results |
| `zap_<l>_down` on stairs and a throne, wasting charges (9, 11, 12) | withheld on stairs known by position, thrones and sinks |
| No melee against an adjacent yellow light, "meleeing it blinds you" (5, 11, 15) | wrong: it explodes only as its own attack. Melee is offered and the tag corrected |
| "SOMETHING OUT OF SIGHT IS SHOOTING" after melee misses (10, 11, 13, 15, 16) | needs a missile message |
| A bear trap: nothing in the view, walks said "could not get there" (2, 12, 15) | a line while it holds you; walks withheld with the reason |
| A silent dip showed "Dip ... into the fountain? [yn] (n) y" (4) | the prompt is dropped (replayed at move 300) |
| A gas spore killed by a dart stayed in RECENTLY SEEN with throws offered (4) | "You kill it!" clears it |
| The engrave test called a wand of enlightenment "opening, locking, probing..." and left its pages open (1) | recognised, pages closed (replayed at move 27) |
| `pick_up_1` to `_6` only, on piles of 7 and 16 (10, 13); the taken item still listed (8, 9, 10) | up to 12; the square is read again |
| Incubus and succubus tagged only POISONOUS; umber hulk without its gaze; warg without damage (7, 14) | tagged |
| `wear_U` offered under a cloak, then refused (6); `descend` vanished below 60% HP without a reason (3) | withheld with the reason; explained |
| "Things that are here:" with no list (1, 13, 16) | dropped from walk results |

Not fixed: a false upstairs on Dlvl 29 (13: `goto_upstairs` went to a square where "You can't go up here"; the real
stairs were `goto_upstairs_2`; not yet traced); NAVIGATION listing `explore_1` with no such action (6, 13); explore
following a corridor away from the room it just opened (6, 7, 9, 11); no warning or `wield` for the iron ball when
punished (1, 2); no zap at yourself for a wand that might be opening (2); a corpse "age unknown" when a pet killed
the monster or another stepped on it (1, 5, 11, 16); a fresh item covering another in ITEMS IN VIEW (3); nothing for
levitation (10); the identify menu taking three moves (4, 12); a boulder pushed diagonally and then marked stuck (8,
12); the blessed teleport scroll's question (11); wand d (teleportation, from what it did) still "unidentified" (14,
15); no status in the LEG COMPLETE output (7, 14); ITEMS IN VIEW stopping at 8 (15).

## opus-g90 (revision 18)

A lawful human Valkyrie on seed 90, 13 legs (reports in `runs/opus-g90-leg<N>-report.txt`). 1,011 moves, 7,647 turns,
Dlvl 20, score 22,832. Excalibur came on the 4th dip on Dlvl 5; it gained fire, cold and sleep resistance and
telepathy from corpses, ate a tin of dog meat (aggravate monster for the rest of the game), cleared most of the Big
Room on Dlvl 11 and went from Dlvl 15 to 20 in one leg. On Dlvl 20 a captain with a long sword, tagged "up to about
25 HP per turn", did 31 in a round; the wand of teleportation ran out on it; a swing at 58 HP was answered with 36,
and it killed the character as it fled from 22 HP.

Revision 18 in play: no walk crossed a hole or trap door; `zap_<l>_here` farmed XP with a wand of create monster;
nobody reported `dig_down`, the camera or a bear trap (none was found or met).

| Problem (legs) | Revision 19 |
|---|---|
| HITS HARD "up to about 25 HP per turn" for a captain that did 31 and 36 (13, the death) | the figure was divided by your own speed and left out weapon damage: now a full round, half again for armed monsters (replayed at move 996: 48); `fight_` stops on the same figure |
| Below 60% HP `fight_M` made one attack per action (3, 6, 9, 13) | a fight begun below 60% goes on until it costs another 15% of the maximum or HP reaches 1/3 |
| Engrave test: "The ground is riddled by bullet holes!" reported as "no engrave message", and every zap carried that guess (4, 5, 7) | MAGIC MISSILE (replayed at move 294); a wand is "silent" only when the game said nothing |
| A tin that "smells like little dogs" was eaten by the harness's own "yes" (5) | refused, with the reason (replayed at move 382) |
| "Some text has been burned into the floor here" offered as an item to pick up (5) | not an item |
| A second wand of lightning marked empty because the first one was (8) | marked by letter |
| Zapping teleportation: "no message: it missed or had no visible effect" while the monster vanished (13) | says the monster is gone from where it stood |
| A wand out of ITEMS IN VIEW behind 8 nearer items (1, 2; also `opus-g89`) | wands, rings and amulets are listed beyond the 8 |
| A just-killed horse's corpse "age unknown" (13) | the corpse is dated where the monster died when it stepped aside during the fight (not replayed) |
| `search_hidden` searched room walls for 8 calls while NAVIGATION listed a dead end it "goes to first" (5, 6, 10) | dead ends searched under 15 turns rank before any wall; the list shows only dead ends it would still go to (not replayed) |
| CROWDED "2 monsters are on you" with one 2 squares away (4) | "within 2 squares of you" |

No change: "The door resists!" on closing is NetHack's failed-close message, not a lock (10); attacking diagonally
out of a doorway works in NetHack, only moving doesn't (10); the 1/7 prayer threshold (6, 13).

Not fixed: a walk moved by a teleportation trap reports only where it stopped (1); no `approach_` for some monsters
in view, without a reason (1, 4); `explore_auto` not offered beside `explore_1` (1); explore passing a potion (2) and
long loops (1); corridor following stopping after 12 squares (2); `goto_F2` and F ids changing after magic mapping
(3); a stray ")" after dipping (3); daggers thrown from the dark with no warning until one hit (4); `goto_downstairs`
walking 30 turns before saying boulders block the way (4); "eating 3 lichen corpses" when one is eaten (5); `rest_full`
on Elbereth going on after a smudge once, and stopping for smudges with nothing near (6, 7, 9); a food ration listed
after it was picked up (6); `@` symbols on the map that are not in MONSTERS IN VIEW and the 12-monster cap (7, 8);
no prayer offered for cursed worn armor (8); `approach_` stopping diagonal to a doorway (8); danger tags ignoring
your resistances (9); stairs under items and on the Rogue level (9, 12); a walk interrupted by an auto-pickup (9);
`explore_N` stopping each step for the same sleeping leprechauns (10); lycanthropy not shown until the second bite
(11); no direction for an unseen shooter (11); the identify menu by hand (11); diagonal `move_` offered in a doorway
(12); no way around a monster "in the way" (13); nothing saying why an adjacent monster doesn't attack (13).

## opus-g91 (revision 19)

A lawful human Valkyrie on seed 91, 14 legs (reports in `runs/opus-g91-leg<N>-report.txt`). 1,113 moves, 7,628 turns,
deepest Dlvl 21, score 24,708. Excalibur came on the first dip (Dlvl 9); it reached Dlvl 20 by move 590 with 54 max
HP, found Medusa's level below with no levitation or reflection, and spent 520 moves on Dlvl 19-20 looking for a way
past. A scroll of destroy armor and a rust monster took AC from -1 to 6. An invisible lieutenant with a crossbow
hunted it on Dlvl 20: a teleport scroll and a prayer each saved it once, no wand could be aimed at the attacker, and
four `flee` actions failed in a row.

Revision 19 in play: the tin of dog meat did not come up; the below-60% fight rule let a fight run 7 attacks from
22/51 HP (as intended) but stopped every swing "cost 0 HP" below 1/3 (corrected below); "is gone... teleported" was
shown for a jelly that had moved one square (corrected below).

| Problem (legs) | Revision 20 |
|---|---|
| No zap at an unseen monster: `zap_J_at_M1` refused (14, the death; also 4) | wands can be zapped at its mark within 3 squares (replayed at move 1058) |
| `flee` offered and failing four times against it (14) | the description warns and names the alternatives |
| A mountain centaur took 50 of 57 HP in one `fight_M1`, with no HITS HARD tag (10); ogre king untagged (13) | damage figures for about 70 more monsters; replayed at move 739: tag reads 55, the fight stops after one round at 44 HP |
| `fight_M1` at a dust vortex went on swinging at the cockatrice that took its square (9) | stops when a different monster stands there |
| `fight_M1` stopping every swing, "cost 0 HP", at 19/61 (14) | below 1/3 it stops only on a swing that cost HP |
| An old orc corpse "fresh, died 0 turns ago" after a pudding was killed on it; an old corpse fresh after a kill while blind (4) | the corpse must be the monster you fought; blind kills date only the square fought over |
| `wear_P` never offered for a faded pall over body armor (11, 13, 14) | it was taken for body armor: "faded pall" and "coarse mantelet" are cloaks (replayed at move 901) |
| The fire horn asked for its direction by hand (13) | `apply_<l>_at_M<n>` |
| "is gone: teleported or made invisible" for a jelly that moved one square (10) | only when no monster of that name is in view |
| "YOU ARE IN A PIT" after "You escape a pit" (13); `dig_down` offered in a doorway (8) | cleared; withheld |

Not fixed: a walk stopping each step beside a harmless adjacent monster such as a gas spore or floating eye (1, 2, 4,
14); explore targets that differ from the NAVIGATION list or need a diagonal squeeze (1, 3, 5, 6); the Rogue level
losing dark room floors and showing stairs as `%` (7); `search_hidden` searching beside you instead of the listed
dead end (7); "You see here a ring" with no pick-up action (5, 8: not reproduced from the log); items under a pile's
top item (2) and stairs under items (3, 11, 12); RECENTLY SEEN keeping polymorphed or dead monsters (10, 11);
`goto_` offered then "boulders block every way" or "no known way" across water (8, 9); a remembered worm tail
blocking a walk (13); `goto_upstairs_2` on a level with one upstairs (14); a walk entering an unseen monster's square
(14); no warning for chameleon corpses, spellbooks, `force_box` with Excalibur, or the lightning wand's blinding
flash (1, 7, 10, 11); wounded legs not shown and `kick_door` offered (8); `remove_` offered for a cursed ring (14);
`rest_full` stopping for Elbereth smudges or distant messages (3, 14); moves in a pit vanishing after one try (6, 12);
the first lycanthropy bite (12); no direction for an unseen shooter (3).

The larger lesson is not a harness bug: at Dlvl 20 with 54-61 max HP and AC 4-6 the character was too weak for what
lives there, and Medusa needs levitation or reflection found on the way down.

## opus-g92 (revision 20)

A lawful human Valkyrie on seed 92, 30 legs (reports in `runs/opus-g92-leg<N>-report.txt`): the first game to reach
the relay's 30-leg limit alive. 2,400 moves, 18,561 turns, deepest Dlvl 24, score 82,724 (the highest so far; the
depth record is still `opus-g89`, Dlvl 29). It was blind for 1,350 turns from a cursed blindfold, got Excalibur on
Dlvl 7, bought splint mail, reached XL 12 with 113 max HP by Dlvl 21 and Dlvl 23 by move 890. Dlvl 24 is Medusa's
level: it never found levitation, lost its silver dragon scales (reflection) to a destroy-armor spell, and spent
1,500 moves on Dlvl 23 holding an Elbereth square against an Olog-hai, dragons, nagas and invisible casters.

Revision 20 in play: the damage figures stopped fights against a mountain centaur and an ogre king; no report of
the unseen-monster zap or the horn. A winged gargoyle tagged "38 per turn" cost 55 HP in one `fight_` (two rounds).

| Problem (legs) | Revision 21 |
|---|---|
| No action to sit on the Dlvl 23 throne, the one chance of a wish for levitation (17, 19, 21, 22, 26, 29, 30) | `sit_on_throne`, with the odds (replayed at move 2400: it sits, the result is reported) |
| `pick_up_<n>` stopped at 12 on piles of 13+ (19, 20) | up to 20 |
| `zap_u_at_M1` offered for a wand of cancellation shown as (0:0) (29) | withheld |
| A fire elemental: no warning that hitting it burns you, 66 and 45 HP lost (22, 23, 24) | tagged (replayed at move 1868); pyrolisk gaze and Nazgul breath tagged too (17, 22) |
| `pick_up_2` offered a cockatrice corpse with no gloves (17) | withheld with the reason |

Not fixed, most repeated first: "There are several/many objects here" with no ON THIS SQUARE list and no pick-up
(5, 10, 15, 16, 18, 20, 21, 22, 24: not reproduced yet); monsters that hit, flee or shoot from dark squares or
while you are blind are not in MONSTERS IN VIEW (3, 8, 10, 14, 15, 16, 17, 20, 21, 23, 24, 25, 26, 27, 30);
`search_hidden` returning to the same walls (7, 9, 12, 13); `rest_full` and waits against Elbereth smudging (5, 9,
27, 29); only the top item of a pile in ITEMS IN VIEW (6, 7, 18, 19); just-killed corpses "age unknown" (4, 5, 25);
`fight_` running past 60% or a big hit (4, 9, 13, 18); `zap_<l>_at_self` for speed monster withheld without a
reason when already fast (12, 14, 25); the Rogue level's dark rooms (11); explore and boulders (2, 11, 12, 17);
one action per try in a pit or bear trap (2, 12); "Things that you feel here:" not read while blind (2); no prayer
for a cursed blindfold (3); explore walking onto unseen trap doors and teleport traps (7, 8, 13); empty wands with
no wrest action (21, 24); shapeshifters shown under changing names (27, 28); a misspelled Elbereth not retried
with a monster adjacent (28, 30); stale ENGRAVING HERE after attacking from it (22, 27, 28).

## opus-g93 and the end of opus-g92 (revision 21)

`opus-g93`: a lawful human Valkyrie on seed 93, 11 legs. 816 moves, 7,837 turns, Dlvl 7, score 1,870. It spent 90
moves finding Dlvl 1's hidden downstairs, lost its long sword, dagger, helm and spellbook to a water nymph on Dlvl 6,
caught lycanthropy twice, and was penned on an Elbereth square beside a throne-room mob on Dlvl 7 until its food ran
out. Fainting, 174 turns after a prayer, it was offered `pray` as the only action ("works about 6 times in 10...
prayer is safe now"). The prayer failed; `pray` stayed the only action for three more moves, and the god's minion
killed it while it prayed.

`opus-g92` (legs 31-34, on revision 21 from move 2,400): the throne vanished after one sit with no wish. It died on
Dlvl 24 at turn 20,398, move 2,710, score 90,275 (the highest so far): starving, it prayed at "about 9 times in 10",
the prayer failed, and a revived troll killed it.

| Problem (legs) | Revision 22 |
|---|---|
| `pray` offered, as the only action, after a prayer answered in anger (g93 11; g92 34) | never offered again once the god is angry, with the reason; the Prayer line says so (replayed at g93 move 813: after the failed prayer every other action is offered and `pray` is not) |
| "about 6 times in 10" for a prayer 0-300 turns after the last (g93 7, 11; g92 34) | NetHack's own odds: 1 in 4 at once, 4 in 10 at 100 turns, half at 200, 2 in 3 at 300 |
| Starving left `pray` alone "because prayer is safe now" when it was a gamble (g93 11) | only when prayer is safe |
| Just-killed corpses "age unknown" while hungry (g93 6, 9, 10; also g92) | a monster killed in `fight_` dates its corpse on its square (not confirmed on a replay: the corpse was not in view afterwards) |
| `sit_on_throne` still offered after the throne vanished (g92 31) | forgotten |
| "AN UNSEEN MONSTER is on you" with it 3 squares away (g93 4; g92 32, 33) | only when adjacent |

The 9-in-10 figure that `opus-g92` relied on at 614 turns is what NetHack's timeout gives (0.89 in a simulation);
that failure was the one in ten, or Luck lowered by an angered peaceful (not tracked).

### Second pass: the rest of both games' reports (still revision 22)

The owner asked for every reported problem to be fixed before the next game. Replays below are on the games' own
moves with the revision switched at that move.

| Problem (legs) | Revision 22 | Checked |
|---|---|---|
| Results that didn't match the status line while blind: "rested 7 turns, HP 69" then 29; a `fight_` stop line at 42 with the status at 21 (g92 31, 34) | the view looked at the floor with `:` on every move, and blind that means feeling the floor, which takes a game turn of attacks. Blind, the view no longer looks; `feel_here` does it on request and ON THIS SQUARE keeps what was felt | replayed at g92 moves 2411 and 2708: result and status agree |
| Monsters that flee, shoot or hit unseen are not in the list (g92 31, 32, 33; g93 10) | a line names every monster the last messages mention that the list lacks, and an unseen "It" that hit you | line seen in scripted games only |
| An invisible monster listed without the word (g92 31, 32) | marked INVISIBLE for 60 moves after a message says so | not replayed |
| `search_hidden` searching walls beside the dead end it lists (g93 1) | a walk to it that was interrupted put it on a 40-move "try elsewhere" list; now 6 moves, and NAVIGATION leaves out a spot while it is skipped | cause found by replay at g93 moves 47 and 95; the new timing not replayed |
| A dead end given up after 15 turns; the door was found 3 turns later (g93 2) | dead ends get 30 turns in one action and stay first until then | not replayed |
| Walks and searches stopped by a gas spore next to you (g93 4) | a gas spore stops neither | replayed at g93 move 293: `goto_downstairs` arrives |
| No throw of the wielded dagger (g93 5, 7) | offered when it is the only dagger, with the cost | replayed at g93 move 352 |
| Hand-thrown arrows "do little damage" (g93 8) | "mostly misses and does 1-3" | replayed at g93 move 352 |
| A missed missile shown "under" its target, with a corpse's age (g93 4, 7; g92 32) | recorded only where it hit; a miss says it flew on | not replayed |
| `approach_` walked into a nymph's reach (g93 5) | stops 2 squares from a thief | replayed at g93 move 381 |
| Lycanthropy not shown; a prayer that only healed HP noted as a cure (g93 6) | its own line until "You feel purified"; the pray text says only the worst trouble is certain | line not replayed (the fever came before the switch) |
| `fight_` went on through a wererat's change to rat form (g93 7) | stops, with the reason; also when put to sleep | replayed at g93 move 530 |
| `fight_` lost 26 of 55 and 58 of 113 before the 60% line (g93 9; g92 33) | stops once a fight has cost a quarter of maximum HP | not replayed |
| `fight_` and `zap_` offered while Overloaded (g93 7) | everything the game refuses is withheld from Overtaxed up, with a LOAD line | replayed at g93 move 482 |
| `engrave_test_` for a wand known to be empty (g93 6, 9) | withheld | not replayed |
| Unknown potions and scrolls never offered with monsters near (g93 9, 10; g92 31, 34) | offered unless a hostile is on you (or you stand on Elbereth); a reason whenever withheld, blindness included | reason lines replayed at g93 move 651 and g92 move 2708 |
| A misspelled Elbereth not retried with a monster adjacent (g93 10) | one retry at 50%+ HP | not replayed |
| Just-killed corpses "age unknown" (g93 6, 9, 10) | (first pass) | replayed at g93 move 437: the jackal corpse reads "fresh, died 6 turns ago" |
| A raven killed blind dated 5,900 turns old (g92 32, 33) | a blind kill of a monster the list names dates its corpse | not confirmed: the replay diverges once blind views stop costing turns |
| No hint to eat before praying for something else; no warning before fainting (g93 10; g92 34) | the pray text says prayer won't fix Hungry; a HUNGER line when Weak or Fainting | HUNGER line replayed at g92 move 2708 |
| `pray` not offered at 5 of 55 HP, without a reason (g93 7) | the reason, with the real odds | not replayed |
| Smaller: unknown amulets, troll corpses, attacking from Elbereth ("hypocrite"), blind walking | a warning each | not replayed |
| Smaller: a pet's kill left in RECENTLY SEEN; a thrown dagger landing on your square not listed; "There is an open door here" from a square passed; FOOD counting letters; poisonous corpses offered when not hungry; `rest_full` advising Elbereth while on it; searches on Elbereth stopped by a far-off @ | fixed | not replayed |
| Items under a pile's top item (g93 1, 4) | a pile you stood on is remembered and listed; ITEMS IN VIEW says a square shows only its top item (what lies under a pile never visited can't be known) | header replayed |

Not fixed, and why: no action to walk to a chosen map square, and a boulder on the map's top row (g93 1: a design
gap since `opus-g86`, not a quick change); `explore_2` reporting "arrived" short of its target and walking next to a
gas spore (g93 2, 3: not reproduced); `explore_auto` missing after an unlock (g93 2: looked at, cause not found);
no HITS HARD for an armed gnome lord (g93 4: the table has no entry for weapon damage on small monsters); a wand
seen zapped by a monster still "could be anything" (g93 6); a zap that seemed to move the player (g93 7) and a
hobgoblin's reported position (g93 8: neither reproduced); Aleax unknown to `lookup` and shown as another monster
(g92 31: it copies your shape); a Nazgul's sleep breath stopping rests for a sleep-resistant player (g92 33:
resistances are not tracked); no second engrave test on an engraved square (g92 32); the thrown-dagger "lost in
water" case, which needs the terrain under a monster.

## opus-g94 (revision 22)

`opus-g94`: a lawful human Valkyrie on seed 94, 30 legs (the relay's limit). Alive on Dlvl 27 at move 2,400, turn
16,523, XP level 12, HP 85/85, AC -10, score 85,527; deepest Dlvl 28. It lost 150 moves to hidden stairs on Dlvl 1-3
and a detour to Mines' End, dug down with a wand of digging, got Excalibur on the first dip, and reached Medusa's
level (Dlvl 28) at move 1,905. There it put on an unknown ring that was a cursed ring of levitation: for 250 moves it
could neither cross the water (no move onto water was offered) nor pray the curse off (`pray` was not offered).
Once the ring was uncursed the interface still would not cross water, and back on Dlvl 27 a giant threw a boulder
onto the downstairs.

| Problem (legs) | Revision 23 | Checked |
|---|---|---|
| No move onto water while levitating (26-30) | with a levitation ring or boots worn, water and lava are floor for `move_`, `walk_`, `goto_` and explore; water is never itself an explore target | replayed from move 2,325: `goto_I3` and `explore_1` walk 10 squares across the water and the explore targets are the far shore |
| No "Lev" in the view; `go_down_stairs`, `pick_up_all`, `eat_corpse_here` offered while levitating and failing (27-30) | a YOU ARE LEVITATING line; nothing that needs the floor is offered, with the reason; the item can't be taken off over water | replayed at move 2,325 |
| `pray` not offered for a cursed ring of levitation (26-28) | it is a major trouble: offered when prayer is safe, and the text says so | not replayed |
| "ACTED LAST MOVE BUT NOT IN THE MONSTER LIST" named the monster just killed (20 legs) | names the messages say died, exploded, fell or changed shape are left out, and dropped from RECENTLY SEEN | not replayed on a kill; scripted games only |
| Elbereth shown intact after attacking from it; a corpse listed after it was eaten (6, 7, 15, 24, 25) | the floor is looked at again after every action (it was cached by game turn, and a fast character's kill takes none) | not replayed |
| Bear trap: "caught" shown after "You finally wriggle free"; straight pulls count 1 time in 5 (2, 12) | the message is read; `pull_free` pulls diagonally until free | scripted game: free in 4 to 7 turns, flag cleared |
| No way to push or break a boulder; a boulder on the stairs with `descend` still offered (2, 10, 11, 30) | `push_<direction>` keeps pushing; `zap_<wand>_<direction>` with striking or digging at an adjacent boulder; NAVIGATION names a boulder on the stairs and `descend` is withheld | replayed from move 2,400: the line, `push_south` and `zap_h_south` appear beside it. The zap said "Nothing happens": that wand of striking is empty, so this game's stairs stay blocked |
| `explore_1` listed but "not allowed now" (12, 23, 24) | found: a failed `explore_1` blocked the name for 5 moves while the numbering moved on to another target. Not blocked by name any more | not replayed |
| Minetown's shops and a Mines trap shown on main-dungeon Dlvl 7 and 11 (12, 14) | shops, traps, items, corpses and searched squares of a level are forgotten when the same Dlvl of another branch is entered | not replayed |
| `dig_down` never offered with a dwarvish mattock (3, 5) | found: a mattock is a weapon, not a tool. Offered, with the shield off | not replayed |
| CROWDED said "no diagonal attacks through a door" while monsters hit across one (14, 19, 20, 21) | doors no longer count as cover from diagonal attacks | not replayed |
| A yellow light's explosion called a breath attack (7, 24) | its own line | not replayed |
| No walk along an explored corridor: 25 and 50 single steps (10, 11) | `walk_<direction>` walks a straight line of 4 or more squares, offered in corridors and when there is no explore target | scripted games |
| Mines' End not named; stairs under a gold pile searched for over 200 moves (9, 21) | a NAVIGATION line for each when no exits are left | scripted games (the items line) |
| Smaller: `remove_` for a ring known to be cursed, `read_` for a cursed spellbook, `quaff_healing` at 83/85 HP, a throw that "hit" and "missed", the list of 12 monsters with no count of the rest, "prayer is safe now" beside "9 times in 10", fleeing advice from hallucinated speeds, a fresh corpse that was "Rotten food!" | withheld, reworded or explained | not replayed |

Not fixed, and why: monsters remembered behind a closed door or in the dark are listed as if seen (15, 20, 23: the
game's map does not tell the two apart; the list now says so when it is cut); `explore_N` going somewhere other than
its listed target (13, 19, 20, 22, 23, 25: not reproduced); walks stopping on Minetown's background messages and on
every food item (6, 7, 21); no throw or approach at a monster far down a corridor (1, 17); monsters that only water
separates from you are tagged as threats and block `wait_long` (28); a large box lost from the view after its trap
went off (16); statues not marked on the map (4); several `@` in Minetown (4); a monster's AC is its base AC, without
the armor it wears (3); fleeing monsters are not marked (9); `kick_door` with no warning on arrival in Minetown (4);
turn counters that don't advance for a fast character (17, 18, 22: that is the game); the identify menu (9); stale
"You see here" and door messages after a walk (18, 21, 30).

Where game 94 stands: its only way down is the Dlvl 27 downstairs, which are under a boulder in a corner. Its wand of
striking and wand of digging are both empty, so on revision 23 it can cross Medusa's water but cannot get back down
to it.

## opus-g95 (revision 23)

`opus-g95`: a lawful human Valkyrie on seed 95, 9 legs. Dead on Dlvl 14 at move 660, turn 6,287, XP level 8, score
7,261. It got Excalibur on the third dip, fell through a trap door to Dlvl 10, found a pick-axe and a magic marker,
and reached Dlvl 14 at move 613. There a winged gargoyle took 44 HP in two rounds, an unseen monster's wand of
lightning took 39 more and blinded it, and at HP 15/93 with a prayer unused for 5,200 turns the interface refused
`pray` ("above 1/7 of your maximum (13)"). It swung once more and died.

The refusal was wrong. NetHack 3.6's `critically_low_hp` (read in the NLE 1.3.0 source, `src/pray.c`) uses 1/5 of
maximum HP at XP level 1-5, 1/6 at 6-13, 1/7 at 14-21, 1/8 at 22-29, with the maximum counted as at most 15 per
level. The harness had used 1/7 for every character since revision 1. Replayed from move 659 on revision 24, `pray`
is offered and the answer is "You feel much better": HP 93/93.

| Problem (legs) | Revision 24 | Checked |
|---|---|---|
| `pray` refused at HP 15/93, XP level 8 (9) | the game's own low-HP rule; the Prayer line and the refusal show the exact number | replayed from move 659: `pray` offered, HP 15 to 93 |
| HITS HARD "38 a turn" for a winged gargoyle that can do 48 a round at speed 15 (9); no figure for a large mimic (1) | a table built from the game's `monst.c`: all melee dice at their maximum, +8 per weapon attack, times speed over 12; shown from 15 a turn up | replayed at move 641: the gargoyle reads 60 |
| `engrave_elbereth` refused in doorways, offered in some (1, 5, 7) | the game allows engraving in a doorway; the revision 7 rule is dropped (stairs, fountains and altars stay refused) | replayed at move 497: "Elbereth engraved" in a doorway |
| `fight_M1` on a killer bee stopped after one swing with no reason (4) | found: "The killer bee stings!" matched the pattern for a kill | replayed at move 308: three swings and the kill |
| Books dropped on an altar, and armor shed by a polymorph, not listed and no pick-up (4, 6) | found: the view looked at the floor only after stepping onto an item. It now looks after anything is dropped or falls off | replayed at move 287: both books listed with `pick_up_1`, `pick_up_2` |
| `apply_v` (magic marker) answered "write on what?" by itself: "That is a silly thing to write on" (4, 5, 6, 7, 8) | `write_<scroll>` for the useful scroll types found in the game's discoveries list, written on an unlabeled scroll; plain `apply_` of a marker is gone | replayed at move 322: `write_enchant_armor` gave "C - a scroll of enchant armor" |
| `dig_down` with another weapon in hand stopped at "In what direction do you want to dig?" (7, 8) | found: "You now wield a pick-axe.--More--" came first | replayed at move 512: dug for 3 turns |
| No `drop_` for the pick-axe, so no shop could be entered (7, 8) | offered on a level with a known shop or a shopkeeper in view | replayed at move 560: `drop_J` offered |
| `explore_1` listed in NAVIGATION but not offered (3, 8) | found: an `explore_1` that ended at a locked door was blocked by name for 5 moves (revision 23 fixed only the no-progress case) | replayed at move 229: offered |
| No `@` on the map while invisible (6, 8) | drawn by the harness | replayed at move 433 |
| A kobold form shown as "HP 1/1" with `pray` offered (6) | found: the form was read from the character's own map square, which is empty while invisible. Now also read from the status line's HD | replayed at move 474: the POLYMORPHED line shows, `pray` is not offered |
| "Dlvl 4: downstairs FOUND" with only the Mines stairs known (3) | the line says only the Mines stairs are found | replayed at move 211 |
| A hostile white unicorn with no warning for a lawful character (6) | tagged as your own alignment's unicorn: killing it costs 5 Luck | replayed at move 433 |
| "SOMETHING OUT OF SIGHT IS SHOOTING" with the thrower listed (1) | not when the message names a listed monster (a pet stood in the line) | not replayed |
| Smaller: `pick_up_all` on a cockatrice corpse without gloves (6), an acidic corpse unmarked (6), the rotten-food note on lizard corpses (5), unlabeled scrolls called unknown (5, 7), the mimic text promising a throw (1), no tag for monsters that hold on (1) | each changed | not replayed |

Not fixed, and why: old unseen-monster marks listed as monsters while blind and left on the map afterwards (2: the
game draws them; telling a stale mark from a live one needs its own bookkeeping); the identify menu answered by hand
(2); `approach_` walking into a pet (3); no `approach_` at a monster 13 squares off (1); `search_hidden` saying
"nothing found" after it found a door, and a dead end missing from its list (1, 4); an explosion listed as a trap
that went off, and hallucinated item names kept after it ended (4); an eaten corpse and a picked-up pick-axe still
listed where they lay (6, 7); a mummy's corpse dated as a gnome's (7); walks stopping at every step beside a
monster that won't fight (6); a walk begun while blind runs until HP drops (9: that is the walk's stop rule); no
action to throw a gem at a unicorn (7); `kick_door` offered with a shopkeeper on the level (1); `force_box` without
the blade warning for Excalibur (3); the web listed twice and `explore_auto` not stopping on a scroll (8); the
engraving text in the view differing from the message (9).

Players sent two commands in one message in six of the nine legs, against the one-action rule; the template already
forbids it.

## opus-g96 (revision 24)

`opus-g96`: a lawful human Valkyrie on seed 96, 18 legs. Dead on Dlvl 27 (the Castle) at move 1,388, turn 9,187, XP
level 11, score 57,278, the third-highest so far. It got Excalibur on its sixth dip (Dlvl 7), dug down with a
mattock from Dlvl 18 to 27 in one leg, opened the drawbridge with a wand of opening and fought the Castle's
garrison one at a time from the upstairs. A prayer at 8 HP worked (revision 24's threshold). At 81/97 HP it stepped
off its safe square for a wand of cold with a soldier two squares away, was put to sleep, and a xorn killed it.

| Problem (legs) | Revision 25 | Checked |
|---|---|---|
| `explore_auto` stopped on an item with "pick it up", but no ON THIS SQUARE and no pick-up (5, 10, 14) | every view looks at the floor | replayed at move 395: the amulet on the stairs is listed with `pick_up_all` |
| "There are many objects here" with one item listed (18; also games 92 and 93) | found: a long pile is listed on full-screen pages with no header, which the look did not read | replayed at move 1,375: 12 items listed |
| The identify menu answered by hand, up to 10 moves for 3 items (4, 5, 7, 9, 11, 15) | `identify_<letter>` for up to 10 unidentified things | replayed at move 557: one move, "D - an uncursed amulet versus poison" |
| Climbing out of a pit took one move per turn (4, 16) | `climb_out` | replayed at move 1,242: out in 4 turns, one move |
| The drawbridge was not named and no zap at it was offered (17) | a Castle line; `zap_<wand>_<direction>` in line with the raised bridge | replayed at move 1,310: the line and `zap_H_east` |
| The Quest portal level looked like "Dlvl 14 (branch)" with no way back explained (12) | the branch is named, with a line on returning by the portal | replayed at move 947 |
| The player's own mattock outside a shop door, and darts in the corridor, tagged "for sale" (2, 6, 15) | a shop is its room's floor rectangle, without the square inside the door | replayed at move 414: no tag on the mattock |
| No `fight_` inside an ochre jelly (13) | offered inside any engulfer | replayed at move 1,008: two blows, jelly dead |
| `fight_M1` while stunned walked a square away (15) | `fight_`, `approach_`, `throw_` and aimed zaps are withheld while stunned | replayed at move 1,122: none offered |
| `sit_on_throne` never offered on a throne under objects (11) | the look's "There is an opulent throne here" is remembered | replayed at move 864 only as far as "not with a hostile within 2 squares" |
| Another monster's "triggers a trap" logged as a trap under the player (9) | such sentences are left out | replayed from move 707: the false trap is no longer listed |
| A diagonal gap stayed closed after "You are carrying too much to get through", with no reason shown and no `drop_` for spare weapons (6) | a reason line, `drop_` for everything unworn, and the gap is tried again after a drop | not replayed |
| Smaller: `put_on_` warning of strangulation for an identified amulet versus poison (7-10), `dig_down` "about 5 turns" (5, 7, 16), `wait_long` running past the turn prayer became safe (9), "Do you wish to teleport?" by hand (16), `take_off_` of armor under a cloak (7), "asleep or waiting?" on a monster that had just bitten (8, 17), "The dagger hits it" with no unseen-monster warning (17), no figure for a small mimic (1), `kick_door` after "Closed for inventory" (2), the locked-door text not mentioning the key (11, 14) | each changed | not replayed |

Not fixed, and why: the last move's result says nothing of the death (18: the game ends while the next view is
being built; the cause is in the final screen that `status` returns); visible exits missing from the explore list,
mostly doors touching the square diagonally (1, 12, 15); corpses of monsters just killed shown as "age unknown" (1,
10); HITS HARD overstating armed monsters that hold a small weapon, which stops `fight_` after each swing (2, 4);
`explore_auto` walking past new items (1, 5, 12) and `explore_N` ending away from its listed target (12, 16); a pet
disguised as an item, and a mimic posing as shop stock, listed as items (1); a teleport trap not reported (2); zaps
with no visible effect say little, and a wand's use is not inferred from what it did (3, 13, 14); `throw_` at an
unseen monster vanishing (3); ITEMS IN VIEW capped at 8 (6); `approach_` and walks stopping on harmless messages (9,
12, 13, 17); CROWDED missing a nearby square that helps (8, 11); a kill made while invisible left in RECENTLY SEEN
(11); `unlock_door_` not offered at some locked doors (14); no boulder as an explore target and "no unexplored
exits" behind boulders (8, 16); stale items and a stale unseen-monster mark (7, 14, 18); no throw of gold or potions
(18); no pack weight shown (17).

Players sent two commands in one message in 14 of the 18 legs.

## opus-g97 (revision 25)

`opus-g97`: a lawful human Valkyrie on seed 97, 14 legs. Dead at move 1,096, turn 7,123, XP level 11, score 47,794;
deepest Dlvl 25 (the Castle). It got Excalibur on the first dip, lost a shield of reflection to an unknown scroll
(destroy armor), dug down past Medusa from her arrival island, and reached the Castle at move 958 with no wand of
opening and no levitation. With the drawbridge shut it climbed the Castle's upstairs at 94/94 HP. Those stairs come
out beside Medusa on Dlvl 24, and her gaze turned it to stone on arrival. Nothing in the view said so.

| Problem (legs) | Revision 26 | Checked |
|---|---|---|
| `go_up_stairs` in the Castle with no Medusa warning (14) | withheld unless blind or wearing reflection, with the reason | replayed at move 1,096: not offered, reason shown |
| `sit_on_throne` not offered on a throne under a pile, on revision 25 (9) | found: the throne line is printed above the list's header, which the look skipped | replayed at move 678: offered |
| The 12-monster list left out monsters next to the player in a zoo (8, 11) | adjacent monsters come first | replayed at move 825: floating eye, kobold mummy and leprechaun listed |
| No `zap_K_east` at the drawbridge for an unknown wand (13, 14) | offered for unidentified wands | replayed at move 1,014 |
| `climb_out` always went north (14) | `climb_out_<direction>` | replayed at move 1,093: south, out in 3 turns |
| A carrot never offered while blind: about 55 moves blind (8) | `eat_` for a carrot while blind | replayed at move 576 |
| `move_south` onto a known level teleporter with no warning (7) | the step's description names the trap | replayed at move 556 |
| `engrave_elbereth` offered on an altar under an item (7) | withheld | replayed at move 546 |
| `fight_M1` at another monster while held by a mimic: 12 wasted tries (9) | the game allows only the holder to be attacked: the fight stops at once and says so | replayed at move 683: one try, then stopped with the reason |
| Steps and walks refused onto a clear square, probably an old unseen-monster mark (13, 14) | marks older than 5 moves with no attack no longer block; a walk strikes at one and goes on | not reproduced: the mark tested at move 1,010 was a real monster. The strike itself is not replayed |
| "Many objects here" with one item listed (14) | not a listing bug: the message came from a square walked over. Such messages are now marked "(passed a pile on the way)" | replayed at move 1,047 (cause only) |
| Smaller: goblin "HITS HARD 12" (1), "HOLDS ON" stated as certain (2), `read_` of teleportation while confused (13), "trouble removing" by hand (10), no reason for missing `eat_` (8) | each changed | not replayed |

Not fixed, and why: a shopkeeper in the door stops walks, and `descend` waited beside a mimic (1, 2); selling
needs `key_y` and thrown items are sold to the shop without warning (1, 2); `explore_auto` walks past items (4);
`eat_corpse_here` missing for a fresh violet fungus (4); `search_hidden` re-searching overlapping squares and losing
a dead end after an interruption (6); "last ate" not updated after an interrupted meal (5, 6); nothing but `pray`
and `eat_` while Weak (6); `wait_long` not stopping when hallucination ends (6); a magic portal not listed among the
traps and a walk ending on it (7); blind exploring a square at a time (8); a blocking monster not named when an
explore target can't be reached (5, 8); a pit found by searching listed as an unseen monster (9); graffiti with a
question mark taken for a prompt (9); a boulder push reported as 0 squares (9); no sideways digging (14);
`dig_down` offered in the Castle before its drawbridge is seen (12); monster detection results not shown (13);
stale item piles after a monster took things (11); the zoo listed under shops (11); no zap or throw at a monster in
line beyond 3 squares in one case (11); `goto_` failing on a walked route (14: not reproduced).

Players sent two commands in one message in 12 of the 14 legs.

## opus-g98 (revision 26)

`opus-g98`: a lawful human Valkyrie on seed 98, 7 legs. Dead on Dlvl 7 at move 545, turn 4,675, XP level 7, score
2,507. It spent 14 dips at the Oracle's fountains without getting Excalibur, lost its shield to a nymph, and on the
third dip at a Dlvl 7 fountain brought out two water moccasins. It fought them in the open, prayed successfully at
10 HP, and on the next move a bite's poison killed it outright at 73/73 HP. This is the third game lost to the
Excalibur dip (after games 88 and one earlier).

NetHack's source gives the odds: a poisonous bite that lands poisons 1 time in 8 (`mhitu.c`), and 1 poisoning in 30
is fatal whatever the HP (`attrib.c`), unless the character resists poison. Nothing in the view said so.

| Problem (legs) | Revision 27 | Checked |
|---|---|---|
| No warning that poison can kill at any HP (7) | the POISONOUS tag gives the odds for monsters whose bite poisons, and says "corpse" for the others; the dip's text names the deaths | replayed at move 535: the moccasin's tag |
| Weak with a safe prayer: only `pray` and `eat_`, with snakes biting or a wand zapper in line (3, 7; also game 97) | every action stays when a hostile is within 8 squares | replayed at moves 198 and 535: the other actions are offered |
| `engrave_elbereth` "1 in 4 misspelled" while stunned: 26 tries failed (6, 7) | the game's own odds: right 1 time in 14 stunned, 1 in 5 confused, 1 in 3 blind; withheld while hallucinating | replayed at move 494: the stunned odds are shown |
| `explore_auto` walked past a newly seen wand (4; also games 96 and 97) | it stops when a wand, ring, amulet, scroll, potion or spellbook comes into view | replayed at move 287: stopped, "a wand came into view 4 west" |
| `wield_` offered with a cursed sword welded to the hand (5) | withheld, with the reason | replayed at move 344 |
| The Woodland-elf had no damage figure (5) | HITS HARD is shown from a quarter of maximum HP | replayed at move 398: "up to about 16" |
| `lookup "Woodland-elf"` found nothing (6) | found: the search lower-cased the question. The lookup command now ignores case (views keep the old search, for replays) | run by hand |
| The last act of a leg printed no view (1, 2; also game 97) | the final view is printed, without the action list | not run in a relay yet |
| `descend` went to the Mines stairs without saying so (3) | its description says when the stairs lead to the Mines, or may | not replayed |
| "Last ate" ignored partial and interrupted meals (3, 6; also game 97) | those messages count | not replayed |
| `fight_M2` made four attacks while being bitten by a poisonous snake (7) | the fight stops when a poisoning is reported | replayed at move 545: the fatal bite came with no earlier poisoning message, so it could not stop this one |

Not fixed, and why: no hint which step lines up a throw, and no `approach_` at some visible monsters (1, 2);
`search_hidden` in a shop and its choice of spots (2); a shop floor square listed as an unexplored passage (2); the
kick warning naming every locked door on a level with a shopkeeper (2); a walk along a zapper's row (3); a wand
user's tag not naming the wand after it was zapped (3); `descend` across a known bear trap (4); a held monster
missing from the list after a prayer (5); no zap of an unknown wand at a locked door (5); a dead yellow light left
in RECENTLY SEEN (5); Elbereth smudged during a rest with no cause shown (5); `dip_for_excalibur` withheld until
prayer is certain while the Prayer line says 9 in 10 (6: intended); no tags for a barrow wight's level drain (7);
`explore_auto`'s two stretch counts (4).

Players sent two commands in one message in five of the seven legs.

## opus-g99 (revision 27)

`opus-g99`: a lawful human Valkyrie on seed 99, 2 legs. Dead on Dlvl 4 at move 116, turn 1,135, XP level 3, score
451: the shortest game of the series. It rested in an open doorway at 24/34; a wererat bit it (lycanthropy) and
summoned sewer rats. It killed the wererat, fought two more rounds from 16/34 with three rats beside it, and then
spent its last two turns on Elbereth, which came out misspelled once. Prayer was offered for the lycanthropy, but
at 9 and 7 HP it would not have healed (the line at XP level 3 with 34 maximum HP is 6).

| Problem (leg) | Revision 28 | Checked |
|---|---|---|
| No figure for what several weak monsters do together (2) | a TOGETHER line with the sum, and "one bad turn can kill you" when the sum reaches your HP | replayed at moves 114 and 115 |
| `fight_M3` ran two rounds from 16/34 with three rats adjacent (2) | below 60% with two or more hostiles beside you it stops after each round | replayed at move 114: one round, stopped at 12/34 |
| `pray` did not say HP was above the healing line (2) | it says so when HP is at or below half and above the line | replayed at move 114 |
| The were tag did not name the summoning (2) | added | not replayed |
| A zombie's corpse "died 1000 turns ago" on turn 53 (1) | "long dead before it rose" | replayed at move 7 |
| Only the last 8 notes shown (1) | 12 | not replayed |

Not fixed: no action to throw food at a hostile pet-type animal (2); were-creatures' damage figure of 16 is their @
form with a weapon, too high for the animal form (2); `explore_3` walked past a tripe ration (1); items diagonal to
a door listed as 1 step (1); a shop without its shopkeeper in view not recognised (1).

## opus-g100 (revision 28)

`opus-g100`: a lawful human Valkyrie on seed 100, 21 legs. Dead on Dlvl 29 (the Castle) at move 1,664, turn 7,897,
XP level 11, score 74,861: the third-highest score and equal to the depth record. It dug down from Dlvl 3 to the
Castle with a pick-axe, killed Medusa blindfolded, and destroyed the drawbridge with a wand of striking. It then
fought the garrison while floating over the moat on a ring of levitation; a soldier's wand of lightning destroyed
the ring, it fell in, crawled out blind on the castle side, and was killed at 23 HP.

The harness cost this game most at Medusa: revision 26 took the level above the Castle to be Medusa's. Here Medusa
was on Dlvl 27 and the Castle on 29, so Dlvl 28, an ordinary maze, was explored blindfolded for about 150 moves
(legs 16 to 19) and the Castle's upstairs were refused without a blindfold.

| Problem (legs) | Revision 29 | Checked |
|---|---|---|
| Dlvl 28 called Medusa's level; Castle upstairs refused (16-20) | no inference from the Castle; the stairs are withheld only when the level above is Medusa's or unvisited | replayed at move 1,474 with Medusa's level set to 27 by hand: `go_up_stairs` is offered. A replay from before the Castle was first seen diverged, so the missing inference itself was not confirmed on game moves |
| `fight_` stopped after every swing beside sleeping monsters, and its figure differed from TOGETHER (8, 12, 13) | the stop needs HP lost in that round; TOGETHER leaves out monsters still for 3 moves that did nothing | replayed at move 968: stops only after a bite, "this round cost 4 HP" |
| Wearing armor reset "last ate" to 0 (1, 5, 11, 16, 17): a revision 27 slip | only "You finish eating" counts | replayed at move 36 |
| Wrong POISONOUS BITE tags: homunculus, giant beetle; vampire bat missing (4, 9, 10, 12, 19) | the list is read from `monst.c` | replayed at move 1,510: the beetle reads "corpse" |
| `fight_` stopped when a slow monster "turns to flee" but stayed (9, 12) | it goes on | replayed at move 647: two swings, killed |
| No `put_on_` or `wield_` as an orc-captain, so the levitation ring was unusable (17, 18) | forms with hands keep rings, amulets and weapons | replayed at move 1,330 |
| `dig_down` offered in the Castle (13, 14) | withheld there and where the game said the floor is too hard | replayed at move 1,055 |
| Walks stopped when a monster picked something up, on "You feel agile!", and floating over a pit (3, 7, 16, 21) | those messages are ignored | not confirmed: the replayed walk at move 1,625 stopped for a thrown dagger, which is right |
| `remove_d` (levitation) offered over the moat (21) | withheld over water | not replayed |
| After `dig_down` made a pit the view did not say so (12) | a dug pit counts | not replayed |

Not fixed (the main ones): walks cross a known pit when it is the only way, with no warning (6, 13, 14, 15, 18, 20);
`climb_out_` offered in two directions only (14, 15, 18); no zap or throw at monsters in line beyond the three
nearest (12, 20, 21); "asleep or waiting?" on awake monsters and missing on sleepers (10, 11, 12, 21); blind
exploring needs a `wait_turn` before each step and `explore_1` walks back (16-19); a dried-up fountain stays
listed and one fountain is listed twice (6, 7); eaten corpses still listed (6, 9, 10, 19); Medusa's corpse missing
from the square's list while `pick_up_all` tried to lift it (20); a bag's menu must be answered by hand (11, 14);
no towel as a blindfold, no lamp rub, no statue breaking (1, 15, 20); a stinking cloud scroll's placement is
cancelled (10); a chest trap recorded as a floor trap (8); `search_hidden`'s choice of spots (2, 3); the 12-monster
list dropping an Elvenking for bugbears (10); a wand named by the engrave test still shown by its look (13, 21);
wounded legs not named as the cause of Burdened (11, 13).

Players sent two commands in one message in 19 of the 21 legs.

## opus-g101 (revision 29)

`opus-g101`: a lawful human Valkyrie on seed 101, 30 legs. Alive at the relay's limit: Dlvl 25 (the Castle), move
2,400, turn 27,113, XP level 11, HP 70/70, score 63,992. It reached the Castle at move 1,168 by digging past Medusa
and learned the knock spell there, which lowers the drawbridge. From then until move 2,400 it stood before the
raised bridge: the interface had no action to cast a spell. Every one of the last 16 reports names this as the
blocker. It lived on prayers for hunger.

| Problem (legs) | Revision 30 | Checked |
|---|---|---|
| No cast action for a known spell (15-30) | `cast_<spell>` actions with the game's fail rate and Pw cost; a spell that fails 100% as dressed is listed with the reason | replayed at move 2,400: knock is listed as failing 100%; after taking off shield, cloak and mithril it is offered at 57%, and `cast_knock_east` gave "You see a drawbridge coming down!" |
| `wait_long` runs on after Elbereth smudges (25-28) | it stops, as `rest_full` does | not replayed |
| `wait_long` missing while Hungry, with no reason (4, 6, 22-24, 26, 28) | offered while Hungry; it stops at Weak | not replayed |
| `fight_` stopped for a poisoning the character resists (10) | it does not | not replayed |
| The Castle text does not name knock (30) | it does | replayed at move 2,400 |
| "unexplored unexplored spot" (11) | fixed | not replayed |
| Old corpses called "dead before it rose as a zombie" (17): a revision 28 slip | "old, long dead" | not replayed |

Not fixed (the main ones): no zap or throw at a xorn inside a wall square (20, 21, 23); wands can be dropped only
when the pack is full or the character Burdened, and cannot be zapped at floor items (16, 18, 20-23); "asleep or
waiting?" on awake monsters, and sleeping soldiers counted as active (12, 26); stale unseen-monster and RECENTLY
SEEN lines after a kill (6, 8, 19, 25, 28); a walk into a peaceful or unseen monster (25, 28); `explore_N` ending
away from its listed target (10, 13, 14); `explore_auto` stopping for an item just dropped (9, 15, 17) and not for
food (1, 3); held by a monster, flee and stairs still offered (10); the level-teleport prompt takes no digits (16);
a bag's and the incubus's prompts answered by hand (12, 19); worn gloves shown "(being worn; slippery)" treated as
not worn (24); no reason shown when `eat_corpse_here` is withheld (3, 7, 29); NAVIGATION suggesting hidden stairs
in the Castle (15, 27-30).

Players sent two commands in one message in 27 of the 30 legs.

## opus-g101 leg 31 (revision 30)

Switched to revision 30 at move 2,400. `cast_knock_east` lowered the drawbridge on the first try (move 2,404).
The player fought the garrison from the upstairs (six soldiers, a lieutenant, an invisible lich, two ogres), an
umber hulk dug through the wall, a prayer at 7 HP worked, and at 22/70 it climbed to Dlvl 24 and was stoned by
Medusa (move 2,450, turn 27,238, score 73,002).

Fixed in revision 31: `go_up_stairs` carried no Medusa warning. Revision 29 offered the Castle's upstairs once
the level above had been visited; Dlvl 24 had been passed through in 3 moves without seeing her. The stairs are
now withheld unless Medusa was seen on another level. Replayed with a switch at move 2,440: withheld at move
2,450 with the reason; no difference before that move.

Not fixed: the first part of a 30-item pile missing from ON THIS SQUARE (2,432-2,433) and `pick_up_N` stopping
at 20; the invisible-monster warning one move after its death (2,439); a crumbled boulder still listed (unsure).

## Batch opus-g102 to opus-g106 (revision 31, no changes in between)

| Game | End | Deepest | Moves | Score |
|---|---|---|---|---|
| 102 | dead: soldier ants after a yellow light's blindness | 8 | 448 | 3,678 |
| 103 | alive at the cap, outside the Castle's raised drawbridge for 870 moves | 28 | 2,400 | 107,741 |
| 104 | dead in the Castle: storm giant with a wand of fire, and a xorn | 26 | 1,236 | 49,026 |
| 105 | alive at the cap in Gehennom (Medusa killed, drawbridge destroyed, Valley crossed) | 28 | 2,400 | 213,650 |
| 106 | dead: vault guard, no way to drop gold | 2 | 16 | 54 |

All 83 leg reports were tallied by problem. No report blames a death on false information. Revision 32 takes only
the groups that blocked play in more than one game:

- no `drop_` unless Burdened (16 legs, four games; fatal in 106; wands could not be polypiled in 105);
- the Castle's upstairs: revision 31 refused them in 105 for five legs although Dlvl 24 was an ordinary level
  (Medusa on 21 had been bypassed by digging and so never "seen"); in 103 they needed a blindfold and the towel
  could not be put on (nine legs);
- wands: a recharged wand kept its "empty" mark (103); no zap of an unknown wand at a door (13 legs);
- walks along the moat and over known traps (11 legs, 3 to 18 HP each);
- automatic answers: the Castle wand of wishing's charge lost to an engrave test (105), a bugle played (104).

Water seen per level in six replayed games (100, 101, 103, 104, 105, 94): Medusa's level 316 to 715 squares on
the first view, every other level 0, the Castle's moat at most 94. The threshold is 100.

Checked on replays with a switch to revision 32: `drop_gold` at 106 move 8 (drops 164 gold; gold pick-ups hidden
after); `put_on_h` (towel) and 35 `drop_` actions at 103 move 2,400; `engrave_test_D` at 105 move 1,874 now gives
"U - a gray dragon scale mail"; the bugle warning at 104 move 1,196. Not replayed: the recharged-wand mark, the
zap at a door, the walk changes.

Not taken (noise, not blockers): stale lines about dead monsters (17 legs), exits missing from the explore list
(17), `explore_N` overshooting (16), prompts answered one key per move (15), harmless messages stopping rests
(17), list caps, overstated TOGETHER figures. Players sent two commands in one message in 74 of 83 legs.

## opus-g105 continued (revision 32 from move 2,401)

Played on for 18 legs with the Gehennom and Quest briefing. Dug from Dlvl 28 to Dlvl 48 by move 2,608, came back
up, reached XP level 14, entered the Quest and dug past the lava to Lord Surtur's level. Dead at move 3,833, turn
16,667, score 339,481 (series best; the next is 107,741): at 110/115 HP `zap_N_at_M1` (striking) at a floating
eye crossed the lair's lowered drawbridge, which the character stood on, and destroyed it.

Revision 33, two fixes:
- **Drawbridge anywhere.** The view only knew the Castle's. Lowered-bridge squares are now remembered on every
  level, a line names the nearest, and a striking zap or force bolt whose line crosses one is withheld while you
  are on or beside it (a warning otherwise; unidentified wands get the warning). Replayed with a switch at move
  3,800: at move 3,833 the view says "A LOWERED DRAWBRIDGE is UNDER YOU" and `zap_N_at_M1` is not offered.
- **Fake trap markers (a revision 32 regression).** Revision 32's walk stop text "(stopped: the only known way on
  crosses a known trap ...)" contains the word "trap", which the trap detector read as a trap going off under the
  player. Each stop marked one more square, and walks then stopped at those: reported in 10 of the 18 legs. The
  harness's own bracketed text is now removed before that test. Replayed with a switch at move 2,400: at moves
  2,467 to 2,473 KNOWN TRAPS lists only the four real traps and the stops name the spiked pit, where the log has
  "floor of a room" and "a wumpus corpse".

Checks: 103 (2,400 moves), 104 (1,236), 105 (3,833) and 106 (16) replay at their own revisions with 0
differences; four scripted revision 33 games (seeds 3301 to 3304, 400 moves) ran without a crash.

Not taken (one game only, or noise): `dig_down` offered on undiggable floors, next to lava and with a welded
weapon (8 legs); lava and water drawn alike with no label (3); no message for random teleports (5);
`engrave_elbereth` reporting "no engraving appeared" when it had worked (4); a sack's menu answered by hand (5);
no zap or throw at monsters in line beyond the nearest (2); demon lords' bribe prompt with no digit keys (1);
no `pray` offered for a welded cursed weapon (3); no action to throw gems at a co-aligned unicorn (3).

## Revision 34 (three bundled actions; written 2026-12-24)

Source: a comparison with CodeHack's public skill list (arXiv 2609.31076), which has choke-point fighting, bundled
emergency remedies and altar identification where this harness had only warnings or single-item actions.

Tested on replays of revision 33 games run under revision 34 (no divergence in any replay):
- `goto_choke_point`: opus-g401 at move 21 reached the square in 5 steps through a grid bug's hits; at move 146 in 1
  step. At moves 250 and 254 the only narrow square lay behind a monster and the action was correctly not offered.
- `fix_trouble`: opus-g432 at move 519 (HP 11/69, ten hostiles near) chose and drank the healing potion.
- `altar_check`: opus-g406 at move 117 (12 items, two cursed potions found) and opus-g409 at move 111 (8 items, a
  cursed amulet found); everything came back to the pack.
- Four scripted 400-move games on revision 34: no crash.

Not tested: fix_trouble for stoning, sliming, illness or the unicorn horn (no such moment in the revision 33 games);
altar_check with a full pack or in a temple with a priest. The zero-difference replay of games 103 to 106 was not rerun.

## Revision 35

Source: the leg reports of the 12 games played on revision 34 (20 uses of the new actions; 3 deaths).

Tests, all replays run with the frozen clock the game servers use (without it the moon phase follows the real date
and every replay diverges within a few moves):

- opus-g428 switched to revision 35 at move 1600: at the fatal move 1603 `dig_down` is withheld with the water reason.
- opus-g410 under revision 35 to move 1895: no `pray` in Gehennom, the Prayer line carries the Gehennom warning,
  `dig_down` carries the follow-you-down warning; no divergence.
- opus-g431 under revision 35 to move 1446: all three digging actions carry the warning; no divergence.
- opus-g428 forced to revision 35 from move 1 diverges at move 1174, where the original player zapped down near
  water and was lucky: expected.

Not tested: the empty-wand mark after a real `altar_check` (the rule was checked on text only); lava.

Not fixed, from the same reports: `altar_check` handles 14 items at a time and is not offered again while an item
lies on the altar; its summary missed scrolls that merged into a cursed stack (opus-g427); `fix_trouble` keeps
choosing a unicorn horn that fails (opus-g443); a wand with unknown charges is offered as an escape (opus-g431);
Elbereth is shown as protection against monsters that ignore it (opus-g410).

## Revision 36

From the six revision 35 legs of nine games (eight alive, opus-g440 killed by reviving trolls on Dlvl 21).

Tests (frozen clock, `--switch` to revision 36 shortly before the moment):

- opus-g440, moves 1780-1791: no divergence. Both stairs actions carry the follow warning whenever a troll is
  adjacent and not otherwise; `rest_full` at move 1790 stopped after 2 turns on "a monster is next to you" with no
  HP lost.
- opus-g414, moves 2333-2337: no divergence. `fix_trouble` names `remove_m` (the worn blindfold).
- One troll corpse seen while blind had no body record and so no warning; the warning now also matches by text.

Not tested: Olog-hai corpses, the 250-turn cut-off, scripted crash games.

Not fixed (single reports or by design): prayer failing long after the last one (Luck is not visible), the
14-item limit of `altar_check`, an oil lamp without oil still offered, unseen attackers missing from the damage
estimate, the 12-entry monster list.

## Revision 37

From the revision 36 legs: eight older games (opus-g438 and opus-g441 died on the Castle level) and the new
opus-g107 and opus-g108 (opus-g108 died on Dlvl 11 after a teleport on arrival).

Tests (frozen clock):

- opus-g108 at revision 37, moves 647-649: the tracker keeps the real upstairs (10, 7) after the teleport;
  `engrave_elbereth` is offered and `go_up_stairs` is not. The replay diverges at move 649, where the original
  player chose the `go_up_stairs` that could not work (expected).
- opus-g414 switched at move 2400, view 2498: `fix_trouble` names `pray` for Weak hunger, not the blindfold; no
  divergence up to move 2500.

Not tested: the non-prompt arrival path, arriving on a second upstairs of a known level.

Not fixed: the monster list's 12-entry cap in crowded levels (three reports), walks planned through diagonal gaps
the pack is too heavy for (three reports), `goto_upstairs` offered when an immovable boulder blocks it, a wand
lying on stairs listed as a trap, the late Castle banner.

## Revision 38

Tested on five made-up inventories (each picks the first missing item; revision 37 and below still give the fixed
wish). Not tested in a game: no wish prompt has come up since. opus-g109 was switched to it at move 960.

## Revision 39

opus-g109 replayed with revision 39 from move 1200 to its death at 1497 (frozen clock): no divergence. The zap-down
actions at moves 1226 and 1318 carry the Castle warning; UNDER STRENGTH shows on Dlvl 24 and on the Castle level
(87 max HP, XL 11); the minotaur's fight action says not to swing at 67, 34 and 13 HP and names pray at 13.
Wish memory and the strength thresholds were checked on made-up inputs only.

Not tested: the same views in opus-g401 and opus-g432; a real wish prompt.

## Revision 40

opus-g111 replayed with revision 40 from move 2325 (frozen clock): at move 2329 a quantum mechanic's hit raised the
teleport question, the harness aimed at the downstairs and the next view offers `go_down_stairs`. The game then
differs from the recorded one, as expected. Not tested: the upstairs choice at low HP, the cancel case, and the
level-teleport question.

## Revision 41

opus-g111 replayed with revision 41 from move 3550 (frozen clock), no divergence up to the fatal move 3557. There
`approach_M3` is now refused ("stands among 6 other hostiles"), so the character does not enter the throne-room
doorway. The ogre king that killed it was not in view before the step, which is why the first version of the fix
(stop before stepping next to a second visible hostile) did not fire; the crowd rule was added for that. The MAY
ZAP WANDS tag shows on the storm giant, the troll and the ogre king. Not tested: the stop beside a visible second
hostile.

## Revision 42

Replays with the frozen clock, switching to revision 42 shortly before the move in question.

- fable-g112 move 733 (switched at 720): `approach_M3`, a troll asleep among hobgoblins, refused under revision 41,
  now walks and ends next to it. No divergence before it.
- fable-g112 move 689 (switched at 680): `approach_M1` is no longer offered there. Which monsters counted as awake
  was not examined.
- opus-g111 (switched at 3540): `approach_M1` at move 3555 is no longer offered, so the walk toward the throne-room
  doorway that ended the game cannot be chosen. The replay stops there, so move 3557 itself was not reached.
- Not tested: the lone awake kobold shaman of moves 693 and 695, and play past these points.

## Revision 43

fable-g112 (moves 800 to 1600 on revision 42, switched to 43 at 1600): the game server replays all 1600 moves and
starts again. Before the split into a separate revision it stopped with `KeyError: 'approach_M1'`. The new count
itself has not been checked in play.

## Revision 44

- The message pattern picks out the monster in "The quasit picks up a wand.", "The ogre king zaps a wand of sleep!",
  "The forest centaur zaps an iron wand!" and "The hill orc picks up a long wand.", and nothing in "The gnome picks
  up a dagger."
- haiku-g117 replayed with the frozen clock, switched to revision 44 at move 640, no divergence. After the rest at
  move 676 prints "The quasit picks up a wand", the view before the fatal move 677 tags the adjacent quasit HAS A
  WAND.
- Not tested: a "zaps" message in play, and a second monster of the same name on the level.

## Revision 45

- The floors were checked on made-up figures and against the ten Haiku deaths: all nine early deaths were below the
  floor for the depth they died on.
- Replays under revision 45 from move 1, frozen clock. haiku-g119 diverges at move 83, haiku-g114 at move 92 and
  haiku-g123 at move 291, each because `descend` or `go_down_stairs` was withheld; the view gives the reason under
  NOT OFFERED NOW. haiku-g122 does not diverge: its level had no exploration target left at each descent.
- haiku-g118 to move 110: no divergence. At move 90 (Dlvl 4, XL 2, 27 max HP) and move 106 `go_down_stairs` carries
  the note, and the Dlvl 5 view shows the UNDER STRENGTH line.
- Not tested: play with the new rule (whether a player explores and levels up, or finds another way down), the
  Hungry exception, and the notes on `dig_down`.

## Revision 46

- Tune solver against 60 random tunes, using the same counting rule: mean 5.7 tries, worst 8.
- opus-g104 replayed to move 1196 (beside the Castle drawbridge with a bugle), switched to revision 46 at move
  1190, frozen clock, then `play_passtune_W` repeatedly: the game answered each tune with clicks, the candidates
  went 16807, 2910, 576, 48, 6, 1, and the sixth tune (BGECE) gave "You see a drawbridge coming down!".
- fable-g113 switched to revision 46 at move 3995 and replayed to move 4100: `push_north` is offered at move 4027
  and `push_southeast` at move 4049, where revision 43 offered only zap-to-shatter. No divergence before move
  4081, where a walk the old game made is no longer the same (expected once the views differ).
- Not tested: a push that fails under revision 46 and returns after 40 moves; the passtune with a flute, horn or
  harp; a character that is deaf, stunned or confused; whether a player now gets into the Castle.


## Revision 47

- fable-g147 switched to revision 47 at move 3290 (Dlvl 48, XL 15, none of the three items) and replayed to move
  3460, frozen clock: the ENDGAME line lists all three items, with Vlad's Tower stairs at about Dlvl 34-38 from
  the Valley on Dlvl 26; the NO PROGRESS line appears from move 3445 ("154 moves"). No divergence, as expected,
  since nothing offered changed.
- Not tested: the line with one or more items carried, the invocation text, and whether a player now leaves to
  fetch the items.
