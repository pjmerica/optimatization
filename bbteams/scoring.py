"""Weekly Underdog points from nflverse player stats."""
from __future__ import annotations

import time

import pandas as pd

from .config import (LAST_WEEK, POINTS_OVERRIDES, POSITION_OVERRIDES, RAW, SCORE_FUMBLE_RECOVERY_TDS,
                     SCORE_SPECIAL_TEAMS_TDS, SCORING)
from .net import download

STATS_URL = "https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_{season}.csv"


def stats_path(season: int):
    return RAW / "nflverse" / f"stats_player_week_{season}.csv"


def _complete(s: pd.DataFrame) -> bool:
    """The season is played through LAST_WEEK: a later week has stats, or every team has stats in
    LAST_WEEK (there are no byes that late). 2022 week 17 lost Buffalo-Cincinnati; week 18 covers it."""
    reg = s[s.season_type == "REG"]
    if not len(reg):
        return False
    return reg.week.max() > LAST_WEEK or reg[reg.week == LAST_WEEK].team.nunique() >= reg[reg.week == 1].team.nunique()


def load_stats(season: int, refresh_hours: float = 12) -> pd.DataFrame:
    """nflverse weekly player stats (cached). A cached season that is not yet played to LAST_WEEK is
    downloaded again once the copy is refresh_hours old."""
    p = stats_path(season)
    if not p.exists():
        download(STATS_URL.format(season=season), p)
    s = pd.read_csv(p, low_memory=False)
    if not _complete(s) and time.time() - p.stat().st_mtime > refresh_hours * 3600:
        new = p.with_name(p.stem + ".new.csv")
        new.unlink(missing_ok=True)
        download(STATS_URL.format(season=season), new)
        new.replace(p)
        s = pd.read_csv(p, low_memory=False)
    return s


def season_complete(season: int) -> bool:
    return _complete(load_stats(season))


def underdog_points(df: pd.DataFrame, special_teams=SCORE_SPECIAL_TEAMS_TDS,
                    fumble_recovery=SCORE_FUMBLE_RECOVERY_TDS) -> pd.Series:
    pts = sum(df[c].fillna(0) * v for c, v in SCORING.items())
    if special_teams:
        pts = pts + 6 * df["special_teams_tds"].fillna(0)
    if fumble_recovery:
        pts = pts + 6 * df["fumble_recovery_tds"].fillna(0)
    return pts.round(2)


def weekly_points(season: int) -> pd.DataFrame:
    """One row per player-week, regular season weeks 1..17: player_id, name, position, team, week, points."""
    s = load_stats(season)
    s = s[(s.season_type == "REG") & (s.week <= LAST_WEEK)].copy()
    s["points"] = underdog_points(s)
    # nflverse gives each player his latest position, not that season's (Jordan Thomas, a TE in
    # 2018-2020, is filed as LB), and two-way players under defence (Travis Hunter 2025: CB)
    if POSITION_OVERRIDES.exists():
        po = pd.read_csv(POSITION_OVERRIDES)
        po = po[po.season == season].set_index("player_id").position
        hit = s.player_id.isin(po.index)
        s.loc[hit, "position"] = s.loc[hit, "player_id"].map(po)
    s = s[s.position.isin(["QB", "RB", "WR", "TE", "FB"])]
    s["position"] = s.position.replace({"FB": "RB"})
    out = s[["player_id", "player_display_name", "position", "team", "week", "points"]].rename(
        columns={"player_display_name": "name"})
    if POINTS_OVERRIDES.exists():
        ov = pd.read_csv(POINTS_OVERRIDES)
        ov = ov[ov.season == season]
        if len(ov):
            info = out.drop_duplicates("player_id").set_index("player_id")
            out = out[~out.set_index(["player_id", "week"]).index.isin(list(zip(ov.player_id, ov.week)))]
            add = pd.DataFrame({
                "player_id": ov.player_id, "name": ov.name, "week": ov.week, "points": ov.points,
                "position": ov.player_id.map(info.position), "team": ov.player_id.map(info.team)})
            out = pd.concat([out, add], ignore_index=True)
    return out
