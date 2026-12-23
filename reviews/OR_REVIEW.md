# Operations-research review of the solver (2026-12-23)

Branch `agent/or-solver`. Scope: `bbteams/model.py` (the MILP and the fluid-ADP search),
`bbteams/lineup.py` (the plain re-check), `scripts/run.py` (solver side), `tests/test_model.py`.
Everything measured here was run one job at a time on the owner's PC while two other agents shared
it, so wall times carry noise of roughly +-30% (and more late in the day, when another project's
job ran outside the shared lock: the test suite then took 73 s instead of 12 s). Before/after
pairs were measured in the same job, back to back, except where the table says otherwise.
Scripts and their outputs: `reviews/or/` (`*.log` files are git-ignored; the results they hold
are in `bench_results.csv`, `verify_log.jsonl`, `ties_results.jsonl`, `rerun_results.jsonl`).

## Bottom line

- **No published answer is wrong.** All 1,728 result files say "optimal" with a zero MIP gap, and
  in every one the plain re-check scores the team exactly as the solver did. With the argument in
  finding 1, that proves every published stage value optimal under Underdog's lineup rule, also
  for the cases the independent re-solve did not cover.
- **Independent re-solve: 27 of 27 cases match exactly** (a 26-case stratified sample plus one
  timing case; section 2): a different formulation, a different HiGHS (1.13 instead of scipy's 1.8), integer arithmetic,
  every fluid case solved day by day with no block search.
- **One real modelling gap, latent** (finding 1): negative weekly scores. The model leaves a slot
  empty rather than start a negative score; Underdog starts him. On some inputs the model returns a
  team that is not the best (a 2-player counterexample is now a test, and it failed on the
  published code). It never bit in the published runs. Fixed: every answer is now certified, and a
  case that fails the certificate is solved again with an exact model.
- **Two robustness gaps** (findings 2 and 3), neither of which changed a published answer: the
  fluid search compared raw floating-point bounds from different solves, and a `--time-limit` run
  could return a non-optimal fluid answer labelled optimal.
- **Speed:** final-ADP cases were already fast (median 1.2 s) and stay as they are: the root LP is
  within 0.2-0.4% of the answer and HiGHS spends its time on root cuts, not branching; nothing I
  tried (a newer HiGHS, objective cutoffs, MIP starts, dominance, gap tricks) helped. The fluid
  search is now **about 2x faster on its slow cases**: 8 full-season fluid cases took 813 s and
  146 MILPs with the published code, 385 s and 70 MILPs with the new one (2025 fluid strict season
  slot 4: 254 s -> 101 s, 25 -> 11 MILPs). It bounds each block by its LP first, keeps an
  incumbent and cuts a block where its team stops being legal. Week-17 targets stay at 1-4 s.
- **Published answers unchanged:** the new code, run on 39 cases (21 final, 18 fluid: the
  26-case sample plus 13 timing cases; 62 runs counting the search variants), gives the published
  stage values in every run, and the published team in every case but one exact tie (next point).
- **Ties:** the stage values are unique by construction, the team and the draft day are not
  always. In one sampled case (2025 fluid fall1 season slot 9) two different teams have the same
  score, and the published code itself, run today, returns a different team and day than the
  published file. `run.py` now offers a case's earlier answer to the search first and keeps its
  day when the team is unchanged, so a re-run reproduces the published team and day: checked on
  the 4 cases where they had moved (finding 4).
- **Nothing needs a re-run.** A re-run of the fluid cases is optional (about half the time on the
  slow ones). Section 6.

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
  can tighten the draft side; the LP gap (0.17-0.39% on full-season targets, 0 on week 17 and
  weeks 15-17 in the cases measured) comes only from the lineups.

The independent re-solve (section 2) does not use Hall's condition at all (it assigns players to
picks explicitly) and agrees on every sampled case.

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
another. Hardening added anyway: the grid is now detected per model (0.02; 0.01 for the random
test data; none, with 1e-6 tolerances, for anything else), each stage value is re-scored from the
team and snapped to the grid, and the lock is grid/4.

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

