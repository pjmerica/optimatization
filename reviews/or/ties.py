"""Is the best team unique? How much is each starter worth? (OR review, 2026-12-23)

For each case:
  - bench players: rostered players who never start in weeks 1-17 (any legal player could take
    their pick without changing a stage value: the team is one of many tied teams);
  - runner-up: forbid the exact set of starters (at least one must go) and solve again: the best
    team with a different set of starters, and how far behind it is (0 = a tie);
  - for week 17 targets, each starter's price: the stage-1 loss when he alone is forbidden.

  py reviews/or/ties.py 2021:final:strict:week17:1 ...
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RULES, WEEKS, picks_for_slot  # noqa: E402
from bbteams.lineup import best_lineup  # noqa: E402
from bbteams.model import Model, availability, solve_day_block  # noqa: E402


def starters(prob, R):
    s = set()
    for w in WEEKS:
        _, ch = best_lineup([(prob.ids[j], prob.pos[j], float(prob.pts[w][j])) for j in R])
        s |= {pid for pid, _ in ch if prob.pts[w][prob.ids.index(pid)] != 0}
    return sorted(prob.ids.index(p) for p in s)


def main():
    cache = {}
    for c in sys.argv[1:]:
        season, mode, rule, obj, slot = c.split(":")
        season, slot = int(season), int(slot)
        prob = cache.setdefault((season, mode), load_problem(season, mode))
        assert prob.adp.shape[0] == 1, "final ADP only"
        picks, stages = picks_for_slot(slot), OBJECTIVES[obj]
        av = availability(prob.adp, RULES[rule])[0]
        model = Model(prob, picks, stages)
        vals, R, _, _ = solve_day_block(model, av)
        S = starters(prob, R)
        bench = [prob.ids[j] for j in R if j not in S]
        rows = model.legality_rows(av)
        ub = (np.isfinite(av) & (av >= model.picks[0])).astype(float)
        # runner-up with a different set of starters
        nogood = rows + [(S, [1.0] * len(S), float(len(S) - 1))]
        v2 = []
        for k in range(len(stages)):
            v, x, st, _ = model.solve_stage(k, v2, nogood, ub)
            v2.append(model.roster_value([j for j in range(model.n) if x[j] > 0.5], k))
        out = {"case": c, "values": vals, "starters": len(S), "bench_never_start": len(bench),
               "runner_up": v2, "runner_up_gap": [round(a - b, 2) for a, b in zip(vals, v2)]}
        if obj == "week17":
            price = {}
            for j in S:
                u = ub.copy(); u[j] = 0.0
                v, x, st, _ = model.solve_stage(0, [], rows, u)
                if model.roster_value([i for i in range(model.n) if x[i] > 0.5], 0) < vals[0] - 0.005:
                    price[prob.ids[j]] = round(vals[0] - model.roster_value(
                        [i for i in range(model.n) if x[i] > 0.5], 0), 2)
            out["week17_starters_that_matter"] = len(price)
            out["week17_price_max"] = max(price.values()) if price else 0.0
        print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
