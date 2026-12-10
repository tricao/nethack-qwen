#!/usr/bin/env python3
"""Compare NetHack runs from runs/*.jsonl (agent.py and play_cli.py logs), using the first N moves.

    .venv/bin/python analyze.py runs/a.jsonl:Qwen runs/b.jsonl:Haiku ... [--moves 100] [--json out.json]
"""
import argparse
import collections
import json
import re

WASTE = [r"It's a wall", r"You can't", r"is locked", r"Never mind", r"Dumb move", r"solid stone",
         r"You stop\.", r"blocks your path", r"carrying too much", r"Nothing happens", r"You don't have"]
KILL = re.compile(r"You (kill|destroy)")
PET_DIED = re.compile(r"(sad feeling|You kill (?:poor )?(?:the )?(?:little dog|kitten|pony)|(?<![Tt]he )\b[A-Z][a-z]+ is killed)")
COMBAT = re.compile(r"\b(hit|miss|kill|bite|destroy|swap|attack|door opens|WHAMM)", re.I)


def status(screen):
    hp = re.search(r"HP:(\d+)\((\d+)\)", screen)
    t = re.search(r"T:(\d+)", screen)
    dl = re.search(r"Dlvl:(\d+)", screen)
    xp = re.search(r"Xp:(\d+)", screen)
    return (int(hp.group(1)) if hp else None, int(hp.group(2)) if hp else None,
            int(t.group(1)) if t else None, int(dl.group(1)) if dl else None, int(xp.group(1)) if xp else None)


def player_pos(screen):
    lines = screen.splitlines()
    for y, line in enumerate(lines[1:22], 1):
        x = line.find("@")
        if x >= 0:
            return x, y
    return None


def category(action):
    if action.startswith("explore_"):
        return "explore (auto-walk)"
    if action.startswith("move_"):
        return "move 1 step"
    if action.startswith("run_"):
        return "run"
    if action in ("travel_to_downstairs", "go_down_stairs"):
        return "stairs (travel/descend)"
    if action == "search":
        return "search"
    if action.startswith(("dir_", "key_")) or action in ("confirm_enter", "escape_cancel"):
        return "answer prompt"
    return "other (" + action + ")" if action in ("kick", "pray", "eat", "pick_up") else "other"


def analyze(path, label, max_moves):
    rows = [json.loads(line) for line in open(path) if line.strip()]
    moves = [r for r in rows if "step" in r][:max_moves]
    final = next((r for r in rows if r.get("summary")), None)
    died = bool(final and final.get("died") and (final.get("steps", 0) <= max_moves))

    cats = collections.Counter(category(m["action"]) for m in moves)
    actions = collections.Counter(m["action"] for m in moves)
    # A "no-progress" move: tried to move but the @ ended up on the same square with no fight.
    waste = []
    for m, nxt in zip(moves, moves[1:]):
        if not m["action"].startswith(("move_", "run_", "explore_", "travel_")) or COMBAT.search(m["result_message"]):
            continue
        a, b = status(m["screen"])[3], status(nxt["screen"])[3]
        if a == b and player_pos(m["screen"]) == player_pos(nxt["screen"]):
            waste.append(m)
    kills = [m for m in moves if KILL.search(m["result_message"])]
    pet_died = any(PET_DIED.search(m["result_message"]) for m in moves)
    search_with_exits = sum(1 for m in moves if m["action"] == "search"
                            and any(a.startswith(("explore_", "travel_")) for a in m.get("allowed", [])))
    missed_descend = sum(1 for m in moves if "go_down_stairs" in m.get("allowed", []) and m["action"] != "go_down_stairs")

    first_reach = {1: 0}
    positions = collections.defaultdict(set)
    hp_min, hp_max = None, None
    last_turn = 0
    xp = 1
    for m in moves:
        hp, mhp, t, dl, x = status(m["screen"])
        if dl:
            first_reach.setdefault(dl, m["step"])
            pos = player_pos(m["screen"])
            if pos:
                positions[dl].add(pos)
        d = m.get("depth") or 0
        if d:
            first_reach.setdefault(d, m["step"])
        if hp is not None:
            hp_min = hp if hp_min is None else min(hp_min, hp)
            hp_max = mhp
        if t:
            last_turn = t
        if x:
            xp = max(xp, x)

    max_depth = max(first_reach)
    end_score = moves[-1]["score"] if moves else 0
    if died and final:
        end_score = final.get("score", end_score)
    timeline = []
    for m in moves:
        msg = m["result_message"]
        if KILL.search(msg) or PET_DIED.search(msg) or "locked" in msg or "You fall" in msg or "trap" in msg.lower():
            timeline.append((m["step"], m["action"], msg[:90]))
    for d, s in sorted(first_reach.items()):
        if d > 1:
            timeline.append((s, "(arrived)", f"reached dungeon level {d}"))
    timeline.sort()
    return {
        "label": label, "file": path, "moves": len(moves), "died": died,
        "died_at_move": final.get("steps") if died else None,
        "max_depth": max_depth, "first_reach": first_reach, "game_turns": last_turn,
        "score": round(end_score), "kills": len(kills), "xp_level": xp, "hp_min": hp_min, "hp_max": hp_max,
        "pet_died": pet_died, "wasted_moves": len(waste),
        "wasted_examples": collections.Counter(m["result_message"][:40] or "(no message)" for m in waste).most_common(4),
        "search_while_exits_known": search_with_exits, "ignored_descend": missed_descend,
        "unique_squares": sum(len(v) for v in positions.values()),
        "categories": dict(cats.most_common()), "top_actions": actions.most_common(6),
        "seconds_per_move": round(sum(m.get("seconds", 0) for m in moves) / max(1, len(moves)), 1) if moves and "seconds" in moves[0] else None,
        "timeline": timeline[:25],
        "reasons_sample": [(m["step"], m["action"], m["reason"][:140]) for m in moves[::max(1, len(moves) // 8)]][:8],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", help="path[:label]")
    ap.add_argument("--moves", type=int, default=100)
    ap.add_argument("--json")
    args = ap.parse_args()
    results = []
    for spec in args.runs:
        path, _, label = spec.partition(":")
        results.append(analyze(path, label or path, args.moves))
    cols = ["label", "moves", "died", "max_depth", "game_turns", "score", "kills", "hp_min", "wasted_moves",
            "search_while_exits_known", "unique_squares"]
    print(" | ".join(cols))
    for r in results:
        print(" | ".join(str(r[c]) for c in cols))
    for r in results:
        print(f"\n== {r['label']} ==  depth reached at move: {r['first_reach']}  pet died: {r['pet_died']}")
        print("  actions:", r["categories"])
        print("  waste:", r["wasted_examples"], " ignored descend:", r["ignored_descend"])
        for t in r["timeline"]:
            print("   ", t)
    if args.json:
        json.dump(results, open(args.json, "w"), indent=1)


if __name__ == "__main__":
    main()
