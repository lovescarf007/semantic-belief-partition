#!/usr/bin/env python3
import csv
import glob
import os

d = os.path.expanduser("~/habitat-data/hssd_sem_out")
tot_h = tot_n = 0
worst = []
for f in sorted(glob.glob(os.path.join(d, "hssd_region_calib_*.csv"))):
    rows = list(csv.DictReader(open(f)))
    h = sum(1 for r in rows if r["gt_region"] == r["pred_region"])
    tot_h += h
    tot_n += len(rows)
    rate = 100.0 * h / max(1, len(rows))
    sid = os.path.basename(f).replace("hssd_region_calib_", "").replace(".csv", "")
    worst.append((rate, sid, h, len(rows)))
print("CALIB scenes=%d hits=%d/%d (%.2f%%)" % (len(worst), tot_h, tot_n, 100.0 * tot_h / tot_n))
for r, sid, h, n in sorted(worst)[:5]:
    print("  low %s %d/%d %.1f%%" % (sid, h, n, r))
for r, sid, h, n in sorted(worst)[-3:]:
    print("  top %s %d/%d %.1f%%" % (sid, h, n, r))
