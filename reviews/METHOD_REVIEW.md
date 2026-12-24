# Method review: realistic availability, luck, validation, sensitivity

Written 2026-12-23 for the owner, on branch `agent/method`. Nothing published was changed: the
1,728 cases in `results/` are untouched. Everything new sits beside them (`results_alpha/`,
`reviews/data/`, new modules and scripts), and every new idea is an addition to the owner's
definitions, not a replacement. Every number below was measured by the scripts in section 13
(tables: `reviews/data/tables.md`; data: `reviews/data/*.csv`). Where something was not checked, it
says so.

> **Update, later on 2026-12-23: 2024 now uses Aug 31** (owner, question 4 in section 11; questions
> 1, 2, 6 and 7 are parked). A BBM day now counts only when 10+ drafts started on it, so 2024's
> final ADP comes from Aug 31 and its fluid days end there; no other season changes. All 144 2024
> cases were re-solved: every best-slot score is unchanged, and some slots' teams moved (see
> CHANGELOG). The text below is from the Sep 3 run; the `reviews/data` sections `drafts`, `calib`,
> `finals`, `slots`, `players`, `parametric`, `late`, `luck` (2024 rows) and `tables` were re-run.
> What moved: finding 3 is resolved (2024: 2 players more than 3 picks off the displayed ADP,
> was 18); final strict season median 1 in 12 (was 1 in 11); 2024's best-slot week-17 strict team
> 1 in 20 (was 1 in 10; the tiebreak now takes Rashod Bateman and Kayshon Boutte); 2024 finalists
> legal under +1 round 162 of 539 (was 147; all seasons 13-30%). Not re-run, so their 2024 rows
> still use Sep 3: `simcal`, `concentration`, `frontier`; `compare` and `boards` also need the
> `results_alpha` slack/unlisted/rounds runs, which were not kept (about 4 minutes per rule to
> rebuild).

Seasons with pick-level data: 2021-2025 (BBM II-VI). A "case" is season x target x slot. "Best slot"
is the slot with the highest target, the lowest slot number on a tie (as the published REPORT does).
"+1 round" is the published `fall1` rule (slack 12).

## 1. Findings, most important first

1. **The published strict teams are realistic; the "+1 round" teams are not.** From the 840-3,997
   real drafts at the close of each season, the chance that a whole published team could really have
   been drafted from its slot (every player still there at its pick):

   | published teams, 2021-2025 (60 per cell, median) | week 17 | weeks 15-17 | season |
   |---|---|---|---|
   | final ADP, strict | 1 in 4 | 1 in 4 | 1 in 11 |
   | final ADP, +1 round | 1 in 10^7 | 1 in 10^6.6 | 1 in 10^9 |
   | fluid ADP, strict | 1 in 28 | 1 in 9 | 1 in 45 |
   | fluid ADP, +1 round | 1 in 10^11 | 1 in 10^10 | 1 in 10^12 |

   Every final strict team is at least 1 in 75. Of the final +1 round teams, 97-100% are below
   1 in 100, and 5-20% hold a player at a pick where no draft in the window still had him (2022 week
   17, slot 3: Davante Adams, ADP 10.6, at pick 22; 0 of 1,783 drafts). One round past his ADP, a
   player was still there in a median 0% of drafts in rounds 1-4 and 2-22% in rounds 5-17. The README
   says "The +1 round rule shows how much that matters", which reads as a realistic spread. It is a
   ceiling. (For +1 round teams the simulation and the plain product of per-pick chances differ by
   orders of magnitude; the product's medians are 1 in 10^4.8 / 10^6.9 / 10^7.5 for final ADP. Both
   put 97-100% of them below 1 in 100. For final strict teams the two agree within a factor of 1.3.)
2. **Strict ADP already is a realistic, roughly coin-flip rule.** At his ADP a player was still
   there in a median 55-70% of real drafts (rounds 1-2: 70%; rounds 16-17: 55%). A rule taken
   straight from the drafts, "a player can be taken while at least half the drafts still had him"
   (p50), gives the same best-slot week-17 score in all 5 seasons and moves the mean target by +0.2 /
   +1.0 / +6.8 points (week 17 / weeks 15-17 / season). "Four drafts in five" (p80) costs -1.8 / -4.3
   / -29.5, and its teams come together about 1 time in 2.
3. **2024's "final" ADP is not the last full day of drafting.** BBM V started its last draft on Aug
   31. The build keeps days with 10 drafts' worth of picks (2,160+), counted by pick time, so the slow
   drafts still finishing make Sep 1-5 into days. The last one, Sep 3, has 8,172 picks, no draft
   starts and 139 players picked; everyone else takes his nearest day within 7. Against the displayed
   ADP averaged over the final drafts, 18 players differ by more than 3 picks and 5 by more than 6
   (Samaje Perine 177.5 vs 200.1, Ricky Pearsall 188.2 vs 169.3, Jordan Mason 150.8 vs 165.8). One of
   the 18 is on published 2024 teams: Chuba Hubbard, on all 72 final teams, published 141.7 vs 144.9
   (the published value is the stricter one). Other seasons: 4-12 players over 3 picks.
