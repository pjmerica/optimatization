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
