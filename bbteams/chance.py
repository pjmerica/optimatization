"""Prototype: the best team whose whole draft plan works with at least a given chance.

Each drafted player j is assigned one of the slot's picks i (binary y[j, i]); the plan works if every
player is still on the board at his pick. Treating those events as independent, the plan's chance is
prod S_j(p_i), so "chance >= tau" is linear in log space:

    sum_{j,i} y[j, i] * log10 S_j(p_i) >= log10 tau
    sum_i y[j, i] = x[j]            (every drafted player gets one pick)
    sum_j y[j, i] <= 1              (every pick is used once)

The lineup part is bbteams.model.Model's, used as is (its rows and stage objective); only columns
are added. Without the chance row this is the p0 rule (any player at any pick at which he was ever
still available), so the frontier runs from "the luckiest draft" to "a plan that usually works".
Independence overstates the chance a little (bbteams.availability.simulate_roster measures the
real joint chance under the draft simulator).
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .model import Model, Problem


def solve_chance(prob: Problem, picks: list[int], weeks: list[int], Srows: np.ndarray,
                 log10_tau: float | None, min_s: float = 1e-4, time_limit: float | None = 300):
    """Maximise the points of `weeks` subject to plan chance >= 10**log10_tau (None = no limit).
    Srows: (n x 218) survival per player of prob (rows of availability.survival_for).
    Returns (value, roster indices, {player: pick}, log10 chance of the plan)."""
    model = Model(prob, picks, [weeks])
    n, nv = model.n, model.nv
    rows, cols, vals, lo, hi, r = model.base
    rows, cols, vals, lo, hi = list(rows), list(cols), list(vals), list(lo), list(hi)
    pool = np.asarray(prob.adp[0]) > 0
    pairs = []
    for j in np.flatnonzero(pool):
        for i, p in enumerate(picks):
            s = Srows[j, p]
            if s >= min_s:
                pairs.append((j, i, np.log10(s)))
    ny = len(pairs)
    nt = nv + ny

    def add(cidx, cval, lower, upper):
        nonlocal r
        rows.extend([r] * len(cidx)); cols.extend(cidx); vals.extend(cval)
        lo.append(lower); hi.append(upper); r += 1
    by_j, by_i = {}, {}
    for k, (j, i, _) in enumerate(pairs):
        by_j.setdefault(j, []).append(nv + k)
        by_i.setdefault(i, []).append(nv + k)
    for j, ks in by_j.items():
        add(ks + [int(j)], [1.0] * len(ks) + [-1.0], 0.0, 0.0)
    for i, ks in by_i.items():
        add(ks, [1.0] * len(ks), -np.inf, 1.0)
    if log10_tau is not None:
        add([nv + k for k in range(ny)], [pairs[k][2] for k in range(ny)], log10_tau, np.inf)
    A = coo_matrix((vals, (rows, cols)), shape=(r, nt)).tocsr()
    ub = np.ones(nt)
    ub[:n] = 0.0
    ub[list(by_j)] = 1.0
    integ = np.zeros(nt)
    integ[:n] = 1
    integ[nv:] = 1
    c = np.zeros(nt)
    c[:nv] = -model.stage_vecs[0]
    opts = {"mip_rel_gap": 1e-9}
    if time_limit:
        opts["time_limit"] = time_limit
    res = milp(c, constraints=LinearConstraint(A, lo, hi), integrality=integ, bounds=Bounds(np.zeros(nt), ub),
               options=opts)
    if res.x is None:
        return None
    x = res.x
    roster = [j for j in range(n) if x[j] > 0.5]
    plan = {pairs[k][0]: picks[pairs[k][1]] for k in range(ny) if x[nv + k] > 0.5}
    logp = float(sum(pairs[k][2] for k in range(ny) if x[nv + k] > 0.5))
    return float(-res.fun), roster, plan, logp, res.status == 0