4. **Draft slot does not matter for week 17, and "slot 1 is best" is a tie-break artifact.** Over 18
   seasons (final, strict): Friedman p = 0.98, Kendall's W = 0.02; best minus worst slot averages 3.2
   points (max 10). In all 18 seasons two or more slots tie for the best week-17 score, and the REPORT
   names the lowest-numbered one. Weeks 15-17 do depend on slot (p = 8e-5, W = 0.19) but with no
   consistent winner. With +1 round, slot 1 is significantly worse than the other slots for the full
   season (bootstrap over seasons: 2.8 to 22.4 points further from the best).
5. **The optimum is one of many near-equal teams, especially for weeks 15-17.** Week 17: 4-9
   different starting groups within 1% of the best (second best 0.04-0.49% below). Weeks 15-17: 30
   or more within 1% (search stopped at 30), second best 0.00-0.09% below. Season: 3 or more in
   every season (search stopped at 3; a stopped longer run found 10 or more in 2021 and 2022), second
   best 0.01-0.16% below.
6. **Real finalists reach 72-89% of the optimum.** Best real BBM final (week 17) vs the strict
   optimum: 2021 201.8 vs 246.2 (82%), 2022 161.7 vs 223.2 (72%), 2023 195.6 vs 220.2 (89%), 2024
   201.7 vs 227.8 (89%), 2025 187.9 vs 220.7 (85%). None of the 2,149 finalist rosters is legal
   under strict final ADP from any slot (they were drafted over four months of moving ADP); 13-27%
   are legal under +1 round.
7. **The extra points of +1 round cost far more luck than they give.** A chance-constrained version
   of the model (best team whose draft plan works with chance at least tau): in 2024 week 17, slot 3,
   the best plan with at least a 25% chance scores 227.78, the strict score (simulated chance 39%);
   +2.5 points need a 1-in-86 chance; the ceiling (232.58) about 1 in a billion. 2025 week 17,
   slot 9: the strict score (220.72, simulated 68%) is the best at any tau from 5%; 233.12 is 1 in
   180 million. **For the full season, strict ADP is not always on that frontier:** in 2024 (slot 5)
   the published strict team scores 2813.28 with a simulated chance of 1 in 33 (3.0%), while the best
   plan with at least a 10% chance scores 2845.38 (+32.1, simulated 7.5%) and at 5% 2857.28 (+44.0,
   simulated 3.8%). In 2025 (slot 6) strict is on it (2788.38 at 4.2%; the 5% plan scores 2787.62).
8. **The displayed ADP trails real drafting a little.** Players whose ADP rose 6+ picks in the final
   week went a median 1.3 picks before their displayed ADP; those that fell 6+ went 3.3 after. Using
   the exact mean pick instead of the displayed ADP changes the target by 0.0 / -1.4 / -11.1 points on
   average and the best-slot week-17 score in no season. The owner's choice (what the room showed)
   costs little.
9. **Across eras, the short FFC lists matter little; the looser FFC pool is not measured.** Treating every 2021-2025 player
   with ADP over 160 as "not in the list", like FFC's 2008-2019 lists, adds 0.00 / +0.28 / +2.62
   points. The 2020 round-only estimate applied to 2021-2025 changes the target by -0.21 / -0.87 /
   -12.60. The gap that remains is the pool: FFC seasons may use anyone on a week-1 roster who is
   not on FFC's list, at any pick. Their best week-17 teams start 1.9 such players on average (with
   the few listed players over ADP 160: 24% of started points; every such player sits in rounds
   10-18), while the 2021-2025 teams take 9% of started points from players with ADP over 160 and
   can never use a player nobody drafted. The effect of that pool difference was not measured.
10. **A smooth formula fits the real cutoffs**, so realistic rules can be estimated for seasons
    without pick data (2008-2020, 2026): pick spread sd = 0.467 x ADP^0.615 around ADP. On held-out
    2025 its p50 cutoffs miss by 0.47 picks on average and its p80 cutoffs by 1.34; 89-99% within 2
    picks, all within 5.

Section 9 lists proposed additions and their cost; section 11 the questions for the owner.

## 2. Data and counting drafts

`data/processed/adp/bbm_{season}_picks.parquet` holds, per date, player and overall pick, how many
times he went there. Every draft makes one pick at every pick number, so the number of picks
numbered k on a set of days is the number of drafts that made pick k on those days.

- 2021-2022 files are dated by the draft's start: the count is the same at every pick number on
  every day but one, so it is the number of drafts that day.
