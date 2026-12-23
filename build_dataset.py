"""Build a fine-tuning set for Qwen from the Claude relay games.

Each saved game (runs/<name>.state.json) is replayed exactly the way play_cli.py replays it, so the
prompt rebuilt for every move is the one the Claude player saw. It is paired with that player's
logged reason, action and note (runs/<name>.jsonl), in the JSON format Qwen already answers in.

Filters: moves whose action wasn't offered, placeholder reasons, the last DEATH_CUT moves before a
death, the last ABANDON_CUT moves of an abandoned game, junk typed into text prompts, and long
streaks of the same waiting action (only the first few are kept), and (--stuck N) moves made after the game
had gone N moves without reaching a new deepest level (the long waits before Medusa or a raised drawbridge).

Usage:  .venv/bin/python build_dataset.py [--models opus,sonnet,haiku] [--workers 6]
        .venv/bin/python build_dataset.py --models opus --harness 3 --stuck 300 --out datasets/v3
Output: <out>/<model>.jsonl (one chat example per line) and <out>/stats.json (out defaults to datasets)
"""
import argparse
import collections
import glob
import json
import os
import re
import sys
from multiprocessing import Pool

DEATH_CUT = 25
ABANDON_CUT = 50
STREAK_KEEP = 3
WAIT_ACTIONS = {"search", "search_10", "rest_20", "wait",
                "wait_long", "wait_turn", "search_hidden", "search_here", "rest_full"}  # harness v3 names
STUCK_AFTER = 0  # --stuck: drop moves made more than this many moves after the deepest level last rose (0 = off)


def replay_prompts(name):
    """Replay a saved game; return (list of per-move dicts, died, error)."""
    from agent import Session
    state = json.load(open(f"runs/{name}.state.json"))
    notes = state.get("notes", {})
    full_from, nav2_from = state.get("full_prompts_from"), state.get("nav2_from")
    more2_from = state.get("more2_from", len(state["actions"]))
    stairs2_from = state.get("stairs2_from", len(state["actions"]))
    item2_from = state.get("item2_from", len(state["actions"]))
    sess = Session(state["seed"], full_prompts=full_from == 0, role=state.get("role"), harness=state.get("harness", 1),
                   harness_rev=state.get("harness_rev", 1), harness_rev_from=state.get("harness_rev_from"),
                   race=state.get("race"), align=state.get("align"), harness3_rev=state.get("harness3_rev"),
                   harness3_rev_from=state.get("harness3_rev_from"))
    sess.tracker.nav_version = 2 if nav2_from == 0 else 1
    sess.more_fix = more2_from == 0
    sess.tracker.stairs2 = stairs2_from == 0
    sess.tracker.item2 = item2_from == 0
    sess.tracker.safety = bool(state.get("safety", False))
    out = []
    try:
        _replay_loop(state, sess, notes, out, full_from, nav2_from, more2_from, stairs2_from, item2_from)
        error = None
    except Exception as e:  # later moves no longer replay the same way: keep the moves before that point
        error = f"{type(e).__name__}: {e} (after {len(out)} moves)"
    if error is None and len(out) == len(state["actions"]):
        sess.observe()  # a death shows up only after its final --More-- is dismissed
    return out, bool(sess.game.done), sess.system_prompt, error


def _replay_loop(state, sess, notes, out, full_from, nav2_from, more2_from, stairs2_from, item2_from):
    for i, action in enumerate(state["actions"], 1):
        if nav2_from is not None and i - 1 == nav2_from:
            sess.tracker.nav_version = 2
        if full_from is not None and i - 1 == full_from:
            sess.game.set_full_prompts(True)
        if i - 1 == more2_from:
            sess.more_fix = True
        if i - 1 == stairs2_from:
            sess.tracker.stairs2 = True
        if i - 1 == item2_from:
            sess.tracker.item2 = True
        view = sess.observe()
        if view is None:
            break
        out.append({"step": i, "prompt": view, "allowed": list(sess.allowed), "mode": sess.mode,
                    "top": sess.screen.splitlines()[0] if sess.screen else "", "action": action,
                    "screen": sess.screen})
        sess.act(action, notes.get(str(i), ""), check=False)


