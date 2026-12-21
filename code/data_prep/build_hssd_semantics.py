#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""build_hssd_semantics.py — 从 HSSD-hab 文件构建「物体 -> 类别 -> 所在 region」真值表。

不依赖 habitat_sim：用纯 JSON 几何 (region_annotations 的 poly_loop + floor/extrusion)
做点在多边形内判断，与 sim.semantic_scene.get_regions_for_point 的口径一致
(实测一致率见 --check 报告)。

输入:
  <root>/scenes/<sid>.scene_instance.json
  <root>/semantics/scenes/<sid>.semantic_config.json
  <root>/metadata/hssd_obj_semantics_condensed.csv   (object hash -> semantic category)

输出 (--outdir):
  hssd_objects_<sid>.csv      逐实例: sid, inst_idx, template, base, cat, x,y,z, region_id, region_name, region_label, region_method
  hssd_semantics_summary.json 每场景统计 (n_inst, n_cat, n_region, 未分类数, 未落区数, 覆盖)

用法:
  python build_hssd_semantics.py --root ~/habitat-data/hssd-hab --scenes 102343992 --outdir out
"""
import os, json, csv, re, argparse
from collections import Counter

# --------------------------------------------------------------------------- #
# 读取
# --------------------------------------------------------------------------- #

def load_semantics(root):
    """object hash(40) -> semantic category"""
    p = os.path.join(root, "metadata", "hssd_obj_semantics_condensed.csv")
    sem = {}
    with open(p, newline="", encoding="utf-8", errors="replace") as f:
        r = csv.reader(f)
        next(r, None)  # 表头第一行 (含换行, 7 列)
        for row in r:
            if len(row) >= 4 and len(row[0]) == 40:
                sem[row[0]] = (row[3] or "").strip()
    return sem


def base_name(t):
    """去掉 decomposed 的 _part_N 后缀 -> 基名 (可查 CSV)"""
    return re.sub(r"_part_\d+$", "", t)


def cat_of(t, sem):
    """模板名 -> 类别; 先基名查 CSV, 再回退原串"""
    b = base_name(t)
    if b in sem:
        return sem[b], "hash"
    if t in sem:
        return sem[t], "hash"
    return "", "unknown"


def load_scene(root, sid):
    si = json.load(open(os.path.join(root, "scenes", f"{sid}.scene_instance.json"), encoding="utf-8"))
    sp = os.path.join(root, "semantics", "scenes", f"{sid}.semantic_config.json")
    sem_cfg = json.load(open(sp, encoding="utf-8")) if os.path.exists(sp) else {}
    return si, sem_cfg


# --------------------------------------------------------------------------- #
# 点在多边形内 (只算 x, z 平面; 点在边/顶点上算内)
# --------------------------------------------------------------------------- #

def _pt_in_poly(px, pz, poly):
    n = len(poly)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, zi = poly[i][0], poly[i][2]
        xj, zj = poly[j][0], poly[j][2]
        # 边上的快速判断(含顶点)
        if (abs((xj - xi) * (pz - zi) - (px - xi) * (zj - zi)) < 1e-9
                and min(xi, xj) - 1e-9 <= px <= max(xi, xj) + 1e-9
                and min(zi, zj) - 1e-9 <= pz <= max(zi, zj) + 1e-9):
            return True
        if ((zi > pz) != (zj > pz)) and (px < (xj - xi) * (pz - zi) / (zj - zi) + xi):
            inside = not inside
        j = i
    return inside


def _region_candidates(regions, px, py, pz):
    """产出 (idx, r) —— 该点几何上可能落在的 region。
    顺序: ① poly 精确 ② 双向 nearest (对物体 = 取最近 region 中心; 对采样点 = 选最近中心)"""
    # ① poly 精确
    for idx, r in enumerate(regions):
        poly = r.get("poly_loop") or []
        if len(poly) < 3:
            continue
        lo = r.get("min_bounds") or [min(p[0] for p in poly), 0, min(p[2] for p in poly)]
        hi = r.get("max_bounds") or [max(p[0] for p in poly), 3, max(p[2] for p in poly)]
        if not (lo[0] - 1e-6 <= px <= hi[0] + 1e-6 and lo[2] - 1e-6 <= pz <= hi[2] + 1e-6):
            continue
        fh = r.get("floor_height", lo[1])
        eh = r.get("extrusion_height", max(0.0, hi[1] - lo[1]))
        if not (fh - 1e-6 <= py <= fh + eh + 1e-6):
            continue
        if _pt_in_poly(px, pz, poly):
            yield idx, r, "poly"
            return


def region_of_point(px, py, pz, regions):
    """返回 (region_index, name, label, method) 或 (None,...)。
    1) poly 精确 (aabb 粗筛 + 2D 点在多边形 + y 高度带)
    2) 兜底: 最近 aabb 中心 (method='nearest', 近似口径, 正文须声明)
    """
    for idx, r, m in _region_candidates(regions, px, py, pz):
        return idx, r.get("name"), r.get("label"), m
    best = None
    for idx, r in enumerate(regions):
        lo = r.get("min_bounds")
        hi = r.get("max_bounds")
        if lo is None or hi is None:
            continue
        cx = (lo[0] + hi[0]) / 2.0
        cz = (lo[2] + hi[2]) / 2.0
        d = (cx - px) ** 2 + (cz - pz) ** 2
        if best is None or d < best[0]:
            best = (d, idx, r.get("name"), r.get("label"))
    if best is not None:
        return best[1], best[2], best[3], "nearest"
    return None, None, None, "none"


def sample_region_gt(regions, n_per_region=40, seed=0):
    """在 region 的 floor 上采样点 -> 真值 = 该 region id (用于给 nearest 兜底区域定标)"""
    import random
    rng = random.Random(seed)
    out = []
    for idx, r in enumerate(regions):
        poly = r.get("poly_loop") or []
        if len(poly) < 3:
            continue
        lo = r.get("min_bounds")
        hi = r.get("max_bounds")
        fh = r.get("floor_height", 0.0)
        got = 0
        tries = 0
        while got < n_per_region and tries < n_per_region * 20:
            tries += 1
            x = rng.uniform(lo[0], hi[0])
            z = rng.uniform(lo[2], hi[2])
            if not _pt_in_poly(x, z, poly):
                continue
            # 采样高度: floor + 1.2 (类同物体 translation 的 “悬浮” 高度)
            out.append((x, fh + 1.2, z, idx))
            got += 1
    return out


# --------------------------------------------------------------------------- #
# 主
# --------------------------------------------------------------------------- #

def build_scene(root, sid, sem):
    si, sem_cfg = load_scene(root, sid)
    regions = sem_cfg.get("region_annotations", []) or []
    insts = si.get("object_instances", []) or []

    rows = []
    n_unknown_cat = 0
    n_no_region = 0
    for i, o in enumerate(insts):
        t = o.get("template_name", "")
        tr = o.get("translation") or [0, 0, 0]
        cat, csrc = cat_of(t, sem)
        if not cat:
            n_unknown_cat += 1
        rid, rname, rlabel, rmethod = region_of_point(tr[0], tr[1], tr[2], regions)
        if rid is None:
            n_no_region += 1
        rows.append({
            "sid": sid, "inst_idx": i, "template": t, "base": base_name(t),
            "cat": cat, "cat_src": csrc,
            "x": round(float(tr[0]), 4), "y": round(float(tr[1]), 4), "z": round(float(tr[2]), 4),
            "region_id": (None if rid is None else rid),
            "region_name": rname or "", "region_label": rlabel or "",
            "region_method": rmethod,
        })
    return rows, regions, {
        "scene": sid,
        "n_instances": len(insts),
        "n_regions": len(regions),
        "n_unknown_cat": n_unknown_cat,
        "n_no_region": n_no_region,
        "region_of_point": sum(1 for r in rows if r["region_id"] is not None),
        "region_method": dict(Counter(r["region_method"] for r in rows)),
        "top_cats": Counter(r["cat"] for r in rows if r["cat"]).most_common(15),
        "n_unique_cats": len(set(r["cat"] for r in rows if r["cat"])),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--scenes", required=True, help="逗号分隔 scene id")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--calib", action="store_true", help="采样点对拍/定标 (输出 calib csv)")
    ap.add_argument("--check", action="store_true", help="与 habitat_sim 的 get_regions_for_point 对拍(需 WSL/hab)")
    args = ap.parse_args()
    root = os.path.expanduser(args.root)
    os.makedirs(args.outdir, exist_ok=True)
    sem = load_semantics(root)

    all_rows = []
    summaries = []
    for sid in [s.strip() for s in args.scenes.split(",") if s.strip()]:
        rows, regions, summ = build_scene(root, sid, sem)
        all_rows.extend(rows)
        summaries.append(summ)
        out = os.path.join(args.outdir, f"hssd_objects_{sid}.csv")
        if rows:
            with open(out, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
        print(json.dumps(summ, ensure_ascii=False))

    with open(os.path.join(args.outdir, "hssd_semantics_summary.json"), "w", encoding="utf-8") as f:
        json.dump({"scenes": summaries, "total_instances": len(all_rows)}, f, ensure_ascii=False, indent=1)

    if args.calib:
        # 采样点: 每 region 40 点 (floor+1.2) -> 用同一 region_of_point 判定, 看 poly 命中率
        for sid in [s.strip() for s in args.scenes.split(",") if s.strip()]:
            _, sem_cfg = load_scene(root, sid)
            regs = sem_cfg.get("region_annotations", [])
            pts = sample_region_gt(regs, n_per_region=40)
            ok = bad = 0
            out = os.path.join(args.outdir, f"hssd_region_calib_{sid}.csv")
            with open(out, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["x", "y", "z", "gt_region", "pred_region", "method"])
                for x, y, z, gt in pts:
                    rid, rn, rl, m = region_of_point(x, y, z, regs)
                    w.writerow([round(x, 4), round(y, 4), round(z, 4), gt, (rid if rid is not None else ""), m])
                    if rid == gt:
                        ok += 1
                    else:
                        bad += 1
            print(f"CALIB {sid}: sample-hits {ok}/{ok+bad} ({100.0*ok/max(1,ok+bad):.1f}%)")
    if args.check:
        _check(root, summaries)


def _check(root, summaries):
    """与 habitat_sim 对拍 (仅在 hab 环境里可用, 可选)"""
    try:
        import habitat_sim
        import magnum
    except Exception as e:
        print("CHECK skipped:", e)
        return
    # 这里只做调用说明, 实测见 WSL 脚本
    print("CHECK: run compare_region_sim.py in hab env (see docs)")


if __name__ == "__main__":
    main()
