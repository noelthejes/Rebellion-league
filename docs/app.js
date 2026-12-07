/* Rebellion Tour website. Reads data.json (written by the league robot) and
   league-info.json (history and settings you can edit by hand). Everything
   else, tables, records and analysis, is worked out here in the browser. */
"use strict";

const DEMO = new URLSearchParams(location.search).has("demo");
let D, INFO, P = {}, F = {}, PEOPLE = {}, DIVS = [];

const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const slug = s => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
const pct = (a, b) => b ? Math.round(100 * a / b) : 0;
const fmt1 = n => (n == null || isNaN(n)) ? "–" : (Math.round(n * 10) / 10).toString();
const played = f => f.status === "confirmed";

/* ---------------------------------------------------------------- loading */
async function load() {
  const [d, info] = await Promise.all([
    fetch((DEMO ? "demo-data.json" : "data.json") + "?v=" + Date.now()).then(r => r.ok ? r.json() : null).catch(() => null),
    fetch("league-info.json?v=" + Date.now()).then(r => r.ok ? r.json() : {}).catch(() => ({})),
  ]);
  D = d || { divisions: [], players: [], fixtures: [], generated: null };
  INFO = info || {};
  D.players.forEach(p => { P[p.id] = p; (PEOPLE[p.discord_id] ||= { id: p.discord_id, entries: [] }).entries.push(p); });
  Object.values(PEOPLE).forEach(x => { const last = x.entries[x.entries.length - 1]; x.name = last.name; x.avatar = x.entries.map(e => e.avatar).filter(Boolean).pop(); });
  D.fixtures.forEach(f => F[f.id] = f);
  DIVS = D.divisions.slice().sort((a, b) => tier(a.name) - tier(b.name) || b.id - a.id);
  if (DEMO) $("#demo-banner").hidden = false;
  $("#footer").innerHTML = `REBELLION TOUR · NEW ERA${D.generated ? " · UPDATED " + esc(new Date(D.generated).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" })) : ""} · RESULTS ARRIVE WITHIN ~15 MIN`;
  setupSearch();
  route();
}
const tier = n => /1st|first/i.test(n) ? 1 : /2nd|second/i.test(n) ? 2 : /3rd|third/i.test(n) ? 3 : 9;
const divNames = () => [...new Set(DIVS.map(d => d.name))];
const seasonsOf = name => D.divisions.filter(d => d.name === name).sort((a, b) => b.id - a.id);
const divFixtures = id => D.fixtures.filter(f => f.division_id === id);
const person = pid => PEOPLE[P[pid]?.discord_id] || { id: "", name: "?", entries: [] };

