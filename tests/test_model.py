"""The solver must agree with brute force on small random problems."""
import itertools
import random

import numpy as np
import pytest

from bbteams.config import CORE_SLOTS, FLEX_POS, picks_for_slot
from bbteams.lineup import assign_picks, best_lineup, is_draftable
from bbteams.model import Problem, solve, solve_bigm


def brute_draftable(adps, picks, slack=0.0):
    for perm in itertools.permutations(picks, len(adps)):
        if all(p <= a + slack for a, p in zip(adps, perm)):
            return True
    return False


def brute_lineup(players):
    """Try every assignment of players to slots (points must be >= 0, so filling more never hurts)."""
    slots = [s for s, n in CORE_SLOTS.items() for _ in range(n)] + ["FLEX"]
    best = 0.0
    n = len(players)

    def rec(i, used, total):
        nonlocal best
        if i == n:
            best = max(best, total)
            return
        rec(i + 1, used, total)                 # player sits
        pid, pos, pts = players[i]
        for k, s in enumerate(slots):
            if k not in used and (s == pos or (s == "FLEX" and pos in FLEX_POS)):
                rec(i + 1, used | {k}, total + pts)
    rec(0, frozenset(), 0.0)
    return best


def test_is_draftable_matches_brute_force():
    rng = random.Random(1)
    for _ in range(400):
        picks = sorted(rng.sample(range(1, 60), 5))
        k = rng.randint(1, 5)
        adps = [rng.uniform(0, 70) for _ in range(k)]
        slack = rng.choice([0.0, 12.0])
        assert is_draftable(adps, picks, slack) == brute_draftable(adps, picks, slack)


def test_best_lineup_matches_brute_force():
    rng = random.Random(2)
    for _ in range(150):
        n = rng.randint(1, 9)
        players = [(f"p{i}", rng.choice(["QB", "RB", "WR", "TE"]), round(rng.uniform(0, 30), 2))
                   for i in range(n)]
        assert best_lineup(players)[0] == pytest.approx(brute_lineup(players))


def test_negative_scorer_is_still_started():
    # Underdog fills the QB slot with the only QB even if he scored below zero
    total, chosen = best_lineup([("q", "QB", -1.5), ("r", "RB", 10.0)])
    assert total == pytest.approx(8.5)
    assert ("q", "QB") in chosen


def test_snake_picks():
    assert picks_for_slot(1)[:4] == [1, 24, 25, 48]
    assert picks_for_slot(12)[:4] == [12, 13, 36, 37]
    assert picks_for_slot(1)[-1] == 216 and picks_for_slot(12)[-1] == 205


def random_problem(rng, n, weeks, days):
    pos = [rng.choice(["QB", "RB", "RB", "WR", "WR", "WR", "TE"]) for _ in range(n)]
    pts = {w: np.array([rng.choice([0.0, round(rng.uniform(0, 25), 2)]) for _ in range(n)])
           for w in weeks}
    adp = np.array([[rng.choice([0.0] + [round(rng.uniform(1, 40), 1)] * 6) for _ in range(n)]
                    for _ in range(days)])
    return Problem([f"p{j}" for j in range(n)], pos, pts, adp,
                   [f"d{d}" for d in range(days)])


def brute_best(prob, picks, stages, slack, roster_size):
    n = len(prob.ids)
    best_key, best_set = None, None
    for size in range(roster_size + 1):
        for S in itertools.combinations(range(n), size):
            ok = False
            for d in range(prob.adp.shape[0]):
                a = prob.adp[d, list(S)]
                if (a > 0).all() and is_draftable(a.tolist(), picks, slack):
                    ok = True
                    break
            if not ok:
                continue
            key = tuple(round(sum(best_lineup([(prob.ids[j], prob.pos[j], prob.pts[w][j]) for j in S])[0]
                                  for w in ws), 4) for ws in stages)
            if best_key is None or key > best_key:
                best_key, best_set = key, S
    return best_key, best_set


