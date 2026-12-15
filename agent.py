#!/usr/bin/env python3
"""Let a local Ollama model play NetHack via the NetHack Learning Environment (NLE).

Usage:
    .venv/bin/python agent.py                    # one game with qwen3:4b, live view
    .venv/bin/python agent.py --think --steps 300
    .venv/bin/python agent.py --model qwen3:8b --seed 42 --delay 0.5
    .venv/bin/python agent.py --basic            # original agent: no hints, no action filtering

Smart mode (default):
  * detects game prompts (direction, yes/no, item letter, menus) and offers only valid answers
  * blocks moves into walls/rock/water, diagonal moves through doors, going up from the dungeon,
    and actions that make no sense right now (eat when not hungry, kick with no door, ...)
  * blocks repeating a move that just failed
  * gives the model navigation hints: where the downstairs are, unexplored exits, nearby
    monsters and items, plus macros that walk there (travel_to_downstairs, explore_*)

Each game is logged to runs/<timestamp>.jsonl (one line per move: screen, reason, action).
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime

import gymnasium as gym
import nle  # noqa: F401  (registers the NetHack envs)
from nle import nethack as nh

from monster_info import visible_monsters

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")

DIRS = {  # name: (dx, dy, key)
    "north": (0, -1, "k"), "south": (0, 1, "j"), "east": (1, 0, "l"), "west": (-1, 0, "h"),
    "northeast": (1, -1, "u"), "northwest": (-1, -1, "y"),
    "southeast": (1, 1, "n"), "southwest": (-1, 1, "b"),
}

# Everything the model may ever pick: name -> (keys to send, description).
ALL_ACTIONS = {}
for _d, (_dx, _dy, _k) in DIRS.items():
    ALL_ACTIONS[f"move_{_d}"] = (_k, f"step {_d} (moving into a monster attacks it)")
    ALL_ACTIONS[f"run_{_d}"] = (_k.upper(), f"run {_d} until something interesting")
ALL_ACTIONS.update({
    "go_down_stairs": (">", "descend the stairs you are standing on"),
    "go_up_stairs": ("<", "climb up the stairs you are standing on (useful to escape a fight)"),
    "travel_to_downstairs": ("", "walk automatically to the known downstairs"),
    "travel_to_other_downstairs": ("", "walk automatically to this level's OTHER downstairs (levels with a branch have two)"),
    "search": ("s", "search adjacent squares for hidden doors/passages (also rests a turn)"),
    "search_10": ("10s", "search 10 turns in a row (stops early if something happens) - for hidden passages"),
    "rest_20": ("20s", "rest up to 20 turns to recover HP (stops early if a monster appears)"),
    "wait": (".", "wait one turn"),
    "pick_up": (",", "pick up items on this square"),
    "look_here": (":", "look at what is on this square"),
    "loot": (chr(ord("l") | 0x80), "open a box or chest on this square and take things out"),
    "cast": ("Z", "cast a spell you know (then pick the spell and, if needed, a direction)"),
    "eat": ("e", "eat something"),
    "pray": (chr(ord("p") | 0x80), "pray to your god for help (only when in serious trouble)"),
    "kick": ("\x04", "kick (e.g. a locked door); asks for a direction"),
    "open_door": ("o", "open a door"), "close_door": ("c", "close a door"),
    "quaff": ("q", "drink a potion"), "read": ("r", "read a scroll/book"),
    "quaff_healing": ("", "drink your best known healing potion right now (one action)"),
    "wield": ("w", "wield a weapon"), "wear": ("W", "wear armor"), "take_off": ("T", "take off armor"),
    "put_on": ("P", "put on ring/amulet"), "remove": ("R", "remove ring/amulet"),
    "zap": ("z", "zap a wand"), "throw": ("t", "throw an item"), "fire": ("f", "fire from quiver"),
    "apply": ("a", "apply/use a tool"), "drop": ("d", "drop an item"),
    "dip": (chr(ord("d") | 0x80), "dip an item into a potion (dipping a cursed item into holy water uncurses it)"),
    "pay": ("p", "pay a shopkeeper for unpaid items you picked up in a shop (answer the shopkeeper's yes/no with key_y)"),
    "confirm_enter": ("\r", "press Enter (confirm / close menu)"),
    "escape_cancel": ("\x1b", "press Escape (cancel the prompt)"),
})
for _d, (_dx, _dy, _k) in DIRS.items():
    ALL_ACTIONS[f"dir_{_d}"] = (_k, f"answer the direction prompt: {_d}")
ALL_ACTIONS.update({
    "dir_down": (">", "answer the direction prompt: down"),
    "dir_up": ("<", "answer the direction prompt: up"),
    "dir_self": (".", "answer the direction prompt: yourself / here"),
})
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
for _c in LETTERS:
    ALL_ACTIONS[f"key_{_c}"] = (_c, f"press '{_c}'")
ALL_ACTIONS["key_space"] = (" ", "press the space bar (when typing an answer)")
ALL_ACTIONS["key_dollar"] = ("$", "choose your gold (at an item prompt)")
for _i in range(1, 5):
    ALL_ACTIONS[f"explore_{_i}"] = ("", "walk to exploration target #%d (see NAVIGATION)" % _i)

# NetHack 3.6 map-feature (cmap) indices.
WALLS = set(range(1, 12))
STONE, DOORWAY, OPEN_DOORS, CLOSED_DOORS = 0, 12, {13, 14}, {15, 16}
FLOORS, CORRIDORS = {19, 20}, {21, 22}
UPSTAIR, DNSTAIR = 23, 24
IMPASSABLE = WALLS | {STONE, 17, 18, 32, 34, 37, 38, 41}
CMAP_NAMES = {
    0: "solid rock / unexplored", 12: "doorway", 13: "open door", 14: "open door",
    15: "closed door", 16: "closed door", 17: "iron bars", 18: "tree", 19: "floor", 20: "dark floor",
    21: "corridor", 22: "corridor", 23: "stairs up", 24: "STAIRS DOWN", 25: "ladder up", 26: "ladder down",
    27: "altar", 28: "grave", 29: "throne", 30: "sink", 31: "fountain", 32: "water", 33: "ice",
    34: "lava", 41: "water",
}
for _c in WALLS:
    CMAP_NAMES[_c] = "wall"
ITEM_CLASSES = {
    ")": "weapon", "[": "armor", "%": "food/corpse", "?": "scroll", "/": "wand", "=": "ring",
    "!": "potion", "(": "tool", '"': "amulet", "*": "gem/rock", "$": "gold", "+": "spellbook",
    "`": "boulder", "0": "iron ball", "_": "iron chain",
}
BRANCHES = {0: "main Dungeons of Doom", 1: "Gehennom", 2: "GNOMISH MINES", 3: "Quest", 4: "SOKOBAN (puzzle branch; its stairs lead back DOWN to the main dungeon)",
            5: "Fort Ludios", 6: "Vlad's Tower"}
# Monsters that are dangerous to fight in melee, and why.
USUALLY_PEACEFUL = {  # this harness can't see peacefulness; these are (almost) always peaceful and deadly to anger
    "shopkeeper": "angering a shopkeeper is almost always fatal",
    "watchman": "attacking the town watch turns the whole town against you",
    "watch captain": "attacking the town watch turns the whole town against you",
    "aligned priest": "temple priests are very strong",
    "high priest": "temple priests are very strong",
    "Oracle": "the Oracle is peaceful and very dangerous to anger",
}

NO_MELEE = {
    "floating eye": "its gaze paralyzes you if you hit it in melee - walk around it or throw things at it",
    "gas spore": "it explodes when killed in melee - kill it from range or walk away",
    "acid blob": "hitting it corrodes your weapon - harmless otherwise, just walk away",
    "cockatrice": "touching it turns you to stone - never fight it bare-handed",
    "chickatrice": "touching it turns you to stone - never fight it bare-handed",
    "green mold": "touching it burns you with acid - it can't move, walk around it",
    "yellow mold": "touching it stings you - it can't move, walk around it",
    "brown mold": "touching it freezes you badly - it can't move, walk around it",
    "red mold": "touching it burns you - it can't move, walk around it",
    "blue jelly": "touching it freezes you - it can't move, walk around it",
    "spotted jelly": "touching it burns you with acid - it can't move, walk around it",
}
FOOD_CLASS = 7  # NetHack object class of food items
HUNGER = ["Satiated", "Not hungry", "Hungry", "Weak", "Fainting", "Fainted", "Starved"]

SYSTEM_PROMPT_SMART = """You are playing NetHack, the classic roguelike, one action at a time.
Goal: survive, explore, find the downstairs '>' and descend as deep as possible.

