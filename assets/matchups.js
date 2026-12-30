/* Tennis Menace: Matchups (matchups.html). Two players side by side: their records against the same opponents,
   head to head, and as partners (Shirin, 2026-12-14, board option A1). Each player's matches come from their own
   player page's inline data (<script id="pd">), drawn with the profile's own match rows (assets/pview.js, TMPV).
   Rules (Shirin, 2026-12-14): beating a pair counts as beating each player; mixed is included; retired lines don't
   count toward records or game % (a "*" says so); a side is green only when its win % and game % both favor it, or
   the win % ties and game % decides. Needs site.js and pview.js first. */
(function () {
  'use strict';
  var TM = window.TM = window.TM || {};
  if (document.body.getAttribute('data-page') !== 'matchups') return;
  var esc = TM.esc, ROOT = '';
  var main = document.getElementById('main');
  var CHEV = function (c) { return '<svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="' + c + '" stroke-width="1.5" fill="none"/></svg>'; };
  var MAG = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#8E978B" stroke-width="2" fill="none"/><path d="M16.5 16.5L21 21" stroke="#8E978B" stroke-width="2"/></svg>';
  var THEAD = '<thead><tr><th class="c-date"><span class="hl">Date</span></th><th class="c-lv"><span class="hl">Level</span></th><th class="c-lg"><span class="hl">League</span></th><th class="c-line"><span class="hl">Line</span></th>' +
    '<th class="c-pt">Partner</th><th class="c-sc"><span class="hl">Score</span><span class="hl hl-m">Score</span></th><th class="c-op">Opponents</th></tr></thead>';
  function st() { try { return (localStorage.getItem('tmState') || 'nv').toLowerCase(); } catch (e) { return 'nv'; } }

  // ---------- the pair lives in the URL hash (#a=players/nv/x.html&b=...), which the staging viewer keeps
  // a and b, plus partners a2 and b2 for doubles (Shirin, 2026-12-19)
  var KEYS = ['a', 'a2', 'b', 'b2'];
  function hashGet() {
    var o = {}, q = new URLSearchParams(location.search);
    KEYS.forEach(function (k) { if (q.get(k)) o[k] = q.get(k); });
    location.hash.replace(/^#/, '').split('&').forEach(function (kv) { var p = kv.split('='); if (p[0] && p[1]) o[p[0]] = decodeURIComponent(p[1]); });
    return o;
  }
  function hashSet(o) {
    var h = KEYS.filter(function (k) { return o[k]; }).map(function (k) { return k + '=' + encodeURIComponent(o[k]).replace(/%2F/g, '/'); }).join('&');
    history.replaceState(null, '', location.pathname + location.search + (h ? '#' + h : ''));
  }

  // ---------- people (search + current ratings): sitedata/<st>/people.js -> TM.people
  var PEOPLE = null, BYPAGE = {};
  var hook = TM.people;
  TM.people = function (d) { PEOPLE = d; (d || []).forEach(function (p) { BYPAGE[p[1]] = p; }); if (hook) hook(d); };
  var peopleReady = null;
  function loadPeople() { return peopleReady || (peopleReady = TM.load(st() + '/people').then(function () { return PEOPLE || []; })); }

  // ---------- one player's data from their page
  var DATA = {};
  function loadPlayer(page) {
    if (DATA[page]) return DATA[page];
    return (DATA[page] = fetch(ROOT + page).then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); }).then(function (html) {
      var m = /<script type="application\/json" id="pd">([\s\S]*?)<\/script>/.exec(html);
      if (!m) throw new Error('no data');
      var D = JSON.parse(m[1]), base = new URL(ROOT + page, location.href);
      // the page's people links are relative to players/<area>/: make them work from here
      D.pp = D.pp.map(function (p) { return [p[0], p[1] ? pagePath(new URL(p[1], base)) : null]; });
      D._page = page;
      D._lefty = /<img class="lefty"/.test(html);  // the profile header carries the lefty hand (Shirin's list)
      var tb = document.createElement('tbody');
      tb.innerHTML = window.TMPV(D, ROOT).tb;
      D._tr = Array.prototype.slice.call(tb.rows);
      D._tr.forEach(prep);
      return D;
    }));
  }
  // the profile's own touches on each match row (assets/player.js): the line chip over the score, m/d dates with older
  // years under them and the level chip under the date / league, and the name stacks in their .cw boxes
  var YY = String(new Date().getFullYear() % 100);
  function prep(tr) {
    var ln = tr.querySelector('td.c-line .ln'), sc = tr.querySelector('td.c-sc');
    if (ln && sc) { var c = ln.cloneNode(true); c.classList.add('sc-ln'); var host = sc.querySelector('.scl') || sc; host.insertBefore(c, host.firstChild); }
    var td = tr.querySelector('td.c-date'), m = td && /^(\d+\/\d+)\/(\d\d)$/.exec(td.textContent.trim());
    var lv = tr.querySelector('td.c-lv .lv'), lt = lv ? lv.outerHTML.replace(/class="lv/, 'class="lv lvx') : '';
    if (m) td.innerHTML = '<span class="dt">' + m[1] + (m[2] === YY ? '' : '<span class="yy">20' + m[2] + '</span>') + (lt ? '<span class="dlv">' + lt + '</span>' : '') + '</span>';
    var lg = tr.querySelector('td.c-lg');
    if (lt && lg) lg.insertAdjacentHTML('beforeend', '<span class="dlv">' + lt + '</span>');
    tr.querySelectorAll('td.c-pt, td.c-op').forEach(function (c) { var w = document.createElement('div'); w.className = 'cw'; while (c.firstChild) w.appendChild(c.firstChild); c.appendChild(w); });
  }
  function pagePath(u) { var i = u.pathname.indexOf('/players/'); return i >= 0 ? u.pathname.slice(i + 1) : u.href; }

  // ---------- lines: each row of a player's Matches, with its opponents and whether it counts
  function games(r) {  // scores are stored winner first
    var a = 0, b = 0;
    String(r.s || '').split(/\s+/).forEach(function (x) { var p = x.split('-'); if (p.length === 2 && !isNaN(+p[0])) { a += +p[0]; b += +p[1]; } });
    return r.w ? [a, b] : [b, a];
  }
  function lines(D) {
    return D.R.map(function (r, i) {
      var tr = D._tr[i], wko = r.k && !r.nw;
      var opp = (r.o || []).map(function (s) { var p = D.pp[s[0]] || ['']; return p[1] || 'n:' + p[0]; });
      var part = (r.p || []).map(function (s) { var p = D.pp[s[0]] || ['']; return p[1] || 'n:' + p[0]; });
      var oppName = {};
      (r.o || []).forEach(function (s, k) { oppName[opp[k]] = (D.pp[s[0]] || [''])[0]; });
      return { r: r, tr: tr, opp: opp, part: part, oppName: oppName, played: !wko && !r.nw && !r.dq && tr.dataset.w !== '', rt: !!r.rt, w: !!r.w, g: games(r) };
    });
  }
  function tally(ls) {
    var w = 0, l = 0, gw = 0, gt = 0, rt = 0;
    ls.forEach(function (x) {
      if (!x.played) return;
      if (x.rt) { rt++; return; }
      if (x.w) w++; else l++;
      gw += x.g[0]; gt += x.g[0] + x.g[1];
    });
    return { w: w, l: l, n: w + l, gp: gt ? Math.round(100 * gw / gt) : null, rt: rt };
  }
  function pct(t) { return t.n ? t.w / t.n : null; }
  // green only when win % and game % agree, or win % ties and games decide (Shirin's pick A1, 2026-12-14)
  function edge(a, b) {
    var pa = pct(a), pb = pct(b);
    if (pa == null || pb == null) return '';
    var g = a.gp === b.gp || a.gp == null || b.gp == null ? '' : a.gp > b.gp ? 'a' : 'b';
    if (Math.abs(pa - pb) < 1e-9) return g;
    var r = pa > pb ? 'a' : 'b';
    return g === r ? r : '';
  }
  function wpct(t) { return t.n ? Math.round(100 * t.w / t.n) + '% wins' : '–'; }
  function wl(t) { return t.w + '–' + t.l + (t.rt ? '<sup class="st">*</sup>' : ''); }

  // ---------- filters: the profile's Year, Level, League, Line pills, over both players' lines
  var F = { y: '', lv: '', lg: '', ln: '' }, Q = '';
  var LAB = { y: ['Year', 'All years'], lv: ['Level', 'All levels'], lg: ['League', 'All leagues'], ln: ['Line', 'All lines'] };
  function lgKeys(tr) { var k = tr.dataset.lg.split(' ')[0]; return tr.dataset.x && k !== 'Mixed' ? [k, 'Mixed'] : [k]; }
  function pass(x, skip) {
    var d = x.tr.dataset;
    for (var k in F) {
      if (k === skip || !F[k]) continue;
      if (k === 'ln') { if (F.ln === 'S' || F.ln === 'D' ? d.ln.charAt(0) !== F.ln : d.ln !== F.ln) return false; }
      else if (k === 'lg') { if (lgKeys(x.tr).indexOf(F.lg) < 0) return false; }
      else if (d[k] !== F[k]) return false;
    }
    return true;
  }
  function pills(all, g) {
    var html = '';
    ['y', 'lv', 'lg', 'ln'].forEach(function (k) {
      var base = all.filter(function (x) { return pass(x, k); }), seen = {}, vals = [];
      base.forEach(function (x) { (k === 'lg' ? lgKeys(x.tr) : [x.tr.dataset[k]]).forEach(function (v) { if (v && !seen[v]) { seen[v] = 1; vals.push(v); } }); });
      if (k === 'lv') vals.sort(function (a, b) { return parseFloat(a) - parseFloat(b); });
      if (k === 'y') vals.sort().reverse();
      var items = vals.map(function (v) { return { v: v, label: k === 'lv' ? TM.lvChip(v, g) : k === 'ln' ? TM.lnChip(v) : esc(v) }; });
      if (k === 'ln') {
        var order = ['S1', 'S2', 'S3', 'D1', 'D2', 'D3', 'D4', 'D5'];
        items.sort(function (a, b) { return order.indexOf(a.v) - order.indexOf(b.v); });
        var pre = [];
        if (vals.some(function (v) { return v.charAt(0) === 'S'; })) pre.push({ v: 'S', label: 'Singles' });
        if (vals.some(function (v) { return v.charAt(0) === 'D'; })) pre.push({ v: 'D', label: 'Doubles' });
        items = pre.concat(pre.length && items.length ? [{ hr: 1 }] : [], items);
      }
      if (items.filter(function (i) { return !i.hr; }).length < 2 && !F[k]) return;
      var on = !!F[k], label = on ? (k === 'ln' ? ({ S: 'Singles', D: 'Doubles' }[F[k]] || F[k]) : F[k]) : LAB[k][0];
      var menu = '<span class="menu" hidden><button type="button" data-k="' + k + '" data-v=""' + (on ? '' : ' class="on"') + '><span>' + LAB[k][1] + '</span><span></span></button>' +
        items.map(function (it) { return it.hr ? '<hr>' : '<button type="button" data-k="' + k + '" data-v="' + esc(it.v) + '"' + (F[k] === it.v ? ' class="on"' : '') + '><span>' + it.label + '</span><span></span></button>'; }).join('') + '</span>';
      html += '<span class="pill' + (on ? ' on' : '') + '" data-menu="1" role="button" tabindex="0">' + esc(label) + ' ' + CHEV(on ? '#FFFFFF' : '#A84C1C') + menu + '</span>';
    });
    return html;
  }

  // ---------- page
  var S = hashGet(), A = null, B = null;
  function first(n) { return String(n || '').split(/\s+/)[0] || n; }
  function who(page) { var p = BYPAGE[page]; return p ? p[0] : ''; }
  function ntrpTag(page) {
    var p = BYPAGE[page]; if (!p || !p[2]) return '';
    var ink = TM.ratingInk ? TM.ratingInk(p[2], p[4] === 'M' ? 'M' : 'W') : null;
    return ' <span class="nt"' + (ink ? ' style="color:' + ink + '"' : '') + '>' + esc(p[2]) + '</span>';
  }
  // the ratings after the level, unlabeled (Shirin, 2026-12-24): one player's own ratings; a pair shows doubles, or mxQ
  // when both pairs are mixed (nothing with no mixed on record)
  function ratings(page, pair, mixedPairs) {
    var p = BYPAGE[page]; if (!p) return [];
    if (!pair) return TM.ratingVals(p);
    var v = mixedPairs ? (p[6] != null ? p[6] : p[13]) : p[5];
    return v == null ? [] : ['<span class="' + (mixedPairs ? 'q-x' : p[4] === 'M' ? 'q-m' : 'q-w') + '"><span class="mq-v mq">' + v.toFixed(2) + '</span></span>'];
  }
  // an opponent's ratings in the site's colors, for the kinds of matches listed against them: singles washed, doubles
  // plain, and mxQ when a mixed line is there (Shirin, 2026-12-28). With mxQ, only the better of singles and doubles.
  function oppLabel(key, name, ls) {
    var p = BYPAGE[key]; if (!p) return '<div class="n">' + esc(name) + '</div>';
    var q = p[4] === 'M' ? 'q-m' : 'q-w', out = [ntrpTag(key).trim()];
    function v(x, c, wash) { return '<span class="' + c + '"><span class="mq-v mq' + (wash ? ' rs' : '') + '">' + x.toFixed(2) + '</span></span>'; }
    var sg = ls.some(function (x) { return /^S/.test(x.tr.dataset.ln); }), mx = ls.some(function (x) { return x.r.x; });
    var db = ls.some(function (x) { return /^D/.test(x.tr.dataset.ln) && !x.r.x; });
    var s = sg && p[12] != null && p[11] >= 3 ? p[12] : null, m = mx ? (p[6] != null ? p[6] : p[13]) : null;
    var d = p[5] != null && (db || s == null) ? p[5] : null;
    if (m != null && s != null && d != null) { if (s > d) d = null; else s = null; }
    if (s != null) out.push(v(s, q, 1));
    if (d != null) out.push(v(d, q));
    if (m != null) out.push(v(m, 'q-x'));
    return '<div class="n">' + esc(p[0]) + '</div><span class="oq">' + out.filter(Boolean).join(' · ') + '</span>';
  }
  function searchBox(k) {
    var page = S[k], nm = page ? who(page) || page.split('/').pop().replace(/\.html$/, '').replace(/-/g, ' ') : '';
    return '<div class="mu-sb" data-k="' + k + '">' + MAG + '<input type="search" placeholder="' + (k.length > 1 ? 'Partner' : 'Player') + '" autocomplete="off" value="' + esc(nm) + '">' +
      (page ? '<button type="button" class="mu-x" aria-label="Clear">×</button>' : '') + '<div class="tm-sugg" hidden></div></div>';
  }
  // one search per side on one line; "Add partners" adds a partner search under each, so each side's two searches
  // stack together with one "vs" between the sides (Shirin's round 4, 2026-12-19)
  function shell(body) {
    var pick = PART ? '<div class="mu-pick mu-dbl"><div class="mu-col">' + searchBox('a') + searchBox('a2') + '</div><span class="mu-vs">vs</span><div class="mu-col">' + searchBox('b') + searchBox('b2') + '</div><button type="button" class="mu-minus" aria-label="Remove partners"></button></div>'
      : '<div class="mu-pick">' + searchBox('a') + '<span class="mu-vs">vs</span>' + searchBox('b') + '</div>';
    var tog = PART ? '' : '<button type="button" class="mu-addp"><span class="mu-plus">+</span>Add partners</button>';
    main.innerHTML = '<section class="sec col mu">' + TM.muHead('p') + pick + tog + '</section>' + (body || '');
    (PART ? KEYS : ['a', 'b']).forEach(wireBox);
  }
  // who can't be picked in a box: for pairs, only her own partner, and whoever would make both sides the same pair, so
  // one player can be on both sides (how I play with you vs with her; Shirin, 2026-12-22); for two players, the other one
  function takenFor(k) {
    var t = {}, mate = { a: 'a2', a2: 'a', b: 'b2', b2: 'b' }[k], them = k.charAt(0) === 'a' ? ['b', 'b2'] : ['a', 'a2'];
    if (!PART) { t[S[k === 'a' ? 'b' : 'a']] = 1; return t; }
    if (S[mate]) t[S[mate]] = 1;
    if (S[mate] && S[mate] === S[them[0]]) t[S[them[1]]] = 1;
    if (S[mate] && S[mate] === S[them[1]]) t[S[them[0]]] = 1;
    return t;
  }
  function wireBox(k) {
    var box = main.querySelector('.mu-sb[data-k="' + k + '"]'), inp = box.querySelector('input'), sug = box.querySelector('.tm-sugg'), x = box.querySelector('.mu-x'), sel = -1;
    if (x) x.addEventListener('click', function () { delete S[k]; hashSet(S); draw(); });
    // a picked name that doesn't fit shows as initial + last name; the full name comes back while editing (Shirin's names rule)
    var full = inp.value;
    if (S[k] && full && inp.scrollWidth > inp.clientWidth) { var w = full.split(' '); if (w.length > 1) inp.value = w[0].charAt(0) + '. ' + w.slice(1).join(' '); }
    inp.addEventListener('focus', function () { loadPeople(); if (S[k]) { inp.value = full; inp.select(); } });
    inp.addEventListener('input', function () {
      var q = TM.fold ? TM.fold(inp.value.trim()) : inp.value.trim().toLowerCase();
      if (q.length < 2) { sug.hidden = true; return; }
      loadPeople().then(function (P) {
        var words = q.split(/\s+/), taken = takenFor(k), ranked = [];
        P.forEach(function (p) {
          if (!p[1] || taken[p[1]]) return;
          var n = TM.fold ? TM.fold(p[0]) : String(p[0]).toLowerCase();
          if (!words.every(function (w) { return n.indexOf(w) >= 0; })) return;
          var parts = n.split(/[\s\-]+/), lv = parseFloat(p[2]);
          var r = n === q ? 0 : n.indexOf(q) === 0 ? 1 : words.every(function (w) { return parts.some(function (z) { return z.indexOf(w) === 0; }); }) ? 2 : 3;
          ranked.push([r, p[1].indexOf('players/' + st() + '/') === 0 ? 0 : 1, isNaN(lv) ? -1 : lv, n, p]);
        });
        ranked.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1] || b[2] - a[2] || (a[3] < b[3] ? -1 : 1); });
        sug.innerHTML = ranked.slice(0, 8).map(function (z) {
          var p = z[4], ink = TM.ratingInk ? TM.ratingInk(p[2], p[4] === 'M' ? 'M' : 'W') : null;
          return '<a class="sp" href="#" data-page="' + esc(p[1]) + '"><span class="spn"><span class="spt">' + esc(p[0]) + '</span>' + (p[2] ? '<span class="spr"' + (ink ? ' style="color:' + ink + '"' : '') + '>' + esc(p[2]) + '</span>' : '') + '</span>' + (p[3] ? '<span class="k">' + esc(p[3]) + '</span>' : '') + '</a>';
        }).join('') || '<span class="mut" style="padding:6px 10px;display:block">No matches</span>';
        sug.hidden = false; sel = -1;
      });
    });
    sug.addEventListener('click', function (e) {
      var a = e.target.closest('a[data-page]'); if (!a) return;
      e.preventDefault(); S[k] = a.getAttribute('data-page'); hashSet(S); draw();
    });
    inp.addEventListener('keydown', function (e) {
      var as = sug.querySelectorAll('a'); if (!as.length) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + as.length) % as.length; as.forEach(function (a, i) { a.classList.toggle('sel', i === sel); }); }
      if (e.key === 'Enter') { e.preventDefault(); as[Math.max(0, sel)].click(); }
      if (e.key === 'Escape') sug.hidden = true;
    });
    document.addEventListener('click', function (e) { if (!box.contains(e.target)) sug.hidden = true; });
  }

  var OPEN = {}, TAB = '', PART = !!(S.a2 || S.b2), A2 = null, B2 = null;  // TAB: which section tab is showing when the pair has more than one section
  function draw() {
    TAB = '';  // new players: the default tab is picked again
    loadPeople().then(function () {
      if (!S.a || !S.b || (PART && (!S.a2 || !S.b2))) { shell('<section class="sec last"><p class="mut mu-empty">' + (PART ? 'Pick two pairs to compare the matches each pair played together against the same opponents.' : 'Pick two players to compare their matches against the same opponents.') + '</p></section>'); return; }
      shell('<section class="sec last"><div class="loading">Loading…</div></section>');
      Promise.all([loadPlayer(S.a), loadPlayer(S.b)].concat(PART ? [loadPlayer(S.a2), loadPlayer(S.b2)] : [])).then(function (d) {
        A = d[0]; B = d[1]; A2 = d[2] || null; B2 = d[3] || null;
        A._ls = A._ls || lines(A); B._ls = B._ls || lines(B);
        render();
      }).catch(function (e) {
        if (window.console) console.error(e);
        shell('<section class="sec last"><p class="mut mu-empty">Couldn’t load these players’ matches.</p></section>');
      });
    });
  }
  // a pair's record in the last year they played, linking to the doubles explorer opened on their matches. It counts
  // what the explorer counts (defaults and retired lines too), so the number is the same on both pages.
  function duo(page, mate, P, Q2) {
    function withMate(D, pg) { return D.R.filter(function (r) { return r.u && r.pt && r.pt !== 'S' && !r.nw && !r.dq && (r.p || []).some(function (s) { return (D.pp[s[0]] || [])[1] === pg; }); }); }
    var ls = withMate(P, mate), back = withMate(Q2, page)[0]; if (!ls.length) return '';
    var y = Math.max.apply(null, ls.map(function (r) { return +r.u[1]; })), n = {}, area = '';
    ls = ls.filter(function (r) { return +r.u[1] === y; });
    ls.forEach(function (r) { n[r.u[0]] = (n[r.u[0]] || 0) + 1; if (!area || n[r.u[0]] > n[area]) area = r.u[0]; });
    ls = ls.filter(function (r) { return r.u[0] === area; });
    var w = ls.filter(function (r) { return r.w; }).length, txt = '<span class="n">' + w + '–' + (ls.length - w) + '</span> in ' + y;
    if (!back || /^x:/.test(back.pt) || /^x:/.test(ls[0].pt)) return '<span class="mu-duo">' + txt + '</span>';
    return '<a class="mu-duo" href="' + esc(ROOT + 'explorer.html?st=' + area + '#' + new URLSearchParams({ y: y, v: 'db', 'with': back.pt, pair: ls[0].pt })) + '">' + txt + '</a>';
  }
  function render() {
    var dbl = !!(PART && A2 && B2);
    var fa = first(A.nm) + (dbl ? ' & ' + first(A2.nm) : ''), fb = first(B.nm) + (dbl ? ' & ' + first(B2.nm) : ''), g = A.g || 'W';
    // doubles: only the lines each pair played together (Shirin's D1, 2026-12-19)
    var la = dbl ? A._ls.filter(function (x) { return x.part.indexOf(S.a2) >= 0; }) : A._ls;
    var lb = dbl ? B._ls.filter(function (x) { return x.part.indexOf(S.b2) >= 0; }) : B._ls;
    // head to head and as partners: the left player's lines with the right player across the net or beside her;
    // for pairs, head to head is the two pairs against each other, and there's no "as partners"
    var h2h = la.filter(function (x) { return x.opp.indexOf(S.b) >= 0 && (!dbl || x.opp.indexOf(S.b2) >= 0); });
    var mates = dbl ? [] : la.filter(function (x) { return x.part.indexOf(S.b) >= 0; });
    // same opponents, under the pills
    var fla = la.filter(function (x) { return x.played && pass(x); }), flb = lb.filter(function (x) { return x.played && pass(x); });
    function byOpp(ls, skip) {
      var o = {};
      ls.forEach(function (x) { x.opp.forEach(function (k) { if (skip.indexOf(k) >= 0) return; (o[k] = o[k] || { ls: [], name: x.oppName[k] }).ls.push(x); }); });
      return o;
    }
    var oa = byOpp(fla, [S.b, dbl && S.b2]), ob = byOpp(flb, [S.a, dbl && S.a2]);
    var keys = Object.keys(oa).filter(function (k) { return ob[k]; });
    var C = keys.map(function (k) {
      var ta = tally(oa[k].ls), tb = tally(ob[k].ls);
      return { k: k, name: (BYPAGE[k] || [oa[k].name])[0], a: ta, b: tb, la: oa[k].ls, lb: ob[k].ls, e: edge(ta, tb), n: oa[k].ls.length + ob[k].ls.length };
    });
    C.sort(function (x, y) { return y.n - x.n || (x.name < y.name ? -1 : 1); });
    var CQ = Q ? C.filter(function (c) { return (TM.fold ? TM.fold(c.name) : c.name.toLowerCase()).indexOf(Q) >= 0; }) : C;
    // the summary: each player's lines against any of these opponents, a line once even against two of them
    function sumOf(ls, opps) { var u = ls.filter(function (x) { return x.opp.some(function (k) { return opps[k]; }); }); return tally(u); }
    var set = {}; keys.forEach(function (k) { set[k] = 1; });
    var sa = sumOf(fla, set), sb = sumOf(flb, set);
    var anyRt = sa.rt || sb.rt || C.some(function (c) { return c.a.rt || c.b.rt; });
    // head to head is everyone's own page, not the left player's: each person picked goes by first name, or initial +
    // last name when two share one (Shirin, 2026-12-22). Bold only sets them apart from others on the line, so a
    // pair against a pair needs none.
    var picked = [[S.a, A], [S.b, B]].concat(dbl ? [[S.a2, A2], [S.b2, B2]] : []).map(function (x) { return { k: x[0], f: first(x[1].nm) }; });
    function short(p) { return picked.filter(function (q) { return q.f === p.f && q.k !== p.k; }).length ? '' : p.f; }
    function ownNames(t) {
      t.querySelectorAll('.pn a[href]').forEach(function (a) {
        var p = picked.filter(function (q) { return a.href.slice(-q.k.length) === q.k; })[0]; if (!p) return;
        if (!dbl) a.classList.add('mu-me');
        if (short(p)) a.querySelectorAll('.fn, .sn').forEach(function (n) { n.textContent = short(p); });
      });
      var me = t.querySelector('.pn.me .mel');
      if (me && !short(picked[0])) me.textContent = A.nm.charAt(0) + '. ' + A.nm.split(' ').slice(-1)[0];
      if (me && dbl) me.classList.add('mu-pl');
    }
    function tbl(ls, own) {
      var rows = ls.slice().sort(function (x, y) { return dkey(y.r.d) - dkey(x.r.d); });
      var phone = window.matchMedia && window.matchMedia('(max-width: 760px)').matches;
      // round the first and last row of each playoff run, as the profile does
      var html = rows.map(function (x, i) {
        var t = x.tr.cloneNode(true), po = t.classList.contains('post');
        if (own || x.both) ownNames(t);
        t.classList.toggle('pf', po && !(rows[i - 1] && rows[i - 1].tr.classList.contains('post')));
        t.classList.toggle('po-l', po && !(rows[i + 1] && rows[i + 1].tr.classList.contains('post')));
        return t.outerHTML;
      }).join('');
      return '<div class="scroll-x"><table class="pm mu-pm' + (phone ? ' no-c-lg' : '') + '">' + (own === 'hh' ? THEAD.replace('>Partner<', '><').replace('>Opponents<', '><') : THEAD) + '<tbody>' + html + '</tbody></table></div>';
    }
    // two mixed pairs (a man and a woman on each side) are played on mxQ, so that's the rating they show (Shirin, 2026-12-23)
    var ppl = [[S.a].concat(dbl ? [S.a2] : []), [S.b].concat(dbl ? [S.b2] : [])].map(function (s) { return s.map(function (k) { return BYPAGE[k]; }); });
    var all = ppl[0].concat(ppl[1]);
    var mixedPairs = dbl && all.every(function (p) { return p && (p[4] === 'M' || p[4] === 'F'); }) && ppl.every(function (s) { return s[0][4] !== s[1][4]; });
    function side(page, P) {
      return '<div class="nb"><div class="nm"><a href="' + esc(ROOT + page) + '">' + esc(P.nm) +
        (P._lefty ? '<img class="lefty" src="' + esc(ROOT) + 'assets/lefty.png" alt="Lefty" width="10" height="14">' : '') + '</a> <span class="nq">' +
        [ntrpTag(page).trim()].concat(ratings(page, dbl, mixedPairs)).filter(Boolean).join(' · ') + '</span></div></div>';
    }
    // the chance to win, the small arrow toward the favorite and its % (Shirin, 2026-12-19): shIQ's singles curve for
    // two players, doubles for two pairs; only when everyone has a shIQ and the same gender (mixed has its own model)
    var ch = '';
    // two mixed pairs: mxQ's own model (Shirin, 2026-12-21)
    function mxv(p) { var lv = parseFloat(p[2]), mx = p[8] != null ? p[8] : p[7] != null ? p[7] : isNaN(lv) ? null : lv - 0.25; return [mx, p[9] || 0, isNaN(lv) ? null : lv, p[4]]; }
    var cp = null;
    if (mixedPairs && TM.mixedChance && all.every(function (p) { return mxv(p)[0] != null; })) cp = Math.round(100 * TM.mixedChance(ppl[0].map(mxv), ppl[1].map(mxv)));
    else if (TM.lineChance && all.every(function (p) { return p && p[7] != null && p[4] && p[4] === all[0][4]; })) {
      // no partners picked: doubles as if both had the same one, who fills the other half of each pair's average
      var eng = function (s) { return s.map(function (p) { return p[7]; }).concat(dbl ? [] : [0]); };
      cp = Math.round(100 * TM.lineChance(eng(ppl[0]), eng(ppl[1])));
    }
    if (cp != null) {
      // E1 (Shirin's pick, 2026-12-23): one slim strip per edge, its label in the middle and the favorite's side green.
      // Two players get singles and doubles apart, since a strong doubles player can be a weak singles one; pairs get
      // doubles only. Under each % are its fair betting odds and the spread in games, which say these are odds, so the
      // label is just Singles or Doubles (S4, Shirin's pick, 2026-12-29).
      var strip = function (label, pc, notes) {
        var h = function (v, i) {
          var sp = spread(v, label === 'Singles');
          return '<div class="h' + (v > 50 ? ' win' : '') + '"><div>' + v + '%</div><div class="bo"><span>' + fairOdds(v) + '</span>' + (sp ? '<span>' + sp + ' <small>games</small></span>' : '') + '</div>' +
            (notes && notes[i] ? '<div class="nt">' + notes[i] + '</div>' : '') + '</div>';
        };
        return '<div class="ed">' + h(pc, 0) + h(100 - pc, 1) + '<span class="l">' + label + '</span></div>';
      };
      var sg = '';
      if (!dbl && all.every(function (p) { return p[11] != null; })) {
        // people.js [10] singles strength, already lowered for players who hardly play it; [11] singles matches played.
        // The odds always show; a player with none on record gets a note under
        // their own % (N2, Shirin's pick, 2026-12-23)
        var notes = all.map(function (p) { return p[11] ? '' : 'No singles record'; });
        if (all.every(function (p) { return p[10] != null; })) sg = strip('Singles', Math.round(100 * TM.lineChance([ppl[0][0][10]], [ppl[1][0][10]])), notes);
      }
      ch = '<div class="mu-ch">' + sg + strip(mixedPairs ? 'Mixed' : 'Doubles', cp) + '</div>';
    }
    // R1 scoreboard (Shirin's pick, 2026-12-17): names + ratings above; the records sit in one raised band with a vs
    // medallion, and the same-opponents count runs along the band's bottom, since it only describes the records.
    // The higher win % half is green; a tie stays neutral.
    var ra = sa.n ? sa.w / sa.n : -1, rb = sb.n ? sb.w / sb.n : -1;
    function half(t, win) { return '<div class="h' + (win ? ' win' : '') + '"><div class="big">' + wl(t) + '</div><div class="mwp">' + wpct(t) + '</div></div>'; }
    // each pair on its own soft card, with the pair's record along its bottom (Shirin's pick D1, 2026-12-23)
    var da = dbl ? duo(S.a, S.a2, A, A2) : '', db = dbl ? duo(S.b, S.b2, B, B2) : '', none = '<span class="mu-duo">No record</span>';
    var nms = dbl ? '<div class="mu-ss">' + side(S.a, A) + side(S.a2, A2) + (da || (db && none)) + '</div><div class="mu-ss">' + side(S.b, B) + side(S.b2, B2) + (db || (da && none)) + '</div>' : side(S.a, A) + side(S.b, B);
    var summary = '<div class="card mu-card"><div class="mu-sum"><div class="mu-nms' + (dbl ? ' dbl' : '') + '">' + nms + '</div>' + ch +
      '<div class="mu-sb2">' + half(sa, ra > rb) + half(sb, rb > ra) + '<div class="med">vs</div>' +
      '<div class="cn">' + keys.length + ' same opponent' + (keys.length === 1 ? '' : 's') + '</div></div></div></div>';
    function secHead(t, rec) { return '<div class="mtop mu-sec"><div class="mtt"><h2>' + t + '</h2><span class="mrec">' + esc(rec) + '</span></div></div>'; }
    // the record in the order the sides are shown above, left side first, so it needs no names (Shirin, 2026-12-22)
    var hw = tally(h2h), hrec = hw.w + '–' + hw.l;
    var mw = tally(mates), mrec = mw.w + '–' + mw.l;
    // more than one section -> tabs under the summary, like league and team pages (Shirin's pick A, 2026-12-15)
    var tabs = [['so', 'Same opponents', String(C.length)]];
    if (h2h.length) tabs.push(['hh', 'Head to head', hrec]);
    if (mates.length) tabs.push(['ap', 'As partners', mrec]);
    var tabbed = tabs.length > 1;
    // until a tab is tapped, open on Same opponents, or on Head to head when there are no same opponents (Shirin, 2026-12-22)
    if (!TAB) TAB = !C.length && h2h.length ? 'hh' : 'so';
    if (!tabbed || !tabs.some(function (t) { return t[0] === TAB; })) TAB = 'so';
    var tabBar = tabbed ? '<div class="mu-tabs"><span class="tabs ptabs" role="tablist">' + tabs.map(function (t) {
      return '<button role="tab" data-mtab="' + t[0] + '" aria-selected="' + (t[0] === TAB) + '"' + (t[0] === TAB ? ' class="on"' : '') + '>' + t[1] + ' <span class="mu-tc">' + esc(t[2]) + '</span></button>';
    }).join('') + '</span></div>' : '';
    var h2hCard = h2h.length ? (tabbed ? '' : secHead('Head to head', hrec)) + '<div class="card mu-card">' + tbl(h2h, 'hh') + '</div>' : '';
    var mateCard = mates.length ? (tabbed ? '' : secHead('As partners', mrec)) + '<div class="card mu-card">' + tbl(mates, 'ap') + '</div>' : '';
    var rows = '<div class="hd nmh">' + esc(fa) + '</div><div class="hd">Opponent</div><div class="hd nmh">' + esc(fb) + '</div>';
    CQ.forEach(function (c) {
      function cell(t, side) { return '<div class="s' + (c.e === side ? ' bt' : '') + '">' + wl(t) + '<small>' + (t.n ? t.gp + '% games' : '–') + '</small></div>'; }
      rows += '<div class="mu-row' + (OPEN[c.k] ? ' open' : '') + '" data-k="' + esc(c.k) + '">' + cell(c.a, 'a') + '<div class="o">' + oppLabel(c.k, c.name, c.la.concat(c.lb)) + '</div>' + cell(c.b, 'b') + '</div>';
      // a line the two played together is in both lists: show it once, from the left player's side, with the right
      // player's name bold beside hers so it reads as a shared match (Shirin, 2026-12-15)
      if (OPEN[c.k]) rows += '<div class="full"><div class="ex">' + tbl(c.la.map(function (x) {
        return !dbl && x.part.indexOf(S.b) >= 0 ? { r: x.r, tr: x.tr, both: true } : x;
      }).concat(c.lb.filter(function (x) { return dbl || x.part.indexOf(S.a) < 0; }))) + '</div></div>';
    });
    var list = C.length ? '<div class="card mu-card"><div class="mi">' + rows + '</div>' + (CQ.length ? '' : '<p class="mut">No opponent matches the filter.</p>') + (anyRt ? '<div class="foot">* Not counting lines where a side retired.</div>' : '') + '</div>'
      : '<div class="card mu-card"><p class="mut">' + esc(fa) + ' and ' + esc(fb) + ' have no opponents in common' + (F.y || F.lv || F.lg || F.ln ? ' with these filters' : '') + '.</p></div>';
    var same = '<div class="mtop">' + (tabbed ? '' : '<div class="mtt"><h2>Same opponents</h2><span class="mrec">' + C.length + '</span></div>') +
      '<div class="mfil mu-fil"><nav class="chips" id="pf">' + pills(la.concat(lb).filter(function (x) { return x.played; }), g) + '</nav>' +
      '<span class="qwrap">' + MAG + '<input type="search" id="mq" placeholder="Filter" aria-label="Filter opponents" autocomplete="off" value="' + esc(Q) + '"><button type="button" id="mqx" class="qx" aria-label="Clear search"' + (Q ? '' : ' hidden') + '>×</button></span></div></div>';
    var y = window.scrollY, foc = document.activeElement && document.activeElement.id === 'mq', pos = foc ? document.activeElement.selectionStart : 0;
    shell('<section class="sec last mu">' + summary + (tabbed ? tabBar + (TAB === 'hh' ? h2hCard : TAB === 'ap' ? mateCard : same + list) : h2hCard + mateCard + same + list) + '</section>');
    window.scrollTo(0, y);
    if (foc) { var q = document.getElementById('mq'); q.focus(); try { q.setSelectionRange(pos, pos); } catch (e) {} }
    if (TM.fitPins) TM.fitPins();
    fitScore(); fitNames(); TM.teamLines();
  }
  // a win chance as fair betting odds: the favorite's minus is what you'd bet to win 100, the underdog's plus what 100
  // would win, the same number since no sportsbook takes a cut. To the nearest 5, and 100 from 1,000 up.
  function fairOdds(pc) {
    if (pc === 50) return 'Even';
    var hi = Math.max(pc, 100 - pc), n = 100 * hi / (100 - hi), step = n < 1000 ? 5 : 100;
    return (pc > 50 ? '−' : '+') + (Math.round(n / step) * step).toLocaleString('en-US');
  }
  // the spread in games: what the favorite wins by about half the time, in half games so nobody lands on it. From the
  // scores of 219,000 lines played in 2026 (a match tiebreak counts as one game): the favorite's win % where each next
  // half-game step starts, .5 games first. Mixed follows doubles.
  var SPREAD = { s: [51, 55, 59, 62, 66, 71, 78, 84, 89, 93, 96], d: [51, 56, 60, 65, 70, 76, 83, 89, 93, 97] };
  function spread(pc, singles) {
    var hi = Math.max(pc, 100 - pc), n = SPREAD[singles ? 's' : 'd'].filter(function (x) { return hi >= x; }).length;
    return n ? (pc > 50 ? '−' : '+') + (n - 0.5).toFixed(1) : '';
  }
  // a summary name that would wrap shows as initial + last name, so both sides stay level (Shirin's names rule)
  function fitNames() {
    // one name and its ratings don't fit on a line: everyone's ratings go under the names, so the sides stay level
    var box = main.querySelector('.mu-nms'); if (!box) return;
    box.classList.remove('und');
    var nmsAll = Array.prototype.slice.call(box.querySelectorAll('.nm'));
    nmsAll.forEach(function (nm) { var a = nm.querySelector('a'); if (a && a.getAttribute('data-n')) a.firstChild.nodeValue = a.getAttribute('data-n'); });
    if (nmsAll.some(function (nm) { return nm.getBoundingClientRect().height > parseFloat(getComputedStyle(nm).fontSize) * 1.9; })) box.classList.add('und');
    main.querySelectorAll('.mu-nms .nm').forEach(function (nm) {
      var a = nm.querySelector('a'), t = a && a.firstChild; if (!t || t.nodeType !== 3) return;
      var full = a.getAttribute('data-n') || t.nodeValue, w = full.split(' ');
      a.setAttribute('data-n', full); t.nodeValue = full;
      var q = nm.querySelector('.nq'), under = q && getComputedStyle(q).display === 'block';
      var wraps = (under ? a : nm).getBoundingClientRect().height > parseFloat(getComputedStyle(nm).fontSize) * 1.9;
      if (wraps && w.length > 1) t.nodeValue = w[0].charAt(0) + '. ' + w[w.length - 1];
    });
  }
  // phones: the Score column is as wide as its widest result (a set, a chip, a chance tag), so nothing spills into
  // Opponents, as on player pages (Shirin, 2026-12-22)
  function fitScore() {
    var phone = window.matchMedia && window.matchMedia('(max-width: 760px)').matches;
    main.querySelectorAll('table.mu-pm').forEach(function (t) {
      var th = t.querySelector('th.c-sc'); if (!th) return;
      th.style.width = '';
      if (!phone || !th.offsetParent) return;
      var w = 0, rg = document.createRange();
      t.querySelectorAll('td.c-sc .set, td.c-sc .sc-ln, td.c-sc .wf, td.c-sc .dfm').forEach(function (el) { rg.selectNodeContents(el); w = Math.max(w, rg.getBoundingClientRect().width); });
      var cs = getComputedStyle(th), need = Math.ceil(w + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight) + 2);
      if (need > th.getBoundingClientRect().width) th.style.width = need + 'px';
    });
  }
  window.addEventListener('resize', function () { clearTimeout(fitScore.t); fitScore.t = setTimeout(function () { fitScore(); fitNames(); TM.teamLines(); }, 120); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { fitNames(); TM.teamLines(); });
  function dkey(d) { var m = /(\d+)\/(\d+)\/(\d+)/.exec(d || ''); return m ? +m[3] * 10000 + +m[1] * 100 + +m[2] : 0; }

  main.addEventListener('click', function (e) {
    if (e.target.closest('.mu-addp, .mu-minus')) {
      PART = !PART;
      if (!PART) { delete S.a2; delete S.b2; if (S.b === S.a) delete S.b; hashSet(S); }  // one player on both sides can't face herself
      OPEN = {}; draw(); return;
    }
    var b = e.target.closest('#pf button[data-k]');
    if (b) { e.stopPropagation(); F[b.dataset.k] = b.dataset.v; if (TM.closePopups) TM.closePopups(); render(); return; }
    if (e.target.closest('#mqx')) { Q = ''; render(); return; }
    var tb = e.target.closest('button[data-mtab]');
    if (tb) { TAB = tb.getAttribute('data-mtab'); render(); return; }
    var r = e.target.closest('.mu-row');
    if (r && !e.target.closest('a')) { var k = r.getAttribute('data-k'); OPEN[k] = !OPEN[k]; render(); }
  });
  main.addEventListener('input', function (e) {
    if (e.target.id !== 'mq') return;
    Q = TM.fold ? TM.fold(e.target.value.trim()) : e.target.value.trim().toLowerCase();
    render();
  });
  window.addEventListener('hashchange', function () {
    var h = hashGet();
    if (KEYS.some(function (k) { return h[k] !== S[k]; })) { S = h; PART = !!(S.a2 || S.b2); TAB = ''; OPEN = {}; draw(); window.scrollTo(0, 0); }
  });
  draw();
})();