def build_game(name):
    moves, died, system, error = replay_prompts(name)
    if error:  # the move that broke the replay, and the few before it, may already have diverged
        moves = moves[:-10]
    logged = {}
    if os.path.exists(f"runs/{name}.jsonl"):
        for line in open(f"runs/{name}.jsonl"):
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "step" in d:
                logged[d["step"]] = d  # a later line for the same step (a re-run) wins
    abandoned = os.path.exists(f"runs/{name}.abandoned")
    n = len(moves)
    cut_from = n - DEATH_CUT if died else (n - ABANDON_CUT if abandoned else n)
    dropped = collections.Counter()
    examples, streak, prev = [], 0, None
    deepest, deepest_at = 0, 0
    for m in moves:
        log = logged.get(m["step"])
        reason = (log or {}).get("reason", "")
        d = (log or {}).get("depth") or 0
        if d > deepest:
            deepest, deepest_at = d, m["step"]
        if STUCK_AFTER and m["step"] - deepest_at > STUCK_AFTER:
            dropped["no new depth for a long time"] += 1
            continue
        if m["step"] > cut_from:
            dropped["near death/abandon"] += 1
            continue
        if log and log.get("screen") is not None:
            dropped["_screen_checked"] += 1
            if log["screen"] != m["screen"]:  # the prompt rebuilt here isn't what the player saw
                dropped["screen differs from log"] += 1
                continue
        if not log or log.get("action") != m["action"]:
            dropped["no matching log line"] += 1
            continue
        if m["action"] not in m["allowed"]:
            dropped["action not offered"] += 1
            continue
        if not reason or reason.startswith("("):
            dropped["placeholder reason"] += 1
            continue
        if re.search(r"\[type the name\]|what monster do you want", m["top"], re.I) and \
                not m["action"].startswith(("key_", "confirm_", "escape_")):
            dropped["junk typed into a prompt"] += 1
            continue
        streak = streak + 1 if (m["action"] == prev and m["action"] in WAIT_ACTIONS) else 0
        prev = m["action"]
        if streak >= STREAK_KEEP:
            dropped["long waiting streak"] += 1
            continue
        answer = {"reason": reason, "action": m["action"], "note": (log.get("note") or "")}
        examples.append({
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": m["prompt"]},
                         {"role": "assistant", "content": json.dumps(answer)}],
            "meta": {"game": name, "step": m["step"], "mode": m["mode"], "action": m["action"]},
        })
    return name, examples, {"moves": n, "died": died, "abandoned": abandoned, "kept": len(examples), "error": error,
                            "dropped": dict(dropped)}


def _set_stuck(n):
    global STUCK_AFTER
    STUCK_AFTER = n


def ensure_fixed_clock():
    """Replay under the same frozen clock play_cli.py's game servers use, or games can replay differently
    (NetHack's moon phase and night-time checks read the wall clock). The shim must be preloaded at process
    start, so re-run this script with it; the Pool workers inherit it."""
    from play_cli import build_shim
    shim = build_shim()
    if shim not in os.environ.get("LD_PRELOAD", "").split(":"):
        env = dict(os.environ, LD_PRELOAD=":".join(filter(None, [shim, os.environ.get("LD_PRELOAD")])))
        os.execve(sys.executable, [sys.executable] + sys.argv, env)


def main():
    ensure_fixed_clock()
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="opus,sonnet,haiku")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--harness", type=int, default=None, help="only games played on this harness version")
    ap.add_argument("--stuck", type=int, default=0, help="drop moves made this long after the last new deepest level")
    ap.add_argument("--out", default="datasets", help="output directory")
    args = ap.parse_args()
    global STUCK_AFTER
    STUCK_AFTER = args.stuck
    models = args.models.split(",")
    names = sorted(os.path.basename(p)[:-len(".state.json")] for p in glob.glob("runs/*.state.json"))
    names = [n for n in names if n.split("-")[0] in models]
    if args.harness is not None:
        names = [n for n in names if json.load(open(f"runs/{n}.state.json")).get("harness", 1) == args.harness]
    os.makedirs(args.out, exist_ok=True)
    files = {m: open(f"{args.out}/{m}.jsonl", "w") for m in models}
    stats, actions = {}, collections.defaultdict(collections.Counter)
    with Pool(args.workers, initializer=_set_stuck, initargs=(args.stuck,)) as pool:
        for name, examples, st in pool.imap_unordered(build_game, names):
            model = name.split("-")[0]
            for ex in examples:
                files[model].write(json.dumps(ex) + "\n")
                actions[model][ex["meta"]["action"]] += 1
            stats[name] = st
            print(f"{name}: {st}", flush=True)
    for f in files.values():
        f.close()
    chars = collections.defaultdict(list)
    for m in models:
        for line in open(f"{args.out}/{m}.jsonl"):
            ex = json.loads(line)
            chars[m].append(sum(len(x["content"]) for x in ex["messages"]))
    totals = {m: {"examples": sum(actions[m].values()),
                  "avg_chars": round(sum(chars[m]) / max(1, len(chars[m]))),
                  "max_chars": max(chars[m], default=0),
                  "top_actions": actions[m].most_common(15)} for m in models}
    json.dump({"totals": totals, "games": stats, "options": {"harness": args.harness, "stuck": args.stuck}},
              open(f"{args.out}/stats.json", "w"), indent=1)
    print(json.dumps(totals, indent=1))


if __name__ == "__main__":
    main()