Map symbols: @ is you. Letters are monsters. '.' floor, '#' corridor, '|' '-' walls, '+' door,
'>' downstairs, '<' upstairs.

You get a NAVIGATION section that is computed for you and is reliable - trust it over your own
reading of the map. You only see actions that are possible right now.

Strategy:
- If the downstairs are known, use travel_to_downstairs, then go_down_stairs when standing on them.
- Otherwise explore: use explore_1 (nearest unexplored exit) or a run_/move_ action toward unexplored areas.
- FIGHT hostile monsters next to you by moving into them (the THREATS line tells you which move).
  Running away and searching do NOT work: most monsters are as fast as you and keep biting.
  Early monsters (rats, jackals, newts, grid bugs) are weak - just attack them.
- Your pet swaps places when you move into it; never attack it.
- Only if HP is very low: pray (pray only appears when it is safe to use).
- If no exits are left, search next to walls and dead-end corridors to find hidden passages.
- When the game asks a question, answer it with one of the offered actions.
- Use items when it helps: wear armor you find, wield a better weapon, eat when Hungry.
  Unknown potions/scrolls/wands are a gamble - use them mainly when in trouble.
- Avoid eating corpses of unknown monsters; never eat cockatrice/chickatrice corpses.

Reply with JSON: a SHORT reason (one sentence), the action, and a note.
The note is your long-term memory: write something worth remembering for later moves (e.g. "Dlvl 2: shop in
the south room; locked door east of start") or an empty string. Your recent notes are shown to you each move."""

SYSTEM_PROMPT_BASIC = """You are playing NetHack, the classic roguelike, one keypress at a time.
Goal: survive, explore, find the downstairs '>' and descend as deep as possible.

Map symbols: @ is YOU (and other humans). Letters (a-z, A-Z) are monsters. '.' floor, '#' corridor,
'|' and '-' walls, '+' door, '>' downstairs, '<' upstairs, '$' gold, '%' food, ')' weapon, '[' armor.

Tips:
- Attack a monster by moving into it. Avoid attacking your pet.
- If a door is locked, kick it. If stuck, search next to walls.
- When standing on '>', use go_down_stairs.
- Eat when you see "Hungry" in the status line. Pray when HP is very low.
- If the game asks a question or shows a menu, answer with a key action or escape_cancel.

Reply with JSON: a SHORT reason (one sentence) and the action."""


def screen_text(obs):
    return "\n".join(bytes(r).decode("latin1").rstrip() for r in obs["tty_chars"])


def offset_text(dx, dy):
    parts = []
    if dy:
        parts.append(f"{abs(dy)} {'north' if dy < 0 else 'south'}")
    if dx:
        parts.append(f"{abs(dx)} {'west' if dx < 0 else 'east'}")
    return ", ".join(parts) or "right here"


def cmap_at(glyphs, x, y):
    if not (0 <= y < glyphs.shape[0] and 0 <= x < glyphs.shape[1]):
        return STONE
    g = int(glyphs[y, x])
    return nh.glyph_to_cmap(g) if nh.glyph_is_cmap(g) else None


def describe_glyph(obs, x, y):
    glyphs, chars = obs["glyphs"], obs["chars"]
    if not (0 <= y < glyphs.shape[0] and 0 <= x < glyphs.shape[1]):
        return "edge of map"
    g = int(glyphs[y, x])
    if nh.glyph_is_pet(g):
        return f"{nh.permonst(nh.glyph_to_mon(g)).mname} (YOUR PET - don't attack)"
    if nh.glyph_is_monster(g):
        return f"{nh.permonst(nh.glyph_to_mon(g)).mname} (monster)"
    if nh.glyph_is_invisible(g):
        return "unseen monster"
    if nh.glyph_is_cmap(g):
        c = nh.glyph_to_cmap(g)
        if 42 <= c <= 64:
            return "trap"
        return CMAP_NAMES.get(c, "unknown")
    if nh.glyph_is_object(g) or nh.glyph_is_body(g) or nh.glyph_is_statue(g):
        return f"item: {ITEM_CLASSES.get(chr(chars[y, x]), 'object')}"
    return "unknown"


class Tracker:
    """Remembers things across steps that a single screen doesn't show."""

    stairs2 = True  # keep Mines and main-dungeon levels of the same depth apart (older games turn it on later)
    item2 = True  # remember an item under @ while standing still (older games turn it on later)
    safety = True  # hard safety rules (depth limit, healing prompt) and monster facts; off for the old setup

    def __init__(self):
        self.down_stairs = {}     # depth -> (x, y)
        self.up_stairs = {}       # depth -> (x, y)
        self.all_down = {}        # depth -> every downstairs seen (a level can have two: main + branch)
        self.all_up = {}          # depth -> every upstairs seen (e.g. the Sokoban branch stairs on the level below the Oracle)
        self.stair_dest = {}      # (branch, depth) -> {(x, y): branch name the downstairs led to}
        self.under_me = {}        # (depth, x, y) -> cmap index of the square I'm standing on
        self.visited = {}         # depth -> set of (x, y)
        self.bad_targets = set()  # (depth, x, y) exploration targets we failed to reach
        self.nav_version = 2
        self.failed = {}          # action -> step it failed at (blocked for a few moves at this position)
        self.step = 0
        self.last_pos = None
        self.last_pray_turn = -10_000
        self.lycanthrope = False
        self.level_steps = {}
        self.prev_glyphs = None
        self.prev_depth = None
        self.item_here = False
        self.corpse_here = False
        self.level_branch = {}    # depth -> branch the remembered level info belongs to
        self.doors = {}           # depth -> (x, y) of every open or closed door seen (a monster in it hides the door glyph)

    def enter_level(self, depth, branch):
        """Dlvl N of the Mines and Dlvl N of the main dungeon are different levels: forget the old one's map."""
        old = self.level_branch.get(depth)
        if not self.stairs2:  # replaying moves from before the fix: only note which levels got mixed up
            if old is not None and old != branch:
                self.stale_depths = getattr(self, "stale_depths", set()) | {depth}
            self.level_branch[depth] = branch
            return
        stale = depth in getattr(self, "stale_depths", set())
        if stale:
            self.stale_depths.discard(depth)
        if stale or (old is not None and old != branch):
            for d in (self.down_stairs, self.up_stairs, self.all_down, self.visited, self.level_steps, self.doors):
                d.pop(depth, None)
            self.under_me = {k: v for k, v in self.under_me.items() if k[0] != depth}
            self.bad_targets = {k for k in self.bad_targets if k[0] != depth}
            if self.prev_depth == depth:
                self.prev_glyphs = None
        self.level_branch[depth] = branch

    def update(self, obs):
        bl = obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        self.enter_level(depth, int(bl[23]))
        glyphs = obs["glyphs"]
        # Remember what the square under @ was before we stepped on it.
        was_item, was_pos = self.item_here, getattr(self, "prev_pos", None)
        self.item_here = False
        self.corpse_here = False
        if self.prev_glyphs is not None and self.prev_depth == depth:
            c = cmap_at(self.prev_glyphs, x, y)
            if c is not None:
                self.under_me[(depth, x, y)] = c
            g = int(self.prev_glyphs[y, x])
            self.item_here = bool(nh.glyph_is_object(g) or nh.glyph_is_body(g))
            self.corpse_here = bool(nh.glyph_is_body(g))
        if self.item2 and was_item and was_pos == (depth, x, y):
            # Still on the same square: @ hides the pile, so the glyph check above can't see it any more.
            self.item_here = b"nothing here" not in bytes(obs["message"]).lower()
        self.prev_pos = (depth, x, y)
        self.prev_depth = depth
        for yy, xx in zip(*((glyphs >= nh.GLYPH_CMAP_OFF).nonzero())):
            c = cmap_at(glyphs, xx, yy)
            if c == DNSTAIR:
                self.down_stairs[depth] = (int(xx), int(yy))
                self.all_down.setdefault(depth, set()).add((int(xx), int(yy)))
            elif c == UPSTAIR:
                self.up_stairs[depth] = (int(xx), int(yy))
                self.all_up.setdefault(depth, set()).add((int(xx), int(yy)))
            if c in OPEN_DOORS or c in CLOSED_DOORS:
                self.doors.setdefault(depth, set()).add((int(xx), int(yy)))
            elif depth in self.doors:  # broken or gone: diagonal moves through it work again
                self.doors[depth].discard((int(xx), int(yy)))
        self.visited.setdefault(depth, set()).add((x, y))
        if (x, y, depth) != self.last_pos:
            self.failed.clear()
        self.last_pos = (x, y, depth)
        self.level_steps[depth] = self.level_steps.get(depth, 0) + 1
        self.step += 1
        self.prev_glyphs = glyphs.copy()
        # Remember when we last ate: the hunger state improved, or the game said we finished eating.
        hunger, turn = int(bl[21]), int(bl[20])
        msg = bytes(obs["message"]).decode("latin1")
        prev = getattr(self, "prev_hunger", None)
        if (prev is not None and hunger < prev) or "finish eating" in msg or "finished eating" in msg:
            self.last_ate_turn = turn
        self.prev_hunger = hunger


def food_text(obs, tracker):
    """One line about food, so players notice hunger coming before it's an emergency."""
    bl = obs["blstats"]
    hunger, turn = int(bl[21]), int(bl[20])
    foods = [chr(l) for l, c in zip(obs["inv_letters"], obs["inv_oclasses"]) if l and int(c) == FOOD_CLASS]
    ate = getattr(tracker, "last_ate_turn", None)
    since = f"last ate about {turn - ate} turns ago" if ate is not None else "no meal seen yet"
    pack = f"{len(foods)} food item(s) in pack ({', '.join(foods)})" if foods else "NO food in pack"
    tip = ""
    if tracker.corpse_here and hunger >= 1:
        tip = " | A corpse is here: if it's FRESH (just killed) and safe (lookup), eating it now saves your food."
    elif not foods and hunger >= 1:
        tip = " | Eat the next fresh, safe corpse you make, and pick up any food you see."
    if hunger >= 2 and foods:
        tip = " | You're hungry: eat now."
    return f"{HUNGER[min(hunger, 6)]}, {since} | {pack}{tip}"


def passable_at(glyphs, x, y):
    c = cmap_at(glyphs, x, y)
    return c is None or c not in IMPASSABLE  # None = monster/item standing on a floor


def bfs(glyphs, start):
    """Shortest walking distances (8-directional) over the known map from start."""
    from collections import deque
    dist, parent = {start: 0}, {start: None}
    q = deque([start])
    while q:
        cx, cy = q.popleft()
        for dx, dy, _ in DIRS.values():
            nx, ny = cx + dx, cy + dy
            if (nx, ny) in dist or not passable_at(glyphs, nx, ny):
                continue
            if dx and dy and (cmap_at(glyphs, nx, ny) in OPEN_DOORS | CLOSED_DOORS
                              or cmap_at(glyphs, cx, cy) in OPEN_DOORS):
                continue
            dist[(nx, ny)] = dist[(cx, cy)] + 1
            parent[(nx, ny)] = (cx, cy)
            q.append((nx, ny))
    return dist, parent


def mark_path_visited(glyphs, tracker, depth, a, b):
    """Travel moves many squares in one step; mark the likely path as visited."""
    _, parent = bfs(glyphs, a)
    node = b if b in parent else None
    while node is not None:
        tracker.visited.setdefault(depth, set()).add(node)
        node = parent[node]


def exploration_targets(obs, tracker, limit=4):
    """Frontier squares: known, walkable, never stood on, and next to unknown space. Nearest first."""
    bl = obs["blstats"]
    x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
    glyphs = obs["glyphs"]
    visited = tracker.visited.get(depth, set())
    dist, _ = bfs(glyphs, (x, y))
    if tracker.nav_version >= 2:
        return _targets_v2(glyphs, dist, visited, tracker, depth, limit)
    cands = []
    for (xx, yy), d in dist.items():
        if d == 0 or (xx, yy) in visited or (depth, xx, yy) in tracker.bad_targets:
            continue
        c = cmap_at(glyphs, xx, yy)
        if c is None:  # a monster (often your pet) or item hides the square: it may be a passage
            nbrs = [(dx, dy) for dx, dy, _ in DIRS.values()]
            kind = "passage (something is standing there)"
        elif c == DOORWAY or c in OPEN_DOORS or c in CLOSED_DOORS:
            nbrs = ((0, 1), (0, -1), (1, 0), (-1, 0))
            kind = "closed door" if c in CLOSED_DOORS else "doorway"
        elif c in CORRIDORS or c == 20:
            nbrs = [(dx, dy) for dx, dy, _ in DIRS.values()]
            kind = "corridor" if c in CORRIDORS else "dark area"
        else:
            continue
        if any(cmap_at(glyphs, xx + dx, yy + dy) == STONE for dx, dy in nbrs):
            cands.append((d, xx, yy, kind))
    cands.sort()
    targets = []
    for d, xx, yy, kind in cands:  # skip targets right next to one already chosen
        if all(max(abs(xx - tx), abs(yy - ty)) > 2 for _, tx, ty, _ in targets):
            targets.append((d, xx, yy, kind))
        if len(targets) == limit:
            break
    return targets


def n_passable(glyphs, x, y):
    return sum(passable_at(glyphs, x + dx, y + dy) for dx, dy, _ in DIRS.values())


def _targets_v2(glyphs, dist, visited, tracker, depth, limit):
    """Exploration v2: a corridor only counts as unexplored at its end (running through corridors doesn't
    mark every square as visited), and locked doors stay listed (last) so they can be kicked open."""
    cands = []
    for (xx, yy), d in dist.items():
        if d == 0 or (xx, yy) in visited:
            continue
        c = cmap_at(glyphs, xx, yy)
        stone_orth = any(cmap_at(glyphs, xx + dx, yy + dy) == STONE for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)))
        stone_any = any(cmap_at(glyphs, xx + dx, yy + dy) == STONE for dx, dy, _ in DIRS.values())
        if c is None:
            if stone_any and n_passable(glyphs, xx, yy) <= 1:
                cands.append((d, xx, yy, "passage end (something is standing there)"))
        elif c in CLOSED_DOORS:
            if (depth, xx, yy) in tracker.bad_targets:
                cands.append((d + 1000, xx, yy, "LOCKED door - unlock it (key, lock pick) or kick it open; NEVER kick in Minetown or when a shopkeeper is on the level"))
            elif stone_orth:
                cands.append((d, xx, yy, "closed door"))
        elif c == DOORWAY or c in OPEN_DOORS:
            if stone_orth and (depth, xx, yy) not in tracker.bad_targets:
                cands.append((d, xx, yy, "doorway"))
        elif c in CORRIDORS:
            if n_passable(glyphs, xx, yy) <= 1 and (depth, xx, yy) not in tracker.bad_targets:
                cands.append((d, xx, yy, "corridor end"))
        elif c == 20 and stone_any and (depth, xx, yy) not in tracker.bad_targets:
            cands.append((d, xx, yy, "dark area"))
    cands.sort()
    targets = []
    for d, xx, yy, kind in cands:
        if all(max(abs(xx - tx), abs(yy - ty)) > 2 for _, tx, ty, _ in targets):
            targets.append((d % 1000, xx, yy, kind))
        if len(targets) == limit:
            break
    return targets


