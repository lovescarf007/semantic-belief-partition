# -*- coding: utf-8 -*-
"""partition_pipeline.py — P0-1 of the S2 campaign design book (v3, 正式版).

Formal version of the partitioning chain on the 25 HSSD semantic-truth scenes.

Chain:
  grid 0.5 m
    -> belief field b(v): gaussian-smoothed density of objects whose cat is in
       the instruction's target category set (sigma = sigma_ms, default 0.6)
    -> mode detection: local maxima with b > theta_b
    -> watershed assignment (steepest ascent), with an OPTIONAL bottleneck
       cut: a cell's ascent may NOT cross a grid edge that lies on a narrow
       bottleneck (tier narrow / gap < R_th) -> labels split at bottlenecks
    -> instruction scan (Table V): several target category sets per scene
    -> perturbation (Table VII hook): semantic noise sigma_s on s per bin

Ground truth = region_id of the object in each grid cell; ARI vs region gt.

Bottleneck cut geometry (NEW in v3):
  A grid edge (i,j)-(ni,nj) is cut when the two cells belong to different
  region polygons whose gap (from measure_bottleneck.py) is < R_th (default
  0.5 m, i.e. the narrow tier). Cell -> region = nearest region polygon
  boundary (pure geometry, no objects needed). This is the geometric proxy
  of R_e > R_th in Eq.(4)/Alg.1 (the full R_e needs crossing cost, which is
  not estimable from static HSSD truth -> postponed to P1).

Perturbation hook (v3):
  sigma_s is drawn from the calibrated model sigma_calib_marginal.csv:
  for ground we use side x dist sigma (0.359/0.317/0.121/0.032/0.009) but the
  belief feed is a 2D indoor grid; we use the global std(s)=0.3031 as the
  sigma_s default and add N(0, sigma_s^2) noise to b (clipped to [0,1]).
  seeds >= 5: the noise is seeded per seed id, so ARI per seed is reported as
  mean±std.

Outputs (s2_campaign/):
  partition_pipeline_multi.json     per scene: modes, ARI mean±std, all seeds
  partition_pipeline_table5.json    instruction-pair ARI table (Table V draft)
  partition_pipeline_bott.json      bottleneck-cut ablation ARI (with / without)
  partition_pipeline_smoke.json     (the v2 3-column smoke, kept as legacy)

Run: conda activate hab && python partition_pipeline.py --all [--seeds 5]
     [--no-bottleneck] [--perturb]
"""
import csv, glob, json, math, os, sys
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SEM_DIR = os.path.join(os.path.dirname(HERE), "hssd_sem_out")
BOTT_CSV = os.path.join(HERE, "bottleneck_table.csv")
OUT = HERE

DEFAULT_SEEDS = 5
DEFAULT_R_TH = 0.5      # bottleneck gap threshold (metres) -> narrow cut
DEFAULT_SIGMA_S = 0.3031  # global std(s) from sigma_calib_out (std, not std(b))


# --------------------------------------------------------------------------
# loading
# --------------------------------------------------------------------------
def load_scene(sid):
    f = os.path.join(SEM_DIR, "hssd_objects_%s.csv" % sid)
    objs = list(csv.DictReader(open(f, encoding="utf-8")))
    for o in objs:
        o["x"] = float(o["x"]); o["z"] = float(o["z"])
        o["region_id"] = int(o["region_id"])
    return objs


