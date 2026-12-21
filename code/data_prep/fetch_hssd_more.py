#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""fetch_hssd_more.py — 续拉更多 HSSD 场景（断点续传、不重复已下）。

只取「场景本体 + 依赖物体」，不重复下载已存在的文件（fetch_hssd_scene.fetch 自己有 skip）。
读 pick.txt 里挑的场景 id，逐场景调用同目录的 fetch_hssd_scene.obj_rel_paths 取依赖。
"""
import os, sys, json, time, argparse, concurrent.futures as cf
from fetch_hssd_scene import fetch, obj_rel_paths, BASE

HERE = os.path.dirname(os.path.abspath(__file__))


def all_scene_ids():
    return sorted(x["path"].split("/")[-1].replace(".scene_instance.json", "")
                  for x in [json.loads(open(os.path.join(HERE, "hssd_cfg", "scenes.json"), encoding="utf-8").read())][0]
                  if x.get("type") == "file")


def have_scenes(root):
    d = os.path.join(root, "scenes")
    out = set()
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.endswith(".scene_instance.json") and "_test" not in f:
                out.add(f.replace(".scene_instance.json", ""))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--ids", required=True, help="文件: 一行一个场景 id（或逗号）")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--stop-after", type=int, default=0, help="最多拉多少个新场景, 0=不限")
    ap.add_argument("--time-budget", type=float, default=0, help="秒; 超过就不再开新场景")
    args = ap.parse_args()
    root = os.path.expanduser(args.root)

    txt = open(args.ids).read().strip()
    ids = [x.strip() for x in txt.replace("\n", ",").split(",") if x.strip()]
    have = have_scenes(root)
    todo = [s for s in ids if s not in have]
    print(f"ids={len(ids)} have={len(have)} todo={len(todo)}", flush=True)
    if args.stop_after:
        todo = todo[:args.stop_after]

    t0 = time.time()
    done = 0
    for sid in todo:
        if args.time_budget and (time.time() - t0) > args.time_budget:
            print("TIME BUDGET reached", flush=True)
            break
        t1 = time.time()
        ok = 0
        files = [f"scenes/{sid}.scene_instance.json",
                 f"semantics/scenes/{sid}.semantic_config.json",
                 f"stages/{sid}.glb",
                 f"stages/{sid}.stage_config.json"]
        for f in files:
            ok += 1 if fetch(f"{BASE}/{f}", os.path.join(root, f)) else 0
        si = json.load(open(os.path.join(root, f"scenes/{sid}.scene_instance.json"), encoding="utf-8"))
        names = sorted(set(o["template_name"] for o in si.get("object_instances", [])))
        rels = []
        for h in names:
            rs, _ = obj_rel_paths(h)
            rels.extend(rs)

        def one(rel):
            return fetch(f"{BASE}/{rel}", os.path.join(root, rel))

        with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
            for r in ex.map(one, rels):
                ok += 1 if r else 0
        done += 1
        print(f"  [{time.time()-t0:6.0f}s] {sid}: files ok={ok}/{4+len(rels)} "
              f"({time.time()-t1:.0f}s) inst={len(si['object_instances'])}", flush=True)
    print(f"DONE new_scenes={done} total_files_ok=OK root={root}", flush=True)


if __name__ == "__main__":
    main()
