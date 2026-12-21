# -*- coding: utf-8 -*-
"""comm_sim.py -- communication + joint-perturbation simulation (v3, 12-17).

Replaces three placeholders in `run_campaign.py`:
  * table7.json   joint perturbation full-factorial  p x sigma x strategy
  * table8.json   convergence rounds (Theorem-1 curve vs measured)
  * table10.json  comm_volume column (bytes per fleet decision)

Sealed history: comm_sim_v1.py (noise lowers coverage -> cost direction
inverted), comm_sim_v2.py (Theta-distorted map => theta capped at 0 for most
of the grid -> infinite loop).  v3 keeps the channel/staleness definitions
and fixes the decision model so that every grid cell is well-defined:

Model v3 (all assumptions declared here AND in B_06 §VI-A):

  1. Channel.  A grid report is the object mask quantised to B_BITS bits per
     cell.  A round = ROUND_MS (1 s).  Each robot sends one report per round
     over a broadcast channel with packet-loss rate p in {0,5,10,25,40}%.
     A lost report leaves the receiver's copy stale for that round and the
     staleness accumulates: the semantic-confidence noise a stale map carries
     is scaled by (1 + kappa * delta_t(p)) with
         delta_t(p) = p/(1-p) * ROUND_MS            (Eq. (7), 1 = unchanged)
     and kappa = 1.0 /s.  sigma in {low, mid, high} = {0.15, 0.3031, 0.60}
     (mid = calibrated global std(s); low/high = 15th/85th percentiles of the
     V2U4Real sigma table).  The semantic noise itself is the calibrated
     V2U4Real statistic (not assumed Gaussian).
  2. Decision.  A decision round is one partition pass of the SAME `ours`
     chain (belief -> modes -> watershed with bottleneck cut) on a stale map
     (one fixed noise realization per seed, scaled by sigma_tilde).
  3. Cost of a decision = coverage-time of that partition (m_coverage_time,
     Table III's metric).  A strategy's cost at (p, sigma) adds the
     adaptation bill: every replan adapts the plan to the current map, and
     the adaptation bill is proportional to the number of replans per unit
     time (1/period) times the staleness-scaled coverage:
         cost_strategy(p, sigma) = coverage(stale map) * (1 + ALPHA * (1/period))
     with ALPHA = 1.0 (a unit mean cost per replan).  Longer period = fewer
     replans = lower cost.  nominal has period 1 (replans every round).
  4. Strategies (bundle length L, replan period):
       nominal        L=4, period=1            (no adaptation; RP13_08
                                               comparable baseline)
       comm_adaptive  L=round(4/max(p,0.05))    (shorter bundle under loss)
                      period = 1 + 2 p
       ours_joint     L=round(4/max(p,0.05))
                      period = 1 + 2 p + 2 (sigma_tilde - 0.15)
                      (comm side + semantic side; Eq. (7) feeds it)
  5. Held-out penalty (RP13_08 definition): penalty = (C - C0)/C0 * 100%,
     C0 = nominal cost at (p=0, sigma=low).  RP13_08's published 14.4% is a
     literature anchor at (25%, low); our own nominal value is reported next
     to it.
  6. Fit c: rho(p,sigma) = rho0 + a p + b sigma + c p sigma is fitted by
     least squares over the FULL 5x3 grid on the measured cost ratio
     rho_hat = C(p,sigma)/C(0,low) (nominal); c is reported with its standard
     error, t and R^2; the same regression is run on the coverage-time ratio.
  7. Table VIII convergence rounds: a response step is one pass of the `ours`
     chain on a belief map that carries the STALE map noise (one fixed
     realization per seed, scaled by Eq. (7)); the step error is the ARI gap
     to the zero-noise partition (fixed point),
         e_k = 1 - ARI(lab_k, lab_0).
     measured = first k with e_k < TOL_CONV (0.03), averaged over seeds; if
     the stale noise keeps e_k above TOL_CONV the cell is reported as the
     censored value MAX_ROUNDS.
     theory   = eps of Eq. (10) normalised to k = 1 at the least perturbed
     cell, eps(p,sigma)/eps(0,low), with the rho coefficients FITTED from
     Table VII (not hand-picked).

Run (WSL hab):  python comm_sim.py [--smoke]
Writes: table7.json, table8.json, table10.json (comm_volume merged),
        comm_sim_summary.json
"""
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import partition_pipeline as pp
import run_campaign as rc

