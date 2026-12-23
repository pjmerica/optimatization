# Operations-research review of the solver (2026-12-23)

Branch `agent/or-solver`. Scope: `bbteams/model.py` (the MILP and the fluid-ADP search),
`bbteams/lineup.py` (the plain re-check), `scripts/run.py` (solver side), `tests/test_model.py`.
Everything measured here was run one job at a time on the owner's PC while two other agents shared
it, so wall times carry noise of roughly +-30%; every before/after pair below was measured in the
same job, back to back.

## Bottom line

- **No published answer is wrong.** All 1,728 result files say "optimal" with a zero MIP gap, and
  in every one the plain re-check scores the team exactly as the solver did. Together with the
  argument in finding 1, that proves every published stage value optimal under Underdog's lineup
  rule, including the cases the independent re-solve did not cover.
- **One real modelling gap, latent** (finding 1): negative weekly scores. The model leaves a slot
  empty rather than start a negative score; Underdog starts him. On some inputs the model returns a
  team that is not the best (a 2-player counterexample is now a test). It never bit in the
  published runs. Fixed: every answer is now certified, and a case that fails the certificate is
  solved again with an exact model.
- **Two robustness gaps** (findings 2 and 3), neither of which changed a published answer:
  the fluid search compared raw floating-point bounds from different solves, and a `--time-limit`
  run could return a non-optimal fluid answer without saying so.
- **Independent re-solve:** SEE SECTION 2.
- **Speed:** SEE SECTION 3.

## 1. Correctness audit, claim by claim

### 1.1 Draft legality by Hall's condition - holds, exactly

Claim: picks p1 < ... < p18 can take a roster iff for every i at most i-1 rostered players have
ADP + slack < p_i.

Each player's usable picks are {p : p <= ADP + slack}, a prefix of the pick list (an earlier pick
is always allowed: you may reach). A family of prefixes is nested, and for nested sets Hall's
condition reduces to the prefix counts: the players whose sets fit inside the first i-1 picks are
exactly those with ADP + slack < p_i. So the rows are necessary and sufficient. Points checked:

- Snake order does not matter: only the sorted set of a slot's picks enters.
- The +12 slack shifts every player's availability by the same amount; nothing else changes.
- Ties at equal ADP do not matter: availability is per player, and the rule is "p <= ADP + slack"
  (a player whose ADP equals the pick is available, `avail < p` counts him only from the next pick).
- Fractional ADPs, the 216 cap (pick 216 <= 216 is allowed) and the FFC "undrafted" players
  (ADP 999: never in a row) are all handled.
- With players sorted by availability the rows have consecutive ones (an interval matrix, totally
  unimodular), so the draft part on its own has an integral LP. Consequence: no valid inequality
  can tighten the draft side; the LP gap (0.2-0.4% on full-season targets, 0 on week 17 in the
  cases measured) comes only from the lineups.

Tests: `is_draftable` against brute force (existing); `legal_days` (new, vectorised over days)
against `legal_on`.

### 1.2 Continuous lineup variables - holds, but answers a slightly different question

Claim: core/flex can be continuous because each week's lineup is an assignment problem.

For a fixed 0/1 roster, a week's lineup LP has one variable per (player, slot type) and two
constraint families: "player j fills at most x_j slots" and "slot type s takes at most cap_s
players". Every variable sits in exactly one row of each family: the incidence matrix of a
bipartite graph, totally unimodular, so the LP optimum is reached at a 0/1 lineup. FLEX is just a
fourth slot type, so it changes nothing. Leaving out players with zero or negative points also
changes nothing for the LP itself.

But that LP lets a slot stay empty, while Underdog fills every slot it can, negative scores
included (`lineup.best_lineup`, and `test_negative_scorer_is_still_started`). So for a given team
the model's score is >= Underdog's, and the optimiser can prefer a team whose real score is lower.
See finding 1.

### 1.3 Lexicographic stages with LOCK_TOL = 0.005 - holds

Every scoring stat is a whole number (yards, catches, touchdowns, fumbles), and every multiplier is
a multiple of 0.02: 0.04 per passing yard, 0.1 per rushing/receiving yard, 0.5 per catch, 4, 6,
-1, -2, 2. So every weekly score and every sum of them is a multiple of 0.02. Checked:

- in the data: all 18 seasons' weekly points, overrides included (the 2022 Bills-Bengals numbers
  6.28, 2.72, ... are on the grid), are within 2.3e-13 of the 0.02 grid (`reviews/or/scan.py`);
