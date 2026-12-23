"""Build the teams page (GitHub Pages, docs/) from the finished cases in results/.

  py scripts/site.py        # writes docs/teams_data.js; docs/index.html + docs/app.js are static and read it

Works on partial results: cases not run yet show as "not run yet". Re-run after every batch.
The output is deterministic: the same results give the same bytes (no build time; `version` is a
hash of the content).

Data layout (format 2; kept small: each player's weekly points are stored once per season and
rosters point into that list):
  BB = {format: 2, version, cases: N,
        meta: {teams, rounds, weeks: [1..17], lineup: {QB: 1, ...}, flex: 1, flex_pos: [...],
               targets: [{key, label, desc, stages: [{label, weeks}]}],   # config.OBJECTIVES order
               modes:   [{key, label, desc}],                             # config.ADP_MODES order
               rules:   [{key, label, desc, slack}]},                     # config.RULES, by slack
        seasons: {season: {source, source_label, note,
                           unavailable: {mode: why},          # modes the season cannot have
                           days: {date: where that day's ADP came from},   (snapshot seasons only)
                           players: [[pid, name, pos, [wk1..wk17 pts]], ...],
                           cases: {mode: {rule: {target: {slot: case}}}}}}}
  case = {v: [stage values], tot: weeks 1-17 total, day: ADP date, open: open picks, ok: proven optimum,
          r: [[player index, overall pick, adp or null, started-weeks bitmask], ...]}   (by pick)
  started-weeks bitmask: bit (w - 1) is set when the player was in week w's best lineup.
Targets, modes and rules found in results/ but missing from config still appear (labelled by key),
so a new rule shows on the page without a page change; give it a label and description below.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from bbteams.config import (ADP_MODES, CORE_SLOTS, FLEX_POS, FLEX_SLOTS, OBJECTIVES, RESULTS,  # noqa: E402
                            ROOT, ROUNDS, RULES, TEAMS, WEEKS)

DOCS = ROOT / "docs"
BBM_NAME = {2020: "BBM I", 2021: "BBM II", 2022: "BBM III", 2023: "BBM IV", 2024: "BBM V", 2025: "BBM VI",
            2026: "BBM VII"}

# Page text for each target / ADP mode / availability rule (README "Decisions"). A key missing here
# gets a generic label, so new ones still show.
TARGET_TEXT = {
    "week17": ("Week 17", "The Best Ball Mania final: the most points in week 17. Ties go to weeks 15-16, "
                          "then weeks 1-14. (BBM I's final was week 16; week 17 is used for every season.)"),
    "weeks15_17": ("Weeks 15-17", "The Best Ball Mania playoff weeks together. Ties go to weeks 1-14."),
    "season": ("Full season", "Weeks 1-17 together (week 18 is not counted)."),
}
MODE_TEXT = {
    "final": ("Final ADP", "The ADP when drafting closed (for FFC seasons, FFC's final list)."),
    "fluid": ("Fluid ADP", "The best single day of the draft season: all 18 picks must be legal under that "
                           "one day's ADP. Underdog seasons only (2020 on)."),
}
RULE_TEXT = {
    "strict": ("Strict", "A player can be taken at or before his ADP."),
    "fall1": ("+1 round", "A player can also fall up to one round (12 picks) past his ADP."),
}
SOURCE_LABEL = {"bbm": "Underdog BBM", "bbm1": "Underdog BBM I", "ffc": "FFC mock drafts", "ud": "Underdog ADP"}


def weeks_label(weeks) -> str:
    w = sorted(weeks)
    if len(w) == 1:
        return f"Week {w[0]}"
    if w == list(range(w[0], w[-1] + 1)):
        return f"Weeks {w[0]}-{w[-1]}"
    return "Weeks " + ", ".join(map(str, w))


def target_meta(key: str, stages) -> dict:
    label, desc = TARGET_TEXT.get(key, (key, ""))
    stages = stages or []
    if not desc and stages:
        ties = "; ties go to " + ", then ".join(weeks_label(s).lower() for s in stages[1:]) if len(stages) > 1 else ""
        desc = f"The most points in {weeks_label(stages[0]).lower()}{ties}."
    return {"key": key, "label": label, "desc": desc,
            "stages": [{"label": weeks_label(s), "weeks": sorted(s)} for s in stages]}


def rule_meta(key: str) -> dict:
    slack = RULES.get(key)
    numeric = isinstance(slack, (int, float)) and not isinstance(slack, bool)
    label, desc = RULE_TEXT.get(key, ("", ""))
    if not label:
        label = (f"+{slack:g} picks" if slack else "Strict") if numeric else key
    if not desc:
        desc = (f"A player can also fall up to {slack:g} picks past his ADP." if numeric
                else f"Availability rule '{key}' (see README.md).")
    return {"key": key, "label": label, "desc": desc, "slack": slack if numeric else None}


def mode_meta(key: str) -> dict:
    label, desc = MODE_TEXT.get(key, (key, f"ADP mode '{key}'."))
    return {"key": key, "label": label, "desc": desc}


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
        return (f"Underdog ADP on the {season} Season slate ({BBM_NAME.get(season, 'BBM')}), saved on {len(d)} days "
                f"of the draft season; final = Underdog's ADP when drafting closed on {max(d)}")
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


def unavailable(src: str) -> dict:
    """Modes a season cannot have by design (scripts/run.py skips fluid for FFC seasons)."""
    if src == "ffc":
        return {"fluid": "FFC kept one final ADP list for this season, so there is no draft day to choose."}
    return {}


def rule_order(key: str):
    """Rules by slack, smallest first (strict, then looser); rules without a number after them, by key."""
    slack = RULES.get(key)
    numeric = isinstance(slack, (int, float)) and not isinstance(slack, bool)
    return (not numeric, slack if numeric else 0, key)


def ordered(keys, known) -> list:
    """Known keys in config order, then any others (sorted)."""
    keys = set(keys)
    return [k for k in known if k in keys] + sorted(keys - set(known))


def build() -> dict:
    seasons: dict = {}
    pidx: dict = {}
    raw: dict = {}
    n = 0
    for p in sorted(RESULTS.glob("*/*/*.json")):
        r = json.loads(p.read_text())
        s = r["season"]
        if s not in seasons:
            src = r["adp_source"]
            seasons[s] = {"source": src, "source_label": SOURCE_LABEL.get(src, src), "note": source_note(s, src),
                          "unavailable": unavailable(src), "players": []}
            if src == "ud":
                seasons[s]["days"] = ud_days(s)
            pidx[s], raw[s] = {}, {}
        S = seasons[s]
        roster = []
        for x in sorted(r["roster"], key=lambda x: x["pick"]):
            pid = x["player_id"]
            if pid not in pidx[s]:
                pts = {int(k): v for k, v in x["points"].items()}
                pidx[s][pid] = len(S["players"])
                S["players"].append([pid, x["name"], x["pos"], [pts.get(w, 0.0) for w in WEEKS]])
            mask = 0
            for w in x["started"]:
                mask |= 1 << (int(w) - 1)
            roster.append([pidx[s][pid], x["pick"], x["adp"], mask])
        case = {"v": r["stage_values"], "tot": r["season_total"], "day": r["draft_day"],
                "open": r["open_picks"], "ok": all(st == "optimal" for st in r["status"]), "r": roster}
        raw[s].setdefault(r["adp_mode"], {}).setdefault(r["rule"], {}).setdefault(r["objective"], {})[r["slot"]] = case
        n += 1
    modes, rules, targets = set(), set(), set()
    for by_mode in raw.values():
        for m, by_rule in by_mode.items():
            modes.add(m)
            for ru, by_obj in by_rule.items():
                rules.add(ru)
                targets.update(by_obj)
    mode_keys = ordered(modes, ADP_MODES)
    rule_keys = ordered(rules, sorted(RULES, key=rule_order))
    target_keys = ordered(targets, list(OBJECTIVES))
    for s, S in seasons.items():
        R = raw[s]
        S["cases"] = {m: {ru: {o: {str(sl): R[m][ru][o][sl] for sl in sorted(R[m][ru][o])}
                               for o in target_keys if o in R[m][ru]}
                          for ru in rule_keys if ru in R[m]}
                      for m in mode_keys if m in R}
    meta = {
        "teams": TEAMS, "rounds": ROUNDS, "weeks": list(WEEKS),
        "lineup": dict(CORE_SLOTS), "flex": FLEX_SLOTS, "flex_pos": list(FLEX_POS),
        "targets": [target_meta(k, OBJECTIVES.get(k)) for k in target_keys],
        "modes": [mode_meta(k) for k in mode_keys],
        "rules": [rule_meta(k) for k in rule_keys],
    }
    content = {"cases": n, "meta": meta, "seasons": {str(k): seasons[k] for k in sorted(seasons)}}
    version = hashlib.sha256(json.dumps(content, separators=(",", ":")).encode()).hexdigest()[:12]
    return {"format": 2, "version": version, **content}


def main():
    data = build()
    DOCS.mkdir(exist_ok=True)
    js = "window.BB = " + json.dumps(data, separators=(",", ":")) + ";\n"
    (DOCS / "teams_data.js").write_text(js, encoding="utf-8", newline="\n")
    print(f"{data['cases']} cases, {len(data['seasons'])} seasons -> docs/teams_data.js "
          f"({len(js) / 1e6:.2f} MB, version {data['version']})")


if __name__ == "__main__":
    main()
