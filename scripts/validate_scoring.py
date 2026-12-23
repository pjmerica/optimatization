"""Check our Underdog scoring against Underdog's own numbers.

Each BBM finals file lists every finalist's players with pick_points = the player's points that
week as counted on that roster (0 if he sat). A player's maximum over all finalist rosters is
his real score whenever at least one finalist started him. Those players must match exactly.

Also reports whether return TDs and fumble-recovery TDs count (config flags).

Then whole seasons: Underdog's stats API keeps each closed season slate with every player's season
points (weeks 1-17, or so far), compared with ours for the same weeks. This found that Underdog
counts every lost fumble, returns included.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from bbteams.build import candidates  # noqa: E402
from bbteams.config import BBM_FINALS, BBM_FINALS_WEEK, LAST_WEEK, RAW, UD_SNAPSHOTS, UD_STATS_API  # noqa: E402
from bbteams.names import key, match  # noqa: E402
from bbteams.net import download, get_json  # noqa: E402
from bbteams.scoring import load_stats, underdog_points  # noqa: E402

# Underdog "YYYY Season" slates (18-round best ball) and its best-ball scoring type
SEASON_SLATES = {2025: "100fec91-ff4f-4368-bbee-c7fcc07307d2", 2026: UD_SNAPSHOTS[2026]["slate"]}
SCORING_TYPE = UD_SNAPSHOTS[2026]["scoring"]


def season_check():
    """Underdog's season points (fetched fresh) against ours over the weeks nflverse has, up to week 17."""
    for season, slate in SEASON_SLATES.items():
        base = f"{UD_STATS_API}/slates/{slate}"
        app = get_json(f"{base}/scoring_types/{SCORING_TYPE}/appearances")["appearances"]
        ply = {p["id"]: p for p in get_json(f"{base}/players")["players"]}
        ud = pd.DataFrame([{
            "src_id": a["id"], "name": f"{ply[a['player_id']]['first_name']} {ply[a['player_id']]['last_name']}",
            "position": ply[a["player_id"]]["position_name"].replace("FB", "RB"),
            "ud": float(a["score"]["points"])} for a in app if (a.get("score") or {}).get("points") not in (None, "")])
        wk, cand = candidates(season)
        last = min(int(wk.week.max()), LAST_WEEK)
        m = match(ud[["name", "position", "src_id"]], cand, season).merge(ud[["src_id", "ud"]], on="src_id")
        ours = wk[wk.week <= last].groupby("player_id").points.sum()
        m = m.dropna(subset=["player_id"]).assign(ours=lambda x: x.player_id.map(ours).fillna(0.0))
        m = m[(m.ud != 0) | (m.ours != 0)]
        d = (m.ours - m.ud).round(2)
        print(f"{season} weeks 1-{last}: {len(m)} players, {int((d.abs() <= 0.011).sum())} exact")
        off = m.assign(diff=d)[d.abs() > 0.011].sort_values("diff", key=abs, ascending=False)
        if len(off):
            print(off[["name", "position", "ud", "ours", "diff"]].head(15).to_string(index=False))


def main():
    rows = []
    for season, url in BBM_FINALS.items():
        p = download(url, RAW / "bbm" / f"finals_{season}.csv")
        d = pd.read_csv(p, usecols=["player_name", "position_name", "pick_points"])
        ud = d.groupby(["player_name", "position_name"]).pick_points.max().reset_index()
        ud = ud[ud.pick_points.notna() & (ud.pick_points != 0)]   # only players some finalist started
        s = load_stats(season)
        s = s[(s.season_type == "REG") & (s.week == BBM_FINALS_WEEK[season])].copy()
        # offense only: a defender with a finalist's name (CB A.J. Green, DB Michael Carter II) is not him
        s = s[s.position.isin(["QB", "RB", "WR", "TE", "FB"])]
        s["k"] = s.player_display_name.map(key)
        s = s.rename(columns={"player_name": "nflverse_name"})
        for st in (False, True):
            for fr in (False, True):
                s[f"v{int(st)}{int(fr)}"] = underdog_points(s, special_teams=st, fumble_recovery=fr)
        ud["k"] = ud.player_name.map(key)
        m = ud.merge(s, on="k", how="left")
        miss = m[m.v00.isna()]
        m = m.dropna(subset=["v00"])
        res = {f"v{a}{b}": int(np.isclose(m[f"v{a}{b}"], m.pick_points, atol=0.011).sum())
               for a in (0, 1) for b in (0, 1)}
        print(f"{season} week {BBM_FINALS_WEEK[season]}: {len(m)} started players matched by name, "
              f"{len(miss)} not found in stats; exact matches: "
              f"base {res['v00']}, +return TDs {res['v10']}, +fumble-rec TDs {res['v01']}, both {res['v11']}")
        bad = m[~np.isclose(m.v00, m.pick_points, atol=0.011)]
        if len(bad):
            print(bad[["player_name", "position_name", "pick_points", "v00", "v10", "special_teams_tds",
                       "fumble_recovery_tds"]].to_string(index=False))
        if len(miss):
            print("  not found:", ", ".join(miss.player_name.tolist()))
        rows.append((season, len(m), res["v00"], res["v10"], res["v01"]))
    print(pd.DataFrame(rows, columns=["season", "started", "base", "plus_return", "plus_fumble_rec"]).to_string(index=False))
    season_check()


if __name__ == "__main__":
    main()
