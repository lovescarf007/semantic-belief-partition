# -*- coding: utf-8 -*-
"""measure_bottleneck.py — P0-2 of the S2 campaign design book (v2).

Measure a geometric bottleneck proxy for every pair of *spatially adjacent*
HSSD regions:

    w(A, B) = min distance between boundary of poly(A) and poly(B) in 2-D,
              *only* if A and B share a vertical extent (same floor).

Fixes over v1: v1 ignored floor_height, so upstairs regions whose 2-D
projection coincides with a downstairs region produced gap=0 (135 pairs).
Here A and B are compared only when their vertical bands [floor, floor+ext]
overlap by at least 1.5 m (a ceiling/floor is ~2.5-3 m: no overlap means
different storeys, not an opening).

Tiers (aligned with Fig.7 narrow/mid/wide discrete levels):
  narrow  : gap < 1.0 m
  mid     : 1.0 <= gap < 2.0 m
  wide    : gap >= 2.0 m

Outputs: bottleneck_table.csv, bottleneck_summary.json (same dir)
Run: conda activate hab && python measure_bottleneck.py
"""
import csv, glob, json, os
from collections import defaultdict

import numpy as np

SCENES_DIR = os.path.expanduser("~/habitat-data/hssd-hab/semantics/scenes")
OUT = os.path.dirname(os.path.abspath(__file__))
MIN_VERT_OVERLAP = 1.5  # metres; below this the two regions are on different storeys


def load_poly(ann):
    pts = []
    for p in ann["poly_loop"]:
        if isinstance(p, (list, tuple)) and len(p) >= 3:
            pts.append((float(p[0]), float(p[2])))
    return pts


def vert_band(ann):
    """[floor, floor+ext] vertical band of a region."""
    f = float(ann.get("floor_height", 0.0))
    h = float(ann.get("extrusion_height", 2.8))
    return f, f + h


def seg_dist(p, a, b):
    ax, ay = a; bx, by = b; px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    cx, cy = ax + t * dx, ay + t * dy
    return ((px - cx) ** 2 + (py - cy) ** 2) ** 0.5


def poly_gap(A, B):
    best = float("inf")
    na, nb = len(A), len(B)
    for i in range(na):
        a1, a2 = A[i], A[(i + 1) % na]
        for j in range(nb):
            b1, b2 = B[j], B[(j + 1) % nb]
            d = min(seg_dist(a1, b1, b2), seg_dist(a2, b1, b2),
                    seg_dist(b1, a1, a2), seg_dist(b2, a1, a2))
            if d < best:
                best = d
                if best == 0.0:
                    return 0.0
    return best


def tier_of(g):
    if g < 1.0: return "narrow"
    if g < 2.0: return "mid"
    return "wide"


def main():
    files = sorted(glob.glob(os.path.join(SCENES_DIR, "*.semantic_config.json")))
    print("semantic_config files:", len(files))
    rows = []
    stats = {"tiers": defaultdict(int), "gaps": [], "per_scene": {},
             "n_skipped_diff_storey": 0, "n_pairs_same_storey": 0}
    for f in files:
        sid = os.path.basename(f).replace(".semantic_config.json", "")
        d = json.load(open(f, encoding="utf-8"))
        ann = d.get("region_annotations", [])
        polys, bands = [], []
        for a in ann:
            pts = load_poly(a)
            if pts:
                polys.append(pts)
                bands.append(vert_band(a))
        n = len(polys)
        gaps = []
        for i in range(n):
            for j in range(i + 1, n):
                # same-storey test
                lo = max(bands[i][0], bands[j][0])
                hi = min(bands[i][1], bands[j][1])
                if (hi - lo) < MIN_VERT_OVERLAP:
                    stats["n_skipped_diff_storey"] += 1
                    continue
                stats["n_pairs_same_storey"] += 1
                g = poly_gap(polys[i], polys[j])
                t = tier_of(g)
                gaps.append(g)
                stats["tiers"][t] += 1
                rows.append(dict(sid=sid, region_a=i, region_b=j,
                                 gap_m=round(g, 4), tier=t))
        if gaps:
            stats["gaps"].extend(gaps)
            stats["per_scene"][sid] = dict(
                n_regions=n, n_pairs=len(gaps),
                gap_min=round(min(gaps), 4),
                gap_p50=round(float(np.median(gaps)), 4),
                gap_max=round(max(gaps), 4))

    with open(os.path.join(OUT, "bottleneck_table.csv"), "w", newline="", encoding="utf-8") as fp:
        w = csv.DictWriter(fp, fieldnames=["sid", "region_a", "region_b", "gap_m", "tier"])
        w.writeheader(); w.writerows(rows)

    g = np.array(stats["gaps"]) if stats["gaps"] else np.array([])
    total = len(rows)
    summ = dict(
        n_pairs_same_storey=stats["n_pairs_same_storey"],
        n_skipped_diff_storey=stats["n_skipped_diff_storey"],
        tiers={k: int(v) for k, v in stats["tiers"].items()},
        tier_pct={k: round(100.0 * v / max(1, total), 2) for k, v in stats["tiers"].items()},
        gap_percentiles={q: round(float(np.percentile(g, p)), 4)
                         for q, p in zip(("p05", "p25", "p50", "p75", "95"), (5, 25, 50, 75, 95))} if g.size else {},
        gap_min=round(float(g.min()), 4) if g.size else None,
        gap_max=round(float(g.max()), 4) if g.size else None,
        gap_mean=round(float(g.mean()), 4) if g.size else None,
        per_scene=stats["per_scene"],
    )
    json.dump(summ, open(os.path.join(OUT, "bottleneck_summary.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("same-storey pairs:", total, "| skipped diff-storey:", stats["n_skipped_diff_storey"])
    print("tiers:", summ["tiers"], "| pct:", summ["tier_pct"])
    print("gap percentiles:", summ["gap_percentiles"])
    print("WROTE bottleneck_table.csv + bottleneck_summary.json")


if __name__ == "__main__":
    main()
