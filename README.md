# Best Best Ball Teams Ever

The best team anyone could have drafted in each season of Underdog Best Ball Mania, with
hindsight: the 18 picks that score the most under best-ball lineups, where every pick had to be a
player still available at that pick according to ADP.

Answered for every season 2008-2025 (2026 once week 17 is played), all 12 draft slots, three
targets, two ADP modes and two availability rules.

**See the teams: https://pjmerica.github.io/optimatization/** (built from `results/` by `scripts/site.py`).

## Decisions (owner, 2026-12-22)

| Question | Decision |
|---|---|
| Targets | **Week 17** (BBM final); **weeks 15-17** (BBM playoffs); **full season, weeks 1-17** (no week 18) |
| Tiebreaks | Week 17 ties go to weeks 15+16, then weeks 1-14. Weeks 15-17 ties go to weeks 1-14 |
| ADP | Both **final** (at the close of drafting) and **fluid** (any single day of the draft season) |
| Availability | Both **strict** (a player can be taken at or before his ADP) and **+1 round** (he may also fall up to 12 picks past it) |
| Seasons | All seasons there is ADP for |

## Format and scoring

12 teams, 18 rounds, snake draft. Lineup each week: QB, 2 RB, 3 WR, TE, FLEX (RB/WR/TE), best
lineup chosen automatically. Positions are Underdog's (Taysom Hill is a TE).

nflverse files each player at his latest position, so a player who later moved to defence, or a
two-way player, loses his offensive points: Travis Hunter (2025, the most-drafted player in BBM VI)
is a CB there, Jordan Thomas (a TE in 2018-2020) an LB. `data/position_overrides.csv` puts such a
player back on offense for the season; every build lists new candidates in its review as
`offense_under_other_position` (drafted names, and for 2008-2019 anyone on a week-1 roster on offense).

| Stat | Points |
|---|---|
| Passing yard / TD / interception | 0.04 / 4 / -1 |
| Rushing or receiving yard / TD | 0.1 / 6 |
| Reception | 0.5 |
| 2-point conversion | 2 |
| Fumble lost | -2 |
| Return TD, fumble-recovery TD | 6 (return yards score nothing) |

Checked against Underdog's own per-player points (`scripts/validate_scoring.py`): every started
player in the 2021-2025 BBM finals (week 17) matches exactly, except 2022 stat corrections of
0.1-0.4 points (one of 2) where Underdog kept the original number. Return and fumble-recovery TDs
were confirmed from the semifinal files (Rashid Shaheed 2025 week 16: 3.1 + 6; Rex Burkhead
2022 week 16: 1.7 + 6). The 2022 week 17 Bills-Bengals game (suspended in the first quarter)
counted on Underdog; nflverse has no stats for it, so Underdog's numbers for it are in
`data/points_overrides.csv`.

Weekly stats: nflverse `stats_player_week_{season}.csv`.

## ADP by season

| Seasons | Source | Final | Fluid | Who could be drafted |
|---|---|---|---|---|
| 2021-2025 (BBM II-VI) | Underdog's pick-by-pick releases: the ADP Underdog displayed (`projection_adp`) on every pick | ADP on the last full day of drafting | ADP on each day with 10+ drafts (May-Sept, ~130 days) | Drafted at least once in BBM. A player's ADP on a day is his ADP on the nearest day he was drafted, within 7 days; otherwise he was not in the pool that day |
| 2020 (BBM I) | Underdog's BBM I release, which has only the **round** each player went in | ADP **estimated**: 12 x (average round - 1) + 6.5, from the drafts within 3 days; players only ever taken in round 18 get 216 (Underdog's own cap) | Same, per day (~56 days) | Drafted at least once in BBM I (James Robinson and Myles Gaskin never were) |
| 2018-2019 | Fantasy Football Calculator half-PPR mock drafts, 12 teams | Their final ADP | - | FFC list, plus anyone on a 53-man roster or reserve list in his team's first game week, with ADP "undrafted" (available at any pick). Practice squads are left out: nflverse barely records them before ~2016, and no BBM II team ever drafted Cyril Grayson, a practice-squad player |
| 2010-2017 | FFC **PPR** (no half-PPR before 2018) | as above | - | as above |
| 2008-2009 | FFC **standard** scoring (no PPR before 2010) | as above | - | as above |

