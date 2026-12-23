// Smoke test for the teams page: runs docs/app.js against the real docs/teams_data.js in a minimal DOM stub.
//   node tests/site_smoke.js [docs dir]        (tests/test_site.py runs it under pytest)
// Renders every case, every overview setting, compare, players, method and old-style links; follows every button;
// fails on any exception, on "undefined"/"NaN" in the page, or on a number that disagrees with the data.
"use strict";
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const docs = process.argv[2] || path.join(__dirname, "..", "docs");
const errors = [];
const fail = (msg) => { errors.push(msg); if (errors.length > 40) finish(); };

// ---------------------------------------------------------------- DOM stub
function el(id) {
  return {
    id, innerHTML: "", textContent: "", hidden: false, style: {}, dataset: {}, clientWidth: 0, offsetWidth: 120, offsetHeight: 40,
    attrs: {}, getAttribute(k) { return this.attrs[k] ?? null; }, setAttribute(k, v) { this.attrs[k] = String(v); },
    classList: {toggle() {}, add() {}, remove() {}}, querySelectorAll() { return []; }, addEventListener() {},
    focus() { focused = this.id; }, scrollIntoView() {}, getBoundingClientRect() { return {left: 0, top: 0, right: 100, bottom: 20, width: 100, height: 20}; },
  };
}
const els = {};
let focused = "";
const docHandlers = {}, winHandlers = {};
const document = {
  title: "", documentElement: {dataset: {}},
  getElementById(id) { return els[id] || (els[id] = el(id)); },
  addEventListener(t, f) { (docHandlers[t] = docHandlers[t] || []).push(f); },
};
let hash = "";
const location = {
  get hash() { return hash; },
  set hash(v) { hash = v.startsWith("#") ? v : "#" + v; (winHandlers.hashchange || []).forEach(f => f({})); },
};
const storage = {};
const window = {
  document, location, innerWidth: 1400, innerHeight: 900,
  history: {replaceState(_s, _t, h) { hash = h; }},
  addEventListener(t, f) { (winHandlers[t] = winHandlers[t] || []).push(f); },
  scrollTo() {}, setTimeout, clearTimeout,
  localStorage: {getItem: k => storage[k] ?? null, setItem: (k, v) => { storage[k] = String(v); }, removeItem: k => { delete storage[k]; }},
};
window.window = window;
const ctx = vm.createContext(window);
for (const f of ["teams_data.js", "app.js"]) vm.runInContext(fs.readFileSync(path.join(docs, f), "utf8"), ctx, {filename: f});

const B = window.BB, A = window.BBApp, M = B.meta;
if (!B || !A) { console.error("page did not load"); process.exit(1); }
const view = () => els.view.innerHTML;
function nav(h) {
  try { location.hash = h; } catch (e) { fail(`${h}: ${e.stack}`); return ""; }
  const html = view() + els.bar.innerHTML + els.tabs.innerHTML + els.foot.innerHTML;
  for (const bad of ["undefined", "NaN", "[object Object]", "Infinity"]) if (html.includes(bad)) fail(`${h}: page shows "${bad}" near ...${html.slice(Math.max(0, html.indexOf(bad) - 80), html.indexOf(bad) + 20)}`);
  return html;
}
const f2 = x => { const v = Math.round(x * 100) / 100; return (v < 0 ? "\u2212" : "") + Math.abs(v).toFixed(2); };
const on = (mask, w) => Math.floor(mask / 2 ** (w - 1)) % 2 === 1;
const q = o => "#" + Object.entries(o).map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");

// ---------------------------------------------------------------- 1. the data itself
const seasons = Object.keys(B.seasons);
let n = 0;
for (const s of seasons) {
  const S = B.seasons[s];
  for (const [m, byR] of Object.entries(S.cases)) for (const [r, byT] of Object.entries(byR)) for (const [t, byS] of Object.entries(byT)) {
    const T = M.targets.find(x => x.key === t);
    if (!T) fail(`${s} ${m} ${r}: target ${t} missing from meta`);
    if (!M.modes.find(x => x.key === m)) fail(`${s}: mode ${m} missing from meta`);
    if (!M.rules.find(x => x.key === r)) fail(`${s}: rule ${r} missing from meta`);
    for (const [slot, c] of Object.entries(byS)) {
      n++;
      const id = `${s}/${m}/${r}/${t}/${slot}`;
      if (c.r.length + c.open !== M.rounds) fail(`${id}: ${c.r.length} picks + ${c.open} open != ${M.rounds}`);
      const picks = c.r.map(e => e[1]);
      const want = Array.from({length: M.rounds}, (_, i) => i % 2 === 0 ? i * M.teams + +slot : (i + 1) * M.teams - +slot + 1);
      if (c.open === 0 && picks.join() !== want.join()) fail(`${id}: picks ${picks} are not slot ${slot}'s snake picks`);
      for (const [pi] of c.r) if (!S.players[pi]) fail(`${id}: player index ${pi} missing`);
      // every stage value = the lineup points over its weeks; 8 starters a week (bitmask check)
      T && T.stages.forEach((sg, i) => {
        let tot = 0;
        for (const [pi, , , mask] of c.r) for (const w of sg.weeks) if (on(mask, w)) tot += S.players[pi][3][w - 1];
        if (Math.abs(tot - c.v[i]) > 0.006) fail(`${id}: stage ${sg.label} ${c.v[i]} but lineup points add to ${tot}`);
      });
      let all = 0;
      for (const w of M.weeks) {
        let k = 0;
        for (const [pi, , , mask] of c.r) if (on(mask, w)) { k++; all += B.seasons[s].players[pi][3][w - 1]; }
        const size = Object.values(M.lineup).reduce((a, b) => a + b, 0) + M.flex;
        if (k > size) fail(`${id}: ${k} starters in week ${w}`);
      }
      if (Math.abs(all - c.tot) > 0.006) fail(`${id}: weeks 1-17 ${c.tot} but lineup points add to ${all}`);
    }
  }
}
if (n !== B.cases) fail(`BB.cases says ${B.cases}, the data holds ${n}`);
console.log(`data: ${n} cases, ${seasons.length} seasons (${seasons[0]}-${seasons[seasons.length - 1]}), version ${B.version}`);

