"""The best-possible-draft model: a mixed-integer program solved with HiGHS (via scipy).

Variables
  x[j]        1 if player j is drafted (binary)
  core[j,w]   player j fills one of his position's starting slots in week w   (continuous 0..1)
  flex[j,w]   player j fills the FLEX slot in week w (RB/WR/TE only)            (continuous 0..1)
  z[d]        1 if the draft happens on day d (big-M fluid model only; binary)

Lineups. For a fixed 0/1 roster, each week's lineup LP is a transportation problem (players ->
slot types, every variable in one player row and one slot row), so its matrix is totally
unimodular and the best lineup is reached at 0/1 values: core/flex can stay continuous.

Fast model (default): only players with positive points that week get lineup variables, so a slot
may stay empty (an empty slot and a zero are the same). Underdog fills every slot it can, even
with a negative score, so for any roster the fast model scores at least Underdog's score: it is
a relaxation. If the best roster's Underdog score equals its fast-model score in every stage, no
other roster can beat it and the answer is exact ("certified"). If not, the case is solved again
with the exact model (exact_fill=True): every player-week can start, zero scorers are pooled per
position and week, and the number of starters at each position is held at min(slots, players of
that position on the roster), FLEX at min(1, spare RB/WR/TE). All 1,728 published cases certify.

Draft legality. Picks p_1 < ... < p_18. A player is available at pick p if p <= ADP + slack, so his
usable picks are a prefix of the pick list. For nested sets Hall's condition is exact: the roster
can be drafted iff for every i
    #(drafted players with ADP + slack < p_i)  <=  i - 1.
With players sorted by availability these rows have consecutive ones (an interval matrix), so the
draft part alone is integral; the LP gap comes only from the lineups.

Objectives are lexicographic: stage 1 is maximised, then stage 2 with stage 1 held at its best,
and so on. Every weekly score is a multiple of 0.02 (0.04 per passing yard, 0.1 per yard, 0.5 per
catch, whole numbers otherwise; checked on every model). Each stage value is re-scored from the
roster and snapped to that grid, and a stage is held at value - grid/4, which cannot let a worse
value through.

Fluid ADP (draft on any one day). Two exact methods:
  solve_bigm  - one model, a binary per day (simple, slow on multi-week objectives; kept as a check)
  solve_fluid - best-first search over blocks of consecutive days. A block is solved with each
                player's best ADP inside it, which can only be better than any single day (an
                upper bound). If the block's roster is legal on one real day of the block and its
                bound is the best open one, nothing can beat it; otherwise the block is split in
                two. One-day blocks are exact. Each block is first bounded by its LP relaxation
                (a fraction of a MILP's time) and solved as a MILP only when that bound is the
                best open one; every roster found that is legal on some real day (and any hint
                roster passed in) is an incumbent, and the search stops when no open bound beats it.
                A block is cut where its team becomes illegal in every part (not simply halved),
                so no part can return the same team again.
"""
from __future__ import annotations

import heapq
import time
from dataclasses import dataclass, field

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from .config import CORE_SLOTS, FLEX_POS, FLEX_SLOTS, ROUNDS
from .lineup import best_lineup

GRIDS = (0.02, 0.01)                    # real scores are multiples of 0.02; random test data of 0.01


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
    nodes: int = 1                      # MILPs solved
    certified: bool = True              # optimal under Underdog's lineup rule (see module docstring)
    method: str = "fast"                # "fast" model, or "exact" after a failed certificate


def availability(adp: np.ndarray, slack: float) -> np.ndarray:
    a = np.asarray(adp, dtype=float) + slack
    a[np.asarray(adp) <= 0] = -np.inf          # not in the pool
    return a


def legal_on(avail_row: np.ndarray, roster: list[int], picks: list[int]) -> bool:
    if len(roster) > len(picks):
        return False
    a = np.sort(avail_row[roster])
    p = np.sort(picks)[: len(a)]
    return bool(np.all(p <= a))


def legal_days(avail: np.ndarray, roster: list[int], picks: list[int]) -> np.ndarray:
    """Days (rows of avail) on which the roster can be drafted with these picks."""
    if len(roster) > len(picks):
        return np.array([], dtype=int)
    if not len(roster):
        return np.arange(avail.shape[0])
    a = np.sort(avail[:, roster], axis=1)
    p = np.sort(picks)[: len(roster)]
    return np.flatnonzero((a >= p).all(axis=1))


