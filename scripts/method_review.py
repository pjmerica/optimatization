"""Measurements behind reviews/METHOD_REVIEW.md. Each part writes CSVs to reviews/data/.

  py scripts/method_review.py drafts calib boards      # data checks (fast)
  py scripts/method_review.py simcal                   # simulator vs empirical availability
  py scripts/method_review.py luck                     # how lucky the published teams needed to be
  py scripts/method_review.py finals                   # real BBM finals vs the optimum
  py scripts/method_review.py slots players            # slot effect, most valuable picks
  py scripts/method_review.py concentration            # near-optimal lineups, value of each pick
"""
from __future__ import annotations

import json
import os
import sys
import time

for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from bbteams import availability as av  # noqa: E402
from bbteams.config import PROC, RAW, RESULTS, TEAMS, picks_for_slot  # noqa: E402

OUT = ROOT / "reviews" / "data"
ALPHA = ROOT / "results_alpha"
BBM = [2021, 2022, 2023, 2024, 2025]
TARGET = {"week17": [17], "weeks15_17": [15, 16, 17], "season": list(range(1, 18))}


def save(df: pd.DataFrame, name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / name, index=False)
    print(f"-> reviews/data/{name} ({len(df)} rows)")


def players(season):
    return pd.read_parquet(PROC / f"season_{season}" / "players.parquet")


# --- data checks --------------------------------------------------------------------------------

def drafts():
    rows = []
    for y in BBM:
        c = av.load_counts(y)
        d = av.drafts_per_day(c)
        w = av.final_window(c)
        adp_days = pd.read_parquet(PROC / f"season_{y}" / "adp_days.parquet").index
        rows.append({
            "season": y, "drafts": int(d.started.sum()), "drafts_check_last_pick": int(d.last_pick.sum()),
            "dates": len(d), "days_pick_counts_differ": int((d.max_k > d.min_k).sum()),
            "first_date": d.index.min(), "last_start": max(x for x in d.index if d.started[x] > 0),
            "last_date": d.index.max(), "published_final_day": adp_days[-1],
            "published_final_day_started": int(d.started.get(adp_days[-1], 0)),
            "published_final_day_picks": int(c[c.date == adp_days[-1]].n.sum()),
            "window_first": w[0], "window_last": w[-1],
            "window_started": int(d.loc[w].started.sum()),
            "window_min_drafts_any_pick": int(c[c.date.isin(w)].groupby("pick").n.sum().min()),
            "median_started_per_day": float(d.started[d.started > 0].median()),
        })
    save(pd.DataFrame(rows), "drafts.csv")


