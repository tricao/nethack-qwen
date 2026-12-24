#!/usr/bin/env python3
"""Play NetHack one move per command, so an agent (e.g. a Claude subagent) can be the player.

It gives the player exactly the same view and action list the Qwen agent gets.

    .venv/bin/python play_cli.py new    <name> --seed 7 [--role val [--race hum --align law]] [--harness 3]
    .venv/bin/python play_cli.py act    <name> <action> "one-sentence reason" --note "memory (optional)"
    .venv/bin/python play_cli.py show   <name>            # print the current view again
    .venv/bin/python play_cli.py status <name>            # JSON summary (for the orchestrator)
    .venv/bin/python play_cli.py rules

Each game runs in a small background server (runs/<name>.sock) that keeps the game in memory, so moves stay
fast however long the game gets. State is saved to runs/<name>.state.json (seed, actions, notes) after every
move; if the server is gone, the next command restarts it and replays the game from that file.

Relay play: set NETHACK_LEG_END=<move number> and the view says "LEG COMPLETE" once that many moves are made,
so a fresh player can take over (it inherits the notes).
"""
import argparse
from datetime import datetime
import json
import os
import socket
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")


def paths(name):
    return (os.path.join(RUNS, f"{name}.state.json"), os.path.join(RUNS, f"{name}.jsonl"),
            os.path.join(RUNS, f"{name}.sock"))


# ---------------------------------------------------------------- server side

