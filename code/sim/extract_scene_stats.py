#!/usr/bin/env python3
"""Build scene table (scene id, instance count, region count, region labels,
calib hit rate) from hssd_sem_out for the S2 campaign design doc.

Inputs (all produced 2026-12-15):
  hssd_sem_out/hssd_objects_<sid>.csv   (25 files)
  hssd_sem_out/hssd_region_calib_<sid>.csv (25 files)

Output: scene_table.csv + scene_table.md in the same directory.
"""
import csv
import glob
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
SEM = os.path.join(os.path.dirname(HERE), "hssd_sem_out")


def load(sid):
    obj = list(csv.DictReader(open(os.path.join(SEM, "hssd_objects_%s.csv" % sid), encoding="utf-8")))
    calib = list(csv.DictReader(open(os.path.join(SEM, "hssd_region_calib_%s.csv" % sid), encoding="utf-8")))
    return obj, calib


def main():
    sids = sorted(
        os.path.basename(p)[len("hssd_objects_") : -len(".csv")]
        for p in glob.glob(os.path.join(SEM, "hssd_objects_*.csv"))
    )
    rows = []
    for sid in sids:
        obj, calib = load(sid)
        regions = sorted({r["region_label"] for r in obj if r["region_label"]})
        method = {}
        for r in obj:
            method[r["region_method"]] = method.get(r["region_method"], 0) + 1
        hit = sum(1 for c in calib if c["gt_region"] == c["pred_region"])
        rows.append(
            {
                "sid": sid,
                "n_inst": len(obj),
                "n_regions": len({r["region_id"] for r in obj}),
                "n_labels": len(regions),
                "regions": ";".join(regions),
                "poly": method.get("poly", 0),
                "nearest": method.get("nearest", 0),
                "calib": "%d/%d" % (hit, len(calib)),
                "calib_pct": round(100.0 * hit / max(1, len(calib)), 1),
            }
        )

    with open(os.path.join(HERE, "scene_table.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    with open(os.path.join(HERE, "scene_table.md"), "w", encoding="utf-8") as f:
        f.write("# HSSD 25 场景 · 场景表（S2 战役设计书 · 场景设计附表）\n\n")
        f.write("> 由 `hssd_sem_out/` 的 25 个 objects/calib CSV 汇总。`n_inst`=object_instances 条数；"
                "`n_regions`=该场景内被物体命中的 region_id 数；`n_labels`=region_label 去重数；"
                "`calib`=region poly 抽样命中率（每 region 40 点）。\n\n")
        f.write("| # | scene | n_inst | n_regions | n_labels | poly | nearest | calib | region labels |\n")
        f.write("|---|---|---|---|---|---|---|---|---|\n")
        for i, r in enumerate(rows, 1):
            f.write("| %d | `%s` | %d | %d | %d | %d | %d | %s (%.1f%%) | %s |\n" % (
                i, r["sid"], r["n_inst"], r["n_regions"], r["n_labels"], r["poly"], r["nearest"],
                r["calib"], r["calib_pct"], r["regions"]))
        tot = sum(r["n_inst"] for r in rows)
        f.write("\n**合计**：%d 场景 / %d 实例 / %d region_id / %d label 记录。\n" % (
            len(rows), tot, sum(r["n_regions"] for r in rows), sum(r["n_labels"] for r in rows)))
    print("wrote scene_table.csv/.md  scenes=%d inst=%d" % (len(rows), sum(r["n_inst"] for r in rows)))


if __name__ == "__main__":
    main()
