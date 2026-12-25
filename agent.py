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
ALL_ACTIONS["key_next_page"] = (">", "show the next page of this menu")
ALL_ACTIONS["key_prev_page"] = ("<", "show the previous page of this menu")
ALL_ACTIONS["key_colon"] = (":", "choose the ':' entry of this menu (e.g. look inside a container)")
for _i in range(1, 5):
    ALL_ACTIONS[f"explore_{_i}"] = ("", "walk to exploration target #%d (see NAVIGATION)" % _i)
# Harness v2 (--harness 2): bigger actions that run several turns and stop by themselves when a decision is needed.
for _d in DIRS:
    ALL_ACTIONS[f"fight_{_d}"] = ("", f"attack the monster {_d} again and again until it dies, you drop below half HP, "
                                      "or another monster comes next to you")
ALL_ACTIONS.update({
    "rest_full": ("", "rest until HP is full (stops early if a monster shows up, you get hungrier, or you are hurt)"),
    "explore_auto": ("", "keep exploring, one unexplored exit after another, until something happens (a monster, an "
                         "item, a message, the downstairs)"),
    "descend": ("", "walk to the known downstairs and go down them"),
    "eat_food": ("", "eat the most filling safe food in your pack (never corpses or tins)"),
    "search_hidden": ("", "walk to the most promising spot for a hidden passage not searched yet (a corridor dead end, "
                          "else a room wall facing unexplored rock) and search there 15 turns"),
})
ALL_ACTIONS["kick_door"] = ("", "walk to the nearest locked door and kick it until it opens (stops if you get hurt)")
MACROS = {"rest_full", "explore_auto", "descend", "eat_food", "search_hidden", "kick_door"} | {f"fight_{_d}" for _d in DIRS}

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

SYSTEM_PROMPT_V3 = """You are playing NetHack, the classic roguelike, one decision at a time.
Goal: survive, explore, find the downstairs '>' and descend as deep as possible.

Map symbols: @ is you (other @ are humans or elves). Letters are monsters. '.' floor, '#' corridor, '|' '-' walls,
'+' door, '>' downstairs, '<' upstairs, '{' fountain, '_' altar.

How this works: each action is one decision; the game does the walking, the item letters and the directions for you.
The view lists MONSTERS IN VIEW (M1, M2, ... nearest first, with peaceful/hostile from the game itself), ITEMS IN VIEW
(I1, ...) and FEATURES (F1, ...); actions name them (fight_M1, throw_b_at_M2, goto_I1, eat_d, wear_g). The ids are
for this move only. Multi-step actions (explore_auto, fight_M, rest_full, descend, goto_, flee, ...) stop by
themselves when something new happens, so you get to decide again. Only actions that make sense right now are
offered, and some unsafe ones never are (meleeing a floating eye, eating an unsafe corpse, praying when it would fail).
The NAVIGATION and DUNGEON MEMORY sections are computed by the game: trust them over your own reading of the map.

Strategy:
- Explore with explore_auto; take the downstairs when you are ready (descend). Arrive on new levels at full HP.
- Fight hostile monsters next to you (fight_M). Most monsters are as fast as you: running only works against slower
  ones (compare the speeds shown). Fight in corridors and doorways so only one can reach you.
- Stop fighting early: below about half HP retreat (flee, go_up_stairs), write Elbereth (engrave_elbereth) and
  rest on it, or drink a known healing potion. Pray (when offered) at HP 1/7 or less, or when Weak from hunger.
- Kill nymphs (they steal) and dangerous monsters at range when you can (throw_, fire_, zap_).
- Pick up food and useful items; eat fresh safe corpses to save your rations; wear armor you find.
  Unknown potions, scrolls, rings and wands are a gamble: use them when it is safe or when nothing else helps.

Reply with JSON: a SHORT reason (one sentence), the action, and a note.
The note is your long-term memory: write something worth remembering for later moves (e.g. "Dlvl 2: shop in
the south room; locked door east of start") or an empty string. Your recent notes are shown to you each move."""

# Revision of harness v2's behaviour, saved with each game so old games replay exactly as they were played.
# 1: as first played (opus-g70, g71). 2: fight_ asks before attacking a peaceful monster.
# 3: search_hidden keeps one target until searched and walks on through harmless messages (pets, noises).
# A game can switch to a newer revision mid-game: harness_rev_from = {"3": 80} means from its 81st move on.
HARNESS_REV = 3

HARNESS2_PROMPT = """

Bigger actions are offered when they make sense: fight_<direction> keeps attacking one monster, rest_full rests
until healed, explore_auto explores until something happens, descend walks to the known downstairs and goes down,
eat_food eats your best food, search_hidden searches the most promising spot for a hidden passage, kick_door kicks
open a locked door. Each stops by itself when something needs your decision. Prefer them to single steps.
Some unsafe moves are never offered: attacking monsters whose touch hurts you, throwing your wielded weapon or (unless
taming a dog or cat) your food, zapping an unidentified wand in a direction with no monster, and attacking peacefuls.
The DUNGEON MEMORY section is kept up to date by the game: trust it over old notes."""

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
    on_forget = None  # harness 3 rev 23: called with the depth whose remembered level belongs to another branch
    food22 = False  # harness 3 rev 22: the FOOD line counts items, not inventory letters
    stairs3 = False  # harness 3 rev 16: forget every upstairs on a branch change; the first upstairs seen stay the main ones
    item2 = True  # remember an item under @ while standing still (older games turn it on later)
    safety = True  # hard safety rules (depth limit, healing prompt) and monster facts; off for the old setup
    harness2 = False  # bigger actions, more hard safety rules and a DUNGEON MEMORY section (--harness 2)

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
        self.shops = {}           # depth -> kinds of shop entered there (harness v2 memory)
        self.searched = {}        # (depth, x, y) -> turns spent searching there with search_hidden
        self.shop_sound = set()   # depths where a shopkeeper was heard: never kick doors there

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
            if self.stairs3:
                self.all_up.pop(depth, None)
            self.under_me = {k: v for k, v in self.under_me.items() if k[0] != depth}
            self.bad_targets = {k for k in self.bad_targets if k[0] != depth}
            if self.prev_depth == depth:
                self.prev_glyphs = None
            if self.on_forget:
                self.on_forget(depth)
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
                if not (self.stairs3 and depth in self.down_stairs):
                    self.down_stairs[depth] = (int(xx), int(yy))
                self.all_down.setdefault(depth, set()).add((int(xx), int(yy)))
            elif c == UPSTAIR:
                if not (self.stairs3 and depth in self.up_stairs):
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
        elif getattr(self, "ate27", False) and re.search(
                r"You (stop|resume) eating|This .* (corpse|meat) tastes|is delicious|Blecch|Rotten food|hits the spot|"
                r"You're having a hard time getting all of it down|You finish" + (
                    " eating" if getattr(self, "ate29", False) else ""), msg):
            self.last_ate_turn = turn  # harness3 rev 27: a meal that was interrupted or only partly eaten counts
        self.prev_hunger = hunger


def food_text(obs, tracker):
    """One line about food, so players notice hunger coming before it's an emergency."""
    bl = obs["blstats"]
    hunger, turn = int(bl[21]), int(bl[20])
    foods = [chr(l) for l, c in zip(obs["inv_letters"], obs["inv_oclasses"]) if l and int(c) == FOOD_CLASS]
    ate = getattr(tracker, "last_ate_turn", None)
    since = f"last ate about {turn - ate} turns ago" if ate is not None else "no meal seen yet"
    pack = f"{len(foods)} food item(s) in pack ({', '.join(foods)})" if foods else "NO food in pack"
    if foods and getattr(tracker, "food22", False):
        n = 0
        for l, c, t in zip(obs["inv_letters"], obs["inv_oclasses"], obs["inv_strs"]):
            if l and int(c) == FOOD_CLASS:
                m = re.match(r"(\d+) ", bytes(t).decode("latin1"))
                n += int(m.group(1)) if m else 1
        pack = f"{n} food item(s) in pack (letters {', '.join(foods)})"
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
        return _targets_v2(glyphs, dist, visited, tracker, depth, limit, strict=tracker.harness2)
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