def dead_ends(obs, tracker, limit=3):
    """Visited corridor dead ends: good places to search for hidden passages."""
    bl = obs["blstats"]
    x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
    glyphs = obs["glyphs"]
    dist, _ = bfs(glyphs, (x, y))
    out = [(d, xx, yy) for (xx, yy), d in dist.items()
           if cmap_at(glyphs, xx, yy) in CORRIDORS and n_passable(glyphs, xx, yy) <= 1]
    return sorted(out)[:limit]


def nearby_things(obs, radius=7):
    bl = obs["blstats"]
    x, y = int(bl[0]), int(bl[1])
    glyphs, chars = obs["glyphs"], obs["chars"]
    out = []
    for yy in range(max(0, y - radius), min(glyphs.shape[0], y + radius + 1)):
        for xx in range(max(0, x - radius), min(glyphs.shape[1], x + radius + 1)):
            if (xx, yy) == (x, y):
                continue
            g = int(glyphs[yy, xx])
            if nh.glyph_is_monster(g) or nh.glyph_is_pet(g) or nh.glyph_is_object(g) or nh.glyph_is_body(g):
                out.append((max(abs(xx - x), abs(yy - y)), describe_glyph(obs, xx, yy), offset_text(xx - x, yy - y)))
    out.sort()
    return [f"  {d} ({o})" for _, d, o in out[:6]]