- for any stat line: a new test pushes 2,000 random stat lines through `scoring.underdog_points`.

A stage held at (best - 0.005) therefore admits only teams at the best value. The stage weeks are
disjoint (17 | 15-16 | 1-14), so the lock on one stage never interferes with the lineups of
another. Hardening added anyway: the grid is now detected per model (0.02, 0.01 for test data, or
none with 1e-6 tolerances), each stage value is re-scored from the team and snapped to the grid,
and the lock is grid/4.

### 1.4 Fluid best-first block search - bounds, termination and exactness hold

- Bound: a block uses each player's best availability over its days. Availability only loosens
  Hall's rows, so any team legal on one day of the block is legal on the block vector: the block
  optimum is an upper bound for every day in it. After stages 1..k of a block are solved, the key
  (v1..vk, +inf, ...) is still a lexicographic upper bound for every real team in the block.
- Exactness: a popped block is the best open bound; if its team is legal on a real day and all
  stages are solved, nothing open can beat it.
- Termination: a block is refined at most once per stage and split only when its team is not
  legal on any of its days; one-day blocks are always legal (else it raises). Finite.
- Solver tolerances: scipy's HiGHS ran with mip_rel_gap 1e-9 (about 3e-6 points on a 3,000-point
  season) and the default absolute gap 1e-6, both far below half the 0.02 grid.

Two gaps, fixed (findings 2 and 3).

### 1.5 Status, time limits and the recorded gaps - clean

`reviews/or/scan.py` over all 1,728 result files: 0 non-optimal statuses, 0 nonzero MIP gaps,
0 cases where the plain re-check differs from the solver value, 0 open picks. Slowest case 208.9 s
(2025 fluid strict, full season, slot 4).

## Findings, by severity

### Finding 1 (medium; latent, no published answer affected): negative scores

(See 1.2.) Counterexample, now `test_forced_negative_starter_counterexample`: one roster spot, QB a
scores -2 then 20, QB b scores 0 then 19. The model counted a as 20 (week-1 slot empty) and picked
him; Underdog scores him 18, so b (19) is the right answer. The published solver returned a.

Why no published answer is affected: the fast model is a relaxation of Underdog's rule (for every
team, model score >= Underdog score). If the model's best team T scores the same under both rules,
then for any team U: Underdog(U) <= model(U) <= model(T) = Underdog(T). The same argument holds
stage by stage for the lexicographic targets. In all 1,728 results the re-check equals the solver
value in every stage, so every published answer is optimal under Underdog's rule. (The published
`run.py` only asserted "re-check <= solver", which would have let a wrong answer through.)

Fix: `solve` now certifies every answer that way (`Solution.certified`, written to the JSON as
`certified`). If the certificate fails, the case is solved again with `exact_fill=True`: lineup
variables for negative scores too, zero scorers pooled per position and week, and the number of
starters per position forced to min(slots, players of that position), FLEX to min(1, spare
RB/WR/TE) (a binary or an integer per position, linearised exactly). Tests: the counterexample,
16 random brute-force cases with negative scores (final and 3-day fluid, both rules), the exact
model against `best_lineup` on 60 forced rosters, the big-M model with the exact lineups, and a
search that finds random cases where the fast model must fall back (it does, and the answers
still match brute force).

Limit left: `build.load_problem` drops players who score no positive points in any week. Under
Underdog's rule such a player could only matter as a zero-point filler that keeps a negative score
out of the lineup; the certificate above covers this for the published answers (a dropped player
adds nothing to the fast model), so it can only matter for a case that falls back to the exact
model. Not changed (build.py is not mine).

### Finding 2 (low; latent): float ties in the fluid search

The heap compared raw stage values from different MILP solves. Two blocks whose true bounds are
equal in stage 1 but differ in stage 2 could be ordered by 1e-9 noise in stage 1, and the search
could return the block with the worse stage 2. Fixed: every stage value is re-scored from its team
and snapped to the 0.02 grid before it is compared or locked.

### Finding 3 (low; latent): time limits in the fluid search

With `--time-limit`, a block stopped by the clock returned its best team so far as if it were the
block's bound, so the search could return a non-optimal answer labelled "optimal". Fixed: the
fluid search now stops with an error if any block is not solved to optimality (test
`test_fluid_search_refuses_a_time_limited_block`); a final-ADP case keeps its status, is marked
`certified: false`, and `run.py` prints a warning. No published case used a time limit.