def split_block(avail: np.ndarray, roster: list[int], picks: list[int]) -> list[int]:
    """Cut points for a block (rows of avail) whose roster is legal on the block's best-ADP vector
    but on none of its days. Each part's best-ADP vector must make the roster illegal, so no part
    can find it again (branching that cuts off the relaxed solution). Preferred: two parts, cut as
    near the middle as possible; otherwise the fewest parts, cut greedily from the left (legality
    only grows as a part gains days, so the greedy partition is the shortest). Returns the inner
    cut points (offsets into the block), at least one."""
    h = avail.shape[0]
    p = np.sort(picks)[: len(roster)]
    A = avail[:, roster]

    def legal_rows(M):                       # legality of the roster on each row of M
        return (np.sort(M, axis=1) >= p).all(axis=1)
    pre = legal_rows(np.maximum.accumulate(A, axis=0))               # days [0, m+1)
    suf = legal_rows(np.maximum.accumulate(A[::-1], axis=0))[::-1]   # days [m, h)
    both = [m for m in range(1, h) if not pre[m - 1] and not suf[m]]
    if both:
        return [min(both, key=lambda m: (abs(2 * m - h), m))]
    cuts, run = [], A[0].copy()
    for e in range(1, h):
        nxt = np.maximum(run, A[e])
        if (np.sort(nxt) >= p).all():
            cuts.append(e)
            run = A[e].copy()
        else:
            run = nxt
    return cuts or [h // 2]


def score_grid(pts: dict[int, np.ndarray]) -> float | None:
    """Largest of GRIDS that every score is a multiple of (None: no grid, tight tolerances)."""
    P = np.concatenate([np.asarray(v, dtype=float) for v in pts.values()]) if pts else np.zeros(1)
    for g in GRIDS:
        if np.abs(P / g - np.round(P / g)).max() < 1e-6:
            return g
    return None


def snap(v: float, grid: float | None) -> float:
    return round(round(v / grid) * grid, 6) if grid else round(v, 6)


def roster_values(prob: Problem, roster: list[int], stages: list[list[int]], exact: bool) -> list[float]:
    """Stage values of a roster. exact=True: Underdog's lineups (every slot filled, negative scores
    too). exact=False: the fast model's (negative scores sit, a slot may stay empty)."""
    out = []
    for ws in stages:
        tot = 0.0
        for w in ws:
            p = prob.pts[w]
            tot += best_lineup([(prob.ids[j], prob.pos[j], float(p[j]) if exact else max(float(p[j]), 0.0))
                                for j in roster])[0]
        out.append(tot)
    return out


def _milp(c, A, row_lo, row_hi, col_ub, integ, time_limit=None, verbose=False):
    """min c.x subject to row_lo <= A x <= row_hi, 0 <= x <= col_ub, HiGHS through scipy (its HiGHS
    1.8 was faster here than highspy's 1.13: 27 s against 35 s on the 15 blocks of 2021 fluid
    strict season slot 1). Without integer columns this is the LP relaxation. Returns
    (status, x, gap): status "optimal", "infeasible" or HiGHS's message; x None if none found."""
    opts = {"disp": verbose, "mip_rel_gap": 1e-9}
    if time_limit:
        opts["time_limit"] = time_limit
    res = milp(c, constraints=LinearConstraint(A, row_lo, row_hi), integrality=np.asarray(integ, dtype=int),
               bounds=Bounds(np.zeros(len(c)), col_ub), options=opts)
    if res.status == 2:
        return "infeasible", None, 0.0
    status = "optimal" if res.status == 0 else str(res.message)
    return status, res.x, float(getattr(res, "mip_gap", 0.0) or 0.0)


class Model:
    """Lineup part built once; draft-legality rows supplied per solve."""

    def __init__(self, prob: Problem, picks: list[int], stages: list[list[int]],
                 max_roster: int = ROUNDS, n_days: int = 0, exact_fill: bool = False):
        self.prob, self.stages, self.max_roster = prob, stages, max_roster
        self.picks = sorted(picks)
        self.exact_fill = exact_fill
        self.grid = score_grid({w: prob.pts[w] for st in stages for w in st})
        self.lock_tol = self.grid / 4 if self.grid else 1e-6
        n = self.n = len(prob.ids)
        pos = np.array(prob.pos)
        weeks = self.weeks = sorted({w for st in stages for w in st})
        cp, cw, cpl, cs = [], [], [], []
        for w in weeks:
            p = prob.pts[w]
            for j in np.flatnonzero(p != 0 if exact_fill else p > 0):
                cp.append(p[j]); cw.append(w); cpl.append(j); cs.append(pos[j])
                if pos[j] in FLEX_POS:
                    cp.append(p[j]); cw.append(w); cpl.append(j); cs.append("FLEX")
        self.cpts = np.array(cp, dtype=float); self.cweek = np.array(cw, dtype=int)
        self.cplayer = np.array(cpl, dtype=int); self.cslot = np.array(cs)
        self.m_y = len(cp)
        self.ix_y = n
        self.ycol = {(int(j), int(w), str(s)): self.ix_y + k for k, (j, w, s) in enumerate(zip(cpl, cw, cs))}
        rows, cols, vals, lo, hi = [], [], [], [], []
        r = 0
        ub_extra, int_extra = [], []
        nxt = n + self.m_y

        def add(cidx, cval, lower, upper):
            nonlocal r
            rows.extend([r] * len(cidx)); cols.extend(cidx); vals.extend(cval)
            lo.append(lower); hi.append(upper); r += 1

        def new_col(ub, integer):
            nonlocal nxt
            ub_extra.append(ub); int_extra.append(integer); nxt += 1
            return nxt - 1

        add(list(range(n)), [1.0] * n, -np.inf, max_roster)
        fill, zero_core, zero_flex = {}, {}, {}
        if exact_fill:
            M = float(max_roster)
            by_pos = {p_: np.flatnonzero(pos == p_).tolist() for p_ in CORE_SLOTS}
            for p_, cap in CORE_SLOTS.items():                 # fill[p] = min(cap, players of p)
                js = by_pos[p_]
                m = fill[p_] = new_col(cap, True)
                add(js + [m], [-1.0] * len(js) + [1.0], -np.inf, 0)               # m <= n_p
                if cap == 1:
                    add(js + [m], [1.0] * len(js) + [-M], -np.inf, 0)             # n_p <= M m
                else:
                    b = new_col(1, True)
                    add([m, b], [1.0, -float(cap)], 0, np.inf)                    # m >= cap b
                    add(js + [m, b], [-1.0] * len(js) + [1.0, M], 0, np.inf)      # m >= n_p - M b
            mf = fill["FLEX"] = new_col(FLEX_SLOTS, True)                         # min(1, spare)
            sp_c, sp_v = [], []
            for p_ in FLEX_POS:
                sp_c += by_pos[p_] + [fill[p_]]
                sp_v += [1.0] * len(by_pos[p_]) + [-1.0]
            add(sp_c + [mf], sp_v + [-1.0], 0, np.inf)                            # m_flex <= spare
            add(sp_c + [mf], [-v for v in sp_v] + [M], 0, np.inf)                 # spare <= M m_flex
            for w in weeks:                                    # zero scorers, pooled per position
                for p_ in CORE_SLOTS:
                    zj = np.flatnonzero((pos == p_) & (prob.pts[w] == 0)).tolist()
                    if not zj:
                        continue
                    zc = zero_core[(w, p_)] = new_col(max_roster, False)
                    zs = [zc]
                    if p_ in FLEX_POS:
                        zs.append(new_col(max_roster, False))
                        zero_flex[(w, p_)] = zs[-1]
                    add(zs + zj, [1.0] * len(zs) + [-1.0] * len(zj), -np.inf, 0)
        for w in weeks:
            in_w = np.flatnonzero(self.cweek == w)
            for slot, cap in list(CORE_SLOTS.items()) + [("FLEX", FLEX_SLOTS)]:
                sel = (self.ix_y + in_w[self.cslot[in_w] == slot]).tolist()
                if exact_fill:                                  # starters = fill count, exactly
                    zs = [zero_core[(w, slot)]] if (w, slot) in zero_core else []
                    if slot == "FLEX":
                        zs = [zero_flex[(w, p_)] for p_ in FLEX_POS if (w, p_) in zero_flex]
                    add(sel + zs + [fill[slot]], [1.0] * (len(sel) + len(zs)) + [-1.0], 0, 0)
                elif len(sel) > cap:
                    add(sel, [1.0] * len(sel), -np.inf, cap)
            pw = self.cplayer[in_w]
            for j in np.unique(pw):
                sel = in_w[pw == j]
                add((self.ix_y + sel).tolist() + [int(j)], [1.0] * len(sel) + [-1.0], -np.inf, 0)
        self.ix_e, self.n_extra = n + self.m_y, len(ub_extra)
        self.ub_extra = np.array(ub_extra, dtype=float)
        self.int_extra = np.array(int_extra, dtype=bool)
        self.ix_z = self.ix_e + self.n_extra
        self.n_days = n_days
        self.nv = self.ix_z + n_days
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
                    time_limit: float | None = None, verbose: bool = False, lp: bool = False):
        """Maximise stage k with stages 0..k-1 held at `locked` (lp=True: the LP relaxation).
        Returns (value, x, status, gap)."""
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
            add(nzc.tolist(), vec[nzc].tolist(), val - self.lock_tol, np.inf)
        if self.n_days:
            add(list(range(self.ix_z, self.ix_z + self.n_days)), [1.0] * self.n_days, 1, 1)
        A = coo_matrix((vals, (rows, cols)), shape=(r, self.nv)).tocsr()
        ub = np.ones(self.nv)
        ub[: self.n] = ub_x
        ub[self.ix_e:self.ix_z] = self.ub_extra
        integ = np.zeros(self.nv, dtype=bool)
        if not lp:
            integ[: self.n] = True
            integ[self.ix_e:self.ix_z] = self.int_extra
            integ[self.ix_z:] = True
        status, x, gap = _milp(-self.stage_vecs[k], A, lo, hi, ub, integ, time_limit, verbose)
        if x is None:
            raise RuntimeError(f"stage {k} failed: {status}")
        return float(self.stage_vecs[k] @ x), x, status, gap

    def roster_value(self, roster: list[int], k: int) -> float:
        """This model's stage-k value of a roster, snapped to the score grid."""
        return snap(roster_values(self.prob, roster, [self.stages[k]], exact=self.exact_fill)[0], self.grid)

    def lp_bound(self, avail_row: np.ndarray, locked: list[float], time_limit=None) -> float:
        """Upper bound on stage len(locked) from the LP relaxation, rounded down to the score grid
        (every team's value is on the grid and at most the LP value)."""
        ub_x = (np.isfinite(avail_row) & (avail_row >= self.picks[0])).astype(float)
        v, _, st, _ = self.solve_stage(len(locked), locked, self.legality_rows(avail_row), ub_x, time_limit, lp=True)
        if st != "optimal":
            raise RuntimeError(f"LP bound: {st}")
        v += 1e-6 * max(1.0, abs(v))
        return round(np.floor(v / self.grid) * self.grid, 6) if self.grid else v