- 2023-2025 files are dated by each pick's own time. Fast drafts finish within the hour; slow drafts
  take days, so a day also holds the late picks of drafts started earlier.

So each pick number is normalised by its own count: the share of drafts that took player j at pick
k over days W = (picks of j at k on W) / (all picks numbered k on W). This counts slow drafts and
drafts crossing midnight correctly.

| season | drafts | dates | median drafts started a day | last draft start | final window | drafts in window |
|---|---|---|---|---|---|---|
| 2021 | 12,948 | 131 | 79 | Sep 10 | Sep 7-10 | 840 |
| 2022 | 37,600 | 130 | 193 | Sep 8 | Sep 6-8 | 1,783 |
| 2023 | 56,448 | 131 | 342 | Sep 7 | Sep 5-7 | 2,500 |
| 2024 | 56,056 | 130 | 335 | Aug 31 | Aug 29 - Sep 5 | 3,997 |
| 2025 | 56,056 | 130 | 321 | Sep 4 | Sep 2-4 | 3,031 |

Check: in every season the drafts counted at pick 1 equal those at pick 216. "Drafts in window" is
the smallest count at any pick number. 2021 has about a third of 2022's drafts; whether 2021's
release holds every BBM II draft was not checked.

**Final window.** From the 3rd-last date on which 100+ drafts started through the last date in the
file (so slow drafts' late picks are in). One day is too thin in 2021 (299 drafts started on the
published final day) and empty in 2024 (none). With 840-3,997 drafts, the standard error of a 50%
availability is 0.008-0.017.

**Fluid days.** For a fluid team's draft day: the smallest window around it (at least a day each
side, at most 7) with 200+ drafts at every pick number. Needed because some draft days carry only
slow drafts' late picks (2024 Sep 1-5).

## 3. Empirical availability and the alpha rules

### 3.1 Definition

S_j(p) = share of drafts in which player j was still on the board at overall pick p = 1 - (sum of
his shares at picks 1..p-1). A player nobody took in the window was available at every pick.

- **Monotone.** S_j never rises with p: every pick's share comes from the same days (a "period"
  estimate). Checked for every player of every season.
- **One cutoff per player.** For a level alpha, the picks where S_j(p) >= alpha are 1..q_j(alpha).
  So "available at p iff S_j(p) >= alpha" is exactly the published model with ADP := q_j and slack 0,
  and its Hall-condition legality rows apply unchanged (`bbteams/model.py` is not edited).
  `tests/test_availability.py` checks this against brute force.
- **No smoothing across picks or players.** Each S_j(p) is a raw share; the only pooling is over the
  days of the window. Pooling three days mixes in three days of ADP drift; the published final ADP
  and the window's average displayed ADP differ by a median 0.12-0.22 picks, small next to the
  spread of where a player goes (sd about 8 picks at ADP 100, section 3.4). The formula in 3.4 is the
  smoothness check.
- **Same pool as the published final ADP**: players without a final ADP stay out; a pool player
  nobody took in the window is available everywhere.

### 3.2 How available is a player at the published cutoffs?

Pooled 2021-2025, final window. S = share of drafts in which he was still there; medians over players.

| ADP round | players | S at ADP | players with S at ADP < 50% | S at ADP + 12 | p50 cutoff - ADP | p80 cutoff - ADP |
|---|---|---|---|---|---|---|
| 1-2 | 121 | 0.70 | 1% | 0.00 | +0.0 | -1.8 |
| 3-4 | 116 | 0.62 | 5% | 0.00 | +0.1 | -3.0 |
| 5-6 | 124 | 0.59 | 6% | 0.02 | +0.2 | -4.1 |
| 7-9 | 178 | 0.58 | 7% | 0.05 | +0.2 | -5.2 |
| 10-12 | 180 | 0.57 | 8% | 0.09 | +0.3 | -6.3 |
| 13-15 | 172 | 0.56 | 8% | 0.13 | +0.4 | -7.4 |
| 16-17 | 124 | 0.55 | 10% | 0.22 | +0.6 | -9.8 |
| 18 (ADP over 204) | 833 | 0.99 | 0% | 0.99 | +0.1 | +0.0 |

Strict ADP sits at about the 55-70% level, the p50 cutoff within 0.6 picks of ADP in every round,
and +1 round at the 0-22% level.

### 3.3 Simulated drafts (for the chance of a whole team)

`bbteams/availability.py` simulates drafts: at each pick, another drafter takes player j with
probability proportional to h_j(k) = share_j(k) / S_j(k) (the real per-pick hazard) among the
players left. Over 2,000 simulated drafts per season it reproduces every player's S within 0.008-0.009
on average (95th percentile 0.022-0.028; Monte Carlo error 0.011). Our team takes, at each of its
picks, the target with the earliest p50 cutoff. The chance that every target is drafted is estimated
by conditional sampling: the other drafters pick among non-targets and each simulated draft is
weighted by the chance they took no target, which stays unbiased for chances like 1 in 10^12.

