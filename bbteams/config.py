"""Settings shared by every step: paths, Underdog's format, objectives, ADP rules, seasons."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
PROC = DATA / "processed"
RESULTS = ROOT / "results"
ALIASES = DATA / "aliases.csv"

UA = "bestball-research-script"

# Underdog Best Ball Mania format
TEAMS = 12
ROUNDS = 18
LAST_WEEK = 17                      # user: "full season, but only to week 17"
WEEKS = list(range(1, LAST_WEEK + 1))
POSITIONS = ("QB", "RB", "WR", "TE")
CORE_SLOTS = {"QB": 1, "RB": 2, "WR": 3, "TE": 1}
FLEX_SLOTS = 1
FLEX_POS = ("RB", "WR", "TE")

# Underdog scoring, nflverse column -> points. Checked against Underdog's own pick_points in every
# BBM finals file 2021-2025 (scripts/validate_scoring.py): exact for every started player apart
# from a few 2022 stat corrections (<= 0.4 pts, one of 2) where Underdog kept the original number.
# Fumbles: Underdog takes 2 for EVERY lost fumble, returns included (fumbles_lost_total), not only
# rushing/receiving/sack ones. Checked 2026-12-22 against Underdog's season points from its stats
# API: 2025 weeks 1-17, 544 of 546 players exact (522 with the three columns); 2026 weeks 1-15,
# 547 of 548 (524). It changes 31-62 player-weeks a season, always down.
SCORING = {
    "passing_yards": 0.04,
    "passing_tds": 4,
    "passing_interceptions": -1,
    "rushing_yards": 0.1,
    "rushing_tds": 6,
    "receptions": 0.5,
    "receiving_yards": 0.1,
    "receiving_tds": 6,
    "passing_2pt_conversions": 2,
    "rushing_2pt_conversions": 2,
    "receiving_2pt_conversions": 2,
    "fumbles_lost_total": -2,
}
# Return TDs and fumble-recovery TDs count 6 (return yards do not):
#   Rashid Shaheed 2025 week 16: Underdog 9.1 = 3.1 rushing + 6 punt-return TD (58 return yds not scored)
#   Rex Burkhead   2022 week 16: Underdog 7.7 = 1.7 + 6 fumble-recovery TD
SCORE_SPECIAL_TEAMS_TDS = True
SCORE_FUMBLE_RECOVERY_TDS = True
# Hand corrections: data/points_overrides.csv (season, week, player_id, name, points, note), e.g. the
# 2022 week 17 Bills-Bengals game: suspended in the 1st quarter, Underdog counted those stats,
# nflverse has none.
POINTS_OVERRIDES = DATA / "points_overrides.csv"
# A player's position for one season when nflverse files him elsewhere (season, player_id, position, note).
# build.py's review lists candidates: check "offense_under_other_position" after each build.
POSITION_OVERRIDES = DATA / "position_overrides.csv"

# Objectives: a list of stages, solved lexicographically (stage 2 only breaks ties of stage 1, ...).
# User 2026-12-22: week 17 ties broken by the other playoff rounds, then the regular season.
OBJECTIVES = {
    "week17": [[17], [15, 16], list(range(1, 15))],
    "weeks15_17": [[15, 16, 17], list(range(1, 15))],
    "season": [list(range(1, 18))],
}

# Availability rules. A player is available at overall pick p if p <= ADP + slack.
#   strict: only at or before his ADP
#   fall1:  he may also fall up to one round (12 picks) past his ADP
RULES = {"strict": 0.0, "fall1": 12.0}

# ADP modes: "final" = the ADP at the close of drafting; "fluid" = the ADP on any single day of
# the draft season (the solver picks the best day; all 18 picks must be legal on that same day).
ADP_MODES = ("final", "fluid")

# Underdog pick-by-pick releases (regular-season drafts only; playoff files carry no draft-time ADP).
BBM_FILES = {
    2021: ["https://assets.underdogfantasy.com/underblog/BBM_II_Data_Dump_Regular_Season_01312022.csv"],
    2022: [
        "https://storage.googleapis.com/underdog-inc/underblog/BBM_III_Dumps/"
        f"BBM_III_Regular_Season_Dump_Part_{p}_01302023.csv"
        for p in ["00", "01", "02", "03", "04", "05", "06", "07", "08", "09", "010", "011"]
    ],
    2023: ["https://storage.googleapis.com/underdog-inc/underblog/BBM_IV_Rosters/"
           "best_ball_mania_iv_2023_r1_results_pick_by_pick.csv"],
    2024: ["https://storage.googleapis.com/underdog-inc/underblog/2025_Best_Ball_Mania_V/"
           "best_ball_mania_v_rd1.csv"],
    2025: ["https://storage.googleapis.com/underdog-inc/underblog/2025_best_ball_mania_vi/"
           "best_ball_mania_vi_rd1.csv"],
}
# Finals files: each player's week-17 Underdog points (used only to check our scoring).
BBM_FINALS = {
    2021: "https://assets.underdogfantasy.com/underblog/BBM_II_Data_Dump_Finals_01312022.csv",
    2022: "https://storage.googleapis.com/underdog-inc/underblog/BBM_III_Dumps/BBM_III_Data_Dump_Finals_01302023.csv",
    2023: "https://storage.googleapis.com/underdog-inc/underblog/BBM_IV_Rosters/best_ball_mania_iv_2023_r4_results_pick_by_pick.csv",
    2024: "https://storage.googleapis.com/underdog-inc/underblog/2025_Best_Ball_Mania_V/best_ball_mania_v_rd4.csv",
    2025: "https://storage.googleapis.com/underdog-inc/underblog/2025_best_ball_mania_vi/best_ball_mania_vi_rd4.csv",
}
BBM_FINALS_WEEK = {2021: 17, 2022: 17, 2023: 17, 2024: 17, 2025: 17}
BBM1_XLSX = "https://storage.googleapis.com/underdog-inc/underblog/BBMData.xlsx"   # 2020, round only


# Seasons with no pick-by-pick release yet: Underdog's ADP itself, one snapshot a day.
#   slate:   Underdog's "2026 Season" slate (18-round best ball: BBM VII and its sister contests)
#   scoring: Underdog's best-ball scoring type (both ids are in Underdog's rankings-export file names)
#   open:    first BBM VII drafts; close: last day of drafting (cut-off 2026-09-10 00:07 UTC)
#   rosteros: a public GitHub repo that saved the slate's board every day at 13:00 UTC
#            (snapshots/adp_YYYY-MM-DD.csv), pinned to its last snapshot commit
UD_SNAPSHOTS = {
    2026: {"slate": "a9c04e81-1ace-4b16-a31d-4c725a47f16f", "scoring": "ccf300b0-9197-5951-bd96-cba84ad71e86",
           "open": "2026-04-27", "close": "2026-09-09",
           "rosteros": ("rosterOS-admin/rosterOS-data", "c19ddc3cbf82a350218b00df636641f425bf6080")},
}
UD_STATS_API = "https://stats.underdogfantasy.com/v1"


def adp_source(season: int) -> str:
    """Where a season's ADP comes from."""
    if season in BBM_FILES:
        return "bbm"            # Underdog's displayed ADP (projection_adp) on every pick
    if season == 2020:
        return "bbm1"           # BBM I: drafted round only -> ADP estimated to half a round
    if 2008 <= season <= 2019:
        return "ffc"            # Fantasy Football Calculator mock drafts, final ADP only
    if season in UD_SNAPSHOTS:
        return "ud"             # Underdog's ADP, saved day by day (exports, API close, daily copies)
    raise ValueError(f"no ADP source for {season}")


def ffc_format(season: int) -> str:
    if season >= 2018:
        return "half-ppr"
    if season >= 2010:
        return "ppr"
    return "standard"


SEASONS = list(range(2008, 2027))     # run.py skips a season until nflverse has all of week 17


def picks_for_slot(slot: int, teams: int = TEAMS, rounds: int = ROUNDS) -> list[int]:
    """Overall pick numbers of draft slot `slot` (1-based) in a snake draft."""
    out = []
    for r in range(1, rounds + 1):
        out.append((r - 1) * teams + slot if r % 2 == 1 else r * teams - slot + 1)
    return out
