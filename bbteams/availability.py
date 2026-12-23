"""Empirical availability from BBM's pick-by-pick counts (2021-2025), and the rules built on it.

S_j(p) = the chance player j is still on the board at overall pick p = the share of drafts in which
he was not taken at picks 1..p-1. A player nobody took is available at every pick.

Counting drafts. data/processed/adp/bbm_{season}_picks.parquet holds, per date, player and overall
pick, how many times he went there (n). Each draft makes exactly one pick at every pick number, so
the number of picks numbered k on a date, N_d(k), counts drafts:
  - 2021-2022 files are dated by the draft's start (draft_time): N_d(k) is the same for every k
    (checked on every day), so N_d(1) = drafts that day (12,948 and 37,600 drafts in all).
  - 2023-2025 files are dated by each pick's own time (pick_created_time). Fast drafts finish within
    the hour, slow drafts spread over days, so N_d(k) varies with k; N_d(1) = drafts started that
    day. Totals: 56,448 / 56,056 / 56,056 drafts (sum of N_d(1) = sum of N_d(216)).
The share of drafts that took j at pick k over a set of days W is sum_W n / sum_W N(k), each pick
number normalised by its own count, so slow drafts and drafts crossing midnight are counted right.
S_j(p) = 1 - sum_{k<p} share_j(k): a "period" estimate (each pick's share from the same days), which
is non-increasing in p by construction.

Rule p{alpha}: player j can be taken at pick p iff S_j(p) >= alpha. Because S_j is non-increasing,
the picks where he is available are 1..q_j(alpha) with q_j = max{p : S_j(p) >= alpha}: one cutoff
per player, exactly like ADP + slack. So bbteams.model applies unchanged with ADP := q_j, slack 0
(Hall's condition for nested availability sets).
"""
from __future__ import annotations

from functools import lru_cache

import numpy as np
import pandas as pd

from .config import PROC, RESULTS, ROUNDS, TEAMS

PICKS = TEAMS * ROUNDS                 # 216
ADP_DIR = PROC / "adp"
CACHE = RESULTS.parent / "results_alpha" / "availability"
KEYS = ["name", "position", "src_id"]


# --- names -> nflverse ids, exactly as bbteams.build does it for a BBM season ------------------------

def player_map(season: int, refresh: bool = False) -> pd.DataFrame:
    """(name, position, src_id) -> player_id for a BBM season, by the same matching build.build uses
    (same input rows, same order, same aliases). Cached in results_alpha/availability/."""
    path = CACHE / f"idmap_{season}.parquet"
    if path.exists() and not refresh:
        return pd.read_parquet(path)
    from .build import candidates
    from .names import match
    daily = pd.read_parquet(ADP_DIR / f"bbm_{season}_daily.parquet")
    names = daily.groupby(KEYS).agg(n=("n", "sum")).reset_index()
    if season <= 2022:                                   # BBM II/III identify players by bye week
        names["bye"] = names.src_id
    _, cand = candidates(season)
    m = match(names, cand, season)[KEYS + ["player_id"]]
    path.parent.mkdir(parents=True, exist_ok=True)
    m.to_parquet(path)
    return m


@lru_cache(maxsize=4)
def load_counts(season: int) -> pd.DataFrame:
    """date, key, pick, n. key = nflverse player_id, or 'src:<name>|<pos>' for a name matched to
    nobody (those players still use up picks, so they stay in every count)."""
    p = pd.read_parquet(ADP_DIR / f"bbm_{season}_picks.parquet", columns=["date", *KEYS, "pick", "n"])
    m = player_map(season)
    p = p.merge(m, on=KEYS, how="left")
    p["key"] = p.player_id.fillna("src:" + p.name + "|" + p.position)
    return p.groupby(["date", "key", "pick"], as_index=False).n.sum()


def drafts_per_day(counts: pd.DataFrame) -> pd.DataFrame:
    """Per date: drafts started (picks numbered 1), picks numbered 216, and the range of N_d(k)."""
    N = counts.groupby(["date", "pick"]).n.sum().unstack("pick").reindex(columns=range(1, PICKS + 1)).fillna(0)
    return pd.DataFrame({"started": N[1], "last_pick": N[PICKS], "min_k": N.min(axis=1), "max_k": N.max(axis=1)})


def final_window(counts: pd.DataFrame, days: int = 3, min_started: int = 100) -> list[str]:
    """Dates for the 'final' distribution: from the `days`-th last date on which at least
    `min_started` drafts started, through the last date in the file (slow drafts' later picks
    included). 2024: BBM V stopped starting drafts on Aug 31, and Sep 1-5 carry only the remaining
    picks of slow drafts, so a single last day would have no early picks at all."""
    d = drafts_per_day(counts)
    starts = d.index[d.started >= min_started]
    first = sorted(starts)[-days]
    return sorted(x for x in d.index if x >= first)


# --- survival ---------------------------------------------------------------------------------------