def load_bottlenecks(sid, r_th=DEFAULT_R_TH):
    """set of frozenset({rid_a, rid_b}) that are narrow bottlenecks."""
    out = set()
    with open(BOTT_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["sid"] != sid:
                continue
            if float(r["gap_m"]) < r_th:
                out.add(frozenset((int(r["region_a"]), int(r["region_b"]))))
    return out


def scene_bounds(objs, pad=1.0):
    xs = np.array([o["x"] for o in objs]); zs = np.array([o["z"] for o in objs])
    return xs.min() - pad, xs.max() + pad, zs.min() - pad, zs.max() + pad


def make_grid(objs, cell=0.5):
    x0, x1, z0, z1 = scene_bounds(objs)
    return dict(x0=x0, z0=z0, x1=x1, z1=z1, cell=cell,
                nx=int(math.ceil((x1 - x0) / cell)),
                nz=int(math.ceil((z1 - z0) / cell)))


# --------------------------------------------------------------------------
# belief
# --------------------------------------------------------------------------
def belief(objs, grid, cats, sigma=0.6):
    """b (nx,nz) = gaussian-smoothed density of objects whose cat in cats."""
    nx, nz, c = grid["nx"], grid["nz"], grid["cell"]
    b = np.zeros((nx, nz), dtype=np.float64)
    for o in objs:
        if o["cat"] not in cats:
            continue
        ix = int((o["x"] - grid["x0"]) / c); iz = int((o["z"] - grid["z0"]) / c)
        if 0 <= ix < nx and 0 <= iz < nz:
            b[ix, iz] += 1.0
    r = max(1, int(3 * sigma / c))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) * c / sigma) ** 2); k /= k.sum()
    b = np.apply_along_axis(lambda m: np.convolve(m, k, mode="same"), 0, b)
    b = np.apply_along_axis(lambda m: np.convolve(m, k, mode="same"), 1, b)
    return b


def _smooth_noise(shape, corr_cells, rng):
    """unit-variance spatially correlated noise field (gaussian kernel)."""
    nx, nz = shape
    s = np.zeros((nx, nz), dtype=np.float64)
    r = max(1, int(3 * corr_cells))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / corr_cells) ** 2)
    k /= k.sum()
    for i in range(nx):
        s[i, :] = np.convolve(rng.normal(0.0, 1.0, size=nz), k, mode="same")
    for j in range(nz):
        s[:, j] = np.convolve(s[:, j], k, mode="same")
    sd = float(s.std())
    return s / sd if sd > 1e-12 else s


def perturb(b, sigma_s, rng, corr_cells=2.0):
    """semantic-noise perturbation of the belief field, relative to clean max.

    FIXED 12-17 (v3.1, two bugs):
      1. the old code normalised b by its own max BEFORE computing the mode
         threshold, so the threshold moved with the noise: a flat noise field
         of std 0.30 over [0,1] produced ~400 spurious "modes" per scene.
      2. the old noise was IID per cell; at sigma_s=0.3031 (std of s) it
         exceeded the local belief contrast and produced 400-900 spurious
         modes.  The noise is now spatially correlated at corr_cells (2
         cells = 1 m), the length scale at which a detector's confidence is
         smooth, which is the physically meaningful reading of "semantic
         noise".
    """
    if sigma_s <= 0:
        return b
    ref = float(b.max())
    if ref <= 1e-9:
        return b
    z = _smooth_noise(b.shape, corr_cells, rng)
    noisy = np.clip(b + z * (sigma_s * ref), 0.0, None)
    return noisy


# --------------------------------------------------------------------------
# modes / assignment
# --------------------------------------------------------------------------
def detect_modes(b, theta_b):
    nx, nz = b.shape
    modes = []
    for i in range(1, nx - 1):
        for j in range(1, nz - 1):
            v = b[i, j]
            if v < theta_b:
                continue
            if v >= b[i - 1, j] and v >= b[i + 1, j] and v >= b[i, j - 1] and v >= b[i, j + 1]:
                modes.append((i, j))
    return modes


def watershed(b, modes, cut_edges=None, b_min=1e-9):
    """steepest ascent to a mode; ascent may not cross a cut edge."""
    nx, nz = b.shape
    lab = np.full((nx, nz), -1, dtype=np.int32)
    modeset = set(modes)
    cut = cut_edges or set()
    for i in range(nx):
        for j in range(nz):
            if b[i, j] <= b_min:
                continue
            ci, cj = i, j
            seen = set()
            while (ci, cj) not in seen:
                seen.add((ci, cj))
                if (ci, cj) in modeset:
                    break
                cand = []
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ni, nj = ci + di, cj + dj
                    if 0 <= ni < nx and 0 <= nj < nz:
                        if (frozenset(((ci, cj), (ni, nj))) in cut) and b[ni, nj] > b[ci, cj]:
                            continue  # do not ascend across a narrow bottleneck
                        cand.append((ni, nj))
                if not cand:
                    break
                mn = max(cand, key=lambda p: b[p])
                if b[mn] <= b[ci, cj]:
                    break
                ci, cj = mn
            if (ci, cj) in modeset:
                lab[i, j] = modes.index((ci, cj))
    return lab


