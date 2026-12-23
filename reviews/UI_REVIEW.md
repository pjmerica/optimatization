# Teams page: UI review (2026-12-23)

Page: `docs/index.html` (markup and styles), `docs/app.js` (all behaviour), `docs/teams_data.js` (built by
`scripts/site.py`). Static: no server, no build step, no outside files (no CDN, fonts or frameworks), so it works
offline and from `file://`. Screenshots in `reviews/ui/`: `before_desktop.png` (the old page) and seven of the new one
(team desktop / phone / dark, all seasons desktop / phone, compare, players); `py reviews/ui/shots.py` makes all 13.

## What was wrong or missing before

- **One view.** One team table and an "every season" table. A season's 12 slots could only be seen one at a time; no
  overview of slot against season, no way to compare two teams, no player search, no draft board.
- **Hard-coded options.** Targets, ADP modes, rules and the four "settings" were written into the page, and the hash
  stored `final_strict` and split it on `_`. A new rule (say a probability-based one) would not have appeared, and a
  rule key containing `_` would have broken the links.
- **Ties hidden.** "Best slot" was the lowest slot among the teams level on every stage, without saying others tie.
  2009 week 17 (final ADP, strict): all 12 slots score 228.44, the tiebreaks put slots 4, 5 and 6 level on top, and
  the page said "Best slot: 4". 2024 week 17 (final ADP, strict): slots 3-12 score 227.78, slots 4-6
  lead on weeks 15-16 (401.88) and are level on weeks 1-14; the page said 4. REPORT.md ranks on the target alone and takes the
  lowest slot, so it says slot 1 for 2009 and slot 3 for 2024. The new page names every slot level on all stages
  (slot 4: "level on every stage with slots 5, 6") and marks the others "level on the target, beaten on a
  tiebreak" or "N behind". Owner decision: which rule should REPORT.md and the page share?
- **No definitions.** Four paragraphs of notes; no column had hover help (ADP, "Wks started", "Not in ADP list").
- **Colour.** Green "started" cells, yellow target columns, position badges with white text on saturated fills
  (white on the TE orange is 2.9:1). Light theme only.
- **Phone.** A 21-column table with no fixed column: the player names scrolled away with the weeks.
- **Accessibility.** Selected buttons were marked only by colour (no `aria-pressed`); clicking a season row worked
  only with a mouse (`tr` click handler); "in the lineup" was colour only; no table captions or header scopes.
- **Data file.** 1.65 MB: every roster repeated 12-character player ids and lists of started weeks. The build time
  in the file made every run produce different bytes.

## What changed

### Views (tabs; the whole state is in the URL hash, so every view can be shared or bookmarked)

1. **Team.** Season, target, ADP mode and rule in one filter row above everything (sticky on desktop).
   - Headline tiles: the target score, each tiebreak stage, the weeks 1-17 total, with whether this slot is best,
     level-best (every slot that ties on all stages is named) or how far behind.
   - Slot picker: all 12 slots with their score and gap to the best.
   - **Best-ball lineup by week**: a column per week, target weeks in the accent and the rest grey; click a week to
     see its lineup (QB, RB, RB, WR, WR, WR, TE, FLEX with points) and bench.
   - **Roster**: pick (round.pick and overall), position, ADP, **vs ADP** (pick minus ADP as a small diverging bar:
     blue = taken before ADP, red = after it, which only +1 round allows), points in the target weeks, weeks 1-17
     total, starts, and the 17-week grid with lineup cells highlighted. Sortable by any column; player column fixed
     while the weeks scroll; footer = the lineup's points each week.
   - **Draft board**: 18 rounds x 12 slots, each column that slot's own best team for the case (they are separate
     solves, which the page says), snake direction per round, position colour per cell, target-week points; hovering a
     player lights him up in every column; slot headers open that slot.
   - Old links (`#2024/week17/final_strict/4`) still open the same team.
