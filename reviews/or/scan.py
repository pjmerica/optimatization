"""Scan published results and the processed data for things the solver's claims rest on.

  py reviews/or/scan.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bbteams.build import load_problem  # noqa: E402

res = sorted((ROOT / "results").glob("*/*/*.json"))
print("result files:", len(res))
bad_status, gaps, diffs, opens, secs = [], [], [], [], []
by_mode = Counter()
for p in res:
    d = json.loads(p.read_text())
    by_mode[(d["adp_mode"], d["rule"])] += 1
    if any(s != "optimal" for s in d["status"]):
        bad_status.append((p, d["status"]))
    if any((g or 0) > 1e-9 for g in d["mip_gaps"]):
        gaps.append((p, d["mip_gaps"]))
    df = [round(a - b, 2) for a, b in zip(d["stage_values"], d["solver_values"])]
    if any(abs(x) > 0.005 for x in df):
        diffs.append((p, df))
    if d["open_picks"]:
        opens.append((p, d["open_picks"]))
    secs.append((d["seconds"], d["adp_mode"], str(p.relative_to(ROOT))))
print("by mode/rule:", dict(by_mode))
print("non-optimal statuses:", len(bad_status), bad_status[:5])
print("nonzero mip gaps:", len(gaps), gaps[:5])
print("exact != solver value:", len(diffs), diffs[:10])
print("open picks:", len(opens), opens[:5])
s = pd.DataFrame(secs, columns=["sec", "mode", "path"])
print(s.groupby("mode").sec.describe())
print(s.sort_values("sec", ascending=False).head(25).to_string())

# data: are all weekly points on the 0.02 grid? negative player-weeks?
for season in range(2008, 2026):
    for mode in (["final", "fluid"] if season >= 2020 else ["final"]):
        prob = load_problem(season, mode)
        P = np.array([prob.pts[w] for w in sorted(prob.pts)])
        off = np.abs(P * 50 - np.round(P * 50))
        A = prob.adp
        pos = Counter(prob.pos)
        if mode == "final":
            print(f"{season} n={len(prob.ids)} pos={dict(pos)} off-grid(0.02) max={off.max():.2e} "
                  f"n_off={(off > 1e-6).sum()} neg player-weeks={(P < 0).sum()} min={P.min():.2f}")
        tie = 0
        for row in A:
            v = row[row > 0]
            tie += len(v) - len(np.unique(v))
        print(f"   {mode}: days={A.shape[0]} in-pool/day median={np.median((A > 0).sum(1)):.0f} "
              f"ADP ties summed over days={tie} adp>=216 frac={(A >= 216).mean():.3f}")
