"""ARCHIVED COPY of bbteams/model.py as published (commit 125e74a), kept only to benchmark old vs new
in one job (reviews/or/bench.py). Do not import it elsewhere.

The best-possible-draft model: a mixed-integer program solved with HiGHS (via scipy).

Variables
  x[j]        1 if player j is drafted (binary)
  core[j,w]   player j fills one of his position's starting slots in week w   (continuous 0..1)
  flex[j,w]   player j fills the FLEX slot in week w (RB/WR/TE only)            (continuous 0..1)
  z[d]        1 if the draft happens on day d (big-M fluid model only; binary)

Each week's lineup is a bipartite assignment of players to slot types, so for any 0/1 roster
its best lineup is reached at 0/1 values: core/flex can stay continuous without changing the
answer. Only players with positive points that week get lineup variables (an empty slot and a
zero are the same; a forced negative starter is handled by the exact re-check afterwards).

Draft legality (the key constraint). Picks p_1 < ... < p_18. A player is available at pick p if
p <= ADP + slack. Matching players to picks is possible exactly when, for every i,
    #(drafted players with ADP + slack < p_i)  <=  i - 1
(Hall's condition for nested availability sets).

Objectives are lexicographic: stage 1 is maximised, then stage 2 with stage 1 held at its best,
and so on.

Fluid ADP (draft on any one day). Two exact methods:
  solve_bigm  - one model, a binary per day (simple, slow on multi-week objectives; kept as a check)
  solve_fluid - best-first search over blocks of consecutive days. A block is solved with each
                player's best ADP inside it, which can only be better than any single day. If that
                roster is legal on one real day of the block, no other block can beat it once it is
                the best open bound; otherwise the block is split in two. One-day blocks are exact.
"""
from __future__ import annotations

import heapq
import time
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from bbteams.config import CORE_SLOTS, FLEX_POS, FLEX_SLOTS, ROUNDS

LOCK_TOL = 0.005        # points are multiples of 0.02, so this cannot let a worse stage value through


@dataclass
class Problem:
    ids: list[str]                      # player ids (n)
    pos: list[str]                      # position per player
    pts: dict[int, np.ndarray]          # week -> points per player (n,)
    adp: np.ndarray                     # (days, n) ADP per day; 0 = not available that day
    days: list[str] = field(default_factory=lambda: ["final"])


@dataclass
class Solution:
    roster: list[int]
    day: int
    stage_values: list[float]
    status: list[str]
    gaps: list[float]
    seconds: float
    nodes: int = 1


def availability(adp: np.ndarray, slack: float) -> np.ndarray:
    a = np.asarray(adp, dtype=float) + slack
    a[np.asarray(adp) <= 0] = -np.inf          # not in the pool
    return a


def legal_on(avail_row: np.ndarray, roster: list[int], picks: list[int]) -> bool:
    a = np.sort(avail_row[roster])
    p = np.sort(picks)[: len(a)]
    return bool(np.all(p <= a))


