#!/usr/bin/env python3
"""List HSSD scenes whose 4 host files exist and print newly appeared ones.

Usage: watch_scenes.py [--root ROOT] [--state STATE] [--once]
Without --once, polls every 60s and prints only new scene ids.
"""
import argparse
import os
import sys
import time

REQ = (
    "scenes/{sid}.scene_instance.json",
    "semantics/scenes/{sid}.semantic_config.json",
    "stages/{sid}.glb",
    "stages/{sid}.stage_config.json",
)


def ready(root, sid):
    for r in REQ:
        p = os.path.join(root, r.format(sid=sid))
        try:
            if os.path.getsize(p) <= 0:
                return False
        except OSError:
            return False
    return True


def full_scenes(root):
    sc = os.path.join(root, "scenes")
    out = []
    if not os.path.isdir(sc):
        return out
    for fn in os.listdir(sc):
        if not fn.endswith(".scene_instance.json"):
            continue
        sid = fn[: -len(".scene_instance.json")]
        if sid.endswith("_test"):
            continue
        if ready(root, sid):
            out.append(sid)
    return sorted(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/habitat-data/hssd-hab"))
    ap.add_argument("--state", default="/tmp/watch_scenes.state")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=float, default=60.0)
    a = ap.parse_args()

    seen = set()
    if os.path.exists(a.state):
        with open(a.state) as f:
            seen = {x.strip() for x in f if x.strip()}

    while True:
        cur = full_scenes(a.root)
        new = [s for s in cur if s not in seen]
        print("[%s] ready=%d new=%s" % (time.strftime("%H:%M:%S"), len(cur), ",".join(new) or "-"), flush=True)
        if new:
            with open(a.state, "w") as f:
                f.write("\n".join(sorted(seen | set(new))) + "\n")
            seen |= set(new)
        if a.once:
            return 0
        time.sleep(a.interval)


if __name__ == "__main__":
    sys.exit(main())
