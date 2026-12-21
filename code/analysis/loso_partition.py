# -*- coding: utf-8 -*-
"""分区 LOSO（leave-one-scene-out）：25 个 HSSD-hab 场景留一。

口径说明（诚实版）：
  1. 分区链 `part_ours` 里没有任何"跨场景训练出来的参数"——sigma_s 是
     V2U4Real 上标定的 vdv 全局常数 0.3031，所有场景共用。因此
     "留一场景重标定 sigma_s" 这一操作在结构上不改变链的行ために，
     严格的分区 LOSO 在本链上退化为两件可测的事：
       (a) 每场景 20 seeds 的 ARI 分布（场景内 seed 方差 = 稳定性）；
       (b) 留一场景预测：用其余 24 场景的 ARI 均值去预测被留出场景的
           ARI（绝对偏差 = 场景泛化误差）。
  2. 另给 sigma_s 的三点敏感性（0.9x / 1.0x / 1.1x）作为"噪声尺度扰动"对照。
  3. 并给出 V2U4Real sigma 标定 LOSO（见 _loso_sigma_report.json）作对照，
     区分两件事：sigma 标定 LOSO != 分区 LOSO。
输出：_loso_partition_report.json
"""
import csv
import json
import os
import statistics as st
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "s2_campaign"))
import partition_pipeline as pp
import run_campaign as rc

OUT = os.path.join(HERE, "_loso_partition_report.json")
SEEDS = 20
SIGMA_GLOBAL = pp.DEFAULT_SIGMA_S          # 0.3031


def run_scene(sid, sigma_s):
    objs = pp.load_scene(sid)
    gr = pp.make_grid(objs)
    gt = pp.gt_cells(objs, gr)
    narrow = rc.narrow_pairs(sid)
    aris = []
    for sd in range(SEEDS):
        r = rc.eval_method("ours", objs, gr, gt, narrow,
                           np.random.default_rng(1000 + sd),
                           seed_sigma=sigma_s)
        aris.append(r.get("ari") if r else None)
    return aris


def main():
    sids = rc.all_sids()
    print("scenes:", len(sids), flush=True)

    sm = json.load(open(os.path.join(HERE, "sigma_calib_out",
                                     "sigma_model.json"), encoding="utf-8"))
    sig_full = round(sm["global_stats"]["sigma"], 4)
    print("sigma global (full) =", sig_full, flush=True)

    cal_rows = list(csv.DictReader(open(os.path.join(HERE, "sigma_calib_train.csv"),
                                        encoding="utf-8", errors="replace")))
    g = {}
    for r in cal_rows:
        try:
            h = float(r["hit"]); m = float(r["miss"])
        except Exception:
            continue
        if h + m <= 0:
            continue
        g.setdefault(r["scene"], []).append(h / (h + m))

    print("running 25 scenes x %d seeds ..." % SEEDS, flush=True)
    full_aris = {}
    for sid in sids:
        full_aris[sid] = run_scene(sid, SIGMA_GLOBAL)

    sids_sorted = sorted(sids)
    per = {}
    for sid in sids_sorted:
        a = [x for x in full_aris[sid] if x is not None]
        per[sid] = {
            "n_ari": len(a),
            "ari_mean": round(st.mean(a), 4) if a else None,
            "ari_std": round(st.pstdev(a), 4) if a else None,
            "sigma_s": SIGMA_GLOBAL,
        }

    allm = [v["ari_mean"] for v in per.values() if v["ari_mean"] is not None]
    overall = round(st.mean(allm), 4)
    sd_scenes = round(st.pstdev(allm), 4)

    # (b) leave-one-scene prediction
    pred = {}
    for sid in sids_sorted:
        others = [per[t]["ari_mean"] for t in sids_sorted
                  if t != sid and per[t]["ari_mean"] is not None]
        a = per[sid]["ari_mean"]
        if not others or a is None:
            continue
        loo = st.mean(others)
        pred[sid] = {"ari_mean": a, "loo_pred": round(loo, 4),
                     "abs_dev": round(abs(a - loo), 4)}
    loo_mae = round(st.mean([v["abs_dev"] for v in pred.values()]), 4) if pred else None
    loo_max = round(max([v["abs_dev"] for v in pred.values()]), 4) if pred else None

    # sigma_s sensitivity (0.9x / 1.0x / 1.1x)
    sens = {}
    for mult in (0.9, 1.0, 1.1):
        s = round(SIGMA_GLOBAL * mult, 4)
        m = []
        for sid in sids_sorted:
            a = [x for x in run_scene(sid, s) if x is not None]
            if a:
                m.append(st.mean(a))
        sens[str(s)] = round(st.mean(m), 4)

    # V2U4Real sigma-calib LOSO (对照，来自 _loso_sigma_report.json)
    loso_sig = None
    p = os.path.join(HERE, "_loso_sigma_report.json")
    if os.path.exists(p):
        ls = json.load(open(p, encoding="utf-8"))
        loso_sig = {k: ls[k] for k in
                    ("n_rows", "n_scenes", "global_hit_mean",
                     "global_hit_std", "loo_mae", "loo_max_abs_dev")}
        loso_sig["note"] = "V2U4Real sigma-calibration LOSO (different from partition LOSO)"

    rep = {
        "seeds": SEEDS,
        "n_scenes": len(sids_sorted),
        "sigma_global": SIGMA_GLOBAL,
        "sigma_from_calib_full": sig_full,
        "loso_mode": "leave-one-scene-out on HSSD-hab (25 scenes); the partition "
                     "chain has no cross-scene trained parameter, so LOSO reduces "
                     "to (a) per-scene 20-seed ARI spread and (b) leave-one-scene "
                     "prediction of scene-mean ARI",
        "per_scene": per,
        "overall_ari_mean": overall,
        "between_scene_sd": sd_scenes,
        "loo_prediction": {"loo_mae": loo_mae, "loo_max_abs_dev": loo_max,
                           "n": len(pred)},
        "loo_prediction_per_scene": pred,
        "sigma_sensitivity": sens,
        "sigma_calib_loso_ref": loso_sig,
    }
    json.dump(rep, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("overall ARI mean=%.4f  between-scene sd=%.4f" % (overall, sd_scenes))
    print("LOO pred MAE=%s  max|dev|=%s" % (loo_mae, loo_max))
    print("sigma_s sens:", sens)
    print("->", OUT)


if __name__ == "__main__":
    main()
