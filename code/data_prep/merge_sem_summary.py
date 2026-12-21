#!/usr/bin/env python3
"""Recompute hssd_semantics_summary.json from all hssd_objects_*.csv files.

Usage: merge_sem_summary.py [--root ~/habitat-data] [--outdir .../hssd_sem_out]
"""
import argparse
import csv
import json
import os
from collections import Counter


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=os.path.expanduser("~/habitat-data"))
    ap.add_argument("--outdir", default=None)
    a = ap.parse_args()
    out = a.outdir or os.path.join(a.root, "hssd_sem_out")

    scenes = []
    total_inst = 0
    method_all = Counter()
    for fn in sorted(os.listdir(out)):
        if not (fn.startswith("hssd_objects_") and fn.endswith(".csv")):
            continue
        sid = fn[len("hssd_objects_") : -len(".csv")]
        rows = list(csv.DictReader(open(os.path.join(out, fn))))
        if not rows:
            continue
        cats = Counter(r["cat"] for r in rows)
        regions = {r["region_id"] for r in rows}
        meth = Counter(r["region_method"] for r in rows)
        method_all.update(meth)
        n_unknown = sum(1 for r in rows if r["cat"] in ("", "unknown", "Unknown"))
        n_no_reg = sum(1 for r in rows if r["region_id"] in ("", "-1", "None"))
        scenes.append(
            {
                "scene": sid,
                "n_instances": len(rows),
                "n_regions": len(regions),
                "n_unknown_cat": n_unknown,
                "n_no_region": n_no_reg,
                "region_of_point": len(rows),
                "region_method": dict(meth),
                "top_cats": cats.most_common(8),
                "n_unique_cats": len(cats),
            }
        )
        total_inst += len(rows)

    summ = {
        "scenes": scenes,
        "total_scenes": len(scenes),
        "total_instances": total_inst,
        "region_method_total": dict(method_all),
    }
    p = os.path.join(out, "hssd_semantics_summary.json")
    with open(p, "w") as f:
        json.dump(summ, f, ensure_ascii=False, indent=1)
    print("SUMMARY scenes=%d instances=%d poly=%d nearest=%d" % (
        len(scenes), total_inst, method_all.get("poly", 0), method_all.get("nearest", 0)))
    for s in scenes:
        print("  %-24s inst=%-4d regions=%-3d poly=%-4d nearest=%-4d unk=%d" % (
            s["scene"], s["n_instances"], s["n_regions"],
            s["region_method"].get("poly", 0), s["region_method"].get("nearest", 0),
            s["n_unknown_cat"]))


if __name__ == "__main__":
    main()
