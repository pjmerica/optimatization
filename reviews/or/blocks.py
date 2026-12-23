"""Which part of a fluid block solve costs what? Re-solve the stage-1 blocks the published search
solved, with: scipy (HiGHS 1.8) / highspy (HiGHS 1.13), with or without a cutoff row at the
answer's value, with or without a MIP start.

  py reviews/or/blocks.py 2021 strict season 1
"""
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import model_v0 as old  # noqa: E402
from bbteams import model as new  # noqa: E402
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RULES, picks_for_slot  # noqa: E402

season, rule, obj, slot = int(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4])
prob = load_problem(season, "fluid")
picks, stages, slack = picks_for_slot(slot), OBJECTIVES[obj], RULES[rule]
avail = new.availability(prob.adp, slack)

blocks = []
_orig = old.solve_day_block


def rec(model, avail_row, time_limit=None, upto=None, locked=None):
    t = time.time()
    out = _orig(model, avail_row, time_limit, upto, locked)
    if not locked:
        blocks.append((avail_row.copy(), time.time() - t, out[0][0]))
    return out


old.solve_day_block = rec
sol = old.solve(prob, picks, stages, slack=slack)
answer, R = sol.stage_values[0], sol.roster
print(f"answer {answer:.2f}, {len(blocks)} stage-1 blocks, old total {sum(b[1] for b in blocks):.1f}s")
model = new.Model(prob, picks, stages)
tot = {}
for row, t_old, v_old in blocks:
    line = f"block bound {v_old:8.2f} old {t_old:5.1f}s"
    for name, use_hs, cut, start in (("scipy", False, False, False), ("scipy+cut", False, True, False),
                                     ("hs", True, False, False), ("hs+cut", True, True, False),
                                     ("hs+cut+start", True, True, True)):
        new.USE_HIGHSPY = use_hs
        t = time.time()
        v, r, s, g = new.solve_day_block(model, row, upto=1, cutoff=[answer] if cut else None,
                                         start=R if start else None)
        dt = time.time() - t
        tot[name] = tot.get(name, 0) + dt
        line += f" | {name} {dt:5.1f}s {'cut' if v is None else f'{v[0]:.2f}'}"
    print(line, flush=True)
print("totals:", {k: round(v, 1) for k, v in tot.items()})
