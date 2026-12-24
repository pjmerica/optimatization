# Best Best Ball Teams Ever

The best team anyone could have drafted in each season of Underdog Best Ball Mania, with
hindsight: the 18 picks that score the most under best-ball lineups, where every pick had to be a
player still available at that pick according to ADP.

Answered for every season 2008-2025, all 12 draft slots, three targets, two ADP modes and two
availability rules. 2026 is set up (its ADP below) and runs once week 17 (Dec 31 - Jan 4) is in
nflverse's stats.

**See the teams: https://pjmerica.github.io/optimatization/** (built from `results/` by `scripts/site.py`).

### The page

`docs/` (no build step, no outside files, works offline). Five views, each a shareable link:

- **Team**: one season's best team for a target, ADP mode, rule and draft slot; all 12 slots with
  their gap to the best; the best-ball lineup each week; the roster (pick, ADP, pick minus ADP,
  points, weeks started); an 18 x 12 draft board of every slot's own best team.
- **All seasons**: season x slot heatmap of the target score, best slots starred; every ADP mode and
  rule side by side.
- **Compare**: any two teams: week windows, weekly chart, roster differences.
- **Players**: in how many of each season's best teams a player appears.
- **Method**: targets, ADP modes, rules, every term, scoring and known limits.

The best slot wins on the target, then on the tiebreaks; slots level on every stage are all marked
best, on the page and in `results/REPORT.md`. `py scripts/site.py` rebuilds `docs/teams_data.js`
from `results/` (layout in its docstring; the same results give the same bytes). A new rule's label
goes in `RULE_TEXT` in `site.py`. `py -m pytest` checks that the page data matches `results/` and,
with Node installed, renders every case and view (`tests/site_smoke.js`). Screenshots:
`py reviews/ui/shots.py`.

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
| Fumble lost (any: returns too) | -2 |
| Return TD, fumble-recovery TD | 6 (return yards score nothing) |

Checked against Underdog's own per-player points (`scripts/validate_scoring.py`): every started
player in the 2021-2025 BBM finals (week 17) matches exactly, except 2022 stat corrections of
0.1-0.4 points (one of 2) where Underdog kept the original number. Underdog's stats API still
serves each closed season slate with every player's season points: 2025 weeks 1-17, 544 of 546
players exact; 2026 weeks 1-15, 547 of 548. That check found that Underdog takes 2 points for every
lost fumble, kick and punt returns included (nflverse `fumbles_lost_total`); until 2026-12-22 only
rushing, receiving and sack fumbles counted here (522 of 546 exact). Return and fumble-recovery TDs
were confirmed from the semifinal files (Rashid Shaheed 2025 week 16: 3.1 + 6; Rex Burkhead
2022 week 16: 1.7 + 6). The 2022 week 17 Bills-Bengals game (suspended in the first quarter)
counted on Underdog; nflverse has no stats for it, so Underdog's numbers for it are in
`data/points_overrides.csv`.

Weekly stats: nflverse `stats_player_week_{season}.csv`.

## ADP by season

| Seasons | Source | Final | Fluid | Who could be drafted |
|---|---|---|---|---|
| 2021-2025 (BBM II-VI) | Underdog's pick-by-pick releases: the ADP Underdog displayed (`projection_adp`) on every pick, median per day | ADP on the last day on which 10+ drafts started (2024: Aug 31, see Known limits) | ADP on each day on which 10+ drafts started (May-Sept, ~130 days) | Drafted at least once in BBM. A player's ADP on a day is his ADP on the nearest day he was drafted, within 7 days; otherwise he was not in the pool that day |
| 2020 (BBM I) | Underdog's BBM I release, which has only the **round** each player went in | ADP **estimated**: 12 x (average round - 1) + 6.5, from the drafts within 3 days; players only ever taken in round 18 get 216 (Underdog's own cap) | Same, per day (~56 days) | Drafted at least once in BBM I (James Robinson and Myles Gaskin never were) |
| 2018-2019 | Fantasy Football Calculator half-PPR mock drafts, 12 teams | Their final ADP | - | FFC list, plus anyone on a 53-man roster or reserve list in his team's first game week, with ADP "undrafted" (available at any pick). Practice squads are left out: nflverse barely records them before ~2016, and no BBM II team ever drafted Cyril Grayson, a practice-squad player |
| 2010-2017 | FFC **PPR** (no half-PPR before 2018) | as above | - | as above |
| 2008-2009 | FFC **standard** scoring (no PPR before 2010) | as above | - | as above |
| 2026 (BBM VII) | Underdog's displayed ADP on its "2026 Season" slate (BBM VII and its sister 18-round contests), one list a day; no pick-by-pick release yet | Underdog's ADP when drafting closed (Sep 9), from its stats API | 131 of the 136 days, Apr 27 - Sep 9 (below) | Players with an Underdog ADP that day. Underdog caps ADP at 216; "-" (no ADP) = not in the pool, as in the BBM files |

