# Changelog

## 2026-12-24: the model written out as equations

- README, "How the search works": new subsection "The model as equations" with the data,
  variables, objective, constraints, tiebreak stages, the fluid-ADP bound, and what kind of problem
  it is (a 0-1 MILP; monotone submodular maximisation over a matroid, NP-hard in general, with a
  tight LP relaxation). No code or results changed.

## 2026-12-23: 2024 final ADP from Aug 31 (owner call)

- **A BBM day now counts only when 10 or more drafts started on it** (`bbteams/build.py`, test
  `tests/test_days.py`). Picks are dated by pick time, so slow drafts still finishing had made
  Sep 1-3, 2024 into draft days although no BBM V draft started after Aug 31. Only 2024 changes:
  final ADP now comes from Aug 31 (was Sep 3) and its fluid days end on Aug 31 (125 days, was 128).
  Against the ADP shown in the last drafts, 2 players are now more than 3 picks off (was 18);
  13 more players are in the final pool, at pick 216 (drafted in late August, more than 7 days
  before Sep 3; one of them, Kayshon Boutte, is now on 20 of the 24 final week-17 teams).
- **All 144 2024 cases re-solved** (all certified). Every best-slot score is unchanged: strict
  227.78 / 651.56 / 2813.28, +1 round 231.08 / 661.46 / 2906.48 (week 17 / weeks 15-17 / season).
  - Week 17: all 24 final scores the same; 20 teams changed on the tiebreak stages (Kayshon Boutte
    for Jonnu Smith in each).
  - Weeks 15-17: two slots 0.6 lower. Chase Brown's ADP fell from 102.2 to 101.7, so strict slot 6
    can no longer take him at pick 102, nor +1 round slot 7 at pick 114.
  - Season: strict slot 2 +0.54, slot 3 +13.3, slot 6 -12.2; +1 round slot 7 -5.5, slot 10 +0.7,
    slot 11 +4.92.
  - Fluid: only the three teams dated Sep 3 move, to Aug 31, with the same team and score.
  - Chuba Hubbard, on all 72 final teams, now has ADP 144.4 (was 141.7).
- The review data were re-run for 2024 (`reviews/METHOD_REVIEW.md`, update note at the top): the
  final strict season median is now 1 in 12 (was 1 in 11); the README's luck table follows.
- The page's Method view states the day rule, and its first known limit now says "+1 round" is a
  ceiling, as the README does.

## 2026-12-23: solver review (no published stage value changes)

Full write-up: `reviews/OR_REVIEW.md`.

- **Every published answer is optimal under Underdog's lineup rule.** All 1,728 result files are
  optimal with zero gap, and the plain re-check scores every one exactly as the solver did; 27
  sampled cases were re-solved with a different formulation (players assigned to picks, lineups
  that fill every slot), HiGHS 1.13 and, for fluid ADP, day by day: all match.
- **Fixed, none of which changed a published answer:**
  - The model could leave a slot empty rather than start a negative score, while Underdog starts
    him, so on some inputs it could pick the wrong team (a two-player example is now a test). Every
    answer is now certified against Underdog's rule, with an exact model as the fallback.
    `run.py` used to accept a re-check below the solver's value.
  - The fluid search compared floating-point stage values from different solves; values are now
    re-scored and snapped to the 0.02-point grid.
  - A fluid run with `--time-limit` could return a non-optimal answer labelled optimal; it now
    stops with an error.
- **Fluid search about twice as fast on full-season targets** (8 slowest cases: 813 s to 385 s):
  LP bounds before each block's MILP, an incumbent, and blocks cut where their team stops being
  legal. Final-ADP cases are unchanged: the time is in HiGHS's root cuts, and nothing tried
  (HiGHS 1.13, cutoffs, MIP starts, dominance, CP-SAT) beat it.
- At exact ties the reported team and day are the solver's choice, and the published code does not
  always repeat its own choice. `run.py` now keeps the earlier team and day on a re-run
  (`--no-hints` turns this off); new options `--out` and `--no-hints`; result files get
  `certified`, `lineup_model` and `milps`. No re-run is needed.

## 2026-12-23: the page rebuilt; tied best slots

- **New page** (`docs/index.html`, `docs/app.js`; `reviews/UI_REVIEW.md`): Team, All seasons,
  Compare, Players and Method views, the whole state in the link (old links still open). Draft
  board of every slot's best team, weekly lineups, a season x slot heatmap, light and dark themes,
  phone layout, every term defined. Targets, modes and rules come from the data. The data file is
  0.88 MB (was 1.65) and the same results give the same bytes.
- **Tied best slots.** The best slot now wins on the target, then on the tiebreaks, and every slot
  level on all stages is named, on the page and in `results/REPORT.md`. The report used to name the
  lowest slot on the target alone (2024 week 17, final strict: slot 3; now slots 4, 5, 6, which
  also win weeks 15-16). No team changed.
- `tests/site_smoke.js` (Node) renders all 1,728 cases and every view against the real data and
  re-adds every lineup; `tests/test_site.py` checks the page data matches `results/`.

## 2026-12-23: method review (no published team changes)