class Model:
    """Lineup part built once; draft-legality rows supplied per solve."""

    def __init__(self, prob: Problem, picks: list[int], stages: list[list[int]],
                 max_roster: int = ROUNDS, n_days: int = 0):
        self.prob, self.stages, self.max_roster = prob, stages, max_roster
        self.picks = sorted(picks)
        n = self.n = len(prob.ids)
        pos = np.array(prob.pos)
        weeks = sorted({w for st in stages for w in st})
        cp, cw, cpl, cs = [], [], [], []
        for w in weeks:
            p = prob.pts[w]
            for j in np.flatnonzero(p > 0):
                cp.append(p[j]); cw.append(w); cpl.append(j); cs.append(pos[j])
                if pos[j] in FLEX_POS:
                    cp.append(p[j]); cw.append(w); cpl.append(j); cs.append("FLEX")
        self.cpts = np.array(cp); self.cweek = np.array(cw, dtype=int)
        self.cplayer = np.array(cpl, dtype=int); self.cslot = np.array(cs)
        self.m_y = len(cp)
        self.ix_y = n
        self.ix_z = n + self.m_y
        self.n_days = n_days
        self.nv = n + self.m_y + n_days
        rows, cols, vals, lo, hi = [], [], [], [], []
        r = 0

        def add(cidx, cval, lower, upper):
            nonlocal r
            rows.extend([r] * len(cidx)); cols.extend(cidx); vals.extend(cval)
            lo.append(lower); hi.append(upper); r += 1
        add(list(range(n)), [1.0] * n, -np.inf, max_roster)
        for w in weeks:
            in_w = np.flatnonzero(self.cweek == w)
            for slot, cap in list(CORE_SLOTS.items()) + [("FLEX", FLEX_SLOTS)]:
                sel = in_w[self.cslot[in_w] == slot]
                if len(sel) > cap:
                    add((self.ix_y + sel).tolist(), [1.0] * len(sel), -np.inf, cap)
            pw = self.cplayer[in_w]
            for j in np.unique(pw):
                sel = in_w[pw == j]
                add((self.ix_y + sel).tolist() + [int(j)], [1.0] * len(sel) + [-1.0], -np.inf, 0)
        self.base = (rows, cols, vals, lo, hi, r)
        self.stage_vecs = []
        for ws in stages:
            v = np.zeros(self.nv)
            mask = np.isin(self.cweek, ws)
            v[self.ix_y + np.flatnonzero(mask)] = self.cpts[mask]
            self.stage_vecs.append(v)

    def legality_rows(self, avail_row: np.ndarray, zcol: int | None = None):
        """Rows (cols, vals, upper) for one availability vector; with zcol, active only when z=1."""
        out = []
        # single-day model: players never available are fixed at 0 by their bounds, so leave
        # them out; per-day rows of the big-M model must keep them (available on other days)
        ok = (np.isfinite(avail_row) & (avail_row >= self.picks[0])) if zcol is None \
            else np.ones(len(avail_row), dtype=bool)
        for i, p in enumerate(self.picks):
            S = np.flatnonzero((avail_row < p) & ok)
            if len(S) <= i:
                continue
            if zcol is None:
                out.append((S.tolist(), [1.0] * len(S), float(i)))
            else:
                M = self.max_roster - i
                if M > 0:
                    out.append((S.tolist() + [zcol], [1.0] * len(S) + [float(M)], float(i + M)))
        return out

    def solve_stage(self, k: int, locked: list[float], extra_rows, ub_x: np.ndarray,
                    time_limit: float | None = None, verbose: bool = False):
        rows, cols, vals, lo, hi, r = self.base
        rows, cols, vals, lo, hi = list(rows), list(cols), list(vals), list(lo), list(hi)

        def add(cidx, cval, lower, upper):
            nonlocal r
            rows.extend([r] * len(cidx)); cols.extend(cidx); vals.extend(cval)
            lo.append(lower); hi.append(upper); r += 1
        for cidx, cval, upper in extra_rows:
            add(cidx, cval, -np.inf, upper)
        for kk, val in enumerate(locked):
            vec = self.stage_vecs[kk]
            nzc = np.flatnonzero(vec)
            add(nzc.tolist(), vec[nzc].tolist(), val - LOCK_TOL, np.inf)
        if self.n_days:
            add(list(range(self.ix_z, self.ix_z + self.n_days)), [1.0] * self.n_days, 1, 1)
        A = coo_matrix((vals, (rows, cols)), shape=(r, self.nv)).tocsr()
        lb = np.zeros(self.nv)
        ub = np.ones(self.nv)
        ub[: self.n] = ub_x
        integ = np.zeros(self.nv)
        integ[: self.n] = 1
        if self.n_days:
            integ[self.ix_z:] = 1
        opts = {"disp": verbose, "mip_rel_gap": 1e-9}
        if time_limit:
            opts["time_limit"] = time_limit
        res = milp(-self.stage_vecs[k], constraints=LinearConstraint(A, lo, hi), integrality=integ,
                   bounds=Bounds(lb, ub), options=opts)
        if res.x is None:
            raise RuntimeError(f"stage {k} failed: {res.message}")
        status = "optimal" if res.status == 0 else str(res.message)
        return float(-res.fun), res.x, status, float(getattr(res, "mip_gap", 0.0) or 0.0)


def _roster(x, n):
    return [j for j in range(n) if x[j] > 0.5]


def solve_day_block(model: Model, avail_row: np.ndarray, time_limit=None, upto: int | None = None,
                    locked: list[float] | None = None):
    """Lexicographic solve with one availability vector. Returns (values, roster, statuses, gaps)."""
    rows = model.legality_rows(avail_row)
    ub_x = (np.isfinite(avail_row) & (avail_row >= model.picks[0])).astype(float)
    vals = list(locked or [])
    statuses, gaps, x = [], [], None
    last = len(model.stages) if upto is None else upto
    for k in range(len(vals), last):
        v, x, st, g = model.solve_stage(k, vals, rows, ub_x, time_limit)
        vals.append(v); statuses.append(st); gaps.append(g)
    return vals, (_roster(x, model.n) if x is not None else None), statuses, gaps