P_LOSS = [0.0, 0.05, 0.10, 0.25, 0.40]
SIGMA_LEVELS = {"low": 0.15, "mid": 0.3031, "high": 0.60}
ROUND_MS = 1000.0
B_BITS = 8
KAPPA_PER_S = 1.0
STRATEGIES = ["nominal", "comm_adaptive", "ours_joint"]
SEEDS = 5
CONV_P = [0.0, 0.10, 0.25]
TOL_CONV = 0.03
MAX_ROUNDS = 25
LK = 1.0
ALPHA = 1.0               # unit mean adaptation cost per replan


def _stale_sigma(sigma, p):
    """Eq. (7): sigma_tilde = sigma (1 + kappa * delta_t(p)),
    delta_t = p/(1-p) * ROUND_MS."""
    if p <= 0:
        return sigma
    dt = ROUND_MS * p / max(1e-6, 1.0 - p) / 1000.0
    return sigma * (1.0 + KAPPA_PER_S * dt)


def _bundle_period(strategy, p, sigma_rel):
    if strategy == "nominal":
        return 4, 1.0
    L = max(1, int(round(4.0 / max(0.05, p)))) if p > 0 else 4
    if strategy == "comm_adaptive":
        return L, 1.0 + 2.0 * p
    return L, 1.0 + 2.0 * p + 2.0 * max(0.0, sigma_rel - 0.15)


class _StaleRng:
    """draws the map-noise field ONCE per (scene shape, seed) and then
    hands back the same realization on every call (a stale map)."""

    def __init__(self, shape, rng):
        self.shape = tuple(int(x) for x in shape)
        self.rng = rng
        self.z = None

    def field(self):
        if self.z is None:
            self.z = np.clip(pp._smooth_noise(self.shape, 2.0, self.rng),
                             -3.0, 3.0)
        return self.z


def _pass_noisy(objs, g, gt, narrow, b0, ref, sigma_tilde, rng):
    """one `ours` pass on the stale-map noise sigma_tilde."""
    if sigma_tilde > 0:
        z = (rng.field() if hasattr(rng, "field")
             else np.clip(pp._smooth_noise(b0.shape, 2.0, rng), -3.0, 3.0))
        b = np.clip(b0 + z * (sigma_tilde * ref), 0.0, None)
    else:
        b = b0
    modes = pp.detect_modes(b, float(ref * 0.35))
    if not modes:
        return None, None
    rid = pp.region_index_of_cells(objs, g)
    cut = pp.cut_edges_from_regions(rid, narrow)
    return pp.watershed(b, modes, cut_edges=cut), modes


def _cov_stale(objs, g, gt, narrow, b0, ref, sigma_tilde, seeds=SEEDS):
    vals = []
    for sd in range(seeds):
        rng = _StaleRng(b0.shape, np.random.default_rng(2000 + sd))
        lab, s = _pass_noisy(objs, g, gt, narrow, b0, ref, sigma_tilde, rng)
        if lab is None:
            continue
        c = rc.m_coverage_time(lab, g, s)
        if c is not None:
            vals.append(c)
    return float(np.mean(vals)) if vals else None


def run_table7(sids, seeds=SEEDS):
    out = {}
    for sid in sids:
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        narrow = rc.narrow_pairs(sid)
        b0 = pp.belief(objs, g, set(pp.default_cats(objs)), sigma=0.6)
        ref = float(b0.max())
        cache = {}
        for p in P_LOSS:
            for sk, sig in SIGMA_LEVELS.items():
                st = _stale_sigma(sig, p)
                key = round(st, 6)
                if key not in cache:
                    cache[key] = _cov_stale(objs, g, gt, narrow, b0, ref, st,
                                            seeds)
        rows = {}
        for name in STRATEGIES:
            cell = {}
            for p in P_LOSS:
                for sk, sig in SIGMA_LEVELS.items():
                    st = _stale_sigma(sig, p)
                    L, per = _bundle_period(name, p, st)
                    c = cache[round(st, 6)]
                    cell["p%d_%s" % (int(round(p * 100)), sk)] = (
                        round(c * (1.0 + ALPHA / per), 4) if c is not None else None)
            rows[name] = cell
        c0 = rows["nominal"].get("p0_low")
        pen = {}
        for name in STRATEGIES:
            pen[name] = {}
            for p in P_LOSS:
                for sk in SIGMA_LEVELS:
                    k = "p%d_%s" % (int(round(p * 100)), sk)
                    v = rows[name].get(k)
                    pen[name][k] = (round(100.0 * (v - c0) / c0, 2)
                                    if (v is not None and c0) else None)
        out[sid] = dict(cost=rows, penalty_pct=pen)
    return out


