import pandas as pd

import bbteams.names as names_mod
from bbteams.names import key, key_first, match


def no_aliases():
    return pd.DataFrame(columns=["season", "name", "position", "player_id"])


def cand():
    return pd.DataFrame([
        ("id_mike_thomas", "Mike Thomas", "WR", "CIN", "10", 50.0),
        ("id_collin", "Collin Johnson", "WR", "NYG", "10", 40.0),
        ("id_stbrown", "Amon-Ra St. Brown", "WR", "DET", "9", 200.0),
        ("id_robbie", "Robbie Anderson", "WR", "CAR", "13", 90.0),
        ("id_mims", "Marvin Mims Jr.", "WR", "DEN", "14", 60.0),
        ("id_gainwell", "Kenny Gainwell", "RB", "PHI", "7", 80.0),
        ("id_taysom", "Taysom Hill", "QB", "NO", "6", 100.0),
        ("id_mw_lac", "Mike Williams", "WR", "LAC", "7", 150.0),
        ("id_mw_nyj", "Mike Williams", "WR", "NYJ", "10", 5.0),
        ("id_avery", "Avery Williams", "RB", "ATL", "6", 10.0),
        ("id_pj", "PJ Walker", "QB", "CAR", "13", 30.0),
    ], columns=["player_id", "name", "position", "team", "bye", "total"])


def test_keys():
    assert key("AmonRa St Brown") == key("Amon-Ra St. Brown")
    assert key("Marvin Mims Jr") == key("Marvin Mims Jr.") == key("Marvin Mims")
    assert key_first("Kenneth Gainwell") == key_first("Kenny Gainwell")
    assert key_first("Robby Anderson") == key_first("Robbie Anderson")


def test_match_rules(monkeypatch):
    monkeypatch.setattr(names_mod, "load_aliases", no_aliases)
    src = pd.DataFrame([
        ("Michael Thomas", "WR", None),   # Saints WR who did not play: must NOT take Mike Thomas
        ("Mike Thomas", "WR", None),
        ("Cade Johnson", "WR", None),     # must NOT take Collin Johnson
        ("Collin Johnson", "WR", None),
        ("AmonRa St Brown", "WR", None),
        ("Robby Anderson", "WR", None),
        ("Marvin Mims Jr", "WR", None),
        ("Kenneth Gainwell", "RB", None),
        ("Taysom Hill", "TE", None),      # Underdog lists him at TE
        ("Mike Williams", "WR", "7"),     # two Mike Williams: the bye week decides
        ("Antonio Williams", "RB", None),  # must NOT take Avery Williams
        ("Phillip Walker", "QB", None),    # = PJ Walker
    ], columns=["name", "position", "bye"])
    m = match(src, cand(), 2021).set_index("name")
    assert m.loc["Mike Thomas", "player_id"] == "id_mike_thomas"
    assert pd.isna(m.loc["Michael Thomas", "player_id"])
    assert pd.isna(m.loc["Cade Johnson", "player_id"])
    assert m.loc["AmonRa St Brown", "player_id"] == "id_stbrown"
    assert m.loc["Robby Anderson", "player_id"] == "id_robbie"
    assert m.loc["Marvin Mims Jr", "player_id"] == "id_mims"
    assert m.loc["Kenneth Gainwell", "player_id"] == "id_gainwell"
    assert m.loc["Taysom Hill", "player_id"] == "id_taysom"
    assert m.loc["Mike Williams", "player_id"] == "id_mw_lac"
    assert pd.isna(m.loc["Antonio Williams", "player_id"])
    assert m.loc["Phillip Walker", "player_id"] == "id_pj"


def test_alias_applies_even_without_position(monkeypatch):
    monkeypatch.setattr(names_mod, "load_aliases", lambda: pd.DataFrame(
        [["", "Robby Anderson", "WR", "id_robbie"]], columns=["season", "name", "position", "player_id"]))
    src = pd.DataFrame([("Robby Anderson", "WR"), ("Robby Anderson", "")], columns=["name", "position"])
    m = match(src, cand(), 2020)
    assert list(m.player_id) == ["id_robbie", "id_robbie"] and set(m.how) == {"alias"}


def test_alias_none_blocks_looser_rules(monkeypatch):
    # 2026: Underdog's free agent "Joe Reed" must not become Ja'Seem Reed by last name + initial
    monkeypatch.setattr(names_mod, "load_aliases", lambda: pd.DataFrame(
        [["2020", "Phillip Walker", "QB", "none"]], columns=["season", "name", "position", "player_id"]))
    src = pd.DataFrame([("Phillip Walker", "QB")], columns=["name", "position"])
    m = match(src, cand(), 2020)
    assert pd.isna(m.player_id.iat[0]) and m.how.iat[0] == "alias: none"
    assert match(src, cand(), 2021).player_id.iat[0] == "id_pj"          # other seasons unaffected
