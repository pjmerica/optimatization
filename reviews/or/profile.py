"""Where does a case's time go? Model build vs each MILP stage solve, fluid block evaluations.

  py reviews/or/profile.py 2010 final fall1 season 2  [2021 fluid strict week17 1 ...]
"""
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bbteams import model as M  # noqa: E402
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RULES, picks_for_slot  # noqa: E402

T = defaultdict(float)
C = defaultdict(int)
LOG = []
_init, _solve = M.Model.__init__, M.Model.solve_stage


def init(self, *a, **k):
    t = time.time(); _init(self, *a, **k); T["build"] += time.time() - t; C["build"] += 1


def solve_stage(self, k, locked, extra, ub_x, *a, **kw):
    t = time.time(); out = _solve(self, k, locked, extra, ub_x, *a, **kw)
    dt = time.time() - t
    T[f"stage{k}"] += dt; C[f"stage{k}"] += 1
    LOG.append((k, round(dt, 2), int(ub_x.sum()), len(extra), round(out[0], 2)))
    return out


M.Model.__init__, M.Model.solve_stage = init, solve_stage
args = sys.argv[1:]
cache = {}
for i in range(0, len(args), 5):
    season, mode, rule, obj, slot = int(args[i]), args[i + 1], args[i + 2], args[i + 3], int(args[i + 4])
    if (season, mode) not in cache:
        t = time.time(); cache[(season, mode)] = load_problem(season, mode)
        print(f"load {season} {mode}: {time.time() - t:.1f}s")
    prob = cache[(season, mode)]
    T.clear(); C.clear(); LOG.clear()
    t = time.time()
    sol = M.solve(prob, picks_for_slot(slot), OBJECTIVES[obj], slack=RULES[rule])
    tot = time.time() - t
    print(f"{season} {mode} {rule} {obj} slot{slot}: {tot:.1f}s values={[round(v, 2) for v in sol.stage_values]} "
          f"evals={sol.nodes} day={prob.days[sol.day]}")
    print("   ", {k: (round(v, 2), C[k]) for k, v in T.items()})
    if len(LOG) <= 40:
        print("    (stage, sec, players allowed, hall rows, value):", LOG)
    else:
        print("    first 40 of", len(LOG), LOG[:40])