def survival(counts: pd.DataFrame, dates: list[str] | None = None,
             weights: dict[str, float] | None = None) -> tuple[list[str], np.ndarray, np.ndarray]:
    """keys, share (n_keys x 217; share[j, k] = share of drafts that took j at pick k, column 0 unused),
    S (n_keys x 218; S[j, p] = P(j still available at pick p), p = 1..217; S[:, 217] = after the draft).
    dates: days pooled (all if None); weights: optional per-date weights (kernel smoothing)."""
    c = counts if dates is None else counts[counts.date.isin(dates)]
    if weights is not None:
        c = c.assign(n=c.n * c.date.map(weights).fillna(0.0))
    keys = sorted(c.key.unique())
    kix = {k: i for i, k in enumerate(keys)}
    M = np.zeros((len(keys), PICKS + 1))
    np.add.at(M, (c.key.map(kix).values, c.pick.values.astype(int)), c.n.values.astype(float))
    N = M.sum(axis=0)
    share = np.divide(M, N, out=np.zeros_like(M), where=N > 0)
    S = np.ones((len(keys), PICKS + 2))
    S[:, 2:] = 1.0 - np.cumsum(share[:, 1:], axis=1)
    S = np.clip(S, 0.0, 1.0)
    S[:, 0] = 1.0
    return keys, share, S


def cutoff(S: np.ndarray, alpha: float) -> np.ndarray:
    """q_j(alpha) = last pick p (1..216) with S_j(p) >= alpha. S_j(1) = 1, so q_j >= 1."""
    ok = S[:, 1:PICKS + 1] >= alpha - 1e-12
    # S is non-increasing, so the True entries form a prefix: count them
    return ok.sum(axis=1).astype(float)


def is_monotone(S: np.ndarray) -> bool:
    return bool(np.all(np.diff(S[:, 1:], axis=1) <= 1e-12))


def window_around(counts: pd.DataFrame, day: str, min_drafts: int = 200, max_radius: int = 7) -> list[str]:
    """Dates within r days of `day`, r the smallest radius (up to max_radius) at which every pick
    number has at least `min_drafts` picks. A fluid team's draft day can be one on which no draft
    started (2024: Sep 1-5 hold only slow drafts' late picks), so the day alone may say nothing
    about the early picks."""
    N = counts.groupby(["date", "pick"]).n.sum().unstack("pick").reindex(columns=range(1, PICKS + 1)).fillna(0)
    d0 = pd.Timestamp(day)
    off = pd.Series([(pd.Timestamp(x) - d0).days for x in N.index], index=N.index)
    for r in range(max_radius + 1):
        sel = off.index[off.abs() <= r]
        if len(sel) and N.loc[sel].sum().min() >= min_drafts:
            return sorted(sel)
    return sorted(off.index[off.abs() <= max_radius])


def final_survival(season: int, days: int = 3, min_started: int = 100):
    """(dates, keys, share, S) for the final window of a BBM season."""
    c = load_counts(season)
    dates = final_window(c, days, min_started)
    keys, share, S = survival(c, dates)
    return dates, keys, share, S


def alpha_problem(season: int, alpha: float, days: int = 3, min_started: int = 100):
    """The final-ADP problem with each player's ADP replaced by q_j(alpha) (slack 0). Same pool as
    the published final ADP (players with a final ADP); a pool player nobody took in the window was
    available at every pick (q = 216)."""
    from .build import load_problem
    from .model import Problem
    base = load_problem(season, "final")
    _, keys, _, S = final_survival(season, days, min_started)
    q = dict(zip(keys, cutoff(S, alpha)))
    a = np.array([q.get(pid, float(PICKS)) if adp > 0 else 0.0 for pid, adp in zip(base.ids, base.adp[0])])
    return Problem(base.ids, base.pos, base.pts, a[None, :], base.days), base


def survival_for(ids: list[str], keys: list[str], S: np.ndarray) -> np.ndarray:
    """Rows of S for these player ids (a player absent from the window: available everywhere)."""
    kix = {k: i for i, k in enumerate(keys)}
    out = np.ones((len(ids), S.shape[1]))
    for r, pid in enumerate(ids):
        if pid in kix:
            out[r] = S[kix[pid]]
    return out


# --- how lucky: the chance a whole roster could really be drafted ------------------------------------

def best_assignment(Sr: np.ndarray, picks: list[int]) -> tuple[np.ndarray, float]:
    """Pair roster players with picks to maximise the product of S_j(pick) (independence).
    Returns (pick per player, log10 product)."""
    from scipy.optimize import linear_sum_assignment
    P = np.array([[Sr[j, p] for p in picks] for j in range(len(Sr))])
    cost = -np.log10(np.maximum(P, 1e-300))
    r, c = linear_sum_assignment(cost)
    out = np.zeros(len(Sr), dtype=int)
    out[r] = np.array(picks)[c]
    return out, float(-cost[r, c].sum())


