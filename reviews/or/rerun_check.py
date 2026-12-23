"""What a re-run with the new code would write, against the published file (OR review, 2026-12-23).

Calls scripts/run.py's run_case (the same solve, re-check and JSON as a real run, nothing written)
with and without earlier results (hints and the kept day), and compares stage values, team and
draft day with results/.

  py reviews/or/rerun_check.py 2025:fluid:fall1:season:9 ...
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import run  # noqa: E402

for c in sys.argv[1:]:
    season, mode, rule, obj, slot = c.split(":")
    season, slot = int(season), int(slot)
    pub = json.loads(run.out_path(season, mode, rule, slot, obj, run.RESULTS).read_text())
    for hints in (True, False):
        r = run.run_case(season, mode, rule, slot, obj, None, use_hints=hints)
        same_team = sorted(x["player_id"] for x in r["roster"]) == sorted(x["player_id"] for x in pub["roster"])
        print(json.dumps({"case": c, "hints": hints, "values_match": r["stage_values"] == pub["stage_values"],
                          "team_match": same_team, "day": r["draft_day"], "published_day": pub["draft_day"],
                          "certified": r["certified"], "milps": r["milps"], "seconds": r["seconds"]}), flush=True)