def parse_prompt(screen, inv_letters=""):
    """Return (mode, allowed_action_names or None) for whatever the game is asking."""
    lines = screen.splitlines() if screen else [""]
    top = lines[0]
    # A long prompt wraps onto the next lines ("... Continue? [ynq] (" / "q" / ")"): rejoin it.
    joined, j = top.rstrip(), 1
    while j < min(3, len(lines)) and len(lines[j - 1].rstrip()) >= 75:
        joined += lines[j].strip()
        j += 1
    if j > 1 and re.search(r"\[([^\]]*)\]\s*(\(\S+\))?\s*$", joined):
        top = joined
    if "direction" in top.lower():
        return "direction", [f"dir_{d}" for d in DIRS] + ["dir_up", "dir_self", "escape_cancel"]  # no dir_down: digging down skips the depth limit
    m = re.search(r"\[([^\]]*)\]\s*(\(\S+\))?\s*$", top)
    if m:
        spec = m.group(1).split(" or ")[0]
        letters = set()
        for a, b in re.findall(r"([a-zA-Z])-([a-zA-Z])", spec):
            letters.update(chr(c) for c in range(ord(a), ord(b) + 1))
        spec = re.sub(r"[a-zA-Z]-[a-zA-Z]", "", spec)
        letters.update(c for c in spec if c.isalpha())
        if top.startswith("What do you want to"):  # the game only suggests likely items; any item may be chosen
            letters.update(inv_letters)
        acts = [f"key_{c}" for c in LETTERS if c in letters]
        if "$" in spec:
            acts.append("key_dollar")
        return "question", acts + ["escape_cancel"]
    if "(end)" in screen or re.search(r"\(\d+ of \d+\)", screen):
        letters = set(re.findall(r"(?:^|\s)([a-zA-Z]) - ", screen, re.M))
        return "menu", [f"key_{c}" for c in LETTERS if c in letters] + ["confirm_enter", "escape_cancel"]
    TEXT_PROMPTS = (r"\[type the name\]", r"^What monster do you want to (genocide|create)", r"^For what do you wish\?",
                    r"^Call (a|an|the) ", r"^What do you want to (name|call|write|engrave)", r"who are you\?\" -",
                    r"^What do you want to burn into", r"^Do you want to add to the current engraving\?")
    if (re.search(r"[?:]( [\w ]{0,30})?$", top.rstrip()) or re.search(r'[?:]" -( [\w ]{0,40})?$', top.rstrip())
            or any(re.search(p, top) for p in TEXT_PROMPTS)):
        # a question, maybe with an answer being typed (a guard's '"Hello stranger, who are you?" - ' too)
        # A typed answer (genocide, wishes, naming): spell it one key at a time, then confirm_enter.
        return "text", [f"key_{c}" for c in LETTERS] + ["key_space", "confirm_enter", "escape_cancel"]
    return "normal", None


HEAL_ORDER = ("full healing", "extra healing", "healing")


def healing_potion(obs):
    """(letter, name) of the best identified, not-cursed healing potion in the pack, or None."""
    found = []
    for letter, oc, s in zip(obs["inv_letters"], obs["inv_oclasses"], obs["inv_strs"]):
        if letter == 0:
            break
        text = bytes(s).decode("latin1").rstrip("\x00")
        if int(oc) != nh.POTION_CLASS or (" cursed" in text and "uncursed" not in text):
            continue
        for rank, kind in enumerate(HEAL_ORDER):
            if f"potion of {kind}" in text or f"potions of {kind}" in text:
                found.append((rank, chr(letter), text.strip()))
                break
    return min(found)[1:] if found else None


def depth_limit(obs):
    """Hard safety rule: the deepest level you may walk down to is experience level + 2.
    Exception: when Weak or worse with no food in the pack, one more level, since staying put means starving."""
    bl = obs["blstats"]
    if int(bl[23]) == 4:  # Sokoban: its stairs down only lead back to levels you have already been on
        return 99
    starving = int(bl[21]) >= 3 and not any(l and int(c) == FOOD_CLASS
                                            for l, c in zip(obs["inv_letters"], obs["inv_oclasses"]))
    return int(bl[18]) + 2 + (1 if starving else 0)


