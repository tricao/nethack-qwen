"""Wiki-style monster facts for the players: NLE's built-in monster data plus a short list of special dangers.

The numbers (level, speed, AC, flags, resistances) come from NetHack's own monster table via NLE.
NLE doesn't expose attack details, so the special dangers below are written by hand, the kind of
thing a human player would read on the NetHack wiki.
"""
import re

from nle import nethack as nh

# mflags1 / mflags2 / resistance bits (NetHack 3.6 monflag.h)
M1_FLY, M1_REGEN, M1_TPORT, M1_ACID, M1_POIS = 0x1, 0x800000, 0x2000000, 0x8000000, 0x10000000
M2_UNDEAD, M2_WERE, M2_DEMON, M2_SHAPESHIFTER, M2_NASTY, M2_STRONG = 0x2, 0x4, 0x100, 0x4000, 0x2000000, 0x4000000
RESISTS = {0x1: "fire", 0x2: "cold", 0x4: "sleep", 0x8: "disintegration", 0x10: "shock", 0x20: "poison",
           0x40: "acid", 0x80: "petrification"}

# Special dangers by name (substring match, checked in order).
DANGERS = [
    ("lichen", "Sticks to you but is harmless. Its corpse never rots: good emergency food."),
    ("ghoul", "Its claw paralyzes you. Don't eat its corpse."),
    ("mummy", "Its corpse is old meat: don't eat."),
    ("zombie", "Slow; its corpse is old meat: don't eat."),
    ("cockatrice", "Touch/hiss can turn you to STONE. Never melee it bare-handed, never eat it; kill from range."),
    ("chickatrice", "Touch/hiss can turn you to STONE. Never melee it bare-handed, never eat it; kill from range."),
    ("floating eye", "NEVER melee it: its passive gaze paralyzes you for a long time. Kill from range. Eating it grants telepathy."),
    ("soldier ant", "Very fast, bites AND stings (poison) every turn. A top killer of low-level characters: fight from a corridor, retreat early."),
    ("fire ant", "Fast; bite plus fire damage that burns items."),
    ("killer bee", "Fast, poisonous sting (can drain Strength or kill). Comes in swarms: fight from a corridor."),
    ("queen bee", "Strong, poisonous; surrounded by killer bees."),
    ("leocrotta", "Very fast (18) with 3 strong attacks per turn. You can't outrun it; fight from stairs or flee up them."),
    ("acid blob", "Passive acid: hitting it corrodes your weapon and hurts you. Don't melee; it's harmless if left alone."),
    ("green mold", "Passive acid (4d6) when you touch or hit it. Never melee; it can't move."),
    ("brown mold", "Passive COLD (6d4) when you touch or hit it, deadly at low level. Never melee; it can't move."),
    ("yellow mold", "Passive stinging (poison) when you touch it. Never melee; it can't move."),
    ("red mold", "Passive FIRE when you touch it. Never melee; it can't move."),
    ("gas spore", "Explodes for 4d6 when killed. Kill it from range, never in melee."),
    ("nymph", "Steals an item and teleports away. Kill from range or put to sleep."),
    ("leprechaun", "Steals gold and teleports. Drop gold before fighting it."),
    ("werejackal", "Its bite gives you lycanthropy. Never eat its corpse. Pray or eat a sprig of wolfsbane if infected."),
    ("werewolf", "Its bite gives you lycanthropy. Never eat its corpse."),
    ("wererat", "Its bite gives you lycanthropy. Never eat its corpse."),
    ("chameleon", "Shapeshifter: can turn into something far more dangerous at any moment. Be ready to flee."),
    ("wraith", "Touch drains experience levels. Its corpse, eaten, GAINS you a level."),
    ("vampire", "Bite drains experience levels."),
    ("soldier", "Armed humans in groups; dangerous below Dlvl 8."),
    ("dwarf", "Often carries a mattock or axe that hits very hard at low level. Its pick-axe can dig."),
    ("hill orc", "Comes in packs: fight from a corridor."),
    ("uruk-hai", "Strong orcs in packs: fight from a corridor, retreat early."),
    ("gnome lord", "In the Mines may carry wands; gnomes come in crowds."),
    ("giant beetle", "Strong bite (3d6)."),
    ("owlbear", "Grabs and crushes you (2d8 per turn). Don't let it hold you at low HP."),
    ("troll", "Hits hard and comes back to life after dying. Keep it away from its corpse."),
    ("rust monster", "Its touch rusts iron armor and weapons."),
    ("disenchanter", "Hitting it lowers your weapon's enchantment."),
    ("homunculus", "Bite can put you to sleep."),
    ("giant spider", "Fast, strong poisonous bite (2d4 + poison). Very dangerous below XL8."),
    ("snake", "Poisonous bite; often hidden under items."),
    ("water moccasin", "Poisonous bite; often hidden under items."),
    ("cobra", "Poisonous bite and a blinding spit."),
    ("mind flayer", "Sucks out your brain (Intelligence); extremely dangerous. Flee."),
    ("lich", "Casts nasty spells. Flee."),
    ("blue jelly", "Passive COLD when touched. Never melee; it can't move."),
    ("spotted jelly", "Passive acid when touched. Never melee; it can't move."),
    ("ochre jelly", "Engulfs and dissolves (acid). Never melee."),
    ("lurker above", "Engulfs and digests you; often invisible above. Very dangerous."),
    ("trapper", "Engulfs and digests you. Very dangerous."),
    ("purple worm", "Swallows you whole. Flee."),
    ("nalfeshnee", "Demon, very strong."),
    ("xorn", "Phases through walls; hits 4 times per turn."),
    ("gargoyle", "Hard to hit (AC -4) and hits 3 times per turn."),
    ("gelatinous cube", "Touching it or being touched paralyzes you. Don't melee at low level."),
    ("energy vortex", "Engulfs you and shocks; drains energy."),
    ("dust vortex", "Engulfs and blinds you."),
    ("fog cloud", "Engulfs you; mostly harmless."),
    ("lizard", "Its corpse never rots and cures stoning: keep one!"),
]