def _roster(x, n):
    return [j for j in range(n) if x[j] > 0.5]


def solve_day_block(model: Model, avail_row: np.ndarray, time_limit=None, upto: int | None = None,
                    locked: list[float] | None = None):
    """Lexicographic solve with one availability vector. Returns (values, roster, statuses, gaps).
    Values are re-scored from the roster and snapped to the score grid."""
    rows = model.legality_rows(avail_row)
    ub_x = (np.isfinite(avail_row) & (avail_row >= model.picks[0])).astype(float)
    vals = list(locked or [])
    statuses, gaps, x = [], [], None
    last = len(model.stages) if upto is None else upto
    for k in range(len(vals), last):
        v, x, st, g = model.solve_stage(k, vals, rows, ub_x, time_limit)
        exact_v = model.roster_value(_roster(x, model.n), k)
        if st == "optimal" and abs(exact_v - v) > model.lock_tol:
            raise RuntimeError(f"stage {k}: the solver says {v} but its roster scores {exact_v}")
        vals.append(exact_v); statuses.append(st); gaps.append(g)
    return vals, (_roster(x, model.n) if x is not None else None), statuses, gaps


def _certified(prob: Problem, sol: Solution, stages) -> bool:
    """Underdog's score of the roster equals the fast model's in every stage (see module docstring)."""
    grid = score_grid({w: prob.pts[w] for st in stages for w in st})
    exact = [snap(v, grid) for v in roster_values(prob, sol.roster, stages, exact=True)]
    return exact == [snap(v, grid) for v in sol.stage_values]