The simple product of the 18 per-pick chances (independence, best pairing of players to picks) is a
good shortcut for realistic teams: within a factor of 1.3 of the simulation for every final strict
team, 2 for p50, 1.2 for p80 and 3.7 for fluid strict (median difference 0.00-0.09 in log10,
simulation lower). For +1 round teams the two part widely (10th-90th percentile of the difference
-5.5 to +1.7 orders of magnitude, final ADP), probably because many of their picks need the same
drafters to pass on several players at once: there, both only say "far below 1 in 100".

The simulator matches each player's availability, not drafters' behaviour (positional runs,
stacking, roster needs), so correlations between players are not modelled (section 10).

### 3.4 Smoothness check: a formula for the pick spread

A normal pick spread around ADP with sd = 0.467 x ADP^0.615 (fit on 2021-2024; median of mean pick
minus ADP 0.03):

| set | rule | players | mean abs error (picks) | within 2 picks | within 5 |
|---|---|---|---|---|---|
| fit 2021-2024 | p50 | 711 | 0.63 | 98% | 100% |
| fit 2021-2024 | p80 | 711 | 1.20 | 90% | 100% |
| held-out 2025 | p50 | 175 | 0.47 | 99% | 100% |
| held-out 2025 | p80 | 175 | 1.34 | 89% | 100% |

