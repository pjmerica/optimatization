# Changelog

## 2026-12-22 (evening): first run, GitHub, the page

- Published at github.com/pjmerica/optimatization (owner: new repo, public). Raw downloads are not
  committed (`.gitignore`); processed ADP, points and results are.
- **FFC gaps fixed.** The first 2012 week-17 team had Adrian Peterson, Marshawn Lynch and Jimmy
  Graham as "not in ADP list", i.e. free at any pick: FFC's 2012 PPR list has 92 players. Missing
  players now take their ADP from FFC's other formats (`FFC_FILL`, test `tests/test_ffc_fill.py`).
  2010-2013 and 2017-2019 changed and were re-run; 2008-2009 and 2014-2016 are byte-identical.
- **Memory.** The first run (6 workers plus the 2022-2025 download) ran the PC out of commit
  memory (it had ~3 GB free) and crashed both jobs. numpy's BLAS is now one thread per process
  (530 MB -> 80 MB) and the BBM reduce step reads 500,000 rows at a time (was 2,000,000).
- 2022 built (BBM III). Aliases: Jody Fortson = Joseph Fortson, Zonovan Knight = Bam Knight.
- The page: `docs/index.html` + `scripts/site.py` (GitHub Pages from `docs/`).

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