Owner: use several agents to improve the method and the page, and evaluate the algorithm with
current data-science and operations-research methods. Full write-up: `reviews/METHOD_REVIEW.md`.

- **How realistic each team is**, from the 840-3,997 real BBM drafts at the close of 2021-2025:
  the chance each published team could really have been drafted from its slot
  (`bbteams/availability.py`, a draft simulator that reproduces every player's real availability
  within about 0.01; `reviews/data/luck.csv`). Final strict: median 1 in 4 (week 17), never below
  1 in 75. +1 round: around 1 in 10^7, and 5-20% of its teams use a pick no real draft left open.
  README: "+1 round" is now described as a ceiling, not a typical draft.
- **Availability rules from the drafts:** p50 and p80 (a player can be taken while half / four in
  five of the drafts still had him), solved for 2021-2025 final ADP into `results_alpha/`
  (`scripts/run_alpha.py`; 360 cases, about 8 minutes). Not on the page.
- **Chance-constrained prototype** (`bbteams/chance.py`): the best team whose whole draft plan works
  with at least a given chance. 2024 full season: a 10% plan beats the strict team on points (+32)
  and on chance (7.5% against 3%).
- Sensitivity (slack 0-24, exact mean pick, the 2020 round method, FFC-style short lists), draft slot
  tests (week 17: no slot effect; every season has tied best slots), near-optimal teams, the value
  of each pick, and the real finalists against the optimum: all in the review.
- Found: 2024's final ADP comes from Sep 3, after the last draft started on Aug 31 (README, Known
  limits). Not changed: owner decision.
- `scripts/method_review.py` rebuilds every table; `tests/test_availability.py` adds 11 tests.

## 2026-12-22 (late night): 2026 ADP on 131 of 136 days

- **rosterOS-data added as a 2026 ADP source** (owner: look for old Underdog ADPs in best-ball data
  projects). github.com/rosterOS-admin/rosterOS-data saved Underdog's board for the "2026 Season"
  slate every day at 13:00 UTC from Apr 15 to Sep 28. On the 40 days that also have an Underdog
  export, every ADP it lists equals the export's to the tenth; its Sep 9 list equals the closing
  ADP. It now fills 88 days, so fluid ADP has 131 of the 136 draft days (was 82). Its scraper skips
  players Underdog lists as fullbacks (Juszczyk and five others at ~216), so they are out of the
  pool on its days, and from Aug 5 it writes a bare "216" for Ricky Pearsall, whom Underdog had
  pulled: read as no ADP. Its files before Apr 28 repeat one list (not used). Raw files are
  downloaded from a pinned commit (`ud_rosteros`) and not committed.
- The price dashboard's copies now fill no day. Each of its 38 checkable days equals Underdog's
  list of the same day (9) or the day before (29) for every player: it ran a day late, so the
  rosterOS copy also fixes the dates. A copy that repeats an earlier day is dropped and the day
  falls to its next source (rosterOS's Jun 18 and Aug 31 - Sep 2; no source has a different list).
- 2026 matches 534 players (was 489): the rosterOS days include players at 216, whom the
  dashboard days left out. Underdog's free agent "Joe Reed" (216, Aug 20-22) would have matched
  Ja'Seem Reed by last name and initial; `data/aliases.csv` now takes player_id `none` for a name
  that must match nobody. Results do not change until 2026 is run after week 17.

## 2026-12-22 (night): 2026 ADP; every lost fumble counts

- **2026 ADP set up** (owner: it is in the best-ball price/arbitrage work). Underdog has not
  released BBM VII picks, so 2026 uses Underdog's own displayed ADP on its "2026 Season" slate, one
  list a day: 42 days of Underdog rankings exports the owner saved (146 copies in several folders,
  collected and de-duplicated by `scripts/gather_ud_exports.py`), the closing ADP from Underdog's
  stats API (Sep 9; it equals the ADP shown in the owner's Sep 9 drafts for all 233 players in
  them), and 39 days from the price dashboard's history (`ud_adp_history.csv`: a public Google
  Sheet's copy of Underdog's ADP, plus one export copy). 49 dashboard days were stale copies of an
  earlier day and are dropped; on the dashboard days nobody at 216 is in the pool (it writes 216 for
  "no ADP" too). 82 draft days in all; `data/processed/adp/ud_2026_days.csv` lists each. Source `ud`
  in `bbteams/adp_sources.py`, tests `tests/test_ud_snapshots.py`. The arbitrage repo's March-April
  lists are the pre-NFL-draft 20-round slate and are not used; FantasyPros' ECR history in FF
  Starters is expert rankings, not ADP.
- 2026 built through week 15: 489 players with an ADP matched; the 165 unmatched names have no 2026
  stats (released, injured). Travis Hunter is a CB in nflverse again: override added. Positions are
  the draft room's slot (Kyle Juszczyk FB -> RB, Connor Heyward FB -> TE).
- **2026 week 17 is Dec 31 - Jan 4** (not Dec 25-28 as written before). `run.py` now skips a season
  until nflverse has every team's week 17 (2022 counts: its week 18 exists, though Bills-Bengals
  never finished week 17) and re-downloads an unfinished season's stats when the copy is 12 h old.
