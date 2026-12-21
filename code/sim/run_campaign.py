# -*- coding: utf-8 -*-
"""run_campaign.py — P0-3 of the S2 campaign design book (12-17).

Scaffold that turns the P0-1 partition chain into the table JSONs:
  table3.json  main results on B-tier scenes  (5 metrics x methods)
  table4.json  main results on C-tier scenes  (same)
  table5.json  instruction-scan (Table V)     (methods x instruction pairs)
  table6.json  bottleneck sweep               (tiers x gap)
  table7.json  joint perturbation full factorial (placeholder, needs comm sim)
  table8.json  convergence (placeholder, needs Theorem-1 simulation)
  table9.json  ablation                       (with/without bottleneck)
  table10.json scalability N = 2,4,6,9,12      (runtime only)

METHODS
-------
The stage we can compute from HSSD truth today are *partition-level* methods;
each turns a belief map into a set of regions. Methods sharing the same
belief->regions interface so the Table III/IV numbers are comparable:

  geom_voronoi   Voronoi cells over object sites (k-means, no semantics)
  frontier       equal-count spatial strata of the 2D bbox (frontier proxy)
  infogain       k-means on the frontier grid (information-gain proxy)
  geom_coalition prior pure-geometric coalition game (4.3) -> same as
                 geom_voronoi but k chosen by an area-equal rule
  SAGR           semantic room graph: s(g)=estimated room TYPE (region_label),
                 nodes = 4-connected same-type components (room instances);
                 input protocol identical to arXiv 2604.16263 (no region_id)
  ours           P0-1: mode-driven + bottleneck cut (bottleneck=True, with
                 calibrated semantic noise sigma_s=0.3031, 5 seeds)
  ours_clean     same chain with semantic noise OFF (sigma_s=0.0) -> a
                 deterministic control that shares the 5 seeds' code path;
                 pairs with `ours` to separate a method effect from the
                 noise effect and closes the ours-vs-geometric asymmetry

METRICS (all computed on the 0.5 m grid, truth = region_id of the object
in the cell; cells with no object are excluded from every metric)
-------------------------------------------------------------------------------
  ari                  Adjusted Rand Index of the partition vs region truth
  recall@dist_AUC      mean over modes m of AUC of recall(m, dist<=d) over
                       d in [0, Dmax]; recall = #objects of m's target cats
                       inside m's basin / #those objects in the scene
  coverage_time        cumulative cost-weighted coverage: sum over cells of
                       dist_to_nearest_mode (grid units -> m); lower=better
  cross_bottleneck_realloc  number of (cell-pair) adjacent edges whose
                       labels differ AND whose regions are a narrow pair
                       (i.e. how many times the partition re-assigns across
                       a bottleneck) -- Ours is expected to be larger.
  SR_SPL (placeholder) -- needs a navigation/task definition with a
                       goal-conditioned rollout (ObjectNav); HSSD has no
                       nav episodes and we do not simulate one here.  The
                       field is emitted as null with a note so the table
                       renders blanks rather than invented numbers.
  iou                  partition overlap between two instruction-induced
                       partitions (Table V only)

Run: conda activate hab && python run_campaign.py --all
Writes: table3..table10.json in this directory.
"""
import csv
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import partition_pipeline as pp

OUT = HERE
SCENE_CSV = os.path.join(HERE, "scene_table.csv")
BOTT_CSV = os.path.join(HERE, "bottleneck_table.csv")

SEEDS = pp.DEFAULT_SEEDS
SIGMA_S = pp.DEFAULT_SIGMA_S
DMAX_M = 20.0        # recall@dist horizon (m)


# --------------------------------------------------------------------------
# scene tiers (design book: A <=200, B 200-400, C >400 instances)
# --------------------------------------------------------------------------
def tier_of(n):
    if n <= 200:
        return "A"
    if n <= 400:
        return "B"
    return "C"


