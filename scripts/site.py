"""Build the teams page (GitHub Pages, docs/) from the finished cases in results/.

  py scripts/site.py        # writes docs/teams_data.js; docs/index.html is static and reads it

Works on partial results: cases not run yet show as "not run yet". Re-run after every batch.
Data layout (kept small: each player's weekly points are stored once per season):
  BB.seasons[season] = {source, note, players: {pid: [name, pos, [wk1..wk17 pts]]},
                        cases: {"{mode}_{rule}|{objective}": {slot: {v, tot, day, open, ok, r}}}}
  r = [[pid, pick, adp or null, [weeks started]], ...]
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from bbteams.config import RESULTS, ROOT, WEEKS  # noqa: E402

DOCS = ROOT / "docs"
BBM_NAME = {2020: "BBM I", 2021: "BBM II", 2022: "BBM III", 2023: "BBM IV", 2024: "BBM V", 2025: "BBM VI"}


def source_note(season: int, src: str) -> str:
    if src == "bbm":
        return f"Underdog {BBM_NAME[season]} ADP"
    if src == "bbm1":
        return "Underdog BBM I (2020): ADP from the round each player was drafted in"
    if src == "ffc":
        p = pd.read_parquet(ROOT / "data" / "processed" / "adp" / f"ffc_{season}.parquet")
        return (f"Fantasy Football Calculator final ADP, {p.format.iloc[0]} scoring, "
                f"{int(p.ffc_drafts.iloc[0]):,} 12-team mock drafts")
    return src


def main():
    seasons: dict = {}
    n = 0
    for p in sorted(RESULTS.glob("*/*/*.json")):
        r = json.loads(p.read_text())
        s = r["season"]
        S = seasons.setdefault(s, {"source": r["adp_source"], "note": source_note(s, r["adp_source"]),
                                   "players": {}, "cases": {}})
        roster = []
        for x in r["roster"]:
            pid = x["player_id"]
            if pid not in S["players"]:
                pts = {int(k): v for k, v in x["points"].items()}
                S["players"][pid] = [x["name"], x["pos"], [pts.get(w, 0.0) for w in WEEKS]]
            roster.append([pid, x["pick"], x["adp"], x["started"]])
        key = f"{r['adp_mode']}_{r['rule']}|{r['objective']}"
        S["cases"].setdefault(key, {})[r["slot"]] = {
            "v": r["stage_values"], "tot": r["season_total"], "day": r["draft_day"],
            "open": r["open_picks"], "ok": all(st == "optimal" for st in r["status"]), "r": roster,
        }
        n += 1
    data = {"built": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "cases": n,
            "seasons": {str(k): seasons[k] for k in sorted(seasons)}}
    DOCS.mkdir(exist_ok=True)
    js = "window.BB = " + json.dumps(data, separators=(",", ":")) + ";\n"
    (DOCS / "teams_data.js").write_text(js, encoding="utf-8")
    print(f"{n} cases, {len(seasons)} seasons -> docs/teams_data.js ({len(js) / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
