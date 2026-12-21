# -*- coding: utf-8 -*-
"""失败 case 分析（从 table9.json 挖）。

输出：
  - 每场景 full ARI、各臂 Δ；
  - 稳定失败 = 在 >=3 臂出现 Δ<0 的场景；
  - 最弱场景（full 最低 5 个）；
  - 「过分割 ↔ 低 ARI」：读 hssd_objects_*.csv 统计 n_modes / n_regions 无法直接得，
    这里用 table9 的 clean ARI 作代理（clean=0 表示退化）。
"""
import json
import os
import statistics as st

S2 = r"<PROJECT_ROOT>/_产物/s2_campaign"
t9 = json.load(open(os.path.join(S2, "table9.json"), encoding="utf-8"))
sids = sorted(t9)
ARMS = ["w_o_bottleneck", "w_o_mode_detection", "w_o_connectivity",
        "w_o_diffusion", "w_o_hetero", "clean"]

rows = []
for s in sids:
    r = t9[s]
    negs = [a for a in ARMS if r[a] is not None and r["full"] is not None
            and r["full"] - r[a] < 0]
    rows.append({"sid": s, "full": r["full"], "clean": r.get("clean"),
                 "n_neg": len(negs), "neg_arms": negs,
                 "deltas": {a: (round(r["full"] - r[a], 4)
                                if r[a] is not None else None) for a in ARMS}})

stable = [x for x in rows if x["n_neg"] >= 3]
weakest = sorted(rows, key=lambda x: (x["full"] if x["full"] is not None else 9))[:5]
clean0 = [x["sid"] for x in rows if x["clean"] == 0.0]

rep = {"n": len(rows),
       "full_mean": round(st.mean(x["full"] for x in rows), 4),
       "full_sd": round(st.pstdev(x["full"] for x in rows), 4),
       "stable_failures": [{"sid": x["sid"], "full": x["full"],
                            "n_neg": x["n_neg"], "neg_arms": x["neg_arms"],
                            "deltas": x["deltas"]} for x in stable],
       "weakest": [{"sid": x["sid"], "full": x["full"], "n_neg": x["n_neg"]}
                   for x in weakest],
       "clean_zero_scenes": clean0,
       "per_scene": rows}
out = r"<PROJECT_ROOT>/_产物/_failcase_report.json"
json.dump(rep, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("full mean %.4f sd %.4f" % (rep["full_mean"], rep["full_sd"]))
print("stable failures (>=3 arms neg): %d" % len(stable))
for x in stable:
    print("  %s full=%.4f n_neg=%d %s" % (x["sid"], x["full"], x["n_neg"], x["neg_arms"]))
print("weakest:", [(x["sid"], x["full"]) for x in weakest])
print("clean==0 scenes:", len(clean0))
print("->", out)
