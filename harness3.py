"""Harness v3 (--harness 3): one action = one decision a good human player would make.

The design is docs/harness-v3-design.md. The harness does the mechanics (paths, item letters, directions, routine
prompts, #enhance); the model picks which monster to fight, when to retreat or pray, what to eat, wear, throw or
use, where to search and when to go down. Actions name things (M1 = a monster in view, I1 = an item in view,
F1 = a feature such as a fountain, or an inventory letter), and every multi-step action stops by itself when
something new happens.

Not built yet (see the design): engrave-testing wands, digging down, unlocking doors with tools, picking single
items out of a pile, Luck tracking beyond the obvious messages.

Revision 3 walks step by step along the harness's own path (around monsters, boulders and known traps; doorless
doorways allow diagonal steps) instead of NetHack's travel command, so every square walked is known, and it finds
exits, hidden-passage spots and locked doors from that. Every rev-3 change is behind `self.rev >= 3`.
"""
import re
from collections import Counter

import numpy as np

from nle import nethack as nh

import agent as A
from monster_info import _find, danger_of

# Revision of harness v3's behaviour, saved with each game so old games replay exactly as they were played.
HARNESS3_REV = 47  # 2: flee stops when hit; Weak or worse with prayer safe offers only pray/eat
#                   3: own step-by-step walking and exploring, locked/stuck doors, items under monsters and statues,
#                      prompt fixes (horn, detection map, interrupted eating), Excalibur only with prayer available
#                   4: a walk also checks the interrupts on the step that arrives (rev 3 skipped them, so explore_auto
#                      over 1-step targets never stopped); walks don't stop for items or pet messages; honest pray text
#                   5: stairs passed during a walk are recorded where they are (not where the walk ended); the
#                      pick-up menu is read where NetHack draws it (over the map); ranged kills date their corpses;
#                      search_here searches in 5-turn steps and stops for monsters; fight_ keeps after a monster that
#                      steps aside; exploring avoids targets only reachable past a monster; a floating eye that drops
#                      out of sight in the dark is remembered; pay answers its question; Elbereth always offered;
#                      locked doors on shop levels aren't exits; items in solid rock aren't walked into
#                   6: tins are food; a killed floating eye is forgotten; #enhance and other menus read at their
#                      column, menu paging and bag look-inside; potion naming, leftover item prompts and heavy
#                      loads answered; on Elbereth rest/search stop for new monsters but not scared neighbours;
#                      zap a digging wand down or at walls; drop unworn armor and spare weapons; unknown potions
#                      in mortal danger; honest pray text; Elbereth re-offered over a misspelled one
#                   7: attacks are never hidden as "did nothing"; answered questions left on screen are ignored and
#                      unknown text questions closed (NetHack's own prompt flags); engulfing shows the engulfer and
#                      offers only fighting and emergencies; polymorphed forms get no wield/wear/ring actions and
#                      their HP is not a prayer trouble; no Elbereth on door squares; boulders and item piles (stairs
#                      can hide under them) are exploration targets; stairs under items are found by looking on
#                      arrival; search spots ranked by the unexplored area behind them; walks avoid stepping next to
#                      cockatrices and remember slow hostiles; recently seen hostiles out of view are listed; a corpse
#                      on a square that already held one of its kind is "age unknown"; kicking locked doors is only
#                      forbidden in Minetown and at doors marked "Closed for inventory"; rocks can be dropped
#                   8: corridor dead ends rank well above room walls and are named when no exits are left; a
#                      diagonal squeeze refused for a heavy pack is not tried again; no Elbereth on known stairs and
#                      one automatic retry of a misspelled one; item users (@, orcs, dwarves, gnomes, kobolds,
#                      centaurs) tagged as able to shoot or throw potions; unseen shooters reported; puddings tagged;
#                      fight_ against weak monsters goes on down to 35% HP; a tin's "Eat it?" answered; loot takes
#                      everything out; a dried fountain is forgotten; killed monsters leave RECENTLY SEEN; traps that
#                      went off are remembered (walks avoid them, item lines say so); confusion and the like shown,
#                      reading withheld while confused; why kick_door or dip_for_excalibur is withheld is said;
#                      a walk never steps onto a monster (no exploration target under one)
#                   9: from opus-g82 (Dlvl 26): Medusa is never approached or attacked while you can see; yellow
#                      lights and spheres tagged right; zombies don't "use items"; baby purple worms don't swallow;
#                      monsters that have not moved are marked, sensed ones say so; the monster list keeps the
#                      dangerous ones and RECENTLY SEEN leaves out what is on the map; a monster that went out of view
#                      and came back does not stop actions again; fight_ stops at 60% (35% vs weak ones) and not on
#                      harmless messages; weapons can hit cockatrices; lizards offered while turning to stone; prayer
#                      in major trouble offered after 700 turns; no digging down where it only makes a pit; empty
#                      wands marked; wrested charges aimed; stairs labels kept; exits not hidden by a monster;
#                      exploration targets need a way there and are never inside a shop; diagonal doorways learned;
#                      pits shown; wait_turn; search_here says why it's withheld; long and wrapped messages read
#                      whole; HP lost by the last action shown; unseen psychic attacks and Medusa's level named
#                  10: from opus-g83 (Dlvl 23): resting on Elbereth no longer stops for monsters coming back into view;
#                      no melee offered where any warning says never melee (yellow lights, jellies, cubes); Elbereth
#                      is retried only with nothing next to you; being held is shown (next to water: drowning);
#                      blind: no reading unknown scrolls, no messages taken for items, the engraving shown as
#                      unknown, no "hidden passages" from the blank map; "has not moved" only for a lone monster not
#                      next to you; explore_N follows a corridor on; traps are never exploration targets; keys
#                      unlock boxes and doors; flee not offered against monsters that can't move; stale unseen-
#                      monster marks ignored; your intrinsic speed and slowed monsters shown; an engulfer shown as
#                      around you; the Excalibur dip ignores far sleeping monsters
#                  11: walking only picks up gold; squares you have stood on count as floor when the map forgets
#                      them (the Rogue level, amnesia); a slow monster creeping up next to you stops a rest; kick_door
#                      for any known locked door; a second kill on a corpse pile dates the corpse on top; eating any
#                      corpse with monsters near warns of the 1-in-7 rotten-food chance; Luck shown in DUNGEON MEMORY;
#                      STATUS carries AC, Pw, gold and the score instead of the map's two bottom lines (which lag)
#                  12: from opus-g84 (Dlvl 9): fight_ goes on to 35% only against level 1-3 monsters that use no
#                      items (a Woodland-elf took 47 to 14 HP); unpaid items can be dropped (given back) in a shop and
#                      pick_up_all there warns; shop items carry "for sale"; "orange spellbook" is not food; no rest
#                      on Elbereth with a shooter in line; a cold-resistant fight with a blue jelly is shown as safe and
#                      doesn't stop on its chill; a move_ that took game time (climbing out of a pit) is never hidden as
#                      "did nothing"; any fall into a pit is noticed; explore_N says it follows the corridor on
#                  13: pick_up_<n> takes one item from a pile; force_box (#force with your weapon) for a locked box
#                      with no key; pay redraws so the unpaid tags stay right; a missile that missed is remembered under
#                      its target; a path blocked by an unseen slow monster names it; corpse ages of remembered items
#                      stay current
#                  14: from opus-g85 (Dlvl 12): loot no longer submits the take-out menu empty; pay answers its own
#                      "Itemized billing?"; amnesia forgets the harness's map memory too; traps found by searching are
#                      remembered and known traps listed; a peaceful monster in the way is waited for; offered routes
#                      respect boulders; thrown missiles are remembered under their target whether they hit or not; kills
#                      of unseen monsters date their corpses; walks keep off ochre jellies and gelatinous cubes; pray is
#                      offered near death 300+ turns after the last prayer, as a gamble; spare weapons can be thrown at
#                      never-melee monsters; "You see here" from squares passed on the way is marked; game messages are
#                      never taken for floor items; donate to a temple priest; mimic warning on "strange object"; an
#                      unreachable exploration target is retried after 40 moves or as soon as it changes; a message
#                      ending in "?" is no question when NetHack isn't waiting for an answer
#                  15: from opus-g86 (Dlvl 7): honest prayer odds (no "works more often" next to "probably fails");
#                      Elbereth's misspelling odds; loot leaves gray stones (loadstones) in the box; encumbrance in
#                      STATUS and speed; overloaded: no walking or fighting offered; an undroppable stone isn't offered
#                      for dropping and prayer is offered to uncurse it; werecreature tag; rests stop when you change
#                      form; killed slow monsters no longer block walks; unidentified cloaks wearable; engrave-test
#                      unknown wands; a walk stops for food on a square only once
#                  16: from opus-g87 (Dlvl 7): stairs - the first upstairs and downstairs seen stay the main ones, a
#                      branch change forgets the old level's upstairs, every known downstairs is listed with where it
#                      leads, "standing on the downstairs" for either staircase, the main dungeon's downstairs are
#                      preferred over the Mines', "Sokoban" only on Dlvl 6-10; loot takes a box's gold and key_dollar
#                      is offered in menus with gold; HITS HARD tag (max damage per turn) and fight stops below one
#                      turn's damage; fight says when the monster moved away; why prayer is not offered at moderate
#                      HP; engrave-test results are remembered and shown on zaps; a stinking cloud is aimed at a
#                      monster 3+ squares away; walks go around a newly found locked door; "Closed for inventory" is
#                      recorded at the door and the door is never a kick target; a rust trap's water is no archer;
#                      missiles under a corpse stay listed and slipped throws aren't; goto_I says when the item is
#                      gone; walks stop once for a wand, ring or amulet; two-wide corridor ends count as dead ends;
#                      search spots near monsters, or just interrupted, are skipped; failed engravings say why
#                  17: from opus-g88 (Dlvl 10, killed by water moccasins from an Excalibur dip): the dip's real odds
#                      and costs (snakes 1 in 15-30, rust) and what its messages mean; snakes tagged as hiding under
#                      items; the nearest spot where one monster at a time can reach you; unknown potions and scrolls
#                      offered when hard pressed; why Elbereth, rest_full or flee won't work; goto_I no longer says
#                      "a monster took it" about what you picked up on arrival; results without "--More--" or naming
#                      prompts and cut between messages; a pit is remembered after the walk that fell in; traps that
#                      went off are listed; the whole shop counts as shop once more of it is seen; among equally
#                      near exits the one with more unexplored space wins; an exit under a monster is named; exits
#                      past sleeping monsters say so; a treasure zoo is explained; zap a speed monster wand at
#                      yourself; throw at a slow monster just out of sight; wait_long; walks don't stop for gold
#                      picked up or a mold already seen; found armor warns about curses
#                  18: from opus-g89 (Dlvl 29, the deepest; explore_1 fell through a known hole to a minotaur): no
#                      walk ever crosses a hole, trap door or level teleporter, and a trap is not remembered on the
#                      level you fell to; fight_ no longer stops on "thrusts" (it matched "rusts"); zombie and mummy
#                      corpses are never fresh; dig_down with a pick-axe; the camera is aimed at a monster; wands
#                      that need no direction are zapped without one; no zap down on stairs or a throne; yellow
#                      lights can be meleed; melee misses are not "something shooting"; a bear trap is shown and
#                      walks wait for it; prompts ("Dip ... into the fountain?", "What do you want to zap?",
#                      "Things that are here:") are not results; a kill of "it" clears RECENTLY SEEN; up to 12
#                      single pick-ups and the square is re-read after one; seducers and the umber hulk's gaze
#                      tagged; body armor not offered under a cloak; why descend is withheld; enlightenment
#                      recognised by the engrave test
#                  19: from opus-g90 (Dlvl 20, killed by a captain shown as "up to 25 HP per turn" that did 31 and
#                      36): HITS HARD counts a full round whatever your speed and adds weapon damage for armed
#                      monsters; a fight begun below 60% HP goes on until it costs another 15%; "bullet holes" is
#                      magic missile; tins of dog or cat are refused; an engraving is not an item; a wand is marked
#                      empty by its letter, not its name; a zap that makes the monster vanish says so; wands, rings
#                      and amulets are listed beyond the 8 nearest items; a fight follows its corpse to the square
#                      the monster died on; never-searched corridor dead ends come first in search_hidden and
#                      NAVIGATION lists only the ones it would go to; CROWDED says "within 2 squares"
#                  20: from opus-g91 (Dlvl 21, killed by an invisible lieutenant on Dlvl 20): wands can be zapped
#                      at an unseen monster's mark and flee says it rarely works against one; damage figures for
#                      centaurs, ogres, golems, puddings, vampires and more (a mountain centaur did 50 HP in one
#                      fight_); fight_ stops when a different monster takes the target's square; a fight begun
#                      below 1/3 HP no longer stops on a swing that cost nothing; a kill no longer dates another
#                      monster's old corpse as fresh; "faded pall" and "coarse mantelet" are cloaks; fire and
#                      frost horns are aimed at a monster; no dig_down in a doorway; escaping a pit clears the
#                      pit line; a zap only says "gone" when no monster of that name is left in view
#                  21: from opus-g92 (alive on Dlvl 23 after 2,400 moves, stuck above Medusa): sit_on_throne
#                      (asked for in nine legs); pick_up_<n> up to 20; no zap at a monster with a wand shown as
#                      (0:0); tags for fire elementals (hitting one burns you), pyrolisks and Nazgul; a
#                      cockatrice corpse is not offered as a single pick-up without gloves
#                  22: from opus-g93 (Dlvl 7, killed while praying) and the end of opus-g92 (Dlvl 24, starved
#                      after a failed prayer): pray is never offered again once your god has answered in anger;
#                      the odds soon after a prayer are the real ones (1 in 4 at once, half at 200 turns: it
#                      said 6 in 10); starving no longer leaves pray as the only action unless prayer is safe;
#                      a monster you kill in a fight dates its corpse even when something stands on it at
#                      once; a vanished throne is forgotten; the unseen-monster flee warning needs it adjacent
#                      Second pass, the rest of both games' reports: the view no longer looks at the floor
#                      while blind (it takes a game turn there: feel_here does it on request); monsters named
#                      in messages but not listed get their own line, invisible ones are marked; lycanthropy,
#                      Weak hunger and a heavy load each get a status line and lycanthropy is cleared only by
#                      "You feel purified"; nothing the game refuses is offered while Overtaxed; fight_ stops
#                      after a quarter of maximum HP, when a were-creature changes form, or when you were
#                      put to sleep; approach_ stops 2 squares from a thief; search_hidden returns to a dead
#                      end after 6 moves (it was 40) and gives it 30 turns; gas spores stop neither walks nor
#                      searches; the wielded dagger can be thrown, hand-thrown arrows say what they do, a
#                      missed missile is no longer "under" its target; unknown potions and scrolls are
#                      offered unless a hostile is on you, with a reason when not; warnings for unknown
#                      amulets, troll corpses, attacking from Elbereth; piles remembered; FOOD counts items
#                  23: from opus-g94 (alive on Dlvl 27 after 30 legs and 2,400 moves, score 85,527; stuck on
#                      Medusa's shore with a ring of levitation the interface would not use, then under a
#                      boulder on the stairs): while a levitation item is worn water and lava count as floor
#                      for steps, walks and exploring, with a status line and nothing offered that needs the
#                      floor; a cursed levitation item is a prayer trouble; the "acted last move" line no
#                      longer names what you just killed (20 legs); the floor is looked at again after every
#                      action (a fast kill left a fought-on Elbereth and an eaten corpse on show); pull_free
#                      for bear traps and the "wriggle free" message; push_ and zap_ at a boulder, a boulder
#                      on the stairs is named; walk_<direction>; explore_N is no longer refused after another
#                      target failed; a level's shops, traps and items are forgotten when the same Dlvl of
#                      another branch is entered; dig_down with a mattock; diagonal attacks across doors are
#                      counted; explosions are not breath; Mines' End and stairs-under-items hints; cursed
#                      rings and spellbooks, healing at full HP, and descend under a boulder are withheld
#                  24: from opus-g95 (dead on Dlvl 14 at move 660, score 7,261: a winged gargoyle, with pray
#                      refused at HP 15/93): the low-HP line for prayer is NetHack 3.6's own (1/5 of maximum at
#                      XL 1-5, 1/6 at 6-13, 1/7 at 14-21; the harness used 1/7 for everyone - prayed on the
#                      replay, 15/93 became 93/93); HITS HARD figures come from the game's monster table (a
#                      winged gargoyle read 38 for 60); Elbereth is offered in doorways (the game allows it);
#                      "The killer bee stings!" no longer ends a fight as a kill; what you drop, or what falls
#                      off you, is listed on your square; write_<scroll> for the magic marker (apply_ answered
#                      "write on what?" wrongly); dig_down answers the direction question after "You now
#                      wield"; drop_ for a pick-axe at a shop; explore_N not refused after a locked door; an
#                      invisible character has its @ on the map and its polymorph is seen; "only the Mines
#                      stairs found" in DUNGEON MEMORY; tags for grabbers and your own alignment's unicorn;
#                      no "shooting from out of sight" when the thrower is listed; pick_up_all withheld on a
#                      cockatrice corpse, acidic corpses marked, lizards and lichens never rot
#                  25: from opus-g96 (dead on Dlvl 27, the Castle, at move 1,388, score 57,278: asleep beside a
#                      xorn): every view looks at the floor, and a long pile's full-screen list is read (12
#                      things showed as one; an item under explore_auto's "pick it up" had no pick-up);
#                      identify_<letter> reads the scroll and ticks the item in one move; climb_out for pits;
#                      the Castle is named, with zap_<opening>_<direction> at the raised drawbridge; the Quest
#                      branch is named; a shop is its floor rectangle, without the square inside the door (a
#                      mattock left outside was "for sale"); a throne under objects can be sat on; a monster's
#                      trap is not logged under you; fight_ is offered inside any engulfer and withheld while
#                      stunned; the pack-too-heavy squeeze is explained, droppable and tried again; wait_long
#                      stops when prayer turns safe; "Do you wish to teleport?" is answered; an amulet versus
#                      poison is not "unidentified"; no take_off under a cloak; dig_down says 15-30 turns
#                  26: from opus-g97 (dead at move 1,096, score 47,794: turned to stone by Medusa on climbing
#                      the Castle's upstairs at full HP): go_up_stairs is withheld in the Castle unless blind
#                      or reflecting; an old unseen-monster mark no longer blocks steps and walks (a walk
#                      strikes at it and goes on); monsters next to you are always among the 12 listed;
#                      climb_out_<direction>; a throne named above an item list is seen; an unknown wand can
#                      be zapped at the drawbridge; a carrot is offered while blind; a step onto a known trap
#                      says so; fight_ stops when another monster holds you; a confused read of teleportation
#                      is offered; "many objects here" from a square walked over is marked as passed; no
#                      engraving on an altar or fountain under items; box items too heavy are left
#                  27: from opus-g98 (dead on Dlvl 7 at move 545, score 2,507: poisoned outright by a water
#                      moccasin from an Excalibur dip, the third game lost to that dip): the POISONOUS tag
#                      tells a poisonous bite (1 poisoning in 30 kills at any HP) from a poisonous corpse, and
#                      fight_ stops on a poisoning; Weak with a safe prayer no longer leaves pray and eat as
#                      the only actions when a monster is within 8 squares; engraving odds while stunned,
#                      confused or blind are the game's own (stunned: 1 in 14; 26 tries failed), and it is
#                      withheld while hallucinating; explore_auto stops when a wand, ring, amulet, scroll,
#                      potion or spellbook comes into view; wield_ is withheld with a welded weapon; descend
#                      names the Mines stairs; HITS HARD from a quarter of maximum HP; interrupted meals
#                      count for "last ate"; the lookup command finds capitalised names; the last view is
#                      shown when a leg ends
#                  28: from opus-g99 (dead on Dlvl 4 at move 116, score 451: a wererat's summoned sewer rats):
#                      a TOGETHER line gives what the adjacent hostiles can do in one turn; fight_ stops after
#                      each round below 60% HP with two or more hostiles beside you; the were tag names the
#                      summoning; pray says when HP is above the healing line; a zombie's corpse is "long
#                      dead", not "died 1000 turns ago"; 12 notes are shown, not 8
#                  29: from opus-g100 (dead on Dlvl 29, the Castle, at move 1,664, score 74,861): Medusa's level
#                      is no longer assumed to be right above the Castle; the poisonous-bite list is read from
#                      monst.c; the crowded fight stop needs HP lost that round and TOGETHER leaves out
#                      monsters that stand still; putting on armor no longer resets "last ate"; walks ignore
#                      monsters picking things up, attribute messages and floating over a pit; fight_ goes on
#                      when the monster "turns to flee" but stays; rings and weapons stay usable in a
#                      polymorph form with hands; a levitation item can't be taken off over water; dig_down
#                      is withheld in the Castle and where the floor is too hard; a dug pit counts as a pit
#                  30: from opus-g101 (alive at the 30-leg limit on Dlvl 25, the Castle, score 63,992: stuck
#                      1,200 moves before a drawbridge while knowing the knock spell): cast_<spell> actions
#                      with the game's own fail rate and Pw cost, at monsters in line, at doors and the
#                      drawbridge, on yourself; wait_long is offered while Hungry and stops when Elbereth
#                      smudges; fight_ no longer stops for a poisoning you resist

M1_POIS, M1_ACID, M1_NOHANDS, M1_CONCEAL = 0x10000000, 0x8000000, 0x2000, 0x80
TOUCH_STONES = {"cockatrice", "chickatrice"}  # rev 7: walks keep a square away from these where they can
RING_WORN = re.compile(r"\(on (?:left|right) \w+\)")
M2_WERE, M2_HUMAN, M2_ELF, M2_DWARF = 0x4, 0x8, 0x10, 0x20
STATUS_BITS = nh.BL_MASK_STUN | nh.BL_MASK_CONF | nh.BL_MASK_BLIND | nh.BL_MASK_HALLU | nh.BL_MASK_FOODPOIS \
    | nh.BL_MASK_TERMILL | nh.BL_MASK_STONE | nh.BL_MASK_SLIME | nh.BL_MASK_STRNGL
FEATURES = {27: "altar", 29: "throne", 30: "sink", 31: "fountain"}
HUNGRY, WEAK = 2, 3
TRAPS = set(range(42, 65))  # cmap indices of the trap symbols (arrow trap ... vibrating square)
PET_MSG = re.compile(r"^(The|Your) (little dog|dog|large dog|kitten|housecat|large cat|pony|horse|warhorse)\b|"
                     r"You swap places|You stop\.  Your")
SLOW = 3  # monsters slower than this (molds 0, floating eyes and lichens 1) can't follow you: walking past is fine  # blstats hunger: 0 Satiated, 1 Not hungry, 2 Hungry, 3 Weak, 4 Fainting

STEALS = {"water nymph": "STEALS an item and teleports: kill it fast or keep it away",
          "wood nymph": "STEALS an item and teleports: kill it fast or keep it away",
          "mountain nymph": "STEALS an item and teleports: kill it fast or keep it away",
          "leprechaun": "STEALS gold and teleports", "monkey": "STEALS an item"}
EXPLODES = {"gas spore": "EXPLODES 4d6 over the 3x3 around it when killed: kill it from 2+ squares away",
            "yellow light": "EXPLODES and blinds you for a long time if it reaches you: kill it at range or before "
                            "it acts (melee is fine)",
            "flaming sphere": "EXPLODES (fire, 4d6) when it reaches you: kill it at range",
            "freezing sphere": "EXPLODES (cold, 4d6) when it reaches you: kill it at range",
            "shocking sphere": "EXPLODES (electricity, 4d6) when it reaches you: kill it at range",
            "black light": "EXPLODES and makes you hallucinate if it reaches you"}
MULTI_ATTACK = {"jaguar", "lynx", "panther", "rothe", "owlbear", "soldier ant", "fire ant", "gargoyle",
                "winged gargoyle", "xorn", "ettin", "troll", "ice troll", "rock troll", "water troll", "leocrotta",
                "minotaur", "ape", "yeti", "sasquatch", "carnivorous ape", "cockatrice", "chickatrice", "quasit",
                "giant mimic", "baluchitherium", "mumak", "warhorse", "jabberwock", "Olog-hai"}
IGNORES_ELBERETH = {"minotaur", "shopkeeper", "guard", "aligned priest", "high priest", "Death", "Pestilence", "Famine"}
NEVER_EAT = {"cockatrice", "chickatrice", "Medusa", "green slime", "chameleon", "bat", "giant bat", "vampire bat",
             "violet fungus", "little dog", "dog", "large dog", "kitten", "housecat", "large cat"}
NEVER_EAT_WHY = {"chameleon": "polymorphs you", "bat": "stuns you", "giant bat": "stuns you",
                 "vampire bat": "stuns you", "violet fungus": "hallucination"}
MISSILE = re.compile(r"\b(daggers?|knife|knives|stilettos?|athames?|scalpels?|spears?|javelins?|darts?|shuriken|"
                     r"throwing stars?|boomerangs?)\b")
DIGGERS = ("pick-axe", "mattock", "broad pick")
WET = (32, 34, 41)  # rev 23: pool or moat, lava, deep water
LEV_WORN = re.compile(r"levitation.*\((on (left|right) hand|being worn)\)")
ROUTINE = re.compile(r"^You hear|swap places|You stop\.  Your|in the way|Pardon me|^You (?:displace|stop)|"
                     r"^There is a (?:doorway|broken door|staircase|fountain|altar|sink|grave)|^You see no objects|"
                     r"^You (?:read|search)|^Something is written|^Elbereth|^The (?:door|drawbridge)|^Welcome to|"
                     r"^You are|^Hello|^You have a little trouble|^You remember")
FIXED_WISH = "blessed +2 gray dragon scale mail"
FOOD_RE = re.compile(r"\b(food ration|cram ration|lembas wafer|K-ration|C-ration|tins?|fortune cookies?|apples?|oranges?|"
                     r"bananas?|carrots?|melons?|pancakes?|candy bars?|eggs?|lumps? of royal jelly|tripe ration|"
                     r"meatballs?|slime molds?|kelp fronds?|eucalyptus lea(f|ves)|cream pies?|cloves? of garlic|"
                     r"sprigs? of wolfsbane|lichen corpses?|lizard corpses?)\b")
FOOD_RE12 = re.compile(FOOD_RE.pattern + r"(?!\s+(?:spellbook|potion|gem|stone|ring|amulet|wand|cloak|scroll|"
                                                  r"glass|dragon|jelly))")  # rev 12: "an orange spellbook" is no food
ARMOR_SLOTS = [("cloak", r"cloak|robe|mantle|apron|tunic|smock|opera"),
               ("helmet", r"helm|hat|helmet|fedora|cornuthaum|dunce cap|cap\b"),
               ("boots", r"boots|shoes"), ("gloves", r"gloves|gauntlets"), ("shield", r"shield|buckler"),
               ("shirt", r"shirt"), ("body armor", r".")]


def _txt(b):
    return bytes(b).decode("latin1").rstrip("\x00").strip()


ENCUMBRANCE = ["", "Burdened", "Stressed", "Strained", "Overtaxed", "Overloaded"]


# Rev 15: chance a prayer in major trouble works N turns after the last (successful) one, Luck 0: the prayer timeout
# is set to rnz(350) and must have run down below 200 (simulated from NetHack's rnz).
PRAY_ODDS = [(300, "6 times in 10"), (350, "2 times in 3"), (450, "3 times in 4"), (550, "8 times in 10"),
             (10**9, "9 times in 10")]


PRAY_ODDS22 = [(60, "1 time in 4"), (130, "4 times in 10"), (250, "half the time"), (350, "2 times in 3"),
               (450, "3 times in 4"), (550, "8 times in 10"), (10**9, "9 times in 10")]
GOD_ANGRY = (r"Thou art arrogant|Thou durst call upon me|Thou must relearn thy lessons|Thou hast angered me|"
             r"Then die, mortal|Thou hast strayed|You feel that .* is displeased")


def armor_slot(text, rev=0):
    low = text.lower()
    if rev >= 15:  # rev 15: unidentified appearances
        if re.search(r"\b(cope|cape|piece of cloth|opera cloak)\b", low) or (
                rev >= 20 and re.search(r"\b(pall|mantelet)\b", low)):
            return "cloak"
        if re.search(r"\b(plumed|etched|crested|visored) helmet\b", low):
            return "helmet"
    for slot, pat in ARMOR_SLOTS:
        if re.search(pat, low):
            return slot
    return "body armor"


def unidentified(text, kind):
    return f"{kind} of " not in text and f"{kind}s of " not in text


ENGRAVE_HINTS = [  # rev 16: what an engrave-test message says about an unidentified wand
    (r"unsuccessfully fights your attempt", "probably STRIKING"),
    (r"bugs on the .* slow down", "SLOW MONSTER"),
    (r"bugs on the .* speed up", "SPEED MONSTER"),
    (r"bugs on the .* stop moving", "SLEEP or DEATH (zap it only at dangerous monsters)"),
    (r"ice cubes|frost", "COLD"),
    (r"engraving on the .* vanishes", "TELEPORTATION, CANCELLATION or MAKE INVISIBLE"),
    (r"engraving now reads|changes? (its|the) shape", "POLYMORPH"),
]
SILENT_WAND = ("no engrave message: OPENING, LOCKING, PROBING, UNDEAD TURNING or NOTHING (teleportation, cancellation, "
               "make invisible and polymorph show nothing either unless an engraving was already on the square; an "
               "empty wand also shows nothing)")


# rev 16: the most HP a monster's melee attacks can do in one of its turns (its attack dice at their maximum)
MAX_HIT = {"gray unicorn": 18, "white unicorn": 18, "black unicorn": 18, "soldier ant": 20, "fire ant": 14,
           "owlbear": 28, "leocrotta": 36, "rothe": 14, "ettin": 34, "troll": 28, "ice troll": 32, "rock troll": 36,
           "water troll": 36, "Olog-hai": 40, "minotaur": 76, "warhorse": 14, "horse": 11, "jaguar": 16,
           "panther": 22, "tiger": 26, "crocodile": 20, "mumak": 60, "titanothere": 16, "baluchitherium": 40,
           "mastodon": 64, "umber hulk": 34, "xorn": 33, "giant beetle": 18, "warg": 12, "winter wolf": 12,
           "hell hound": 18, "wumpus": 18, "owlbear": 28, "ape": 9, "carnivorous ape": 20, "yeti": 26,
           "sasquatch": 40, "gargoyle": 18, "winged gargoyle": 31, "ettin zombie": 20, "giant mummy": 24,
           "hill giant": 16, "stone giant": 20, "fire giant": 24, "frost giant": 24, "storm giant": 24,
           "titan": 16, "jabberwock": 40, "zruty": 41, "purple worm": 24, "chickatrice": 2, "cockatrice": 3,
           "dog": 6, "large dog": 8, "wolf": 8, "lynx": 13, "quasit": 7, "large cat": 4, "dingo": 6,
           "giant spider": 16, "scorpion": 14, "barbed devil": 20, "bone devil": 16, "vrock": 39, "hezrou": 34,
           "nalfeshnee": 24, "air elemental": 20, "earth elemental": 32, "fire elemental": 24,
           "water elemental": 30, "dwarf king": 12, "Mordor orc": 6, "Uruk-hai": 8, "orc-captain": 16,
           "gnome king": 12, "dwarf": 12, "soldier": 8, "sergeant": 12, "lieutenant": 16, "captain": 32,
           "Woodland-elf": 8, "Green-elf": 8, "Grey-elf": 8, "elf-lord": 16, "Elvenking": 16}


# rev 24: from NetHack's own monst.c - the melee attack dice at their maximum, plus 8 for each weapon attack
# (the old hand-made table had a winged gargoyle at 31 for 48, and no figure at all for most monsters)
MAX_HIT24 = {
    "Aleax": 32, "Angel": 32, "Arch Priest": 64, "Archon": 40, "Ashikaga Takauji": 52, "Asmodeus": 16,
    "Baalzebub": 12, "Cerberus": 54, "Charon": 24, "Chromatic Dragon": 86, "Croesus": 48, "Cyclops": 92,
    "Dark One": 32, "Death": 128, "Demogorgon": 16, "Dispater": 32, "Earendil": 16, "Elvenking": 32,
    "Elwing": 16, "Famine": 128, "Geryon": 44, "Goblin King": 46, "Grand Master": 56, "Green-elf": 16,
    "Grey-elf": 16, "High-elf": 16, "Hippocrates": 14, "Ixoth": 48, "Keystone Kop": 12, "King Arthur": 28,
    "Kop Kaptain": 20, "Kop Lieutenant": 16, "Kop Sergeant": 14, "Lord Carnarvon": 14, "Lord Sato": 30,
    "Lord Surtur": 68, "Master Assassin": 56, "Master Kaen": 68, "Master of Thieves": 48, "Medusa": 30,
    "Minion of Huhetotl": 84, "Mordor orc": 14, "Nalzok": 84, "Nazgul": 12, "Neferet the Green": 14, "Norn": 30,
    "Olog-hai": 54, "Orcus": 58, "Orion": 14, "Pelias": 14, "Pestilence": 128, "Scorpius": 28,
    "Shaman Karnov": 16, "Thoth Amon": 18, "Twoflower": 28, "Uruk-hai": 16, "Vlad the Impaler": 40,
    "Wizard of Yendor": 24, "Woodland-elf": 16, "Yeenoghu": 56, "abbot": 22, "acolyte": 14, "aligned priest": 52,
    "ape": 12, "apprentice": 14, "arch-lich": 30, "archeologist": 28, "attendant": 14, "baby black dragon": 12,
    "baby blue dragon": 12, "baby gray dragon": 12, "baby green dragon": 12, "baby orange dragon": 12,
    "baby red dragon": 12, "baby shimmering dragon": 12, "baby silver dragon": 12, "baby white dragon": 12,
    "baby yellow dragon": 12, "balrog": 72, "baluchitherium": 40, "barbarian": 28, "barbed devil": 28,
    "barrow wight": 12, "beholder": 8, "black dragon": 32, "black naga": 12, "black pudding": 24,
    "black unicorn": 18, "blue dragon": 32, "bone devil": 28, "bugbear": 16, "captain": 48,
    "carnivorous ape": 16, "caveman": 16, "cavewoman": 16, "chameleon": 8, "chieftain": 14, "clay golem": 30,
    "cobra": 8, "couatl": 19, "crocodile": 20, "demilich": 12, "disenchanter": 16, "djinni": 24,
    "doppelganger": 20, "dwarf": 16, "dwarf king": 40, "dwarf lord": 32, "earth elemental": 24,
    "electric eel": 24, "elf": 16, "elf mummy": 8, "elf-lord": 32, "ettin": 50, "ettin mummy": 24,
    "ettin zombie": 20, "fire ant": 16, "fire elemental": 18, "fire giant": 28, "flesh golem": 32,
    "forest centaur": 22, "frost giant": 32, "gargoyle": 32, "gelatinous cube": 8, "giant": 28,
    "giant beetle": 18, "giant eel": 18, "giant mimic": 36, "giant mummy": 24, "giant spider": 8,
    "giant zombie": 32, "glass golem": 32, "glass piercer": 24, "gnome": 14, "gnome king": 20, "gnome lord": 16,
    "goblin": 12, "gold golem": 12, "golden naga": 12, "gray dragon": 32, "gray ooze": 16, "gray unicorn": 18,
    "green dragon": 32, "gremlin": 16, "guard": 48, "guardian naga": 14, "guide": 14, "healer": 14,
    "hell hound": 18, "hell hound pup": 12, "hezrou": 22, "high priest": 64, "hill giant": 24, "hill orc": 14,
    "hobbit": 14, "hobgoblin": 14, "horse": 11, "human": 14, "human mummy": 16, "human zombie": 8, "hunter": 12,
    "ice devil": 28, "ice troll": 44, "incubus": 16, "iron golem": 48, "iron piercer": 18, "jabberwock": 80,
    "jaguar": 16, "jellyfish": 9, "ki-rin": 34, "knight": 28, "kobold": 12, "kobold lord": 16, "kraken": 48,
    "large cat": 8, "large dog": 8, "large kobold": 14, "large mimic": 12, "leather golem": 12, "leocrotta": 36,
    "lich": 10, "lieutenant": 40, "long worm": 8, "lynx": 18, "manes": 10, "marilith": 64, "master lich": 18,
    "master mind flayer": 26, "mastodon": 64, "mind flayer": 18, "minotaur": 76, "monk": 16,
    "mountain centaur": 30, "mumak": 60, "nalfeshnee": 16, "neanderthal": 16, "ninja": 32, "nurse": 12,
    "ogre": 18, "ogre king": 23, "ogre lord": 20, "orange dragon": 32, "orc": 16, "orc-captain": 32,
    "owlbear": 28, "page": 28, "panther": 22, "piranha": 12, "pit fiend": 40, "pit viper": 8,
    "plains centaur": 20, "pony": 8, "priest": 14, "priestess": 14, "prisoner": 14, "purple worm": 16,
    "python": 16, "quasit": 8, "queen bee": 8, "quivering blob": 8, "rabid rat": 8, "ranger": 12, "raven": 12,
    "red dragon": 32, "red naga": 8, "rock piercer": 12, "rock troll": 54, "rogue": 28, "rope golem": 14,
    "roshi": 32, "rothe": 14, "salamander": 60, "samurai": 32, "sandestin": 40, "sasquatch": 20, "scorpion": 8,
    "sergeant": 20, "shade": 18, "shark": 30, "shimmering dragon": 32, "shopkeeper": 48, "silver dragon": 32,
    "skeleton": 26, "small mimic": 12, "soldier": 16, "soldier ant": 20, "stalker": 16, "stone giant": 28,
    "stone golem": 24, "storm giant": 32, "student": 14, "succubus": 25, "thug": 28, "tiger": 26, "titan": 24,
    "titanothere": 16, "tourist": 28, "troll": 36, "umber hulk": 34, "valkyrie": 32, "vampire": 12,
    "vampire lord": 16, "vampire mage": 24, "vorpal jabberwock": 120, "vrock": 30, "warg": 12, "warhorse": 14,
    "warrior": 32, "watch captain": 40, "watchman": 16, "water demon": 17, "water elemental": 30,
    "water troll": 52, "werejackal": 16, "wererat": 16, "werewolf": 16, "white dragon": 32, "white unicorn": 18,
    "winged gargoyle": 48, "winter wolf": 12, "winter wolf cub": 8, "wizard": 14, "wolf": 8, "wood golem": 12,
    "wumpus": 18, "xorn": 33, "yellow dragon": 32, "yeti": 16, "zruty": 42}
GRABS24 = {
    "carnivorous ape", "couatl", "electric eel", "giant eel", "giant mimic", "guardian naga", "kraken",
    "large mimic", "lichen", "owlbear", "pit fiend", "python", "rope golem", "salamander", "violet fungus"}


def low_hp(hp, maxhp, xl, rev):
    """HP low enough to be a major trouble for prayer. Rev 24: NetHack 3.6's critically_low_hp - 1/5 of maximum at
    XL 1-5, 1/6 at XL 6-13, 1/7 at 14-21, 1/8 at 22-29, with the maximum capped at 15 per level (the harness
    used 1/7 for everyone: opus-g95 died at 15/93, XL 8, with pray refused; 1/6 of 93 is 15)."""
    if rev < 24:
        return hp <= 5 or hp * 7 <= maxhp
    return hp <= 5 or hp * low_div(xl) <= min(maxhp, 15 * xl)


def low_div(xl):
    return 5 if xl <= 5 else 6 if xl <= 13 else 7 if xl <= 21 else 8 if xl <= 29 else 9


def low_at(maxhp, xl):
    return max(5, min(maxhp, 15 * xl) // low_div(xl))


# rev 24: scrolls worth writing with a magic marker: (name, base ink cost, what it does)
WRITABLE = (("enchant armor", 16, "+1 on one worn armor piece"), ("enchant weapon", 16, "+1 on the wielded weapon"),
            ("remove curse", 16, "uncurses what you wear and wield"), ("teleportation", 20, "an escape"),
            ("charging", 16, "refills a wand"), ("genocide", 30, "wipes out one kind of monster for good"),
            ("identify", 14, "names an item"))
# rev 26: monsters with a weapon attack (their figure includes 8 for a weapon they may not hold)
WEAPON_USERS = {
    "Aleax", "Angel", "Arch Priest", "Archon", "Ashikaga Takauji", "Charon", "Croesus", "Cyclops", "Dark One",
    "Dispater", "Earendil", "Elvenking", "Elwing", "Goblin King", "Green-elf", "Grey-elf", "High-elf",
    "Hippocrates", "Keystone Kop", "King Arthur", "Kop Kaptain", "Kop Lieutenant", "Kop Sergeant",
    "Lord Carnarvon", "Lord Sato", "Lord Surtur", "Master Assassin", "Master of Thieves", "Medusa",
    "Minion of Huhetotl", "Mordor orc", "Nalzok", "Nazgul", "Neferet the Green", "Norn", "Olog-hai", "Orcus",
    "Orion", "Pelias", "Shaman Karnov", "Thoth Amon", "Twoflower", "Uruk-hai", "Vlad the Impaler",
    "Woodland-elf", "Yeenoghu", "acolyte", "aligned priest", "apprentice", "archeologist", "attendant",
    "balrog", "barbarian", "barrow wight", "bone devil", "bugbear", "captain", "caveman", "cavewoman",
    "chieftain", "djinni", "doppelganger", "dwarf", "dwarf king", "dwarf lord", "elf", "elf-lord", "ettin",
    "fire giant", "forest centaur", "frost giant", "giant", "gnome", "gnome king", "gnome lord", "goblin",
    "guard", "guide", "healer", "high priest", "hill giant", "hill orc", "hobbit", "hobgoblin", "human",
    "hunter", "ice troll", "incubus", "iron golem", "knight", "kobold", "kobold lord", "large kobold",
    "lieutenant", "marilith", "master mind flayer", "mind flayer", "mountain centaur", "neanderthal", "ninja",
    "ogre", "ogre king", "ogre lord", "orc", "orc-captain", "page", "pit fiend", "plains centaur", "priest",
    "priestess", "prisoner", "ranger", "rock troll", "rogue", "roshi", "salamander", "samurai", "sandestin",
    "sergeant", "shopkeeper", "skeleton", "soldier", "stone giant", "storm giant", "student", "succubus",
    "thug", "titan", "tourist", "troll", "valkyrie", "warrior", "watch captain", "watchman", "water demon",
    "water troll", "werejackal", "wererat", "werewolf", "wizard"}
REFLECTS = re.compile(r"(shield of reflection|amulet of reflection|silver dragon scale).*\(being worn\)")
# rev 27: monsters whose melee attack poisons (AD_DRST, AD_DRDX, AD_DRCO in monst.c); M1_POIS only says the corpse is
POISON_BITERS = {"killer bee", "soldier ant", "giant beetle", "queen bee", "homunculus", "quasit", "rabid rat",
                 "snake", "water moccasin", "pit viper", "cobra", "centipede", "giant spider", "scorpion", "yellow mold",
                 "green mold", "black pudding", "Demogorgon", "Juiblex", "pit fiend", "bone devil", "horned devil",
                 "barbed devil", "balrog", "Orcus", "Scorpius", "guardian naga", "red naga", "garter snake"}
VALUABLE = {nh.WAND_CLASS: "wand", nh.RING_CLASS: "ring", nh.AMULET_CLASS: "amulet", nh.SCROLL_CLASS: "scroll",
            nh.POTION_CLASS: "potion", nh.SPBOOK_CLASS: "spellbook"}
POISON_BITERS29 = {"Baalzebub", "Geryon", "Medusa", "Orcus", "bone devil", "centipede", "cobra", "couatl",
                   "giant spider", "jellyfish", "killer bee", "pit viper", "quasit", "queen bee", "rabid rat",
                   "scorpion", "snake", "soldier ant", "vampire bat", "water moccasin"}
# rev 30: spells (spell.c): which take a direction, and which of those are aimed at a monster
SPELL_AT_MON = {"force bolt", "magic missile", "sleep", "cone of cold", "fireball", "drain life", "finger of death",
                "slow monster", "polymorph", "cancellation", "teleport away", "turn undead"}
SPELL_SELF = {"healing", "extra healing"}
SPELL_DIR = SPELL_AT_MON | SPELL_SELF | {"knock", "wizard lock", "dig", "stone to flesh"}
SPELL_NOTE = {"knock": "opens locked doors and boxes and LOWERS A RAISED DRAWBRIDGE", "force bolt": "2d12 damage; it "
              "DESTROYS a drawbridge", "sleep": "a ray that puts monsters to sleep; it bounces",
              "healing": "heals you d8 per 2 levels", "extra healing": "heals you well",
              "identify": "identifies pack items", "remove curse": "uncurses what you wear and wield",
              "magic mapping": "maps the level", "detect monsters": "shows every monster on the level",
              "cause fear": "monsters near you flee", "haste self": "makes you fast for a while",
              "levitation": "you float for a while (over water too)", "cure blindness": "ends blindness",
              "cancellation": "strips a monster's special attacks", "cone of cold": "a ray of cold; it bounces",
              "magic missile": "a ray, 2d6 or more; it bounces"}
UNICORN_OF = {1: "white unicorn", 0: "gray unicorn", -1: "black unicorn"}
SEDUCE = {"incubus": "SEDUCES: takes off your armor piece by piece and may drain a level or energy - kill it at "
                     "range or fast; it is not after your HP",
          "succubus": "SEDUCES: takes off your armor piece by piece and may drain a level or energy - kill it at "
                      "range or fast; it is not after your HP",
          "umber hulk": "ITS GAZE CONFUSES you when you see it (you then move and attack in random directions)"}
TAGS21 = {"fire elemental": "HITTING IT BURNS YOU: each melee blow that lands costs you fire damage unless you resist "
                            "fire (66 HP was lost to one this way) - zap or throw from a distance, or leave it",
          "pyrolisk": "ITS GAZE BURNS your scrolls and potions (and you, unless you resist fire) - kill it at range",
          "Nazgul": "BREATHES SLEEP GAS (you fall asleep unless you resist sleep) and drains levels"}
MAX_HIT18 = {"warg": 16, "minotaur": 76, "zruty": 41, "mastodon": 64}
MAX_HIT20 = {"plains centaur": 6, "forest centaur": 14, "mountain centaur": 22, "ogre": 10, "ogre lord": 12,
             "ogre king": 15, "black pudding": 24, "brown pudding": 4, "ochre jelly": 18, "stalker": 16,
             "vampire": 12, "vampire lord": 16, "Vlad the Impaler": 30, "leather golem": 12, "wood golem": 12,
             "flesh golem": 32, "clay golem": 30, "stone golem": 24, "glass golem": 32, "iron golem": 40,
             "gold golem": 12, "salamander": 52, "balrog": 56, "pit fiend": 24, "ice devil": 28, "horned devil": 17,
             "marilith": 46, "shopkeeper": 32, "watch captain": 32, "werewolf": 8, "cobra": 8, "bugbear": 8,
             "dwarf lord": 8, "Elvenking": 16, "long worm": 4, "lich": 10, "demilich": 12, "master lich": 18,
             "arch-lich": 30, "Nazgul": 4, "couatl": 13, "ki-rin": 28, "Angel": 26, "shark": 20, "giant eel": 12,
             "electric eel": 24, "kraken": 46, "red dragon": 32, "white dragon": 32, "blue dragon": 32,
             "green dragon": 32, "black dragon": 32, "orange dragon": 32, "yellow dragon": 32, "gray dragon": 32,
             "silver dragon": 32, "trapper": 8, "lurker above": 8, "skeleton": 9, "human zombie": 8,
             "giant zombie": 16, "human mummy": 12, "ettin mummy": 16, "cockatrice": 3}
HORN_RE = r"\b(fire|frost) horn\b"
NODIR_WAND = r"wand of (create monster|light|secret door detection|enlightenment|wishing)\b"
MEDUSA_WET = 100  # rev 32 (six replayed games: 316-715 at first sight, 0 on other levels, Castle moat 94): marks Medusa's level
NO_CROSS = r"\b(hole|trap door|level teleporter|magic portal)\b"  # rev 18: traps a walk never crosses


def wand_key(text):
    return re.sub(r"^(an?|the|\d+) ", "", text.split(" (")[0]).replace("uncursed ", "").replace("cursed ", "") \
        .replace("blessed ", "")


def menu_entries(screen, gold=False):
    """(letter, text) of a NetHack menu, read from the column where the menu is drawn: a small menu is drawn over the
    right part of the map, so its lines don't start at the left edge."""
    rows = screen.splitlines()
    col = None
    for r in rows:
        m = re.search(r"\((?:end|\d+ of \d+)\)", r)
        if m:
            col = m.start()
    if col is None:
        return re.findall(r"^\s*([a-zA-Z$]) - (.*)$" if gold else r"^\s*([a-zA-Z]) - (.*)$", screen, re.M)
    out = []
    for r in rows:
        m = re.match(r"\s*([a-zA-Z$]) - (.*)$" if gold else r"\s*([a-zA-Z]) - (.*)$", r[col:])
        if m:
            out.append((m.group(1), m.group(2).rstrip()))
    return out


class Watch:
    """The standard interrupts (design 3.1): what a multi-step action checks after each step."""

    def __init__(self, h3, hp_drop=True):
        self.h3, self.hp_drop = h3, hp_drop
        bl = h3.game.obs["blstats"]
        self.hp, self.hunger, self.cond, self.depth = int(bl[10]), int(bl[21]), int(bl[25]), int(bl[12])
        mons = h3.scan_monsters(h3.game.obs)
        self.hostiles = Counter(m["name"] for m in mons if m["status"] == "hostile")
        self.slow0 = {(m["x"], m["y"]) for m in mons if m["p"] is not None and m["p"].mmove < SLOW}
        self.dist0 = {}
        for m in mons:
            self.dist0[m["name"]] = min(self.dist0.get(m["name"], 99), m["dist"])

    def valuables(self):
        """Rev 27: squares showing a wand, ring, amulet, scroll, potion or spellbook, outside known shops."""
        obs = self.h3.game.obs
        gl = obs["glyphs"]
        depth = int(obs["blstats"][12])
        shop = self.h3.shop_sq.get(depth, ())
        out = {}
        for yy, xx in zip(*((gl >= nh.GLYPH_OBJ_OFF) & (gl < nh.GLYPH_CMAP_OFF)).nonzero()):
            oc = ord(nh.objclass(nh.glyph_to_obj(int(gl[yy, xx]))).oc_class)
            if oc in VALUABLE and (int(xx), int(yy)) not in shop:
                out[(int(xx), int(yy))] = VALUABLE[oc]
        return out

    def check(self, msgs):
        """Why to stop now, or None."""
        obs = self.h3.game.obs
        bl = obs["blstats"]
        if int(bl[12]) != self.depth:
            return "level changed"
        if getattr(self, "items0", None) is not None:
            now_v = self.valuables()
            fresh = [(k, v) for k, v in now_v.items() if k not in self.items0]
            self.items0 |= set(now_v)
            if fresh:
                (fx, fy), kind = fresh[0]
                return (f"a {kind} came into view {A.offset_text(fx - int(bl[0]), fy - int(bl[1]))} (ITEMS IN VIEW "
                        "has it: goto_I<n> fetches it)")
        if self.hp_drop and int(bl[10]) < self.hp:
            return "HP dropped"
        if int(bl[21]) > self.hunger:
            return "hunger changed"
        if int(bl[25]) & ~self.cond & STATUS_BITS:
            return "new status effect"
        now = self.h3.scan_monsters(obs)
        if any(m["dist"] == 1 and m["status"] in ("hostile", "unknown")
               and not (self.h3.rev >= 3 and m["p"] is not None and m["p"].mmove < SLOW)
               and not (self.h3.rev >= 22 and m["name"] == "gas spore") for m in now):
            return "a monster is next to you"  # (rev 22: a gas spore only harms when it is killed)
        if self.h3.rev >= 11 and any(m["dist"] == 1 and m["status"] in ("hostile", "unknown") and m["p"] is not None
                                     and 0 < m["p"].mmove < SLOW and (m["x"], m["y"]) not in self.slow0 for m in now):
            return "a slow monster crept up next to you"  # rev 11: it moved there itself (you didn't walk past it)
        counts = Counter(m["name"] for m in now if m["status"] == "hostile")
        new = [n for n, c in counts.items() if c > self.hostiles.get(n, 0)]
        if new and self.h3.rev >= 9:
            # rev 9: one that went out of view (or out of telepathy range) and came back is not new; far ones wait
            near = {m["name"] for m in now if m["status"] == "hostile" and m["dist"] <= 3}
            step, depth = self.h3.tracker.step, int(bl[12])
            new = [n for n in new if n in near or (
                step - self.h3.recent.get((depth, n), (-10**9,))[0] > 30
                and any(m["name"] == n and m["dist"] <= 15 for m in now))]
        if new and self.h3.rev >= 17:
            # rev 17: a mold or other monster that can't move, standing where it was seen before, is not news
            d_ = int(bl[12])
            known = {(k[1], k[2]) for k in self.h3.slow_mem if k[0] == d_}
            new = [n for n in new if not all((m["x"], m["y"]) in known and m["p"] is not None and m["p"].mmove < SLOW
                                             for m in now if m["name"] == n and m["status"] == "hostile")]
        if new:
            return f"new monster in view: {new[0]}"
        for t in msgs:
            if self.h3.rev >= 17 and t and all(re.match(r"(\$|[a-zA-Z]) - .+\.$", part.strip())
                                               for part in t.split("  ") if part.strip()):
                continue  # rev 17: "$ - 41 gold pieces." / "b - a dagger.": picked up while walking
            if self.h3.rev >= 9 and re.search(r"wave of psychic energy|locks on to your|not affected by", t):
                continue  # rev 9: a blast that hurts stops on the HP drop; harmless ones don't stop you
            if self.h3.rev >= 15 and re.search(r"You turn into|You feel feverish|You return to (?:human|your)|"
                                               r"Your armor falls|You drop your|You break out of your armor", t):
                return "you changed form"
            if self.h3.rev >= 16 and re.search(r"You see here [^|]*\b(wand|ring|amulet)\b(?! mail)", t) and (
                    int(bl[12]), int(bl[0]), int(bl[1])) not in self.h3.food_stops:
                self.h3.food_stops.add((int(bl[12]), int(bl[0]), int(bl[1])))
                return "a wand, ring or amulet here (small and valuable: pick it up)"
            if self.h3.rev >= 12 and re.search(r"You see here", t) and not FOOD_RE12.search(t):
                pass
            elif self.h3.rev >= 15 and re.search(r"You see here", t) and (
                    int(bl[12]), int(bl[0]), int(bl[1])) in self.h3.food_stops:
                pass  # rev 15: already stopped here for this food
            elif self.h3.rev >= 9 and re.search(r"You see here (?:an? |\d+ )?(?:\w+ )*?(food ration|cram ration|lembas|"
                                              r"K-ration|C-ration|tin|fortune cookie|apple|orange|banana|carrot|melon|"
                                              r"pancake|candy bar|egg|lump of royal jelly|tripe ration|meatball|"
                                              r"slime mold|kelp frond|eucalyptus leaf|cream pie|clove of garlic)", t):
                self.h3.food_stops.add((int(bl[12]), int(bl[0]), int(bl[1])))
                return "food here"
            if self.h3.rev >= 29 and re.search(
                    r" picks up |You must have been|You haven't been|You (float|fly) (over|above)|"
                    r"You try to feel what is lying|[Oo]ther things that are here|You feel no objects", t) and not \
                    re.search(r"bites|hits|stings|zaps|throws|shoots|casts|breathes", t):
                continue  # rev 29: a monster picking things up, attribute exercise, floating over a pit
            if self.h3.rev >= 4 and (PET_MSG.search(t) or re.search(
                    r"You see here|There are (?:several|many) objects here|Things that are here|You feel here", t)):
                continue  # rev 4: items you pass are listed afterwards; your pet's doings don't stop you
            if re.search(r"You see here|There are (?:several|many) objects here|Things that are here", t):
                key = (int(bl[12]), int(bl[0]), int(bl[1]))
                if key not in self.h3.seen_piles:
                    self.h3.seen_piles.add(key)
                    return "items here"
            elif self.h3.rev >= 7 and re.search(r"you move the boulder|You hear a monster behind the boulder", t):
                continue
            elif self.h3.rev >= 8 and re.search(r"unnaturally quiet|sad feeling|You smell|eerie feeling|strange "
                                                r"vibration|You feel a draft|You feel lonely|You feel like someone", t):
                continue  # rev 8: level and pet flavour messages  # rev 7: pushing a boulder along is what the walk is for
            elif t and not ROUTINE.search(t):
                return "message"
        return None


TROLLS = ("troll", "ice troll", "rock troll", "water troll", "Olog-hai")
BUC_STRIP = lambda t: re.sub(r"^(an?|the) ", "", re.sub(r"\b(uncursed|cursed|blessed) ", "", t))  # rev 35: an altar adds these words


# rev 45: depth -> (max HP floor, XL floor, experts' 25th-percentile max HP, XL, 75th-percentile AC) on first arrival,
# from 430 to 500 expert Valkyrie sessions per depth in the NAO top-10 recordings
SHALLOW_STRENGTH = {5: (40, 5, 59, 6, -2), 6: (48, 6, 65, 6, -3), 7: (55, 6, 72, 7, -3), 8: (62, 7, 77, 8, -4),
                    9: (70, 8, 82, 9, -5)}


STUCK_MOVES = 40  # rev 46: how long a boulder that would not move stays closed in that direction


class H3:
    def __init__(self, sess, rev=HARNESS3_REV):
        self.s, self.rev = sess, rev
        sess.tracker.on_forget = self.forget_level  # rev 23 (it checks the revision itself)
        sess.tracker.ate27 = self.rev >= 27  # rev 27: interrupted meals count for "last ate"
        sess.tracker.ate29 = self.rev >= 29  # rev 29: ...but "You finish your dressing maneuver" is not a meal
        self.corpses = {}        # (depth, x, y) -> (turn the monster died, corpse monster name)
        self.prev_mons = {}      # (depth, x, y) -> monster name seen there at the last view
        self.seen_piles = set()  # (depth, x, y) of item piles already reported
        self.luck_bad_until = -1
        self.elbereth_at = None  # (depth, x, y) where we last engraved Elbereth
        self.here = []           # items on this square (from looking, which takes no game time)
        self.engraving = ""      # what is written on this square
        self.desc = {}           # action -> description, for the current view
        self.mons, self.items, self.feats = [], [], []
        self._looked = None
        # rev 3
        self.locked = set()      # (depth, x, y) of doors found locked
        self.blocked = set()     # (depth, x, y) of boulders that would not move
        self.stuck = {}          # rev 46: (depth, x, y) of such a boulder -> {direction of the push: move number}
        self.tune_hist = {}      # rev 46: depth -> [(tune played, gears, tumblers)] at the drawbridge
        self.passtune = None     # rev 46: the tune that worked
        self.level_since = None  # rev 47: (depth, move number) on arriving on this level
        self.bad = {}            # (depth, x, y) -> step an exploration target could not be reached
        self.obj_mem = {}        # (depth, x, y) -> last item seen there (a monster may stand on it now)
        self.wand_hints = {}     # rev 16: wand name -> what its engrave-test showed
        self.thrown_mem = {}     # rev 16: (depth, x, y) -> missiles thrown at a monster there (a corpse may cover them)
        self.targets_now = []    # exploration targets of the current view (explore_N)
        self.arrive_why = None   # rev 4: an interrupt seen on the step that arrived
        self.slow_mem = {}       # rev 5: (depth, x, y) -> (name, step) of a slow hostile last seen there
        self.picking = False     # rev 6: a pick-up is in progress (heavy loads are accepted)
        self.hero_form = None    # rev 7: the hero's own monster form (seen on the first view); another = polymorphed
        self.poly = None         # rev 7: the form you are polymorphed into, or None
        self.recent = {}         # rev 7: (depth, name) -> (step, x, y) where a hostile was last seen
        self.closed_signs = set()  # rev 7: (depth, x, y) where "Closed for inventory" was read (a shop door is next to it)
        self.terrain_seen = {}   # rev 7: depth -> bool array of squares whose floor (not an item) has been seen
        self.walk_msgs = []
        self.heavy_squeeze = False  # rev 8: a diagonal squeeze was refused ("carrying too much to get through")
        self.trap_mem = set()       # rev 8: (depth, x, y) where a trap went off
        self.trap_names = {}        # rev 14: (depth, x, y) -> trap found there by searching
        self.bad_glyph = {}         # rev 14: what an unreachable target looked like when it was marked
        self.stuck_stone = False    # rev 15: a stone you carry could not be dropped (a cursed loadstone)
        self.food_stops = set()     # rev 15: squares a walk already stopped at for food
        self.last_msgs = ""         # rev 8: messages of the last action
        self.still = {}             # rev 9: (depth, name) -> (x, y, step first seen there)
        self.still2 = {}            # rev 42: (depth, name, x, y) -> [step first seen there, step last seen there]
        self.wand_takers = set()    # rev 44: (depth, monster name) seen picking up or zapping a wand
        self.all_mons = []          # rev 9: every monster on the map now
        self.empty_wands = set()    # rev 9: inventory texts of wands that said "Nothing happens"
        self.wet_seen = {}          # rev 32: depth -> most water squares seen at once (Medusa's level is mostly water)
        self.medusa_dead = False    # rev 32
        self.vault_guard = None     # rev 32: (depth, step) a vault guard was last seen
        self.no_dig = set()         # rev 9: depths where digging down only makes a pit
        self.medusa_depth = None    # rev 9: the level where Medusa was seen
        self.hard_floor = set()     # rev 29: levels where the game said the floor is too hard to dig in
        self.in_pit = False         # rev 9: stuck in a pit (from the messages)
        self.shop_sq = {}           # rev 9: depth -> squares inside a shop
        self.locked_box = set()     # rev 9: (depth, x, y) of a box found locked
        self.hp_before = None       # rev 9: HP when the last view was shown
        self.feat_mem = {}          # rev 9: (depth, x, y) -> feature seen there (an altar under items stays one)
        self.last_pos = None
        self.obj_body = {}          # rev 13: (depth, x, y) -> monster of a remembered corpse
        self.corpse_hist = {}       # rev 13: (depth, x, y) -> {name: record} of earlier corpses on that square
        self.held = False           # rev 10: a monster holds you (from the messages)
        self.fast = False           # rev 10: intrinsic speed ("You feel quick!")
        self.slowed = set()         # rev 10: (depth, name) of monsters seen slowing down
        self.i_marks = {}           # rev 10: (depth, x, y) -> step an unseen-monster mark was first seen
        self.pit_at = None          # rev 17: (depth, x, y) of the pit you are in
        self.bear_at = None         # rev 18: (depth, x, y) of the bear trap that holds you
        self.fall_traps = set()     # rev 18: (depth, x, y) of holes and trap doors you fell through
        self.mon_exits = []         # rev 17: (x, y, kind, monster) of unexplored exits a monster stands on

    @property
    def game(self):
        return self.s.game

    @property
    def tracker(self):
        return self.s.tracker

    # ------------------------------------------------------------------ what the model sees

    def scan_monsters(self, obs):
        bl = obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        glyphs, chars, sd = obs["glyphs"], obs["chars"], obs["screen_descriptions"]
        hallu = int(bl[25]) & nh.BL_MASK_HALLU
        if self.rev >= 7:
            eng = self.engulfer(obs)
            if eng:
                p = nh.permonst(eng[0])
                return [{"name": p.mname, "p": p, "x": x + eng[1], "y": y + eng[2], "dx": eng[1], "dy": eng[2],
                         "dist": 1, "status": "hostile", "char": "", "engulfer": True}]
        out = []
        for yy, xx in zip(*((glyphs < nh.GLYPH_OBJ_OFF).nonzero())):
            xx, yy = int(xx), int(yy)
            if (xx, yy) == (x, y):
                continue
            g = int(glyphs[yy, xx])
            if nh.glyph_is_invisible(g):
                name, p, status = "unseen monster", None, "unknown"
                if self.rev >= 10:  # rev 10: a mark nothing has attacked from for 5 moves is stale
                    k = (int(bl[12]), xx, yy)
                    first = self.i_marks.setdefault(k, self.tracker.step)
                    if self.tracker.step - first > 5 and not re.search(r"\bIt (hits|bites|misses|stings|touches)",
                                                                       self.last_msgs):
                        continue
            elif nh.glyph_is_monster(g):
                p = nh.permonst(nh.glyph_to_mon(g))
                name, text = p.mname, _txt(sd[yy, xx])
                status = ("unknown" if hallu else "tame" if nh.glyph_is_pet(g) or text.startswith("tame ")
                          else "peaceful" if "peaceful" in text else "hostile")
            else:
                continue
            out.append({"name": name, "p": p, "x": xx, "y": yy, "dx": xx - x, "dy": yy - y,
                        "dist": max(abs(xx - x), abs(yy - y)), "status": status, "char": chr(chars[yy, xx])})
            if self.rev >= 9 and nh.glyph_is_detected_monster(g):
                out[-1]["sensed"] = True
        out.sort(key=lambda m: (m["dist"], m["y"], m["x"]))
        return out

    def water_near(self, obs):
        bl = obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        sd = obs["screen_descriptions"]
        H, W = obs["glyphs"].shape
        return any(re.search(r"\b(water|moat|pool)\b", _txt(sd[y + dy, x + dx]))
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                   if (dx or dy) and 0 <= x + dx < W and 0 <= y + dy < H)

    def still_for(self, m):
        """Rev 9: moves this monster has stood on the same square (it was seen there each time)."""
        bl = self.game.obs["blstats"]
        if self.rev >= 42:
            # rev 42: per square, so several monsters of one name each keep their own count (fable-g112: a court
            # of sleeping hobgoblins was never shown as asleep)
            r2 = self.still2.get((int(bl[12]), m["name"], m["x"], m["y"]))
            return self.tracker.step - r2[0] if r2 else 0
        rec = self.still.get((int(bl[12]), m["name"]))
        return self.tracker.step - rec[2] if rec and rec[:2] == (m["x"], m["y"]) else 0

    def engulfer(self, obs):
        """Rev 7: (monster index, dx, dy) of the monster that has engulfed you (its insides surround you on the map),
        or None."""
        bl = obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        glyphs = obs["glyphs"]
        H, W = glyphs.shape
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            if 0 <= x + dx < W and 0 <= y + dy < H and nh.glyph_is_swallow(int(glyphs[y + dy, x + dx])):
                return (int(glyphs[y + dy, x + dx]) - nh.GLYPH_SWALLOW_OFF) >> 3, dx, dy
        return None

    def in_line(self, obs, m, reach=8):
        """A straight, clear line from you to monster m within reach (walls, closed doors, boulders and other
        monsters block it)."""
        dx, dy = m["dx"], m["dy"]
        if not (dx == 0 or dy == 0 or abs(dx) == abs(dy)) or m["dist"] > reach:
            return None
        sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
        bl = obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        glyphs, chars = obs["glyphs"], obs["chars"]
        for i in range(1, m["dist"]):
            cx, cy = x + sx * i, y + sy * i
            g = int(glyphs[cy, cx])
            if (A.cmap_at(glyphs, cx, cy) in A.IMPASSABLE | A.CLOSED_DOORS or nh.glyph_is_monster(g)
                    or nh.glyph_is_invisible(g) or chr(chars[cy, cx]) in "`0"):
                return None
        return next(d for d, (ddx, ddy, _) in A.DIRS.items() if (ddx, ddy) == (sx, sy))

    def tags(self, obs, m):
        name, p, out = m["name"], m["p"], []
        if self.rev >= 9 and int(obs["blstats"][25]) & nh.BL_MASK_HALLU:
            return []  # rev 9: hallucinated names: their tags would be made up too
        hazard = A.melee_hazard(obs, name, hard=True)
        blind = int(obs["blstats"][25]) & nh.BL_MASK_BLIND
        if hazard and self.rev >= 14 and name in TOUCH_STONES and any(
                "weapon in hand" in t for _, _, t in self.inventory_items(obs)) and not self.nohands():
            out.append("NEVER MELEE BARE-HANDED (touching it turns you to stone): hitting it with your wielded weapon "
                       "is safe; its hiss can still start stoning - eat a lizard or acidic corpse if it does")
        elif hazard and not (name == "floating eye" and blind):
            out.append(f"NEVER MELEE ({hazard})")
        elif self.rev >= 15 and name.startswith("were"):
            out.append("LYCANTHROPY: its bite in animal form can make you a were-creature (you then turn into one at "
                       "random, dropping armor and weapon; a safe prayer, holy water or wolfsbane cures it) - kill it "
                       "at range, or while it is in @ form" + (
                           "; in animal form it also SUMMONS a pack of its animals (rats, jackals or wolves) around you: "
                           "meet it in a corridor or doorway and above half HP, not in the open" if self.rev >= 28 else ""))
        elif name == "acid blob":
            out.append("PASSIVE: hitting it corrodes your weapon")
        if name in STEALS:
            out.append(STEALS[name])
        if self.rev >= 18 and name in SEDUCE:
            out.append(SEDUCE[name])
        if self.rev >= 21 and name in TAGS21:
            out.append(TAGS21[name])
        if name in EXPLODES and (self.rev >= 9 or "sphere" not in name):
            out.append(EXPLODES[name].replace(" (melee is fine)", "; meleeing it blinds you too" if self.rev < 18 else
                                              "; killing it in melee is safe (it explodes only as its own attack)")
                       if self.rev >= 9 else EXPLODES[name])
        if self.rev >= 9 and name == "Medusa":
            out.append("HER GAZE TURNS YOU TO STONE if you see her: never approach, attack or zap her unless you are "
                       "blind or have reflection (she looks like @ on the map)")
        if p is not None and self.rev >= 16 and (name in MAX_HIT or (self.rev >= 18 and name in MAX_HIT18)
                                                 or (self.rev >= 20 and name in MAX_HIT20)
                                                 or (self.rev >= 24 and name in MAX_HIT24)):
            bl = obs["blstats"]
            per_turn = MAX_HIT.get(name, MAX_HIT18.get(name, 0)) * max(p.mmove, 12) // (15 if self.fast else 12)
            if self.rev >= 19:
                per_turn = self.max_round(m)
            if (per_turn * 10 >= int(bl[11]) * 3 or per_turn >= 25 or (self.rev >= 27 and per_turn * 4 >= int(bl[11]))) \
                    and (self.rev < 24 or per_turn >= 15 or (
                    self.rev >= 25 and per_turn >= 10 and not (self.rev >= 26 and name in WEAPON_USERS))):
                out.append(f"HITS HARD: up to about {per_turn} HP per turn of yours (speed {p.mmove}"
                           + (", so it gets extra attacks" if p.mmove > (15 if self.fast else 12) else "")
                           + ") - don't melee it below that HP; fight it from stairs or at range")
        if self.rev >= 24 and name in GRABS24 and name != "lichen":
            out.append("HOLDS ON once it hits: you can't step or flee away from it until it is dead" if self.rev < 26
                       else "CAN HOLD ON to you when it hits: while it does you can't step or flee away")
        if self.rev >= 24 and name == UNICORN_OF.get(int(obs["blstats"][26]) if len(obs["blstats"]) > 26 else 9):
            out.append("YOUR OWN ALIGNMENT'S UNICORN: killing it costs 5 Luck (prayers then fail for a long time) - "
                       "don't fight it; leave the level or keep a wall between you, it rarely presses an attack")
        if p is not None:
            if p.mmove > 12:
                out.append("FAST")
            if name in MULTI_ATTACK:
                out.append("MULTI-ATTACK")
            if self.rev >= 29 and (p.mflags1 & M1_POIS or name in POISON_BITERS29):
                # rev 29: the list is now read from monst.c (rev 27's was from memory: a homunculus's bite is sleep,
                # a giant beetle's is plain, and the vampire bat and jellyfish were missing)
                bites = name in POISON_BITERS29
                out.append("POISONOUS" + (
                    " BITE OR STING: about 1 hit in 8 poisons (Str loss or extra damage), and about 1 poisoning in 30 "
                    "KILLS OUTRIGHT at any HP unless you resist poison - don't trade many blows with it"
                    if bites and not self.poison_res(obs) else
                    " (you resist poison)" if bites else " (to eat: its corpse is poisonous; its attacks are not)"))
            elif p.mflags1 & M1_POIS and self.rev >= 27:
                out.append("POISONOUS" + (
                    " BITE OR STING: about 1 hit in 8 poisons (Str loss or extra damage), and about 1 poisoning in 30 "
                    "KILLS OUTRIGHT at any HP unless you resist poison - don't trade many blows with it"
                    if name in POISON_BITERS and not self.poison_res(obs) else
                    " (to eat: its corpse is poisonous)" if name not in POISON_BITERS else " (you resist poison)"))
            elif p.mflags1 & M1_POIS:
                out.append("POISONOUS")
            if self.rev >= 17 and p.mflags1 & M1_CONCEAL and m["char"] == "S":
                out.append("HIDES UNDER ITEMS (more may lie unseen under items and corpses)")
        if m["char"] == "@" or name in IGNORES_ELBERETH:
            out.append("IGNORES ELBERETH")
        if self.rev >= 8:
            if (m["char"] in ("@", "C") or re.search(r"\b(orc|Uruk-hai|dwarf|gnome|kobold|hobbit)\b", name)
                    or name.endswith(("orc", "-hai"))) and not (self.rev >= 9 and re.search(r"zombie|mummy", name)):
                out.append("USES ITEMS: may shoot, throw potions (sleep, paralysis) or zap wands from a distance")
            elif self.rev >= 44 and (int(obs["blstats"][12]), name) in self.wand_takers:
                # rev 44: haiku-g117 rested on Elbereth beside a quasit that had just picked up a wand of lightning
                out.append("HAS A WAND (it was seen picking one up or zapping it): a ray ignores your HP and "
                           "Elbereth does not stop it - kill it now, or get out of its line and off the level")
            elif self.rev >= 41 and m["char"] in ("O", "H", "T", "&", "V", "L"):
                # rev 41: ogre kings killed opus-g413 (wand of death) and opus-g111 (wand of sleep)
                out.append("MAY ZAP WANDS (sleep, death, lightning): its listed damage is melee only - a ray ignores "
                           "your HP unless you have reflection or the resistance")
            if name in ("brown pudding", "black pudding"):
                out.append("hitting it with an iron weapon SPLITS it in two" + ("; its bite rots leather armor"
                                                                               if name == "brown pudding" else
                                                                               "; its bite corrodes"))
        return out

    def max_round(self, m):
        """Rev 19: the most a monster can do between two of your moves: its attack dice at their maximum, half as much
        again for one that fights with a weapon (the dice don't include the weapon's own damage), and its speed
        against 12 - being fast yourself doesn't make its round smaller (a captain "up to 25" did 31 and 36)."""
        name, p = m["name"], m["p"]
        if self.rev >= 24:
            return MAX_HIT24.get(name, 0) * max(p.mmove, 12) // 12  # weapon damage is in the table already
        base = MAX_HIT.get(name, MAX_HIT18.get(name, 0))
        if self.rev >= 20:
            base = base or MAX_HIT20.get(name, 0)
        armed = m["char"] in ("@", "C") or re.search(r"\b(orc|Uruk-hai|dwarf|gnome|elf|soldier|sergeant|lieutenant|"
                                                     r"captain|giant)\b", name) or (self.rev >= 20 and re.search(
                                                         r"\bogre\b|balrog|salamander|skeleton|watch", name)) or name.endswith(("orc", "-hai", "-elf"))
        if armed and not re.search(r"zombie|mummy", name):
            base = base * 3 // 2
        return base * max(p.mmove, 12) // 12

    def scan_items(self, obs, dist):
        if self.rev >= 3:
            return self.scan_items3(obs, dist)
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs, chars, sd = obs["glyphs"], obs["chars"], obs["screen_descriptions"]
        out = []
        for yy, xx in zip(*((glyphs >= nh.GLYPH_OBJ_OFF) & (glyphs < nh.GLYPH_CMAP_OFF)).nonzero()):
            xx, yy = int(xx), int(yy)
            g = int(glyphs[yy, xx])
            if (xx, yy) == (x, y) or not (nh.glyph_is_object(g) or nh.glyph_is_body(g)) or chr(chars[yy, xx]) in "`0":
                continue
            if (xx, yy) not in dist:
                continue
            text = _txt(sd[yy, xx]) or A.ITEM_CLASSES.get(chr(chars[yy, xx]), "object")
            if nh.glyph_is_body(g):
                text += f" ({self.corpse_age_text(depth, xx, yy, nh.permonst(g - nh.GLYPH_BODY_OFF).mname)})"
            out.append({"x": xx, "y": yy, "steps": dist[(xx, yy)], "text": text, "dx": xx - x, "dy": yy - y})
        out.sort(key=lambda i: (i["steps"], i["y"], i["x"]))
        return out[:6]

    def scan_items3(self, obs, dist):
        """Rev 3: also statues, items a monster now stands on (remembered from earlier views) and items seen but not
        reachable yet (e.g. found by a detection scroll; no goto for those)."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs, chars, sd = obs["glyphs"], obs["chars"], obs["screen_descriptions"]
        out = []
        H, W = glyphs.shape
        shop = self.shop_squares(obs, depth) if self.rev >= 12 else set()
        for yy in range(H):
            for xx in range(W):
                if (xx, yy) == (x, y):
                    continue
                g = int(glyphs[yy, xx])
                key = (depth, xx, yy)
                if nh.glyph_is_object(g) or nh.glyph_is_body(g) or nh.glyph_is_statue(g):
                    text = _txt(sd[yy, xx]) or A.ITEM_CLASSES.get(chr(chars[yy, xx]), "object")
                    if re.search(r"\bboulders?$", text):
                        self.obj_mem.pop(key, None)
                        continue
                    if nh.glyph_is_body(g) and self.rev >= 13:
                        self.obj_mem[key] = text  # rev 13: the age is added when shown, so a remembered one stays current
                        self.obj_body[key] = nh.permonst(g - nh.GLYPH_BODY_OFF).mname
                        text += f" ({self.corpse_age_text(depth, xx, yy, self.obj_body[key])})"
                    elif nh.glyph_is_body(g):
                        text += f" ({self.corpse_age_text(depth, xx, yy, nh.permonst(g - nh.GLYPH_BODY_OFF).mname)})"
                        self.obj_mem[key] = text
                    else:
                        self.obj_mem[key] = text
                        self.obj_body.pop(key, None)
                    if self.rev >= 16 and key in self.thrown_mem and self.thrown_mem[key] not in text:
                        text += f" (your thrown {self.thrown_mem[key]} may be under it)"
                elif (self.rev >= 36 and key in self.obj_mem and self.obj_body.get(key) in TROLLS
                      and nh.glyph_is_monster(g) and not nh.glyph_is_pet(g)
                      and nh.permonst(nh.glyph_to_mon(g)).mname in TROLLS):
                    # rev 36: the troll standing on its own corpse's square IS the corpse, revived (opus-g440/441/443
                    # kept seeing "a troll corpse ... a monster is standing on it" after it rose)
                    del self.obj_mem[key]
                    self.obj_body.pop(key, None)
                    getattr(self, "pile_mem", {}).pop(key, None)
                    continue
                elif key in self.obj_mem and ((nh.glyph_is_monster(g) and not nh.glyph_is_pet(g))
                                              or nh.glyph_is_invisible(g)):
                    text = self.obj_mem[key] + (f" ({self.corpse_age_text(depth, xx, yy, self.obj_body[key])})"
                                                if self.rev >= 13 and key in self.obj_body else "") \
                        + " (a monster is standing on it)"
                else:
                    if key in self.obj_mem and A.cmap_at(glyphs, xx, yy) is not None:
                        del self.obj_mem[key]  # the square shows floor again: the item is gone
                        if self.rev >= 22:
                            getattr(self, "pile_mem", {}).pop(key, None)
                            self.obj_body.pop(key, None)
                    if self.rev >= 16 and A.cmap_at(glyphs, xx, yy) is not None:
                        self.thrown_mem.pop(key, None)
                    continue
                if self.rev >= 22:
                    pile = getattr(self, "pile_mem", {}).get(key)
                    if pile:  # what you saw when you stood there
                        rest = [t_ for t_ in pile if t_.split(" (")[0] not in text]
                        if rest:
                            text += " (A PILE - also there when you stood on it: " + "; ".join(rest)[:160] + ")"
                    if self.rev >= 36:
                        age = self.corpse_age(depth, xx, yy, self.obj_body[key]) if key in self.obj_body else None
                        if (self.obj_body.get(key) in TROLLS or re.search(r"\b(troll|Olog-hai) corpse", text)) \
                                and (age is None or age <= 250):
                            text += (" (TROLLS REVIVE from their corpse, usually within about 50 turns: eat it at "
                                     "once or expect it back - and don't rest beside it)")
                    elif re.search(r"\btroll corpse", text):
                        text += " (TROLLS REVIVE from their corpse within about 50 turns: eat it at once or expect it back)"
                if self.rev >= 8 and key in self.trap_mem:
                    text += " (a TRAP went off on that square)"
                if (xx, yy) in shop:
                    text += " (in a shop: for sale)"
                if self.rev >= 24 and "strange object" in text:
                    text += (" (often a MIMIC in disguise: it holds on to whoever touches it and hits for up to 12-20 "
                             "a turn - don't walk into it below full HP)")
                elif self.rev >= 14 and "strange object" in text:
                    text += " (often a MIMIC in disguise: don't walk into it; throw something at it first)"
                out.append({"x": xx, "y": yy, "steps": dist.get((xx, yy)), "text": text, "dx": xx - x, "dy": yy - y})
        out.sort(key=lambda i: (i["steps"] is None, i["steps"] or 0, max(abs(i["dx"]), abs(i["dy"])), i["y"], i["x"]))
        if self.rev >= 19:  # rev 19: a wand, ring or amulet farther off than the 8 nearest items is still worth a line
            extra = [it for it in out[8:] if re.search(r"\b(wand|ring|amulet)\b(?! mail)", it["text"])][:3]
            return out[:8] + extra
        return out[:8]

    def corpse_age(self, depth, x, y, name):
        """Turns since this corpse's monster died, or None if we did not see it die."""
        rec = self.corpses.get((depth, x, y))
        if self.rev >= 13 and (rec is None or rec[1] not in (name, "*")):
            rec = self.corpse_hist.get((depth, x, y), {}).get(name, rec)
        if rec is not None and self.rev >= 9 and rec[1] == "*":
            return int(self.game.obs["blstats"][20]) - rec[0]
        if rec is None or rec[1] != name or (self.rev >= 7 and len(rec) > 2 and rec[2]):
            return None
        return int(self.game.obs["blstats"][20]) - rec[0]

    def corpse_age_text(self, depth, x, y, name):
        if name in ("lichen", "lizard"):
            return "never rots"
        age = self.corpse_age(depth, x, y, name)
        if age is None:
            return "age unknown: not safe to eat"
        if age < 30:
            return f"fresh, died {age} turns ago"
        if age <= 50:
            return f"aging, died {age} turns ago: may be rotten, you can pass out"
        if self.rev >= 28 and age >= 900:
            return ("old: it was long dead before it rose as a zombie or mummy: unsafe" if self.rev < 30 else
                    "old, long dead: unsafe")  # (it said "died 1000 turns ago" on turn 53)
        return f"old, died {age} turns ago: unsafe"

    def corpse_ok(self, obs, name, age):
        """(ok, note) for eating a corpse of this monster that died age turns ago (None = unknown)."""
        p = _find(name)
        if name in NEVER_EAT or name.startswith("were") or "zombie" in name or "mummy" in name:
            return False, NEVER_EAT_WHY.get(name, "never eat")
        if p is not None and p.mflags2 & M2_WERE:
            return False, "lycanthropy"
        race = self.player_race(obs)
        if p is not None and ((race == "human" and p.mflags2 & M2_HUMAN) or (race == "dwarf" and p.mflags2 & M2_DWARF)
                              or (race == "elf" and p.mflags2 & M2_ELF)):
            return False, "cannibalism"
        if name not in ("lichen", "lizard"):
            if age is None:
                return False, "age unknown"
            if age > 50:
                return False, "too old"
        note = []
        if age is not None and 30 <= age <= 50 and name not in ("lichen", "lizard"):
            if self.hostiles_within(obs, 6):
                return False, "aging (you may pass out) with monsters near"
            note.append("aging: may be rotten")
        if p is not None and p.mflags1 & M1_POIS:
            bl = obs["blstats"]
            if int(bl[10]) * 5 < int(bl[11]) * 4:
                return False, "poisonous and HP below 80%"
            if self.rev >= 22 and int(bl[21]) < HUNGRY:
                return False, "poisonous: only when Hungry"
            note.append("poisonous: may lose Str")
        if self.rev >= 11 and name not in ("lichen", "lizard") and self.hostiles_within(obs, 6):
            note.append("any corpse, even fresh, has a 1 in 7 chance of rotten-food effects such as passing out: "
                        "monsters are near")
        return True, ", ".join(note)

    def player_race(self, obs):
        """The player's race, from the game's own description of the player's square."""
        bl = obs["blstats"]
        text = _txt(obs["screen_descriptions"][int(bl[1]), int(bl[0])]).lower()
        for race in ("dwarf", "elf", "gnome", "orc"):
            if race in text:
                return race
        return "human"

    def hostiles_within(self, obs, radius, min_speed=0):
        return [m for m in self.scan_monsters(obs)
                if m["status"] in ("hostile", "unknown") and m["dist"] <= radius
                and (m["p"] is None or m["p"].mmove >= min_speed)]

    def record_deaths(self, obs, msgs):
        """After an action: a monster that was killed leaves a corpse on its square; remember when."""
        if self.rev >= 13:  # keep what each square held before, so a new kill there doesn't erase an older corpse
            before = dict(self.corpses)
            self._record_deaths(obs, msgs)
            for k, rec in before.items():
                if self.corpses.get(k) != rec and self.corpses.get(k, (None, None))[1] != rec[1]:
                    self.corpse_hist.setdefault(k, {})[rec[1]] = rec
            return
        self._record_deaths(obs, msgs)

    def _record_deaths(self, obs, msgs):
        if self.rev >= 22:
            # rev 22: the monster you were fighting died on its square: date its corpse there even when another
            # monster steps onto it at once or its things cover it (it showed "age unknown" to a starving player)
            bl_ = obs["blstats"]
            fa, fn = getattr(self, "fight_at", None), getattr(self, "fight_name", None)
            m_ = re.search(r"You (?:kill|destroy) (?:the ([^!]+)|it)!", " ".join(msgs))
            # (blind with telepathy the monster list still names it, and the game says "You kill it!")
            if m_ and fa and fn and fn != "unseen monster" and (fn == m_.group(1) or (
                    m_.group(1) is None and int(bl_[25]) & nh.BL_MASK_BLIND)) \
                    and fa[0] == int(bl_[12]) and not re.search(r"zombie|mummy", fn) \
                    and max(abs(fa[1] - int(bl_[0])), abs(fa[2] - int(bl_[1]))) <= 1 \
                    and not int(bl_[25]) & nh.BL_MASK_HALLU:
                rec = self.corpses.get(fa)
                if rec is None or rec[0] != int(bl_[20]):
                    self.corpses[fa] = (int(bl_[20]), fn)  # the newest corpse lies on top and is eaten first
        if self.rev >= 18:
            undead = {k for k, n in self.prev_mons.items() if re.search(r"zombie|mummy", n)}
            self._record_deaths17(obs, msgs)
            bl = obs["blstats"]
            if any(re.search(r"\b(kill|destroy)|\bdies\b|is killed", t) for t in msgs):
                for k in undead:  # rev 18: a zombie or mummy leaves the old corpse it was made from
                    if k[0] == int(bl[12]) and nh.glyph_is_body(int(obs["glyphs"][k[2], k[1]])):
                        cname = nh.permonst(int(obs["glyphs"][k[2], k[1]]) - nh.GLYPH_BODY_OFF).mname
                        self.corpses[k] = (int(bl[20]) - 1000, cname)
            return
        self._record_deaths17(obs, msgs)

    def _record_deaths17(self, obs, msgs):
        bl = obs["blstats"]
        depth, turn = int(bl[12]), int(bl[20])
        if self.rev >= 9 and any(re.search(r"\b(kill|destroy)|\bdies\b|is killed", t) for t in msgs) \
                and int(bl[25]) & (nh.BL_MASK_HALLU | nh.BL_MASK_BLIND):
            # rev 9: the name shown (or none, when blind) is not the real one: the corpse you fought over is fresh
            spots = [k[1:] for k in self.prev_mons if k[0] == depth]
            fa = getattr(self, "fight_at", None)
            if fa and fa[0] == depth:
                spots.append(fa[1:])
            if self.rev >= 20:  # rev 20: only where you fought, and never over a corpse already dated
                spots = [sp for sp in ([fa[1:]] if fa and fa[0] == depth else [])
                         if (depth,) + tuple(sp) not in self.corpses]
            for xx, yy in spots:
                if not nh.glyph_is_monster(int(obs["glyphs"][yy, xx])):
                    self.corpses[(depth, xx, yy)] = (turn, "*")
        if any(re.search(r"\b(kill|destroy)|\bdies\b|is killed", t) for t in msgs):
            for (d, xx, yy), name in self.prev_mons.items():
                if d != depth:
                    continue
                g = int(obs["glyphs"][yy, xx])
                if nh.glyph_is_body(g):
                    cname = nh.permonst(g - nh.GLYPH_BODY_OFF).mname
                    if cname == name and (self.corpses.get((depth, xx, yy), (None, None))[1] != cname or (
                            self.rev >= 11 and self.corpses[(depth, xx, yy)][0] != turn
                            and len(self.corpses[(depth, xx, yy)]) == 2)):
                        if self.rev >= 11 and self.corpses.get((depth, xx, yy), (None, None))[1] == cname:
                            self.corpses[(depth, xx, yy)] = (turn, cname)  # rev 11: the newest lies on top, eaten first
                            continue
                        # rev 7: a corpse of its kind was already lying there: which one you'd eat is unknown
                        mixed = self.rev >= 7 and f"{cname} corpse" in self.obj_mem.get((depth, xx, yy), "")
                        self.corpses[(depth, xx, yy)] = (turn, cname, True) if mixed else (turn, cname)
                elif self.rev >= 5 and nh.glyph_is_object(g) and self.corpses.get((depth, xx, yy), (None, None))[1] != name:
                    self.corpses[(depth, xx, yy)] = (turn, name)  # a thrown missile lies on top of the corpse
        if self.rev >= 14 and any(re.search(r"\b(kill|destroy)|\bdies\b|is killed", t) for t in msgs):
            # rev 14: a monster you never saw (invisible, in the dark) dies on the square you attacked
            fa = getattr(self, "fight_at", None)
            if fa and fa[0] == depth and max(abs(fa[1] - int(bl[0])), abs(fa[2] - int(bl[1]))) <= 1:
                g = int(obs["glyphs"][fa[2], fa[1]])
                if nh.glyph_is_body(g):
                    cname = nh.permonst(g - nh.GLYPH_BODY_OFF).mname
                    rec = self.corpses.get(fa)
                    fn = getattr(self, "fight_name", None)
                    other = self.rev >= 20 and fn not in (None, "unseen monster") and fn != cname and not (
                        int(bl[25]) & (nh.BL_MASK_HALLU | nh.BL_MASK_BLIND))
                    # rev 20: you killed a pudding standing on an old orc corpse: that corpse is not fresh
                    if (rec is None or rec[1] != cname) and cname not in self.corpse_hist.get(fa, {}) and not other:
                        self.corpses[fa] = (turn, cname)

    def look(self):
        """Look at this square (':' takes no game time): items here and any engraving."""
        game = self.game
        bl = game.obs["blstats"]
        key = (int(bl[12]), int(bl[0]), int(bl[1]), int(bl[20]))
        if self._looked == key:
            return
        blind22 = self.rev >= 22 and int(bl[25]) & nh.BL_MASK_BLIND
        if blind22 and not getattr(self, "_feel", False):
            # rev 22: while blind ':' means feeling the floor, which takes a game turn: every view cost a turn of
            # monster attacks (opus-g92 lost 72 HP in one rest and saw fight results that didn't match the status)
            felt = getattr(self, "felt", None)
            self.here = list(felt[1]) if felt and felt[0] == key[:3] else []
            self.engraving = ""
            return
        self._looked = key
        game.press(":")
        lines = []
        for _ in range(12):
            screen = A.screen_text(game.obs)
            rows = screen.splitlines()
            if "Things that are here" in screen:
                start = next(i for i, r in enumerate(rows) if "Things that are here" in r)
                col = rows[start].index("Things that are here")
                if self.rev >= 26:  # rev 26: "There is an opulent throne here." stands above the list's header
                    lines += [r[col:].strip() for r in rows[:start] if len(r) > col and r[col:].strip().startswith("There is")]
                for r in rows[start + 1:]:
                    t = r[col:].strip() if len(r) > col else ""
                    if "--More--" in t or not t and lines:
                        break
                    if t:
                        lines.append(t)
                game.press("\r")
                continue
            top = rows[0] if rows else ""
            if self.rev >= 25 and "--More--" in screen and not any("Dlvl:" in r for r in rows):
                # rev 25: a long pile is listed on full-screen pages with no header and no map (12 things under
                # "There are many objects here" were shown as one; reported since opus-g92)
                for r in rows:
                    if "--More--" in r:
                        break
                    if r.strip() and "Things that are here" not in r:
                        lines.append(r.strip())
                game.press("\r")
                continue
            if "--More--" in screen:
                lines += self._split_top(top.replace("--More--", ""))
                game.press("\r")
                continue
            lines += self._split_top(top)
            break
        self.engraving = ""
        items = []
        if self.rev >= 25:
            for t in lines:  # a throne under objects was never offered for sitting (opus-g96)
                fm = re.match(r"There is an? (?:opulent )?(throne|fountain|sink|altar)\b", t)
                if fm:
                    self.feat_mem[(int(bl[12]), int(bl[0]), int(bl[1]))] = fm.group(1)
        if self.rev >= 7:  # stairs under items (or under gold you just picked up) show only this way
            self.note_stairs(lines, (int(bl[0]), int(bl[1])), int(bl[12]))
        for t in lines:
            m = re.match(r'You read: "(.*)"\.?$', t)
            if m:
                self.engraving = m.group(1)
            elif re.match(r"You see here (.*)\.$", t):
                items.append(re.match(r"You see here (.*)\.$", t).group(1))
            elif self.rev >= 10 and re.match(r"You feel here (.*)\.$", t):
                items.append(re.match(r"You feel here (.*)\.$", t).group(1))
            elif self.rev >= 10 and (re.search(r"^You (try to feel|feel no objects|can't|hear|are |have )|^It |"
                                               r"^The .*(hits|misses|bites|stings|touches|swings|grabs)|!$|"
                                               r"Things that you feel|couldn't quite make out", t)):
                continue  # rev 10: messages that came in while looking (blind or in a fight) are not items
            elif self.rev >= 19 and re.match(r"Some(thing| text) ", t):
                continue  # rev 19: "Some text has been burned into the floor here."
            elif self.rev >= 14 and not re.match(r"(an?|the|\d+|some|uncursed|blessed|cursed)\b", t, re.I):
                continue  # rev 14: a floor item reads "a ...", "the ...", "3 ..."; anything else is a message
            elif not re.match(r"(There is|There are|Something is written|You see no objects|You read|Things that)", t):
                items.append(t)
        self.here = items
        if blind22:
            self.felt = (key[:3], list(items))

    def _split_top(self, top):
        """The top line's messages (NetHack separates them with two spaces). Rev 3: a smudged engraving can itself
        contain double spaces, so take it out whole first."""
        if self.rev >= 3:
            m = re.search(r'You read: "(.*)"\.?', top)
            if m:
                rest = top[:m.start()] + "  " + top[m.end():]
                return [f'You read: "{m.group(1)}".'] + [t.strip() for t in rest.split("  ") if t.strip()]
        return [t.strip() for t in top.split("  ") if t.strip()]

    def view(self, obs):
        """(allowed actions, extra view sections) for normal play."""
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        if self.rev >= 46:
            self.prune_stuck(obs)
        unknown_here = (self.rev >= 7 and tracker.under_me.get((depth, x, y)) is None
                        and (depth, x, y) not in self.blocked)
        hit22 = self.rev >= 22 and re.search(r"You are hit by|hits you!", getattr(self, "last_msgs", "") or "")
        if tracker.item_here or self.elbereth_at == (depth, x, y) or unknown_here or hit22 or (
                self.rev >= 22 and int(bl[25]) & nh.BL_MASK_BLIND) or (
                self.rev >= 24 and getattr(self, "dropped_at", None) == (depth, x, y)) or self.rev >= 25:
            # rev 25: every view looks (':' takes no game time): explore_auto stopped on a wand, an amulet and a tin
            # with "pick it up" and no pick-up action, because only a step onto a seen item made the view look
            self.look()
            obs = self.game.obs
        else:
            self.here, self.engraving = [], ""
        dist, _ = self.bfs(obs["glyphs"], (x, y))
        if self.rev >= 22 and getattr(self, "lycan", None) is not None:
            tracker.lycanthrope = self.lycan
        if self.rev >= 22:
            self.pile_mem = getattr(self, "pile_mem", {})
            if len(self.here) >= 2:
                self.pile_mem[(depth, x, y)] = list(self.here)
            elif not int(bl[25]) & nh.BL_MASK_BLIND:
                self.pile_mem.pop((depth, x, y), None)
        if self.rev >= 16:
            self.thrown_mem.pop((depth, x, y), None)  # standing on it: ON THIS SQUARE lists what is really here
        if self.rev >= 16:  # the main dungeon goes on from the downstairs that don't lead to the Mines
            main = tracker.down_stairs.get(depth)
            dests = tracker.stair_dest.get((int(bl[23]), depth), {})
            if main and int(bl[23]) == 0 and "MINES" in dests.get(main, ""):
                alt = [p for p in tracker.all_down.get(depth, ()) if p != main and "MINES" not in dests.get(p, "")]
                if alt:
                    tracker.down_stairs[depth] = alt[0]
        if self.rev >= 9:
            if self.last_pos != (depth, x, y):
                # rev 17: the walk that fell into the pit ended on a new square, which used to clear the flag at once
                self.in_pit = self.in_pit and (self.last_pos is None or (self.rev >= 17 and self.pit_at == (depth, x, y)))
                # a walk that failed from another square may work from here
                tracker.failed = {a: st for a, st in tracker.failed.items()
                                  if not re.match(r"(explore|goto|descend|search_hidden|kick_door)", a)}
            self.last_pos = (depth, x, y)
            if self.rev >= 10:
                gl = obs["glyphs"]
                for k in [k for k in self.i_marks if k[0] == depth and not nh.glyph_is_invisible(int(gl[k[2], k[1]]))]:
                    del self.i_marks[k]
            for yy, xx in zip(*((obs["glyphs"] >= nh.GLYPH_CMAP_OFF) & (obs["glyphs"] < nh.GLYPH_EXPLODE_OFF)).nonzero()):
                c = A.cmap_at(obs["glyphs"], int(xx), int(yy))
                key = (depth, int(xx), int(yy))
                if c in FEATURES:
                    self.feat_mem[key] = FEATURES[c]
                elif key in self.feat_mem:
                    del self.feat_mem[key]  # its floor is seen and it is gone (a dried-up fountain)
            allm = self.scan_monsters(obs)
            self.all_mons = allm
            if len(allm) > 12:  # rev 9: keep the dangerous ones, not just the nearest
                rank = lambda m: (self.rev >= 26 and m["dist"] > 1, m["dist"] > 3, m["status"] == "tame", m["status"] == "peaceful",
                                  -(m["p"].mlevel if m["p"] is not None else 0), m["dist"])
                keep = sorted(allm, key=rank)[:12]
                self.more_mons = len(allm) - 12
                allm = [m for m in allm if m in keep]
            else:
                self.more_mons = 0
            self.mons = allm
            if any(m["name"] == "Medusa" for m in allm) and not int(bl[25]) & nh.BL_MASK_HALLU:
                self.medusa_depth = depth
            step = tracker.step
            for m in allm:
                k = (depth, m["name"])
                prev = self.still.get(k)
                if prev is None or prev[:2] != (m["x"], m["y"]):
                    self.still[k] = (m["x"], m["y"], step)
                k2 = (depth, m["name"], m["x"], m["y"])
                r2 = self.still2.get(k2)
                # rev 43: not seen there on the previous move means it moved or is new (rev 42 kept a square's
                # count for 20 moves, so a monster pacing between squares was shown as not having moved)
                if r2 is None or step - r2[1] > (1 if self.rev >= 43 else 20):
                    self.still2[k2] = [step, step]
                else:
                    r2[1] = step
        else:
            self.mons = self.scan_monsters(obs)[:8]
        if self.rev >= 7:
            gl = obs["glyphs"]
            seen = (gl >= nh.GLYPH_CMAP_OFF) & (gl < nh.GLYPH_EXPLODE_OFF)
            self.terrain_seen[depth] = self.terrain_seen.get(depth, seen) | seen
            g = int(obs["glyphs"][y, x])
            form = nh.permonst(nh.glyph_to_mon(g)).mname if nh.glyph_is_monster(g) else None
            if self.hero_form is None and form:
                self.hero_form = form
            self.poly = form if form and form != self.hero_form and not self.engulfer(obs) else None
            if self.rev >= 24 and self.poly is None and not form and re.search(
                    r"\bHD:\d+", "\n".join(A.screen_text(obs).splitlines()[-2:])):
                # rev 24: invisible, your square shows no monster picture: the status line's HD (for XP level) still
                # says you are in another form (opus-g95, a kobold with "HP 1/1", was offered pray as if dying)
                self.poly = getattr(self, "poly_msg", None) or "monster"
            for m in self.mons:
                if m["status"] == "hostile" and not m.get("engulfer"):
                    self.recent[(depth, m["name"])] = (tracker.step, m["x"], m["y"])
        self.prev_mons = {(depth, m["x"], m["y"]): m["name"] for m in self.mons}
        if self.rev >= 5:
            self.update_slow_mem(obs, depth)
        self.items = self.scan_items(obs, dist)
        self.feats = []
        for yy, xx in zip(*((obs["glyphs"] >= nh.GLYPH_CMAP_OFF).nonzero())):
            c = A.cmap_at(obs["glyphs"], int(xx), int(yy))
            if c in FEATURES and (int(xx), int(yy)) in dist:
                self.feats.append({"x": int(xx), "y": int(yy), "kind": FEATURES[c], "steps": dist[(int(xx), int(yy))]})
        under = tracker.under_me.get((depth, x, y))
        if self.rev >= 9:
            have = {(f["x"], f["y"]) for f in self.feats}
            for (d, fx, fy), kind in self.feat_mem.items():
                if d == depth and (fx, fy) not in have and (fx, fy) != (x, y) and (fx, fy) in dist:
                    self.feats.append({"x": fx, "y": fy, "kind": kind + " (items lie on it)", "steps": dist[(fx, fy)]})
        if under in FEATURES:
            self.feats.insert(0, {"x": x, "y": y, "kind": FEATURES[under], "steps": 0})
        self.feats = sorted(self.feats, key=lambda f: f["steps"])[:4]
        acts = self.actions(obs, dist)
        if self.rev >= 9:
            self.hp_shown = int(bl[10])
        blocked = {a for a, at in tracker.failed.items() if tracker.step - at < 5}
        acts = {a: d for a, d in acts.items() if a not in blocked} or {"search_here": "search 15 turns where you stand"}
        self.desc = acts
        return list(acts), self.sections(obs)

    def sections(self, obs):
        bl = obs["blstats"]
        lines = []
        if self.mons:
            lines.append("MONSTERS IN VIEW (nearest first; the ids are for this move only):")
            if self.rev >= 23 and getattr(self, "more_mons", 0):
                lines.append(f"  ({self.more_mons} more monsters are on the map and not listed: these 12 are the ones "
                             "within 3 squares and then the highest-level ones. A monster shown behind a closed door "
                             "or across a dark room may be remembered, not seen)")
            if self.rev >= 9 and int(bl[25]) & nh.BL_MASK_HALLU:
                lines.append("  (you are HALLUCINATING: these names are made up, so speeds and dangers are unknown)")
            for i, m in enumerate(self.mons, 1):
                facts = [A.offset_text(m["dx"], m["dy"]), m["status"]]
                if self.rev >= 10 and m.get("engulfer"):
                    facts[0] = "all around you (you are inside it)"
                if m["p"] is not None:
                    you = "12, fast" if self.rev >= 10 and self.fast else "12"
                    if self.rev >= 15 and int(bl[22]) >= 1:
                        you += ", but slowed by your load: " + ENCUMBRANCE[min(int(bl[22]), 5)]
                    slow = (self.rev >= 10 and (int(bl[12]), m["name"]) in self.slowed)
                    facts.append(f"speed {m['p'].mmove}{' but slowed' if slow else ''} (you {you}), "
                                 f"level {m['p'].mlevel}, AC {m['p'].ac}")
                if m["dist"] == 1:
                    facts.append("ADJACENT")
                if m["status"] != "tame" and self.in_line(obs, m):
                    facts.append("in line")
                tags = self.tags(obs, m) if m["status"] != "tame" else []
                extra = danger_of(m["name"]) if m["status"] != "tame" and not tags else ""
                if self.rev >= 12 and m["name"] in A.COLD_PASSIVE and A.cold_resistant(obs):
                    extra = "its touch is cold, but you are cold resistant: meleeing it is safe"
                if self.rev >= 9:
                    if m["name"].startswith("baby ") or int(bl[25]) & nh.BL_MASK_HALLU:
                        extra = ""
                    if m.get("sensed"):
                        facts.append("sensed (telepathy or warning), not seen")
                    if self.rev >= 22 and self.tracker.step - getattr(self, "invis", {}).get(
                            (int(bl[12]), m["name"]), -999) <= 60:
                        facts.append("INVISIBLE (the game's messages say so: you see it only by see-invisible or "
                                     "telepathy, and lose it when that ends)")
                    still = self.still_for(m)
                    lone = sum(1 for o in self.all_mons if o["name"] == m["name"]) == 1
                    if m["status"] == "hostile" and still >= 3 and (self.rev < 10 or (lone and m["dist"] > 1)) \
                            and not (self.rev >= 25 and f"he {m['name']} " in (self.last_msgs or "")):
                        facts.append(f"has not moved for {still} moves (asleep or waiting?)")
                lines.append(f"  M{i} {m['name']}: " + ", ".join(facts) + (". " + "; ".join(tags) if tags else "")
                             + (f". {extra}" if extra else ""))
        else:
            lines.append("MONSTERS IN VIEW: none")
        if self.rev >= 7:
            depth, step = int(bl[12]), self.tracker.step
            shown = {m["name"] for m in (self.all_mons if self.rev >= 9 else self.mons)}
            gone = [(n, st, xx, yy) for (d, n), (st, xx, yy) in self.recent.items()
                    if d == depth and n not in shown and 0 < step - st <= 20]
            if gone:
                lines.append("RECENTLY SEEN, OUT OF VIEW NOW: " + "; ".join(
                    f"{n} ({step - st} moves ago, last seen {A.offset_text(xx - int(bl[0]), yy - int(bl[1]))})"
                    for n, st, xx, yy in sorted(gone, key=lambda g: -g[1])[:4]))
            if self.mons and self.mons[0].get("engulfer"):
                lines.append(f"YOU ARE ENGULFED by the {self.mons[0]['name']}: attacking it (fight_M1) from inside is "
                             "the usual way out; it lets go after a while or when it dies")
            if self.rev >= 25:
                br, dp = int(bl[23]), int(bl[12])
                if br == 3:
                    lines.append("YOU ARE IN THE QUEST BRANCH (you stepped on a magic portal, which shows as a trap ^ "
                                 "only afterwards). Your leader here won't let you in before XP level 14. To get "
                                 "back, step onto the magic portal square you arrived on (KNOWN TRAPS lists it once "
                                 "you have stepped off it); the main dungeon's stairs are not on this level")
                if self.castle_here(obs):
                    lines.append("THIS IS THE CASTLE (a drawbridge is on this level): no teleporting works here and the "
                                 "floor can't be dug. The drawbridge is the way in: a wand of opening zapped at it "
                                 "from straight in front lowers it (zap_<wand>_<direction> appears when you are in "
                                 "line, within 8 squares); a wand of striking or force bolt destroys it" + (
                                     "; the KNOCK spell lowers it too (cast_knock_<direction>, in line)"
                                     if self.rev >= 30 else "") + (
                                     "; a flute, horn, harp or bugle finds the PASSTUNE that lowers it: stand on the "
                                     "bank square straight in front of the drawbridge (next to the moat square it "
                                     "spans) and play_passtune_<letter> appears - each try is one move and the "
                                     "harness works the tune out from the clicks, usually within 8 tries. With no "
                                     "opener at all: push a boulder into the moat square in front of the raised "
                                     "bridge, then destroy the bridge with striking or force bolt and walk in"
                                     if self.rev >= 46 else "") + ". Soldiers, "
                                 "sea monsters in the moat (stay a square off the water) and a court inside. There "
                                 "are NO downstairs: the way on is a trap door at the far east end, into Gehennom "
                                 "(fire resistance needed). The tower in a corner holds a wand of wishing")
                if self.rev >= 33:  # opus-g105: Surtur's lowered drawbridge read as a doorway and a corridor
                    cm_ = obs["glyphs"] - nh.GLYPH_CMAP_OFF
                    px_, py_ = int(bl[0]), int(bl[1])
                    br_ = {(int(xx), int(yy)) for yy, xx in zip(*np.nonzero((cm_ == 35) | (cm_ == 36)))} | {
                        (bx, by) for d_, bx, by in getattr(self, "bridge_sq", ()) if d_ == dp}
                    if br_:
                        bx, by = min(br_, key=lambda b: max(abs(b[0] - px_), abs(b[1] - py_)))
                        lines.append("A LOWERED DRAWBRIDGE is " + (
                            "UNDER YOU" if (bx, by) == (px_, py_) else A.offset_text(bx - px_, by - py_)) +
                            " (on the map it looks like floor or a doorway): never zap striking or cast force bolt "
                            "along a line through it while you stand on it or next to it - the bridge is destroyed "
                            "and whoever is on it or in its gateway is crushed to death")
                if dp in getattr(self, "no_tele", ()) and not self.castle_here(obs):
                    lines.append("NO TELEPORTING on this level (the game said so): a scroll or wand of teleportation "
                                 "is wasted here")
            if self.rev >= 23:
                fl = self.floating(obs)
                inv_ = self.inventory_items(obs)
                if fl:
                    lines.append("YOU ARE LEVITATING: you float over water, lava, pits and floor traps" + (
                        ", and move_, walk_, goto_ and explore actions cross water like floor (water is drawn as })"
                        if fl == 2 else " - but this levitation is TIMED (a potion or spell) and ends without warning: "
                        "only single move_ steps cross water, so don't start over a wide stretch") +
                        ". You can't pick up, eat from the floor, engrave, dig or go DOWN stairs until you take the "
                        "item off - on solid ground only, never over water or lava")
                else:
                    lev = next(((l, t) for l, oc, t in inv_ if re.search(r"\b(ring|boots|potion) of levitation|"
                                                                        r"levitation boots", t)
                                and not re.search(r"\bcursed\b", t)), None)
                    gl_ = obs["glyphs"]
                    wet = lev and any(A.cmap_at(gl_, int(bl[0]) + dx, int(bl[1]) + dy) in WET
                                      for dx in range(-8, 9) for dy in range(-4, 5)
                                      if 0 <= int(bl[1]) + dy < gl_.shape[0] and 0 <= int(bl[0]) + dx < gl_.shape[1])
                    if wet:
                        lines.append(f"WATER is near and you carry {lev[0]} - {lev[1]}: wearing it lets you float "
                                     "across (every walking action then treats water as floor). Take it off again "
                                     "on solid ground to use downstairs or pick things up. On Medusa's level wear "
                                     "a blindfold (or have reflection) BEFORE crossing: her gaze kills on sight")
            if self.rev >= 22:
                unseen = self.unseen_actors(obs)
                if unseen:
                    lines.append("ACTED LAST MOVE BUT NOT IN THE MONSTER LIST (out of sight, in the dark, or you are "
                                 "blind - they are still close): " + "; ".join(unseen))
                if self.tracker.lycanthrope:
                    lines.append("YOU HAVE LYCANTHROPY: at random you turn into the animal (armor breaks or falls "
                                 "off, weapon drops) and it summons its kind. A prayer cures it only if you see "
                                 "\"You feel purified\"; holy water and a sprig of wolfsbane also cure it")
                if int(bl[21]) >= WEAK:
                    lines.append("HUNGER: you are " + ("FAINTING: you pass out for several turns at random, and "
                                                       "starve to death soon" if int(bl[21]) >= 4 else
                                                       "WEAK: Fainting comes next (helpless for turns at a time), "
                                                       "then death") + ". Every turn spent waiting or searching "
                                 "brings it nearer: food comes before everything but an immediate threat")
                if int(bl[22]) >= 3:
                    lines.append(f"LOAD: you are {ENCUMBRANCE[min(int(bl[22]), 5)].upper()}: " + (
                        "you can't fight, zap or throw" if int(bl[22]) >= 4 else
                        "you are very slow and each action tires you") + " until you drop things")
            if self.rev >= 8:
                cond = int(bl[25])
                names = [n for bit, n in ((nh.BL_MASK_CONF, "CONFUSED (reading scrolls goes wrong)"),
                                          (nh.BL_MASK_STUN, "STUNNED (you move in random directions)"),
                                          (nh.BL_MASK_BLIND, "BLIND" if self.rev < 22 else
                                           "BLIND (only sensed monsters show; walking into one you can't see attacks "
                                           "it, even a peaceful one; looking at the floor takes a turn: feel_here)"),
                                          (nh.BL_MASK_HALLU, "HALLUCINATING"))
                         if cond & bit]
                if names:
                    lines.append("CONDITION: " + ", ".join(names))
                shot = re.search(r"(You are hit by|hits you|misses you|shoots|You are almost hit by)", self.last_msgs)
                if self.rev >= 9 and re.search(r"\btrap\b|shoots out at you|out of a hole", self.last_msgs):
                    shot = None  # rev 9: a trap, not an archer
                if self.rev >= 16 and re.search(r"gush of water|falls on your head|bear trap|dart shoots|arrow shoots|"
                                                r"squeaky board|You are hit by a (rock|boulder)", self.last_msgs):
                    shot = None  # rev 16: a rust trap's water (or another trap), not an archer
                if self.rev >= 18 and not re.search(r"You are (almost )?hit by|\bshoots\b|\bthrows\b|\bfires\b",
                                                    self.last_msgs):
                    shot = None  # rev 18: "misses you" / "hits you" alone is melee (the attacker died or blinked away)
                if self.rev >= 9:
                    if self.in_pit:
                        lines.append("YOU ARE IN A PIT: a move_ step starts climbing out (it takes a few turns)")
                    if self.rev >= 18 and self.bear_at == (int(bl[12]), int(bl[0]), int(bl[1])):
                        lines.append("YOU ARE CAUGHT IN A BEAR TRAP: pull_free keeps pulling diagonally until you "
                                     "are out (a diagonal pull always counts; a straight move_ step counts only 1 time "
                                     "in 5); no walk can start until then" if self.rev >= 23 else
                                     "YOU ARE CAUGHT IN A BEAR TRAP: each move_ step is one try to pull free (often 5 "
                                     "or more tries); no walk can start until you are out")
                    if self.rev >= 10 and self.held:
                        water = self.water_near(obs)
                        lines.append("YOU ARE HELD by a monster next to you: you can't walk away"
                                     + (" - and WATER is next to you: it can DROWN you on its next turn. Kill it "
                                        "now, or escape at once (zap digging down, teleport, pray)" if water else
                                        ": kill it, or it keeps squeezing"))
                    lost = getattr(self, "hp_lost", 0)
                    if lost > 0:
                        lines.append(f"LAST ACTION COST {lost} HP")
                    if re.search(r"wave of psychic energy|locks on to your", self.last_msgs):
                        lines.append("A MIND FLAYER is on this level (psychic waves; they hurt when it locks on). It "
                                     "may be out of sight: its tentacles eat brains - kill it fast at range or leave "
                                     "the level")
                if self.rev >= 23 and re.search(r"explo", self.last_msgs) and "breathes" not in self.last_msgs:
                    if re.search(r"You (are|seem) (caught in|blinded by) the .*explosion|explodes!", self.last_msgs):
                        lines.append("AN EXPLOSION hit you (a light, a sphere or a gas spore blew up next to you: it "
                                     "is gone now)")
                elif self.rev >= 14 and re.search(r"The blast of (\w+)|breathes (\w+)|blast of", self.last_msgs):
                    lines.append("A BREATH ATTACK hit you: breath travels in straight lines (rows, columns, "
                                 "diagonals) and bounces off walls - get out of line with the breather, or around a "
                                 "corner")
                named = re.findall(r"The ([\w' -]+?) (?:throws|shoots|fires|zaps|hurls)", self.last_msgs) \
                    if self.rev >= 24 else []  # rev 24: the thrower was named and is in the list (a pet stood between)
                if shot and not any(m["status"] == "hostile" and (self.rev < 22 or m["dist"] == 1 or m["name"] in named
                                                                  or self.in_line(obs, m)) for m in self.mons):
                    lines.append("SOMETHING OUT OF SIGHT IS SHOOTING OR THROWING AT YOU: step out of its line "
                                 "(around a corner) or toward where it came from")
            if self.rev >= 17:
                if re.search(r"was hidden under|hiding under", self.last_msgs):
                    lines.append("A MONSTER WAS HIDING UNDER AN ITEM: snakes and some others lie unseen under items "
                                 "and corpses and strike when you come next to them - count on more than you can see")
                crowd = self.crowd_text(obs)
                gang = self.gang_text(obs) if self.rev >= 28 else ""
                if gang:
                    lines.append(gang)
                if crowd:
                    lines.append(crowd)
            if self.rev >= 47 and int(bl[23]) == 1:
                lines.extend(self.endgame_lines(obs, depth, int(bl[18])))
            if self.rev >= 39 and not self.poly and int(bl[23]) == 0:
                weak = self.under_strength(depth, int(bl[11]), int(bl[18]), int(bl[16]))
                if weak:
                    lines.append(weak)
            if self.rev >= 8 and getattr(self, "why", None):
                lines.append("NOT OFFERED NOW: " + "; ".join(self.why))
            if self.poly:
                lines.append(f"YOU ARE POLYMORPHED into a {self.poly}: the HP shown are the {self.poly}'s; at 0 you "
                             "return to your own form instead of dying" + ("; it has no hands, so no weapons, armor, "
                             "rings or engraving" if self.nohands() else "") + (
                                 "; changing form made your armor and weapon fall off or break: when you are yourself "
                                 "again, pick them up and put them back on" if self.rev >= 15 else ""))
        if self.items:
            lines.append("ITEMS IN VIEW:" + (" (a square shows only its top item: more may lie under it, and a "
                                             "corpse often covers what the monster carried)"
                                             if self.rev >= 22 else ""))
            lines += [f"  I{i} {it['text']}: {A.offset_text(it['dx'], it['dy'])} "
                      + (f"({it['steps']} steps)" if it["steps"] is not None else "(no known way there yet)")
                      for i, it in enumerate(self.items, 1)]
        if self.rev >= 14:
            gl, sd = obs["glyphs"], obs["screen_descriptions"]
            px, py, pd = int(bl[0]), int(bl[1]), int(bl[12])
            traps = []
            for yy, xx in zip(*((gl >= nh.GLYPH_CMAP_OFF) & (gl < nh.GLYPH_EXPLODE_OFF)).nonzero()):
                if A.cmap_at(gl, int(xx), int(yy)) in TRAPS and max(abs(int(xx) - px), abs(int(yy) - py)) <= 10:
                    traps.append((max(abs(int(xx) - px), abs(int(yy) - py)), _txt(sd[yy, xx]) or "trap",
                                  int(xx) - px, int(yy) - py))
            for (d_, tx, ty), name in self.trap_names.items():
                if d_ == pd and max(abs(tx - px), abs(ty - py)) <= 10:
                    traps.append((max(abs(tx - px), abs(ty - py)), name, tx - px, ty - py))
            if self.rev >= 17:  # rev 17: a trap that went off under items shows no ^ on the map
                listed = {(t_[2], t_[3]) for t_ in traps}
                for d_, tx, ty in self.trap_mem:
                    if d_ == pd and max(abs(tx - px), abs(ty - py)) <= 10 and (tx - px, ty - py) not in listed \
                            and (tx, ty) != (px, py):
                        traps.append((max(abs(tx - px), abs(ty - py)), "a trap that went off (not drawn on the map)",
                                      tx - px, ty - py))
            if traps:
                lines.append("KNOWN TRAPS (walks avoid them): " + "; ".join(
                    f"{n} {A.offset_text(dx_, dy_)}" for _, n, dx_, dy_ in sorted(traps)[:6]))
        if self.feats:
            lines.append("FEATURES:")
            lines += [f"  F{i} {f['kind']}: " + ("you are standing on it" if f["steps"] == 0 else
                                                  f"{A.offset_text(f['x'] - int(bl[0]), f['y'] - int(bl[1]))} "
                                                  f"({f['steps']} steps)") for i, f in enumerate(self.feats, 1)]
        if self.here:
            lines.append("ON THIS SQUARE: " + "; ".join(self.here_text()))
        if self.rev >= 10 and int(bl[25]) & nh.BL_MASK_BLIND and self.elbereth_at == (
                int(bl[12]), int(bl[0]), int(bl[1])):
            lines.append("ENGRAVING HERE: unknown - you are BLIND and can't read it; you wrote Elbereth here "
                         "earlier, but fighting or monsters fleeing may have smudged it")
        if self.engraving:
            lines.append(f'ENGRAVING HERE: "{self.engraving}"'
                         + ((" (you stand on Elbereth: most monsters won't attack you in melee; attacking or "
                             "firing from here erases it" + (", and costs alignment too (\"You feel like a "
                                                             "hypocrite\"): zaps, throws and blows all count"
                                                             if self.rev >= 22 else "") + ")")
                            if self.engraving.strip().lower() == "elbereth" else ""))
        return ["\n".join(lines)]

    def dead_names(self, text):
        """Rev 23: monsters the messages say died, exploded, left the level or changed shape."""
        dead = {n.strip() for n in re.findall(r"(?:kill|destroy)\w* (?:the |poor |it)?([A-Za-z' -]+?)[!.]", text)}
        dead |= {n.strip() for n in re.findall(
            r"[Tt]he ([a-z][a-zA-Z' -]+?) (?:is (?:killed|destroyed|caught in the|blown)|explodes|dies|turns to dust|"
            r"falls through|falls into a hole|vanishes|disappears|turns into|suddenly disappears|is no more)", text)}
        return dead

    def unseen_actors(self, obs):
        """Rev 22: monsters named in the last action's messages (fleeing, shooting, hitting) that the monster list
        does not show."""
        bl = obs["blstats"]
        if int(bl[25]) & nh.BL_MASK_HALLU:
            return []
        shown = {m["name"] for m in getattr(self, "all_mons", self.mons)}
        verbs = (r"turns to flee|shoots|throws|fires|hits|bites|misses|stings|kicks|zaps|breathes|casts|swings|thrusts|"
                 r"wields|picks up|reads|drinks|touches|grabs|claws|butts|strikes|escapes|is no longer|looks|flees")
        out, seen = [], set()
        text = self.last_msgs or ""
        if self.rev >= 23:  # rev 23: not the monster you just killed (a false alarm in 20 of opus-g94's 30 legs)
            shown = shown | self.dead_names(text)
        for inv_, name, verb in re.findall(rf"\b[Tt]he (invisible )?([a-z][a-zA-Z' -]{{1,30}}?) ({verbs})\b", text):
            name = name.strip()
            if _find(name) is None or name in shown or name in seen or PET_MSG.search(f"The {name} {verb}"):
                continue
            seen.add(name)
            out.append(f"{'invisible ' if inv_ else ''}{name} ({verb})")
        for name in re.findall(r"You find an? ([a-z][a-zA-Z' -]{1,30}?)[.!]", text):
            if _find(name) is not None and name not in shown and name not in seen:
                seen.add(name)
                out.append(f"{name} (found next to you by searching: hidden or in water)")
        if self.rev >= 25 and re.search(r"\b(hits|misses|strikes) it\b|You (hit|miss) it\b", text) and not any(
                m["name"] == "unseen monster" for m in self.mons) and "You kill it" not in text:
            out.append("something you can't see (\"it\") was just hit or missed: an INVISIBLE or unseen monster is "
                       "close, in the direction of that blow or throw")
        if re.search(r"\bIt (hits|bites|stings|touches|grabs|misses|kicks|claws)", text) and not any(
                m["name"] == "unseen monster" for m in self.mons):
            out.append("something you can't see (\"It\") attacked you in melee: it is on a square next to you")
        return out[:5]

    def open_sides(self, glyphs, depth, x, y):
        """Rev 17: the squares from which a monster can melee whoever stands on (x, y): walkable neighbours, without
        the diagonals when (x, y) or the neighbour is an intact door."""
        door = self.blocks_diag(glyphs, depth, x, y)
        return [(x + dx, y + dy) for dx, dy, _ in A.DIRS.values()
                if self.passable_at(glyphs, x + dx, y + dy) and not self.is_boulder(self.game.obs, x + dx, y + dy)
                and not (self.rev < 23 and dx and dy and (door or self.blocks_diag(glyphs, depth, x + dx, y + dy)))]
        # (rev 23: nothing can STEP diagonally through a door, but you and monsters do hit diagonally across one)

    def gang_text(self, obs):
        """Rev 28: what the hostile monsters beside you can do together in one turn, when that is a real share of
        your HP (three rats at "up to 3 each" killed opus-g99 from 9 HP; each tag alone looked harmless)."""
        bl = obs["blstats"]
        hp = int(bl[10])
        near = [m for m in self.mons if m["dist"] == 1 and m["status"] == "hostile" and m["p"] is not None]
        if self.rev >= 29:  # rev 29: not the ones that have stood still for 3 moves without doing anything (asleep)
            near = [m for m in near if self.still_for(m) < 3 or f"he {m['name']} " in (self.last_msgs or "")]
        if len(near) < 2:
            return ""
        total = sum(self.max_round(m) or (3 + m["p"].mlevel * 2) for m in near)
        if total * 3 < hp:
            return ""
        return (f"TOGETHER: the {len(near)} hostile monsters beside you can do up to about {total} HP in one turn; you "
                f"have {hp}" + (" - ONE BAD TURN CAN KILL YOU: an action that fails (a misspelled Elbereth, a miss) "
                                "costs that turn" if total >= hp else ""))

    def crowd_text(self, obs):
        """Rev 17: with two or more hostile movers on you, name the nearest square where fewer can reach you at once
        (an intact doorway takes no diagonal attacks; a corridor has two sides)."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs = obs["glyphs"]
        threats = [m for m in self.mons if m["status"] in ("hostile", "unknown") and m["dist"] <= 2
                   and (m["p"] is None or m["p"].mmove >= SLOW)]
        if len(threats) < 2 or self.engulfer(obs) or self.engraving.strip().lower() == "elbereth":
            return ""
        here = len(self.open_sides(glyphs, depth, x, y))
        if here <= 2:
            return ""
        dist, _ = self.bfs(glyphs, (x, y))
        if self.rev >= 34:  # rev 34: only squares you can walk to without passing a monster
            dist = self.bfs_clear(glyphs, (x, y))
        best = None
        self._choke = None  # rev 34: the square named below, for goto_choke_point
        for (sx, sy), d in dist.items():
            if not 0 < d <= 5:
                continue
            g = int(glyphs[sy, sx])
            if nh.glyph_is_monster(g) or nh.glyph_is_invisible(g):
                continue
            c = A.cmap_at(glyphs, sx, sy)
            door = self.blocks_diag(glyphs, depth, sx, sy) and c not in A.CLOSED_DOORS
            if not (door or c in A.CORRIDORS or c == A.DOORWAY):
                continue
            n = len(self.open_sides(glyphs, depth, sx, sy))
            if n < here and n <= 2 and (best is None or (n, d) < best[:2]):
                best = (n, d, sx, sy, "open door" if door and self.rev >= 23 else
                        "open door (no diagonal attacks through a door)" if door else
                        "doorway" if c == A.DOORWAY else "corridor square")
        if not best:
            return (f"CROWDED: {len(threats)} hostile monsters are {'within 2 squares of' if self.rev >= 19 else 'on'} you and {here} squares around you are open to "
                    "them; no doorway or corridor within 5 steps would narrow that")
        n, d, sx, sy, kind = best
        self._choke = best
        if self.rev >= 34:
            return (f"CROWDED: {len(threats)} hostile monsters are within 2 squares of you and {here} squares around "
                    f"you are open to them. The {kind} {A.offset_text(sx - x, sy - y)} ({d} step(s)) can be reached "
                    f"from only {n} side(s): fighting from there means fewer attacks per turn (goto_choke_point walks "
                    "there; the monsters get free hits on the way)")
        return (f"CROWDED: {len(threats)} hostile monsters are {'within 2 squares of' if self.rev >= 19 else 'on'} you and {here} squares around you are open to them. "
                f"The {kind} {A.offset_text(sx - x, sy - y)} ({d} step(s)) can be reached from only {n} side(s): "
                "fighting from there means fewer attacks per turn (walk with move_; the monsters get free hits on "
                "the way)")

    def here_text(self):
        bl = self.game.obs["blstats"]
        depth, x, y = int(bl[12]), int(bl[0]), int(bl[1])
        out = []
        for t in self.here:
            m = re.search(r"(?:\b(?:an?|\d+) )?(?:partly eaten )?(.+?) corpses?$", t)
            if m:
                out.append(f"{t} ({self.corpse_age_text(depth, x, y, m.group(1))})")
            else:
                out.append(t)
        return out

    def memory(self, obs):
        tracker = self.tracker
        bl = obs["blstats"]
        depth, turn, xl, xp = int(bl[12]), int(bl[20]), int(bl[18]), int(bl[19])
        short = {0: "main dungeon", 2: "Gnomish Mines", 4: "Sokoban"}
        if self.rev >= 25:
            short.update({1: "Gehennom", 3: "the QUEST branch, reached by a magic portal - not the main dungeon",
                          5: "Fort Ludios"})
        lines = []
        for d in sorted(tracker.level_branch):
            found = "downstairs FOUND" if d in tracker.down_stairs else "downstairs not found"
            if self.rev >= 24 and d in tracker.down_stairs and tracker.level_branch[d] == 0:
                dests = tracker.stair_dest.get((0, d), {})
                if "MINES" in str(dests.get(tracker.down_stairs[d], "")).upper():
                    found = ("only the stairs down to the GNOMISH MINES found - the main downstairs is NOT found yet "
                             "(descend goes to the Mines)")
            shops = tracker.shops.get(d)
            lines.append(f"  Dlvl {d} ({short.get(tracker.level_branch[d], 'branch')}): {found}"
                         + (f"; shops: {', '.join(sorted(shops))}" if shops else "")
                         + ("  <- you are here" if d == depth else ""))
        if (self.rev >= 3 and 2 <= depth <= 4 and int(bl[23]) == 0 and len(tracker.all_down.get(depth, ())) == 1
                and depth not in {d for (_, d) in tracker.stair_dest}):
            lines.append("  (On Dlvl 2-4 one downstairs may lead to the Gnomish Mines: if the level below is an "
                         "irregular cave full of gnomes and dwarves, go back up and find this level's other downstairs.)")
        if self.rev >= 9 and self.medusa_depth:
            lines.append(f"  Dlvl {self.medusa_depth} is MEDUSA'S level (her gaze stones you unless you are blind or "
                         f"reflect it); Dlvl {self.medusa_depth + 1} below is the CASTLE: no digging down, no "
                         "teleporting, soldiers and a drawbridge" if self.rev < 29 else
                         f"  Dlvl {self.medusa_depth} is MEDUSA'S level (her gaze stones you unless you are blind or "
                         "reflect it; she is dead once the game says you killed her); the CASTLE is 1 to 4 levels "
                         "below it: no digging down there, no teleporting, soldiers and a drawbridge")
        nxt = A.XP_FOR_LEVEL[xl] if xl < len(A.XP_FOR_LEVEL) else None
        if nxt:
            lines.append(f"  Experience: level {xl}, {xp} XP; level {xl + 1} at {nxt} XP")
        last = tracker.last_pray_turn
        lowtxt = "HP 1/7 or less"
        if self.rev >= 24:
            lowtxt = (f"HP {low_at(int(bl[11]), xl)} or less - 1/{low_div(xl)} of your maximum at XP level {xl}"
                      + (", counted as at most 15 per level" if int(bl[11]) > 15 * xl else ""))
        if self.rev >= 22 and getattr(self, "god_angry", None):
            lines.append(f"  Prayer: YOUR GOD IS ANGRY (last prayed on turn {last}; the answer was \"{self.god_angry}\"): "
                         "do NOT pray again - it fixes nothing and brings lightning or a hostile minion.")
        elif last < 0:
            lines.append("  Prayer: not used yet" + (f" - it should work when you are in real trouble ({lowtxt}, "
                                                       "Weak)." if turn > 300 else f" - too early until about turn 300."))
        elif self.rev >= 9 and turn - last < 1000:
            lines.append(f"  Prayer: last prayed on turn {last} ({turn - last} turns ago) - "
                         + (f"in real trouble ({lowtxt}, Weak) it should work again from about turn "
                            f"{last + 700}" if turn - last <= 700 else "in real trouble it will probably work (about 9 "
                            "times in 10)") + f"; for certain from about turn {last + 1000}.")
        elif turn - last < 1000:
            lines.append(f"  Prayer: last prayed on turn {last} ({turn - last} turns ago) - NOT reliable again until "
                         f"about turn {last + 1000}.")
        else:
            lines.append(f"  Prayer: last prayed {turn - last} turns ago - it should work again in real trouble.")
        if self.rev >= 35 and int(bl[23]) == 1:
            lines.append("  You are in GEHENNOM: prayer NEVER works here, whatever the line above says.")
        if turn < self.luck_bad_until:
            lines.append("  Luck may be bad (you did something unlucky): prayer is unreliable.")
        elif self.rev >= 11:
            lines.append("  Luck: nothing seen that changed it (it starts at 0; killing peacefuls, breaking a mirror "
                         "or praying too soon lowers it, and bad Luck makes you miss more).")
        return "\n".join(lines)

    def navigation(self, obs):
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        lines = []
        if int(bl[23]) == 2:
            lines.append("You are in the GNOMISH MINES branch. The main dungeon continues from the OTHER downstairs on "
                         "the level where you entered the Mines (Dlvl 2-4).")
        if int(bl[23]) == 4:
            lines.append("You are in SOKOBAN (a puzzle branch going up). Its stairs down lead back to the main dungeon.")
        stairs = tracker.down_stairs.get(depth)
        dests = tracker.stair_dest.get((int(bl[23]), depth), {})
        lead = lambda p: f" (they lead to the {dests[p]})" if p in dests else ""
        if self.rev >= 16 and (x, y) in set(tracker.all_down.get(depth, ())) | ({stairs} if stairs else set()):
            lines.append("You are STANDING ON THE DOWNSTAIRS" + lead((x, y)) + ".")
            for p in sorted(set(tracker.all_down.get(depth, ())) - {(x, y)}):
                lines.append(f"Other downstairs: {A.offset_text(p[0] - x, p[1] - y)}" + lead(p) + ".")
        elif self.rev >= 16 and stairs:
            lines.append(f"Downstairs known: {A.offset_text(stairs[0] - x, stairs[1] - y)}" + lead(stairs) + "."
                         + (" No known way there yet: explore toward them." if stairs not in self.bfs(obs["glyphs"], (x, y))[0] else ""))
            for p in sorted(set(tracker.all_down.get(depth, ())) - {stairs}):
                lines.append(f"Other downstairs (goto_downstairs_2): {A.offset_text(p[0] - x, p[1] - y)}"
                             + (lead(p) if p in dests else " (a different staircase: one of a level's two downstairs "
                                "leads to a branch such as the Gnomish Mines)") + ".")
        elif stairs == (x, y):
            lines.append("You are STANDING ON THE DOWNSTAIRS.")
        elif stairs:
            lines.append(f"Downstairs known: {A.offset_text(stairs[0] - x, stairs[1] - y)}."
                         + (" No known way there yet: explore toward them." if self.rev >= 3
                            and stairs not in self.bfs(obs["glyphs"], (x, y))[0] else ""))
        else:
            lines.append("Downstairs not found yet on this level.")
        targets = self.targets_now if self.rev >= 3 else A.exploration_targets(obs, tracker)
        if targets:
            lines.append("Unexplored exits (explore_N walks there):")
            for i, (d, tx, ty, kind) in enumerate(targets, 1):
                lines.append(f"  explore_{i}: unexplored {kind}, {A.offset_text(tx - x, ty - y)} ({d} steps away)"
                             + (self.way_warning(tx, ty) if self.rev >= 17 else ""))
            for ex, ey, kind, name in (self.mon_exits if self.rev >= 17 else [])[:2]:
                lines.append(f"  (an unexplored {kind} {A.offset_text(ex - x, ey - y)} has the {name} standing on it: "
                             "no walk goes there until it moves or dies)")
        elif not stairs and self.rev >= 10 and int(bl[25]) & nh.BL_MASK_BLIND:
            lines.append("You are BLIND: the map doesn't update, so no exits are shown. Wait until you can see.")
        elif not stairs and self.rev >= 17 and self.mon_exits:
            ex, ey, kind, name = self.mon_exits[0]
            lines.append(f"The only unexplored {kind} known, {A.offset_text(ex - x, ey - y)}, has the {name} standing on "
                         "it: no walk goes there until it moves or dies (kill it, or wait for it to move). Hidden "
                         "passages elsewhere are possible too (search_hidden).")
        elif not stairs:
            lines.append("No unexplored exits left: hidden passages are likely (search_hidden).")
            if self.rev >= 23:
                if int(bl[23]) == 2 and depth >= 10:
                    lines.append("This is probably MINES' END: the Gnomish Mines stop at their last level (Dlvl 10 to "
                                 "13) with no stairs down. The main dungeon goes on from the level where you entered "
                                 "the Mines (Dlvl 2 to 4): that level has a second downstairs")
                gl_ = obs["glyphs"]
                vis = tracker.visited.get(depth, ())
                piles = sum(1 for yy, xx in zip(*((gl_ >= nh.GLYPH_OBJ_OFF) & (gl_ < nh.GLYPH_CMAP_OFF)).nonzero())
                            if (int(xx), int(yy)) not in vis and not self.is_boulder(obs, int(xx), int(yy)))
                if piles:
                    lines.append(f"Stairs can lie UNDER an item or a gold pile ({piles} item square(s) on this level "
                                 "you have not stood on): stepping onto them with goto_I costs less than searching")
            if self.rev >= 8:
                ends = [sp for sp in self.hidden_spots3(obs) if sp[2] == "corridor dead end"
                        and not (self.rev >= 19 and tracker.searched.get((depth, sp[0], sp[1]), 0) >= (
                            30 if self.rev >= 22 else 25))
                        and not (self.rev >= 22 and tracker.step - getattr(self, "search_skip", {}).get(
                            (depth, sp[0], sp[1]), -999) < 40)][:3]
                if ends:
                    lines.append("Corridor dead ends not searched enough (search_hidden goes to these first): "
                                 + "; ".join(A.offset_text(ex - x, ey - y) for ex, ey, _ in ends))
        if self.rev >= 7 and not stairs:
            stuck = sorted((bx, by) for d, bx, by in self.blocked if d == depth and self.is_boulder(obs, bx, by))
            if stuck:
                lines.append("Boulders that would not move (something is behind them): "
                             + ", ".join(A.offset_text(bx - x, by - y) for bx, by in stuck[:3])
                             + (". The way past them is closed from this side unless you break one: stand next "
                                "to it and zap a wand of striking (it shatters) or digging at it - the zap action "
                                "for that direction appears there - or look for another route." + (
                                    " A boulder that stuck one way can still be pushed another way, and one that a "
                                    "monster blocked moves once the monster has gone: push_<direction> stays offered "
                                    "for the other directions, and comes back for the same one after "
                                    f"{STUCK_MOVES} moves." if self.rev >= 46 else "") if self.rev >= 23
                                else ". The way past them is closed from this side: look for another route."))
        if self.rev >= 23:
            for sx_, sy_ in sorted(set(tracker.all_down.get(depth, ())) | ({tracker.down_stairs[depth]}
                                                                           if depth in tracker.down_stairs else set())):
                if self.is_boulder(obs, sx_, sy_):
                    lines.append(f"A BOULDER lies on the downstairs {A.offset_text(sx_ - x, sy_ - y)}: push it off "
                                 "(stand next to it and use push_ or move_ toward it; it needs a free square behind), "
                                 "or shatter it from the next square with a wand of striking or digging (the zap "
                                 "action for that direction appears there). descend only works once it is gone")
        if self.rev >= 17 and any("zoo" in s_ for s_ in tracker.shops.get(depth, ())):
            lines.append("A TREASURE ZOO is on this level: a room packed with sleeping monsters lying on gold. They "
                         "wake a few at a time when you come near or fight. Don't walk in: stand in a corridor or a "
                         "doorway outside it, where one at a time can reach you, and kill what comes; throw at "
                         "sleepers from there.")
        steps = tracker.level_steps.get(depth, 0)
        if steps > 150 and not stairs:
            lines.append(f"(You've spent {steps} moves on this level.)")
        return "\n".join(lines)

    def way_warning(self, tx, ty):
        """Rev 17: " - the way passes ..." when the walk to (tx, ty) goes within 2 squares of a hostile that can
        move (a zoo's sleepers wake up as you pass), else ""."""
        p = self.path({(tx, ty)}) or []
        best = None
        for m in self.all_mons:
            if m["status"] != "hostile" or m["p"] is None or m["p"].mmove < SLOW or m["dist"] <= 2:
                continue  # (those already next to you are no news)
            d = min((max(abs(m["x"] - px), abs(m["y"] - py)) for px, py in p), default=99)
            if d <= 2 and (best is None or d < best[0]):
                best = (d, m)
        if not best:
            return ""
        m = best[1]
        return (f" - the way there passes within {max(best[0], 1)} square(s) of the {m['name']}"
                + (" (it has not moved: probably asleep, and walking past can wake it)" if self.still_for(m) >= 3 else ""))

    # ------------------------------------------------------------------ what the model may do

    def inventory_items(self, obs):
        out = []
        for l, oc, s in zip(obs["inv_letters"], obs["inv_oclasses"], obs["inv_strs"]):
            if l == 0:
                break
            out.append((chr(l), int(oc), _txt(s)))
        return out

    def nohands(self):
        p = _find(self.poly) if self.poly else None
        return bool(p is not None and p.mflags1 & M1_NOHANDS)

    def kick_unsafe(self, depth, dx_x, dx_y):
        """Rev 7: kicking a locked door angers a shopkeeper only at a shop's own door (marked "Closed for inventory")
        and the watch in Minetown."""
        bl = self.game.obs["blstats"]
        minetown = int(bl[23]) == 2 and (depth in self.tracker.shops or depth in self.tracker.shop_sound)
        return minetown or any(d == depth and max(abs(sx - dx_x), abs(sy - dx_y)) <= 1 for d, sx, sy in self.closed_signs)

    def prayer_ok(self, obs, mons):
        tracker = self.tracker
        bl = obs["blstats"]
        hp, maxhp, hunger, turn, cond = int(bl[10]), int(bl[11]), int(bl[21]), int(bl[20]), int(bl[25])
        certain_bits = nh.BL_MASK_STONE | nh.BL_MASK_SLIME | nh.BL_MASK_STRNGL | nh.BL_MASK_FOODPOIS | nh.BL_MASK_TERMILL
        low = low_hp(hp, maxhp, int(bl[18]), self.rev) and not (self.rev >= 7 and self.poly)  # a form's HP running out isn't death
        major = low or hunger >= WEAK or tracker.lycanthrope or cond & certain_bits
        if self.rev >= 23 and self.cursed_lev(obs):
            major = True  # rev 23: stuck levitating is a major trouble (opus-g94 sat 250 moves with no pray offered)
        if not major:
            return False
        last = tracker.last_pray_turn
        timeout_ok = self.pray_timeout_ok(turn)
        on_up = tracker.up_stairs.get(int(bl[12])) == (int(bl[0]), int(bl[1])) and int(bl[12]) > 1
        certain = bool(cond & certain_bits) or hunger >= 4 or (low and any(m["dist"] == 1 and m["status"] == "hostile" for m in mons)
                                                 and not on_up and not A.healing_potion(obs))
        if turn < self.luck_bad_until:
            return certain
        if self.rev >= 14 and low and (hp * 7 <= maxhp or self.rev >= 24) and (last < 0 or turn - last > 300):
            return True  # rev 14: near death, a prayer 300+ turns after the last one works more often than not
        return timeout_ok or certain

    def cursed_lev(self, obs):
        return any(re.search(r"\bcursed\b", t) and LEV_WORN.search(t) for _, _, t in self.inventory_items(obs))

    def no_melee(self, obs, m):
        """Why m must not be meleed, or None (rev 10 also reads the lookup warning and the explosion tags)."""
        if any(t.startswith("NEVER MELEE") for t in self.tags(obs, m)):
            return "never melee"
        if self.rev >= 10 and not int(obs["blstats"][25]) & nh.BL_MASK_HALLU:
            warn = danger_of(m["name"])
            cold_ok = m["name"] in A.COLD_PASSIVE and A.cold_resistant(obs)
            if not cold_ok and (re.search(r"never melee", warn, re.I) or (
                    re.search(r"don't melee at low level", warn, re.I) and int(obs["blstats"][18]) < 12)):
                return "never melee"
            if m["name"] in ("yellow light", "black light") and not int(obs["blstats"][25]) & nh.BL_MASK_BLIND \
                    and self.rev < 18:  # rev 18: it explodes only when it attacks: killing it first is the cure
                return "it explodes"
        return None

    def pray_timeout_ok(self, turn):
        """The prayer timeout has (very probably) run down far enough for a prayer in major trouble. Rev 9: major
        trouble only needs the timeout under 200, so about 700 turns after a prayer (about 9 times in 10) will do."""
        last = self.tracker.last_pray_turn
        if self.rev >= 9:
            return (last < 0 and turn > 150) or (last >= 0 and turn - last > 700)
        return (last < 0 and turn > 300) or (last >= 0 and turn - last > 1000)

    def actions(self, obs, dist):
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        hp, maxhp, hunger, cond = int(bl[10]), int(bl[11]), int(bl[21]), int(bl[25])
        glyphs = obs["glyphs"]
        under = tracker.under_me.get((depth, x, y))
        mons = self.mons
        hostile = [(i, m) for i, m in enumerate(mons, 1) if m["status"] in ("hostile", "unknown")]
        adjacent = [(i, m) for i, m in hostile if m["dist"] == 1]
        near6 = [(i, m) for i, m in hostile if m["dist"] <= 6]
        # rev 3: a mold or floating eye next to you does not stop exploring or searching (it can't follow you)
        busy = [(i, m) for i, m in adjacent if self.rev < 3 or m["p"] is None or m["p"].mmove >= SLOW]
        if self.rev >= 22:  # rev 22: a gas spore next to you harms nothing unless it is killed
            busy = [(i, m) for i, m in busy if m["name"] != "gas spore"]
        on_elbereth = self.engraving.strip().lower() == "elbereth"
        inv = self.inventory_items(obs)
        acts = {}
        self.why = []  # rev 8: actions withheld now, and why

        # Emergencies first.
        xl_ = int(bl[18])
        frac = f"1/{low_div(xl_)}" if self.rev >= 24 else "1/7"
        if self.rev >= 16 and hp * 3 < maxhp and not low_hp(hp, maxhp, xl_, self.rev) and not self.prayer_ok(obs, mons):
            self.why.append(f"pray: HP {hp} is above {frac} of your maximum ({low_at(maxhp, xl_) if self.rev >= 24 else maxhp // 7}), so your god doesn't see it as "
                            "trouble and praying would anger him - retreat, quaff healing or write Elbereth instead")
        angry = self.rev >= 22 and getattr(self, "god_angry", None)
        if angry and (low_hp(hp, maxhp, xl_, self.rev) or hunger >= WEAK):
            self.why.append(f"pray: your god answered your last prayer in anger (\"{angry}\"): praying again now "
                            "brings lightning, a curse or a hostile minion and fixes nothing. It stays that way for "
                            "a long time (only a sacrifice at an altar of your god mends it sooner) - eat anything "
                            "you can find, flee, use Elbereth, potions and scrolls")
        if self.prayer_ok(obs, mons) and not angry:
            acts["pray"] = f"pray to your god (it fixes HP {frac} or less, Weak hunger, illness, stoning, lycanthropy)"
            last, turn = tracker.last_pray_turn, int(bl[20])
            if self.rev >= 15 and last >= 0 and not self.pray_timeout_ok(turn):
                odds = next(o for t_, o in (PRAY_ODDS22 if self.rev >= 22 else PRAY_ODDS) if turn - last <= t_)
                acts["pray"] += (f"; A GAMBLE: {turn - last} turns since the last prayer, so it works about {odds}"
                                 + (" (less: your Luck is bad)" if turn < self.luck_bad_until else "")
                                 + ". If it fails you stand helpless for 3 turns while monsters attack, and your god "
                                   "may smite you - Elbereth, fleeing or a healing potion are better if you have them")
            elif self.rev >= 15 and turn < self.luck_bad_until:
                acts["pray"] += ("; your Luck is bad, so it will PROBABLY FAIL (and anger your god; you stand helpless "
                                 "for 3 turns): offered only because you are likely to die otherwise")
            elif self.rev >= 14 and last >= 0 and turn - last <= 700 and not self.pray_timeout_ok(turn):
                acts["pray"] += (f" - A GAMBLE: only {turn - last} turns since the last prayer; it works more often "
                                 "than not by now, but if it fails your god may smite you")
            timeout_ok = self.pray_timeout_ok(turn)
            if self.rev >= 4 and self.rev < 15 and (not timeout_ok or turn < self.luck_bad_until):
                acts["pray"] += ("; you prayed only recently or your Luck is bad, so it will PROBABLY FAIL (and anger your god): offered "
                                 "only because you are likely to die otherwise - Elbereth, fleeing or a healing "
                                 "potion are better if you have them")
        if self.rev >= 23 and "pray" in acts and self.cursed_lev(obs):
            acts["pray"] += ("; it also lifts the curse on the levitation item that holds you in the air (a major "
                             "trouble: with ordinary Luck your worst trouble is fixed for sure, the others about half "
                             "the time - if the item is still cursed afterwards, pray again when it is safe)")
        if self.rev >= 28 and "pray" in acts and not low_hp(hp, maxhp, xl_, self.rev) and hp * 2 <= maxhp:
            acts["pray"] += (f"; YOUR HP ({hp}) IS ABOVE THE HEALING LINE ({low_at(maxhp, xl_)} or less): this prayer would fix the "
                             "other trouble but NOT heal you, and you stand still for 3 turns (safely, if it works)")
        if self.rev >= 22 and "pray" in acts:
            if hunger == HUNGRY:
                acts["pray"] += ("; you are also HUNGRY, which prayer does NOT fix (only Weak or worse): eat first if "
                                 "you can - after this prayer the next safe one is about 1000 turns away")
            if tracker.lycanthrope and (low_hp(hp, maxhp, xl_, self.rev) or hunger >= WEAK):
                acts["pray"] += ("; with ordinary Luck a prayer fixes your worst trouble for sure but the others only "
                                 "about half the time: lycanthropy is cured only if you see \"You feel purified\"")
        if self.rev >= 22 and "pray" not in acts and not angry and low_hp(hp, maxhp, xl_, self.rev) and not self.poly:
            last_, turn_ = tracker.last_pray_turn, int(bl[20])
            if last_ >= 0:
                odds = next(o for t_, o in PRAY_ODDS22 if turn_ - last_ <= t_)
                self.why.append(f"pray: HP is low enough, but it is only {turn_ - last_} turns since the last prayer "
                                f"(it would work about {odds}); this soon it is offered only with a hostile next to "
                                "you and no other way out - rest, Elbereth, a potion or the stairs first")
        stone = self.rev >= 15 and any(re.search(r"\bgray stones?\b|loadstone", t) for _, _, t in inv) and (
            self.stuck_stone or any(re.search(r"\bcursed loadstone", t) for _, _, t in inv))
        if stone and "pray" not in acts and self.pray_timeout_ok(int(bl[20])) and int(bl[20]) >= self.luck_bad_until:
            acts["pray"] = ("pray to your god: a cursed stone you can't drop is a minor trouble that a safe prayer "
                            "fixes (it uncurses the stone, so you can drop it)")
        heal = A.healing_potion(obs)
        if heal and hp < maxhp:
            acts["quaff_healing"] = f"drink your best known healing potion ({heal[0]} - {heal[1]})"
        if any(m["dist"] <= 3 and not (self.rev >= 10 and m["p"] is not None and m["p"].mmove == 0)
               for _, m in hostile):
            acts["flee"] = ("move away from the nearby monsters, toward the upstairs if that way is clear; stops on the "
                            "upstairs (go_up_stairs is a separate choice). Useless against faster monsters")
            mine = (16 if self.fast else 12) * (3 if int(bl[22]) >= 1 else 4) // 4
            chasers = [m for _, m in hostile if m["dist"] <= 3 and m["p"] is not None and m["p"].mmove > 0]
            if self.rev >= 17 and chasers and all(m["p"].mmove > mine for m in chasers) and not (
                    self.rev >= 23 and cond & nh.BL_MASK_HALLU):
                acts["flee"] = ("move away from the nearby monsters, toward the upstairs. EVERY monster near you is "
                                "FASTER than you, so they keep up and hit you as you go: only worth it when stairs "
                                "or a door are a step or two away")
            if self.rev >= 20 and "flee" in acts and any(m["name"] == "unseen monster"
                                                         and m["dist"] <= (1 if self.rev >= 22 else 3)
                                                         for _, m in hostile):
                acts["flee"] += (". AN UNSEEN MONSTER is on you: its speed is unknown and fleeing has failed against "
                                 "one before - stairs, a teleport, or a wand zapped at its square are better")
        respects = [m for _, m in near6 if "IGNORES ELBERETH" not in self.tags(obs, m)]
        door_sq = self.rev >= 7 and (under in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY}
                                     or (x, y) in tracker.doors.get(depth, ()))
        if self.rev >= 24:
            # rev 24: NetHack does let you engrave in a doorway (tried on opus-g95's move 497: "Elbereth engraved");
            # the rev 7 rule kept players off the best square to hold - one attacker at a time, and it respects Elbereth
            door_sq = False
        if self.rev >= 8 and ((x, y) in tracker.all_down.get(depth, ()) or (x, y) in tracker.all_up.get(depth, ())
                              or (x, y) in (tracker.down_stairs.get(depth), tracker.up_stairs.get(depth))):
            door_sq = True  # rev 8: stairs learned from a message (under_me unknown): no engraving there either
        if ((respects or (self.rev >= 5 and not near6)) and not on_elbereth and not cond & nh.BL_MASK_LEV
                and under not in (A.UPSTAIR, A.DNSTAIR, 27, 31) and not door_sq
                and not (self.rev >= 7 and (self.nohands() or self.engulfer(obs)))):
            acts["engrave_elbereth"] = ("write Elbereth in the dust here: most monsters won't melee you while you "
                                        "stand on it (not @ humans/elves or minotaurs); attacking from it erases it")
            if self.rev >= 15:
                acts["engrave_elbereth"] += ("; about 1 dust engraving in 4 comes out misspelled (then just write "
                                             "again: each try takes one turn)")
            if self.rev >= 3 and cond & nh.BL_MASK_BLIND:
                acts["engrave_elbereth"] += ("; you are BLIND: each letter may come out wrong (it works only about "
                                             "1 time in 3) and you can't read it back to check")

        if self.rev >= 15 and not busy and not door_sq and not cond & (nh.BL_MASK_LEV | nh.BL_MASK_BLIND) \
                and under not in (A.UPSTAIR, A.DNSTAIR, 27, 31) and not self.nohands() and not self.engulfer(obs):
            for l, oc, t in inv:
                if oc == nh.WAND_CLASS and unidentified(t, "wand") and "(0:" not in t and "cancelled" not in t \
                        and not (self.rev >= 16 and wand_key(t) in self.wand_hints) \
                        and not (self.rev >= 22 and (l, t) in self.empty_wands):
                    acts[f"engrave_test_{l}"] = (f"engrave with {l} - {t} to learn what it is: one turn, uses a "
                                                 "charge if it zaps; the message names it or hints (\"gravel flies "
                                                 "up\" digging, \"bugs out\" fire, \"lightning arcs\" lightning...)")
        if self.rev >= 15 and "engrave_elbereth" not in acts and door_sq and (respects or not near6) \
                and not on_elbereth:
            self.why.append("engrave_elbereth: you can't engrave on " + ("stairs" if self.rev >= 24 else "a doorway or stairs")
                            + " - step off it first")
        elif self.rev >= 17 and "engrave_elbereth" not in acts and under in (27, 31) and respects and not on_elbereth:
            self.why.append("engrave_elbereth: you can't engrave on a fountain or an altar - it works on a plain "
                            "floor square next to it")
        # Fighting.
        armed = any("weapon in hand" in t for _, _, t in inv) and not self.nohands()
        for i, m in adjacent:
            hazard = [t for t in self.tags(obs, m) if t.startswith("NEVER MELEE")]
            if self.rev >= 10 and not hazard and self.no_melee(obs, m):
                hazard = [self.no_melee(obs, m)]
            if hazard and self.rev >= 25 and m.get("engulfer"):
                hazard = []  # rev 25: inside it there is nothing else to do (an ochre jelly offered no fight)
            if hazard and self.rev >= 9 and m["name"] in TOUCH_STONES and armed:
                hazard = []  # rev 9: hitting it with a wielded weapon is safe (only bare hands touch it)
            if not hazard:
                acts[f"fight_M{i}"] = (f"attack M{i} {m['name']} ({A.offset_text(m['dx'], m['dy'])}) until it dies or "
                                       "moves away; stops early below 60% HP, after a big hit, or if another monster "
                                       "joins")
        for i, m in hostile:
            if m["dist"] > 1 and m["dist"] <= 12 and m["name"] != "unseen monster" and not any(
                    t.startswith("NEVER MELEE") for t in self.tags(obs, m)) and not (self.rev >= 10
                                                                                  and self.no_melee(obs, m)):
                if self.rev >= 7 and not self.path({(m["x"] + dx, m["y"] + dy) for dx, dy, _ in A.DIRS.values()}):
                    continue  # rev 7: no free way to it now (attacks are no longer hidden after failing)
                if self.rev >= 42 and len(self.awake_crowd(obs, m)) >= 2:
                    continue  # rev 42: approach3 would refuse, so don't offer it
                acts[f"approach_M{i}"] = f"walk toward M{i} {m['name']} until next to it"
        in_line = [(i, m, self.in_line(obs, m)) for i, m in hostile if m["name"] != "unseen monster"]
        in_line = [(i, m, d) for i, m, d in in_line if d and not (m["name"] == "gas spore" and m["dist"] < 2)][:3]
        missiles = [(l, t) for l, oc, t in inv if oc == nh.WEAPON_CLASS and MISSILE.search(t)
                    and "weapon in hand" not in t]
        for l, t in missiles:
            for i, m, d in in_line:
                acts[f"throw_{l}_at_M{i}"] = f"throw {l} - {t} at M{i} {m['name']} ({d})"
        if self.rev >= 14:  # rev 14: no dagger? any spare weapon will do against what you must not touch
            spare_w = [(l, t) for l, oc, t in inv if oc == nh.WEAPON_CLASS and "weapon in hand" not in t
                       and (l, t) not in missiles and "Excalibur" not in t]
            for i, m, d in in_line:
                if self.no_melee(obs, m) or m["name"] == "floating eye":
                    for l, t in spare_w[:2]:
                        acts.setdefault(f"throw_{l}_at_M{i}", f"throw {l} - {t} at M{i} {m['name']} ({d}; not a "
                                                              "throwing weapon, so it hits less often" + (
                                                                  " and does little damage" if self.rev >= 15 else "")
                                                              + (": an arrow or bolt thrown by hand, without its bow, "
                                                                 "mostly misses and does 1-3 - a dozen may not kill "
                                                                 "a floating eye" if self.rev >= 22 and re.search(
                                                                     r"\b(arrows?|bolts?|ya)\b", t) else "")
                                                              + ")")
        if self.rev >= 22 and not missiles and not self.nohands():
            # rev 22: your only dagger is the one in your hand (opus-g93 could not throw it at a floating eye)
            held = next(((l, t) for l, oc, t in inv if oc == nh.WEAPON_CLASS and "weapon in hand" in t
                         and MISSILE.search(t) and "Excalibur" not in t
                         and not (" cursed" in f" {t}" and "uncursed" not in t)), None)
            for i, m, d in in_line if held else []:
                if m["dist"] >= 2:
                    acts[f"throw_{held[0]}_at_M{i}"] = (
                        f"throw {held[0]} - {held[1]} at M{i} {m['name']} ({d}): it is the weapon IN YOUR HAND, so you "
                        "are bare-handed until you walk to it, pick it up and wield it again (wield_ another weapon "
                        "at once if you carry one)")
        launcher = next((t for _, oc, t in inv if "weapon in hand" in t and re.search(r"\b(bow|crossbow|sling)\b", t)), None)
        if launcher and any("(in quiver" in t for _, _, t in inv):
            for i, m, d in in_line:
                acts[f"fire_at_M{i}"] = f"fire your quivered ammunition at M{i} {m['name']} ({d})"
        for l, oc, t in inv:
            if self.rev >= 6 and oc == nh.WAND_CLASS and "wand of digging" in t and not re.search(r"\(0:0\)", t):
                on_stairs = self.rev >= 18 and ((x, y) in tracker.all_down.get(depth, ()) or (x, y) in tracker.all_up.get(
                    depth, ()) or (x, y) in (tracker.down_stairs.get(depth), tracker.up_stairs.get(depth))
                    or under in (29, 30) or self.feat_mem.get((depth, x, y)))
                if under not in (A.UPSTAIR, A.DNSTAIR, 27, 31) and int(bl[23]) != 4 and not on_stairs:
                    acts[f"zap_{l}_down"] = f"zap {l} - {t} down: dig a hole and fall to the level below (an escape)"
                for d, (dx, dy, _) in A.DIRS.items():
                    if dx and dy:
                        continue
                    c = A.cmap_at(glyphs, x + dx, y + dy)
                    if c == A.STONE or (c is not None and 1 <= c <= 11):
                        acts[f"zap_{l}_{d}"] = f"zap {l} - {t} {d}: dig a tunnel through the wall or rock there"
            if self.rev >= 18 and oc == nh.WAND_CLASS and re.search(NODIR_WAND, t):
                if not re.search(r"\(0:0\)", t) and not self.nohands():
                    acts[f"zap_{l}_here"] = f"zap {l} - {t} (it needs no direction or target)"
                continue
            if self.rev >= 20 and oc == nh.TOOL_CLASS and re.search(HORN_RE, t):
                for i, m, d in in_line:
                    acts[f"apply_{l}_at_M{i}"] = (f"blow {l} - {t} at M{i} {m['name']} ({d}): a 6d6 bolt along the "
                                                  "line; it can miss and it bounces off walls")
            if self.rev >= 20 and oc == nh.WAND_CLASS and "(0:0)" not in t and (l, t) not in self.empty_wands:
                for i, m in hostile:
                    if m["name"] == "unseen monster" and m["dist"] <= 3 and self.in_line(obs, m):
                        acts[f"zap_{l}_at_M{i}"] = (f"zap {l} - {t} at M{i}, the unseen monster's last known square "
                                                    f"({self.in_line(obs, m)}): a ray or bolt hits it if it is "
                                                    "anywhere on that line")
            if self.rev >= 18 and oc == nh.TOOL_CLASS and "camera" in t:
                for i, m, d in in_line:
                    acts[f"apply_{l}_at_M{i}"] = (f"flash {l} - {t} at M{i} {m['name']} ({d}): blinds it for a while "
                                                  "(a blind monster can't find you; no use on eyeless ones)")
            if oc == nh.WAND_CLASS and not (self.rev >= 21 and "(0:0)" in t):
                for i, m, d in in_line:
                    acts[f"zap_{l}_at_M{i}"] = (f"zap {l} - {t} at M{i} {m['name']} ({d})"
                                                + ((f" (unidentified; engrave-test said: {self.wand_hints[wand_key(t)]})"
                                                    if self.rev >= 16 and wand_key(t) in self.wand_hints else
                                                    " (unidentified: could be anything)") if unidentified(t, "wand") else ""))

        # Stairs and travel.
        stairs = tracker.down_stairs.get(depth)
        on_down = stairs == (x, y) or (x, y) in tracker.all_down.get(depth, ())
        if on_down:
            acts["go_down_stairs"] = "go down the stairs you are standing on (also an escape)"
        main_up = tracker.up_stairs.get(depth)
        on_up = depth > 1 and (main_up == (x, y) or (x, y) in tracker.all_up.get(depth, ()))
        if on_up:
            branch = " - these are the OTHER upstairs (probably the Sokoban branch)" if (
                main_up and main_up != (x, y)) else ""
            if self.rev >= 16 and branch and not (int(bl[23]) == 0 and 6 <= depth <= 10):
                branch = " - not the upstairs you arrived by"
            acts["go_up_stairs"] = "climb the stairs you are standing on (an escape from a fight)" + branch
        if stairs and stairs != (x, y) and (self.rev < 3 or stairs in dist):
            if hp * 5 >= maxhp * 3 and not adjacent:
                acts["descend"] = "walk to the downstairs and go down (stops if something happens on the way)"
            elif self.rev >= 18:
                self.why.append("descend: only at 60%+ HP with no monster next to you (goto_downstairs and "
                                "go_down_stairs still work)")
            acts["goto_downstairs"] = "walk to the downstairs and stop on them"
        others = [p for p in tracker.all_down.get(depth, ()) if p not in (stairs, (x, y)) and (self.rev < 3 or p in dist)]
        if others:
            dest = tracker.stair_dest.get((int(bl[23]), depth), {}).get(others[0])
            acts["goto_downstairs_2"] = ("walk to this level's other downstairs"
                                         + (f" (they lead to the {dest})" if dest else
                                            " (one of a level's two downstairs leads to a branch such as the Gnomish Mines)"))
        if main_up and main_up != (x, y) and depth > 1 and (self.rev < 3 or main_up in dist):
            acts["goto_upstairs"] = "walk to the upstairs and stop on them"
        other_up = [p for p in tracker.all_up.get(depth, ()) if p not in (main_up, (x, y)) and (self.rev < 3 or p in dist)]
        if other_up and depth > 1:
            acts["goto_upstairs_2"] = "walk to the other upstairs (probably the Sokoban branch: a puzzle level going up)"
            if self.rev >= 16 and not (int(bl[23]) == 0 and 6 <= depth <= 10):
                acts["goto_upstairs_2"] = "walk to the other upstairs (not the ones you arrived by)"
        targets = self.targets(obs) if self.rev >= 3 else A.exploration_targets(obs, tracker)
        self.targets_now = targets
        open_targets = [t for t in targets if "LOCKED" not in t[3]]
        if open_targets and not busy:
            acts["explore_auto"] = ("explore unexplored exits one after another; stops when something happens "
                                    "(a new monster, an item, a message)")
        for i, t in enumerate(targets, 1):
            acts[f"explore_{i}"] = f"walk to exploration target #{i} (see NAVIGATION)" + (
                "; then keep following the corridor or dark area on while it continues" if self.rev >= 12 else "")
        for i, it in enumerate(self.items, 1):
            if it["steps"] is not None and "a monster is standing on it" not in it["text"]:
                acts[f"goto_I{i}"] = f"walk to I{i} {it['text']} and stop on it"
        for i, f in enumerate(self.feats, 1):
            if f["steps"]:
                acts[f"goto_F{i}"] = f"walk to F{i} ({f['kind']}) and stop on it"
        if not stairs and not open_targets and not busy:
            acts["search_hidden"] = ("walk to the most promising spot for a hidden passage not searched yet and "
                                     "search there 15 turns")
        locked = [t for t in targets if "LOCKED" in t[3]]
        if self.rev >= 11:  # every known locked door you can stand next to, not only those listed as exits
            locked = [(0, xx, yy, "LOCKED door") for d, xx, yy in self.locked
                      if d == depth and A.cmap_at(glyphs, xx, yy) in A.CLOSED_DOORS
                      and any(self.passable_at(glyphs, xx + ddx, yy + ddy) and (xx + ddx, yy + ddy) in dist
                              for ddx, ddy in ((0, 1), (0, -1), (1, 0), (-1, 0)))]
        if self.rev >= 7:
            locked = [t for t in locked if not self.kick_unsafe(depth, t[1], t[2])]
            shop_ok = True
        else:
            shop_ok = depth not in tracker.shop_sound and depth not in tracker.shops
        if self.rev >= 8 and locked and shop_ok and not (hp * 5 >= maxhp * 3
                                                         and not any(m["dist"] <= 3 for _, m in hostile)):
            self.why.append("kick_door (a locked door is known): only with HP 60%+ and no hostile within 3 squares")
        if (locked and shop_ok and hp * 5 >= maxhp * 3
                and not any(m["dist"] <= 3 for _, m in hostile)):
            acts["kick_door"] = "walk to the nearest locked door and kick it until it opens (stops if you get hurt)"
        for d, (dx, dy, _) in A.DIRS.items():
            c = A.cmap_at(glyphs, x + dx, y + dy)
            if dx and dy:
                continue
            if c in A.CLOSED_DOORS:
                acts[f"open_door_{d}"] = f"open the door {d}" + (
                    " (known to be LOCKED: opening won't work)" if self.rev >= 3 and (depth, x + dx, y + dy)
                    in self.locked else "")
            elif c in A.OPEN_DOORS and not nh.glyph_is_object(int(glyphs[y + dy, x + dx])):
                acts[f"close_door_{d}"] = f"close the door {d}"

        # Recovering and waiting.
        movers = [m for _, m in hostile if m["dist"] <= 6 and (m["p"] is None or m["p"].mmove >= 3)]
        all_respect = all("IGNORES ELBERETH" not in self.tags(obs, m) for _, m in hostile)
        shooter = [m for _, m in hostile if self.rev >= 12 and m["dist"] <= 8
                   and (m["dx"] == 0 or m["dy"] == 0 or abs(m["dx"]) == abs(m["dy"]))
                   and any(t.startswith("USES ITEMS") for t in self.tags(obs, m))]
        if shooter and on_elbereth and hp < maxhp and not (not movers and not adjacent):
            self.why.append(f"rest_full: the {shooter[0]['name']} {A.offset_text(shooter[0]['dx'], shooter[0]['dy'])} "
                            "can shoot or throw at you in a straight line, and Elbereth doesn't stop missiles")
        if hp < maxhp and ((not movers and not adjacent) or (on_elbereth and all_respect and not shooter)):
            acts["rest_full"] = ("rest until HP is full (up to 300 turns); stops when a new monster shows up, you are "
                                 "hurt, or you get hungrier" + ("; on Elbereth: also when the engraving is smudged"
                                                                if on_elbereth else ""))
        if not busy or on_elbereth:
            acts["search_here"] = "search 15 turns where you stand (hidden passages; also passes time)"

        # Items.
        satiated = hunger == 0
        if hunger >= HUNGRY and not satiated and A.best_food(obs):
            acts["eat_food"] = "eat the most filling safe food in your pack"
        if not satiated:
            for t in self.here:
                m = re.search(r"(?:\b(?:an?|\d+) )?(?:partly eaten )?(.+?) corpses?$", t)
                if m:
                    ok, note = self.corpse_ok(obs, m.group(1), self.corpse_age(depth, x, y, m.group(1)))
                    if ok and self.rev >= 11 and hunger < 3 and any(
                            m2["dist"] == 1 and m2["status"] in ("hostile", "unknown")
                            and not (m2["p"] is not None and m2["p"].mmove == 0) for _, m2 in hostile):
                        self.why.append("eat_corpse_here: not with a hostile next to you (every hit interrupts the "
                                        "meal); deal with it first, unless you are Weak")
                        break
                    if ok:
                        acts["eat_corpse_here"] = f"eat the {m.group(1)} corpse on this square" + (f" ({note})" if note else "")
                        mp = _find(m.group(1)) if self.rev >= 24 else None
                        if mp is not None and mp.mflags1 & M1_ACID:
                            acts["eat_corpse_here"] += "; ACIDIC: eating it costs up to 15 HP (it does cure stoning)"
                        if self.rev >= 23 and not (self.rev >= 24 and m.group(1) in ("lizard", "lichen")):
                            acts["eat_corpse_here"] += ("; any corpse, however fresh, is \"Rotten food!\" 1 time in 7 "
                                                        "(a short spell of confusion, blindness or passing out)")
                        break
            if hunger >= HUNGRY:
                for l, oc, t in inv:
                    if self.rev >= 6 and oc == nh.FOOD_CLASS and re.search(r"\btins?\b", t):
                        acts[f"eat_{l}"] = (f"eat {l} - {t} (opening a tin takes several turns; the harness refuses "
                                            "a tin of cockatrice meat)")
                    if oc == nh.FOOD_CLASS and not re.search(r"\btins?\b", t) and (
                            "corpse" not in t or re.search(r"\b(lichen|lizard) corpse", t)):
                        acts[f"eat_{l}"] = f"eat {l} - {t}"
        portable = [t for t in self.here if not (self.rev >= 3 and re.search(r"\b(statue|boulder)\b", t))]
        if portable:
            acts["pick_up_all"] = "pick up everything on this square: " + "; ".join(portable)[:120] + (
                " (not the statue)" if len(portable) < len(self.here) else "")
            if self.rev >= 13 and len(portable) >= 2:
                gloves = any(oc == nh.ARMOR_CLASS and "being worn" in t_ and armor_slot(t_, self.rev) == "gloves"
                             for _, oc, t_ in inv)
                for i, t in enumerate(portable[:20 if self.rev >= 21 else 12 if self.rev >= 18 else 6], 1):
                    if self.rev >= 21 and re.search(r"(cockatrice|chickatrice) corpse", t) and not gloves:
                        self.why.append(f"pick_up_{i}: touching a cockatrice corpse without gloves turns you to "
                                        "stone (pick_up_all would take it too)")
                        continue
                    acts[f"pick_up_{i}"] = f"pick up only {t}"
            if self.rev >= 12 and (x, y) in self.shop_squares(obs, depth):
                acts["pick_up_all"] += (" - IN A SHOP: you must pay for all of it before leaving (drop_ gives "
                                        "back what you don't want)")
            if any(re.search(r"\b(large box|chest|ice box)\b", t) for t in self.here):
                acts["loot"] = "open the box or chest here and see what is inside"
        worn_slots = {armor_slot(t, self.rev) for _, oc, t in inv if oc == nh.ARMOR_CLASS and "(being worn)" in t}
        worn_ring = (lambda t: RING_WORN.search(t) is not None) if self.rev >= 7 else (lambda t: " hand)" in t)
        rings_on = sum(1 for _, oc, t in inv if oc == nh.RING_CLASS and worn_ring(t))
        amulet_on = any(oc == nh.AMULET_CLASS and "(being worn)" in t for _, oc, t in inv)
        danger_near = bool(near6)
        for l, oc, t in inv:
            cursed = " cursed" in f" {t}" and "uncursed" not in t
            if oc == nh.WEAPON_CLASS and "weapon in hand" not in t and not cursed:
                acts[f"wield_{l}"] = f"wield {l} - {t}"
            elif oc == nh.TOOL_CLASS and any(k in t for k in DIGGERS) and "weapon in hand" not in t:
                acts[f"wield_{l}"] = f"wield {l} - {t}"
            if oc == nh.ARMOR_CLASS:
                if "(being worn)" in t:
                    if not cursed:
                        acts[f"take_off_{l}"] = f"take off {l} - {t}"
                elif self.rev >= 18 and "cloak" in worn_slots and armor_slot(t, self.rev) in ("body armor", "shirt"):
                    self.why.append(f"wear_{l}: body armor goes under the cloak - take the cloak off first")
                elif armor_slot(t, self.rev) not in worn_slots and not cursed:
                    acts[f"wear_{l}"] = f"wear {l} - {t}"
                    if self.rev >= 17 and not re.search(r"\b(uncursed|blessed)\b|[+-]\d+ ", t):
                        # (a shown +N means you wore it before and it came off, so it is not cursed)
                        acts[f"wear_{l}"] += (" (NOT KNOWN TO BE UNCURSED: about 1 found armor in 10 is cursed - it "
                                              "then can't be taken off and usually has a minus. Dropping it on an "
                                              "altar shows a black flash if it is; worth the risk only if it is "
                                              "clearly better than what you wear in that slot)")
            if oc == nh.RING_CLASS:
                if worn_ring(t):
                    acts[f"remove_{l}"] = f"remove {l} - {t}"
                elif rings_on < 2 and not cursed:
                    acts[f"put_on_{l}"] = f"put on {l} - {t}" + (" (unidentified)" if unidentified(t, "ring") else "")
            if oc == nh.AMULET_CLASS:
                if "(being worn)" in t:
                    acts[f"remove_{l}"] = f"remove {l} - {t}"
                elif not amulet_on and not cursed:
                    acts[f"put_on_{l}"] = f"put on {l} - {t}"
                    if self.rev >= 22 and unidentified(t, "amulet") and not (self.rev >= 25 and "versus poison" in t):
                        acts[f"put_on_{l}"] += (" (unidentified: about 1 in 7 is STRANGULATION, which kills in 6 turns "
                                                "- if \"It constricts your throat\", remove_ it at once; a cursed one "
                                                "can't be removed, and then only prayer saves you. About 1 in 7 is "
                                                "restful sleep. Life saving, ESP, reflection and versus poison are "
                                                "the good ones)")
            mortal = self.rev >= 6 and (hp * 3 < maxhp or cond & (nh.BL_MASK_STONE | nh.BL_MASK_SLIME))
            if self.rev >= 17 and hp * 2 <= maxhp and len(busy) >= 2 and "pray" not in acts:
                mortal = True  # rev 17: half dead with two or more on you and no prayer: gambles are fair
            if oc == nh.POTION_CLASS and (mortal or not (danger_near and unidentified(t, "potion"))):
                acts[f"quaff_{l}"] = f"drink {l} - {t}" + (" (unknown: a gamble)" if mortal and unidentified(
                    t, "potion") else "")
            if oc in (nh.SCROLL_CLASS, nh.SPBOOK_CLASS) and not (danger_near and unidentified(t, "scroll")
                                                                  and unidentified(t, "spellbook")) \
                    and not (self.rev >= 8 and cond & (nh.BL_MASK_CONF | nh.BL_MASK_STUN)) \
                    and not (self.rev >= 10 and cond & nh.BL_MASK_BLIND and (oc == nh.SPBOOK_CLASS
                                                                             or unidentified(t, "scroll"))):
                acts[f"read_{l}"] = f"read {l} - {t}"
            elif self.rev >= 17 and oc == nh.SCROLL_CLASS and mortal and not cond & (
                    nh.BL_MASK_CONF | nh.BL_MASK_STUN | nh.BL_MASK_BLIND):
                acts[f"read_{l}"] = (f"read {l} - {t} (unknown: a gamble - teleportation would take you out of this "
                                     "fight; most others do nothing for it, a few make it worse)")
            if self.rev >= 22:
                # rev 22: unknown potions and scrolls with monsters near but none on you (or on Elbereth): the
                # player's gamble to take; and a reason whenever one is withheld
                calm = not busy or on_elbereth
                if oc == nh.POTION_CLASS and f"quaff_{l}" not in acts:
                    if calm:
                        acts[f"quaff_{l}"] = (f"drink {l} - {t} (unknown, with monsters near: a gamble - it may heal, "
                                              "or blind, confuse or put you to sleep for a while)")
                    elif not any(w.startswith("quaff_ unknown") for w in self.why):
                        self.why.append("quaff_ unknown potions: not with a hostile next to you, unless HP is under "
                                        "1/3 or you stand on Elbereth")
                if oc == nh.SCROLL_CLASS and f"read_{l}" not in acts:
                    if cond & nh.BL_MASK_BLIND:
                        if not any(w.startswith("read_: you are BLIND") for w in self.why):
                            self.why.append("read_: you are BLIND and can't read scrolls you don't already know")
                    elif cond & (nh.BL_MASK_CONF | nh.BL_MASK_STUN):
                        if not any(w.startswith("read_: confused") for w in self.why):
                            self.why.append("read_: confused or stunned, a scroll does something else (usually worse)")
                    elif calm:
                        acts[f"read_{l}"] = (f"read {l} - {t} (unknown, with monsters near: a gamble - teleportation "
                                             "takes you away, most do nothing for a fight, a few make it worse: fire, "
                                             "punishment, create monster, amnesia)")
                    elif not any(w.startswith("read_ unknown") for w in self.why):
                        self.why.append("read_ unknown scrolls: not with a hostile next to you, unless HP is under "
                                        "1/3 or you stand on Elbereth")
            if oc == nh.TOOL_CLASS and not any(k in t for k in DIGGERS) and not re.search(
                    r"\b(skeleton key|lock pick|credit card|key)\b", t):
                acts[f"apply_{l}"] = f"use (apply) {l} - {t}"
            spare = self.rev >= 6 and "(being worn)" not in t and "weapon in hand" not in t and (
                oc == nh.ARMOR_CLASS or (oc == nh.WEAPON_CLASS and not MISSILE.search(t))
                or re.search(r"\b(large box|chest|ice box|iron ball|heavy iron ball|boulder|statue)\b", t)
                or (self.rev >= 7 and oc == nh.GEM_CLASS and re.search(r"\brocks?\b", t)))
            if self.rev >= 15 and stone and re.search(r"\b(gray stone|loadstone)", t) and "uncursed" not in t:
                self.why.append(f"drop_{l}: it is (probably) a cursed loadstone - it can't be dropped until uncursed "
                                "(a safe prayer, holy water or a scroll of remove curse)")
            elif (spare or int(bl[22]) >= 1 or under == 27) and l != "$" and "(being worn)" not in t and "weapon in hand" not in t \
                    and " hand)" not in t:
                acts[f"drop_{l}"] = f"drop {l} - {t}" + (" (on the altar: shows whether it is cursed)" if under == 27 else "")
            if self.rev >= 12 and "unpaid" in t and "(being worn)" not in t and "weapon in hand" not in t \
                    and " hand)" not in t:
                acts[f"drop_{l}"] = f"give back {l} - {t} (drop it in the shop: you then owe nothing for it)"
        sword = next(((l, t) for l, oc, t in inv if "long sword" in t and "weapon in hand" in t
                      and "Excalibur" not in t), None)
        turn, last = int(bl[20]), tracker.last_pray_turn
        pray_ready = ((last < 0 and turn > 300) or (last >= 0 and turn - last > 1000)) and turn >= self.luck_bad_until
        dip_hostile = [m for _, m in hostile if not (self.rev >= 10 and m["dist"] > 8 and self.still_for(m) >= 20)]
        if (sword and int(bl[26]) == 1 and int(bl[18]) >= 5 and under == 31 and hp * 5 >= maxhp * 4
                and not dip_hostile and int(bl[23]) != 2 and (self.rev < 3 or pray_ready)):
            acts["dip_for_excalibur"] = ("dip your long sword into this fountain hoping for Excalibur (about 1 in 6). "
                                         "Risks each dip: water moccasins, a water nymph (steals), a water demon "
                                         "(dangerous), or the fountain dries up"
                                         + ("; prayer is available as a fallback" if self.rev >= 3 else ""))
            if self.rev >= 17:  # rev 17: NetHack's own numbers (fountain.c); opus-g88 died to the snakes at 62 HP
                worn_out = bool(re.search(r"thoroughly rusty|rustproof", sword[1]))
                acts["dip_for_excalibur"] = (
                    "dip your long sword into this fountain hoping for Excalibur: 1 chance in 6 per dip. A dip that "
                    "fails " + ("can't rust this sword further" if worn_out else
                                "rusts the sword one step (Excalibur comes out rust-free)")
                    + f"; about 1 dip in {4 if worn_out else 7} dries the fountain up; and about 1 dip in "
                    f"{18 if worn_out else 36} brings 2-6 WATER MOCCASINS out around you (speed 15, poisonous, each "
                    f"bite up to 6) - half as often a water demon. Count on about {3 if worn_out else 6} dips per "
                    "try. A snake pack is a fight to the death for a character under about 80 HP: you can't write "
                    "Elbereth on a fountain, they are as fast as you, and prayer only works once HP is "
                    + (f"1/{low_div(int(bl[18]))}" if self.rev >= 24 else "1/7") + " or less "
                    f"(yours: {low_at(maxhp, int(bl[18])) if self.rev >= 24 else maxhp // 7} of {maxhp}). Dip when you could win that fight, or with a doorway or "
                    "stairs a step or two away")
        if (self.rev >= 8 and sword and under == 31 and int(bl[26]) == 1 and int(bl[18]) >= 5
                and "dip_for_excalibur" not in acts):
            self.why.append("dip_for_excalibur: needs full-ish HP (80%+), no hostile in view, not in the Gnomish "
                            "Mines, and prayer safe as a fallback" + ("" if pray_ready else
                                                                     f" - prayer is NOT safe yet: about turn "
                                                                     f"{(last + 1000) if last >= 0 else 300} (wait_long "
                                                                     "passes the time)" if self.rev >= 17 else
                                                                     " - prayer is NOT safe yet" + (
                                                                         " (the dip waits until a prayer is certain, "
                                                                         "about 1000 turns after the last one)"
                                                                         if self.rev >= 10 else "")))
        if any("unpaid" in t for _, _, t in inv):
            acts["pay"] = "pay the shopkeeper for the unpaid items you carry"
        if self.rev >= 14:
            priest = next((m for m in mons if m["dist"] == 1 and m["status"] == "peaceful" and "priest" in m["name"]),
                          None)
            gold, xl = int(bl[13]), int(bl[18])
            if priest and gold >= 400 * xl:
                acts["donate"] = (f"give the {priest['name']} {400 * xl} gold (400 x your level): this buys divine "
                                  "protection, -1 AC, a few times over")

        if self.rev >= 22 and cond & nh.BL_MASK_BLIND and not self.engulfer(obs):
            felt = getattr(self, "felt", None)
            if not (felt and felt[0] == (depth, x, y)):
                acts["feel_here"] = ("feel what lies on this square: while you are BLIND this takes one game turn (the "
                                     "view no longer does it by itself), and ON THIS SQUARE and the pick-up actions "
                                     "appear only after it")
        # Single steps (exact positioning).
        for d, (dx, dy, _) in A.DIRS.items():
            tx, ty = x + dx, y + dy
            c = A.cmap_at(glyphs, tx, ty)
            if (c in A.IMPASSABLE and not (c in WET and self.floating(obs))) \
                    or not (0 <= ty < glyphs.shape[0] and 0 <= tx < glyphs.shape[1]):
                continue
            g = int(glyphs[ty, tx])
            if (nh.glyph_is_monster(g) and not nh.glyph_is_pet(g)) or (
                    nh.glyph_is_invisible(g) and not self.stale_mark(tx, ty)):
                continue  # attacking is fight_M
            doors = tracker.doors.get(depth, ())
            if self.rev >= 3:
                if dx and dy and (self.blocks_diag(glyphs, depth, tx, ty) or (x, y) in doors
                                  or under in A.OPEN_DOORS | A.CLOSED_DOORS):
                    continue
                if self.stuck_dir(depth, tx, ty, d):
                    continue
            elif dx and dy and (c in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY} or under in A.OPEN_DOORS
                                | A.CLOSED_DOORS | {A.DOORWAY} or (tx, ty) in doors or (x, y) in doors):
                continue
            acts[f"move_{d}"] = f"one step {d}"
        if self.rev >= 7 and self.engulfer(obs):  # inside a monster: fight it, or an emergency
            acts = {k: v for k, v in acts.items() if re.match(r"(fight_|pray$|quaff_|zap_\w_at_|read_|apply_|eat_)", k)}
            acts["search_here"] = "wait 5 turns inside it (it usually lets you go after a while)"
        if self.rev >= 15 and int(bl[22]) >= 5:
            gone = [k for k in acts if re.match(r"(move_|run_|goto_|explore|descend$|search_hidden$|kick_door$|"
                                                r"approach_|fight_|flee|go_(down|up)_stairs|throw_|fire_|unlock_)", k)]
            for k in gone:
                del acts[k]
            if gone and self.rev >= 22:
                self.why.append("walking: you are OVERLOADED and can't take a step - drop things first (or pray if "
                                "what holds you down can't be dropped)")
            elif gone:
                self.why.append("walking, fighting and throwing: you are OVERLOADED and can't move or attack - drop "
                                "things first (or pray if what holds you down can't be dropped)")
        if self.rev >= 22 and int(bl[22]) >= 4:
            # rev 22: Overtaxed or worse: the game refuses to fight, zap, throw or kick ("You cannot fight while so
            # heavily loaded"; opus-g93's fight_ looped 4 times and cost 9 HP)
            gone = [k for k in acts if re.match(r"(fight_|approach_|throw_|fire_|zap_|apply_\w_at_|kick_door$|"
                                                r"dip_for_excalibur$|sit_on_throne$|dig_down$)", k)]
            for k in gone:
                del acts[k]
            self.why.append(f"fighting, zapping, throwing and kicking: you are {ENCUMBRANCE[min(int(bl[22]), 5)].upper()}"
                            " - the game refuses all of them until you drop things (drop_ the heaviest: armor you "
                            "don't wear, spare weapons, boxes, rocks, an iron ball)")
        if self.rev >= 7 and self.poly:
            drop = r"(wield|wear|take_off|put_on|remove)_" + (r"|apply_|engrave" if self.nohands() else "")
            if self.rev >= 29 and not self.nohands():
                drop = r"(wear|take_off)_"  # rev 29: a form with hands still puts on rings and wields (an orc-captain
                self.why.append("wear_ and take_off_: not offered while polymorphed (armor that survived the change "
                                "stays on; rings, amulets and weapons work as usual)")  # could not use its levitation ring)
            acts = {k: v for k, v in acts.items() if not re.match(drop, k)}
        if self.rev >= 2 and hunger >= WEAK and "pray" in acts:
            # Weak or fainting with a safe prayer: nothing else matters (hard rule, rev 2).
            if self.rev >= 6 and "PROBABLY FAIL" in acts["pray"]:
                pass  # rev 6: prayer is not safe: keep every other choice
            elif self.rev >= 22 and "A GAMBLE" in acts["pray"]:
                pass  # rev 22: a gamble is not "safe now": opus-g93 was left with pray alone, four times, and died
            elif self.rev >= 27 and any(m["dist"] <= 8 for _, m in hostile):
                # rev 27: with monsters on you the fight is not over when hunger is fixed (two snakes biting, a wand
                # zapper in line: only pray and eat were offered, in three games)
                acts["pray"] += ("; you are WEAK and prayer should work now: it fixes the hunger (and low HP if that "
                                 "is your worst trouble), which is worth the turn even in a fight")
            else:
                acts = {k: v for k, v in acts.items() if k == "pray" or k.startswith("eat")}
                acts["pray"] += ("; you are starving and prayer should work now (the Prayer line has the odds), so "
                                 "this or eating is the only choice" if self.rev >= 23 else
                                 "; you are starving and prayer is safe now, so this or eating is the only choice")
        if self.rev >= 9 and not (hunger >= WEAK and "pray" in acts and set(acts) <= {"pray"} | {
                k for k in acts if k.startswith("eat")}):
            acts = self.rev9_actions(obs, acts, inv, hostile, adjacent, busy, under, on_elbereth)
        return acts

    def rev9_actions(self, obs, acts, inv, hostile, adjacent, busy, under, on_elbereth):
        """Rev 9 changes to the offered actions (from opus-g82)."""
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        hp, maxhp, cond = int(bl[10]), int(bl[11]), int(bl[25])
        glyphs = obs["glyphs"]
        blind = cond & nh.BL_MASK_BLIND
        drop = lambda pat: [k for k in acts if re.search(pat, k)]
        for i, m in enumerate(self.mons, 1):  # Medusa: her gaze stones whoever looks at her
            if m["name"] == "Medusa" and not blind and not cond & nh.BL_MASK_HALLU:
                for k in drop(rf"^(fight|approach)_M{i}$|_at_M{i}$"):
                    del acts[k]
        for l, oc, t in inv:  # wands that said "Nothing happens"
            if oc == nh.WAND_CLASS and (((l, t) if self.rev >= 19 else t) in self.empty_wands or (
                    self.rev >= 35 and any(isinstance(e, tuple) and e[0] == l and BUC_STRIP(e[1]) == BUC_STRIP(t)
                                           for e in self.empty_wands))):
                for k in drop(rf"^zap_{re.escape(l)}_"):
                    del acts[k]
                acts[f"drop_{l}"] = f"drop {l} - {t} (it is empty: \"Nothing happens\")"
        castle = self.medusa_depth is not None and depth == self.medusa_depth + 1
        if self.rev >= 29:
            castle = self.castle_here(obs) or depth in self.hard_floor
        for k in drop(r"^zap_\w_down$"):
            if depth in self.no_dig or castle:
                del acts[k]
                self.why.append("zap down: the floor here can't be dug through (it only makes a pit)")
        if under in (A.UPSTAIR, A.DNSTAIR, 27, 31) and any(oc == nh.WAND_CLASS and "wand of digging" in t
                                                           for _, oc, t in inv):
            self.why.append("zap down: not while standing on stairs, an altar or a fountain")
        if self.heavy_squeeze:
            for d, (dx, dy, _) in A.DIRS.items():
                if dx and dy and f"move_{d}" in acts and not self.passable_at(glyphs, x + dx, y) \
                        and not self.passable_at(glyphs, x, y + dy):
                    del acts[f"move_{d}"]  # too tight for what you carry
        if self.in_pit:
            for k in drop(r"^(goto_|explore_|descend$|search_hidden$|kick_door$|approach_)"):
                del acts[k]
            self.why.append("walking actions: you are IN A PIT - a move_ step climbs out (it takes a few turns)")
        if self.rev >= 18 and self.bear_at == (depth, x, y):
            for k in drop(r"^(goto_|explore_|descend$|search_hidden$|kick_door$|approach_|flee$)"):
                del acts[k]
            self.why.append("walking actions: a BEAR TRAP holds you - pull free with move_ steps first"
                            if self.rev < 23 else "walking actions: a BEAR TRAP holds you - use pull_free first")
            if self.rev >= 23:
                acts["pull_free"] = ("pull out of the bear trap: repeats a diagonal pull (each one counts, 4 to 7 are "
                                     "needed) until you are free or something happens")
        if "rest_full" not in acts and hp < maxhp:
            movers = [m for _, m in hostile if m["dist"] <= 6 and (m["p"] is None or m["p"].mmove >= SLOW)
                      and not (m["name"] == "unseen monster" and m["dist"] > 1) and self.still_for(m) < 5]
            if not movers and not [m for _, m in adjacent if m["name"] != "unseen monster"]:
                acts["rest_full"] = ("rest until HP is full (up to 300 turns); stops when a monster comes near or "
                                     "moves, you are hurt, or you get hungrier")
            elif self.rev >= 22 and on_elbereth and any(
                    "IGNORES ELBERETH" in self.tags(obs, m) for _, m in hostile):
                m = next(m for _, m in hostile if "IGNORES ELBERETH" in self.tags(obs, m))
                self.why.append(f"rest_full: you stand on Elbereth, but the {m['name']} "
                                f"{A.offset_text(m['dx'], m['dy'])} ignores it - no long rest while it is in view")
            elif self.rev >= 17 and movers and not adjacent:
                m = movers[0]
                self.why.append(f"rest_full: the {m['name']} {A.offset_text(m['dx'], m['dy'])} is within 6 squares and "
                                "may be awake - rest farther away, behind a closed door, or on Elbereth")
        if self.rev >= 17:
            acts.update(self.rev17_actions(obs, acts, inv, hostile))
        if "search_here" in acts:
            acts["search_here"] = ("search 15 times where you stand (finds hidden passages, passes time; fewer than 15 "
                                   "game turns when you are fast; stops when something happens)")
        elif not self.engulfer(obs):
            self.why.append("search_here and rest_full: a hostile monster is next to you")
        if not self.engulfer(obs):
            acts["wait_turn"] = "wait one turn where you stand (search once)"
        if "loot" in acts and (depth, x, y) in self.locked_box:
            del acts["loot"]
            self.why.append("loot: the box here is locked (forcing it open isn't possible yet)")
        for l, oc, t in inv:
            if ((oc == nh.RING_CLASS and re.search(r"ring of (hunger|aggravate monster|teleportation|polymorph)\b", t))
                    or (oc == nh.AMULET_CLASS and re.search(r"amulet of (strangulation|restful sleep)", t))) \
                    and not RING_WORN.search(t) and "(being worn)" not in t:
                acts[f"drop_{l}"] = f"drop {l} - {t} (harmful or useless to wear)"
        if cond & nh.BL_MASK_STONE:
            for l, oc, t in inv:
                if oc == nh.FOOD_CLASS and re.search(r"\b(lizard|acid blob) corpse", t):
                    acts[f"eat_{l}"] = f"eat {l} - {t}: CURES TURNING TO STONE"
        if self.rev >= 10:
            key = next((l for l, oc, t in inv if oc == nh.TOOL_CLASS and re.search(
                r"\b(skeleton key|lock pick|credit card|key)\b", t)), None)
            wep = next((t for l, oc, t in inv if "weapon in hand" in t and oc == nh.WEAPON_CLASS), None)
            if self.rev >= 13 and not key and wep and (depth, x, y) in self.locked_box and any(
                    re.search(r"\b(large box|chest)\b", t) for t in self.here):
                blade = not re.search(r"\b(mace|club|hammer|flail|morning star|staff|aklys|whip)\b", wep)
                safe = "Excalibur" in wep or not blade
                acts["force_box"] = ("force the lock open with your wielded weapon (takes a few turns; then loot)" + (
                    "" if safe else ": prying with a blade has a small chance to BREAK it") + (
                    "; bashing can break potions inside" if not blade else ""))
                self.why = [w for w in self.why if not w.startswith("loot:")]
            if key and (depth, x, y) in self.locked_box and any(re.search(r"\b(large box|chest)\b", t)
                                                                for t in self.here):
                acts["unlock_box"] = f"unlock the box here with {key} (takes a few turns; then loot)"
                self.why = [w for w in self.why if not w.startswith("loot:")]
            for d, (dx, dy, _) in A.DIRS.items():
                if key and not (dx and dy) and (depth, x + dx, y + dy) in self.locked \
                        and A.cmap_at(glyphs, x + dx, y + dy) in A.CLOSED_DOORS:
                    acts[f"unlock_door_{d}"] = f"unlock the locked door {d} with {key} (takes a few turns)"
        if self.rev >= 23:
            acts = self.rev23_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 24:
            acts = self.rev24_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 25:
            acts = self.rev25_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 26:
            acts = self.rev26_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 27:
            acts = self.rev27_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 29:
            acts = self.rev29_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 30:
            acts = self.rev30_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 32:
            acts = self.rev32_actions(obs, acts, inv, hostile, adjacent)
        if self.rev >= 33:
            acts = self.rev33_actions(obs, acts, inv)
        if self.rev >= 35:
            acts = self.rev35_actions(obs, acts, inv, hostile)
        if self.rev >= 36:
            acts = self.rev36_actions(obs, acts, inv, hostile)
        if self.rev >= 39:
            acts = self.rev39_actions(obs, acts, inv, hostile)
        if self.rev >= 45:
            acts = self.rev45_actions(obs, acts, inv, hostile)
        if self.rev >= 46:
            acts = self.rev46_actions(obs, acts, inv, hostile)
        if self.rev >= 34:
            acts = self.rev34_actions(obs, acts, inv, hostile)
        food = [t for t in self.here if (FOOD_RE12 if self.rev >= 12 else FOOD_RE).search(t)]
        if food and len(food) < len(self.here) and "pick_up_all" in acts:
            acts["pick_up_food"] = "pick up only the food here: " + "; ".join(food)[:100]
        return acts

    def straight(self, obs, d):
        """Rev 23: the squares you could walk in a straight line toward d (no monsters, boulders or door diagonals)."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs = obs["glyphs"]
        dx, dy, _ = A.DIRS[d]
        H, W = glyphs.shape
        out = []
        cx, cy = x, y
        while len(out) < 40:
            nx, ny = cx + dx, cy + dy
            if not (0 <= nx < W and 0 <= ny < H) or not self.passable_at(glyphs, nx, ny):
                break
            g = int(glyphs[ny, nx])
            if nh.glyph_is_monster(g) or nh.glyph_is_invisible(g) or self.is_boulder(obs, nx, ny):
                break
            c = A.cmap_at(glyphs, nx, ny)
            if c in A.CLOSED_DOORS or c in TRAPS or (depth, nx, ny) in self.trap_mem:
                break
            if dx and dy and (self.blocks_diag(glyphs, depth, cx, cy) or self.blocks_diag(glyphs, depth, nx, ny)):
                break
            out.append((nx, ny))
            cx, cy = nx, ny
        return out

    def pull_free(self):
        """Rev 23: pull diagonally out of a bear trap (a diagonal try always counts down; a straight one 1 in 5)."""
        game = self.game
        bl = game.obs["blstats"]
        x, y, depth, t0 = int(bl[0]), int(bl[1]), int(bl[12]), int(bl[20])
        glyphs = game.obs["glyphs"]
        H, W = glyphs.shape
        free = [(d, k) for d, (dx, dy, k) in A.DIRS.items() if dx and dy and 0 < x + dx < W - 1 and 0 < y + dy < H
                and not nh.glyph_is_monster(int(glyphs[y + dy, x + dx]))
                and not nh.glyph_is_invisible(int(glyphs[y + dy, x + dx]))]
        if not free:
            return "(a monster stands on every diagonal: fight it, or pull with a straight move_ step)"
        free.sort(key=lambda dk: not self.passable_at(glyphs, x + A.DIRS[dk[0]][0], y + A.DIRS[dk[0]][1]))
        key = free[0][1]
        watch = Watch(self)
        msgs, why, out = [], None, False
        for _ in range(12):
            game.press(key)
            ok, m = self.settle()
            msgs += m
            b = game.obs["blstats"]
            joined = " ".join(m)
            if game.done or not ok:
                break
            if (int(b[0]), int(b[1])) != (x, y) or re.search(r"wriggle free|You (finally )?(pull|escape|free)", joined):
                out = True
                break
            why = watch.check([t for t in m if not re.search(r"bear trap|You are caught|cannot pull", t)])
            if why:
                break
        if out:
            self.bear_at = None
        return (("(free of the bear trap" if out else "(still caught") + f" after {int(game.obs['blstats'][20]) - t0} "
                "turns" + (f"; stopped: {why}" if why else "") + ") " + " | ".join(msgs[-3:])).strip()

    def push(self, d):
        """Rev 23: push the boulder next to you along a line until it sticks, something happens or 20 squares."""
        game = self.game
        dx, dy, key = A.DIRS[d]
        watch = Watch(self)
        msgs, why, n = [], None, 0
        while n < 20:
            b = game.obs["blstats"]
            x, y, depth = int(b[0]), int(b[1]), int(b[12])
            if not self.is_boulder(game.obs, x + dx, y + dy):
                why = "the boulder is gone from in front of you (it fell into a pit or water, or filled a hole)" if n \
                    else "no boulder there"
                break
            game.press(key)
            ok, m = self.settle()
            msgs += m
            b2 = game.obs["blstats"]
            if game.done or not ok:
                break
            if (int(b2[0]), int(b2[1])) == (x, y):
                if any(re.search(r"in vain|won't roll|Perhaps that's why|You try to move the boulder|stuck", t)
                       for t in m):
                    self.blocked.add((depth, x + dx, y + dy))
                    if self.rev >= 46:
                        self.stuck.setdefault((depth, x + dx, y + dy), {})[d] = self.tracker.step
                why = "it won't move any farther (another boulder, a wall or a monster is behind it)"
                break
            n += 1
            why = watch.check([t for t in m if not re.search(r"boulder|With great effort", t)])
            if why:
                break
        return (f"(pushed the boulder {n} square(s) {d}" + (f"; stopped: {why}" if why else "") + ") "
                + " | ".join(msgs[-3:])).strip()

    def rev29_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 29 (from opus-g100): levitation over water, digging where it can't work."""
        self.tracker.ate29 = True
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        if A.cmap_at(obs["glyphs"], x, y) in WET or self.tracker.under_me.get((depth, x, y)) in WET:
            gone = [k for k in acts if re.match(r"(remove|take_off)_\w$", k) and "levitation" in acts[k]]
            for k in gone:
                del acts[k]
            if gone:
                self.why.append("taking off the levitation item: you are over water or lava and would fall in")
        if "dig_down" in acts and (self.castle_here(obs) or depth in self.hard_floor):
            del acts["dig_down"]
            self.why.append("dig_down: " + ("this is the Castle: its floor can't be dug through - the way down is a "
                                            "trap door inside the Castle" if self.castle_here(obs) else
                                            "the game said the floor here is too hard to dig in"))
        return acts

    def rev27_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 27 (from opus-g98): engraving odds, welded weapons, the Mines stairs, the fountain's snakes."""
        bl = obs["blstats"]
        depth, cond = int(bl[12]), int(bl[25])
        self.tracker.ate27 = True
        if "engrave_elbereth" in acts:
            # NetHack's engrave.c: each letter is spoiled 1 time in 25 in dust, 1 in 11 blind, 1 in 7 confused, 1 in 4
            # stunned, 1 in 2 hallucinating (the text said "1 in 4 misspelled" whatever your state: 26 tries failed)
            if cond & nh.BL_MASK_HALLU:
                del acts["engrave_elbereth"]
                self.why.append("engrave_elbereth: hallucinating, every other letter comes out wrong - it practically "
                                "never works")
            else:
                odds = ("STUNNED: it comes out right only about 1 time in 14" if cond & nh.BL_MASK_STUN else
                        "CONFUSED: it comes out right only about 1 time in 5" if cond & nh.BL_MASK_CONF else
                        "BLIND: it comes out right about 1 time in 3" if cond & nh.BL_MASK_BLIND else None)
                if odds:
                    acts["engrave_elbereth"] = re.sub(r"; about 1 dust engraving in 4 comes out misspelled[^;]*", "",
                                                      acts["engrave_elbereth"]) + f"; you are {odds}, a turn each try"
        welded = next((t for _, oc, t in inv if "weapon in hand" in t and re.search(r"(?<!un)cursed", t)), None)
        if welded:
            gone = [k for k in acts if k.startswith("wield_")]
            for k in gone:
                del acts[k]
            if gone:
                self.why.append(f"wield_: {welded} is cursed and welded to your hand - nothing else can be wielded "
                                "until it is uncursed (a safe prayer, holy water, remove curse)")
        if "descend" in acts and int(bl[23]) == 0 and 2 <= depth <= 4:
            main = self.tracker.down_stairs.get(depth)
            dest = str(self.tracker.stair_dest.get((0, depth), {}).get(main, "")).upper()
            if "MINES" in dest:
                acts["descend"] += " - THESE STAIRS LEAD TO THE GNOMISH MINES, not the main dungeon"
            elif not dest and len(self.tracker.all_down.get(depth, ())) < 2:
                acts["descend"] += (" - on Dlvl 2-4 one downstairs leads to the Gnomish Mines and it is not known "
                                    "yet which these are: an irregular cave below means the Mines")
        if "dip_for_excalibur" in acts and not self.poison_res(obs):
            acts["dip_for_excalibur"] += (" THREE GAMES DIED TO THE SNAKES: their bite is poisonous, and about 1 "
                                          "poisoning in 30 kills outright at any HP. If they come, do not stand and "
                                          "trade blows in the open: go to a corridor or doorway so one at a time "
                                          "reaches you, or leave by stairs if they are near")
        return acts

    def rev26_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 26 (from opus-g97): Medusa above the Castle, pits, old marks, carrots, traps under a step."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        cond, glyphs = int(bl[25]), obs["glyphs"]
        castle = self.castle_here(obs)
        if castle and self.medusa_depth is None and self.rev < 29:
            self.medusa_depth = depth - 1
        # rev 29: up to three ordinary levels can lie between Medusa and the Castle (opus-g100: Medusa on 27, the
        # Castle on 29; Dlvl 28 was called Medusa's and explored blindfolded for 150 moves). The stairs are withheld
        # only when the level above is Medusa's or has never been seen.
        above_ok = self.rev >= 29 and self.medusa_depth != depth - 1 and self.tracker.level_steps.get(depth - 1, 0) > 0
        # rev 31 (opus-g101): a level above that was only passed through says nothing; Medusa must have been SEEN on
        # another level before these stairs are offered (the game climbed at 22 HP with no warning and was stoned)
        unsure = self.rev >= 31 and self.medusa_depth is None
        above_ok = above_ok and not unsure
        if self.rev >= 32:
            # rev 32 (opus-g105: Medusa bypassed by digging, so never "seen"; the stairs to an ordinary Dlvl 24 were
            # refused for five legs). Medusa's level is told by its water: the arrival island is ringed by it.
            if not castle:
                w = int(np.isin(glyphs - nh.GLYPH_CMAP_OFF, WET).sum())
                self.wet_seen[depth] = max(w, self.wet_seen.get(depth, 0))
            visited = depth - 1 in self.wet_seen  # (seen under this rule: a game switched to it mid-way has no count)
            hers = self.medusa_depth == depth - 1 or self.wet_seen.get(depth - 1, 0) >= MEDUSA_WET
            unsure = not visited
            above_ok = self.medusa_dead or (visited and not hers)
        if castle and "go_up_stairs" in acts and not above_ok and not cond & nh.BL_MASK_BLIND and not any(
                REFLECTS.search(t) for _, _, t in inv):
            del acts["go_up_stairs"]
            self.why.append((f"go_up_stairs: Medusa has not been seen on any level, so Dlvl {depth - 1} above is most "
                             "likely HERS (passing through it does not rule her out), and then " if unsure else
                             "go_up_stairs: ") + f"the Castle's upstairs come out on MEDUSA'S ISLAND (Dlvl {depth - 1}), next "
                            "to her: her gaze turns you to stone the moment you arrive (a game ended that way at full "
                            "HP). Only blindfolded (put on a blindfold or towel first) or with reflection worn is it "
                            "survivable")
        # climbing out of a pit toward a chosen side
        if "climb_out" in acts:
            del acts["climb_out"]
            for d, (dx, dy, _) in A.DIRS.items():
                if not (dx and dy) and self.passable_at(glyphs, x + dx, y + dy) and not nh.glyph_is_monster(
                        int(glyphs[y + dy, x + dx])):
                    acts[f"climb_out_{d}"] = (f"keep climbing {d} until you are out of the pit (about 5 turns; a "
                                              "single move_ is one try); stops if you are hurt or a monster comes "
                                              "next to you")
        # steps onto known traps, and into old marks
        for d, (dx, dy, _) in A.DIRS.items():
            k = f"move_{d}"
            if k not in acts:
                continue
            tx, ty = x + dx, y + dy
            if self.stale_mark(tx, ty):
                acts[k] += (" - an old unseen-monster mark (I) is there: the step strikes at it first, and an empty "
                            "square is then free again")
            elif A.cmap_at(glyphs, tx, ty) in TRAPS or (depth, tx, ty) in self.trap_mem:
                name = self.trap_names.get((depth, tx, ty))
                if not name:
                    try:
                        name = bytes(obs["screen_descriptions"][ty, tx]).decode("latin1").rstrip("\x00").strip()
                    except Exception:
                        name = ""
                acts[k] += f" - ONTO A KNOWN TRAP ({name or 'see KNOWN TRAPS'})"
        # no engraving on an altar or fountain the items hide
        if "engrave_elbereth" in acts and self.feat_mem.get((depth, x, y)) in ("altar", "fountain"):
            del acts["engrave_elbereth"]
            self.why.append("engrave_elbereth: you can't engrave on a fountain or an altar - it works on a plain "
                            "floor square next to it")
        for l, oc, t in inv:
            if oc == nh.FOOD_CLASS and re.search(r"\bcarrots?\b", t) and cond & nh.BL_MASK_BLIND \
                    and f"eat_{l}" not in acts and not adjacent:
                acts[f"eat_{l}"] = f"eat {l} - {t}: a carrot CURES BLINDNESS at once"
            if oc == nh.SCROLL_CLASS and re.search(r"scrolls? of teleportation", t) and f"read_{l}" not in acts \
                    and cond & nh.BL_MASK_CONF and not cond & (nh.BL_MASK_STUN | nh.BL_MASK_BLIND):
                acts[f"read_{l}"] = (f"read {l} - {t} WHILE CONFUSED: a LEVEL teleport to a random level of this "
                                     "dungeon, above or below (it works even where ordinary teleporting does not, "
                                     "such as the Castle); you can't choose the level")
        # an unknown wand may be opening: let it be tried on the drawbridge
        if castle:
            for l, oc, t in inv:
                if oc == nh.WAND_CLASS and unidentified(t, "wand") and "(0:0)" not in t \
                        and not (l, t) in getattr(self, "empty_wands", ()):
                    for d, (dx, dy, _) in A.DIRS.items():
                        if f"zap_{l}_{d}" in acts:
                            continue
                        for i in range(1, 9):
                            cx, cy = x + dx * i, y + dy * i
                            if not (0 <= cy < glyphs.shape[0] and 0 <= cx < glyphs.shape[1]):
                                break
                            c = A.cmap_at(glyphs, cx, cy)
                            if self.rev >= 46 and self.is_boulder(obs, cx, cy):
                                break
                            if c in (37, 38):
                                acts[f"zap_{l}_{d}"] = (f"zap {l} - {t} {d} at the raised drawbridge: if it is "
                                                        "opening the bridge comes down; striking would destroy it")
                                break
                            if c in A.IMPASSABLE - {32, 34, 41} or nh.glyph_is_monster(int(glyphs[cy, cx])):
                                break
        if int(bl[21]) < HUNGRY and any(oc == nh.FOOD_CLASS for _, oc, _ in inv) \
                and not any(k.startswith("eat_") for k in acts):
            self.why.append("eat_ from the pack: offered once you are Hungry (and a carrot while blind)")
        return acts

    def rev25_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 25 (from opus-g96): identify in one move, pits, the Castle drawbridge, stun, squeezes, cloaks."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        cond, glyphs = int(bl[25]), obs["glyphs"]
        if cond & nh.BL_MASK_STUN:
            gone = [k for k in acts if re.match(r"(fight_|approach_|throw_|zap_\w_(at_M|north|south|east|west))", k)]
            for k in gone:
                del acts[k]
            if gone:
                self.why.append("fight_, approach_, throw_, zap_: you are STUNNED - every step, blow and aim goes in a "
                                "random direction (a fight_ walked a square away); wait it out (wait_turn), apply a "
                                "unicorn horn, or use what needs no aim (Elbereth, prayer, potions)")
        # a cloak covers the body armor
        cloak = any(oc == nh.ARMOR_CLASS and "(being worn)" in t and armor_slot(t, self.rev) == "cloak" for _, oc, t in inv)
        for l, oc, t in inv:
            if cloak and oc == nh.ARMOR_CLASS and "(being worn)" in t and armor_slot(t, self.rev) == "body armor" \
                    and f"take_off_{l}" in acts:
                del acts[f"take_off_{l}"]
                self.why.append(f"take_off_{l}: your cloak is worn over it - take the cloak off first")
        # the pack was too heavy for a diagonal gap: say so, let everything be dropped, and try again once lighter
        if self.heavy_squeeze:
            self.why.append("diagonal steps through tight gaps (between two wall corners or boulders): the game said "
                            "\"You are carrying too much to get through\" - only a pack of 600 weight or less "
                            "squeezes through. Drop heavy things (a pick-axe 100, a mattock 120, body armor, spare "
                            "weapons, iron) or find another way; the gap is tried again once you have dropped something")
            for l, oc, t in inv:
                if l != "$" and f"drop_{l}" not in acts and not re.search(r"being worn|weapon in hand| hand\)", t) \
                        and "cursed" not in t.replace("uncursed", ""):
                    acts[f"drop_{l}"] = f"drop {l} - {t} (to lighten the pack)"
        if self.in_pit and not adjacent and not cond & nh.BL_MASK_LEV:
            acts["climb_out"] = ("keep climbing until you are out of the pit (about 5 turns; each single move_ is one "
                                 "try); stops if you are hurt or a monster comes next to you")
        if "kick_door" in acts and depth in getattr(self, "shut_shop", ()):
            acts["kick_door"] += (" - WARNING: a shop on this level is shut (\"Closed for inventory\"): never kick "
                                  "THAT door in, its shopkeeper turns hostile")
        # one-move identify
        ident = next((l for l, oc, t in inv if oc == nh.SCROLL_CLASS and re.search(r"scrolls? of identify", t)), None)
        if ident and f"read_{ident}" in acts:
            rank = {nh.WAND_CLASS: 0, nh.RING_CLASS: 1, nh.AMULET_CLASS: 2, nh.POTION_CLASS: 3, nh.SCROLL_CLASS: 4,
                    nh.SPBOOK_CLASS: 5, nh.GEM_CLASS: 6, nh.ARMOR_CLASS: 7}
            kinds = {nh.WAND_CLASS: "wand", nh.RING_CLASS: "ring", nh.AMULET_CLASS: "amulet", nh.POTION_CLASS: "potion",
                     nh.SCROLL_CLASS: "scroll", nh.SPBOOK_CLASS: "spellbook"}
            cands = []
            for l, oc, t in inv:
                if oc in kinds and unidentified(t, kinds[oc]) and not re.search(
                        r"versus poison|unlabeled|\bwater\b|Book of the Dead|papyrus", t):
                    cands.append((rank[oc], l, t))
                elif oc == nh.GEM_CLASS and re.search(r"\bgems?\b|gray stone", t):
                    cands.append((rank[oc], l, t))
                elif oc == nh.ARMOR_CLASS and "(being worn)" not in t and not re.search(r"[+-]\d", t):
                    cands.append((rank[oc], l, t))
            for _, l, t in sorted(cands)[:10]:
                acts[f"identify_{l}"] = (f"read {ident} (identify) and choose {l} - {t}, in one move (if the scroll "
                                         "identifies more than one thing the game asks again)")
        # the Castle drawbridge
        if self.castle_here(obs):
            for l, oc, t in inv:
                if oc == nh.WAND_CLASS and re.search(r"wand of (opening|striking)", t) and "(0:0)" not in t:
                    for d, (dx, dy, _) in A.DIRS.items():
                        if f"zap_{l}_{d}" in acts:
                            continue
                        for i in range(1, 9):
                            cx, cy = x + dx * i, y + dy * i
                            if not (0 <= cy < glyphs.shape[0] and 0 <= cx < glyphs.shape[1]):
                                break
                            c = A.cmap_at(glyphs, cx, cy)
                            if self.rev >= 46 and self.is_boulder(obs, cx, cy):
                                break  # fable-g113: a boulder in the line takes the zap
                            if c in (37, 38):
                                acts[f"zap_{l}_{d}"] = (
                                    f"zap {l} - {t} {d} at the raised drawbridge " + (
                                        "to lower it" if "opening" in t else
                                        "- striking DESTROYS the bridge (you can still cross only by other means: "
                                        "prefer a wand of opening)"))
                                break
                            if c in A.IMPASSABLE - {32, 34, 41} or nh.glyph_is_monster(int(glyphs[cy, cx])):
                                break
        return acts

    def castle_here(self, obs):
        """Rev 25: a drawbridge is in view or remembered on this level (the Castle; Medusa's has none)."""
        depth = int(obs["blstats"][12])
        seen = getattr(self, "castle_lv", set())
        self.castle_lv = seen
        if depth not in seen and depth >= 25 and int(obs["blstats"][23]) == 0:
            gl = obs["glyphs"]
            cm = gl - nh.GLYPH_CMAP_OFF
            if ((cm >= 35) & (cm <= 38)).any():
                seen.add(depth)
        return depth in seen

    def climb_out(self, want=None):
        """Rev 25: keep stepping until out of the pit (rev 26: toward a chosen side)."""
        game = self.game
        bl = game.obs["blstats"]
        x, y, hp0 = int(bl[0]), int(bl[1]), int(bl[10])
        glyphs = game.obs["glyphs"]
        d = next((k for dx, dy, k in A.DIRS.values() if not (dx and dy) and self.passable_at(glyphs, x + dx, y + dy)
                  and not nh.glyph_is_monster(int(glyphs[y + dy, x + dx]))), None) or next(
            (k for dx, dy, k in A.DIRS.values() if self.passable_at(glyphs, x + dx, y + dy)
             and not nh.glyph_is_monster(int(glyphs[y + dy, x + dx]))), None)
        if want:
            d = A.DIRS[want][2]
        if d is None:
            return "(no free square to climb out to)"
        msgs, why = [], None
        for n in range(1, 11):
            game.press(d)
            ok, m = self.settle()
            msgs += m
            bl = game.obs["blstats"]
            if not ok or game.done:
                break
            if (int(bl[0]), int(bl[1])) != (x, y):
                self.in_pit = False
                return f"(out of the pit after {n} turn(s)) " + " | ".join(msgs[-3:])
            if int(bl[10]) < hp0:
                why = "you were hurt"
                break
            if any(m_["dist"] == 1 and m_["status"] == "hostile" for m_ in self.scan_monsters(game.obs)):
                why = "a monster is next to you"
                break
        return "(still in the pit) " + " | ".join(msgs[-3:]) + (f" (stopped: {why})" if why else "")

    def identify(self, letter):
        """Rev 25: read the identify scroll and tick one item in the menu that follows."""
        game = self.game
        inv = self.inventory_items(game.obs)
        scroll = next(l for l, oc, t in inv if oc == nh.SCROLL_CLASS and re.search(r"scrolls? of identify", t))
        game.press("r")
        game.press(scroll)
        picked = False
        for _ in range(12):
            screen = A.screen_text(game.obs)
            if "--More--" in screen and "What would you like to identify" not in screen and not re.search(
                    r"\(\d+ of \d+\)|\(end\)", screen):
                game.press("\r")
                continue
            if not re.search(r"What would you like to identify|\(\d+ of \d+\)|\(end\)", screen):
                break
            if re.search(rf"(?m)^\s*{re.escape(letter)} [-+#] ", screen) or re.search(
                    rf"\s{re.escape(letter)} [-+#] ", screen):
                game.press(letter)
                game.press("\r")
                picked = True
                break
            page = re.search(r"\((\d+) of (\d+)\)", screen)
            if page and page.group(1) != page.group(2):
                game.press(">")
                continue
            game.press("\x1b")
            break
        ok, m = self.settle()
        return " | ".join(m) or ("(identified)" if picked else "(the scroll did not ask what to identify)")

    def rev24_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 24 (from opus-g95): the magic marker, a pick-axe at a shop door, blank scrolls, cockatrice piles."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        gloves = any(oc == nh.ARMOR_CLASS and "being worn" in t and armor_slot(t, self.rev) == "gloves" for _, oc, t in inv)
        if "pick_up_all" in acts and not gloves and any(re.search(r"(cockatrice|chickatrice) corpse", t) for t in self.here):
            del acts["pick_up_all"]
            acts.pop("pick_up_food", None)
            self.why.append("pick_up_all: a cockatrice corpse lies here and you wear no gloves - touching it turns "
                            "you to stone; take the other things one at a time (pick_up_N)")
        for l, oc, t in inv:
            if oc == nh.SCROLL_CLASS and "unlabeled" in t and f"read_{l}" in acts:
                del acts[f"read_{l}"]  # an unlabeled scroll is blank paper: reading it does nothing
            if (oc == nh.TOOL_CLASS and any(k in t for k in DIGGERS) or "mattock" in t) and f"drop_{l}" not in acts \
                    and (self.tracker.shops.get(depth) or any(m["name"] == "shopkeeper" for m in self.mons)) \
                    and "cursed" not in t.replace("uncursed", ""):
                acts[f"drop_{l}"] = (f"drop {l} - {t} (a shopkeeper lets nobody in with a pick-axe: leave it outside "
                                     "the shop door, a few squares off, and pick it up afterwards)")
        marker = next((l for l, oc, t in inv if oc == nh.TOOL_CLASS and "magic marker" in t), None)
        if marker and f"apply_{marker}" in acts:
            del acts[f"apply_{marker}"]  # the plain apply answered "write on what?" with the wrong thing every time
            blank = next((l for l, oc, t in inv if oc == nh.SCROLL_CLASS and re.search(r"unlabeled|blank paper", t)
                          and "cursed" not in t.replace("uncursed", "")), None)
            cond = int(bl[25])
            if not blank:
                self.why.append("write_: the magic marker needs a blank (unlabeled) scroll to write on - none in the pack")
            elif cond & (nh.BL_MASK_BLIND | nh.BL_MASK_CONF | nh.BL_MASK_STUN | nh.BL_MASK_HALLU) or adjacent \
                    or self.nohands():
                self.why.append("write_: not while blind, confused or with a monster next to you")
            else:
                known = self.known_scrolls()
                for name, ink, what in WRITABLE:
                    if name in known:
                        acts[f"write_{name.replace(' ', '_')}"] = (
                            f"write a scroll of {name} on a blank scroll with the magic marker ({what}; uses "
                            f"{ink // 2}-{ink - 1} of the marker's ink, and fails with the scroll wasted if the ink "
                            "runs out)")
                rest = [n for n, _, _ in WRITABLE if n not in known]
                if rest:
                    self.why.append("write_: the marker writes surely only scroll types you have identified (so far: "
                                    + (", ".join(sorted(known & {n for n, _, _ in WRITABLE})) or "none of the useful ones")
                                    + "); not yet: " + ", ".join(rest))
        return acts

    def known_spells(self):
        """Rev 30: the spells the character knows, from the game's + menu (no game time): (letter, name, level,
        fail %) each. Asked again when the inventory changes (armor changes the fail rate) and every 25 moves."""
        game = self.game
        key = (bytes(game.obs["inv_strs"].tobytes()), self.tracker.step // 25, getattr(self, "spell_news", 0))
        cached = getattr(self, "_known_spells", None)
        if cached and cached[0] == key:
            return cached[1]
        out = []
        game.press("+")
        screen = A.screen_text(game.obs)
        if "Currently known spells" in screen:
            for mm in re.finditer(r"(?m)\b([a-zA-Z]) - ([a-z ]+?)\s+(\d)\s+[a-z]+\s+(\d+)%", screen):
                out.append((mm.group(1), mm.group(2).strip(), int(mm.group(3)), int(mm.group(4))))
        for _ in range(3):
            if re.search(r"Currently known spells|\(end\)|--More--|\(\d+ of \d+\)", A.screen_text(game.obs)):
                game.press("\x1b")
        self._known_spells = (key, out)
        return out

    def cast(self, name, key):
        """Rev 30: cast a known spell; key is the direction key, "." for yourself, or None for no direction."""
        game = self.game
        spell = next((sp for sp in self.known_spells() if sp[1] == name), None)
        if spell is None:
            return f"(you don't know {name})", None
        pw0 = int(game.obs["blstats"][14])
        game.press("Z")
        game.press(spell[0])
        if "direction" in A.screen_text(game.obs).splitlines()[0].lower():
            game.press(key or ".")
        ok, msgs = self.settle()
        if ok:
            msgs += self.clear_display()
        used = pw0 - int(game.obs["blstats"][14]) if not game.done else 0
        failed = any(re.search(r"You fail to cast the spell correctly", t) for t in msgs)
        tail = ("(THE CAST FAILED: half the Pw is spent and nothing happens - try again)" if failed else
                f"(cast: {used} Pw used" + ("" if any(t.strip() for t in msgs) else "; no visible effect") + ")")
        return " | ".join(msgs + [tail]), None

    def fix_choice(self, obs, acts, inv):
        """Rev 34: (trouble, action) - the best remedy among the actions offered now for the worst trouble you have,
        or None. It only ever names an action that is already offered, so every other rule still applies."""
        bl = obs["blstats"]
        hp, maxhp, cond, xl = int(bl[10]), int(bl[11]), int(bl[25]), int(bl[18])
        ok = lambda t: not (" cursed" in t and "uncursed" not in t)
        first = lambda names: next((n for n in names if n in acts), None)
        horn = [f"apply_{l}" for l, _, t in inv if "unicorn horn" in t and ok(t)]
        pots = {k: [f"quaff_{l}" for l, oc, t in inv if oc == nh.POTION_CLASS and ok(t)
                    and re.search(rf"potions? of {k}\b", t)] for k in ("full healing", "extra healing", "healing")}
        pray = ["pray"] if "pray" in acts and not re.search(r"PROBABLY FAIL|A GAMBLE", acts["pray"]) else []
        if cond & nh.BL_MASK_STONE:
            eat = [f"eat_{l}" for l, _, t in inv if re.search(r"\b(lizard|acid blob) corpses?\b", t)]
            return ("turning to stone", first(eat + pray)) if first(eat + pray) else None
        if cond & nh.BL_MASK_SLIME:
            return ("turning into green slime", pray[0]) if pray else None
        if cond & (nh.BL_MASK_FOODPOIS | nh.BL_MASK_TERMILL):
            a = first(horn + pray + pots["full healing"] + pots["extra healing"])
            return ("deadly illness", a) if a else None
        if hp * 3 < maxhp:
            spells = [k for k in ("cast_extra_healing", "cast_healing") if k in acts]
            low = low_hp(hp, maxhp, xl, self.rev)
            a = first(pots["full healing"] + pots["extra healing"] + pots["healing"] + spells + (pray if low else []))
            return (f"low HP ({hp}/{maxhp})", a) if a else None
        if self.rev >= 37 and int(bl[21]) >= WEAK and pray:
            return ("being weak from hunger", pray[0])  # rev 37: prayer fixes it (opus-g414 starved beside it)
        bad = [n for bit, n in ((nh.BL_MASK_STUN, "stunned"), (nh.BL_MASK_CONF, "confused"),
                                (nh.BL_MASK_BLIND, "blind"), (nh.BL_MASK_HALLU, "hallucinating")) if cond & bit]
        if self.rev >= 36 and "blind" in bad:
            # rev 36: blind only because a blindfold or towel is tied on - the cure is taking it off (opus-g414)
            off = [f"remove_{l}" for l, _, t in inv if re.search(r"\b(towel|blindfold)\b.*being worn", t)]
            if off and self.rev >= 37:
                # rev 37: a worn blindfold is deliberate (opus-g414 wore one against Medusa and fix_trouble took
                # it off with her in view, ignoring the hunger): it is not a trouble at all
                bad.remove("blind")
                if not bad:
                    return None
                a = first(horn)
                return ("being " + " and ".join(bad), a) if a else None
            if off:
                if bad == ["blind"]:
                    return ("being blind (your own blindfold)", first(off)) if first(off) else None
                bad.remove("blind")
                a = first(horn)
                return ("being " + " and ".join(bad), a) if a else None
        if bad:
            a = first(horn + (["cast_cure_blindness"] if cond & nh.BL_MASK_BLIND else []))
            return ("being " + " and ".join(bad), a) if a else None
        return None

    def wish_text(self):
        """What a wish prompt is answered with. Rev 38: the first thing on the experts' list that you do not have
        yet (opus-g109 wished for the gray dragon scale mail it was already wearing): magic resistance,
        reflection, speed boots, life saving, then scrolls of charging."""
        if self.rev < 38:
            return FIXED_WISH
        have = " | ".join(t for _, _, t in self.inventory_items(self.game.obs)).lower()
        amulet_worn = re.search(r"amulet[^|]*being worn", have)
        if self.rev >= 39:
            # rev 39: remember what was wished for - the wished amulet of reflection arrives unidentified ("a
            # spherical amulet"), so opus-g109's next wish asked for it again
            self.wished = getattr(self, "wished", [])
            for need, text in ((r"gray dragon scale|cloak of magic resistance", FIXED_WISH),
                               (r"reflection|silver dragon scale", "blessed amulet of reflection"),
                               (r"speed boots", "blessed +2 speed boots"),
                               (r"life saving", "blessed amulet of life saving")):
                if text not in self.wished and not re.search(need, have):
                    self.wished.append(text)
                    return text
            return "2 blessed scrolls of charging"
        for need, text in (
                (r"gray dragon scale|cloak of magic resistance", FIXED_WISH),
                (r"reflection|silver dragon scale", "blessed amulet of reflection"),
                (r"speed boots", "blessed +2 speed boots"),
                (r"life saving", None if amulet_worn else "blessed amulet of life saving"),
                (r"$^", "2 blessed scrolls of charging")):
            if text and not re.search(need, have):
                return text
        return "2 blessed scrolls of charging"

    STALL_MOVES = 150

    def endgame_lines(self, obs, depth, xl):
        """Rev 47: in Gehennom, name the invocation items still missing and where each one is, and warn when the
        character has stayed on one level a long time. fable-g147 dug to Dlvl 48 (the bottom) by move 3,280 and then
        held an Elbereth square for about 4,300 moves, judging that nothing more could be done without the items."""
        step = self.tracker.step
        if not self.level_since or self.level_since[0] != depth:
            self.level_since = (depth, step)
        names = " ".join(t.lower() for _, _, t in self.inventory_items(obs))
        have = {"bell": bool(re.search(r"\bsilver bell\b|bell of opening", names)),
                "candelabrum": "candelabrum" in names,
                "book": bool(re.search(r"papyrus spellbook|book of the dead", names))}
        gehennom = [d for d, b in self.tracker.level_branch.items() if b == 1]
        top = min(gehennom) if gehennom else depth
        where = {
            "bell": "the BELL OF OPENING (silver bell) from Lord Surtur at the end of your QUEST: back UP to the "
                    "magic portal on Dlvl 11-16; the leader admits you at XL 14 or more" + (
                        f" (you are XL {xl}: you qualify)" if xl >= 14 else f" (you are XL {xl}: not yet)"),
            "candelabrum": f"the CANDELABRUM from Vlad the Impaler: a second UP staircase on a Gehennom level about "
                           f"Dlvl {top + 8}-{top + 12} leads to Vlad's Tower; bring 7 candles",
            "book": "the BOOK OF THE DEAD (papyrus spellbook) from the Wizard of Yendor: his tower fills the middle of "
                    "three Gehennom levels above the bottom, entered by a magic portal on the 'fake tower' level "
                    "below them"}
        missing = [k for k in ("bell", "candelabrum", "book") if not have[k]]
        out = []
        if missing:
            out.append("ENDGAME: nothing lies below the bottom level of Gehennom until you perform the invocation, "
                       "which needs all three items. Still missing: " + "; ".join(where[k] for k in missing) + ".")
        else:
            out.append("ENDGAME: you carry the Bell, the Candelabrum and the Book: on the very bottom level find the "
                       "VIBRATING SQUARE ('strange vibration under your feet'), stand on it, light the candelabrum "
                       "(7 candles attached), apply the Bell, then read the Book.")
        stay = step - self.level_since[1]
        if missing and stay >= self.STALL_MOVES:
            out.append(f"NO PROGRESS: you have been on Dlvl {depth} for {stay} moves. Waiting gains nothing - "
                       "monsters keep coming and the game never ends that way. Head for the nearest missing item "
                       "(find this level's UP stairs) instead of holding a square.")
        return out

    def under_strength(self, depth, hpmax, xl, ac):
        """Rev 39: a line for a character well below what expert human Valkyries have at this depth (medians from
        the NAO top-10 recordings). opus-g109 reached the Castle on turn 9,300 with 87 HP at XL 11 and died there;
        the experts arrive around turn 19,000 with 128 HP at XL 13."""
        if self.rev >= 45 and depth < 10:
            # rev 45: Dlvl 5-9 as well. Nine of ten Haiku games died on Dlvl 6-12 at XL 3-8, and the fine-tuned
            # Qwen dies the same way. Floors sit between the experts' 10th and 25th percentile on first arrival.
            row = SHALLOW_STRENGTH.get(depth)
            if not row or (hpmax >= row[0] and xl >= row[1]):
                return ""
            return (f"UNDER STRENGTH FOR DLVL {depth}: three in four expert human Valkyries arrive here with at "
                    f"least {row[2]} max HP and XL {row[3]} (AC {row[4]} or better); you have {hpmax} max HP, XL "
                    f"{xl}, AC {ac}. Ants, soldiers and dwarves here kill a character this weak in two or three "
                    "turns. Do not go deeper: explore this level fully, fight one monster at a time from the "
                    "stairs, and go back UP a level if the fights here cost more than half your HP")
        for at, hp_ref, xl_ref, ac_ref, hp_min, xl_min in ((25, 128, 13, -13, 110, 12), (20, 131, 13, -14, 100, 11),
                                                           (10, 107, 11, -10, 80, 9)):
            if depth >= at:
                if hpmax >= hp_min and xl >= xl_min:
                    return ""
                return (f"UNDER STRENGTH FOR DLVL {depth}: expert human Valkyries have about {hp_ref} max HP, XL "
                        f"{xl_ref} and AC {ac_ref} by Dlvl {at}; you have {hpmax} max HP, XL {xl}, AC {ac}. Most deep "
                        "deaths came from arriving early. Do not go deeper yet: fight on this level and the ones "
                        "above until you gain levels (each one adds max HP)")
        return ""

    def stuck_dir(self, depth, bx, by, d):
        """Is the square (a boulder that would not move, or solid rock) closed to a step or push in direction d?
        Rev 46 (fable-g113 spent 1,180 moves at the Castle moat with its one boulder flagged for good): a boulder
        is closed only in the direction that failed, and only for STUCK_MOVES moves."""
        k = (depth, bx, by)
        if k not in self.blocked:
            return False
        if self.rev < 46 or k not in self.stuck:
            return True
        return d in self.stuck[k] or "?" in self.stuck[k]

    def prune_stuck(self, obs):
        """Rev 46: forget a stuck boulder when it is gone from its square or its failed pushes are old."""
        depth, step = int(obs["blstats"][12]), self.tracker.step
        for k in [k for k in self.blocked if k[0] == depth]:
            if k not in self.stuck:
                if not self.is_boulder(obs, k[1], k[2]):
                    continue  # solid rock with an item drawn in it: stays closed
                self.stuck[k] = {"?": step}  # recorded before rev 46: direction unknown
            rec = self.stuck[k]
            for d in [d for d, at in rec.items() if step - at >= STUCK_MOVES]:
                del rec[d]
            if not rec or not self.is_boulder(obs, k[1], k[2]):
                self.stuck.pop(k, None)
                self.blocked.discard(k)

    def drawbridge_near(self, obs):
        """Rev 46: are you where the game answers a tune with clicks - within one square of a raised drawbridge's
        portcullis or of the moat square it spans?"""
        bl, glyphs = obs["blstats"], obs["glyphs"]
        x, y = int(bl[0]), int(bl[1])
        H, W = glyphs.shape
        for py in range(max(0, y - 2), min(H, y + 3)):
            for px in range(max(0, x - 2), min(W, x + 3)):
                c = A.cmap_at(glyphs, px, py)
                if c not in (37, 38):
                    continue
                if max(abs(px - x), abs(py - y)) <= 1:
                    return True
                sides = [(px - 1, py), (px + 1, py)] if c == 37 else [(px, py - 1), (px, py + 1)]
                wet = [(sx, sy) for sx, sy in sides if 0 <= sx < W and 0 <= sy < H and re.search(
                    r"water|moat|lava|ice", _txt(obs["screen_descriptions"][sy, sx]))]
                if any(max(abs(sx - x), abs(sy - y)) <= 1 for sx, sy in (wet or sides)):
                    return True
        return False

    def rev46_actions(self, obs, acts, inv, hostile):
        """Rev 46: the drawbridge passtune, worked out by the harness (a game of Mastermind: 5 notes of A-G)."""
        if not self.castle_here(obs):
            return acts
        glyphs = obs["glyphs"]
        cm = glyphs - nh.GLYPH_CMAP_OFF
        if not ((cm == 37) | (cm == 38)).any() or not self.drawbridge_near(obs):
            return acts
        depth = int(obs["blstats"][12])
        for l, oc, t in inv:
            if oc == nh.TOOL_CLASS and re.search(r"\b(flute|horn|harp|bugle)\b", t) \
                    and not re.search(r"horn of plenty|unicorn horn", t):
                hist = self.tune_hist.get(depth, [])
                acts[f"play_passtune_{l}"] = (
                    f"play the drawbridge passtune on {l} - {t}" + (
                        f" (it is {self.passtune}): the bridge comes down" if self.passtune else
                        f": try {len(hist) + 1} at working it out; the harness picks the 5 notes from the clicks so "
                        f"far ({len(self.tune_left(hist))} tunes still possible) - one move, repeat until the "
                        "bridge comes down. Playing notes this way does not rouse the soldiers"))
                break
        return acts

    @staticmethod
    def tune_clicks(guess, tune):
        """(gears, tumblers) exactly as NetHack 3.6 counts them (music.c)."""
        gears = tumblers = 0
        matched = [False] * 5
        for i in range(5):
            if guess[i] == tune[i]:
                gears += 1
                matched[i] = True
            else:
                for j in range(5):
                    if not matched[j] and guess[i] == tune[j] and guess[j] != tune[j]:
                        tumblers += 1
                        matched[j] = True
                        break
        return gears, tumblers

    def tune_left(self, hist):
        import itertools
        return [t for t in ("".join(c) for c in itertools.product("ABCDEFG", repeat=5))
                if all(self.tune_clicks(g, t) == (ge, tu) for g, ge, tu in hist)]

    def play_passtune(self, letter):
        game = self.game
        depth = int(game.obs["blstats"][12])
        hist = self.tune_hist.setdefault(depth, [])
        left = self.tune_left(hist)
        if not left:  # the clicks contradict each other (one was missed): start again
            hist.clear()
            left = self.tune_left(hist)
        guess = self.passtune or max(left, key=lambda t: (len(set(t)), [-ord(c) for c in t]))
        game.press("a")
        played = False
        for _ in range(6):
            top = A.screen_text(game.obs).splitlines()[0]
            if top.startswith("What do you want to"):
                game.press(letter)
            elif top.startswith("Improvise?"):
                game.press("n")
            elif top.startswith("Play the passtune"):
                game.press("y")
                played = True
                break
            elif top.startswith("What tune are you playing"):
                for ch in guess:
                    game.press(ch)
                game.press("\r")
                played = True
                break
            else:
                break
        ok, msgs = self.settle()
        text = " | ".join(msgs[-3:])
        if not played:
            return ("(no tune was played: the game did not ask for one - you can't pick notes while stunned, "
                    "confused or hallucinating, and not every horn is an instrument) " + text).strip()
        cm = game.obs["glyphs"] - nh.GLYPH_CMAP_OFF
        if any(re.search(r"drawbridge (?:coming|going) down", t) for t in msgs) or ((cm == 35) | (cm == 36)).any():
            self.passtune = guess
            return f"(played {guess}: THE DRAWBRIDGE IS DOWN - that is the passtune) " + text
        joined = " ".join(msgs)
        g = re.search(r"(\d+) gears? turn", joined)
        t = re.search(r"(\d+) tumblers? click", joined)
        ge, tu = int(g.group(1)) if g else 0, int(t.group(1)) if t else 0
        if self.passtune:
            return f"(played {guess}; the bridge did not come down) " + text
        hist.append((guess, ge, tu))
        return (f"(played {guess}: {ge} notes right and in place, {tu} right but out of place; "
                f"{len(self.tune_left(hist))} tunes still possible - play_passtune again) " + text).strip()

    def rev45_actions(self, obs, acts, inv, hostile):
        """Rev 45: a character that would be under strength one level down is not offered the stairs down while
        this level still has unexplored ground and nothing hostile is in view (so the stairs stay an escape)."""
        bl = obs["blstats"]
        depth = int(bl[12])
        if int(bl[23]) != 0 or self.poly:
            return acts
        weak = self.under_strength(depth + 1, int(bl[11]), int(bl[18]), int(bl[16]))
        if not weak:
            return acts
        m = re.search(r"you have (\d+ max HP, XL \d+)", weak)
        need = self.strength_floor(depth + 1)
        note = (f"you have {m.group(1) if m else 'too little HP'}; Dlvl {depth + 1} needs about {need[0]} max HP "
                f"and XL {need[1]}")
        hungry = int(bl[21]) >= 2  # Hungry or worse: food may only be found deeper
        for k in acts:
            if k == "dig_down" or re.fullmatch(r"zap_\w_down", k):
                acts[k] += f" - UNDER STRENGTH for the next level ({note}): only as an escape"
        more = any(re.fullmatch(r"explore_\d+", k) for k in acts)
        if more and not hostile and not hungry:
            gone = [k for k in ("descend", "go_down_stairs") if acts.pop(k, None)]
            if gone:
                self.why.append(f"{' / '.join(gone)}: UNDER STRENGTH for the next level ({note}) - explore the rest "
                                "of this level first; the stairs come back when it is explored, or as an escape "
                                "when a hostile is in view")
        else:
            for k in ("descend", "go_down_stairs"):
                if k in acts:
                    acts[k] += (f" - UNDER STRENGTH for the next level ({note}): go down only to escape, or when "
                                "nothing is left to fight or explore here")
        return acts

    def strength_floor(self, depth):
        """Rev 45: (max HP, XL) below which a character counts as under strength at this depth."""
        if depth < 10:
            return SHALLOW_STRENGTH.get(depth, (0, 0))[:2]
        return (110, 12) if depth >= 25 else (100, 11) if depth >= 20 else (80, 9)

    def rev39_actions(self, obs, acts, inv, hostile):
        """Rev 39: digging down below Medusa can land you in the Castle's maze (opus-g401, opus-g432 and opus-g109
        died there to a minotaur with no way out), and a minotaur next to you is not to be traded blows with."""
        bl = obs["blstats"]
        depth, hp, hpmax, ac = int(bl[12]), int(bl[10]), int(bl[11]), int(bl[16])
        if int(bl[23]) == 0 and depth >= (self.medusa_depth or 21):
            for k in acts:
                if k == "dig_down" or re.fullmatch(r"zap_\w_down", k):
                    acts[k] += (" - WARNING: this deep a hole can drop you into the CASTLE's maze at a random spot. "
                                "Nothing teleports and nothing digs on that level, and three characters died there "
                                "to a minotaur with no way back. The STAIRS arrive at the Castle's upstairs, which "
                                "you can retreat up: use them unless this is the only way to survive right now")
        for i, m in hostile:
            k = f"fight_M{i}"
            if m["name"] == "minotaur" and m["dist"] <= 1 and k in acts and not (ac <= -15 and hp >= 150):
                outs = [a for a in ("go_up_stairs", "go_down_stairs") if a in acts]
                if "pray" in acts and not re.search(r"PROBABLY FAIL", acts["pray"]):
                    outs.append("pray")
                outs += [a for a in acts if re.match(r"zap_\w_at_M%d$" % i, a) and re.search(
                    r"sleep|teleport|slow|cold|fire|lightning|striking|magic missile|death", acts[a])][:2]
                acts[k] += (f" - MINOTAUR: up to about 95 HP in one round against your {hp}. Five characters died "
                            "taking 'one more swing' at one. Experts melee it at AC -19 with 166 HP; you are not "
                            "there. Do NOT swing" + (": use " + ", ".join(outs) + " first" if outs else
                                                     " unless nothing else is offered"))
        return acts

    def rev36_actions(self, obs, acts, inv, hostile):
        """Rev 36 (from the revision 35 legs): opus-g440 and opus-g441 took the stairs with monsters adjacent and
        were followed; the stairs were described as an escape with no word about that."""
        near = [m["name"] for _, m in hostile if m["dist"] <= 1]
        for k in ("go_up_stairs", "go_down_stairs"):
            if near and k in acts:
                acts[k] += (f" - WARNING: a monster NEXT TO YOU ({', '.join(sorted(set(near))[:3])}) usually FOLLOWS "
                            "you on the stairs and arrives beside you (it can even land on the stairs, pushing you "
                            "off them): this escapes only the monsters that are NOT adjacent")
        return acts

    def rev35_actions(self, obs, acts, inv, hostile):
        """Rev 35 (from the revision 34 legs): opus-g428 drowned at full HP digging down beside Medusa's water,
        opus-g431 dug a hole with an Olog-hai adjacent and it followed, opus-g410 was offered pray in Gehennom.
        It runs before rev34_actions, so fix_trouble never names a prayer that was withheld here."""
        bl = obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        sd = obs["screen_descriptions"]
        H, W = obs["glyphs"].shape
        wet = next((m.group(1) for dx in range(-3, 4) for dy in (-1, 0, 1)  # the game's own range for flooding
                    if (dx or dy) and 0 <= x + dx < W and 0 <= y + dy < H
                    for m in [re.search(r"\b(water|moat|pool|lava)\b", _txt(sd[y + dy, x + dx]))] if m), None)
        digs = [k for k in acts if k == "dig_down" or re.fullmatch(r"zap_\w_down", k)]
        if wet and digs:
            for k in digs:
                del acts[k]
            self.why.append(f"dig_down / zap down: there is {wet} close to this square (within 3 east-west, 1 "
                            "north-south) - a hole dug here can fill with it and you fall in (drowning or burning); "
                            "dig further away from it")
        elif digs and any(m["dist"] <= 1 for _, m in hostile):
            for k in digs:
                acts[k] += (" - A HOSTILE MONSTER IS NEXT TO YOU: it FOLLOWS you down the hole and attacks as you "
                            "land, so this is NOT an escape from it")
        if int(bl[23]) == 1 and "pray" in acts:
            del acts["pray"]
            self.why.append("pray: you are in Gehennom, where prayer NEVER works (it only angers your god) - use "
                            "potions, spells, Elbereth or leave the fight")
        return acts

    def rev34_actions(self, obs, acts, inv, hostile):
        """Rev 34 (after comparing with CodeHack's skill library): three bundled actions a small model can pick by
        one name - goto_choke_point (walk to the square CROWDED names), fix_trouble (the best remedy offered now for
        the worst trouble) and altar_check (drop everything of unknown curse status on the altar, pick it up)."""
        bl = obs["blstats"]
        x, y, depth, cond = int(bl[0]), int(bl[1]), int(bl[12]), int(bl[25])
        self._choke = None
        self.crowd_text(obs)
        self.choke_goal = None
        if self._choke and not cond & (nh.BL_MASK_STUN | nh.BL_MASK_CONF):
            n, d, sx, sy, kind = self._choke
            self.choke_goal = (sx, sy)
            acts["goto_choke_point"] = (
                f"walk to the {kind} {A.offset_text(sx - x, sy - y)} ({d} step(s)) that only {n} side(s) can attack, "
                "and stop there to fight the crowd one or two at a time; the monsters get free hits on the way, and "
                "it stops early if your HP falls below a third")
        self.fix_target = None
        pick = self.fix_choice(obs, acts, inv)
        if pick:
            self.fix_target = pick[1]
            acts["fix_trouble"] = (f"use the best remedy you have for {pick[0]}: it does {pick[1]} ("
                                   + acts[pick[1]][:110] + ")")
        self.altar_letters = []
        under = self.tracker.under_me.get((depth, x, y))
        if under == 27 and not cond & (nh.BL_MASK_BLIND | nh.BL_MASK_HALLU) and not self.here \
                and not any(m["dist"] <= 6 for _, m in hostile):
            cand = [(l, t) for l, oc, t in inv if f"drop_{l}" in acts and oc != nh.COIN_CLASS
                    and not re.search(r"\b(uncursed|blessed|cursed)\b", t) and not re.search(r"(^| )[+-]\d+ ", t)
                    and not re.search(r"\(\d+:-?\d+\)|loadstone|gray stone", t)][:14]
            if len(cand) >= 2:
                self.altar_letters = [l for l, _ in cand]
                acts["altar_check"] = (f"drop the {len(cand)} items whose curse status you don't know on this altar "
                                       "and pick them all up again: a black flash marks a cursed item, an amber one "
                                       "a blessed item (" + ", ".join(l for l, _ in cand) + f"; takes about "
                                       f"{len(cand) + 1} turns)")
        return acts

    def bfs_clear(self, glyphs, start):
        """Rev 34: walking distances from start that never pass through a monster's square."""
        dist, _ = self.bfs(glyphs, start)
        from collections import deque
        out, q = {start: 0}, deque([start])
        while q:
            cx, cy = q.popleft()
            for dx, dy, _k in A.DIRS.values():
                p = (cx + dx, cy + dy)
                if p in out or p not in dist:
                    continue
                g = int(glyphs[p[1], p[0]])
                if nh.glyph_is_monster(g) or nh.glyph_is_invisible(g) or self.is_boulder(self.game.obs, *p):
                    continue
                if dx and dy and (A.cmap_at(glyphs, *p) in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY}
                                  or A.cmap_at(glyphs, cx, cy) in A.OPEN_DOORS | {A.DOORWAY}
                                  or self.tracker.under_me.get((int(self.game.obs["blstats"][12]), cx, cy))
                                  in A.OPEN_DOORS | {A.DOORWAY}):
                    continue
                out[p] = out[(cx, cy)] + 1
                q.append(p)
        return out

    def goto_choke_point(self):
        """Rev 34: walk to the square CROWDED named, through hits, stopping when HP falls below a third."""
        game = self.game
        goal = self.choke_goal
        msgs, steps = [], 0
        depth0 = int(game.obs["blstats"][12])
        for _ in range(8):
            obs = game.obs
            bl = obs["blstats"]
            x, y = int(bl[0]), int(bl[1])
            if (x, y) == goal:
                return f"(at the choke point after {steps} step(s)) " + " | ".join(msgs[-4:])
            cond0 = int(bl[25])
            glyphs = obs["glyphs"]
            mine = self.bfs_clear(glyphs, (x, y))
            best = None
            if goal in mine:  # walk back from the goal to the first step
                for dx, dy, k in A.DIRS.values():
                    p = (x + dx, y + dy)
                    if mine.get(p) != 1:
                        continue
                    d = self.bfs_clear(glyphs, p).get(goal)
                    if d is not None and d == mine[goal] - 1 and best is None:
                        best = (d, k)
            if best is None:
                return (f"(stopped after {steps} step(s): a monster is in the way of the choke point) "
                        + " | ".join(msgs[-4:]))
            game.press(best[1])
            steps += 1
            ok, m = self.settle()
            msgs += m
            nb = game.obs["blstats"]
            if not ok or int(nb[12]) != depth0:
                return " | ".join(msgs[-5:]) or "(stopped)"
            if (int(nb[0]), int(nb[1])) == (x, y):
                return f"(stopped after {steps - 1} step(s): could not move) " + " | ".join(msgs[-4:])
            if int(nb[25]) & ~cond0 & STATUS_BITS:
                return f"(stopped after {steps} step(s): new status effect) " + " | ".join(msgs[-4:])
            if int(nb[10]) * 3 < int(nb[11]):
                return (f"(stopped after {steps} step(s): HP {int(nb[10])}/{int(nb[11])} is below a third) "
                        + " | ".join(msgs[-4:]))
        return f"(walked {steps} step(s); not there yet) " + " | ".join(msgs[-4:])

    def altar_check(self):
        """Rev 34: drop each item of unknown curse status on the altar, then pick everything up again."""
        game = self.game
        msgs, done = [], 0
        for l in self.altar_letters:
            if game.done:
                break
            if any(m["status"] in ("hostile", "unknown") and m["dist"] <= 3 for m in self.scan_monsters(game.obs)):
                msgs.append("(stopped dropping: a monster came near)")
                break
            msgs.append(self.item_command("drop", l))
            done += 1
        if done and not game.done:
            picked, _ = self.do("pick_up_all")
            msgs.append(picked)
        inv = {l: t for l, _, t in self.inventory_items(game.obs)}
        cursed = [f"{l} {inv[l]}" for l in self.altar_letters[:done] if l in inv and re.search(r"\bcursed\b", inv[l])]
        blessed = [f"{l} {inv[l]}" for l in self.altar_letters[:done] if l in inv and "blessed" in inv[l]]
        lost = [l for l in self.altar_letters[:done] if l not in inv]
        return (f"(altar check: {done} item(s) dropped and picked up) CURSED: " + ("; ".join(cursed) or "none")
                + ". BLESSED: " + ("; ".join(blessed) or "none") + ". The rest are uncursed."
                + (f" No longer under its old letter: {', '.join(lost)} (merged into a stack or relettered; see "
                   "INVENTORY)" if lost else "") + " " + " | ".join(t for t in msgs if "flash" in t)[:300])

    def rev33_actions(self, obs, acts, inv):
        """Rev 33 (from opus-g105, crushed on Lord Surtur's level): a lowered drawbridge anywhere, not only the
        Castle's - striking or force bolt through it destroys it and kills whoever stands on it or in its gate."""
        bl = obs["blstats"]
        x, y, depth, glyphs = int(bl[0]), int(bl[1]), int(bl[12]), obs["glyphs"]
        cm = glyphs - nh.GLYPH_CMAP_OFF
        mem = self.__dict__.setdefault("bridge_sq", set())
        for yy, xx in zip(*np.nonzero((cm == 35) | (cm == 36))):
            mem.add((depth, int(xx), int(yy)))
        here = {(bx, by) for d, bx, by in mem if d == depth}
        if not here:
            return acts
        near = lambda px, py: any(abs(px - bx) + abs(py - by) <= 1 for bx, by in here)
        on_it = near(x, y)
        letters = {l: t for l, _, t in inv}
        gone = []
        for k in list(acts):
            m = re.fullmatch(r"(zap|cast)_([a-z_]+?|\w)(?:_at_M(\d+)|_(north|south|east|west|northeast|northwest|"
                             r"southeast|southwest))", k)
            if not m:
                continue
            if m.group(1) == "zap":
                t = letters.get(m.group(2), "")
                sure = "wand of striking" in t
                if not (sure or unidentified(t, "wand")):
                    continue
            elif m.group(2) == "force_bolt":
                sure = True
            else:
                continue
            if m.group(3):
                i = int(m.group(3))
                if not 1 <= i <= len(self.mons):
                    continue
                dx, dy = self.mons[i - 1]["dx"], self.mons[i - 1]["dy"]
                if not (dx == 0 or dy == 0 or abs(dx) == abs(dy)):
                    continue
                dx, dy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
            else:
                dx, dy, _ = A.DIRS[m.group(4)]
            if not any(near(x + dx * n, y + dy * n) and (dx == 0 or dy == 0 or (x + dx * n, y + dy * n) in here)
                       for n in range(1, 14)):
                continue
            if on_it and sure:
                gone.append(k)
            else:
                acts[k] += (" - WARNING: this line crosses a LOWERED DRAWBRIDGE; striking or force bolt DESTROYS it"
                            + (", and you are on or beside it: whoever stands on the bridge or in its gate is "
                               "CRUSHED TO DEATH" if on_it else " (the way across is gone, and anything on it dies)")
                            + ("" if sure else "; this wand is unidentified and may be striking"))
        for k in gone:
            del acts[k]
        if gone:
            self.why.append(", ".join(gone[:4]) + ": NOT from here - the bolt would hit the LOWERED DRAWBRIDGE you are "
                            "standing on or beside, and a destroyed drawbridge crushes whoever is on it or in its "
                            "gateway to death (opus-g105 died that way at 110/115 HP). Step two squares off the "
                            "bridge first, or fight in melee")
        return acts

    def rev32_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 32 (from the five-game batch opus-g102..106): only what blocked play in more than one game - dropping
        things, a towel as a blindfold, unknown wands at doors, recharged wands, a bugle's warning."""
        bl = obs["blstats"]
        x, y, depth, gold, glyphs = int(bl[0]), int(bl[1]), int(bl[12]), int(bl[13]), obs["glyphs"]
        guard = next((m for m in self.mons if m["name"] == "guard" and m["status"] != "hostile"), None)
        # gold: the vault guard wants it dropped (opus-g106 died at move 16 with no such action)
        if gold > 0 and (guard or not adjacent):
            acts["drop_gold"] = f"drop all your gold ({gold})" + (
                ": THE VAULT GUARD WANTS THIS. Drop it, then follow him out one step at a time along the corridor he "
                "digs (stay next to him; never pick up vault gold, and don't walk onto gold squares: you pick it up "
                "by walking). He turns hostile within a few turns if you keep the gold and hits for up to 48"
                if guard else " here (it stays on this square)")
        if guard:
            self.vault_guard = (depth, self.tracker.step)
        if self.vault_guard and self.vault_guard[0] == depth and self.tracker.step - self.vault_guard[1] <= 12:
            gone = [k for k, v in acts.items() if (k.startswith("goto_I") and "gold piece" in v) or (
                k == "pick_up_all" and self.here and all("gold piece" in h for h in self.here))]
            for k in gone:
                del acts[k]
            if gone:
                self.why.append("picking up or walking to gold: not while the VAULT GUARD is leading you out - he "
                                "wants it left; follow him through the gap he made in the vault wall, staying "
                                "close (he may be just out of sight in the dark corridor)")
        # everything else in the pack, while nothing is next to you
        if not adjacent:
            for l, oc, t in inv:
                if l == "$" or oc == nh.COIN_CLASS or f"drop_{l}" in acts:
                    continue
                if re.search(r"being worn|weapon in hand| hand\)|in use|\(lit\)|attached to you", t):
                    continue
                if re.search(r"\b(gray stones?|loadstone)", t) and "uncursed" not in t:
                    continue
                acts[f"drop_{l}"] = f"drop {l} (see INVENTORY)"
        elif not any(w.startswith("drop_") for w in self.why):
            self.why.append("drop_ for other items: not with a hostile next to you")
        for l, oc, t in inv:
            # a towel is a blindfold too (opus-g103 had a towel and no way to put it on for nine legs)
            if oc == nh.TOOL_CLASS and re.search(r"\b(towel|blindfold)\b", t):
                if "(being worn)" in t:
                    acts.setdefault(f"remove_{l}", f"take {l} - {t} off your eyes: you can see again")
                elif not any(re.search(r"\b(towel|blindfold|lenses)\b.*being worn", t2) for _, _, t2 in inv):
                    acts[f"put_on_{l}"] = (f"tie {l} - {t} over your eyes: you are BLIND while it is on, so Medusa's "
                                           "gaze can't stone you (and with telepathy you sense monsters); remove_ "
                                           "takes it off")
            # a bugle wakes every soldier (opus-g104 roused the Castle garrison with it)
            if f"apply_{l}" in acts and re.search(r"\bbugle\b", t):
                acts[f"apply_{l}"] += (" - WARNING: a bugle WAKES EVERY SOLDIER on the level and brings them to you "
                                       "(the Castle garrison); it scares nothing")
            # an unknown wand at a door or boulder beside you shows what it is
            if oc == nh.WAND_CLASS and unidentified(t, "wand") and "(0:0)" not in t and (l, t) not in self.empty_wands \
                    and not adjacent:
                for d, (dx, dy, _) in A.DIRS.items():
                    if dx and dy or f"zap_{l}_{d}" in acts:
                        continue
                    nx, ny = x + dx, y + dy
                    if not (0 <= ny < glyphs.shape[0] and 0 <= nx < glyphs.shape[1]):
                        continue
                    what = ("closed door" if A.cmap_at(glyphs, nx, ny) in A.CLOSED_DOORS else
                            "boulder" if self.is_boulder(obs, nx, ny) else None)
                    if what:
                        acts[f"zap_{l}_{d}"] = (f"zap the unknown wand {l} at the {what} {d}: opening unlocks a door, "
                                                "locking shuts it, striking or digging breaks it or the boulder; "
                                                "anything else passes on in that line (uses a charge)")
        return acts

    def rev30_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 30 (from opus-g101, stuck 1,200 moves at the Castle knowing knock): casting spells."""
        bl = obs["blstats"]
        x, y, pw, cond, glyphs = int(bl[0]), int(bl[1]), int(bl[14]), int(bl[25]), obs["glyphs"]
        if int(bl[15]) <= 0 or self.poly:
            return acts
        spells = self.known_spells()
        if not spells:
            return acts
        if cond & nh.BL_MASK_STUN or int(bl[21]) >= WEAK or int(bl[22]) >= 3:
            self.why.append("cast_: not while stunned, Weak from hunger or overloaded")
            return acts
        armor = ("the fail rate comes from what you wear: a shield (worst), metal body armor, a metal helm, gauntlets "
                 "and metal boots each raise it - take them off (shield and body armor first) and it is read again")
        in_line = [(i, m, self.in_line(obs, m)) for i, m in hostile if m["name"] != "unseen monster"]
        in_line = [(i, m, d) for i, m, d in in_line if d][:3]
        for letter, name, lv, fail in spells:
            tok, cost = name.replace(" ", "_"), 5 * lv
            if fail >= 100:
                self.why.append(f"cast_{tok} (you know {name}: {SPELL_NOTE.get(name, 'a spell')}): it FAILS 100% as "
                                f"you are dressed now - {armor}")
                continue
            if cost > pw:
                self.why.append(f"cast_{tok}: needs {cost} Pw, you have {pw} (Pw comes back slowly as turns pass)")
                continue
            what = (f"cast {name} (level {lv}, {cost} of your {pw} Pw; it FAILS {fail}% of the time, a failed try "
                    f"costs {cost // 2} Pw and a turn" + (f"; {SPELL_NOTE[name]}" if name in SPELL_NOTE else "")
                    + (f"; {armor}" if fail >= 40 else "") + ")")
            if name not in SPELL_DIR:
                acts[f"cast_{tok}"] = what
            elif name in SPELL_SELF:
                acts[f"cast_{tok}"] = what + " on yourself"
            elif name in SPELL_AT_MON:
                for i, m, d in in_line:
                    acts[f"cast_{tok}_at_M{i}"] = what + f" at M{i} {m['name']} ({d})"
            if name in ("knock", "force bolt"):
                for d, (dx, dy, _) in A.DIRS.items():
                    for i in range(1, 9):
                        cx, cy = x + dx * i, y + dy * i
                        if not (0 <= cy < glyphs.shape[0] and 0 <= cx < glyphs.shape[1]):
                            break
                        c = A.cmap_at(glyphs, cx, cy)
                        if self.rev >= 46 and self.is_boulder(obs, cx, cy):
                            break
                        if c in (37, 38):
                            acts[f"cast_{tok}_{d}"] = what + f" {d} at the raised drawbridge: " + (
                                "it LOWERS the bridge" if name == "knock" else "it DESTROYS the bridge")
                            break
                        if i == 1 and c in A.CLOSED_DOORS and not (dx and dy):
                            acts[f"cast_{tok}_{d}"] = what + f" {d} at the door there: " + (
                                "it unlocks it" if name == "knock" else "it smashes it")
                            break
                        if c in A.IMPASSABLE - {32, 34, 41} or nh.glyph_is_monster(int(glyphs[cy, cx])):
                            break
        return acts

    def known_scrolls(self):
        """Rev 24: scroll types the character has identified, from the game's discoveries list (\\ takes no game
        time); asked again only when the inventory changes."""
        game = self.game
        key = bytes(game.obs["inv_strs"].tobytes())
        cached = getattr(self, "_known_scrolls", None)
        if cached and cached[0] == key:
            return cached[1]
        names = set()
        game.press("\\")
        for _ in range(8):
            screen = A.screen_text(game.obs)
            for mm in re.finditer(r"(?m)^\s*\*?\s*(?:scroll of )?([a-z ]+?) \(([A-Z ]+|unlabeled|stamped)\)\s*$", screen):
                names.add(mm.group(1).strip())
            if "--More--" in screen or re.search(r"\(\d+ of \d+\)", screen):
                last = re.search(r"\((\d+) of (\d+)\)", screen)
                if last and last.group(1) == last.group(2):
                    game.press("\x1b")
                    break
                game.press(">" if last else "\r")
                continue
            break
        if "--More--" in A.screen_text(game.obs) or re.search(r"\(\d+ of \d+\)|\(end\)", A.screen_text(game.obs)):
            game.press("\x1b")
        self._known_scrolls = (key, names)
        return names

    def write_scroll(self, name):
        """Rev 24: apply the magic marker to a blank scroll and name the type."""
        game = self.game
        inv = self.inventory_items(game.obs)
        marker = next(l for l, oc, t in inv if oc == nh.TOOL_CLASS and "magic marker" in t)
        blank = next(l for l, oc, t in inv if oc == nh.SCROLL_CLASS and re.search(r"unlabeled|blank paper", t))
        game.press("a")
        game.press(marker)
        top = A.screen_text(game.obs).splitlines()[0]
        if "write on" in top:
            game.press(blank)
            top = A.screen_text(game.obs).splitlines()[0]
        if "What type" in top:
            for ch in name:
                game.press(ch)
            game.press("\r")
        ok, m = self.settle()
        self._known_scrolls = None
        return " ".join(m) or "(no message)"

    def rev23_actions(self, obs, acts, inv, hostile, adjacent):
        """Rev 23 (from opus-g94): levitation, boulders, cursed things, straight walks."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        hp, maxhp, cond = int(bl[10]), int(bl[11]), int(bl[25])
        glyphs = obs["glyphs"]
        under = self.tracker.under_me.get((depth, x, y))
        drop = lambda pat: [k for k in acts if re.search(pat, k)]
        fl = self.floating(obs)
        if fl:
            gone = drop(r"^(pick_up|eat_corpse_here$|loot$|force_box$|unlock_box$|descend$|go_down_stairs$|dig_down$|"
                        r"sit_on_throne$|dip_for_excalibur$|engrave_|zap_\w_down$|feel_here$)")
            for k in gone:
                del acts[k]
            self.why.append("picking up, eating from the floor, engraving, going DOWN stairs, digging down: you are "
                            "LEVITATING and can't reach the floor - take the levitation item off first, on solid "
                            "ground (going UP stairs works)")
            if under in WET or (under is None and self.water_near(obs)):
                for l, oc, t in inv:
                    if LEV_WORN.search(t):
                        for k in drop(rf"^(remove|take_off)_{re.escape(l)}$"):
                            del acts[k]
                        self.why.append(f"remove_{l}: you are over water or lava - taking it off here drops you in. "
                                        "Do it on solid ground")
        for l, oc, t in inv:
            cursed = re.search(r"\bcursed\b", t)
            if cursed and f"remove_{l}" in acts:
                del acts[f"remove_{l}"]
                self.why.append(f"remove_{l}: {t} is cursed and can't be taken off - a safe prayer, a scroll of "
                                "remove curse or holy water lifts the curse")
            if cursed and oc == nh.SPBOOK_CLASS and f"read_{l}" in acts:
                del acts[f"read_{l}"]
                acts[f"drop_{l}"] = f"drop {l} - {t} (reading a cursed spellbook always backfires)"
        ds = self.tracker.down_stairs.get(depth)
        if ds and self.is_boulder(obs, *ds) and "descend" in acts:
            del acts["descend"]
            self.why.append("descend: a boulder lies on the downstairs (see NAVIGATION); goto_downstairs walks up to it")
        if "quaff_healing" in acts and hp * 10 >= maxhp * 9 and not cond & nh.BL_MASK_BLIND:
            del acts["quaff_healing"]
        if self.engulfer(obs) or self.nohands() or int(bl[22]) >= 4:
            return acts
        breakers = [(l, t) for l, oc, t in inv if oc == nh.WAND_CLASS and "(0:0)" not in t
                    and (l, t) not in self.empty_wands and (
                        re.search(r"wand of (striking|digging)", t)
                        or self.wand_hints.get(wand_key(t)) in ("STRIKING", "DIGGING"))]
        for d, (dx, dy, _) in A.DIRS.items():
            bx, by = x + dx, y + dy
            if not (0 <= by < glyphs.shape[0] and 0 <= bx < glyphs.shape[1]) or not self.is_boulder(obs, bx, by):
                continue
            stuck = self.stuck_dir(depth, bx, by, d)
            if not stuck and f"move_{d}" in acts:
                acts[f"push_{d}"] = (f"push the boulder {d} and keep pushing along that line (up to 20 squares) until "
                                     "it sticks or something happens")
                tried = self.stuck.get((depth, bx, by)) if self.rev >= 46 else None
                if tried:
                    acts[f"push_{d}"] += (" (it would not move when pushed " + ", ".join(
                        f"{k} {self.tracker.step - v} moves ago" for k, v in sorted(tried.items()) if k != "?")
                        + ": whatever was behind it may have gone)" if any(k != "?" for k in tried) else "")
            for l, t in breakers[:2]:
                if f"zap_{l}_{d}" not in acts:
                    acts[f"zap_{l}_{d}"] = (f"zap {l} - {t} at the boulder {d}: " + (
                        "digging bores straight through it" if "digging" in t else
                        "striking shatters it into rocks") + (" (this one would not be pushed)" if stuck else ""))
            if stuck and not breakers:
                self.why.append(f"the boulder {d} won't be pushed from here (something is behind it): a wand of "
                                "striking or digging, a force bolt spell or a pick-axe gets through it; you can't "
                                "squeeze past it with a full pack")
        if not self.targets_now or under in A.CORRIDORS:
            for d in A.DIRS:
                line = self.straight(obs, d)
                if len(line) >= 4 and not any(m["dist"] <= 2 for _, m in hostile):
                    acts[f"walk_{d}"] = (f"walk {d} in a straight line, {len(line)} squares to where that line ends "
                                         "(stops when something happens)")
        return acts

    def rev17_actions(self, obs, acts, inv, hostile):
        """Rev 17 additions (from opus-g88): zap a speed monster wand at yourself, throw at a slow monster that just
        dropped out of sight in a dark corridor, and a long wait."""
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs = obs["glyphs"]
        out = {}
        if self.engulfer(obs) or self.nohands():
            return out
        for l, oc, t in inv:
            if oc == nh.WAND_CLASS and t not in self.empty_wands and (l, t) not in self.empty_wands \
                    and "(0:0)" not in t and not self.fast and (
                    "wand of speed monster" in t or self.wand_hints.get(wand_key(t)) == "SPEED MONSTER"):
                out[f"zap_{l}_at_self"] = (f"zap {l} - {t} at yourself: a speed monster wand makes you permanently "
                                           "FAST (one charge; about a third more moves for the rest of the game)")
        missiles = [(l, t) for l, oc, t in inv if oc == nh.WEAPON_CLASS and MISSILE.search(t)
                    and "weapon in hand" not in t]
        shown = {m["name"] for m in self.all_mons}
        step = self.tracker.step
        for (d_, name), (st, mx, my) in self.recent.items():
            p = _find(name)
            if d_ != depth or name in shown or step - st > 3 or p is None or p.mmove > 3 or not missiles:
                continue
            dx, dy = mx - x, my - y
            n = max(abs(dx), abs(dy))
            if not (2 <= n <= 6 and (dx == 0 or dy == 0 or abs(dx) == abs(dy))):
                continue
            sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
            line = [(x + sx * i, y + sy * i) for i in range(1, n + 1)]
            if any(A.cmap_at(glyphs, cx, cy) in (A.IMPASSABLE - {A.STONE}) | A.CLOSED_DOORS
                   or nh.glyph_is_monster(int(glyphs[cy, cx])) for cx, cy in line):
                continue  # a wall, a door or another monster in between (dark squares show as blank: those are fine)
            dname = next(d for d, (ddx, ddy, _) in A.DIRS.items() if (ddx, ddy) == (sx, sy))
            for l, t in missiles[:2]:
                out[f"throw_{l}_{dname}"] = (f"throw {l} - {t} {dname}, at the {name} last seen "
                                             f"{A.offset_text(dx, dy)} {step - st} move(s) ago: it is out of sight in "
                                             "the dark but barely moves, so it is probably still in that line")
        under = self.tracker.under_me.get((depth, x, y))
        tr = self.tracker
        pick = next(((l, t) for l, oc, t in inv if oc == nh.TOOL_CLASS and any(k in t for k in DIGGERS)), None)
        if self.rev >= 23 and not pick:  # rev 23: a dwarvish mattock is a weapon, and two-handed
            pick = next(((l, t) for l, oc, t in inv if oc == nh.WEAPON_CLASS and "mattock" in t), None)
            if pick and any(re.search(r"\bshield\b.*\(being worn\)", t) for _, _, t in inv):
                self.why.append(f"dig_down: {pick[0]} - {pick[1]} digs down, but it is two-handed - take off your "
                                "shield first (take_off_)")
                pick = None
        if self.rev >= 18 and pick:
            castle = self.medusa_depth is not None and depth == self.medusa_depth + 1
            if self.rev >= 29:
                castle = self.castle_here(obs) or depth in self.hard_floor
            special = ((x, y) in tr.all_down.get(depth, ()) or (x, y) in tr.all_up.get(depth, ())
                       or (x, y) in (tr.down_stairs.get(depth), tr.up_stairs.get(depth))
                       or under in (A.UPSTAIR, A.DNSTAIR, 27, 29, 30, 31) or self.feat_mem.get((depth, x, y)))
            if self.rev >= 20 and (under in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY}
                                   or (x, y) in tr.doors.get(depth, ())):
                special = True
            if special or int(bl[23]) == 4 or depth in self.no_dig or castle or int(bl[25]) & nh.BL_MASK_LEV:
                self.why.append("dig_down: not on stairs, an altar, a fountain or a throne, not while levitating, and "
                                "not where the floor can't be dug through")
            else:
                out["dig_down"] = (f"dig down with {pick[0]} - {pick[1]}: "
                                   + ("15 to 30 turns (longer when weak)" if self.rev >= 25 else "about 5 turns")
                                   + ", then you fall to the level "
                                   "below (a way down without stairs, and an escape if nothing is hitting you); it "
                                   "wields the pick-axe, so wield your weapon again afterwards")
        if self.rev >= 21 and (under == 29 or self.feat_mem.get((depth, x, y)) == "throne"):
            if any(m["dist"] <= 2 for _, m in hostile):
                self.why.append("sit_on_throne: not with a hostile monster within 2 squares")
            else:
                out["sit_on_throne"] = (
                    "sit on the throne: one random result each time - about 1 in 13 each of a WISH (with Luck 0 or "
                    "better), full healing, a map or see-invisible, genocide, identify; also possible are a shock "
                    "(up to 30 HP), a lost point of an attribute, a court of monsters summoned around you, a random "
                    "teleport, blindness or confusion, cursed items; often nothing. The throne may vanish after "
                    "any result (1 in 3). Sit at full HP with an escape ready")
        if self.rev >= 30 and not hostile and int(bl[21]) == HUNGRY and "search_here" in acts:
            out["wait_long"] = ("wait where you stand for up to 200 turns (searching as you wait); it stops as soon as "
                                "anything happens, when you turn Weak, or when your Elbereth smudges. You are Hungry: "
                                "worth it only to reach Weak with a safe prayer ready (prayer then fixes the hunger)")
        if not hostile and int(bl[21]) < HUNGRY and "search_here" in acts:
            out["wait_long"] = ("wait where you stand for up to 200 turns (searching as you wait), e.g. until a prayer "
                                "is safe again; stops as soon as anything happens and costs 200 turns of food"
                                + ("; monsters on OTHER levels don't move while you wait here (a level you leave is "
                                   "frozen until you come back)" if self.rev >= 23 else ""))
        return out

    def dig_down(self):
        """Rev 18: apply a pick-axe downward until you fall through, something interrupts, or it only makes a pit."""
        game = self.game
        bl = game.obs["blstats"]
        depth, t0 = int(bl[12]), int(bl[20])
        letter = next((l for l, oc, t in self.inventory_items(game.obs) if oc == nh.TOOL_CLASS
                       and any(k in t for k in DIGGERS)), None) or next(
            l for l, oc, t in self.inventory_items(game.obs) if oc == nh.WEAPON_CLASS and "mattock" in t)
        watch = Watch(self)
        msgs, why = [], None
        for _ in range(8):
            game.press("a")
            game.press(letter)
            for _ in range(4):
                top = A.screen_text(game.obs).splitlines()[0]
                if "direction" in top.lower():
                    game.press(">")
                elif re.search(r"You are wielding|\[yn", top):
                    game.press("y")
                elif self.rev >= 24 and "--More--" in A.screen_text(game.obs) and re.search(r"now wield", top):
                    game.press("\r")  # rev 24: opus-g95's dig_down ended on the open direction question (twice)
                else:
                    break
            ok, m = self.settle()
            msgs += m
            if not ok or game.done or int(game.obs["blstats"][12]) != depth:
                break
            joined = " ".join(m)
            if re.search(r"cannot reach|can't reach|too hard to dig|cannot dig|stairs are too hard|here is too hard|"
                         r"You cannot stay|is welded", joined):
                self.no_dig.add(depth)
                msgs.append("(digging down doesn't work here)")
                break
            why = watch.check([t for t in m if not re.search(r"You (dig|start|continue|are now wielding|have no)|pit in "
                                                             r"the|digging", t)])
            if why:
                msgs.append(f"(stopped: {why})")
                break
        fell = not game.done and int(game.obs["blstats"][12]) != depth
        return (f"(dug for {int(game.obs['blstats'][20]) - t0} turns" + ("; you fell to the next level" if fell else "")
                + ") " + " | ".join(msgs[-5:])).strip()

    def wait_long(self):
        """Rev 17: search in 20-turn batches for up to 200 turns, with the standard interrupts."""
        game = self.game
        bl = game.obs["blstats"]
        depth, x, y, t0 = int(bl[12]), int(bl[0]), int(bl[1]), int(bl[20])
        watch = Watch(self)
        msgs, why = [], None
        on_elb = (self.engraving or "").strip().lower() == "elbereth"
        while int(game.obs["blstats"][20]) - t0 < 200 and not why:
            t1 = int(game.obs["blstats"][20])
            for k in "20s":
                game.press(k)
            ok, m = self.settle()
            msgs += [t for t in m if "You stop searching" not in t]
            if not ok:
                break
            if game.obs["blstats"][20] == t1:
                why = "the game would not wait"
                break
            why = watch.check([t for t in m if "You stop searching" not in t])
            if self.rev >= 30 and not why and on_elb and not int(game.obs["blstats"][25]) & nh.BL_MASK_BLIND:
                self._looked = None
                self.look()
                if self.engraving.strip().lower() != "elbereth":
                    why = "the Elbereth engraving is smudged (engrave it again)"
            last = self.tracker.last_pray_turn
            if self.rev >= 25 and not why and last >= 0 and t1 < last + 1000 <= int(game.obs["blstats"][20]):
                why = "1000 turns have passed since your last prayer: it is safe again"
        turns = int(game.obs["blstats"][20]) - t0
        self.tracker.searched[(depth, x, y)] = self.tracker.searched.get((depth, x, y), 0) + turns
        return (f"(waited {turns} turns) " + " | ".join(msgs[-4:]) + (f" (stopped: {why})" if why else "")).strip()

    # ------------------------------------------------------------------ doing it

    def handles(self, action):
        if self.rev >= 3 and re.fullmatch(r"explore_(\d|auto)", action):
            return action in self.desc  # (revs 1-2 sent explore_auto to harness v2's code, as the pattern below does)
        return action in self.desc and action not in ("go_down_stairs", "go_up_stairs", "quaff_healing") \
            and not re.fullmatch(r"(move|explore)_\w+", action)

    def settle(self):
        """Dismiss --More-- and answer routine questions by rule. Returns (normal mode, messages)."""
        game, msgs = self.game, []
        for _ in range(30):
            ok, m = self.s._settle()
            if self.rev >= 18:  # rev 18: the game's own prompts, already answered, are not results
                m = [t for t in m if not re.match(r"(What do you want to \w+.*\?|Dip .* into the fountain\?) \[.*\]", t)]
            msgs += m
            if game.done:
                return False, msgs
            top = A.screen_text(game.obs).splitlines()[0]
            if "Really attack" in top:
                game.press("\x1b")
                if "Really attack" in A.screen_text(game.obs).splitlines()[0]:
                    game.press("\x1b")
                msgs.append("(it is peaceful: not attacked)")
                continue
            if self.rev >= 25 and "Do you wish to teleport?" in top:
                game.press("y")  # you read the scroll to teleport: answering by hand cost a move beside a minotaur
                continue
            if top.startswith("For what do you wish"):
                for c in self.wish_text():
                    game.press(c)
                game.press("\r")
                continue
            if "Are you sure you want to pray" in top:
                game.press("y")
                if self.rev >= 17:
                    msgs = [t for t in msgs if "Are you sure you want to pray" not in t]
                continue
            if self.rev >= 40 and "Where do you want to be teleported" in top:
                msgs = [t for t in msgs if "Where do you want to be teleported" not in t]
                msgs.append(self.aim_teleport())
                continue
            if self.rev >= 40 and "To what level do you want to teleport" in top:
                for c in str(int(game.obs["blstats"][12])):
                    game.press(c)
                game.press("\r")
                msgs = [t for t in msgs if "To what level" not in t]
                msgs.append("(TELEPORT CONTROL: a level teleport asked where to go - answered with this level, so you "
                            "stay)")
                continue
            if self.rev >= 16 and "Where do you want to center the cloud" in top:
                msgs.append(self.aim_cloud())
                continue
            if self.rev >= 9 and getattr(self, "zap_dir", None) and "In what direction?" in top:
                game.press(self.zap_dir)  # a wrested last charge asks again
                msgs.append("(aimed the same way again)")
                continue
            if self.rev >= 6:
                m = re.search(r"smells like (.*?)\.\s*Eat it\?", top)
                if m:
                    bad = re.search(r"cockatrice|chickatrice|Medusa|green slime", m.group(1))
                    pet = self.rev >= 19 and re.search(r"\b(dogs?|cats?|kittens?|housecats?)\b", m.group(1))
                    game.press("n" if bad or pet else "y")
                    if pet and not bad:
                        msgs.append("(not eaten: dog or cat meat makes you aggravate monsters for the rest of the game)")
                    if bad:
                        msgs.append("(not eaten: deadly meat)")
                    continue
                if self.rev >= 8 and top.startswith("Eat it?"):
                    bad = any(re.search(r"cockatrice|chickatrice|Medusa|green slime", t) for t in msgs[-3:])
                    pet = self.rev >= 19 and any(re.search(r"smells like .*\b(dogs?|cats?|kittens?|housecats?)\b", t)
                                                 for t in msgs[-3:])
                    game.press("n" if bad or pet else "y")  # a tin's contents (the smell came in an earlier message)
                    if pet and not bad:
                        msgs = [t for t in msgs if not t.startswith("Eat it?")]
                        msgs.append("(not eaten: dog or cat meat makes you aggravate monsters for the rest of the game)")
                    continue
                if re.match(r"Call (a|an|the) ", top):
                    game.press("\x1b")  # naming an item type: not needed
                    if self.rev >= 17:  # rev 17: the prompt itself is not a result
                        msgs = [t for t in msgs if not re.match(r"Call (a|an|the) .*:\s*$", t)]
                    continue
                if self.rev >= 26 and "trouble removing" in top and "Continue?" in top:
                    game.press("n")
                    msgs.append("(left in the box: taking it would make you Burdened - drop something first)")
                    continue
                if "trouble lifting" in top and "Continue?" in top:
                    game.press("y" if self.picking else "n")
                    if not self.picking:
                        msgs.append("(left it: too heavy to carry comfortably)")
                    continue
                if re.match(r"What do you want to (zap|throw|eat|read|quaff|wear|wield|put on|use or apply)", top):
                    game.press("\x1b")  # a question left over from an action that is already done
                    continue
            return ok, msgs
        return False, msgs

    def aim_cloud(self):
        """Rev 16: a scroll of stinking cloud asks where to center the cloud: on the nearest hostile 3+ squares away
        that is in range (the cloud spreads about 2 squares, so closer would catch you too); else cancel."""
        game = self.game
        bl = game.obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        cands = sorted((max(abs(m["x"] - x), abs(m["y"] - y)), m) for m in self.scan_monsters(game.obs)
                       if m["status"] == "hostile" and (m["x"] - x) ** 2 + (m["y"] - y) ** 2 < 32
                       and max(abs(m["x"] - x), abs(m["y"] - y)) >= 3)
        if not cands:
            game.press("\x1b")
            return "(stinking cloud not placed: no hostile 3-5 squares away to center it on - the scroll is used up)"
        m = cands[0][1]
        dx, dy = m["x"] - x, m["y"] - y
        while dx or dy:
            sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
            game.press(next(k for ddx, ddy, k in A.DIRS.values() if (ddx, ddy) == (sx, sy)))
            dx, dy = dx - sx, dy - sy
        game.press(".")
        return f"(stinking cloud centered on the {m['name']})"

    def aim_teleport(self):
        """Rev 40: with teleport control the game asks where to land (opus-g111, move 2330: the question was left
        open and the next actions moved its cursor). Land on a staircase of this level: the upstairs when HP is under
        half (a retreat), else the downstairs; with neither known, cancel (you stay where you are)."""
        game, tracker = self.game, self.tracker
        bl = game.obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        up, down = tracker.up_stairs.get(depth), tracker.down_stairs.get(depth)
        low = int(bl[10]) * 2 < int(bl[11])
        order = [("upstairs", up), ("downstairs", down)] if low else [("downstairs", down), ("upstairs", up)]
        name, pos = next(((n, p) for n, p in order if p and tuple(p) != (x, y)), (None, None))
        if not pos:
            game.press("\x1b")
            return ("(TELEPORT CONTROL: the game asked where to land; no other staircase is known on this level, so "
                    "the teleport was cancelled)")
        dx, dy = pos[0] - x, pos[1] - y
        while dx or dy:
            sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
            game.press(next(k for ddx, ddy, k in A.DIRS.values() if (ddx, ddy) == (sx, sy)))
            dx, dy = dx - sx, dy - sy
        game.press(".")
        return (f"(TELEPORT CONTROL: the game asked where to land; aimed at the {name} of this level"
                + (" because HP is under half)" if low else ")"))

    def do(self, action):
        """Carry out a harness v3 action. Returns (message, reached-downstairs (x, y, depth) or None)."""
        game, tracker = self.game, self.tracker
        obs = game.obs
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        m = re.fullmatch(r"fight_M(\d+)", action)
        if m:
            return self.fight(self.mons[int(m.group(1)) - 1]), None
        if action == "drop_gold":
            return self.item_command("drop", "$"), None
        if self.rev >= 34 and action == "goto_choke_point":
            return self.goto_choke_point(), None
        if self.rev >= 34 and action == "altar_check":
            return self.altar_check(), None
        if self.rev >= 34 and action == "fix_trouble":
            t = getattr(self, "fix_target", None)
            if not t:
                return "(nothing to fix now)", None
            if t == "pray":  # agent.py notes the prayer turn only for the action named pray
                tracker.last_pray_turn = int(bl[20])
            msg, reached = self.do(t)
            return f"(fix_trouble: {t}) {msg}", reached
        m = re.fullmatch(r"approach_M(\d+)", action)
        if m:
            mon = self.mons[int(m.group(1)) - 1]
            return (self.approach3(mon) if self.rev >= 3 else self.approach(mon)), None
        m = re.fullmatch(r"explore_(\d)", action)
        if m and self.rev >= 3:
            watch = Watch(self)
            r, msgs, _ = self.explore_to(self.targets_now[int(m.group(1)) - 1], watch)
            if r is None and self.rev >= 10:
                r, more = self.follow_on(watch)
                msgs += more
            return ((r or "(arrived)") + " " + " | ".join(msgs[-4:])).strip(), None
        m = re.fullmatch(r"zap_(\w)_(down|north|south|east|west|northeast|northwest|southeast|southwest)", action)
        if m:
            game.press("z")
            game.press(m.group(1))
            top = A.screen_text(game.obs).splitlines()[0]
            if "direction" in top.lower():
                game.press(">" if m.group(2) == "down" else A.DIRS[m.group(2)][2])
            self.zap_dir = (">" if m.group(2) == "down" else A.DIRS[m.group(2)][2]) if self.rev >= 9 else None
            ok, msgs = self.settle()
            self.zap_dir = None
            if self.rev >= 23 and ok:
                msgs += self.clear_display()
            if self.rev >= 9:
                self.note_zap(m.group(1), msgs)
                if m.group(2) == "down" and any(re.search(r"dig a pit|too hard to dig|You loosen a rock", t)
                                                for t in msgs) and int(game.obs["blstats"][12]) == depth:
                    self.no_dig.add(depth)
                    msgs.append("(the floor here can't be dug through: only a pit)")
            return " | ".join(msgs) or "(zapped)", None
        m = re.fullmatch(r"cast_([a-z_]+?)(?:_at_M(\d+)|_(north|south|east|west|northeast|northwest|southeast|"
                         r"southwest))?", action) if self.rev >= 30 and action.startswith("cast_") else None
        if m:
            key = None
            if m.group(2):
                mon = self.mons[int(m.group(2)) - 1]
                sx, sy = (mon["dx"] > 0) - (mon["dx"] < 0), (mon["dy"] > 0) - (mon["dy"] < 0)
                key = next(k for dx_, dy_, k in A.DIRS.values() if (dx_, dy_) == (sx, sy))
            elif m.group(3):
                key = A.DIRS[m.group(3)][2]
            return self.cast(m.group(1).replace("_", " "), key)
        m = re.fullmatch(r"zap_(\w)_at_self", action)
        if m and self.rev >= 17:
            game.press("z")
            game.press(m.group(1))
            if "direction" in A.screen_text(game.obs).splitlines()[0].lower():
                game.press(".")
            self.zapped_self = True
            ok, msgs = self.settle()
            self.note_zap(m.group(1), msgs)
            return " | ".join(msgs) or "(zapped at yourself: no visible effect)", None
        m = re.fullmatch(r"throw_(\w)_(north|south|east|west|northeast|northwest|southeast|southwest)", action)
        if m and self.rev >= 17:
            game.press("t")
            game.press(m.group(1))
            if "direction" in A.screen_text(game.obs).splitlines()[0].lower():
                game.press(A.DIRS[m.group(2)][2])
            ok, msgs = self.settle()
            return " | ".join(msgs) or "(thrown: no message - it flew on or landed out of sight)", None
        if action == "wait_long" and self.rev >= 17:
            return self.wait_long(), None
        if action == "pull_free" and self.rev >= 23:
            return self.pull_free(), None
        m = re.fullmatch(r"play_passtune_(\w)", action)
        if m and self.rev >= 46:
            return self.play_passtune(m.group(1)), None
        m = re.fullmatch(r"push_(north|south|east|west|northeast|northwest|southeast|southwest)", action)
        if m and self.rev >= 23:
            return self.push(m.group(1)), None
        m = re.fullmatch(r"walk_(north|south|east|west|northeast|northwest|southeast|southwest)", action)
        if m and self.rev >= 23:
            line = self.straight(game.obs, m.group(1))
            if not line:
                return "(nothing to walk along that way)", None
            r, msgs = self.walk({line[-1]})
            return ((r or "(arrived)") + " " + " | ".join(msgs[-4:])).strip(), None
        m = re.fullmatch(r"zap_(\w)_here", action)
        if m and self.rev >= 18:
            game.press("z")
            game.press(m.group(1))
            if "direction" in A.screen_text(game.obs).splitlines()[0].lower():
                game.press(".")
            ok, msgs = self.settle()
            self.note_zap(m.group(1), msgs)
            if ok:
                msgs += self.clear_display()
            if not game.done and not msgs:
                new = [m_["name"] for m_ in self.scan_monsters(game.obs) if (int(bl[12]), m_["x"], m_["y"])
                       not in self.prev_mons and m_["dist"] <= 2]
                if new:
                    msgs.append("(appeared next to you: " + ", ".join(new[:5]) + ")")
            return " | ".join(msgs) or "(zapped: no visible effect)", None
        m = re.fullmatch(r"apply_(\w)_at_M(\d+)", action)
        if m and self.rev >= 18:
            target = self.mons[int(m.group(2)) - 1]
            d = self.in_line(obs, target)
            game.press("a")
            game.press(m.group(1))
            if "direction" in A.screen_text(game.obs).splitlines()[0].lower():
                game.press(A.DIRS[d][2])
            ok, msgs = self.settle()
            if self.rev >= 20 and re.search(HORN_RE, next((t for l, oc, t in self.inventory_items(obs)
                                                           if l == m.group(1)), "")):
                return " | ".join(msgs) or "(no message: the horn is out of charges, or the bolt missed)", None
            return " | ".join(msgs) or (f"(flashed at the {target['name']}: no message - it was not blinded, or the "
                                        "camera is out of charges)"), None
        if action == "dig_down" and self.rev >= 18:
            return self.dig_down(), None
        if action == "feel_here" and self.rev >= 22:
            self._feel, self._looked = True, None
            try:
                self.look()
            finally:
                self._feel = False
            return ("(felt the floor: " + ("; ".join(self.here) if self.here else "nothing here") + ")"), None
        if action == "sit_on_throne" and self.rev >= 21:
            game.press(chr(nh.Command.SIT))
            ok, msgs = self.settle()
            if self.rev >= 22 and re.search(r"throne vanishes|sitting on the floor", " ".join(msgs)):
                self.feat_mem.pop((depth, x, y), None)
                ok = True
            if not ok:
                top = A.screen_text(game.obs).splitlines()[0]
                msgs.append(f"(the game is asking: {top.strip()} - answer it with the keys offered; for a wish, type "
                            "the item, e.g. \"blessed ring of levitation\")")
            return " | ".join(msgs) or "(you sit: nothing happens this time)", None
        m = re.fullmatch(r"(throw|zap)_(\w)_at_M(\d+)", action) or re.fullmatch(r"(fire)_at_M(\d+)", action)
        if m:
            kind = m.group(1)
            target = self.mons[int(m.group(m.lastindex)) - 1]
            inv0 = self.inventory_items(obs)
            what = next((re.sub(r"^(an?|\d+|the) ", "", t.split(" (")[0]) for l, oc, t in inv0
                         if (kind == "throw" and l == m.group(2)) or (kind == "fire" and "(in quiver" in t)), "missile")
            d = self.in_line(obs, target)
            keys = {"throw": ["t", m.group(2)], "zap": ["z", m.group(2)], "fire": ["f"]}[kind]
            for k in keys:
                game.press(k)
            top = A.screen_text(game.obs).splitlines()[0]
            if "direction" in top.lower():
                game.press(A.DIRS[d][2])
            self.zap_dir = A.DIRS[d][2] if self.rev >= 9 else None
            ok, msgs = self.settle()
            self.zap_dir = None
            if self.rev >= 3 and ok and kind == "zap":
                msgs += self.clear_display()
            if self.rev >= 9 and kind == "zap":
                self.note_zap(m.group(2), msgs)
            if self.rev >= 13 and kind in ("throw", "fire") and (self.rev >= 14 or any(
                    re.search(r"\bmiss", t) for t in msgs)) and not any(re.search(r"\b(kill|destroy)", t) for t in msgs):
                g = int(game.obs["glyphs"][target["y"], target["x"]])
                k = (int(game.obs["blstats"][12]), target["x"], target["y"])
                slipped = self.rev >= 16 and any(re.search(r"slips (as you throw|from your)|misfires", t) for t in msgs)
                if self.rev >= 22:
                    # rev 22: a missile that misses flies on past its target; one that hits drops on its square
                    missed = any(re.search(r"\bmiss", t) for t in msgs) or not any(
                        re.search(r"\bhits?\b|You (hit|strike)", t) for t in msgs)
                    wet = A.cmap_at(game.obs["glyphs"], target["x"], target["y"]) in (32, 34) or (
                        _txt(game.obs["screen_descriptions"][target["y"], target["x"]]) in ("water", "moat", "lava"))
                    both = self.rev >= 23 and any(re.search(r"\bhits?\b", t) for t in msgs) and any(
                        re.search(r"\bmiss", t) for t in msgs)
                    if both:  # rev 23: a volley of two: one hit and one missed
                        msgs.append(f"(of the {what} thrown, what hit lies under the {target['name']} and what "
                                    "missed flew on past it)")
                    elif missed or wet:
                        slipped = True
                        msgs.append(f"(the {what} " + ("is probably lost in the water" if wet and not missed else
                                                       f"missed and flew on past the {target['name']}: it lies "
                                                       "farther along that line") + ")")
                    else:
                        self.obj_body.pop(k, None)
                if nh.glyph_is_monster(g) and k not in self.obj_mem and not slipped:
                    self.obj_mem[k] = f"your thrown {what} (probably here, under the {target['name']})"
                if self.rev >= 17 and not slipped and self.thrown_mem.get(k) and what not in self.thrown_mem[k]:
                    self.thrown_mem[k] += " and " + what  # rev 17: two different missiles thrown at the same monster
                elif self.rev >= 16 and not slipped:
                    self.thrown_mem[k] = what
            if self.rev >= 19 and kind == "zap" and not msgs and not game.done and not any(
                    (m_["x"], m_["y"]) == (target["x"], target["y"]) or (self.rev >= 20 and m_["name"] == target["name"])
                    for m_ in self.scan_monsters(game.obs)) and not (
                        self.rev >= 20 and target["name"] == "unseen monster"):
                msgs.append(f"(the {target['name']} is gone from where it stood: teleported elsewhere on the level, or "
                            "made invisible)")
            return " | ".join(msgs) or ("(no message: it missed or had no visible effect)" if self.rev >= 9
                                        else "(done)"), None
        if action == "flee":
            return self.flee(), None
        m = re.fullmatch(r"unlock_(box|door_(\w+))", action)
        if m and self.rev >= 10:
            return self.unlock(m.group(2)), None
        if action == "wait_turn":
            game.press("s")
            ok, msgs = self.settle()
            return " | ".join(msgs) or "(waited a turn)", None
        if action == "donate" and self.rev >= 14:
            priest = next(m for m in self.mons if m["dist"] == 1 and m["status"] == "peaceful" and "priest" in m["name"])
            game.press(chr(ord("c") | 0x80))  # #chat
            top = A.screen_text(game.obs).splitlines()[0]
            if "direction" in top.lower():
                game.press(A.DIRS[next(d for d, (dx, dy, _) in A.DIRS.items()
                                       if (dx, dy) == (priest["dx"], priest["dy"]))][2])
            for _ in range(4):
                top = A.screen_text(game.obs).splitlines()[0]
                if "How much will you offer" in top:
                    for c in str(400 * int(game.obs["blstats"][18])):
                        game.press(c)
                    game.press("\r")
                    break
                if "--More--" in A.screen_text(game.obs):
                    game.press("\r")
                else:
                    break
            ok, msgs = self.settle()
            return " | ".join(msgs) or "(done)", None
        if action.startswith("engrave_test_") and self.rev >= 15:
            return self.engrave_test(action[len("engrave_test_"):]), None
        if action == "pick_up_food":
            return self.pick_up_food(), None
        if self.rev >= 25 and action == "climb_out":
            return self.climb_out(), None
        if self.rev >= 26 and action.startswith("climb_out_"):
            return self.climb_out(action[len("climb_out_"):]), None
        if self.rev >= 25 and re.fullmatch(r"identify_\w", action):
            return self.identify(action[-1]), None
        if self.rev >= 24 and action.startswith("write_"):
            return self.write_scroll(action[6:].replace("_", " ")), None
        m = re.fullmatch(r"pick_up_(\d+)" if self.rev >= 18 else r"pick_up_(\d)", action)
        if m and self.rev >= 13:
            r = self.pick_up_one(self.desc[action][len("pick up only "):])
            if self.rev >= 18:
                self._looked = None  # rev 18: read the square again (the taken item was still listed)
            return r, None
        if action == "force_box" and self.rev >= 13:
            game.press(chr(ord("f") | 0x80))  # #force
            for _ in range(4):
                top = A.screen_text(game.obs).splitlines()[0]
                if re.search(r"force its lock\?|pry it open\?|\[ynq\]", top):
                    game.press("y" if re.search(r"(large box|chest)", top) else "n")
                else:
                    break
            ok, msgs = self.settle()
            if any(re.search(r"succeed in forcing|You (pry|bash) it open|lock is broken|In fact, you've totally "
                             r"destroyed", t) for t in msgs):
                self.locked_box.discard((int(game.obs["blstats"][12]), int(game.obs["blstats"][0]),
                                         int(game.obs["blstats"][1])))
            return " | ".join(msgs) or "(working on the lock: force_box again if it stopped)", None
        if action == "engrave_elbereth":
            return self.engrave_elbereth(), None
        if action == "pray":
            game.press(chr(ord("p") | 0x80))
            ok, msgs = self.settle()
            bad = re.search(GOD_ANGRY, " ".join(msgs))
            if bad and self.rev >= 22:
                self.god_angry = bad.group(0)
                msgs.append("(THE PRAYER FAILED and your god is angry: do not pray again this game unless you "
                            "sacrifice at an altar of your god first)")
            return " | ".join(msgs[:6]), None
        if action == "descend":
            r = self.travel(*tracker.down_stairs[depth])
            if r:
                return ("(did not reach the downstairs) " if self.rev >= 3 else "") + r, None
            game.press(">")
            return None, (*tracker.down_stairs[depth], depth)
        if action in ("goto_downstairs", "goto_upstairs"):
            pos = tracker.down_stairs[depth] if action == "goto_downstairs" else tracker.up_stairs[depth]
            return self.travel(*pos) or self.arrived(), None
        if action in ("goto_downstairs_2", "goto_upstairs_2"):
            pool = tracker.all_down if action == "goto_downstairs_2" else tracker.all_up
            main = tracker.down_stairs.get(depth) if action == "goto_downstairs_2" else tracker.up_stairs.get(depth)
            pos = next(p for p in sorted(pool.get(depth, ())) if p not in (main, (x, y)))
            return self.travel(*pos) or self.arrived(), None
        m = re.fullmatch(r"goto_([IF])(\d+)", action)
        if m:
            t = (self.items if m.group(1) == "I" else self.feats)[int(m.group(2)) - 1]
            r = self.travel(t["x"], t["y"]) or self.arrived()
            bl = game.obs["blstats"]
            if self.rev >= 16 and m.group(1) == "I" and not game.done and (int(bl[0]), int(bl[1])) == (t["x"], t["y"]):
                self._looked = None
                self.look()
                took = self.rev >= 17 and any(re.match(r"[a-zA-Z$] - ", part) for t_ in self.walk_msgs
                                              for part in t_.split("  "))
                if not self.here and not took:  # rev 16: a pet carried it off, or a monster picked it up
                    r += " (the item is no longer here: a pet or a monster must have taken it)"
            return r, None
        if action == "explore_auto":
            return (self.explore_auto3() if self.rev >= 3 else self.explore_auto()), None
        if action == "search_hidden":
            return (self.search_hidden3() if self.rev >= 3 else self.search_hidden()), None
        if action == "kick_door":
            return (self.kick_door3() if self.rev >= 3 else self.s._kick_door()), None
        if action == "search_here" and self.rev >= 3:
            return self.search_turns(), None
        if action == "search_here":
            for k in "15s":
                game.press(k)
            tracker.searched[(depth, x, y)] = tracker.searched.get((depth, x, y), 0) + 15
            ok, msgs = self.settle()
            return "(searched 15 turns) " + (" | ".join(msgs) or "nothing found"), None
        if action == "rest_full":
            return self.rest_full(), None
        m = re.fullmatch(r"(open|close)_door_(\w+)", action)
        if m and m.group(1) == "open" and self.rev >= 3:
            return self.open_door3(m.group(2)), None
        if m:
            game.press("o" if m.group(1) == "open" else "c")
            game.press(A.DIRS[m.group(2)][2])
            ok, msgs = self.settle()
            if self.rev >= 10 and any("door resists" in t for t in msgs):
                msgs.append("(closing a door fails now and then: try again)")
            return " | ".join(msgs), None
        if action == "eat_food":
            if A.best_food(obs) is None:
                return "(no safe food in the pack)", None
            return self.s._eat_food(), None
        if action == "eat_corpse_here":
            return self.eat_corpse_here(), None
        if action == "pick_up_all":
            self.picking = self.rev >= 6
            game.press(",")
            for _ in range(5):
                screen = A.screen_text(game.obs)
                if "Pick up what?" in screen or re.search(r"\(\d+ of \d+\)|\(end\)", screen):
                    if self.rev >= 3:  # everything but statues and boulders
                        picks = (menu_entries(screen) if self.rev >= 5 else
                                 re.findall(r"^\s*([a-zA-Z]) - (.*)$", screen, re.M))
                        for letter, text in picks:
                            if not re.search(r"\b(statue|boulder)\b", text):
                                game.press(letter)
                        game.press(">" if re.search(r"\((\d+) of (?!\1)\d+\)", screen) else "\r")
                        continue
                    game.press(",")  # select everything on this page
                    game.press("\r")
                    continue
                if self.rev >= 3 and re.search(r"statue|boulder", A.screen_text(game.obs).splitlines()[0]) \
                        and "pick" in A.screen_text(game.obs).splitlines()[0].lower():
                    game.press("n")
                break
            ok, msgs = self.settle()
            self.picking = False
            self._looked = None
            return " | ".join(msgs), None
        if action == "loot" and self.rev >= 8:
            return self.loot_all(), None
        if action == "loot":
            game.press(chr(ord("l") | 0x80))
            top = A.screen_text(game.obs).splitlines()[0]
            if "loot it?" in top:
                game.press("y")
            return A.screen_text(game.obs).splitlines()[0], None
        if action == "pay":
            game.press("p")
            if self.rev >= 5:
                for _ in range(20 if self.rev >= 14 else 4):
                    top = A.screen_text(game.obs).splitlines()[0]
                    if self.rev >= 14 and re.search(r"itemized", top, re.I):
                        game.press("n")  # rev 14: "Itemized billing?" (capital I): no, pay for everything at once
                    elif self.rev >= 14 and "--More--" in top:
                        game.press("\r")
                    elif re.search(r"Pay\?|\[yn", top) and "itemized" not in top:
                        game.press("y")
                    elif "itemized" in top:
                        game.press("n")
                    else:
                        break
            ok, msgs = self.settle()
            if self.rev >= 13:
                game.press("\x12")  # rev 13: redraw (no game time) so the inventory's unpaid tags are current
            return " | ".join(msgs), None
        if action == "dip_for_excalibur":
            sword = next(l for l, oc, t in self.inventory_items(obs) if "long sword" in t and "weapon in hand" in t)
            game.press(chr(ord("d") | 0x80))
            game.press(sword)
            top = A.screen_text(game.obs).splitlines()[0]
            if "into the fountain" in top:
                game.press("y")
            ok, msgs = self.settle()
            if self.rev >= 17:
                joined = " ".join(msgs)
                if "feeling of loss" in joined:
                    msgs.append("(\"A feeling of loss\" is harmless: the water tried to lift a curse the sword "
                                "didn't have)")
                if re.search(r"stream of snakes|snake", joined) and not game.done:
                    n = sum(1 for m_ in self.scan_monsters(game.obs) if m_["name"] == "water moccasin")
                    msgs.append(f"(WATER MOCCASINS: {n} in view, fast and poisonous, and more can hide under items. "
                                "Don't trade blows where several reach you: a doorway or corridor lets them come "
                                "one at a time; they respect Elbereth, which can't be written on the fountain)")
                if not msgs:
                    msgs.append("(nothing happened this time: no Excalibur, no harm seen. Once in a while a silent "
                                "dip curses the sword, which changes nothing while you keep wielding it)")
            return " | ".join(msgs), None
        m = re.fullmatch(r"(eat|wield|wear|take_off|put_on|remove|quaff|read|apply|drop)_(\w)", action)
        if m:
            return self.item_command(m.group(1), m.group(2)), None
        raise ValueError(f"unknown harness v3 action {action!r}")

    def pick_up_one(self, text):
        """Rev 13: from the pick-up menu take only the entry matching text."""
        game = self.game
        self.picking = self.rev >= 14  # rev 14: you chose this item: a heavy load is accepted
        game.press(",")
        want = re.sub(r"^(an?|the|\d+) ", "", text)
        got = None
        for _ in range(5):
            screen = A.screen_text(game.obs)
            if not ("Pick up what?" in screen or re.search(r"\(\d+ of \d+\)|\(end\)", screen)):
                break
            for letter, t in menu_entries(screen):
                if got is None and (t == text or re.sub(r"^(an?|the|\d+) ", "", t) == want or want in t):
                    game.press(letter)
                    got = t
            game.press(">" if re.search(r"\((\d+) of (?!\1)\d+\)", screen) else "\r")
        ok, msgs = self.settle()
        self.picking = False
        return " | ".join(msgs) or ("(picked up)" if got else "(that item was not in the pick-up list)")

    def unlock(self, d):
        """Rev 10: apply a key (lock pick, credit card) to the box here (d None) or the door in direction d."""
        game = self.game
        bl = game.obs["blstats"]
        depth, x, y = int(bl[12]), int(bl[0]), int(bl[1])
        key = next(l for l, oc, t in self.inventory_items(game.obs) if oc == nh.TOOL_CLASS
                   and re.search(r"\b(skeleton key|lock pick|credit card|key)\b", t))
        game.press("a")
        game.press(key)
        for _ in range(6):
            top = A.screen_text(game.obs).splitlines()[0]
            if "direction" in top.lower():
                game.press("." if d is None else A.DIRS[d][2])
            elif re.search(r"[Uu]nlock (it|the)", top):
                game.press("y")
            elif re.search(r"\block (it|the)\?|[Ll]ock it\?", top) and "nlock" not in top:
                game.press("n")
            elif re.search(r"There is .* here; (?!unlock)", top) or "[ynq]" in top:
                game.press("n")
            else:
                break
        ok, msgs = self.settle()
        joined = " ".join(msgs)
        if "succeed" in joined:
            if d is None:
                self.locked_box.discard((depth, x, y))
            else:
                dx, dy, _ = A.DIRS[d]
                self.locked.discard((depth, x + dx, y + dy))
        return " | ".join(msgs) or "(working on the lock: try again if it stopped)"

    def note_zap(self, letter, msgs):
        """Rev 9: a wand that did nothing is empty (wresting may still get one last charge out of it)."""
        if any("Nothing happens" in t for t in msgs) and not any("wrest" in t for t in msgs):
            t = next((t for l, oc, t in self.inventory_items(self.game.obs) if l == letter and oc == nh.WAND_CLASS), None)
            if t:
                self.empty_wands.add((letter, t) if self.rev >= 19 else t)

    def pick_up_food(self):
        """Rev 9: from the pick-up menu take only the food (lichen and lizard corpses too, never other corpses)."""
        game, picked = self.game, []
        game.press(",")
        for _ in range(5):
            screen = A.screen_text(game.obs)
            if not ("Pick up what?" in screen or re.search(r"\(\d+ of \d+\)|\(end\)", screen)):
                break
            for letter, text in menu_entries(screen):
                if (FOOD_RE12 if self.rev >= 12 else FOOD_RE).search(text):
                    game.press(letter)
                    picked.append(text)
            game.press(">" if re.search(r"\((\d+) of (?!\1)\d+\)", screen) else "\r")
        ok, msgs = self.settle()
        self._looked = None
        return " | ".join(msgs) or ("(picked up: " + "; ".join(picked) + ")" if picked else "(no food picked up)")

    def loot_all(self):
        """Rev 8: open the box or chest here and take everything out (the menus answered by rule)."""
        game, msgs = self.game, []
        game.press(chr(ord("l") | 0x80))
        for _ in range(12):
            screen = A.screen_text(game.obs)
            top = screen.splitlines()[0]
            entries = menu_entries(screen, gold=self.rev >= 16)  # rev 16: a box's gold too
            find = lambda pat: next((l for l, t in entries if re.search(pat, t)), None)
            if "--More--" in screen:
                msgs.append(top.replace("--More--", "").strip())
                game.press("\r")
            elif "loot it?" in top:
                game.press("y")
            elif "Do what with" in screen and find(r"take something out"):
                game.press(find(r"take something out"))
                if self.rev < 14 or "Do what with" in A.screen_text(game.obs):
                    game.press("\r")  # rev 14: the menu takes one choice and closes by itself
            elif "Take out what type" in screen and (find(r"Auto-select every item") or find(r"All types")):
                if self.rev >= 15 and find(r"All types"):
                    game.press(find(r"All types"))  # rev 15: see the items, so gray stones can be left
                else:
                    game.press(find(r"Auto-select every item") or find(r"All types"))
                game.press("\r")
            elif "Take out what" in screen and entries:
                for l, t in entries:
                    if self.rev >= 15 and re.search(r"\b(gray stones?|loadstone)\b", t):
                        msgs.append(f"(left in the box: {t} - a gray stone may be a LOADSTONE, which can't be "
                                    "dropped once picked up)")
                        continue
                    game.press(l)
                game.press(">" if re.search(r"\((\d+) of (?!\1)\d+\)", screen) else "\r")
            elif re.search(r"\[[a-zA-Z :]*q?\]", top) and "Do what" in top:
                game.press("o")
            else:
                break
        ok, m = self.settle()
        self._looked = None
        return " | ".join([t for t in msgs + m if t][-6:]) or "(nothing happened)"

    def item_command(self, verb, letter):
        game = self.game
        key = {"eat": "e", "wield": "w", "wear": "W", "take_off": "T", "put_on": "P", "remove": "R", "quaff": "q",
               "read": "r", "apply": "a", "drop": "d"}[verb]
        game.press(key)
        for _ in range(6):
            top = A.screen_text(game.obs).splitlines()[0]
            if re.search(r"There (?:is|are) .* here; (?:eat|drink|quaff)", top) or "Drink from the fountain" in top \
                    or "Dip it into" in top:
                game.press("n")  # not the thing on the floor / the fountain: the item from the pack
                continue
            if top.startswith("What do you want to"):
                game.press(letter)
                continue
            if "ring-finger" in top:
                worn = [t for _, oc, t in self.inventory_items(game.obs) if "on left hand" in t]
                game.press("r" if worn else "l")
                continue
            if self.rev >= 3 and top.startswith("Improvise?"):
                game.press("y")  # improvising is what scares monsters (a tooled horn) or charms them (a flute, harp)
                continue
            if self.rev >= 3 and top.startswith("What tune are you playing"):
                game.press("\x1b")
                continue
            break
        ok, msgs = self.settle()
        if self.rev >= 3 and ok and verb in ("read", "quaff", "apply"):
            msgs += self.clear_display()
        return " | ".join(msgs) or "(done)"

    def clear_display(self):
        """Rev 3: a detection scroll or potion shows the map and waits for a key without a --More--; Escape closes it
        (and does nothing otherwise)."""
        self.game.press("\x1b")
        ok, m = self.settle()
        return m

    def arrived(self):
        if self.rev >= 22:  # rev 22: "There is an open door here." came from a square passed on the way
            bl = self.game.obs["blstats"]
            here = self.tracker.under_me.get((int(bl[12]), int(bl[0]), int(bl[1])))
            door = here in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY}
            keep = [t for t in self.walk_msgs if door or not re.fullmatch(
                r"There is an? (open |broken )?door(way)? here\.", t.strip())]
            return ("(arrived) " + " | ".join(keep[-3:])).strip()
        return ("(arrived) " + " | ".join(self.walk_msgs[-3:])).strip() if self.rev >= 3 else "(arrived)"

    def eat_corpse_here(self):
        game = self.game
        game.press("e")
        for _ in range(8):
            top = A.screen_text(game.obs).splitlines()[0]
            m = re.search(r"There (?:is|are) (.*) here; eat (?:it|one)\?", top)
            if m:
                game.press("y" if "corpse" in m.group(1) else "n")
                continue
            if top.startswith("What do you want to eat"):
                game.press("\x1b")
                return "(no corpse here to eat)"
            break
        ok, msgs = self.settle()
        for _ in range(3 if self.rev >= 3 else 0):  # rev 3: interrupted with nothing near: go on eating
            if not ok or not any("You stop eating" in t for t in msgs[-3:]) or self.hostiles_within(self.game.obs, 6):
                break
            game.press("e")
            top = A.screen_text(game.obs).splitlines()[0]
            if not re.search(r"There is .*corpse here; eat it\?", top):
                game.press("\x1b")
                break
            game.press("y")
            ok, m = self.settle()
            msgs += ["(went on eating)"] + m
        return " | ".join(msgs[:8]) or "(eating)"

    def travel(self, tx, ty):
        """Walk to (tx, ty), going on through harmless messages. Returns a message if stopped short, else None."""
        if self.rev >= 3:
            r, self.walk_msgs = self.walk({(tx, ty)})
            return None if r is None else (r + " " + " | ".join(self.walk_msgs[-4:])).strip()
        game, tracker = self.game, self.tracker
        depth = int(game.obs["blstats"][12])
        watch = Watch(self)
        msgs = []
        for _ in range(4):
            here = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
            if here == (tx, ty):
                return None
            self.s._walk_to(game.obs, tx, ty, depth)
            ok, m = self.settle()
            msgs += m
            if not ok:
                return "(stopped) " + " | ".join(msgs)
            now = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
            why = watch.check(m)
            if why:
                return f"(stopped: {why}) " + " | ".join(msgs)
            if now == (tx, ty):
                return None
            if now == here:
                tracker.failed[f"goto_{tx}_{ty}"] = tracker.step
                return "(could not get there) " + " | ".join(msgs)
        return "(stopped on the way) " + " | ".join(msgs)

    def explore_auto(self):
        game, tracker = self.game, self.tracker
        depth = int(game.obs["blstats"][12])
        watch = Watch(self)
        downs0, msgs, hops = A.n_downstairs(game.obs), [], 0
        for _ in range(10):
            obs = game.obs
            targets = [t for t in A.exploration_targets(obs, tracker) if "LOCKED" not in t[3]]
            if not targets:
                msgs.append("(no unexplored exits left, except locked doors)" if A.exploration_targets(obs, tracker)
                            else "(no unexplored exits left)")
                break
            _, tx, ty, _ = targets[0]
            here = (int(obs["blstats"][0]), int(obs["blstats"][1]))
            self.s._walk_to(obs, tx, ty, depth)
            hops += 1
            ok, m = self.settle()
            msgs += m
            if not ok:
                break
            if any("diagonally" in t for t in m):  # a doorway: step straight first, then go on
                self.step_straight(tx, ty)
                ok, m2 = self.settle()
                m += m2
            bl = game.obs["blstats"]
            pet_block = any(re.search(r"swap places|in the way|Pardon me", t) for t in m)
            if (int(bl[0]), int(bl[1])) == here and not any("door opens" in t for t in m) and not pet_block:
                tracker.bad_targets.add((depth, tx, ty))
            why = watch.check(m)
            if why:
                msgs.append(f"(stopped: {why})")
                break
            if A.n_downstairs(game.obs) > downs0:
                msgs.append("(found a downstairs)")
                break
        return f"(explored {hops} stretch(es)) " + " | ".join(msgs)

    def step_straight(self, tx, ty):
        """One orthogonal step toward (tx, ty), for when a diagonal step out of or into a doorway is refused."""
        game = self.game
        bl = game.obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        sx, sy = (tx > x) - (tx < x), (ty > y) - (ty < y)
        for dx, dy in ((sx, 0), (0, sy)):
            if (dx or dy) and self.passable_at(game.obs["glyphs"], x + dx, y + dy):
                game.press(next(k for ddx, ddy, k in A.DIRS.values() if (ddx, ddy) == (dx, dy)))
                return True
        return False

    def hidden_spots(self, obs):
        """Corridor dead ends first (v3 also counts an end whose two neighbours touch each other, the usual shape of a
        corridor's last square), then v2's room walls facing unexplored rock. Spots searched 30+ turns are left out."""
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs = obs["glyphs"]
        covered = [(k[1], k[2]) for k, v in tracker.searched.items() if k[0] == depth and v >= 30]
        done = lambda xx, yy: any(max(abs(xx - cx), abs(yy - cy)) <= 1 for cx, cy in covered)
        dist, _ = self.bfs(glyphs, (x, y))
        ends = []
        for (xx, yy), d in dist.items():
            if A.cmap_at(glyphs, xx, yy) not in A.CORRIDORS or tracker.searched.get((depth, xx, yy), 0) >= 30:
                continue  # a search only finds what is next to you: a dead end counts only when searched from itself
            nb = [(xx + dx, yy + dy) for dx, dy, _ in A.DIRS.values() if self.passable_at(glyphs, xx + dx, yy + dy)]
            if len(nb) <= 1 or (len(nb) == 2 and max(abs(nb[0][0] - nb[1][0]), abs(nb[0][1] - nb[1][1])) == 1):
                ends.append((d, xx, yy))
        out = [(xx, yy, "corridor dead end") for _, xx, yy in sorted(ends)]
        out += [s_ for s_ in A.hidden_spots(obs, tracker) if s_[2] != "corridor dead end"]
        return out

    def search_hidden(self):
        """Walk to the best spot for a hidden passage and search 15 turns there. Unlike v2, the chosen spot is kept
        until it has been searched 30 turns, even when the list of spots is re-ordered from the new position."""
        game, tracker = self.game, self.tracker
        bl = game.obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        target = getattr(tracker, "hidden_target", None)
        if not target or target[0] != depth or tracker.searched.get((depth, target[1], target[2]), 0) >= 30:
            spots = self.hidden_spots(game.obs)
            target = (depth, *spots[0]) if spots else (depth, x, y, "spot where you stand")
        tracker.hidden_target = target
        _, sx, sy, kind = target
        if (x, y) != (sx, sy):
            r = self.travel(sx, sy)
            now = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
            if now != (sx, sy):
                if now == (x, y) and not re.search(r"in the way|swap places|Pardon me", r or ""):
                    tracker.searched[(depth, sx, sy)] = 30  # can't get there: another spot next time
                    tracker.hidden_target = None
                return f"(stopped on the way to a {kind}) {r or ''}"
        t0 = int(game.obs["blstats"][20])
        for k in "15s":
            game.press(k)
        ok, m = self.settle()
        turns = int(game.obs["blstats"][20]) - t0  # interruptions ("You stop searching") make it fewer than 15
        tracker.searched[(depth, sx, sy)] = tracker.searched.get((depth, sx, sy), 0) + turns
        return f"(searched {turns} turns at a {kind}) " + (" | ".join(m) or "nothing found")

    def elbereth_check(self, watch, msgs):
        """Rev 6: on an intact Elbereth, scared monsters next to you don't matter; a new monster in view, damage, a new
        status, hunger or a smudged engraving do (a monster that arrives may shoot, breathe or ignore Elbereth)."""
        obs = self.game.obs
        bl = obs["blstats"]
        if int(bl[10]) < watch.hp:
            return "you were hurt"
        if int(bl[21]) > watch.hunger:
            return "hunger changed"
        if int(bl[25]) & ~watch.cond & STATUS_BITS:
            return "new status effect"
        blind22 = self.rev >= 22 and int(bl[25]) & nh.BL_MASK_BLIND
        if not blind22:  # rev 22: blind, the engraving can't be read (and feeling for it takes a turn)
            self._looked = None
            self.look()
            if self.engraving.strip().lower() != "elbereth":
                return "the Elbereth engraving is smudged"
        now = self.scan_monsters(obs)
        ign = [m for m in now if m["status"] == "hostile" and m["dist"] <= 8
               and "IGNORES ELBERETH" in " ".join(self.tags(obs, m))]
        if self.rev >= 22:  # rev 22: one standing far off stopped every 5-turn search; only when it is near or closing
            ign = [m for m in ign if m["dist"] <= 3 or m["dist"] < watch.dist0.get(m["name"], 99)]
        if ign:
            return "a monster that ignores Elbereth is in view"
        counts = Counter(m["name"] for m in now if m["status"] == "hostile")
        new = [n for n, c in counts.items() if c > watch.hostiles.get(n, 0)]
        if new and self.rev >= 10:
            # rev 10: scared monsters milling around come and go; only one not seen for 30 moves is news
            step, depth = self.tracker.step, int(bl[12])
            new = [n for n in new if step - self.recent.get((depth, n), (-10**9,))[0] > 30
                   and any(m["name"] == n and m["dist"] <= 15 for m in now)]
        if new:
            return f"new monster in view: {new[0]}"
        return None

    def rest_full(self):
        game = self.game
        bl = game.obs["blstats"]
        depth, x, y, t0 = int(bl[12]), int(bl[0]), int(bl[1]), int(bl[20])
        on_elbereth = self.engraving.strip().lower() == "elbereth"
        watch = Watch(self)
        msgs = []
        batch = "5s" if on_elbereth else "20s"
        if self.rev >= 36 and any(k[0] == depth and n in TROLLS and max(abs(k[1] - x), abs(k[2] - y)) <= 3
                                  for k, n in self.obj_body.items()):
            batch = "s"  # rev 36: a troll corpse is close - check after every turn (opus-g440: one revived mid-rest)
        while int(game.obs["blstats"][20]) - t0 < 300:
            bl = game.obs["blstats"]
            hp = int(bl[10])
            if hp >= int(bl[11]):
                break
            for k in batch:
                game.press(k)
            ok, m = self.settle()
            msgs += m
            if not ok:
                break
            bl = game.obs["blstats"]
            if int(bl[10]) < hp:
                msgs.append("(stopped: you were hurt)")
                break
            if on_elbereth and self.rev >= 6:
                why = self.elbereth_check(watch, m)
                if why:
                    msgs.append(f"(stopped: {why})")
                    break
            elif on_elbereth:
                self._looked = None
                self.look()
                if self.engraving.strip().lower() != "elbereth":
                    msgs.append("(stopped: the Elbereth engraving is smudged)")
                    break
                if any("IGNORES ELBERETH" in " ".join(self.tags(game.obs, m_)) for m_ in self.hostiles_within(game.obs, 8)):
                    msgs.append("(stopped: a monster that ignores Elbereth is in view)")
                    break
                if int(bl[21]) > watch.hunger:
                    msgs.append("(stopped: hunger changed)")
                    break
            else:
                why = watch.check([t for t in m if "You stop searching" not in t])
                if why:
                    msgs.append(f"(stopped: {why})")
                    break
        bl = game.obs["blstats"]
        return f"(rested {int(bl[20]) - t0} turns, HP {int(bl[10])}/{int(bl[11])}) " + " | ".join(msgs[-4:])

    def fight(self, mon):
        """Design 5.2: attack until it dies or moves away, HP < 60%, HP < 2x the biggest hit, a new adjacent hostile,
        a new status effect, a weapon/theft message or a 'You feel' message. The first blow is a plain move."""
        game = self.game
        bl = game.obs["blstats"]
        x, y, maxhp = int(bl[0]), int(bl[1]), int(bl[11])
        hp0 = int(bl[10])
        tx, ty = mon["x"], mon["y"]
        key = next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (tx - x, ty - y))
        crowd = sum(1 for m in self.scan_monsters(game.obs) if m["dist"] == 1 and m["status"] == "hostile")
        cond0 = int(bl[25])
        self.fight_at = (int(bl[12]), tx, ty)
        self.fight_name = mon["name"]
        msgs, swings, biggest = [], 0, 0
        is_mon = lambda g: (nh.glyph_is_monster(g) or nh.glyph_is_invisible(g)
                            or (self.rev >= 7 and nh.glyph_is_swallow(g)))
        for _ in range(12):
            g = int(game.obs["glyphs"][ty, tx])
            if (not is_mon(g) or nh.glyph_is_pet(g)) and self.rev >= 5 \
                    and swings and (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) == (x, y):
                same = [m_ for m_ in self.scan_monsters(game.obs)
                        if m_["dist"] == 1 and m_["status"] == "hostile" and m_["name"] == mon["name"]]
                if same:  # it stepped aside (bees, ants): keep after it
                    tx, ty = same[0]["x"], same[0]["y"]
                    if self.rev >= 19:
                        self.fight_at = (int(bl[12]), tx, ty)  # rev 19: its corpse will lie here, not where it stood
                    key = next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (tx - x, ty - y))
                    g = int(game.obs["glyphs"][ty, tx])
            if not is_mon(g) or nh.glyph_is_pet(g):
                if self.rev >= 16 and swings:
                    msgs.append(f"(stopped: the {mon['name']} moved out of reach)")
                break
            if self.rev >= 20 and swings and nh.glyph_is_monster(g) and mon["p"] is not None and not (
                    int(game.obs["blstats"][25]) & nh.BL_MASK_HALLU):
                now = nh.permonst(nh.glyph_to_mon(g)).mname
                if now != mon["name"]:
                    msgs.append(f"(stopped: a {now} now stands where the {mon['name']} was)")
                    break
            hp_before = int(game.obs["blstats"][10])
            if swings == 0:
                game.press(key)  # a plain move: it asks "Really attack?" about a peaceful monster
            else:
                game.press("F")
                game.press(key)
            swings += 1
            ok, m = self.settle()
            msgs += m
            if not ok or any("not attacked" in t for t in m):
                break
            stuck = next((re.search(r"You cannot escape from (?:the )?([^!]+)!", t) for t in m
                          if "You cannot escape from" in t), None) if self.rev >= 26 else None
            if self.rev >= 27 and any(re.search(r"was poisoned|You feel (very )?(weaker|sick)", t) for t in m) and not (
                    self.rev >= 30 and (self.poison_res(game.obs) or any("poison doesn't seem to affect" in t for t in m))):
                msgs.append("(stopped: you were POISONED - about 1 poisoning in 30 kills outright whatever your HP: "
                            "choose again)")
                break
            if stuck and stuck.group(1).strip() != mon["name"]:
                # rev 26: held by a mimic, blows at another monster only struggle (12 wasted tries, 9 HP)
                msgs.append(f"(stopped: the {stuck.group(1).strip()} is HOLDING you - while it does, the game lets you "
                            "attack only IT: fight that one, or zap or throw at the other)")
                break
            bl = game.obs["blstats"]
            hp = int(bl[10])
            biggest = max(biggest, hp_before - hp)
            if (int(bl[0]), int(bl[1])) != (x, y) or any(re.search(
                    r"\b(kill|destroy)(s|ed)?\b" if self.rev >= 24 else r"\b(kill|destroy)", t) for t in m):
                break  # (rev 24: "The killer bee stings!" is not a kill - every fight with one ended after one swing)
            weak = (self.rev >= 8 and mon["p"] is not None and mon["p"].mlevel <= (5 if self.rev >= 9 else 3)
                    and mon["name"] not in MULTI_ATTACK and not mon["p"].mflags1 & M1_POIS
                    and mon["name"] not in EXPLODES and (self.rev < 9 or mon["p"].mmove <= 12))
            if self.rev >= 9 and int(bl[25]) & nh.BL_MASK_HALLU:
                weak = False  # the name is made up
            if self.rev >= 12 and weak and (mon["p"].mlevel > 3 or any(
                    t.startswith("USES ITEMS") for t in self.tags(game.obs, mon))):
                weak = False  # rev 12: armed humanoids and level 4-5 monsters hit too hard for the 35% rule
            le = self.rev >= 9  # rev 9: exactly 60% stops too
            if self.rev >= 29 and hp * 5 <= maxhp * 3 and hp < hp_before:
                # rev 29: only when this round cost HP (sleeping zoo and throne-room monsters stopped every swing),
                # and with the same figure as the view's TOGETHER line
                others = [o for o in self.scan_monsters(game.obs) if o["dist"] == 1 and o["status"] == "hostile"]
                if len(others) >= 2:
                    msgs.append(f"(stopped: {len(others)} hostile monsters are beside you, this round cost "
                                f"{hp_before - hp} HP and you are at {hp}/{maxhp})")
                    break
            elif self.rev == 28 and hp * 5 <= maxhp * 3:
                # rev 28: below 60% with two or more others beside you, every round is a new decision (opus-g99 fought
                # two rounds from 16/34 with three rats on it and was left at 9)
                others = [o for o in self.scan_monsters(game.obs) if o["dist"] == 1 and o["status"] == "hostile"]
                if len(others) >= 2:
                    total = sum(self.max_round(o) for o in others if o["p"] is not None)
                    msgs.append(f"(stopped: {len(others)} hostile monsters are beside you and you are at {hp}/{maxhp}"
                                + (f"; together they can do up to about {total} a turn" if total else "") + ")")
                    break
            if self.rev >= 19 and not weak and hp0 * 5 <= maxhp * 3:
                # rev 19: you chose to fight below 60%: go on until it has cost another 15% of your maximum, or 1/3 is
                # reached (stopping after every swing made each blow a whole action)
                if hp <= hp0 - maxhp * 15 // 100 or (hp * 3 <= maxhp and (self.rev < 20 or hp < hp0)):
                    msgs.append(f"(stopped: this fight has cost {hp0 - hp} HP; you are at {hp}/{maxhp})")
                    break
            elif ((hp * 20 <= maxhp * 7) if le else (hp * 20 < maxhp * 7)) if weak else \
                    ((hp * 5 <= maxhp * 3) if le else (hp * 5 < maxhp * 3)):
                msgs.append("(stopped: HP below 35%)" if weak else "(stopped: HP below 60%)")
                break
            if biggest and hp < 2 * biggest:
                msgs.append(f"(stopped: HP {hp} is less than twice the biggest hit, {biggest})")
                break
            if self.rev >= 22:
                if hp0 * 5 > maxhp * 3 and (hp0 - hp) * 4 >= maxhp:
                    # rev 22: 26 of 55 HP to a rothe, 58 of 113 inside an engulfer, before the 60% line was reached
                    msgs.append(f"(stopped: this fight has cost {hp0 - hp} HP, a quarter of your maximum; you are at "
                                f"{hp}/{maxhp} - choose again)")
                    break
                turned = next((t for t in m if re.search(r"changes into|You (fall asleep|are put to sleep)|You can "
                                                         r"move again|You are frozen|summons help", t)), None)
                if turned:
                    msgs.append("(stopped: " + ("it changed form - a were-creature's ANIMAL form is the one whose "
                                                "bite gives lycanthropy" if "changes into" in turned else
                                                "it called other animals to help" if "summons" in turned else
                                                "you were asleep or frozen for a while and it kept hitting") + ")")
                    break
            if self.rev >= 16 and (mon["name"] in MAX_HIT or (self.rev >= 20 and mon["name"] in MAX_HIT20)
                                   or (self.rev >= 24 and MAX_HIT24.get(mon["name"], 0) >= 15)) \
                    and mon["p"] is not None:
                per_turn = MAX_HIT.get(mon["name"], 0) * max(mon["p"].mmove, 12) // (15 if self.fast else 12)
                if self.rev >= 19:
                    per_turn = self.max_round(mon)
                if hp <= per_turn:
                    msgs.append(f"(stopped: HP {hp} - the {mon['name']} can do up to {per_turn} in one turn)")
                    break
            if int(bl[25]) & ~cond0 & STATUS_BITS:
                msgs.append("(stopped: new status effect)")
                break
            if self.rev >= 9:
                if self.rev >= 17 and any(re.search(r"was hidden under|hiding under", t) for t in m):
                    msgs.append("(stopped: a monster that was hiding under an item has joined in)")
                    break
                skill = r"|more confident in your" if self.rev >= 17 else ""  # rev 17: a skill message is no alarm
                odd = next((t for t in m if not re.search(r"not affected|You feel (a little )?(better|worse)" + skill, t)
                            and not (self.rev >= 12 and re.search(r"mild chill|You feel a mild", t))
                            and re.search((r"corrode|\brusts|\brusty|\brots|burns?\b|stuck to you|stole|steals|seduces|"
                                           r"charms you|You feel|feverish|turns? to flee") if self.rev >= 18 else
                                          (r"corrode|rusts|rusty|rots|burns?\b|stuck to you|stole|steals|seduces|"
                                           r"charms you|You feel|feverish|turns? to flee"), t)), None)
                if odd and self.rev >= 29 and "to flee" in odd and not re.search(
                        r"corrode|rust|rots|burn|stuck to you|stole|steals|seduces|charms you|You feel|feverish", odd) \
                        and nh.glyph_is_monster(int(game.obs["glyphs"][ty, tx])):
                    odd = None  # rev 29: it "turns to flee" but is still there (a speed-1 fungus, a cornered blob)
                if odd:
                    msgs.append(f"(stopped: {odd[:60]})")
                    break
            elif any(re.search(r"corrode|rust|stuck to you|stole|steals|seduces|You feel", t) for t in m):
                msgs.append("(stopped: something happened)")
                break
            if sum(1 for m_ in self.scan_monsters(game.obs) if m_["dist"] == 1 and m_["status"] == "hostile") > crowd:
                msgs.append("(stopped: another monster is next to you)")
                break
        return f"({swings} attack(s)) " + " | ".join(msgs)

    def approach(self, mon):
        game = self.game
        watch = Watch(self)
        msgs = []
        for _ in range(12):
            obs = game.obs
            bl = obs["blstats"]
            x, y = int(bl[0]), int(bl[1])
            now = next((m for m in self.scan_monsters(obs) if m["name"] == mon["name"]
                        and max(abs(m["x"] - mon["x"]), abs(m["y"] - mon["y"])) <= 3), None)
            if now is None:
                return "(lost sight of it) " + " | ".join(msgs)
            mon = now
            if now["dist"] <= 1:
                return "(next to it) " + " | ".join(msgs)
            dist, parent = self.bfs(obs["glyphs"], (x, y))
            goals = [(dist[(now["x"] + dx, now["y"] + dy)], (now["x"] + dx, now["y"] + dy))
                     for dx, dy, _ in A.DIRS.values() if (now["x"] + dx, now["y"] + dy) in dist]
            if not goals:
                return "(no path to it) " + " | ".join(msgs)
            node = min(goals)[1]
            while parent.get(node) not in (None, (x, y)):
                node = parent[node]
            if parent.get(node) is None:
                return "(no path to it) " + " | ".join(msgs)
            g = int(obs["glyphs"][node[1], node[0]])
            if nh.glyph_is_monster(g) or nh.glyph_is_invisible(g):
                return "(a monster is in the way) " + " | ".join(msgs)  # never attack by walking
            game.press(next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (node[0] - x, node[1] - y)))
            ok, m = self.settle()
            msgs += m
            if not ok:
                break
            why = watch.check(m)
            if why and why != "a monster is next to you":
                return f"(stopped: {why}) " + " | ".join(msgs)
            if (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) == (x, y):
                return "(blocked) " + " | ".join(msgs)
        return " | ".join(msgs) or "(walked)"

    def flee(self):
        """Step away from the threats, preferring the way to the upstairs; stop on the upstairs, when clear, or
        when cornered."""
        game, tracker = self.game, self.tracker
        msgs, steps = [], 0
        for _ in range(10):
            obs = game.obs
            bl = obs["blstats"]
            x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
            hp0, cond0 = int(bl[10]), int(bl[25])  # numbers now: NLE updates the blstats array in place
            threats = [m for m in self.scan_monsters(obs) if m["status"] in ("hostile", "unknown")]
            near = [m for m in threats if m["dist"] <= 6]
            if not near:
                msgs.append("(no monster near any more)")
                break
            up = tracker.up_stairs.get(depth) if depth > 1 else None
            if up == (x, y):
                msgs.append("(on the upstairs)")
                break
            up_dist = self.bfs(obs["glyphs"], up)[0] if up else {}

            def threat_dist(p):
                return min(max(abs(p[0] - m["x"]), abs(p[1] - m["y"])) for m in near)
            cur = threat_dist((x, y))
            best = None
            for d, (dx, dy, k) in A.DIRS.items():
                p = (x + dx, y + dy)
                if not self.passable_at(obs["glyphs"], *p):
                    continue
                g = int(obs["glyphs"][p[1], p[0]])
                if nh.glyph_is_monster(g) or nh.glyph_is_invisible(g):
                    continue
                if dx and dy and (A.cmap_at(obs["glyphs"], *p) in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY}
                                  or tracker.under_me.get((depth, x, y)) in A.OPEN_DOORS | {A.DOORWAY}):
                    continue
                td = threat_dist(p)
                if td < cur:
                    continue
                score = (up_dist.get(p, 999) if up else 0, -td)
                if best is None or score < best[0]:
                    best = (score, k)
            if best is None:
                msgs.append("(cornered: no step gets you away)")
                break
            game.press(best[1])
            steps += 1
            ok, m = self.settle()
            msgs += m
            if not ok or int(game.obs["blstats"][12]) != depth:
                break
            if int(game.obs["blstats"][25]) & ~(cond0 if self.rev >= 2 else int(bl[25])) & STATUS_BITS:
                msgs.append("(stopped: new status effect)")
                break
            if (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) == (x, y):
                msgs.append("(could not move)")
                break
            if self.rev >= 2 and int(game.obs["blstats"][10]) < hp0:
                msgs.append("(stopped: hit while fleeing, the monster is keeping up)")
                break
        return f"(fled {steps} step(s)) " + " | ".join(msgs[-5:])

    def engrave_test(self, letter):
        """Rev 15: engrave with an unknown wand and report what the game said (the engrave-ID trick)."""
        game, msgs = self.game, []
        game.press("E")
        for _ in range(12):
            screen = A.screen_text(game.obs)
            top = screen.splitlines()[0]
            if "write with" in top:
                game.press(letter)
            elif "add to the current engraving" in top:
                game.press("n")
            elif "--More--" in screen:
                msgs.append(top.replace("--More--", "").strip())
                game.press("\r")
            elif self.rev >= 32 and top.startswith("For what do you wish"):
                wish = self.wish_text()  # rev 32: a wand of WISHING (opus-g105 lost the Castle wand's only wish here)
                for c in wish:
                    game.press(c)
                game.press("\r")
                msgs.append(f"(the wand is WISHING: it asked for a wish and the test answered \"{wish}\")")
            elif re.search(r"What do you want to \w+.* here\?", top):
                game.press("x")
                game.press("\r")
            elif re.match(r"Do you want to|Call (a|an|the) ", top) or re.search(r"\[[yn]", top):
                game.press("\x1b")
            else:
                break
        ok, m = self.settle()
        self._looked = None
        out = " | ".join(t for t in msgs + m if t) or "(no message: a wand that does nothing visible when engraved)"
        if self.rev >= 16 and not game.done:
            t = next((t for l, oc, t in self.inventory_items(game.obs) if l == letter and oc == nh.WAND_CLASS), None)
            joined = " ".join(msgs + m)
            hint = next((h for pat, h in ENGRAVE_HINTS if re.search(pat, joined)), None)
            if self.rev >= 19 and re.search(r"bullet holes", joined):
                hint = "MAGIC MISSILE (2d6 to everything in a line)"
            if self.rev >= 32 and "the wand is WISHING" in joined:
                hint = "WISHING (each zap is a wish; zap_<l>_here)"
            if self.rev >= 18 and re.search(r"self-knowledgeable", joined):
                hint = "ENLIGHTENMENT (shows your attributes; harmless, no use in a fight)"
                for _ in range(4):  # its attribute pages
                    if re.search(r"--More--|\(end\)|\(\d+ of \d+\)|Current Attributes", A.screen_text(game.obs)):
                        game.press("\x1b")
            if t and unidentified(t, "wand"):
                hint = hint or (SILENT_WAND if not re.search(r"wrest|out of charges|Nothing happens", joined)
                                and not re.search(r"(gravel|bugs out|lightning|burn|engrave|melt)", joined)
                                and not (self.rev >= 19 and len(re.sub(r"You (write|wipe out|engrave)[^.]*\.|\s", "",
                                                                       joined)) > 0) else None)
                if hint:
                    self.wand_hints[wand_key(t)] = hint
                    out += f" (engrave-test result for {wand_key(t)}: {hint})"
        return out

    def engrave_elbereth(self):
        game = self.game
        game.press("E")
        for _ in range(15):
            screen = A.screen_text(game.obs)
            top = screen.splitlines()[0]
            if "write with" in top:
                game.press("-")
            elif "add to the current engraving" in top:
                game.press("n")
            elif "--More--" in screen:
                game.press("\r")
            elif re.search(r"What do you want to (write|engrave|burn|scribble)", top):
                for c in "Elbereth":
                    game.press(c)
                game.press("\r")
            else:
                break
        ok, msgs = self.settle()
        bl = game.obs["blstats"]
        self.elbereth_at = (int(bl[12]), int(bl[0]), int(bl[1]))
        self._looked = None
        self.look()
        if self.rev >= 3 and int(bl[25]) & nh.BL_MASK_BLIND:
            head = ("(engraved while blind: you can't read it back, so it may or may not say Elbereth; letters often "
                    "come out wrong when blind)")
        elif self.engraving.strip().lower() == "elbereth":
            head = "(Elbereth engraved)"
        elif self.engraving and self.rev >= 8 and getattr(self, "_retrying", 0) < (2 if self.rev >= 9 else 1) \
                and int(bl[10]) * 3 >= int(bl[11]) and not (self.rev >= 10 and any(
                    m["dist"] == 1 and m["status"] in ("hostile", "unknown") for m in self.scan_monsters(game.obs))
                    and not (self.rev >= 22 and int(bl[10]) * 2 >= int(bl[11]) and not getattr(self, "_retrying", 0))):
            # (rev 22: with a monster next to you and HP 50%+, one retry: choosing it again costs the same turn)
            self._retrying, first = getattr(self, "_retrying", 0) + 1, self.engraving
            try:
                r = self.engrave_elbereth()  # rev 8: one more try at once (rev 9: up to two more)
            finally:
                self._retrying -= 1
            return f'(the first try came out as "{first}"; tried again) ' + r
        elif self.engraving:
            head = f'(the engraving came out as "{self.engraving}", which does not count: try again)'
            if self.rev >= 12:
                near = any(m["dist"] == 1 and m["status"] in ("hostile", "unknown") for m in self.scan_monsters(game.obs))
                head = head[:-1] + ("; retried once with a monster next to you: choose again if HP allows)"
                                    if near and self.rev >= 22 and getattr(self, "_retrying", 0) else
                                    "; not retried automatically while a monster is next to you)" if near else
                                    "; already retried automatically)" if getattr(self, "_retrying", 0) else
                                    "; not retried automatically at low HP)" if int(bl[10]) * 3 < int(bl[11]) else
                                    "; the automatic retries are used up)")
            elif self.rev >= 10:
                head = head[:-1] + "; not retried automatically while a monster is next to you)"
        elif self.rev >= 16 and game.done:
            head = "(the game ended while engraving)"
        elif self.rev >= 16:
            head = ("(no engraving appeared: something interrupted it - the screen showed: "
                    + A.screen_text(game.obs).splitlines()[0][:80] + ")")
        else:
            head = "(engraving failed)"
        return head + (" " + " | ".join(msgs) if msgs else "")

    def after24(self, msg):
        m = re.search(r"You turn into an? ([^!.]+)[!.]", msg or "")
        self._looked = None  # look at the square again after every action (two books dropped on an altar in one game
        #                      turn were not listed: the rev 23 reset sat inside a branch that didn't always run)
        if re.search(r"\b(You drop|lands on the altar|hits the altar|falls? (off|to the|around)|slips? (from|off)|"
                     r"break out of)", msg or "") and not self.game.done:
            # what you dropped (or what fell off you) lies on your own square: the view only looked at the floor
            # after stepping onto an item, so books dropped on an altar and armor shed by a polymorph went unlisted
            bl = self.game.obs["blstats"]
            self.dropped_at = (int(bl[12]), int(bl[0]), int(bl[1]))
        if self.rev >= 25 and not self.game.done:
            bl = self.game.obs["blstats"]
            here = (int(bl[12]), int(bl[0]), int(bl[1]))
            if self.rev >= 27 and re.search(r"You feel (especially )?healthy|The poison doesn't seem to affect you|"
                                            r"You seem unaffected by the poison", msg or ""):
                self.pois_res = True
            if self.heavy_squeeze and re.search(r"\bYou drop\b", msg or ""):
                self.heavy_squeeze = False  # lighter now: tight diagonal gaps are tried again
            if "Closed for inventory" in (msg or ""):
                self.shut_shop = getattr(self, "shut_shop", set()) | {here[0]}
            if re.search(r"mysterious force prevents you from teleporting|You feel disoriented for a moment", msg or ""):
                self.no_tele = getattr(self, "no_tele", set()) | {here[0]}
            felt = re.findall(r"You feel here (.*?)\.(?:\s|$)", msg or "")
            if felt and int(bl[25]) & nh.BL_MASK_BLIND:
                self.felt = (here, felt)  # the walk already felt it: no extra feel_here turn
        if m:
            self.poly_msg = m.group(1).strip()
        elif re.search(r"You return to \w+ form", msg or ""):
            self.poly_msg = None

    def after(self, msg_text):
        """Bookkeeping after any action: corpses, Luck, #enhance."""
        if self.rev >= 24:
            self.after24(msg_text)
        if self.rev >= 32:
            if re.search(r"glows? (blue|white) for a moment", msg_text):
                self.empty_wands.clear()  # a wand was recharged (opus-g103: wand m stayed "empty" for three legs)
            if re.search(r"You (kill|destroy) Medusa|Medusa is (killed|destroyed)|Medusa turns to stone", msg_text):
                self.medusa_dead = True
        game = self.game
        if game.done:
            return
        obs = game.obs
        msgs = [t for t in re.split(r" \| ", msg_text) if t] + [A.screen_text(obs).splitlines()[0]]
        self.record_deaths(obs, msgs)
        turn = int(obs["blstats"][20])
        joined = " ".join(msgs)
        if self.rev >= 8:
            bl = obs["blstats"]
            depth, x, y = int(bl[12]), int(bl[0]), int(bl[1])
            self.last_msgs = joined
            if "fountain dries up" in joined:
                self.tracker.under_me[(depth, x, y)] = 19  # plain floor now
            fell = self.rev >= 18 and self.last_pos is not None and self.last_pos[0] != depth
            if fell and re.search(r"trap door|gaping hole|hole under you", joined) and getattr(
                    self, "step_from", None) and self.step_from[0] == self.last_pos[0]:
                self.fall_traps.add(self.step_from)  # rev 18: the hole is on the level you left, where you last stood
            joined_t = joined
            if self.rev >= 25:  # "The red naga hatchling triggers a trap" 4 squares off is not a trap under you
                joined_t = re.sub(r"\b(?:The|An?|Your) [^.!]*?\b(?:triggers|is caught|falls into|is hit by|"
                                  r"escapes|is enveloped|is burned)\b[^.!]*[.!]", " ", joined)
            if self.rev >= 33:  # rev 32's own "(stopped: ... crosses a known trap ...)" marked the square stood on
                joined_t = re.sub(r"\((?:stopped|passed on the way|explored|arrived|searched|out of the pit)[^()]*\)",
                                  " ", joined_t)
            if re.search(r"\btrap\b|cloud of gas|You fall into|shoots out at you|You are caught|squeaky board|"
                         r"gush of water|A trap door|tower of flame|You step onto", joined_t) and not (
                    self.rev >= 14 and re.search(r"You find an? [a-z ]+(trap|mine|board|hole)\b", joined)) and not fell:
                self.trap_mem.add((depth, x, y))
            if self.rev >= 18:
                if self.rev >= 23 and re.search(r"wriggle free|You are released|rips? (you )?free", joined):
                    self.bear_at = None  # rev 23: free, even if the same action's earlier pulls said "caught"
                elif re.search(r"bear trap closes on your|You are caught in a bear trap|cannot pull your .* out of the "
                               r"bear trap", joined):
                    self.bear_at = (depth, x, y)
                elif self.bear_at != (depth, x, y) or re.search(r"You (finally )?(pull|escape|free)", joined) or (
                        self.rev >= 23 and re.search(r"wriggle free|You are released|rips? (you )?free", joined)):
                    self.bear_at = None
                if re.search(r"You (kill|destroy) it!", joined):
                    shown = {m["name"] for m in self.scan_monsters(obs)}
                    for k in [k for k, v in self.recent.items() if k[0] == depth and k[1] not in shown
                              and self.tracker.step - v[0] <= 6 and (_find(k[1]) is None or _find(k[1]).mmove <= 3)]:
                        del self.recent[k]  # the slow monster thrown at out of sight is dead
            if self.rev >= 14:
                found = re.findall(r"You find an? ([a-z ]*(?:trap|land mine|squeaky board|hole|web|pit))", joined)
                if found:  # a trap found by searching lies next to you; if no ^ shows, it is under an item there
                    gl = obs["glyphs"]
                    shown = any(A.cmap_at(gl, x + dx, y + dy) in TRAPS for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                                if dx or dy)
                    if not shown:
                        for dx in (-1, 0, 1):
                            for dy in (-1, 0, 1):
                                if (dx or dy) and nh.glyph_is_object(int(gl[y + dy, x + dx])):
                                    self.trap_mem.add((depth, x + dx, y + dy))
                                    self.trap_names[(depth, x + dx, y + dy)] = found[0] + " (maybe, under the items)"
                if re.search(r"Who was that Maud|Thinking of Maud|forget everything else|Your mind releases itself",
                             joined):
                    self.tracker.visited.clear()  # rev 14: the map is forgotten: so is what the harness had explored
                    self.tracker.searched.clear()
                    self.bad.clear()
                    self.terrain_seen.clear()
            for name in re.findall(r"(?:kill|destroy)\w* (?:the |it)?([A-Za-z -]+?)!", joined):
                self.recent.pop((depth, name.strip()), None)
            if self.rev >= 44:
                for name in re.findall(r"[Tt]he ([a-zA-Z][a-zA-Z' -]*?) (?:picks up|zaps) (?:an? |\d+ |the )?"
                                       r"[a-zA-Z -]*wand", joined):
                    self.wand_takers.add((depth, name.strip()))
            if self.rev >= 23:
                self._looked = None  # rev 23: look again after every action (a fast kill takes no game turn, so the
                #                      engraving you fought on and the corpse you ate were shown as still there)
                for name in self.dead_names(joined):
                    self.recent.pop((depth, name), None)  # exploded lights and spheres, shapechangers, fallers
                    self.still.pop((depth, name), None)
            if self.rev >= 22:
                for name in re.findall(r"[Tt]he ([a-z][a-zA-Z' -]+?) is (?:killed|destroyed)", joined):
                    self.recent.pop((depth, name.strip()), None)  # killed by your pet or a trap
                self.invis = getattr(self, "invis", {})
                for name in re.findall(r"\binvisible ([a-z][a-zA-Z' -]+?)(?:'s\b| (?:hits|misses|bites|swings|turns|is|"
                                       r"was|picks|throws|zaps|wields|thrusts|kicks|claws|strikes|escapes|reads|"
                                       r"drinks|just)\b|[!.,])", joined):
                    if _find(name.strip()) is not None:
                        self.invis[(depth, name.strip())] = self.tracker.step
                if re.search(r"\b[a-zA-Z$] - ", joined):
                    self.felt = None  # something was picked up: what was felt here is out of date
                # the game says "You feel purified" when lycanthropy is cured: a prayer that only healed HP left it
                if re.search(r"You feel feverish", joined):
                    self.lycan = True
                elif re.search(r"You feel purified", joined):
                    self.lycan = False
        if self.rev >= 9:
            bl = obs["blstats"]
            depth, x, y = int(bl[12]), int(bl[0]), int(bl[1])
            self.hp_lost = (getattr(self, "hp_shown", None) or int(bl[10])) - int(bl[10])
            if self.rev >= 30 and re.search(r"You (learn|add) |to your repertoire|You know .* (quite )?well already|"
                                            r"knowledge of .* is (keener|restored)|You have .* learned", joined):
                self.spell_news = getattr(self, "spell_news", 0) + 1
            if self.rev >= 29 and re.search(r"You dig a pit in the", joined):
                self.in_pit, self.pit_at = True, (depth, x, y)
            if self.rev >= 29 and re.search(r"here is too hard to dig in|too hard to dig in", joined):
                self.hard_floor.add(depth)
            if re.search(r"fountain (dries up|disappears)|The water's gone", joined):
                self.tracker.under_me[(depth, x, y)] = 19
                self.feat_mem.pop((depth, x, y), None)
            if re.search(r"You fall into a pit|You land on a set of sharp iron spikes|"
                         r"You are still in a pit|still in a pit", joined) or (
                    self.rev >= 12 and re.search(r"(fall|fell) into (a|your|the|an?) .*?pit|into a hole|"
                                                 r"There is a (spiked )?pit here\. .*(still|fall)", joined)):
                self.in_pit = True
                self.pit_at = (depth, x, y)
            if re.search(r"You crawl to the edge of the pit|You float up, out of the pit|out of the pit", joined) or (
                    self.rev >= 20 and re.search(r"You escape a (spiked )?pit|You are released from the trap", joined)
                    and not re.search(r"still in a pit", joined)):
                self.in_pit = False
            if re.search(r"it turns out to be locked|Hmmm, it turns out|is locked\.", joined) and \
                    any(re.search(r"\b(large box|chest)\b", t) for t in self.here):
                self.locked_box.add((depth, x, y))
            if "carrying too much to get through" in joined:
                self.heavy_squeeze = True
        if self.rev >= 10:
            if re.search(r"grabs you|swings itself around you|wraps itself around you|is holding you|"
                         r"You are being crushed|You cannot escape from|You are stuck to", joined):
                self.held = True
            if re.search(r"releases you|You get released|You pull free|You are released|You (kill|destroy)", joined) \
                    or not any(m["dist"] == 1 and m["status"] in ("hostile", "unknown")
                               for m in self.scan_monsters(obs)):
                self.held = False
            if re.search(r"You feel quick|You speed up", joined) or (
                    self.rev >= 17 and re.search(r"get new energy|You are suddenly moving (much )?faster", joined)
                    and getattr(self, "zapped_self", False)):
                self.fast = True
            self.zapped_self = False
            if self.rev >= 15 and re.search(r"For some reason, you cannot drop|You cannot drop .*stone", joined):
                self.stuck_stone = True  # rev 15: a cursed loadstone
            if self.rev >= 15 and re.search(r"like someone is helping you|softly glows amber", joined):
                self.stuck_stone = False  # uncursed
            if "You feel slow" in joined or "You slow down" in joined:
                self.fast = False
            for name in re.findall(r"The ([a-z -]+?) seems to be moving slower", joined):
                self.slowed.add((int(obs["blstats"][12]), name))
        if re.search(r"You murderer|You hear the shrieks|You feel guilty", joined):
            self.luck_bad_until = max(self.luck_bad_until, turn + 3000)
        elif re.search(r"bad luck|You feel like you could be more careful", joined):
            self.luck_bad_until = max(self.luck_bad_until, turn + 1200)
        if self.rev >= 7:  # any remembered slow monster that was just killed next to you
            bl = obs["blstats"]
            for name in re.findall(r"(?:kill|destroy)\w* (?:the |it)?([a-z ]+?)!", joined):
                for key in [k for k, (n, _) in self.slow_mem.items() if k[0] == int(bl[12]) and n == name.strip()
                            and max(abs(k[1] - int(bl[0])), abs(k[2] - int(bl[1]))) <= 2]:
                    if not nh.glyph_is_monster(int(obs["glyphs"][key[2], key[1]])):
                        del self.slow_mem[key]
        elif self.rev >= 6 and re.search(r"(kill|destroy)\w* the floating eye|floating eye (is killed|dies)", joined):
            depth = int(obs["blstats"][12])
            for key in [k for k, (n, _) in self.slow_mem.items() if k[0] == depth and n == "floating eye"]:
                if not nh.glyph_is_monster(int(obs["glyphs"][key[2], key[1]])):
                    del self.slow_mem[key]
        if "Closed for inventory" in joined:
            self.tracker.shop_sound.add(int(obs["blstats"][12]))
            if self.rev >= 7:
                self.closed_signs.add((int(obs["blstats"][12]), int(obs["blstats"][0]), int(obs["blstats"][1])))
        if "more confident in your" in joined:
            self.enhance()

    def enhance(self):
        game = self.game
        for _ in range(5):
            game.press(chr(ord("e") | 0x80))
            screen = A.screen_text(game.obs)
            picks = ([l for l, _ in menu_entries(screen) if l.islower()] if self.rev >= 6
                     else re.findall(r"^\s*([a-z]) - ", screen, re.M))
            if "Pick a skill to advance" not in screen or not picks:
                game.press("\x1b")
                break
            game.press(picks[0])
            self.settle()

    # ------------------------------------------------------------------ rev 3: walking and exploring

    def blocks_diag(self, glyphs, depth, x, y):
        """An intact door (open or closed) on this square: no diagonal step into or out of it. Doorless and broken
        doorways allow diagonal steps."""
        return A.cmap_at(glyphs, x, y) in A.OPEN_DOORS | A.CLOSED_DOORS or (x, y) in self.tracker.doors.get(depth, ())

    def is_boulder(self, obs, x, y):
        return re.search(r"\bboulders?$", _txt(obs["screen_descriptions"][y, x])) is not None

    def note_stairs(self, msgs, pos, depth):
        """Rev 5: a walk passed stairs hidden under an item: remember them where they are."""
        tracker = self.tracker
        bl = self.game.obs["blstats"]
        for t in msgs:
            if "staircase down here" in t:
                tracker.enter_level(depth, int(bl[23]))
                tracker.down_stairs[depth] = pos
                tracker.all_down.setdefault(depth, set()).add(pos)
            elif "staircase up here" in t:
                tracker.enter_level(depth, int(bl[23]))
                if self.rev >= 9 and tracker.up_stairs.get(depth) not in (None, pos):
                    tracker.all_up.setdefault(depth, set()).add(pos)  # rev 9: the main upstairs stay the main ones
                    continue
                tracker.up_stairs[depth] = pos

    def update_slow_mem(self, obs, depth):
        """Rev 5: a floating eye that drops out of sight in a dark room is still there (it barely moves): remember it
        for 100 moves, until seen elsewhere or its square is seen empty."""
        step = self.tracker.step
        seen = {}
        for m in self.mons:
            if m["status"] == "hostile" and (m["name"] == "floating eye" or (  # the one that kills you if you bump it
                    self.rev >= 7 and (m["name"] in TOUCH_STONES or (m["p"] is not None and m["p"].mmove < SLOW)))):
                seen[(depth, m["x"], m["y"])] = m["name"]  # rev 7: also molds, lichens and cockatrices
        glyphs = obs["glyphs"]
        for key, (name, at) in list(self.slow_mem.items()):
            d, xx, yy = key
            g = int(glyphs[yy, xx])
            if (d == depth and (key in seen or name in seen.values() or nh.glyph_is_cmap(g)
                                and A.cmap_at(glyphs, xx, yy) in A.FLOORS | A.CORRIDORS and (xx, yy) in self.lit_near(obs)))\
                    or step - at > 100:
                del self.slow_mem[key]
        for key, name in seen.items():
            self.slow_mem[key] = (name, step)

    def lit_near(self, obs):
        bl = obs["blstats"]
        x, y = int(bl[0]), int(bl[1])
        return {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}

    def remembered_slow(self, depth):
        """Rev 5: squares where a remembered slow hostile may still stand (not shown on the map now)."""
        glyphs = self.game.obs["glyphs"]
        return {(xx, yy): name for (d, xx, yy), (name, _) in self.slow_mem.items()
                if d == depth and not nh.glyph_is_monster(int(glyphs[yy, xx])) and not (
                    self.rev >= 15 and (self.corpses.get((d, xx, yy), (None, None))[1] == name
                                        or name in self.corpse_hist.get((d, xx, yy), {})))}

    def floating(self, obs=None):
        """Rev 23: 0 not levitating, 2 levitating from a worn ring or boots (it lasts), 1 from anything else (a
        potion or a spell: it ends without warning)."""
        obs = obs or self.game.obs
        if self.rev < 23 or not int(obs["blstats"][25]) & nh.BL_MASK_LEV:
            return 0
        key = obs["inv_strs"].tobytes()
        if getattr(self, "_lev_key", None) != key:
            self._lev_key = key
            self._lev_worn = any(LEV_WORN.search(t) for _, _, t in self.inventory_items(obs))
        return 2 if self._lev_worn else 1

    def forget_level(self, depth):
        """Rev 23: Dlvl N of the Mines and Dlvl N of the main dungeon are different levels. The tracker forgot the
        old map on arrival, but shops, traps, items, corpses and searched squares stayed (opus-g94 saw Minetown's
        shops and a Mines trap on main-dungeon levels)."""
        if self.rev < 23:
            return
        tr = self.tracker
        for obj, names in ((self, ("corpses", "prev_mons", "seen_piles", "locked", "blocked", "bad", "obj_mem",
                                   "thrown_mem", "slow_mem", "closed_signs", "trap_mem", "trap_names", "bad_glyph",
                                   "locked_box", "feat_mem", "obj_body", "corpse_hist", "i_marks", "fall_traps",
                                   "recent", "still", "slowed", "pile_mem", "terrain_seen", "shop_sq", "no_dig",
                                   "search_skip")),
                           (tr, ("shops", "searched", "shop_sound"))):
            for name in names:
                v = getattr(obj, name, None)
                hit = lambda k: k == depth or (isinstance(k, tuple) and k and k[0] == depth)
                if isinstance(v, dict):
                    for k in [k for k in v if hit(k)]:
                        del v[k]
                elif isinstance(v, set):
                    v -= {k for k in v if hit(k)}

    def poison_res(self, obs):
        """Rev 27: poison resistance the harness can see (worn or recorded from a message)."""
        return getattr(self, "pois_res", False) or any(
            re.search(r"(alchemy smock|amulet versus poison|ring of poison resistance|green dragon scale).*"
                      r"\((being worn|on (left|right) hand)", t) for _, _, t in self.inventory_items(obs))

    def stale_mark(self, x, y):
        """Rev 26: an unseen-monster mark (I) nothing has attacked from for 6+ moves. The game leaves such marks on
        the map until the square is seen empty or struck; walks treated them as monsters for good (opus-g97 lost
        `move_south`, walks and 5 `goto_`s to one)."""
        if self.rev < 26:
            return False
        obs = self.game.obs
        if not nh.glyph_is_invisible(int(obs["glyphs"][y, x])):
            return False
        first = self.i_marks.get((int(obs["blstats"][12]), x, y))
        return first is not None and self.tracker.step - first > 5 and not re.search(
            r"\bIt (hits|bites|misses|stings|touches)", self.last_msgs or "")

    def passable_at(self, glyphs, x, y):
        """A.passable_at, plus (rev 11) a square you have stood on that the map now shows as blank rock: the Rogue
        level and amnesia forget floor you walked."""
        if A.passable_at(glyphs, x, y):
            return True
        if self.rev >= 23 and A.cmap_at(glyphs, x, y) in WET and self.floating() == 2:
            return True  # rev 23: a worn levitation item carries you over water and lava
        return (self.rev >= 11 and A.cmap_at(glyphs, x, y) == 0
                and (x, y) in self.tracker.visited.get(int(self.game.obs["blstats"][12]), ()))

    def bfs(self, glyphs, start):
        """A.bfs over self.passable_at (identical before rev 11)."""
        if self.rev < 11:
            return A.bfs(glyphs, start)
        from collections import deque
        dist, parent = {start: 0}, {start: None}
        q = deque([start])
        while q:
            cx, cy = q.popleft()
            for dx, dy, _ in A.DIRS.values():
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in dist or not self.passable_at(glyphs, nx, ny):
                    continue
                if dx and dy and (A.cmap_at(glyphs, nx, ny) in A.OPEN_DOORS | A.CLOSED_DOORS
                                  or A.cmap_at(glyphs, cx, cy) in A.OPEN_DOORS):
                    continue
                dist[(nx, ny)] = dist[(cx, cy)] + 1
                parent[(nx, ny)] = (cx, cy)
                if self.rev >= 14 and self.is_boulder(self.game.obs, nx, ny):
                    continue  # rev 14: a boulder is reachable (to push) but no way beyond it
                q.append((nx, ny))
        return dist, parent

    def free_dist(self):
        """Rev 5: walking distances over the known map without passing a monster (or a remembered slow one)."""
        from collections import deque
        obs = self.game.obs
        glyphs = obs["glyphs"]
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        hidden = self.remembered_slow(depth)
        H, W = glyphs.shape
        dist = {(x, y): 0}
        q = deque([(x, y)])
        while q:
            cx, cy = q.popleft()
            cdoor = self.blocks_diag(glyphs, depth, cx, cy)
            for dx, dy, _ in A.DIRS.values():
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in dist or not (0 <= nx < W and 0 <= ny < H) or not self.passable_at(glyphs, nx, ny):
                    continue
                if dx and dy and (cdoor or self.blocks_diag(glyphs, depth, nx, ny)):
                    continue
                dist[(nx, ny)] = dist[(cx, cy)] + 1
                g = int(glyphs[ny, nx])
                if (nh.glyph_is_monster(g) and not nh.glyph_is_pet(g)) or (
                        nh.glyph_is_invisible(g) and not self.stale_mark(nx, ny)) or (nx, ny) in hidden:
                    continue  # reachable, but not beyond
                q.append((nx, ny))
        return dist

    def stone_danger(self, depth):
        """Rev 7: squares next to a cockatrice or chickatrice in view or remembered (its touch, or a hiss, can stone)."""
        spots = [(m["x"], m["y"]) for m in self.scan_monsters(self.game.obs)
                 if m["name"] in TOUCH_STONES and m["status"] != "tame"]
        spots += [p for p, n in self.remembered_slow(depth).items() if n in TOUCH_STONES]
        if self.rev >= 14:  # rev 14: these strike or engulf whatever walks past
            spots += [(m["x"], m["y"]) for m in self.scan_monsters(self.game.obs)
                      if m["name"] in ("ochre jelly", "gelatinous cube") and m["status"] != "tame"]
        return {(sx + dx, sy + dy) for sx, sy in spots for dx in (-1, 0, 1) for dy in (-1, 0, 1)}

    def path(self, goals, avoid=True, traps=False, keep_off=False, ignore_hidden=False, boulders_ok=False, dry=None):
        """Shortest walk over the known map from where you stand to any square in goals, as a list of squares (empty
        if you are on a goal), or None. avoid: around non-pet monsters; traps: allow known traps. Boulders, boulders
        that would not move and locked doors are never on the way."""
        from collections import deque
        obs = self.game.obs
        glyphs = obs["glyphs"]
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        doors = self.tracker.doors.setdefault(depth, set())  # doors first seen during this walk count too
        for yy, xx in zip(*(((glyphs >= nh.GLYPH_CMAP_OFF + 13) & (glyphs <= nh.GLYPH_CMAP_OFF + 16)).nonzero())):
            doors.add((int(xx), int(yy)))
        start, goals = (x, y), set(goals)
        if start in goals:
            return []
        hidden = self.remembered_slow(depth) if self.rev >= 5 and not ignore_hidden else {}
        danger = self.stone_danger(depth) if keep_off else set()
        H, W = glyphs.shape
        never = set()
        if self.rev >= 18:  # rev 18: traps that take you off the level are never on a walk's way, even as a last resort
            sd = obs["screen_descriptions"]
            for yy, xx in zip(*((glyphs >= nh.GLYPH_CMAP_OFF) & (glyphs < nh.GLYPH_EXPLODE_OFF)).nonzero()):
                if A.cmap_at(glyphs, int(xx), int(yy)) in TRAPS and re.search(NO_CROSS, _txt(sd[yy, xx])):
                    never.add((int(xx), int(yy)))
            never |= {(tx, ty) for (d_, tx, ty), n_ in self.trap_names.items() if d_ == depth and re.search(NO_CROSS, n_)}
            never |= {(tx, ty) for d_, tx, ty in self.fall_traps if d_ == depth}
        parent = {start: None}
        q = deque([start])
        while q:
            cx, cy = q.popleft()
            cdoor = self.blocks_diag(glyphs, depth, cx, cy)
            for dx, dy, _ in A.DIRS.values():
                nx, ny = cx + dx, cy + dy
                if (nx, ny) in parent or not (0 <= nx < W and 0 <= ny < H) or not self.passable_at(glyphs, nx, ny):
                    continue
                if dx and dy and (cdoor or self.blocks_diag(glyphs, depth, nx, ny)):
                    continue
                if (dx and dy and self.heavy_squeeze and not self.passable_at(glyphs, cx + dx, cy)
                        and not self.passable_at(glyphs, cx, cy + dy)):
                    continue  # rev 8: a gap too tight for your pack
                goal = (nx, ny) in goals
                if (nx, ny) in never:
                    continue
                if (depth, nx, ny) in self.trap_mem and not traps and not goal:
                    continue  # rev 8: a trap went off there (maybe hidden under items)
                g = int(glyphs[ny, nx])
                if (nx, ny) in hidden:
                    continue  # rev 5: a floating eye may stand there unseen: never step onto it
                if not goal:
                    if (nx, ny) in danger or (dry and (nx, ny) in dry):
                        continue
                    if avoid and ((nh.glyph_is_monster(g) and not nh.glyph_is_pet(g)) or (
                            nh.glyph_is_invisible(g) and not self.stale_mark(nx, ny))):
                        continue
                    if not traps and A.cmap_at(glyphs, nx, ny) in TRAPS:
                        continue
                    if (depth, nx, ny) in self.locked and A.cmap_at(glyphs, nx, ny) in A.CLOSED_DOORS:
                        continue
                    if (depth, nx, ny) in self.blocked or (self.is_boulder(obs, nx, ny) and not boulders_ok):
                        continue
                parent[(nx, ny)] = (cx, cy)
                if goal:
                    out = [(nx, ny)]
                    while parent[out[-1]] != start:
                        out.append(parent[out[-1]])
                    return out[::-1]
                q.append((nx, ny))
        return None

    def walk(self, goals, watch=None, max_steps=150):
        """Walk step by step to any square in goals, re-planning after every step. Returns (None, messages) on
        arrival, else (why it stopped, messages)."""
        game = self.game
        watch = watch or Watch(self)
        goals = set(goals)
        msgs, fails, steps, waits = [], 0, 0, 0
        while steps < max_steps:
            obs = game.obs
            bl = obs["blstats"]
            x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
            if (x, y) in goals:
                return None, msgs
            p, via_trap = None, False
            if self.rev >= 32:
                # rev 32: sea monsters reach one square out of the water (a shark took 16 and 18 HP from walks along
                # the moat), so the water's edge is used only when there is no other way; and a walk that can only go
                # on over a known trap stops in front of it ("walks avoid them" was not true as a last resort)
                wet = np.isin(obs["glyphs"] - nh.GLYPH_CMAP_OFF, WET)
                if wet.any() and not int(bl[25]) & nh.BL_MASK_LEV:
                    near = wet.copy()
                    near[1:, :] |= wet[:-1, :]; near[:-1, :] |= wet[1:, :]
                    near[:, 1:] |= near[:, :-1].copy(); near[:, :-1] |= near[:, 1:].copy()
                    edge = {(int(xx), int(yy)) for yy, xx in zip(*near.nonzero())}
                    p = self.path(goals, keep_off=True, dry=edge)
                p = p or self.path(goals, keep_off=True) or self.path(goals)
                if not p:
                    p = self.path(goals, traps=True, keep_off=True) or self.path(goals, traps=True)
                    via_trap = bool(p)
            elif self.rev >= 7:
                p = self.path(goals, keep_off=True) or self.path(goals, traps=True, keep_off=True)
            p = p or self.path(goals) or self.path(goals, traps=True)
            if not p and self.rev >= 5:
                hid = self.remembered_slow(depth)
                if any(gl in hid for gl in goals):
                    return f"(a {hid[next(gl for gl in goals if gl in hid)]} may still stand there unseen)", msgs
            if not p:
                waited = False
                q = self.path(goals, avoid=False, traps=True)
                if q:
                    for qx, qy in q:
                        m = next((m for m in self.scan_monsters(obs) if (m["x"], m["y"]) == (qx, qy)), None)
                        if m and self.rev >= 14 and m["status"] == "peaceful" and waits < 3:
                            waits += 1  # rev 14: a shopkeeper or priest in a doorway steps aside if you wait
                            game.press("s")
                            ok, mm = self.settle()
                            msgs += mm
                            if not ok:
                                return "(stopped: the game asks something)", msgs
                            waited = True
                            break
                        if m:
                            return (f"(no free way: {'the' if m['status'] != 'hostile' else 'a'} {m['status']} "
                                    f"{m['name']} {A.offset_text(m['dx'], m['dy'])} is in the way)"), msgs
                if waited:
                    continue  # re-plan: the peaceful monster may have stepped aside
                if self.rev >= 14 and self.path(goals, avoid=False, traps=True, boulders_ok=True):
                    return ("(boulders block every way there: walking into a boulder with move_ pushes it when the "
                            "square beyond is free)"), msgs
                if self.rev >= 13:
                    hid = self.remembered_slow(depth)
                    q = self.path(goals, avoid=False, traps=True, ignore_hidden=True)
                    spot = next((sq for sq in (q or []) if sq in hid), None)
                    if spot:
                        return (f"(no free way: a {hid[spot]} last seen {A.offset_text(spot[0] - x, spot[1] - y)} "
                                "may still stand in the way, out of sight)"), msgs
                return "(no known way there)", msgs
            nx, ny = p[0]
            gn = int(obs["glyphs"][ny, nx])
            if via_trap and (nx, ny) not in goals and not int(bl[25]) & nh.BL_MASK_LEV and (
                    A.cmap_at(obs["glyphs"], nx, ny) in TRAPS or (depth, nx, ny) in self.trap_mem):
                d_ = next(d for d, (dx, dy, _) in A.DIRS.items() if (dx, dy) == (nx - x, ny - y))
                name = self.trap_names.get((depth, nx, ny)) or _txt(obs["screen_descriptions"][ny, nx]) or "trap"
                return (f"(stopped: the only known way on crosses a known trap, {name}, on the next square {d_}. "
                        f"move_{d_} steps onto it if you accept that; the walk then goes on from the far side)"), msgs
            if self.stale_mark(nx, ny):
                game.press("F")  # strike at the old mark: an empty square loses it, and the walk goes on
                game.press(next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (nx - x, ny - y)))
                ok, m = self.settle()
                msgs += m
                self.i_marks.pop((depth, nx, ny), None)
                if not ok:
                    return "(stopped: the game asks something)", msgs
                if nh.glyph_is_invisible(int(game.obs["glyphs"][ny, nx])) or nh.glyph_is_monster(
                        int(game.obs["glyphs"][ny, nx])):
                    return "(stopped: something unseen really is on the next square - you struck at it)", msgs
                continue
            if self.rev >= 8 and ((nh.glyph_is_monster(gn) and not nh.glyph_is_pet(gn)) or nh.glyph_is_invisible(gn)):
                m_ = next((m for m in self.scan_monsters(obs) if (m["x"], m["y"]) == (nx, ny)), None)
                return (f"(stopped: a {m_['name'] if m_ else 'monster'} stands on the next square; walking would "
                        "attack it)"), msgs
            game.press(next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (nx - x, ny - y)))
            steps += 1
            ok, m = self.settle()
            self.step_from = (depth, nx, ny)  # (rev 18: a hole that opens is on the square stepped onto)
            if self.rev >= 18:
                m = [re.sub(r"\s*Things that are here:\s*", " ", t).strip() for t in m]
                m = [t for t in m if t]
            if self.rev >= 14:  # rev 14: what you saw on squares already left behind
                msgs = [re.sub(r"You see here ([^|]*?)\.(?=\s|$)", r"(passed on the way: \1)", t) for t in msgs]
                if self.rev >= 26:  # "There are many objects here" from a square walked over read as this square's
                    msgs = [re.sub(r"There are (?:several|many) (?:more )?objects here\.", "(passed a pile on the way)", t)
                            for t in msgs]
            msgs += m
            now = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
            if self.rev >= 5:
                self.note_stairs(m, now, int(game.obs["blstats"][12]))
            if not ok:
                return "(stopped: the game asks something)", msgs
            if int(game.obs["blstats"][12]) != depth:
                return "(stopped: level changed)", msgs
            if self.rev >= 8 and now == (x, y) and any("carrying too much to get through" in t for t in m):
                self.heavy_squeeze = True  # tight diagonal gaps are closed to you from now on
                continue
            if self.rev >= 9 and now == (x, y) and any("diagonally" in t and "doorway" in t for t in m):
                # rev 9: an intact door the map did not show as one: no diagonal steps through it from now on
                doors = self.tracker.doors.setdefault(depth, set())
                doors.add((nx, ny) if any("into" in t for t in m) else (x, y))
                continue
            if self.rev >= 9 and now == (x, y) and any("still in a pit" in t for t in m):
                self.in_pit = True
                self.pit_at = (depth, x, y)
                return "(stopped: you are in a pit - step out with move_ first)", msgs
            if any("This door is locked" in t for t in m):
                self.locked.add((depth, nx, ny))
                if self.rev >= 16 and any("Closed for inventory" in t for t in m + msgs[-4:]):
                    self.closed_signs.add((depth, x, y))  # rev 16: at the door, not where the walk ends
                    return ("(the door is locked and marked \"Closed for inventory\": a SHOP door - kicking it in "
                            "angers the shopkeeper; leave it)"), msgs
                if (self.kick_unsafe(depth, nx, ny) if self.rev >= 7 else
                        self.rev >= 5 and (depth in self.tracker.shop_sound or depth in self.tracker.shops)):
                    return ("(the door is locked; a shopkeeper is on this level, so kicking it is unsafe: look for "
                            "another way, e.g. search_hidden)"), msgs
                if self.rev >= 16 and (nx, ny) not in goals and self.path(goals) is not None:
                    msgs.append("(a locked door was in the way: going around it)")
                    continue
                return ("(the door is locked: " + ("unlock_door_<direction> with your key works from the square "
                                                   "next to it, straight on; " if self.rev >= 25 and any(
                    re.search(r"\b(skeleton key|lock pick|credit card|key)\b", t_)
                    for _, _, t_ in self.inventory_items(self.game.obs)) else "") + "kick_door can open it" + (" when no hostile is within 3 squares and "
                        "HP is 60%+" if self.rev >= 8 else "") + ")"), msgs
            if self.rev >= 5 and now == (x, y) and any("solid stone" in t for t in m):
                self.blocked.add((depth, nx, ny))  # an item shown inside solid rock (e.g. an embedded gem)
                if (nx, ny) in goals:
                    return "(that square is solid rock)", msgs
                continue
            if any("boulder" in t and re.search(r"in vain|won't roll|Perhaps that's why|You try to move", t)
                   for t in m):
                self.blocked.add((depth, nx, ny))
                if self.rev >= 46:
                    dn = next((k for k, (ddx, ddy, _) in A.DIRS.items() if (ddx, ddy) == (nx - x, ny - y)), "?")
                    self.stuck.setdefault((depth, nx, ny), {})[dn] = self.tracker.step
                if (nx, ny) in goals:
                    return "(a boulder there won't move)", msgs
                continue
            if now in goals:
                if self.rev >= 4:
                    self.arrive_why = watch.check(m)  # explore_auto stops on it; a goto has arrived anyway
                return None, msgs
            why = watch.check(m)
            if why:
                return f"(stopped: {why})", msgs
            if now == (x, y):
                fails += 0.5 if any(re.search(r"door opens|door resists|is stuck|in the way|swap places|Pardon me",
                                              t) for t in m) else 1
                if fails >= 4:
                    return "(could not get there)", msgs
        return "(stopped: a long walk, look around first)", msgs

    def targets(self, obs, _full=False):
        """Rev 3 exploration targets, nearest first. You always see the 8 squares around you, so a blank square next
        to a square you have stood on is solid rock (or a hidden passage); a known walkable square with a blank
        neighbour you have never been next to may lead somewhere new. Locked doors come last. A target that could
        not be reached is left out for 150 moves."""
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs = obs["glyphs"]
        H, W = glyphs.shape
        visited = tracker.visited.get(depth, set())
        felt = {(vx + dx, vy + dy) for vx, vy in visited for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        dist, _ = self.bfs(glyphs, (x, y))
        filtered = False
        if self.rev >= 5 and not _full:  # targets you can reach without passing a monster first; the rest only if none
            free = self.free_dist()
            if any(p in free for p in dist if p not in visited):
                dist = {p: d for p, d in dist.items() if p in free}
                filtered = True
        shop = self.shop_squares(obs, depth) if self.rev >= 9 else set()
        cands = []
        nunk, mon_exits = {}, []
        for (xx, yy), d in dist.items():
            if d == 0:
                continue
            c = A.cmap_at(glyphs, xx, yy)
            if c in A.CLOSED_DOORS and (depth, xx, yy) in self.locked:
                if self.rev >= 7 and self.kick_unsafe(depth, xx, yy):
                    continue
                if 5 <= self.rev < 7 and (depth in tracker.shop_sound or depth in tracker.shops):
                    continue  # can't be kicked safely: not a way on
                cands.append((d + 1000, xx, yy, "LOCKED door - kick it open (kick_door) or unlock it; NEVER kick "
                                                 "in Minetown or when a shopkeeper is on the level"))
                continue
            if self.rev >= 14:
                b = self.bad.get((depth, xx, yy))
                if (xx, yy) in visited or (b is not None and tracker.step - b < 40
                                           and self.bad_glyph.get((depth, xx, yy)) == int(glyphs[yy, xx])):
                    continue  # rev 14: an unreachable target is tried again soon, or as soon as it changes
            elif (xx, yy) in visited or tracker.step - self.bad.get((depth, xx, yy), -10**9) < 150:
                continue
            if (xx, yy) in shop:
                continue  # rev 9: not a way on, and walking into a shop to look around is pointless
            if self.rev >= 10 and (c in TRAPS or (depth, xx, yy) in self.trap_mem):
                continue  # rev 10: a trap is never somewhere to explore
            if self.rev >= 23 and c in WET:
                continue  # rev 23: while levitating water is a way across, never a place to explore
            g_here = int(glyphs[yy, xx])
            if self.rev >= 8 and ((nh.glyph_is_monster(g_here) and not nh.glyph_is_pet(g_here))
                                  or nh.glyph_is_invisible(g_here)):
                wall = lambda ax, ay: A.cmap_at(glyphs, ax, ay) in A.WALLS
                if self.rev >= 17 and nh.glyph_is_monster(g_here) and (
                        (wall(xx - 1, yy) and wall(xx + 1, yy)) or (wall(xx, yy - 1) and wall(xx, yy + 1))) and any(
                        0 <= xx + dx < W and 0 <= yy + dy < H and A.cmap_at(glyphs, xx + dx, yy + dy) == A.STONE
                        and (xx + dx, yy + dy) not in felt for dx, dy, _ in A.DIRS.values()):
                    # rev 17: a monster standing in a gap in a wall (a doorway) with unexplored squares beyond it
                    mon_exits.append((xx, yy, "doorway", nh.permonst(nh.glyph_to_mon(g_here)).mname))
                continue  # rev 8: never a target under a monster (walking onto it attacks it)
            boulder = c is None and self.is_boulder(obs, xx, yy)
            if (depth, xx, yy) in self.blocked or (boulder and self.rev < 7):
                continue
            unknown = [(xx + dx, yy + dy) for dx, dy, _ in A.DIRS.values()
                       if 0 <= xx + dx < W and 0 <= yy + dy < H and A.cmap_at(glyphs, xx + dx, yy + dy) == A.STONE
                       and (xx + dx, yy + dy) not in felt]
            pile = (self.rev >= 7 and depth not in tracker.down_stairs and c is None and not boulder
                    and nh.glyph_is_object(int(glyphs[yy, xx])) and depth not in tracker.shops
                    and depth not in tracker.shop_sound and depth in self.terrain_seen
                    and not self.terrain_seen[depth][yy, xx])  # the floor under it never seen: stairs may be there
            if not unknown and not pile:
                continue
            nunk[(xx, yy)] = len(unknown)
            if self.rev >= 7 and boulder:
                cands.append((d + 20, xx, yy, "boulder with unexplored space beyond (walking into it pushes it)", d))
                continue
            if not unknown:  # rev 7: items not walked over yet, while the downstairs are missing
                cands.append((d + 300, xx, yy, "item pile not stepped on (stairs can hide under items)", d))
                continue
            kind = ("closed door" if c in A.CLOSED_DOORS else "doorway" if c == A.DOORWAY or c in A.OPEN_DOORS
                    else "corridor" if c in A.CORRIDORS else "dark area" if c == 20
                    else "unseen part of a room" if c in A.FLOORS else
                    ("passage (an item lies there)" if self.rev >= 5 and nh.glyph_is_object(int(glyphs[yy, xx]))
                     else "passage (something is standing there)") if c is None else
                    ("unexplored spot" if self.rev < 30 else "spot"))
            cands.append((d, xx, yy, kind))
        cands.sort(key=lambda c_: c_[:4])
        if self.rev >= 17:  # rev 17: of two exits equally near, the one facing more unexplored squares (the corridor
            # going on, not the square beside the one you came by) - the other is dropped as "the same exit" below
            cands.sort(key=lambda c_: (c_[0], -nunk.get((c_[1], c_[2]), 0), c_[1], c_[2], c_[3]))
            self.mon_exits = mon_exits
        out = []
        for cand in cands:
            d, xx, yy, kind = cand[:4]
            if all(max(abs(xx - tx), abs(yy - ty)) > 2 for _, tx, ty, _ in out):
                if self.rev >= 9 and "LOCKED" not in kind and not (self.path({(xx, yy)}) or self.path(
                        {(xx, yy)}, traps=True) or self.path({(xx, yy)}, avoid=False, traps=True)):
                    self.bad[(depth, xx, yy)] = tracker.step  # rev 9: no way there that a walk would take
                    self.bad_glyph[(depth, xx, yy)] = int(glyphs[yy, xx])
                    continue
                out.append((cand[4] if len(cand) > 4 else d % 1000, xx, yy, kind))
            if len(out) == 4:
                break
        if self.rev >= 9 and not out and filtered:
            return self.targets(obs, _full=True)  # rev 9: a monster in the way doesn't hide every exit
        return out

    def shop_squares(self, obs, depth):
        """Rev 9: squares inside a shop (the room a shopkeeper stands in), remembered per level."""
        known = self.shop_sq.setdefault(depth, set())
        glyphs = obs["glyphs"]
        H, W = glyphs.shape
        for m in self.scan_monsters(obs):
            if m["name"] != "shopkeeper" or m["status"] != "peaceful" or (
                    (m["x"], m["y"]) in known and self.rev < 17):
                continue  # (rev 17: filled again each view: the first look through the door saw only part of the shop)
            if A.cmap_at(glyphs, m["x"], m["y"]) == A.DOORWAY:
                continue  # standing in the door (blocking a pick-axe): the room is the inside neighbour
            seen, stack = {(m["x"], m["y"])}, [(m["x"], m["y"])]
            while stack and len(seen) < 400:
                cx, cy = stack.pop()
                for dx, dy, _ in A.DIRS.values():
                    nx, ny = cx + dx, cy + dy
                    if (nx, ny) in seen or not (0 <= nx < W and 0 <= ny < H):
                        continue
                    c = A.cmap_at(glyphs, nx, ny)
                    if c in A.FLOORS or (c is None and nh.glyph_is_object(int(glyphs[ny, nx]))) or \
                            (c is None and nh.glyph_is_monster(int(glyphs[ny, nx]))):
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if self.rev >= 25 and len(seen) < 400:
                # rev 25: the fill ran out through the door over a pet or an item lying in it, so darts in the
                # corridor and your own pick-axe left outside were "for sale". Keep the room's floor rectangle, and
                # not the square just inside the door (the shopkeeper's own: things there are free).
                floor = [(a, b) for a, b in seen if A.cmap_at(glyphs, a, b) in A.FLOORS]
                if floor:
                    x0, x1 = min(a for a, _ in floor), max(a for a, _ in floor)
                    y0, y1 = min(b for _, b in floor), max(b for _, b in floor)
                    doors = self.tracker.doors.get(depth, set())
                    def by_door(a, b):
                        return any(A.cmap_at(glyphs, a + dx, b + dy) in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY}
                                   or (a + dx, b + dy) in doors for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
                    seen = {(a, b) for a, b in seen if x0 <= a <= x1 and y0 <= b <= y1 and not by_door(a, b)}
                    known -= {(a, b) for a, b in known if not (x0 <= a <= x1 and y0 <= b <= y1) or by_door(a, b)}
            if len(seen) < 400:
                known |= seen
        return known

    def explore_to(self, target, watch):
        """Walk to one exploration target. Returns (why it stopped or None, messages, keep exploring?)."""
        depth = int(self.game.obs["blstats"][12])
        _, tx, ty, kind = target
        self.arrive_why = None
        r, m = self.walk({(tx, ty)}, watch=watch)
        if r is None and self.arrive_why:
            return f"(stopped: {self.arrive_why})", m, False
        if r is None or r.startswith("(stopped"):
            return r, m, r is None
        if "locked" in r:
            return r, m, True
        self.bad[(depth, tx, ty)] = self.tracker.step
        return f"(could not reach the {kind}: {r})", m, "in the way" not in r

    def follow_on(self, watch, hops=12):
        """Rev 10: after reaching an exploration target, keep going while the next unexplored corridor or dark square
        is right ahead (at most 3 steps), so a corridor is followed to its end in one action."""
        msgs, done, n = [], set(), 0
        for _ in range(hops):
            near = [t for t in self.targets(self.game.obs) if t[0] <= 3 and t[1:3] not in done
                    and re.match(r"(corridor|dark area|unseen part of a room|doorway)", t[3])]
            if not near:
                break
            t = min(near)
            done.add(t[1:3])
            r, m, _ = self.explore_to(t, watch)
            msgs += m
            n += 1
            if r:
                return r, msgs
        return (f"(arrived, then followed on {n} more square(s))" if n else None), msgs

    def new_downstairs(self):
        """Rev 9: downstairs on the map that were not known before (known ones coming back into view don't count)."""
        obs, tracker = self.game.obs, self.tracker
        depth = int(obs["blstats"][12])
        known = set(tracker.all_down.get(depth, ())) | {tracker.down_stairs.get(depth)}
        gl = obs["glyphs"]
        return [(int(xx), int(yy)) for yy, xx in zip(*(gl == nh.GLYPH_CMAP_OFF + A.DNSTAIR).nonzero())
                if (int(xx), int(yy)) not in known]

    def explore_auto3(self):
        game = self.game
        watch = Watch(self)
        if self.rev >= 27:  # rev 27: stop when a small valuable item comes into view (reported in four games:
            watch.items0 = set(watch.valuables())  # explore_auto walked on past a wand, a scroll, a spellbook)
        downs0, msgs, hops, skip = A.n_downstairs(game.obs), [], 0, set()
        t0 = int(game.obs["blstats"][20])
        for _ in range(30 if self.rev >= 10 else 10):
            if self.rev >= 10 and hops >= 10 and int(game.obs["blstats"][20]) - t0 >= 40:
                msgs.append("(10 stretches walked: more exits left)")
                break  # rev 10: many short hops (a corridor) count less than 10 long ones
            targets = [t for t in self.targets(game.obs) if "LOCKED" not in t[3] and t[1:3] not in skip]
            if not targets and skip:
                msgs.append("(the other unexplored exits have monsters in the way)")
                break
            if not targets:
                msgs.append("(no unexplored exits left, except locked doors)" if self.targets(game.obs)
                            else "(no unexplored exits left)")
                break
            hops += 1
            r, m, go_on = self.explore_to(targets[0], watch)
            msgs += m
            if r:
                msgs.append(r)
            if r and "in the way" in r:
                skip.add(targets[0][1:3])
                continue
            if not go_on:
                break
            if A.n_downstairs(game.obs) > downs0 and (self.rev < 9 or self.new_downstairs()):
                msgs.append("(found a downstairs)")
                break
        else:
            if self.rev >= 4:
                msgs.append("(10 stretches walked: more exits left)")
        return f"(explored {hops} stretch(es)) " + " | ".join(msgs[-6:])

    def hidden_spots3(self, obs):
        """Rev 3: corridor dead ends (at most one orthogonal neighbour you can walk on: a bend is not an end) and room
        walls facing unexplored rock, nearest first; dead ends count as 40 steps nearer (they usually hide the way on),
        spots already searched 15 turns as 20-25 steps farther, and spots searched 30 turns are left out."""
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        glyphs = obs["glyphs"]
        dist, _ = self.bfs(glyphs, (x, y))
        orth = ((0, 1), (0, -1), (1, 0), (-1, 0))
        scored = []
        def wide_end(xx, yy):
            """Rev 16: the end of a two-wide corridor: its only walkable neighbours fill one corner (side, side,
            diagonal) - the single-neighbour test misses it."""
            nb = {(dx, dy) for dx, dy, _ in A.DIRS.values() if self.passable_at(glyphs, xx + dx, yy + dy)}
            return len(nb) == 3 and any(nb == {(sx, 0), (0, sy), (sx, sy)} for sx in (1, -1) for sy in (1, -1))
        for (xx, yy), d in dist.items():
            if A.cmap_at(glyphs, xx, yy) in A.CORRIDORS and (sum(
                    self.passable_at(glyphs, xx + dx, yy + dy) for dx, dy in orth) <= 1
                    or (self.rev >= 16 and wide_end(xx, yy))):
                done = tracker.searched.get((depth, xx, yy), 0)
                if done < (45 if self.rev >= 22 else 30):
                    scored.append((d - 40 + (25 if done >= (30 if self.rev >= 22 else 15) else 0), xx, yy,
                                   "corridor dead end"))
        for xx, yy, kind in A.hidden_spots(obs, tracker, limit=20):
            if kind != "corridor dead end" and (xx, yy) in dist:
                done = tracker.searched.get((depth, xx, yy), 0)
                if done < 30:
                    scored.append((dist[(xx, yy)] + (20 if done >= 15 else 0), xx, yy, kind))
        # Corridors beside a large unexplored area: a hidden side passage can start anywhere along a corridor.
        H, W = glyphs.shape
        sides, picked = [], []
        for (xx, yy), d in dist.items():
            if A.cmap_at(glyphs, xx, yy) not in A.CORRIDORS or tracker.searched.get((depth, xx, yy), 0) >= 30:
                continue
            best = 0
            for dx, dy in orth:
                if A.cmap_at(glyphs, xx + dx, yy + dy) != A.STONE:
                    continue
                unseen = sum(1 for k in range(2, 14) for side in range(-2, 3)
                             if 0 <= yy + dy * k + dx * side < H and 0 <= xx + dx * k + dy * side < W
                             and A.cmap_at(glyphs, xx + dx * k + dy * side, yy + dy * k + dx * side) == A.STONE)
                best = max(best, unseen)
            if best >= 50:
                sides.append((-best, d, xx, yy))
        for _, d, xx, yy in sorted(sides):
            if all(max(abs(xx - px), abs(yy - py)) >= 3 for px, py in picked):
                picked.append((xx, yy))
                done = tracker.searched.get((depth, xx, yy), 0)
                scored.append((d + 5 + (20 if done >= 15 else 0), xx, yy, "corridor beside unexplored rock"))
        if self.rev >= 7:
            scored = self.rank_spots(glyphs, depth, scored)
        return [(xx, yy, kind) for _, xx, yy, kind in sorted(scored)]

    def rank_spots(self, glyphs, depth, scored):
        """Rev 7: a hidden door or passage leads somewhere unexplored, so rank each spot by how much blank map lies
        behind the walls or rock next to it (a 5-wide band reaching 12 squares out), not only by distance. A spot
        searched 10+ turns is ranked much lower; 25+ turns, left out."""
        H, W = glyphs.shape
        out = []
        for sc, xx, yy, kind in scored:
            done = self.tracker.searched.get((depth, xx, yy), 0)
            if self.rev >= 22 and kind == "corridor dead end":  # rev 22: dead ends get 30 turns before anything else
                if done >= 45:
                    continue
                out.append((sc - 210 - 0 + (0 if done < 30 else 240), xx, yy, kind))
                continue
            if done >= 25:
                continue
            behind = 0
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                c = A.cmap_at(glyphs, xx + dx, yy + dy)
                if c != A.STONE and c not in A.WALLS:
                    continue
                behind = max(behind, sum(1 for k in range(2, 14) for side in range(-2, 3)
                                         if 0 <= yy + dy * k + dx * side < H and 0 <= xx + dx * k + dy * side < W
                                         and A.cmap_at(glyphs, xx + dx * k + dy * side, yy + dy * k + dx * side) == A.STONE))
            if behind < 15 and kind != "corridor dead end":
                continue  # explored map behind it: nothing to find there
            base = sc - (20 if done >= 15 else 0) - (25 if done >= 15 and kind == "corridor dead end" else 0)
            if self.rev >= 8 and kind == "corridor dead end":
                base -= 60  # rev 8: a corridor that just stops almost always goes on behind a hidden passage
                if self.rev >= 19 and done < 15:
                    base -= 150  # rev 19: before any room wall, however near the wall is
            out.append((base - behind // 2 + (30 if done >= 10 else 0), xx, yy, kind))
        return out

    def search_hidden3(self):
        game, tracker = self.game, self.tracker
        bl = game.obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        spots = self.hidden_spots3(game.obs)
        if self.rev >= 16:  # rev 16: not next to a monster (a gas spore or mold stops the walk there every time)
            near = [m for m in self.scan_monsters(game.obs) if m["status"] in ("hostile", "unknown")]
            skip = getattr(self, "search_skip", {})
            spots = [sp for sp in spots if not any(max(abs(m["x"] - sp[0]), abs(m["y"] - sp[1])) <= 2 for m in near)
                     and tracker.step - skip.get((depth, sp[0], sp[1]), -999) >= 40]
        reachable = [sp for sp in spots[:12] if (sp[0], sp[1]) == (x, y) or self.path({(sp[0], sp[1])}, traps=True)]
        if spots and not reachable:
            return self.search_turns("where you stand: monsters block the way to the better spots")
        sx, sy, kind = (reachable or [(x, y, "spot where you stand")])[0]
        if (x, y) != (sx, sy):
            r, m = self.walk({(sx, sy)})
            if r is not None:
                if "in the way" not in r and not r.startswith("(stopped"):
                    tracker.searched[(depth, sx, sy)] = 30  # can't get there: another spot next time
                elif self.rev >= 16:
                    self.search_skip = getattr(self, "search_skip", {})
                    self.search_skip[(depth, sx, sy)] = tracker.step  # rev 16: try another spot for a while
                    if self.rev >= 22 and "in the way" not in r:
                        # rev 22: stopped by a message, an item or a monster that came up, not a blocked way: go
                        # there again after a few moves (opus-g93 searched walls for 40 moves beside the listed
                        # dead end; gas spores and molds no longer stop a walk)
                        self.search_skip[(depth, sx, sy)] = tracker.step - 34
                return f"(stopped on the way to a {kind}) {r} " + " | ".join(m[-3:])
        r = self.search_turns(f"at a {kind}")
        if self.rev >= 22 and kind == "corridor dead end" and "(stopped" not in r and "You find" not in r \
                and not game.done and tracker.searched.get((depth, sx, sy), 0) < 30:
            # rev 22: a dead end hides its way on more often than not, and 15 turns miss it about 1 time in 5
            r += " " + self.search_turns("more at the same dead end")
        return r

    def search_turns(self, where=""):
        game, tracker = self.game, self.tracker
        bl = game.obs["blstats"]
        x, y, depth, t0 = int(bl[0]), int(bl[1]), int(bl[12]), int(bl[20])
        if self.rev >= 5:
            watch, m, why = Watch(self), [], None
            elb = self.rev >= 6 and self.engraving.strip().lower() == "elbereth"
            for _ in range(3):
                for k in "5s":
                    game.press(k)
                ok, mm = self.settle()
                m += mm
                if not ok:
                    why = "the game asks something"
                elif elb:
                    why = self.elbereth_check(watch, mm)
                else:
                    why = watch.check([t for t in mm if not re.search(r"You find|hidden", t)])
                if why or any(re.search(r"You find|hidden", t) for t in mm):
                    break
            if why:
                m.append(f"(stopped: {why})")
        else:
            for k in "15s":
                game.press(k)
            ok, m = self.settle()
        turns = int(game.obs["blstats"][20]) - t0  # interruptions make it fewer than 15
        tracker.searched[(depth, x, y)] = tracker.searched.get((depth, x, y), 0) + turns
        return f"(searched {turns} turns{' ' + where if where else ''}) " + (" | ".join(m) or "nothing found")

    def kick_door3(self):
        game = self.game
        obs = game.obs
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        doors = [(xx, yy) for d, xx, yy in self.locked if d == depth and A.cmap_at(obs["glyphs"], xx, yy) in A.CLOSED_DOORS]
        goals = {}
        for tx, ty in doors:
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                if self.passable_at(obs["glyphs"], tx + dx, ty + dy) and A.cmap_at(obs["glyphs"], tx + dx, ty + dy) \
                        not in A.CLOSED_DOORS:
                    goals[(tx + dx, ty + dy)] = (tx, ty)
        if not goals:
            return "(no locked door you can stand next to)"
        r, m = self.walk(set(goals))
        if r is not None:
            return "(stopped on the way to the locked door) " + r + " " + " | ".join(m[-3:])
        here = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
        tx, ty = goals[here]
        key = next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (tx - here[0], ty - here[1]))
        hp, msgs = int(game.obs["blstats"][10]), []
        for _ in range(8):
            game.press("\x04")
            game.press(key)
            ok, m = self.settle()
            msgs += m
            if (not ok or A.cmap_at(game.obs["glyphs"], tx, ty) not in A.CLOSED_DOORS
                    or int(game.obs["blstats"][10]) < hp or self.hostiles_within(game.obs, 3)
                    or any("shop" in t.lower() for t in m)):
                break
        if A.cmap_at(game.obs["glyphs"], tx, ty) not in A.CLOSED_DOORS:
            self.locked.discard((depth, tx, ty))
        return "(kicked the locked door) " + " | ".join(msgs[-4:])

    def open_door3(self, d):
        """Open a door; a stuck door ("The door resists") is tried again, up to 6 times."""
        game = self.game
        bl = game.obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        dx, dy, key = A.DIRS[d]
        msgs = []
        for _ in range(6):
            game.press("o")
            game.press(key)
            ok, m = self.settle()
            msgs += m
            if not ok or not any("resists" in t or "stuck" in t for t in m) or self.hostiles_within(game.obs, 3):
                break
        if any("This door is locked" in t for t in msgs):
            self.locked.add((depth, x + dx, y + dy))
            if self.rev >= 16 and any("Closed for inventory" in t for t in msgs):
                self.closed_signs.add((depth, x, y))
            msgs.append("(locked: kick_door is offered when it is safe to kick)")
        elif any("resists" in t for t in msgs):
            msgs.append("(the door is stuck, not locked: trying again usually works)")
        return " | ".join(msgs[-4:])

    def awake_crowd(self, obs, mon):
        """Rev 42: the other hostiles within 4 squares of this monster that are not next to you and have moved in
        the last 3 moves (so are awake)."""
        return [m for m in self.scan_monsters(obs) if m["status"] == "hostile"
                and (m["x"], m["y"]) != (mon["x"], mon["y"]) and m["dist"] > 1
                and max(abs(m["x"] - mon["x"]), abs(m["y"] - mon["y"])) <= 4 and self.still_for(m) < 3]

    def approach3(self, mon):
        game = self.game
        watch = Watch(self)
        msgs = []
        for _ in range(12):
            obs = game.obs
            bl = obs["blstats"]
            x, y = int(bl[0]), int(bl[1])
            now = next((m for m in self.scan_monsters(obs) if m["name"] == mon["name"]
                        and max(abs(m["x"] - mon["x"]), abs(m["y"] - mon["y"])) <= 3), None)
            if now is None:
                return "(lost sight of it) " + " | ".join(msgs)
            mon = now
            if now["dist"] <= 1:
                return "(next to it) " + " | ".join(msgs)
            if self.rev >= 22 and now["dist"] == 2 and now["name"] in STEALS and msgs is not None and _ > 0:
                # rev 22: one more step and it reaches you first and steals (opus-g93 lost a dagger and its helm)
                return (f"(stopped 2 squares from the {now['name']}: it steals the moment it touches you - throw or "
                        "zap now, or let it come and fight_ it at once) " + " | ".join(msgs))
            goals = {(now["x"] + dx, now["y"] + dy) for dx, dy, _ in A.DIRS.values()}
            p = self.path(goals)
            if not p:
                return "(no free way to it) " + " | ".join(msgs)
            nx, ny = p[0]
            if self.rev >= 41:
                # the target stands in a crowd (a throne room, a zoo): more wait unseen beside the way in
                crowd = [m for m in self.scan_monsters(obs) if m["status"] == "hostile"
                         and (m["x"], m["y"]) != (now["x"], now["y"]) and m["dist"] > 1
                         and max(abs(m["x"] - now["x"]), abs(m["y"] - now["y"])) <= 4]
                if self.rev >= 42:
                    # rev 42: only awake ones count, and two are enough (fable-g112: refused beside a sleeping court)
                    crowd = self.awake_crowd(obs, now)
                if len(crowd) >= (2 if self.rev >= 42 else 4):
                    return (f"(not walked: the {now['name']} stands among {len(crowd)} other "
                            + ("awake " if self.rev >= 42 else "") + "hostiles, and more may "
                            "wait unseen beside the way in - stay out of their line and let them come to you one at "
                            "a time, or leave) " + " | ".join(msgs))
                # rev 41: never step next to a hostile other than the target (opus-g111 was walked into a throne
                # room's doorway beside an awake ogre king, which put it to sleep with a wand and killed it)
                other = [m for m in self.scan_monsters(obs) if m["status"] == "hostile" and m is not now
                         and (m["x"], m["y"]) != (now["x"], now["y"])
                         and max(abs(m["x"] - nx), abs(m["y"] - ny)) <= 1 and m["dist"] > 1
                         and not (self.rev >= 42 and self.still_for(m) >= 3)]
                if other:
                    return (f"(stopped: the next step would put you next to the {other[0]['name']}"
                            + (f" and {len(other) - 1} more" if len(other) > 1 else "")
                            + " - fight from here, where fewer can reach you, or use a ranged attack) "
                            + " | ".join(msgs))
            game.press(next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (nx - x, ny - y)))
            ok, m = self.settle()
            msgs += m
            if not ok:
                break
            why = watch.check(m)
            if why and why != "a monster is next to you":
                return f"(stopped: {why}) " + " | ".join(msgs)
            if (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) == (x, y):
                return "(blocked) " + " | ".join(msgs)
        return " | ".join(msgs) or "(walked)"