class GameServer:
    def __init__(self, name):
        from agent import Session
        self.name = name
        self.state_path, self.log_path, self.sock_path = paths(name)
        self.state = json.load(open(self.state_path))
        self.state.setdefault("notes", {})
        # Games created before the prompt fix turn it on from a given move, so replays stay identical.
        full_from = self.state.get("full_prompts_from")
        nav2_from = self.state.get("nav2_from")
        if "more2_from" not in self.state:  # games from before the wrapped --More-- fix get it from their next move
            self.state["more2_from"] = len(self.state["actions"])
            self.save()
        more2_from = self.state["more2_from"]
        if "stairs2_from" not in self.state:  # games from before the Mines/main stairs fix get it from their next move
            self.state["stairs2_from"] = len(self.state["actions"])
            self.save()
        stairs2_from = self.state["stairs2_from"]
        if "item2_from" not in self.state:  # games from before the item-under-@ fix get it from their next move
            self.state["item2_from"] = len(self.state["actions"])
            self.save()
        item2_from = self.state["item2_from"]
        self.sess = Session(self.state["seed"], full_prompts=full_from == 0, role=self.state.get("role"),
                            harness=self.state.get("harness", 1), harness_rev=self.state.get("harness_rev", 1),
                            harness_rev_from=self.state.get("harness_rev_from"), race=self.state.get("race"),
                            align=self.state.get("align"), harness3_rev=self.state.get("harness3_rev"),
                   harness3_rev_from=self.state.get("harness3_rev_from"))
        self.sess.tracker.nav_version = 2 if nav2_from == 0 else 1
        self.sess.more_fix = more2_from == 0
        self.sess.tracker.stairs2 = stairs2_from == 0
        self.sess.tracker.item2 = item2_from == 0
        self.sess.tracker.safety = bool(self.state.get("safety", False))  # depth limit, healing prompt, monster facts
        for i, action in enumerate(self.state["actions"], 1):
            if nav2_from is not None and i - 1 == nav2_from:
                self.sess.tracker.nav_version = 2
            if full_from is not None and i - 1 == full_from:
                self.sess.game.set_full_prompts(True)
            if i - 1 == more2_from:
                self.sess.more_fix = True
            if i - 1 == stairs2_from:
                self.sess.tracker.stairs2 = True
            if i - 1 == item2_from:
                self.sess.tracker.item2 = True
            if self.sess.observe() is None:
                break
            self.sess.act(action, self.state["notes"].get(str(i), ""), check=False)  # replay: rules may have changed since
        if full_from is not None and len(self.state["actions"]) == full_from:
            self.sess.game.set_full_prompts(True)
        if nav2_from is not None and len(self.state["actions"]) == nav2_from:
            self.sess.tracker.nav_version = 2
        if len(self.state["actions"]) >= more2_from:
            self.sess.more_fix = True
        if len(self.state["actions"]) >= stairs2_from:
            self.sess.tracker.stairs2 = True
        if len(self.state["actions"]) >= item2_from:
            self.sess.tracker.item2 = True
        self.view = self.sess.observe()

    def save(self):
        tmp = self.state_path + ".tmp"
        json.dump(self.state, open(tmp, "w"))
        os.replace(tmp, self.state_path)

    def summary(self):
        from agent import screen_text  # noqa: F401
        s = self.sess.summary()
        bl = self.sess.game.obs["blstats"]
        return {"name": self.name, "seed": self.state["seed"], "moves": self.sess.steps,
                "alive": not self.sess.game.done, "depth": int(bl[12]) if not self.sess.game.done else None,
                "max_depth": s["max_depth"], "turns": s["turns"], "score": round(s["score"]),
                "hp": f"{int(bl[10])}/{int(bl[11])}" if not self.sess.game.done else None,
                "xp_level": int(bl[18]) if not self.sess.game.done else None,
                "last_notes": [f"[move {n}] {t}" for n, t in self.sess.notes[-6:]],
                "final_screen": s["final_screen"] if self.sess.game.done else None}

    def render(self, leg_end):
        if self.view is None:
            s = self.summary()
            return (f"=== GAME OVER (you died) ===\nmoves {s['moves']}, deepest level {s['max_depth']}, "
                    f"game turns {s['turns']}, score {s['score']}\n{s['final_screen']}")
        if leg_end and self.sess.steps >= leg_end:
            final = self.view.split("\nACTIONS YOU CAN TAKE NOW", 1)[0]
            return (f"=== LEG COMPLETE: {self.sess.steps} moves played. Stop now; another player continues "
                    f"this game from here. ===\nThe state you leave (read-only, for your report; the next player "
                    f"starts from this same view):\n{final}")
        leg = f" (this leg ends after move {leg_end})" if leg_end else ""
        return f"[move {self.sess.steps + 1}{leg}]\n{self.view}"

    def handle(self, req):
        cmd, leg_end = req["cmd"], req.get("leg_end") or 0
        if cmd == "status":
            return json.dumps(self.summary(), indent=1)
        if cmd == "show":
            return self.render(leg_end)
        if cmd == "act":
            if self.view is None or (leg_end and self.sess.steps >= leg_end):
                return self.render(leg_end)
            action, note = req["action"], (req.get("note") or "").strip()
            screen, mode, allowed = self.sess.screen, self.sess.mode, self.sess.allowed
            try:
                msg = self.sess.act(action, note)
            except ValueError as e:  # rejected before any key was pressed: the game is unchanged
                return f"ERROR: {e}"
            except Exception as e:  # keys may already have been pressed: the game in memory no longer matches the
                self.broken = True  # saved actions, so stop; the next command replays the game from the state file
                return (f"ERROR: {type(e).__name__}: {e}\nThe move was not saved and the game server restarts from "
                        "the last saved move. Run show to see the game, then choose again.")
            self.state["actions"].append(action)
            if note:
                self.state["notes"][str(self.sess.steps)] = note[:200]
            self.save()
            bl = self.sess.game.obs["blstats"]
            with open(self.log_path, "a") as log:
                log.write(json.dumps({
                    "step": self.sess.steps, "mode": mode, "screen": screen, "allowed": allowed,
                    "reason": req.get("reason", ""), "action": action, "note": note, "thinking": "",
                    "result_message": msg, "score": self.sess.game.score, "depth": int(bl[12]),
                    "player": req.get("player", ""),
                }) + "\n")
            self.view = self.sess.observe()
            if self.view is None:
                with open(self.log_path, "a") as log:
                    log.write(json.dumps({"summary": True, "model": self.state.get("model", ""),
                                          "seed": self.state["seed"], **self.sess.summary()}) + "\n")
            return f"You did: {action} -> {msg or '(no message)'}\n\n" + self.render(leg_end)
        return f"ERROR: unknown command {cmd}"

    def serve(self, idle_timeout=4 * 3600):
        if os.path.exists(self.sock_path):
            os.unlink(self.sock_path)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(self.sock_path)
        srv.listen(4)
        srv.settimeout(idle_timeout)
        try:
            while True:
                try:
                    conn, _ = srv.accept()
                except socket.timeout:
                    break
                with conn:
                    data = b""
                    while not data.endswith(b"\n"):
                        chunk = conn.recv(65536)
                        if not chunk:
                            break
                        data += chunk
                    try:
                        req = json.loads(data)
                        if req.get("cmd") == "shutdown":
                            conn.sendall(b"bye")
                            break
                        out = self.handle(req)
                    except Exception as e:  # keep serving; report the problem to the caller
                        out = f"ERROR: {type(e).__name__}: {e}"
                    conn.sendall(out.encode())
                if getattr(self, "broken", False):
                    break
        finally:
            srv.close()
            if os.path.exists(self.sock_path):
                os.unlink(self.sock_path)


# ---------------------------------------------------------------- client side

def request(name, req, start=True):
    sock_path = paths(name)[2]
    for attempt in range(2):
        try:
            c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            c.connect(sock_path)
            c.sendall((json.dumps(req) + "\n").encode())
            out = b""
            while True:
                chunk = c.recv(65536)
                if not chunk:
                    break
                out += chunk
            c.close()
            return out.decode()
        except (FileNotFoundError, ConnectionRefusedError):
            if not start or attempt:
                raise
            start_server(name)


