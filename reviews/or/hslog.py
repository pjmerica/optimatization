"""HiGHS log of one slow final case, and how objective_bound (a cutoff) behaves.

  py reviews/or/hslog.py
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
from bbteams.model import Model, availability  # noqa: E402


def highs_for(model, avail_row, k=0, log=False, cutoff=None):
    rows_h = model.legality_rows(avail_row)
    ub_x = (np.isfinite(avail_row) & (avail_row >= model.picks[0])).astype(float)
    r0, c0, v0, lo0, hi0, r = model.base
    rows, cols, vv, lo, hi = list(r0), list(c0), list(v0), list(lo0), list(hi0)
    for cidx, cval, up in rows_h:
        rows.extend([r] * len(cidx)); cols.extend(cidx); vv.extend(cval); lo.append(-np.inf); hi.append(up); r += 1
    A = coo_matrix((vv, (rows, cols)), shape=(r, model.nv)).tocsc()
    h = highspy.Highs()
    h.setOptionValue("output_flag", log)
    h.setOptionValue("threads", 1)
    h.setOptionValue("mip_rel_gap", 1e-9)
    if cutoff is not None:
        h.setOptionValue("objective_bound", -cutoff)
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = model.nv, r
    lp.col_cost_ = -model.stage_vecs[k]
    lp.col_lower_ = np.zeros(model.nv)
    ub = np.ones(model.nv); ub[: model.n] = ub_x
    lp.col_upper_ = ub
    lp.row_lower_ = np.array(lo, float); lp.row_upper_ = np.array(hi, float)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = A.indptr; lp.a_matrix_.index_ = A.indices; lp.a_matrix_.value_ = A.data
    lp.integrality_ = [highspy.HighsVarType.kInteger] * model.n + [highspy.HighsVarType.kContinuous] * (model.nv - model.n)
    h.passModel(lp)
    return h


prob = load_problem(2016, "final")
picks = picks_for_slot(10)
av = availability(prob.adp, RULES["strict"])[0]
model = Model(prob, picks, OBJECTIVES["season"])
h = highs_for(model, av, log=True)
t = time.time(); h.run(); print("time", time.time() - t)
opt = -h.getInfo().objective_function_value
print("opt", opt)
for cut in (opt + 0.01, opt - 0.01, opt - 5, opt - 15):
    h = highs_for(model, av, cutoff=cut)
    t = time.time(); h.run()
    info = h.getInfo()
    print(f"cutoff {cut:.2f}: status {h.modelStatusToString(h.getModelStatus())} obj {-info.objective_function_value:.2f} "
          f"dual {-info.mip_dual_bound:.2f} primal_status {info.primal_solution_status} {time.time() - t:.1f}s nodes {info.mip_node_count}")