def _targets_v2(glyphs, dist, visited, tracker, depth, limit, strict=False):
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
            # Dark corridors show only the squares next to you, so (harness v2) any corridor square never stood on
            # may lead somewhere; travel marks its whole path as visited.
            links = 0 if strict else n_passable(glyphs, xx, yy)
            if links <= 1 and (depth, xx, yy) not in tracker.bad_targets:
                cands.append((d, xx, yy, "corridor end"))
        elif c == 20 and stone_any and (depth, xx, yy) not in tracker.bad_targets:
            cands.append((d, xx, yy, "dark area"))
        elif strict and c in FLOORS and stone_orth and (depth, xx, yy) not in tracker.bad_targets:
            cands.append((d, xx, yy, "unseen part of a room"))  # a dark room seen only partly (harness v2)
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


def hidden_spots(obs, tracker, limit=10):
    """Places to search for hidden passages (harness v2), best first, as (x, y, kind): corridor dead ends, then
    room floor squares next to a wall with a large unexplored area behind it. Spots searched 30+ turns are left out."""
    bl = obs["blstats"]
    x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
    glyphs = obs["glyphs"]
    covered = [(k[1], k[2]) for k, v in tracker.searched.items() if k[0] == depth and v >= 30]
    done = lambda xx, yy: any(max(abs(xx - cx), abs(yy - cy)) <= 1 for cx, cy in covered)
    out = [(xx, yy, "corridor dead end") for _, xx, yy in dead_ends(obs, tracker, limit=limit) if not done(xx, yy)]
    dist, _ = bfs(glyphs, (x, y))
    walls = []
    for (xx, yy), d in dist.items():
        if cmap_at(glyphs, xx, yy) not in FLOORS or done(xx, yy):
            continue
        best = 0
        for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            if cmap_at(glyphs, xx + dx, yy + dy) not in WALLS:
                continue
            unseen = 0  # unexplored squares in a 5-wide band reaching 12 squares past the wall
            for k in range(2, 14):
                for side in range(-2, 3):
                    px, py = xx + dx * k + dy * side, yy + dy * k + dx * side
                    if 0 <= py < glyphs.shape[0] and 0 <= px < glyphs.shape[1] and cmap_at(glyphs, px, py) == STONE:
                        unseen += 1
            best = max(best, unseen)
        if best >= 40:
            walls.append((-best, d, xx, yy))
    picked = []
    for _, _, xx, yy in sorted(walls):  # one spot per stretch of wall: a search covers the 8 squares around you
        if all(max(abs(xx - px), abs(yy - py)) >= 3 for px, py in picked):
            picked.append((xx, yy))
    out += [(xx, yy, "room wall facing unexplored rock") for xx, yy in picked]
    return out[:limit]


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


def question_live(obs):
    """NetHack's own flags: is a yes/no (or item) question or a text question waiting for an answer right now?
    None when the observation doesn't carry them."""
    misc = obs.get("misc") if hasattr(obs, "get") else None
    if misc is None:
        return None
    return bool(int(misc[0]) or int(misc[1]))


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


# Valkyrie rank titles, as on the bottom line ("Agent the Stripling"): Valkyries are born cold resistant.
VALKYRIE_RANKS = {"Stripling", "Skirmisher", "Fighter", "Man-at-arms", "Woman-at-arms", "Warrior", "Swashbuckler",
                  "Hero", "Heroine", "Champion", "Lord", "Lady"}
COLD_PASSIVE = {"brown mold", "blue jelly"}  # their only harm is a cold touch
DOMESTIC = {"little dog", "dog", "large dog", "kitten", "housecat", "large cat", "pony", "horse", "warhorse"}
XP_FOR_LEVEL = [0, 20, 40, 80, 160, 320, 640, 1280, 2560, 5120, 10000, 20000, 40000, 80000, 160000]
FOOD_NUTRITION = {"food ration": 800, "lembas wafer": 800, "cram ration": 600, "K-ration": 400, "C-ration": 300,
                  "tripe ration": 200, "pancake": 200, "lump of royal jelly": 200, "lichen corpse": 200,
                  "melon": 100, "cream pie": 100, "candy bar": 100, "orange": 80, "banana": 80, "slime mold": 80,
                  "egg": 80, "apple": 50, "pear": 50, "carrot": 50, "fortune cookie": 40, "clove of garlic": 40,
                  "sprig of wolfsbane": 40, "kelp frond": 30, "eucalyptus leaf": 30}


def cold_resistant(obs):
    m = re.search(r"\bthe ([A-Z][\w-]*)", bytes(obs["tty_chars"][22]).decode("latin1"))
    return bool(m and m.group(1) in VALKYRIE_RANKS)


def melee_hazard(obs, name, hard=False):
    """Why meleeing this monster hurts this character, or None. hard=True: only hazards worth forbidding the move
    (an acid blob just corrodes the weapon a little)."""
    if name in COLD_PASSIVE and cold_resistant(obs):
        return None
    if hard and name == "acid blob":
        return None
    return NO_MELEE.get(name)


def monster_at(glyphs, x, y):
    """Name of the non-pet monster shown at (x, y), or None."""
    if not (0 <= y < glyphs.shape[0] and 0 <= x < glyphs.shape[1]):
        return None
    g = int(glyphs[y, x])
    if nh.glyph_is_monster(g) and not nh.glyph_is_pet(g):
        return nh.permonst(nh.glyph_to_mon(g)).mname
    return None


def hostiles_near(obs, radius):
    """(name, distance, dx, dy) of visible non-pet monsters within radius, except the usually peaceful ones."""
    bl, glyphs = obs["blstats"], obs["glyphs"]
    x, y = int(bl[0]), int(bl[1])
    found = []
    for yy in range(max(0, y - radius), min(glyphs.shape[0], y + radius + 1)):
        for xx in range(max(0, x - radius), min(glyphs.shape[1], x + radius + 1)):
            name = monster_at(glyphs, xx, yy) if (xx, yy) != (x, y) else None
            if name and name not in USUALLY_PEACEFUL and nh.permonst(nh.glyph_to_mon(int(glyphs[yy, xx]))).mmove > 0:
                found.append((name, max(abs(xx - x), abs(yy - y)), xx - x, yy - y))
    return sorted(found, key=lambda t: t[1])


def n_downstairs(obs):
    g = obs["glyphs"]
    return sum(1 for yy, xx in zip(*((g >= nh.GLYPH_CMAP_OFF).nonzero())) if cmap_at(g, xx, yy) == DNSTAIR)


def best_food(obs):
    """(letter, text) of the most filling safe food in the pack. Corpses may be old (a lizard corpse is kept against
    stoning) and tins take many turns to open, so both are skipped; lichen corpses never rot."""
    best = None
    for letter, oc, s in zip(obs["inv_letters"], obs["inv_oclasses"], obs["inv_strs"]):
        if letter == 0:
            break
        text = bytes(s).decode("latin1").rstrip("\x00").strip()
        if int(oc) != FOOD_CLASS or re.search(r"\btins?\b", text) or ("corpse" in text and "lichen" not in text):
            continue
        n = max((v for k, v in FOOD_NUTRITION.items() if k in text), default=50)
        if best is None or n > best[0]:
            best = (n, chr(letter), text)
    return best[1:] if best else None