Two gaps, fixed (findings 2 and 3). The same arguments cover the new search (section 3): an LP
bound of a block is a relaxation of the block's MILP, so it is a valid upper bound too; it is
rounded up by 1e-6 relative before it is floored to the 0.02 grid.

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
out of the lineup. The certificate covers this for every certified answer (dropping him changes
no fast-model score, and the fast model is still a relaxation of Underdog's rule over the full
player pool), so it can only matter for a case that falls back to the exact model, which no
published case does. Not changed (`build.py` is not mine).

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

### Finding 4 (informational): the team and the draft day at exact ties are not reproducible

The objectives fix the stage values, not the team: when two teams (or two days) tie in every
stage, which one is reported depends on HiGHS's path through the search. Run today, the published
code returns the published values on every case I timed, but not always the published team or day:
2025 fluid fall1 season slot 9 (a different team, same score; day 2025-05-12 vs published
2025-07-18), 2025 fluid strict season slot 4 (same team, day 05-29 vs 05-31), 2025 fluid strict
season slot 2 (same team, day 05-25 vs 06-09). The published code's own choice is therefore not a
stable rule. Changed:

- the search reports the latest day on which its team is legal (the day closest to final ADP);
- `run.py` offers the case's earlier answer (from `--out`, then `results/`) to the search before
  any other team, and an earlier team is kept among exact ties; when the team is the earlier one
  and still legal on the earlier day, that day is reported (`keep_day`). `--no-hints` turns both
  off.

`reviews/or/rerun_check.py` (`rerun_results.jsonl`) runs `run.py`'s own `run_case` on the four
cases whose team or day had moved, with and without earlier results:

| Case | With earlier results (default) | Without (`--no-hints`) |
|---|---|---|
| 2025 fluid fall1 season slot 9 | published team, published day 2025-07-18 | other team (same 2889.18), day 2025-05-31 |
| 2020 fluid strict week 17 slot 8 | published team and day 2020-07-21 | published team, day 2020-08-10 |
| 2021 fluid strict weeks 15-17 slot 3 | published team and day 2021-08-22 | published team, day 2021-09-03 |
| 2025 fluid strict season slot 4 | published team and day 2025-05-31 | published team and day |

Stage values equal the published ones in all eight runs. A tie rule that makes the team unique
from scratch is an open question for the owner (section 7).

## 2. Independent verification

`reviews/or/verify.py`, log `reviews/or/verify_log.jsonl`. Formulation B shares only the input
data with `bbteams/model.py`:

- draft legality by an explicit assignment of players to picks (a[j,i] = 1 only where
  pick_i <= ADP_j + slack, at most one player per pick and one pick per player); no Hall rows;
- one 0/1 lineup variable per rostered player, week and slot, for every player including zero and
  negative scores, under Underdog's rule (starters at each position = min(slots, players of that
  position), FLEX = min(1, spare RB/WR/TE)), so it checks the certificate argument too;
- integer objective (points x 50; the script asserts every score is on the 0.02 grid);
- HiGHS 1.13 through `highspy` (the published solver is HiGHS 1.8 inside scipy), every variable
  integer, feasibility tolerances 1e-9; lexicographic stages fixed at their exact integer optimum;
- fluid cases: every draft day solved on its own, no block search. Each stage of each day is first
  bounded by its LP relaxation; a day that falls below the published values at any stage is
  dropped, a day that matched or beat them would be solved out. A match therefore means: no day
  beats the published values, and some day reaches them. For the last case below, a day's MILP
  also stops as soon as HiGHS's dual bound (an upper bound) is below the published value; the
  bound is saved with the day (`reviews/or/verify_days/`).

Sample: 26 cases stratified by data source, mode, rule and target, plus one timing case.

| Stratum | Cases | Match |
|---|---|---|
| ffc 2008-2019, final | 8 (2008, 2009, 2012, 2013, 2015, 2017, 2018, 2019; both rules; all three targets) | 8 |
| bbm1 2020, final | 3 | 3 |
| bbm1 2020, fluid (56 days) | 3 | 3 |
| bbm 2021-2025, final | 7 (incl. the timing case 2021 final strict week 17 slot 1) | 7 |
| bbm 2021-2025, fluid (128-131 days) | 6 | 6 |
| **Total** | **27** | **27** |