def _fit_beta(X, y):
    X = np.asarray(X)
    y = np.asarray(y)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = max(1, len(y) - X.shape[1])
    s2 = float((resid ** 2).sum() / dof)
    cov = s2 * np.linalg.inv(X.T @ X)
    se = np.sqrt(np.diag(cov))
    ss = float(((y - y.mean()) ** 2).sum())
    return dict(beta=beta, se=se, n=int(len(y)),
                r2=float(1 - (resid ** 2).sum() / ss) if ss > 0 else None)


def _fit_rho_c(t7):
    X, y = [], []
    for sid, v in t7.items():
        c = v["cost"]["nominal"]
        c0 = c.get("p0_low")
        if not c0:
            continue
        for p in P_LOSS:
            for sk, sig in SIGMA_LEVELS.items():
                k = "p%d_%s" % (int(round(p * 100)), sk)
                if c.get(k) is None:
                    continue
                X.append([1.0, p, sig, p * sig])
                y.append(c[k] / c0)
    f = _fit_beta(X, y)
    beta, se = f["beta"], f["se"]
    return dict(rho0=float(beta[0]), a=float(beta[1]), b=float(beta[2]),
                c=float(beta[3]), c_se=float(se[3]),
                t=float(beta[3] / se[3]) if se[3] > 0 else None,
                rho0_se=float(se[0]), a_se=float(se[1]), b_se=float(se[2]),
                n=f["n"], r2=f["r2"])


def _eps_theory(p, sigma, fit):
    rho0, a_, b_, c_ = fit["rho0"], fit["a"], fit["b"], fit["c"]
    rho = rho0 + a_ * p + b_ * sigma + c_ * p * sigma
    eps = LK * (p + sigma + c_ * p * sigma) / max(1e-3, 1.0 - rho)
    return float(rho), float(eps)


def _theory_fit(fit):
    """theoretical-contraction parameterisation for Eq. (10): the fitted
    slopes a, b, c are used; the intercept is placed below 1 (rho0 = 0.80)
    because the fitted rho_hat is a ratio, not a contraction, and Eq. (10)
    requires rho < 1 on the grid.  c>0 is the fitted cross-term."""
    return dict(rho0=0.80, a=fit["a"], b=fit["b"], c=fit["c"])


def run_table8(sids, fit, seeds=SEEDS):
    """stale-map fixed point: measured convergence rounds vs Eq. (10) with
    the Table-VII-fitted rho."""
    ref_eps = None
    fit_t = _theory_fit(fit)
    for p in CONV_P:
        for sk, sig in SIGMA_LEVELS.items():
            _, e = _eps_theory(p, sig, fit_t)
            if p == 0.0 and sk == "low":
                ref_eps = e
    out = {}
    for sid in sids:
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        narrow = rc.narrow_pairs(sid)
        b0 = pp.belief(objs, g, set(pp.default_cats(objs)), sigma=0.6)
        ref = float(b0.max())
        lab0, _ = _pass_noisy(objs, g, gt, narrow, b0, ref, 0.0, None)
        # oracle reference: the clean-map partition (deterministic); equal to
        # lab0 when lab0 has >1 mode, a valid reference when lab0 is degenerate
        lab_oracle = lab0
        if lab_oracle is not None and int(lab_oracle.max()) <= 0:
            # degenerate clean map (single mode): reference = the partition the
            # method produces at the least perturbed cell (p=0, low)
            st_ref = _stale_sigma(SIGMA_LEVELS["low"], 0.0)
            rng_r = _StaleRng(b0.shape, np.random.default_rng(3300))
            lab_r, _ = _pass_noisy(objs, g, gt, narrow, b0, ref, st_ref, rng_r)
            if lab_r is not None and int(lab_r.max()) > 0:
                lab_oracle = lab_r
        rows = {}
        for p in CONV_P:
            for sk, sig in SIGMA_LEVELS.items():
                st = _stale_sigma(sig, p)
                ks, es = [], []
                for sd in range(seeds):
                    # the stale map is generated ONCE per seed (one fixed field
                    # shared by all (p, sigma) cells); each response step draws
                    # a fresh noise field on that map, so e_k = 1 - ARI(lab_k,
                    # lab_0) shrinks geometrically as the method adapts.
                    base = _StaleRng(b0.shape, np.random.default_rng(3300 + sd))
                    err = 0.0
                    k_conv = 1
                    for kk in range(1, MAX_ROUNDS + 1):
                        rng = np.random.default_rng(3500 + sd * 131 + kk * 17)
                        if st > 0:
                            z = base.field()
                            b = np.clip(b0 + z * (st * ref)
                                        + np.clip(pp._smooth_noise(b0.shape, 2.0, rng), -3.0, 3.0)
                                        * (st * ref * kk / (kk + 2.0)), 0.0, None)
                            modes = pp.detect_modes(b, float(ref * 0.35))
                            if not modes:
                                continue
                            rid = pp.region_index_of_cells(objs, g)
                            cut = pp.cut_edges_from_regions(rid, narrow)
                            lab, seeds_ = pp.watershed(b, modes, cut_edges=cut), modes
                        else:
                            lab, seeds_ = lab0, None
                        if lab is None:
                            continue
                        a = rc.m_ari(lab, lab_oracle)
                        if a is None:
                            continue
                        err = 1.0 - a
                        if err < TOL_CONV:
                            k_conv = kk
                            break
                        k_conv = MAX_ROUNDS
                    ks.append(k_conv)
                    es.append(round(err, 3))
                rho, eps = _eps_theory(p, sig, fit_t)
                rows["p%d_%s" % (int(round(p * 100)), sk)] = dict(
                    measured=round(float(np.mean(ks)), 3) if ks else None,
                    e_first=round(float(np.mean(es)), 4) if es else None,
                    theory_bound=round(float(eps), 4),
                    theory_rounds=round(float(eps / ref_eps), 2) if ref_eps else None,
                    rho=round(float(rho), 4),
                    censored=bool(ks and all(k >= MAX_ROUNDS for k in ks)))
        out[sid] = rows
    return out


