"""Read each ADP source into one shape: daily per-player ADP.

Output columns: date (YYYY-MM-DD), name, position, src_id, n (picks that day), adp, pick_mean
  - bbm  (2021-2025): adp = median of Underdog's displayed ADP (projection_adp) on that day's picks
  - bbm1 (2020):      adp estimated from the drafted round (BBM I released rounds, not pick numbers)
  - ffc  (2008-2019): one "final" row per player, from Fantasy Football Calculator mock drafts
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import BBM1_XLSX, BBM_FILES, PROC, RAW, TEAMS, ffc_format
from .net import download, get_json

ADP_DIR = PROC / "adp"


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    o = np.argsort(values)
    v, w = values[o], weights[o]
    c = np.cumsum(w)
    return float(v[np.searchsorted(c, c[-1] / 2.0)])


def reduce_bbm_file(path: Path, chunksize: int = 500_000):
    """Stream one pick-by-pick CSV; return (adp_counts, pick_counts) aggregated by day and player.
    Only counts are kept: no draft, entry or user ids, no usernames."""
    head = pd.read_csv(path, nrows=0).columns
    tcol = "pick_created_time" if "pick_created_time" in head else "draft_time"
    idcol = "player_id" if "player_id" in head else "bye_week"
    use = [tcol, "player_name", "position_name", idcol, "projection_adp", "overall_pick_number"]
    if "tournament_round_number" in head:
        use.append("tournament_round_number")
    keys = ["date", "name", "position", "src_id"]
    adp_parts, pick_parts = [], []
    for ch in pd.read_csv(path, usecols=use, chunksize=chunksize, dtype={idcol: str}):
        if "tournament_round_number" in ch:
            ch = ch[ch.tournament_round_number == 1]
        ch = pd.DataFrame({
            "date": ch[tcol].astype(str).str[:10],
            "name": ch.player_name, "position": ch.position_name, "src_id": ch[idcol].fillna(""),
            "adp": ch.projection_adp.round(2), "pick": ch.overall_pick_number,
        })
        adp_parts.append(ch.groupby(keys + ["adp"], dropna=False).size().rename("n").reset_index())
        pick_parts.append(ch.groupby(keys + ["pick"]).size().rename("n").reset_index())
        if len(adp_parts) >= 8:
            adp_parts = [pd.concat(adp_parts).groupby(keys + ["adp"], dropna=False).n.sum().reset_index()]
            pick_parts = [pd.concat(pick_parts).groupby(keys + ["pick"]).n.sum().reset_index()]
    a = pd.concat(adp_parts).groupby(keys + ["adp"], dropna=False).n.sum().reset_index()
    p = pd.concat(pick_parts).groupby(keys + ["pick"]).n.sum().reset_index()
    return a, p


def bbm_daily(season: int, keep_raw: bool = False) -> pd.DataFrame:
    """Download (resumably) and reduce a season's BBM regular-season files. Cached."""
    out = ADP_DIR / f"bbm_{season}_daily.parquet"
    if out.exists():
        return pd.read_parquet(out)
    keys = ["date", "name", "position", "src_id"]
    adps, picks = [], []
    for url in BBM_FILES[season]:
        raw = RAW / "bbm" / f"{season}_{url.rsplit('/', 1)[1]}"
        part_out = ADP_DIR / "parts" / (raw.stem + ".parquet")
        part_pk = ADP_DIR / "parts" / (raw.stem + "_picks.parquet")
        if not part_out.exists():
            download(url, raw)
            a, p = reduce_bbm_file(raw)
            part_out.parent.mkdir(parents=True, exist_ok=True)
            a.to_parquet(part_out); p.to_parquet(part_pk)
            if not keep_raw:
                raw.unlink()
        adps.append(pd.read_parquet(part_out)); picks.append(pd.read_parquet(part_pk))
    a = pd.concat(adps).groupby(keys + ["adp"], dropna=False).n.sum().reset_index()
    p = pd.concat(picks).groupby(keys + ["pick"]).n.sum().reset_index()
    p.to_parquet(ADP_DIR / f"bbm_{season}_picks.parquet")
    rows = []
    for k, g in a.dropna(subset=["adp"]).groupby(keys):
        rows.append((*k, int(g.n.sum()), _weighted_median(g.adp.values, g.n.values)))
    d = pd.DataFrame(rows, columns=keys + ["n", "adp"])
    pm = p.assign(s=p.pick * p.n).groupby(keys)[["s", "n"]].sum()
    d = d.merge((pm.s / pm.n).rename("pick_mean").reset_index(), on=keys, how="left")
    d.to_parquet(out)
    return d


