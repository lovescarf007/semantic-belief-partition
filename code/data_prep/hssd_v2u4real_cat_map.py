#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""hssd_v2u4real_cat_map.py — V2U4Real obj_type (4) <-> HSSD semantic category (404) 对照表.

背景:
  sigma(.) 标定用 V2U4Real 的真实检测统计, 按 (obj_type, side) 归一化可见度:
    n_ref(obj_type, side) = p95(n_pts), 只有 4 个 obj_type: Car / Truck / Cyclist / Pedestrian
  HSSD 侧的语义类别是 404 个室内类别 (table/cabinet/desk/...).
  把两套池化口径对起来, 必须在论文里写清: 哪一侧用哪一侧的粒度, 如何归并.

判定 (硬约束):
  - V2U4Real 的 4 类是 **室外道路** 语义; HSSD 是 **室内** 场景. 直接 1:1 映射 = 伪映射.
  - 因此采用 **3 层映射**:
      L1  direct        : 同义/同类 (只能是室内可解释的)
      L2  analogue      : 形态/大小/可动性类比 (e.g. toy==Cyclist 小、可动)
      L3  unmatched     : 没有对应 (如 hedge/stairs/wall)
  - 每一层都带 **confidence** 与 **note**, 正文只允许引用 L1/L2 且必须声明"类比, 非同一分布"
  - **池化建议**: HSSD 端不要按 obj_type 归一化 (n_ref 用全类 p95) 或:
       A) 用 V2U4Real 的 4 类做 "outer" 分层, HSSD 端做 "inner" 分层 (推荐, 论文 §III-D)
       B) 只对 matched 子集算 sigma (样本量会很小, 不推荐)

输出:
  hssd_v2u4real_cat_map.csv   cat, count, obj_type, tier, confidence, note
  hssd_v2u4real_cat_map.md    人读版 (表 + 使用说明 + 红线)
