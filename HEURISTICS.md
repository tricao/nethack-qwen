# NetHack heuristics from strong human players

These are rules of thumb that experienced players repeat in guides, on the NetHack wiki and in forums. They are general
knowledge about NetHack 3.6 (the version NLE runs), not knowledge of any particular game. The short version that relay
players see in their prompt lives in `expert_guide.py`. This file is the longer reference.

Points marked **[harness]** say how a rule applies to this project's action set (`agent.py` / `play_cli.py`).

---

## 1. The overall approach

- **Most deaths are avoidable.** Experienced players say almost every death comes from a known mistake: fighting one
  turn too long, eating the wrong thing, melee with a floating eye, going too deep too fast. Play to *not die* first and
  to progress second.
- **Slow down when something is new.** Before acting on anything unfamiliar (a monster, an item, a fountain, an altar),
  find out what it is. **[harness]** `lookup <monster>` costs no move.
- **Keep an escape route.** Know where the upstairs is. Going up a level is the most reliable escape in the game,
  because most monsters next to you don't follow unless they are adjacent when you climb.
- **Don't dive.** A common safe pace is Dlvl ≤ XP level (some players use Dlvl ≤ XL + 1 early). Monster difficulty
  scales with both depth and your level, and depth outruns a weak character fast. **[harness]** The game enforces
  XL + 2 as a hard limit; the safe pace is tighter than that.

## 2. Combat

- **Retreat early.** Stop fighting at about half HP, not at 1/7. By the time HP is critical, one bad round kills.
- **Fight in corridors and doorways.** In a corridor or a doorway only one or two monsters can reach you. Never fight
  a group in the open.
- **Doorways block diagonal movement**, for you and for monsters. Standing diagonally to a doorway is a way to stop
  some pursuers; standing *in* one means you can only be attacked orthogonally.
- **Never let three monsters surround you.** Back into a corridor before they arrive.
- **Rest before you need to.** Recover HP on or next to the upstairs, then go back. **[harness]** `rest_20` and
  `search_10` are interrupted when something appears.
- **Ranged attacks for the dangerous stuff.** Throw daggers or darts at things you must not touch (floating eyes,
  acid blobs, cockatrices). Multiple daggers thrown with the right skill are a staple of strong players.
- **Elbereth.** Engraving `Elbereth` in the dust (`E`, then `-` for your finger) scares most monsters (not `@` humans,
  minotaurs, shopkeepers, guards or priests). In 3.6 the engraving erodes when you attack while standing on it. Experts
  use it to rest or to escape, not to fight from. **[harness]** There's no engrave action yet.
- **Know when to stop.** If a fight has gone badly twice, the third try usually goes the same way. Leave the monster,
  use another route, or come back several levels stronger.
- **Don't yo-yo on stairs while badly hurt.** Climbing to escape is good. Climbing back down at 1/3 HP into the same
  monster isn't. Rest to full on the safe side first.

## 3. Prayer

- **Prayer is the best emergency button**, but it only works in *real* trouble:
  - major trouble: HP < 1/7 of max (or HP ≤ 5), Weak or Fainting from hunger, turning to stone, strangling,
    food poisoning, illness, lycanthropy, being stuck in a wall;
  - minor trouble (punished, cursed items, blindness and so on) is fixed only when your god is already pleased.
- **Wait about 1,000 turns between prayers.** The real cooldown is random (it's reset to roughly 50–1000 after a
  successful prayer), and it's shorter when you're in major trouble. Prayers 300–600 turns apart sometimes work and
  sometimes fail. Treat an early prayer as a gamble for when nothing else will save you.
- **The first prayer is usually safe from about turn 300** if you're in major trouble.
- **Praying when not in trouble angers your god.** A failed prayer can cost a level, curse items or summon a minion.
- **Luck matters.** Negative Luck makes prayer fail. Ways to lose Luck: killing peaceful monsters, breaking mirrors,
  killing a co-aligned unicorn, cannibalism, and squeezing past or destroying boulders in Sokoban.

## 4. Food and corpses

- **Food is the main limit on long games for careful players.** Pick up all food. Keep rations for emergencies
  and eat fresh corpses the rest of the time.
- **Fresh corpses:** eat them within about 50 turns of the kill. Older corpses risk deadly food poisoning, so pray
  at once if you get "You feel deathly sick". Lichen and lizard corpses never rot.