- **Scoring fix: every lost fumble is -2**, kick and punt returns included (nflverse
  `fumbles_lost_total`; it was rushing + receiving + sack fumbles only). Found by comparing with
  Underdog's season points from its stats API (`scripts/validate_scoring.py` now does this):
  2025 weeks 1-17, 544 of 546 players exact (was 522); 2026 weeks 1-15, 547 of 548 (was 524). The
  week-17 finals check stays exact (it now skips defenders who share a finalist's name). The change
  lowers 31-62 player-weeks a season and raises none, so only the 753 cases with an affected player
  on the roster were re-solved (any other team keeps its score and stays optimal). 180 cases scored
  lower, 23 rosters changed; 16 of the 144 headline numbers fell by 2-6 points (full season and
  weeks 15-17 in 2012, 2014-2016, 2022; e.g. 2015 full season, final strict: 3026.32 -> 3020.32).
  No week-17 headline changed. All 1,728 cases optimal; fluid >= final and +1 round >= strict hold
  on all 648 combinations.

## 2026-12-22 (evening): first run, GitHub, the page

- Published at github.com/pjmerica/optimatization (owner: new repo, public). Raw downloads are not
  committed (`.gitignore`); processed ADP, points and results are.
- **FFC gaps fixed.** The first 2012 week-17 team had Adrian Peterson, Marshawn Lynch and Jimmy
  Graham as "not in ADP list", i.e. free at any pick: FFC's 2012 PPR list has 92 players. Missing
  players now take their ADP from FFC's other formats (`FFC_FILL`, test `tests/test_ffc_fill.py`).
  2010-2013 and 2017-2019 changed and were re-run; 2008-2009 and 2014-2016 are byte-identical.
  2012's best week-17 team (final ADP, strict) went from 245.24 with three free stars to 237.82.
- **Memory.** The first run (6 workers plus the 2022-2025 download) ran the PC out of commit
  memory (it had ~3 GB free) and crashed both jobs. numpy's BLAS is now one thread per process
  (530 MB -> 80 MB) and the BBM reduce step reads 500,000 rows at a time (was 2,000,000).
- 2022-2025 built (BBM III-VI). Aliases: Jody Fortson = Joseph Fortson (any position: Underdog had
  him at WR in 2021, TE from 2022), Zonovan Knight = Bam Knight, Nathan Carter = Nate Carter.
- **Positions.** Travis Hunter (2025, 56,044 BBM VI picks) was missing: nflverse files him as a CB,
  and only QB/RB/WR/TE/FB stats were read. nflverse keeps a player's latest position, so Jordan
  Thomas (TE 2018-2020, later LB) and five others in 2009-2019 had lost their offensive points too.
  New `data/position_overrides.csv` and review check `offense_under_other_position` (it flags all
  of them when the overrides are switched off). 2009, 2011, 2018-2021 and 2025 re-run.
- The page: `docs/index.html` + `scripts/site.py` (GitHub Pages from `docs/`).
- **Run complete: 1,728 cases** (18 seasons final ADP, 2020-2025 fluid; strict and +1 round; 3 targets;
  12 slots). Every stage solved to optimality, no open picks. Checks: fluid >= final and +1 round >=
  strict on all 648 season/target/slot combinations. Fluid cases: median 4.6 s, slowest 209 s.

## 2026-12-22

- Project started. Owner decisions: targets week 17, weeks 15-17 and full season (weeks 1-17);
  week-17 ties broken by weeks 15-16 then 1-14; final and fluid ADP; strict and +1 round; all seasons.
- Exact mixed-integer model with lexicographic tiebreaks; block search for fluid ADP (2021 slot 1
  week 17 fell from 163 s with one binary per day to 3.8 s, same answer).
- Underdog scoring confirmed against BBM finals and semifinal files, including return and
  fumble-recovery TDs (6 each). 2022 week 17 Bills-Bengals partial game added from Underdog's numbers.
- Name matching: exact names first; nickname and initial fallbacks only for players no exact name
  claimed ("Michael Thomas" had taken Mike Thomas; "Cade Johnson" Collin Johnson; "Antonio
  Williams" Avery Williams). Alias: Robby Anderson = Robbie Chosen (nflverse uses his current name).
- More aliases from the 2008-2019 review: Carnell = Cadillac Williams, Beanie = Chris Wells,
  Charles Johnson = nflverse's "Charles D. Johnson".
- 2008-2019 pool: each team's first game week, not the file's (2017: Tampa Bay and Miami opened in
  week 2 after Hurricane Irma, and their whole rosters had been left out, e.g. Chris Godwin);
  practice squads and cuts excluded.
- 2020: players only ever taken in round 18 get ADP 216; before, picks 211-216 could never be filled.
- Data built: 2021 (BBM II), 2020 (BBM I), 2008-2019 (FFC). Not yet: 2022-2025 (17 GB of Underdog
  files, waiting for the owner's machine), 2026 (no ADP source chosen; week 17 not played).
- Not run yet ("the sim"): owner's machine busy. Smoke tests only (single cases, nothing saved).
