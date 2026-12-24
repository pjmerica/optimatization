/* Best Best Ball Teams Ever: the page. Static, no build step, no outside files.
   Reads window.BB from teams_data.js (built by scripts/site.py; layout in its docstring).
   Views: team, seasons, compare, players, method. The whole state lives in the URL hash, so any view can be shared.
   Targets, ADP modes and availability rules come from BB.meta, so new ones appear without changing this file. */
(function () {
  "use strict";
  const W = typeof window !== "undefined" ? window : globalThis;
  const doc = W.document;
  const EMPTY_META = {teams: 12, rounds: 18, weeks: Array.from({length: 17}, (_, i) => i + 1),
    lineup: {QB: 1, RB: 2, WR: 3, TE: 1}, flex: 1, flex_pos: ["RB", "WR", "TE"], targets: [], modes: [], rules: []};
  const B = W.BB && W.BB.meta ? W.BB : {format: 2, version: "", cases: 0, meta: EMPTY_META, seasons: {}};
  const M = B.meta;
  const TEAMS = M.teams, ROUNDS = M.rounds, WEEKS = M.weeks, NW = WEEKS.length;
  const byKey = a => Object.fromEntries(a.map(x => [x.key, x]));
  const TGT = byKey(M.targets), MODE = byKey(M.modes), RULE = byKey(M.rules);
  const SEASONS = Object.keys(B.seasons).sort();
  const LAST = SEASONS[SEASONS.length - 1] || "";
  const REPO = "https://github.com/pjmerica/optimatization";

  // ---------------------------------------------------------------- formatting
  const escH = s => String(s).replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
  const MINUS = "\u2212";
  const fx = d => x => { const v = Math.round(x * 10 ** d) / 10 ** d; return (v < 0 ? MINUS : "") + Math.abs(v).toFixed(d); };
  const f1 = fx(1), f2 = fx(2);
  const signed = (x, f = f2) => (x > 0.0049 ? "+" : x < -0.0049 ? MINUS : "") + f(Math.abs(x));
  const pct = x => `${Math.round(x * 100)}%`;
  const sum = a => a.reduce((s, x) => s + x, 0);
  const cmp = (a, b) => { for (let i = 0; i < Math.max(a.length, b.length); i++) { const d = (a[i] || 0) - (b[i] || 0); if (Math.abs(d) > 0.004) return d; } return 0; };
  const roundOf = p => Math.floor((p - 1) / TEAMS) + 1;
  const pickLabel = p => `${roundOf(p)}.${String((p - 1) % TEAMS + 1).padStart(2, "0")}`;
  const pickAt = (round, slot) => round % 2 === 1 ? (round - 1) * TEAMS + slot : round * TEAMS - slot + 1;
  const on = (mask, w) => Math.floor(mask / 2 ** (w - 1)) % 2 === 1;
  const short = n => { const p = n.split(" "); return p.length > 1 ? `${p[0][0]}. ${p.slice(1).join(" ")}` : n; };
  const norm = s => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9 ]+/g, "");
  const weeksLabel = ws => ws.length === 1 ? `Week ${ws[0]}` :
    (ws[ws.length - 1] - ws[0] === ws.length - 1 ? `Weeks ${ws[0]}-${ws[ws.length - 1]}` : `Weeks ${ws.join(", ")}`);
  const allWeeks = weeksLabel(WEEKS);
  const lc = s => s.charAt(0).toLowerCase() + s.slice(1);

  // ---------------------------------------------------------------- data access
  const SEASON = s => B.seasons[s];
  const modesOf = s => M.modes.filter(m => SEASON(s) && SEASON(s).cases[m.key]);
  function cset(s, m, r, t) {
    const c = SEASON(s) && SEASON(s).cases;
    return (c && c[m] && c[m][r] && c[m][r][t]) || {};
  }
  function ranking(cs) {
    const slots = Object.keys(cs).sort((a, b) => a - b);
    let best = null;
    for (const k of slots) if (best === null || cmp(cs[k].v, cs[best].v) > 0) best = k;
    const ties = best === null ? [] : slots.filter(k => cmp(cs[k].v, cs[best].v) === 0);
    return {slots, best, ties, top: best === null ? null : cs[best].v[0]};
  }
  function hydrate(s, c) {
    const P = SEASON(s).players;
    return c.r.map(([pi, pick, adp, mask]) => {
      const [pid, name, pos, pts] = P[pi];
      return {pi, pid, name, pos, pts, pick, adp, mask};
    });
  }
  const lineupWeek = (rows, w) => sum(rows.map(x => on(x.mask, w) ? x.pts[w - 1] : 0));
  const weekly = rows => WEEKS.map(w => lineupWeek(rows, w));
  const windowPts = (rows, ws) => sum(ws.map(w => lineupWeek(rows, w)));
  const startsOf = x => WEEKS.filter(w => on(x.mask, w)).length;
  function lineupOf(rows, w) {
    const starters = rows.filter(x => on(x.mask, w)).sort((a, b) => b.pts[w - 1] - a.pts[w - 1]);
    const used = new Set(), slots = [];
    for (const [pos, n] of Object.entries(M.lineup)) {
      const c = starters.filter(x => x.pos === pos);
      for (let i = 0; i < n; i++) { if (c[i]) used.add(c[i]); slots.push([pos, c[i] || null]); }
    }
    for (let i = 0; i < M.flex; i++) {
      const x = starters.find(y => !used.has(y) && M.flex_pos.includes(y.pos));
      if (x) used.add(x);
      slots.push(["FLEX", x || null]);
    }
    for (const x of starters) if (!used.has(x)) slots.push([x.pos, x]);
    const bench = rows.filter(x => !on(x.mask, w)).sort((a, b) => b.pts[w - 1] - a.pts[w - 1]);
    return {slots, bench};
  }
  const label = (T, k) => (T[k] ? T[k].label : k);

  // ---------------------------------------------------------------- glossary (every column and term)
  const GLOSS = {
    pick: "Where the player was taken: round.pick in that round, then the overall pick number. Draft slot 1 picks 1, 24, 25, 48, ... in a 12-team snake draft.",
    slot: "Draft position, 1 to 12, in a 12-team, 18-round snake draft. Each slot's team is solved separately.",
    pos: "Underdog's position for the player that season (Taysom Hill is a TE). QB is grey, RB green, WR blue, TE orange.",
    adp: "Average draft position on the ADP date used: the close of drafting (final ADP) or the chosen draft day (fluid ADP). 2020's ADP is estimated from the round each player went in. 'Not in list' = a player on a week-1 roster whom the FFC list never had (2008-2019): available at any pick.",
    vs_adp: "Pick minus ADP. Negative (blue): taken that many picks before his ADP, which is always allowed. Positive (red): taken after his ADP, which only the +1 round rule allows (up to 12 picks).",
    target_pts: "Points the player scored in the target weeks while in the best-ball lineup: his share of the target score.",
    wk_total: "All of the player's points in weeks 1-17, in the lineup or not.",
    starts: "Number of weeks (of 17) the player was in the best-ball lineup.",
    lineup: "Each week the best lineup is chosen automatically from the 18 players: QB, 2 RB, 3 WR, TE and a FLEX (RB, WR or TE). Highlighted cells = in that week's lineup.",
    target: "What the team is built to maximise. Week 17 = the Best Ball Mania final; weeks 15-17 = the playoff weeks; full season = weeks 1-17.",
    tiebreak: "Teams level on the target are separated by the next stage: week 17 by weeks 15-16, then weeks 1-14; weeks 15-17 by weeks 1-14.",
    best: "The slot whose team scores most on the target, then on the tiebreaks. Slots level on every stage are all best.",
    gap: "Points behind the best slot's team on the target (0.00 = level on the target, beaten on a tiebreak).",
    draft_day: "The day whose ADP the team uses: the close of drafting (final ADP) or the single best day of the draft season (fluid ADP).",
    optimum: "Every team is the exact optimum of an integer program (HiGHS), re-checked with a plain lineup scorer and a pick-by-pick legality check.",
    open: "Picks left open: any available player; they add nothing in weeks 1-17.",
    source: "Where the season's ADP comes from: Underdog's Best Ball Mania pick-by-pick releases (2020-2025), or Fantasy Football Calculator mock drafts (2008-2019).",
    times_best: "Seasons in which this slot's team is best or level-best after the tiebreaks.",
    avg_gap: "Average points behind the season's best slot on the target, over the seasons shown.",
    share: "Share of the season's solved teams (every target, ADP mode, rule and slot) that include the player.",
  };
  for (const t of M.targets) GLOSS["t_" + t.key] = `${t.label}: ${t.desc}`;
  for (const m of M.modes) GLOSS["m_" + m.key] = `${m.label}: ${m.desc}`;
  for (const r of M.rules) GLOSS["r_" + r.key] = `${r.label}: ${r.desc}`;
  const term = (k, text) => `<span class="term" tabindex="0" data-g="${escH(k)}" aria-describedby="g-${escH(k)}">${text}</span>`;

  // ---------------------------------------------------------------- state <-> URL hash
  const VIEWS = [["team", "Team"], ["seasons", "All seasons"], ["compare", "Compare"], ["players", "Players"], ["method", "Method"]];
  const KEYS = ["view", "season", "target", "adp", "rule", "slot", "week", "sort", "bseason", "btarget", "badp", "brule", "bslot", "player", "q"];
  const DEF = () => ({view: "team", season: LAST, target: M.targets[0] ? M.targets[0].key : "",
    adp: M.modes[0] ? M.modes[0].key : "", rule: M.rules[0] ? M.rules[0].key : "", slot: "", week: "", sort: "",
    bseason: "", btarget: "", badp: "", brule: "", bslot: "", player: "", q: ""});
  let st = DEF();
  let notice = "";

  function parse(hash) {
    const h = String(hash || "").replace(/^#/, "");
    const o = DEF();
    if (h && !h.includes("=")) {
      // old links: #2024/week17/final_strict/4
      const [s, t, mr, sl] = decodeURIComponent(h).split("/");
      o.season = s; o.target = t; o.slot = sl || "";
      for (const m of M.modes) for (const r of M.rules) if (mr === `${m.key}_${r.key}`) { o.adp = m.key; o.rule = r.key; }
    } else if (h) {
      for (const part of h.split("&")) {
        const i = part.indexOf("="); if (i < 0) continue;
        const k = part.slice(0, i);
        let v = part.slice(i + 1);
        try { v = decodeURIComponent(v.replace(/\+/g, " ")); } catch (e) { continue; }
        if (KEYS.includes(k)) o[k] = v;
      }
    }
    return clean(o);
  }
  function clean(o) {
    if (!VIEWS.some(([k]) => k === o.view)) o.view = "team";
    if (!B.seasons[o.season]) o.season = LAST;
    if (!TGT[o.target]) o.target = DEF().target;
    if (!MODE[o.adp]) o.adp = DEF().adp;
    if (!RULE[o.rule]) o.rule = DEF().rule;
    if (!/^\d+$/.test(o.slot) || +o.slot < 1 || +o.slot > TEAMS) o.slot = "";
    if (!WEEKS.includes(+o.week)) o.week = "";
    if (o.bseason && !B.seasons[o.bseason]) o.bseason = "";
    if (o.btarget && !TGT[o.btarget]) o.btarget = "";
    if (o.badp && !MODE[o.badp]) o.badp = "";
    if (o.brule && !RULE[o.brule]) o.brule = "";
    if (!/^\d+$/.test(o.bslot) || +o.bslot < 1 || +o.bslot > TEAMS) o.bslot = "";
    o.q = String(o.q || "").slice(0, 80);
    return o;
  }
  // a case that exists: an unavailable ADP mode or rule falls back to the season's first one
  function fixCase(c) {
    const r = Object.assign({}, c);
    const C = (SEASON(r.season) || {}).cases || {};
    if (!C[r.adp]) { const m = M.modes.find(x => C[x.key]); if (m) r.adp = m.key; }
    if (C[r.adp] && !C[r.adp][r.rule]) { const x = M.rules.find(y => C[r.adp][y.key]); if (x) r.rule = x.key; }
    if (r.slot && !cset(r.season, r.adp, r.rule, r.target)[r.slot]) r.slot = "";
    return r;
  }
  function hashOf(o) {
    const p = [["view", o.view], ["season", o.season], ["target", o.target], ["adp", o.adp], ["rule", o.rule]];
    if (o.slot) p.push(["slot", o.slot]);
    if (o.view === "team" && o.week) p.push(["week", o.week]);
    if (o.view === "team" && o.sort) p.push(["sort", o.sort]);
    if (o.view === "compare") for (const k of ["bseason", "btarget", "badp", "brule", "bslot"]) if (o[k]) p.push([k, o[k]]);
    if (o.view === "players") { if (o.player) p.push(["player", o.player]); if (o.q) p.push(["q", o.q]); }
    return "#" + p.map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
  }
  const link = patch => hashOf(Object.assign({}, st, patch));
  const teamLink = (s, t, m, r, slot) => hashOf(Object.assign({}, st, {view: "team", season: s, target: t, adp: m, rule: r, slot: slot || "", week: "", sort: ""}));
  const patchStr = o => Object.entries(o).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");

  // ---------------------------------------------------------------- small pieces
  const posChip = p => `<span class="pos ${escH(p)}">${escH(p)}</span>`;
  const caseName = (s, t, m, r) => `${s} · ${label(TGT, t)} · ${label(MODE, m)} · ${label(RULE, r)}`;
  function seg(key, items, cur, disabled = {}) {
    return `<div class="seg" role="group" aria-label="${escH(key.label)}">${items.map(x => {
      const why = disabled[x.key];
      const reset = key.reset ? "&" + key.reset : "";
      return `<button type="button" data-set="${escH(key.k)}=${encodeURIComponent(x.key)}${reset}" aria-pressed="${x.key === cur}"` +
        `${why ? ` disabled title="${escH(why)}"` : ""} data-g="${escH(key.g + x.key)}">${escH(x.label)}</button>`;
    }).join("")}</div>`;
  }
  function slotOptions(cur, withBest) {
    const o = withBest ? [`<option value="" ${cur ? "" : "selected"}>Best</option>`] : [];
    for (let i = 1; i <= TEAMS; i++) o.push(`<option value="${i}" ${String(i) === String(cur) ? "selected" : ""}>Slot ${i}</option>`);
    return o.join("");
  }
  const options = (items, cur) => items.map(x => `<option value="${escH(x.key)}" ${x.key === cur ? "selected" : ""}>${escH(x.label)}</option>`).join("");

  // ---------------------------------------------------------------- charts (inline SVG)
  function niceStep(max, n) {
    const raw = max / n, mag = 10 ** Math.floor(Math.log10(raw || 1)), f = raw / mag;
    return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
  }
  // columns per week: highlighted weeks in the accent, the rest grey (emphasis), selected week marked; values on highlighted weeks
  function weekColumns(vals, hi, sel, width, href, tips) {
    const H = 170, top = 18, bottom = 22, left = 34, right = 6;
    const pw = Math.max(200, width) - left - right, ph = H - top - bottom;
    const max = Math.max(1, ...vals);
    const step = niceStep(max, 4), ymax = Math.ceil(max / step) * step;
    const y = v => top + ph - (Math.max(0, v) / ymax) * ph;
    const band = pw / vals.length, bw = Math.min(24, band * 0.62);
    const ticks = [];
    for (let v = 0; v <= ymax + 1e-9; v += step) ticks.push(v);
    const showLab = band >= 26;
    let s = `<svg width="${left + pw + right}" height="${H}" role="img" aria-label="Best-ball lineup points by week">`;
    s += ticks.map(v => `<line class="${v === 0 ? "base" : "gridl"}" x1="${left}" x2="${left + pw}" y1="${y(v)}" y2="${y(v)}"/>` +
      `<text x="${left - 6}" y="${y(v) + 4}" text-anchor="end">${v >= 1000 ? `${v / 1000}K` : v}</text>`).join("");
    vals.forEach((v, i) => {
      const w = WEEKS[i], x = left + band * i + (band - bw) / 2, yy = y(v), h = Math.max(0, top + ph - yy), r = Math.min(4, h / 2, bw / 2);
      const d = h > 0 ? `M${x},${top + ph}V${yy + r}Q${x},${yy} ${x + r},${yy}H${x + bw - r}Q${x + bw},${yy} ${x + bw},${yy + r}V${top + ph}Z` : "";
      const isHi = hi.has(w), isSel = String(w) === String(sel);
      s += `<a href="${escH(href(w))}" data-tip="${escH(tips(w, v))}" aria-label="${escH(tips(w, v).replace(/\n/g, ". "))}">` +
        `<rect class="hit" x="${left + band * i}" y="${top}" width="${band}" height="${ph + bottom}"/>` +
        (d ? `<path class="col ${isHi ? "hi" : ""}" d="${d}"/>` : "") +
        (isHi && showLab ? `<text class="vlab" x="${x + bw / 2}" y="${yy - 5}" text-anchor="middle">${f1(v)}</text>` : "") +
        `<text x="${x + bw / 2}" y="${H - 6}" text-anchor="middle" ${isSel ? 'class="vlab"' : ""}>${band >= 22 || i % 2 === 0 ? w : ""}</text>` +
        (isSel ? `<rect class="selmark" x="${x}" y="${top + ph + 2}" width="${bw}" height="2" rx="1"/>` : "") + `</a>`;
    });
    return s + "</svg>";
  }
  // two lines (team A blue, team B orange) on one axis, crosshair + tooltip per week
  function twoLines(a, b, width, tip) {
    const H = 210, top = 14, bottom = 22, left = 38, right = 44;
    const pw = Math.max(220, width) - left - right, ph = H - top - bottom;
    const all = a.concat(b), max = Math.max(1, ...all), min = Math.min(0, ...all);
    const step = niceStep(max - min, 4), ymax = Math.ceil(max / step) * step, ymin = Math.floor(min / step) * step;
    const y = v => top + ph - ((v - ymin) / (ymax - ymin)) * ph;
    const x = i => left + (pw / (NW - 1)) * i;
    let s = `<svg width="${left + pw + right}" height="${H}" role="img" aria-label="Best-ball lineup points by week, team A and team B">`;
    for (let v = ymin; v <= ymax + 1e-9; v += step)
      s += `<line class="${Math.abs(v) < 1e-9 ? "base" : "gridl"}" x1="${left}" x2="${left + pw}" y1="${y(v)}" y2="${y(v)}"/><text x="${left - 6}" y="${y(v) + 4}" text-anchor="end">${v}</text>`;
    const path = vs => vs.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    s += `<path class="lineB" d="${path(b)}"/><path class="lineA" d="${path(a)}"/>`;
    s += `<text class="vlab" x="${x(NW - 1) + 8}" y="${y(a[NW - 1]) + (a[NW - 1] >= b[NW - 1] ? -2 : 10)}">A</text>`;
    s += `<text class="vlab" x="${x(NW - 1) + 8}" y="${y(b[NW - 1]) + (a[NW - 1] >= b[NW - 1] ? 10 : -2)}">B</text>`;
    const band = pw / (NW - 1);
    WEEKS.forEach((w, i) => {
      s += `<g class="wk" tabindex="0" data-tip="${escH(tip(i))}" aria-label="${escH(tip(i).replace(/\n/g, ". "))}">` +
        `<rect class="hit" x="${x(i) - band / 2}" y="${top}" width="${band}" height="${ph}"/>` +
        `<line class="xh" x1="${x(i)}" x2="${x(i)}" y1="${top}" y2="${top + ph}"/>` +
        `<circle class="dotB" cx="${x(i)}" cy="${y(b[i])}" r="4"/><circle class="dotA" cx="${x(i)}" cy="${y(a[i])}" r="4"/>` +
        `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${band >= 22 || i % 2 === 0 ? w : ""}</text></g>`;
    });
    return s + "</svg>";
  }
  // pick minus ADP as a small diverging bar around zero
  function vsBar(d, scale) {
    const w = 52, h = 10, mid = w / 2, len = Math.min(mid, Math.abs(d) / scale * mid);
    const bar = d < 0 ? `<rect class="div-neg" x="${mid - len}" y="2" width="${len}" height="${h - 4}" rx="1.5"/>` :
      d > 0 ? `<rect class="div-pos" x="${mid}" y="2" width="${len}" height="${h - 4}" rx="1.5"/>` : "";
    return `<svg width="${w}" height="${h}" aria-hidden="true">${bar}<line class="div-mid" x1="${mid}" x2="${mid}" y1="0" y2="${h}"/></svg>`;
  }
  // the card's inner width (main's width less the card's padding and border), so the first render fits too
  const chartWidth = () => { const v = doc.getElementById("view"); return v && v.clientWidth ? v.clientWidth - (W.innerWidth <= 760 ? 26 : 38) : 860; };

  // ---------------------------------------------------------------- filter bar
  function filterBar() {
    if (st.view === "compare" || st.view === "players" || st.view === "method") return "";
    const reset = "slot=&week=";
    const out = [];
    if (st.view === "team") {
      out.push(`<div class="fgroup"><label class="flabel" for="f-season">Season</label><select id="f-season" data-key="season">${
        SEASONS.slice().reverse().map(s => `<option ${s === st.season ? "selected" : ""}>${s}</option>`).join("")}</select></div>`);
    }
    out.push(`<div class="fgroup"><span class="flabel">${term("target", "Target")}</span>${seg({k: "target", label: "Target", g: "t_", reset}, M.targets, st.target)}</div>`);
    const dis = {};
    if (st.view === "team") for (const m of M.modes) if (!SEASON(st.season) || !SEASON(st.season).cases[m.key])
      dis[m.key] = ((SEASON(st.season) || {}).unavailable || {})[m.key] || `Not run for ${st.season} yet.`;
    out.push(`<div class="fgroup"><span class="flabel">${term("adp", "ADP")}</span>${seg({k: "adp", label: "ADP mode", g: "m_", reset}, M.modes, st.adp, dis)}</div>`);
    out.push(`<div class="fgroup"><span class="flabel">Rule</span>${seg({k: "rule", label: "Availability rule", g: "r_", reset}, M.rules, st.rule)}</div>`);
    return `<div class="wrap"><div class="filters" role="region" aria-label="Filters">${out.join("")}</div></div>`;
  }

  // ---------------------------------------------------------------- view: one team
  function viewTeam() {
    notice = "";
    const want = st.adp;
    Object.assign(st, fixCase(st));
    const S = SEASON(st.season);
    if (!S) return `<section class="card"><div class="empty">No results yet. Run <code>py scripts/site.py</code> after the first cases finish.</div></section>`;
    if (want !== st.adp) notice = `${label(MODE, want)} isn't available for ${st.season}: ${(S.unavailable || {})[want] || "not run yet."} Showing ${lc(label(MODE, st.adp))}.`;
    const T = TGT[st.target], cs = cset(st.season, st.adp, st.rule, st.target), R = ranking(cs);
    const title = `<h2>${escH(caseName(st.season, st.target, st.adp, st.rule))}</h2>`;
    if (!R.best) return `<section class="card">${title}<div class="empty">Not run yet.</div></section>`;
    const slot = st.slot || R.best, c = cs[slot];
    const rows = hydrate(st.season, c), wk = weekly(rows);
    const stage0 = T.stages[0] || {label: T.label, weeks: WEEKS};
    const hi = new Set(stage0.weeks);
    const day = st.adp !== "final"
      ? `Drafted on ${c.day}, using that day's ADP${S.days && S.days[c.day] ? ` (${S.days[c.day]})` : ""}.`
      : (S.source === "ffc" ? "" : `ADP at the close of drafting (${c.day}).`);
    const isBest = R.ties.includes(slot);
    const others = R.ties.filter(k => k !== slot);
    const gap = R.top - c.v[0];
    const slotNote = isBest
      ? `Slot ${slot} · ${term("best", "best slot")}${others.length ? ` (level on every stage with slot${others.length > 1 ? "s" : ""} ${others.join(", ")})` : ""}`
      : `Slot ${slot} · ${gap < 0.005 ? "level on the target, beaten on a tiebreak" : `${f2(gap)} behind`} the best (slot ${R.best})`;
    const kpis = [`<div class="kpi hero"><span class="lab">${escH(stage0.label)} points</span><span class="val">${f2(c.v[0])}</span><span class="note">${slotNote}</span></div>`];
    (T.stages || []).slice(1).forEach((sg, i) => kpis.push(`<div class="kpi"><span class="lab">${escH(sg.label)} (${term("tiebreak", "tiebreak")})</span><span class="val">${f2(c.v[i + 1])}</span></div>`));
    if (stage0.weeks.length !== NW) kpis.push(`<div class="kpi"><span class="lab">${escH(allWeeks)}</span><span class="val">${f2(c.tot)}</span></div>`);
    const slotsHtml = R.slots.length ? Array.from({length: TEAMS}, (_, i) => String(i + 1)).map(k => {
      const x = cs[k];
      if (!x) return `<button type="button" disabled><span class="sl">Slot ${k}</span><span class="sv">-</span><span class="sg">not run</span></button>`;
      const g = R.top - x.v[0], best = R.ties.includes(k);
      const sg = best ? "best" : g < 0.005 ? "tiebreak" : `${MINUS}${f2(g)}`;
      return `<button type="button" class="${best ? "best" : ""}" data-set="slot=${k}&week=" aria-pressed="${k === slot}" ` +
        `aria-label="Slot ${k}: ${f2(x.v[0])} points, ${best ? "best" : g < 0.005 ? "level, beaten on a tiebreak" : f2(g) + " behind the best"}">` +
        `<span class="sl">Slot ${k}</span><span class="sv">${f2(x.v[0])}</span><span class="sg">${sg}</span></button>`;
    }).join("") : "";
    const head = `<section class="card" aria-labelledby="case-title">
      <div class="hrow"><h2 id="case-title">${escH(caseName(st.season, st.target, st.adp, st.rule))} · Slot ${escH(slot)}</h2>
        <a class="btn small" href="${escH(link({view: "compare", slot}))}">Compare with another team</a></div>
      <p class="meta">${escH(S.note)}. ${escH(day)} ${c.ok ? term("optimum", "Proven optimum") + "." : "<b>Not a proven optimum:</b> the solver hit its time limit on a stage; this is the best team it found."}${c.open ? ` ${c.open} ${term("open", "open pick" + (c.open > 1 ? "s" : ""))}.` : ""}</p>
      ${notice ? `<p class="notice" role="status">${escH(notice)}</p>` : ""}
      <div class="kpis">${kpis.join("")}</div>
      <h3 class="small muted" style="font-weight:600;margin:0 0 6px">${term("slot", "Draft slot")} · ${escH(stage0.label.toLowerCase())} points and ${term("gap", "gap to the best")}</h3>
      <div class="slots" role="group" aria-label="Draft slot">${slotsHtml}</div>
    </section>`;

    // weekly chart + one week's lineup
    const selW = +st.week || stage0.weeks[stage0.weeks.length - 1];
    const tips = (w, v) => {
      const lu = lineupOf(rows, w), top = lu.slots.filter(x => x[1]).sort((a, b) => b[1].pts[w - 1] - a[1].pts[w - 1])[0];
      return `Week ${w}: ${f2(v)} points${hi.has(w) && hi.size < NW ? " (target week)" : ""}` + (top ? `\nTop scorer: ${top[1].name} ${f1(top[1].pts[w - 1])}` : "") + "\nClick for the lineup";
    };
    const lu = lineupOf(rows, selW);
    const luRows = lu.slots.map(([p, x]) => `<tr><th class="l" scope="row" style="width:52px">${escH(p)}</th><td class="l">${x ? escH(x.name) : '<span class="muted">empty</span>'}</td><td class="l">${x ? posChip(x.pos) : ""}</td><td>${x ? f1(x.pts[selW - 1]) : ""}</td></tr>`).join("");
    const benchRows = lu.bench.map(x => `<tr><td class="l">${escH(x.name)}</td><td class="l">${posChip(x.pos)}</td><td>${f1(x.pts[selW - 1])}</td></tr>`).join("");
    const weekCard = `<section class="card" aria-labelledby="wk-title">
      <div class="hrow"><h3 id="wk-title">${term("lineup", "Best-ball lineup")} points by week</h3>
        <span class="legend" style="margin:0">${hi.size < NW ? `<span><span class="key" style="background:var(--s1)"></span>${escH(stage0.label)} (target)</span><span><span class="key" style="background:var(--muted-bar)"></span>Other weeks</span>` : ""}<span>Click a week for its lineup</span></span></div>
      <div class="chart" id="wkchart">${weekColumns(wk, hi.size < NW ? hi : new Set(WEEKS), selW, chartWidth(), w => link({week: w}), tips)}</div>
      <div class="lineup">
        <div><h4>Week ${selW} lineup · ${f2(lineupWeek(rows, selW))} points</h4><table><tbody>${luRows}</tbody></table></div>
        <div><h4>Week ${selW} bench</h4><table><tbody>${benchRows || '<tr><td class="l muted">nobody</td></tr>'}</tbody></table></div>
      </div>
    </section>`;

    return head + weekCard + rosterCard(rows, c, stage0, hi) + boardCard(cs, R, slot, hi);
  }

  function rosterCard(rows, c, stage0, hi) {
    const tgtW = stage0.weeks;
    const data = rows.map(x => ({x, vs: x.adp == null ? null : x.pick - x.adp,
      tgt: sum(tgtW.map(w => on(x.mask, w) ? x.pts[w - 1] : 0)), tot: sum(x.pts), starts: startsOf(x)}));
    const scale = Math.max(12, ...data.map(d => d.vs == null ? 0 : Math.abs(d.vs)));
    const SORTS = {
      pick: [(a, b) => a.x.pick - b.x.pick, "ascending"],
      name: [(a, b) => a.x.name.localeCompare(b.x.name), "ascending"],
      pos: [(a, b) => a.x.pos.localeCompare(b.x.pos) || a.x.pick - b.x.pick, "ascending"],
      adp: [(a, b) => (a.x.adp == null ? 1e9 : a.x.adp) - (b.x.adp == null ? 1e9 : b.x.adp), "ascending"],
      vs: [(a, b) => (a.vs == null ? 1e9 : a.vs) - (b.vs == null ? 1e9 : b.vs), "ascending"],
      tgt: [(a, b) => b.tgt - a.tgt || a.x.pick - b.x.pick, "descending"],
      tot: [(a, b) => b.tot - a.tot, "descending"],
      starts: [(a, b) => b.starts - a.starts || a.x.pick - b.x.pick, "descending"],
    };
    for (const w of WEEKS) SORTS["w" + w] = [(a, b) => b.x.pts[w - 1] - a.x.pts[w - 1], "descending"];
    const sk = SORTS[st.sort] ? st.sort : "pick";
    data.sort(SORTS[sk][0]);
    const th = (k, text, cls = "", g = "") => `<th scope="col" class="${cls}" ${sk === k ? `aria-sort="${SORTS[k][1]}"` : ""}>` +
      `<button type="button" class="sort" data-set="sort=${k === "pick" ? "" : k}" ${g ? `data-g="${g}"` : ""}>${text}</button></th>`;
    const showTgt = stage0.weeks.length !== NW;
    const head = `<tr>${th("pick", "Pick · player", "l sticky pl", "pick")}${th("pos", "Pos", "l", "pos")}${th("adp", "ADP", "", "adp")}${th("vs", "vs ADP", "", "vs_adp")}` +
      (showTgt ? th("tgt", `${escH(stage0.label.replace("Weeks ", "Wk "))} pts`, "", "target_pts") : "") + th("tot", escH(allWeeks.replace("Weeks ", "Wk ")), "", "wk_total") + th("starts", "Starts", "", "starts") +
      WEEKS.map(w => th("w" + w, `W${w}`, `wk ${hi.has(w) && hi.size < NW ? "tg" : ""}`)).join("") + `</tr>`;
    const body = data.map(d => {
      const x = d.x;
      const cells = WEEKS.map(w => {
        const s = on(x.mask, w);
        return `<td class="wk ${s ? "on" : ""} ${hi.has(w) && hi.size < NW ? "tg" : ""}">${f1(x.pts[w - 1])}${s ? '<span class="sr"> in lineup</span>' : ""}</td>`;
      }).join("");
      return `<tr><th scope="row" class="sticky pl"><span class="pk">${pickLabel(x.pick)}</span> ${escH(x.name)} <span class="muted small">(${x.pick})</span></th>` +
        `<td class="l">${posChip(x.pos)}</td><td>${x.adp == null ? '<span class="muted">not in list</span>' : f1(x.adp)}</td>` +
        `<td>${d.vs == null ? "" : `<span class="vs">${vsBar(d.vs, scale)}<span class="n">${signed(d.vs, f1)}</span></span>`}</td>` +
        (showTgt ? `<td>${tgtW.some(w => on(x.mask, w)) ? `<b>${f1(d.tgt)}</b>` : '<span class="muted">-</span>'}</td>` : "") + `<td>${f1(d.tot)}</td><td>${d.starts}</td>${cells}</tr>`;
    }).join("");
    const wk = weekly(rows);
    const foot = `<tr><th scope="row" class="sticky l" colspan="1">Best-ball lineup</th><td></td><td></td><td></td>` +
      (showTgt ? `<td>${f2(c.v[0])}</td>` : "") + `<td>${f2(c.tot)}</td><td></td>` +
      wk.map((v, i) => `<td class="wk ${hi.has(WEEKS[i]) && hi.size < NW ? "tg" : ""}" style="color:var(--ink)">${f1(v)}</td>`).join("") + `</tr>`;
    return `<section class="card" aria-labelledby="ro-title">
      <div class="hrow"><h3 id="ro-title">Roster and weekly points</h3>
        <span class="legend" style="margin:0"><span><span class="key" style="background:var(--started)"></span>In that week's lineup</span>
        <span><span class="key" style="background:var(--div-neg)"></span>Taken before ADP</span><span><span class="key" style="background:var(--div-pos)"></span>Taken after ADP</span>
        <span>Click a column to sort</span></span></div>
      <div class="scroll"><table class="roster"><caption class="sr">The 18 picks, their ADP, and their points each week; cells marked in lineup were in that week's best-ball lineup.</caption>
      <thead>${head}</thead><tbody>${body}</tbody><tfoot>${foot}</tfoot></table></div>
    </section>`;
  }

  // the draft board: every slot's own best team for this target and setting, one column each
  function boardCard(cs, R, slot, hi) {
    const cols = Array.from({length: TEAMS}, (_, i) => String(i + 1));
    const teams = {};
    for (const k of cols) if (cs[k]) teams[k] = new Map(hydrate(st.season, cs[k]).map(x => [x.pick, x]));
    const head = `<tr><th scope="col" class="l">Round</th>${cols.map(k => `<th scope="col" class="${k === slot ? "cur" : ""}">` +
      (cs[k] ? `<a href="${escH(link({slot: k, week: ""}))}" data-g="slot"><span class="bs">Slot ${k}${R.ties.includes(k) ? " ★" : ""}</span><span class="bv">${f2(cs[k].v[0])}</span></a>` : `<span class="bs">Slot ${k}</span><span class="bv">not run</span>`) + `</th>`).join("")}</tr>`;
    let body = "";
    for (let r = 1; r <= ROUNDS; r++) {
      body += `<tr><th scope="row">${r} ${r % 2 ? "\u2192" : "\u2190"}</th>`;
      for (const k of cols) {
        const p = pickAt(r, +k), x = teams[k] && teams[k].get(p);
        if (!x) { body += `<td class="${k === slot ? "cur" : ""}"><span class="cell muted">${teams[k] ? "open" : pickLabel(p)}</span></td>`; continue; }
        const tp = sum([...hi].map(w => on(x.mask, w) ? x.pts[w - 1] : 0));
        const anyOn = tp > 0 || [...hi].some(w => on(x.mask, w));
        const tip = `${x.name} (${x.pos})\nSlot ${k}, pick ${pickLabel(p)} (${p})\nADP ${x.adp == null ? "not in list" : f1(x.adp)}\nTarget weeks in lineup: ${f1(tp)} pts`;
        body += `<td class="${k === slot ? "cur" : ""}"><span class="cell ${escH(x.pos)} ${anyOn ? "on" : ""}" data-pid="${escH(x.pid)}" data-tip="${escH(tip)}">` +
          `<span class="nm">${escH(short(x.name))}</span>${anyOn ? `<span class="pt">${f1(tp)}</span>` : ""}</span></td>`;
      }
      body += `</tr>`;
    }
    return `<section class="card" aria-labelledby="bd-title">
      <div class="hrow"><h3 id="bd-title">Draft board: the best team from every slot</h3>
        <span class="legend" style="margin:0">${["QB", "RB", "WR", "TE"].map(p => `<span>${posChip(p)}</span>`).join("")}<span>★ best slot</span></span></div>
      <p class="meta small">Each column is that slot's own best team for this target and setting, solved separately: they are not one draft,
        so a player can sit in several columns. Bold names were in the lineup in the target weeks (their points shown). Hover over a player to find him in the other columns; click a slot to open its team.</p>
      <div class="scroll"><table class="board" id="board"><caption class="sr">Draft board: rows are rounds, columns are draft slots; each cell is the player that slot's best team took at that pick.</caption><colgroup><col class="rd">${cols.map(() => "<col>").join("")}</colgroup>
      <thead>${head}</thead><tbody>${body}</tbody></table></div>
    </section>`;
  }

  // ---------------------------------------------------------------- view: every season
  function niceCeil(x) {
    const st = x < 1 ? 0.1 : x < 5 ? 0.5 : x < 20 ? 1 : x < 100 ? 5 : 10;
    return Math.max(st, Math.ceil(x / st - 1e-9) * st);
  }
  function gapBins(gaps) {
    const g = gaps.filter(x => x > 0.005).sort((a, b) => a - b);
    if (!g.length) return [];
    const q = p => g[Math.min(g.length - 1, Math.floor(p * (g.length - 1)))];
    const t = [...new Set([q(0.25), q(0.5), q(0.75)].map(niceCeil).map(x => +x.toFixed(2)))].sort((a, b) => a - b);
    return t;
  }
  const binOf = (gap, t) => { if (gap < 0.005) return 0; for (let i = 0; i < t.length; i++) if (gap <= t[i] + 1e-9) return i + 1; return t.length + 1; };
  // fewer than five bins keep the two ends of the ramp
  const BIN_STEPS = {1: [0], 2: [0, 4], 3: [0, 2, 4], 4: [0, 1, 3, 4], 5: [0, 1, 2, 3, 4]};
  const binClass = (b, n) => "b" + BIN_STEPS[Math.min(5, Math.max(1, n))][Math.min(b, Math.min(5, n) - 1)];

  function viewSeasons() {
    const T = TGT[st.target], cols = Array.from({length: TEAMS}, (_, i) => String(i + 1));
    const rows = SEASONS.slice().reverse().map(s => ({s, S: SEASON(s), cs: cset(s, st.adp, st.rule, st.target)}))
      .map(o => Object.assign(o, {R: ranking(o.cs)}));
    const gaps = [];
    for (const o of rows) for (const k of o.R.slots) gaps.push(o.R.top - o.cs[k].v[0]);
    const t = gapBins(gaps), nb = t.length + 2;
    const times = Object.fromEntries(cols.map(k => [k, 0])), gsum = Object.fromEntries(cols.map(k => [k, [0, 0]]));
    for (const o of rows) for (const k of o.R.slots) {
      if (o.R.ties.includes(k)) times[k]++;
      gsum[k][0] += o.R.top - o.cs[k].v[0]; gsum[k][1]++;
    }
    const done = rows.filter(o => o.R.best), stage0 = (T.stages[0] || T).label;
    let kpis = "";
    if (done.length) {
      const hiR = done.reduce((a, o) => (o.R.top > a.R.top ? o : a)), loR = done.reduce((a, o) => (o.R.top < a.R.top ? o : a));
      const most = Math.max(...cols.map(k => times[k])), mostK = cols.filter(k => times[k] === most);
      const slotsTxt = R => R.ties.length > 3 ? `${R.ties.length} slots level` : `slot${R.ties.length > 1 ? "s" : ""} ${R.ties.join(", ")}`;
      kpis = `<div class="kpis">
        <div class="kpi hero"><span class="lab">Highest ${escH(lc(stage0))} score</span><span class="val">${f2(hiR.R.top)}</span><span class="note"><a href="${escH(teamLink(hiR.s, st.target, st.adp, st.rule, hiR.R.best))}">${hiR.s}</a>, ${slotsTxt(hiR.R)}</span></div>
        <div class="kpi"><span class="lab">Lowest season best</span><span class="val">${f2(loR.R.top)}</span><span class="note"><a href="${escH(teamLink(loR.s, st.target, st.adp, st.rule, loR.R.best))}">${loR.s}</a>, ${slotsTxt(loR.R)}</span></div>
        <div class="kpi"><span class="lab">${term("times_best", "Best slot most often")}</span><span class="val">Slot ${mostK.slice(0, 3).join(", ")}</span><span class="note">best or level-best in ${most} of ${done.length} seasons</span></div>
      </div>`;
    }
    // seasons without this ADP mode (FFC has no draft days) share one row per reason, as "2008-2019"
    const groups = [];
    for (const o of rows) {
      const why = o.R.best ? "" : ((o.S.unavailable || {})[st.adp] || "Not run yet.");
      const g = groups[groups.length - 1];
      if (why && g && g.why === why && g.src === o.S.source_label) g.ss.push(o.s);
      else groups.push(why ? {why, src: o.S.source_label, ss: [o.s]} : {o});
    }
    const body = groups.map(gr => {
      if (gr.why) {
        const many = gr.ss.length > 1;
        return `<tr><th scope="row" class="l sticky">${many ? `${gr.ss[gr.ss.length - 1]}-${gr.ss[0]}` : gr.ss[0]}</th><td class="l muted src">${escH(gr.src)}</td>` +
          `<td class="na" colspan="${TEAMS + 1}"><span class="why">${escH(many ? gr.why.replace("this season", "these seasons") : gr.why)}</span></td></tr>`;
      }
      const o = gr.o;
      const cells = cols.map(k => {
        const c = o.cs[k];
        if (!c) return `<td class="h"><span class="na">-</span></td>`;
        const g = o.R.top - c.v[0], b = binOf(g, t), best = o.R.ties.includes(k);
        const tip = `${o.s}, slot ${k}: ${f2(c.v[0])} points\n${best ? "Best slot" + (o.R.ties.length > 1 ? ` (level with ${o.R.ties.filter(x => x !== k).join(", ")})` : "") : g < 0.005 ? "Level on the target, beaten on a tiebreak" : `${f2(g)} behind the best (slot ${o.R.best})`}\nClick to open the team`;
        return `<td class="h ${binClass(b, nb)}"><a href="${escH(teamLink(o.s, st.target, st.adp, st.rule, k))}" data-tip="${escH(tip)}" aria-label="${escH(tip.replace(/\n/g, ". "))}">${best ? `<span class="star">${f2(c.v[0])}★</span>` : f2(c.v[0])}</a></td>`;
      }).join("");
      return `<tr><th scope="row" class="l sticky">${o.s}</th><td class="l muted src">${escH(o.S.source_label)}</td>${cells}<td>${o.R.ties.length > 3 ? `${o.R.ties.length} slots` : o.R.ties.join(", ")}</td></tr>`;
    }).join("");
    const n = rows.filter(o => o.R.best).length;
    const foot = n ? `<tr><th scope="row" class="l sticky">${term("times_best", "Best or level-best")}</th><td class="src"></td>${cols.map(k => `<td>${times[k]}</td>`).join("")}<td></td></tr>
      <tr><th scope="row" class="l sticky">${term("avg_gap", "Average gap")}</th><td class="src"></td>${cols.map(k => `<td>${gsum[k][1] ? f2(gsum[k][0] / gsum[k][1]) : "-"}</td>`).join("")}<td></td></tr>` : "";
    const legendLabels = ["Level with the best"].concat(t.map((x, i) => i === 0 ? `up to ${f2(x)} behind` : `${f2(t[i - 1])}-${f2(x)} behind`),
      t.length ? [`over ${f2(t[t.length - 1])} behind`] : []);
    const legend = legendLabels.map((l, i) => `<span><span class="sw" style="background:var(--h${binClass(i, nb).slice(1)})"></span>${escH(l)}</span>`).join("");
    const heat = `<section class="card" aria-labelledby="hm-title">
      <div class="hrow"><h2 id="hm-title">Best ${escH(lc(T.label))} team by season and slot</h2><span class="muted">${escH(label(MODE, st.adp))} · ${escH(label(RULE, st.rule))}</span></div>
      ${kpis}
      <p class="meta">Each cell is the ${escH(lc((T.stages[0] || T).label))} score of that slot's best team, shaded by how far it is behind the season's best (legend below). ★ = ${term("best", "best slot")} after the tiebreaks. Click a cell to open the team.</p>
      <div class="scroll"><table class="heat"><caption class="sr">Target points by season (rows) and draft slot (columns).</caption>
        <thead><tr><th scope="col" class="l sticky">Season</th><th scope="col" class="l src">${term("source", "ADP source")}</th>${cols.map(k => `<th scope="col">Slot ${k}</th>`).join("")}<th scope="col">${term("best", "Best slot")}</th></tr></thead>
        <tbody>${body}</tbody><tfoot>${foot}</tfoot></table></div>
      <div class="legend">${legend}</div>
    </section>`;
    return heat + settingsCard();
  }

  function settingsCard() {
    const T = TGT[st.target];
    const combos = [];
    for (const m of M.modes) for (const r of M.rules) if (SEASONS.some(s => Object.keys(cset(s, m.key, r.key, st.target)).length)) combos.push([m, r]);
    if (!combos.length) return "";
    const head = `<tr><th scope="col" class="l">Season</th>${combos.map(([m, r]) => `<th scope="col" class="${m.key === st.adp && r.key === st.rule ? "cur" : ""}">` +
      `${term("m_" + m.key, escH(m.label))}<br>${term("r_" + r.key, escH(r.label))}</th>`).join("")}</tr>`;
    const body = SEASONS.slice().reverse().map(s => {
      let base = null;
      const cells = combos.map(([m, r], i) => {
        const cs = cset(s, m.key, r.key, st.target), R = ranking(cs), cur = m.key === st.adp && r.key === st.rule;
        if (!R.best) {
          const why = (SEASON(s).unavailable || {})[m.key];
          return `<td class="${cur ? "cur" : ""} muted">${why ? "one ADP only" : "not run"}</td>`;
        }
        if (base === null && i === 0) base = R.top;
        const gain = base !== null && i > 0 ? `<span class="gain">${signed(R.top - base)}</span>` : "";
        return `<td class="${cur ? "cur" : ""}"><a href="${escH(teamLink(s, st.target, m.key, r.key, ""))}">${f2(R.top)}</a> <span class="muted small">(${R.ties.length > 2 ? R.ties.length + " slots" : "slot " + R.ties.join(", ")})</span>${gain}</td>`;
      }).join("");
      return `<tr><th scope="row" class="l">${s}</th>${cells}</tr>`;
    }).join("");
    return `<section class="card" aria-labelledby="st-title">
      <div class="hrow"><h2 id="st-title">Every ADP mode and rule</h2><span class="muted">${escH(T.label)}</span></div>
      <p class="meta">The best ${escH(lc((T.stages[0] || T).label))} score over the 12 slots (best slot in brackets) under each setting, and its gain over
        ${escH(lc(combos[0][0].label))}, ${escH(lc(combos[0][1].label))}. Click a score to open that team.</p>
      <div class="scroll"><table class="settings">${`<thead>${head}</thead>`}<tbody>${body}</tbody></table></div>
    </section>`;
  }

  // ---------------------------------------------------------------- view: compare two teams
  function sideB() {
    let r = {season: st.bseason || st.season, target: st.btarget || st.target, adp: st.badp || st.adp, rule: st.brule || "", slot: st.bslot};
    if (!r.rule) {
      // default: the same case under the next rule (or the next ADP mode when there is one rule)
      const i = M.rules.findIndex(x => x.key === st.rule);
      r.rule = M.rules.length > 1 ? M.rules[(i + 1) % M.rules.length].key : st.rule;
      if (M.rules.length < 2 && !st.badp) { const j = M.modes.findIndex(x => x.key === st.adp); r.adp = M.modes[(j + 1) % M.modes.length].key; }
    }
    return fixCase(r);
  }
  function picker(side, c) {
    const p = side === "a" ? "" : "b";
    const k = n => side === "a" ? n : "b" + n;
    const m = modesOf(c.season);
    return `<div class="picker"><span class="who"><span class="key line" style="background:var(--s${side === "a" ? 1 : 2})"></span>Team ${side.toUpperCase()}</span>
      <label>Season <select data-key="${k("season")}">${SEASONS.slice().reverse().map(s => `<option ${s === c.season ? "selected" : ""}>${s}</option>`).join("")}</select></label>
      <label>Target <select data-key="${k("target")}">${options(M.targets, c.target)}</select></label>
      <label>ADP <select data-key="${p ? "badp" : "adp"}">${options(m.length ? m : M.modes, c.adp)}</select></label>
      <label>Rule <select data-key="${k("rule")}">${options(M.rules, c.rule)}</select></label>
      <label>Slot <select data-key="${k("slot")}">${slotOptions(c.slot, true)}</select></label></div>`;
  }
  function viewCompare() {
    Object.assign(st, fixCase(st));
    const A = {season: st.season, target: st.target, adp: st.adp, rule: st.rule, slot: st.slot};
    const Bc = sideB();
    const get = c => { const cs = cset(c.season, c.adp, c.rule, c.target), R = ranking(cs), slot = c.slot || R.best; return slot && cs[slot] ? {c: cs[slot], slot, R, rows: hydrate(c.season, cs[slot])} : null; };
    const a = get(A), b = get(Bc);
    const swap = patchStr({season: Bc.season, target: Bc.target, adp: Bc.adp, rule: Bc.rule, slot: Bc.slot || "",
      bseason: A.season, btarget: A.target, badp: A.adp, brule: A.rule, bslot: A.slot || ""});
    const pick = `<section class="card"><div class="hrow"><h2>Compare two teams</h2><button type="button" class="btn" data-set="${escH(swap)}">Swap A and B</button></div>
      <p class="meta">Pick any two cases. "Best" = the best slot for that case.</p>
      <div class="pickers">${picker("a", A)}${picker("b", Bc)}</div></section>`;
    if (!a || !b) return pick + `<section class="card"><div class="empty">${!a ? "Team A" : "Team B"} has not been run.</div></section>`;
    const name = (c, x) => `${caseName(c.season, c.target, c.adp, c.rule)} · slot ${x.slot}${x.R.ties.includes(x.slot) ? " (best)" : ""}`;
    // the same measures for both teams: every stage window of every target, plus weeks 1-17
    const seen = new Set(), measures = [];
    for (const t of M.targets) for (const s of t.stages) { const key = s.weeks.join(","); if (!seen.has(key)) { seen.add(key); measures.push(s); } }
    if (!seen.has(WEEKS.join(","))) measures.push({label: allWeeks, weeks: WEEKS});
    measures.sort((x, y) => x.weeks.length - y.weeks.length || y.weeks[0] - x.weeks[0]);
    const mrows = measures.map(ms => {
      const va = windowPts(a.rows, ms.weeks), vb = windowPts(b.rows, ms.weeks), d = vb - va;
      return `<tr><th scope="row" class="l">${escH(ms.label)}</th><td>${f2(va)}</td><td>${f2(vb)}</td><td>${signed(d)}</td></tr>`;
    }).join("");
    const wa = weekly(a.rows), wb = weekly(b.rows);
    const tip = i => `Week ${WEEKS[i]}\nA: ${f2(wa[i])}\nB: ${f2(wb[i])}\nB ${MINUS} A: ${signed(wb[i] - wa[i])}`;
    const summary = `<section class="card" aria-labelledby="cmp-title">
      <h3 id="cmp-title">Points</h3>
      <p class="meta small"><span class="key line" style="background:var(--s1)"></span><b>A</b> ${escH(name(A, a))}<br>
        <span class="key line" style="background:var(--s2)"></span><b>B</b> ${escH(name(Bc, b))}</p>
      <div class="scroll"><table style="width:auto;min-width:min(100%, 360px)"><thead><tr><th class="l" scope="col">Weeks</th><th scope="col">Team A</th><th scope="col">Team B</th><th scope="col">B ${MINUS} A</th></tr></thead><tbody>${mrows}</tbody></table></div>
      <h3 style="margin-top:14px">${term("lineup", "Best-ball lineup")} points by week</h3>
      <div class="chart" id="cmpchart">${twoLines(wa, wb, chartWidth(), tip)}</div>
      <div class="legend"><span><span class="key line" style="background:var(--s1)"></span>Team A</span><span><span class="key line" style="background:var(--s2)"></span>Team B</span><span>Hover or focus a week for both values</span></div>
    </section>`;
    // roster side by side
    const all = new Map();
    for (const x of a.rows) all.set(x.pid, {name: x.name, pos: x.pos, a: x});
    for (const x of b.rows) { const e = all.get(x.pid) || {name: x.name, pos: x.pos}; e.b = x; all.set(x.pid, e); }
    const both = [...all.values()].filter(e => e.a && e.b).length;
    const list = [...all.values()].sort((p, q) => Math.min(p.a ? p.a.pick : 999, p.b ? p.b.pick : 999) - Math.min(q.a ? q.a.pick : 999, q.b ? q.b.pick : 999));
    const cell = x => x ? `${pickLabel(x.pick)} <span class="muted small">(${x.pick})</span>` : '<span class="muted">-</span>';
    const rws = list.map(e => `<tr><th scope="row" class="l sticky" style="font-weight:500">${escH(e.name)}</th>` +
      `<td class="l">${e.a && e.b ? "both" : e.a ? "A only" : "B only"}</td><td class="l">${posChip(e.pos)}</td>` +
      `<td>${cell(e.a)}</td><td>${e.a ? startsOf(e.a) : ""}</td><td>${cell(e.b)}</td><td>${e.b ? startsOf(e.b) : ""}</td></tr>`).join("");
    const roster = `<section class="card" aria-labelledby="cr-title"><div class="hrow"><h3 id="cr-title">Rosters</h3><span class="muted">${both} of 18 players in both teams</span></div>
      <div class="scroll"><table><caption class="sr">The players of both teams: in both, in A only or in B only, with each team's pick and weeks started.</caption>
      <thead><tr><th class="l sticky" scope="col">Player</th><th class="l" scope="col">In</th><th class="l" scope="col">Pos</th><th scope="col">${term("pick", "A pick")}</th><th scope="col">${term("starts", "A starts")}</th>
      <th scope="col">B pick</th><th scope="col">B starts</th></tr></thead><tbody>${rws}</tbody></table></div></section>`;
    return pick + summary + roster;
  }

  // ---------------------------------------------------------------- view: players
  let PINDEX = null;
  function playerIndex() {
    if (PINDEX) return PINDEX;
    const by = new Map();
    for (const s of SEASONS) {
      const S = SEASON(s), cnt = new Array(S.players.length).fill(0);
      let total = 0;
      for (const m of Object.values(S.cases)) for (const r of Object.values(m)) for (const t of Object.values(r)) for (const c of Object.values(t)) {
        total++;
        for (const e of c.r) cnt[e[0]]++;
      }
      S.players.forEach(([pid, name, pos], i) => {
        const e = by.get(pid) || {pid, name, pos, key: norm(name), seasons: []};
        e.name = name; e.key = norm(name);
        e.seasons.push({s, i, n: cnt[i], total, pos});
        by.set(pid, e);
      });
    }
    PINDEX = [...by.values()];
    return PINDEX;
  }
  function searchPlayers(q) {
    const toks = norm(q).split(" ").filter(Boolean);
    if (!toks.length) return [];
    return playerIndex().filter(e => toks.every(t => e.key.includes(t)))
      .sort((a, b) => sum(b.seasons.map(x => x.n)) - sum(a.seasons.map(x => x.n)) || a.name.localeCompare(b.name));
  }
  function playerDetail(e) {
    const blocks = e.seasons.slice().sort((a, b) => b.s - a.s).map(ps => {
      const S = SEASON(ps.s);
      const rows = [];
      for (const m of M.modes) for (const r of M.rules) {
        if (!S.cases[m.key] || !S.cases[m.key][r.key]) continue;
        const cells = M.targets.map(t => {
          const cs = cset(ps.s, m.key, r.key, t.key), slots = Object.keys(cs).sort((a, b) => a - b);
          if (!slots.length) return `<td class="muted">-</td>`;
          const hits = slots.filter(k => cs[k].r.some(x => x[0] === ps.i));
          if (!hits.length) return `<td class="muted">0 of ${slots.length}</td>`;
          const picks = hits.map(k => cs[k].r.find(x => x[0] === ps.i)[1]);
          const tip = `In the ${t.label.toLowerCase()} teams of slot${hits.length > 1 ? "s" : ""} ${hits.join(", ")}\nPicks ${pickLabel(Math.min(...picks))} to ${pickLabel(Math.max(...picks))}`;
          return `<td><a href="${escH(teamLink(ps.s, t.key, m.key, r.key, hits[0]))}" data-tip="${escH(tip)}">${hits.length} of ${slots.length}</a></td>`;
        }).join("");
        rows.push(`<tr><th scope="row" class="l" style="font-weight:500">${escH(m.label)} · ${escH(r.label)}</th>${cells}</tr>`);
      }
      const P = S.players[ps.i];
      return `<div><h3>${ps.s} <span class="muted small" style="font-weight:400">${posChip(ps.pos)} · in ${ps.n} of ${ps.total} teams (${pct(ps.n / ps.total)}) · ${f1(sum(P[3]))} points in weeks 1-17</span></h3>
        <div class="scroll"><table class="pgrid" style="width:auto;min-width:min(100%, 420px)"><thead><tr><th class="l" scope="col">Setting</th>${M.targets.map(t => `<th scope="col">${escH(t.label)} slots</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div></div>`;
    }).join("");
    return `<div class="results"><h2>${escH(e.name)}</h2><p class="meta">Number of the 12 slots whose best team includes him, by setting and target. Click a count to open the first of those teams.</p>${blocks}</div>`;
  }
  function playerResults() {
    const idx = playerIndex();
    if (st.player) {
      const e = idx.find(x => x.pid === st.player);
      if (e) return playerDetail(e);
    }
    const q = st.q.trim();
    if (q) {
      const hits = searchPlayers(q);
      if (!hits.length) return `<p class="empty">No player in any best team matches "${escH(q)}".</p>`;
      if (hits.length === 1) return playerDetail(hits[0]);
      return `<p class="meta">${hits.length} players match. Pick one:</p><div class="plist">${hits.slice(0, 60).map(e =>
        `<a href="${escH(link({player: e.pid, q: ""}))}">${escH(e.name)} <span class="muted small">${e.seasons.map(x => x.s).join(", ")}</span></a>`).join("")}</div>`;
    }
    // no search: the players every solved team of their season includes, then the next most common
    const all = [];
    for (const e of idx) for (const ps of e.seasons) all.push({e, ps, share: ps.n / ps.total});
    all.sort((a, b) => b.share - a.share || b.ps.n - a.ps.n || a.e.name.localeCompare(b.e.name));
    const pl = x => `<span class="nw"><a href="${escH(link({player: x.e.pid, q: ""}))}">${escH(x.e.name)}</a> <span class="muted small">${escH(x.ps.pos)}</span></span>`;
    const full = all.filter(x => x.ps.n === x.ps.total), rest = all.filter(x => x.ps.n < x.ps.total).slice(0, 20);
    const everyRows = SEASONS.slice().reverse().map(s => {
      const xs = full.filter(x => x.ps.s === s).sort((a, b) => a.e.name.localeCompare(b.e.name));
      return `<tr><th scope="row" class="l">${s}</th><td class="l">${xs.length ? xs.map(pl).join(", ") : '<span class="muted">none</span>'}</td></tr>`;
    }).join("");
    return `<div><h3>In every best team of the season</h3><p class="meta small">${full.length} player-seasons are in all of their season's solved teams
      (every target, ADP mode, rule and slot: ${[...new Set(all.map(x => x.ps.total))].sort((x, y) => y - x).join(" or ")} teams, depending on the ADP modes the season has).</p>
      <div class="scroll"><table class="every"><caption class="sr">Players in every solved team of their season</caption>
      <thead><tr><th scope="col" class="l">Season</th><th scope="col" class="l">Players</th></tr></thead><tbody>${everyRows}</tbody></table></div>
      <h3 style="margin-top:18px">In the most best teams after those</h3><p class="meta small">${term("share", "Share")} of the season's solved teams that include the player. Top ${rest.length} of the other ${(all.length - full.length).toLocaleString("en-US")} player-seasons.</p>
      <div class="meters">${rest.map(x => `<div class="meter"><span>${pl(x)} <span class="muted small">${x.ps.s}</span></span>` +
        `<div class="track" role="img" aria-label="${pct(x.share)}"><div class="fill" style="width:${(x.share * 100).toFixed(1)}%"></div></div><span class="fig">${x.ps.n} of ${x.ps.total} teams · ${pct(x.share)}</span></div>`).join("")}</div></div>`;
  }
  function viewPlayers() {
    const names = [...new Set(playerIndex().map(e => e.name))].sort();
    return `<section class="card" aria-labelledby="pl-title"><h2 id="pl-title">Which best teams include a player?</h2>
      <p class="meta">Search every season's best teams (${playerIndex().length.toLocaleString("en-US")} players appear in at least one).</p>
      <label class="sr" for="q">Player name</label>
      <input type="search" id="q" list="pnames" placeholder="Player name, e.g. Ja'Marr Chase" value="${escH(st.player ? "" : st.q)}" autocomplete="off">
      <datalist id="pnames">${names.map(n => `<option value="${escH(n)}">`).join("")}</datalist>
      ${st.player ? ` <a class="btn small" href="${escH(link({player: "", q: ""}))}">Clear</a>` : ""}
      <div id="presults" aria-live="polite">${playerResults()}</div></section>`;
  }

  // ---------------------------------------------------------------- view: method and definitions
  function viewMethod() {
    const g = (k, t) => `<dt id="m-${escH(k)}">${t}</dt><dd>${escH(GLOSS[k])}</dd>`;
    const tg = M.targets.map(t => `<dt>${escH(t.label)}</dt><dd>${escH(t.desc)} Stages: ${t.stages.map(s => escH(s.label)).join(", then ")}.</dd>`).join("");
    const md = M.modes.map(m => `<dt>${escH(m.label)}</dt><dd>${escH(m.desc)}</dd>`).join("");
    const rl = M.rules.map(r => `<dt>${escH(r.label)}</dt><dd>${escH(r.desc)}</dd>`).join("");
    const srcs = SEASONS.map(s => `<tr><th scope="row" class="l">${s}</th><td>${escH(SEASON(s).note)}</td></tr>`).join("");
    return `<section class="card prose" aria-labelledby="me-title">
      <h2 id="me-title">How the teams are found</h2>
      <p>For each season, draft slot, target, ADP mode and availability rule, the page shows the best 18-player team a drafter could
        have taken: every pick had to be a player still available at that pick according to ADP, and the team is scored with hindsight
        under Underdog's best-ball rules. Each case is a mixed-integer program solved exactly with HiGHS.</p>
      <ul>
        <li><b>Draft legality.</b> With picks p1 &lt; ... &lt; p18, a roster can be drafted exactly when, for every i, at most i&minus;1 of its
          players have ADP (plus the rule's slack) below p<sub>i</sub>. So slot 1 (picks 1, 24, 25, 48, ...) can hold one player with ADP under 24,
          three under 48, and so on.</li>
        <li><b>Lineups.</b> Each week's best lineup is part of the model, so depth for byes and injuries is valued.</li>
        <li><b>Tiebreaks</b> are solved in order: the first target is held at its best while the next is maximised.</li>
        <li><b>Fluid ADP</b> asks for the best single draft day; the search is exact.</li>
        <li>Every answer is re-checked with a plain lineup scorer and a pick-by-pick legality check.</li>
      </ul>
      <h3>Targets</h3><dl class="gloss">${tg}</dl>
      <h3>ADP modes</h3><dl class="gloss">${md}</dl>
      <h3>Availability rules</h3><dl class="gloss">${rl}</dl>
      <h3>Every column and term</h3>
      <dl class="gloss">${g("pick", "Pick")}${g("slot", "Slot")}${g("pos", "Pos")}${g("adp", "ADP")}${g("vs_adp", "vs ADP")}${g("target_pts", "Target pts")}
        ${g("wk_total", "Wk 1-17")}${g("starts", "Starts")}${g("lineup", "Best-ball lineup")}${g("tiebreak", "Tiebreak")}${g("best", "Best slot")}
        ${g("gap", "Gap")}${g("times_best", "Best or level-best")}${g("avg_gap", "Average gap")}${g("draft_day", "Draft day")}${g("optimum", "Proven optimum")}
        ${g("open", "Open picks")}${g("source", "ADP source")}${g("share", "Share of teams")}</dl>
      <h3>Format and scoring</h3>
      <p>12 teams, 18 rounds, snake draft. Lineup each week: QB, 2 RB, 3 WR, TE, FLEX (RB/WR/TE), chosen automatically.
        Positions are Underdog's. Weekly stats: nflverse. Seasons before 2021 had 16 games; "week 17" there is the last regular-season week.</p>
      <table><thead><tr><th scope="col">Stat</th><th scope="col">Points</th></tr></thead><tbody>
        <tr><td>Passing yard / TD / interception</td><td>0.04 / 4 / &minus;1</td></tr>
        <tr><td>Rushing or receiving yard / TD</td><td>0.1 / 6</td></tr>
        <tr><td>Reception</td><td>0.5</td></tr>
        <tr><td>2-point conversion</td><td>2</td></tr>
        <tr><td>Fumble lost (any, returns too)</td><td>&minus;2</td></tr>
        <tr><td>Return TD, fumble-recovery TD</td><td>6 (return yards score nothing)</td></tr></tbody></table>
      <h3>ADP by season</h3>
      <div class="scroll"><table><tbody>${srcs}</tbody></table></div>
      <p>2021-2025: the ADP Underdog displayed on every Best Ball Mania pick, median per day. A day counts when 10 or more drafts started on it; final ADP is the last such day (2024: Aug 31, the last BBM V draft start). 2020 (BBM I): only the round each player went in is published, so ADP is
        estimated as 12 &times; (average round &minus; 1) + 6.5. 2008-2019: Fantasy Football Calculator mock drafts (half-PPR from 2018, PPR 2010-2017,
        standard 2008-2009), with everyone on a week-1 roster whom the list missed available at any pick. 2026 (BBM VII) appears once week 17 has been played.</p>
      <h3>Known limits</h3>
      <ul>
        <li>ADP is an average: at his ADP a player was still there in 55-70% of real drafts, and a round later almost never in rounds 1-4. &ldquo;+1 round&rdquo; is a ceiling, not a typical draft.</li>
        <li>2020 ADP is estimated from rounds (to within about half a round).</li>
        <li>2008-2019 ADP comes from FFC mock drafts taken in the last day or two before the season. Their lists end around pick 160, so in rounds 14-18
          every unlisted player on a week-1 roster counts as available ("not in list"); in an 18-round draft some of them would have gone before those picks.</li>
        <li>Weekly points use nflverse's final stats; Underdog occasionally kept a pre-correction number (seen only in 2022, at most 2 points).</li>
        <li>Final-ADP pool: a player nobody drafted in the last 7 days of BBM is treated as not draftable.</li>
      </ul>
      <p>Full method, sources and checks: <a href="${REPO}#readme">README</a>. Code: <a href="${REPO}">github.com/pjmerica/optimatization</a>.</p>
    </section>`;
  }

  // ---------------------------------------------------------------- render + events
  const VIEW_FN = {team: viewTeam, seasons: viewSeasons, compare: viewCompare, players: viewPlayers, method: viewMethod};
  function renderGloss() {
    const el = doc.getElementById("gloss");
    if (el) el.innerHTML = Object.entries(GLOSS).map(([k, v]) => `<span id="g-${escH(k)}">${escH(v)}</span>`).join("");
  }
  function render() {
    const html = VIEW_FN[st.view]();   // may correct st (unavailable mode, missing slot)
    const tabs = doc.getElementById("tabs");
    if (tabs) tabs.innerHTML = VIEWS.map(([k, l]) => `<a href="${escH(hashOf(Object.assign({}, st, {view: k})))}" ${k === st.view ? 'aria-current="page"' : ""}>${l}</a>`).join("");
    const bar = doc.getElementById("bar");
    if (bar) bar.innerHTML = filterBar();
    const view = doc.getElementById("view");
    if (view) view.innerHTML = html;
    const foot = doc.getElementById("foot");
    if (foot) foot.innerHTML = `${B.cases.toLocaleString("en-US")} solved cases · ${SEASONS.length} seasons` +
      (SEASONS.length ? ` (${SEASONS[0]}-${LAST})` : "") + (B.version ? ` · data version ${escH(B.version)}` : "") +
      ` · <a href="${REPO}">Code and method</a>`;
    doc.title = st.view === "team" ? `${caseName(st.season, st.target, st.adp, st.rule)} · Best Best Ball Teams Ever` : `${VIEWS.find(v => v[0] === st.view)[1]} · Best Best Ball Teams Ever`;
    const h = hashOf(st);
    if (W.location && W.location.hash !== h && W.history && W.history.replaceState) W.history.replaceState(null, "", h);
    hideTip();
    lastWidth = W.innerWidth;
  }
  function go(patch) {
    const next = clean(Object.assign({}, st, patch));
    const h = hashOf(next);
    if (W.location.hash === h) { st = next; render(); return; }
    W.location.hash = h;   // hashchange renders
  }
  function patchFrom(s) {
    const o = {};
    for (const part of String(s).split("&")) { const i = part.indexOf("="); if (i > 0) o[part.slice(0, i)] = decodeURIComponent(part.slice(i + 1)); }
    return o;
  }

  // tooltip: one element, on hover and keyboard focus; text set with textContent
  let tipEl = null;
  function showTip(el, ev) {
    const text = el.getAttribute("data-tip") || GLOSS[el.getAttribute("data-g")];
    if (!text || !tipEl) return;
    tipEl.textContent = text;
    tipEl.hidden = false;
    const r = el.getBoundingClientRect(), tw = tipEl.offsetWidth, th = tipEl.offsetHeight;
    let x = ev && ev.clientX != null ? ev.clientX + 12 : r.left, y = (ev && ev.clientY != null ? ev.clientY : r.bottom) + 14;
    if (x + tw > W.innerWidth - 8) x = Math.max(8, W.innerWidth - tw - 8);
    if (y + th > W.innerHeight - 8) y = Math.max(8, (ev && ev.clientY != null ? ev.clientY : r.top) - th - 10);
    tipEl.style.left = x + "px"; tipEl.style.top = y + "px";
  }
  function hideTip() { if (tipEl) tipEl.hidden = true; }
  function highlight(pid, onOff) {
    const board = doc.getElementById("board");
    if (!board || !board.querySelectorAll) return;
    board.querySelectorAll(".cell[data-pid]").forEach(c => c.classList.toggle("hl", onOff && c.getAttribute("data-pid") === pid));
  }

  let lastWidth = 0, resizeTimer = null;
  function bind() {
    tipEl = doc.getElementById("tip");
    doc.addEventListener("click", e => {
      if (e.target.closest && e.target.closest("a.skip")) {
        // the hash holds the page state, so "#view" would reset it: move focus instead
        e.preventDefault();
        const v = doc.getElementById("view");
        if (v) { v.focus({preventScroll: true}); v.scrollIntoView(); }
        return;
      }
      const b = e.target.closest && e.target.closest("[data-set]");
      if (b && !b.disabled) { e.preventDefault(); go(patchFrom(b.getAttribute("data-set"))); }
    });
    doc.addEventListener("change", e => {
      const k = e.target.getAttribute && e.target.getAttribute("data-key");
      if (!k) return;
      const p = {[k]: e.target.value};
      if (["season", "target", "adp", "rule"].includes(k)) Object.assign(p, {slot: "", week: ""});
      if (["bseason", "btarget", "badp", "brule"].includes(k)) p.bslot = "";
      go(p);
    });
    doc.addEventListener("input", e => {
      if (e.target.id !== "q") return;
      st.q = e.target.value.slice(0, 80); st.player = "";
      const r = doc.getElementById("presults");
      if (r) r.innerHTML = playerResults();
      W.history.replaceState(null, "", hashOf(st));
    });
    const over = e => {
      const el = e.target.closest && e.target.closest("[data-tip],[data-g]");
      if (el) showTip(el, e.type === "focusin" ? null : e); else hideTip();
      const cell = e.target.closest && e.target.closest(".cell[data-pid]");
      highlight(cell ? cell.getAttribute("data-pid") : "", !!cell);
    };
    doc.addEventListener("pointerover", over);
    doc.addEventListener("focusin", over);
    doc.addEventListener("pointerout", e => { if (!e.relatedTarget || !(e.relatedTarget.closest && e.relatedTarget.closest("[data-tip],[data-g]"))) { hideTip(); highlight("", false); } });
    doc.addEventListener("focusout", () => { hideTip(); highlight("", false); });
    doc.addEventListener("keydown", e => { if (e.key === "Escape") hideTip(); });
    W.addEventListener("scroll", hideTip, {passive: true});
    W.addEventListener("hashchange", () => {
      const prev = st.view;
      st = parse(W.location.hash);
      render();
      if (st.view !== prev) { W.scrollTo(0, 0); const v = doc.getElementById("view"); if (v && v.focus) v.focus({preventScroll: true}); }
    });
    W.addEventListener("resize", () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => { if (Math.abs(W.innerWidth - lastWidth) > 30 && (st.view === "team" || st.view === "compare")) render(); }, 150);
    });
    const tb = doc.getElementById("theme");
    if (tb) {
      const cur = () => doc.documentElement.dataset.theme || "auto";
      const show = () => { tb.textContent = `Theme: ${cur()}`; tb.setAttribute("aria-label", `Colour theme: ${cur()}. Click to change.`); };
      tb.addEventListener("click", () => {
        const next = {auto: "light", light: "dark", dark: "auto"}[cur()];
        if (next === "auto") delete doc.documentElement.dataset.theme; else doc.documentElement.dataset.theme = next;
        try { if (next === "auto") W.localStorage.removeItem("bb-theme"); else W.localStorage.setItem("bb-theme", next); } catch (e) { /* private mode */ }
        show();
      });
      show();
    }
  }

  W.BBApp = {parse, hashOf, clean, fixCase, ranking, hydrate, weekly, lineupOf, render, gapBins, searchPlayers,
    views: VIEW_FN, get state() { return st; }, set state(v) { st = clean(Object.assign(DEF(), v)); }, GLOSS};
  if (doc && doc.getElementById) {
    st = parse(W.location ? W.location.hash : "");
    renderGloss();
    bind();
    render();
  }
})();
