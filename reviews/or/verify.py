"""Independent re-solve of published cases (OR review, 2026-12-23).

Formulation B shares nothing with bbteams/model.py except the input data:
  - draft legality: an explicit assignment of players to picks. a[j,i] = 1 if player j is taken at
    pick i, allowed only where pick_i <= ADP_j + slack; at most one player per pick and one pick
    per player (no Hall constraints);
  - lineups: one 0/1 variable per (rostered player, week, slot), for every player, zero and negative
    scores included, with Underdog's rule that every slot that can be filled is filled: starters at
    each position = min(slots, players of that position on the roster), FLEX = min(1, spare
    RB/WR/TE) (bbteams/model.py leaves slots empty rather than start a negative score);
  - integer objective: points x 50 (every score is a multiple of 0.02; checked on load);
  - solver: HiGHS 1.13 (highspy, not scipy's 1.8 that the published solver used) on formulation
    B, every variable integer, tolerances 1e-9; or, for final ADP with --solver cpsat, OR-Tools
    CP-SAT with one worker (exact integer arithmetic; slow: over 8 minutes on one week-17 case
    with default settings).
Lexicographic stages are solved in order with the earlier stages fixed at their exact optimum.

Fluid ADP: every draft day is solved on its own (no block search). Stage by stage, a day whose
LP relaxation (of formulation B) or MILP value falls below the published value cannot match or
beat the published team and is dropped; a day that beats it would be solved out and reported.
The published values must then be the best over all days, reached on the published day.

  py reviews/or/verify.py --cases 2021:final:strict:week17:1 ... [--solver cpsat|highs]
  py reviews/or/verify.py --sample          # the stratified sample in SAMPLE below
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from bbteams.build import load_problem  # noqa: E402
from bbteams.config import OBJECTIVES, RESULTS, RULES, picks_for_slot  # noqa: E402

CAP = {"QB": 1, "RB": 2, "WR": 3, "TE": 1}
FLEXABLE = ("RB", "WR", "TE")
SCALE = 50


def int_points(prob):
    P = np.array([prob.pts[w] for w in sorted(prob.pts)])           # weeks x players
    Q = np.round(P * SCALE)
    assert np.abs(P * SCALE - Q).max() < 1e-6, "a score is not a multiple of 0.02"
    return {w: Q[i].astype(int) for i, w in enumerate(sorted(prob.pts))}


class Case:
    """Formulation B for one availability vector (one day)."""

    def __init__(self, prob, Q, adp_row, picks, slack, stages):
        self.prob, self.Q, self.stages = prob, Q, stages
        self.picks = sorted(picks)
        av = np.where(adp_row > 0, adp_row + slack, -np.inf)
        self.allowed = {j: [i for i, p in enumerate(self.picks) if p <= av[j]] for j in range(len(prob.ids))}
        self.J = [j for j, a in self.allowed.items() if a]
        self.weeks = sorted({w for st in stages for w in st})

    # ---------------------------------------------------------------- CP-SAT
    def solve_cpsat(self, cut1=None, time_limit=300.0):
        from ortools.sat.python import cp_model
        m = cp_model.CpModel()
        a = {(j, i): m.NewBoolVar("") for j in self.J for i in self.allowed[j]}
        x = {}
        for j in self.J:
            x[j] = m.NewBoolVar("")
            m.Add(sum(a[j, i] for i in self.allowed[j]) == x[j])
        for i in range(len(self.picks)):
            vs = [a[j, i] for j in self.J if (j, i) in a]
            if vs:
                m.Add(sum(vs) <= 1)
        pos = self.prob.pos
        n_pos, m_pos = {}, {}
        for p, c in CAP.items():
            js = [j for j in self.J if pos[j] == p]
            n_pos[p] = m.NewIntVar(0, len(self.picks), "")
            m.Add(n_pos[p] == sum(x[j] for j in js))
            m_pos[p] = m.NewIntVar(0, c, "")
            m.AddMinEquality(m_pos[p], [n_pos[p], c])
        spare = m.NewIntVar(0, len(self.picks), "")
        m.Add(spare == sum(n_pos[p] - m_pos[p] for p in FLEXABLE))
        m_flex = m.NewIntVar(0, 1, "")
        m.AddMinEquality(m_flex, [spare, 1])
        stage_expr = []
        week_val = {}
        for w in self.weeks:
            terms = []
            core = {p: [] for p in CAP}
            flex = []
            for j in self.J:
                sc = m.NewBoolVar("")
                core[pos[j]].append(sc)
                parts = [sc]
                if pos[j] in FLEXABLE:
                    sf = m.NewBoolVar("")
                    flex.append(sf)
                    parts.append(sf)
                m.Add(sum(parts) <= x[j])
                q = int(self.Q[w][j])
                if q:
                    terms += [q * v for v in parts]
            for p in CAP:
                m.Add(sum(core[p]) == m_pos[p])
            m.Add(sum(flex) == m_flex)
            week_val[w] = sum(terms)
        for st in self.stages:
            stage_expr.append(sum(week_val[w] for w in st))
        if cut1 is not None:
            m.Add(stage_expr[0] >= cut1)
        solver = cp_model.CpSolver()
        solver.parameters.num_workers = 1
        solver.parameters.linearization_level = 2      # LP relaxation with cuts at every node
        solver.parameters.max_time_in_seconds = time_limit
        vals = []
        for k, e in enumerate(stage_expr):
            m.Maximize(e)
            st = solver.Solve(m)
            if st == cp_model.INFEASIBLE:
                return None, None
            if st != cp_model.OPTIMAL:
                raise RuntimeError(f"CP-SAT stage {k}: {solver.StatusName(st)}")
            v = int(round(solver.ObjectiveValue()))
            vals.append(v)
            m.Add(e == v)
            m.ClearHints()
            for j in self.J:
                m.AddHint(x[j], solver.Value(x[j]))
        roster = [j for j in self.J if solver.Value(x[j])]
        return vals, roster



class FormBHighs:
    """Formulation B in HiGHS (highspy 1.13, a different HiGHS than scipy's 1.8), every variable
    integer, tolerances at 1e-9. Built once per case over the union of all days' allowed
    (player, pick) pairs; a day only changes the upper bounds of the pair variables."""

    def __init__(self, prob, Q, adp, picks, slack, stages):
        import highspy
        self.hs = highspy
        self.prob, self.Q, self.stages = prob, Q, stages
        self.picks = sorted(picks)
        av = np.where(adp > 0, adp + slack, -np.inf)                   # days x players
        P = np.array(self.picks)
        self.ok = av[:, :, None] >= P[None, None, :]                    # days x players x picks
        anyday = self.ok.any(axis=0)
        self.J = [j for j in range(len(prob.ids)) if anyday[j].any()]
        weeks = sorted({w for st in stages for w in st})
        pos = prob.pos
        lb, ub, cost_ix = [], [], []
        R, C, V, rlo, rhi = [], [], [], [], []
        nrow = 0

        def var(hi):
            lb.append(0.0); ub.append(float(hi))
            return len(ub) - 1

        def row(idx, coef, lo, hi):
            nonlocal nrow
            R.extend([nrow] * len(idx)); C.extend(idx); V.extend(coef); rlo.append(lo); rhi.append(hi)
            nrow += 1
        inf = highspy.kHighsInf
        self.a = {(j, i): var(1) for j in self.J for i in range(len(P)) if anyday[j, i]}
        x = {j: var(1) for j in self.J}
        for j in self.J:
            ai = [self.a[j, i] for i in range(len(P)) if (j, i) in self.a]
            row(ai + [x[j]], [1.0] * len(ai) + [-1.0], 0, 0)
        for i in range(len(P)):
            vs = [self.a[j, i] for j in self.J if (j, i) in self.a]
            if vs:
                row(vs, [1.0] * len(vs), -inf, 1)
        BIG = float(len(P))
        n_idx = {p: [x[j] for j in self.J if pos[j] == p] for p in CAP}
        m_pos = {}
        for p, c in CAP.items():
            m_pos[p] = var(c)
            b = var(1)
            row(n_idx[p] + [m_pos[p]], [-1.0] * len(n_idx[p]) + [1.0], -inf, 0)          # m <= n
            row([m_pos[p], b], [1.0, -float(c)], 0, inf)                                  # m >= c b
            row(n_idx[p] + [m_pos[p], b], [-1.0] * len(n_idx[p]) + [1.0, BIG], 0, inf)   # m >= n - BIG b
        m_flex = var(1)
        sp_idx, sp_cf = [], []
        for p in FLEXABLE:
            sp_idx += n_idx[p] + [m_pos[p]]
            sp_cf += [1.0] * len(n_idx[p]) + [-1.0]
        row(sp_idx + [m_flex], sp_cf + [-1.0], 0, inf)                     # m_flex <= spare
        row(sp_idx + [m_flex], [-c for c in sp_cf] + [BIG], 0, inf)       # BIG m_flex >= spare
        week_terms = {}
        for w in weeks:
            core = {p: [] for p in CAP}
            flex = []
            terms = ([], [])
            for j in self.J:
                sc = var(1)
                core[pos[j]].append(sc)
                parts = [sc]
                if pos[j] in FLEXABLE:
                    sf = var(1)
                    flex.append(sf)
                    parts.append(sf)
                row(parts + [x[j]], [1.0] * len(parts) + [-1.0], -inf, 0)
                q = float(self.Q[w][j])
                if q:
                    terms[0].extend(parts); terms[1].extend([q] * len(parts))
            for p in CAP:
                row(core[p] + [m_pos[p]], [1.0] * len(core[p]) + [-1.0], 0, 0)
            row(flex + [m_flex], [1.0] * len(flex) + [-1.0], 0, 0)
            week_terms[w] = terms
        self.stage_vec = []
        n = len(ub)
        for st in stages:
            c = np.zeros(n)
            for w in st:
                np.add.at(c, week_terms[w][0], week_terms[w][1])
            self.stage_vec.append(c)
        from scipy.sparse import coo_matrix
        A = coo_matrix((V, (R, C)), shape=(nrow, n)).tocsc()
        h = self.h = highspy.Highs()
        for o, v in (("output_flag", False), ("threads", 1), ("mip_rel_gap", 0.0), ("mip_abs_gap", 1e-9),
                     ("mip_feasibility_tolerance", 1e-9), ("primal_feasibility_tolerance", 1e-9)):
            h.setOptionValue(o, v)
        lp = highspy.HighsLp()
        lp.num_col_, lp.num_row_ = n, nrow
        lp.col_cost_ = np.zeros(n); lp.col_lower_ = np.array(lb); lp.col_upper_ = np.array(ub)
        lp.row_lower_ = np.array(rlo, float); lp.row_upper_ = np.array(rhi, float)
        lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
        lp.a_matrix_.start_ = A.indptr; lp.a_matrix_.index_ = A.indices; lp.a_matrix_.value_ = A.data
        lp.integrality_ = [highspy.HighsVarType.kInteger] * n
        lp.sense_ = highspy.ObjSense.kMaximize
        h.passModel(lp)
        self.n, self.x = n, x
        # a screened MILP stops as soon as its dual bound (an upper bound) is below the published
        # value: the objective is integer, so the day's best is then at least 1 (0.02 points) short
        self.cut, self.fired = None, None

        def interrupt(e):
            db = e.data_out.mip_dual_bound
            if self.cut is not None and np.isfinite(db) and db < self.cut - 0.01:
                self.fired = db                        # the bound that proved it
                e.interrupt()
            else:
                e.interrupt(False)                     # HiGHS keeps the flag from the last run
        h.cbMipInterrupt.subscribe(interrupt)
        self.a_idx = np.array(list(self.a.values()), dtype=np.int32)
        self.a_key = list(self.a.keys())

    def run(self, limit=600.0):
        """h.run() with a time limit of `limit` seconds for this call (HiGHS's time_limit counts
        the instance's total run time, so it is moved forward before every call)."""
        self.h.setOptionValue("time_limit", self.h.getRunTime() + limit)
        self.h.run()

    def solve_day(self, d, screen=None):
        """Lexicographic optimum on day d (integer values, x50). With screen (the published stage
        values), each stage is first bounded by its LP relaxation, and the day is dropped as soon
        as it falls lexicographically below screen (it cannot be the best day then). A dropped day
        returns its values so far, which compare below screen."""
        h, hs = self.h, self.hs
        ub = np.array([1.0 if self.ok[d, j, i] else 0.0 for j, i in self.a_key])
        h.changeColsBounds(len(self.a_idx), self.a_idx, np.zeros(len(ub)), ub)
        base_rows = h.getNumRow()
        nz = [np.flatnonzero(c) for c in self.stage_vec]
        vals, sol, self.milps, self.bound = [], None, 0, None
        try:
            for k, c in enumerate(self.stage_vec):
                h.changeColsCost(self.n, np.arange(self.n, dtype=np.int32), c)
                if screen is not None:
                    h.setOptionValue("solve_relaxation", True)
                    self.run()
                    h.setOptionValue("solve_relaxation", False)
                    if h.getModelStatus() != hs.HighsModelStatus.kOptimal:
                        raise RuntimeError("LP relaxation failed")
                    if h.getInfo().objective_function_value < screen[k] - 0.5:
                        return vals + [None], None     # below screen at stage k
                self.cut, self.fired = (screen[k] if screen is not None else None), None
                self.run()
                self.cut = None
                self.milps += 1
                st = h.getModelStatus()
                if st == hs.HighsModelStatus.kInterrupt and self.fired is not None:
                    self.bound = self.fired
                    return vals + [None], None         # proven below screen at stage k
                if st != hs.HighsModelStatus.kOptimal:
                    raise RuntimeError(f"HiGHS stage {k}: {h.modelStatusToString(st)}")
                sol = np.array(h.getSolution().col_value)
                v = int(round(float(c @ sol)))
                vals.append(v)
                if screen is not None and v < screen[k]:
                    return vals, None                  # below screen at stage k
                if screen is not None and v > screen[k]:
                    screen = None                      # above the published team: solve it out
                h.addRow(v - 0.5, hs.kHighsInf, len(nz[k]), nz[k].astype(np.int32), c[nz[k]])
        finally:
            extra = h.getNumRow() - base_rows
            if extra:
                h.deleteRows(extra, np.arange(base_rows, base_rows + extra, dtype=np.int32))
        return vals, [j for j in self.J if sol[self.x[j]] > 0.5]


def published(season, mode, rule, obj, slot):
    p = RESULTS / str(season) / f"{mode}_{rule}" / f"{obj}_slot{slot:02d}.json"
    return json.loads(p.read_text())


def verify(season, mode, rule, obj, slot, solver="cpsat", cache={}, deadline=None):
    prob = cache.get((season, mode))
    if prob is None:
        cache.clear()
        prob = cache[(season, mode)] = load_problem(season, mode)
    Q = int_points(prob)
    pub = published(season, mode, rule, obj, slot)
    target = [int(round(v * SCALE)) for v in pub["stage_values"]]
    picks, stages, slack = picks_for_slot(slot), OBJECTIVES[obj], RULES[rule]
    t0 = time.time()
    D = prob.adp.shape[0]
    best, best_days, reach = None, [], 0
    if D == 1 and solver == "cpsat":
        best, _ = Case(prob, Q, prob.adp[0], picks, slack, stages).solve_cpsat()
        best_days = [0]
        reach = 1
    else:
        # every day is screened against the published values; a day that falls below them at any
        # stage is dropped, a day that reaches them (or beats them) is solved out. Each day's
        # result is saved as it comes, so a long case can be finished over several jobs.
        prog = Path(__file__).resolve().parent / "verify_days" / f"{season}_{mode}_{rule}_{obj}_{slot:02d}.jsonl"
        prog.parent.mkdir(exist_ok=True)
        done = {}
        if prog.exists():
            for line in prog.read_text().splitlines():
                r = json.loads(line)
                done[r["day"]] = r
        fb = FormBHighs(prob, Q, prob.adp, picks, slack, stages)
        with open(prog, "a") as f:
            for d in range(D):
                if d in done:
                    continue
                if deadline is not None and time.time() > deadline:
                    raise TimeoutError(f"{len(done)} of {D} days done")
                td = time.time()
                vals, ros = fb.solve_day(d, screen=None if D == 1 else target)
                done[d] = {"day": d, "vals": vals, "reached": ros is not None, "milps": fb.milps,
                           "sec": round(time.time() - td, 2), "dual_bound": fb.bound}
                f.write(json.dumps(done[d]) + "\n"); f.flush()
        best = None
        for d in range(D):
            r = done[d]
            reach += r["milps"] > 0
            if not r["reached"]:                       # below the published values
                continue
            if best is None or r["vals"] > best:
                best, best_days = r["vals"], [d]
            elif r["vals"] == best:
                best_days.append(d)
        if best is None:
            best = "every day below the published values"
        solver = "highs-B"
    pub_day = prob.days.index(pub["draft_day"])
    return {"case": f"{season}:{mode}:{rule}:{obj}:{slot}", "solver": solver, "published": target,
            "independent": best, "match": best == target, "days": D, "days_solved_as_milp": reach,
            "best_days": [prob.days[d] for d in best_days][:5],
            "published_day_is_a_best_day": pub_day in best_days,
            "seconds": round(time.time() - t0 if D == 1 else sum(r.get("sec", 0) for r in done.values()), 1)}


SAMPLE = [
    # ffc (FFC ADP, final only): standard 2008-09, PPR 2010-17, half-PPR 2018-19
    "2008:final:strict:week17:1", "2009:final:fall1:season:10", "2012:final:strict:weeks15_17:6",
    "2013:final:fall1:week17:3", "2015:final:strict:season:7", "2017:final:fall1:weeks15_17:12",
    "2018:final:strict:week17:9", "2019:final:fall1:season:4",
    # bbm1 (2020): final and fluid
    "2020:final:strict:week17:2", "2020:final:fall1:weeks15_17:11", "2020:final:strict:season:5",
    "2020:fluid:strict:week17:8", "2020:fluid:fall1:weeks15_17:1", "2020:fluid:fall1:season:12",
    # bbm 2021-2025
    "2021:final:fall1:week17:6", "2022:final:strict:weeks15_17:4", "2023:final:fall1:season:9",
    "2024:final:strict:week17:12", "2025:final:fall1:weeks15_17:2", "2025:final:strict:season:4",
    "2021:fluid:strict:weeks15_17:3", "2022:fluid:fall1:week17:10", "2023:fluid:strict:season:2",
    "2024:fluid:fall1:weeks15_17:7", "2025:fluid:strict:week17:5", "2025:fluid:fall1:season:9",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", nargs="*", default=[])
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--solver", default="highs", choices=["cpsat", "highs"])
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "verify_log.jsonl"))
    ap.add_argument("--budget", type=float, default=1e9, help="start no new case after this many seconds")
    ap.add_argument("--stop", type=float, default=0, help="fluid: stop after this many seconds (days done are kept)")
    a = ap.parse_args()
    cases = a.cases + (SAMPLE if a.sample else [])
    done = set()
    if Path(a.out).exists():
        done = {(r["case"], r["solver"]) for r in map(json.loads, Path(a.out).read_text().splitlines()) if r}
    t0 = time.time()
    with open(a.out, "a") as f:
        for c in cases:
            s, mode, rule, obj, slot = c.split(":")
            solver = a.solver if mode == "final" else "highs-B"
            if (c, solver if solver != "highs" else "highs-B") in done:
                continue
            if time.time() - t0 > a.budget:
                print("budget used; stopping", flush=True)
                break
            try:
                r = verify(int(s), mode, rule, obj, int(slot), a.solver,
                           deadline=t0 + a.stop if a.stop else None)
            except TimeoutError as e:                  # saved day by day: the next run goes on
                print(f"{c}: stopped, {e}", flush=True)
                break
            except RuntimeError as e:                  # a time limit: recorded, not a match
                r = {"case": c, "solver": solver if solver != "highs" else "highs-B", "error": str(e)}
            print(json.dumps(r), flush=True)
            f.write(json.dumps(r) + "\n"); f.flush()


if __name__ == "__main__":
    main()