@pytest.mark.parametrize("seed", range(12))
def test_solver_matches_brute_force(seed):
    rng = random.Random(100 + seed)
    weeks = [1, 2, 3]
    days = 1 if seed % 2 == 0 else 3
    prob = random_problem(rng, n=11, weeks=weeks, days=days)
    picks = sorted(rng.sample(range(1, 40), 4))
    stages = [[3], [1, 2]] if seed % 3 else [[1, 2, 3]]
    slack = 0.0 if seed % 4 < 2 else 12.0
    sol = solve(prob, picks, stages, slack=slack, max_roster=4)
    key, _ = brute_best(prob, picks, stages, slack, 4)
    assert tuple(round(v, 4) for v in sol.stage_values) == pytest.approx(key, abs=1e-3)
    # the solver's roster is legal on the day it chose, and scores what it says
    S = sol.roster
    a = prob.adp[sol.day, S]
    assert (a > 0).all() and is_draftable(a.tolist(), picks, slack)
    got = tuple(sum(best_lineup([(prob.ids[j], prob.pos[j], prob.pts[w][j]) for j in S])[0] for w in ws)
                for ws in stages)
    assert got == pytest.approx(key, abs=1e-3)
    # and the pick assignment is legal pick by pick
    for pick, pid in assign_picks([(prob.ids[j], prob.adp[sol.day, j]) for j in S], picks):
        assert pick <= prob.adp[sol.day, prob.ids.index(pid)] + slack
    # the one-model method (a binary per day) must agree
    if days > 1:
        alt = solve_bigm(prob, picks, stages, slack=slack, max_roster=4)
        assert tuple(alt.stage_values) == pytest.approx(tuple(sol.stage_values), abs=1e-3)


@pytest.mark.parametrize("seed", range(10))
def test_fluid_many_days_matches_brute_force(seed):
    """More days than the block search can settle in one step, with ADP drifting day to day."""
    rng = random.Random(500 + seed)
    n, D = 10, 9
    prob = random_problem(rng, n=n, weeks=[1, 2], days=1)
    base = np.array([rng.uniform(1, 40) for _ in range(n)])
    drift = np.array([rng.uniform(-3, 3) for _ in range(n)])
    adp = np.array([np.maximum(base + drift * d + rng.uniform(-4, 4), 0.5) for d in range(D)])
    adp[rng.randrange(D), rng.randrange(n)] = 0.0          # someone missing from the pool one day
    prob = Problem(prob.ids, prob.pos, prob.pts, adp, [f"d{d}" for d in range(D)])
    picks = sorted(rng.sample(range(1, 40), 4))
    stages = [[2], [1]]
    sol = solve(prob, picks, stages, max_roster=4)
    key, _ = brute_best(prob, picks, stages, 0.0, 4)
    assert tuple(round(v, 4) for v in sol.stage_values) == pytest.approx(key, abs=1e-3)
    a = prob.adp[sol.day, sol.roster]
    assert (a > 0).all() and is_draftable(a.tolist(), picks)


# --- OR review (2026-12-23): negative weekly scores --------------------------------------------

def test_forced_negative_starter_counterexample():
    """Underdog fills a slot even with a negative score, so a QB with a -2 week is worth less than
    the model's 'empty slot' reading of him. One roster spot, two QBs:
        QB a: week 1 -2.0, week 2 20.0  -> 18.0 exactly (the model used to count it as 20.0)
        QB b: week 1  0.0, week 2 19.0  -> 19.0
    The best team is b."""
    prob = Problem(["a", "b"], ["QB", "QB"], {1: np.array([-2.0, 0.0]), 2: np.array([20.0, 19.0])},
                   np.array([[10.0, 10.0]]))
    sol = solve(prob, [1], [[1, 2]], max_roster=1)
    assert sol.stage_values == pytest.approx([19.0])
    assert [prob.ids[j] for j in sol.roster] == ["b"]


def random_problem_neg(rng, n, weeks, days, p_neg=0.25):
    """Like random_problem, with some negative weekly scores (fumbles, interceptions)."""
    pos = [rng.choice(["QB", "RB", "RB", "WR", "WR", "WR", "TE"]) for _ in range(n)]

    def score():
        u = rng.random()
        if u < p_neg:
            return round(rng.uniform(-4, -0.02), 2)
        return 0.0 if u < p_neg + 0.25 else round(rng.uniform(0, 25), 2)
    pts = {w: np.array([score() for _ in range(n)]) for w in weeks}
    adp = np.array([[rng.choice([0.0] + [round(rng.uniform(1, 40), 1)] * 6) for _ in range(n)]
                    for _ in range(days)])
    return Problem([f"p{j}" for j in range(n)], pos, pts, adp, [f"d{d}" for d in range(days)])