def harness2_actions(obs, tracker, acts):
    """Harness v2: add the bigger actions where they make sense, and drop resting next to a monster."""
    bl = obs["blstats"]
    x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
    hp, maxhp, hunger = int(bl[10]), int(bl[11]), int(bl[21])
    near = hostiles_near(obs, 6)
    adjacent = [h for h in near if h[1] == 1]
    extra = []
    for name, _, dx, dy in adjacent:
        d = next(d for d, (ddx, ddy, _) in DIRS.items() if (ddx, ddy) == (dx, dy))
        if f"move_{d}" in acts and not melee_hazard(obs, name, hard=True):
            extra.append(f"fight_{d}")
    if adjacent:
        acts = [a for a in acts if a not in ("rest_20", "search_10")]  # resting next to a monster just gets you hit
    elif not near:
        if hp < maxhp:
            extra.append("rest_full")
        targets = exploration_targets(obs, tracker)
        if any("LOCKED" not in t[3] for t in targets):
            extra.append("explore_auto")
        elif targets and depth not in tracker.shop_sound and depth not in tracker.shops:
            extra.append("kick_door")
        if not tracker.down_stairs.get(depth) and not any("LOCKED" not in t[3] for t in targets) and (
                tracker.searched.get((depth, x, y), 0) < 45 or hidden_spots(obs, tracker, limit=1)):
            extra.append("search_hidden")  # until every promising spot has had its turn
    stairs = tracker.down_stairs.get(depth)
    if stairs and stairs != (x, y) and depth + 1 <= depth_limit(obs) and not adjacent:
        extra.append("descend")
    if hunger >= 2 and best_food(obs):
        extra.append("eat_food")
    return extra + acts


def memory_text(obs, tracker):
    """Harness v2: facts the game keeps for the player, so stale notes don't mislead."""
    bl = obs["blstats"]
    depth, turn, xl, xp = int(bl[12]), int(bl[20]), int(bl[18]), int(bl[19])
    short = {0: "main dungeon", 2: "Gnomish Mines", 4: "Sokoban"}
    lines = []
    for d in sorted(tracker.level_branch):
        found = "downstairs FOUND" if d in tracker.down_stairs else "downstairs not found"
        shops = tracker.shops.get(d)
        lines.append(f"  Dlvl {d} ({short.get(tracker.level_branch[d], 'branch')}): {found}"
                     + (f"; shops: {', '.join(sorted(shops))}" if shops else "") + ("  <- you are here" if d == depth else ""))
    nxt = XP_FOR_LEVEL[xl] if xl < len(XP_FOR_LEVEL) else None
    lines.append(f"  Depth limit: XP level {xl} may go down to Dlvl {depth_limit(obs)}"
                 + (f"; XP level {xl + 1} at {nxt} XP (you have {xp})" if nxt else ""))
    last = tracker.last_pray_turn
    if last < 0:
        lines.append("  Prayer: not used yet - it should work when you are in real trouble (HP below 1/7, Weak).")
    elif turn - last < 1000:
        lines.append(f"  Prayer: last prayed on turn {last} ({turn - last} turns ago) - NOT reliable again until about "
                     f"turn {last + 1000}.")
    else:
        lines.append(f"  Prayer: last prayed {turn - last} turns ago - it should work again in real trouble.")
    return "\n".join(lines)