def hazards(share: np.ndarray, S: np.ndarray) -> np.ndarray:
    """h[j, k] = P(j taken at pick k | still available at k) = share / S(k)."""
    Sk = S[:, :PICKS + 1]
    return np.divide(share, Sk, out=np.zeros_like(share), where=Sk > 1e-12)


def _sim_kernel():
    from numba import njit

    @njit(cache=False)
    def run(h, targets, urgency, ours, n_sims, seed, eps):
        """Sequential draft simulation. Other drafters take player j at pick k with probability
        proportional to h[j, k] among those still available. Our team takes, at each of its picks,
        its most urgent remaining target. Conditional sampling: other drafters' picks are drawn
        from non-targets and the sim's weight is multiplied by the chance they took no target, so
        the mean weight estimates P(all targets drafted) without bias, even when it is tiny."""
        np.random.seed(seed)
        n = h.shape[0]
        T = targets.shape[0]
        logw = np.zeros(n_sims)
        is_t = np.zeros(n, dtype=np.bool_)
        for t in range(T):
            is_t[targets[t]] = True
        for s in range(n_sims):
            avail = np.ones(n, dtype=np.bool_)
            left = np.ones(T, dtype=np.bool_)
            nleft = T
            lw = 0.0
            for k in range(1, h.shape[1]):
                if nleft == 0:
                    break
                if ours[k]:
                    best, bu = -1, 1e18
                    for t in range(T):
                        if left[t] and urgency[t] < bu:
                            bu = urgency[t]; best = t
                    left[best] = False
                    avail[targets[best]] = False
                    nleft -= 1
                    continue
                tot = 0.0
                tt = 0.0
                for j in range(n):
                    if avail[j]:
                        v = h[j, k] + eps
                        tot += v
                        if is_t[j]:
                            tt += v
                if tot <= 0.0:
                    continue
                if tt >= tot:
                    lw = -np.inf
                    break
                lw += np.log1p(-tt / tot)
                u = np.random.random() * (tot - tt)
                acc = 0.0
                pick = -1
                for j in range(n):
                    if avail[j] and not is_t[j]:
                        acc += h[j, k] + eps
                        pick = j
                        if acc >= u:
                            break
                if pick >= 0:
                    avail[pick] = False
            logw[s] = lw
        return logw

    @njit(cache=False)
    def marg(h, n_sims, seed, eps):
        """Plain simulation of whole drafts: count how often each player is still available at each pick."""
        np.random.seed(seed)
        n = h.shape[0]
        K = h.shape[1]
        cnt = np.zeros((n, K + 1))
        for s in range(n_sims):
            avail = np.ones(n, dtype=np.bool_)
            for k in range(1, K):
                tot = 0.0
                for j in range(n):
                    if avail[j]:
                        cnt[j, k] += 1.0
                        tot += h[j, k] + eps
                u = np.random.random() * tot
                acc = 0.0
                pick = -1
                for j in range(n):
                    if avail[j]:
                        acc += h[j, k] + eps
                        pick = j
                        if acc >= u:
                            break
                if pick >= 0:
                    avail[pick] = False
            for j in range(n):
                if avail[j]:
                    cnt[j, K] += 1.0
        return cnt / n_sims

    return run, marg


_KERNELS = None


def _kernels():
    global _KERNELS
    if _KERNELS is None:
        _KERNELS = _sim_kernel()
    return _KERNELS


EPS = 1e-9          # tie-break mass so a pick always has someone to take


def simulate_roster(h: np.ndarray, keys: list[str], roster: list[str], picks: list[int],
                    urgency: np.ndarray, n_sims: int = 2000, seed: int = 1) -> tuple[float, float]:
    """P(the whole roster can be drafted from these picks) under the sequential draft model.
    Returns (estimate, standard error). Roster players absent from the window are added as players
    no one else takes (they were never drafted there)."""
    run, _ = _kernels()
    kix = {k: i for i, k in enumerate(keys)}
    extra = [pid for pid in roster if pid not in kix]
    if extra:
        h = np.vstack([h, np.zeros((len(extra), h.shape[1]))])
        for i, pid in enumerate(extra):
            kix[pid] = len(keys) + i
    tg = np.array([kix[pid] for pid in roster], dtype=np.int64)
    ours = np.zeros(h.shape[1], dtype=np.bool_)
    ours[np.array(picks)] = True
    lw = run(np.ascontiguousarray(h), tg, np.asarray(urgency, dtype=float), ours, n_sims, seed, EPS)
    w = np.exp(lw)
    return float(w.mean()), float(w.std(ddof=1) / np.sqrt(n_sims))


def simulate_marginals(h: np.ndarray, n_sims: int = 1000, seed: int = 7) -> np.ndarray:
    """Simulated S (n_keys x 218) from whole simulated drafts, to check the model against S."""
    _, marg = _kernels()
    return marg(np.ascontiguousarray(h), n_sims, seed, EPS)