/* ---------------------------------------------------------------- bits */
function initials(n) { const p = String(n).replace(/[_.-]/g, " ").trim().split(/\s+/); return (p.length > 1 ? p[0][0] + p[1][0] : String(n).slice(0, 2)).toUpperCase(); }
function hue(n) { let h = 0; for (const c of String(n)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function av(pidOrPerson, size = "") {
  const x = typeof pidOrPerson === "object" ? pidOrPerson : person(pidOrPerson);
  const img = x.avatar ? `<img src="${esc(x.avatar)}" alt="" loading="lazy" onerror="this.remove()">` : "";
  return `<span class="av ${size}" style="background:hsl(${hue(x.name)} 45% 72%)">${esc(initials(x.name))}${img}</span>`;
}
const who = (pid, cls = "") => `<a class="who ${cls}" href="#/p/${person(pid).id}">${av(pid)}<span>${esc(person(pid).name)}</span></a>`;
const form = arr => arr.slice(-5).map(x => `<span class="f f${x}">${x}</span>`).join("") || '<span class="mute">–</span>';
const sec = (title, body, tools = "") => `<section class="sec"><div class="sec-h"><h2>${title}</h2><div class="tools">${tools}</div></div>${body}</section>`;
const empty = t => `<div class="empty">${t}</div>`;

/* ---------------------------------------------------------------- engine */
function tableFor(divId, { venue = "all", upTo = null, last = null } = {}) {
  const div = D.divisions.find(d => d.id === divId);
  const rows = {};
  D.players.filter(p => p.division_id === divId).forEach(p => rows[p.id] = { pid: p.id, p: 0, w: 0, d: 0, l: 0, gf: 0, ga: 0, cs: 0, form: [] });
  let fx = divFixtures(divId).filter(played).filter(f => upTo == null || f.md <= upTo);
  fx.sort((a, b) => a.md - b.md || (a.confirmed_at || "").localeCompare(b.confirmed_at || ""));
  const per = {};
  fx.forEach(f => {
    [[f.home, f.hg, f.ag, "home"], [f.away, f.ag, f.hg, "away"]].forEach(([pid, gf, ga, side]) => {
      if (venue !== "all" && venue !== side) return;
      (per[pid] ||= []).push([gf, ga]);
    });
  });
  Object.entries(per).forEach(([pid, games]) => {
    const r = rows[pid]; if (!r) return;
    (last ? games.slice(-last) : games).forEach(([gf, ga]) => {
      r.p++; r.gf += gf; r.ga += ga; if (ga === 0) r.cs++;
      if (gf > ga) { r.w++; r.form.push("W"); } else if (gf === ga) { r.d++; r.form.push("D"); } else { r.l++; r.form.push("L"); }
    });
  });
  const out = Object.values(rows).map(r => ({ ...r, gd: r.gf - r.ga, pts: 3 * r.w + r.d }));
  out.sort((a, b) => b.pts - a.pts || b.gd - a.gd || b.gf - a.gf || person(a.pid).name.localeCompare(person(b.pid).name));
  return out;
}
function lastPlayedMd(divId) { return Math.max(0, ...divFixtures(divId).filter(played).map(f => f.md)); }
function streaks(results) { // results: array of 'W','D','L'
  let best = { W: 0, U: 0, L: 0 }, cur = { W: 0, U: 0, L: 0 };
  results.forEach(x => {
    cur.W = x === "W" ? cur.W + 1 : 0; cur.U = x !== "L" ? cur.U + 1 : 0; cur.L = x === "L" ? cur.L + 1 : 0;
    best.W = Math.max(best.W, cur.W); best.U = Math.max(best.U, cur.U); best.L = Math.max(best.L, cur.L);
  });
  return { best, cur };
}
function sideOf(f, pid) { return f.home === pid ? "home" : f.away === pid ? "away" : null; }
function resultFor(f, pid) { const s = sideOf(f, pid); const gf = s === "home" ? f.hg : f.ag, ga = s === "home" ? f.ag : f.hg; return { gf, ga, r: gf > ga ? "W" : gf === ga ? "D" : "L", opp: s === "home" ? f.away : f.home }; }
function analysisFor(f, pid) {
  const a = f.analysis; if (!a) return null;
  const i = sideOf(f, pid) === "home" ? 0 : 1, j = 1 - i, s = a.stats || {}, g = k => s[k] ? [s[k][i], s[k][j]] : [null, null];
  return { poss: g("possession"), shots: g("shots"), sot: g("shots_on_target"), passes: g("passes"), sp: g("successful_passes"), tackles: g("tackles"), saves: g("saves"), fouls: g("fouls"), corners: g("corners"), inter: g("interceptions") };
}
function personFixtures(discordId) {
  const ids = new Set((PEOPLE[discordId]?.entries || []).map(e => e.id));
  return D.fixtures.filter(f => ids.has(f.home) || ids.has(f.away));
}
function avgOf(list, fn) { const v = list.map(fn).filter(x => x != null && !isNaN(x)); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; }

/* ---------------------------------------------------------------- router */
window.addEventListener("hashchange", route);
function route() {
  const h = location.hash.replace(/^#\/?/, "");
  const [path, qs] = h.split("?");
  const parts = path.split("/").filter(Boolean);
  const q = new URLSearchParams(qs || "");
  let html = "", navKey = parts[0] || "home";
  try {
    if (!parts.length) html = pageHome();
    else if (parts[0] === "d") { html = pageDivision(parts[1], parts[2] || "table", q); navKey = "d/" + parts[1]; }
    else if (parts[0] === "p") html = pagePlayer(parts[1]);
    else if (parts[0] === "m") html = pageMatch(+parts[1]);
    else if (parts[0] === "h2h") html = pageH2H(parts[1], parts[2]);
    else if (parts[0] === "records") html = pageRecords();
    else if (parts[0] === "history") html = pageHistory();
    else html = empty("Page not found. <a href='#/'>Go home</a>");
  } catch (e) { console.error(e); html = empty("Something went wrong showing this page."); }
  $("#app").innerHTML = html;
  renderNav(navKey);
  afterRender();
  if (!location.hash.includes("?")) window.scrollTo(0, 0);
}
function renderNav(key) {
  const items = [["home", "#/", "Home"]];
  divNames().forEach(n => items.push(["d/" + slug(n), `#/d/${slug(n)}`, n]));
  (INFO.upcoming || []).forEach(u => { if (!divNames().includes(u.name)) items.push(["d/" + slug(u.name), `#/d/${slug(u.name)}`, u.name]); });
  items.sort((a, b) => (a[0] === "home" ? -1 : b[0] === "home" ? 1 : tier(a[2]) - tier(b[2])));
  items.push(["records", "#/records", "Records"], ["h2h", "#/h2h", "Head to head"], ["history", "#/history", "History"]);
  $("#nav").innerHTML = items.map(([k, href, label]) => `<a href="${href}${DEMO ? "" : ""}" class="${k === key ? "on" : ""}">${esc(label)}</a>`).join("");
}

/* ---------------------------------------------------------------- home */
function pageHome() {
  const recent = D.fixtures.filter(played).sort((a, b) => (b.confirmed_at || "").localeCompare(a.confirmed_at || "")).slice(0, 12);
  const tk = recent.map(f => `<b>${esc(person(f.home).name)} ${f.hg}–${f.ag} ${esc(person(f.away).name)}</b>`).join("·");
  const ticker = recent.length ? `<div class="ticker"><span>${tk}·${tk}·</span></div>` : "";
  const cards = [];
  divNames().forEach(n => {
    const d = seasonsOf(n)[0], rows = tableFor(d.id).slice(0, 5);
    const live = d.status === "running";
    cards.push([tier(n), `<a class="dcard" href="#/d/${slug(n)}"><div class="tier">${tier(n) < 9 ? "Tier " + tier(n) : "Division"} · ${esc(d.season)}</div>
      <h3>${esc(n)}</h3><div class="st">${live ? '<span class="live"></span>LIVE · MATCHDAY ' + Math.min(d.total_matchdays, d.next_matchday - 1) + " OF " + d.total_matchdays : d.status === "setup" ? "PRE-SEASON · " + D.players.filter(p => p.division_id === d.id).length + " REGISTERED" : "FINISHED"}</div>
      ${rows.some(r => r.p) ? `<ol>${rows.map((r, i) => `<li><span class="mono mute">${i + 1}</span>${av(r.pid)}<span>${esc(person(r.pid).name)}</span><span class="p">${r.pts}</span></li>`).join("")}</ol>` : ""}</a>`]);
  });
  (INFO.upcoming || []).filter(u => !divNames().includes(u.name)).forEach(u =>
    cards.push([tier(u.name), `<a class="dcard soon" href="#/d/${slug(u.name)}"><div class="tier">Tier ${tier(u.name)} · Coming soon</div><h3>${esc(u.name)}</h3><div class="st">${esc(u.note || "")}</div></a>`]));
  if (!cards.length) cards.push([0, empty("The first division is being set up. Check back soon.")]);
  cards.sort((a, b) => a[0] - b[0]);
  const invite = INFO.discord_invite ? `<a class="cta" href="${esc(INFO.discord_invite)}" target="_blank" rel="noopener">Join the Discord</a>` : "";
  const stats = allTimeTotals();
  return `${ticker}<section class="hero"><div class="kicker">${esc(INFO.title || "Rebellion Tour")} · eFootball</div>
    <div class="stamp">Original era<br>retired with respect</div>
    <h1>NEW <em>ERA</em></h1><p>${esc(INFO.tagline || "Every season, every record, from one.")}</p>
    ${invite}${!DEMO && !stats.matches ? `<a class="cta" href="?demo">See a preview season</a>` : ""}<a class="cta ghost" href="#/records">Records</a><a class="cta ghost" href="#/history">History</a></section>
    <div class="kpis"><div><b>${stats.players}</b><span>Players</span></div><div><b>${stats.matches}</b><span>Matches played</span></div><div><b>${stats.goals}</b><span>Goals</span></div><div><b>${fmt1(stats.matches ? stats.goals / stats.matches : null)}</b><span>Goals / game</span></div><div><b>${stats.analysed}</b><span>Matches analysed</span></div></div>
    ${sec("Divisions", `<div class="grid g2">${cards.map(c => c[1]).join("")}</div>`)}
    ${recent.length ? sec("Latest results", `<div class="matches">${recent.slice(0, 6).map(matchCard).join("")}</div>`) : ""}
    ${homeHighlights()}`;
}
function allTimeTotals() {
  const fx = D.fixtures.filter(played);
  return { players: Object.keys(PEOPLE).length, matches: fx.length, goals: fx.reduce((s, f) => s + f.hg + f.ag, 0), analysed: fx.filter(f => f.analysis).length };
}
function homeHighlights() {
  const r = computeRecords();
  if (!r.length) return "";
  return sec("Record book", `<div class="grid g4">${r.slice(0, 4).map(recCard).join("")}</div>`, `<a class="chip" href="#/records">All records</a>`);
}

/* ---------------------------------------------------------------- division */
function pageDivision(s, tab, q) {
  const name = divNames().find(n => slug(n) === s);
  if (!name) {
    const up = (INFO.upcoming || []).find(u => slug(u.name) === s);
    if (up) return `<div class="dhead"><div><div class="meta">Coming soon</div><h1>${esc(up.name)}</h1></div></div>${empty(esc(up.note || "This division starts later.") + "<br><br>Its table, fixtures and records will appear here.")}`;
    return empty("Division not found.");
  }
  const seasons = seasonsOf(name);
  const div = seasons.find(d => d.id === +q.get("s")) || seasons[0];
  const base = `#/d/${s}`, sq = seasons.length > 1 ? `?s=${div.id}` : "";
  const md = Math.min(div.total_matchdays, Math.max(0, div.next_matchday - 1));
  const pcent = div.total_matchdays ? pct(divFixtures(div.id).filter(played).length, divFixtures(div.id).length) : 0;
  const seasonSel = seasons.length > 1 ? `<select class="chip" onchange="location.hash='${base}/${tab}?s='+this.value">${seasons.map(x => `<option value="${x.id}" ${x.id === div.id ? "selected" : ""}>${esc(x.season)}</option>`).join("")}</select>` : `<span class="chip">${esc(div.season)}</span>`;
  const tabs = [["table", "Table"], ["fixtures", "Fixtures"], ["results", "Results"], ["stats", "Stats"], ["race", "Title race"]];
  let body = "";
  if (tab === "table") body = divTable(div, q);
  else if (tab === "fixtures") body = divFixturesView(div, q, false);
  else if (tab === "results") body = divFixturesView(div, q, true);
  else if (tab === "stats") body = divStats(div);
  else if (tab === "race") body = divRace(div);
  return `<div class="dhead"><div><div class="meta">${div.status === "running" ? '<span class="live"></span>Live' : div.status === "setup" ? "Pre-season" : "Finished"} · ${esc(div.season)}</div><h1>${esc(name)}</h1>
    ${div.total_matchdays ? `<div class="progress"><i style="width:${pcent}%"></i></div><div class="meta" style="margin-top:6px">Matchday ${md} of ${div.total_matchdays} · ${pcent}% played</div>` : ""}</div><div>${seasonSel}</div></div>
    <div class="subtabs">${tabs.map(([k, l]) => `<a href="${base}/${k}${sq}" class="${k === tab ? "on" : ""}">${l}</a>`).join("")}</div>${body}`;
}
function divTable(div, q) {
  const venue = q.get("v") || "all", last = +q.get("last") || null, sort = q.get("sort") || "";
  const regs = D.players.filter(p => p.division_id === div.id);
  if (!regs.length) return empty("No players registered yet. Join the Discord server to be added automatically.");
  if (div.status === "setup") return sec("Registered players", `<div class="grid g4">${regs.map(p => `<div class="box">${who(p.id)}</div>`).join("")}</div>`);
  let rows = tableFor(div.id, { venue, last });
  const prev = {}; const lp = lastPlayedMd(div.id);
  if (venue === "all" && !last && lp > 1) tableFor(div.id, { upTo: lp - 1 }).forEach((r, i) => prev[r.pid] = i + 1);
  const keys = { p: r => r.p, w: r => r.w, d: r => r.d, l: r => r.l, gf: r => r.gf, ga: r => -r.ga, gd: r => r.gd, cs: r => r.cs };
  const ranked = rows.map((r, i) => ({ ...r, rank: i + 1 }));
  if (keys[sort]) ranked.sort((a, b) => keys[sort](b) - keys[sort](a));
  const n = rows.length, pc = div.promote, rc = div.relegate, isMain = venue === "all" && !last && !sort;
  const link = (k, v) => { const p = new URLSearchParams(q); v == null ? p.delete(k) : p.set(k, v); const s = p.toString(); return `#/d/${slug(div.name)}/table${s ? "?" + s : ""}`; };
  const th = (k, l, cls = "") => `<th class="${cls} ${sort === k ? "sorted" : ""}" onclick="location.hash='${link("sort", sort === k ? null : k)}'">${l}</th>`;
  const tools = `<a class="chip ${venue === "all" && !last ? "on" : ""}" href="${link("v", null).replace(/last=\d+&?/, "")}">Overall</a><a class="chip ${venue === "home" ? "on" : ""}" href="${link("v", "home")}">Home</a><a class="chip ${venue === "away" ? "on" : ""}" href="${link("v", "away")}">Away</a><a class="chip ${last === 5 ? "on" : ""}" href="${link("last", last === 5 ? null : 5)}">Last 5</a>`;
  const body = `<div class="tablewrap"><table class="t"><tr><th>#</th><th class="l">Player</th>${th("p", "P")}${th("w", "W", "hide-m")}${th("d", "D", "hide-m")}${th("l", "L", "hide-m")}${th("gf", "GF", "hide-m")}${th("ga", "GA", "hide-m")}${th("gd", "GD")}${th("cs", "CS", "hide-m")}<th onclick="location.hash='${link("sort", null)}'">Pts</th><th class="hide-m">Form</th></tr>
    ${ranked.map(r => {
      const i = r.rank, cls = []; let mv = "";
      if (isMain && pc && i <= pc) cls.push("promo"); if (isMain && rc && i > n - rc) cls.push("releg");
      if (isMain && pc && i === pc) cls.push("cut"); if (isMain && rc && i === n - rc) cls.push("cutr");
      if (prev[r.pid] && r.p) { const dlt = prev[r.pid] - i; mv = dlt > 0 ? `<span class="mv up">▲${dlt}</span>` : dlt < 0 ? `<span class="mv dn">▼${-dlt}</span>` : ""; }
      return `<tr class="${cls.join(" ")}"><td class="pos">${i}${mv}</td><td class="l">${who(r.pid)}</td><td>${r.p}</td><td class="hide-m">${r.w}</td><td class="hide-m">${r.d}</td><td class="hide-m">${r.l}</td><td class="hide-m">${r.gf}</td><td class="hide-m">${r.ga}</td><td>${r.gd > 0 ? "+" : ""}${r.gd}</td><td class="hide-m">${r.cs}</td><td class="pts">${r.pts}</td><td class="hide-m">${form(r.form)}</td></tr>`;
    }).join("")}</table></div>
    <div class="legend">${pc ? `<span><i style="background:var(--win)"></i>Top ${pc} promoted</span>` : ""}${rc ? `<span><i style="background:var(--loss)"></i>Bottom ${rc} relegated</span>` : ""}<span>▲▼ since last matchday</span><span>CS = clean sheets · click a column to sort</span></div>`;
  return sec("Standings", body, tools) + leaderStrip(div);
}
function leaderStrip(div) {
  const rows = tableFor(div.id).filter(r => r.p);
  if (!rows.length) return "";
  const top = (fn, lab, unit = "") => { const r = rows.slice().sort((a, b) => fn(b) - fn(a))[0]; return `<div class="box rec"><span class="lbl">${lab}</span>${who(r.pid)}<span class="big">${fmt1(fn(r))}${unit}</span></div>`; };
  return sec("Leaders", `<div class="grid g4">${top(r => r.gf, "Most goals")}${top(r => -r.ga / r.p, "Best defence (conceded/game)").replace(/>-/, ">")}${top(r => r.cs, "Clean sheets")}${top(r => pct(r.w, r.p), "Win rate", "%")}</div>`);
}
function divFixturesView(div, q, resultsMode) {
  const fx = divFixtures(div.id);
  if (!fx.length) return empty("Fixtures appear when the season kicks off.");
  const mds = [...new Set(fx.map(f => f.md))].sort((a, b) => a - b);
  const announced = Math.max(1, div.next_matchday - 1);
  let md = +q.get("md");
  if (!md) md = resultsMode ? (lastPlayedMd(div.id) || 1) : Math.min(Math.max(...mds), mds.find(m => m >= announced && fx.some(f => f.md === m && !played(f))) || announced);
  const tab = resultsMode ? "results" : "fixtures";
  const bar = `<div class="mdbar"><span class="mono mute" style="font-size:11px;letter-spacing:.12em">MATCHDAY</span>${mds.map(m => `<a class="chip md ${m === md ? "on" : ""}" href="#/d/${slug(div.name)}/${tab}?md=${m}${seasonsOf(div.name).length > 1 ? "&s=" + div.id : ""}">${m}</a>`).join("")}</div>`;
  const list = fx.filter(f => f.md === md).filter(f => !resultsMode || played(f));
  const label = md > announced ? "Coming up" : md === announced && div.status === "running" ? "Open now" : "";
  return bar + sec(`Matchday ${md}`, list.length ? `<div class="matches">${list.map(matchCard).join("")}</div>` : empty("No results on this matchday yet."), label ? `<span class="chip on">${label}</span>` : "");
}
function matchCard(f) {
  const done = played(f), hw = done && f.hg > f.ag, aw = done && f.ag > f.hg;
  const score = f.status === "scheduled" ? `<span class="score vs">VS</span>` : f.status === "disputed" ? `<span class="score vs">DISPUTED</span>` : `<span class="score">${f.hg}–${f.ag}</span>`;
  const badge = f.status === "pending" ? `<span class="badge pend">awaiting confirmation</span>` : f.status === "disputed" ? `<span class="badge disp">admin deciding</span>` : f.note === "forfeit" ? `<span class="badge">forfeit</span>` : f.analysis ? `<span class="badge cam">analysed</span>` : f.shots?.length ? `<span class="badge cam">screenshot</span>` : "";
  return `<a class="match" href="#/m/${f.id}">${badge}<span class="who ${hw ? "w" : aw ? "lo" : ""}">${av(f.home)}<span>${esc(person(f.home).name)}</span></span>${score}<span class="who away ${aw ? "w" : hw ? "lo" : ""}">${av(f.away)}<span>${esc(person(f.away).name)}</span></span></a>`;
}
function divStats(div) {
  const fx = divFixtures(div.id).filter(played);
  if (!fx.length) return empty("Stats appear after the first results.");
  const rows = tableFor(div.id).filter(r => r.p);
  const lb = (title, list, fmt = v => v) => `<div class="box"><h3>${title}</h3><ol class="lb">${list.slice(0, 5).map((x, i) => `<li><span class="n">${i + 1}</span>${who(x.pid)}<span class="val">${fmt(x.v)}</span></li>`).join("") || "<li class='mute'>Not enough data yet</li>"}</ol></div>`;
  const by = fn => rows.map(r => ({ pid: r.pid, v: fn(r) })).filter(x => x.v != null && !isNaN(x.v)).sort((a, b) => b.v - a.v);
  const ana = pid => fx.filter(f => (f.home === pid || f.away === pid) && f.analysis).map(f => analysisFor(f, pid));
  const avgA = (pid, fn) => { const a = ana(pid); return a.length >= 1 ? avgOf(a, fn) : null; };
  const st = rows.map(r => ({ pid: r.pid, ...streaks(fx.filter(f => f.home === r.pid || f.away === r.pid).sort((a, b) => a.md - b.md).map(f => resultFor(f, r.pid).r)) }));
  const goals = fx.reduce((s, f) => s + f.hg + f.ag, 0), hw = fx.filter(f => f.hg > f.ag).length, dr = fx.filter(f => f.hg === f.ag).length;
  return `<div class="kpis"><div><b>${fx.length}</b><span>Matches</span></div><div><b>${goals}</b><span>Goals</span></div><div><b>${fmt1(goals / fx.length)}</b><span>Goals / game</span></div><div><b>${pct(hw, fx.length)}%</b><span>Home wins</span></div><div><b>${pct(dr, fx.length)}%</b><span>Draws</span></div><div><b>${fx.filter(f => f.analysis).length}</b><span>Analysed</span></div></div>
  ${sec("Results", `<div class="grid g3">${lb("Goals scored", by(r => r.gf))}${lb("Goals per game", by(r => r.gf / r.p), fmt1)}${lb("Fewest conceded per game", by(r => -r.ga / r.p), v => fmt1(-v))}${lb("Clean sheets", by(r => r.cs))}${lb("Points per game", by(r => r.pts / r.p), v => fmt1(v))}${lb("Longest winning run", st.map(x => ({ pid: x.pid, v: x.best.W })).sort((a, b) => b.v - a.v))}${lb("Longest unbeaten run", st.map(x => ({ pid: x.pid, v: x.best.U })).sort((a, b) => b.v - a.v))}${lb("Home points", by(r => tableFor(div.id, { venue: "home" }).find(x => x.pid === r.pid)?.pts))}${lb("Away points", by(r => tableFor(div.id, { venue: "away" }).find(x => x.pid === r.pid)?.pts))}</div>`)}
  ${sec("Match analysis", fx.some(f => f.analysis) ? `<div class="grid g3">${lb("Average possession", by(r => avgA(r.pid, a => a.poss[0])), v => fmt1(v) + "%")}${lb("Shots per game", by(r => avgA(r.pid, a => a.shots[0])), fmt1)}${lb("Shot accuracy", by(r => avgA(r.pid, a => a.shots[0] ? 100 * a.sot[0] / a.shots[0] : null)), v => fmt1(v) + "%")}${lb("Pass accuracy", by(r => avgA(r.pid, a => a.passes[0] ? 100 * a.sp[0] / a.passes[0] : null)), v => fmt1(v) + "%")}${lb("Tackles per game", by(r => avgA(r.pid, a => a.tackles[0])), fmt1)}${lb("Goal conversion", by(r => { const s = avgA(r.pid, a => a.shots[0]); return s ? 100 * (r.gf / r.p) / s : null; }), v => fmt1(v) + "%")}</div>` : empty("Post your match result screenshot in the results channel and the AI reads the stats: possession, shots, passes, tackles and more."))}`;
}
function divRace(div) {
  const lp = lastPlayedMd(div.id);
  if (lp < 1) return empty("The title race chart appears after the first matchday.");
  const players = tableFor(div.id);
  const hist = {}; players.forEach(r => hist[r.pid] = []);
  for (let m = 1; m <= lp; m++) tableFor(div.id, { upTo: m }).forEach(r => hist[r.pid]?.push(r.pts));
  const W = 900, H = 380, pad = 34, maxP = Math.max(3, ...players.map(r => r.pts));
  const x = i => pad + (W - pad * 2) * (lp === 1 ? 0.5 : i / (lp - 1)), y = v => H - pad - (H - pad * 2) * v / maxP;
  const top = players.slice(0, 6).map(r => r.pid);
  const colors = ["#ff4a1c", "#efe7d6", "#3ecf6e", "#e8b931", "#59a5ff", "#c77dff"];
  let lines = "";
  players.slice().reverse().forEach(r => {
    const k = top.indexOf(r.pid), c = k >= 0 ? colors[k] : "#3a3835", w = k >= 0 ? 3 : 1.5;
    const pts = hist[r.pid].map((v, i) => `${x(i)},${y(v)}`).join(" ");
    lines += `<polyline points="${pts}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linejoin="round"/>`;
    if (k >= 0) lines += `<text x="${x(lp - 1) + 6}" y="${y(hist[r.pid][lp - 1]) + 4}" style="fill:${c}">${esc(person(r.pid).name).slice(0, 10)}</text>`;
  });
  let axis = ""; for (let m = 0; m < lp; m += Math.max(1, Math.ceil(lp / 12))) axis += `<text x="${x(m)}" y="${H - 10}" text-anchor="middle">MD${m + 1}</text>`;
  for (let v = 0; v <= maxP; v += Math.max(3, Math.ceil(maxP / 6 / 3) * 3)) axis += `<line class="axis" x1="${pad}" x2="${W - pad}" y1="${y(v)}" y2="${y(v)}"/><text x="4" y="${y(v) + 3}">${v}</text>`;
  const pos = {}; players.forEach(r => pos[r.pid] = []);
  for (let m = 1; m <= lp; m++) tableFor(div.id, { upTo: m }).forEach((r, i) => pos[r.pid]?.push(i + 1));
  const moves = players.map(r => ({ pid: r.pid, best: Math.min(...pos[r.pid]), worst: Math.max(...pos[r.pid]) }));
  return sec("Points race", `<div class="box chart"><svg viewBox="0 0 ${W + 70} ${H}">${axis}${lines}</svg><div class="legend"><span>Top 6 highlighted · grey lines are everyone else</span></div></div>`)
    + sec("Highest and lowest positions", `<div class="tablewrap"><table class="t"><tr><th class="l">Player</th><th>Now</th><th>Best</th><th>Worst</th></tr>${moves.map((m, i) => `<tr><td class="l">${who(m.pid)}</td><td>${i + 1}</td><td class="up">${m.best}</td><td class="dn">${m.worst}</td></tr>`).join("")}</table></div>`);
}

/* ---------------------------------------------------------------- match */
function pageMatch(id) {
  const f = F[id]; if (!f) return empty("Match not found.");
  const div = D.divisions.find(d => d.id === f.division_id), a = f.analysis;
  const done = f.hg != null;
  const big = done ? `${f.hg}–${f.ag}` : "VS";
  const statusTxt = { confirmed: "Full time", pending: "Awaiting confirmation", disputed: "Disputed · admin deciding", scheduled: "To be played" }[f.status];
  const team = s => a && a[s + "_team"] ? `<small>${esc(a[s + "_team"])}</small>` : "";
  let html = `<div class="meta mono mute" style="padding-top:26px;font-size:12px;letter-spacing:.14em"><a href="#/d/${slug(div.name)}/results?md=${f.md}">${esc(div.name)}</a> · ${esc(div.season)} · MATCHDAY ${f.md}</div>
  <div class="scoreboard"><a class="side" href="#/p/${person(f.home).id}">${av(f.home, "xl")}<b>${esc(person(f.home).name)}</b>${team("home")}<small>HOME</small></a>
  <div class="big">${big}${a?.penalties ? `<small>PENS ${a.penalties[0]}–${a.penalties[1]}</small>` : ""}<small>${esc(statusTxt)}${f.note === "forfeit" ? " · forfeit" : ""}</small></div>
  <a class="side" href="#/p/${person(f.away).id}">${av(f.away, "xl")}<b>${esc(person(f.away).name)}</b>${team("away")}<small>AWAY</small></a></div>`;
  if (a?.scorers?.length) {
    const g = a.scorers.filter(s => s.minute != null);
    html += sec("Goals", `<div class="box">${g.length ? `<div class="timeline"><div class="ln"></div>${g.map(s => `<div class="g ${s.side === "home" ? "h" : "a"}" style="left:${Math.min(100, s.minute / 0.95)}%">⚽ ${esc(s.player)} ${s.minute}'</div>`).join("")}</div>` : ""}
      <div class="grid g2"><div>${a.scorers.filter(s => s.side === "home").map(s => `<div>⚽ ${esc(s.player)} <span class="mute">${s.minute ?? ""}'</span></div>`).join("") || '<span class="mute">–</span>'}</div><div style="text-align:right">${a.scorers.filter(s => s.side === "away").map(s => `<div><span class="mute">${s.minute ?? ""}'</span> ${esc(s.player)} ⚽</div>`).join("") || '<span class="mute">–</span>'}</div></div>
      ${a.potm ? `<p class="mono mute" style="margin:12px 0 0;font-size:12px">PLAYER OF THE MATCH · <span class="hot">${esc(a.potm)}</span></p>` : ""}</div>`);
  }
  if (a?.stats && Object.keys(a.stats).length) {
    const labels = { possession: "Possession %", shots: "Shots", shots_on_target: "Shots on target", passes: "Passes", successful_passes: "Successful passes", crosses: "Crosses", tackles: "Tackles", interceptions: "Interceptions", saves: "Saves", corners: "Corners", free_kicks: "Free kicks", fouls: "Fouls", offsides: "Offsides" };
    let bars = "";
    Object.entries(labels).forEach(([k, l]) => {
      const v = a.stats[k]; if (!v || v[0] == null || v[1] == null) return;
      const t = (v[0] + v[1]) || 1;
      bars += `<div class="row"><div class="lab">${l}</div><span class="v">${v[0]}</span><div class="track"><i class="h" style="width:${100 * v[0] / t}%"></i><i class="a" style="width:${100 * v[1] / t}%"></i></div><span class="v r">${v[1]}</span></div>`;
    });
    const s = a.stats, acc = i => s.passes?.[i] ? Math.round(100 * s.successful_passes?.[i] / s.passes[i]) : null, sa = i => s.shots?.[i] ? Math.round(100 * s.shots_on_target?.[i] / s.shots[i]) : null;
    const pbar = (l, x, y) => { if (x == null || y == null || isNaN(x) || isNaN(y)) return ""; const t = (x + y) || 1; return `<div class="row"><div class="lab">${l}</div><span class="v">${x}</span><div class="track"><i class="h" style="width:${100 * x / t}%"></i><i class="a" style="width:${100 * y / t}%"></i></div><span class="v r">${y}</span></div>`; };
    bars += pbar("Pass accuracy %", acc(0), acc(1)) + pbar("Shot accuracy %", sa(0), sa(1));
    html += sec("Match stats", `<div class="box bars">${bars}</div><div class="legend"><span><i style="background:var(--paper)"></i>${esc(person(f.home).name)}</span><span><i style="background:var(--hot)"></i>${esc(person(f.away).name)}</span><span>Read from the screenshot by AI</span></div>`);
    html += verdict(f);
  }
  if (f.shots?.length) html += sec("Screenshots", `<div class="shots">${f.shots.map(s => `<img src="${esc(s)}" alt="Match screenshot" loading="lazy" data-zoom>`).join("")}</div>`);
  else if (done) html += sec("Screenshots", empty("No screenshot yet. Post the result screen in the results channel to unlock full match stats."));
  html += h2hBlock(person(f.home).id, person(f.away).id, f.id);
  return html;
}
function verdict(f) {
  const s = f.analysis.stats, H = person(f.home).name, A = person(f.away).name, lines = [];
  const w = f.hg > f.ag ? H : f.ag > f.hg ? A : null, wi = f.hg > f.ag ? 0 : 1;
  if (s.possession && w) { const p = s.possession[wi]; if (p != null && p < 45) lines.push(`${w} won with only ${p}% of the ball. A smash-and-grab.`); else if (p != null && p >= 60) lines.push(`${w} controlled the game with ${p}% possession.`); }
  if (s.shots && w) { const sw = s.shots[wi], sl = s.shots[1 - wi]; if (sw != null && sl != null && sl > sw) lines.push(`${w === H ? A : H} had more shots (${sl} vs ${sw}) but couldn't turn them into goals.`); }
  if (s.saves) { const i = s.saves[0] >= s.saves[1] ? 0 : 1; if (s.saves[i] >= 5) lines.push(`${i ? A : H}'s keeper was busy: ${s.saves[i]} saves.`); }
  if (s.shots_on_target && s.shots) { [0, 1].forEach(i => { const g = i ? f.ag : f.hg; if (s.shots_on_target[i] && g / s.shots_on_target[i] >= 0.8 && g >= 2) lines.push(`${i ? A : H} were clinical: ${g} goals from ${s.shots_on_target[i]} shots on target.`); }); }
  if (!w && s.possession) lines.push(`Honours even. Possession split ${s.possession[0]}–${s.possession[1]}.`);
  return lines.length ? sec("The story", `<div class="box">${lines.map(l => `<p style="margin:6px 0">${esc(l)}</p>`).join("")}</div>`) : "";
}

/* ---------------------------------------------------------------- player */
function pagePlayer(discordId) {
  const pp = PEOPLE[discordId]; if (!pp) return empty("Player not found.");
  const fx = personFixtures(discordId).sort((a, b) => a.division_id - b.division_id || a.md - b.md);
  const ids = new Set(pp.entries.map(e => e.id)), me = f => ids.has(f.home) ? f.home : f.away;
  const done = fx.filter(played), res = done.map(f => resultFor(f, me(f)));
  const W = res.filter(r => r.r === "W").length, Dd = res.filter(r => r.r === "D").length, Lc = res.length - W - Dd;
  const gf = res.reduce((s, r) => s + r.gf, 0), ga = res.reduce((s, r) => s + r.ga, 0), cs = res.filter(r => r.ga === 0).length;
  const st = streaks(res.map(r => r.r));
  const ana = done.filter(f => f.analysis).map(f => analysisFor(f, me(f)));
  const best = done.map(f => ({ f, ...resultFor(f, me(f)) })).filter(x => x.r === "W").sort((a, b) => (b.gf - b.ga) - (a.gf - a.ga) || b.gf - a.gf)[0];
  // career rows per division/season
  const career = pp.entries.map(e => { const d = D.divisions.find(x => x.id === e.division_id); const t = tableFor(d.id); const i = t.findIndex(r => r.pid === e.id); return { d, r: t[i], pos: i + 1, of: t.length }; });
  // record vs opponents
  const vs = {};
  done.forEach(f => { const r = resultFor(f, me(f)); const o = person(r.opp).id; const v = (vs[o] ||= { o, p: 0, w: 0, d: 0, l: 0, gf: 0, ga: 0, pid: r.opp }); v.p++; v[r.r.toLowerCase()]++; v.gf += r.gf; v.ga += r.ga; });
  const upcoming = fx.filter(f => f.status !== "confirmed").slice(0, 4);
  let html = `<div class="phead">${av(pp, "xl")}<div><div class="meta mono mute" style="font-size:12px;letter-spacing:.14em">${career.map(c => esc(c.d.name) + " · " + esc(c.d.season)).join(" / ")}</div><h1>${esc(pp.name)}</h1><div style="margin-top:8px">${form(res.map(r => r.r))}</div></div></div>
  <div class="kpis"><div><b>${res.length}</b><span>Played</span></div><div><b>${W}-${Dd}-${Lc}</b><span>W-D-L</span></div><div><b>${pct(W, res.length)}%</b><span>Win rate</span></div><div><b>${gf}</b><span>Goals</span></div><div><b>${ga}</b><span>Conceded</span></div><div><b>${cs}</b><span>Clean sheets</span></div><div><b>${st.best.W}</b><span>Best win run</span></div></div>`;
  html += sec("Career", `<div class="tablewrap"><table class="t"><tr><th class="l">Division</th><th>Season</th><th>Pos</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GD</th><th>Pts</th></tr>${career.map(c => `<tr><td class="l"><a href="#/d/${slug(c.d.name)}">${esc(c.d.name)}</a></td><td>${esc(c.d.season)}</td><td>${c.r?.p ? c.pos + " / " + c.of : "–"}</td><td>${c.r?.p ?? 0}</td><td>${c.r?.w ?? 0}</td><td>${c.r?.d ?? 0}</td><td>${c.r?.l ?? 0}</td><td>${c.r ? (c.r.gd > 0 ? "+" : "") + c.r.gd : 0}</td><td class="pts">${c.r?.pts ?? 0}</td></tr>`).join("")}</table></div>`);
  if (ana.length) {
    const a = fn => fmt1(avgOf(ana, fn));
    html += sec("Playing style", `<div class="kpis"><div><b>${a(x => x.poss[0])}%</b><span>Avg possession</span></div><div><b>${a(x => x.shots[0])}</b><span>Shots / game</span></div><div><b>${a(x => x.shots[0] ? 100 * x.sot[0] / x.shots[0] : null)}%</b><span>Shot accuracy</span></div><div><b>${a(x => x.passes[0] ? 100 * x.sp[0] / x.passes[0] : null)}%</b><span>Pass accuracy</span></div><div><b>${a(x => x.tackles[0])}</b><span>Tackles / game</span></div><div><b>${ana.length}</b><span>Matches analysed</span></div></div>`);
  }
  const hl = [];
  if (best) hl.push(`<div class="box rec"><span class="lbl">Biggest win</span><a href="#/m/${best.f.id}"><span class="big">${best.gf}–${best.ga}</span></a><span class="sub">vs ${esc(person(best.opp).name)} · MD${best.f.md}</span></div>`);
  hl.push(`<div class="box rec"><span class="lbl">Longest unbeaten run</span><span class="big">${st.best.U}</span><span class="sub">games</span></div>`);
  hl.push(`<div class="box rec"><span class="lbl">Goals per game</span><span class="big">${fmt1(res.length ? gf / res.length : null)}</span><span class="sub">${fmt1(res.length ? ga / res.length : null)} conceded</span></div>`);
  const fav = Object.values(vs).sort((a, b) => (b.w - b.l) - (a.w - a.l))[0], nem = Object.values(vs).sort((a, b) => (b.l - b.w) - (a.l - a.w))[0];
  if (fav && fav.w > fav.l) hl.push(`<div class="box rec"><span class="lbl">Favourite opponent</span>${who(fav.pid)}<span class="sub">${fav.w}W ${fav.d}D ${fav.l}L</span></div>`);
  if (nem && nem.l > nem.w) hl.push(`<div class="box rec"><span class="lbl">Nemesis</span>${who(nem.pid)}<span class="sub">${nem.w}W ${nem.d}D ${nem.l}L</span></div>`);
  if (res.length) html += sec("Highlights", `<div class="grid g4">${hl.join("")}</div>`);
  if (upcoming.length) html += sec("Next up", `<div class="matches">${upcoming.map(matchCard).join("")}</div>`);
  if (done.length) html += sec("Results", `<div class="matches">${done.slice().reverse().map(matchCard).join("")}</div>`);
  if (Object.keys(vs).length) html += sec("Against every opponent", `<div class="tablewrap"><table class="t"><tr><th class="l">Opponent</th><th>P</th><th>W</th><th>D</th><th>L</th><th>GF</th><th>GA</th><th></th></tr>${Object.values(vs).sort((a, b) => b.p - a.p).map(v => `<tr><td class="l">${who(v.pid)}</td><td>${v.p}</td><td>${v.w}</td><td>${v.d}</td><td>${v.l}</td><td>${v.gf}</td><td>${v.ga}</td><td><a class="chip" href="#/h2h/${discordId}/${v.o}">H2H</a></td></tr>`).join("")}</table></div>`);
  return html;
}

/* ---------------------------------------------------------------- head to head */
function pageH2H(a, b) {
  const list = Object.values(PEOPLE).sort((x, y) => x.name.localeCompare(y.name));
  const sel = (v, which) => `<select class="chip" onchange="h2hGo(${which},this.value)"><option value="">Choose a player</option>${list.map(p => `<option value="${p.id}" ${p.id === v ? "selected" : ""}>${esc(p.name)}</option>`).join("")}</select>`;
  let html = `<div class="dhead"><div><div class="meta">Compare any two players</div><h1>Head to head</h1></div></div><div class="h2hpick">${sel(a, 0)}<span class="disp" style="font-size:28px">VS</span>${sel(b, 1)}</div>`;
  if (a && b && PEOPLE[a] && PEOPLE[b]) html += h2hBlock(a, b, null, true);
  else if (!list.length) html += empty("Players appear here once they're registered.");
  return html;
}
window.h2hGo = (which, v) => { const p = location.hash.split("/"); const cur = [p[2] || "", p[3] || ""]; cur[which] = v; location.hash = `#/h2h/${cur[0]}/${cur[1]}`; };
function h2hBlock(a, b, exclude, full = false) {
  const A = PEOPLE[a], B = PEOPLE[b]; if (!A || !B) return "";
  const ia = new Set(A.entries.map(e => e.id)), ib = new Set(B.entries.map(e => e.id));
  const meet = D.fixtures.filter(f => (ia.has(f.home) && ib.has(f.away)) || (ib.has(f.home) && ia.has(f.away)));
  const done = meet.filter(played);
  let aw = 0, bw = 0, dr = 0, ag = 0, bg = 0;
  done.forEach(f => { const r = resultFor(f, ia.has(f.home) ? f.home : f.away); ag += r.gf; bg += r.ga; r.r === "W" ? aw++ : r.r === "L" ? bw++ : dr++; });
  if (!full && done.filter(f => f.id !== exclude).length === 0) return "";
  const cmp = full ? (() => {
    const stat = p => { const fx = personFixtures(p.id).filter(played); const ids = new Set(p.entries.map(e => e.id)); const res = fx.map(f => resultFor(f, ids.has(f.home) ? f.home : f.away)); const ana = fx.filter(f => f.analysis).map(f => analysisFor(f, ids.has(f.home) ? f.home : f.away)); return { p: res.length, w: pct(res.filter(r => r.r === "W").length, res.length), g: res.length ? res.reduce((s, r) => s + r.gf, 0) / res.length : null, c: res.length ? res.reduce((s, r) => s + r.ga, 0) / res.length : null, poss: avgOf(ana, x => x.poss[0]), acc: avgOf(ana, x => x.passes[0] ? 100 * x.sp[0] / x.passes[0] : null) }; };
    const sa = stat(A), sb = stat(B);
    const row = (l, x, y, unit = "", lowerBetter = false) => { const bx = x != null && y != null && (lowerBetter ? x < y : x > y), by = x != null && y != null && (lowerBetter ? y < x : y > x); return `<tr><td style="${bx ? "color:var(--hot);font-weight:700" : ""}">${fmt1(x)}${x != null ? unit : ""}</td><td class="mono mute" style="font-size:11px;letter-spacing:.1em">${l}</td><td style="${by ? "color:var(--hot);font-weight:700" : ""}">${fmt1(y)}${y != null ? unit : ""}</td></tr>`; };
    return sec("Overall numbers", `<div class="tablewrap"><table class="t"><tr><th>${esc(A.name)}</th><th></th><th>${esc(B.name)}</th></tr>${row("MATCHES", sa.p, sb.p)}${row("WIN RATE", sa.w, sb.w, "%")}${row("GOALS / GAME", sa.g, sb.g)}${row("CONCEDED / GAME", sa.c, sb.c, "", true)}${row("POSSESSION", sa.poss, sb.poss, "%")}${row("PASS ACCURACY", sa.acc, sb.acc, "%")}</table></div>`);
  })() : "";
  return sec(full ? "Meetings" : "Head to head", `<div class="box"><div class="vsrow"><div>${av(A, "l")}<div class="n" style="color:var(--hot)">${aw}</div><span class="mono mute">${esc(A.name)} wins</span></div><div><div class="n">${dr}</div><span class="mono mute">draws</span></div><div>${av(B, "l")}<div class="n">${bw}</div><span class="mono mute">${esc(B.name)} wins</span></div></div><p class="mono mute" style="text-align:center;font-size:12px;margin:12px 0 0">GOALS ${ag}–${bg} · ${done.length} MEETINGS</p></div>${meet.length ? `<div class="matches" style="margin-top:12px">${meet.filter(f => f.id !== exclude).map(matchCard).join("")}</div>` : ""}`) + cmp;
}

/* ---------------------------------------------------------------- records */
function computeRecords() {
  const fx = D.fixtures.filter(played), out = [];
  if (!fx.length) return out;
  const lbl = f => `${esc(person(f.home).name)} ${f.hg}–${f.ag} ${esc(person(f.away).name)}`;
  const divOf = f => D.divisions.find(d => d.id === f.division_id);
  const m = (title, f, big, sub = "") => f && out.push({ title, big, sub: sub || lbl(f), href: `#/m/${f.id}`, meta: `${divOf(f).name} · MD${f.md}` });
  const margin = f => Math.abs(f.hg - f.ag);
  m("Biggest win", fx.slice().sort((a, b) => margin(b) - margin(a) || (b.hg + b.ag) - (a.hg + a.ag))[0], (f => `+${margin(f)}`)(fx.slice().sort((a, b) => margin(b) - margin(a))[0]));
  const gfest = fx.slice().sort((a, b) => (b.hg + b.ag) - (a.hg + a.ag))[0]; m("Most goals in a match", gfest, gfest.hg + gfest.ag);
  const draws = fx.filter(f => f.hg === f.ag).sort((a, b) => b.hg - a.hg)[0]; if (draws && draws.hg >= 2) m("Highest-scoring draw", draws, `${draws.hg}–${draws.ag}`);
  const awayBig = fx.filter(f => f.ag > f.hg).sort((a, b) => (b.ag - b.hg) - (a.ag - a.hg))[0]; if (awayBig) m("Biggest away win", awayBig, `+${awayBig.ag - awayBig.hg}`);
  const an = fx.filter(f => f.analysis?.stats);
  const statRec = (title, key, unit = "") => { let best = null; an.forEach(f => (f.analysis.stats[key] || []).forEach((v, i) => { if (v != null && (!best || v > best.v)) best = { f, v, i }; })); if (best) m(title, best.f, best.v + unit, `${esc(person(best.i ? best.f.away : best.f.home).name)} · ${lbl(best.f)}`); };
  statRec("Most possession in a match", "possession", "%"); statRec("Most shots in a match", "shots"); statRec("Most passes in a match", "passes"); statRec("Most saves in a match", "saves"); statRec("Most tackles in a match", "tackles");
  let lowPossWin = null; an.forEach(f => { if (f.hg === f.ag) return; const i = f.hg > f.ag ? 0 : 1, p = f.analysis.stats.possession?.[i]; if (p != null && (!lowPossWin || p < lowPossWin.p)) lowPossWin = { f, p, i }; });
  if (lowPossWin) m("Win with least possession", lowPossWin.f, lowPossWin.p + "%", `${esc(person(lowPossWin.i ? lowPossWin.f.away : lowPossWin.f.home).name)} · ${lbl(lowPossWin.f)}`);
  // season/player records
  const pr = (title, best, big, sub) => best && out.push({ title, big, sub, href: `#/p/${person(best.pid).id}`, meta: best.meta || "" });
  let rows = [];
  D.divisions.forEach(d => tableFor(d.id).forEach(r => r.p && rows.push({ ...r, meta: `${d.name} · ${d.season}`, d })));
  if (rows.length) {
    const top = (fn) => rows.slice().sort((a, b) => fn(b) - fn(a))[0];
    let r = top(x => x.pts); pr("Most points in a season", r, r.pts, esc(person(r.pid).name));
    r = top(x => x.gf); pr("Most goals in a season", r, r.gf, esc(person(r.pid).name));
    r = top(x => x.cs); pr("Most clean sheets in a season", r, r.cs, esc(person(r.pid).name));
    const q = rows.filter(x => x.p >= 5); if (q.length) { r = q.slice().sort((a, b) => a.ga / a.p - b.ga / b.p)[0]; pr("Best defence (per game)", r, fmt1(r.ga / r.p), esc(person(r.pid).name) + " · min 5 games"); }
  }
  const runs = Object.values(PEOPLE).map(p => { const ids = new Set(p.entries.map(e => e.id)); const res = personFixtures(p.id).filter(played).sort((a, b) => a.division_id - b.division_id || a.md - b.md).map(f => resultFor(f, ids.has(f.home) ? f.home : f.away).r); return { pid: p.entries[0].id, s: streaks(res).best }; });
  if (runs.length) {
    let r = runs.slice().sort((a, b) => b.s.W - a.s.W)[0]; if (r.s.W >= 2) pr("Longest winning run", r, r.s.W, esc(person(r.pid).name));
    r = runs.slice().sort((a, b) => b.s.U - a.s.U)[0]; if (r.s.U >= 3) pr("Longest unbeaten run", r, r.s.U, esc(person(r.pid).name));
  }
  return out;
}
const recCard = r => `<a class="box rec" href="${r.href}" style="text-decoration:none"><span class="lbl">${esc(r.title)}</span><span class="big">${r.big}</span><span class="sub">${r.sub}</span><span class="mono mute" style="font-size:10px;letter-spacing:.1em">${esc(r.meta || "").toUpperCase()}</span></a>`;
function goldenBoot() {
  const g = {};
  D.fixtures.filter(f => played(f) && f.analysis?.scorers).forEach(f => f.analysis.scorers.forEach(s => { if (!s.player) return; const owner = s.side === "home" ? f.home : f.away; const k = s.player + "|" + person(owner).id; (g[k] ||= { name: s.player, pid: owner, n: 0 }).n++; }));
  return Object.values(g).sort((a, b) => b.n - a.n).slice(0, 10);
}
function pageRecords() {
  const r = computeRecords();
  const gb = goldenBoot();
  let html = `<div class="dhead"><div><div class="meta">New era · all divisions</div><h1>Record book</h1></div></div>`;
  html += r.length ? sec("Records", `<div class="grid g4">${r.map(recCard).join("")}</div>`) : empty("Records start with the first result of the new era. Who'll write their name first?");
  html += sec("Golden Boot (in-game scorers)", gb.length ? `<div class="box"><ol class="lb">${gb.map((x, i) => `<li><span class="n">${i + 1}</span><span><b>${esc(x.name)}</b> <span class="mute">for</span> ${esc(person(x.pid).name)}</span><span class="val">${x.n}</span></li>`).join("")}</ol></div>` : empty("Built from goalscorers read off match screenshots."));
  html += `<p class="mono mute" style="font-size:12px">Looking for the original era? <a href="#/history">History</a> keeps the old records.</p>`;
  return html;
}

/* ---------------------------------------------------------------- history */
function pageHistory() {
  const h = INFO.history || {};
  let html = `<div class="dhead"><div><div class="meta">The original era · retired with respect</div><h1>History</h1></div></div>`;
  if (h.intro) html += `<p class="hist-intro">${esc(h.intro)}</p>`;
  const ch = h.champions || [];
  html += sec("Roll of honour", ch.length ? `<div class="tablewrap"><table class="t"><tr><th class="l">Season</th><th class="l">Competition</th><th class="l">Champion</th><th class="l hide-m">Runner-up</th><th class="l hide-m">Note</th></tr>${ch.map(c => `<tr><td class="l">${esc(c.season)}</td><td class="l">${esc(c.competition)}</td><td class="l"><b>🏆 ${esc(c.winner)}</b></td><td class="l hide-m">${esc(c.runner_up)}</td><td class="l hide-m mute">${esc(c.note)}</td></tr>`).join("")}</table></div>` : empty("Champions of the original era will be listed here."));
  const rec = h.records || [];
  html += sec("All-time records (original era)", rec.length ? `<div class="grid g3">${rec.map(r => `<div class="box rec"><span class="lbl">${esc(r.record)}</span><span class="big">${esc(r.value || "")}</span><b>${esc(r.holder)}</b><span class="sub">${esc(r.note || "")}</span></div>`).join("")}</div>` : empty("Original-era records will be listed here."));
  const lg = h.legends || [];
  if (lg.length) html += sec("Legends", `<div class="grid g3">${lg.map(l => `<div class="legend-card"><b>${esc(l.name)}</b><span class="mute">${esc(l.text)}</span></div>`).join("")}</div>`);
  // champions of the new era, filled in automatically
  const fin = D.divisions.filter(d => d.status === "finished");
  if (fin.length) html += sec("New era champions", `<div class="grid g3">${fin.map(d => { const t = tableFor(d.id)[0]; return `<div class="legend-card"><span class="mono mute" style="font-size:11px">${esc(d.name)} · ${esc(d.season)}</span><b>🏆 ${esc(person(t.pid).name)}</b><span class="mute">${t.pts} pts</span></div>`; }).join("")}</div>`);
  return html;
}

/* ---------------------------------------------------------------- search, lightbox */
function setupSearch() {
  const inp = $("#search"), box = $("#search-results");
  inp.addEventListener("input", () => {
    const q = inp.value.trim().toLowerCase();
    const hits = q ? Object.values(PEOPLE).filter(p => p.name.toLowerCase().includes(q)).slice(0, 8) : [];
    box.innerHTML = hits.map(p => `<a href="#/p/${p.id}">${av(p)}<span>${esc(p.name)}</span></a>`).join("") || (q ? `<a>No player found</a>` : "");
    box.style.display = q ? "block" : "none";
  });
  document.addEventListener("click", e => { if (!e.target.closest(".search")) box.style.display = "none"; });
  window.addEventListener("hashchange", () => { inp.value = ""; box.style.display = "none"; });
}
function afterRender() {
  document.querySelectorAll("[data-zoom]").forEach(img => img.addEventListener("click", () => { const lb = $("#lightbox"); $("img", lb).src = img.src; lb.hidden = false; }));
}
$("#lightbox").addEventListener("click", () => $("#lightbox").hidden = true);

load();
