/* Ask the Crew (Dec 17 2026): the chat half of the site's dual search.
   Plain search stays exactly as it was. This box sends a reader's question, plus the site pages
   that match it, to the ask-crew function (Supabase, Claude Haiku 5.5), and the crew answers in
   character with links to real pages underneath. The function caps spend at $3 a day; when it is
   closed the crew says so and plain search carries on.
   Load with <script src=".../crew.js" defer data-index="search.json|find.json"></script>.
   Any element with [data-crew] opens the panel; window.HBCrew.open(q) does the same.
   An element with [data-crew-inline] gets the box drawn inside it (the front page). */
(function () {
  if (window.HBCrew) return;
  const API = 'https://ljdgkreoqgrirrfaykor.supabase.co/functions/v1/ask-crew';
  const me = document.currentScript;
  const INDEX = new URL((me && me.dataset.index) || 'search.json', me ? me.src.replace(/static\/crew\.js.*$/, '') : location.href).href;
  const CREW = {
    matthew: ['AI Matthew', 'M', '#0f2d22'], leslie: ['Leslie Phyllis', 'L', '#a3336b'], brett: ['Brett Busberger', 'B', '#d9822b'],
    merv: ['Merv Crutch', 'MC', '#2f4f7f'], edwin: ['Edwin Sinclair', 'E', '#8a1c1c'], patty: ['Patty Gallagher', 'P', '#5a6b3a'],
  };
  const STOP = new Set('a an and are about any at be best by can could did do does for from get go how i in is it its me my of on or our should tell that the their there this to was we what whats when where which who why will with you your yall'.split(' '));
  const PROMPTS = ['Who is the most mid team tonight?', "What's the best game tomorrow night?", 'What is the Lock Call?', 'Find me a game on TV tonight'];
  const esc = (s) => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fold = (s) => String(s).normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const history = [];
  let index = null, loading = null, busy = false;

  function load() {
    if (index) return Promise.resolve(index);
    if (!loading) loading = fetch(INDEX).then(r => r.json()).then(j => {
      index = (j.items || []).map(x => ({ ...x, _t: fold(x.t), _h: x.h || fold(x.t) }));
      return index;
    }).catch(() => { loading = null; index = []; return index; });
    return loading;
  }
  function navPages() {  // the menus on this page are real, current links: offer them too
    const seen = new Set(), out = [];
    document.querySelectorAll('#tbnav a[href], .hb a[href], nav a[href]').forEach(a => {
      const t = (a.querySelector('b') || a).textContent.replace(/\s+/g, ' ').trim();
      const s = (a.querySelector('small') || {}).textContent || '';
      const u = a.getAttribute('href');
      if (!t || t.length > 60 || !u || /^(https?:|mailto:|javascript:|#)/.test(u) || seen.has(u)) return;
      seen.add(u); out.push({ k: 'Page', t, s: s.trim(), u, _nav: true, _t: fold(t), _h: fold(t + ' ' + s) });
    });
    return out;
  }
  async function hitsFor(q) {
    const idx = await load();
    const toks = fold(q).replace(/[^a-z0-9#+&' ]+/g, ' ').split(/\s+/).filter(w => w && !STOP.has(w));
    const pool = navPages().concat(idx);
    const scored = [];
    for (const it of pool) {
      let s = 0;
      for (const tk of toks) if (tk.length > 1 && it._h.includes(tk)) s += it._t.includes(tk) ? 3 : 1;
      if (!s) continue;
      if (it.k === 'Page') s += 1;
      scored.push([s, it]);
    }
    scored.sort((a, b) => b[0] - a[0]);
    const base = new URL(INDEX);
    const seen = new Set(), out = [];
    for (const [, it] of scored) {
      const abs = new URL(it.u, it._nav ? location.href : base);
      if (abs.origin !== location.origin && location.protocol !== 'file:') continue;
      const u = abs.pathname + abs.hash;
      if (seen.has(u)) continue;
      seen.add(u); out.push({ t: it.t, u, k: it.k, s: it.s || '' });
      if (out.length >= 12) break;
    }
    return out;
  }

  // The slate: every edition's games for the next few days (site/crew.json, rebuilt with the site).
  const SLATE = location.protocol === 'file:' ? null : location.origin + '/crew.json';
  let slate = null, slateLoading = null;
  function loadSlate() {
    if (slate || !SLATE) return Promise.resolve(slate);
    if (!slateLoading) slateLoading = fetch(SLATE).then(r => r.ok ? r.json() : null).then(j => (slate = j))
      .catch(() => { slateLoading = null; return null; });
    return slateLoading;
  }
  const ET = (d, o) => new Intl.DateTimeFormat(o ? 'en-US' : 'en-CA', { timeZone: 'America/New_York', ...(o || {}) }).format(d);
  const WD = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];
  const GSTOP = new Set('game games night tonight today tomorrow weekend watch play plays playing team teams good close best biggest upset line lines spread odds schedule slate matchup matchups worth tune time whos tv'.split(' '));
  const SCHED = /\b(tonight|today|tomorrow|weekend|game|games|play|plays|playing|watch|tv|schedule|slate|matchup|tip|on tonight|upset|spread|line|sunday|monday|tuesday|wednesday|thursday|friday|saturday)\b/;
  async function gamesFor(q) {
    const s = await loadSlate();
    if (!s || !Array.isArray(s.games) || !s.games.length) return null;
    const now = new Date(), days = [0, 1, 2, 3].map(k => ET(new Date(now.getTime() + k * 864e5)));
    const wd = (d) => new Date(d + 'T12:00:00Z').getUTCDay();
    const f = fold(q);
    const want = new Set();
    if (/\b(tonight|today)\b/.test(f)) want.add(days[0]);
    if (/\btomorrow\b/.test(f)) want.add(days[1]);
    if (/\bweekend\b/.test(f)) days.forEach(d => { if (wd(d) === 0 || wd(d) === 6) want.add(d); });
    days.forEach(d => { const n = WD[wd(d)]; if (new RegExp(`\\b(${n}|${n.slice(0, 3)})\\b`).test(f)) want.add(d); });
    const toks = f.replace(/[^a-z0-9 ]+/g, ' ').split(/\s+/).filter(w => w.length >= 3 && !STOP.has(w) && !GSTOP.has(w));
    const live = s.games.filter(g => g.day >= days[0]);
    const leagues = new Set(live.map(g => fold(g.league)).filter(l => toks.includes(l)));
    const named = (g) => toks.some(t => t.length >= 4 && new RegExp(`\\b${t}`).test(fold(g.away + ' ' + g.home)));
    const team = live.filter(named);
    if (!want.size && !team.length && !leagues.size && !SCHED.test(f)) return null;
    const teamDays = team.map(g => g.day).sort().slice(0, 1);  // a team's next game: show that whole day's board too
    const dayset = want.size ? want : new Set(team.length ? teamDays : days.slice(0, 2));
    const pool = live.filter(g => dayset.has(g.day) && (!leagues.size || leagues.has(fold(g.league))))
      .sort((a, b) => (a.day < b.day ? -1 : a.day > b.day ? 1 : b.watch - a.watch));
    const rows = team.filter(g => !want.size || want.has(g.day)).slice(0, 10);
    for (const g of pool) { if (rows.length >= 30) break; if (!rows.includes(g)) rows.push(g); }
    const label = (d) => (d === days[0] ? 'Today ' : d === days[1] ? 'Tomorrow ' : '') +
      new Date(d + 'T12:00:00Z').toLocaleDateString('en-US', { timeZone: 'UTC', weekday: 'short', month: 'short', day: 'numeric' });
    return {
      today_label: ET(now, { weekday: 'long', month: 'long', day: 'numeric' }),
      games: rows.map(g => ({ ...g, d: label(g.day) })),
      hits: rows.slice(0, 5).map(g => ({ t: `${g.away} ${g.neutral ? 'vs' : 'at'} ${g.home}`, u: g.u, k: 'Game', s: `${label(g.day)} ${g.when}` })),
    };
  }

  function style() {
    if (document.getElementById('crew-css')) return;
    const st = document.createElement('style'); st.id = 'crew-css';
    st.textContent = `
.crewdlg{position:fixed;inset:0;z-index:95;background:rgba(5,12,28,.55);backdrop-filter:blur(3px);display:flex;justify-content:center;align-items:flex-start;padding:8vh 12px 12px}
.crewdlg[hidden]{display:none}
.crew{width:min(640px,100%);max-height:80vh;display:flex;flex-direction:column;background:var(--surface,#fffdf8);color:var(--ink,#14100c);border-top:4px solid #c9a36a;box-shadow:0 24px 64px rgba(0,0,0,.4);font-family:var(--sans,system-ui,sans-serif)}
.crew-inline .crew{width:100%;max-height:none;box-shadow:none;border-top:0;background:transparent}
.crew-h{display:flex;align-items:baseline;gap:10px;padding:12px 14px 8px;border-bottom:1px solid var(--grid,#e4dccd)}
.crew-h b{font:700 17px/1.1 var(--serif,Georgia,serif)}
.crew-h small{color:var(--muted,#776c5f);font-size:12px;flex:1}
.crew-x{border:0;background:none;font-size:22px;line-height:1;cursor:pointer;color:var(--muted,#776c5f)}
.crew-log{overflow-y:auto;padding:10px 14px;display:flex;flex-direction:column;gap:10px;min-height:60px}
.crew-inline .crew-log{max-height:420px;padding:6px 0}
.crew-q{align-self:flex-end;max-width:85%;background:color-mix(in srgb,#0f2d22 10%,transparent);padding:7px 11px;font-size:15px}
.crew-l{display:flex;gap:9px;align-items:flex-start;font-size:15px;line-height:1.42}
.crew-l i{flex:none;width:30px;height:30px;border-radius:50%;display:grid;place-items:center;color:#fff;font:700 11px/1 var(--cond,system-ui);letter-spacing:.04em;font-style:normal;box-shadow:inset 0 0 0 2px rgba(201,163,106,.85)}
.crew-l b{display:block;font:700 11.5px/1.2 var(--cond,system-ui);letter-spacing:.1em;text-transform:uppercase;color:var(--muted,#776c5f)}
.crew-links{display:flex;flex-wrap:wrap;gap:6px;margin:2px 0 0 39px}
.crew-links a{font-size:13px;padding:4px 9px;border:1px solid var(--grid,#d9cfbd);color:var(--ink,#14100c);text-decoration:none;background:var(--surface,#fff)}
.crew-links a:hover{border-color:#c9a36a;text-decoration:none}
.crew-links a small{color:var(--muted,#776c5f);margin-left:5px;text-transform:uppercase;font-size:10px;letter-spacing:.06em}
.crew-dots{margin-left:39px;color:var(--muted,#776c5f);font-size:13px;font-style:italic}
.crew-tries{display:flex;flex-wrap:wrap;gap:6px}
.crew-tries button{font:inherit;font-size:13px;padding:5px 10px;border:1px dashed var(--grid,#cfc4b0);background:none;color:var(--ink-2,#4a4036);cursor:pointer}
.crew-f{display:flex;gap:8px;padding:10px 14px;border-top:1px solid var(--grid,#e4dccd)}
.crew-inline .crew-f{padding:8px 0 0;border-top:0}
.crew-f input{flex:1;min-width:0;font:inherit;font-size:16px;padding:10px 12px;border:2px solid var(--ink,#14100c);background:var(--surface,#fff);color:var(--ink,#14100c);border-radius:0}
.crew-f button{font:700 13px/1 var(--cond,system-ui);letter-spacing:.1em;text-transform:uppercase;padding:0 16px;border:0;background:#0f2d22;color:#e9d7b0;cursor:pointer}
.crew-f button:disabled{opacity:.55;cursor:wait}
.crew-fine{padding:0 14px 10px;font-size:11.5px;color:var(--muted,#776c5f)}
.crew-inline .crew-fine{padding:6px 0 0}
.tb-crew{flex:none;display:flex;align-items:center;gap:6px;height:34px;padding:0 10px;border:1px solid rgba(201,163,106,.6);background:none;color:#e9d7b0;font:600 13px/1 var(--cond,system-ui);letter-spacing:.09em;text-transform:uppercase;cursor:pointer}
.tb-crew:hover{background:rgba(201,163,106,.15);color:#fff}
@media (max-width:1240px){.tb-crew span{display:none}.tb-crew{padding:0 9px}}
.sd-crew{margin-left:auto;font:inherit;font-size:12px;border:1px solid #c9a36a;background:none;color:inherit;padding:3px 9px;cursor:pointer}
`;
    document.head.appendChild(st);
  }

  function build(host, inline) {
    style();
    host.innerHTML = `<div class="crew" role="${inline ? 'region' : 'dialog'}" aria-label="Ask the Crew"${inline ? '' : ' aria-modal="true"'}>
      <div class="crew-h"><b>Ask the Crew</b><small>AI Matthew and the JuiceBox gang answer, with real links from the site.</small>${inline ? '' : '<button class="crew-x" type="button" aria-label="Close">×</button>'}</div>
      <div class="crew-log" aria-live="polite"><div class="crew-tries">${PROMPTS.map(p => `<button type="button">${esc(p)}</button>`).join('')}</div></div>
      <form class="crew-f"><input type="text" maxlength="300" placeholder="Ask Matthew and the crew…" aria-label="Ask the Crew" autocomplete="off"><button type="submit">Ask</button></form>
      <p class="crew-fine">The crew are AI characters. They only vouch for what's on this site; picks are entertainment, 21+, 1-800-GAMBLER.</p></div>`;
    const form = host.querySelector('form'), input = host.querySelector('input'), log = host.querySelector('.crew-log');
    form.addEventListener('submit', (e) => { e.preventDefault(); ask(input.value, host); });
    host.querySelectorAll('.crew-tries button').forEach(b => b.addEventListener('click', () => ask(b.textContent, host)));
    const x = host.querySelector('.crew-x'); if (x) x.addEventListener('click', close);
    host._log = log; host._input = input;
    return host;
  }

  async function ask(qraw, host) {
    const q = String(qraw || '').trim().slice(0, 300);
    if (q.length < 2 || busy) return;
    busy = true;
    const log = host._log, input = host._input, btn = host.querySelector('.crew-f button');
    const tries = log.querySelector('.crew-tries'); if (tries) tries.remove();
    input.value = ''; btn.disabled = true;
    log.insertAdjacentHTML('beforeend', `<div class="crew-q">${esc(q)}</div><div class="crew-dots">The crew is huddling…</div>`);
    log.scrollTop = log.scrollHeight;
    let res;
    const [found, sched] = await Promise.all([hitsFor(q).catch(() => []), gamesFor(q).catch(() => null)]);
    const hits = [];
    for (const h of (sched ? sched.hits : []).concat(found)) if (hits.length < 16 && !hits.some(x => x.u === h.u)) hits.push(h);
    const slatePart = sched ? { today_label: sched.today_label, games: sched.games.map(({ hits: _, ...g }) => g) } : undefined;
    try {
      const r = await fetch(API, { method: 'POST', headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ q, hits, page: document.title.slice(0, 140), history: history.slice(-3), slate: slatePart }) });
      res = await r.json();
    } catch (e) {
      res = { lines: [{ who: 'brett', text: "Can't reach the crew right now. Plain search still works." }], links: [] };
    }
    log.querySelector('.crew-dots')?.remove();
    const lines = (res.lines || []).filter(l => CREW[l.who]);
    const links = (res.links || []).map(i => hits[i]).filter(Boolean)
      .filter(h => typeof h.u === 'string' && h.u.startsWith('/') && !h.u.startsWith('//'));
    log.insertAdjacentHTML('beforeend', lines.map(l => {
      const [name, ini, color] = CREW[l.who];
      return `<div class="crew-l"><i style="background:${color}" aria-hidden="true">${ini}</i><div><b>${esc(name)}</b>${esc(l.text)}</div></div>`;
    }).join('') + (links.length ? `<div class="crew-links">${links.map(h => `<a href="${esc(h.u)}">${esc(h.t)}<small>${esc(h.k || 'Page')}</small></a>`).join('')}</div>` : ''));
    history.push({ q, a: lines.map(l => `${CREW[l.who][0]}: ${l.text}`).join(' ').slice(0, 500) });
    log.scrollTop = log.scrollHeight;
    btn.disabled = false; busy = false; input.focus();
  }

  let dlg = null;
  function open(prefill) {
    if (!dlg) {
      dlg = document.createElement('div'); dlg.className = 'crewdlg'; dlg.hidden = true;
      document.body.appendChild(dlg); build(dlg, false);
      dlg.addEventListener('click', (e) => { if (e.target === dlg) close(); });
      dlg.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
    }
    dlg.hidden = false; document.documentElement.classList.add('noscroll');
    dlg._input.focus();
    if (prefill && prefill.trim().length > 1) ask(prefill, dlg);
    load();
  }
  function close() { if (dlg) dlg.hidden = true; document.documentElement.classList.remove('noscroll'); }

  window.HBCrew = { open, close };
  document.querySelectorAll('[data-crew-inline]').forEach(el => { el.classList.add('crew-inline'); build(el, true); });
  document.addEventListener('click', (e) => { const b = e.target.closest('[data-crew]'); if (b) { e.preventDefault(); open(b.dataset.crewQ || ''); } });
  style();
})();