def solve(prob: Problem, picks: list[int], stages: list[list[int]], slack: float = 0.0,
          time_limit: float | None = None, max_roster: int = ROUNDS, verbose: bool = False) -> Solution:
    """One availability vector (final ADP), or several days via solve_fluid."""
    if np.asarray(prob.adp).shape[0] > 1:
        return solve_fluid(prob, picks, stages, slack, time_limit, max_roster)
    t0 = time.time()
    model = Model(prob, picks, stages, max_roster)
    avail = availability(prob.adp, slack)
    vals, roster, st, gaps = solve_day_block(model, avail[0], time_limit)
    return Solution(roster, 0, vals, st, gaps, time.time() - t0)


def solve_fluid(prob: Problem, picks: list[int], stages: list[list[int]], slack: float = 0.0,
                time_limit: float | None = None, max_roster: int = ROUNDS) -> Solution:
    """Best day to draft on, exactly: best-first search over blocks of consecutive days."""
    t0 = time.time()
    model = Model(prob, picks, stages, max_roster)
    avail = availability(prob.adp, slack)
    D = avail.shape[0]
    S = len(stages)
    INF = float("inf")
    heap, tick = [], 0
    evals = 0

    def push(lo, hi, vals, roster, st, gaps):
        nonlocal tick
        key = tuple(vals) + (INF,) * (S - len(vals))
        heapq.heappush(heap, (tuple(-v for v in key), tick, lo, hi, vals, roster, st, gaps))
        tick += 1

    def legal_day(lo, hi, roster):
        for d in range(hi - 1, lo - 1, -1):          # latest day first (closest to "final")
            if legal_on(avail[d], roster, picks):
                return d
        return None

    vals, roster, st, gaps = solve_day_block(model, avail.max(axis=0), time_limit, upto=1)
    evals += 1
    push(0, D, vals, roster, st, gaps)
    while heap:
        _, _, lo, hi, vals, roster, st, gaps = heapq.heappop(heap)
        d = legal_day(lo, hi, roster)
        if d is not None:
            if len(vals) == S:
                return Solution(roster, d, vals, st, gaps, time.time() - t0, evals)
            # bound reached on a real day so far: refine the next stage on this block
            blk = avail[lo:hi].max(axis=0)
            v2, r2, st2, g2 = solve_day_block(model, blk, time_limit, upto=len(vals) + 1, locked=vals)
            evals += 1
            push(lo, hi, v2, r2, st + st2, gaps + g2)
            continue
        if hi - lo == 1:
            raise RuntimeError(f"day {lo}: solver roster is not legal on its own day (bug)")
        mid = (lo + hi) // 2
        for a, b in ((lo, mid), (mid, hi)):
            v, r_, s_, g_ = solve_day_block(model, avail[a:b].max(axis=0), time_limit, upto=1)
            evals += 1
            push(a, b, v, r_, s_, g_)
    raise RuntimeError("search ended without a solution")


def solve_bigm(prob: Problem, picks: list[int], stages: list[list[int]], slack: float = 0.0,
               time_limit: float | None = None, max_roster: int = ROUNDS) -> Solution:
    """All days in one model with a binary per day (cross-check for solve_fluid)."""
    t0 = time.time()
    D = np.asarray(prob.adp).shape[0]
    model = Model(prob, picks, stages, max_roster, n_days=D)
    avail = availability(prob.adp, slack)
    best = avail.max(axis=0)
    rows = model.legality_rows(best)
    for d in range(D):
        rows += model.legality_rows(avail[d], model.ix_z + d)
    ub_x = (np.isfinite(best) & (best >= model.picks[0])).astype(float)
    vals, st, gaps, x = [], [], [], None
    for k in range(len(stages)):
        v, x, s, g = model.solve_stage(k, vals, rows, ub_x, time_limit)
        vals.append(v); st.append(s); gaps.append(g)
    roster = _roster(x, model.n)
    day = int(np.argmax(x[model.ix_z:model.ix_z + D]))
    return Solution(roster, day, vals, st, gaps, time.time() - t0)
