"""Underdog ADP snapshots (2026): which source each day comes from, stale copies, and 216."""
import pandas as pd

from bbteams import adp_sources
from bbteams.scoring import _complete

SEASON = 2099
CFG = {"slate": "s", "scoring": "t", "open": "2099-05-01", "close": "2099-09-09"}
PLAYERS = pd.DataFrame({
    "src_id": ["a", "b", "c", "d"],
    "name": ["Jahmyr Gibbs", "Marquise Brown", "Deep Flier", "Never Drafted"],
    "position": ["RB", "WR", "WR", "TE"],
    "team": ["DET", "KC", "SF", "NYJ"],
    "adp_close": [1.0, 120.0, 216.0, float("nan")],
})


def _export(path, rows):
    pd.DataFrame({"id": [r[0] for r in rows], "firstName": "x", "lastName": "y", "slotName": "WR",
                  "adp": [r[1] for r in rows]}).to_csv(path, index=False)


def _setup(monkeypatch, tmp_path, sheet_rows):
    raw = tmp_path / "raw"
    (raw / "exports").mkdir(parents=True)
    _export(raw / "exports" / "ud_rank_2099-05-01T1200.csv", [("a", "1.5"), ("b", "100.2"), ("c", "216"), ("d", "-")])
    _export(raw / "exports" / "ud_rank_2099-05-03T1200.csv", [("a", "1.4"), ("b", "101.0"), ("c", "216"), ("d", "-")])
    pd.DataFrame(sheet_rows, columns=["date", "name", "pos", "team", "adp", "source"]).to_csv(
        raw / "sheet_history.csv", index=False)
    monkeypatch.setattr(adp_sources, "UD_SNAPSHOTS", {SEASON: CFG})
    monkeypatch.setattr(adp_sources, "ud_dir", lambda season: raw)
    monkeypatch.setattr(adp_sources, "ud_players", lambda season: PLAYERS.copy())
    monkeypatch.setattr(adp_sources, "ADP_DIR", tmp_path / "adp")


def test_days_sources_and_stale_copies(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, [
        ("2099-05-01", "Jahmyr Gibbs", "RB", "DET", "9.9", "auto"),        # export day: the sheet is ignored
        ("2099-05-02", "Jahmyr Gibbs", "RB", "DET", "1.5", "auto"),        # = 05-01 export: stale copy
        ("2099-05-02", "Marquise Brown", "WR", "KC", "100.2", "auto"),
        ("2099-05-04", "Jahmyr Gibbs", "RB", "DET", "1.2", "auto"),        # a manual row the same day wins
        ("2099-05-04", "Jahmyr Gibbs", "RB", "DET", "1.3", "manual"),
        ("2099-05-04", "Hollywood Brown", "WR", "KC", "98.0", "manual"),   # nickname form of Marquise
        ("2099-05-04", "Deep Flier", "WR", "SF", "216", "manual"),        # 216 on a copy: not in the pool
        ("2099-05-04", "Nobody Known", "WR", "SF", "150", "manual"),      # not on the slate: dropped, noted
    ])
    d = adp_sources.ud_daily(SEASON)
    got = {(r.date, r.src_id): r.adp for r in d.itertuples()}
    assert got == {
        ("2099-05-01", "a"): 1.5, ("2099-05-01", "b"): 100.2, ("2099-05-01", "c"): 216.0,
        ("2099-05-03", "a"): 1.4, ("2099-05-03", "b"): 101.0, ("2099-05-03", "c"): 216.0,
        ("2099-05-04", "a"): 1.3, ("2099-05-04", "b"): 98.0,
        ("2099-09-09", "a"): 1.0, ("2099-09-09", "b"): 120.0, ("2099-09-09", "c"): 216.0,
    }
    days = pd.read_csv(tmp_path / "adp" / f"ud_{SEASON}_days.csv").set_index("date")
    assert days.loc["2099-05-02", "used"] == False  # noqa: E712
    assert "stale copy" in days.loc["2099-05-02", "note"]
    assert days.loc["2099-05-04", "source"] == "dashboard_export"
    assert "1 names" in days.loc["2099-05-04", "note"]
    assert days.loc["2099-09-09", "source"] == "underdog_close"
    assert set(d[d.src_id == "b"].name) == {"Marquise Brown"}          # Underdog's name on every day