- **Never eat:**
  - cockatrices or chickatrices (you turn to stone);
  - green slime;
  - your own race (cannibalism): humans if you're human, dwarves if you're a dwarf, and so on;
  - dogs or cats (Luck penalty, unless you're an orc or a Caveman);
  - were-creatures in either form (lycanthropy);
  - Medusa;
  - poisonous corpses (killer bees, soldier ants, kobolds and others) unless you're poison resistant;
  - acidic corpses are safe and can even cure stoning, but they hurt.
- **Useful corpses:**
  - floating eye: telepathy;
  - killer bee or scorpion: a chance of poison resistance;
  - lizard: carry one, since it cures stoning and never rots;
  - newts: a little energy;
  - wraith: a whole experience level.
- **Don't eat when Satiated.** Overeating can make you choke to death.
- **Tins and eggs** are safe ways to carry food, though an egg can be a cockatrice egg.
- **Pray when Weak.** If you're Weak from hunger with no food and prayer is safe, pray: it fixes hunger completely.
- **Minetown** (usually Mines level 3–4 below the branch) often has a food shop. Gold buys rations there.

## 5. Monsters to respect

Use `lookup` first. The usual early killers:

| Monster | Why it's dangerous | What experts do |
|---|---|---|
| Floating eye (blue `e`) | Meleeing it can paralyze you for a long time, and something else kills you | Never melee it. Throw things at it or walk around it. Eat the corpse for telepathy |
| Cockatrice / chickatrice (`c`) | Touching or eating one turns you to stone; its hiss can start stoning | Never fight bare-handed. Carry a lizard corpse or acidic corpse. Keep away |
| Soldier ant, killer bees (`a`) | Fast, and they come in groups | Flee upstairs early. Bees are only safe for poison-resistant characters |
| Dwarf (`h`) with a mattock or pick | One hit can take half your HP early on | Fight only at full HP, or avoid. Dwarves are peaceful to dwarves and often to gnomes |
| Gnome lord or gnome with a wand | Wands of striking, sleep and so on | Kill quickly, or avoid |
| Nymph (`n`), leprechaun (`l`) | Steal items or gold, then teleport away | Kill at range, or avoid. Drop gold before fighting a leprechaun |
| Wererat / werejackal / werewolf | The bite gives lycanthropy | Kill it quickly. Pray to cure lycanthropy (or eat a sprig of wolfsbane) |
| Gas spore (grey `e`) | Explodes for 4d6 when killed in melee | Kill from range or walk away |
| Yellow light | Explodes and blinds you for a long time | Don't melee it. Avoid it, or fight it when you can tolerate blindness |
| Acid blob, molds (`F`), ochre jelly | Passive damage when you hit them | Don't melee. Molds never move, so walk around |
| Homunculus | The bite puts you to sleep | Don't fight one at low HP without sleep resistance |
| Giant beetle, owlbear, soldier, Uruk-hai packs | Heavy damage around Dlvl 5–10 | Fight at full HP in a corridor, or leave |
| Unicorn of another alignment | Fast and hits hard | Don't chase it. Throwing gems at your own alignment's unicorn gives Luck |
| Chameleon | Can turn into anything | Treat it as whatever it currently is, and lookup again when it changes |
| Shopkeeper, priest, watchman | Far stronger than you | Never anger them: no stealing, no attacking, no breaking shop doors |

- **Peaceful monsters:** the game asks "Really attack?" when you move into one. Answer no. Zapping or throwing at a
  peaceful monster angers it with **no** warning. **[harness]** The interface can't currently see whether a monster
  is peaceful, so only use ranged attacks on monsters that have attacked you.

## 6. Items and identification

- **Unknown items are gambles.** Strong players identify before using:
  - **Price-identify** in shops: an item's base price narrows down what it can be.
  - **Altars:** drop items on one to learn whether each is blessed, uncursed or cursed (works at any altar).
  - **Pets:** a pet won't step onto a cursed item ("moves only reluctantly").
  - **Engrave-test wands:** engraving with an unknown wand shows a message that identifies many wand types (digging
    engraves, fire burns, lightning blinds you, and if the engraving vanishes it's teleport, cancellation or make
    invisible).
- **Don't put on unknown rings or amulets.** Cursed teleportitis, hunger, levitation or strangulation can kill or
  trap you.
- **Don't wear unknown armor** unless you can live with it being cursed (it can't be removed). Body armor and cloaks
  are the most common trap.
- **Don't drink from fountains or quaff unknown potions early.** Possible results include water moccasins, a water
  demon, sleep, hallucination and blindness. Wishes from fountains are rare.
- **Don't read unknown scrolls in bad places.** Amnesia, fire, create monster and teleport are common. Some experts
  read-test early, while standing safely in a cleared area.
