"""Standard advice from strong human NetHack players, shown to relay players by `play_cli.py rules`.
Like a human reading the wiki: general knowledge only, nothing about this particular game."""

EXPERT_GUIDE = """
EXPERT GUIDE (standard advice from strong human players):

Pace and depth
- Don't dive: a rough safe pace is Dlvl <= XP level. Nothing stops you going deeper, but past about XP level + 2
  the monsters quickly outclass you.
- Fight in corridors and doorways so only one monster reaches you, and only where nothing can come from behind
  (a doorway with open floor on both sides gets you surrounded). Never fight a group in an open room.
- Always know your escape route (usually the upstairs). Going up a level is the most reliable escape there is.
- Retreat at 1/2 HP, not at 1/7. Most deaths come from staying in a fight one turn too long.

Prayer (your best emergency button)
- Prayer works only when you're in real trouble: HP below 1/7 of max (or 5 or less), Weak/Fainting from hunger,
  stoning, strangling, lycanthropy, food poisoning or illness.
- About 1000 turns between prayers is safe. The real waiting time after a prayer is random and sometimes much
  longer: prayers 300-600 turns apart have both worked and FAILED in these games. A failed prayer costs a level
  or worse and resets the timer, so treat an early prayer as a gamble for when nothing else can save you.
  Praying when NOT in trouble angers your god.
- Bad Luck makes prayer fail: never kill peacefuls, eat cannibal corpses, or break mirrors.

Food (the most common cause of failed long games)
- Eat fresh corpses (under ~50 turns old) of your kills whenever you're not Satiated; keep rations for emergencies.
- Lichen and lizard corpses never rot: carry them. Floating eye corpses give telepathy: eat them (kill with ranged attacks).
- NEVER eat: cockatrice/chickatrice (stoning), green slime, your own race (cannibalism: humans for humans,
  dwarves for dwarves, elves for elves), cats/dogs (bad Luck), were-creatures (lycanthropy),
  anything poisonous unless you're poison resistant, anything acidic when not ill.
- Pick up all food. Minetown (usually Mines level 3-4 below the entrance) often has a food shop and a temple.

Dangerous monsters (use lookup before fighting anything new)
- Never melee a floating eye (blue 'e'): paralysis, then death. Throw things at it or leave it.
- Never touch cockatrices/chickatrices barehanded or eat them. Carry a lizard corpse (cures stoning).
- Nymphs and leprechauns steal: kill them fast or avoid them. Soldier ants ('a') are fast and deadly early: flee upstairs.
- Dwarves ('h') with mattocks or picks hit very hard early: fight them only at full HP.
- Were-creatures ('@' or 'd' wererat/werejackal/werewolf): their bite gives lycanthropy. Prayer cures it.
- Unicorns of your alignment are peaceful; cross-aligned ones are dangerous: keep away.
- Gelatinous cubes paralyze, and so do some other passive monsters: lookup first.

Items
- Unknown potions, scrolls and wands are gambles. Experts identify them safely (price, altars, engraving)
  rather than using them blindly; when in doubt, keep them and don't use them.
- Never zap an unknown wand at yourself, and don't zap one at a monster either unless you're about to die: a wand of
  polymorph turned a giant bat into a silver dragon in these games. Wands of digging can dig sideways or make an escape hole.
- Wear armor you find only after it's known not to be cursed (cursed armor can't be removed).

Shops and doors
- Never kick a locked door that might be a shop door ("Closed for inventory" written on it, or you've heard a shopkeeper
  or "someone cursing shoplifters" on the level): breaking a shop door angers the shopkeeper, who is far stronger than you.
  Use a lock pick / key, #force, or find another way round. Never steal from or attack shopkeepers, priests or the watch.

Branches
- Gnomish Mines: crowded with gnomes, dwarves and hill orcs. Minetown has a temple, shops and peaceful watchmen:
  don't anger them. Mines' End is a dead end: the main dungeon is where depth comes from.
- Sokoban (up from the level after the Oracle): puzzle levels with boulders; it has food and useful items.
  Its stairs lead back DOWN to the main dungeon.
- The Big Room (sometimes Dlvl 10-12) is one huge open room full of monsters: fight from the stairs only.
"""