def test_rosteros_copies(monkeypatch, tmp_path):
    _setup(monkeypatch, tmp_path, [
        ("2099-05-06", "Jahmyr Gibbs", "RB", "DET", "1.1", "auto"),        # rosterOS 05-06 is stale: the sheet fills
        ("2099-05-06", "Marquise Brown", "WR", "KC", "97.0", "auto"),
        ("2099-05-07", "Jahmyr Gibbs", "RB", "DET", "9.9", "auto"),        # rosterOS has 05-07: the sheet is not used
    ])
    pl = PLAYERS.assign(player_id=["pa", "pb", "pc", "pd"])
    monkeypatch.setattr(adp_sources, "ud_players", lambda season: pl.copy())
    ros = tmp_path / "raw" / "rosteros"
    ros.mkdir()
    def snap(day, rows):
        pd.DataFrame({"id": [r[0] for r in rows], "firstName": "x", "lastName": "y",
                      "adp": [r[1] for r in rows]}).to_csv(ros / f"adp_{day}.csv", index=False)
        return ros / f"adp_{day}.csv"
    files = {
        "2099-05-01": snap("2099-05-01", [("pa", "7.7"), ("pb", "7.7")]),               # export day: export wins
        "2099-05-05": snap("2099-05-05", [("pa", "1.2"), ("pb", "99.0"), ("pc", "216.0"), ("pd", "-")]),
        "2099-05-06": snap("2099-05-06", [("pa", "1.2"), ("pb", "99.0"), ("pc", "216.0")]),  # copy of 05-05
        "2099-05-07": snap("2099-05-07", [("pa", "1.3"), ("pb", "216"), ("pc", "216.0"),     # bare 216: pulled
                                          ("zz", "50.0")]),                                    # not on the slate
    }
    monkeypatch.setattr(adp_sources, "ud_rosteros", lambda season: files)
    d = adp_sources.ud_daily(SEASON)
    got = {(r.date, r.src_id): r.adp for r in d.itertuples() if r.date >= "2099-05-05" and r.date < "2099-09-09"}
    assert got == {
        ("2099-05-05", "a"): 1.2, ("2099-05-05", "b"): 99.0, ("2099-05-05", "c"): 216.0,
        ("2099-05-06", "a"): 1.1, ("2099-05-06", "b"): 97.0,
        ("2099-05-07", "a"): 1.3, ("2099-05-07", "c"): 216.0,
    }
    assert set(d[d.date == "2099-05-01"].adp) == {1.5, 100.2, 216.0}
    days = pd.read_csv(tmp_path / "adp" / f"ud_{SEASON}_days.csv")
    used = days[days.used].set_index("date").source
    assert used["2099-05-01"] == "underdog_export"
    assert used["2099-05-05"] == "rosteros_snapshot" and used["2099-05-07"] == "rosteros_snapshot"
    assert used["2099-05-06"] == "dashboard_sheet"
    dropped = days[~days.used].set_index("date")
    assert dropped.loc["2099-05-06", "source"] == "rosteros_snapshot"
    assert "stale copy" in dropped.loc["2099-05-06", "note"]
    assert "1 players" in days[days.used].set_index("date").loc["2099-05-07", "note"]


def test_season_complete_needs_week_17_or_later():
    def stats(weeks_teams):
        return pd.DataFrame([{"season_type": "REG", "week": w, "team": t} for w, ts in weeks_teams for t in ts])
    teams = [f"T{i}" for i in range(32)]
    assert not _complete(stats([(1, teams), (15, teams)]))
    assert not _complete(stats([(1, teams), (17, teams[:10])]))          # week 17 under way
    assert _complete(stats([(1, teams), (17, teams)]))
    assert _complete(stats([(1, teams), (17, teams[:30]), (18, teams)]))  # 2022: a cancelled week-17 game