**2026 days.** Each day takes the best source that has it (`data/processed/adp/ud_2026_days.csv`
lists, for each of the 136 days, every source tried and why any was dropped):

1. Underdog's rankings export, saved by the owner: 42 days. Every copy on the PC was collected and
   de-duplicated by `scripts/gather_ud_exports.py`, and each is dated by when it was first saved.
2. Underdog's stats API for the closed slate: the closing ADP (Sep 9). It equals the ADP shown in
   the owner's Sep 9 drafts to the tenth for all 233 players in them.
3. [rosterOS-data](https://github.com/rosterOS-admin/rosterOS-data), a public repo that saved the
   slate's board every day at 13:00 UTC (9 am ET), April 15 to September 28: 88 days. Downloaded
   by `bbteams/adp_sources.ud_rosteros` from its last snapshot commit; the raw files are not
   committed here (the repo gives no license). Checked against the 40 days that also have an
   export (Apr 28 - Aug 23): every ADP it lists equals the export's, to the tenth, on every one of
   those days, although the exports were saved between 10 am and midnight; its Sep 9 list equals
   the closing ADP. Its scraper skips players Underdog lists as fullbacks (Kyle Juszczyk, Hunter
   Luepke, Reggie Gilliam, Ben Mason, Patrick Ricard, Riley Nowakowski) and, before May 21, Eli
   Heidenreich, all at 215.8-216: on its days they are not in the pool (stricter, never looser;
   Juszczyk's best 2026 week so far is 9.7 points, Heidenreich has none). Its files before Apr 28
   repeat one list and are not used. From Aug 5 its scraper writes a bare "216" (Underdog writes
   "216.0") for Ricky Pearsall, whom Underdog had pulled from the board ("-"): read as no ADP.
4. The owner's best-ball price dashboard (`ud_adp_history.csv`): a copy of an Underdog export and
   a daily pull of a public Google Sheet's "UD ADP" column. Before rosterOS was added it filled 39
   days; it now fills none. Checked against the days above, each of its 38 checkable days equals,
   for every player, Underdog's list of the same day (9 days) or of the day before (29): it copied
   Underdog exactly but usually a day late. It writes 216 both for Underdog's 216 and for "no ADP",
   so on its days nobody at 216 would be in the pool.

A copy (rosterOS or the dashboard) that repeats 90%+ of an earlier day's (player, ADP) pairs is
dropped and the day falls to its next source; two real days share at most 48%. rosterOS repeats
the day before on Jun 18 (= Jun 17) and Aug 31 - Sep 2 (= Aug 30), and no other source has a
different list for those days. The dashboard's Sep 1 and Sep 2 also hold Aug 30's list, so Underdog itself probably did not
update over Aug 31 - Sep 1. A repeated day cannot give a different team; if Underdog did update,
those days are missing. Jun 30 has no source (rosterOS has no file for it or Jul 1; Jul 1 has an
export). Days with a list: 131 of 136.

Underdog's ADP changes about once a day: exports saved from 10 am to nearly midnight equal the
9 am copy, and the owner's own BBM VII drafts (26, ADP as the draft extension recorded it) show
exactly the list of their draft date (13) or of the day before (9; the draft date looks like UTC,
so an evening draft carries the next date); 4 match neither. The owner's drafts in other contests
on the slate, mostly The Little Dalmatian, often match no day's list at all, so those contests
probably show an ADP of their own. A stale list is far off: the Aug 23 export against the Sep 9
drafts is off by a median 2.9 picks.

FFC's archive for a year holds only its last day or two of mock drafts, and one format's list can
have holes: 2012 PPR lists 92 players and misses Jimmy Graham, Marshawn Lynch and Adrian Peterson.
A player missing from the season's format takes his ADP from FFC's other formats (half-PPR, then
PPR, then standard; column `fill_from` in `data/processed/adp/ffc_{season}.parquet`). Filled:
2012 47 players, 2017 16, 2013 12 (Le'Veon Bell), 2019 6, 2011 4, 2010 and 2018 one each.

Seasons before 2021 had 16 games; "week 17" there is the last regular-season week (BBM I's final was
week 16).

## How realistic is each team?

Checked against the real drafts in `reviews/METHOD_REVIEW.md` (2026-12-23). For 2021-2025,
Underdog's pick-by-pick files show where every player went in every BBM draft. From the drafts at
the close of drafting (840-3,997 a season), each published team gets the chance that it could really
have been drafted from its slot, every player still on the board at his pick (simulated drafts that
reproduce each player's real availability; `reviews/data/luck.csv`). Median over the 60 teams of
each group:

| Published teams, 2021-2025 | Week 17 | Weeks 15-17 | Season |
|---|---|---|---|
| Final ADP, strict | 1 in 4 | 1 in 4 | 1 in 12 |
| Final ADP, +1 round | 1 in 10^7 | 1 in 10^6.6 | 1 in 10^9 |
| Fluid ADP, strict | 1 in 28 | 1 in 9 | 1 in 45 |
| Fluid ADP, +1 round | 1 in 10^11 | 1 in 10^10 | 1 in 10^12 |

- **Strict ADP is realistic.** At his ADP a player was still on the board in 55-70% of drafts
  (median by round), and no final strict team is below 1 in 75.
- **+1 round is a ceiling, not a typical draft.** Twelve picks past his ADP a player from rounds 1-4
  was still there in almost no drafts (median 0%), later rounds in 2-22%. 97-100% of the final
  +1 round teams are below 1 in 100, and 5-20% use a player at a pick that no draft in the window
  left open (2022 week 17, slot 3: Davante Adams, ADP 10.6, at pick 22; 0 of 1,783 drafts).
- **Rules taken from the drafts.** "A player can be taken while at least half (p50) / four in five
  (p80) of the drafts still had him" are solved for 2021-2025 final ADP in `results_alpha/` (not on
  the page). p50 is about strict: +0.2 points at week 17 on average and the same best week-17 score
  in every season. p80 costs 1.8 points at week 17 and 29 over the season; its teams come together
  about half the time.
- **Draft slot hardly matters for week 17.** In every season 2008-2025 two or more slots tie for the
  best final-strict week-17 score (in 5 seasons all 12 do); the tiebreaks then separate most of them.
  Weeks 15-17 do depend on the slot, but no slot wins consistently.
- **The best team is one of several close ones:** 4-9 different week-17 starting groups within 1%
  of the best, 30 or more for weeks 15-17.
- **Real finalists** reached 72-89% of the strict week-17 best: the best real BBM final scored
  201.8 / 161.7 / 195.6 / 201.7 / 187.9 in 2021-2025 against 246.2 / 223.2 / 220.2 / 227.8 / 220.7.

## How the search works

Each case (season, ADP mode, rule, slot, target) is a mixed-integer program solved exactly with
HiGHS (`bbteams/model.py`):

- **Draft legality.** With picks p1 < ... < p18, a roster can be drafted exactly when, for every i,
  at most i-1 of its players have ADP (+ slack) below p_i. So slot 1 (picks 1, 24, 25, 48, ...)
  can hold one player with ADP under 24, three under 48, and so on.
- **Lineups.** Each week's best lineup is part of the model, so depth for byes and injuries is valued.
- **Tiebreaks** are solved in order: the first target is held at its best while the next is maximised.
- **Negative scores.** The model may leave a slot empty rather than start a negative score, which
  can only make a team look better than Underdog scores it (Underdog fills every slot it can). So
  every answer is re-scored with Underdog's rule; if the two agree in every stage, no other team
  can beat it (`"certified": true` in the result file). Otherwise the case is solved again with an
  exact model that forces the starters (`"lineup_model": "exact"`). All published cases certify.
- **Fluid ADP** asks for the best single draft day. The search works on blocks of consecutive days,
  each solved with every player's best ADP in the block (an upper bound for every day in it). A
  block is first bounded by its LP relaxation and solved as a MILP only when that bound is the best
  open one; any team legal on a real day becomes the incumbent, and blocks that cannot beat it are
  dropped. A block whose team is legal on none of its days is cut where that team becomes illegal
  in every part. The reported day is the latest day the team is legal on, or, on a re-run that
  finds the same team, the day reported before.
- **Ties.** Every score is a multiple of 0.02 points, so stage values are compared on that grid.
  When two teams or days tie on every stage, which one is reported is the solver's choice; a re-run
  keeps the earlier one.
- Every answer is re-checked with a plain lineup scorer and pick-by-pick legality check
  (`bbteams/lineup.py`); the tests compare the solver with brute force on small random problems.
  `reviews/OR_REVIEW.md` (2026-12-23) audits each step and re-solved 27 sampled cases with a
  different formulation and HiGHS version, day by day for fluid ADP: all match.

### The model as equations

**Data.** Players $`j \in J`$ (367-515 a season) with position $`\mathrm{pos}(j)`$; $`s_{jw}`$
= Underdog points of player $`j`$ in week $`w`$; $`a_j = \mathrm{ADP}_j + \sigma`$ with
$`\sigma = 0`$ (strict) or $`12`$ (+1 round), so player $`j`$ can be taken at overall pick $`p`$
only if $`p \le a_j`$; the slot's picks $`p_1 < \dots < p_{18}`$; lineup slots
$`c_{\mathrm{QB}} = 1, c_{\mathrm{RB}} = 2, c_{\mathrm{WR}} = 3, c_{\mathrm{TE}} = 1`$ plus one
FLEX (RB/WR/TE).

**Variables.** $`x_j \in \{0,1\}`$: draft player $`j`$. $`y_{jw}, f_{jw} \in [0,1]`$: player
$`j`$ starts at his position, or at FLEX, in week $`w`$ (only for players who scored above 0 that
week; see "Negative scores" above).

**Objective**, for the target's weeks $`T`$ ($`\{17\}`$, $`\{15,16,17\}`$ or $`\{1,\dots,17\}`$):

```math
\max \; \sum_{w \in T} \sum_{j \in J} s_{jw} \, \bigl( y_{jw} + f_{jw} \bigr)
```

**Constraints:**

```math
\begin{aligned}
&\textstyle\sum_{j} x_j \le 18 && \text{18 players} \\
&\textstyle\sum_{j \,:\, a_j < p_i} x_j \le i - 1 && i = 1, \dots, 18 \quad \text{(draft check)} \\
&\textstyle\sum_{j \,:\, \mathrm{pos}(j) = P} y_{jw} \le c_P && \text{every week } w \text{ and position } P \\
&\textstyle\sum_{j \,:\, \mathrm{pos}(j) \in \{\mathrm{RB},\mathrm{WR},\mathrm{TE}\}} f_{jw} \le 1 && \text{every week } w \\
&y_{jw} + f_{jw} \le x_j && \text{every } j, w
\end{aligned}
```

The draft check counts the players gone before your $`i`$-th pick: you have made only $`i-1`$
picks by then. By Hall's marriage theorem the 18 counts are also enough. Equivalently, sort the
roster so that $`a_{(1)} \le \dots \le a_{(18)}`$; it can be drafted exactly when
$`a_{(k)} \ge p_k`$ for every $`k`$. Each week's lineup is an assignment problem with a totally
unimodular matrix, so $`y`$ and $`f`$ come out 0 or 1 without being declared integer.

**Tiebreaks** are lexicographic: with stage objectives $`F_1, F_2, \dots`$ (week 17: $`\{17\}`$,
then $`\{15,16\}`$, then $`\{1,\dots,14\}`$),

```math
z_1^\ast = \max F_1(x), \qquad z_2^\ast = \max \bigl\{ F_2(x) : F_1(x) \ge z_1^\ast - 0.005 \bigr\}, \qquad \dots
```

(scores are multiples of 0.02, so 0.005 lets no worse value through).

**Fluid ADP** needs one day $`d`$ on which the draft check holds with $`a_{jd}`$. A block $`B`$ of
days is solved with $`\bar a_j(B) = \max_{d \in B} a_{jd}`$, an upper bound for every day in it;
see the fluid bullet above for the search.

**What kind of problem it is.** A 0-1 mixed-integer linear program. Its two halves are classic
easy problems: the draft is scheduling with deadlines (bipartite matching of players to picks) and
each week's lineup is an assignment problem. The difficulty is that one roster serves every week.
Written as a set function of the roster $`S`$,

```math
\max_{S \in \mathcal{I}} F(S), \qquad F(S) = \sum_{w \in T} \; \max_{\text{lineup } L \subseteq S} \; \sum_{j \in L} s_{jw}
```

$`F`$ is monotone and submodular (best ball has diminishing returns: another good WR adds little
in weeks your WR slots were already full), and the draftable rosters $`\mathcal{I}`$ form a
matroid. Maximising a submodular function over a matroid is NP-hard in general (maximum coverage
is a special case), so greedy drafting has no guarantee. It solves fast here because the LP
relaxation is tight: within 0.4% of the answer for full-season targets and exact for week 17 and
weeks 15-17. HiGHS's branch and bound (LP bound, cutting planes, branching on a fractional
$`x_j`$, pruning) stops only at a zero gap, which is the proof that no team scores more.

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
  match in `data/aliases.csv` (season may be blank; player_id `none` = the name matches nobody)
  and re-run `get_data.py` for that season.
- `run.py` options: `--seasons`, `--modes final fluid`, `--rules strict fall1`, `--slots`,
  `--objectives week17 weeks15_17 season`, `--workers`, `--redo`, `--out DIR` (write to DIR instead
  of `results/`, for a test run), `--no-hints`. Fluid cases start from the case's earlier answer
  and from teams already found for related cases, so a re-run keeps the earlier team and day among
  exact ties; `--no-hints` ignores earlier results. Neither changes a stage value. It skips a
  season until nflverse has every team's week 17 (the cached stats file of an unfinished season is
  re-downloaded when it is 12 hours old).
- 2026: the ADP is already in `data/processed/adp/ud_2026_daily.parquet`. After week 17:
  `py scripts/get_data.py --seasons 2026`, check its `review.csv`, then
  `py scripts/run.py --seasons 2026 --workers 4`, `report.py`, `site.py`. To rebuild the ADP from
  the raw files: `py scripts/gather_ud_exports.py --season 2026 --sheet <ud_adp_history.csv> <folders>`.
- Timing (one core): final ADP a median 1.2 s a case (at most 18 s); fluid 1-4 s for week 17 and
  weeks 15-17. The published full-season fluid cases took a median 23 s (at most 209 s); the
  current search takes about half that on the slowest ones. Whole run: about 1.5-2 hours.
- Memory: both scripts limit numpy's BLAS to one thread. With its default (a buffer per core) each
  process committed about 530 MB on an 8-core machine and a 6-worker run ran the PC out of memory;
  now it is about 80 MB a process before data, 150-250 MB while solving. The reduce step reads
  500,000 CSV rows at a time.

Results: `results/{season}/{mode}_{rule}/{target}_slot{NN}.json` with the 18 picks (round, pick, ADP),
every player's weekly points, the weeks each one started and the draft day (fluid).

## Known limits

- ADP is an average: at his ADP a player was still there in 55-70% of real drafts, and a round
  later almost never in rounds 1-4. "+1 round" is a ceiling, not a typical draft (see "How
  realistic is each team?").
- BBM picks are dated by pick time, so slow drafts still finishing fill days after the last draft
  started. A day counts only when 10 or more drafts started on it. This matters only in 2024: the
  last BBM V draft started Aug 31, and Sep 1-3 held only late picks of slow drafts. Until
  2026-12-23 they counted, and 2024's final ADP came from Sep 3 (18 players more than 3 picks from
  the ADP shown in the last drafts; from Aug 31, 2; other seasons 4-12).
- 2020 ADP is estimated from rounds (to within about half a round).
- 2008-2019 ADP comes from FFC mock drafts (not best ball, PPR or standard before 2018), taken in
  the last day or two before the season. Their lists end around pick 160, so in rounds 14-18 every
  unlisted player on a week-1 roster counts as available (shown as "not in ADP list"); in an
  18-round draft some of them would have gone before those picks.
- Weekly points use nflverse's final stats; Underdog occasionally kept a pre-correction number
  (seen only in 2022, at most 2 points).
- Final-ADP pool: a player nobody drafted in the last 7 days of BBM is treated as not draftable.
- 2026: the ADP numbers are the same kind as 2021-2025 (what the draft room showed, which BBM's
  `projection_adp` records), but the pool is everyone with an Underdog ADP that day rather than
  everyone drafted in BBM within 7 days. Fluid has 131 of the 136 draft days: 42 exports, 88
  rosterOS copies (which leave out the fullbacks at ~216, see above) and the close.
