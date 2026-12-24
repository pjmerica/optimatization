"""Read each ADP source into one shape: daily per-player ADP.

Output columns: date (YYYY-MM-DD), name, position, src_id, n (picks that day), adp, pick_mean
  - bbm  (2021-2025): adp = median of Underdog's displayed ADP (projection_adp) on that day's picks
  - bbm1 (2020):      adp estimated from the drafted round (BBM I released rounds, not pick numbers)
  - ffc  (2008-2019): one "final" row per player, from Fantasy Football Calculator mock drafts
  - ud   (2026):      Underdog's displayed ADP, one snapshot a day (n = 1); see ud_daily
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from .config import BBM1_XLSX, BBM_FILES, PROC, RAW, TEAMS, UD_SNAPSHOTS, UD_STATS_API, ffc_format
from .names import key, key_first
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


def bbm_started_per_day(season: int) -> dict[str, int]:
    """Drafts started per date (picks numbered 1), from the cached pick counts bbm_daily writes."""
    path = ADP_DIR / f"bbm_{season}_picks.parquet"
    if not path.exists():
        bbm_daily(season)
    p = pd.read_parquet(path, columns=["date", "pick", "n"])
    return {str(k): int(v) for k, v in p[p.pick == 1].groupby("date").n.sum().items()}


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


# --- Underdog ADP snapshots (seasons with no pick-by-pick release) ----------------------------------
#
# Each day of the draft season gets one list of Underdog's displayed ADP, from the best source that
# has the day (scripts/gather_ud_exports.py collects the inputs into data/raw/underdog/{season}/):
#   underdog_export    Underdog's rankings export (every player on the slate; "-" = no ADP)
#   underdog_close     Underdog's stats API: a closed slate keeps the ADP it had when drafting stopped
#   rosteros_snapshot  rosterOS-data's daily copy of the board (13:00 UTC), keyed by player_id: on all 40
#                      days with an export too (Apr 28 - Aug 23) every ADP it lists equals the export's.
#                      Its scraper skips players Underdog lists as fullbacks (Juszczyk and others, all at
#                      ~216), so on its days they are not in the pool
#   dashboard_export   the price dashboard's copy of an Underdog export, players under 216 only
#   dashboard_sheet    the price dashboard's daily pull of a public Google Sheet's "UD ADP" column
# The two dashboard copies write 216 both for Underdog's real 216 (its cap) and for "no ADP", so on
# those days nobody at 216 is in the pool: stricter than the day really was, never looser. A copy
# (rosterOS or the dashboard) that repeats 90%+ of an earlier day's (player, ADP) pairs is stale or
# adds nothing, and the day falls to its next source (two real days share at most 48%; the sheet went
# days without updating). An export or the close is never dropped.
UD_TEAM_FIX = {"LAR": "LA", "JAC": "JAX", "WSH": "WAS", "LVR": "LV"}   # Underdog abbreviation -> nflverse
DASHBOARD_NO_ADP = 216.0
STALE_OVERLAP = 0.9
FIRST_PARTY = ("underdog_export", "underdog_close")


def ud_dir(season: int) -> Path:
    return RAW / "underdog" / str(season)


def ud_players(season: int) -> pd.DataFrame:
    """Every player on the season's slate (Underdog stats API, cached): src_id (appearance id, the `id`
    of the rankings export), player_id, name, position, team (nflverse abbreviation), adp_close."""
    cfg = UD_SNAPSHOTS[season]
    d = ud_dir(season) / "api"
    base = f"{UD_STATS_API}/slates/{cfg['slate']}"
    app = json.loads(download(f"{base}/scoring_types/{cfg['scoring']}/appearances",
                              d / "appearances.json").read_text(encoding="utf-8"))["appearances"]
    ply = {p["id"]: p for p in json.loads(download(f"{base}/players", d / "players.json")
                                          .read_text(encoding="utf-8"))["players"]}
    teams = {t["id"]: t["abbr"] for t in json.loads(download(f"{UD_STATS_API}/teams", d / "teams.json")
                                                    .read_text(encoding="utf-8"))["teams"]}
    rows = []
    for a in app:
        p = ply[a["player_id"]]
        adp = (a.get("projection") or {}).get("adp")
        team = teams.get(p.get("team_id") or a.get("team_id"))
        rows.append({"src_id": a["id"], "player_id": a["player_id"], "name": f"{p['first_name']} {p['last_name']}".strip(),
                     "position": p["position_name"], "team": UD_TEAM_FIX.get(team, team),
                     "adp_close": pd.to_numeric(adp, errors="coerce")})
    pl = pd.DataFrame(rows)
    # the draft room's slot (QB/RB/WR/TE) is the export's slotName, not the API's position (Kyle
    # Juszczyk: FB -> RB, Connor Heyward: FB -> TE, Gee Scott: WR -> TE); the latest export wins
    slot = {}
    for f in sorted((ud_dir(season) / "exports").glob("ud_rank_*.csv")):
        r = pd.read_csv(f, dtype=str, usecols=["id", "slotName"])
        slot.update(zip(r.id, r.slotName))
    pl["position"] = pl.src_id.map(slot).fillna(pl.position.replace({"FB": "RB"}))
    return pl


def _read_export(path: Path) -> pd.Series:
    r = pd.read_csv(path, dtype=str)
    return pd.Series(pd.to_numeric(r.adp, errors="coerce").values, index=r.id.values).dropna()


def ud_rosteros(season: int) -> dict[str, Path]:
    """rosterOS-data's daily copies of the slate's board inside the draft season, downloaded once into
    data/raw/underdog/{season}/rosteros/ from the pinned commit. Days it lacks are absent."""
    cfg = UD_SNAPSHOTS[season]
    if "rosteros" not in cfg:
        return {}
    repo, ref = cfg["rosteros"]
    d = ud_dir(season) / "rosteros"
    tree = json.loads(download(f"https://api.github.com/repos/{repo}/git/trees/{ref}?recursive=1",
                               d / f"tree_{ref[:10]}.json").read_text(encoding="utf-8"))
    if tree.get("truncated"):
        raise RuntimeError(f"{repo}: file list truncated")
    out = {}
    for t in tree["tree"]:
        m = re.fullmatch(r"snapshots/adp_(\d{4}-\d\d-\d\d)\.csv", t["path"])
        if m and cfg["open"] <= m[1] < cfg["close"]:
            out[m[1]] = download(f"https://raw.githubusercontent.com/{repo}/{ref}/{t['path']}",
                                 d / f"adp_{m[1]}.csv")
    return dict(sorted(out.items()))


def _read_rosteros(path: Path, app_of: dict) -> tuple[pd.Series, str]:
    """A rosterOS copy as appearance id -> ADP. Its scraper writes a bare "216" for a player Underdog
    pulled from the board ("-" on Underdog; only Ricky Pearsall, from Aug 5); Underdog's own values
    always carry one decimal, its cap included ("216.0"), so a value without one is no ADP."""
    r = pd.read_csv(path, dtype=str)
    adp = pd.to_numeric(r.adp.where(r.adp.str.contains(".", regex=False)), errors="coerce")
    s = pd.Series(adp.values, index=r.id.map(app_of).values)
    miss = int((s.index.isna() & s.notna()).sum())
    return s[s.index.notna()].dropna(), (f"{miss} players with an ADP not on the slate" if miss else "")


def _ud_id(pl: pd.DataFrame, name: str, pos: str):
    """The slate's player for a dashboard name: same position, same name (or nickname form); None
    unless exactly one player fits."""
    for col, k in (("k", key(name)), ("kf", key_first(name))):
        c = pl[(pl[col] == k) & (pl.position == pos)]
        if len(c) == 1:
            return c.src_id.iat[0]
    return None


def ud_daily(season: int) -> pd.DataFrame:
    """Daily Underdog ADP for a snapshot season. Cached in data/processed/adp/ud_{season}_daily.parquet;
    ud_{season}_days.csv lists every day considered, its source, and why any was dropped."""
    out = ADP_DIR / f"ud_{season}_daily.parquet"
    if out.exists():
        return pd.read_parquet(out)
    cfg = UD_SNAPSHOTS[season]
    pl = ud_players(season)
    days: dict[str, list[tuple[str, pd.Series, str]]] = {}         # each day's sources, best first
    exports = {}
    for f in sorted((ud_dir(season) / "exports").glob("ud_rank_*.csv")):   # same day: the later one wins
        if cfg["open"] <= f.name[8:18] < cfg["close"]:
            exports[f.name[8:18]] = f
    for day, f in exports.items():
        days.setdefault(day, []).append(("underdog_export", _read_export(f), f.name))
    days.setdefault(cfg["close"], []).append(
        ("underdog_close", pl.set_index("src_id").adp_close.dropna(), "Underdog stats API"))
    app_of = dict(zip(pl.player_id, pl.src_id)) if "player_id" in pl else {}
    for day, f in ud_rosteros(season).items():
        days.setdefault(day, []).append(("rosteros_snapshot", *_read_rosteros(f, app_of)))
    sheet = ud_dir(season) / "sheet_history.csv"
    if sheet.exists():
        h = pd.read_csv(sheet, dtype=str)
        h["adp"] = pd.to_numeric(h.adp, errors="coerce")
        h = h[(h.date >= cfg["open"]) & (h.date < cfg["close"])]
        pl = pl.assign(k=pl.name.map(key), kf=pl.name.map(key_first))
        ids = {(n, p): _ud_id(pl, n, p) for n, p in h[["name", "pos"]].drop_duplicates().itertuples(index=False)}
        h["src_id"] = [ids[(n, p)] for n, p in zip(h.name, h.pos)]
        for day, g in h.groupby("date"):
            src = "manual" if g.source.eq("manual").any() else "auto"     # an Underdog export beats the sheet
            g = g[g.source == src]
            s = g[g.adp < DASHBOARD_NO_ADP].dropna(subset=["src_id"]).drop_duplicates("src_id").set_index("src_id").adp
            miss = g[g.adp < DASHBOARD_NO_ADP].src_id.isna().sum()
            days.setdefault(day, []).append(("dashboard_export" if src == "manual" else "dashboard_sheet", s,
                                             f"{miss} names under 216 not matched to the slate" if miss else ""))
    rows, log, seen = [], [], []
    info = pl.set_index("src_id")
    for day in sorted(days):
        for kind, s, note in days[day]:
            s = s[s.index.isin(info.index)]
            pairs = {(i, round(float(a), 1)) for i, a in s.items() if a < DASHBOARD_NO_ADP}
            if kind not in FIRST_PARTY and seen:
                over, like = max((len(pairs & q) / max(len(pairs), 1), d) for d, q in seen)
                if over >= STALE_OVERLAP:
                    log.append((day, kind, len(s), False, f"stale copy: {over:.0%} the same as {like}"))
                    continue
            seen.append((day, pairs))
            log.append((day, kind, len(s), True, note))
            for i, a in s.items():
                rows.append((day, info.at[i, "name"], info.at[i, "position"], i, info.at[i, "team"], 1, float(a), float(a), kind))
            break
    d = pd.DataFrame(rows, columns=["date", "name", "position", "src_id", "team", "n", "adp", "pick_mean", "kind"])
    out.parent.mkdir(parents=True, exist_ok=True)
    d.to_parquet(out)
    pd.DataFrame(log, columns=["date", "source", "players", "used", "note"]).to_csv(
        ADP_DIR / f"ud_{season}_days.csv", index=False)
    return d
