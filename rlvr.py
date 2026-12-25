#!/usr/bin/env python3
"""Stage 0 of learning from the game's own feedback: the reward, computed from logged Qwen games, and a first
value estimate fitted on it.

  python3 rlvr.py            # reward per game, the ranking test, and the value fit (held-out games)
  python3 rlvr.py --games    # also list every game

Reward per decision (the model's move), from the status line before and after it:
  +1    for each new deepest dungeon level (halved when that level is more than 2 below the experience level:
        diving ahead of your strength)
  +0.5  for each new experience level, up to level 10
  -3    for dying
  -0.002 per decision
An episode is cut off after STALL decisions with no progress (no new deepest level, no new experience level, no new
map squares seen on the current level): nothing after that counts. Returns are discounted by GAMMA per decision.
Report games by BALROG progression, never by this reward."""
import glob, json, os, re, statistics as st, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GAMMA, STALL, MOVE_COST, DEATH, XL_CAP = 0.995, 150, 0.002, 3.0, 10
STATUS = re.compile(r"Dlvl:(\d+).*?HP:(-?\d+)\((\d+)\).*?AC:(-?\d+) Xp:(\d+)(?:/\d+)?(?: T:(\d+))?")


def parse(screen):
    """(depth, hp, hpmax, ac, xl, turn, squares seen) from a logged terminal screen, or None."""
    m = STATUS.search(screen or "")
    if not m:
        return None
    rows = screen.split("\n")
    seen = sum(1 for r in rows[1:22] for ch in r if ch != " ")
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)),
            int(m.group(6) or 0), seen)


def episode(path):
    """One logged game -> dict with per-decision states, rewards and returns (None if it is not a finished
    harness 3 game)."""
    rows = [json.loads(l) for l in open(path)]
    if not rows or not rows[-1].get("summary") or rows[-1].get("harness") != 3:
        return None
    summ, steps = rows[-1], [r for r in rows[:-1] if "action" in r]
    states = [parse(r.get("screen")) for r in steps]
    for i, s in enumerate(states):  # a screen with a menu up has no status line: carry the last one
        if s is None:
            states[i] = states[i - 1] if i and states[i - 1] else (1, 1, 1, 10, 1, 0, 0)
    n = len(steps)
    rew = np.full(n, -MOVE_COST)
    max_d, max_xl = states[0][0], states[0][4]
    seen_max, last_progress, cut = {}, 0, n
    for i in range(n):
        nxt = states[i + 1] if i + 1 < n else None
        progress = False
        if nxt:
            d, xl = nxt[0], nxt[4]
            if d > max_d:
                for lv in range(max_d + 1, d + 1):
                    rew[i] += 0.5 if lv > xl + 2 else 1.0
                max_d, progress = d, True
            if xl > max_xl:
                rew[i] += 0.5 * max(0, min(xl, XL_CAP) - min(max_xl, XL_CAP))
                max_xl, progress = xl, True
            if nxt[6] > seen_max.get(d, 0) + 3:
                seen_max[d], progress = nxt[6], True
        if progress:
            last_progress = i
        elif i - last_progress >= STALL:
            cut = i + 1
            break
    died = bool(summ.get("died")) and cut == n
    if died:
        rew[n - 1] -= DEATH
    rew = rew[:cut]
    ret = np.zeros(len(rew))
    acc = 0.0
    for i in range(len(rew) - 1, -1, -1):
        acc = rew[i] + GAMMA * acc
        ret[i] = acc
    return {"path": path, "model": summ.get("model"), "seed": summ.get("seed"), "died": bool(summ.get("died")),
            "max_depth": summ.get("max_depth"), "steps": n, "cut": cut, "stalled": cut < n, "states": states[:cut],
            "rewards": rew, "returns": ret, "total": float(rew.sum())}


MODELS = ("qwen3:4b-instruct", "nethack-qwen:1.0.0", "nethack-qwen:2.0.0", "nethack-qwen:2.0.1")


