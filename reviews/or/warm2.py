"""HiGHS log with an optimal MIP start, and the effect of a few HiGHS options.

  py reviews/or/warm2.py
"""
import sys
import time
from pathlib import Path

import highspy
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.argv.append("--quiet")
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RULES, picks_for_slot  # noqa: E402
from bbteams.model import Model, availability  # noqa: E402

import hslog_lib as L  # noqa: E402

prob = load_problem(2016, "final")
picks = picks_for_slot(10)
av = availability(prob.adp, RULES["strict"])[0]
model = Model(prob, picks, OBJECTIVES["season"])
h = L.highs_for(model, av)
h.run()
x_opt = np.array(h.getSolution().col_value)


def run(opts, x=None, log=False):
    h = L.highs_for(model, av, log=log)
    for o, v in opts.items():
        h.setOptionValue(o, v)
    if x is not None:
        s = highspy.HighsSolution(); s.col_value = list(x); s.value_valid = True
        h.setSolution(s)
    t = time.time(); h.run(); info = h.getInfo()
    return round(time.time() - t, 1), round(-info.objective_function_value, 2), info.mip_node_count


print("warm, log:")
run({}, x_opt, log=True)
for opts in ({"mip_allow_restart": False}, {"presolve": "off"}, {"mip_detect_symmetry": False},
             {"mip_pool_soft_limit": 1000}, {"mip_lp_age_limit": 5}, {"simplex_strategy": 4},
             {"mip_heuristic_run_rins": False, "mip_heuristic_run_rens": False, "mip_heuristic_run_root_reduced_cost": False,
              "mip_heuristic_run_zi_round": False, "mip_heuristic_run_shifting": False}):
    try:
        print(opts, "cold", run(opts), "warm", run(opts, x_opt), flush=True)
    except Exception as e:  # unknown option
        print(opts, "error", e)
