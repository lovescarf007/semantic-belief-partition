#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""fetch_retry_missing.py — 补齐「已下场景但缺物体文件」的缺口。

读 <root>/scenes/*.scene_instance.json 的 template_name -> obj_rel_paths -> 存在性检查
-> 缺失列表 -> 并发 fetch。fail 通常是 hf-mirror 瞬时 429/超时，重试即可。
"""
import os, sys, json, time, argparse
import concurrent.futures as cf

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_hssd_scene import fetch, obj_rel_paths, BASE


def scenes(root):
    d = os.path.join(root, "scenes")
    return sorted(f.replace(".scene_instance.json", "") for f in os.listdir(d)
                  if f.endswith(".scene_instance.json") and "_test" not in f)


def missing_for(root, sid):
    si = json.load(open(os.path.join(root, "scenes", f"{sid}.scene_instance.json"), encoding="utf-8"))
    names = sorted(set(o["template_name"] for o in si.get("object_instances", [])))
    miss = []
    for h in names:
        rs, _ = obj_rel_paths(h)
        for r in rs:
            p = os.path.join(root, r)
            if not os.path.exists(p) or os.path.getsize(p) == 0:
                miss.append(r)
    return miss


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--passes", type=int, default=3)
    args = ap.parse_args()
    root = os.path.expanduser(args.root)

    for p in range(args.passes):
        allmiss = []
        for sid in scenes(root):
            miss = missing_for(root, sid)
            if miss:
                print(f"  {sid}: missing {len(miss)}", flush=True)
                allmiss.extend(miss)
        if not allmiss:
            print("ALL CLEAN", flush=True)
            return
        print(f"pass {p}: {len(allmiss)} files ->", flush=True)

        def one(rel):
            return fetch(f"{BASE}/{rel}", os.path.join(root, rel), retry=6)

        ok = 0
        with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
            for r in ex.map(one, allmiss):
                ok += 1 if r else 0
        print(f"pass {p}: ok={ok}/{len(allmiss)}", flush=True)
        time.sleep(1)
    # final report
    left = []
    for sid in scenes(root):
        left.extend(missing_for(root, sid))
    print("FINAL missing:", len(left))
    for m in left[:20]:
        print(" ", m)


if __name__ == "__main__":
    main()