def features(e, i):
    """Status-line features, how the game has been going lately, and which policy is playing (the value of a
    state depends on who plays on from it)."""
    S = e["states"]
    d, hp, hpmax, ac, xl, turn, _ = S[i]
    frac = hp / max(hpmax, 1)
    back = S[max(0, i - 50)]
    since = next((k for k in range(1, min(i, 150) + 1) if S[i - k][0] != d or S[i - k][4] != xl), min(i, 150))
    return [1.0, d, xl, frac, hpmax / 100, ac / 10, i / 500, d - xl, d * d / 100, xl * xl / 100, frac * frac,
            float(frac < 0.34), max(0, d - xl - 2), d - back[0], xl - back[4], since / 150,
            (turn - back[5]) / 1000] + [float(e["model"] == m) for m in MODELS]


def fit(train, lam=1.0):
    X = np.array([features(e, i) for e in train for i in range(len(e["states"]))])
    y = np.concatenate([e["returns"] for e in train])
    w = np.linalg.solve(X.T @ X + lam * np.eye(X.shape[1]), X.T @ y)
    return w


def main():
    files = sorted(set(glob.glob(os.path.join(HERE, "runs", "eval", "*", "seed*.jsonl"))
                       + glob.glob(os.path.join(HERE, "runs", "*qwen*.jsonl"))))
    eps = [e for e in (episode(f) for f in files) if e and e["steps"] >= 20]
    print(f"{len(eps)} finished harness-3 Qwen games, {sum(len(e['rewards']) for e in eps)} decisions counted")
    if "--games" in sys.argv:
        for e in sorted(eps, key=lambda e: -e["total"]):
            print("  %-22s seed %-4s %-5s D%-2d moves %-3d %s reward %+.2f" % (
                e["model"], e["seed"], "died" if e["died"] else "alive", e["max_depth"], e["steps"],
                "STALLED at %d" % e["cut"] if e["stalled"] else "", e["total"]))
    groups = {"survived, reached Dlvl 5+": lambda e: not e["died"] and e["max_depth"] >= 5,
              "survived, stayed above Dlvl 5": lambda e: not e["died"] and e["max_depth"] < 5,
              "died, reached Dlvl 5+": lambda e: e["died"] and e["max_depth"] >= 5,
              "died above Dlvl 5": lambda e: e["died"] and e["max_depth"] < 5}
    print("\nRanking test (mean reward per game):")
    means = {}
    for name, f in groups.items():
        g = [e["total"] for e in eps if f(e)]
        means[name] = st.mean(g) if g else float("nan")
        print("  %-32s n=%-3d mean %+.2f  stalled %d" % (name, len(g), means[name], sum(e["stalled"] for e in eps if f(e))))
    ok = means["survived, reached Dlvl 5+"] > means["died, reached Dlvl 5+"] > means["died above Dlvl 5"]
    print("  survive-and-descend ranks above dive-and-die:", "YES" if ok else "NO")
    by_model = {}
    for e in eps:
        by_model.setdefault(e["model"], []).append(e["total"])
    for m, v in sorted(by_model.items()):
        print("  %-24s n=%-3d mean reward %+.2f" % (m, len(v), st.mean(v)))

    # value estimate: ridge regression on status-line features, scored on games it was not fitted on
    rng = np.random.default_rng(0)
    order = rng.permutation(len(eps))
    folds = [order[k::5] for k in range(5)]
    ys, ps = [], []
    for k in range(5):
        test = [eps[i] for i in folds[k]]
        train = [eps[i] for j in range(5) if j != k for i in folds[j]]
        w = fit(train)
        for e in test:
            X = np.array([features(e, i) for i in range(len(e["states"]))])
            ys.append(e["returns"]); ps.append(X @ w)
    y, p = np.concatenate(ys), np.concatenate(ps)
    r2 = 1 - ((y - p) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    print("\nValue estimate on held-out games (5 folds by game): R^2 = %.3f  (go test: above 0.2)" % r2)
    print("  return per decision: mean %.2f, sd %.2f; prediction error sd %.2f" % (y.mean(), y.std(), (y - p).std()))


if __name__ == "__main__":
    main()
