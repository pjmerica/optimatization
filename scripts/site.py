"""Build the teams page (GitHub Pages, docs/) from the finished cases in results/.

  py scripts/site.py        # writes docs/teams_data.js; docs/index.html is static and reads it

Works on partial results: cases not run yet show as "not run yet". Re-run after every batch.
Data layout (kept small: each player's weekly points are stored once per season):
  BB.seasons[season] = {source, note, players: {pid: [name, pos, [wk1..wk17 pts]]},
                        cases: {"{mode}_{rule}|{objective}": {slot: {v, tot, day, open, ok, r}}},
                        days: {date: where that day's ADP came from}   (snapshot seasons only)}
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
    if src == "ud":
        d = ud_days(season)
        return (f"Underdog ADP on the 2026 Season slate (BBM VII), saved on {len(d)} days of the draft "
                f"season; final = Underdog's ADP when drafting closed on {max(d)}")
    return src


# what each snapshot day's ADP came from (bbteams/adp_sources.ud_daily)
DAY_SOURCE = {
    "underdog_export": "Underdog's rankings export that day",
    "underdog_close": "Underdog's ADP when drafting closed",
    "rosteros_snapshot": "rosterOS-data's daily copy of Underdog's ADP (9 am ET)",
    "dashboard_export": "the price dashboard's copy of Underdog's export (players at 216 left out)",
    "dashboard_sheet": "the price dashboard's daily copy of Underdog's ADP (players at 216 left out; may be a day old)",
}


def ud_days(season: int) -> dict:
    d = pd.read_csv(ROOT / "data" / "processed" / "adp" / f"ud_{season}_days.csv")
    d = d[d.used]
    return dict(zip(d.date, d.source.map(DAY_SOURCE)))


def main():
    seasons: dict = {}
    n = 0
    for p in sorted(RESULTS.glob("*/*/*.json")):
        r = json.loads(p.read_text())
        s = r["season"]
        if s not in seasons:
            seasons[s] = {"source": r["adp_source"], "note": source_note(s, r["adp_source"]), "players": {}, "cases": {}}
            if r["adp_source"] == "ud":
                seasons[s]["days"] = ud_days(s)
        S = seasons[s]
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
