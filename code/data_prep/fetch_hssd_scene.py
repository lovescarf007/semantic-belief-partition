#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""fetch_hssd_scene.py — 按场景裁剪下载 HSSD-hab (hf-mirror, 只拉依赖)

路径规则 (已实测):
  40位hash           -> objects/<hash[0]>/<hash>.{glb,collider.glb,object_config.json}
  短名 (如 218-19)   -> objects/openings/<name>.*
  <base>_part_N      -> objects/decomposed/<base>/<name>.*
  场景本体           -> scenes/<id>.scene_instance.json
                        semantics/scenes/<id>.semantic_config.json
                        stages/<id>.glb + stages/<id>.stage_config.json
"""
import os, json, sys, time, argparse, urllib.request, concurrent.futures as cf

BASE = "https://hf-mirror.com/datasets/hssd/hssd-hab/resolve/main"


def _get(url, timeout=120, retry=4):
    for i in range(retry):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:
            if i == retry - 1:
                raise
            time.sleep(2 * (i + 1))


def fetch(url, dst, retry=4):
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return True
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    for i in range(retry):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(dst + ".part", "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            os.replace(dst + ".part", dst)
            return True
        except Exception:
            time.sleep(2 * (i + 1))
    print("FAIL", dst, flush=True)
    return False


def api_tree(path):
    d = _get(f"https://hf-mirror.com/api/datasets/hssd/hssd-hab/tree/main/{path}?recursive=false")
    return json.loads(d)


def obj_rel_paths(h):
    """template_name -> 该物体需要下载的相对路径列表 (不含前缀)"""
    if len(h) == 40:
        pre = h[0]
        d = f"objects/{pre}"
        return [f"{d}/{h}.glb", f"{d}/{h}.collider.glb", f"{d}/{h}.object_config.json"], None
    if "_part_" in h:
        base = h.split("_part_")[0]
        d = f"objects/decomposed/{base}"
        return [f"{d}/{h}.glb", f"{d}/{h}.object_config.json"], d
    # 短名 -> openings 目录
    d = "objects/openings"
    return [f"{d}/{h}.glb", f"{d}/{h}.object_config.json"], None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--scenes", default="", help="逗号分隔场景 id")
    ap.add_argument("--limit", type=int, default=1)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--list-only", action="store_true")
    ap.add_argument("--skip-objects", action="store_true")
    args = ap.parse_args()
    root = os.path.expanduser(args.root)

    if not args.scenes:
        ids = sorted(x["path"].split("/")[-1].replace(".scene_instance.json", "")
                     for x in api_tree("scenes") if x.get("type") == "file")
        print("available scenes:", len(ids), flush=True)
        scenes = ids[:args.limit]
    else:
        scenes = [s.strip() for s in args.scenes.split(",") if s.strip()]

    # 全局文件
    for f in ["hssd-hab.scene_dataset_config.json",
              "semantics/hssd-hab_semantic_lexicon.json"]:
        fetch(f"{BASE}/{f}", os.path.join(root, f))

    total = 0
    for sid in scenes:
        print(f"=== scene {sid} ===", flush=True)
        for f in [f"scenes/{sid}.scene_instance.json",
                  f"semantics/scenes/{sid}.semantic_config.json",
                  f"stages/{sid}.glb",
                  f"stages/{sid}.stage_config.json"]:
            if fetch(f"{BASE}/{f}", os.path.join(root, f)):
                total += 1
        si = json.load(open(os.path.join(root, f"scenes/{sid}.scene_instance.json"), encoding="utf-8"))
        names = sorted(set(o["template_name"] for o in si.get("object_instances", [])))
        print(f"   templates: {len(names)}", flush=True)
        if args.list_only or args.skip_objects:
            continue

        # decomposed 目录需要 API 拿完整 part 列表
        dec_need = set()
        rels = []
        for h in names:
            rs, decdir = obj_rel_paths(h)
            rels.extend(rs)
            if decdir:
                dec_need.add(decdir)
        # 对每个 decomposed base 目录，只需拿对应的 part 文件：由 h 已知
        # 但某些名字不带 _part_ 却可能引用 decomposed? 规则已覆盖
        print(f"   objects to fetch: {len(rels)}", flush=True)

        def one(rel):
            return fetch(f"{BASE}/{rel}", os.path.join(root, rel))

        ok = 0
        with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
            for r in ex.map(one, rels):
                ok += 1 if r else 0
        total += ok
        print(f"   done {sid}: ok={ok}/{len(rels)}", flush=True)

    print("TOTAL fetched:", total, "->", root)


if __name__ == "__main__":
    main()