def _find(name):
    name = name.strip().lower()
    best = None
    for i in range(nh.NUMMONS):
        p = nh.permonst(i)
        if p.mname == name:
            return p
        if best is None and name in p.mname:
            best = p
    return best


def danger_of(mname):
    for key, text in DANGERS:
        if re.search(r"\b" + re.escape(key) + r"\b", mname):
            return text
    return ""


def describe(name, short=False, any_case=False):
    """One monster's facts. short=True gives one line for the in-game display. any_case: the lookup command's
    search, which also finds capitalised names ("Woodland-elf", "Uruk-hai": the plain search lower-cases the
    question and never matched them; views keep the old search so that saved games replay unchanged)."""
    p = _find(name)
    if p is None and any_case:
        low = name.strip().lower()
        ps = [nh.permonst(i) for i in range(nh.NUMMONS)]
        p = next((q for q in ps if q.mname.lower() == low), None) or next((q for q in ps if low in q.mname.lower()), None)
    if p is None:
        return f"No monster named {name!r}."
    f1, f2 = p.mflags1, p.mflags2
    tags = []
    if p.mmove >= 15:
        tags.append("fast")
    if f1 & M1_FLY:
        tags.append("flies")
    if f1 & M1_REGEN:
        tags.append("regenerates")
    if f1 & M1_TPORT:
        tags.append("teleports")
    if f2 & M2_UNDEAD:
        tags.append("undead")
    if f2 & M2_DEMON:
        tags.append("demon")
    if f2 & M2_NASTY:
        tags.append("nasty")
    danger = danger_of(p.mname)
    if short:
        line = f"{p.mname}: level {p.mlevel}, speed {p.mmove} (you: 12), AC {p.ac}, difficulty {p.difficulty}"
        if tags:
            line += f", {', '.join(tags)}"
        return line + (f". {danger}" if danger else "")
    corpse = []
    if f1 & M1_POIS:
        corpse.append("poisonous (may cost Strength/HP unless poison resistant)")
    if f1 & M1_ACID:
        corpse.append("acidic (hurts a little, but safe; cures stoning)")
    if f2 & M2_WERE:
        corpse.append("NEVER eat: lycanthropy")
    if p.mname in ("cockatrice", "chickatrice", "Medusa"):
        corpse.append("NEVER eat: turns you to stone")
    if f2 & M2_UNDEAD and "wraith" not in p.mname:
        corpse.append("old meat: don't eat")
    if f2 & M2_SHAPESHIFTER:
        corpse.append("NEVER eat: polymorphs you")
    conveys = [RESISTS[b] for b in RESISTS if p.mconveys & b]
    if conveys:
        corpse.append("may grant " + "/".join(conveys) + " resistance")
    if "floating eye" in p.mname:
        corpse.append("grants telepathy")
    resists = [RESISTS[b] for b in RESISTS if p.mresists & b]
    lines = [p.mname,
             f"  level {p.mlevel}, speed {p.mmove} (you are 12; higher is faster), AC {p.ac} (lower is harder to hit), "
             f"magic resistance {p.mr}, difficulty {p.difficulty}, weight {p.cwt}",
             f"  traits: {', '.join(tags) or 'none special'}",
             f"  resists: {', '.join(resists) or 'nothing'}",
             f"  corpse: {'; '.join(corpse) or 'safe to eat when fresh'}"]
    if danger:
        lines.append(f"  DANGER: {danger}")
    return "\n".join(lines)


def visible_monsters(obs, radius=8):
    """Short facts about the different hostile-looking monsters in view (not pets)."""
    bl = obs["blstats"]
    x, y = int(bl[0]), int(bl[1])
    glyphs = obs["glyphs"]
    seen = {}
    for yy in range(max(0, y - radius), min(glyphs.shape[0], y + radius + 1)):
        for xx in range(max(0, x - radius), min(glyphs.shape[1], x + radius + 1)):
            g = int(glyphs[yy, xx])
            if (xx, yy) == (x, y) or not nh.glyph_is_monster(g) or nh.glyph_is_pet(g):
                continue
            name = nh.permonst(nh.glyph_to_mon(g)).mname
            dist = max(abs(xx - x), abs(yy - y))
            seen[name] = min(dist, seen.get(name, 99))
    return [f"  {describe(n, short=True)} [{d} away]" for n, d in sorted(seen.items(), key=lambda kv: kv[1])[:4]]


if __name__ == "__main__":
    import sys
    print(describe(" ".join(sys.argv[1:]) or "soldier ant"))
