/* The Daily Gamer (mac/dailygamer.py): renders the board, rotations, the number, the gate, the score sheet
   and the print edition from the JSON in #gamer-data. Dials are remembered per browser. */
{
const DATA = JSON.parse(document.getElementById("gamer-data").textContent);
const T = {a: DATA.away, h: DATA.home}, GM = DATA.game, LG = GM.league || "League";
const st = {team: "both", n: 0, site: "all", opp: "all", rate: "pg"};
try { Object.assign(st, JSON.parse(localStorage.getItem("gamerDials") || "{}")); } catch (e) {}
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const pct = (m, a) => a ? (100 * m / a).toFixed(1) : "–";
const f1 = x => x == null || isNaN(x) ? "–" : x.toFixed(1);
const md = s => { const [, m, d] = s.split("-"); return +m + "/" + +d; };
const lname = n => { const p = String(n || "?").split(" "); return /^(Jr\.|II|III|IV)$/.test(p[p.length - 1]) && p.length > 1 ? p[p.length - 2] : p[p.length - 1]; };
const rec = gs => { const w = gs.filter(g => g.wl == "W").length; return w + "-" + (gs.length - w); };
const jn = r => { const v = parseInt((r || {}).jersey, 10); return isNaN(v) ? 999 : v; };
const nm = (t, p) => (t.roster[p] || {}).name || "?";
const sg = x => x == null || isNaN(x) ? "–" : (x > 0 ? "+" : "") + x.toFixed(1);
const vsat = g => g.site == "H" ? "vs" : g.site == "N" ? "n." : "at";
const when = (() => { try { const d = new Date(GM.date); return d.toLocaleString("en-US", {timeZone: "America/New_York", weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit"}) + " ET"; } catch (e) { return ""; } })();
const dialText = () => `${({0: "every game", 5: "the last 5", 3: "the last 3"})[st.n]}${st.site == "H" ? " at home" : st.site == "A" ? " away from home" : ""}${st.opp == "d1" ? " against D-I teams" : st.opp == "conf" ? ` in ${LG} play` : ""}`;

function pick(t) {
  let g = t.games.slice();
  if (st.site == "H") g = g.filter(x => x.site == "H");
  if (st.site == "A") g = g.filter(x => x.site != "H");
  if (st.opp == "d1") g = g.filter(x => x.d1);
  if (st.opp == "conf") g = g.filter(x => x.conf);
  if (st.n) g = g.slice(-st.n);
  return g;
}
function agg(t, gs) {
  const ids = new Set(gs.map(g => g.id)), rows = [];
  for (const pid in t.logs) {
    const L = t.logs[pid].filter(x => ids.has(x.g)); if (!L.length) continue;
    const s = {gp: L.length, gs: L.filter(x => x.gs).length};
    for (const k of ["min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "reb", "ast", "to", "stl", "blk", "pf"]) s[k] = L.reduce((a, x) => a + (x[k] || 0), 0);
    rows.push({pid, name: nm(t, pid), r: t.roster[pid] || {}, s, L});
  }
  return rows.sort((a, b) => b.s.min - a.s.min);
}
const rate = (s, k) => st.rate == "tot" ? String(s[k]) : st.rate == "p40" ? (s.min ? f1(40 * s[k] / s.min) : "–") : f1(s[k] / s.gp);
const confRec = t => rec(t.games.filter(g => g.conf));

function header() {
  const line = s => { const t = T[s], bits = [rec(t.games)]; if (t.games.some(g => g.conf)) bits.push(`${confRec(t)} ${esc(t.league || LG)}`); if (t.coach) bits.push("coach " + esc(t.coach)); return bits.join(" · "); };
  $("match").innerHTML = `<div class="tm a"><b>${esc(T.a.name)}</b><span>${line("a")}</span></div>
  <div class="at"><strong>${esc(when)}</strong>${esc([GM.venue, GM.city, GM.state].filter(Boolean).join(", "))}${GM.neutral ? " (neutral)" : ""}<br>${esc(GM.tv || "")}${GM.conf ? ` · ${esc(LG)} game` : ""}</div>
  <div class="tm h"><b>${esc(T.h.name)}</b><span>${line("h")}</span></div>`;
}
const outside = t => t.ours ? "" : `<p class="note">Not one of our 286 schools, so this shows only its games against ours.</p>`;

function board() {
  $("boardNote").textContent = `Numbers from ${dialText()}. ${st.rate == "p40" ? "Per 40 minutes." : st.rate == "tot" ? "Totals." : "Per game."} Tap a player for his log.`;
  $("boardG").innerHTML = ["a", "h"].map(k => {
    const t = T[k], gs = pick(t), rows = agg(t, gs);
    if (!gs.length || !rows.length) return `<div class="card ${k}"><h3>${esc(t.name)}</h3>${outside(t)}<p class="empty">No games match these dials yet.</p></div>`;
    return `<div class="card ${k}"><h3>${esc(t.name)} <span class="note">${rec(gs)} in ${gs.length} games</span></h3>${outside(t)}<div class="scroll"><table><thead><tr><th>No</th><th class="l">Player</th><th>GP-GS</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th><th>FG%</th><th>3P%</th><th>FT%</th><th>Last</th></tr></thead><tbody>${rows.map(p => {
      const s = p.s, lg = p.L[p.L.length - 1];
      return `<tr class="pl" data-t="${k}" data-p="${esc(p.pid)}" tabindex="0"><td class="no sk">${esc(p.r.jersey ?? "")}</td><td class="l nm sk2"><b>${esc(p.name)}</b><small>${esc([p.r.cl, p.r.ht, p.r.home].filter(Boolean).join(" · "))}</small></td><td>${s.gp}-${s.gs}</td><td>${rate(s, "min")}</td><td><b>${rate(s, "pts")}</b></td><td>${rate(s, "reb")}</td><td>${rate(s, "ast")}</td><td>${pct(s.fgm, s.fga)}</td><td>${pct(s.tpm, s.tpa)}</td><td>${pct(s.ftm, s.fta)}</td><td>${lg.pts}p ${lg.reb}r</td></tr>`;
    }).join("")}</tbody></table></div></div>`;
  }).join("");
}
function logRow(k, pid) {
  const t = T[k], byId = Object.fromEntries(t.games.map(g => [g.id, g])), ids = new Set(pick(t).map(g => g.id));
  const L = t.logs[pid].filter(x => ids.has(x.g)).slice().reverse();
  return `<tr class="log"><td colspan="11"><div class="scroll"><table><thead><tr><th class="l">Date</th><th class="l">Opp</th><th>Res</th><th>MIN</th><th>PTS</th><th>FG</th><th>3P</th><th>FT</th><th>REB</th><th>AST</th><th>TO</th><th>STL</th><th>BLK</th><th>PF</th></tr></thead><tbody>${L.map(x => { const g = byId[x.g];
    return `<tr><td class="l">${md(g.date)}</td><td class="l">${vsat(g)} ${esc(g.opp)}</td><td class="${g.wl == "W" ? "w" : "lo"}">${g.wl} ${g.pf}-${g.pa}</td><td>${x.min}${x.gs ? "*" : ""}</td><td><b>${x.pts}</b></td><td>${x.fgm}-${x.fga}</td><td>${x.tpm}-${x.tpa}</td><td>${x.ftm}-${x.fta}</td><td>${x.reb}</td><td>${x.ast}</td><td>${x.to}</td><td>${x.stl}</td><td>${x.blk}</td><td>${x.pf}</td></tr>`; }).join("")}</tbody></table></div><span class="note">* started</span></td></tr>`;
}
$("boardG").addEventListener("click", e => { const tr = e.target.closest("tr.pl"); if (!tr) return;
  const nx = tr.nextElementSibling; if (nx && nx.classList.contains("log")) { nx.remove(); return; }
  tr.insertAdjacentHTML("afterend", logRow(tr.dataset.t, tr.dataset.p)); });
$("boardG").addEventListener("keydown", e => { if (e.key == "Enter" && e.target.matches("tr.pl")) e.target.click(); });

function habits(t, gs) {
  const H = {}, units = {};
  for (const g of gs) { const r = g.rotation; if (!r) continue;
    for (const p in r.stints) { const h = H[p] || (H[p] = {g: 0, st: 0, first: 0, min: 0}); h.g++; h.min += r.stints[p].reduce((a, [x, y]) => a + y - x, 0) / 60; if (r.starters.includes(p)) h.st++; if (r.bench[0] == p) h.first++; }
    for (const u of r.lineups) { const key = u.five.join(","); const v = units[key] || (units[key] = {sec: 0, pm: 0, g: 0, five: u.five}); v.sec += u.sec; v.pm += u.pm; v.g++; } }
  return {hab: Object.entries(H).sort((a, b) => b[1].min - a[1].min), top: Object.values(units).sort((a, b) => b.sec - a.sec)};
}
function rot() {
  $("rot").innerHTML = ["a", "h"].map(k => {
    const t = T[k], gs = pick(t), lg = [...t.games].reverse().find(g => g.rotation);
    if (!lg) return `<div class="card ${k}"><h3>${esc(t.name)}</h3><p class="empty">Rotations fill in as the play-by-play for this team's games is collected.</p></div>`;
    const R = lg.rotation, E = R.end;
    const order = [...R.starters, ...R.bench, ...Object.keys(R.stints).filter(p => !R.starters.includes(p) && !R.bench.includes(p))].filter((p, i, a) => R.stints[p] && a.indexOf(p) == i);
    const bars = order.map(p => { const s = R.stints[p], m = s.reduce((a, [x, y]) => a + y - x, 0) / 60;
      return `<tr><td class="l">${esc(lname(nm(t, p)))}${R.starters.includes(p) ? "*" : ""}</td><td style="width:62%"><div class="stint">${s.map(([x, y]) => `<i style="left:${100 * x / E}%;width:${100 * (y - x) / E}%"></i>`).join("")}</div></td><td>${m.toFixed(0)}</td></tr>`; }).join("");
    const {hab, top} = habits(t, gs), h10 = hab.slice(0, 10), mx = Math.max(1, ...h10.map(([, h]) => h.min / h.g)), n = gs.filter(g => g.rotation).length;
    return `<div class="card ${k}"><h3>${esc(t.name)}</h3>
    <p class="note">Latest: ${md(lg.date)} ${vsat(lg)} ${esc(lg.opp)}, ${lg.wl} ${lg.pf}-${lg.pa}. Minutes on the right. * started.</p>
    <div class="scroll"><table><tbody>${bars}</tbody></table></div>
    <h3 style="margin-top:16px">Habits <span class="note">${n} games on the dials</span></h3>
    ${n ? `<div class="scroll"><table><thead><tr><th class="l">Player</th><th>Starts</th><th>First sub</th><th class="l" style="width:40%">Minutes a game</th><th></th></tr></thead><tbody>${h10.map(([p, h]) => `<tr><td class="l">${esc(lname(nm(t, p)))}</td><td>${h.st}/${h.g}</td><td>${h.first || ""}</td><td class="l"><div class="bar"><i style="width:${100 * h.min / h.g / mx}%"></i></div></td><td>${(h.min / h.g).toFixed(1)}</td></tr>`).join("")}</tbody></table></div>
    <h3 style="margin-top:16px">Most-used fives</h3>
    <div class="scroll"><table><thead><tr><th class="l">Unit</th><th>Games</th><th>Min</th><th>+/-</th></tr></thead><tbody>${top.slice(0, 4).map(u => `<tr><td class="l" style="white-space:normal">${u.five.map(p => esc(lname(nm(t, p)))).join(", ")}</td><td>${u.g}</td><td>${(u.sec / 60).toFixed(1)}</td><td class="${u.pm > 0 ? "w" : u.pm < 0 ? "lo" : ""}">${u.pm > 0 ? "+" : ""}${u.pm}</td></tr>`).join("")}</tbody></table></div>` : `<p class="empty">No rotation data in these games.</p>`}</div>`;
  }).join("");
}
function numbers(t, gs) {
  const ln = gs.filter(g => g.ats), lt = gs.filter(g => g.ou), hv = gs.filter(g => g.halves && g.oppHalves);
  const cnt = (arr, k, a, b) => `${arr.filter(g => g[k] == a).length}-${arr.filter(g => g[k] == b).length}`;
  return {ats: cnt(ln, "ats", "W", "L"), ou: cnt(lt, "ou", "O", "U"),
    cover: ln.length ? ln.reduce((s, g) => s + (g.pf - g.pa + g.spread), 0) / ln.length : null,
    vs: lt.length ? lt.reduce((s, g) => s + (g.pf + g.pa - g.total), 0) / lt.length : null,
    h1: hv.length ? hv.reduce((s, g) => s + g.halves[0] - g.oppHalves[0], 0) / hv.length : null,
    h2: hv.length ? hv.reduce((s, g) => s + g.halves[1] - g.oppHalves[1], 0) / hv.length : null};
}
function trend() {
  $("trend").innerHTML = ["a", "h"].map(k => {
    const t = T[k], gs = pick(t), N = numbers(t, gs);
    if (!gs.length) return `<div class="card ${k}"><h3>${esc(t.name)}</h3><p class="empty">No games match these dials yet.</p></div>`;
    return `<div class="card ${k}"><h3>${esc(t.name)}</h3><div class="sum"><div><b>${rec(gs)}</b>straight up</div><div><b>${N.ats}</b>against the spread</div><div><b>${N.ou}</b>over-under</div><div><b>${sg(N.cover)}</b>beats the line by</div><div><b>${sg(N.vs)}</b>points vs. total</div><div><b>${sg(N.h1)} / ${sg(N.h2)}</b>1st / 2nd half margin</div></div>
    <div class="scroll"><table><thead><tr><th class="l">Date</th><th class="l">Opponent</th><th>Result</th><th>Line</th><th>ATS</th><th>Total</th><th>O/U</th><th>Crowd</th></tr></thead><tbody>${gs.slice().reverse().map(g => `<tr><td class="l">${md(g.date)}</td><td class="l">${vsat(g)} ${esc(g.opp)}${g.conf ? " ·" : ""}</td><td class="${g.wl == "W" ? "w" : "lo"}">${g.wl} ${g.pf}-${g.pa}</td><td>${g.spread == null ? "–" : (g.spread > 0 ? "+" : "") + g.spread}</td><td class="${g.ats == "W" ? "w" : g.ats == "L" ? "lo" : ""}">${g.ats || "–"}</td><td>${g.total ?? "–"}</td><td>${g.ou || "–"}</td><td>${g.att ? g.att.toLocaleString() : "–"}</td></tr>`).join("")}</tbody></table></div><p class="note">· ${esc(t.league || LG)} game</p></div>`;
  }).join("");
}
function gate() {
  const t = GM.neutral ? null : T.h, a = t && t.attendance;
  if (!a || (!a.last_avg && !a.this.length)) { $("gateS").hidden = true; return; }
  const now = a.this.length ? a.this.reduce((s, x) => s + x.att, 0) / a.this.length : null;
  const arena = a.arena || GM.venue || "home";
  $("gate").textContent = `The gate: ${arena}`;
  $("gateNote").textContent = now && a.last_avg ? `${t.name} is drawing ${Math.round(now).toLocaleString()} a night through ${a.this.length} home dates, ${Math.round(100 * now / a.last_avg)}% of last season's ${a.last_avg.toLocaleString()}. Announced attendance as reported to ESPN.` : `Announced attendance as reported to ESPN.`;
  const rows = [["2025-26", a.last_avg, a.last_n, false], ["2026-27 so far", now, a.this.length, true]].filter(r => r[1]);
  const mx = Math.max(...rows.map(r => r[1]));
  const top = Math.ceil(Math.max(...a.this.map(x => x.att), a.last_avg || 0, 1) / 500) * 500, y = v => 100 * v / top;
  $("gateG").innerHTML = `<div class="card h"><h3>Average home crowd</h3>${rows.map(r => `<div class="srow ${r[3] ? "now" : ""}"><span>${r[0]}</span><div class="bar"><i style="width:${100 * r[1] / mx}%"></i></div><b style="text-align:right">${Math.round(r[1]).toLocaleString()}</b></div>`).join("")}<p class="note">${rows.map(r => `${r[0]}: ${r[2]} dates`).join(" · ")}</p></div>
  <div class="card h"><h3>This season, night by night</h3>${a.this.length ? `<div class="dots">${[0, top / 2, top].map(v => `<span class="ax" style="bottom:${y(v)}%">${v >= 1000 ? (v / 1000) + "k" : v}</span>`).join("")}${a.last_avg ? `<div class="ln" style="bottom:${y(a.last_avg)}%"><span>last season's avg</span></div>` : ""}${a.this.map((x, i) => { const l = (i + .5) * 100 / a.this.length; return `<i style="left:${l}%;bottom:${y(x.att)}%" title="${esc(x.opp)} ${x.att}"></i><span class="lb" style="left:${l}%">${a.this.length > 8 ? md(x.date) : esc(x.opp)}<br>${x.att.toLocaleString()}</span>`; }).join("")}</div>` : `<p class="empty">No home dates yet.</p>`}</div>`;
}
function sheetFor(away, home) {
  const block = t => `<h3>${esc(t.name)}</h3><div class="scroll"><table><thead><tr><th>No</th><th class="l">Player</th><th class="l">Fouls</th><th>FG</th><th>FT</th><th>1st</th><th>2nd</th><th>Pts</th></tr></thead><tbody>${t.players.map(p => `<tr><td class="no">${esc(p.no ?? "")}</td><td class="l">${esc(p.name)}</td><td class="l">${"<span class=\"fb\"></span>".repeat(5)}</td><td></td><td></td><td></td><td></td><td></td></tr>`).join("")}</tbody></table></div>
    <p class="note" style="color:#5c4f3f">Team fouls 1st ${"<span class=\"fb\"></span>".repeat(10)} &nbsp; 2nd ${"<span class=\"fb\"></span>".repeat(10)} &nbsp; Timeouts ${"<span class=\"fb\"></span>".repeat(4)}</p>
    <div class="run">${[...Array(120)].map((_, i) => `<span>${i + 1}<small></small></span>`).join("")}</div>`;
  return `<div class="two"><div>${block(away)}</div><div>${block(home)}</div></div>`;
}
const sheetTeam = k => { const t = T[k], ids = Object.keys(t.roster).filter(p => t.logs[p] || t.ours).sort((a, b) => jn(t.roster[a]) - jn(t.roster[b]));
  return {name: t.name, players: ids.map(p => ({name: nm(t, p), no: t.roster[p].jersey}))}; };

function printView() {
  const a = T.a, h = T.h;
  const mh = x => `<div class="mh"><b>The Daily Gamer</b><span>${esc(x)}</span><span>${esc(a.name)} (${rec(a.games)}) at ${esc(h.name)} (${rec(h.games)}) · ${esc(when)}${GM.venue ? " · " + esc(GM.venue) : ""}${GM.tv ? " · " + esc(GM.tv) : ""}</span></div>`;
  const brd = k => { const t = T[k], gs = pick(t), rows = agg(t, gs);
    return `<h4 class="${k}">${esc(t.name)} · ${rec(gs)} in ${gs.length} games${t.coach ? " · coach " + esc(t.coach) : ""}</h4><table><thead><tr><th>No</th><th class="l">Player</th><th class="l">Cl</th><th>Ht</th><th class="l">Hometown</th><th>GP-GS</th><th>MIN</th><th>PTS</th><th>REB</th><th>AST</th><th>FG%</th><th>3P%</th><th>FT%</th><th class="l">Notes</th></tr></thead><tbody>${rows.map(p => `<tr><td class="n">${esc(p.r.jersey ?? "")}</td><td class="l"><b>${esc(p.name)}</b></td><td class="l">${esc(p.r.cl || "")}</td><td>${esc(p.r.ht || "")}</td><td class="l">${esc(p.r.home || "")}</td><td>${p.s.gp}-${p.s.gs}</td><td>${rate(p.s, "min")}</td><td><b>${rate(p.s, "pts")}</b></td><td>${rate(p.s, "reb")}</td><td>${rate(p.s, "ast")}</td><td>${pct(p.s.fgm, p.s.fga)}</td><td>${pct(p.s.tpm, p.s.tpa)}</td><td>${pct(p.s.ftm, p.s.fta)}</td><td class="nt"></td></tr>`).join("")}</tbody></table>`; };
  const num = k => { const t = T[k], gs = pick(t), N = numbers(t, gs);
    return `<h4 class="${k}">${esc(t.name)}: the number</h4><div class="k"><span><b>${rec(gs)}</b> SU</span><span><b>${N.ats}</b> ATS</span><span><b>${N.ou}</b> O/U</span><span><b>${sg(N.cover)}</b> vs. line</span><span><b>${sg(N.h1)} / ${sg(N.h2)}</b> halves</span></div><table><thead><tr><th class="l">Date</th><th class="l">Opponent</th><th>Result</th><th>Line</th><th>ATS</th><th>Total</th><th>O/U</th><th>Crowd</th></tr></thead><tbody>${gs.slice().reverse().slice(0, 14).map(g => `<tr><td class="l">${md(g.date)}</td><td class="l">${vsat(g)} ${esc(g.opp)}${g.conf ? " ·" : ""}</td><td>${g.wl} ${g.pf}-${g.pa}</td><td>${g.spread == null ? "–" : (g.spread > 0 ? "+" : "") + g.spread}</td><td>${g.ats || "–"}</td><td>${g.total ?? "–"}</td><td>${g.ou || "–"}</td><td>${g.att ? g.att.toLocaleString() : "–"}</td></tr>`).join("")}</tbody></table>`; };
  const rotp = k => { const t = T[k], {hab, top} = habits(t, pick(t));
    if (!hab.length) return `<h4 class="${k}">${esc(t.name)}: rotation</h4><p>No rotation data yet.</p>`;
    return `<h4 class="${k}">${esc(t.name)}: rotation</h4><table><thead><tr><th class="l">Player</th><th>Starts</th><th>1st sub</th><th>Min/g</th></tr></thead><tbody>${hab.slice(0, 9).map(([p, x]) => `<tr><td class="l">${esc(nm(t, p))}</td><td>${x.st}/${x.g}</td><td>${x.first || ""}</td><td>${(x.min / x.g).toFixed(1)}</td></tr>`).join("")}</tbody></table>
    <table style="margin-top:4px"><thead><tr><th class="l">Most-used five</th><th>G</th><th>Min</th><th>+/-</th></tr></thead><tbody>${top.slice(0, 3).map(u => `<tr><td class="l">${u.five.map(p => esc(lname(nm(t, p)))).join(", ")}</td><td>${u.g}</td><td>${(u.sec / 60).toFixed(1)}</td><td>${u.pm > 0 ? "+" : ""}${u.pm}</td></tr>`).join("")}</tbody></table>`; };
  const l3 = k => { const t = T[k], gs = t.games.slice(-3).reverse(), rows = agg(t, t.games).slice(0, 9);
    return `<h4 class="${k}">${esc(t.name)}: last three games</h4><table><thead><tr><th class="l">Player</th>${gs.map(g => `<th>${md(g.date)} ${vsat(g)} ${esc(g.oppAbbr)}</th>`).join("")}</tr></thead><tbody>${rows.map(p => `<tr><td class="l">${esc(p.name)}</td>${gs.map(g => { const x = t.logs[p.pid].find(y => y.g == g.id); return `<td>${x ? `${x.pts}p ${x.reb}r ${x.ast}a · ${x.min}m${x.gs ? "*" : ""}` : "DNP"}</td>`; }).join("")}</tr>`).join("")}</tbody></table>`; };
  const at = !GM.neutral && h.attendance, now = at && at.this.length ? Math.round(at.this.reduce((s, x) => s + x.att, 0) / at.this.length) : null;
  const gateT = at ? `<h4 class="h">The gate${at.arena ? " at " + esc(at.arena) : ""}</h4><table><tbody>${at.last_avg ? `<tr><td class="l">2025-26 average (${at.last_n} dates)</td><td>${at.last_avg.toLocaleString()}</td></tr>` : ""}${now ? `<tr><td class="l">2026-27 so far (${at.this.length} dates)</td><td>${now.toLocaleString()}</td></tr>` : ""}${at.this.map(x => `<tr><td class="l">${md(x.date)} vs ${esc(x.opp)}</td><td>${x.att.toLocaleString()}</td></tr>`).join("")}</tbody></table>` : "";
  const ft = `<div class="ft">Dials: ${esc(dialText())}. Data: ESPN box scores, play-by-play, schedules and rosters; lines as posted on ESPN.</div>`;
  $("print").innerHTML = `<div class="pp">${mh("Spotting board")}${brd("a")}${brd("h")}${ft}</div>
  <div class="pp">${mh("Rotations and the number")}<div class="g2"><div>${rotp("a")}${num("a")}</div><div>${rotp("h")}${num("h")}</div></div>${ft}</div>
  <div class="pp">${mh("Form and the gate")}<div class="g2"><div>${l3("a")}</div><div>${l3("h")}</div></div><div class="g2"><div>${gateT}</div><div><h4>Storylines and notes</h4><table><tbody>${"<tr><td style=\"height:20px\"></td></tr>".repeat(9)}</tbody></table></div></div>${ft}</div>
  <div class="pp">${mh("Score sheet")}<div class="sheet">${sheetFor(sheetTeam("a"), sheetTeam("h"))}</div></div>`;
}
function sync() { for (const d of document.querySelectorAll(".dial")) for (const b of d.querySelectorAll("button")) b.setAttribute("aria-pressed", String(String(st[d.dataset.k]) == b.dataset.v)); document.body.dataset.team = st.team; }
function all() { sync(); board(); rot(); trend(); printView(); }
document.querySelector(".dials").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; const k = b.parentElement.dataset.k;
  st[k] = k == "n" ? +b.dataset.v : b.dataset.v; try { localStorage.setItem("gamerDials", JSON.stringify(st)); } catch (_) {} all(); });
$("printBtn").addEventListener("click", () => { printView(); window.print(); });
header(); gate(); $("sheetG").innerHTML = sheetFor(sheetTeam("a"), sheetTeam("h")); all();
}
