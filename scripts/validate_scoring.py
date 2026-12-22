"""Check our Underdog scoring against Underdog's own numbers.

Each BBM finals file lists every finalist's players with pick_points = the player's points that
week as counted on that roster (0 if he sat). A player's maximum over all finalist rosters is
his real score whenever at least one finalist started him. Those players must match exactly.

Also reports whether return TDs and fumble-recovery TDs count (config flags).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from bbteams.config import BBM_FINALS, BBM_FINALS_WEEK, RAW  # noqa: E402
from bbteams.names import key  # noqa: E402
from bbteams.net import download  # noqa: E402
from bbteams.scoring import load_stats, underdog_points  # noqa: E402


def main():
    rows = []
    for season, url in BBM_FINALS.items():
        p = download(url, RAW / "bbm" / f"finals_{season}.csv")
        d = pd.read_csv(p, usecols=["player_name", "position_name", "pick_points"])
        ud = d.groupby(["player_name", "position_name"]).pick_points.max().reset_index()
        ud = ud[ud.pick_points.notna() & (ud.pick_points != 0)]   # only players some finalist started
        s = load_stats(season)
        s = s[(s.season_type == "REG") & (s.week == BBM_FINALS_WEEK[season])].copy()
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


if __name__ == "__main__":
    main()