def bbm1_daily() -> pd.DataFrame:
    """BBM I (2020). Only the drafted round is known, so ADP = 12*(mean round - 1) + 6.5.
    Rows dated after the 2020 kickoff are playoff re-entries (their draft_time is the round's date)."""
    out = ADP_DIR / "bbm1_2020_daily.parquet"
    if out.exists():
        return _bbm1_adp(pd.read_parquet(out))
    raw = download(BBM1_XLSX, RAW / "bbm" / "BBMData_2020.xlsx")
    x = pd.read_excel(raw, usecols=["player", "drafted_round", "draft_time"])
    x["date"] = x.draft_time.astype(str).str[:10]
    x = x[x.date <= "2020-09-11"]
    g = x.groupby(["date", "player"]).agg(n=("drafted_round", "size"), rnd=("drafted_round", "mean")).reset_index()
    g["adp"] = TEAMS * (g.rnd - 1) + (TEAMS + 1) / 2
    g = g.rename(columns={"player": "name"})
    g["position"] = ""                      # BBM I has no position column: taken from nflverse
    g["src_id"] = ""
    g["pick_mean"] = g.adp
    g = g[["date", "name", "position", "src_id", "n", "adp", "pick_mean", "rnd"]]
    out.parent.mkdir(parents=True, exist_ok=True)
    g.to_parquet(out)
    return _bbm1_adp(g)


def _bbm1_adp(g: pd.DataFrame) -> pd.DataFrame:
    """ADP from the average drafted round: the middle of that round. A player only ever taken in
    the 18th round gets 216, like Underdog's own cap for its deepest players; otherwise picks
    211-216 could never be filled (someone is always left at the end of a real draft)."""
    g = g.copy()
    g["adp"] = np.where(g.rnd >= 18, 216.0, TEAMS * (g.rnd - 1) + (TEAMS + 1) / 2)
    g["pick_mean"] = g.adp
    return g


FFC_TEAM = {"JAC": "JAX", "LAR": "LA", "STL": "STL", "SD": "SD", "OAK": "OAK", "WSH": "WAS"}


# FFC's archive for a year is only its last day or two of mock drafts, and one format's list can have
# holes: 2012 PPR lists 92 players and misses Jimmy Graham, Marshawn Lynch and Adrian Peterson, who
# are in 2012 standard. A player missing from the season's format takes his ADP from the nearest
# other format, in this order; `fill_from` records it ("" = the season's own format).
FFC_FILL = {"standard": ["ppr", "half-ppr"], "ppr": ["half-ppr", "standard"], "half-ppr": ["ppr", "standard"]}


def _ffc_list(fmt: str, season: int) -> pd.DataFrame | None:
    js = get_json(f"https://fantasyfootballcalculator.com/api/v1/adp/{fmt}",
                  {"teams": 12, "year": season, "position": "all"})
    if js.get("status") != "Success" or not js.get("players"):
        return None
    d = pd.DataFrame(js["players"])
    d = d[d.position.isin(["QB", "RB", "WR", "TE"])]
    meta = js["meta"]
    return pd.DataFrame({
        "date": meta["end_date"], "name": d.name, "position": d.position,
        "src_id": d.player_id.astype(str), "n": d.times_drafted, "adp": d.adp,
        "pick_mean": d.adp, "team": d.team.replace(FFC_TEAM), "high": d.high, "low": d.low,
        "format": fmt, "ffc_drafts": meta["total_drafts"], "fill_from": "",
    })


def ffc_final(season: int) -> pd.DataFrame:
    out = ADP_DIR / f"ffc_{season}.parquet"
    if out.exists():
        return pd.read_parquet(out)
    from .names import key
    fmt = ffc_format(season)
    d = _ffc_list(fmt, season)
    if d is None:
        raise RuntimeError(f"FFC {fmt} {season}: no players")
    for other in FFC_FILL[fmt]:
        o = _ffc_list(other, season)
        if o is None:
            continue
        have_id = set(d.src_id)
        have_name = set(zip(d.name.map(key), d.position))
        new = ~o.src_id.isin(have_id) & ~pd.Series([k in have_name for k in zip(o.name.map(key), o.position)],
                                                    index=o.index)
        add = o[new].assign(date=d.date.iloc[0], fill_from=other)   # one day for the whole list
        d = pd.concat([d, add], ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(out)
    return d