def solve(prob: Problem, picks: list[int], stages: list[list[int]], slack: float = 0.0,
          time_limit: float | None = None, max_roster: int = ROUNDS, verbose: bool = False,
          hints: list[list[int]] | None = None, exact_fill: bool = False) -> Solution:
    """Best roster for one availability vector (final ADP), or several days via solve_fluid.

    hints (fluid only): rosters (player indices) of related cases; a hint legal on some day is a
    starting incumbent. Hints never change a stage value. The fast model is tried first; if its
    roster's Underdog score differs from the model's in any stage (a forced negative starter),
    the case is solved again with the exact model."""
    t0 = time.time()
    if np.asarray(prob.adp).shape[0] > 1:
        sol = solve_fluid(prob, picks, stages, slack, time_limit, max_roster, hints, exact_fill)
    else:
        model = Model(prob, picks, stages, max_roster, exact_fill=exact_fill)
        avail = availability(prob.adp, slack)
        vals, roster, st, gaps = solve_day_block(model, avail[0], time_limit)
        sol = Solution(roster, 0, vals, st, gaps, 0.0, len(stages), True, "exact" if exact_fill else "fast")
    optimal = all(s == "optimal" for s in sol.status)
    sol.certified = optimal and (exact_fill or _certified(prob, sol, stages))
    if optimal and not sol.certified:
        sol = solve(prob, picks, stages, slack, time_limit, max_roster, verbose, hints, exact_fill=True)
    sol.seconds = time.time() - t0
    return sol