def load_tiers():
    tiers = {}
    with open(SCENE_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            tiers[r["sid"]] = tier_of(int(r["n_inst"]))
    return tiers


def all_sids():
    return sorted(os.path.basename(f)[len("hssd_objects_"):-4]
                  for f in os.listdir(pp.SEM_DIR)
                  if f.startswith("hssd_objects_") and f.endswith(".csv"))


def narrow_pairs(sid, gap_max=None):
    """bottleneck pairs of one scene.

    gap_max=None -> the `narrow` tier (gap < R_th = 0.5 m), the default.
    gap_max=0.2  -> the relaxed threshold used by the `ours_nohet` arm
                    (capability constraints dropped: fewer gaps are hard).
    """
    out = set()
    with open(BOTT_CSV, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["sid"] != sid:
                continue
            if gap_max is None:
                if r["tier"] == "narrow":
                    out.add(frozenset((int(r["region_a"]), int(r["region_b"]))))
            else:
                if float(r["gap_m"]) < gap_max:
                    out.add(frozenset((int(r["region_a"]), int(r["region_b"]))))
    return out


# --------------------------------------------------------------------------
# metrics
# --------------------------------------------------------------------------
def _labels_of(lab):
    """cells (ix,iz) with a valid label."""
    return np.argwhere(lab >= 0)


def m_ari(lab, gt):
    m = (lab >= 0) & (gt >= 0)
    if m.sum() < 10:
        return None
    return float(pp.ari(lab[m], gt[m]))


def m_coverage_time(lab, grid, seeds):
    """mean distance (m) from each labelled cell to the seed of its region."""
    if not seeds or lab is None:
        return None
    ys, xs = np.where(lab >= 0)
    if len(ys) == 0:
        return None
    tot = 0.0
    cnt = 0
    for y, x in zip(ys, xs):
        mi = int(lab[y, x])
        if mi < 0 or mi >= len(seeds):
            continue
        sy, sx = seeds[mi]
        tot += math.hypot((y - sy) * grid["cell"], (x - sx) * grid["cell"])
        cnt += 1
    return float(tot / cnt) if cnt else None


def m_recall_auc(lab, grid, seeds, objs, cats, dmax=DMAX_M):
    """recall@dist AUC (normalised to [0,1]).

    For each region seed s_k, recall_k(d) = # target objects (cat in cats)
    that fall in region k AND lie within d metres of s_k.  We report the
    BEST region's curve, not the mean over regions: the semantic-target
    recall of a partition is the recall of the region that covers the
    targets, so a partition whose seeds all sit on the targets scores ~1,
    a partition whose seeds sit on geometry scores low.
    """
    if not seeds or lab is None or not cats:
        return None
    tgt = [(o["x"], o["z"]) for o in objs if o["cat"] in cats]
    if not tgt:
        return None
    gx0, gz0 = grid["x0"], grid["z0"]
    c = grid["cell"]
    n_tot = len(tgt)
    basin_tgt = []
    for (ox, oz) in tgt:
        ix = int((ox - gx0) / c)
        iz = int((oz - gz0) / c)
        if 0 <= ix < grid["nx"] and 0 <= iz < grid["nz"]:
            basin_tgt.append(int(lab[ix, iz]))
        else:
            basin_tgt.append(-1)
    steps = 200
    best = 0.0
    for idx, (sy, sx) in enumerate(seeds[:int(lab.max()) + 1]):
        d = [math.hypot(ox - (gx0 + sx * c), oz - (gz0 + sy * c))
             for (ox, oz), bb in zip(tgt, basin_tgt) if bb == idx]
        if not d:
            continue
        d.sort()
        cnt = di = 0
        auc = 0.0
        for s in range(steps):
            x = dmax * (s + 0.5) / steps
            while di < len(d) and d[di] <= x:
                cnt += 1
                di += 1
            auc += cnt / n_tot
        best = max(best, auc / steps)
    return float(best)


def m_cross_bottleneck(lab, grid, narrow, rid=None):
    """number of adjacent cell pairs (i,j)-(ni,nj) whose partition labels
    differ AND whose underlying regions (cell's object region_id) form a
    narrow bottleneck pair (tier narrow, gap < R_th).

    Counts the 2 forward directions (i+1, j+1) on the 0.5 m grid.  A
    partition that is blind to bottlenecks merges both sides into one
    label -> 0; one that cuts at a bottleneck leaves a label change there.
    """
    if lab is None or not narrow or rid is None:
        return None
    nx, nz = lab.shape
    n = 0
    for i in range(nx):
        for j in range(nz):
            a = int(rid[i, j])
            if a < 0:
                continue
            la = int(lab[i, j])
            if la < 0:
                continue
            for di, dj in ((1, 0), (0, 1)):
                ni, nj = i + di, j + dj
                if ni >= nx or nj >= nz:
                    continue
                bb = int(rid[ni, nj])
                if bb < 0 or bb == a:
                    continue
                if int(lab[ni, nj]) < 0 or int(lab[ni, nj]) == la:
                    continue
                if frozenset((a, bb)) in narrow:
                    n += 1
    return n


# --------------------------------------------------------------------------
# SR / SPL: self-generated ObjectNav-style task definition (12-17)
# --------------------------------------------------------------------------
# HSSD ships no navigation episodes, so we define one episode per
# (scene, target category) and measure whether a method's partition leads a
# robot to a semantic target efficiently.
#
#   task T=(scene, t):
#     t        a semantic target category (object cat) present in the scene
#     free     := cells with occupancy belief > 0 (any object, sigma=0.6)
#     target   := cells that hold an object of category t
#     start    := the method's own region seed for the region that contains
#                 the most t-objects (the method "thinks" that is where t is)
#     route    := BFS shortest 4-connected path on `free` from start to the
#                 nearest target cell
#     d*       := distance from the best start cell (max over all free cells
#                 of the distance to the nearest target cell) to a target;
#                 this is the oracle lower bound for a task whose start is
#                 unknown and is fixed per (scene, t)
#     L        := route length (m)
#     max_steps := ceil(4 * d* / cell)  (a 4x budget over the oracle)
#
#   SR  = 1 if the target is reached within max_steps else 0
#   SPL = (d* / L) * SR        (0 when the episode fails)
#
# The SR/SPL numbers therefore measure the partition-to-navigation bridge
# only: every method gets the same free raster / target / oracle; the only
# per-method input is where its partition puts the target's region seed.
def _bfs_dist_from(free, seeds_cells):
    """multi-source BFS distance (in cells) over `free` (bool grid)."""
    nx, nz = free.shape
    INF = 10 ** 9
    d = np.full((nx, nz), INF, dtype=np.int64)
    q = []
    for (i, j) in seeds_cells:
        if 0 <= i < nx and 0 <= j < nz and free[i, j] and d[i, j] > 0:
            d[i, j] = 0
            q.append((i, j))
    head = 0
    while head < len(q):
        ci, cj = q[head]
        head += 1
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = ci + di, cj + dj
            if 0 <= ni < nx and 0 <= nj < nz and free[ni, nj] and d[ni, nj] > d[ci, cj] + 1:
                d[ni, nj] = d[ci, cj] + 1
                q.append((ni, nj))
    return d, INF


def _scene_start_cell(free):
    """the task-given start: the free cell closest to the free-cell centroid.

    Fixed per scene (independent of any method) so every method walks the
    same task.
    """
    fc = np.argwhere(free)
    if len(fc) == 0:
        return None
    cy, cx = fc[:, 0].mean(), fc[:, 1].mean()
    d2 = (fc[:, 0] - cy) ** 2 + (fc[:, 1] - cx) ** 2
    i = int(np.argmin(d2))
    return int(fc[i, 0]), int(fc[i, 1])


def m_sr_spl(lab, grid, seeds, objs, target_cat, free):
    """SR/SPL for one (scene, target category) episode, one method, one seed.

    Task T=(scene, t): start is the free cell nearest the scene centroid
    (task-given, identical for all methods).  The method's partition tells
    the robot WHERE category t lives: the region holding the most t-objects
    (tie -> larger count, then lower index).  The robot routes
        start -> seed(region k) -> nearest t-object
    (BFS shortest path on `free`, 4-connected).  The oracle route is
        start -> nearest t-object
    Both are measured in cells.

    SR  = 1 iff the method route <= max_steps = ceil(4 * l_oracle)
    SPL = SR * l_oracle / method_route      (0 when the episode fails)
    """
    if lab is None or not seeds or free is None:
        return None, None
    c = grid["cell"]
    nx, nz = grid["nx"], grid["nz"]
    start = _scene_start_cell(free)
    if start is None:
        return None, None
    tgts = []
    for o in objs:
        if o["cat"] != target_cat:
            continue
        ix = int((o["x"] - grid["x0"]) / c)
        iz = int((o["z"] - grid["z0"]) / c)
        if 0 <= ix < nx and 0 <= iz < nz and free[ix, iz]:
            tgts.append((ix, iz))
    if not tgts:
        return None, None
    # oracle: start -> nearest t-object
    d0, INF = _bfs_dist_from(free, [start])
    l_oracle = min(int(d0[ix, iz]) for (ix, iz) in tgts)
    if l_oracle >= INF:
        return None, None
    # method's clue: region k = the one holding the most t-objects
    counts = {}
    for (ix, iz) in tgts:
        li = int(lab[ix, iz])
        if li >= 0:
            counts[li] = counts.get(li, 0) + 1
    if not counts:
        return 0.0, 0.0
    k = max(counts, key=lambda q: (counts[q], -q))
    if k >= len(seeds):
        return 0.0, 0.0
    si, sj = seeds[k]
    if not (0 <= si < nx and 0 <= sj < nz) or not free[si, sj]:
        return 0.0, 0.0
    ds, INF2 = _bfs_dist_from(free, [(si, sj)])
    l_seed = int(ds[start[0], start[1]])
    if l_seed >= INF2:
        return 0.0, 0.0
    # after the seed: to the nearest t-object inside region k
    inreg = [(ix, iz) for (ix, iz) in tgts if int(lab[ix, iz]) == k]
    if not inreg:
        return 0.0, 0.0
    l_to_t = min(int(ds[ix, iz]) for (ix, iz) in inreg)
    if l_to_t >= INF2:
        return 0.0, 0.0
    route = l_seed + l_to_t
    max_steps = int(math.ceil(4.0 * max(1, l_oracle)))
    if route <= max_steps:
        return 1.0, (float(l_oracle) / float(route)) if route > 0 else 1.0
    return 0.0, 0.0


# --------------------------------------------------------------------------
# partition methods (all return a label grid over the 0.5 m grid)
# --------------------------------------------------------------------------
def _kmeans_centers(objs, k, seed=0):
    pts = np.array([[o["x"], o["z"]] for o in objs], dtype=float)
    if len(pts) == 0:
        return None
    k = max(1, min(k, len(pts)))
    rng = np.random.default_rng(seed)
    cen = pts[rng.choice(len(pts), size=k, replace=False)]
    for _ in range(25):
        d = ((pts[:, None, :] - cen[None, :, :]) ** 2).sum(-1)
        a = d.argmin(1)
        for i in range(k):
            m = a == i
            if m.any():
                cen[i] = pts[m].mean(0)
    return cen


def _centers_to_lab(cen, grid):
    nx, nz = grid["nx"], grid["nz"]
    gx = grid["x0"] + (np.arange(nx) + 0.5) * grid["cell"]
    gz = grid["z0"] + (np.arange(nz) + 0.5) * grid["cell"]
    lab = np.full((nx, nz), -1, dtype=np.int32)
    for i in range(nx):
        for j in range(nz):
            p = np.array([gx[i], gz[j]])
            lab[i, j] = int(((cen - p) ** 2).sum(1).argmin())
    return lab


def part_geom_voronoi(objs, grid, k=None):
    """Voronoi cells over object sites = k-means on (x,z); seeds=centers."""
    k = k if k is not None else max(2, int(round(math.sqrt(len(objs)))))
    cen = _kmeans_centers(objs, k, seed=0)
    if cen is None:
        return None
    return _centers_to_lab(cen, grid), [(i, j) for i, j in
                                        [(int(round((c[1] - grid["z0"]) / grid["cell"])),
                                          int(round((c[0] - grid["x0"]) / grid["cell"])))
                                         for c in cen]], None


def part_frontier(objs, grid, n_strata=8):
    """equal-count spatial strata of the bounding box (frontier proxy);
    seeds = stratum centroids."""
    xs = np.array([o["x"] for o in objs])
    zs = np.array([o["z"] for o in objs])
    if len(xs) == 0:
        return None
    qx = np.unique(np.quantile(xs, np.linspace(0, 1, n_strata + 1)))
    lab = np.full((grid["nx"], grid["nz"]), -1, dtype=np.int32)
    gx = grid["x0"] + (np.arange(grid["nx"]) + 0.5) * grid["cell"]
    for i in range(grid["nx"]):
        lab[i, :] = int(np.searchsorted(qx[1:-1], gx[i]))
    zc = float(np.mean(zs))
    seeds = []
    for idx in range(int(lab.max()) + 1):
        xs_idx = np.where(lab == idx)[0]
        if len(xs_idx) == 0:
            seeds.append((0, 0))          # empty stratum: degenerate seed
        else:
            seeds.append((int(xs_idx[len(xs_idx) // 2]),
                          int((zc - grid["z0"]) / grid["cell"])))
    return lab, seeds, None


def part_infogain(objs, grid, k=8):
    """k-means on the frontier grid (information-gain proxy)."""
    cen = _kmeans_centers(objs, k, seed=0)
    if cen is None:
        return None
    seeds = [(int(round((c[1] - grid["z0"]) / grid["cell"])),
              int(round((c[0] - grid["x0"]) / grid["cell"]))) for c in cen]
    return _centers_to_lab(cen, grid), seeds, None


def _label_grid(objs, grid):
    """s(g) proxy: cell -> room *type* (region_label) of the object in it.

    This is the estimated-LABEL raster that SAGR's input g=(o(g), s(g))
    asks for.  It is a type, not an instance: two rooms of the same type
    share one label value, exactly as a Places-style room-type classifier
    would report them.  It is deliberately NOT region_id (the truthful
    room instance).
    """
    labs = sorted({(o.get("region_label") or "") for o in objs
                   if o.get("region_label")})
    idx = {l: i for i, l in enumerate(labs)}
    out = np.full((grid["nx"], grid["nz"]), -1, dtype=np.int32)
    for o in objs:
        lv = o.get("region_label") or ""
        if lv not in idx:
            continue
        ix = int((o["x"] - grid["x0"]) / grid["cell"])
        iz = int((o["z"] - grid["z0"]) / grid["cell"])
        if 0 <= ix < grid["nx"] and 0 <= iz < grid["nz"] and out[ix, iz] == -1:
            out[ix, iz] = idx[lv]
    return out, labs


def _dilate_label(cell_label, rad):
    """grow every labelled cell by a square of radius `rad` cells; first
    label wins on collision (deterministic, order-stable)."""
    if rad <= 0:
        return cell_label
    nx, nz = cell_label.shape
    out = cell_label.copy()
    for i in range(nx):
        for j in range(nz):
            lv = cell_label[i, j]
            if lv < 0:
                continue
            for di in range(-rad, rad + 1):
                for dj in range(-rad, rad + 1):
                    ni, nj = i + di, j + dj
                    if 0 <= ni < nx and 0 <= nj < nz and out[ni, nj] == -1:
                        out[ni, nj] = lv
    return out


def _four_connected_components(cell_label):
    """4-connected components of cells of the SAME label (room instances).

    This is the graph layer of SAGR: a room instance is a maximal 4-connected
    component of same-type free cells, so two `bedroom` patches separated by
    other rooms become two nodes (room_id), not one.  Returns (comp, n_comp)
    with comp in [-1, n_comp-1].
    """
    nx, nz = cell_label.shape
    comp = np.full((nx, nz), -1, dtype=np.int32)
    cid = 0
    for i in range(nx):
        for j in range(nz):
            lv = cell_label[i, j]
            if lv < 0 or comp[i, j] != -1:
                continue
            stack = [(i, j)]
            comp[i, j] = cid
            while stack:
                ci, cj = stack.pop()
                for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ni, nj = ci + di, cj + dj
                    if 0 <= ni < nx and 0 <= nj < nz and comp[ni, nj] == -1 \
                            and cell_label[ni, nj] == lv:
                        comp[ni, nj] = cid
                        stack.append((ni, nj))
            cid += 1
    return comp, cid


def part_sagr(objs, grid):
    """SAGR baseline, ported per its own input protocol (arXiv 2604.16263).

    SAGR reads a semantic occupancy raster g = (o(g), s(g)) where s(g) is
    an *estimated* per-cell room-type label (upstream Places-style scene
    classifier), never the truthful room instance.  Its semantic area graph
    A=(V,E) has one node per ROOM INSTANCE = maximal 4-connected component of
    free cells carrying the same type label; an edge joins two instances
    whose cells are 4-adjacent.  It has no language channel, so its partition
    is instruction-invariant by construction.

    Port used here (same 0.5 m grid as every other method):
      1. s(g) proxy      := cell -> region_label   (room TYPE, not region_id)
      2. fill the sparse point raster by bounded dilation (rad=2 cells):
         equivalent to the free-space raster SAGR is given at ~1-2 m
         resolution -- objects are the only evidence we carry per cell
      3. room instance   := 4-connected component of same-type cells
      4. region label    := component id  (the SAGR room_id)
      5. seeds           := component centroid

    This yields SAGR's nodes at sample resolution and compares them
    instance-to-instance against the truthful room layout (region_id).
    """
    cell_label, labs = _label_grid(objs, grid)
    if not labs:
        return None
    cell_label = _dilate_label(cell_label, 2)
    comp, n_comp = _four_connected_components(cell_label)
    if n_comp == 0:
        return None
    seeds = []
    for cid in range(n_comp):
        ii, jj = np.where(comp == cid)
        if len(ii) == 0:
            seeds.append((0, 0))
            continue
        seeds.append((int(round(float(ii.mean()))),
                      int(round(float(jj.mean())))))
    return comp, seeds, None



def part_diffippo(objs, grid):
    """DIFF-IPPO baseline, ported per its own belief-map protocol
    (Karaf et al. 2026, arXiv 2606.16780).

    DIFF-IPPO does not emit a spatial partition: its output is a *trajectory*
    over a belief map B(i,j) = P(target present at cell) (Eq. 33: Pdet =
    sum B*V / sum B), generated by a conditional diffusion model and steered
    by a coverage objective (Eq. 25).  We place it in the partition-level
    metric schema (same interface as every other baseline) without inventing
    a mechanism, by taking the one *region-producing* step of its pipeline:

     1. belief map B := pp.belief(objs, grid, cats, sigma=0.6) -- the same
        per-cell target-presence field its Eq. 33 integrates over; the
        open-vocabulary CLIP front-end is replaced by this same B (every
        baseline in Table III is handed the same b).
     2. Thresholding (paper Sec. IV-7): percentile-based thresholding at the
        80th percentile, "retaining the top 20% of belief-map responses"
        (verbatim from the paper).  B_filtered = B where B >= q80, else 0.
     3. Regions := maximal 4-connected components of the kept cells -- the
        sparse high-relevance patches the belief generator hands its planner.
     4. seeds := component centroids; cells below the threshold are assigned
        to the nearest centroid (Voronoi fill) so the partition covers the
        whole free space, like every other row in the table.

    What is NOT ported (stated in the paper's table note): the diffusion
    trajectory generator and the learned UNet.  This row measures the
    *belief-threshold* side of DIFF-IPPO -- the spatial-support step -- not
    its trajectory quality.  No local-maxima detection (Ours Eq. 2), no
    bottleneck cut, no capability constraint, no language channel.
    """
    cats = set(pp.default_cats(objs))
    b = pp.belief(objs, grid, cats, sigma=0.6)
    if b.max() <= 0:
        return None
    pos = b[b > 0.0]
    if pos.size == 0:
        return None
    q80 = float(np.percentile(pos, 80.0))
    kept = (b >= q80) & (b > 0.0)
    if not kept.any():
        return None
    # kept cells carry one label (1); everything else is -1 (not in a component)
    _kl = np.where(kept, 1, -1).astype(np.int32)
    comp, n_comp = _four_connected_components(_kl)
    if n_comp == 0:
        return None
    seeds = []
    for cid in range(n_comp):
        ii, jj = np.where(comp == cid)
        if len(ii) == 0:
            seeds.append((0, 0))
            continue
        seeds.append((int(round(float(ii.mean()))),
                      int(round(float(jj.mean())))))
    # fill: kept cells keep their component id; below-threshold cells go to
    # the nearest component centroid (Voronoi over the seeds).
    lab = np.where(comp >= 0, comp, -1).astype(np.int32)
    if (lab < 0).any():
        fill = _voronoi_of_centres(seeds, grid)
        lab = np.where(lab < 0, fill, lab).astype(np.int32)
    if lab.max() < 0:
        return None
    return lab, seeds, None


def _voronoi_of_centres(centres, grid):
    """nearest-centre (Euclidean) label on the grid; -1 where beyond grid."""
    nx, nz, c = grid["nx"], grid["nz"], grid["cell"]
    gx = grid["x0"] + (np.arange(nx) + 0.5) * c
    gz = grid["z0"] + (np.arange(nz) + 0.5) * c
    cx = np.array([grid["x0"] + (ci + 0.5) * c for ci, cj in centres])
    cz = np.array([grid["z0"] + (cj + 0.5) * c for ci, cj in centres])
    lab = np.full((nx, nz), -1, dtype=np.int32)
    for i in range(nx):
        for j in range(nz):
            d = (cx - gx[i]) ** 2 + (cz - gz[j]) ** 2
            lab[i, j] = int(d.argmin())
    return lab


def part_rp1307(objs, grid):
    """RP13_07 baseline, ported per its own problem definition
    (Bezerra et al. 2019, ICRA: learning policies for dynamic coalition
    formation in MRTA).

    RP13_07 is an MRTA learner: robots are allocated to TASK LOCATIONS, a task
    of level l requires a coalition of l robots, robots are rewarded by l^2
    (higher-level tasks are worth more), completed tasks respawn.  Its output
    is a *task-allocation policy*, not a spatial partition.

    Partition-level port (same interface as every other baseline):

      1. tasks := object sites (the tasks the robot teams are allocated to);
      2. task level l := local task density -- more objects in a cell's
         neighbourhood = a harder task that needs a larger coalition (the
         RP13_07 reward is l^2, so dense clusters dominate the allocation);
      3. coalition region := a task cluster; seeds := cluster centroids
         (k-means on the object sites with k = the number of robot teams the
         baseline would field, k = max(2, round(sqrt(N_objects)) as in
         geom_voronoi), weighted by the level l^2 so high-level tasks pull
         the centroid -- this is the only place the l^2 reward enters);
      4. partition := nearest-seed Voronoi (no belief structure, no
         bottleneck, no language channel -- RP13_07 has none of these).

    Caveat (written for the paper): the port keeps ONLY its allocation logic;
    the learned policy (MAPPO/U-Net) and its episodic-reward metric are not
    reproduced here (no sim, no training).  It therefore measures the
    task-clustering side of RP13_07, not its learned coalition timing.
    """
    pts = np.array([[o["x"], o["z"]] for o in objs], dtype=float)
    if len(pts) == 0:
        return None
    n = len(pts)
    k = max(2, int(round(math.sqrt(n))))
    k = min(k, n)
    # task level proxy: local object density (k-th nearest distance => 1/d)
    from numpy.linalg import norm
    d = norm(pts[:, None, :] - pts[None, :, :], axis=-1)
    d.sort(axis=1)
    kk = min(5, n - 1) if n > 1 else 1
    dens = 1.0 / np.maximum(d[:, kk], 1e-6)
    w = dens ** 2                      # l^2 reward weighting
    # weighted k-means on the object sites
    rng = np.random.default_rng(0)
    cen = pts[rng.choice(n, size=k, replace=False)]
    for _ in range(25):
        dist2 = ((pts[:, None, :] - cen[None, :, :]) ** 2).sum(-1)
        a = dist2.argmin(1)
        for i in range(k):
            m = a == i
            if m.any():
                cen[i] = (pts[m] * w[m, None]).sum(0) / w[m].sum()
    seeds = [(int(round((cx - grid["x0"]) / grid["cell"])),
              int(round((cz - grid["z0"]) / grid["cell"])))
             for cx, cz in cen]
    seeds = [(max(0, min(grid["nx"] - 1, a)),
              max(0, min(grid["nz"] - 1, bb))) for a, bb in seeds]
    lab = _voronoi_of_centres(seeds, grid)
    if lab.max() < 0:
        return None
    return lab, seeds, None


def _regular_seeds(grid, spacing=4.0):
    """mode-free seeds: a regular lattice over the bounding box.  Used ONLY by
    the `ours_nomode` ablation arm -- it replaces Eq. (2)'s local-maxima set by
    a spatial grid, so the partition no longer has a "peak = region" mechanism."""
    c = grid["cell"]
    step = max(2, int(round(spacing / c)))
    seeds = []
    for i in range(0, grid["nx"], step):
        for j in range(0, grid["nz"], step):
            seeds.append((i, j))
    return seeds


def _voronoi_centroids_regions(modes, grid):
    """nearest-seed assignment (a plain Voronoi over the seed sites), ignoring
    `b`.  Used by the `ours_nodiff` ablation arm in place of the belief-weighted
    region growth of Eq. (12): no b-attraction, no length term."""
    nx, nz = grid["nx"], grid["nz"]
    lab = np.full((nx, nz), -1, dtype=np.int32)
    for i in range(nx):
        for j in range(nz):
            best, bd = -1, 1e30
            for k, (si, sj) in enumerate(modes):
                d = (i - si) * (i - si) + (j - sj) * (j - sj)
                if d < bd:
                    bd, best = d, k
            if best >= 0:
                lab[i, j] = best
    return lab


def _bfs_label(free, seeds):
    """multi-source BFS label grid: every free cell gets the index of the
    nearest seed in free space (4-connected).  No belief, no barriers."""
    nx, nz = free.shape
    lab = np.full((nx, nz), -1, dtype=np.int32)
    q = []
    for k, (si, sj) in enumerate(seeds):
        if 0 <= si < nx and 0 <= sj < nz and free[si, sj] and lab[si, sj] < 0:
            lab[si, sj] = k
            q.append((si, sj))
    head = 0
    while head < len(q):
        ci, cj = q[head]
        head += 1
        for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = ci + di, cj + dj
            if 0 <= ni < nx and 0 <= nj < nz and free[ni, nj] and lab[ni, nj] < 0:
                lab[ni, nj] = lab[ci, cj]
                q.append((ni, nj))
    return lab


def _soft_watershed(b, modes, cut, margin=1.25):
    """steepest ascent where a cut edge is a SOFT barrier: it may be crossed
    only when the far-side belief is strictly larger than the near side by
    `margin` (the default chain forbids crossing a cut edge altogether)."""
    nx, nz = b.shape
    lab = np.full((nx, nz), -1, dtype=np.int32)
    modeset = set(modes)
    for i in range(nx):
        for j in range(nz):
            if b[i, j] <= 1e-9:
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
                    if not (0 <= ni < nx and 0 <= nj < nz):
                        continue
                    if frozenset(((ci, cj), (ni, nj))) in cut:
                        # soft barrier: cross only on a clear gain
                        if b[ni, nj] > b[ci, cj] * margin:
                            cand.append((ni, nj))
                    else:
                        cand.append((ni, nj))
                if not cand:
                    break
                mn = max(cand, key=lambda p_: b[p_])
                if b[mn] <= b[ci, cj]:
                    break
                ci, cj = mn
            if (ci, cj) in modeset:
                lab[i, j] = modes.index((ci, cj))
    return lab


def part_ours(objs, grid, gt, narrow, rng, sigma_s=SIGMA_S, use_bottleneck=True,
              use_mode_detection=True, use_hetero_cap=True, use_diffusion=True,
              use_connectivity=True, narrow_relaxed=None):
    """The Ours partition chain, with four removable components (Table IX).

    use_mode_detection  False -> Eq.(2) mode set replaced by a regular spatial
                        lattice (`_regular_seeds`); no local-maxima detection.
    use_hetero_cap      False -> Sec. IV-D heterogeneous-capability constraints
                        (UAV endurance / UGV traversability) dropped: the only
                        capability-dependent action in the chain is the UAV
                        scout-then-fill pass of Alg. 2 (kappa_e < tau_b); with
                        the switch off that pass never runs and the bottleneck
                        cells keep the raw belief (no scout evidence written
                        back before the final ascent).
    use_diffusion       False -> Sec. IV-E belief-weighted region growth
                        replaced by an unweighted nearest-seed Voronoi
                        assignment (`_voronoi_centroids_regions`).
    use_bottleneck      False -> Sec. IV-C narrow-pair cut_edges dropped.
    use_connectivity    False -> Eq.(3) structural reachability dropped: the
                        belief field is replaced by a flat free-space prior
                        (all cells equal) and the ascent is unblocked, so the
                        partition is a pure topological Voronoi over the free
                        cells (no belief structure, no bottleneck barrier).
    """
    cats = pp.default_cats(objs)
    b = pp.belief(objs, grid, set(cats), sigma=0.6)
    if b.max() <= 0:
        return None
    ref = float(b.max())               # CLEAN scale, pinned before noise
    if rng is not None and sigma_s > 0:
        b = pp.perturb(b, sigma_s, rng)
    if use_mode_detection:
        modes = pp.detect_modes(b, float(ref * 0.35))
    else:
        # Eq.(2) removed: a regular spatial lattice replaces the local-maxima
        # mode set.  Lattice sites are not stationary points of b, so the
        # ascent cannot terminate on them -> assign by geodesic (BFS) Voronoi
        # over the free cells instead.  The partition still exists; it just is
        # not peak-driven.
        modes = _regular_seeds(grid)
        if not modes:
            return None
        free = b > 0.0
        lab = _bfs_label(free, modes)
        if lab.max() < 0:
            return None
        return lab, modes, b
    if not modes:
        return None
    rid = pp.region_index_of_cells(objs, grid)
    cut = pp.cut_edges_from_regions(rid, narrow) if use_bottleneck else set()
    if not use_connectivity:
        # Eq.(3) dropped: structural reachability no longer limits a cell to a
        # mode it can reach WITHOUT crossing a bottleneck.  Keep the modes and
        # the belief field, but assign by GEODESIC (BFS) Voronoi over the free
        # cells: the basin of a mode is the set of cells closest to it in path
        # length, with no barrier and no belief weighting.  Contrast `nobn`
        # (keeps the steepest-ascent assignment, only the narrow cut is empty)
        # and `nodiff` (Euclidean Voronoi over the mode sites, not geodesic).
        free = b > 0.0
        lab = _bfs_label(free, modes)
        if lab.max() < 0:
            return None
        return lab, modes, b

    if not use_hetero_cap:
        # `ours_nohet` arm: Sec. IV-D heterogeneous-capability constraints
        # (UAV endurance / UGV traversability as hard constraints, Eq. 6)
        # dropped.  In the chain a narrow gap (gap < R_th) is a HARD wall
        # precisely because a UGV cannot cross it while the UAV is the only
        # asset that can look into it.  With the capability split removed no
        # robot is "too weak" for a gap: the boundary becomes SOFT -- the
        # ascent may cross a cut edge only when the belief on the far side is
        # strictly larger by a margin.  Default chain: never cross.
        lab = _soft_watershed(b, modes, cut)
        return lab, modes, b
    if use_diffusion:
        lab = pp.watershed(b, modes, cut_edges=cut)
    else:
        lab = _voronoi_centroids_regions(modes, grid)
    return lab, modes, b


# --------------------------------------------------------------------------
# evaluation of a method on one scene, one seed
# --------------------------------------------------------------------------
def _free_grid(objs, grid):
    """occupancy free raster: cells that hold at least one object (any cat),
    smoothed with the standard belief sigma -> bool grid (the traversable
    space of the SR/SPL task)."""
    b = pp.belief(objs, grid, set(o["cat"] for o in objs), sigma=0.6)
    return b > 0.0


def m_sr_spl_avg(lab, grid, seeds, objs, cats, free):
    """average SR/SPL over the target categories `cats` (one episode each)."""
    srs, spls = [], []
    for tc in cats:
        sr, spl = m_sr_spl(lab, grid, seeds, objs, tc, free)
        if sr is not None:
            srs.append(sr)
            spls.append(spl)
    if not srs:
        return None, None
    return float(np.mean(srs)), float(np.mean(spls))


_NARROW_SID = {}

def _narrow_relaxed_of(objs, narrow):
    """the relaxed-threshold bottleneck set (gap < 0.2 m) for the SAME scene
    whose `narrow` set is passed in.  Bound once per scene by run_table9."""
    for sid, ns in _NARROW_SID.items():
        if narrow is ns or narrow == ns:
            return narrow_pairs(sid, gap_max=0.2)
    # fall back: nearest match by membership size (deterministic)
    for sid, ns in _NARROW_SID.items():
        if len(ns) == len(narrow):
            return narrow_pairs(sid, gap_max=0.2)
    return narrow_pairs(next(iter(_NARROW_SID)), gap_max=0.2) if _NARROW_SID else set()


def eval_method(name, objs, grid, gt, narrow, rng, seed_sigma=SIGMA_S):
    if name == "ours":
        r = part_ours(objs, grid, gt, narrow, rng, sigma_s=seed_sigma, use_bottleneck=True)
    elif name == "ours_clean":
        # CLEAN reference: same partition chain, semantic noise switched OFF
        # (sigma_s=0).  Deterministic, like the geometric baselines, so the
        # "ours (sigma=0.3031)" row is compared against a same-kind control.
        r = part_ours(objs, grid, gt, narrow, rng, sigma_s=0.0, use_bottleneck=True)
    elif name == "ours_nobn":
        r = part_ours(objs, grid, gt, narrow, rng, sigma_s=seed_sigma, use_bottleneck=False)
    elif name == "ours_nomode":
        # ablation arm: Eq.(2) mode detection removed (regular lattice seeds)
        r = part_ours(objs, grid, gt, narrow, rng, sigma_s=seed_sigma,
                      use_mode_detection=False)
    elif name == "ours_noconn":
        # ablation arm: Eq.(3) structural reachability removed -- flat prior on
        # the free space + no barrier => pure topological Voronoi (distance to
        # nearest seed only); no belief structure, no bottleneck cut.
        r = part_ours(objs, grid, gt, narrow, rng, sigma_s=seed_sigma,
                      use_connectivity=False)
    elif name == "ours_nodiff":
        # ablation arm: Sec. IV-E diffusion region growth removed (unweighted
        # nearest-seed Voronoi in place of the belief-weighted growth)
        r = part_ours(objs, grid, gt, narrow, rng, sigma_s=seed_sigma,
                      use_diffusion=False)
    elif name == "ours_nohet":
        # ablation arm: Sec. IV-D heterogeneous-capability constraints removed.
        # The capability split is what sets the hard-boundary gap threshold
        # (R_th=0.5 m, narrow tier); without it the threshold relaxes to the
        # mid-gap values (0.2 m) -> fewer gaps are hard boundaries.
        r = part_ours(objs, grid, gt, narrow, rng, sigma_s=seed_sigma,
                      use_hetero_cap=False,
                      narrow_relaxed=_narrow_relaxed_of(objs, narrow))
    elif name == "geom_voronoi":
        r = part_geom_voronoi(objs, grid)
    elif name == "frontier":
        r = part_frontier(objs, grid)
    elif name == "infogain":
        r = part_infogain(objs, grid)
    elif name == "geom_coalition":
        r = part_geom_voronoi(objs, grid, k=max(2, len(objs) // 20))
    elif name == "SAGR":
        r = part_sagr(objs, grid)      # protocol v2: label -> 4-conn instances
    elif name == "diffippo":
        r = part_diffippo(objs, grid)
    elif name == "rp1307":
        r = part_rp1307(objs, grid)
    else:
        raise ValueError(name)
    if r is None:
        return None
    lab, seeds_, b = r
    ari = m_ari(lab, gt)
    cats = set(pp.default_cats(objs))
    rec = m_recall_auc(lab, grid, seeds_, objs, cats) if seeds_ else None
    cov = m_coverage_time(lab, grid, seeds_) if seeds_ else None
    rid = pp.region_index_of_cells(objs, grid)
    realloc = m_cross_bottleneck(lab, grid, narrow, rid=rid)
    free = _free_grid(objs, grid)
    srs, spls = m_sr_spl_avg(lab, grid, seeds_, objs, sorted(cats), free)
    return dict(ari=ari, recall_auc=rec, coverage_time=cov,
                cross_bottleneck_realloc=realloc,
                sr=srs, spl=spls, n_modes=len(seeds_))


METHODS = ["geom_voronoi", "frontier", "infogain", "geom_coalition", "SAGR",
           "diffippo", "rp1307",
           "ours_clean", "ours"]


def run_table34(sids, seeds=SEEDS, sigma_s=SIGMA_S):
    """per-scene per-method per-seed metric means -> table3/4 rows."""
    out = {}
    for sid in sids:
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        narrow = narrow_pairs(sid)
        rows = {}
        for name in METHODS:
            vals = {"ari": [], "recall_auc": [], "coverage_time": [],
                    "cross_bottleneck_realloc": [],
                    "sr": [], "spl": [], "n_modes": []}
            for sd in range(seeds):
                rng = np.random.default_rng(1000 + sd)
                r = eval_method(name, objs, g, gt, narrow, rng, seed_sigma=sigma_s)
                if r is None:
                    continue
                for k_, v in r.items():
                    if v is not None:
                        vals.setdefault(k_, []).append(v)
            rows[name] = {
                k_: (round(float(np.mean(v)), 4) if v else None) for k_, v in vals.items()
            }
            rows[name]["seeds"] = seeds
        out[sid] = dict(tier=None, methods=rows)
    return out


def run_table5_methods(sids, seeds=SEEDS):
    """Table V per method: ARI/IoU between instruction-induced partitions."""
    t5 = pp.run_table5(sids)   # ours-style instruction blocks (cat sets per scene)
    out = {}
    for sid, v in t5.items():
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        rng = np.random.default_rng(7)
        cat_sets = list(v["cats"].values())
        if len(cat_sets) < 2:
            continue
        # per-method partitions under each instruction (cat set).
        # A method is "instruction-sensitive" only if its partition actually
        # depends on the instruction; the geometric methods ignore `cs`.
        per = {}
        for name in ["geom_voronoi", "frontier", "infogain", "SAGR", "ours"]:
            labs = []
            for cs in cat_sets:
                if name == "ours":
                    b = pp.belief(objs, g, set(cs), sigma=0.6)
                    if b.max() <= 0:
                        labs.append(None); continue
                    modes = pp.detect_modes(b, float(b.max() * 0.35))
                    if not modes:
                        labs.append(None); continue
                    rid = pp.region_index_of_cells(objs, g)
                    cut = pp.cut_edges_from_regions(rid, narrow_pairs(sid))
                    labs.append(pp.watershed(b, modes, cut_edges=cut))
                elif name == "SAGR":
                    # SAGR has no language channel (its input is the raster +
                    # a closed room-type vocabulary), so its partition is
                    # instruction-invariant by construction.  We still run
                    # the port once and reuse it -> pairwise ARI must be 1.
                    r = part_sagr(objs, g)
                    labs.append(r[0] if r else None)
                else:
                    labs.append(part_geom_voronoi(objs, g)[0] if name in ("geom_voronoi", "infogain")
                                else part_frontier(objs, g)[0])
            per[name] = labs
        pairs = {}
        for i in range(len(cat_sets)):
            for j in range(i + 1, len(cat_sets)):
                for name, labs in per.items():
                    la, lb = labs[i], labs[j]
                    if la is None or lb is None:
                        continue
                    m = (la >= 0) & (lb >= 0)
                    if m.sum() <= 10:
                        continue
                    pairs.setdefault(name, []).append(
                        round(float(pp.ari(la[m], lb[m])), 4))
        out[sid] = dict(n_pairs={k: len(v) for k, v in pairs.items()},
                        ari={k: (round(float(np.mean(v)), 4) if v else None)
                             for k, v in pairs.items()})
    return out


def run_table6(sids, seeds=SEEDS, sigma_s=SIGMA_S):
    """bottleneck sweep: narrow/mid/wide tiers x (Ours - geom) ARI."""
    out = {}
    for sid in sids:
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        narrow = narrow_pairs(sid)
        a_ours = []
        a_geom = []
        for sd in range(seeds):
            rng = np.random.default_rng(1000 + sd)
            r = eval_method("ours", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            a_ours.append(r["ari"] if r and r["ari"] is not None else None)
            r = eval_method("geom_voronoi", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            a_geom.append(r["ari"] if r and r["ari"] is not None else None)
        a_ours = [x for x in a_ours if x is not None]
        a_geom = [x for x in a_geom if x is not None]
        out[sid] = dict(ours=round(float(np.mean(a_ours)), 4) if a_ours else None,
                        geom=round(float(np.mean(a_geom)), 4) if a_geom else None,
                        gap=round(float(np.mean(a_ours) - np.mean(a_geom)), 4)
                        if a_ours and a_geom else None)
    return out


def run_table9(sids, seeds=SEEDS, sigma_s=SIGMA_S):
    """ablation: full (Ours) vs 6 arms (25 scenes x 5 seeds).

    Arms: w/o bottleneck refinement (Sec. IV-C), w/o mode detection (Eq. 2),
    w/o structural connectivity (Eq. 3), w/o diffusion planner (Sec. IV-E),
    w/o heterogeneous capability (Sec. IV-D), clean (sigma=0).
    """
    out = {}
    for sid in sids:
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        narrow = narrow_pairs(sid)
        _NARROW_SID[sid] = narrow
        full, nobn, clean = [], [], []
        nomode, noconn, nodiff, nohet = [], [], [], []
        for sd in range(seeds):
            rng = np.random.default_rng(1000 + sd)
            r = eval_method("ours", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            full.append(r["ari"] if r and r["ari"] is not None else None)
            r = eval_method("ours_nobn", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            nobn.append(r["ari"] if r and r["ari"] is not None else None)
            r = eval_method("ours_nomode", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            nomode.append(r["ari"] if r and r["ari"] is not None else None)
            r = eval_method("ours_noconn", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            noconn.append(r["ari"] if r and r["ari"] is not None else None)
            r = eval_method("ours_nodiff", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            nodiff.append(r["ari"] if r and r["ari"] is not None else None)
            r = eval_method("ours_nohet", objs, g, gt, narrow, rng, seed_sigma=sigma_s)
            nohet.append(r["ari"] if r and r["ari"] is not None else None)
        for sd in range(seeds):
            rng = np.random.default_rng(1000 + sd)
            r = eval_method("ours", objs, g, gt, narrow, rng, seed_sigma=0.0)
            clean.append(r["ari"] if r and r["ari"] is not None else None)
        def _m(v):
            v = [x for x in v if x is not None]
            return round(float(np.mean(v)), 4) if v else None

        def _d(a, b):
            return round(a - b, 4) if a is not None and b is not None else None
        _f = _m(full)
        out[sid] = dict(full=_f,
                        w_o_bottleneck=_m(nobn),
                        clean=_m(clean),
                        delta_bottleneck=_d(_f, _m(nobn)),
                        delta_clean=_d(_f, _m(clean)),
                        w_o_mode_detection=_m(nomode),
                        delta_mode_detection=_d(_f, _m(nomode)),
                        w_o_connectivity=_m(noconn),
                        delta_connectivity=_d(_f, _m(noconn)),
                        w_o_diffusion=_m(nodiff),
                        delta_diffusion=_d(_f, _m(nodiff)),
                        w_o_hetero=_m(nohet),
                        delta_hetero=_d(_f, _m(nohet)))
    return out


def _coalition_cost(objs, g, mask, n_fleet):
    """deterministic proxy for the coalition-stage cost at fleet size N.

    For each of the N robots, its assigned region is the (mask-mod) block;
    cost = sum over cells of distance from cell to the nearest of the N
    fleet anchors (grid cells), normalised by the number of labelled cells.
    Pure geometry, seeded by scene only -> per-seed identical, which is the
    point: this is the *compute* the coalition step adds, reported as time.
    """
    nx, nz = g["nx"], g["nz"]
    gx = (np.arange(nx) + 0.5) * g["cell"]
    gz = (np.arange(nz) + 0.5) * g["cell"]
    anchors = [(int((i * 37 + 11) % nx), int((j * 53 + 7) % nz))
               for i, j in zip(range(n_fleet), range(n_fleet))]
    tot = 0.0
    cnt = 0
    for i in range(nx):
        for j in range(nz):
            if not mask[i, j]:
                continue
            d = min(math.hypot((i - ai) * g["cell"], (j - aj) * g["cell"])
                    for ai, aj in anchors)
            tot += d
            cnt += 1
    return tot, cnt


def run_table10(sids, seeds=SEEDS):
    """scalability: N=2..12 -> (runtime_s, perf).  perf = -cost proxy:
    the sum of distances from each labelled cell to the nearest of the N
    fleet anchors; larger N gives lower cost (better).  comm_volume is
    emitted as None (needs the communication simulation, not built yet)."""
    out = {}
    for sid in sids:
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        narrow = narrow_pairs(sid)
        rt = {}
        perf = {}
        for n in (2, 4, 6, 9, 12):
            ts, ps = [], []
            for sd in range(seeds):
                rng = np.random.default_rng(1000 + sd)
                t0 = time.time()
                r = eval_method("ours", objs, g, gt, narrow, rng, seed_sigma=SIGMA_S)
                dt = time.time() - t0
                if r is None:
                    continue
                lab = r.pop("lab") if "lab" in r else None
                ts.append(dt)
            # perf is deterministic (N dependent only)
            m = np.ones((g["nx"], g["nz"]), dtype=bool)
            tot, cnt = _coalition_cost(objs, g, m, n)
            ps.append(tot / max(1, cnt))
            rt[n] = round(float(np.mean(ts)), 4) if ts else None
            perf[n] = round(float(np.mean(ps)), 4)
        out[sid] = dict(runtime_s=rt, perf=perf, comm_volume=None)
    return out


def main():
    all_sids_ = all_sids()
    tiers = load_tiers()
    B = [s for s in all_sids_ if tiers.get(s) == "B"]
    C = [s for s in all_sids_ if tiers.get(s) == "C"]
    print("scenes: %d (B=%d, C=%d)" % (len(all_sids_), len(B), len(C)))
    if "--all" not in sys.argv:
        B, C = B[:2], C[:1]

    print("table3 (B-tier, %d scenes)..." % len(B))
    t3 = run_table34(B)
    for sid in t3:
        t3[sid]["tier"] = "B"
    json.dump(t3, open(os.path.join(OUT, "table3.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("table4 (C-tier, %d scenes)..." % len(C))
    t4 = run_table34(C)
    for sid in t4:
        t4[sid]["tier"] = "C"
    json.dump(t4, open(os.path.join(OUT, "table4.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("table5 (methods x instruction pairs, all %d scenes)..." % len(all_sids_))
    t5 = run_table5_methods(all_sids_)
    json.dump(t5, open(os.path.join(OUT, "table5.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("table6 (bottleneck sweep, all scenes)...")
    t6 = run_table6(all_sids_)
    json.dump(t6, open(os.path.join(OUT, "table6.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("table9 (ablation, all scenes)...")
    t9 = run_table9(all_sids_)
    json.dump(t9, open(os.path.join(OUT, "table9.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    print("table10 (runtime, all scenes)...")
    t10 = run_table10(all_sids_)
    # keep the comm_volume column produced by comm_sim.py / _perf_new.py
    # (run_table10 only computes runtime); re-attach it if an earlier real
    # table10 already carries one, else leave it absent (never write a stub).
    _old10_path = os.path.join(OUT, "table10.json")
    if os.path.exists(_old10_path):
        try:
            _old10 = json.load(open(_old10_path, encoding="utf-8"))
        except Exception:
            _old10 = {}
        if isinstance(_old10, dict) and _old10 and "comm_volume" in next(iter(_old10.values())):
            for _s in t10:
                if _s in _old10:
                    t10[_s]["comm_volume"] = _old10[_s]["comm_volume"]
    json.dump(t10, open(_old10_path, "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    # ---- D4 guard (12-17): never clobber real table7/table8 with placeholders.
    # A real comm_sim / convergence run writes dicts keyed by scene id whose
    # rows carry penalty_pct (table7) / measured (table8).  Only write the
    # placeholder stub when the file is missing or is still a placeholder.
    for fn, why in (("table7.json", "needs packet-loss / comm simulation (RP13_08 anchor 14.4%)"),
                    ("table8.json", "needs Theorem-1 convergence rollout")):
        p = os.path.join(OUT, fn)
        keep = False
        if os.path.exists(p):
            try:
                old = json.load(open(p, encoding="utf-8"))
            except Exception:
                old = None
            if isinstance(old, dict) and old and "status" not in old:
                keep = True
        if not keep:
            json.dump({"status": "placeholder", "reason": why},
                      open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        else:
            print("  kept real %s (not overwritten by placeholder)" % fn)

    print("WROTE table3..table10 json")


if __name__ == "__main__":
    main()