def build_shim():
    """Compile shim/fixedclock.so from its C source the first time it's needed."""
    so = os.path.join(HERE, "shim", "fixedclock.so")
    src = os.path.join(HERE, "shim", "fixedclock.c")
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-o", so, src], check=True)
    return so


def start_server(name):
    sock_path = paths(name)[2]
    if os.path.exists(sock_path):
        os.unlink(sock_path)
    env = dict(os.environ, LD_PRELOAD=build_shim())  # frozen clock: replays stay identical
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "serve", name], cwd=HERE, env=env,
                     stdout=open(os.path.join(RUNS, f"{name}.server.log"), "a"), stderr=subprocess.STDOUT,
                     start_new_session=True)
    for _ in range(4800):  # replaying a long game can take a while (20 minutes when several start at once)
        if os.path.exists(sock_path):
            return
        time.sleep(0.25)
    sys.exit("ERROR: game server did not start; see runs/%s.server.log" % name)


def rules_text(harness):
    from agent import SYSTEM_PROMPT_SMART, HARNESS2_PROMPT, SYSTEM_PROMPT_V3
    if harness >= 3:
        return SYSTEM_PROMPT_V3
    return SYSTEM_PROMPT_SMART + (HARNESS2_PROMPT if harness >= 2 else "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new"); p.add_argument("name"); p.add_argument("--seed", type=int, required=True)
    p.add_argument("--model", default="")
    p.add_argument("--role", default=None, help="fix the role, e.g. val (Valkyrie); default: the seed picks it")
    p.add_argument("--harness", type=int, default=1, help="2 = bigger actions, more hard safety rules, DUNGEON MEMORY; "
                                                        "3 = one action per decision")
    p.add_argument("--race", default=None, help="fix the race, e.g. hum (with --role)")
    p.add_argument("--align", default=None, help="fix the alignment, e.g. law (with --role)")
    p = sub.add_parser("act"); p.add_argument("name"); p.add_argument("action")
    p.add_argument("reason", nargs="?", default=""); p.add_argument("--note", default="")
    for c in ("show", "status", "serve", "stop"):
        p = sub.add_parser(c); p.add_argument("name")
    p = sub.add_parser("rules"); p.add_argument("name", nargs="?", help="a game: adds its harness's extra rules")
    p = sub.add_parser("lookup", help="monster encyclopedia (does not use a move)"); p.add_argument("monster", nargs="+")
    args = ap.parse_args()
    os.makedirs(RUNS, exist_ok=True)
    leg_end = int(os.environ.get("NETHACK_LEG_END", "0") or 0)
    player = os.environ.get("NETHACK_PLAYER", "")

    if args.cmd == "rules":
        from expert_guide import EXPERT_GUIDE
        harness = 1
        if args.name and os.path.exists(os.path.join(RUNS, f"{args.name}.state.json")):
            harness = json.load(open(os.path.join(RUNS, f"{args.name}.state.json"))).get("harness", 1)
        print(rules_text(harness))
        print(EXPERT_GUIDE)
        return
    if args.cmd == "lookup":
        from monster_info import describe
        name = " ".join(args.monster)
        print(describe(name, any_case=True))
        with open(os.path.join(RUNS, "lookups.log"), "a") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')}\t{player}\t{name}\n")
        return
    if args.cmd == "serve":
        GameServer(args.name).serve()
        return

    state_path, log_path, sock_path = paths(args.name)
    if args.cmd == "new":
        if os.path.exists(state_path):
            sys.exit(f"ERROR: game {args.name!r} already exists")
        json.dump({"seed": args.seed, "role": args.role, "model": args.model, "actions": [], "notes": {}, "full_prompts_from": 0, "nav2_from": 0, "more2_from": 0, "stairs2_from": 0, "item2_from": 0, "safety": True,
                   "harness": args.harness, "harness_rev": __import__("agent").HARNESS_REV, "race": args.race,
                   "align": args.align, **({"harness3_rev": __import__("harness3").HARNESS3_REV} if args.harness >= 3 else {})},
                  open(state_path, "w"))
        open(log_path, "w").close()
        print("RULES:\n" + rules_text(args.harness).replace(
            "Reply with JSON: a SHORT reason (one sentence), the action, and a note.",
            "Reply by running the act command with your action, a short reason and (optionally) --note."))
        print()
        print(request(args.name, {"cmd": "show", "leg_end": leg_end}))
        return
    if not os.path.exists(state_path):
        sys.exit(f"No game named {args.name!r}. Start one with: play_cli.py new {args.name} --seed N")
    if args.cmd == "stop":
        try:
            print(request(args.name, {"cmd": "shutdown"}, start=False))
        except (FileNotFoundError, ConnectionRefusedError):
            print("not running")
        return
    req = {"cmd": args.cmd, "leg_end": leg_end, "player": player}
    if args.cmd == "act":
        req.update(action=args.action, reason=args.reason, note=args.note)
    print(request(args.name, req))


if __name__ == "__main__":
    main()