def calib():
    """How the published rules compare with the empirical availability at the close."""
    rows, lag = [], []
    for y in BBM:
        _, keys, share, S = av.final_survival(y)
        kix = {k: i for i, k in enumerate(keys)}
        pl = players(y)
        pool = pl[(pl.adp_final > 0) & pl.player_id.isin(kix)]
        q50, q80 = av.cutoff(S, 0.5), av.cutoff(S, 0.8)
        pk = np.arange(av.PICKS + 1)
        for r in pool.itertuples(index=False):
            i = kix[r.player_id]
            a = float(r.adp_final)
            s = share[i, 1:]
            taken = s.sum()
            rows.append({
                "season": y, "player_id": r.player_id, "name": r.name, "pos": r.pos, "adp": a,
                "round": min(int((a - 1) // TEAMS) + 1, 18),
                "S_at_adp": S[i, min(max(int(np.floor(a)), 1), av.PICKS)],
                "S_at_adp12": S[i, min(max(int(np.floor(a + 12)), 1), av.PICKS)],
                "q50": q50[i], "q80": q80[i],
                "mean_pick": float((s * pk[1:]).sum() / taken) if taken > 0 else np.nan,
                "drafted_share": float(taken),
            })
        # displayed ADP vs where players really went, and the week-before trend (lag of the board)
        dd = pd.read_parquet(PROC / "adp" / f"bbm_{y}_daily.parquet")
        m = av.player_map(y)
        dd = dd.merge(m, on=av.KEYS, how="left").dropna(subset=["player_id"])
        dd = dd.groupby(["date", "player_id"]).apply(
            lambda g: pd.Series({"adp": np.average(g.adp, weights=g.n), "pick_mean": np.average(g.pick_mean, weights=g.n),
                                 "n": g.n.sum()}), include_groups=False).reset_index()
        w = av.final_window(av.load_counts(y))
        before = sorted(x for x in dd.date.unique() if x < w[0])[-7:]
        a_now = dd[dd.date.isin(w)].groupby("player_id").apply(
            lambda g: pd.Series({"adp_disp": np.average(g.adp, weights=g.n), "pick_mean": np.average(g.pick_mean, weights=g.n),
                                 "n": g.n.sum()}), include_groups=False)
        a_then = dd[dd.date.isin(before)].groupby("player_id").apply(lambda g: np.average(g.adp, weights=g.n), include_groups=False)
        a_now["adp_week_before"] = a_then
        a_now["season"] = y
        lag.append(a_now.reset_index())
    save(pd.DataFrame(rows), "calib.csv")
    save(pd.concat(lag), "adp_lag.csv")


def boards():
    """Does a day's displayed ADP mix two of Underdog's boards? From the per-file ADP counts
    (date, player, displayed ADP, picks), kept from the reduce step (copied to data/raw/parts/)."""
    rows = []
    files = [f for f in sorted((RAW / "parts").glob("*.parquet")) if not f.stem.endswith("_picks")]
    for y in sorted({int(f.name[:4]) for f in files}):
        a = pd.concat(pd.read_parquet(f) for f in files if int(f.name[:4]) == y).dropna(subset=["adp"])
        a = a.groupby(["date", *av.KEYS, "adp"], as_index=False).n.sum()
        adp_days = pd.read_parquet(PROC / f"season_{y}" / "adp_days.parquet").index
        for day in [adp_days[-1]] + list(adp_days[-8:-1]):
            g = a[a.date == day]
            if g.empty:
                continue
            per = g.groupby(av.KEYS).agg(k=("adp", "nunique"), lo=("adp", "min"), hi=("adp", "max"), n=("n", "sum"))
            per = per[per.n >= 5]
            top = g.sort_values("n").groupby(av.KEYS).tail(1).set_index(av.KEYS).n
            per["main_share"] = top.reindex(per.index) / per.n
            rows.append({"season": y, "date": day, "final_day": day == adp_days[-1], "players": len(per),
                         "with_2plus_values": int((per.k >= 2).sum()),
                         "median_spread": float((per.hi - per.lo).median()),
                         "p90_spread": float((per.hi - per.lo).quantile(0.9)),
                         "max_spread": float((per.hi - per.lo).max()),
                         "median_main_value_share": float(per.main_share.median())})
    save(pd.DataFrame(rows), "boards.csv")


# --- the draft simulator ---------------------------------------------------------------------------

def simcal():
    rows = []
    for y in BBM:
        dates, keys, share, S = av.final_survival(y)
        h = av.hazards(share, S)
        t = time.time()
        sim = av.simulate_marginals(h, n_sims=2000, seed=y)
        pl = players(y)
        kix = {k: i for i, k in enumerate(keys)}
        pool = pl[(pl.adp_final > 0) & pl.player_id.isin(kix)]
        idx = np.array([kix[p] for p in pool.player_id])
        E, M = S[idx, 1:av.PICKS + 1], sim[idx, 1:av.PICKS + 1]
        live = (E > 0.02) & (E < 0.98)
        rows.append({"season": y, "players": len(idx), "sims": 2000, "seconds": round(time.time() - t, 1),
                     "mean_abs_err_live": float(np.abs(E - M)[live].mean()),
                     "p95_abs_err_live": float(np.quantile(np.abs(E - M)[live], 0.95)),
                     "max_abs_err": float(np.abs(E - M).max()),
                     "mc_se_at_0.5": float(np.sqrt(0.25 / 2000))})
    save(pd.DataFrame(rows), "simcal.csv")


def luck(n_sims: int = 2000):
    """For every published final-ADP team 2021-2025 (and the alpha teams): the empirical chance each
    pick was still there, the product (independence), and the simulated chance of the whole team."""
    rows, picks_rows = [], []
    for y in BBM:
        counts = av.load_counts(y)
        all_dates = sorted(counts.date.unique())
        dates, keys, share, S = av.final_survival(y)
        h = av.hazards(share, S)
        final = (dates, keys, share, S, h)
        by_day = {}

        def around(day):
            """Fluid teams: the drafts around the draft day (the smallest window, at least a day
            either side, with 200+ drafts at every pick number)."""
            if day not in by_day:
                win = av.window_around(counts, day)
                d = pd.Timestamp(day)
                near = [x for x in all_dates if abs((pd.Timestamp(x) - d).days) <= 1]
                win = sorted(set(win) | set(near))
                k_, sh_, S_ = av.survival(counts, win)
                by_day[day] = (win, k_, sh_, S_, av.hazards(sh_, S_))
            return by_day[day]
        files = (sorted((RESULTS / str(y)).glob("final_*/*.json")) + sorted((RESULTS / str(y)).glob("fluid_*/*.json"))
                 + sorted((ALPHA / str(y)).glob("final_p*/*.json")))
        t = time.time()
        for f in files:
            r = json.loads(f.read_text())
            dates, keys, share, S, h = final if r["adp_mode"] == "final" else around(r["draft_day"])
            win_drafts = int(counts[counts.date.isin(dates)].groupby("pick").n.sum().reindex(range(1, 217)).fillna(0).min())
            ros = r["roster"]
            ids = [e["player_id"] for e in ros]
            pk = [e["pick"] for e in ros]
            picks = picks_for_slot(r["slot"])
            Sr = av.survival_for(ids, keys, S)
            s_pub = np.array([Sr[i, p] for i, p in enumerate(pk)])
            q50 = av.cutoff(Sr, 0.5)
            where, best_log = av.best_assignment(Sr, picks)
            s_best = np.array([Sr[i, p] for i, p in enumerate(where)])
            p_sim, se = av.simulate_roster(h, keys, ids, picks, urgency=q50, n_sims=n_sims, seed=r["slot"])
            src = "alpha" if "results_alpha" in str(f) else "published"
            wk = {int(k): v for k, v in r["weekly"].items()}
            rows.append({
                "season": y, "source": src, "mode": r["adp_mode"], "draft_day": r["draft_day"],
                "window_drafts": win_drafts, "rule": r["rule"], "objective": r["objective"], "slot": r["slot"],
                "target": round(sum(wk[w] for w in TARGET[r["objective"]]), 2),
                "players": len(ids), "log10_product_published_order": float(np.log10(np.maximum(s_pub, 1e-300)).sum()),
                "log10_product_best_order": best_log, "sim_p": p_sim, "sim_se": se,
                "min_S": float(s_pub.min()), "min_S_player": ros[int(s_pub.argmin())]["name"],
                "picks_S_below_50": int((s_pub < 0.5).sum()), "picks_S_below_20": int((s_pub < 0.2).sum()),
                "picks_never_there": int((s_best <= 0).sum()), "window_first": dates[0], "window_last": dates[-1],
            })
            if src == "published" and r["adp_mode"] == "final":
                for e, s in zip(ros, s_pub):
                    picks_rows.append({"season": y, "rule": r["rule"], "objective": r["objective"], "slot": r["slot"],
                                       "pick": e["pick"], "name": e["name"], "adp": e["adp"], "S": float(s)})
        print(y, len(files), f"{time.time() - t:.0f}s", flush=True)
    save(pd.DataFrame(rows), "luck.csv")
    save(pd.DataFrame(picks_rows), "luck_picks_final.csv")


# --- real BBM finals ------------------------------------------------------------------------------

def finals():
    from bbteams.names import key
    rows, starters_rows = [], []
    for y in BBM:
        f = RAW / "bbm" / f"finals_{y}.csv"
        d = pd.read_csv(f, usecols=lambda c: c in {"tournament_entry_id", "player_name", "position_name",
                                                  "team_pick_number", "pick_points", "roster_points"})
        teams = d.groupby("tournament_entry_id").roster_points.first().sort_values(ascending=False)
        best_id = teams.index[0]
        best = d[d.tournament_entry_id == best_id].sort_values("team_pick_number")
        res = pd.read_csv(RESULTS / "summary.csv")
        res = res[(res.season == y) & (res.objective == "week17")]
        pl = players(y)
        adp = dict(zip(pl.name.map(key), pl.adp_final))
        # where the best real team's picks were vs the final ADP, under its most favourable slot
        adps = [adp.get(key(n), np.nan) or np.nan for n in best.player_name]
        rnds = best.team_pick_number.tolist()
        reach = []
        for slot in range(1, TEAMS + 1):
            pks = picks_for_slot(slot)
            reach.append(sum(1 for a, rd in zip(adps, rnds) if not np.isnan(a) and pks[rd - 1] > a))
        # all finalists: picks taken before final ADP (strict) / ADP + 12 under the best slot
        d["k"] = d.player_name.map(key)
        d["adp"] = d.k.map(adp).replace(0.0, np.nan)          # not in the final pool: unknown
        strict_ok, fall_ok = 0, 0
        for tid, g in d.groupby("tournament_entry_id"):
            best_s, best_f = 99, 99
            for slot in range(1, TEAMS + 1):
                pks = np.array(picks_for_slot(slot))[g.team_pick_number.values - 1]
                a = g.adp.values
                best_s = min(best_s, int(np.nansum(pks > a)))
                best_f = min(best_f, int(np.nansum(pks > a + 12)))
            strict_ok += best_s == 0
            fall_ok += best_f == 0
        rows.append({
            "season": y, "finalists": len(teams), "best_real": teams.iloc[0], "real_p99": teams.quantile(0.99),
            "real_median": teams.median(),
            "opt_final_strict": res[(res.adp_mode == "final") & (res.rule == "strict")].target.max(),
            "opt_final_fall1": res[(res.adp_mode == "final") & (res.rule == "fall1")].target.max(),
            "opt_fluid_strict": res[(res.adp_mode == "fluid") & (res.rule == "strict")].target.max(),
            "opt_fluid_fall1": res[(res.adp_mode == "fluid") & (res.rule == "fall1")].target.max(),
            "best_real_reaches_strict_best_slot": min(reach),
            "finalists_legal_strict_some_slot": strict_ok, "finalists_legal_fall1_some_slot": fall_ok,
            "best_real_roster": "; ".join(f"R{r} {n} {p:.1f}" for r, n, p in
                                          zip(best.team_pick_number, best.player_name, best.pick_points.fillna(0))),
        })
        # each optimal week-17 starter (final strict, best slot): his points and finalist exposure
        top = res[(res.adp_mode == "final") & (res.rule == "strict")].sort_values(["target", "slot"], ascending=[False, True]).iloc[0]
        r = json.loads((RESULTS / str(y) / "final_strict" / f"week17_slot{int(top.slot):02d}.json").read_text())
        have = d.groupby("k").tournament_entry_id.nunique()
        best_k = set(best.player_name.map(key))
        for e in r["roster"]:
            k = key(e["name"])
            starters_rows.append({"season": y, "slot": r["slot"], "round": e["round"], "pick": e["pick"],
                                  "name": e["name"], "pos": e["pos"], "adp": e["adp"],
                                  "wk17": e["points"]["17"], "started17": 17 in e["started"],
                                  "finalists_with_him": int(have.get(k, 0)), "on_best_real_team": k in best_k})
    save(pd.DataFrame(rows), "finals.csv")
    save(pd.DataFrame(starters_rows), "finals_optimal_starters.csv")


# --- slots and players -------------------------------------------------------------------------------

def slots():
    from scipy.stats import friedmanchisquare
    s = pd.read_csv(RESULTS / "summary.csv")
    rows, ranks = [], []
    for (obj, mode, rule), g in s.groupby(["objective", "adp_mode", "rule"]):
        piv = g.pivot_table(index="season", columns="slot", values="target")
        piv = piv.dropna()
        if len(piv) < 3:
            continue
        stat, p = friedmanchisquare(*[piv[c].values for c in piv.columns])
        rk = piv.rank(axis=1, ascending=False)
        n, k = piv.shape
        W = stat / (n * (k - 1))
        gap = piv.max(axis=1).values[:, None] - piv.values
        # bootstrap seasons: slot 1's mean gap to the season's best slot vs the other slots' mean gap
        rng = np.random.default_rng(0)
        bs = []
        for _ in range(2000):
            ix = rng.integers(0, n, n)
            gg = gap[ix]
            bs.append(gg[:, 1:].mean() - gg[:, 0].mean())
        rows.append({"objective": obj, "mode": mode, "rule": rule, "seasons": n, "friedman_chi2": stat, "p_value": p,
                     "kendall_W": W, "mean_spread_best_minus_worst": float((piv.max(axis=1) - piv.min(axis=1)).mean()),
                     "max_spread": float((piv.max(axis=1) - piv.min(axis=1)).max()),
                     "slot1_best_or_tied_share": float((piv[1] >= piv.max(axis=1) - 1e-9).mean()),
                     "unique_best_slot_share": float(((piv.values >= piv.max(axis=1).values[:, None] - 1e-9).sum(axis=1) == 1).mean()),
                     "slot1_gap_mean": float(gap[:, 0].mean()), "other_gap_mean": float(gap[:, 1:].mean()),
                     "boot_other_minus_slot1_lo": float(np.quantile(bs, 0.025)),
                     "boot_other_minus_slot1_hi": float(np.quantile(bs, 0.975))})
        for slot in piv.columns:
            ranks.append({"objective": obj, "mode": mode, "rule": rule, "slot": slot, "mean_rank": rk[slot].mean(),
                          "mean_gap_to_best": float((piv.max(axis=1) - piv[slot]).mean())})
    save(pd.DataFrame(rows), "slots.csv")
    save(pd.DataFrame(ranks), "slot_ranks.csv")


def players_freq():
    rows = []
    for f in sorted(RESULTS.glob("*/*/*.json")):
        r = json.loads(f.read_text())
        for e in r["roster"]:
            st = set(e["started"])
            rows.append({"season": r["season"], "mode": r["adp_mode"], "rule": r["rule"], "objective": r["objective"],
                         "slot": r["slot"], "player_id": e["player_id"], "name": e["name"], "pos": e["pos"],
                         "pick": e["pick"], "adp": e["adp"],
                         "target_pts_started": sum(e["points"][str(w)] for w in TARGET[r["objective"]] if w in st)})
    d = pd.DataFrame(rows)
    g = d.groupby(["season", "objective", "player_id", "name", "pos"]).agg(
        cases=("slot", "size"), mean_pick=("pick", "mean"), adp=("adp", "median"),
        mean_started_pts=("target_pts_started", "mean")).reset_index()
    n_cases = d.groupby(["season", "objective"]).apply(lambda x: x[["mode", "rule", "slot"]].drop_duplicates().shape[0],
                                                       include_groups=False).rename("of_cases").reset_index()
    g = g.merge(n_cases, on=["season", "objective"])
    g["share"] = g.cases / g.of_cases
    save(g.sort_values(["objective", "season", "share", "mean_started_pts"], ascending=[True, True, False, False]),
         "players.csv")


# --- near-optimal structure ---------------------------------------------------------------------------

def concentration(objectives: str = "week17,weeks15_17,season", max_enum: int = 30, values: str = "1",
                  rel: float = 0.01):
    """values="0" skips the per-player re-solves (slow for the season target)."""
    max_enum = int(max_enum)
    """For the headline cases (final ADP, strict, best slot): (1) distinct starting groups within 1%
    of the optimum, enumerated with no-good cuts; (2) the cost of losing each player (re-solve without him)."""
    from bbteams.build import load_problem
    from bbteams.lineup import best_lineup
    from bbteams.model import Model, availability as mavail
    s = pd.read_csv(RESULTS / "summary.csv")
    rows, regret = [], []
    tag = objectives.replace(",", "_")
    for y in BBM:
        prob = load_problem(y, "final")
        for obj in objectives.split(","):
            g = s[(s.season == y) & (s.objective == obj) & (s.adp_mode == "final") & (s.rule == "strict")]
            top = g.sort_values(["target", "slot"], ascending=[False, True]).iloc[0]
            slot = int(top.slot)
            picks = picks_for_slot(slot)
            weeks = TARGET[obj]
            model = Model(prob, picks, [weeks])
            avail = mavail(prob.adp, 0.0)[0]
            legal = model.legality_rows(avail)
            ub = (np.isfinite(avail) & (avail >= picks[0])).astype(float)
            t = time.time()

            def contributing(x):
                R = [j for j in range(model.n) if x[j] > 0.5]
                C = set()
                for w in weeks:
                    _, ch = best_lineup([(j, prob.pos[j], float(prob.pts[w][j])) for j in R])
                    C |= {j for j, _ in ch if prob.pts[w][j] > 0}
                return R, sorted(C)
            cuts, vals = [], []
            v0 = None
            for it in range(max_enum):
                v, x, st, _ = model.solve_stage(0, [], legal + cuts, ub)
                if v0 is None:
                    v0 = v
                    R0, C0 = contributing(x)
                if v < v0 * (1 - rel) - 1e-6:
                    break
                R, C = contributing(x)
                vals.append(v)
                cuts.append((C, [1.0] * len(C), float(len(C) - 1)))
            rows.append({"season": y, "objective": obj, "slot": slot, "optimum": round(v0, 2),
                         "groups_within_1pct": len(vals), "capped": len(vals) == max_enum,
                         "second_best": round(vals[1], 2) if len(vals) > 1 else None,
                         "gap_to_second_pct": round(100 * (v0 - vals[1]) / v0, 3) if len(vals) > 1 else None,
                         "contributors": len(C0), "seconds": round(time.time() - t, 1)})
            for j in (C0 if values != "0" else []):
                ub2 = ub.copy(); ub2[j] = 0
                v, _, _, _ = model.solve_stage(0, [], legal, ub2)
                regret.append({"season": y, "objective": obj, "slot": slot, "player_id": prob.ids[j],
                               "pos": prob.pos[j], "adp": float(prob.adp[0][j]),
                               "target_pts": float(sum(prob.pts[w][j] for w in weeks)),
                               "loss_without_him": round(v0 - v, 2)})
            print(y, obj, rows[-1], flush=True)
            save(pd.DataFrame(rows), f"concentration_{tag}.csv")         # after each case: survives a stop
    if regret:
        names = pd.concat([players(y)[["player_id", "name"]] for y in BBM]).drop_duplicates("player_id")
        save(pd.DataFrame(regret).merge(names, on="player_id", how="left"), f"pick_value_{tag}.csv")


def frontier(objectives: str = "week17,season", time_limit: float = 300, seasons: str = "2024,2025", n_sims=4000):
    """Chance-constrained prototype (bbteams.chance): best points for a plan that works with chance
    >= tau (independence), for the best slot of the published final strict team."""
    from bbteams.build import load_problem
    from bbteams.chance import solve_chance
    from bbteams.lineup import best_lineup
    s = pd.read_csv(RESULTS / "summary.csv")
    taus = [None, -8, -6, -4, -3, -2, np.log10(0.05), -1, np.log10(0.25), np.log10(0.5)]
    rows = []
    for y in [int(v) for v in str(seasons).split(",")]:
        prob = load_problem(y, "final")
        dates, keys, share, S = av.final_survival(y)
        h = av.hazards(share, S)
        Sr = av.survival_for(prob.ids, keys, S)
        nm = dict(players(y)[["player_id", "name"]].values)
        for obj in objectives.split(","):
            g = s[(s.season == y) & (s.objective == obj) & (s.adp_mode == "final") & (s.rule == "strict")]
            top = g.sort_values(["target", "slot"], ascending=[False, True]).iloc[0]
            slot = int(top.slot)
            picks = picks_for_slot(slot)
            weeks = TARGET[obj]
            for lt in taus:
                t = time.time()
                out = solve_chance(prob, picks, weeks, Sr, lt, time_limit=float(time_limit))
                if out is None:
                    rows.append({"season": y, "objective": obj, "slot": slot, "log10_tau": lt, "value": None})
                    continue
                v, R, plan, logp, opt = out
                exact = sum(best_lineup([(j, prob.pos[j], float(prob.pts[w][j])) for j in R])[0] for w in weeks)
                ids = [prob.ids[j] for j in R]
                q50 = av.cutoff(Sr[R], 0.5)
                p_sim, se = av.simulate_roster(h, keys, ids, picks, urgency=q50, n_sims=n_sims, seed=slot)
                rows.append({"season": y, "objective": obj, "slot": slot, "published_strict": float(top.target),
                             "log10_tau": lt, "value": round(exact, 2), "optimal": opt,
                             "plan_log10_chance": round(logp, 3), "sim_p": p_sim, "sim_se": se,
                             "seconds": round(time.time() - t, 1),
                             "plan": "; ".join(f"{plan[j]} {nm.get(prob.ids[j], prob.ids[j])} "
                                               f"(ADP {prob.adp[0][j]:.1f}, S {Sr[j, plan[j]]:.2f})"
                                               for j in sorted(plan, key=lambda j: plan[j]))})
                print(y, obj, lt, rows[-1]["value"], rows[-1]["plan_log10_chance"], f"sim {p_sim:.3g}",
                      f"{time.time() - t:.0f}s", flush=True)
    save(pd.DataFrame(rows), f"frontier_{objectives.replace(',', '_')}.csv")


def compare():
    """Every results_alpha case against the published final strict / +1 round team of the same
    season, objective and slot: points, roster changes, picks taken after ADP, empirical chance."""
    rows = []
    for f in sorted(ALPHA.glob("*/final_*/*.json")):
        r = json.loads(f.read_text())
        y, obj, slot = r["season"], r["objective"], r["slot"]
        pub = {rule: json.loads((RESULTS / str(y) / f"final_{rule}" / f"{obj}_slot{slot:02d}.json").read_text())
               for rule in ("strict", "fall1")}
        wk = {int(k): v for k, v in r["weekly"].items()}
        ids = {e["player_id"] for e in r["roster"]}
        row = {"season": y, "rule": r["rule"], "objective": obj, "slot": slot,
               "target": round(sum(wk[w] for w in TARGET[obj]), 2), "stage_values": r["stage_values"]}
        for rule, p in pub.items():
            pw = {int(k): v for k, v in p["weekly"].items()}
            row[f"target_{rule}"] = round(sum(pw[w] for w in TARGET[obj]), 2)
            row[f"changed_vs_{rule}"] = len(ids - {e["player_id"] for e in p["roster"]})
        row["picks_after_adp"] = sum(1 for e in r["roster"] if e["adp"] > 0 and e["pick"] > e["adp"])
        row["max_pick_minus_adp"] = max(e["pick"] - e["adp"] for e in r["roster"] if e["adp"] > 0)
        if "S" in r["roster"][0]:
            S = np.array([e["S"] for e in r["roster"]])
            row["min_S"] = float(S.min())
            row["log10_product"] = float(np.log10(np.maximum(S, 1e-300)).sum())
        rows.append(row)
    save(pd.DataFrame(rows), "compare.csv")


def parametric():
    """Can a simple parametric curve stand in for the empirical one (for seasons with no pick data:
    2008-2020, 2026)? Fit the spread of each player's pick around his displayed ADP as a function of
    ADP on 2021-2024, then predict the alpha cutoffs of 2025 from ADP alone."""
    from scipy.stats import norm
    recs = []
    for y in BBM:
        _, keys, share, S = av.final_survival(y)
        kix = {k: i for i, k in enumerate(keys)}
        pl = players(y)
        pool = pl[(pl.adp_final > 0) & (pl.adp_final <= 180) & pl.player_id.isin(kix)]
        pk = np.arange(1, av.PICKS + 1)
        for r in pool.itertuples(index=False):
            sh = share[kix[r.player_id], 1:]
            D = sh.sum()
            if D < 0.95:
                continue
            m = (sh * pk).sum() / D
            sd = np.sqrt((sh * (pk - m) ** 2).sum() / D)
            recs.append({"season": y, "adp": float(r.adp_final), "mean_pick": m, "sd": sd,
                         "q50": av.cutoff(S[[kix[r.player_id]]], 0.5)[0], "q80": av.cutoff(S[[kix[r.player_id]]], 0.8)[0]})
    d = pd.DataFrame(recs)
    train, test = d[d.season <= 2024], d[d.season == 2025]
    X = np.c_[np.ones(len(train)), np.log(train.adp)]
    b = np.linalg.lstsq(X, np.log(train.sd), rcond=None)[0]
    bias = np.median(train.mean_pick - train.adp)

    def q_param(adp, alpha):
        sd = np.exp(b[0] + b[1] * np.log(adp))
        # S(p) = 1 - Phi((p - 0.5 - mu) / sd) >= alpha  <=>  p <= mu + 0.5 + sd * Phi^-1(1 - alpha)
        return np.floor(adp + bias + 0.5 + sd * norm.ppf(1 - alpha))
    rows = []
    for name, part in (("train 2021-2024", train), ("test 2025", test)):
        for alpha, col in ((0.5, "q50"), (0.8, "q80")):
            e = q_param(part.adp.values, alpha) - part[col].values
            rows.append({"set": name, "alpha": alpha, "players": len(part), "mean_error": float(e.mean()),
                         "mean_abs_error": float(np.abs(e).mean()), "share_within_2_picks": float((np.abs(e) <= 2).mean()),
                         "share_within_5_picks": float((np.abs(e) <= 5).mean())})
    out = pd.DataFrame(rows)
    out["sd_model"] = f"sd = {np.exp(b[0]):.3f} * ADP^{b[1]:.3f}; mean pick - ADP median {bias:.2f}"
    save(out, "parametric.csv")
    save(d, "pick_spread.csv")


def late():
    """Where the published teams' points come from: players outside the ADP list (FFC years: on a
    week-1 roster but not in FFC's mock drafts, "undrafted") and players with ADP over 160 (BBM years),
    final ADP, strict, best slot of each season and target."""
    s = pd.read_csv(RESULTS / "summary.csv")
    rows = []
    for (y, obj), g in s[(s.adp_mode == "final") & (s.rule == "strict")].groupby(["season", "objective"]):
        top = g.sort_values(["target", "slot"], ascending=[False, True]).iloc[0]
        r = json.loads((RESULTS / str(y) / "final_strict" / f"{obj}_slot{int(top.slot):02d}.json").read_text())
        weeks = TARGET[obj]
        tot = un = late_ = 0.0
        n_un = n_late = 0
        for e in r["roster"]:
            pts = sum(e["points"][str(w)] for w in weeks if w in e["started"])
            tot += pts
            if e["adp"] is None:
                un += pts; n_un += pts > 0
            elif e["adp"] > 160:
                late_ += pts; n_late += pts > 0
        rows.append({"season": y, "source": r["adp_source"], "objective": obj, "slot": int(top.slot), "target": tot,
                     "started_pts_unlisted": un, "unlisted_starters": n_un,
                     "started_pts_adp_over_160": late_, "adp_over_160_starters": n_late,
                     "share_unlisted_or_over_160": (un + late_) / tot if tot else np.nan})
    save(pd.DataFrame(rows), "late_picks.csv")


# --- summary tables for the review ------------------------------------------------------------------

def _md(df: pd.DataFrame, floatfmt: str = "{:.2f}") -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(str(c) for c in cols) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        cells = []
        for v in r:
            if isinstance(v, float):
                cells.append("" if np.isnan(v) else floatfmt.format(v))
            else:
                cells.append(str(v))
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def tables():
    """Markdown tables from reviews/data/*.csv -> reviews/data/tables.md (pasted into the review)."""
    md = []

    def sec(title, df, fmt="{:.2f}"):
        md.extend([f"### {title}", "", _md(df, fmt), ""])
    c = pd.read_csv(OUT / "calib.csv")
    c["band"] = pd.cut(c["round"], [0, 2, 4, 6, 9, 12, 15, 17, 18],
                       labels=["1-2", "3-4", "5-6", "7-9", "10-12", "13-15", "16-17", "18"])
    g = c.groupby("band", observed=True).agg(
        players=("S_at_adp", "size"), S_at_ADP=("S_at_adp", "median"),
        share_S_at_ADP_below_half=("S_at_adp", lambda s: (s < 0.5).mean()),
        S_at_ADP_plus_12=("S_at_adp12", "median"),
        q50_minus_ADP=("q50", lambda s: 0.0), q80_minus_ADP=("q80", lambda s: 0.0)).reset_index()
    g["q50_minus_ADP"] = c.assign(d=c.q50 - c.adp).groupby("band", observed=True).d.median().values
    g["q80_minus_ADP"] = c.assign(d=c.q80 - c.adp).groupby("band", observed=True).d.median().values
    sec("Empirical availability at the published cutoffs (2021-2025 pooled, final window)", g)
    lag = pd.read_csv(OUT / "adp_lag.csv").dropna()
    lag = lag[lag.adp_disp <= 168]           # rounds 1-14: drafted in (nearly) every draft
    lag["gap"] = lag.pick_mean - lag.adp_disp
    lag["trend"] = lag.adp_disp - lag.adp_week_before
    lag["mover"] = pd.cut(lag.trend, [-999, -6, -2, 2, 6, 999],
                          labels=["rose 6+", "rose 2-6", "flat", "fell 2-6", "fell 6+"])
    gl = lag.groupby("mover", observed=True).agg(players=("gap", "size"), median_mean_pick_minus_displayed_ADP=("gap", "median"),
                                                 median_week_move=("trend", "median")).reset_index()
    sec("Where players really went vs the ADP Underdog displayed (final window), by last week's move", gl)
    corr = lag.groupby("season").apply(lambda d: d.gap.corr(d.trend, method="spearman"), include_groups=False)
    md.append("Spearman correlation of (mean pick - displayed ADP) with the week's ADP move, ADP up to 168, by season: "
              + ", ".join(f"{y} {v:.2f}" for y, v in corr.items()) + "\n")
    fin = []
    lag_all = pd.read_csv(OUT / "adp_lag.csv").dropna(subset=["adp_disp"])
    for y in BBM:
        pl = players(y)[["player_id", "adp_final"]]
        m = lag_all[lag_all.season == y].merge(pl, on="player_id")
        m = m[m.adp_final > 0]
        d = (m.adp_final - m.adp_disp).abs()
        fin.append({"season": y, "players": len(m), "median_abs_diff": d.median(), "over_3_picks": int((d > 3).sum()),
                    "over_6_picks": int((d > 6).sum()), "max": d.max()})
    sec("Published final ADP vs the displayed ADP averaged over the final window", pd.DataFrame(fin))
    b = pd.read_csv(OUT / "boards.csv")
    sec("Displayed ADP within one day (final day and the 7 before)", b[b.final_day].drop(columns="final_day"))
    sec("Draft counts", pd.read_csv(OUT / "drafts.csv"), "{:.0f}")
    if (OUT / "late_picks.csv").exists():
        lp = pd.read_csv(OUT / "late_picks.csv")
        lp["era"] = np.where(lp.season <= 2019, "FFC 2008-2019", np.where(lp.season == 2020, "2020", "BBM 2021-2025"))
        sec("Share of the best team's started points from unlisted (FFC) or ADP 160+ players, final strict",
            lp.groupby(["era", "objective"]).agg(teams=("season", "size"), mean_share=("share_unlisted_or_over_160", "mean"),
                                                 mean_unlisted_starters=("unlisted_starters", "mean"),
                                                 mean_over_160_starters=("adp_over_160_starters", "mean")).reset_index())
    if (OUT / "parametric.csv").exists():
        sec("Parametric availability (normal pick spread fitted on ADP) vs empirical cutoffs", pd.read_csv(OUT / "parametric.csv"))
    sec("Simulator check: simulated vs empirical availability", pd.read_csv(OUT / "simcal.csv"), "{:.3f}")
    def one_in(p):
        if p <= 1e-250:                        # a pick with S = 0 (clamped in the product)
            return "0"
        if p >= 0.5:
            return f"{p:.0%}"
        if p >= 1e-6:
            return f"1 in {1 / p:,.0f}"
        return f"1 in 10^{-np.log10(p):.0f}"

    def chance(r):
        if r.get("picks_never_there", 0) > 0:
            return f"none seen ({int(r['picks_never_there'])} picks never there)"
        return one_in(r["sim_p"])

    if (OUT / "luck.csv").exists():
        L = pd.read_csv(OUT / "luck.csv")
        L["setting"] = L["mode"] + " " + L["rule"]
        best = (L.sort_values(["target", "slot"], ascending=[False, True])
                .groupby(["season", "setting", "objective"]).head(1))
        for obj in ["week17", "weeks15_17", "season"]:
            b = best[best.objective == obj].sort_values(["setting", "season"])
            b = b.assign(chance=b.apply(chance, axis=1), product=(10 ** b.log10_product_best_order).map(one_in))
            sec(f"How lucky: the best-slot team, {obj} (simulated chance the whole team could be drafted)",
                b[["season", "setting", "slot", "target", "chance", "product", "picks_S_below_50", "picks_never_there",
                   "min_S", "min_S_player", "window_drafts"]])
        # a team with a pick no window draft ever left open has no measurable chance: count it as 0
        # (the simulator's smooth hazards would give it a small artificial value)
        L["p_emp"] = np.where(L.picks_never_there > 0, 0.0, L.sim_p)
        agg = L.groupby(["setting", "objective"]).agg(
            teams=("p_emp", "size"), median_chance=("p_emp", "median"),
            p10_chance=("p_emp", lambda x: x.quantile(0.1)), worst_chance=("p_emp", "min"),
            share_below_1_in_100=("p_emp", lambda x: (x < 0.01).mean()),
            share_below_1_in_10000=("p_emp", lambda x: (x < 1e-4).mean()),
            share_with_a_pick_never_there=("picks_never_there", lambda x: (x > 0).mean()),
            median_picks_S_below_50=("picks_S_below_50", "median")).reset_index()
        for c in ["median_chance", "p10_chance", "worst_chance"]:
            agg[c] = agg[c].map(one_in)
        sec("How lucky, all slots and seasons 2021-2025", agg, "{:.2f}")
        cal = L[["log10_product_best_order", "sim_p", "picks_never_there"]].copy()
        cal = cal[(cal.sim_p > 0) & (cal.picks_never_there == 0)]
        md.append(f"Simulated vs product (independence), log10, all teams: median difference "
                  f"{(np.log10(cal.sim_p) - cal.log10_product_best_order).median():.2f}\n")
    if (OUT / "compare.csv").exists():
        C = pd.read_csv(OUT / "compare.csv")
        g = C.groupby(["rule", "objective"]).agg(
            cases=("target", "size"), mean_target=("target", "mean"), mean_strict=("target_strict", "mean"),
            mean_fall1=("target_fall1", "mean"), mean_changed_vs_strict=("changed_vs_strict", "mean"),
            mean_picks_after_ADP=("picks_after_adp", "mean")).reset_index()
        g["vs_strict"] = g.mean_target - g.mean_strict
        g["vs_fall1"] = g.mean_target - g.mean_fall1
        sec("Extra rules vs the published final strict and +1 round teams (mean over seasons and slots)", g)
        bs = C.sort_values(["target", "slot"], ascending=[False, True]).groupby(["season", "rule", "objective"]).head(1)
        for obj in ["week17", "weeks15_17", "season"]:
            pv = bs[bs.objective == obj].pivot_table(index="season", columns="rule", values="target")
            st = C[C.objective == obj].groupby("season")[["target_strict", "target_fall1"]].max()
            pv = st.join(pv).reset_index()
            sec(f"Best slot by rule, {obj}", pv)
    if (OUT / "finals.csv").exists():
        F = pd.read_csv(OUT / "finals.csv")
        F["best_real_vs_opt_strict"] = F.best_real / F.opt_final_strict
        sec("Real BBM finals (week 17) vs the optimum", F.drop(columns="best_real_roster"))
        st = pd.read_csv(OUT / "finals_optimal_starters.csv")
        st = st[st.started17]
        sec("The optimal week-17 starters (final strict, best slot) and how many finalists had them",
            st[["season", "round", "pick", "name", "pos", "adp", "wk17", "finalists_with_him", "on_best_real_team"]])
    if (OUT / "slots.csv").exists():
        sec("Does the draft slot matter? (Friedman test across seasons)", pd.read_csv(OUT / "slots.csv"), "{:.3g}")
    conc = sorted(OUT.glob("concentration_*.csv"))
    if conc:
        sec("Near-optimal starting groups (final strict, best slot)", pd.concat(pd.read_csv(f) for f in conc))
        pvv = pd.concat(pd.read_csv(f) for f in sorted(OUT.glob("pick_value_*.csv"))).sort_values("loss_without_him", ascending=False)
        sec("Most valuable single picks (points lost if he is taken away)",
            pvv.groupby(["season", "objective"]).head(3)[["season", "objective", "name", "pos", "adp", "target_pts", "loss_without_him"]])
    fronts = sorted(OUT.glob("frontier_*.csv"))
    if fronts:
        fr = pd.concat(pd.read_csv(f) for f in fronts)
        fr["chance"] = fr.sim_p.map(one_in)
        sec("Chance-constrained frontier (plan chance >= tau, independence; simulated chance)",
            fr[["season", "objective", "slot", "published_strict", "log10_tau", "value", "plan_log10_chance", "chance", "optimal"]])
    (OUT / "tables.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


PARTS = {"late": late, "parametric": parametric, "tables": tables, "compare": compare, "frontier": frontier, "drafts": drafts, "calib": calib, "boards": boards, "simcal": simcal, "luck": luck, "finals": finals,
         "slots": slots, "players": players_freq, "concentration": concentration}

if __name__ == "__main__":
    for name in sys.argv[1:]:
        t = time.time()
        part, *args = name.split(":")
        PARTS[part](*args)
        print(f"[{name}] {time.time() - t:.0f}s", flush=True)
