"""Extra availability rules, solved with the published model, written to results_alpha/ (final ADP only).

Rules (each a single cutoff pick per player, so bbteams.model runs unchanged with slack 0):
  p50, p80, ...  empirical: a player can be taken at pick p if he was still on the board at p in at
                 least alpha of BBM's drafts at the close (bbteams.availability; 2021-2025 only)
  slack{N}       published final ADP + N picks (sensitivity: slack6, slack18, slack24, ...)
  unlisted{N}    final ADP, but every player with ADP over N counts as available at any pick: what
                 an FFC-style list that ends at pick N (2008-2019) does to a BBM season
  rounds         ADP rebuilt from the drafted round only, as 2020 has to be:
                 12 x (mean round - 1) + 6.5 (216 if only ever taken in round 18), same window
  meanpick       ADP = the mean pick in the same window (where players really went, not the
                 ADP Underdog displayed); with `rounds` it splits the 2020 error into its two parts

  py scripts/run_alpha.py --seasons 2024 2025 --rules p50 p80
  py scripts/run_alpha.py --seasons 2025 --rules slack6 --objectives week17 --slots 1 2

Each answer is re-checked like run.py's (plain lineup scorer, pick-by-pick legality). Output:
results_alpha/{season}/final_{rule}/{objective}_slot{NN}.json, same fields as results/ plus, per
pick, the published ADP and the empirical chance he was still there (S).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from bbteams import availability as av  # noqa: E402
from bbteams.build import load_problem, season_dir  # noqa: E402
from bbteams.config import OBJECTIVES, ROUNDS, TEAMS, WEEKS, picks_for_slot  # noqa: E402
from bbteams.lineup import assign_picks, best_lineup, is_draftable  # noqa: E402
from bbteams.model import Problem, solve  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "results_alpha"


def rounds_adp(season: int, base: Problem, keys, share, exact: bool = False) -> np.ndarray:
    """ADP from the drafted round only (the 2020 method) over the final window's picks; with
    exact=True the plain mean pick instead (to separate rounding from mean-pick vs displayed ADP)."""
    rnd = (np.arange(av.PICKS + 1) - 1) // TEAMS + 1
    kix = {k: i for i, k in enumerate(keys)}
    out = np.zeros(len(base.ids))
    for c, (pid, a) in enumerate(zip(base.ids, base.adp[0])):
        if a <= 0:
            continue
        if pid not in kix:
            out[c] = 216.0
            continue
        s = share[kix[pid], 1:]
        if s.sum() <= 0:
            out[c] = 216.0
            continue
        if exact:
            out[c] = float((s * np.arange(1, av.PICKS + 1)).sum() / s.sum())
            continue
        mr = float((s * rnd[1:]).sum() / s.sum())
        out[c] = 216.0 if mr >= 18 else TEAMS * (mr - 1) + (TEAMS + 1) / 2
    return out


def build_problem(season: int, rule: str):
    """(problem with ADP := cutoff, slack, base problem, S rows or None)."""
    base = load_problem(season, "final")
    if rule.startswith("p"):
        alpha = int(rule[1:]) / 100
        prob, base = av.alpha_problem(season, alpha)
        return prob, 0.0, base
    if rule.startswith("slack"):
        return base, float(rule[5:]), base
    if rule.startswith("unlisted"):
        cut = float(rule[8:])
        a = base.adp[0].copy()
        a[a > cut] = 999.0
        return Problem(base.ids, base.pos, base.pts, a[None, :], base.days), 0.0, base
    if rule in ("rounds", "meanpick"):
        _, keys, share, _ = av.final_survival(season)
        a = rounds_adp(season, base, keys, share, exact=rule == "meanpick")
        return Problem(base.ids, base.pos, base.pts, a[None, :], base.days), 0.0, base
    raise ValueError(rule)


def run_case(season, rule, slot, obj, prob, slack, base, Srows, names) -> dict:
    picks = picks_for_slot(slot)
    stages = OBJECTIVES[obj]
    sol = solve(prob, picks, stages, slack=slack)
    R = sol.roster
    cut = prob.adp[0]
    assert all(cut[j] > 0 for j in R)
    assert is_draftable([float(cut[j]) for j in R], picks, slack), "not draftable"
    weekly, lineups = {}, {}
    for w in WEEKS:
        tot, chosen = best_lineup([(prob.ids[j], prob.pos[j], float(prob.pts[w][j])) for j in R])
        weekly[w] = round(tot, 2)
        lineups[w] = chosen
    exact = [round(sum(weekly[w] for w in ws), 2) for ws in stages]
    assert all(e - v <= 0.011 for e, v in zip(exact, sol.stage_values))
    by_pid = {prob.ids[j]: j for j in R}
    roster = []
    for pick, pid in assign_picks([(prob.ids[j], float(cut[j]) + slack) for j in R], picks):
        j = by_pid[pid]
        e = {"pick": pick, "round": (pick - 1) // TEAMS + 1, "player_id": pid, "name": names.get(pid, pid),
             "pos": prob.pos[j], "cutoff": round(float(cut[j]) + slack, 2),
             "adp": round(float(base.adp[0][j]), 2),
             "points": {w: round(float(prob.pts[w][j]), 2) for w in WEEKS},
             "started": [w for w in WEEKS if any(p == pid for p, _ in lineups[w])]}
        if Srows is not None:
            e["S"] = round(float(Srows[j, pick]), 4)
        roster.append(e)
    return {"season": season, "adp_mode": "final", "rule": rule, "slot": slot, "objective": obj,
            "draft_day": prob.days[0], "stages": stages, "stage_values": exact,
            "solver_values": [round(v, 2) for v in sol.stage_values], "weekly": weekly,
            "season_total": round(sum(weekly.values()), 2), "roster": roster, "open_picks": ROUNDS - len(R),
            "status": sol.status, "seconds": round(sol.seconds, 1)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", type=int, nargs="+", required=True)
    ap.add_argument("--rules", nargs="+", required=True)
    ap.add_argument("--slots", type=int, nargs="*", default=list(range(1, TEAMS + 1)))
    ap.add_argument("--objectives", nargs="*", default=list(OBJECTIVES))
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()
    for season in a.seasons:
        names = dict(pd.read_parquet(season_dir(season) / "players.parquet")[["player_id", "name"]].values)
        keys = S = None
        if season >= 2021:
            _, keys, _, S = av.final_survival(season)
        for rule in a.rules:
            prob, slack, base = build_problem(season, rule)
            Srows = av.survival_for(prob.ids, keys, S) if S is not None else None
            for obj in a.objectives:
                for slot in a.slots:
                    p = OUT / str(season) / f"final_{rule}" / f"{obj}_slot{slot:02d}.json"
                    if p.exists() and not a.redo:
                        continue
                    t = time.time()
                    res = run_case(season, rule, slot, obj, prob, slack, base, Srows, names)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(json.dumps(res, separators=(",", ":")))
                    print(f"{season} {rule} {obj} slot {slot}: {res['stage_values']}  {time.time() - t:.1f}s", flush=True)


if __name__ == "__main__":
    main()
