"""Does a MIP start (warm start) help? 2016 strict season slot 10 (16 s cold).

  py reviews/or/warm.py
"""
import sys
import time
from pathlib import Path

import highspy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hslog import av, highs_for, model  # noqa: E402  (solves once cold, prints its log)

h = highs_for(model, av)
t = time.time(); h.run(); cold = time.time() - t
x_opt = np.array(h.getSolution().col_value)
opt = -h.getInfo().objective_function_value
print(f"cold {cold:.1f}s opt {opt:.2f}")


def start(x, effort=None):
    h = highs_for(model, av)
    if effort is not None:
        h.setOptionValue("mip_heuristic_effort", effort)
    s = highspy.HighsSolution()
    s.col_value = list(x); s.value_valid = True
    h.setSolution(s)
    t = time.time(); h.run()
    info = h.getInfo()
    return time.time() - t, -info.objective_function_value, info.mip_node_count


roster = [j for j in range(model.n) if x_opt[j] > 0.5]
xs = np.zeros(model.nv); xs[roster] = 1          # x only: HiGHS must complete y itself
for eff in (None, 0.0, 0.02):
    print("optimal x+y start, effort", eff, start(x_opt, eff))
    print("optimal x only start, effort", eff, start(xs, eff))
# a worse start: drop the roster's best scorer
P = np.array([model.prob.pts[w] for w in sorted(model.prob.pts)]).T
worst = list(roster); worst.remove(max(roster, key=lambda j: P[j].sum()))
xw = np.zeros(model.nv); xw[worst] = 1
for eff in (None, 0.0):
    print("start without best player, effort", eff, start(xw, eff))
