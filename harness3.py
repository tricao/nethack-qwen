"""Harness v3 (--harness 3): one action = one decision a good human player would make.

The design is docs/harness-v3-design.md. The harness does the mechanics (paths, item letters, directions, routine
prompts, #enhance); the model picks which monster to fight, when to retreat or pray, what to eat, wear, throw or
use, where to search and when to go down. Actions name things (M1 = a monster in view, I1 = an item in view,
F1 = a feature such as a fountain, or an inventory letter), and every multi-step action stops by itself when
something new happens.

Not in this first revision (see the design): engrave-testing wands, digging down, unlocking doors with tools,
picking single items out of a pile, Luck tracking beyond the obvious messages.
"""
import re
from collections import Counter

from nle import nethack as nh

import agent as A
from monster_info import _find, danger_of

# Revision of harness v3's behaviour, saved with each game so old games replay exactly as they were played.
HARNESS3_REV = 2  # 2: flee stops when hit; Weak or worse with prayer safe offers only pray/eat

M1_POIS, M1_ACID = 0x10000000, 0x8000000
M2_WERE, M2_HUMAN, M2_ELF, M2_DWARF = 0x4, 0x8, 0x10, 0x20
STATUS_BITS = nh.BL_MASK_STUN | nh.BL_MASK_CONF | nh.BL_MASK_BLIND | nh.BL_MASK_HALLU | nh.BL_MASK_FOODPOIS \
    | nh.BL_MASK_TERMILL | nh.BL_MASK_STONE | nh.BL_MASK_SLIME | nh.BL_MASK_STRNGL
FEATURES = {27: "altar", 29: "throne", 30: "sink", 31: "fountain"}
HUNGRY, WEAK = 2, 3  # blstats hunger: 0 Satiated, 1 Not hungry, 2 Hungry, 3 Weak, 4 Fainting

STEALS = {"water nymph": "STEALS an item and teleports: kill it fast or keep it away",
          "wood nymph": "STEALS an item and teleports: kill it fast or keep it away",
          "mountain nymph": "STEALS an item and teleports: kill it fast or keep it away",
          "leprechaun": "STEALS gold and teleports", "monkey": "STEALS an item"}