def smart_actions(obs, tracker):
    """Actions that make sense on the map right now."""
    bl = obs["blstats"]
    x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
    hp, maxhp, hunger, turn = int(bl[10]), int(bl[11]), int(bl[21]), int(bl[20])
    glyphs = obs["glyphs"]
    under = tracker.under_me.get((depth, x, y))
    acts, hazard_moves = [], []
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
        if tracker.harness2 and melee_hazard(obs, monster_at(glyphs, x + dx, y + dy) or "", hard=True):
            hazard_moves.append(f"move_{d}")
            continue  # harness v2: never walk into a monster whose touch hurts this character...
        acts += [f"move_{d}", f"run_{d}"]
    if tracker.harness2 and not any(a.startswith("move_") for a in acts):
        acts += hazard_moves  # ...unless it is the only way to go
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
    if tracker.harness2:
        acts = harness2_actions(obs, tracker, acts)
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
                hazard = melee_hazard(obs, name) if tracker.harness2 else NO_MELEE.get(name)
                if hazard:
                    lines.append(f"CAREFUL: {name} {d} - DON'T melee it: {hazard}.")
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
    def __init__(self, seed, full_prompts=True, role=None, race=None, align=None, gold_only_pickup=False):
        # role: a NetHack role such as "val" (Valkyrie); race and align (e.g. "hum", "law") fix those too, else they
        # stay random. No role keeps the old behaviour, where the seed picks the whole character.
        character = "-".join(p for p in (role, race, align) if p) if role else "@"
        # "misc" adds NetHack's own flags for a live yes/no or text question (harness v3 rev 7 uses them to tell a
        # live question from one left on the screen after it was answered); the game itself is unchanged.
        keys = ("glyphs", "chars", "colors", "specials", "blstats", "message", "inv_glyphs", "inv_letters",
                "inv_oclasses", "inv_strs", "screen_descriptions", "tty_chars", "tty_colors", "tty_cursor", "misc")
        # gold_only_pickup (harness 3 rev 11): walking over scrolls, potions and wands no longer picks them up
        # unasked (a dropped empty wand came back); gold still is. Older games keep NLE's options, so they replay.
        extra = {"options": tuple(o if not o.startswith("pickup_types:") else "pickup_types:$"
                                  for o in nh.NETHACKOPTIONS)} if gold_only_pickup else {}
        self.env = gym.make("NetHackScore-v0", actions=nh.ACTIONS, character=character, max_episode_steps=100_000,
                            observation_keys=keys, **extra)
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

    def __init__(self, seed=None, basic=False, history_len=8, full_prompts=True, role=None, harness=1,
                 harness_rev=HARNESS_REV, harness_rev_from=None, race=None, align=None, harness3_rev=None,
                 harness3_rev_from=None):
        if harness >= 3:
            from harness3 import HARNESS3_REV as _H3REV
            gold_only = (harness3_rev or _H3REV) >= 11
        else:
            gold_only = False
        self.game = Game(seed, full_prompts, role, race, align, gold_only_pickup=gold_only)
        self.tracker = Tracker()
        self.tracker.harness2 = harness >= 2
        self._rev, self._rev_from = harness_rev, {int(k): v for k, v in (harness_rev_from or {}).items()}
        self.h3 = None
        if harness >= 3:  # harness v3 reuses v2's bookkeeping at its latest revision, plus its own (harness3.py)
            from harness3 import H3, HARNESS3_REV
            self._rev, self._rev_from = HARNESS_REV, {}
            self.h3 = H3(self, harness3_rev or HARNESS3_REV)
            self.tracker.stairs3 = self.h3.rev >= 16
            self.tracker.food22 = self.h3.rev >= 22
        # A harness v3 game can move to a newer revision mid-game: harness3_rev_from = {"21": 2400} means revision 21
        # from its 2401st move on (the moves before it replay at the revision they were played with).
        self._h3_from = {int(k): v for k, v in (harness3_rev_from or {}).items()}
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
        if self.basic:
            return SYSTEM_PROMPT_BASIC
        if self.h3:
            return SYSTEM_PROMPT_V3
        return SYSTEM_PROMPT_SMART + (HARNESS2_PROMPT if self.tracker.harness2 else "")

    more_fix = True  # also spot a --More-- that wrapped onto the next line (replays of older moves turn this off)

    def _top_message(self, screen):
        """The message on the top line; harness 3 rev 9: a long one that wrapped onto the next line(s) is read whole."""
        lines = screen.splitlines()
        if not (self.h3 and self.h3.rev >= 9) or not lines or len(lines[0].rstrip()) < 70:
            return lines[0].strip() if lines else ""
        for i in range(1, min(3, len(lines))):
            if "--More--" in lines[i]:
                return " ".join(l.strip() for l in lines[:i + 1])
        return lines[0].strip()

    def _has_more(self, screen):
        if "--More--" in screen:
            return True
        return self.more_fix and "--More--" in "".join(line.rstrip() for line in screen.splitlines())

    def _arrive_up(self, depth, pos, text):
        """You came down the stairs and stand on this level's upstairs (items may hide them later).
        Harness 3 rev 37: not if something teleported you as you arrived (a quantum mechanic by the stairs hit
        opus-g108: the square it landed on became "the upstairs", go_up_stairs was offered there and Elbereth
        refused); and upstairs already known on this level stay the main ones."""
        tracker = self.tracker
        if not (self.h3 and self.h3.rev >= 37):
            tracker.up_stairs[depth] = pos
            return
        if re.search(r"position suddenly seems very uncertain|You feel (?:very )?disoriented", text):
            return
        if tracker.up_stairs.get(depth) not in (None, pos):
            tracker.all_up.setdefault(depth, set()).add(pos)
            return
        tracker.up_stairs[depth] = pos

    def observe(self):
        """Advance past --More--, then return the text the player sees (None if the game is over)."""
        game, tracker = self.game, self.tracker
        if self.h3 is not None:
            for rev, at in getattr(self, "_h3_from", {}).items():
                if self.steps >= at and self.h3.rev < rev:
                    self.h3.rev = rev
                    tracker.stairs3 = rev >= 16
                    tracker.food22 = rev >= 22
        screen = screen_text(game.obs)
        guard = 0
        seen37 = ""
        while self._has_more(screen) and not game.done and guard < 20:
            text = self._top_message(screen)
            seen37 += " " + text
            last = self.history[-1]["message"] if self.history else ""
            if not (self.h3 and self.h3.rev >= 9 and text.replace("--More--", "").strip() in (last or "")):
                self.history.append({"action": "(auto) dismiss --More--", "message": text})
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
                self._arrive_up(int(bl[12]), (int(bl[0]), int(bl[1])), seen37 + " " + self._top_message(screen))
                if tracker.stairs2:
                    tracker.stair_dest.setdefault((pend[3], pend[2]), {})[pend[:2]] = \
                    BRANCHES.get(int(bl[23]), "another branch")
        obs = self._obs = game.obs
        self.screen = screen
        self.max_depth = max(self.max_depth, int(obs["blstats"][12]))
        self.max_xl = max(getattr(self, "max_xl", 1), int(obs["blstats"][18]))
        self.last_turn = max(getattr(self, "last_turn", 0), int(obs["blstats"][20]))
        tracker.update(obs)
        if self.basic:
            mode = "basic"
            allowed = [a for a in ALL_ACTIONS if not a.startswith(("dir_", "explore_", "travel_")) and a not in MACROS]
        else:
            mode, allowed = parse_prompt(screen, "".join(chr(c) for c in obs["inv_letters"] if c))
            if self.h3 and self.h3.rev >= 7:
                mode, allowed = self._rev7_prompt(mode, allowed)
                screen, obs = self.screen, self._obs
            if allowed is None and self.h3:
                allowed, h3_parts = self.h3.view(obs)
                obs = self._obs = game.obs  # looking at this square (no game time) may have changed the screen
            elif allowed is None:
                allowed = smart_actions(obs, tracker)
            elif tracker.harness2:
                allowed = self._filter_prompt(mode, screen, allowed)
            if mode == "menu" and self.h3 and self.h3.rev >= 6:
                page = re.search(r"\((\d+) of (\d+)\)", screen)
                extra = []
                if page and int(page.group(1)) < int(page.group(2)):
                    extra.append("key_next_page")
                if page and int(page.group(1)) > 1:
                    extra.append("key_prev_page")
                if re.search(r"(?:^|\s): - ", screen, re.M):
                    extra.append("key_colon")
                if self.h3.rev >= 16 and re.search(r"(?:^|\s)\$ - ", screen, re.M) and "key_dollar" not in allowed:
                    extra.append("key_dollar")  # rev 16: gold in a menu (a box's coins)
                allowed = [a for a in allowed if a not in ("confirm_enter", "escape_cancel")] + extra + [
                    a for a in ("confirm_enter", "escape_cancel") if a in allowed]
        self.mode, self.allowed = mode, allowed

        recent = "\n".join(f"  {h['action']} -> {h['message'] or '(no message)'}"
                           for h in self.history[-self.history_len:])
        shown = screen
        if self.h3 and self.h3.rev >= 11 and mode == "normal":
            # rev 11: the map's two bottom lines can lag a turn behind and cut the score off: STATUS has them all
            shown = "\n".join(screen.splitlines()[:-2])
            if self.h3.rev >= 24:
                # rev 24: an invisible character has no @ on the map: draw it (opus-g95 played 200 moves without one)
                bl_ = obs["blstats"]
                hx, hy = int(bl_[0]), int(bl_[1])
                rows_ = shown.splitlines()
                if hy + 1 < len(rows_) and not nh.glyph_is_monster(int(obs["glyphs"][hy, hx])):
                    row = rows_[hy + 1].ljust(hx + 1)
                    rows_[hy + 1] = row[:hx] + "@" + row[hx + 1:]
                    shown = "\n".join(rows_)
        parts = [f"SCREEN:\n{shown}"]
        if self.basic:
            parts.append(f"WHAT IS NEXT TO YOU (@):\n{surroundings(obs)}")
        elif mode == "normal" and self.h3:
            st = status_text(obs)
            if self.h3.rev >= 11:
                bl = obs["blstats"]
                sv = int(bl[3])  # NetHack's encoding: 18/xx is 18+xx, 19 and up is 100+n
                stv = str(sv) if sv <= 18 else (f"18/{sv - 18:02d}" if sv < 118 else "18/**" if sv == 118 else str(sv - 100))
                st += (f" | AC {int(bl[16])} | Str {stv} Dex {int(bl[4])} Con {int(bl[5])} | Pw {int(bl[14])}/"
                       f"{int(bl[15])} | Gold {int(bl[13])} | Score {int(bl[9])}")
                if self.h3.rev >= 15 and int(bl[22]) >= 1:  # carrying capacity: 1 Burdened ... 5 Overloaded
                    st += " | " + ["", "Burdened", "Stressed", "Strained", "Overtaxed", "Overloaded"][min(int(bl[22]), 5)]
            parts += [f"STATUS: {st}", f"FOOD: {food_text(obs, tracker)}",
                      f"DUNGEON MEMORY (kept up to date by the game):\n{self.h3.memory(obs)}", *h3_parts,
                      f"NAVIGATION:\n{self.h3.navigation(obs)}"]
        elif mode == "normal":
            parts += [f"STATUS: {status_text(obs)}"]
            if tracker.safety:
                parts.append(f"FOOD: {food_text(obs, tracker)}")
            if tracker.harness2:
                parts.append(f"DUNGEON MEMORY (kept up to date by the game):\n{memory_text(obs, tracker)}")
            parts += [
                      f"NEXT TO YOU:\n{surroundings(obs)}",
                      f"NAVIGATION:\n{navigation_text(obs, tracker)}"]
        else:
            parts.append(f"THE GAME IS ASKING YOU SOMETHING ({mode}): \"{screen.splitlines()[0].strip()}\"\n"
                         "Answer it with one of the actions below.")
        parts += [f"INVENTORY:\n{inventory(obs)}", f"YOUR RECENT MOVES:\n{recent or '  (none yet)'}"]
        if not self.basic:
            notes = "\n".join(f"  [move {n}] {t}" for n, t in self.notes[-(12 if self.h3 and self.h3.rev >= 28 else 8):])
            parts.append(f"YOUR NOTES:\n{notes or '  (none yet)'}")
            desc = self.h3.desc if self.h3 and mode == "normal" else {}
            parts.append("ACTIONS YOU CAN TAKE NOW:\n" + "\n".join(f"  {a}: {desc.get(a) or ALL_ACTIONS[a][1]}"
                                                                    for a in allowed))
        parts.append("Choose your next action.")
        return "\n\n".join(parts)

    def _inv_text(self, letter):
        for l, s in zip(self.game.obs["inv_letters"], self.game.obs["inv_strs"]):
            if l and chr(l) == letter:
                return bytes(s).decode("latin1").rstrip("\x00").strip()
        return None

    def _filter_prompt(self, mode, screen, allowed):
        """Harness v2 hard rules for the game's questions."""
        top = screen.splitlines()[0] if screen else ""
        obs = self.game.obs
        if "Really attack" in top:
            return [a for a in allowed if a != "key_y"]
        if top.startswith("What do you want to throw"):
            taming = any(h[0] in DOMESTIC for h in hostiles_near(obs, 6))
            out = set()
            for l, oc, s in zip(obs["inv_letters"], obs["inv_oclasses"], obs["inv_strs"]):
                text = bytes(s).decode("latin1")
                if l and ("weapon in hand" in text or (int(oc) == FOOD_CLASS and not taming)):
                    out.add(f"key_{chr(l)}")
            return [a for a in allowed if a not in out]
        if mode == "direction" and getattr(self, "_zap_unknown", False):
            return [f"dir_{d}" for d in DIRS if self._monster_in_line(d)] + ["escape_cancel"]
        return allowed

    def _monster_in_line(self, d):
        """A non-pet monster in a straight line within 8 squares, with no wall or pet in between."""
        obs = self.game.obs
        glyphs, (dx, dy, _) = obs["glyphs"], DIRS[d]
        x, y = int(obs["blstats"][0]), int(obs["blstats"][1])
        for i in range(1, 9):
            cx, cy = x + dx * i, y + dy * i
            if not (0 <= cy < glyphs.shape[0] and 0 <= cx < glyphs.shape[1]):
                return False
            g = int(glyphs[cy, cx])
            if nh.glyph_is_pet(g) or cmap_at(glyphs, cx, cy) in IMPASSABLE | CLOSED_DOORS:
                return False
            if monster_at(glyphs, cx, cy):
                return True
        return False

    def _rev7_prompt(self, mode, allowed):
        """Harness v3 rev 7: a question already answered stays on the top line until the next message; NetHack's own
        flags say whether it is still waiting. A text question the harness doesn't know ("Call a scroll ...:") is
        closed with Escape."""
        game = self.game
        live = question_live(game.obs)
        if live is None:
            return mode, allowed
        if mode == "question" and not live:
            return "normal", None
        if mode == "text" and self.h3.rev >= 14 and not int(game.obs["misc"][1]) and not live:
            return "normal", None  # rev 14: a message ending in "?" ("Who was that Maud person anyway?") is no question
        if mode == "normal" and int(game.obs["misc"][1]):
            game.press("\x1b")
            self.history.append({"action": "(auto) close a text question", "message": "(closed with Escape)"})
            self.screen = screen_text(game.obs)
            self._obs = game.obs
            m2, a2 = parse_prompt(self.screen, "".join(chr(c) for c in game.obs["inv_letters"] if c))
            if m2 == "question" and not question_live(game.obs):
                return "normal", None
            return m2, a2
        return mode, allowed

    def _settle(self):
        """Dismiss --More-- during a bigger action. Returns (can go on, messages seen)."""
        game, msgs, guard = self.game, [], 0
        screen = screen_text(game.obs)
        clean = self.h3 is not None and self.h3.rev >= 17  # rev 17: results never show the --More-- marker itself
        while self._has_more(screen) and not game.done and guard < 20:
            top = self._top_message(screen)
            msgs.append(re.sub(r"\s*--More--\s*", " ", top).strip() if clean else top)
            game.press("\r")
            screen = screen_text(game.obs)
            guard += 1
        if game.done:
            return False, msgs
        msg = bytes(game.obs["message"]).decode("latin1").rstrip("\x00").strip()
        if msg and msg not in msgs:
            msgs.append(msg)
        mode, _ = parse_prompt(screen, "".join(chr(c) for c in game.obs["inv_letters"] if c))
        if mode == "question" and self.h3 and self.h3.rev >= 7 and question_live(game.obs) is False:
            mode = "normal"  # rev 7: an answered question left on the screen
        return mode == "normal", msgs

    def _walk_to(self, obs, tx, ty, depth):
        bx, by = int(obs["blstats"][0]), int(obs["blstats"][1])
        dx, dy = tx - bx, ty - by
        doors = OPEN_DOORS | {DOORWAY} | CLOSED_DOORS
        diag_door = self.harness_rev >= 3 and dx and dy and (
            cmap_at(obs["glyphs"], tx, ty) in doors or cmap_at(obs["glyphs"], bx, by) in doors)
        if max(abs(dx), abs(dy)) == 1 and not diag_door:  # (no diagonal steps into or out of a doorway)
            self.game.press(next(k for ddx, ddy, k in DIRS.values() if (ddx, ddy) == (dx, dy)))
        else:
            self.game.travel_to(dx, dy)
            after_xy = (int(self.game.obs["blstats"][0]), int(self.game.obs["blstats"][1]))
            mark_path_visited(obs["glyphs"], self.tracker, depth, (bx, by), after_xy)

    def _fight(self, d):
        game = self.game
        dx, dy, key = DIRS[d]
        bl = game.obs["blstats"]
        x, y, maxhp = int(bl[0]), int(bl[1]), int(bl[11])
        crowd = len(hostiles_near(game.obs, 1))
        msgs, swings = [], 0
        for _ in range(12):
            if monster_at(game.obs["glyphs"], x + dx, y + dy) is None:
                break
            if swings == 0 and self.harness_rev >= 2:  # (property: revision in force for this move)
                game.press(key)  # a plain move first: unlike F, it asks "Really attack?" about a peaceful monster
                if "Really attack" in screen_text(game.obs).splitlines()[0]:
                    game.press("\x1b")  # answers no...
                    if "Really attack" in screen_text(game.obs).splitlines()[0]:
                        game.press("\x1b")  # ...and clears the question off the message line (no game time)
                    return "(it is peaceful: not attacked)"
            else:
                game.press("F")
                game.press(key)
            swings += 1
            ok, m = self._settle()
            msgs += m
            if not ok:
                break
            bl = game.obs["blstats"]
            if (int(bl[0]), int(bl[1])) != (x, y) or any(re.search(r"\b(kill|destroy)", t) for t in m):
                break
            if int(bl[10]) * 2 < maxhp:
                msgs.append("(stopped: HP below half)")
                break
            if len(hostiles_near(game.obs, 1)) > crowd:
                msgs.append("(stopped: another monster is next to you)")
                break
        return f"({swings} attack(s)) " + " | ".join(msgs)

    def _rest_full(self):
        game, msgs = self.game, []
        t0 = int(game.obs["blstats"][20])
        for _ in range(20):
            bl = game.obs["blstats"]
            hp, maxhp, hunger = int(bl[10]), int(bl[11]), int(bl[21])
            if hp >= maxhp:
                break
            for k in "20s":
                game.press(k)
            ok, m = self._settle()
            msgs += m
            bl = game.obs["blstats"]
            if (not ok or int(bl[10]) < hp or int(bl[21]) > hunger or hostiles_near(game.obs, 6)
                    or any(not t.startswith("You hear") for t in m)):
                break
        bl = game.obs["blstats"]
        return f"(rested {int(bl[20]) - t0} turns, HP {int(bl[10])}/{int(bl[11])}) " + " | ".join(msgs[-4:])

    def _explore_auto(self):
        game, tracker = self.game, self.tracker
        bl = game.obs["blstats"]
        depth, hp0, downs0 = int(bl[12]), int(bl[10]), n_downstairs(game.obs)
        msgs, hops = [], 0
        for _ in range(10):
            obs = game.obs
            targets = [t for t in exploration_targets(obs, tracker) if "LOCKED" not in t[3]]
            if not targets:
                msgs.append("(no unexplored exits left, except locked doors)" if exploration_targets(obs, tracker)
                            else "(no unexplored exits left)")
                break
            _, tx, ty, _ = targets[0]
            here = (int(obs["blstats"][0]), int(obs["blstats"][1]))
            self._walk_to(obs, tx, ty, depth)
            hops += 1
            ok, m = self._settle()
            msgs += m
            if not ok:
                break
            bl = game.obs["blstats"]
            pet_block = self.harness_rev >= 3 and any(re.search(r"swap places|in the way|Pardon me", t) for t in m)
            if (int(bl[0]), int(bl[1])) == here and not any("door opens" in t for t in m) and not pet_block:
                tracker.bad_targets.add((depth, tx, ty))  # (a pet in the way is no reason to give up on a target)
            if (m or int(bl[12]) != depth or int(bl[10]) < hp0 or hostiles_near(game.obs, 6)
                    or n_downstairs(game.obs) > downs0):
                break
        return f"(explored {hops} stretch(es)) " + " | ".join(msgs)

    @property
    def harness_rev(self):
        """Harness v2 revision in force for the move being made now (see HARNESS_REV)."""
        return max([self._rev] + [r for r, at in self._rev_from.items() if self.steps >= at])

    def _search_hidden(self):
        game, tracker = self.game, self.tracker
        obs = game.obs
        x, y, depth = int(obs["blstats"][0]), int(obs["blstats"][1]), int(obs["blstats"][12])
        spots = hidden_spots(obs, tracker)
        if self.harness_rev >= 3:
            return self._search_hidden3(spots, x, y, depth)
        where = "here"
        if spots and spots[0][:2] != (x, y):
            sx, sy, kind = spots[0]
            self._walk_to(obs, sx, sy, depth)
            ok, m = self._settle()
            if (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) == (x, y):
                tracker.searched[(depth, sx, sy)] = 30  # can't get there (a closed door?): try another spot next time
            elif not ok or m:
                if (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) != (sx, sy) and any("blocks your path" in t for t in m):
                    tracker.searched[(depth, sx, sy)] = 30  # a stationary monster is in the way: pick another spot next time
                return f"(stopped on the way to a {kind}) " + " | ".join(m)
            else:
                where = f"at a {kind}"
        elif spots:
            where = f"at this {spots[0][2]}"
        x, y = int(game.obs["blstats"][0]), int(game.obs["blstats"][1])
        for k in "15s":
            game.press(k)
        tracker.searched[(depth, x, y)] = tracker.searched.get((depth, x, y), 0) + 15
        ok, m = self._settle()
        return f"(searched {where}) " + (" | ".join(m) or "nothing found")

    def _search_hidden3(self, spots, x, y, depth):
        """Revision 3: stick to one target until it has been searched, and keep walking through harmless messages."""
        game, tracker = self.game, self.tracker
        target = getattr(tracker, "hidden_target", None)
        if not target or target[0] != depth or not any(s[:2] == target[1:3] for s in spots):
            target = (depth, *spots[0]) if spots else None
        tracker.hidden_target = target
        where = "here"
        if target and target[1:3] != (x, y):
            _, sx, sy, kind = target
            msgs = []
            for _ in range(4):
                pos = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
                self._walk_to(game.obs, sx, sy, depth)
                ok, m = self._settle()
                msgs += m
                now = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
                harmless = all(re.search(r"swap places|in the way|Pardon me|^You hear|^You stop\.", t) for t in m)
                if now == (sx, sy) or not ok or not harmless or now == pos:
                    break
            if now != (sx, sy):
                if now == (x, y) or any("blocks your path" in t for t in msgs):
                    tracker.searched[(depth, sx, sy)] = 30  # can't get there: another spot next time
                    tracker.hidden_target = None
                return f"(stopped on the way to a {kind}) " + " | ".join(msgs)
            where = f"at a {kind}"
        elif target:
            where = f"at this {target[3]}"
        x, y = int(game.obs["blstats"][0]), int(game.obs["blstats"][1])
        for k in "15s":
            game.press(k)
        tracker.searched[(depth, x, y)] = tracker.searched.get((depth, x, y), 0) + 15
        if tracker.searched[(depth, x, y)] >= 30:
            tracker.hidden_target = None
        ok, m = self._settle()
        return f"(searched {where}) " + (" | ".join(m) or "nothing found")

    def _kick_door(self):
        game, tracker = self.game, self.tracker
        obs = game.obs
        depth = int(obs["blstats"][12])
        locked = [t for t in exploration_targets(obs, tracker) if "LOCKED" in t[3]]
        if not locked:
            return "(no locked door known)"
        _, tx, ty, _ = locked[0]
        x, y = int(obs["blstats"][0]), int(obs["blstats"][1])
        if abs(tx - x) + abs(ty - y) != 1:  # stand right next to it, not diagonally
            spots = [(tx + dx, ty + dy) for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0))
                     if passable_at(obs["glyphs"], tx + dx, ty + dy)]
            dist, _ = bfs(obs["glyphs"], (x, y))
            spots = sorted((dist[p], p) for p in spots if p in dist)
            if not spots:
                return "(can't reach a square next to the locked door)"
            self._walk_to(obs, *spots[0][1], depth)
            ok, m = self._settle()
            x, y = int(game.obs["blstats"][0]), int(game.obs["blstats"][1])
            if not ok or abs(tx - x) + abs(ty - y) != 1:
                return "(stopped on the way to the locked door) " + " | ".join(m)
        key = next(k for dx, dy, k in DIRS.values() if (dx, dy) == (tx - x, ty - y))
        hp, msgs = int(game.obs["blstats"][10]), []
        for _ in range(8):
            game.press("\x04")
            game.press(key)
            ok, m = self._settle()
            msgs += m
            if (not ok or cmap_at(game.obs["glyphs"], tx, ty) not in CLOSED_DOORS or int(game.obs["blstats"][10]) < hp
                    or hostiles_near(game.obs, 3) or any("shop" in t.lower() for t in m)):
                break
        if cmap_at(game.obs["glyphs"], tx, ty) not in CLOSED_DOORS:
            tracker.bad_targets.discard((depth, tx, ty))  # it's open now: explore through it
        return "(kicked the locked door) " + " | ".join(msgs[-4:])

    def _descend(self):
        """Walk to the downstairs; returns (message or None, stairs position if reached)."""
        game, tracker = self.game, self.tracker
        bl = game.obs["blstats"]
        x, y, depth = int(bl[0]), int(bl[1]), int(bl[12])
        sx, sy = tracker.down_stairs[depth]
        if (x, y) != (sx, sy):
            obs = game.obs
            game.travel_to(sx - x, sy - y)
            mark_path_visited(obs["glyphs"], tracker, depth, (x, y), (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])))
            ok, m = self._settle()
            bl = game.obs["blstats"]
            if not ok or (int(bl[0]), int(bl[1])) != (sx, sy):
                return "(stopped before reaching the downstairs) " + " | ".join(m), None
        game.press(">")
        return None, (sx, sy, depth)

    def _eat_food(self):
        game = self.game
        food = best_food(game.obs)
        if not food:
            return "(no safe food in the pack)"
        game.press("e")
        top = screen_text(game.obs).splitlines()[0]
        if re.search(r"eat (it|one)\?", top):  # a corpse here: no, eat from the pack
            game.press("n")
            top = screen_text(game.obs).splitlines()[0]
        if top.startswith("What do you want to eat"):
            game.press(food[0])
            return f"(eating {food[1]}) " + bytes(game.obs["message"]).decode("latin1").rstrip("\x00").strip()
        game.press("\x1b")
        return "(could not eat)"

    def act(self, action, note="", check=True):
        """Carry out one chosen action (must be in self.allowed). Returns the game's message."""
        if check and action not in self.allowed:  # before keeping the note, so a rejected move leaves no trace
            raise ValueError(f"{action!r} is not allowed now; choose from: {', '.join(self.allowed)}")
        if note and note.strip():
            self.notes.append((self.steps + 1, note.strip()[:200]))
        game, tracker, obs, mode = self.game, self.tracker, self._obs, self.mode
        before = (int(obs["blstats"][0]), int(obs["blstats"][1]), int(obs["blstats"][12]))
        turn_before = int(obs["blstats"][20])  # a number: game.obs is updated in place as keys are pressed
        kind, macro_msg, zap_unknown = action, None, False
        if tracker.harness2 and mode == "question" and action.startswith("key_") and self.screen.startswith("What do you want to zap"):
            text = self._inv_text(action[4:])
            zap_unknown = text is not None and "wand of" not in text  # an unidentified wand: aim only at a monster
        if tracker.harness2 and action == "key_n" and "want to pray" in self.screen:
            tracker.last_pray_turn = getattr(self, "_pray_prev", tracker.last_pray_turn)  # the prayer was cancelled
        if action == "pray":
            self._pray_prev = tracker.last_pray_turn
        if self.h3 and mode == "normal" and self.h3.handles(action):
            macro_msg, reached = self.h3.do(action)
            if reached:
                kind, before = "go_down_stairs", reached
            if macro_msg is None:
                macro_msg = bytes(game.obs["message"]).decode("latin1").rstrip("\x00").strip()
        elif action in MACROS:
            if action.startswith("fight_"):
                macro_msg = self._fight(action[6:])
            elif action == "rest_full":
                macro_msg = self._rest_full()
            elif action == "explore_auto":
                macro_msg = self._explore_auto()
            elif action == "eat_food":
                macro_msg = self._eat_food()
            elif action == "search_hidden":
                macro_msg = self._search_hidden()
            elif action == "kick_door":
                macro_msg = self._kick_door()
            else:
                macro_msg, reached = self._descend()
                if reached:
                    kind, before = "go_down_stairs", reached  # from here on, the same bookkeeping as go_down_stairs
        elif action in ("travel_to_downstairs", "travel_to_other_downstairs"):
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
            diag_door = (tracker.harness2 and self.harness_rev >= 3 and dx and dy
                         and (cmap_at(obs["glyphs"], tx, ty) in OPEN_DOORS | {DOORWAY} | CLOSED_DOORS
                              or cmap_at(obs["glyphs"], *before[:2]) in OPEN_DOORS | {DOORWAY}))
            if max(abs(dx), abs(dy)) == 1 and not diag_door:  # (no diagonal steps into or out of a doorway)
                game.press(next(k for ddx, ddy, k in DIRS.values() if (ddx, ddy) == (dx, dy)))
            else:
                game.travel_to(dx, dy)
                after_xy = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]))
                mark_path_visited(obs["glyphs"], tracker, before[2], before[:2], after_xy)
            top = screen_text(game.obs).splitlines()[0]
            pet_block = tracker.harness2 and self.harness_rev >= 3 and re.search(r"swap places|in the way|Pardon me", top)
            if (int(game.obs["blstats"][0]), int(game.obs["blstats"][1])) == before[:2] and not pet_block:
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
        self._zap_unknown = zap_unknown
        msg = bytes(game.obs["message"]).decode("latin1").rstrip("\x00").strip()
        if macro_msg is not None and self.h3 and self.h3.rev >= 17 and len(macro_msg) > 900:
            # rev 17: a long result keeps its start and its end (the end says why the action stopped), cut between
            # messages instead of mid-word (a nymph's thefts were cut off after 400 characters)
            parts = macro_msg.split(" | ")
            head, tail = [], []
            while parts and len(" | ".join(head + [parts[0]])) <= 500:
                head.append(parts.pop(0))
            while parts and len(" | ".join([parts[-1]] + tail)) <= 330:
                tail.insert(0, parts.pop())
            msg = " | ".join(head + ([f"(... {len(parts)} more message(s) left out ...)"] if parts else []) + tail)
            if len(msg) > 1100:  # one enormous message: cut it at a word
                msg = msg[:1000].rsplit(" ", 1)[0] + " (...cut)"
        elif macro_msg is not None and self.h3 and self.h3.rev >= 17:
            msg = macro_msg
        elif macro_msg is not None:
            msg = macro_msg[:400]
        self.history.append({"action": action, "message": msg})
        top = bytes(game.obs["tty_chars"][0]).decode("latin1")
        if "feel feverish" in msg or "feel feverish" in top or "You turn into a were" in top or "You feel like a new were" in top:
            tracker.lycanthrope = True  # also check the screen's top line: the message field can miss text shown before a --More--
        # A successful prayer ("shimmering light") fixes every major trouble, lycanthropy included. Its later
        # messages ("You feel purified") are usually lost behind a --More--, so key the cure on the light.
        if any(t in msg or t in top for t in ("feel purified", "surrounded by a shimmering light")):
            tracker.lycanthrope = False
        if tracker.harness2:
            shop = re.search(r"Welcome to [^!]*?'s ([\w ]+?)!", msg + " " + top)
            if shop:
                tracker.shops.setdefault(int(game.obs["blstats"][12]), set()).add(shop.group(1))
            if any(t in msg + " " + top for t in ("cursing shoplifters", "chime of a cash register", "someone haggling")):
                tracker.shop_sound.add(int(game.obs["blstats"][12]))
        if self.h3 and self.h3.rev >= 5:  # rev 5: a walk records stairs where it passed them; only the final
            msg_here = bytes(game.obs["message"]).decode("latin1").rstrip("\x00") + " " + top  # message is "here"
            stair_msg = msg_here
        else:
            stair_msg = msg
        if "staircase up here" in stair_msg and not game.done:
            bl = game.obs["blstats"]
            tracker.enter_level(int(bl[12]), int(bl[23]))
            tracker.up_stairs[int(bl[12])] = (int(bl[0]), int(bl[1]))
        if "staircase down here" in stair_msg and not game.done:  # stairs hidden under items show up only this way
            bl = game.obs["blstats"]
            tracker.enter_level(int(bl[12]), int(bl[23]))
            tracker.down_stairs[int(bl[12])] = (int(bl[0]), int(bl[1]))
            tracker.all_down.setdefault(int(bl[12]), set()).add((int(bl[0]), int(bl[1])))
        after = (int(game.obs["blstats"][0]), int(game.obs["blstats"][1]), int(game.obs["blstats"][12]))
        if kind == "go_down_stairs" and not game.done and after[2] == before[2] and "--More--" in screen_text(game.obs):
            self._pending_descent = (*before, int(obs["blstats"][23]))
        # harness 3 rev 37: a quantum mechanic waiting by the stairs hit and teleported opus-g108 on arrival; the
        # square it landed on was recorded as the upstairs, so go_up_stairs was offered there and Elbereth refused
        if kind == "go_down_stairs" and not game.done and after[2] == before[2] + 1:
            tracker.enter_level(after[2], int(game.obs["blstats"][23]))
            self._arrive_up(after[2], after[:2], msg + " " + top)  # you arrive on the upstairs
            tracker.stair_dest.setdefault((int(obs["blstats"][23]), before[2]), {})[before[:2]] = \
                BRANCHES.get(int(game.obs["blstats"][23]), "another branch")
        if self.h3:
            self.h3.after(msg)
        if (action in MACROS or (self.h3 and self.h3.handles(action))) and after == before \
                and int(game.obs["blstats"][20]) == turn_before \
                and not (self.h3 and self.h3.rev >= 6 and not re.match(
                    r"(explore|goto|descend|approach|flee|kick_door|search_hidden|fight|open_door)", action)) \
                and not (self.h3 and self.h3.rev >= 7 and re.search(r"^(fight|approach)|_[MIF]\d", action)) \
                and not (self.h3 and self.h3.rev >= 24 and re.fullmatch(r"explore_\d+", action)):
            # (rev 7: M1, I1 and F1 name different things each move, and an attack by a fast character may take no
            # game turn: neither means the action "did nothing"; rev 24: nor does explore_N, whose number names another
            # target next view - opus-g95's explore_1 at a locked door hid the next explore_1 for 5 moves)
            tracker.failed[action] = tracker.step  # did nothing (e.g. a mold blocks the only path): don't offer it again yet
        if (self.h3 and self.h3.rev >= 7 and action.startswith("move_") and after == before
                and re.search(r"in vain|won't roll|Perhaps that's why|You try to move the boulder", msg)):
            d = action.split("_", 1)[1]
            if d in DIRS:  # rev 7: a boulder that would not move is not offered as a step again
                self.h3.blocked.add((before[2], before[0] + DIRS[d][0], before[1] + DIRS[d][1]))
        if action.startswith(("move_", "run_", "explore_", "travel_")) and after == before and mode == "normal" \
                and not (self.h3 and self.h3.rev >= 12 and int(game.obs["blstats"][20]) > turn_before):
            # (rev 12: a step that took game time did something - climbing out of a pit, pulling free of a web)
            if not re.search(r"\b(hit|miss|bite|kill|attack|swap|destroy)", msg.lower()):
                d = action.split("_", 1)[1] if action.startswith(("move_", "run_")) else None
                g = int(obs["glyphs"][before[1] + DIRS[d][1], before[0] + DIRS[d][0]]) if d in DIRS else -1
                if self.h3 and self.h3.rev >= 23 and (action.startswith("explore_") or self.h3.bear_at):
                    pass  # rev 23: explore_N names a different target each view (harness3 remembers the bad ones
                    #       itself), and a pull at a bear trap is not a failed step
                elif not (g >= 0 and (nh.glyph_is_monster(g) or nh.glyph_is_invisible(g))):  # attacking isn't "failing"
                    tracker.failed[action] = tracker.step
        if game.done and self.h3 and self.h3.rev >= 25:
            # rev 25: the last result of a game said nothing of the death (opus-g96: "$ - 78 gold pieces", then over)
            end = re.sub(r"\s+", " ", screen_text(game.obs))
            m_ = re.search(r"((?:[Kk]illed|[Pp]etrified|[Dd]rowned|[Cc]hoked|[Pp]oisoned|[Ss]tarved|[Bb]urned|"
                           r"[Cc]rushed|[Dd]issolved|[Tt]urned to slime)[^.]{0,80}\.)", end)
            msg = (msg + " | " if msg else "") + "GAME OVER" + (f": {m_.group(1)}" if m_ else "")
        return msg

    def summary(self):
        bl = self.game.obs["blstats"]
        xl = getattr(self, "max_xl", 1)
        return {"steps": self.steps, "died": bool(self.game.done), "max_depth": self.max_depth, "max_xl": xl,
                "progression": balrog_progression(self.max_depth, xl),
                "turns": max(int(bl[20]), getattr(self, "last_turn", 0)), "score": self.game.score, "final_screen": screen_text(self.game.obs)}