def smart_actions(obs, tracker):
    """Actions that make sense on the map right now."""
    bl = obs["blstats"]
    x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
    hp, maxhp, hunger, turn = int(bl[10]), int(bl[11]), int(bl[21]), int(bl[20])
    glyphs = obs["glyphs"]
    under = tracker.under_me.get((depth, x, y))
    acts = []
    for d, (dx, dy, _) in DIRS.items():
        target = cmap_at(glyphs, x + dx, y + dy)
        diagonal = dx != 0 and dy != 0
        if target in IMPASSABLE:
            continue
        doors = tracker.doors.get(depth, ())
        inside = 0 <= y + dy < glyphs.shape[0] and 0 <= x + dx < glyphs.shape[1]
        g_t = int(glyphs[y + dy, x + dx]) if inside else 0
        monster = inside and nh.glyph_is_monster(g_t) and not nh.glyph_is_pet(g_t)  # a pet can't be swapped with diagonally there
        if diagonal and not monster and (target in OPEN_DOORS or target in CLOSED_DOORS or under in OPEN_DOORS | CLOSED_DOORS
                                         or (x + dx, y + dy) in doors or (x, y) in doors):
            continue  # no diagonal moves into or out of a door; attacking a monster diagonally there still works
        if tracker.safety and 0 <= y + dy < glyphs.shape[0] and 0 <= x + dx < glyphs.shape[1]:
            g = int(glyphs[y + dy, x + dx])
            if nh.glyph_is_monster(g) and nh.permonst(nh.glyph_to_mon(g)).mname in ("floating eye", "cockatrice", "chickatrice"):
                continue  # hard safety rule: never offer a melee move into a floating eye (paralysis) or cockatrice (stoning)
        acts += [f"move_{d}", f"run_{d}"]
    stairs = tracker.down_stairs.get(depth)
    on_down = stairs == (x, y) or (x, y) in tracker.all_down.get(depth, ())
    if on_down and (not tracker.safety or depth + 1 <= depth_limit(obs)):
        acts.append("go_down_stairs")
    elif stairs and stairs != (x, y):  # on them but over the depth limit: travelling there would do nothing
        acts.append("travel_to_downstairs")
    if any(p not in (stairs, (x, y)) for p in tracker.all_down.get(depth, ())):
        acts.append("travel_to_other_downstairs")
    if depth > 1 and (tracker.up_stairs.get(depth) == (x, y) or (x, y) in getattr(tracker, "all_up", {}).get(depth, ())):
        acts.append("go_up_stairs")  # an escape route; never offered on Dlvl 1 (that would leave the dungeon)
    acts += [f"explore_{i + 1}" for i in range(len(exploration_targets(obs, tracker)))]
    acts += ["search", "search_10"]
    if hp < maxhp:
        acts.append("rest_20")
    msg = bytes(obs["message"]).decode("latin1").lower()
    if (tracker.item_here or "see here" in msg or "are here" in msg or "things here" in msg
            or "lands on the altar" in msg or msg.startswith("you drop")):  # just dropped something: allow picking it back up
        acts += ["pick_up", "look_here"]
    if any(w in msg for w in ("chest", "large box", "ice box")):
        acts.append("loot")
    if any(b"unpaid" in bytes(t) for t in obs["inv_strs"]) or any(w in msg for w in ("for sale", "unpaid", "you owe", "bill")):
        acts.append("pay")
    if int(obs["blstats"][14]) >= 5:  # enough power (Pw) for a level-1 spell
        acts.append("cast")
    if hunger >= 2 or tracker.corpse_here or "corpse" in msg:  # fresh kills can be eaten before you're hungry
        acts.append("eat")
    if any(cmap_at(glyphs, x + dx, y + dy) in CLOSED_DOORS for dx, dy, _ in DIRS.values()):
        acts.append("kick")
    acts += item_actions(obs)
    if tracker.safety and hp * 2 < maxhp and healing_potion(obs):
        acts.insert(0, "quaff_healing")
    inv = [bytes(t).decode("latin1") for t in obs["inv_strs"]]
    cursed_lev = any("cursed" in t and "uncursed" not in t and "levitation" in t and "(being worn" in t for t in inv)
    # NetHack "major trouble": low HP, Weak from hunger, lycanthropy, stuck levitating from a cursed item
    # Prayer timeout starts at 300 and drops 1 per turn; major trouble is fixed once it is below 200 (from about turn 100)
    # Deadly status conditions (stoning, sliming, strangling, food poisoning, terminal illness) are major trouble too
    cond = int(obs["blstats"][25])
    deadly = bool(cond & (nh.BL_MASK_STONE | nh.BL_MASK_SLIME | nh.BL_MASK_STRNGL | nh.BL_MASK_FOODPOIS | nh.BL_MASK_TERMILL))
    in_trouble = hp <= 5 or hp * 7 <= maxhp or hunger >= 3 or tracker.lycanthrope or cursed_lev or deadly
    since = turn - tracker.last_pray_turn
    # About to die: a prayer that may be too early only costs Luck, so offer it. NetHack resets the timeout to
    # rnz(350) after a prayer, so ~500 turns later it is usually safe again for any major trouble.
    desperate = hunger >= 4 or hp <= 5 or hp * 7 <= maxhp or deadly  # about to die anyway: a too-early prayer is worth the risk
    # Stoning, sliming and the like kill within a few turns: prayer is the only way out, so always offer it.
    if deadly or (in_trouble and turn >= 110 and (since > 500 or (desperate and since > 100))):
        acts.append("pray")
    blocked = {a for a, at in tracker.failed.items() if tracker.step - at < 5}
    return list(dict.fromkeys(a for a in acts if a not in blocked)) or ["search"]


# NetHack object classes, as used in inv_oclasses
WEAPON, ARMOR, RING, AMULET, TOOL, FOOD, POTION, SCROLL, SPBOOK, WAND = (
    nh.WEAPON_CLASS, nh.ARMOR_CLASS, nh.RING_CLASS, nh.AMULET_CLASS, nh.TOOL_CLASS, nh.FOOD_CLASS,
    nh.POTION_CLASS, nh.SCROLL_CLASS, nh.SPBOOK_CLASS, nh.WAND_CLASS)


def item_actions(obs):
    """Item actions that make sense given what is in the inventory."""
    classes, worn, wielded, accessory_on, spare_armor, spare_weapon = set(), False, False, False, False, False
    for letter, oc, s in zip(obs["inv_letters"], obs["inv_oclasses"], obs["inv_strs"]):
        if letter == 0:
            break
        text = bytes(s).decode("latin1")
        classes.add(int(oc))
        worn |= "(being worn)" in text
        wielded |= "weapon in" in text or "wielded" in text
        spare_armor |= int(oc) == ARMOR and "(being worn)" not in text
        spare_weapon |= int(oc) == WEAPON and "weapon in" not in text
        accessory_on |= "hand)" in text and int(oc) == RING or ("being worn" in text and int(oc) == AMULET)
    acts = []
    if spare_weapon:
        acts.append("wield")
    if classes & {WEAPON, FOOD, TOOL, POTION, int(nh.GEM_CLASS)}:  # anything can be thrown; these are the useful ones
        acts.append("throw")
    if spare_armor:
        acts.append("wear")
    if worn:
        acts.append("take_off")
    if RING in classes or AMULET in classes:
        acts.append("put_on")
    if accessory_on:
        acts.append("remove")
    if POTION in classes:
        acts.append("quaff")
        acts.append("dip")
    if SCROLL in classes or SPBOOK in classes:
        acts.append("read")
    if WAND in classes:
        acts.append("zap")
    digger = any(b"mattock" in bytes(t) or b"pick-axe" in bytes(t) or b"broad pick" in bytes(t) for t in obs["inv_strs"])  # "broad pick" = unidentified dwarvish mattock
    if TOOL in classes or digger:  # a dwarvish mattock is a weapon but is applied to dig
        acts.append("apply")
    if FOOD in classes:
        acts.append("eat")
    if classes:
        acts.append("drop")
    return acts