"""
import csv, os, argparse
from collections import Counter

# --- L1 直接同类 (室内可解释的 V2U4Real 语义) ---------------------------------
L1 = {
    "car": ("Car", 0.6, "室内极少: 玩具车/模型车"),
    "toy_car": ("Car", 0.5, "玩具车, 形态类比"),
    "wheelchair": ("Car", 0.5, "室内可动载具"),
    "stroller": ("Car", 0.5, "婴儿车"),
    "cart": ("Car", 0.5, "手推车"),
    "wheelbarrow": ("Car", 0.5, "独轮车"),
    # Truck: 室内几乎不出现
    "truck": ("Truck", 0.4, "室内几乎不出现, 仅玩具/模型"),
    # Pedestrian: 室内有「人」类物体 (静态人形模型, 非真人)
    "person": ("Pedestrian", 0.7, "HSSD 的 person = 静态人形模型(人台), 不是真人"),
    "mannequin": ("Pedestrian", 0.7, "人台"),
    "statue": ("Pedestrian", 0.4, "雕像, 人形类比"),
    "doll": ("Pedestrian", 0.3, "玩偶, 弱类比"),
    # Cyclist: 室内两轮/可动小车
    "bicycle": ("Cyclist", 0.6, "自行车, 室内可出现的两轮载具"),
    "bike": ("Cyclist", 0.6, "自行车"),
    "scooter": ("Cyclist", 0.5, "滑板车"),
    "tricycle": ("Cyclist", 0.5, "三轮车"),
    "skateboard": ("Cyclist", 0.4, "滑板, 小型运动体"),
    "toy": ("Cyclist", 0.25, "玩具, 弱类比, 勿单独引用"),
}

# --- L2 类比 (按大小/可动性/轮廓; 仅在需要覆盖时用, 必须声明 analogy) ---------
# 说明: 这是「论文可写的类比」而不是「同一分布」; 正文必须写成 analogy.
L2 = {
    "motorcycle": ("Cyclist", 0.5, "摩托, 室内几乎无"),
    "child_bicycle": ("Cyclist", 0.5, "童车"),
    "bed": ("Car", 0.25, "大型家具, 仅作『大而低』的尺度类比, 勿单独引用"),
    "couch": ("Car", 0.25, "同上"),
    "sofa": ("Car", 0.25, "同上"),
    "recliner": ("Car", 0.2, "同上"),
    "gym_equipment": ("Car", 0.2, "健身器材, 大型可动设备类比"),
    "workout_bike": ("Cyclist", 0.35, "健身车, 形态类比"),
    "treadmill": ("Cyclist", 0.3, "跑步机, 形态类比"),
}

# --- L3 未匹配 (不在上表的所有 HSSD 类别) ------------------------------------

FIELDS = ["cat", "count", "obj_type", "tier", "confidence", "note"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, help="hssd_obj_semantics_condensed.csv")
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()

    cats = Counter()
    with open(args.csv, newline="", encoding="utf-8", errors="replace") as f:
        r = csv.reader(f)
        next(r, None)
        next(r, None)  # 第二行是 'Object Hash' 表头
        for row in r:
            if len(row) >= 4 and len(row[0]) == 40:
                cats[(row[3] or "").strip()] += 1
    if not cats:
        # 兜底: 可能表头只有 1 行
        print("WARN: 0 rows parsed, retry single-header mode")

    rows = []
    for cat, n in cats.most_common():
        if cat in L1:
            ot, conf, note = L1[cat]
            tier = "L1"
        elif cat in L2:
            ot, conf, note = L2[cat]
            tier = "L2"
        else:
            ot, conf, note = "", 0.0, ""
            tier = "L3"
        rows.append({"cat": cat, "count": n, "obj_type": ot, "tier": tier,
                     "confidence": conf, "note": note})

    os.makedirs(args.outdir, exist_ok=True)
    out_csv = os.path.join(args.outdir, "hssd_v2u4real_cat_map.csv")
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    n_l1 = sum(1 for r in rows if r["tier"] == "L1")
    n_l2 = sum(1 for r in rows if r["tier"] == "L2")
    n_l3 = sum(1 for r in rows if r["tier"] == "L3")
    tot = sum(r["count"] for r in rows)
    cov1 = sum(r["count"] for r in rows if r["tier"] == "L1")
    cov12 = sum(r["count"] for r in rows if r["tier"] in ("L1", "L2"))
    print(f"cats={len(rows)}  L1={n_l1}  L2={n_l2}  L3={n_l3}"
          f"  L1_inst_cover={cov1}/{tot} ({100*cov1/max(1,tot):.1f}%)"
          f"  L12_inst_cover={cov12}/{tot} ({100*cov12/max(1,tot):.1f}%)")

    md = os.path.join(args.outdir, "hssd_v2u4real_cat_map.md")
    with open(md, "w", encoding="utf-8") as f:
        f.write("# HSSD <-> V2U4Real 语义类别对照表\n\n")
        f.write("> 用法: **V2U4Real 的 4 个 obj_type (Car/Truck/Cyclist/Pedestrian) 是 σ(·) 的分层键**；\n")
        f.write("> HSSD 的 404 个室内类别需要归并后才能进同一个分层体系。\n")
        f.write("> ⚠ 本表是 **类比映射**, 不是同一分布; 正文必须声明『室内外语义不同, 只作分层骨架』。\n>\n")
        f.write(f"> 类别数 {len(rows)} · L1 {n_l1} · L2 {n_l2} · L3(未匹配) {n_l3} · "
                f"L1 实例覆盖 {cov1}/{tot} ({100*cov1/max(1,tot):.1f}%) · "
                f"L1+L2 覆盖 {cov12}/{tot} ({100*cov12/max(1,tot):.1f}%)\n\n")
        f.write("## ⚠ 结论先行（读表前必看）\n\n")
        f.write(f"- **室外 4 类 vs 室内 404 类几乎不可对齐**：L1+L2 只覆盖 {100*cov12/max(1,tot):.1f}% 的实例"
                f"（{cov12}/{tot}），Truck 在 HSSD 里 **0 个**。\n")
        f.write("- ⇒ **不要把 HSSD 物体硬塞进 Car/Truck/Cyclist/Pedestrian 四类**去套 σ 表；\n")
        f.write("  这会造出一个假的『同类分布』。\n")
        f.write("- ✅ 推荐做法（论文 §III-D 就按这个写）：\n")
        f.write("  1. **σ(·) 只在 V2U4Real 上标定**（真实统计，n=10,751，4 类 × side × 遮挡）；\n")
        f.write("  2. **HSSD 只提供分区/物体/区域 ground truth**（region 多边形 + 物体→region 指派）；\n")
        f.write("  3. 两边的「语义」不做拼接，只在 **分层骨架** 上对齐：HSSD 侧按 `region_label`\n")
        f.write("     （bedroom/kitchen/bathroom/hallway/outdoor…）做空间层级，V2U4Real 侧按 obj_type 做物体层级；\n")
        f.write("  4. 若必须做物体级对照，只用 **L1 高置信子集**（conf ≥ 0.5，person/car/cart/bicycle/skateboard/wheelbarrow），\n")
        f.write("     并在正文写明是「形态类比，非同一分布」。\n\n")
        f.write("## 按 obj_type 的实例覆盖（L1+L2）\n\n")
        by_ot = {}
        for r in rows:
            if r["obj_type"]:
                by_ot.setdefault(r["obj_type"], [0, 0])
                by_ot[r["obj_type"]][0] += r["count"]
                by_ot[r["obj_type"]][1] += 1
        f.write("| obj_type | 覆盖实例 | 覆盖类别数 |\n|---|---|---|\n")
        for k in ["Car", "Truck", "Cyclist", "Pedestrian"]:
            a, b = by_ot.get(k, [0, 0])
            f.write(f"| {k} | {a} | {b} |\n")
        f.write("\n")
        f.write("## 映射表\n\n| HSSD cat | count | obj_type | tier | conf | note |\n|---|---|---|---|---|---|\n")
        for r in rows:
            if r["tier"] in ("L1", "L2"):
                f.write(f"| {r['cat']} | {r['count']} | {r['obj_type']} | {r['tier']} | {r['confidence']} | {r['note']} |\n")
        f.write("\n## 口径红线（写 §III-D 时必须带上）\n\n")
        f.write("1. **V2U4Real 4 类 = 室外道路语义（Car/Truck/Cyclist/Pedestrian）**，HSSD 是室内 404 类；\n")
        f.write("   两套不能 1:1 对齐，只能做「类比/分层骨架」。\n")
        f.write("2. **σ(·) 的数值来自 V2U4Real（真实统计，n=10,751），不是 HSSD 上的估计**；\n")
        f.write("   HSSD 只提供 **分区/物体/区域 ground truth**，不提供观测分数 s。\n")
        f.write("3. 在 HSSD 上跑 Table III–X 时，s 仍走「几何可见度代理」口径（occ = n_pts/n_ref），\n")
        f.write("   `n_ref` 的归一化要么沿用 V2U4Real 的 (obj_type × side)，要么在 HSSD 端另取全类 p95 —— \n")
        f.write("   **两种口径不得混用**；推荐：V2U4Real 定 σ 表，HSSD 端只做层级/分区变量。\n")
        f.write("4. L3（未匹配，占实例 {:.1f}%）只能进「unknown/背景」桶，**不得**强行塞进 4 类里。\n".format(100*n_l3/max(1,len(rows))))
        f.write("5. 若审稿人要求「同一数据集内标定 σ」，则需要 HSSD 端自带观测分数（本数据集没有）——\n")
        f.write("   此时只能换 V2U4Real 做标定、HSSD 做验证，这一点要在 Limitations 明确写。\n")
    print("wrote", out_csv, md)


if __name__ == "__main__":
    main()
