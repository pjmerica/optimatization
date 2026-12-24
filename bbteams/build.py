"""Assemble one season: who could be drafted, when, at what ADP, and what each scored each week.

Files written to data/processed/season_{season}/:
  players.parquet   player_id, name, pos, adp_final, n_picks, first_day, last_day, how
  points.parquet    player_id x week 1..17 (Underdog points; 0 = no game)
  adp_days.parquet  day x player_id ADP (0 = not in the pool that day); one row for FFC (its final day)
  review.csv        unmatched / ambiguous names and top scorers who were not draftable
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import adp_sources as srcs
from .config import PROC, RAW, WEEKS, adp_source
from .model import Problem
from .names import key, match
from .net import download
from .scoring import load_stats, underdog_points, weekly_points

ROSTER_URL = "https://github.com/nflverse/nflverse-data/releases/download/weekly_rosters/roster_weekly_{season}.csv"
NEAREST_DAYS = 7          # a player's ADP on a day = his ADP on the nearest day he was drafted, within a week
NOT_IN_POOL = 0.0
ALWAYS = 999.0            # FFC years: players outside the mock-draft list are available at any pick


def season_dir(season: int):
    return PROC / f"season_{season}"


def candidates(season: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    wk = weekly_points(season)
    raw = load_stats(season)
    reg = raw[raw.season_type == "REG"]
    byes = {}
    for team, g in reg.groupby("team"):
        missing = sorted(set(range(1, int(reg.week.max()) + 1)) - set(g.week.unique()))
        byes[team] = missing[0] if missing else None
    first = wk.sort_values("week").groupby("player_id").first()
    cand = pd.DataFrame({
        "player_id": first.index,
        "name": first.name.values,
        "position": wk.groupby("player_id").position.agg(lambda s: s.mode().iat[0]).reindex(first.index).values,
        "team": first.team.values,
        "total": wk.groupby("player_id").points.sum().reindex(first.index).values,
    })
    cand["bye"] = cand.team.map(byes).astype("Int64").astype(str)
    return wk, cand


def week1_roster(season: int) -> pd.DataFrame:
    """Players on a 53-man roster or a reserve list in their team's first week (2017: Tampa Bay and
    Miami opened in week 2). Practice squads and cuts are left out: practice squads are barely
    recorded before about 2016, so including them would change the rule from year to year."""
    p = RAW / "nflverse" / f"roster_weekly_{season}.csv"
    download(ROSTER_URL.format(season=season), p)
    r = pd.read_csv(p, low_memory=False)
    r = r[r.game_type.fillna("REG") == "REG"] if "game_type" in r else r
    first = r.groupby("team").week.transform("min")
    r = r[(r.week == first) & ~r.status.isin(["CUT", "DEV"])]
    return r[r.position.isin(["QB", "RB", "WR", "TE", "FB"])][["gsis_id", "full_name", "position", "team"]]


def _daily_source(season: int) -> tuple[str, pd.DataFrame]:
    src = adp_source(season)
    if src == "bbm":
        return src, srcs.bbm_daily(season)
    if src == "bbm1":
        return src, srcs.bbm1_daily()
    if src == "ffc":
        return src, srcs.ffc_final(season)
    if src == "ud":
        return src, srcs.ud_daily(season)
    raise RuntimeError(f"{season}: ADP source '{src}' not set up yet (see README)")


def build(season: int, min_drafts_per_day: int = 10) -> None:
    out = season_dir(season)
    out.mkdir(parents=True, exist_ok=True)
    src, daily = _daily_source(season)
    wk, cand = candidates(season)

    # --- match every ADP name to an nflverse id ------------------------------------------
    keys = ["name", "position", "src_id"]
    agg = {"n": "sum"}
    if "team" in daily:
        agg["team"] = "first"
    names = daily.groupby(keys).agg(agg).reset_index()
    if src == "bbm" and season <= 2022:          # BBM II/III identify players by bye week
        names["bye"] = names.src_id
    m = match(names, cand, season)
    if src == "bbm1":                              # BBM I has no positions: take nflverse's
        m["position"] = m.player_id.map(cand.set_index("player_id").position)
        daily = daily.drop(columns="position").merge(
            m[["name", "src_id", "position", "player_id", "how"]], on=["name", "src_id"], how="left")
    else:
        daily = daily.merge(m[keys + ["player_id", "how"]], on=keys, how="left")

    # --- day grid --------------------------------------------------------------------------
    per_day = daily.groupby("date").n.sum()
    if src in ("ffc", "ud"):
        days = list(per_day.index)
    else:
        need = min_drafts_per_day * 216 if src == "bbm" else 216
        days = sorted(per_day[per_day >= need].index)
        if src == "bbm":
            # picks are dated by pick time, so slow drafts still finishing can fill a day on which
            # no draft started (2024: Sep 1-3, after the last BBM V draft started on Aug 31). Nobody
            # could start a draft then: keep only days on which 10+ drafts started.
            started = srcs.bbm_started_per_day(season)
            days = [d for d in days if started.get(d, 0) >= min_drafts_per_day]
    day_ts = pd.to_datetime(pd.Series(days))

    # --- ADP per player per day -------------------------------------------------------------
    ok = daily.dropna(subset=["player_id"])
    pid_order = sorted(ok.player_id.unique())
    adp = pd.DataFrame(NOT_IN_POOL, index=days, columns=pid_order)
    pos_of, picks_of, first_of, last_of = {}, {}, {}, {}
    for pid, g in ok.groupby("player_id"):
        # one ADP value per day (if two source rows map here, the one with more picks wins;
        # for FFC a row from the season's own format beats one filled in from another format)
        if "fill_from" in g:
            g = g.assign(_own=g.fill_from.eq("")).sort_values(["_own", "n"])
        else:
            g = g.sort_values("n")
        g = g.groupby("date").tail(1).set_index("date").sort_index()
        pos_of[pid] = ok[ok.player_id == pid].groupby("position").n.sum().idxmax()
        picks_of[pid] = int(g.n.sum()); first_of[pid] = g.index.min(); last_of[pid] = g.index.max()
        if src == "ffc":
            adp.loc[days, pid] = g.adp.iloc[0]
            continue
        if src == "ud":                              # whole-list snapshots: unlisted that day = no ADP
            adp.loc[list(g.index), pid] = g.adp.values
            continue
        gd = pd.to_datetime(pd.Series(g.index))
        if src == "bbm1":                            # pool the week around each day (rounds only)
            for i, d in enumerate(day_ts):
                w = (gd - d).dt.days.abs() <= 3
                if w.any():
                    nn = g.n.values[w.values]
                    adp.iat[i, adp.columns.get_loc(pid)] = float(np.average(g.adp.values[w.values], weights=nn))
                else:
                    near = (gd - d).dt.days.abs().min()
                    if near <= NEAREST_DAYS:
                        j = int((gd - d).dt.days.abs().idxmin())
                        adp.iat[i, adp.columns.get_loc(pid)] = g.adp.iloc[j]
            continue
        # nearest day he was drafted, within NEAREST_DAYS; on a tie the earlier day wins
        dist = (gd.values[None, :] - day_ts.values[:, None]).astype("timedelta64[D]").astype(int)
        score = np.abs(dist) * 2 + (dist > 0)          # ties: earlier (dist < 0) ranks first
        j = score.argmin(axis=1)
        near = np.abs(dist[np.arange(len(day_ts)), j]) <= NEAREST_DAYS
        col = np.where(near, g.adp.values[j], NOT_IN_POOL)
        adp[pid] = col

    # --- points ------------------------------------------------------------------------------
    pts = wk.pivot_table(index="player_id", columns="week", values="points", aggfunc="sum").reindex(columns=WEEKS).fillna(0.0)

    players = pd.DataFrame({"player_id": pid_order})
    players["name"] = players.player_id.map(cand.set_index("player_id").name).fillna(
        players.player_id.map(ok.groupby("player_id").name.first()))
    players["pos"] = players.player_id.map(pos_of)
    players["adp_final"] = adp.iloc[-1].values
    players["n_picks"] = players.player_id.map(picks_of)
    players["first_day"] = players.player_id.map(first_of)
    players["last_day"] = players.player_id.map(last_of)
    players["how"] = players.player_id.map(ok.groupby("player_id").how.first())

    if src == "ffc":                               # everyone on a week-1 roster is draftable
        r1 = week1_roster(season)
        extra = r1[~r1.gsis_id.isin(players.player_id) & r1.gsis_id.isin(pts.index)].drop_duplicates("gsis_id")
        players = pd.concat([players, pd.DataFrame({
            "player_id": extra.gsis_id, "name": extra.full_name,
            "pos": extra.position.replace({"FB": "RB"}), "adp_final": ALWAYS, "n_picks": 0,
            "first_day": None, "last_day": None, "how": "week1_roster"})], ignore_index=True)
        adp = pd.concat([adp, pd.DataFrame(ALWAYS, index=adp.index, columns=extra.gsis_id.tolist())], axis=1)

    players.to_parquet(out / "players.parquet")
    pts.columns = [str(c) for c in pts.columns]
    pts.reindex(players.player_id).fillna(0.0).to_parquet(out / "points.parquet")
    adp.index.name = "day"
    adp[players.player_id.tolist()].to_parquet(out / "adp_days.parquet")

    # --- review list ---------------------------------------------------------------------------
    rev = []
    un = m[m.player_id.isna()].sort_values("n", ascending=False)
    from .names import last as _last
    cl = cand.assign(l=cand.name.map(_last))
    for r in un.itertuples(index=False):
        same = cl[(cl.l == _last(r.name)) & (cl.total > 0) & ~cl.player_id.isin(m.player_id.dropna())]
        if r.position:
            same = same[same.position == r.position]
        note = "; ".join(f"{x.name} {x.team} {x.total:.0f} pts" for x in same.itertuples()) \
            if len(same) and r.how != "alias: none" else ""
        rev.append(("unmatched_adp_name" + ("_POSSIBLE_MISS" if note else ""), r.name, r.position,
                    None, int(r.n), note))
    amb = m[m.how.fillna("").str.contains("ambiguous|last\\+initial")]
    for r in amb.itertuples(index=False):
        rev.append(("check_match", r.name, r.position, r.player_id, int(r.n), r.how))
    dup = m.dropna(subset=["player_id"]).groupby("player_id").filter(lambda g: len(g) > 1)
    for r in dup.itertuples(index=False):
        rev.append(("two_adp_rows_one_player", r.name, r.position, r.player_id, int(r.n), r.how))
    pool = set(players.player_id)
    tot = pts.sum(axis=1)
    for label, s in (("week17", pts["17"]), ("weeks15_17", pts[["15", "16", "17"]].sum(axis=1)), ("season", tot)):
        for pid in s.sort_values(ascending=False).index[:40]:
            if pid not in pool:
                c = cand.set_index("player_id").loc[pid]
                rev.append((f"top_{label}_not_draftable", c["name"], c["position"], pid, 0, f"{s[pid]:.2f} pts"))
    # scorers nflverse files at a defensive or other position (it keeps only a player's latest
    # position) whom an ADP list or a week-1 roster has on offense: add to data/position_overrides.csv
    st = load_stats(season)
    st = st[(st.season_type == "REG") & (st.week <= WEEKS[-1]) & ~st.position.isin(["QB", "RB", "WR", "TE", "FB"])]
    if len(st):
        st = st.assign(points=underdog_points(st.copy()))
        st = st.groupby(["player_id", "player_display_name", "position"]).points.sum().reset_index()
        st = st[(st.points != 0) & ~st.player_id.isin(pool)]
        un_picks = un.assign(k=un.name.map(key)).groupby("k").n.sum()
        on_roster = set(week1_roster(season).gsis_id) if src == "ffc" else set()
        for r in st.itertuples(index=False):
            k = key(r.player_display_name)
            if k in un_picks.index or r.player_id in on_roster:
                why = "unmatched ADP name" if k in un_picks.index else "week-1 roster on offense"
                rev.append(("offense_under_other_position", r.player_display_name, r.position, r.player_id,
                            int(un_picks.get(k, 0)), f"{r.points:.1f} pts; {why}"))
    pd.DataFrame(rev, columns=["issue", "name", "position", "player_id", "picks", "note"]).to_csv(out / "review.csv", index=False)


def load_problem(season: int, mode: str) -> Problem:
    d = season_dir(season)
    players = pd.read_parquet(d / "players.parquet")
    pts = pd.read_parquet(d / "points.parquet").reindex(players.player_id)
    adp = pd.read_parquet(d / "adp_days.parquet")[players.player_id.tolist()]
    keep = (pts.values > 0).any(axis=1) & players.pos.isin(["QB", "RB", "WR", "TE"]).values
    players = players[keep].reset_index(drop=True)
    pts = pts[keep]
    adp = adp.loc[:, keep]
    if mode == "final":
        A = adp.iloc[[-1]].values
        days = [str(adp.index[-1])]
    else:
        A = adp.values
        days = [str(x) for x in adp.index]
    return Problem(players.player_id.tolist(), players.pos.tolist(),
                   {w: pts[str(w)].values.astype(float) for w in WEEKS}, A, days)
