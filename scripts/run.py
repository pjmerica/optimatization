"""Run the best-possible-draft search ("the sim").

One case = season x ADP mode x rule x draft slot x objective. Each answer is re-checked with the
plain lineup scorer and draft-legality check in bbteams/lineup.py before it is written.
Finished cases are skipped, so the run can be stopped and restarted at any time.

  py scripts/run.py --seasons 2021 --slots 1 --objectives week17        # one quick case
  py scripts/run.py                                                     # everything
  py scripts/run.py --workers 4                                         # in parallel
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

# numpy's BLAS reserves memory for every core (about 530 MB a process on an 8-core machine);
# one thread needs about 80 MB and the solver does not use BLAS threads anyway.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from bbteams.build import ALWAYS, load_problem, season_dir  # noqa: E402
from bbteams.config import (ADP_MODES, OBJECTIVES, RESULTS, ROUNDS, RULES, SEASONS, TEAMS,  # noqa: E402
                            WEEKS, adp_source, picks_for_slot)
from bbteams.lineup import assign_picks, best_lineup, is_draftable  # noqa: E402
from bbteams.model import availability, legal_on, solve  # noqa: E402
from bbteams.scoring import season_complete  # noqa: E402


@lru_cache(maxsize=8)
def problem(season: int, mode: str):
    return load_problem(season, mode)


@lru_cache(maxsize=8)
def names(season: int) -> dict:
    p = pd.read_parquet(season_dir(season) / "players.parquet")
    return dict(zip(p.player_id, p.name))


OUT = RESULTS                        # --out changes it (e.g. a scratch folder for a test run)


def out_path(season, mode, rule, slot, obj, root: Path | None = None) -> Path:
    return (root or OUT) / str(season) / f"{mode}_{rule}" / f"{obj}_slot{slot:02d}.json"


def previous(season: int, mode: str, rule: str, slot: int, obj: str) -> dict | None:
    """This case's earlier result, from --out first, then results/."""
    for root in dict.fromkeys([OUT, RESULTS]):
        p = out_path(season, mode, rule, slot, obj, root)
        try:
            return json.loads(p.read_text())
        except (OSError, ValueError):
            continue
    return None


def hint_rosters(prob, season: int, mode: str, rule: str, slot: int, obj: str) -> list[list[int]]:
    """Rosters already found: this case's earlier answer first, then related cases (any slot,
    final ADP, strict for +1 round), to give the fluid search a starting incumbent. A hint never
    changes a stage value (the search is exact either way). Among exactly tied teams the first
    one offered is kept, so a re-run reports the earlier team whenever it is still optimal."""
    idx = {pid: j for j, pid in enumerate(prob.ids)}
    paths = [out_path(season, mode, rule, slot, obj, root) for root in dict.fromkeys([OUT, RESULTS])]
    for root in dict.fromkeys([OUT, RESULTS]):
        for m in dict.fromkeys([mode, "final"]):
            for r in dict.fromkeys([rule, "strict"]):
                paths += [out_path(season, m, r, s, obj, root) for s in range(1, TEAMS + 1)]
    out = []
    for p in dict.fromkeys(paths):
        if not p.exists():
            continue
        try:
            ros = [idx.get(x["player_id"]) for x in json.loads(p.read_text())["roster"]]
        except (ValueError, KeyError):
            continue
        if None not in ros and sorted(ros) not in out:
            out.append(sorted(ros))
    return out


def keep_day(prob, sol, prev: dict | None, picks, slack) -> int:
    """The draft day to report. The search reports the latest day the team is legal on; if the
    earlier result has the same team and that team is legal on its day, that day is kept (the
    team's score does not depend on the day)."""
    if not prev or prev.get("draft_day") not in prob.days:
        return sol.day
    if sorted(x["player_id"] for x in prev.get("roster", [])) != sorted(prob.ids[j] for j in sol.roster):
        return sol.day
    d = prob.days.index(prev["draft_day"])
    return d if legal_on(availability(prob.adp[d:d + 1], slack)[0], sol.roster, picks) else sol.day