(players with final ADP up to 180 who were drafted in 95%+ of the window's drafts). The empirical
cutoffs are smooth in ADP, and the formula can stand in where there is no pick data.

### 3.5 Results of p50 and p80 (final ADP, 2021-2025, all 360 cases)

Mean over 60 cases per target (5 seasons x 12 slots), change vs the published strict target:

| rule | week 17 | weeks 15-17 | season | players changed vs strict (wk 17 / 15-17 / season) |
|---|---|---|---|---|
| strict (published) | 226.43 | 643.08 | 2833.42 | - |
| p50 | +0.21 | +0.95 | +6.75 | 0.42 / 0.58 / 1.63 |
| p80 | -1.78 | -4.27 | -29.46 | 1.43 / 1.73 / 3.32 |
| +1 round (published) | +7.03 | +16.49 | +102.34 | |

- p50 keeps the strict roster in 62% of cases, finds a better target in 29% and a worse one in 2%
  (its cutoff is below ADP for some players). It takes 0.35-0.78 players per team after their ADP, at
  most 6.3 picks after.
- p80 is worse than strict in 68% of cases. Its teams reach: every player is taken by his p80 cutoff,
  a median 1.8 (rounds 1-2) to 9.8 (rounds 16-17) picks before his ADP.
- Best-slot week-17 score: the same as strict for p50 and p80 in all 5 seasons.
- Chance the team comes together (simulated): p50 median 1 in 4 / 1 in 6 / 1 in 17; p80 61% / 54% / 51%.

## 4. How lucky is each published team?

Every published 2021-2025 team (final and fluid, strict and +1 round: 720 teams) and the p50/p80
teams (360): the simulated chance it could be drafted from its slot, in the drafts of its window
(final window, or the window around its fluid day). 60 teams per row. A team with a pick no window
draft left open counts as 0 (it could not be drafted in those drafts).

| setting | target | median | 10th percentile | worst | below 1 in 100 | with a pick never there | median picks below 50% |
|---|---|---|---|---|---|---|---|
| final strict | week 17 | 1 in 4 | 1 in 10 | 1 in 32 | 0% | 0% | 0 |
| final strict | weeks 15-17 | 1 in 4 | 1 in 9 | 1 in 56 | 0% | 0% | 0 |
| final strict | season | 1 in 11 | 1 in 33 | 1 in 75 | 0% | 0% | 0 |
| final +1 round | week 17 | 1 in 10^7.2 | 1 in 10^10.4 | 0 | 100% | 5% | 5 |
| final +1 round | weeks 15-17 | 1 in 10^6.6 | 0 | 0 | 97% | 18% | 5.5 |
| final +1 round | season | 1 in 10^9.4 | 0 | 0 | 100% | 20% | 9 |
| fluid strict | week 17 | 1 in 28 | 1 in 180 | 1 in 5,865 | 17% | 0% | 1 |
| fluid strict | weeks 15-17 | 1 in 9 | 1 in 192 | 1 in 5,323 | 17% | 0% | 1 |
| fluid strict | season | 1 in 45 | 1 in 358 | 1 in 473 | 22% | 0% | 1 |
| fluid +1 round | week 17 | 1 in 10^11.1 | 0 | 0 | 100% | 30% | 7 |
| fluid +1 round | weeks 15-17 | 1 in 10^10.4 | 0 | 0 | 100% | 18% | 8 |
| fluid +1 round | season | 1 in 10^12.3 | 0 | 0 | 100% | 28% | 10 |
| final p50 | week 17 / 15-17 / season | 1 in 4 / 6 / 17 | 1 in 22 / 15 / 61 | 1 in 57 / 64 / 162 | 0% / 0% / 3% | 0% | 0 |
| final p80 | week 17 / 15-17 / season | 61% / 54% / 51% | 1 in 2 / 2 / 3 | 1 in 3 / 3 / 5 | 0% | 0% | 0 |

"A pick never there": even with the best pairing of players to the team's picks, one player was gone
before his pick in every window draft. The +1 round figures are orders of magnitude only (section
3.3).

Examples (`reviews/data/luck_picks_final.csv`):

- 2024 week 17, +1 round, slot 1: Jonathan Taylor at pick 24 (ADP 15.2) was still there in 0.1% of
  drafts; Tee Higgins at 48 in 6%; Brian Thomas Jr. at 72 in 11%; Tyjae Spears at 120 in 7%.
- 2024 week 17, strict, slot 3 (227.78): the tightest picks are Jayden Daniels at 94 (ADP 95.0, 57%),
  Trey McBride at 46 (ADP 46.1, 60%) and Malik Nabers at 22 (ADP 23.8, 75%); the whole team 1 in 10.
- Fluid strict teams are less likely than final strict ones: 2023 season, Lamar Jackson at a pick
  where 5% of nearby drafts still had him; 2022 week 17, Mike Evans 21%. A likely reason (not
  tested): the fluid search takes the best of ~130 days and so favours days whose displayed ADP
  happened to sit late.

## 5. Chance-constrained prototype

`bbteams/chance.py` adds to the published model a variable per (player, pick) pair: y[j,i] = 1 if
player j is taken with pick i (one player per pick, each roster player at one pick, only where his
S is at least 0.0001), plus one row: sum of y[j,i] log10 S_j(p_i) >= log10 tau, i.e. the plan's
chance under independence is at least tau. With no tau, the model may take anyone at any pick where 1
draft in 10,000 still had him. Each week-17 solve takes 0.5-4.5 s; each plan is then checked with
the simulator.

2024 week 17, slot 3 (published strict 227.78):

| plan chance at least | best week 17 | simulated chance |
|---|---|---|
| no limit to 1 in 10^8 | 232.58 | 8 in 10^10 |
| 1 in 10^6 | 231.78 | 5 in 10^8 |
| 1 in 10,000 to 1 in 100 | 230.28 | 1.2% |
| 5% | 228.18 | 7.2% |
| 10% to 25% | 227.78 (the strict score) | 38.5% |
| 50% | 225.68 | 69.9% |

2025 week 17, slot 9 (published strict 220.72):

| plan chance at least | best week 17 | simulated chance |
|---|---|---|
| no limit to 1 in 10^6 | 233.12 | 6 in 10^9 |
| 1 in 10,000 | 230.72 | 9 in 10^6 |
| 1 in 1,000 to 1 in 100 | 220.92 | 1.9% |
| 5% to 50% | 220.72 (the strict score) | 67.5% |

Full season, the same best slots (each solve 6-20 s, all proved optimal within a 20 s limit):

| plan chance at least | 2024 slot 5: season | simulated | 2025 slot 6: season | simulated |
|---|---|---|---|---|
| no limit | 3083.34 | 1 in 10^69 | 3031.58 | 1 in 10^51 |
| 1 in 1,000 | 2887.28 | 0.07% | 2808.78 | 0.12% |
| 1 in 100 | 2875.38 | 0.54% | 2802.78 | 1.2% |
| 5% | 2857.28 | 3.8% | 2787.62 | 5.1% |
| 10% | 2845.38 | 7.5% | 2785.12 | 9.6% |
| 25% | 2820.78 | 23% | 2766.72 | 22% |
| 50% | 2779.68 | 57% | 2728.02 | 45% |
| published strict | 2813.28 | 3.0% | 2788.38 | 4.2% |
| p50 (same slot) | 2803.28 | 5.9% | 2795.28 | 0.8% |
| p80 (same slot) | 2765.18 | 59% | 2707.62 | 56% |
| published +1 round (same slot) | 2905.88 | 1 in 10^8 | 2887.98 | 1 in 10^13 |

From 1 in 1,000 up, the independence product and the simulator agree within a factor of 2. Below
that they part by up to 8 orders of magnitude (2024 season, plan 1 in 10,000, simulated 1 in 10^12):
there, only "essentially never" is meaningful. In 2024 the strict and p50 teams are both inside the
frontier (the 10% plan beats both on points and on chance); in 2025 strict is on it. The
per-player cutoff rules ignore that a team only needs its *whole plan* to work: spending safety on
one pick and risk on another is what the chance constraint buys.

**Expected-value version (not built).** "Maximise the expected points of the team you would really
end up with" is a multistage stochastic program, because a drafter adapts after every pick. A
non-adaptive version (a ranked list for each pick, take the first still there) needs sample-average
approximation over simulated drafts with roster and lineup variables per draft: thousands of copies
of the model. Not tractable at this project's compute. The chance constraint is the practical
version, and the simulator can score any fixed plan.

## 6. Validation against real BBM finals

`data/raw/bbm/finals_{season}.csv` (every finalist's week-17 roster; only counts are used).

| season | finalists | best real | real 99th pct | real median | strict optimum | best real / optimum | legal strict | legal +1 round |
|---|---|---|---|---|---|---|---|---|
| 2021 | 160 | 201.80 | 184.29 | 128.02 | 246.24 | 82% | 0 | 20 |
| 2022 | 470 | 161.68 | 151.71 | 105.86 | 223.18 | 72% | 0 | 89 |
| 2023 | 441 | 195.64 | 177.28 | 128.70 | 220.24 | 89% | 0 | 62 |
| 2024 | 539 | 201.68 | 185.56 | 140.52 | 227.78 | 89% | 0 | 147 |
| 2025 | 539 | 187.92 | 175.73 | 120.78 | 220.72 | 85% | 0 | 128 |

"Legal" = every pick at or before the final ADP (+12 for +1 round) from at least one slot. Real teams
were drafted between April and September at that day's ADP, so failing the final-ADP test is
expected: even from its most favourable slot, the best real team took 4-11 players after their final
ADP. That is what the fluid mode is for.

Where the optimum's edge comes from: several of its week-17 starters were on few finalist rosters
(2021 Najee Harris 2 of 160, DK Metcalf 4, Ja'Marr Chase 10; 2022 Davante Adams 12, Mike Evans 10,
Tom Brady 8; 2024 Trey McBride 25 of 539, Malik Nabers 35), while others were common (2023 CeeDee
Lamb 147 of 441; 2025 Chris Olave 254 of 539). Its late-round starters (2023 Kyren Williams, 2024
Bucky Irving, 2025 Luther Burden III) were on 30-84 finalists.

The README's scoring check (every started finalist matches Underdog's points) was not repeated.

## 7. Robustness and sensitivity

### 7.1 How far players may fall (slack)

Mean over 60 cases (final ADP, 2021-2025):

| slack (picks after ADP) | week 17 | weeks 15-17 | season |
|---|---|---|---|
| 0 (strict) | 226.43 | 643.08 | 2833.42 |
| 6 | 229.44 | 651.99 | 2886.72 |
| 12 (+1 round) | 233.46 | 659.57 | 2935.76 |
| 18 | 234.33 | 666.89 | 2970.00 |
| 24 | 235.56 | 672.89 | 3010.09 |

Week 17 gains 7.0 points up to slack 12 and only 2.1 more from 12 to 24; the season keeps
climbing. Even slack 6 changes 2.4 players per week-17 team, and across all targets its least
available pick has a median S of 0.17.

### 7.2 Other ADP definitions (same pool, final window), change in mean target

| rule | week 17 | weeks 15-17 | season |
|---|---|---|---|
| exact mean pick instead of displayed ADP | 0.00 | -1.37 | -11.05 |
| 2020 method: 12 x (mean round - 1) + 6.5 | -0.21 | -0.87 | -12.60 |
| ADP over 160 counted as unlisted (FFC-like) | 0.00 | +0.28 | +2.62 |

None of the three changes the best-slot week-17 score in any of the 5 seasons.

### 7.3 Draft slot

Friedman test over seasons (each season ranks the 12 slots; final 2008-2025, 18 seasons):

| target | rule | Friedman p | Kendall's W | mean best - worst | slot 1 best or tied | one slot alone best |
|---|---|---|---|---|---|---|
| week 17 | strict | 0.98 | 0.02 | 3.2 | 61% | 0% |
| week 17 | +1 round | 0.10 | 0.09 | 1.1 | 89% | 0% |
| weeks 15-17 | strict | 8e-5 | 0.19 | 13.0 | 17% | 33% |
| weeks 15-17 | +1 round | 3e-6 | 0.23 | 6.9 | 6% | 28% |
| season | strict | 0.21 | 0.07 | 60.7 | 17% | 61% |
| season | +1 round | 3e-5 | 0.21 | 42.9 | 11% | 39% |

The week-17 best slot is never unique, so naming one best slot for week 17 says nothing. Season, +1
round: slot 1's mean gap to the best is 29.8 vs 17.6 for the other slots (bootstrap over seasons,
95%: slot 1 is 2.8 to 22.4 further). Weeks 15-17 strict: no slot is reliably better (other slots'
gap minus slot 1's: -1.0 to +6.3). Fluid (6 seasons) is in `tables.md`.

### 7.4 Near-optimal teams and the value of each pick

Starting groups within 1% of the optimum (final strict, best slot), found by excluding each group of
contributing starters in turn and re-solving:

| season | week 17: groups within 1% | gap to 2nd | weeks 15-17: groups | gap to 2nd |
|---|---|---|---|---|
| 2021 | 4 | 0.49% | 30+ | 0.05% |
| 2022 | 9 | 0.31% | 30+ | 0.00% |
| 2023 | 4 | 0.32% | 30+ | 0.06% |
| 2024 | 8 | 0.04% | 30+ | 0.09% |
| 2025 | 7 | 0.23% | 30+ | 0.03% |

Season: 3 or more groups within 1% in every season (search stopped at 3), second best 0.02% (2021),
0.15% (2022), 0.14% (2023), 0.16% (2024), 0.01% (2025) below. A longer run (stopped to keep the shared
job under 20 minutes) had found 10 or more in 2021 and 2022.

Value of a pick = points lost if that player could not be used (re-solve without him). Largest:

| season | target | player | ADP | loss |
|---|---|---|---|---|
| 2021 | week 17 | Ja'Marr Chase | 58.7 | 28.4 |
| 2021 | weeks 15-17 | Joe Burrow | 125.1 | 25.6 |
| 2021 | weeks 15-17 | Ja'Marr Chase | 58.7 | 23.1 |
| 2022 | week 17 | Mike Evans | 24.8 | 23.0 |
| 2022 | weeks 15-17 | Mike Evans | 24.8 | 21.5 |
| 2025 | week 17 | Derrick Henry | 12.7 | 20.7 |
| 2025 | weeks 15-17 | Kyle Pitts | 138.1 | 18.1 |
| 2023 | weeks 15-17 | Amari Cooper | 33.5 | 16.6 |
| 2025 | weeks 15-17 | Chris Olave | 71.1 | 15.0 |
| 2024 | weeks 15-17 | Jonathan Taylor | 15.2 | 13.7 |

80% of the 130 starters in these 10 cases cost under 8 points each; each week-17 optimum has at most one player
worth 10+ points (2023 and 2024: none). Not run for the full season (18 re-solves of the season
target per case).

## 8. ADP pipeline checks

- **2024 final day** (finding 3). Fix options in section 9 (F).
- **Several displayed ADPs on one day.** On the final day of 2021, 2024 and 2025 nearly every player
  shows two or more displayed ADPs (277 of 280 players; 106 of 139; 297 of 311); 2022 (Sep 8) and
  2023 (Sep 7) have one value per player. Where there are several: median spread 0.11-0.28 picks,
  90th percentile 0.7-1.3, largest 4.6-36.8. Underdog's board moves during the day (or slow drafts
  keep an older value). The pick-weighted median per day that the build uses is robust to this.