- **Don't zap unknown wands at monsters** except to save your life. Polymorph can turn a weak monster into a strong
  one, and a ray can bounce back off a wall and hit you.
- **Stay unburdened.** Being Burdened makes you slower and every fight worse. Drop low-value heavy items.
- **A bag** (sack, bag of holding) keeps potions and scrolls safe from fire and cold. Never put a wand of cancellation
  or a bag of tricks into a bag of holding: it explodes.

## 7. Class-specific notes (early game)

- **Valkyrie:** the strongest start (cold resistance, stealth, a good weapon and AC). Lawful: at XL5 or higher, #dip
  a long sword into a fountain to try for Excalibur. Non-lawful characters shouldn't try.
- **Samurai, Barbarian:** strong melee. A Barbarian starts poison resistant.
- **Healer:** very weak in melee. Relies on the wand of sleep, the stethoscope (applying it is free once per turn) and
  the healing spells. Starts with lots of gold, which can buy protection in a temple (see §9). Healers are poison
  resistant, so killer bees are safe experience.
- **Wizard:** Force bolt is the main weapon early. Keep Pw for it, and don't fight in melee.
- **Caveman, Priest, Monk, Knight:** a Priest sees whether every item is blessed or cursed. A Monk fights best
  without a weapon or body armor. A Knight mustn't attack fleeing monsters (alignment penalty).
- **Archeologist, Tourist:** weak starts. A Tourist has an expensive camera (it blinds monsters) and lots of gold;
  shopkeepers overcharge Tourists.

## 8. Levels and branches

- **Gnomish Mines** (entrance on Dlvl 2–4): full of gnomes, dwarves and hill orcs. They're peaceful to gnomes and
  dwarves, and dangerous to others at low level. Minetown has a temple, shops and peaceful watchmen. Mines' End is a
  dead end, so depth comes from the main dungeon.
- **Sokoban** (up from the level after the Oracle): boulder puzzles. It costs Luck if you break the rules (squeeze
  past or destroy boulders, or read scrolls of earth there), so solve it properly or leave it. Its first level has
  lots of food. The prize at the top is a bag of holding or an amulet of reflection.
- **Oracle** (Dlvl 5–9): peaceful centaurs. Don't attack them, and leave the fountains alone.
- **Big Room** (sometimes Dlvl 10–12): one huge room full of monsters. Fight from the stairs.
- **Quest portal** around Dlvl 11–16; the quest needs XL14.
- **Vaults:** a closed 2×2 room of gold. If a guard appears, tell him your real name and follow him out.

## 9. Shops, temples and gold

- **Never break a shop door, steal, dig inside a shop, or let a pet carry unpaid items out** unless you mean to fight
  the shopkeeper, and you can't win that fight early.
- **Signs of a shop:** "Closed for inventory" on the door, or hearing "someone cursing shoplifters" or a cash register.
  Don't kick locked doors on such a level.
- **Buying protection:** donating 400 × your XP level in gold (at XL1, $400) to a temple priest can give a point of AC.
  It's the standard use for early gold. Donating less than 200 × XL can lower your Luck.
- **Gold is otherwise heavy and of little use.** Don't let it make you Burdened.

## 10. Habits

- **Search for hidden passages** at dead ends (search 10–20 turns). A level with no visible way down almost always
  has a hidden door or corridor.
- **Check each new level's layout** before committing deeper. Note the upstairs and the downstairs.
- **Keep notes:** shops, altars, fountains, stashes, dangerous monsters you left alive. **[harness]** YOUR NOTES is
  shared between relay players.
- **Don't let small things snowball.** A minor problem (hunger, a lost weapon, blindness) plus a fight is how most
  long games end. Fix the problem first, then fight.

---

## Appendix: lessons from this project's games

These came from watching Claude and Qwen play in `runs/`. They aren't human advice, but they agree with the rules
above.

- **Food ran out** in most long Healer and Caveman games. Picking up all food and eating fresh kills prevented it.
- **Bounced ray:** a sleep ray zapped at a monster next to a wall bounced back and put the player to sleep, and the
  player died.
- **Peaceful dwarf:** a gnome zapped a peaceful dwarf the interface had listed as a threat. The dwarf turned hostile
  and killed it.
- **Stair yo-yo:** going back down hurt into the same giant bat, and then a homunculus put the player to sleep at
  13 HP.
- **Turning into a rat** (lycanthropy) dropped all armor and weapons. Prayer cured it when it was the only major
  trouble.
- **Stuck players** spent hundreds of moves waiting on one level. Exploring and searching dead ends found the way on.