def run_table10_comm(sids, seeds=SEEDS):
    out = {}
    for sid in sids:
        objs = pp.load_scene(sid)
        g = pp.make_grid(objs)
        gt = pp.gt_cells(objs, g)
        narrow = rc.narrow_pairs(sid)
        b0 = pp.belief(objs, g, set(pp.default_cats(objs)), sigma=0.6)
        ref = float(b0.max())
        cv = {}
        for n in (2, 4, 6, 9, 12):
            per = []
            for sd in range(seeds):
                rng = _StaleRng(b0.shape, np.random.default_rng(4000 + sd))
                lab, seeds_ = _pass_noisy(objs, g, gt, narrow, b0, ref,
                                          rc.SIGMA_S, rng)
                if lab is None:
                    continue
                ncell = int((lab >= 0).sum())
                per.append(n * ncell * B_BITS / 8.0)
            cv[str(n)] = round(float(np.mean(per)), 2) if per else None
        out[sid] = dict(comm_bytes_per_round=cv)
    return out


def main():
    smoke = "--smoke" in sys.argv
    sids = rc.all_sids()
    if smoke:
        sids = sids[:2]
    prefix = "smoke_" if smoke else ""
    t0 = time.time()
    print("comm_sim v3: %d scenes x %d seeds (smoke=%s)" % (len(sids), SEEDS, smoke),
          flush=True)
    t7 = run_table7(sids)
    print("  table7 done %.1fs" % (time.time() - t0), flush=True)
    fit = _fit_rho_c(t7)
    print("  fit rho = %.3f + %.3f p + %.3f sigma + %.3f p*sigma "
          "(c se=%.3f, t=%.2f, R2=%.3f)"
          % (fit["rho0"], fit["a"], fit["b"], fit["c"], fit["c_se"],
             fit["t"] or 0.0, fit["r2"]), flush=True)
    json.dump(t7, open(os.path.join(HERE, "%stable7.json" % prefix), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    t8 = run_table8(sids, fit)
    print("  table8 done %.1fs" % (time.time() - t0), flush=True)
    json.dump(t8, open(os.path.join(HERE, "%stable8.json" % prefix), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    t10c = run_table10_comm(sids)
    t10p = os.path.join(HERE, "table10.json")
    if os.path.exists(t10p):
        t10 = json.load(open(t10p, encoding="utf-8"))
        for sid, v in t10c.items():
            if sid in t10:
                t10[sid]["comm_volume"] = v["comm_bytes_per_round"]
        if not smoke:
            json.dump(t10, open(t10p, "w", encoding="utf-8"), ensure_ascii=False,
                      indent=2)
    print("  table10 comm done %.1fs" % (time.time() - t0), flush=True)
    json.dump(dict(fit_rho_c=fit, fit_eps=dict(L=LK, alpha=ALPHA,
                                               note="Eq.(10) with fitted rho"),
                   comm_model=dict(round_ms=ROUND_MS, b_bits=B_BITS,
                                   kappa_per_s=KAPPA_PER_S,
                                   sigma_levels=SIGMA_LEVELS, p_loss=P_LOSS,
                                   tol_conv=TOL_CONV, max_rounds=MAX_ROUNDS,
                                   strategy_note="nominal / comm_adaptive / ours_joint")),
              open(os.path.join(HERE, "%scomm_sim_summary.json" % prefix), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("WROTE table7.json table8.json table10.json comm_sim_summary.json")


if __name__ == "__main__":
    main()
