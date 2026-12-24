#!/usr/bin/env python3
"""Side-by-side results of the fixed evaluation seeds: python3 eval_table.py [revision=33]
Reads runs/eval/<model>-rev<revision>/seed<N>.jsonl; a game still being played shows as '...'."""
import glob, json, os, sys
rev = sys.argv[1] if len(sys.argv) > 1 else "33"
here = os.path.dirname(os.path.abspath(__file__))
dirs = sorted(glob.glob(os.path.join(here, "runs", "eval", f"*-rev{rev}")))
names = [os.path.basename(d)[: -len(f"-rev{rev}")] for d in dirs]
def cell(d, seed):
    f = os.path.join(d, f"seed{seed}.jsonl")
    if not os.path.exists(f):
        return "..."
    r = json.loads(open(f).read().strip().split("\n")[-1])
    return "%s m%-3d D%-2d %6.0f" % ("died " if r["died"] else "alive", r["steps"], r["max_depth"], r["score"])
seeds = sorted({int(os.path.basename(f)[4:-6]) for d in dirs for f in glob.glob(os.path.join(d, "seed*.jsonl"))})
w = 24
print("seed  " + "".join(n.ljust(w) for n in names))
for s in seeds:
    print(f"{s:<6}" + "".join(cell(d, s).ljust(w) for d in dirs))
print("\n(died/alive, moves played, deepest level, score)")