EXPLODES = {"gas spore": "EXPLODES 4d6 over the 3x3 around it when killed: kill it from 2+ squares away",
            "yellow light": "EXPLODES and blinds you for a long time if it reaches you: kill it at range or before "
                            "it acts (melee is fine)",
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
ROUTINE = re.compile(r"^You hear|swap places|You stop\.  Your|in the way|Pardon me|^You (?:displace|stop)|"
                     r"^There is a (?:doorway|broken door|staircase|fountain|altar|sink|grave)|^You see no objects|"
                     r"^You (?:read|search)|^Something is written|^Elbereth|^The (?:door|drawbridge)|^Welcome to|"
                     r"^You are|^Hello|^You have a little trouble|^You remember")
FIXED_WISH = "blessed +2 gray dragon scale mail"
ARMOR_SLOTS = [("cloak", r"cloak|robe|mantle|apron|tunic|smock|opera"),
               ("helmet", r"helm|hat|helmet|fedora|cornuthaum|dunce cap|cap\b"),
               ("boots", r"boots|shoes"), ("gloves", r"gloves|gauntlets"), ("shield", r"shield|buckler"),
               ("shirt", r"shirt"), ("body armor", r".")]


def _txt(b):
    return bytes(b).decode("latin1").rstrip("\x00").strip()


def armor_slot(text):
    low = text.lower()
    for slot, pat in ARMOR_SLOTS:
        if re.search(pat, low):
            return slot
    return "body armor"


def unidentified(text, kind):
    return f"{kind} of " not in text and f"{kind}s of " not in text


class Watch:
    """The standard interrupts (design 3.1): what a multi-step action checks after each step."""

    def __init__(self, h3, hp_drop=True):
        self.h3, self.hp_drop = h3, hp_drop
        bl = h3.game.obs["blstats"]
        self.hp, self.hunger, self.cond, self.depth = int(bl[10]), int(bl[21]), int(bl[25]), int(bl[12])
        self.hostiles = Counter(m["name"] for m in h3.scan_monsters(h3.game.obs) if m["status"] == "hostile")

    def check(self, msgs):
        """Why to stop now, or None."""
        obs = self.h3.game.obs
        bl = obs["blstats"]
        if int(bl[12]) != self.depth:
            return "level changed"
        if self.hp_drop and int(bl[10]) < self.hp:
            return "HP dropped"
        if int(bl[21]) > self.hunger:
            return "hunger changed"
        if int(bl[25]) & ~self.cond & STATUS_BITS:
            return "new status effect"
        now = self.h3.scan_monsters(obs)
        if any(m["dist"] == 1 and m["status"] in ("hostile", "unknown") for m in now):
            return "a monster is next to you"
        counts = Counter(m["name"] for m in now if m["status"] == "hostile")
        new = [n for n, c in counts.items() if c > self.hostiles.get(n, 0)]
        if new:
            return f"new monster in view: {new[0]}"
        for t in msgs:
            if re.search(r"You see here|There are (?:several|many) objects here|Things that are here", t):
                key = (int(bl[12]), int(bl[0]), int(bl[1]))
                if key not in self.h3.seen_piles:
                    self.h3.seen_piles.add(key)
                    return "items here"
            elif t and not ROUTINE.search(t):
                return "message"
        return None


class H3:
    def __init__(self, sess, rev=HARNESS3_REV):
        self.s, self.rev = sess, rev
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
        out = []
        for yy, xx in zip(*((glyphs < nh.GLYPH_OBJ_OFF).nonzero())):
            xx, yy = int(xx), int(yy)
            if (xx, yy) == (x, y):
                continue
            g = int(glyphs[yy, xx])
            if nh.glyph_is_invisible(g):
                name, p, status = "unseen monster", None, "unknown"
            elif nh.glyph_is_monster(g):
                p = nh.permonst(nh.glyph_to_mon(g))
                name, text = p.mname, _txt(sd[yy, xx])
                status = ("unknown" if hallu else "tame" if nh.glyph_is_pet(g) or text.startswith("tame ")
                          else "peaceful" if "peaceful" in text else "hostile")
            else:
                continue
            out.append({"name": name, "p": p, "x": xx, "y": yy, "dx": xx - x, "dy": yy - y,
                        "dist": max(abs(xx - x), abs(yy - y)), "status": status, "char": chr(chars[yy, xx])})
        out.sort(key=lambda m: (m["dist"], m["y"], m["x"]))
        return out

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
        hazard = A.melee_hazard(obs, name, hard=True)
        blind = int(obs["blstats"][25]) & nh.BL_MASK_BLIND
        if hazard and not (name == "floating eye" and blind):
            out.append(f"NEVER MELEE ({hazard})")
        elif name == "acid blob":
            out.append("PASSIVE: hitting it corrodes your weapon")
        if name in STEALS:
            out.append(STEALS[name])
        if name in EXPLODES:
            out.append(EXPLODES[name])
        if p is not None:
            if p.mmove > 12:
                out.append("FAST")
            if name in MULTI_ATTACK:
                out.append("MULTI-ATTACK")
            if p.mflags1 & M1_POIS:
                out.append("POISONOUS")
        if m["char"] == "@" or name in IGNORES_ELBERETH:
            out.append("IGNORES ELBERETH")
        return out

    def scan_items(self, obs, dist):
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

    def corpse_age(self, depth, x, y, name):
        """Turns since this corpse's monster died, or None if we did not see it die."""
        rec = self.corpses.get((depth, x, y))
        if rec is None or rec[1] != name:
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
            note.append("poisonous: may lose Str")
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
        bl = obs["blstats"]
        depth, turn = int(bl[12]), int(bl[20])
        if any(re.search(r"\b(kill|destroy)|\bdies\b|is killed", t) for t in msgs):
            for (d, xx, yy), name in self.prev_mons.items():
                if d != depth:
                    continue
                g = int(obs["glyphs"][yy, xx])
                if nh.glyph_is_body(g):
                    cname = nh.permonst(g - nh.GLYPH_BODY_OFF).mname
                    if cname == name and self.corpses.get((depth, xx, yy), (None, None))[1] != cname:
                        self.corpses[(depth, xx, yy)] = (turn, cname)

    def look(self):
        """Look at this square (':' takes no game time): items here and any engraving."""
        game = self.game
        bl = game.obs["blstats"]
        key = (int(bl[12]), int(bl[0]), int(bl[1]), int(bl[20]))
        if self._looked == key:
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
                for r in rows[start + 1:]:
                    t = r[col:].strip() if len(r) > col else ""
                    if "--More--" in t or not t and lines:
                        break
                    if t:
                        lines.append(t)
                game.press("\r")
                continue
            top = rows[0] if rows else ""
            if "--More--" in screen:
                lines += [s.strip() for s in top.replace("--More--", "").split("  ") if s.strip()]
                game.press("\r")
                continue
            lines += [s.strip() for s in top.split("  ") if s.strip()]
            break
        self.engraving = ""
        items = []
        for t in lines:
            m = re.match(r'You read: "(.*)"\.?$', t)
            if m:
                self.engraving = m.group(1)
            elif re.match(r"You see here (.*)\.$", t):
                items.append(re.match(r"You see here (.*)\.$", t).group(1))
            elif not re.match(r"(There is|There are|Something is written|You see no objects|You read|Things that)", t):
                items.append(t)
        self.here = items

    def view(self, obs):
        """(allowed actions, extra view sections) for normal play."""
        tracker = self.tracker
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        if tracker.item_here or self.elbereth_at == (depth, x, y):
            self.look()
            obs = self.game.obs
        else:
            self.here, self.engraving = [], ""
        dist, _ = A.bfs(obs["glyphs"], (x, y))
        self.mons = self.scan_monsters(obs)[:8]
        self.prev_mons = {(depth, m["x"], m["y"]): m["name"] for m in self.mons}
        self.items = self.scan_items(obs, dist)
        self.feats = []
        for yy, xx in zip(*((obs["glyphs"] >= nh.GLYPH_CMAP_OFF).nonzero())):
            c = A.cmap_at(obs["glyphs"], int(xx), int(yy))
            if c in FEATURES and (int(xx), int(yy)) in dist:
                self.feats.append({"x": int(xx), "y": int(yy), "kind": FEATURES[c], "steps": dist[(int(xx), int(yy))]})
        under = tracker.under_me.get((depth, x, y))
        if under in FEATURES:
            self.feats.insert(0, {"x": x, "y": y, "kind": FEATURES[under], "steps": 0})
        self.feats = sorted(self.feats, key=lambda f: f["steps"])[:4]
        acts = self.actions(obs, dist)
        blocked = {a for a, at in tracker.failed.items() if tracker.step - at < 5}
        acts = {a: d for a, d in acts.items() if a not in blocked} or {"search_here": "search 15 turns where you stand"}
        self.desc = acts
        return list(acts), self.sections(obs)

    def sections(self, obs):
        bl = obs["blstats"]
        lines = []
        if self.mons:
            lines.append("MONSTERS IN VIEW (nearest first; the ids are for this move only):")
            for i, m in enumerate(self.mons, 1):
                facts = [A.offset_text(m["dx"], m["dy"]), m["status"]]
                if m["p"] is not None:
                    facts.append(f"speed {m['p'].mmove} (you 12), level {m['p'].mlevel}, AC {m['p'].ac}")
                if m["dist"] == 1:
                    facts.append("ADJACENT")
                if m["status"] != "tame" and self.in_line(obs, m):
                    facts.append("in line")
                tags = self.tags(obs, m) if m["status"] != "tame" else []
                extra = danger_of(m["name"]) if m["status"] != "tame" and not tags else ""
                lines.append(f"  M{i} {m['name']}: " + ", ".join(facts) + (". " + "; ".join(tags) if tags else "")
                             + (f". {extra}" if extra else ""))
        else:
            lines.append("MONSTERS IN VIEW: none")
        if self.items:
            lines.append("ITEMS IN VIEW:")
            lines += [f"  I{i} {it['text']}: {A.offset_text(it['dx'], it['dy'])} ({it['steps']} steps)"
                      for i, it in enumerate(self.items, 1)]
        if self.feats:
            lines.append("FEATURES:")
            lines += [f"  F{i} {f['kind']}: " + ("you are standing on it" if f["steps"] == 0 else
                                                  f"{A.offset_text(f['x'] - int(bl[0]), f['y'] - int(bl[1]))} "
                                                  f"({f['steps']} steps)") for i, f in enumerate(self.feats, 1)]
        if self.here:
            lines.append("ON THIS SQUARE: " + "; ".join(self.here_text()))
        if self.engraving:
            lines.append(f'ENGRAVING HERE: "{self.engraving}"'
                         + (" (you stand on Elbereth: most monsters won't attack you in melee; attacking or "
                            "firing from here erases it)" if self.engraving.strip().lower() == "elbereth" else ""))
        return ["\n".join(lines)]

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
        lines = []
        for d in sorted(tracker.level_branch):
            found = "downstairs FOUND" if d in tracker.down_stairs else "downstairs not found"
            shops = tracker.shops.get(d)
            lines.append(f"  Dlvl {d} ({short.get(tracker.level_branch[d], 'branch')}): {found}"
                         + (f"; shops: {', '.join(sorted(shops))}" if shops else "")
                         + ("  <- you are here" if d == depth else ""))
        nxt = A.XP_FOR_LEVEL[xl] if xl < len(A.XP_FOR_LEVEL) else None
        if nxt:
            lines.append(f"  Experience: level {xl}, {xp} XP; level {xl + 1} at {nxt} XP")
        last = tracker.last_pray_turn
        if last < 0:
            lines.append("  Prayer: not used yet" + (" - it should work when you are in real trouble (HP 1/7 or less, "
                                                       "Weak)." if turn > 300 else f" - too early until about turn 300."))
        elif turn - last < 1000:
            lines.append(f"  Prayer: last prayed on turn {last} ({turn - last} turns ago) - NOT reliable again until "
                         f"about turn {last + 1000}.")
        else:
            lines.append(f"  Prayer: last prayed {turn - last} turns ago - it should work again in real trouble.")
        if turn < self.luck_bad_until:
            lines.append("  Luck may be bad (you did something unlucky): prayer is unreliable.")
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
        if stairs == (x, y):
            lines.append("You are STANDING ON THE DOWNSTAIRS.")
        elif stairs:
            lines.append(f"Downstairs known: {A.offset_text(stairs[0] - x, stairs[1] - y)}.")
        else:
            lines.append("Downstairs not found yet on this level.")
        targets = A.exploration_targets(obs, tracker)
        if targets:
            lines.append("Unexplored exits (explore_N walks there):")
            for i, (d, tx, ty, kind) in enumerate(targets, 1):
                lines.append(f"  explore_{i}: unexplored {kind}, {A.offset_text(tx - x, ty - y)} ({d} steps away)")
        elif not stairs:
            lines.append("No unexplored exits left: hidden passages are likely (search_hidden).")
        steps = tracker.level_steps.get(depth, 0)
        if steps > 150 and not stairs:
            lines.append(f"(You've spent {steps} moves on this level.)")
        return "\n".join(lines)

    # ------------------------------------------------------------------ what the model may do

    def inventory_items(self, obs):
        out = []
        for l, oc, s in zip(obs["inv_letters"], obs["inv_oclasses"], obs["inv_strs"]):
            if l == 0:
                break
            out.append((chr(l), int(oc), _txt(s)))
        return out

    def prayer_ok(self, obs, mons):
        tracker = self.tracker
        bl = obs["blstats"]
        hp, maxhp, hunger, turn, cond = int(bl[10]), int(bl[11]), int(bl[21]), int(bl[20]), int(bl[25])
        certain_bits = nh.BL_MASK_STONE | nh.BL_MASK_SLIME | nh.BL_MASK_STRNGL | nh.BL_MASK_FOODPOIS | nh.BL_MASK_TERMILL
        low = hp <= 5 or hp * 7 <= maxhp
        major = low or hunger >= WEAK or tracker.lycanthrope or cond & certain_bits
        if not major:
            return False
        last = tracker.last_pray_turn
        timeout_ok = (last < 0 and turn > 300) or (last >= 0 and turn - last > 1000)
        on_up = tracker.up_stairs.get(int(bl[12])) == (int(bl[0]), int(bl[1])) and int(bl[12]) > 1
        certain = bool(cond & certain_bits) or hunger >= 4 or (low and any(m["dist"] == 1 and m["status"] == "hostile" for m in mons)
                                                 and not on_up and not A.healing_potion(obs))
        if turn < self.luck_bad_until:
            return certain
        return timeout_ok or certain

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
        on_elbereth = self.engraving.strip().lower() == "elbereth"
        inv = self.inventory_items(obs)
        acts = {}

        # Emergencies first.
        if self.prayer_ok(obs, mons):
            acts["pray"] = "pray to your god (it fixes HP 1/7 or less, Weak hunger, illness, stoning, lycanthropy)"
        heal = A.healing_potion(obs)
        if heal and hp < maxhp:
            acts["quaff_healing"] = f"drink your best known healing potion ({heal[0]} - {heal[1]})"
        if any(m["dist"] <= 3 for _, m in hostile):
            acts["flee"] = ("move away from the nearby monsters, toward the upstairs if that way is clear; stops on the "
                            "upstairs (go_up_stairs is a separate choice). Useless against faster monsters")
        respects = [m for _, m in near6 if "IGNORES ELBERETH" not in self.tags(obs, m)]
        if (respects and not on_elbereth and not cond & nh.BL_MASK_LEV
                and under not in (A.UPSTAIR, A.DNSTAIR, 27, 31)):
            acts["engrave_elbereth"] = ("write Elbereth in the dust here: most monsters won't melee you while you "
                                        "stand on it (not @ humans/elves or minotaurs); attacking from it erases it")

        # Fighting.
        for i, m in adjacent:
            hazard = [t for t in self.tags(obs, m) if t.startswith("NEVER MELEE")]
            if not hazard:
                acts[f"fight_M{i}"] = (f"attack M{i} {m['name']} ({A.offset_text(m['dx'], m['dy'])}) until it dies or "
                                       "moves away; stops early below 60% HP, after a big hit, or if another monster "
                                       "joins")
        for i, m in hostile:
            if m["dist"] > 1 and m["dist"] <= 12 and m["name"] != "unseen monster" and not any(
                    t.startswith("NEVER MELEE") for t in self.tags(obs, m)):
                acts[f"approach_M{i}"] = f"walk toward M{i} {m['name']} until next to it"
        in_line = [(i, m, self.in_line(obs, m)) for i, m in hostile if m["name"] != "unseen monster"]
        in_line = [(i, m, d) for i, m, d in in_line if d and not (m["name"] == "gas spore" and m["dist"] < 2)][:3]
        missiles = [(l, t) for l, oc, t in inv if oc == nh.WEAPON_CLASS and MISSILE.search(t)
                    and "weapon in hand" not in t]
        for l, t in missiles:
            for i, m, d in in_line:
                acts[f"throw_{l}_at_M{i}"] = f"throw {l} - {t} at M{i} {m['name']} ({d})"
        launcher = next((t for _, oc, t in inv if "weapon in hand" in t and re.search(r"\b(bow|crossbow|sling)\b", t)), None)
        if launcher and any("(in quiver" in t for _, _, t in inv):
            for i, m, d in in_line:
                acts[f"fire_at_M{i}"] = f"fire your quivered ammunition at M{i} {m['name']} ({d})"
        for l, oc, t in inv:
            if oc == nh.WAND_CLASS:
                for i, m, d in in_line:
                    acts[f"zap_{l}_at_M{i}"] = (f"zap {l} - {t} at M{i} {m['name']} ({d})"
                                                + (" (unidentified: could be anything)" if unidentified(t, "wand") else ""))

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
            acts["go_up_stairs"] = "climb the stairs you are standing on (an escape from a fight)" + branch
        if stairs and stairs != (x, y):
            if hp * 5 >= maxhp * 3 and not adjacent:
                acts["descend"] = "walk to the downstairs and go down (stops if something happens on the way)"
            acts["goto_downstairs"] = "walk to the downstairs and stop on them"
        others = [p for p in tracker.all_down.get(depth, ()) if p not in (stairs, (x, y))]
        if others:
            dest = tracker.stair_dest.get((int(bl[23]), depth), {}).get(others[0])
            acts["goto_downstairs_2"] = ("walk to this level's other downstairs"
                                         + (f" (they lead to the {dest})" if dest else
                                            " (one of a level's two downstairs leads to a branch such as the Gnomish Mines)"))
        if main_up and main_up != (x, y) and depth > 1:
            acts["goto_upstairs"] = "walk to the upstairs and stop on them"
        other_up = [p for p in tracker.all_up.get(depth, ()) if p not in (main_up, (x, y))]
        if other_up and depth > 1:
            acts["goto_upstairs_2"] = "walk to the other upstairs (probably the Sokoban branch: a puzzle level going up)"
        targets = A.exploration_targets(obs, tracker)
        open_targets = [t for t in targets if "LOCKED" not in t[3]]
        if open_targets and not adjacent:
            acts["explore_auto"] = ("explore unexplored exits one after another; stops when something happens "
                                    "(a new monster, an item, a message)")
        for i, t in enumerate(targets, 1):
            acts[f"explore_{i}"] = f"walk to exploration target #{i} (see NAVIGATION)"
        for i, it in enumerate(self.items, 1):
            acts[f"goto_I{i}"] = f"walk to I{i} {it['text']} and stop on it"
        for i, f in enumerate(self.feats, 1):
            if f["steps"]:
                acts[f"goto_F{i}"] = f"walk to F{i} ({f['kind']}) and stop on it"
        if not stairs and not open_targets and not adjacent:
            acts["search_hidden"] = ("walk to the most promising spot for a hidden passage not searched yet and "
                                     "search there 15 turns")
        locked = [t for t in targets if "LOCKED" in t[3]]
        if (locked and depth not in tracker.shop_sound and depth not in tracker.shops and hp * 5 >= maxhp * 3
                and not any(m["dist"] <= 3 for _, m in hostile)):
            acts["kick_door"] = "walk to the nearest locked door and kick it until it opens (stops if you get hurt)"
        for d, (dx, dy, _) in A.DIRS.items():
            c = A.cmap_at(glyphs, x + dx, y + dy)
            if dx and dy:
                continue
            if c in A.CLOSED_DOORS:
                acts[f"open_door_{d}"] = f"open the door {d}"
            elif c in A.OPEN_DOORS and not nh.glyph_is_object(int(glyphs[y + dy, x + dx])):
                acts[f"close_door_{d}"] = f"close the door {d}"

        # Recovering and waiting.
        movers = [m for _, m in hostile if m["dist"] <= 6 and (m["p"] is None or m["p"].mmove >= 3)]
        all_respect = all("IGNORES ELBERETH" not in self.tags(obs, m) for _, m in hostile)
        if hp < maxhp and ((not movers and not adjacent) or (on_elbereth and all_respect)):
            acts["rest_full"] = ("rest until HP is full (up to 300 turns); stops when a new monster shows up, you are "
                                 "hurt, or you get hungrier" + ("; on Elbereth: also when the engraving is smudged"
                                                                if on_elbereth else ""))
        if not adjacent or on_elbereth:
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
                    if ok:
                        acts["eat_corpse_here"] = f"eat the {m.group(1)} corpse on this square" + (f" ({note})" if note else "")
                        break
            if hunger >= HUNGRY:
                for l, oc, t in inv:
                    if oc == nh.FOOD_CLASS and not re.search(r"\btins?\b", t) and (
                            "corpse" not in t or re.search(r"\b(lichen|lizard) corpse", t)):
                        acts[f"eat_{l}"] = f"eat {l} - {t}"
        if self.here:
            acts["pick_up_all"] = "pick up everything on this square: " + "; ".join(self.here)[:120]
            if any(re.search(r"\b(large box|chest|ice box)\b", t) for t in self.here):
                acts["loot"] = "open the box or chest here and see what is inside"
        worn_slots = {armor_slot(t) for _, oc, t in inv if oc == nh.ARMOR_CLASS and "(being worn)" in t}
        rings_on = sum(1 for _, oc, t in inv if oc == nh.RING_CLASS and " hand)" in t)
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
                elif armor_slot(t) not in worn_slots and not cursed:
                    acts[f"wear_{l}"] = f"wear {l} - {t}"
            if oc == nh.RING_CLASS:
                if " hand)" in t:
                    acts[f"remove_{l}"] = f"remove {l} - {t}"
                elif rings_on < 2 and not cursed:
                    acts[f"put_on_{l}"] = f"put on {l} - {t}" + (" (unidentified)" if unidentified(t, "ring") else "")
            if oc == nh.AMULET_CLASS:
                if "(being worn)" in t:
                    acts[f"remove_{l}"] = f"remove {l} - {t}"
                elif not amulet_on and not cursed:
                    acts[f"put_on_{l}"] = f"put on {l} - {t}"
            if oc == nh.POTION_CLASS and not (danger_near and unidentified(t, "potion")):
                acts[f"quaff_{l}"] = f"drink {l} - {t}"
            if oc in (nh.SCROLL_CLASS, nh.SPBOOK_CLASS) and not (danger_near and unidentified(t, "scroll")
                                                                  and unidentified(t, "spellbook")):
                acts[f"read_{l}"] = f"read {l} - {t}"
            if oc == nh.TOOL_CLASS and not any(k in t for k in DIGGERS) and not re.search(
                    r"\b(skeleton key|lock pick|credit card|key)\b", t):
                acts[f"apply_{l}"] = f"use (apply) {l} - {t}"
            if (int(bl[22]) >= 1 or under == 27) and l != "$" and "(being worn)" not in t and "weapon in hand" not in t \
                    and " hand)" not in t:
                acts[f"drop_{l}"] = f"drop {l} - {t}" + (" (on the altar: shows whether it is cursed)" if under == 27 else "")
        sword = next(((l, t) for l, oc, t in inv if "long sword" in t and "weapon in hand" in t
                      and "Excalibur" not in t), None)
        if (sword and int(bl[26]) == 1 and int(bl[18]) >= 5 and under == 31 and hp * 5 >= maxhp * 4
                and not hostile and int(bl[23]) != 2):
            acts["dip_for_excalibur"] = ("dip your long sword into this fountain hoping for Excalibur (about 1 in 6). "
                                         "Risks each dip: water moccasins, a water nymph (steals), a water demon "
                                         "(dangerous), or the fountain dries up")
        if any("unpaid" in t for _, _, t in inv):
            acts["pay"] = "pay the shopkeeper for the unpaid items you carry"

        # Single steps (exact positioning).
        for d, (dx, dy, _) in A.DIRS.items():
            tx, ty = x + dx, y + dy
            c = A.cmap_at(glyphs, tx, ty)
            if c in A.IMPASSABLE or not (0 <= ty < glyphs.shape[0] and 0 <= tx < glyphs.shape[1]):
                continue
            g = int(glyphs[ty, tx])
            if (nh.glyph_is_monster(g) and not nh.glyph_is_pet(g)) or nh.glyph_is_invisible(g):
                continue  # attacking is fight_M
            doors = tracker.doors.get(depth, ())
            if dx and dy and (c in A.OPEN_DOORS | A.CLOSED_DOORS | {A.DOORWAY} or under in A.OPEN_DOORS | A.CLOSED_DOORS
                              | {A.DOORWAY} or (tx, ty) in doors or (x, y) in doors):
                continue
            acts[f"move_{d}"] = f"one step {d}"
        if self.rev >= 2 and hunger >= WEAK and "pray" in acts:
            # Weak or fainting with a safe prayer: nothing else matters (hard rule, rev 2).
            acts = {k: v for k, v in acts.items() if k == "pray" or k.startswith("eat")}
            acts["pray"] += "; you are starving and prayer is safe now, so this or eating is the only choice"
        return acts

    # ------------------------------------------------------------------ doing it

    def handles(self, action):
        return action in self.desc and action not in ("go_down_stairs", "go_up_stairs", "quaff_healing") \
            and not re.fullmatch(r"(move|explore)_\w+", action)

    def settle(self):
        """Dismiss --More-- and answer routine questions by rule. Returns (normal mode, messages)."""
        game, msgs = self.game, []
        for _ in range(30):
            ok, m = self.s._settle()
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
            if top.startswith("For what do you wish"):
                for c in FIXED_WISH:
                    game.press(c)
                game.press("\r")
                continue
            if "Are you sure you want to pray" in top:
                game.press("y")
                continue
            return ok, msgs
        return False, msgs

    def do(self, action):
        """Carry out a harness v3 action. Returns (message, reached-downstairs (x, y, depth) or None)."""
        game, tracker = self.game, self.tracker
        obs = game.obs
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        m = re.fullmatch(r"fight_M(\d+)", action)
        if m:
            return self.fight(self.mons[int(m.group(1)) - 1]), None
        m = re.fullmatch(r"approach_M(\d+)", action)
        if m:
            return self.approach(self.mons[int(m.group(1)) - 1]), None
        m = re.fullmatch(r"(throw|zap)_(\w)_at_M(\d+)", action) or re.fullmatch(r"(fire)_at_M(\d+)", action)
        if m:
            kind = m.group(1)
            target = self.mons[int(m.group(m.lastindex)) - 1]
            d = self.in_line(obs, target)
            keys = {"throw": ["t", m.group(2)], "zap": ["z", m.group(2)], "fire": ["f"]}[kind]
            for k in keys:
                game.press(k)
            top = A.screen_text(game.obs).splitlines()[0]
            if "direction" in top.lower():
                game.press(A.DIRS[d][2])
            ok, msgs = self.settle()
            return " | ".join(msgs) or "(done)", None
        if action == "flee":
            return self.flee(), None
        if action == "engrave_elbereth":
            return self.engrave_elbereth(), None
        if action == "pray":
            game.press(chr(ord("p") | 0x80))
            ok, msgs = self.settle()
            return " | ".join(msgs[:6]), None
        if action == "descend":
            r = self.travel(*tracker.down_stairs[depth])
            if r:
                return r, None
            game.press(">")
            return None, (*tracker.down_stairs[depth], depth)
        if action in ("goto_downstairs", "goto_upstairs"):
            pos = tracker.down_stairs[depth] if action == "goto_downstairs" else tracker.up_stairs[depth]
            return self.travel(*pos) or "(arrived)", None
        if action in ("goto_downstairs_2", "goto_upstairs_2"):
            pool = tracker.all_down if action == "goto_downstairs_2" else tracker.all_up
            main = tracker.down_stairs.get(depth) if action == "goto_downstairs_2" else tracker.up_stairs.get(depth)
            pos = next(p for p in sorted(pool.get(depth, ())) if p not in (main, (x, y)))
            return self.travel(*pos) or "(arrived)", None
        m = re.fullmatch(r"goto_([IF])(\d+)", action)
        if m:
            t = (self.items if m.group(1) == "I" else self.feats)[int(m.group(2)) - 1]
            return self.travel(t["x"], t["y"]) or "(arrived)", None
        if action == "explore_auto":
            return self.explore_auto(), None
        if action == "search_hidden":
            return self.search_hidden(), None
        if action == "kick_door":
            return self.s._kick_door(), None
        if action == "search_here":
            for k in "15s":
                game.press(k)
            tracker.searched[(depth, x, y)] = tracker.searched.get((depth, x, y), 0) + 15
            ok, msgs = self.settle()
            return "(searched 15 turns) " + (" | ".join(msgs) or "nothing found"), None
        if action == "rest_full":
            return self.rest_full(), None
        m = re.fullmatch(r"(open|close)_door_(\w+)", action)
        if m:
            game.press("o" if m.group(1) == "open" else "c")
            game.press(A.DIRS[m.group(2)][2])
            ok, msgs = self.settle()
            return " | ".join(msgs), None
        if action == "eat_food":
            if A.best_food(obs) is None:
                return "(no safe food in the pack)", None
            return self.s._eat_food(), None
        if action == "eat_corpse_here":
            return self.eat_corpse_here(), None
        if action == "pick_up_all":
            game.press(",")
            for _ in range(5):
                screen = A.screen_text(game.obs)
                if "Pick up what?" in screen or re.search(r"\(\d+ of \d+\)|\(end\)", screen):
                    game.press(",")  # select everything on this page
                    game.press("\r")
                    continue
                break
            ok, msgs = self.settle()
            self._looked = None
            return " | ".join(msgs), None
        if action == "loot":
            game.press(chr(ord("l") | 0x80))
            top = A.screen_text(game.obs).splitlines()[0]
            if "loot it?" in top:
                game.press("y")
            return A.screen_text(game.obs).splitlines()[0], None
        if action == "pay":
            game.press("p")
            ok, msgs = self.settle()
            return " | ".join(msgs), None
        if action == "dip_for_excalibur":
            sword = next(l for l, oc, t in self.inventory_items(obs) if "long sword" in t and "weapon in hand" in t)
            game.press(chr(ord("d") | 0x80))
            game.press(sword)
            top = A.screen_text(game.obs).splitlines()[0]
            if "into the fountain" in top:
                game.press("y")
            ok, msgs = self.settle()
            return " | ".join(msgs), None
        m = re.fullmatch(r"(eat|wield|wear|take_off|put_on|remove|quaff|read|apply|drop)_(\w)", action)
        if m:
            return self.item_command(m.group(1), m.group(2)), None
        raise ValueError(f"unknown harness v3 action {action!r}")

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
            break
        ok, msgs = self.settle()
        return " | ".join(msgs) or "(done)"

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
        return " | ".join(msgs[:6]) or "(eating)"

    def travel(self, tx, ty):
        """Walk to (tx, ty), going on through harmless messages. Returns a message if stopped short, else None."""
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
            if (dx or dy) and A.passable_at(game.obs["glyphs"], x + dx, y + dy):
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
        dist, _ = A.bfs(glyphs, (x, y))
        ends = []
        for (xx, yy), d in dist.items():
            if A.cmap_at(glyphs, xx, yy) not in A.CORRIDORS or tracker.searched.get((depth, xx, yy), 0) >= 30:
                continue  # a search only finds what is next to you: a dead end counts only when searched from itself
            nb = [(xx + dx, yy + dy) for dx, dy, _ in A.DIRS.values() if A.passable_at(glyphs, xx + dx, yy + dy)]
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

    def rest_full(self):
        game = self.game
        bl = game.obs["blstats"]
        depth, x, y, t0 = int(bl[12]), int(bl[0]), int(bl[1]), int(bl[20])
        on_elbereth = self.engraving.strip().lower() == "elbereth"
        watch = Watch(self)
        msgs = []
        batch = "5s" if on_elbereth else "20s"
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
            if on_elbereth:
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
        tx, ty = mon["x"], mon["y"]
        key = next(k for dx, dy, k in A.DIRS.values() if (dx, dy) == (tx - x, ty - y))
        crowd = sum(1 for m in self.scan_monsters(game.obs) if m["dist"] == 1 and m["status"] == "hostile")
        cond0 = int(bl[25])
        msgs, swings, biggest = [], 0, 0
        for _ in range(12):
            g = int(game.obs["glyphs"][ty, tx])
            if not (nh.glyph_is_monster(g) or nh.glyph_is_invisible(g)) or nh.glyph_is_pet(g):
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
            bl = game.obs["blstats"]
            hp = int(bl[10])
            biggest = max(biggest, hp_before - hp)
            if (int(bl[0]), int(bl[1])) != (x, y) or any(re.search(r"\b(kill|destroy)", t) for t in m):
                break
            if hp * 5 < maxhp * 3:
                msgs.append("(stopped: HP below 60%)")
                break
            if biggest and hp < 2 * biggest:
                msgs.append(f"(stopped: HP {hp} is less than twice the biggest hit, {biggest})")
                break
            if int(bl[25]) & ~cond0 & STATUS_BITS:
                msgs.append("(stopped: new status effect)")
                break
            if any(re.search(r"corrode|rust|stuck to you|stole|steals|seduces|You feel", t) for t in m):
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
            dist, parent = A.bfs(obs["glyphs"], (x, y))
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
            up_dist = A.bfs(obs["glyphs"], up)[0] if up else {}

            def threat_dist(p):
                return min(max(abs(p[0] - m["x"]), abs(p[1] - m["y"])) for m in near)
            cur = threat_dist((x, y))
            best = None
            for d, (dx, dy, k) in A.DIRS.items():
                p = (x + dx, y + dy)
                if not A.passable_at(obs["glyphs"], *p):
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
        if self.engraving.strip().lower() == "elbereth":
            head = "(Elbereth engraved)"
        elif self.engraving:
            head = f'(the engraving came out as "{self.engraving}", which does not count: try again)'
        else:
            head = "(engraving failed)"
        return head + (" " + " | ".join(msgs) if msgs else "")

    def after(self, msg_text):
        """Bookkeeping after any action: corpses, Luck, #enhance."""
        game = self.game
        if game.done:
            return
        obs = game.obs
        msgs = [t for t in re.split(r" \| ", msg_text) if t] + [A.screen_text(obs).splitlines()[0]]
        self.record_deaths(obs, msgs)
        turn = int(obs["blstats"][20])
        joined = " ".join(msgs)
        if re.search(r"You murderer|You hear the shrieks|You feel guilty", joined):
            self.luck_bad_until = max(self.luck_bad_until, turn + 3000)
        elif re.search(r"bad luck|You feel like you could be more careful", joined):
            self.luck_bad_until = max(self.luck_bad_until, turn + 1200)
        if "Closed for inventory" in joined:
            self.tracker.shop_sound.add(int(obs["blstats"][12]))
        if "more confident in your" in joined:
            self.enhance()

    def enhance(self):
        game = self.game
        for _ in range(5):
            game.press(chr(ord("e") | 0x80))
            screen = A.screen_text(game.obs)
            picks = re.findall(r"^\s*([a-z]) - ", screen, re.M)
            if "Pick a skill to advance" not in screen or not picks:
                game.press("\x1b")
                break
            game.press(picks[0])
            self.settle()