The sample covers every season group, both modes, both rules and all three targets (week 17,
weeks 15-17, full season), and slots 1-12. In every fluid case the published draft day is one of
the days that reach the best values. Times: final 2-31 s per case; fluid 8-444 s per case (a
week-17 target needs a MILP on 26-56 days because many days share the best week-17 team), except 2025 fluid fall1 season slot 9: 983 s over four
jobs, 34 of its 130 days needed a MILP, and 23 days reach exactly the published 2889.18 (that is
the tie case; the published day 2025-07-18 is one of them), none more.

CP-SAT (OR-Tools 9.15, one worker) was tried first on the same formulation for final ADP. It did
not finish the first week-17 case in 8 minutes (HiGHS 1.13: 7.9 s), so it was dropped; the code is
kept (`--solver cpsat`).

Two faults in my own verifier were found and fixed on the way (neither touches the solver): HiGHS
counts its time limit over the life of a model, so a long case hit "time limit" on an LP after 600
s in total; and a HiGHS interrupt flag stays set into the next solve unless it is cleared. Days
recorded before the second fix were checked: each drop was proved by a bound below the published
value.

Not verified independently: the other 1,701 cases. They are covered by the certificate argument
(finding 1) and the scan in 1.5, which together prove optimality given that HiGHS's "optimal" is
right; the re-solve is the check on that last assumption.

## 3. Strength and speed

### What the time goes into

- Root LP gap (LP relaxation vs answer): full-season targets 0.17-0.39% (2010 fall1 s2 0.39%,
  2016 strict s10 0.38%, 2025 strict s4 0.35%, 2009 strict s10 0.31%, 2025 fall1 s9 0.24%,
  2021 strict s1 0.17%, 2020 strict s3 0.00%); week 17 and weeks 15-17 0.00%.
- HiGHS log of the slowest final case (2016 strict season slot 10): about 10 s in root cuts and
  heuristics, a restart after 88.5% of the integer columns are fixed, then 3 nodes. Branching is
  not the problem; the root is.

### Tried and rejected (measured)

| Idea | Measurement | Verdict |
|---|---|---|
| HiGHS 1.13 (`highspy`) instead of scipy's 1.8 | 2010 fall1 season s2: 8.9 s vs 7.9 s; 15 fluid blocks of 2021 strict season s1: 27.2 s vs 35.0 s | no gain |
| objective cutoff row (stage >= incumbent) in each block | same 15 blocks: 27.2 -> 36.9 s (scipy), 35.0 -> 56.1 s (highspy); blocks far below the answer 2.4 -> 0.2 s, blocks near it 3.1 -> 6.4-21.9 s | slower overall |
| MIP start with a known good team | 15 blocks: 56.1 -> 54.2 s; 2016 s10 with its optimal team: ~10 s -> 4.6-9 s (noisy) | no gain without a known answer |
| HiGHS `objective_bound` as a cutoff | returned "optimal" above the bound | does not work as a cutoff |
| same-position dominance (drop a player when 1/3/4/2 players of his position, QB/RB/WR/TE, i.e. as many as the slots he could fill, are available at least as late and score at least as much every week) | keeps 315-361 of 339-505 players; 2010 s2 7.9 -> 14.4 s | slower |
| absolute gap 0.019 (the 0.02 lattice) | no change in time | no gain |
| highspy with all of the above in the fluid search | 2025 strict season s4: published code 131 s, highspy version 218 s (194 s with hints) | reverted |

The draft side is an interval matrix (section 1.1), so no valid inequality can help there; the
lineup side is a transportation problem per week, also integral for a fixed team. The 0.2-0.4%
gap comes from fractional teams, and HiGHS's own cuts close it in seconds. I found no inequality
that beats them.

### What changed in the fluid search (kept)

