"""Prototype: the same MILP through highspy (HiGHS 1.13) with different settings, against scipy (HiGHS 1.8).

  py reviews/or/proto.py
"""
import sys
import time
from pathlib import Path

import highspy
import numpy as np
from scipy.sparse import coo_matrix

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RULES, picks_for_slot  # noqa: E402
from bbteams.model import LOCK_TOL, Model, availability, solve_day_block  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import SPAN  # noqa: E402


def keep_mask(prob, avail_row, picks):
    P = np.array([prob.pts[w] for w in sorted(prob.pts)]).T
    last = np.searchsorted(np.sort(picks), avail_row, side="right")
    last[~np.isfinite(avail_row)] = 0
    n = len(prob.ids)
    order = sorted(range(n), key=lambda j: (-P[j].sum(), -last[j], j))
    kept = {p: [] for p in SPAN}
    keep = np.zeros(n, bool)
    for j in order:
        if last[j] == 0:
            continue
        pos = prob.pos[j]
        cnt = 0
        for k in kept[pos]:
            if last[k] >= last[j] and (P[k] >= P[j]).all():
                cnt += 1
                if cnt >= SPAN[pos]:
                    break
        if cnt < SPAN[pos]:
            kept[pos].append(j); keep[j] = True
    return keep


def solve_hs(model, avail_row, opts, dom=False, warm=True, upto=None):
    rows_h = model.legality_rows(avail_row)
    ub_x = (np.isfinite(avail_row) & (avail_row >= model.picks[0])).astype(float)
    if dom:
        ub_x = ub_x * keep_mask(model.prob, avail_row, model.picks)
    r0, c0, v0, lo0, hi0, rr = model.base
    vals, x = [], None
    last = len(model.stages) if upto is None else upto
    for k in range(last):
        rows, cols, vv, lo, hi, r = list(r0), list(c0), list(v0), list(lo0), list(hi0), rr
        for cidx, cval, up in rows_h:
            rows.extend([r] * len(cidx)); cols.extend(cidx); vv.extend(cval); lo.append(-np.inf); hi.append(up); r += 1
        for kk, val in enumerate(vals):
            vec = model.stage_vecs[kk]; nz = np.flatnonzero(vec)
            rows.extend([r] * len(nz)); cols.extend(nz.tolist()); vv.extend(vec[nz].tolist())
            lo.append(val - LOCK_TOL); hi.append(np.inf); r += 1
        A = coo_matrix((vv, (rows, cols)), shape=(r, model.nv)).tocsc()
        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        h.setOptionValue("threads", 1)
        for o, v in opts.items():
            h.setOptionValue(o, v)
        lp = highspy.HighsLp()
        lp.num_col_, lp.num_row_ = model.nv, r
        lp.col_cost_ = -model.stage_vecs[k]
        lp.col_lower_ = np.zeros(model.nv)
        ub = np.ones(model.nv); ub[: model.n] = ub_x
        lp.col_upper_ = ub
        lp.row_lower_ = np.array(lo, float); lp.row_upper_ = np.array(hi, float)
        lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_ = A.indptr; lp.a_matrix_.index_ = A.indices; lp.a_matrix_.value_ = A.data
        integ = [highspy.HighsVarType.kContinuous] * model.nv
        for j in range(model.n):
            integ[j] = highspy.HighsVarType.kInteger
        lp.integrality_ = integ
        h.passModel(lp)
        if warm and x is not None:
            s = highspy.HighsSolution(); s.col_value = list(x); s.value_valid = True
            h.setSolution(s)
        h.run()
        st = h.getModelStatus()
        assert st == highspy.HighsModelStatus.kOptimal, st
        x = np.array(h.getSolution().col_value)
        vals.append(-h.getInfo().objective_function_value)
    return vals, [j for j in range(model.n) if x[j] > 0.5]


cases = [(2010, "final", "fall1", "season", 2), (2009, "final", "strict", "season", 10),
         (2016, "final", "strict", "season", 10), (2025, "final", "strict", "season", 4),
         (2021, "final", "strict", "season", 1), (2021, "final", "strict", "week17", 1),
         (2015, "final", "fall1", "week17", 7), (2023, "final", "strict", "weeks15_17", 3)]
variants = {
    "hs_default": dict(opts={"mip_rel_gap": 1e-9}),
    "hs_absgap": dict(opts={"mip_rel_gap": 0.0, "mip_abs_gap": 0.019}),
    "hs_absgap_dom": dict(opts={"mip_rel_gap": 0.0, "mip_abs_gap": 0.019}, dom=True),
}
cache = {}
for season, mode, rule, obj, slot in cases:
    prob = cache.setdefault((season, mode), load_problem(season, mode))
    picks = picks_for_slot(slot)
    av = availability(prob.adp, RULES[rule])[0]
    model = Model(prob, picks, OBJECTIVES[obj])
    t = time.time(); v0, r0, _, _ = solve_day_block(model, av); t0 = time.time() - t
    line = f"{season} {rule} {obj} s{slot}: scipy {t0:.1f}s {[round(v, 2) for v in v0]}"
    for name, kw in variants.items():
        t = time.time(); v, r = solve_hs(model, av, **kw); tt = time.time() - t
        same = "same" if sorted(r) == sorted(r0) else "OTHER ROSTER"
        ok = all(abs(a - b) < 0.01 for a, b in zip(v, v0))
        line += f" | {name} {tt:.1f}s {'ok' if ok else [round(x, 2) for x in v]} {same}"
    print(line, flush=True)