- **Median, not mean.** `adp_sources.bbm_daily` takes the pick-weighted median of the displayed ADP
  per day. The README says "the ADP Underdog displayed"; "the median displayed ADP that day" would be
  exact.
- **Lag.** Over the final window, players' mean pick minus displayed ADP rises with their ADP move
  in the week before (Spearman, players with ADP up to 168): 2021 0.45, 2022 0.34, 2023 0.79, 2024
  0.83, 2025 0.74. By group (medians): rose 6+ picks -1.31, rose 2-6 -1.12, flat +0.06, fell 2-6
  +1.35, fell 6+ +3.32. Drafters were ahead of the board.
- **Pool.** The final pool is "drafted at least once in the last 7 days"; a player on the board whom
  nobody drafted is out (README, Known limits). Not measurable from pick files.
- **Leakage.** None found: availability uses only drafts made before the season, and the finals
  files only the validation in section 6.

## 9. Proposed additions, with measured cost

Single worker, this PC.

| | addition | value | cost | status |
|---|---|---|---|---|
| A | **p50 and p80 rules**, final ADP, 2021-2025 | realistic availability from real drafts; p50 is about strict, p80 a safe team | 360 cases at 1.2-1.3 s: 8 min | done: `results_alpha/{season}/final_p50`, `final_p80` (committed) |
| B | **"Chance this team could be drafted"** for every 2021-2025 team | shows which teams are real | 1,080 teams: 10 min | done: `reviews/data/luck.csv`; no site column yet |
| C | Call **+1 round** a ceiling ("if every pick fell a round") | stops the realistic reading | text | proposed (section 12) |
| D | Show **tied best slots** for week 17 | removes the slot-1 artifact | site/report change | proposed |
| E | **"One of N teams within 1%"** next to each best-slot team | honest about non-uniqueness | 0.2-58 s per case | measured for 45 cases (season capped at 3) |
| F | **2024 final day**: Aug 31 (last draft start) or the final window | 18 players change by 3+ picks | 2024 rebuild + 72 final cases at about 1.3 s | owner decision |
| G | **Formula-based p50/p80 for 2008-2020 and 2026** (an estimate) | the same realistic rule for every season | 936 cases, about 20 min; code not written | proposed |
| H | **Best team with at least X% chance** (chance constraint), e.g. X = 10% | the realistic optimum as one number; for the 2024 season it beats strict on points (+32) and chance (7.5% vs 3%) | 0.5-5 s per week-17 solve, 6-20 s per season solve: for 2021-2025 final, about 1-5 min (week 17) and 6-20 min (season) per X; weeks 15-17 not timed | prototype `bbteams/chance.py`, tested against brute force |
| I | p50/p80 for fluid ADP | realistic fluid teams | needs a window and cutoffs for each of ~130 days | not run |

