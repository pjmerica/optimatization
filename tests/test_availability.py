"""Empirical availability: survival curves, alpha cutoffs, and the roster-luck simulation."""
import itertools
import random

import numpy as np
import pandas as pd
import pytest

from bbteams import availability as av
from bbteams.lineup import is_draftable


def _counts(rows):
    return pd.DataFrame(rows, columns=["date", "key", "pick", "n"])


def test_survival_counts_each_pick_number_by_its_own_drafts():
    # day 1: 4 drafts reach pick 1, but only 2 of them reach pick 2 that day (slow drafts);
    # the other 2 make pick 2 on day 2
    rows = [("d1", "A", 1, 3), ("d1", "B", 1, 1), ("d1", "B", 2, 1), ("d1", "C", 2, 1),
            ("d2", "C", 2, 2)]
    keys, share, S = av.survival(_counts(rows))
    i = {k: n for n, k in enumerate(keys)}
    assert share[i["A"], 1] == pytest.approx(0.75)
    assert share[i["C"], 2] == pytest.approx(0.75)          # 3 of the 4 picks numbered 2
    assert S[i["A"], 1] == 1.0 and S[i["A"], 2] == pytest.approx(0.25)
    assert S[i["B"], 3] == pytest.approx(1 - 0.25 - 0.25)
    assert av.is_monotone(S)


def test_undrafted_player_is_available_everywhere():
    rows = [("d", "A", 1, 5), ("d", "Z", 216, 1)]
    keys, share, S = av.survival(_counts(rows))
    z = keys.index("Z")
    assert np.all(S[z, 1:217] == 1.0) and S[z, 217] == 0.0
    assert av.cutoff(S, 0.99)[z] == 216


def test_cutoff_is_last_pick_meeting_alpha_and_hall_condition_holds():
    rng = random.Random(3)
    for _ in range(200):
        # random monotone survival curves for 6 players over 30 picks (embedded in 216)
        S = np.ones((6, av.PICKS + 2))
        for j in range(6):
            drops = sorted(rng.uniform(0, 1) for _ in range(30))[::-1]
            S[j, 2:32] = drops
            S[j, 32:] = drops[-1]
        alpha = rng.choice([0.5, 0.8])
        q = av.cutoff(S, alpha)
        for j in range(6):
            ok = [p for p in range(1, 217) if S[j, p] >= alpha]
            assert ok == list(range(1, int(q[j]) + 1))
        # a roster is draftable pick by pick (S >= alpha at its pick) iff the cutoff check passes
        picks = sorted(rng.sample(range(1, 31), 3))
        roster = rng.sample(range(6), 3)
        brute = any(all(S[j, p] >= alpha for j, p in zip(roster, perm))
                    for perm in itertools.permutations(picks))
        assert brute == is_draftable([q[j] for j in roster], picks, 0.0)


def _exact_success(h, targets, urgency, ours):
    """Exact P(all targets drafted) under the simulation's draft model, by enumeration."""
    n, K = h.shape[0], h.shape[1]

    def rec(k, avail, left):
        if not left:
            return 1.0
        if k >= K:
            return 0.0
        if ours[k]:
            t = min(left, key=lambda x: urgency[targets.index(x)])
            return rec(k + 1, avail - {t}, left - {t})
        w = {j: h[j, k] + av.EPS for j in avail}
        tot = sum(w.values())
        out = 0.0
        for j, v in w.items():
            if j in left:
                continue                         # a target taken by someone else: failure
            out += v / tot * rec(k + 1, avail - {j}, left)
        return out
    return rec(1, frozenset(range(n)), frozenset(targets))


def test_roster_simulation_matches_exact_enumeration():
    rng = np.random.default_rng(5)
    n, K = 6, 7                        # picks 1..6
    h = rng.uniform(0.05, 1.0, size=(n, K))
    h[:, 0] = 0
    targets = [1, 4]
    urgency = np.array([2.0, 5.0])
    ours = np.zeros(K, dtype=bool)
    ours[[2, 5]] = True
    exact = _exact_success(h, targets, urgency, ours)
    run, _ = av._kernels()
    lw = run(h, np.array(targets, dtype=np.int64), urgency, ours, 20000, 11, av.EPS)
    w = np.exp(lw)
    est, se = w.mean(), w.std() / np.sqrt(len(w))
    assert abs(est - exact) < 4 * se + 1e-9
    assert 0 < exact < 1


def test_best_assignment_beats_or_ties_adp_order():
    S = np.ones((2, av.PICKS + 2))
    S[0, 1:] = np.linspace(1, 0.1, av.PICKS + 1)
    S[1, 1:] = np.linspace(1, 0.6, av.PICKS + 1)
    picks = [10, 100]
    where, logp = av.best_assignment(S, picks)
    adp_order = np.log10(S[0, 10]) + np.log10(S[1, 100])
    assert logp >= adp_order - 1e-12


@pytest.mark.parametrize("seed", range(6))
def test_chance_constrained_model_matches_brute_force(seed):
    from bbteams.chance import solve_chance
    from bbteams.lineup import best_lineup
    from bbteams.model import Problem
    rng = random.Random(40 + seed)
    n, weeks = 8, [1, 2]
    pos = [rng.choice(["QB", "RB", "WR", "WR", "TE"]) for _ in range(n)]
    pts = {w: np.array([round(rng.uniform(0, 25), 2) for _ in range(n)]) for w in weeks}
    adp = np.array([[rng.choice([0.0, 10.0, 10.0, 10.0]) for _ in range(n)]])    # 0 = not in the pool
    prob = Problem([f"p{j}" for j in range(n)], pos, pts, adp)
    S = np.ones((n, av.PICKS + 2))
    for j in range(n):
        S[j, 2:] = np.minimum.accumulate([rng.choice([1.0, 0.9, 0.6, 0.3, 0.05, 0.0]) for _ in range(av.PICKS)])
    picks = sorted(rng.sample(range(1, 20), 4))
    tau = rng.choice([None, -3.0, -1.0, np.log10(0.5)])
    out = solve_chance(prob, picks, weeks, S, tau)

    def value(R):
        return sum(best_lineup([(j, pos[j], float(pts[w][j])) for j in R])[0] for w in weeks)
    best = 0.0
    pool = [j for j in range(n) if adp[0, j] > 0]
    for size in range(1, len(picks) + 1):
        for R in itertools.combinations(pool, size):
            for P in itertools.permutations(picks, size):
                s = [S[j, p] for j, p in zip(R, P)]
                if min(s) < 1e-4 or (tau is not None and np.log10(s).sum() < tau - 1e-9):
                    continue
                best = max(best, value(R))
                break
    if out is None:
        assert best == 0.0
        return
    v, R, plan, logp, _ = out
    assert v == pytest.approx(best, abs=1e-6)
    assert value(R) == pytest.approx(v, abs=1e-6)
    assert sorted(plan) == sorted(R) and len(set(plan.values())) == len(R)
    if tau is not None:
        assert logp >= tau - 1e-9
    assert logp == pytest.approx(sum(np.log10(S[j, p]) for j, p in plan.items()))