2. **All seasons.** Tiles (highest score, lowest season best, slot best most often), then a **heatmap** of season x
   slot: each cell the slot's score, shaded by its gap to the season's best (one blue ramp, 5 bins from the data's
   quartiles, legend underneath), ★ on the best slot(s), every cell a link to its team; footer rows count how often
   each slot is best or level-best and its average gap. Below: **every ADP mode and rule** side by side per season,
   with the gain over the first setting. Seasons without a mode share one row that says why ("2008-2019: FFC kept
   one final ADP list for these seasons ...").
3. **Compare.** Any two cases (season, target, ADP mode, rule, slot or "best"); defaults to the same team under the
   other rule. Points over every week window used by any target (week 17, weeks 15-16, 15-17, 1-14, 1-17) with the
   difference, a two-line weekly chart with a per-week readout, and the two rosters side by side ("both", "A only",
   "B only", next to the name). Swap button.
4. **Players.** Search by name (accents and punctuation ignored: "jamarr" finds Ja'Marr Chase). A player's page shows,
   per season, how many of the 12 slots' best teams include him for every setting and target, each a link to the
   first such team. With no search: per season, the players in every one of that season's solved teams, then the
   20 player-seasons in the largest share of the rest (a plain top 30 was all 100% bars, sorted by name).
5. **Method.** The search, targets, ADP modes and rules (from the data), every column and term, scoring, ADP sources
   per season and the known limits, all from README.md.

### Throughout

- **Definitions on hover and focus.** Dotted terms, column headers, filter buttons, chart marks and heatmap cells all
  explain themselves in one tooltip (keyboard focus shows the same; the text is set with `textContent`). Each term is
  also linked to its definition for screen readers (`aria-describedby`), and the Method tab lists them all.
- **Data-driven.** Targets, modes and rules come from `BB.meta`, written by `site.py` from `bbteams/config.py` plus
  anything found in `results/`. A new rule shows up as a new button, overview column and compare option with no page
  change (label and description: `RULE_TEXT` in `site.py`; without one it shows its key and slack).
- **Light and dark.** Follows the system, with a Theme button (auto / light / dark, remembered). Colours are the
  dataviz reference palette with dark steps chosen for the dark surface, checked with its validator:
  - positions: RB green, WR blue, TE orange (three hues that pass every colour-blind check in both themes) and QB grey,
    always beside the text label (no four hues pass in dark mode);
  - two compared teams: blue and orange (pass in both themes);
  - heatmap: one blue ramp, darkest = best in light mode and lightest = best in dark, with text colour per step;
  - "vs ADP": blue/red diverging around a grey zero line.
- **Phone.** Filters wrap and stop being sticky; tiles stack; the five tabs fit; the roster's player column and the
  heatmap's season column stay fixed while the rest scrolls sideways (the heatmap drops its source column); the board
  scrolls sideways; charts size to the screen and thin their week labels.
- **Accessibility.** Pressed state on every toggle (`aria-pressed`), current tab (`aria-current`), all navigation as
  real links (keyboard, middle click, copy link), table captions and header scopes, sortable headers announce their
  order (`aria-sort`), "in lineup" spelled out for screen readers, a skip link, focus moved to the content on a tab
  change, visible focus rings, forced-colours outline for lineup cells, print styles. Every text colour pair is at
  least 4.9:1 (WCAG AA) in both themes.
- **Data file** (`site.py`, format 2, documented in its docstring): players once per season with rosters pointing
  into the list, started weeks as a 17-bit mask, cases nested mode > rule > target > slot. 1.65 MB to 0.88 MB.
  **Deterministic**: no build time; `version` is a hash of the content (shown in the footer); two runs give identical
  bytes.

## Page weight

| | Before | After |
|---|---|---|
| `index.html` | 15.2 KB | 20.2 KB |
| `app.js` | - (inline) | 67.1 KB |
| `teams_data.js` | 1,651.4 KB | 881.3 KB |
| Total | 1,666.6 KB | 968.6 KB |
| Gzipped (what GitHub Pages sends) | 210.6 KB | 208.3 KB |

KB = 1,000 bytes; gzip level 6. The transfer is about the same (gzip already removed the repetition); the browser
parses about 40% less. One request more (`app.js`).

## How it was verified

- **Node smoke test against the real data** (`tests/site_smoke.js`; runs under `pytest` when Node is installed). The
  page's own `app.js` and `teams_data.js` in a small DOM stub. It checks the data (1,728 cases, 18 seasons; snake picks
  per slot; every stage value equals the points of the players in the lineup those weeks, all 3,456 stage values; the
  weeks 1-17 totals; at most 8 starters a week), then renders the team view of **every one of the 1,728 cases**
  (headline value, footer total, every player's name, the headline names the right best slot or slots), every week
  and sort, the overview for every target x mode x rule (a row for every season), compare combinations, player
  search and detail, the method page and glossary, old `#2024/week17/final_strict/4` links and broken hashes, that
  search text is escaped, and follows every button on four pages (94), the selects, typing in the search box and the
  skip link. Result: `ok`, 14 s.
- **pytest** `tests/test_site.py`: 3 passed, 18 s (the page data matches `results/`: same case count and content hash
  as a fresh `site.py` build; data layout; the smoke test).
- **Same bytes twice:** two `site.py` runs gave identical `teams_data.js` (md5 `81b774b5...`, version `0cc0aeedcce2`).
- **Headless Chrome** (`py reviews/ui/shots.py`): 13 screenshots, desktop 1400 px, phone 390 px and dark theme, every
  view plus an old-style link; each looked at. **0 console messages or JavaScript errors** on any of them (the
  console capture was proven with a probe page that logs an error, which shows up).
  - Found on the way: headless Chrome on this PC lays a page out at least 500 px wide whatever `--window-size` says
    (probe: `innerWidth` 500 at 390) and crops the screenshot, so the first "phone" shots were cropped 500 px
    layouts. `shots.py` now loads narrow shots in an iframe of the exact width. Chrome also exits at once with no
    output when started as `C:/Program Files/...` (forward slashes); `shots.py` normalises the path.
  - Fixed after looking: filter row padding; "0.0" in bold for non-starters in the target column (now "-"); roster
    and board a little too wide at 1400 px; tabs cut off on phones; compare and player tables wider than a phone;
    heatmap source column on phones; the players leaderboard (all 100%, see above); FFC rows repeated 12 times in
    fluid mode; player names split across lines; week 17 pushed off screen at 1400 px by a long header and wide week
    cells; the compare roster's names scrolled away on phones (now fixed, with "both / A only / B only" beside them).
- **Accessibility checks:** contrast of every text/background pair computed in both themes (the heatmap's middle
  step had white on #338ced, 3.4:1; now near-black, 5.7:1). Keyboard: every control is a button, link or select;
  tooltips open on focus and close on Escape; board cells are not tab stops (216 of them). **The skip link reset the
  page** (its `#view` target replaced the hash that holds the state): it now moves focus without touching the hash,
  with a smoke-test case.
- **Not done:** no real screen reader (NVDA, VoiceOver) or real phone was used; no Safari or Firefox run.

## Owner decisions

1. **Best slot when slots tie.** REPORT.md takes the lowest slot on the target alone (2024 week 17: slot 3); the page
   breaks ties with the tiebreak stages and names every slot level on all of them (slots 4, 5, 6). Which rule should
   both use?
2. **FFC draft days.** The FFC seasons 2008 and 2009 carry `draft_day` 2010-06-20 in `results/` (probably the day FFC's
   list was captured). The page does not show FFC dates at all; the result files may want a fix or a note.
3. **Colours.** QB grey, RB green, WR blue, TE orange: no set of four hues passes the colour-blind checks in dark mode,
   so QB is the neutral one. Say if another position should be the grey one.
4. **No build time in the data.** The footer shows a content hash (`version`) instead of a build date, so a rebuild
   with no new results changes nothing. `test_page_data_is_current` fails when `results/` changes and `site.py` was not
   re-run.
5. **Labels for new rules.** Rules other agents add (slack6, unlisted160, rounds, meanpick, ...) show their key and
   slack until `RULE_TEXT` in `site.py` gets a label and description.

## Remaining ideas

- Split `teams_data.js` per season (loaded with `<script>` tags, which work from `file://`) if new rules or seasons
  make it much bigger; the player search would then load all seasons on first use.
- The heatmap has 216 links, each a tab stop; a grid with arrow keys (roving `tabindex`) would be quicker by keyboard.
- A fluid-ADP view of the chosen draft day against the others (needs each day's ADP, not in the page data).
- The player pool: who was available at each pick and why a famous player is missing (needs the ADP lists).
- A CI workflow running `pytest` (the repo has none; the page test needs Node).
