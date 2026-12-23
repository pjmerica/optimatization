"""Benchmark: the published solver (reviews/or/model_v0.py) against bbteams/model.py, in one job.

  py reviews/or/bench.py --set slow_fluid     # or: fluid_rest, final
  py reviews/or/bench.py --cases 2021:fluid:strict:season:1 --variants new new_hints

Writes one CSV row per (case, variant) to reviews/or/bench_results.csv: seconds, MILPs, stage
values, whether values and roster equal the published ones. Hints are what run.py would pass in a
fresh full run: final-ADP rosters of the same season/rule/target (every slot), the strict roster
of the same slot for fall1, and lower slots of the same configuration.
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
import model_v0 as old  # noqa: E402
from bbteams import model as new  # noqa: E402
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RESULTS, RULES, picks_for_slot  # noqa: E402

SETS = {
    "slow_fluid": ["2025:fluid:strict:season:4", "2025:fluid:fall1:season:9", "2025:fluid:strict:season:2"],
    "fluid_rest": ["2024:fluid:strict:season:2", "2023:fluid:fall1:season:2", "2021:fluid:fall1:season:11",
                   "2021:fluid:strict:season:1", "2020:fluid:strict:season:7",
                   "2021:fluid:strict:week17:1", "2023:fluid:fall1:weeks15_17:6", "2025:fluid:strict:week17:5",
                   "2022:fluid:fall1:week17:10"],
    "job_a": ["2021:fluid:strict:week17:1", "2023:fluid:fall1:weeks15_17:6", "2025:fluid:strict:week17:5",
              "2022:fluid:fall1:week17:10", "2021:final:strict:week17:1", "2016:final:strict:season:10",
              "2023:final:strict:weeks15_17:3", "2010:final:fall1:season:2",
              "2021:fluid:strict:season:1", "2025:fluid:strict:season:4"],
    # the slow fluid cases not yet timed old-vs-new, and the four fast fluid cases of job_a
    "fluid_before_after": ["2024:fluid:strict:season:2", "2023:fluid:fall1:season:2", "2021:fluid:fall1:season:11",
                           "2020:fluid:strict:season:7"],
    "fluid_fast": ["2021:fluid:strict:week17:1", "2023:fluid:fall1:weeks15_17:6", "2025:fluid:strict:week17:5",
                   "2022:fluid:fall1:week17:10"],
    # the stratified sample of reviews/or/verify.py (26 cases)
    "sample": ["2008:final:strict:week17:1", "2009:final:fall1:season:10", "2012:final:strict:weeks15_17:6",
               "2013:final:fall1:week17:3", "2015:final:strict:season:7", "2017:final:fall1:weeks15_17:12",
               "2018:final:strict:week17:9", "2019:final:fall1:season:4",
               "2020:final:strict:week17:2", "2020:final:fall1:weeks15_17:11", "2020:final:strict:season:5",
               "2020:fluid:strict:week17:8", "2020:fluid:fall1:weeks15_17:1", "2020:fluid:fall1:season:12",
               "2021:final:fall1:week17:6", "2022:final:strict:weeks15_17:4", "2023:final:fall1:season:9",
               "2024:final:strict:week17:12", "2025:final:fall1:weeks15_17:2", "2025:final:strict:season:4",
               "2021:fluid:strict:weeks15_17:3", "2022:fluid:fall1:week17:10", "2023:fluid:strict:season:2",
               "2024:fluid:fall1:weeks15_17:7", "2025:fluid:strict:week17:5", "2025:fluid:fall1:season:9"],
    "final": ["2010:final:fall1:season:2", "2009:final:fall1:season:11", "2016:final:strict:season:10",
              "2025:final:strict:season:4", "2020:final:fall1:season:6", "2021:final:strict:week17:1",
              "2015:final:fall1:week17:7", "2023:final:strict:weeks15_17:3", "2018:final:strict:weeks15_17:9",
              "2012:final:strict:week17:4", "2024:final:fall1:weeks15_17:12", "2022:final:strict:season:8"],
}


def published(season, mode, rule, obj, slot, root=RESULTS):
    p = root / str(season) / f"{mode}_{rule}" / f"{obj}_slot{slot:02d}.json"
    return json.loads(p.read_text()) if p.exists() else None


def hints_for(prob, season, mode, rule, obj, slot):
    idx = {pid: j for j, pid in enumerate(prob.ids)}
    out = []
    srcs = [("final", rule, s) for s in range(1, 13) if mode != "final" or s != slot]
    if rule == "fall1":
        srcs.append((mode, "strict", slot))
    srcs += [(mode, rule, s) for s in range(1, slot)]
    for m, r, s in srcs:
        d = published(season, m, r, obj, s)
        if d is None or (m, r, s) == (mode, rule, slot):
            continue
        ros = [idx.get(p["player_id"]) for p in d["roster"]]
        if None not in ros:
            out.append(sorted(set(ros)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", nargs="*", default=[])
    ap.add_argument("--cases", nargs="*", default=[])
    ap.add_argument("--variants", nargs="*", default=["old", "new", "new_hints"])
    ap.add_argument("--out", default=str(HERE / "bench_results.csv"))
    a = ap.parse_args()
    cases = list(a.cases) + [c for s in a.set for c in SETS[s]]
    cache = {}
    new_file = not Path(a.out).exists()
    with open(a.out, "a", newline="") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["case", "variant", "seconds", "milps", "values", "published", "values_match",
                        "roster_match", "day", "published_day", "certified", "method", "stamp"])
        for c in cases:
            season, mode, rule, obj, slot = c.split(":")
            season, slot = int(season), int(slot)
            if (season, mode) not in cache:
                cache.clear()
                cache[(season, mode)] = load_problem(season, mode)
            prob = cache[(season, mode)]
            pub = published(season, mode, rule, obj, slot)
            picks, stages, slack = picks_for_slot(slot), OBJECTIVES[obj], RULES[rule]
            for v in a.variants:
                t = time.time()
                if v == "old":
                    sol = old.solve(prob, picks, stages, slack=slack)
                    cert, meth = "", "v0"
                else:
                    hints = hints_for(prob, season, mode, rule, obj, slot) if "hints" in v else None
                    sol = new.solve(prob, picks, stages, slack=slack, hints=hints)
                    cert, meth = sol.certified, sol.method
                sec = time.time() - t
                vals = [round(x, 2) for x in sol.stage_values]
                ros = sorted(prob.ids[j] for j in sol.roster)
                pros = sorted(p["player_id"] for p in pub["roster"])
                row = [c, v, round(sec, 2), sol.nodes, vals, pub["stage_values"],
                       all(abs(x - y) < 0.005 for x, y in zip(vals, pub["stage_values"])),
                       ros == pros, prob.days[sol.day], pub["draft_day"], cert, meth, time.strftime("%H:%M:%S")]
                w.writerow(row); f.flush()
                print(*row, flush=True)


if __name__ == "__main__":
    main()
