# -*- coding: utf-8 -*-
import csv, collections
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE = r"<PROJECT_ROOT>/_产物"

rows = list(csv.DictReader(open(BASE + "/sigma_calib_train.csv", encoding="utf-8")))
buck = collections.defaultdict(list)
for r in rows:
    side = "ground" if r["side"] == "1" else "air"
    buck[(r["obj_type"], side)].append(int(r["n_pts"]))
ref = {k: max(1.0, float(sorted(v)[int(0.95 * (len(v) - 1))])) for k, v in buck.items()}
for r in rows:
    side = "ground" if r["side"] == "1" else "air"
    r["s"] = min(1.0, max(0.0, int(r["n_pts"]) / ref[(r["obj_type"], side)]))
    r["side_name"] = side

m = list(csv.DictReader(open(BASE + "/sigma_calib_out/sigma_calib_marginal.csv", encoding="utf-8")))
t = list(csv.DictReader(open(BASE + "/sigma_calib_out/sigma_calib_table.csv", encoding="utf-8")))

fig, ax = plt.subplots(1, 3, figsize=(15, 4.2))

order = ["0-10", "10-20", "20-40", "40-80", "80-200"]
NMIN = 20
for side, mk in [("ground", "o"), ("air", "s")]:
    d = {x["dist_bin"]: (float(x["sigma"]), int(x["n"])) for x in m if x["side"] == side}
    xs = [i for i, b in enumerate(order) if b in d and d[b][1] >= NMIN]
    ys = [d[b][0] for b in order if b in d and d[b][1] >= NMIN]
    ax[0].plot(xs, ys, marker=mk, label=side)
ax[0].set_xticks(range(5)); ax[0].set_xticklabels(order, rotation=20)
ax[0].set_xlabel("distance bin (m)"); ax[0].set_ylabel("sigma (std of belief)")
ax[0].set_title("sigma vs distance (marginal)"); ax[0].legend(); ax[0].grid(alpha=.3)

allv = [r["s"] for r in rows]
ax[1].hist(allv, bins=40, alpha=.8, edgecolor="k")
ax[1].set_xlabel("semantic belief s"); ax[1].set_ylabel("count")
ax[1].set_title("global s distribution (non-Gaussian)"); ax[1].grid(alpha=.3)

obins = ["heavy", "mid", "light", "open"]
for side, mk in [("ground", "o"), ("air", "s")]:
    d = {x["occ_bin"]: (float(x["sigma"]), int(x["n"])) for x in t if x["side"] == side}
    xs = [i for i, b in enumerate(obins) if b in d and d[b][1] >= NMIN]
    ys = [d[b][0] for b in obins if b in d and d[b][1] >= NMIN]
    ax[2].plot(xs, ys, marker=mk, label=side)
ax[2].set_xticks(range(4)); ax[2].set_xticklabels(obins)
ax[2].set_xlabel("occlusion bin"); ax[2].set_ylabel("sigma")
ax[2].set_title("sigma vs occlusion"); ax[2].legend(); ax[2].grid(alpha=.3)

plt.tight_layout()
plt.savefig(BASE + "/sigma_calib_out/sigma_calib_fig.png", dpi=140)
print("saved fig")
