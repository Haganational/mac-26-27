/* Just in (Dec 5 2026): a dispatch shows on the site seconds after Matthew hits Publish, not ~10 minutes later.
   Publish merges the dispatch into the repo at once; the full page build and deploy follow. Meanwhile this
   reads the new file straight from GitHub and shows it at the top of the page's notes, marked "Just in".
   Once the built page carries the dispatch (its slug is in data-known), the live card no longer shows.

   <div data-live-notes data-league="metro" data-game="401920281" data-known="slug slug" data-root="../"
        data-style="card|tile"></div>
   data-league: only that edition's dispatches ("*" = every edition, the front page). data-game: only that game's. */
(function () {
  var REPO = 'Haganational/mac-26-27';
  var API = 'https://api.github.com/repos/' + REPO + '/contents/notes/dispatches?ref=main';
  var RAW = 'https://raw.githubusercontent.com/' + REPO + '/main/notes/';
  var KINDS = { phone: 'Telephone', paper: 'Newspaper', tv: 'Television', computer: 'Computer', arena: 'Arena, in person' };
  var ALIAS = { telephone: 'phone', call: 'phone', newspaper: 'paper', print: 'paper', television: 'tv', broadcast: 'tv',
    'in person': 'arena', 'in-person': 'arena', inperson: 'arena', live: 'arena', fieldhouse: 'arena', laptop: 'computer', desk: 'computer', online: 'computer' };
  var seen = {};

  function esc(s) { return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function parse(text) {
    var meta = { photo: [] }, body = text;
    if (text.indexOf('---') === 0) {
      var i = text.indexOf('\n---', 3);
      if (i > 0) {
        text.slice(3, i).split('\n').forEach(function (l) {
          var j = l.indexOf(':'); if (j <= 0) return;
          var k = l.slice(0, j).trim().toLowerCase(), v = l.slice(j + 1).split(/\s+#/)[0].trim();
          if (k === 'photo') meta.photo.push(v); else meta[k] = v;
        });
        body = text.slice(i + 4).replace(/^[^\n]*\n/, '');
      }
    }
    return { meta: meta, body: body.trim() };
  }
  function paras(body) {
    return body.split(/\n\s*\n/).map(function (b) {
      var t = b.replace(/[*_>#]/g, '').replace(/\[([^\]]+)\]\([^)]*\)/g, '$1').trim();
      return t ? '<p>' + esc(t).replace(/\n/g, '<br>') + '</p>' : '';
    }).join('');
  }
  function kindOf(v) { v = (v || '').toLowerCase(); v = ALIAS[v] || v; return KINDS[v] ? v : 'arena'; }

  // A clip filmed for the dispatch: from YouTube once mac.dispatch_clip has put it there, from its branch until then.
  function clipHtml(m, stem) {
    var file = (m.clip || '').split('|')[0].trim(), vid = (m.video || '').split('|')[0].trim();
    if (!/^[A-Za-z0-9][A-Za-z0-9._-]*\.(mp4|mov|m4v|webm)$/i.test(file)) return '';
    var tall = (m.clip_shape || '') === 'vertical', fig = '<figure class="clip" style="margin:12px 0;max-width:' + (tall ? '340px' : '640px') + '">';
    if (/^[A-Za-z0-9_-]{11}$/.test(vid)) return fig + '<iframe src="https://www.youtube-nocookie.com/embed/' + vid + '?rel=0&playsinline=1" style="width:100%;aspect-ratio:' + (tall ? '9/16' : '16/9') + ';border:0" allowfullscreen loading="lazy"></iframe></figure>';
    return fig + '<video controls playsinline preload="metadata" style="width:100%;background:#000" src="' + esc(RAW.replace('/main/notes/', '/refs/heads/clip/' + stem + '/clips/') + encodeURIComponent(file)) + '"></video></figure>';
  }

  function card(box, name, d) {
    var m = d.meta, stem = name.replace(/\.md$/, ''), lg = (m.league || 'mac').toLowerCase();
    var root = box.dataset.root || '', path = box.dataset.league === '*' ? (lg === 'mac' ? '' : lg + '/') : '';
    var href = root + path + ((m.format || '').toLowerCase() === 'article' ? 'articles/' : 'notes/') + stem + '.html';
    var ph = (m.photo[0] || '').split('|')[0].trim();
    var img = /^[A-Za-z0-9][A-Za-z0-9._-]*\.(jpe?g|png|webp)$/i.test(ph) ? RAW + 'photos/' + encodeURIComponent(ph) : '';
    var title = m.title || 'From the fieldhouse', kind = KINDS[kindOf(m.kind || m.icon)];
    var el = document.createElement('article');
    el.className = 'live-note';
    el.dataset.slug = stem;
    if (box.dataset.style === 'tile') {
      var txt = d.body.replace(/[*_>#\[\]]|\(https?:\/\/[^)]*\)/g, '').replace(/\s+/g, ' ').trim();
      el.innerHTML = '<a href="' + esc(href) + '">' + (img ? '<img src="' + esc(img) + '" alt="" loading="lazy">' : '') +
        '<span class="kick"><span class="ln-badge">Just in</span> ' + esc(lg.toUpperCase()) + ' · ' + esc(kind) + '</span><h3>' + esc(title) +
        '</h3><p>' + esc(txt.length > 220 ? txt.slice(0, 220) + '…' : txt) + '</p></a>';
    } else {
      el.className += ' dispatch';
      el.innerHTML = '<div class="meta"><span class="ln-badge">Just in</span> ' + esc(kind) + ' · ' + esc(m.date || stem.slice(0, 10)) +
        ' · <span class="dim">its own page goes up in a few minutes: <a href="' + esc(href) + '">link</a></span></div>' +
        '<h3>' + esc(title) + '</h3>' + (m.author ? '<div class="byline">By ' + esc(m.author) + '</div>' : '') +
        '<div class="body">' + paras(d.body) + '</div>' +
        clipHtml(m, stem) +
        (img ? '<figure class="photo"><img src="' + esc(img) + '" alt="' + esc(title) + '" loading="lazy" style="max-width:100%"></figure>' : '');
    }
    box.insertBefore(el, box.firstChild);
    box.hidden = false;
  }

  function check(box) {
    var known = (box.dataset.known || '').split(/\s+/), since = new Date(Date.now() - 36 * 3600e3).toISOString().slice(0, 10);
    return fetch(API, { headers: { Accept: 'application/vnd.github+json' } }).then(function (r) { return r.ok ? r.json() : []; }).then(function (files) {
      var fresh = (files || []).map(function (f) { return f.name; }).filter(function (n) {
        return /\.md$/.test(n) && !/^readme/i.test(n) && n.slice(0, 10) >= since && known.indexOf(n.replace(/\.md$/, '')) < 0 && !seen[box.id + n];
      }).sort().slice(-6);
      return Promise.all(fresh.map(function (n) {
        return fetch(RAW + 'dispatches/' + encodeURIComponent(n)).then(function (r) { return r.ok ? r.text() : ''; }).then(function (t) {
          if (!t) return;
          var d = parse(t), m = d.meta;
          seen[box.id + n] = 1;
          if (/^(true|yes|1)$/i.test(m.draft || '')) return;
          if (box.dataset.league && box.dataset.league !== '*' && (m.league || 'mac').toLowerCase() !== box.dataset.league) return;
          if (box.dataset.game && String(m.game || '') !== box.dataset.game) return;
          if (!(d.body || m.photo.length)) return;
          card(box, n, d);
        });
      }));
    }).catch(function () {});
  }

  function start() {
    var boxes = [].slice.call(document.querySelectorAll('[data-live-notes]'));
    if (!boxes.length || !window.fetch) return;
    boxes.forEach(function (b, i) { b.id = b.id || 'live-notes-' + i; });
    var st = document.createElement('style');
    st.textContent = '.ln-badge{display:inline-block;background:#b5482a;color:#fff;font:700 10.5px/1 system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;padding:3px 6px;margin-right:4px;vertical-align:1px}' +
      '[data-live-notes][hidden]{display:none}.live-note.dispatch{border-left:3px solid #b5482a;padding-left:12px;margin-bottom:16px}';
    document.head.appendChild(st);
    var runs = 0;
    function tick() {
      if (document.hidden) return;
      runs++;
      boxes.forEach(check);
    }
    tick();
    // Every two minutes for the first half hour a page is open: GitHub allows 60 unsigned checks an hour per reader.
    var t = setInterval(function () { if (runs >= 15) clearInterval(t); else tick(); }, 120000);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
