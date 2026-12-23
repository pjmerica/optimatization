"""Summarise finished cases.

  results/summary.csv   one row per case (season, ADP mode, rule, objective, slot, scores, draft day)
  results/REPORT.md     per objective: the best team each season, and the best slot under each setting

The best slot is the one whose team scores most on the target, then on the tiebreak stages (the
owner's tiebreaks, as in the solver); slots level on every stage are all listed, as on the page.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd  # noqa: E402

from bbteams.config import OBJECTIVES, RESULTS  # noqa: E402

OBJ_TITLE = {
    "week17": "Week 17 (ties broken by weeks 15-16, then weeks 1-14)",
    "weeks15_17": "Weeks 15-17 (ties broken by weeks 1-14)",
    "season": "Full season, weeks 1-17",
}
TARGET = {"week17": [17], "weeks15_17": [15, 16, 17], "season": list(range(1, 18))}
SETTINGS = [("final", "strict"), ("fluid", "strict"), ("final", "fall1"), ("fluid", "fall1")]
SETTING_LABEL = {
    ("final", "strict"): "final ADP, strict", ("fluid", "strict"): "fluid ADP, strict",
    ("final", "fall1"): "final ADP, +1 round", ("fluid", "fall1"): "fluid ADP, +1 round",
}


def load():
    rows, full = [], {}
    for p in sorted(RESULTS.glob("*/*/*.json")):
        r = json.loads(p.read_text())
        wk = {int(k): v for k, v in r["weekly"].items()}
        key = (r["season"], r["adp_mode"], r["rule"], r["objective"], r["slot"])
        full[key] = r
        rows.append({
            "season": r["season"], "adp_source": r["adp_source"], "adp_mode": r["adp_mode"],
            "rule": r["rule"], "objective": r["objective"], "slot": r["slot"], "draft_day": r["draft_day"],
            "target": round(sum(wk[w] for w in TARGET[r["objective"]]), 2),
            "week17": wk[17], "weeks15_17": round(wk[15] + wk[16] + wk[17], 2),
            "weeks1_14": round(sum(wk[w] for w in range(1, 15)), 2), "season_total": r["season_total"],
            "open_picks": r["open_picks"], "seconds": r["seconds"],
            "all_optimal": all(s == "optimal" for s in r["status"]),
            "stages": tuple(round(v, 2) for v in r["stage_values"]),
        })
    return pd.DataFrame(rows), full


def best_slots(gg) -> list[int]:
    """Slots whose team is best on the target and then the tiebreaks (level on every stage)."""
    top = max(gg.stages)
    return sorted(int(k) for k, v in zip(gg.slot, gg.stages) if v == top)


def slots_text(slots: list[int]) -> str:
    return f"slot{'s' if len(slots) > 1 else ''} {', '.join(map(str, slots))}"


def team_table(r) -> str:
    obj = r["objective"]
    weeks = TARGET[obj]
    lines = []
    if obj == "season":
        lines.append("| Pick | Player | Pos | ADP | Wk 1-17 pts | Weeks started |")
        lines.append("|---|---|---|---|---|---|")
    else:
        head = " | ".join(f"Wk {w}" for w in weeks)
        lines.append(f"| Pick | Player | Pos | ADP | {head} |")
        lines.append("|---|---|---|---|" + "---|" * len(weeks))
    for p in r["roster"]:
        rnd_pick = f"{p['round']}.{(p['pick'] - 1) % 12 + 1:02d} ({p['pick']})"
        adp = "undrafted" if p["adp"] is None else f"{p['adp']:.1f}"
        pts = {int(k): v for k, v in p["points"].items()}
        started = set(p["started"])
        if obj == "season":
            tot = sum(pts.values())
            lines.append(f"| {rnd_pick} | {p['name']} | {p['pos']} | {adp} | {tot:.1f} | {len(started)} |")
        else:
            cells = " | ".join((f"**{pts[w]:.1f}**" if w in started else f"{pts[w]:.1f}") for w in weeks)
            lines.append(f"| {rnd_pick} | {p['name']} | {p['pos']} | {adp} | {cells} |")
    if r["open_picks"]:
        lines.append(f"| {r['open_picks']} more pick(s) | any available player | | | |")
    return "\n".join(lines)


def main():
    df, full = load()
    if df.empty:
        print("no results yet")
        return
    RESULTS.mkdir(exist_ok=True)
    df.drop(columns="stages").sort_values(["objective", "season", "adp_mode", "rule", "slot"]).to_csv(
        RESULTS / "summary.csv", index=False)
    out = ["# Best possible Best Ball Mania drafts", "",
           "Each team is the best 18-man roster a drafter could have taken from one draft slot, "
           "given ADP, scored with hindsight using Underdog's best-ball lineup and scoring. "
           "Bold points = the player was in that week's best lineup. The best slot wins on the target, then "
           "on the tiebreaks; slots level on every stage are all listed. See README.md for the method.", ""]
    for obj in OBJECTIVES:
        d = df[df.objective == obj]
        if d.empty:
            continue
        out += [f"## {OBJ_TITLE[obj]}", ""]
        # best slot per season under each setting
        hdr = "| Season | ADP source | " + " | ".join(SETTING_LABEL[s] for s in SETTINGS) + " |"
        out += [hdr, "|---|---|" + "---|" * len(SETTINGS)]
        for season, g in d.groupby("season"):
            cells = []
            for mode, rule in SETTINGS:
                gg = g[(g.adp_mode == mode) & (g.rule == rule)]
                if gg.empty:
                    cells.append("-")
                    continue
                best = best_slots(gg)
                b = gg[gg.slot == best[0]].iloc[0]
                n = len(gg)
                cells.append(f"{b.target:.2f} ({slots_text(best)}{'' if n == 12 else f'; {n}/12 slots run'})")
            out.append(f"| {season} | {g.adp_source.iloc[0]} | " + " | ".join(cells) + " |")
        out.append("")
        # the best team per season, final ADP strict (the headline setting), then fluid strict
        for season, g in d.groupby("season"):
            for mode, rule in SETTINGS[:2]:
                gg = g[(g.adp_mode == mode) & (g.rule == rule)]
                if gg.empty:
                    continue
                best = best_slots(gg)
                b = gg[gg.slot == best[0]].iloc[0]
                r = full[(season, mode, rule, obj, int(b.slot))]
                day = "" if mode == "final" else f", drafted {r['draft_day']}"
                level = f"; level on every stage with {slots_text(best[1:])}" if len(best) > 1 else ""
                out += [f"### {season}: {b.target:.2f} pts, slot {b.slot} ({SETTING_LABEL[(mode, rule)]}{day}{level})",
                        "", team_table(r), ""]
                by_slot = ", ".join(f"{int(s)}: {v:.2f}" for s, v in gg.sort_values("slot")[["slot", "target"]].values)
                out += [f"All slots: {by_slot}", ""]
    (RESULTS / "REPORT.md").write_text("\n".join(out), encoding="utf-8")
    print(f"{len(df)} cases -> results/summary.csv, results/REPORT.md")


if __name__ == "__main__":
    main()