@pytest.mark.parametrize("seed", range(16))
def test_negative_scores_match_brute_force(seed):
    """With negative scores the answer must still be Underdog's best team (forced starters)."""
    rng = random.Random(900 + seed)
    days = 1 if seed % 2 == 0 else 3
    prob = random_problem_neg(rng, n=10, weeks=[1, 2, 3], days=days, p_neg=0.35)
    picks = sorted(rng.sample(range(1, 40), 4))
    stages = [[3], [1, 2]] if seed % 3 else [[1, 2, 3]]
    slack = 0.0 if seed % 4 < 2 else 12.0
    key, _ = brute_best(prob, picks, stages, slack, 4)
    sol = solve(prob, picks, stages, slack=slack, max_roster=4)
    assert tuple(sol.stage_values) == pytest.approx(key, abs=1e-3)
    assert sol.certified
    S = sol.roster
    a = prob.adp[sol.day, S]
    assert (a > 0).all() and is_draftable(a.tolist(), picks, slack)
    got = tuple(sum(best_lineup([(prob.ids[j], prob.pos[j], prob.pts[w][j]) for j in S])[0] for w in ws)
                for ws in stages)
    assert got == pytest.approx(key, abs=1e-3)
    # the exact model on its own, and the big-M model with the exact lineups, agree too
    ex = solve(prob, picks, stages, slack=slack, max_roster=4, exact_fill=True)
    assert tuple(ex.stage_values) == pytest.approx(key, abs=1e-3) and ex.method == "exact"
    if days > 1:
        alt = solve_bigm(prob, picks, stages, slack=slack, max_roster=4, exact_fill=True)
        assert tuple(alt.stage_values) == pytest.approx(key, abs=1e-3)


def test_negative_scores_make_the_fast_model_fall_back():
    """Find random cases where the fast model's roster has a forced negative starter: the answer
    must come from the exact model and still match brute force."""
    rng = random.Random(77)
    fell_back = 0
    for _ in range(60):
        prob = random_problem_neg(rng, n=8, weeks=[1, 2], days=1, p_neg=0.5)
        picks = sorted(rng.sample(range(1, 40), 3))
        sol = solve(prob, picks, [[1, 2]], max_roster=3)
        key, _ = brute_best(prob, picks, [[1, 2]], 0.0, 3)
        assert tuple(sol.stage_values) == pytest.approx(key, abs=1e-3)
        fell_back += sol.method == "exact"
    assert fell_back > 0


def test_exact_fill_model_scores_like_underdog():
    """Force a roster into the exact model and compare its value with best_lineup (Underdog's
    rule: every slot that can be filled is filled), negative scores and missing positions included."""
    from bbteams.model import Model
    rng = random.Random(5)
    for _ in range(60):
        prob = random_problem_neg(rng, n=8, weeks=[1, 2], days=1, p_neg=0.4)
        R = sorted(rng.sample(range(8), rng.randint(1, 8)))
        model = Model(prob, list(range(1, 9)), [[1, 2]], max_roster=8, exact_fill=True)
        force = [(R, [-1.0] * len(R), -float(len(R)))]          # every player of R is drafted
        ub = np.zeros(8); ub[R] = 1.0                            # and nobody else
        v, x, st, _ = model.solve_stage(0, [], force, ub)
        want = sum(best_lineup([(prob.ids[j], prob.pos[j], prob.pts[w][j]) for j in R])[0] for w in (1, 2))
        assert st == "optimal" and v == pytest.approx(want, abs=1e-6)


@pytest.mark.parametrize("seed", range(6))
def test_hints_never_change_the_answer(seed):
    rng = random.Random(300 + seed)
    days = 1 if seed % 2 == 0 else 7
    prob = random_problem(rng, n=11, weeks=[1, 2], days=days)
    picks = sorted(rng.sample(range(1, 40), 4))
    stages = [[2], [1]]
    plain = solve(prob, picks, stages, max_roster=4)
    hints = [sorted(rng.sample(range(11), rng.randint(0, 4))) for _ in range(5)] + [plain.roster]
    hinted = solve(prob, picks, stages, max_roster=4, hints=hints)
    assert tuple(hinted.stage_values) == pytest.approx(tuple(plain.stage_values), abs=1e-6)
    key, _ = brute_best(prob, picks, stages, 0.0, 4)
    assert tuple(hinted.stage_values) == pytest.approx(key, abs=1e-3)


