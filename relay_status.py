#!/usr/bin/env python3
"""One-line status for every long game: Claude relay games (runs/*-g*.state.json) and Qwen loop games."""
import glob
import json
import os
import re

from play_cli import request

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)


def status_from_files(name):
    """Status of a game whose server isn't running, from its saved actions and move log (starting a server
    would replay the whole game and keep it in memory for hours). HP is only known while the server runs."""
    actions = json.load(open(f"runs/{name}.state.json"))["actions"]
    rows = []
    if os.path.exists(f"runs/{name}.jsonl"):
        rows = [json.loads(line) for line in open(f"runs/{name}.jsonl") if line.strip()]
    moves = [r for r in rows if "step" in r]
    summ = next((r for r in reversed(rows) if r.get("summary")), None)
    last = moves[-1] if moves else {}
    turns = re.search(r"T:(\d+)", last.get("screen", ""))
    died = bool(summ and summ.get("died"))
    return {"moves": len(actions), "alive": not died, "depth": None if died else last.get("depth"),
            "max_depth": max([r.get("depth") or 0 for r in moves] + [(summ or {}).get("max_depth", 0)]),
            "turns": (summ or {}).get("turns") or (turns.group(1) if turns else "?"),
            "score": round((summ or last).get("score", 0)), "hp": "(server not running)"}


print(f"{'game':<16}{'moves':>7}{'alive':>7}{'depth':>7}{'deepest':>9}{'turns':>7}{'score':>7}  hp")
for state in sorted(glob.glob("runs/*-g*.state.json")):
    name = os.path.basename(state).replace(".state.json", "")
    try:
        s = json.loads(request(name, {"cmd": "status"}, start=False))
    except (FileNotFoundError, ConnectionRefusedError):
        s = status_from_files(name)
    except json.JSONDecodeError:
        print(f"{name:<16} (status unavailable)")
        continue
    print(f"{name:<16}{s['moves']:>7}{str(s['alive']):>7}{str(s['depth']):>7}{s['max_depth']:>9}{s['turns']:>7}"
          f"{s['score']:>7}  {s['hp']}")

for log in sorted(glob.glob("runs/*-qwen3-4b.jsonl")):
    rows = [json.loads(line) for line in open(log) if line.strip()]
    moves = [r for r in rows if "step" in r]
    if len(moves) < 20 or os.path.getmtime(log) < os.path.getmtime("run_qwen_loop.sh"):
        continue
    summ = rows[-1] if rows[-1].get("summary") else None
    deepest = max([r.get("depth") or 0 for r in moves] + [summ.get("max_depth", 0) if summ else 0])
    turns = re.search(r"T:(\d+)", moves[-1]["screen"])
    print(f"{'qwen ' + os.path.basename(log)[9:15]:<16}{len(moves):>7}{str(not (summ and summ['died'])):>7}"
          f"{'':>7}{deepest:>9}{turns.group(1) if turns else '?':>7}{round(moves[-1]['score']):>7}"
          f"  {'(finished)' if summ else '(playing)' if os.path.getmtime(log) > __import__('time').time() - 300 else '(stopped)'}")