FFC's archive for a year holds only its last day or two of mock drafts, and one format's list can
have holes: 2012 PPR lists 92 players and misses Jimmy Graham, Marshawn Lynch and Adrian Peterson.
A player missing from the season's format takes his ADP from FFC's other formats (half-PPR, then
PPR, then standard; column `fill_from` in `data/processed/adp/ffc_{season}.parquet`). Filled:
2012 47 players, 2017 16, 2013 12 (Le'Veon Bell), 2019 6, 2011 4, 2010 and 2018 one each.
| 2026 (BBM VII) | **Not set up.** Underdog has not released BBM VII picks yet. FFC has a 2026 half-PPR list | - | - | - |

Seasons before 2021 had 16 games; "week 17" there is the last regular-season week (BBM I's final was
week 16).

## How the search works

Each case (season, ADP mode, rule, slot, target) is a mixed-integer program solved exactly with
HiGHS (`bbteams/model.py`):

- **Draft legality.** With picks p1 < ... < p18, a roster can be drafted exactly when, for every i,
  at most i-1 of its players have ADP (+ slack) below p_i. So slot 1 (picks 1, 24, 25, 48, ...)
  can hold one player with ADP under 24, three under 48, and so on.
- **Lineups.** Each week's best lineup is part of the model, so depth for byes and injuries is valued.
- **Tiebreaks** are solved in order: the first target is held at its best while the next is maximised.
- **Fluid ADP** asks for the best single draft day. The search solves blocks of consecutive days
  with every player's best ADP in the block (an upper bound), and splits a block only when its
  roster is not legal on any one real day. One-day blocks are exact, so the answer is exact.
- Every answer is re-checked with a plain lineup scorer and pick-by-pick legality check
  (`bbteams/lineup.py`); the tests compare the solver with brute force on small random problems.

## Running it

```
py scripts/get_data.py --seasons 2022 2023 2024 2025   # Underdog downloads: 1.9, 4.8, 5.2, 5.1 GB
py scripts/run.py --workers 4                          # every case; finished cases are skipped
py scripts/report.py                                   # results/summary.csv and results/REPORT.md
py scripts/site.py                                     # docs/teams_data.js for the page
py -m pytest                                           # tests
```

- `get_data.py` downloads (resumable), reduces each Underdog file to daily ADP counts, and deletes
  the raw file unless `--keep-raw`. After each season read `data/processed/season_{season}/review.csv`
  (unmatched names, doubtful matches, top scorers who were not draftable). Fix a wrong or missing
  match in `data/aliases.csv` (season may be blank) and re-run `get_data.py` for that season.
- `run.py` options: `--seasons`, `--modes final fluid`, `--rules strict fall1`, `--slots`,
  `--objectives week17 weeks15_17 season`, `--workers`, `--redo`.
- Timing (2021, one core): final ADP 1.5-4 s a case; fluid 2-4 s for week 17 and weeks 15-17,
  about 80 s for the full season. Whole run: about 5 hours on one core.
- Memory: both scripts limit numpy's BLAS to one thread. With its default (a buffer per core) each
  process committed about 530 MB on an 8-core machine and a 6-worker run ran the PC out of memory;
  now it is about 80 MB a process before data, 150-250 MB while solving. The reduce step reads
  500,000 CSV rows at a time.

Results: `results/{season}/{mode}_{rule}/{target}_slot{NN}.json` with the 18 picks (round, pick, ADP),
every player's weekly points, the weeks each one started and the draft day (fluid).

## Known limits

- ADP is an average: a real draft can go either way. The +1 round rule shows how much that matters.
- 2020 ADP is estimated from rounds (to within about half a round).
- 2008-2019 ADP comes from FFC mock drafts (not best ball, PPR or standard before 2018), taken in
  the last day or two before the season. Their lists end around pick 160, so in rounds 14-18 every
  unlisted player on a week-1 roster counts as available (shown as "not in ADP list"); in an
  18-round draft some of them would have gone before those picks.
- Weekly points use nflverse's final stats; Underdog occasionally kept a pre-correction number
  (seen only in 2022, at most 2 points).
- Final-ADP pool: a player nobody drafted in the last 7 days of BBM is treated as not draftable.