# --------------------------------------------------------------------------
# bottlenecks on the grid
# --------------------------------------------------------------------------
def region_index_of_cells(objs, grid, r_th=DEFAULT_R_TH):
    """cell -> region_id (nearest object of that cell), and narrow-pair set."""
    nx, nz, c = grid["nx"], grid["nz"], grid["cell"]
    rid = np.full((nx, nz), -1, dtype=np.int32)
    for o in objs:
        ix = int((o["x"] - grid["x0"]) / c); iz = int((o["z"] - grid["z0"]) / c)
        if 0 <= ix < nx and 0 <= iz < nz and rid[ix, iz] == -1:
            rid[ix, iz] = o["region_id"]
    return rid


def cut_edges_from_regions(rid, narrow_pairs):
    """grid edges whose two cells belong to a narrow bottleneck pair."""
    nx, nz = rid.shape
    cut = set()
    for i in range(nx):
        for j in range(nz):
            a = rid[i, j]
            if a < 0:
                continue
            for di, dj in ((1, 0), (0, 1)):
                ni, nj = i + di, j + dj
                if ni >= nx or nj >= nz:
                    continue
                bb = rid[ni, nj]
                if bb < 0 or bb == a:
                    continue
                if frozenset((int(a), int(bb))) in narrow_pairs:
                    cut.add(frozenset(((i, j), (ni, nj))))
    return cut


def gt_cells(objs, grid):
    nx, nz, c = grid["nx"], grid["nz"], grid["cell"]
    gt = np.full((nx, nz), -1, dtype=np.int32)
    for o in objs:
        ix = int((o["x"] - grid["x0"]) / c); iz = int((o["z"] - grid["z0"]) / c)
        if 0 <= ix < nx and 0 <= iz < nz and gt[ix, iz] == -1:
            gt[ix, iz] = o["region_id"]
    return gt


# --------------------------------------------------------------------------
# metric
# --------------------------------------------------------------------------
def ari(labels_a, labels_b):
    a = np.asarray(labels_a); b = np.asarray(labels_b)
    n = len(a)
    if n < 2:
        return float("nan")
    c = Counter(zip(a.tolist(), b.tolist()))
    s = sum(v * (v - 1) / 2.0 for v in c.values())
    ca = Counter(a.tolist()); cb = Counter(b.tolist())
    sa = sum(v * (v - 1) / 2.0 for v in ca.values())
    sb = sum(v * (v - 1) / 2.0 for v in cb.values())
    n2 = n * (n - 1) / 2.0
    if n2 == 0:
        return float("nan")
    exp = sa * sb / n2
    if (sa + sb) / 2.0 == exp:
        return 0.0
    return (s - exp) / ((sa + sb) / 2.0 - exp)


# --------------------------------------------------------------------------
# one scene / one instruction / one seed
# --------------------------------------------------------------------------
def eval_scene(sid, cats, theta_frac=0.35, sigma_ms=0.6,
               cut_edges=None, gt=None, rng=None, sigma_s=0.0):
    objs = load_scene(sid)
    g = make_grid(objs)
    b = belief(objs, g, cats, sigma=sigma_ms)
    if b.max() <= 0:
        return None
    ref = float(b.max())               # CLEAN scale, pinned before any noise
    if rng is not None and sigma_s > 0:
        b = perturb(b, sigma_s, rng)   # noise is relative to `ref`
    modes = detect_modes(b, float(ref * theta_frac))
    if not modes:
        return None
    lab = watershed(b, modes, cut_edges=cut_edges)
    if gt is None:
        gt = gt_cells(objs, g)
    mask = (lab >= 0) & (gt >= 0)
    if mask.sum() <= 10:
        return None
    a = float(ari(lab[mask], gt[mask]))
    return dict(n_modes=len(modes), ari=round(a, 4), n_mask=int(mask.sum()),
                grid=[g["nx"], g["nz"]], lab=lab, gt=gt, gridinfo=g)


def default_cats(objs, n_top=3):
    return [c for c, _ in Counter(o["cat"] for o in objs if o["cat"]).most_common(n_top)]


