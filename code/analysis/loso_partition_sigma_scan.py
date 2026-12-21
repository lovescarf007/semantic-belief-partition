# -*- coding: utf-8 -*-
"""σ_s 量级扫描：证明分区链对 σ_s 量级选择不敏感（分区 LOSO 的补充对照）。

取 σ_s ∈ {0.05, 0.15, 0.3031, 0.60}（含论文用的 mid=0.3031 与 Table VII 的
low/high 档 0.15/0.60），每场景 20 seeds，报告 25 场景的 ARI 均值。
"""
import json
import os
import statistics as st
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "s2_campaign"))
import partition_pipeline as pp
import run_campaign as rc

SEEDS = 20
SIGMAS = [0.05, 0.15, 0.3031, 0.60]
OUT = os.path.join(HERE, "_loso_partition_sigma_scan.json")


def run_scene(sid, sigma_s):
    objs = pp.load_scene(sid)
    gr = pp.make_grid(objs)
    gt = pp.gt_cells(objs, gr)
    narrow = rc.narrow_pairs(sid)
    a = []
    for sd in range(SEEDS):
        r = rc.eval_method("ours", objs, gr, gt, narrow,
                           np.random.default_rng(1000 + sd), seed_sigma=sigma_s)
        a.append(r.get("ari") if r else None)
    a = [x for x in a if x is not None]
    return round(st.mean(a), 4) if a else None


def main():
    sids = rc.all_sids()
    out = {}
    for s in SIGMAS:
        per = {sid: run_scene(sid, s) for sid in sids}
        ms = [v for v in per.values() if v is not None]
        out[str(s)] = {"overall": round(st.mean(ms), 4) if ms else None,
                       "n": len(ms), "per_scene": per}
        print(s, "->", out[str(s)]["overall"], flush=True)
    json.dump(out, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("->", OUT)


if __name__ == "__main__":
    main()
