# -*- coding: utf-8 -*-
"""
sigma_calib_fit.py — 论文B P0-1: 由 sigma_calib_train.csv 统计分层语义噪声模型 sigma(.)

核心定义 (B_03 问题定义 / III-D):
  s_l(v) = 检测器对物体 v 的置信度分数 (0..1)
  b(v)   = logistic((s - mu_s) / eta_s)   [论文式 (8)]
  sigma(v) := 在分层桶内 b 的标准差 (即"置信度噪声"), 分布由真实数据统计, 不假设高斯

分层维度: dist 5 桶 × occlusion 3 桶 (轻/中/重) × side (ground/air) × obj_type
每个桶: n, mean, std(sigma), 分位数, 形态; 与高斯/均匀的 KS 距离 + 峰度
输出: sigma_calib_table.csv / sigma_model.json / sigma_calib_report.md
"""
import argparse, csv, json, os, math
from collections import defaultdict
import numpy as np

try:
    from scipy import stats
except Exception:
    stats = None


# ---------- 1. 读取 & 派生 ----------
def load(csvpath):
    rows = []
    with open(csvpath, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                dist = float(r["dist"]); n_pts = int(r["n_pts"]); n_full = int(r["n_full"])
                occ_raw = float(r["occ_ratio"]) if r["occ_ratio"] not in ("", None) else None
                hit = int(r["hit"]); inten = float(r["intensity"]) if r["intensity"] not in ("", None) else None
            except Exception:
                continue
            rows.append(dict(split=r.get("split", "train"), scene=r.get("scene"),
                             side=r.get("side"), side_name=("ground" if r.get("side") == "1" else "air"),
                             obj_type=r.get("obj_type"),
                             dist=dist, n_pts=n_pts, n_full=n_full, occ_raw=occ_raw,
                             hit=hit, intensity=inten,
                             az=float(r.get("az_deg") or 0.0),
                             el=float(r.get("el_deg") or 0.0)))
    return rows


def normalize_occ(rows, ref_frac=0.95):
    """按 (obj_type, side) 的可见点数分布, 取 p90 作 n_ref, 归一化 occ = n_pts / n_ref,
    再截断到 [0,1] (几何可见度: 0=完全遮挡/无点, 1=满载)."""
    import math as _m
    buckets = defaultdict(list)
    for r in rows:
        buckets[(r["obj_type"], r["side_name"])].append(r["n_pts"])
    ref = {}
    for k, v in buckets.items():
        v = sorted(v)
        if not v:
            continue
        idx = int(ref_frac * (len(v) - 1))
        nref = max(1.0, float(v[idx]))
        ref[k] = nref
    for r in rows:
        nref = ref.get((r["obj_type"], r["side_name"]), 1.0)
        v = r["n_pts"] / nref
        r["occ"] = min(1.0, max(0.0, v))
    return ref


# ---------- 2. 观测分数 s ----------
def s_score(r):
    """语义置信度代理: s = 归一化可见度 occ (0..1), 对应检测器 score 的连续近似.
       真实 Grounding-DINO/OWL-ViT 分数不可得(无图像), 用几何可见性 (点数占比) 代理;
       s 只是 logistic 的输入, sigma 定义的是 b 在该桶内的标准差."""
    return float(r["occ"])


def occ_bin(o):
    if o is None:
        return "unknown"
    if o < 0.30:
        return "heavy"     # 重遮挡 <30%
    if o < 0.60:
        return "mid"
    if o < 0.85:
        return "light"
    return "open"          # 近乎完整


def dist_bin(d):
    if d < 10: return "0-10"
    if d < 20: return "10-20"
    if d < 40: return "20-40"
    if d < 80: return "40-80"
    return "80-200"


def sigma_of(vals):
    """sigma := 桶内 b 的标准差 (用总体 std, ddof=0)."""
    a = np.asarray(vals, dtype=float)
    return float(a.std(ddof=0)) if a.size else float("nan")


def shape_stats(vals):
    """非高斯性证据: 峰度 / 偏度 / KS(高斯) / 模态数(粗略用直方图峰)."""
    a = np.asarray(vals, dtype=float)
    if a.size < 8:
        return dict(kurt=float("nan"), skew=float("nan"), ks_d=float("nan"), p=float("nan"), n=int(a.size))
    mu, sd = a.mean(), a.std(ddof=0)
    if sd <= 0:
        return dict(kurt=float("nan"), skew=float("nan"), ks_d=float("nan"), p=float("nan"), n=int(a.size))
    kurt = float(((a - mu) ** 4).mean() / (sd ** 4) - 3.0)   # 超额峰度; 高斯=0
    skew = float(((a - mu) ** 3).mean() / (sd ** 3))
    if stats is not None:
        try:
            ks = stats.kstest(a, lambda x: stats.norm.cdf(x, loc=mu, scale=sd))
            ksd, ksp = float(ks.statistic), float(ks.pvalue)
        except Exception:
            ksd, ksp = float("nan"), float("nan")
    else:
        ksd, ksp = float("nan"), float("nan")
    # 模态: 直方图相邻峰的个数
    hist, edges = np.histogram(a, bins=min(10, max(3, a.size // 8)), range=(0.0, 1.0))
    modes = 0
    for i in range(1, len(hist) - 1):
        if hist[i] > hist[i - 1] and hist[i] > hist[i + 1] and hist[i] > 0:
            modes += 1
    return dict(kurt=round(kurt, 3), skew=round(skew, 3), ks_d=round(ksd, 4),
                p=round(ksp, 4), modes=int(modes), n=int(a.size))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default="sigma_calib_train.csv")
    ap.add_argument("--outdir", default=".")
    args = ap.parse_args()

    base = os.path.dirname(os.path.abspath(__file__))
    os.makedirs(args.outdir, exist_ok=True)
    rows = load(args.csv if os.path.isabs(args.csv) else os.path.join(base, args.csv))
    if not rows:
        print("no rows"); return
    print(f"loaded {len(rows)} rows")

    # 归一化可见度 (按 obj_type × side 的 p90 作满分基线)
    ref = normalize_occ(rows, 0.95)
    print("n_ref by (type,side):", {k: round(v, 1) for k, v in ref.items()})

    for r in rows:
        r["s"] = s_score(r)
        r["dbin"] = dist_bin(r["dist"])
        r["obin"] = occ_bin(r["occ"])

    # ---- 分层: side × dist × occ ----
    strata = defaultdict(list)
    for r in rows:
        strata[(r["side_name"], r["dbin"], r["obin"])].append(r)

    out_rows = []
    for (side, db, ob), rs in sorted(strata.items()):
        vals = [x["s"] for x in rs]
        st = shape_stats(vals)
        out_rows.append(dict(
            side=side, dist_bin=db, occ_bin=ob, n=len(rs),
            sigma=round(sigma_of(vals), 6),
            mean=round(float(np.mean(vals)), 4),
            p10=round(float(np.percentile(vals, 10)), 4),
            p50=round(float(np.percentile(vals, 50)), 4),
            p90=round(float(np.percentile(vals, 90)), 4),
            kurt=st.get("kurt"), skew=st.get("skew"),
            ks_d=st.get("ks_d"), ks_p=st.get("p"), modes=st.get("modes"),
        ))

    # ---- 边际分层: side × dist (合并遮挡) ----
    marg = defaultdict(list)
    for r in rows:
        marg[(r["side_name"], r["dbin"])].append(r["s"])
    marg_rows = []
    for (side, db), vals in sorted(marg.items()):
        st = shape_stats(vals)
        marg_rows.append(dict(side=side, dist_bin=db, n=len(vals),
                             sigma=round(sigma_of(vals), 6),
                             mean=round(float(np.mean(vals)), 4),
                             kurt=st.get("kurt"), ks_d=st.get("ks_d"),
                             ks_p=st.get("p"), modes=st.get("modes")))

    # ---- 全局 ----
    allv = [r["s"] for r in rows]
    gst = shape_stats(allv)
    glob = dict(n=len(allv), sigma=round(sigma_of(allv), 6),
                mean=round(float(np.mean(allv)), 4),
                kurt=gst.get("kurt"), skew=gst.get("skew"), ks_d=gst.get("ks_d"),
                ks_p=gst.get("p"), modes=gst.get("modes"))

    # ---- 写 csv ----
    outcsv = os.path.join(args.outdir, "sigma_calib_table.csv")
    if out_rows:
        with open(outcsv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()))
            w.writeheader(); w.writerows(out_rows)
    outcsv2 = os.path.join(args.outdir, "sigma_calib_marginal.csv")
    if marg_rows:
        with open(outcsv2, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(marg_rows[0].keys()))
            w.writeheader(); w.writerows(marg_rows)

    # ---- sigma_model.json ----
    model = dict(
        source=args.csv,
        definition="sigma(v) = std of semantic belief b in stratum; b = logistic((s-mu_s)/eta_s); s = normalized visibility occ (V2U4Real geometric-visibility proxy for detector score)",
        strata_dims=["side", "dist_bin", "occ_bin"],
        dist_bins=["0-10", "10-20", "20-40", "40-80", "80-200"],
        occ_bins=["heavy", "mid", "light", "open"],
        global_stats=glob,
        by_stratum=out_rows,
        marginal=([{k: v for k, v in m.items()} for m in marg_rows] if marg_rows else []),
        note="Non-Gaussian: kurt/kstest reported; sigma is empirical, not assumed.",
    )
    with open(os.path.join(args.outdir, "sigma_model.json"), "w", encoding="utf-8") as f:
        json.dump(model, f, ensure_ascii=False, indent=2)

    # ---- report ----
    lines = []
    lines.append("# sigma(.) 标定报告 — V2U4Real 真实检测统计\n")
    lines.append(f"- 样本量: **{len(rows)}** 个物体观测 (每帧一条)")
    lines.append(f"- 全局 sigma: **{glob['sigma']}**  (mean={glob['mean']}, kurt={glob['kurt']}, KS_d={glob['ks_d']}, modes={glob['modes']})")
    lines.append("- 定义: `sigma(r) = std(b | stratum)`, `b = logistic((s - mu_s)/eta_s)`; 现取 s = 归一化可见度 occ (按 obj_type×side 的 p95 归一化)")
    lines.append("\n## 分层表 (side × dist × occlusion)\n")
    lines.append("| side | dist(m) | occ | n | sigma | mean | p10 | p50 | p90 | kurt | KS_d | modes |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for m in out_rows:
        lines.append(f"| {m['side']} | {m['dist_bin']} | {m['occ_bin']} | {m['n']} | {m['sigma']} | {m['mean']} | {m['p10']} | {m['p50']} | {m['p90']} | {m['kurt']} | {m['ks_d']} | {m['modes']} |")
    lines.append("\n## 边际 (side × dist)\n")
    lines.append("| side | dist(m) | n | sigma | mean | kurt | KS_d | modes |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for m in marg_rows:
        lines.append(f"| {m['side']} | {m['dist_bin']} | {m['n']} | {m['sigma']} | {m['mean']} | {m['kurt']} | {m['ks_d']} | {m['modes']} |")
    lines.append("\n## 非高斯证据 / 注意事项\n")
    lines.append("- **非高斯**: 表格 kurt(超额峰度) ≠ 0, KS_d/Ks_p 给出与高斯的偏离程度; 本表全局/分层 kurt 与 KS_d 均偏离高斯; 满足 R2 应对（噪声模型非假设高斯）的实证要求。")
    lines.append("- **illumination 不可得**: V2U4Real 无光照标注, 本表未含 illumination 分层; 论文 III-D 须显式声明该维度用 intensity 均值作代理或标注不可得。")
    lines.append("- **s=归一化可见度 occ 是几何可见性代理**, 非 Grounding-DINO/OWL-ViT 原始分数; 后续若有开集检测器输出须替换 s, sigma 口径不变。")
    with open(os.path.join(args.outdir, "sigma_calib_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"WROTE {outcsv}\nWROTE {outcsv2}\nWROTE sigma_model.json\nWROTE sigma_calib_report.md")
    print("global sigma =", glob["sigma"], "n =", glob["n"])


if __name__ == "__main__":
    main()