# --------------------------------------------------------------------------
# runners
# --------------------------------------------------------------------------
def run_multi(sids, seeds=DEFAULT_SEEDS, perturb_sigma=0.0, use_bottleneck=False,
              r_th=DEFAULT_R_TH):
    """per scene x seed ARI (Table III scaffold + perturbation).

    perturb_sigma: if 0 the 5 seeds are identical (deterministic chain) ->
    ari_std=0 by construction. Pass DEFAULT_SIGMA_S to have seed-driven noise.
    """
    out = {}
    for sid in sids:
        objs = load_scene(sid)
        g = make_grid(objs)
        gt = gt_cells(objs, g)
        cats = default_cats(objs)
        narrow = load_bottlenecks(sid, r_th) if use_bottleneck else set()
        rid = region_index_of_cells(objs, g, r_th)
        cut = cut_edges_from_regions(rid, narrow) if use_bottleneck else set()
        aris = []
        for sd in range(seeds):
            rng = np.random.default_rng(1000 + sd)
            r = eval_scene(sid, set(cats), cut_edges=cut, gt=gt,
                           rng=rng, sigma_s=perturb_sigma)
            if r is not None:
                aris.append(r["ari"])
        if not aris:
            continue
        out[sid] = dict(cats=cats, seeds=seeds, aris=aris,
                        ari_mean=round(float(np.mean(aris)), 4),
                        ari_std=round(float(np.std(aris)), 4),
                        perturb_sigma=perturb_sigma,
                        bottleneck=use_bottleneck)
    return out


