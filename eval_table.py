#!/usr/bin/env python3
"""Side-by-side results of the fixed evaluation seeds: python3 eval_table.py [revision=33] [--fc] [--no-table]
Reads runs/eval/<model>-rev<revision>[-fc]/seed<N>.jsonl; a game still being played shows as '...'.
Below the table: per-model statistics on the seeds every model has finished, and paired differences."""
import glob, json, os, random, re, statistics as st, sys

args = [a for a in sys.argv[1:] if not a.startswith("--")]
rev = args[0] if args else "33"
suffix = "-fc" if "--fc" in sys.argv else ""
here = os.path.dirname(os.path.abspath(__file__))
tail = f"-rev{rev}{suffix}"
dirs = sorted(d for d in glob.glob(os.path.join(here, "runs", "eval", f"*{tail}"))
              if suffix or not d.endswith("-fc"))
names = [os.path.basename(d)[: -len(tail)] for d in dirs]
BAL = json.load(open(os.path.join(here, "balrog_progression.json")))


def load(d, seed):
    f = os.path.join(d, f"seed{seed}.jsonl")
    if not os.path.exists(f):
        return None
    text = open(f).read().strip()
    r = json.loads(text.split("\n")[-1])
    if not r.get("summary"):
        return None
    if "max_xl" not in r:  # older logs: read the experience level off the screens
        r["max_xl"] = max([int(x) for x in re.findall(r"Xp:(\d+)", text)] or [1])
    r["progression"] = max(BAL.get(f"Dlvl:{r['max_depth']}", 0), BAL.get(f"Xp:{r['max_xl']}", 0))
    return r


seeds = sorted({int(os.path.basename(f)[4:-6]) for d in dirs for f in glob.glob(os.path.join(d, "seed*.jsonl"))})
res = {n: {s: load(d, s) for s in seeds} for n, d in zip(names, dirs)}
if "--no-table" not in sys.argv:
    w = 24
    print("seed  " + "".join(n.ljust(w) for n in names))
    for s in seeds:
        cells = []
        for n in names:
            r = res[n][s]
            cells.append("..." if r is None else "%s m%-3d D%-2d %6.0f" % (
                "died " if r["died"] else "alive", r["steps"], r["max_depth"], r["score"]))
        print(f"{s:<6}" + "".join(c.ljust(w) for c in cells))
    print("\n(died/alive, moves played, deepest level, score)")

common = [s for s in seeds if all(res[n][s] is not None for n in names)]
if len(common) < 2:
    sys.exit()


def mse(v):
    return "%.2f +/- %.2f" % (st.mean(v), st.stdev(v) / len(v) ** 0.5)


print(f"\nOn the {len(common)} seeds every model has finished ({common[0]}-{common[-1]}):")
print("%-22s %-7s %-16s %-7s %-10s %-16s %s" % ("model", "died", "depth mean+/-se", "median", "reach D5", "progression %", "score mean"))
for n in names:
    g = [res[n][s] for s in common]
    print("%-22s %-7s %-16s %-7s %-10s %-16s %.0f" % (
        n, f"{sum(r['died'] for r in g)}/{len(g)}", mse([r["max_depth"] for r in g]),
        st.median(r["max_depth"] for r in g), f"{sum(r['max_depth'] >= 5 for r in g)}/{len(g)}",
        mse([100 * r["progression"] for r in g]), st.mean(r["score"] for r in g)))

random.seed(0)
print("\nPaired differences on the same seeds (95% bootstrap interval; an interval that excludes 0 is a real difference):")
for i, a in enumerate(names):
    for b in names[i + 1:]:
        for label, key, scale in (("depth", "max_depth", 1), ("progression %", "progression", 100)):
            d = [scale * (res[a][s][key] - res[b][s][key]) for s in common]
            boots = sorted(st.mean(random.choices(d, k=len(d))) for _ in range(4000))
            print("  %-20s minus %-20s %-14s %+.2f  [%+.2f, %+.2f]" % (a, b, label, st.mean(d), boots[100], boots[3899]))