def balrog_progression(max_depth, max_xl):
    """BALROG's NetHack progression (0-1): the chance that a human game which got this deep, or to this experience
    level, went on to ascend - the larger of the two. Table from the BALROG benchmark (balrog-ai/BALROG)."""
    global _BALROG
    try:
        _BALROG
    except NameError:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "balrog_progression.json")) as f:
            _BALROG = json.load(f)
    return round(max(_BALROG.get(f"Dlvl:{max_depth}", 0.0), _BALROG.get(f"Xp:{max_xl}", 0.0)), 5)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="qwen3:4b", help="Ollama model, or haiku/sonnet/opus (or a full claude-* id)")
    ap.add_argument("--steps", type=int, default=500, help="max model decisions (0 = play until death)")
    ap.add_argument("--effort", default="medium", help="Claude effort: low|medium|high|xhigh|max")
    ap.add_argument("--max-cost", type=float, default=20.0, help="stop a Claude game after this many USD")
    ap.add_argument("--seed", type=int, default=None, help="same seed = same dungeon and character")
    ap.add_argument("--role", default=None, help="fix the character's role, e.g. val (Valkyrie); default: the seed picks it")
    ap.add_argument("--harness", type=int, default=1, help="2 = bigger actions, more hard safety rules, DUNGEON MEMORY; "
                                                         "3 = one action per decision (docs/harness-v3-design.md)")
    ap.add_argument("--race", default=None, help="fix the race, e.g. hum (needs --role)")
    ap.add_argument("--align", default=None, help="fix the alignment, e.g. law (needs --role)")
    ap.add_argument("--think", action="store_true", help="let Qwen think before each move (slower)")
    ap.add_argument("--basic", action="store_true", help="original agent: no hints or action filtering")
    ap.add_argument("--history", type=int, default=8, help="recent moves to remember")
    ap.add_argument("--delay", type=float, default=0.0, help="extra seconds between moves")
    ap.add_argument("--quiet", action="store_true", help="no live screen")
    ap.add_argument("--h3-rev", type=int, default=None, help="pin the harness v3 revision (default: the newest)")
    args = ap.parse_args()
    args.model = CLAUDE_ALIASES.get(args.model, args.model)

    if args.model.startswith("claude-"):
        from dotenv import load_dotenv
        load_dotenv()  # reads ANTHROPIC_API_KEY from .env if present
    sess = Session(args.seed, args.basic, args.history, role=args.role, harness=args.harness, race=args.race,
                   align=args.align, harness3_rev=args.h3_rev)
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
            "xl": int(bl[18]), "hp": int(bl[10]), "hpmax": int(bl[11]), "turn": int(bl[20]), "ac": int(bl[16]),
            "pos": [int(bl[0]), int(bl[1])], "done": bool(sess.game.done),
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

    summary = {"summary": True, "model": args.model, "think": args.think, "basic": args.basic, "seed": args.seed, "role": args.role, "race": args.race, "align": args.align,
               "harness": args.harness, "harness3_rev": args.h3_rev, "effort": args.effort if args.model.startswith("claude-") else None, "cost_usd": round(cost, 4),
               "stop_reason": stop_reason, **sess.summary(), "minutes": round((time.time() - t0) / 60, 1)}
    log.write(json.dumps(summary) + "\n")
    log.close()
    print("\n=== GAME OVER ===" if summary["died"] else f"\n=== STOPPED ({stop_reason or 'step limit'}) ===")
    print(f"steps {summary['steps']}, max depth {summary['max_depth']}, game turns {summary['turns']}, "
          f"score {summary['score']:.0f}, {summary['minutes']} min, cost ${cost:.2f}")
    print(f"log: {log_path}")


if __name__ == "__main__":
    main()