@pytest.mark.parametrize("seed", range(8))
def test_fluid_with_and_without_lp_bounds_agree(seed):
    """The new search (LP bounds, smart splits), each change alone, and the published one give
    the same values and match brute force, with ADP drifting over many days."""
    from bbteams.model import solve_fluid
    rng = random.Random(1500 + seed)
    n, D = 10, 12
    prob = random_problem_neg(rng, n=n, weeks=[1, 2, 3], days=1, p_neg=0.1 if seed % 2 else 0.0)
    base = np.array([rng.uniform(1, 40) for _ in range(n)])
    drift = np.array([rng.uniform(-3, 3) for _ in range(n)])
    adp = np.array([np.maximum(base + drift * d + rng.uniform(-4, 4), 0.5) for d in range(D)])
    prob = Problem(prob.ids, prob.pos, prob.pts, adp, [f"d{d}" for d in range(D)])
    picks = sorted(rng.sample(range(1, 40), 4))
    stages = [[3], [1, 2]] if seed % 3 else [[1, 2, 3]]
    key, _ = brute_best(prob, picks, stages, 0.0, 4)
    a = solve(prob, picks, stages, max_roster=4)
    assert tuple(a.stage_values) == pytest.approx(key, abs=1e-3)
    ex = seed % 2 == 1                 # negative scores: call the exact model directly
    for lp, split in ((False, False), (True, False), (False, True), (True, True)):
        b = solve_fluid(prob, picks, stages, max_roster=4, lp_bounds=lp, smart_split=split, exact_fill=ex)
        assert tuple(b.stage_values) == pytest.approx(key, abs=1e-3)


def test_fluid_search_refuses_a_time_limited_block(monkeypatch):
    """A block solved only to a time limit gives no valid bound: the search must stop, not guess."""
    import bbteams.model as M
    real = M._milp

    def limited(c, A, lo, hi, ub, integ, *a, **k):
        status, x, gap = real(c, A, lo, hi, ub, integ, *a, **k)
        if x is not None and np.any(integ):          # MILPs hit the clock; LP bounds are fine
            return "Time limit reached", x, 0.5
        return status, x, gap
    monkeypatch.setattr(M, "_milp", limited)
    rng = random.Random(11)
    prob = random_problem(rng, n=8, weeks=[1], days=3)
    with pytest.raises(RuntimeError, match="optimality"):
        solve(prob, sorted(rng.sample(range(1, 40), 3)), [[1]], max_roster=3)


def test_legal_days_matches_legal_on():
    from bbteams.model import availability, legal_days, legal_on
    rng = np.random.default_rng(3)
    for _ in range(200):
        adp = rng.uniform(0, 60, size=(6, 9)) * (rng.random((6, 9)) > 0.1)
        av = availability(adp, rng.choice([0.0, 12.0]))
        picks = sorted(rng.choice(np.arange(1, 60), 4, replace=False).tolist())
        R = sorted(rng.choice(9, rng.integers(0, 6), replace=False).tolist())
        assert legal_days(av, R, picks).tolist() == [d for d in range(6) if legal_on(av[d], R, picks)]


def test_every_score_is_a_multiple_of_002():
    """The stage locks and the snapping rest on it: any stat line Underdog scores lands on 0.02."""
    import pandas as pd
    from bbteams.config import SCORING
    from bbteams.model import score_grid
    from bbteams.scoring import underdog_points
    rng = np.random.default_rng(0)
    df = pd.DataFrame({c: rng.integers(-20, 450, 2000) for c in SCORING})
    df["special_teams_tds"] = rng.integers(0, 2, 2000)
    df["fumble_recovery_tds"] = rng.integers(0, 2, 2000)
    pts = underdog_points(df)
    assert score_grid({1: pts.to_numpy()}) == 0.02


def test_split_block_cuts_off_the_team():
    """Every part of a split block must make the block's team illegal on the part's best ADP,
    and the parts must cover the block."""
    from bbteams.model import availability, legal_days, legal_on, split_block
    rng = np.random.default_rng(8)
    found = 0
    for _ in range(3000):
        h, n = int(rng.integers(2, 9)), 6
        adp = rng.uniform(1, 40, size=(h, n)) * (rng.random((h, n)) > 0.15)
        av = availability(adp, 0.0)
        picks = sorted(rng.choice(np.arange(1, 40), 4, replace=False).tolist())
        R = sorted(rng.choice(n, int(rng.integers(1, 5)), replace=False).tolist())
        if len(legal_days(av, R, picks)) or not legal_on(av.max(axis=0), R, picks):
            continue
        found += 1
        cuts = split_block(av, R, picks)
        edges = [0] + cuts + [h]
        assert all(a < b for a, b in zip(edges, edges[1:]))
        for a, b in zip(edges, edges[1:]):
            assert not legal_on(av[a:b].max(axis=0), R, picks)
    assert found > 50