## 10. Limits of this review (not verified)

- The simulator matches each player's availability, not drafter behaviour (positional runs,
  stacking, roster needs). Joint chances could be off by a factor of a few either way; the gap between
  1 in 4 and 1 in 10 million is far larger than that.
- 2021: 12,948 drafts in the release vs 37,600 in 2022; completeness not checked.
- Final window of three start-days; 1 or 5 days not tried.
- p50/p80 not run for fluid ADP, 2008-2020 or 2026.
- The finals comparison uses the final ADP, not each finalist's own draft day.
- Finalists drafted with what they knew on their draft day; the optimum uses hindsight by design,
  so 72-89% is the distance to a ceiling, not a skill measure.
- The scoring check against Underdog was not repeated.

## 11. Questions for the owner

1. Add p50 and p80 to the site as further availability rules (data ready for 2021-2025 final)?
2. Show "chance this could be drafted" next to each 2021-2025 team?
3. Describe "+1 round" as a ceiling (section 12 has text)?
4. 2024 final ADP: keep Sep 3, or use Aug 31 (last draft start) or the final window?
5. Week 17: show all tied best slots instead of one?
6. Estimate p50/p80 for 2008-2020 and 2026 from the formula (labelled as an estimate)?
7. Add a "best team with at least a 10% chance" (chance constraint) for 2021-2025, and which X?