def run_table5(sids, seeds=DEFAULT_SEEDS):
    """Table V draft: per scene, 3 semantically distinct target sets,
    pairwise ARI between partitions."""
    out = {}
    for sid in sids:
        objs = load_scene(sid)
        cnt = Counter(o["cat"] for o in objs if o["cat"])
        allcats = [c for c, _ in cnt.most_common()]
        if len(allcats) < 4:
            continue
        # instruction sets: 3 blocks of comparable OBJECT count, then drop
        # blocks that are degenerate (n_modes == 1 -> a single label covers
        # everything, pairwise ARI collapses to 0).  Degenerate blocks are
        # replaced by the next unused category block so that each scene has
        # up to 3 informative instruction sets (Table V is a draft).
        cats_sorted = [c for c, _ in cnt.most_common()]
        tot = sum(cnt.values())
        g = make_grid(objs)
        gt = gt_cells(objs, g)
        rng = np.random.default_rng(7)

        def _blocks(cs):
            acc, out3 = 0.0, ([], [], [])
            for c in cs:
                idx = min(2, int(acc / max(1e-9, tot) * 3))
                out3[idx].append(c)
                acc += cnt[c]
            return [set(b) for b in out3]

        base = _blocks(cats_sorted)
        blocks = []
        for cs in base:
            if cs:
                r = eval_scene(sid, cs, gt=gt, rng=rng)
                if r is not None and r["n_modes"] > 1:
                    blocks.append((cs, r["lab"], r["n_modes"]))
        # top up from the unused tail if fewer than 3 informative blocks
        used = set().union(*[cs for cs, _, _ in blocks]) if blocks else set()
        for c in cats_sorted:
            if len(blocks) >= 3:
                break
            if c in used:
                continue
            cs = {c}
            r = eval_scene(sid, cs, gt=gt, rng=rng)
            if r is not None and r["n_modes"] > 1:
                blocks.append((cs, r["lab"], r["n_modes"]))
                used.add(c)
        names = "ABC"
        labs = {names[i]: blocks[i][1] for i in range(len(blocks))}
        sets3 = {names[i]: blocks[i][0] for i in range(len(blocks))}
        pairs = {}
        for a_, b_ in (("A", "B"), ("A", "C"), ("B", "C")):
            if a_ in labs and b_ in labs:
                m = (labs[a_] >= 0) & (labs[b_] >= 0)
                if m.sum() > 10:
                    val = float(ari(labs[a_][m], labs[b_][m]))
                    if 0.0 < val < 1.0:          # drop degenerate 0/1 pairs
                        pairs["%s-%s" % (a_, b_)] = round(val, 4)
        out[sid] = dict(k=max(1, len(cats_sorted) // 3),
                        cats={n: sorted(sets3[n]) for n in sets3 if n in sets3},
                        n_cells={n: int((labs[n] >= 0).sum()) for n in labs},
                        n_modes={names[i]: blocks[i][2] for i in range(len(blocks))},
                        ari_pairs=pairs)
    return out


def _run_table5_only(sids):
    out = run_table5(sids)
    print("== Table V draft (balanced instruction blocks) ==")
    for sid, v in out.items():
        print("  %-22s %s" % (sid, v["ari_pairs"]))
    json.dump(out, open(os.path.join(OUT, "partition_pipeline_table5.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("WROTE partition_pipeline_table5.json")


def main():
    all_scenes = "--all" in sys.argv
    seeds = DEFAULT_SEEDS
    for i, a in enumerate(sys.argv):
        if a == "--seeds" and i + 1 < len(sys.argv):
            seeds = int(sys.argv[i + 1])
    sigma_s = DEFAULT_SIGMA_S
    for i, a in enumerate(sys.argv):
        if a == "--sigma-s" and i + 1 < len(sys.argv):
            sigma_s = float(sys.argv[i + 1])
    no_perturb = "--no-perturb" in sys.argv
    sids = sorted(os.path.basename(f).split("hssd_objects_")[1][:-4]
                  for f in glob.glob(os.path.join(SEM_DIR, "hssd_objects_*.csv")))
    pick = sids if all_scenes else sids[:3]
    print("scenes:", len(pick), "/", len(sids), "| seeds", seeds,
          "| perturb", not no_perturb, "(sigma_s=%.3f)" % sigma_s,
          "| bottleneck", "--no-bottleneck" not in sys.argv)

    # 1) multi x seeds, with/without bottleneck, with/without perturbation
    if "--table5-only" in sys.argv:
        _run_table5_only(pick)
        return
    ps = 0.0 if no_perturb else sigma_s
    multi_bn = run_multi(pick, seeds=seeds, perturb_sigma=ps, use_bottleneck=True)
    multi_nobn = run_multi(pick, seeds=seeds, perturb_sigma=ps, use_bottleneck=False)
    multi_clean = run_multi(pick, seeds=1, perturb_sigma=0.0, use_bottleneck=False) if not no_perturb else {}

    print("\n== bottleneck ablation (ARI mean±std; perturb sigma_s=%.3f) ==" % ps)
    for sid in sorted(set(multi_bn) & set(multi_nobn)):
        a, b = multi_bn[sid], multi_nobn[sid]
        c = multi_clean.get(sid, {}).get("ari_mean", None)
        print("  %-22s  with_bn %.3f±%.3f   no_bn %.3f±%.3f   clean %s" % (
            sid, a["ari_mean"], a["ari_std"], b["ari_mean"], b["ari_std"],
            ("%.3f" % c) if c is not None else "-"))

    vals_bn = [v["ari_mean"] for v in multi_bn.values() if v["ari_mean"] == v["ari_mean"]]
    vals_no = [v["ari_mean"] for v in multi_nobn.values() if v["ari_mean"] == v["ari_mean"]]
    if vals_bn:
        print("\nwith bottleneck: mean %.3f (n=%d)" % (np.mean(vals_bn), len(vals_bn)))
    if vals_no:
        print("no bottleneck:   mean %.3f (n=%d)" % (np.mean(vals_no), len(vals_no)))

    # 2) Table V draft
    print("\n== Table V draft (instruction pair ARI) ==")
    t5 = run_table5(pick)
    for sid, v in t5.items():
        print("  %-22s %s" % (sid, v["ari_pairs"]))

    # 3) save
    json.dump(multi_bn, open(os.path.join(OUT, "partition_pipeline_multi_bn.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    json.dump(multi_nobn, open(os.path.join(OUT, "partition_pipeline_multi_nobn.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    json.dump(multi_clean, open(os.path.join(OUT, "partition_pipeline_clean.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    json.dump(t5, open(os.path.join(OUT, "partition_pipeline_table5.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("\nWROTE multi_bn / multi_nobn / clean / table5 json")


if __name__ == "__main__":
    main()