// ---------------------------------------------------------------- 2. every case's team view
let views = 0;
for (const s of seasons) for (const [m, byR] of Object.entries(B.seasons[s].cases)) for (const [r, byT] of Object.entries(byR)) for (const [t, byS] of Object.entries(byT)) {
  const ranked = A.ranking(byS);
  for (const [slot, c] of Object.entries(byS)) {
    const h = q({view: "team", season: s, target: t, adp: m, rule: r, slot});
    const html = nav(h);
    views++;
    const st = A.state;
    if (st.season !== s || st.adp !== m || st.rule !== r || st.slot !== slot) fail(`${h}: state became ${JSON.stringify(st)}`);
    if (!html.includes(`<span class="val">${f2(c.v[0])}</span>`)) fail(`${h}: hero value ${f2(c.v[0])} not shown`);
    if (!html.includes(`<td>${f2(c.tot)}</td>`)) fail(`${h}: weeks 1-17 total ${f2(c.tot)} not in the roster footer`);
    for (const [pi] of c.r) {
      const name = B.seasons[s].players[pi][1].replace(/[&<>"']/g, ch => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[ch]));
      if (!html.includes(name)) fail(`${h}: player ${name} missing`);
    }
    const note = (html.match(/<div class="kpi hero">.*?<span class="note">(.*?)<\/span><\/div>/s) || [])[1] || "";
    if (!note.startsWith(`Slot ${slot} · `)) fail(`${h}: headline note does not name slot ${slot}: ${note.slice(0, 80)}`);
    if (ranked.ties.includes(slot) !== note.includes('data-g="best"')) fail(`${h}: best-slot note wrong: ${note.slice(0, 120)}`);
    if (!ranked.ties.includes(slot) && !note.includes(`(slot ${ranked.best})`)) fail(`${h}: note does not name the best slot ${ranked.best}`);
  }
  // the best slot is shown when no slot is given
  const html = nav(q({view: "team", season: s, target: t, adp: m, rule: r}));
  if (!html.includes(`<span class="val">${f2(byS[ranked.best].v[0])}</span>`)) fail(`${s}/${m}/${r}/${t}: default slot is not the best`);
}
// every week of one case, every sort
for (const w of M.weeks) nav(q({view: "team", season: seasons[seasons.length - 1], week: w}));
for (const k of ["name", "pos", "adp", "vs", "tgt", "tot", "starts", "w17", "w1", "bogus"]) nav(q({view: "team", sort: k}));
console.log(`team view: ${views} cases rendered`);

// ---------------------------------------------------------------- 3. overview, compare, players, method
for (const t of M.targets) for (const m of M.modes) for (const r of M.rules) {
  const html = nav(q({view: "seasons", target: t.key, adp: m.key, rule: r.key}));
  // one row per season, or one row for a run of seasons without this ADP mode ("2008-2019")
  const heads = [...html.matchAll(/<th scope="row" class="l[^"]*">(\d{4})(?:-(\d{4}))?<\/th>/g)].map(x => [+x[1], +(x[2] || x[1])]);
  for (const s of seasons) if (!heads.some(([a, b]) => a <= +s && +s <= b)) fail(`seasons ${t.key}/${m.key}/${r.key}: no row for ${s}`);
}
const last = seasons[seasons.length - 1], first = seasons[0];
nav(q({view: "compare"}));
nav(q({view: "compare", season: last, target: "week17", adp: "fluid", rule: "fall1", slot: 3, bseason: first, btarget: "season", badp: "fluid", brule: "strict", bslot: 12}));
nav(q({view: "compare", season: first, bseason: last, btarget: "weeks15_17"}));
nav(q({view: "players"}));
const lead = view();
if (!lead.includes("In every best team of the season") || !lead.includes("In the most best teams")) fail("players: no leaderboard");
for (const s of seasons) if (!lead.includes(`<th scope="row" class="l">${s}</th>`)) fail(`players: no every-team row for ${s}`);
for (const name of ["chase", "Ja'Marr", "taylor", "zzzz", "a", "  "]) nav(q({view: "players", q: name}));
const pids = [...new Set(Object.values(B.seasons).flatMap(S => S.players.slice(0, 3).map(p => p[0])))];
for (const pid of pids.slice(0, 10)) {
  const html = nav(q({view: "players", player: pid}));
  if (!html.includes("slots</th>")) fail(`players ${pid}: no detail table`);
}
const meth = nav(q({view: "method"}));
for (const k of Object.keys(A.GLOSS)) if (!els.gloss.innerHTML.includes(`id="g-${k}"`)) fail(`glossary entry ${k} not in the hidden glossary`);
if (!meth.includes("Every column and term")) fail("method: no glossary");

// ---------------------------------------------------------------- 4. old and broken links
const legacy = nav("#2024/week17/final_strict/4");
if (A.state.season !== "2024" || A.state.slot !== "4" || A.state.adp !== "final") fail(`legacy link parsed as ${JSON.stringify(A.state)}`);
const ffc = seasons.find(s => B.seasons[s].source === "ffc");
if (ffc) {
  const html = nav(q({view: "team", season: ffc, adp: "fluid"}));
  if (!html.includes("available for")) fail(`${ffc} fluid: no notice`);
  if (A.state.adp === "fluid") fail(`${ffc} fluid: did not fall back to a mode the season has`);
}
for (const h of ["", "#", "#view=nope", "#view=team&season=1999&slot=44&week=99", "#season=%E0%A4%A", "#2024", "#a/b/c/d/e", "#view=players&q=%3Cscript%3E"]) nav(h);
if (view().includes("<script>")) fail("search text is not escaped");

// ---------------------------------------------------------------- 5. follow every button on a few pages
const clickAll = (h) => {
  nav(h);
  const sets = [...(els.bar.innerHTML + view()).matchAll(/data-set="([^"]*)"/g)].map(x => x[1].replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&#39;/g, "'"));
  for (const s of sets) {
    nav(h);
    const target = {disabled: false, getAttribute: k => (k === "data-set" ? s : null)};
    try { (docHandlers.click || []).forEach(f => f({target: {closest: sel => (sel === "[data-set]" ? target : null)}, preventDefault() {}})); } catch (e) { fail(`${h} click ${s}: ${e.stack}`); }
    const html = view();
    if (html.includes("undefined") || html.includes("NaN")) fail(`${h} click ${s}: bad page`);
  }
  return sets.length;
};
let clicks = 0;
clicks += clickAll(q({view: "team", season: last, target: "week17", adp: "final", rule: "strict"}));
clicks += clickAll(q({view: "team", season: first}));
clicks += clickAll(q({view: "seasons"}));
clicks += clickAll(q({view: "compare"}));
// selects (change events)
for (const [k, v] of [["season", first], ["target", "season"], ["adp", "fluid"], ["rule", "fall1"], ["bseason", last], ["bslot", "5"], ["bslot", ""]]) {
  nav(q({view: "compare"}));
  try { (docHandlers.change || []).forEach(f => f({target: {value: v, getAttribute: a => (a === "data-key" ? k : null)}})); } catch (e) { fail(`change ${k}: ${e.stack}`); }
}
// search box typing
nav(q({view: "players"}));
for (const v of ["j", "ja", "jam", "jamarr chase", ""]) {
  try { (docHandlers.input || []).forEach(f => f({target: {id: "q", value: v}})); } catch (e) { fail(`typing ${v}: ${e.stack}`); }
}
// the skip link moves focus and keeps the page state (the hash holds the state)
{
  const h = q({view: "team", season: last, slot: "5"});
  nav(h); focused = "";
  let prevented = false;
  try { (docHandlers.click || []).forEach(f => f({target: {closest: sel => (sel === "a.skip" ? {} : null)}, preventDefault() { prevented = true; }})); } catch (e) { fail(`skip link: ${e.stack}`); }
  if (!prevented || focused !== "view" || A.state.slot !== "5" || A.state.season !== last) fail("skip link changed the page state or did not focus the content");
}
console.log(`buttons followed: ${clicks}`);

// ---------------------------------------------------------------- 6. footer counts
nav(q({view: "team"}));
const foot = els.foot.innerHTML;
if (!foot.includes(`${B.cases.toLocaleString("en-US")} solved cases · ${seasons.length} seasons`)) fail(`footer: ${foot}`);

function finish() {
  if (errors.length) { console.error(errors.slice(0, 40).join("\n")); console.error(`${errors.length} problem(s)`); process.exit(1); }
  console.log("ok");
  process.exit(0);
}
finish();