def run_case(season: int, mode: str, rule: str, slot: int, obj: str, time_limit: float | None,
             use_hints: bool = True) -> dict:
    prob = problem(season, mode)
    picks = picks_for_slot(slot)
    stages = OBJECTIVES[obj]
    slack = RULES[rule]
    # fluid only: a related team legal on some day is a starting incumbent for the block search
    hints = hint_rosters(prob, season, mode, rule, slot, obj) if use_hints and mode == "fluid" else None
    sol = solve(prob, picks, stages, slack=slack, time_limit=time_limit, hints=hints)
    if use_hints:
        sol.day = keep_day(prob, sol, previous(season, mode, rule, slot, obj), picks, slack)
    R = sol.roster
    day_adp = prob.adp[sol.day]

    # independent re-check -----------------------------------------------------------------
    assert all(day_adp[j] > 0 for j in R), "roster uses a player outside the pool that day"
    assert is_draftable([float(day_adp[j]) for j in R], picks, slack), "roster is not draftable"
    weekly, lineups = {}, {}
    for w in WEEKS:
        tot, chosen = best_lineup([(prob.ids[j], prob.pos[j], float(prob.pts[w][j])) for j in R])
        weekly[w] = round(tot, 2)
        lineups[w] = chosen
    exact = [round(sum(weekly[w] for w in ws), 2) for ws in stages]
    diffs = [round(e - v, 2) for e, v in zip(exact, sol.stage_values)]
    # a certified answer is scored exactly as Underdog scores it; anything else would be a bug
    assert all(d <= 0.011 for d in diffs), f"exact score above solver value: {diffs}"
    assert not sol.certified or all(abs(d) < 0.005 for d in diffs), f"certified but off by {diffs}"

    nm = names(season)
    by_pid = {prob.ids[j]: j for j in R}
    roster = []
    for pick, pid in assign_picks([(prob.ids[j], float(day_adp[j])) for j in R], picks):
        j = by_pid[pid]
        a = float(day_adp[j])
        rnd = (pick - 1) // TEAMS + 1
        roster.append({
            "pick": pick, "round": rnd, "player_id": pid, "name": nm.get(pid, pid), "pos": prob.pos[j],
            "adp": None if a >= ALWAYS else round(a, 2),
            "points": {w: round(float(prob.pts[w][j]), 2) for w in WEEKS},
            "started": [w for w in WEEKS if any(p == pid for p, _ in lineups[w])],
        })
    empty = ROUNDS - len(R)
    return {
        "season": season, "adp_mode": mode, "rule": rule, "slot": slot, "objective": obj,
        "adp_source": adp_source(season), "draft_day": prob.days[sol.day],
        "stages": stages, "stage_values": exact, "solver_values": [round(v, 2) for v in sol.stage_values],
        "weekly": weekly, "season_total": round(sum(weekly.values()), 2),
        "roster": roster, "open_picks": empty,
        "open_picks_note": "any available player; they add nothing in weeks 1-17" if empty else "",
        "status": sol.status, "mip_gaps": sol.gaps, "seconds": round(sol.seconds, 1),
        "certified": sol.certified, "lineup_model": sol.method, "milps": sol.nodes,
    }


def _task(args):
    season, mode, rule, slot, obj, tl, out, use_hints = args
    global OUT
    OUT = out
    t = time.time()
    res = run_case(season, mode, rule, slot, obj, tl, use_hints)
    if not res["certified"]:
        print(f"WARNING {args[:5]}: not certified optimal (status {res['status']})", flush=True)
    p = out_path(season, mode, rule, slot, obj)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(res, indent=1))
    tmp.replace(p)
    return args, time.time() - t, res["stage_values"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", type=int, nargs="*", default=SEASONS)
    ap.add_argument("--modes", nargs="*", default=list(ADP_MODES))
    ap.add_argument("--rules", nargs="*", default=list(RULES))
    ap.add_argument("--slots", type=int, nargs="*", default=list(range(1, TEAMS + 1)))
    ap.add_argument("--objectives", nargs="*", default=list(OBJECTIVES))
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--time-limit", type=float, default=None, help="seconds per solver stage")
    ap.add_argument("--redo", action="store_true", help="re-run finished cases")
    ap.add_argument("--out", type=Path, default=RESULTS, help="results folder (default results/)")
    ap.add_argument("--no-hints", action="store_true",
                    help="ignore earlier results: no starting teams for the fluid search, and the "
                         "reported day is the search's own (latest legal day)")
    a = ap.parse_args()
    global OUT
    OUT = a.out

    tasks = []
    for s in a.seasons:
        if not (season_dir(s) / "players.parquet").exists():
            print(f"{s}: no data yet - run scripts/get_data.py --seasons {s}")
            continue
        if not season_complete(s):
            print(f"{s}: skipped - nflverse does not have every team's week {WEEKS[-1]} yet "
                  f"(then: py scripts/get_data.py --seasons {s}, and run again)")
            continue
        for mode in a.modes:
            if mode == "fluid" and adp_source(s) == "ffc":
                continue                         # FFC gives one final ADP only
            for rule in a.rules:
                for obj in a.objectives:
                    for slot in a.slots:
                        if a.redo or not out_path(s, mode, rule, slot, obj).exists():
                            tasks.append((s, mode, rule, slot, obj, a.time_limit, a.out, not a.no_hints))
    print(f"{len(tasks)} cases to run")
    if a.workers <= 1:
        for t in tasks:
            args, sec, vals = _task(t)
            print(f"{args[:5]}  {vals}  {sec:.1f}s", flush=True)
    else:
        with ProcessPoolExecutor(a.workers) as ex:
            for f in as_completed([ex.submit(_task, t) for t in tasks]):
                args, sec, vals = f.result()
                print(f"{args[:5]}  {vals}  {sec:.1f}s", flush=True)


if __name__ == "__main__":
    main()
