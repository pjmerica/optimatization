"""FFC gap filling: a player missing from the season's own format takes his ADP from another format
(2012 PPR missed Jimmy Graham, Marshawn Lynch and Adrian Peterson)."""
import pandas as pd

from bbteams import adp_sources


def _list(fmt, date, rows):
    return pd.DataFrame({
        "date": date, "name": [r[0] for r in rows], "position": [r[1] for r in rows],
        "src_id": [r[2] for r in rows], "n": 10, "adp": [r[3] for r in rows], "pick_mean": [r[3] for r in rows],
        "team": "", "high": 0, "low": 0, "format": fmt, "ffc_drafts": 300, "fill_from": "",
    })


def test_fill_missing_players_from_other_formats(monkeypatch, tmp_path):
    lists = {
        "ppr": _list("ppr", "2012-09-05", [("Arian Foster", "RB", "1", 1.4), ("Le'Veon Bell", "RB", "9", 80.0)]),
        "half-ppr": None,
        "standard": _list("standard", "2012-09-04", [
            ("Arian Foster", "RB", "1", 1.2),        # same id: keep the PPR row
            ("LeVeon Bell", "RB", "99", 78.8),        # same name and position, other id: keep the PPR row
            ("Adrian Peterson", "RB", "3", 18.4),     # missing from PPR: filled
            ("Adrian Peterson", "TE", "4", 150.0),    # same name, other position: a different player
        ]),
    }
    monkeypatch.setattr(adp_sources, "_ffc_list", lambda fmt, season: lists[fmt])
    monkeypatch.setattr(adp_sources, "ADP_DIR", tmp_path)
    monkeypatch.setattr(adp_sources, "ffc_format", lambda season: "ppr")
    d = adp_sources.ffc_final(2012)
    got = {(r.name, r.position): (r.adp, r.fill_from) for r in d.itertuples()}
    assert got == {
        ("Arian Foster", "RB"): (1.4, ""), ("Le'Veon Bell", "RB"): (80.0, ""),
        ("Adrian Peterson", "RB"): (18.4, "standard"), ("Adrian Peterson", "TE"): (150.0, "standard"),
    }
    assert set(d.date) == {"2012-09-05"}         # one draft day for the whole list
