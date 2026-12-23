"""Root LP gap of the published model and how many players a dominance rule would remove.

  py reviews/or/analyze.py
"""
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RULES, picks_for_slot  # noqa: E402
from bbteams.model import Model, availability, solve_day_block  # noqa: E402

SPAN = {"QB": 1, "RB": 3, "WR": 4, "TE": 2}


def dominated(prob, avail_row, picks):
    """Greedy dominance removal: j goes if >= SPAN[pos] kept same-position players have points >= in
    every week and are available at every pick j is."""
    P = np.array([prob.pts[w] for w in sorted(prob.pts)]).T          # n x W
    last = np.searchsorted(np.sort(picks), avail_row, side="right")  # picks available (count)
    last[~np.isfinite(avail_row)] = 0
    n = len(prob.ids)
    order = sorted(range(n), key=lambda j: (-P[j].sum(), -last[j], j))
    kept = {p: [] for p in SPAN}
    removed = 0
    for j in order:
        if last[j] == 0:
            removed += 1
            continue
        pos = prob.pos[j]
        cnt = 0
        for k in kept[pos]:
            if last[k] >= last[j] and (P[k] >= P[j]).all():
                cnt += 1
                if cnt >= SPAN[pos]:
                    break
        if cnt >= SPAN[pos]:
            removed += 1
        else:
            kept[pos].append(j)
    return n - removed, int((last > 0).sum())


def lp_bound(model, avail_row, k=0):
    rows = model.legality_rows(avail_row)
    r0, c0, v0, lo, hi, r = model.base
    rows_, cols_, vals_, lo_, hi_ = list(r0), list(c0), list(v0), list(lo), list(hi)
    for cidx, cval, up in rows:
        rows_.extend([r] * len(cidx)); cols_.extend(cidx); vals_.extend(cval); lo_.append(-np.inf); hi_.append(up); r += 1
    A = coo_matrix((vals_, (rows_, cols_)), shape=(r, model.nv)).tocsr()
    ub = np.ones(model.nv)
    ub[: model.n] = (np.isfinite(avail_row) & (avail_row >= model.picks[0])).astype(float)
    t = time.time()
    res = linprog(-model.stage_vecs[k], A_ub=A, b_ub=np.array(hi_), bounds=list(zip(np.zeros(model.nv), ub)),
                  method="highs")
    return -res.fun, time.time() - t


if __name__ == "__main__":
    cases = [(2010, "final", "fall1", "season", 2), (2009, "final", "strict", "season", 10),
             (2016, "final", "strict", "season", 10), (2021, "final", "strict", "season", 1),
             (2021, "final", "strict", "week17", 1), (2021, "final", "strict", "weeks15_17", 6),
             (2025, "final", "strict", "season", 4), (2025, "final", "fall1", "season", 9),
             (2020, "final", "strict", "season", 3), (2023, "final", "fall1", "week17", 12)]
    cache = {}
    for season, mode, rule, obj, slot in cases:
        prob = cache.setdefault((season, mode), load_problem(season, mode))
        picks = picks_for_slot(slot)
        av = availability(prob.adp, RULES[rule])[0]
        model = Model(prob, picks, OBJECTIVES[obj])
        t = time.time()
        vals, roster, st, g = solve_day_block(model, av, upto=1)
        tm = time.time() - t
        lp, tl = lp_bound(model, av)
        kept, avail_n = dominated(prob, av, picks)
        print(f"{season} {rule} {obj} slot{slot}: MIP {vals[0]:.2f} ({tm:.1f}s)  LP {lp:.2f} ({tl:.1f}s) "
              f"gap {100 * (lp - vals[0]) / vals[0]:.2f}%   players available {avail_n}, kept after dominance {kept}",
              flush=True)