## 12. Proposed README text

New section after "ADP by season":

> ## How realistic is each team?
>
> For 2021-2025, Underdog's pick-by-pick files show where every player went in every BBM draft.
> From the drafts at the close of drafting (840-3,997 a season), each team gets the chance it could
> really have been drafted from its slot. Median over all slots and seasons: strict 1 in 4 (week 17),
> 1 in 4 (weeks 15-17), 1 in 11 (season), and no strict team below 1 in 75; +1 round far below
> 1 in 10,000, with 97-100% of its teams below 1 in 100. One round past his ADP, a player was still
> there in almost no drafts in rounds 1-4. So the strict teams are realistic and the +1 round teams
> are a ceiling.
>
> Two more rules come from the same drafts: a player can be taken at a pick if at least half (p50)
> or four in five (p80) of the drafts still had him there. p50 is almost the same as strict ADP
> (+0.2 points at week 17 on average); p80 costs 1.8 points and its teams come together about half
> the time.

"Known limits", first bullet, replaced by:

> - ADP is an average: in real drafts a player was still there at his ADP 55-70% of the time, and one
>   round later almost never in rounds 1-4. "+1 round" is a ceiling, not a typical draft.

"ADP by season", 2021-2025, column "Final": "the median ADP displayed on the last day with 10+
drafts' worth of picks (2024: Sep 3, after the last draft start on Aug 31)", unless the owner changes
the 2024 day.

## 13. Files and how to reproduce

- `bbteams/availability.py`: counts, survival, cutoffs, windows, draft simulator (numba).
- `bbteams/chance.py`: the chance-constrained model (adds columns to `bbteams.model.Model`).
- `scripts/run_alpha.py`: rules `p{NN}`, `slack{N}`, `unlisted{N}`, `rounds`, `meanpick` into
  `results_alpha/` (p50/p80 committed; the rest are git-ignored and take about 4 min per rule to
  rebuild: `py scripts/run_alpha.py --seasons 2021 2022 2023 2024 2025 --rules slack6`).
- `scripts/method_review.py`: every table here (`py scripts/method_review.py <part> ...`; parts:
  drafts calib boards simcal luck finals slots players compare parametric concentration frontier late
  tables; arguments follow colons, e.g. the runs used here: `concentration:season:3:0` (at most 3
  groups, no per-player re-solves) and `frontier:season:20` (20 s limit per solve)). Every heavy run
  went through the shared lock (`heavy.py`), one at a time.
- `tests/test_availability.py`: per-pick normalisation, undrafted players, cutoff vs brute-force
  legality, simulator vs exact enumeration, best pairing, chance-constrained model vs brute force.
- `reviews/data/`: every CSV behind the tables; `tables.md` has them all.

No change to `bbteams/model.py`, `bbteams/lineup.py`, `bbteams/build.py`, `scripts/site.py`, `docs/`,
`README.md`, `CHANGELOG.md` or `results/`.