def navigation_text(obs, tracker):
    bl = obs["blstats"]
    x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
    lines = []
    glyphs = obs["glyphs"]
    if int(bl[23]) == 2:
        lines.append("You are in the GNOMISH MINES branch: crowded with gnomes, dwarves and hill orcs, dangerous below "
                     "experience level ~5. The main dungeon continues from the OTHER downstairs on the level where you "
                     "entered the Mines (Dlvl 2-4).")
    known = tracker.stair_dest.get((int(bl[23]), depth))
    if known:
        lines += [f"Known: the downstairs at {offset_text(sx - x, sy - y)} lead to the {dest}." for (sx, sy), dest in known.items()]
    threats = []
    for d, (dx, dy, _) in DIRS.items():
        if 0 <= y + dy < glyphs.shape[0] and 0 <= x + dx < glyphs.shape[1]:
            g = int(glyphs[y + dy, x + dx])
            if (nh.glyph_is_monster(g) and not nh.glyph_is_pet(g)) or nh.glyph_is_invisible(g):
                name = nh.permonst(nh.glyph_to_mon(g)).mname if nh.glyph_is_monster(g) else "unseen monster"
                if name in NO_MELEE:
                    lines.append(f"CAREFUL: {name} {d} - DON'T melee it: {NO_MELEE[name]}.")
                elif name in USUALLY_PEACEFUL:
                    lines.append(f"PEACEFUL: {name} {d} - never attack it ({USUALLY_PEACEFUL[name]}). "
                                 "If it blocks your way, wait a turn (search) or go around.")
                else:
                    threats.append(f"{name} {d} -> attack with move_{d}")
    hp, maxhp = int(bl[10]), int(bl[11])
    if threats:
        if tracker.safety and hp * 2 < maxhp:
            lines.append("THREATS NEXT TO YOU: " + "; ".join(threats) + ". Your HP is below half: heal or retreat "
                         "unless it is nearly dead.")
        else:
            lines.append("THREATS NEXT TO YOU: " + "; ".join(threats) + ". Fight it, don't run.")
    if tracker.safety:
        heal = healing_potion(obs)
        if heal and hp * 2 < maxhp:
            lines.append(f"!!! HP {hp}/{maxhp} and you carry a healing potion ({heal[0]} - {heal[1]}): "
                         "use quaff_healing NOW rather than keep fighting.")
        elif hp * 3 < maxhp:
            lines.append(f"!!! HP {hp}/{maxhp}: retreat (corridor or upstairs) before resting; never rest where "
                         "monsters can reach you.")
        since = int(bl[20]) - tracker.last_pray_turn
        if hp * 3 < maxhp and since < 1000:
            on_up = depth > 1 and tracker.up_stairs.get(depth) == (int(bl[0]), int(bl[1]))
            lines.append(f"PRAYER RISK: your last prayer was only {since} turns ago. Under about 1000 turns a prayer "
                         "often FAILS, and the monsters keep hitting you while you pray. "
                         + ("You are ON the upstairs: go_up_stairs is the safer escape. " if on_up else "")
                         + "Prefer an escape (stairs, a scaring tool, a potion, retreat) and pray only as a last resort.")
        lim = depth_limit(obs)
        if depth + 1 > lim:
            lines.append(f"DEPTH LIMIT: at XP level {int(bl[18])} you may go down only as far as Dlvl {lim}, so "
                         "go_down_stairs is not offered. Gain experience levels on this level first.")
        monsters = visible_monsters(obs)
        if monsters:
            lines.append("MONSTERS IN VIEW (facts from the monster encyclopedia):")
            lines += monsters
    stairs = tracker.down_stairs.get(depth)
    others = [p for p in tracker.all_down.get(depth, ()) if p != stairs]
    can_descend = not tracker.safety or depth + 1 <= depth_limit(obs)
    descend = "Use go_down_stairs to descend" if can_descend else "The DEPTH LIMIT stops you going down for now"
    for ox, oy in others:
        if (ox, oy) == (x, y):
            lines.append(f"You are STANDING ON A DOWNSTAIRS. {descend}.")
        else:
            lines.append(f"Another downstairs '>' is known: {offset_text(ox - x, oy - y)} (one of a level's two "
                         "downstairs leads to a branch such as the Gnomish Mines).")
    if stairs == (x, y):
        lines.append(f"You are STANDING ON THE DOWNSTAIRS. {descend}!")
    elif stairs:
        lines.append(f"Downstairs '>' known: {offset_text(stairs[0] - x, stairs[1] - y)}. Use travel_to_downstairs.")
    else:
        lines.append("Downstairs not found yet on this level. Explore.")
    targets = exploration_targets(obs, tracker)
    if targets:
        lines.append("Unexplored exits (explore_N walks there):")
        for i, (d, tx, ty, kind) in enumerate(targets, 1):
            lines.append(f"  explore_{i}: unexplored {kind}, {offset_text(tx - x, ty - y)} ({d} steps away)")
    else:
        lines.append("No unexplored exits known: search next to walls / dead ends for hidden passages.")
    if tracker.nav_version >= 2 and (not targets or tracker.level_steps.get(depth, 0) > 100) and not stairs:
        ends = dead_ends(obs, tracker)
        if ends:
            lines.append("Corridor dead ends (hidden passages are often there; stand on one and search ~10 times):")
            lines += [f"  {offset_text(ex - x, ey - y)} ({d} steps away)" for d, ex, ey in ends]
    things = nearby_things(obs)
    if things:
        lines.append("Nearby:")
        lines += things
    steps = tracker.level_steps.get(depth, 0)
    if steps > 150 and not stairs:
        lines.append(f"(You've spent {steps} moves on this level - try searching dead ends.)")
    return "\n".join(lines)


def status_text(obs):
    bl = obs["blstats"]
    hp, maxhp = int(bl[10]), int(bl[11])
    warn = "  <-- LOW HP!" if hp < maxhp / 3 else ""
    return (f"Depth {int(bl[12])} ({BRANCHES.get(int(bl[23]), 'branch ' + str(int(bl[23])))}) | HP {hp}/{maxhp}{warn} | "
            f"{HUNGER[min(int(bl[21]), 6)]} | XP level {int(bl[18])} | Turn {int(bl[20])}")


def surroundings(obs):
    x, y = int(obs["blstats"][0]), int(obs["blstats"][1])
    return "\n".join(f"  {d}: {describe_glyph(obs, x + dx, y + dy)}" for d, (dx, dy, _) in DIRS.items())


def inventory(obs):
    items = []
    for letter, s in zip(obs["inv_letters"], obs["inv_strs"]):
        if letter == 0:
            break
        items.append(f"  {chr(letter)} - {bytes(s).decode('latin1').rstrip(chr(0)).strip()}")
    return "\n".join(items) or "  (empty)"


