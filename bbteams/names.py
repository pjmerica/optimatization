"""Match ADP names (Underdog, FFC) to nflverse player ids.

Underdog's files write "Amon-Ra St. Brown" as "AmonRa St Brown" and "Marvin Mims Jr." as
"Marvin Mims Jr"; FFC writes "LeVeon Bell". So names are compared letters-only, suffixes dropped,
first names reduced to a common form. Anything still ambiguous or missing is listed for review,
and data/aliases.csv (season,name,position,player_id) settles it by hand; player_id "none" means the
name matches nobody (no looser rule may pair it with someone else).
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np
import pandas as pd

from .config import ALIASES

SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}
# first-name forms that refer to the same person in different sources
FIRST = {
    "gabe": "gabriel", "josh": "joshua", "mitch": "mitchell", "eli": "elijah", "chig": "chigoziem",
    "hollywood": "marquise", "tank": "nathaniel", "nate": "nathaniel", "ken": "kenneth",
    "kenny": "kenneth", "cam": "cameron", "will": "william", "bill": "william", "mike": "michael",
    "matt": "matthew", "rob": "robert", "robbie": "robert", "robby": "robert", "bob": "robert", "chris": "christopher",
    "dan": "daniel", "danny": "daniel", "jeff": "jeffery", "jeffrey": "jeffery", "zach": "zachary",
    "zack": "zachary", "tony": "anthony", "ben": "benjamin", "pat": "patrick", "jon": "jonathan",
    "johnny": "john", "steve": "steven", "stephen": "steven", "dave": "david", "andy": "andrew",
    "drew": "andrew", "joe": "joseph", "joey": "joseph", "tom": "thomas", "tommy": "thomas",
    "jim": "james", "jimmy": "james", "jamie": "james", "rich": "richard", "ricky": "richard",
    "greg": "gregory", "alex": "alexander", "sam": "samuel", "nick": "nicholas",
    "bisi": "olabisi", "scotty": "scott",
}


def letters(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", s.lower().replace("-", "").replace(".", "").replace("'", ""))


def tokens(name: str) -> list[str]:
    t = [w for w in letters(name).split() if w]
    while len(t) > 1 and t[-1] in SUFFIXES:
        t = t[:-1]
    return t


def key(name: str) -> str:
    return "".join(tokens(name))


def key_first(name: str) -> str:
    t = tokens(name)
    if not t:
        return ""
    return "".join([FIRST.get(t[0], t[0])] + t[1:])


def last(name: str) -> str:
    t = tokens(name)
    return t[-1] if t else ""


def load_aliases() -> pd.DataFrame:
    if ALIASES.exists():
        return pd.read_csv(ALIASES, dtype=str).fillna("")
    return pd.DataFrame(columns=["season", "name", "position", "player_id"])


def match(src: pd.DataFrame, cand: pd.DataFrame, season: int) -> pd.DataFrame:
    """src: rows with name, position, and optionally team / bye.
    cand: one row per nflverse player this season: player_id, name, position, team, bye, total.
    Returns src with player_id and how (the rule that matched, or why not)."""
    cand = cand.copy()
    cand["k"] = cand.name.map(key)
    cand["kf"] = cand.name.map(key_first)
    cand["l"] = cand.name.map(last)
    cand["fi"] = cand.name.map(lambda n: (tokens(n) or [""])[0][:1])
    al = load_aliases()
    al = al[(al.season == "") | (al.season == str(season))]

    rows = list(src.itertuples(index=False))
    out_id: list = [None] * len(rows)
    out_how: list = ["unmatched"] * len(rows)
    blocked: set = set()

    def pick(c, how, team, bye):
        if len(c) == 1:
            return c.player_id.iloc[0], how
        if len(c) > 1:
            for col, val in (("team", team), ("bye", bye)):
                if val is not None and not pd.isna(val):
                    cc = c[c[col] == val]
                    if len(cc) == 1:
                        return cc.player_id.iloc[0], how + f"+{col}"
            cc = c.sort_values("total", ascending=False)
            return cc.player_id.iloc[0], how + "+most_points(ambiguous)"
        return None, None

    # Pass 1: aliases and exact names. Pass 2 (looser) may only use players nobody exact-matched,
    # so "Michael Thomas" cannot take Mike Thomas, and "Cade Johnson" cannot take Collin Johnson.
    for loose in (False, True):
        claimed = set(p for p in out_id if p is not None)
        free = cand[~cand.player_id.isin(claimed)]
        for i, row in enumerate(rows):
            if out_id[i] is not None or i in blocked:
                continue
            name, pos = row.name, row.position
            team = getattr(row, "team", None)
            bye = getattr(row, "bye", None)
            same_pos = lambda c: (c.position == pos) if pos else pd.Series(True, index=c.index)  # noqa: E731
            pid = h = None
            if not loose:
                a = al[(al.name == name) & ((al.position == "") | (al.position == pos) | (pos == ""))]
                if len(a):
                    if a.player_id.iloc[0] == "none":
                        blocked.add(i)
                        out_how[i] = "alias: none"
                    else:
                        out_id[i], out_how[i] = a.player_id.iloc[0], "alias"
                    continue
                k = key(name)
                for c, how in ((cand[(cand.k == k) & same_pos(cand)], "name+pos" if pos else "name"),
                               (cand[cand.k == k], "name")):
                    pid, h = pick(c, how, team, bye)
                    if pid is not None:
                        break
            else:
                kf = key_first(name)
                pid, h = pick(free[(free.kf == kf) & same_pos(free)], "nickname+pos" if pos else "nickname",
                              team, bye)
                if pid is None:
                    # same last name and first initial, and one first name is a short form
                    # ("PJ" = Phillip, "Dee" = D'Wayne) - never "Antonio" = "Avery"
                    f_src = (tokens(name) or [""])[0]
                    c = free[(free.l == last(name)) & same_pos(free) & (free.fi == f_src[:1])]
                    short = np.array([min(len((tokens(n) or [""])[0]), len(f_src)) <= 3 for n in c["name"]],
                                     dtype=bool)
                    c = c.loc[short]
                    if team is not None and not pd.isna(team):
                        c = c[c.team == team]
                    if len(c) == 1:
                        pid, h = c.player_id.iloc[0], "last+initial+pos"
            if pid is not None:
                out_id[i], out_how[i] = pid, h
    res = src.copy()
    res["player_id"] = out_id
    res["how"] = out_how
    return res