1. **LP bound first.** A block is first bounded by the LP relaxation of its next stage (a fraction
   of a MILP's time) and solved as a MILP only when that bound is the best open one. Blocks whose
   LP bound is below the answer are never solved as MILPs. When a block's stage-1 LP bound turned
   out exact, its parts skip the LP step (week-17 targets have no LP gap).
2. **Incumbent.** Every team found that is legal on some real day becomes the incumbent if it is
   better; a block whose bound cannot beat the incumbent is dropped, and the search stops when the
   best open bound is no better than it. Optional hints (rosters of related cases) seed it.
3. **Smart split.** The published search halved a block whose team was illegal on all its days, so
   one half often returned the same illegal team. Now the block is cut where the team is illegal
   in every part (two parts if a cut near the middle does it, else a left-to-right greedy
   partition), so no part can return it again. Tested on 3,000 random blocks.

All exact: each step only removes blocks that provably cannot beat what is kept.

### Before / after

Published code (`reviews/or/model_v0.py`, a copy of the published `model.py`) against the new code
(`reviews/or/bench.py`, `bench_results.csv`). Seconds / MILPs solved. Every run gives the
published stage values.

| Fluid case | Published code | New (kept) | New + hints | Team |
|---|---|---|---|---|
| 2025 strict season slot 4 | 254.2 s / 25 | 101.0 s / 11 * | 139.3 s / 11 ** | published |
| 2025 fall1 season slot 9 | 157.5 s / 25 | 77.4 s / 11 | 133.1 s / 11 ** | tie: other team without hints, published with |
| 2024 strict season slot 2 | 126.2 s / 19 | 68.1 s / 9 | 50.9 s / 9 | published |
| 2025 strict season slot 2 | 89.9 s / 17 | 41.2 s / 9 | | published |
| 2023 fall1 season slot 2 | 74.7 s / 21 | 34.6 s / 8 | 20.2 s / 8 | published |
| 2021 strict season slot 1 | 63.9 s / 15 | 34.8 s / 9 * | | published |
| 2021 fall1 season slot 11 | 41.1 s / 15 | 22.8 s / 8 | 18.7 s / 8 | published |
| 2020 strict season slot 7 | 5.5 s / 9 | 5.3 s / 5 | 6.0 s / 5 | published |
| **8 full-season cases** | **813.0 s / 146** | **385.2 s / 70** | | |
| 2021 strict week 17 slot 1 | 2.5 s / 18 | 3.7 s / 18 * | | published |
| 2023 fall1 weeks 15-17 slot 6 | 2.5 s / 12 | 1.1 s / 6 * | | published |
| 2025 strict week 17 slot 5 | 3.3 s / 6 | 3.0 s / 6 * | | published |
| 2022 fall1 week 17 slot 10 | 1.4 s / 16 | 2.1 s / 12 * | | published |

\* published code and new code timed in different jobs on the same day (the other rows: same
job, back to back). ** from `rerun_check.py` (`run.py`'s own path, with hints = this case's own
earlier answer offered first), late in the day on a loaded machine: without hints the same run
took 104.8 s (2025 s4) and 135.0 s (2025 fall1 s9), so the hints row is not faster there.

Earlier steps, same job as the published code: LP bounds with plain halving gave 2021 strict
season slot 1 45.2 s / 12 MILPs (33.8 s with hints) and 2025 strict season slot 4 179.9 s / 18
(189.1 s with hints); the smart split then brought them to the numbers above.

Hints save MILPs only when a related team is already optimal and the search would otherwise
reach it late; in these cases the MILP count never changed, and the time differences are within
noise. They are kept for the tie behaviour (finding 4), not for speed.

Final-ADP cases run the same code path as before plus the certificate (a lineup re-check, a few
milliseconds): 2016 strict season slot 10 10.4 s vs 9.1 s, 2010 fall1 season slot 2 19.8 s vs
24.6 s, 2021 strict week 17 slot 1 0.9 s vs 1.0 s, 2023 strict weeks 15-17 slot 3 0.6 s vs 0.5 s
(noise; the published "1 MILP" counts a case, the new count is one per stage). On the 14 sampled
final cases the new code took 0.2-5.6 s each.

Expected effect on a full fluid re-run: the published run took 4,895 s for the 144 full-season
fluid cases (median 23 s) and 921 s for the 288 week-17 and weeks 15-17 cases. At the measured
ratio (0.47 on full-season cases, about 1.0 on the others) a re-run would take about
2,300 + 900 s, roughly 55 minutes on one worker instead of 97. This is an extrapolation from 8
cases, not a measurement.

## 4. Uniqueness, ties and sensitivity

`reviews/or/ties.py` on four final cases (strict week 17 slot 1 of 2021, fall1 week 17 slot 7 of
2015, strict week 17 slot 12 of 2024, strict weeks 15-17 slot 3 of 2023):

- every one of the 18 players starts in at least one week (no pure bench player that another
  available player could replace for free);
- the runner-up team with a different set of starters (a no-good cut on the starters) is behind:
  2021: tied in stages 1-2, 1.10 points behind in stage 3; 2015: 0.98 behind in stage 2; 2024:
  0.40 behind in stage 2; 2023: 0.20 behind in stage 1. So in these four the team is unique, but
  only by a point or less;
- week-17 price of each starter (stage-1 loss if he alone is taken away): all 8 week-17 starters
  matter in each case; the most valuable costs 28.4 (2021), 8.3 (2015), 9.2 (2024) points.

The lexicographic tie-breakers (weeks 15-16, then 1-14) settle most week-17 ties, but a full-season
target has one stage, and in fluid ADP the same team is usually legal on a run of consecutive days
(the re-solve lists 5 or more best days in several cases). So the reported day is a choice among
equals, and occasionally the team is too (2025 fluid fall1 season slot 9). `run.py` now keeps the
earlier team and day on a re-run (finding 4), which makes re-runs stable but leaves the first
choice to the solver. A tie rule that decides from scratch would need an extra stage (for
example: among tied teams, the lowest total ADP, i.e. the most "reachable" team, and the latest
legal day); that would change some published teams and days, so it is the owner's call.

Sensitivity in the fluid search: the LP bound of a block is 0.2-0.4% above its answer on
full-season targets, so many days stay "open" until solved; on week-17 targets the LP bound is
exact and the work is in telling apart days that share the best week-17 team (stages 2-3).

## 5. Changes (branch `agent/or-solver`)

Commits (plain messages): 6add0f0 (certificate, exact fallback, grid, LP-bounded fluid search,
run.py options, tests), bf7d044 (smart split, fluid tests per search option, verifier), 893d20a
(verification of 25 sample cases, sample benchmark, review draft), 9f6eac6 (run.py keeps the
earlier team and day at ties, `tests/test_run.py`, resumable verifier, before/after on four more
cases), 7e5dad5 (the last sample case verified, this document) and one commit fixing this list.

- `bbteams/model.py`: certification and the exact (forced-fill) lineup model as a fallback; the
  0.02 grid detected per model, stage values re-scored and snapped, locks at grid/4; LP-bounded
  best-first fluid search with an incumbent, optional hints and the smart split; the fluid search
  refuses a non-optimal block; `legal_days` (vectorised), `split_block`, `roster_values`;
  `Solution` has `certified` and `method`; `nodes` counts MILPs.
- `scripts/run.py`: `--out` (results folder, for test runs), `--no-hints`; fluid cases start from
  the case's own earlier answer, then related rosters already solved; the earlier day is kept
  when the team is unchanged and still legal that day (`previous`, `hint_rosters`, `keep_day`);
  the JSON gets `certified`, `lineup_model` ("fast" or "exact") and `milps`; a certified answer
  must re-check exactly (the old check allowed re-check < solver); a warning for an uncertified
  answer. The public interface is unchanged apart from the two new flags.
- `tests/test_model.py` and the new `tests/test_run.py`: the whole suite is 73 tests, all passing
  through the shared lock (`heavy.py py -m pytest -q tests/`, last run on the final code). New:
  the counterexample, negative-score brute force, exact lineup model vs `best_lineup`, fallback
  search, hints, each fluid search option vs brute force, the time-limit refusal, `legal_days`,
  the score grid, `split_block`, hint order and the kept day.
- `reviews/or/`: the scan, profiling, benchmark, verification, tie and re-run scripts and their
  results.

Not touched: `bbteams/lineup.py` (it is the independent re-check and it is right), README,
CHANGELOG, `docs/`, `scripts/site.py`, `bbteams/build.py`. The result files get three new fields;
nothing that reads them needs to change (they are extra keys).

## 6. Re-runs

- **Needed: none.** Every published stage value is proven optimal (finding 1, section 2).
- **Optional: the 432 fluid cases with the new code** (`py scripts/run.py --modes fluid --redo`;
  the published run took 5,816 s, 4,895 s of it full-season targets; estimated about 55 minutes
  on one worker now, section 3). Stage values will not change. With the default (earlier results
  used), the published team and day are kept wherever they are still optimal, as on the 4 cases
  checked; with `--no-hints` the day becomes the latest legal one and a tied team may change.
  It would add the `certified`, `lineup_model` and `milps` fields. Final-ADP cases gain nothing
  from a re-run.
- Note for the merge: main (at 22ad307) has not changed `scripts/run.py`, `bbteams/model.py`,
  `bbteams/lineup.py`, `bbteams/config.py` or `tests/test_model.py` since this branch started
  (125e74a), so these files merge without conflicts.

## 7. Ideas not done, and open questions

- **Tie rule** (owner): pick one team and day among exact ties by an explicit rule (section 4).
  Cheap to add as a last stage; it changes some published teams/days.
- **Exactly 18 players under Underdog's rule** (owner): both models allow fewer than 18 players
  (an open pick is "any available player"). With only positive scores this never matters. With
  forced starters, an extra player could in principle be forced into a lineup with a negative
  score; no published case is affected (all certified, all with 18 players).
- **Show `certified` on the site** (owner / page agent): every published case is certified; the
  field could back a one-line "proven optimal" note.
- **Players with no positive week** (owner, `build.py`): see finding 1's limit.
- **Re-using one HiGHS model across blocks** (highspy, warm-started LPs): could save the model
  build and LP warm-up on each block, perhaps 10-20% of fluid time; not done because highspy was
  slower per MILP here.
- **Decomposition** (Benders on the team, Lagrangian on the weekly lineups): the LP gap is already
  under 0.4% and the time is in root cuts; I expect no gain.
- **CP-SAT with many workers**: one worker was far too slow (section 2); more workers would break
  the one-worker rule on this PC.

## 8. Proposed README and CHANGELOG text (not applied: those files are not mine)

README, "How the search works" (replace the fluid paragraph and add the certificate):

> Lineups. The model lets a slot stay empty rather than start a negative score, which can only
> make a team look better than Underdog scores it. So every answer is re-scored with Underdog's
> rule (every slot that can be filled is filled); if the two scores agree in every stage, no other
> team can beat it ("certified": true in the result file). If they did not agree, the case would be
> solved again with an exact model that forces the starters ("lineup_model": "exact"). All
> published cases certify.
>
> Fluid ADP. The search works on blocks of consecutive days, each solved with every player's best
> ADP in the block (an upper bound for every day in it). A block is first bounded by its LP
> relaxation and solved as a MILP only when that bound is the best open one; any team that is
> legal on a real day becomes the incumbent, and blocks that cannot beat it are dropped. A block
> whose team is legal on none of its days is cut where that team becomes illegal in every part.
> The reported day is the latest day on which the team is legal, or, on a re-run that finds the
> same team, the day reported before.

README, "Running it":

> `--out DIR` writes results to DIR instead of results/ (for a test run). Fluid cases start from
> the case's earlier answer and from teams already found for related cases (other slots, final
> ADP, the strict rule), so a re-run keeps the earlier team and day among exact ties; `--no-hints`
> ignores earlier results. Neither ever changes a stage value.

CHANGELOG:

> 2026-12-23, solver review. All 1,728 published results re-checked: every stage value is optimal
> under Underdog's lineup rule; 27 sampled cases re-solved independently (different
> formulation, HiGHS 1.13, day by day) and all match. Fixed, none of which changed a published
> answer: a team whose real score was lower than the model's because a negative score sat in an
> empty slot (now certified, with an exact fallback); floating-point ties in the fluid search;
> time-limited fluid runs labelled optimal. The fluid search is about twice as fast on its slowest
> cases. Result files get `certified`, `lineup_model` and `milps`.