def solve_fluid(prob: Problem, picks: list[int], stages: list[list[int]], slack: float = 0.0,
                time_limit: float | None = None, max_roster: int = ROUNDS,
                hints: list[list[int]] | None = None, exact_fill: bool = False,
                lp_bounds: bool = True, smart_split: bool = True) -> Solution:
    """Best day to draft on, exactly: best-first search over blocks of consecutive days.

    Every heap entry carries a lexicographic upper bound for its block (stages not bounded yet
    count as +infinity):
      new  - half of a split block, bound inherited from its parent;
      lp   - the next stage bounded by the LP relaxation (cheap), earlier stages exact;
      milp - the next stage solved exactly, with the block's best team.
    A block is only solved as a MILP once its LP bound is the best open bound, so blocks whose LP
    bound is below the answer are never solved as MILPs. The incumbent is the best team seen that
    is legal on some real day (hints included); the search ends when the best open bound is no
    better than the incumbent. A block whose team is legal on none of its days is cut where that
    team becomes illegal in every part (split_block), so no part can return it again.
    lp_bounds=False, smart_split=False: the published search (LP step skipped, halves)."""
    t0 = time.time()
    model = Model(prob, picks, stages, max_roster, exact_fill=exact_fill)
    avail = availability(prob.adp, slack)
    D, S = avail.shape[0], len(stages)
    INF = float("inf")
    heap, tick, n_milp = [], 0, 0
    inc = None                                     # [values, roster, day]

    def offer(roster):
        nonlocal inc
        if roster is None or len(roster) > max_roster:
            return
        ok = legal_days(avail, roster, picks)
        if not len(ok):
            return
        key = tuple(snap(v, model.grid) for v in roster_values(prob, roster, stages, exact=exact_fill))
        if inc is None or key > inc[0]:
            inc = [key, list(roster), int(ok[-1])]  # latest legal day: closest to final ADP

    def push(state, lo, hi, vals, bound=None, roster=None, lp_exact=False):
        nonlocal tick
        key = tuple(vals) + ((bound,) if bound is not None else ())
        if inc is not None and key < inc[0][:len(key)]:
            return                                 # cannot even tie the incumbent
        key = key + (INF,) * (S - len(key))
        heapq.heappush(heap, (tuple(-v for v in key), tick, state, lo, hi, list(vals), bound, roster, lp_exact))
        tick += 1

    def block(lo, hi):
        return avail[lo:hi].max(axis=0)

    def milp_step(lo, hi, locked, bound=None, lp_exact=False):
        nonlocal n_milp
        n_milp += 1
        v, r, s, g = solve_day_block(model, block(lo, hi), time_limit, upto=len(locked) + 1, locked=locked)
        if s[-1] != "optimal":
            raise RuntimeError(f"days {lo}-{hi}: {s[-1]}: the fluid search is exact only when every "
                               "MILP is solved to optimality (run it without a time limit)")
        offer(r)
        if len(locked) == 0 and bound is not None:   # was the stage-1 LP bound already exact?
            lp_exact = v[0] >= bound - 1e-9
        push("milp", lo, hi, v, roster=r, lp_exact=lp_exact)

    def next_stage(lo, hi, locked, lp_exact):
        """Queue stage len(locked) of a block: by its LP bound, or solved at once."""
        if lp_bounds and not (len(locked) == 0 and lp_exact):
            push("lp", lo, hi, locked, model.lp_bound(block(lo, hi), locked, time_limit), lp_exact=lp_exact)
        else:
            milp_step(lo, hi, locked, lp_exact=lp_exact)

    for h in hints or []:
        offer(h)
    push("new", 0, D, [])
    while heap:
        negkey, _, state, lo, hi, vals, bound, roster, lp_exact = heapq.heappop(heap)
        if inc is not None and tuple(-x for x in negkey) <= inc[0]:
            break                                  # nothing open can beat the incumbent
        if state == "new":
            next_stage(lo, hi, [], lp_exact)
        elif state == "lp":
            milp_step(lo, hi, vals, bound, lp_exact)
        elif not len(legal_days(avail[lo:hi], roster, picks)):
            if hi - lo == 1:
                raise RuntimeError(f"day {lo}: solver roster is not legal on its own day (bug)")
            cuts = [lo + c for c in split_block(avail[lo:hi], roster, picks)] if smart_split \
                else [(lo + hi) // 2]
            edges = [lo] + cuts + [hi]
            for a, b in zip(edges, edges[1:]):     # parts keep the parent's bound until popped
                push("new", a, b, vals, lp_exact=lp_exact)
        elif len(vals) < S:
            next_stage(lo, hi, vals, lp_exact)
        # else: legal and complete - offer() already made it the incumbent; the next pop ends it
    if inc is None:
        raise RuntimeError("search ended without a solution")
    key, roster, day = inc
    return Solution(roster, day, list(key), ["optimal"] * S, [0.0] * S, time.time() - t0, n_milp,
                    True, "exact" if exact_fill else "fast")


def solve_bigm(prob: Problem, picks: list[int], stages: list[list[int]], slack: float = 0.0,
               time_limit: float | None = None, max_roster: int = ROUNDS,
               exact_fill: bool = False) -> Solution:
    """All days in one model with a binary per day (cross-check for solve_fluid)."""
    t0 = time.time()
    D = np.asarray(prob.adp).shape[0]
    model = Model(prob, picks, stages, max_roster, n_days=D, exact_fill=exact_fill)
    avail = availability(prob.adp, slack)
    best = avail.max(axis=0)
    rows = model.legality_rows(best)
    for d in range(D):
        rows += model.legality_rows(avail[d], model.ix_z + d)
    ub_x = (np.isfinite(best) & (best >= model.picks[0])).astype(float)
    vals, st, gaps, x = [], [], [], None
    for k in range(len(stages)):
        v, x, s, g = model.solve_stage(k, vals, rows, ub_x, time_limit)
        vals.append(model.roster_value(_roster(x, model.n), k)); st.append(s); gaps.append(g)
    roster = _roster(x, model.n)
    day = int(np.argmax(x[model.ix_z:model.ix_z + D]))
    return Solution(roster, day, vals, st, gaps, time.time() - t0, len(stages), True,
                    "exact" if exact_fill else "fast")