# USD per million tokens (input, output) for cost tracking.
CLAUDE_PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.00, 10.00), "claude-opus-5-5": (4.00, 20.00)}
CLAUDE_ALIASES = {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5"}
_claude_client = None


def decision_schema(allowed):
    return {
        "type": "object",
        "properties": {
            "reason": {"type": "string"},
            "action": {"type": "string", "enum": allowed},
            "note": {"type": "string"},
        },
        "required": ["reason", "action", "note"],
        "additionalProperties": False,
    }


def ask_claude(model, system, user, allowed, effort):
    """One stateless Claude request per move. Returns (decision, usage dict)."""
    import anthropic
    global _claude_client
    if _claude_client is None:
        _claude_client = anthropic.Anthropic()
    kwargs = dict(
        model=model, max_tokens=16000, system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": decision_schema(allowed)}},
    )
    if model in ("claude-opus-5-5", "claude-sonnet-5-5"):
        # Server-side refusal fallback: if a safety classifier declines, the API retries on a fallback model.
        resp = _claude_client.beta.messages.create(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
    else:
        resp = _claude_client.messages.create(**kwargs)
    u = resp.usage
    p_in, p_out = CLAUDE_PRICES.get(model, (0, 0))
    usage = {"input_tokens": u.input_tokens, "output_tokens": u.output_tokens,
             "cost": (u.input_tokens * p_in + u.output_tokens * p_out) / 1e6, "stop_reason": resp.stop_reason}
    if resp.stop_reason == "refusal":
        return {"reason": "(model declined)", "action": allowed[0], "note": ""}, usage
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        out = json.loads(text)
        if out.get("action") not in allowed:
            raise ValueError(out.get("action"))
        return out, usage
    except (ValueError, json.JSONDecodeError):
        return {"reason": f"(unparseable reply: {text[:80]!r})", "action": allowed[0], "note": ""}, usage


def ask_model(model, messages, allowed, think, timeout=300):
    schema = decision_schema(allowed)
    body = {
        "model": model, "messages": messages, "stream": False, "format": schema, "think": think,
        # num_predict caps a reply that never ends (a small model can loop inside the JSON until the timeout).
        "options": {"temperature": 0.7, "num_ctx": 8192, "num_predict": 4096 if think else 1024}, "keep_alive": "30m",
    }
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    for attempt in range(3):  # a timeout or dropped connection retries instead of ending the game unsummarized
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                resp = json.loads(r.read())
            break
        except (TimeoutError, OSError) as e:  # urllib.error.URLError is an OSError
            last_error = e
    else:
        return {"reason": f"(model call failed 3 times: {type(last_error).__name__})", "action": allowed[0],
                "note": ""}, ""
    content = resp["message"]["content"]
    try:
        out = json.loads(content)
        if out.get("action") not in allowed:
            raise ValueError(out.get("action"))
        return out, resp["message"].get("thinking", "")
    except (ValueError, json.JSONDecodeError):
        return {"reason": f"(unparseable reply: {content[:80]!r})", "action": allowed[0], "note": ""}, ""


class Game:
    def __init__(self, seed, full_prompts=True, role=None):
        # role: a NetHack role such as "val" (Valkyrie); race, gender and alignment stay random.
        # None keeps the old behaviour, where the seed picks the whole character.
        self.env = gym.make("NetHackScore-v0", actions=nh.ACTIONS, character=role or "@", max_episode_steps=100_000)
        # gym.make keeps max_episode_steps for its own TimeLimit wrapper, so NLE kept its default of 5000
        # keypresses and force-quit long games. Lift NLE's own limit: only death (or the player) ends a game.
        self.env.unwrapped._max_episode_steps = 10**9
        if seed is not None:
            self.env.unwrapped.seed(seed, seed, False)
        self.obs, _ = self.env.reset()
        self.key_map = {int(a): i for i, a in enumerate(self.env.unwrapped.actions)}
        self.set_full_prompts(full_prompts)
        self.done = False
        self.score = 0.0
        self.on_move = None

    def set_full_prompts(self, on):
        """NLE normally answers item prompts ("What do you want to drop?") and many yes/no questions with Escape.
        Turning this on lets the player answer them, which item actions need."""
        self.env.unwrapped._allow_all_yn_questions = on
        self.env.unwrapped._allow_all_modes = on

    def press(self, key):
        if self.done or ord(key) not in self.key_map:
            return
        self.obs, r, term, trunc, _ = self.env.step(self.key_map[ord(key)])
        self.score += r
        self.done = term or trunc
        if self.on_move:
            bl = self.obs["blstats"]
            self.on_move(int(bl[12]), int(bl[0]), int(bl[1]))

    def travel_to(self, dx, dy):
        """Use NetHack's travel command: '_', cursor to self '@', move cursor by (dx, dy), confirm '.'."""
        self.press("_")
        self.press("@")
        for _ in range(abs(dx) // 8):
            self.press("L" if dx > 0 else "H")
        for _ in range(abs(dx) % 8):
            self.press("l" if dx > 0 else "h")
        for _ in range(abs(dy) // 8):
            self.press("J" if dy > 0 else "K")
        for _ in range(abs(dy) % 8):
            self.press("j" if dy > 0 else "k")
        self.press(".")


class Session:
    """One game plus everything the agent remembers about it. Shared by agent.py and play_cli.py."""

    def __init__(self, seed=None, basic=False, history_len=8, full_prompts=True, role=None):
        self.game = Game(seed, full_prompts, role)
        self.tracker = Tracker()
        self.game.on_move = lambda d, x, y: self.tracker.visited.setdefault(d, set()).add((x, y))
        self.basic = basic
        self.history_len = history_len
        self.history = []
        self.notes = []
        self.steps = 0
        self.max_depth = 1
        self.screen = ""
        self.mode = None
        self.allowed = []
        self._obs = None

    @property
    def system_prompt(self):
        return SYSTEM_PROMPT_BASIC if self.basic else SYSTEM_PROMPT_SMART

    more_fix = True  # also spot a --More-- that wrapped onto the next line (replays of older moves turn this off)

    def _has_more(self, screen):
        if "--More--" in screen:
            return True
        return self.more_fix and "--More--" in "".join(line.rstrip() for line in screen.splitlines())

    def observe(self):
        """Advance past --More--, then return the text the player sees (None if the game is over)."""
        game, tracker = self.game, self.tracker
        screen = screen_text(game.obs)
        guard = 0
        while self._has_more(screen) and not game.done and guard < 20:
            self.history.append({"action": "(auto) dismiss --More--", "message": screen.splitlines()[0].strip()})
            game.press("\r")
            screen = screen_text(game.obs)
            guard += 1
        if game.done:
            return None
        pend = getattr(self, "_pending_descent", None)
        if pend is not None:  # the descent finished only after a --More--: you stand on the new level's upstairs
            self._pending_descent = None
            bl = game.obs["blstats"]
            if int(bl[12]) == pend[2] + 1:
                tracker.enter_level(int(bl[12]), int(bl[23]))
                tracker.up_stairs[int(bl[12])] = (int(bl[0]), int(bl[1]))
                if tracker.stairs2:
                    tracker.stair_dest.setdefault((pend[3], pend[2]), {})[pend[:2]] = \
                    BRANCHES.get(int(bl[23]), "another branch")
        obs = self._obs = game.obs
        self.screen = screen
        self.max_depth = max(self.max_depth, int(obs["blstats"][12]))
        self.last_turn = max(getattr(self, "last_turn", 0), int(obs["blstats"][20]))
        tracker.update(obs)
        if self.basic:
            mode = "basic"
            allowed = [a for a in ALL_ACTIONS if not a.startswith(("dir_", "explore_", "travel_"))]
        else:
            mode, allowed = parse_prompt(screen, "".join(chr(c) for c in obs["inv_letters"] if c))
            if allowed is None:
                allowed = smart_actions(obs, tracker)
        self.mode, self.allowed = mode, allowed

        recent = "\n".join(f"  {h['action']} -> {h['message'] or '(no message)'}"
                           for h in self.history[-self.history_len:])
        parts = [f"SCREEN:\n{screen}"]
        if self.basic:
            parts.append(f"WHAT IS NEXT TO YOU (@):\n{surroundings(obs)}")
        elif mode == "normal":
            parts += [f"STATUS: {status_text(obs)}"]
            if tracker.safety:
                parts.append(f"FOOD: {food_text(obs, tracker)}")
            parts += [
                      f"NEXT TO YOU:\n{surroundings(obs)}",
                      f"NAVIGATION:\n{navigation_text(obs, tracker)}"]
        else:
            parts.append(f"THE GAME IS ASKING YOU SOMETHING ({mode}): \"{screen.splitlines()[0].strip()}\"\n"
                         "Answer it with one of the actions below.")
        parts += [f"INVENTORY:\n{inventory(obs)}", f"YOUR RECENT MOVES:\n{recent or '  (none yet)'}"]
        if not self.basic:
            notes = "\n".join(f"  [move {n}] {t}" for n, t in self.notes[-8:])
            parts.append(f"YOUR NOTES:\n{notes or '  (none yet)'}")
            parts.append("ACTIONS YOU CAN TAKE NOW:\n" + "\n".join(f"  {a}: {ALL_ACTIONS[a][1]}" for a in allowed))
        parts.append("Choose your next action.")
        return "\n\n".join(parts)

    def act(self, action, note="", check=True):
        """Carry out one chosen action (must be in self.allowed). Returns the game's message."""
        if check and action not in self.allowed:  # before keeping the note, so a rejected move leaves no trace
            raise ValueError(f"{action!r} is not allowed now; choose from: {', '.join(self.allowed)}")
        if note and note.strip():
            self.notes.append((self.steps + 1, note.strip()[:200]))
        game, tracker, obs, mode = self.game, self.tracker, self._obs, self.mode
        before = (int(obs["blstats"][0]), int(obs["blstats"][1]), int(obs["blstats"][12]))
        if action in ("travel_to_downstairs", "travel_to_other_downstairs"):
            sx, sy = tracker.down_stairs[before[2]]
            if action == "travel_to_other_downstairs":
                sx, sy = next(p for p in sorted(tracker.all_down[before[2]]) if p not in ((sx, sy), before[:2]))
            game.travel_to(sx - before[0], sy - before[1])
            after_xy = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
            mark_path_visited(obs["glyphs"], tracker, before[2], before[:2], after_xy)
        elif action.startswith("explore_"):
            targets = exploration_targets(obs, tracker)
            _, tx, ty, _ = targets[int(action.split("_")[1]) - 1]
            dx, dy = tx - before[0], ty - before[1]
            if max(abs(dx), abs(dy)) == 1:
                game.press(next(k for ddx, ddy, k in DIRS.values() if (ddx, ddy) == (dx, dy)))
            else:
                game.travel_to(dx, dy)
                after_xy = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
                mark_path_visited(obs["glyphs"], tracker, before[2], before[:2], after_xy)
            if (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) == before[:2]:
                tracker.bad_targets.add((before[2], tx, ty))
        elif action == "quaff_healing":
            heal = healing_potion(obs)
            game.press("q")
            if "fountain" in screen_text(game.obs).splitlines()[0].lower():
                game.press("n")  # "Drink from the fountain?" no: drink the potion
            if heal:
                game.press(heal[0])
        else:
            for k in ALL_ACTIONS[action][0]:
                game.press(k)
        if action == "pray":
            tracker.last_pray_turn = int(obs["blstats"][20])
        self.steps += 1
        msg = bytes(game.obs["message"]).decode("latin1").rstrip("\x00").strip()
        self.history.append({"action": action, "message": msg})
        top = bytes(game.obs["tty_chars"][0]).decode("latin1")
        if "feel feverish" in msg or "feel feverish" in top or "You turn into a were" in top or "You feel like a new were" in top:
            tracker.lycanthrope = True  # also check the screen's top line: the message field can miss text shown before a --More--
        # A successful prayer ("shimmering light") fixes every major trouble, lycanthropy included. Its later
        # messages ("You feel purified") are usually lost behind a --More--, so key the cure on the light.
        if any(t in msg or t in top for t in ("feel purified", "surrounded by a shimmering light")):
            tracker.lycanthrope = False
        if "staircase up here" in msg and not game.done:
            bl = game.obs["blstats"]
            tracker.enter_level(int(bl[12]), int(bl[23]))
            tracker.up_stairs[int(bl[12])] = (int(bl[0]), int(bl[1]))
        if "staircase down here" in msg and not game.done:  # stairs hidden under items show up only this way
            bl = game.obs["blstats"]
            tracker.enter_level(int(bl[12]), int(bl[23]))
            tracker.down_stairs[int(bl[12])] = (int(bl[0]), int(bl[1]))
            tracker.all_down.setdefault(int(bl[12]), set()).add((int(bl[0]), int(bl[1])))
        after = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]), int(game.obs["blstats"][12]))
        if action == "go_down_stairs" and not game.done and after[2] == before[2] and "--More--" in screen_text(game.obs):
            self._pending_descent = (*before, int(obs["blstats"][23]))
        if action == "go_down_stairs" and not game.done and after[2] == before[2] + 1:
            tracker.enter_level(after[2], int(game.obs["blstats"][23]))
            tracker.up_stairs[after[2]] = after[:2]  # you arrive on the upstairs (items may hide them later)
            tracker.stair_dest.setdefault((int(obs["blstats"][23]), before[2]), {})[before[:2]] = \
                BRANCHES.get(int(game.obs["blstats"][23]), "another branch")
        if action.startswith(("move_", "run_", "explore_", "travel_")) and after == before and mode == "normal":
            if not re.search(r"\b(hit|miss|bite|kill|attack|swap|destroy)", msg.lower()):
                d = action.split("_", 1)[1] if action.startswith(("move_", "run_")) else None
                g = int(obs["glyphs"][before[1] + DIRS[d][1], before[0] + DIRS[d][0]]) if d in DIRS else -1
                if not (g >= 0 and (nh.glyph_is_monster(g) or nh.glyph_is_invisible(g))):  # attacking isn't "failing"
                    tracker.failed[action] = tracker.step
        return msg

    def summary(self):
        bl = self.game.obs["blstats"]
        return {"steps": self.steps, "died": bool(self.game.done), "max_depth": self.max_depth,
                "turns": max(int(bl[20]), getattr(self, "last_turn", 0)), "score": self.game.score, "final_screen": screen_text(self.game.obs)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="qwen3:4b", help="Ollama model, or haiku/sonnet/opus (or a full claude-* id)")
    ap.add_argument("--steps", type=int, default=500, help="max model decisions (0 = play until death)")
    ap.add_argument("--effort", default="medium", help="Claude effort: low|medium|high|xhigh|max")
    ap.add_argument("--max-cost", type=float, default=20.0, help="stop a Claude game after this many USD")
    ap.add_argument("--seed", type=int, default=None, help="same seed = same dungeon and character")
    ap.add_argument("--role", default=None, help="fix the character's role, e.g. val (Valkyrie); default: the seed picks it")
    ap.add_argument("--think", action="store_true", help="let Qwen think before each move (slower)")
    ap.add_argument("--basic", action="store_true", help="original agent: no hints or action filtering")
    ap.add_argument("--history", type=int, default=8, help="recent moves to remember")
    ap.add_argument("--delay", type=float, default=0.0, help="extra seconds between moves")
    ap.add_argument("--quiet", action="store_true", help="no live screen")
    args = ap.parse_args()
    args.model = CLAUDE_ALIASES.get(args.model, args.model)

    if args.model.startswith("claude-"):
        from dotenv import load_dotenv
        load_dotenv()  # reads ANTHROPIC_API_KEY from .env if present
    sess = Session(args.seed, args.basic, args.history, role=args.role)
    cost = 0.0
    os.makedirs("runs", exist_ok=True)
    tag = args.model.replace(":", "-") + ("-basic" if args.basic else "")
    log_path = f"runs/{datetime.now():%Y%m%d-%H%M%S}-{tag}.jsonl"
    log = open(log_path, "w")
    t0 = time.time()

    stop_reason = None
    while not args.steps or sess.steps < args.steps:
        user = sess.observe()
        if user is None:
            break
        if cost >= args.max_cost:
            stop_reason = f"cost cap ${args.max_cost:.2f} reached"
            break
        t = time.time()
        usage = None
        if args.model.startswith("claude-"):
            decision, usage = ask_claude(args.model, sess.system_prompt, user, sess.allowed, args.effort)
            thinking = ""
            cost += usage["cost"]
        else:
            messages = [{"role": "system", "content": sess.system_prompt}, {"role": "user", "content": user}]
            decision, thinking = ask_model(args.model, messages, sess.allowed, args.think)
        dt = time.time() - t
        action = decision["action"]
        screen, mode, allowed = sess.screen, sess.mode, sess.allowed
        msg = sess.act(action, decision.get("note", ""))
        bl = sess.game.obs["blstats"]

        log.write(json.dumps({
            "step": sess.steps, "mode": mode, "screen": screen, "allowed": allowed, "reason": decision["reason"],
            "action": action, "thinking": thinking, "result_message": msg, "seconds": round(dt, 2),
            "score": sess.game.score, "depth": int(bl[12]), "note": decision.get("note", ""),
            "usage": usage, "cost_so_far": round(cost, 4),
        }) + "\n")
        log.flush()

        if not args.quiet:
            sys.stdout.write("\x1b[H\x1b[2J")
            print(screen_text(sess.game.obs))
            print("-" * 80)
            print(f"step {sess.steps}/{args.steps} | {dt:.1f}s | depth {int(bl[12])} | HP {int(bl[10])}/{int(bl[11])} "
                  f"| score {sess.game.score:.0f} | {mode}")
            print(f"{args.model}: {decision['reason']}")
            print(f"  -> {action}")
            sys.stdout.flush()
        if args.delay:
            time.sleep(args.delay)

    summary = {"summary": True, "model": args.model, "think": args.think, "basic": args.basic, "seed": args.seed, "role": args.role,
               "effort": args.effort if args.model.startswith("claude-") else None, "cost_usd": round(cost, 4),
               "stop_reason": stop_reason, **sess.summary(), "minutes": round((time.time() - t0) / 60, 1)}
    log.write(json.dumps(summary) + "\n")
    log.close()
    print("\n=== GAME OVER ===" if summary["died"] else f"\n=== STOPPED ({stop_reason or 'step limit'}) ===")
    print(f"steps {summary['steps']}, max depth {summary['max_depth']}, game turns {summary['turns']}, "
          f"score {summary['score']:.0f}, {summary['minutes']} min, cost ${cost:.2f}")
    print(f"log: {log_path}")


if __name__ == "__main__":
    main()
