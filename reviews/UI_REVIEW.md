# Teams page: UI review (2026-12-23)

Page: `docs/index.html` (markup and styles), `docs/app.js` (all behaviour), `docs/teams_data.js` (built by
`scripts/site.py`). Static: no server, no build step, no outside files (no CDN, fonts or frameworks), so it works
offline and from `file://`. Screenshots: `reviews/ui/*.png` (`py reviews/ui/shots.py`).

## What was wrong or missing before

- **One view.** One team table and an "every season" table. A season's 12 slots could only be seen one at a time; no
  overview of slot against season, no way to compare two teams, no player search, no draft board.
- **Hard-coded options.** Targets, ADP modes, rules and the four "settings" were written into the page, and the hash
  stored `final_strict` and split it on `_`. A new rule (say a probability-based one) would not have appeared, and a
  rule key containing `_` would have broken the links.
- **Ties hidden.** "Best slot" was the lowest slot among teams level on every stage, without saying so: 2009 week 17
  showed "Best slot: 1" when all 12 slots score 228.44 with the same tiebreaks. (REPORT.md picks the lowest slot on the
  target alone, so the two disagree whenever the tiebreak separates level slots: 2024 week 17, final ADP, strict is
  slot 3 in REPORT.md and slot 4 on the page, both 227.78; slot 4 has more in weeks 15-16.)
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
   with the gain over the first setting. Seasons without a mode say why ("FFC kept one final ADP list ...").
3. **Compare.** Any two cases (season, target, ADP mode, rule, slot or "best"); defaults to the same team under the
   other rule. Points over every week window used by any target (week 17, weeks 15-16, 15-17, 1-14, 1-17) with the
   difference, a two-line weekly chart with a per-week readout, and the two rosters side by side ("both", "A only",
   "B only"). Swap button.
4. **Players.** Search by name (accents and punctuation ignored: "jamarr" finds Ja'Marr Chase). A player's page shows,
   per season, how many of the 12 slots' best teams include him for every setting and target, each a link to the
   first such team. With no search: the 30 player-seasons in the largest share of their season's teams.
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
- **Phone.** Filters wrap and stop being sticky; tiles stack; the roster's player column stays fixed while the weeks
  scroll; the board and heatmap scroll sideways; charts size to the screen and thin their week labels.
- **Accessibility.** Pressed state on every toggle (`aria-pressed`), all navigation as real links (keyboard, middle
  click, copy link), table captions and header scopes, sortable headers announce their order (`aria-sort`),
  "in lineup" spelled out for screen readers, skip link, visible focus rings, forced-colours outline for lineup cells,
  print styles.
- **Data file** (`site.py`, format 2, documented in its docstring): players once per season with rosters pointing
  into the list, started weeks as a 17-bit mask, cases nested mode > rule > target > slot. 1.65 MB to 0.88 MB.
  **Deterministic**: no build time; `version` is a hash of the content (shown in the footer); two runs give identical
  bytes.

## Page weight

| | Before | After |
|---|---|---|
| `index.html` | 15.2 KB | 19.4 KB |
| `app.js` | - (inline) | 64.6 KB |
| `teams_data.js` | 1,651 KB | 881 KB |
| Total | 1,666 KB | 965 KB |
| Gzipped (what GitHub Pages sends) | 211 KB | 207 KB |

The transfer is about the same (gzip already removed the repetition); the browser parses 42% less.

## How it was verified

See the final section, filled in after the runs.

## Remaining ideas

- Split `teams_data.js` per season (loaded with `<script>` tags, which work from `file://`) if new rules or seasons
  make it much bigger; the player search would then load all seasons on first use.
- A fluid-ADP view of the chosen draft day against the others (needs each day's ADP, not in the page data).
- The player pool: who was available at each pick and why a famous player is missing (needs the ADP lists).
- A CI workflow running `pytest` (the repo has none; the page test needs Node).
