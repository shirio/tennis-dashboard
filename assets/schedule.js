/* Tennis Menace: league calendar (schedule.html) and the Home "schedule" card.
   Data: sitedata/<st>/schedule.js -> TM.schedule({state, years: {2027: {leagues: [...]}}}), built by
   engine/schedule.py from the state's published schedule (Shirin, 2026-12-07). Needs site.js first. */
(function () {
  'use strict';
  var TM = window.TM = window.TM || {};
  var SCH = TM.SCH;  // filled by site.js's TM.schedule; league pages read it too
  var ROOT = document.documentElement.getAttribute('data-root') || '';
  var SEAS = ['winter', 'spring', 'summer', 'fall'];
  var DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  var DAYL = { Mon: 'Monday', Tue: 'Tuesday', Wed: 'Wednesday', Thu: 'Thursday', Fri: 'Friday', Sat: 'Saturday', Sun: 'Sunday' };
  var MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  var DIVN = { W: 'Women', M: 'Men', X: 'Mixed' };
  function esc(s) { return TM.esc ? TM.esc(s) : String(s == null ? '' : s); }
  function cap(s) { return s ? s[0].toUpperCase() + s.slice(1) : ''; }
  function st() { return (new URLSearchParams(location.search).get('st') || document.documentElement.getAttribute('data-st') || (function () { try { return localStorage.getItem('tmState'); } catch (e) { return null; } })() || 'nv').toLowerCase(); }

  // ---------- dates (m/d/yyyy in sitedata)
  function pd(s) { var m = /(\d+)\/(\d+)\/(\d+)/.exec(s || ''); return m ? new Date(+m[3], +m[1] - 1, +m[2]) : null; }
  function today() { var q = new URLSearchParams(location.search).get('today'), t = q ? pd(q) : null; if (t) return t; var n = new Date(); return new Date(n.getFullYear(), n.getMonth(), n.getDate()); }  // ?today=m/d/yyyy previews another day
  function md(d) { return (d.getMonth() + 1) + '/' + d.getDate(); }
  function dow(d) { return DAYS[(d.getDay() + 6) % 7]; }
  var DAY = 864e5;

  // ---------- names (league naming rule: 18+, 40+, Weekday, Tri-Level; never "NTA")
  function divs(lg) { var o = {}; lg.flights.forEach(function (f) { o[f.div] = 1; }); return o; }
  function isMixed(lg) { var d = divs(lg); return d.X && !d.W && !d.M; }
  function lgName(lg, opt) {
    opt = opt || {};
    var x = isMixed(lg), t = lg.tag, n;
    if (x) n = t === '18+' ? 'Mixed' : t === 'Tri-Level' ? 'Mixed Tri' : 'Mixed ' + t;  // 18+ Mixed never gets a season word (Shirin, 2026-12-03)
    else n = t;
    if (lg.sub) n = lg.sub + ' ' + n;  // same-season leagues apart: "Fall Indoor 18+", "Spring 2.5 18+"
    if (opt.season === false || (x && t === '18+' && !lg.sub)) return n;
    return cap(lg.season) + ' ' + n;
  }
  function tnName(lg) {  // phones: "Summer Tri" where "Summer Tri-Level" won't fit
    var n = lgName(lg);
    if (n === 'Mixed') {  // two 18+ Mixed rows (spring .0 levels, summer .5): the level range tells them apart, no season word
      var ls = lg.flights.map(function (f) { return parseFloat(f.level); }).sort(function (a, b) { return a - b; });
      // colored rating numbers (math font), so the levels don't read as dates (Shirin, 2026-12-08: numbers, not pills)
      return 'Mixed <span class="sc-xr">' + ls[0].toFixed(1) + (ls[ls.length - 1] > ls[0] ? '–' + ls[ls.length - 1].toFixed(1) : '') + '</span>';
    }
    return /Tri-Level$/.test(n) ? '<span class="mf">' + esc(n) + '</span><span class="ms">' + esc(n.replace(/-Level$/, '')) + '</span>' : esc(n);
  }
  function chip(f) { return TM.triChips && f.level.indexOf('/') > 0 ? triChip(f) : (TM.lvChip ? TM.lvChip(f.level, f.div) : esc(f.level)); }
  function triChip(f) { return TM.triChips(f.level, f.div); }
  function mins(t) { var m = /(\d+)(?::(\d+))?\s*(AM|PM)/i.exec(t || ''); if (!m) return 9999; return (+m[1] % 12 + (/p/i.test(m[3]) ? 12 : 0)) * 60 + (+m[2] || 0); }
  function tfmt(t) { return String(t || '').replace(/\s*(AM|PM)\b/gi, function (m) { return m.trim().toLowerCase(); }); }  // 12pm, 10am (Shirin, 2026-12-08)
  function sortFl(a, b) { return 'WMX'.indexOf(a.div) - 'WMX'.indexOf(b.div) || parseFloat(a.level) - parseFloat(b.level); }

  // ---------- filters (?season= &div= &tag= &level=), same pills as Leagues: Year, Season, Gender, League, Level
  function filt() { var q = new URLSearchParams(location.search), f = {}; ['area', 'season', 'div', 'tag', 'level'].forEach(function (k) { if (q.get(k)) f[k] = q.get(k); }); return f; }
  // Colorado runs five areas with their own dates and days (Shirin, 2026-12-09: Area picker): always one area,
  // the one picked last on this device, else the first listed
  function areas(Y) { var a = []; Y.leagues.forEach(function (lg) { if (lg.area && a.indexOf(lg.area) < 0) a.push(lg.area); }); return a; }
  function pickArea(Y, want, code) {
    var a = areas(Y), k = 'tmArea_' + (code || st()), saved = null;
    if (!a.length) return null;
    try { saved = localStorage.getItem(k); } catch (e) {}
    var v = a.indexOf(want) >= 0 ? want : a.indexOf(saved) >= 0 ? saved : a[0];
    try { localStorage.setItem(k, v); } catch (e) {}
    return v;
  }
  function flightOk(lg, fl, f) {
    if (f.area && lg.area && lg.area !== f.area) return false;
    if (f.season && lg.season !== f.season) return false;
    if (f.tag && lg.tag !== f.tag) return false;
    if (f.div && fl.div !== f.div) return false;
    if (f.level && !levelOk(fl.level, f.level)) return false;
    return true;
  }
  // Level pill: a combined level (5.5 and up: mixed, 55+, 65+, Senior, Mixed Tri) takes a player rated up to half of
  // it plus 0.5, and a partner is at most 1.0 above, so the level tops out at 2 x rating + 1: 3.5 sees 6.0 to 8.0, 2.5 only 6.0
  // (Shirin, 2026-12-08) (Shirin, 2026-12-08: "if I put
  // in 3.5 mixed, I should see all the mixed leagues I'd qualify for"). A combined level picked itself matches exactly.
  function levelOk(flLevel, pick) {
    var p = parseFloat(pick), ls = flLevel.split('/');
    if (ls.indexOf(pick) >= 0) return true;
    if (p >= 5.5) return false;
    return ls.some(function (l) { var x = parseFloat(l); return x >= 5.5 && p <= x / 2 + 0.5 + 1e-9 && x <= 2 * p + 1 + 1e-9; });
  }
  function view(Y, f) {  // leagues with only their matching flights
    return Y.leagues.map(function (lg) {
      var fl = lg.flights.filter(function (x) { return flightOk(lg, x, f); });
      return fl.length ? Object.assign({}, lg, { flights: fl.slice().sort(sortFl) }) : null;
    }).filter(Boolean);
  }
  function link(o) { var p = new URLSearchParams(Object.assign({ st: st() }, o)); Object.keys(o).forEach(function (k) { if (!o[k]) p.delete(k); }); return ROOT + 'schedule.html?' + p.toString(); }
  function pills(D, y, f) {
    var Y = D.years[y], ys = Object.keys(D.years).sort().reverse();
    var tags = [], lvls = [], dv = {};
    Y.leagues.forEach(function (lg) { if (tags.indexOf(lg.tag) < 0) tags.push(lg.tag); lg.flights.forEach(function (x) { dv[x.div] = 1; x.level.split('/').forEach(function (l) { if (lvls.indexOf(l) < 0) lvls.push(l); }); }); });
    lvls.sort(function (a, b) { return parseFloat(a) - parseFloat(b); });
    var base = Object.assign({ y: y }, f);
    function items(k, vals, lab) {
      return [{ label: 'All', href: link(Object.assign({}, base, obj(k, ''))), on: !f[k] }].concat(vals.map(function (v) { var o = obj(k, v); if (k === 'div' && v !== f.div) o.level = TM.levelFor(v, f.level, function (lv) { return hasLv(v, lv); }); return { label: lab ? lab(v) : esc(v), href: link(Object.assign({}, base, o)), on: f[k] === v }; }));
    }
    function obj(k, v) { var o = {}; o[k] = v; return o; }
    TM.keepLevel(f.div, f.level);
    function hasLv(d, lv) { return Y.leagues.some(function (lg) { return (!f.season || lg.season === f.season) && (!f.tag || lg.tag === f.tag) && lg.flights.some(function (x) { return x.div === d && x.level.split('/').indexOf(lv) >= 0; }); }); }
    var P = TM.pill;
    var ar = areas(Y);
    return '<nav class="chips">' + (ys.length > 1 ? P(y, true, ys.map(function (yy) { return { label: yy, href: link(Object.assign({}, f, { y: yy })), on: yy === y }; })) : '') +
      (ar.length ? P(f.area, true, ar.map(function (a) { return { label: esc(a), href: link(Object.assign({}, base, { area: a })), on: f.area === a }; })) : '') +
      P(f.season ? cap(f.season) : 'Season', !!f.season, items('season', SEAS.filter(function (s) { return Y.leagues.some(function (lg) { return lg.season === s; }); }), cap)) +
      P(f.tag || 'League', !!f.tag, items('tag', tags)) +
      P(f.div ? DIVN[f.div] : 'Gender', !!f.div, items('div', ['W', 'M', 'X'].filter(function (d) { return dv[d]; }), function (d) { return DIVN[d]; })) +
      P(f.level || 'Level', !!f.level, items('level', lvls)) + '</nav>';
  }

  // ---------- key dates: registration deadlines and first match days, in date order
  function events(L, E) {
    var ev = {};
    function add(d, kind, lg, d2) {
      if (!d) return;
      var k = +d + kind;
      (ev[k] = ev[k] || { d: d, d2: d2, kind: kind, lgs: [] }).lgs.push(lg);
    }
    L.forEach(function (lg) {
      add(pd(lg.deadline), 'reg', lg);
      // flights with their own first day (2.5 on a Wednesday, Tri nights) get their own start
      var st = {};
      lg.flights.forEach(function (f) { var s = f.start || lg.start; (st[s] = st[s] || []).push(f); });
      Object.keys(st).forEach(function (s) { add(pd(s), 'start', Object.assign({}, lg, { flights: st[s], start: s })); });
      (lg.po || []).forEach(function (p) {
        var fl = lg.flights.filter(function (f) { return !p.levels || p.levels.indexOf(f.level) >= 0; });
        if (fl.length) add(pd(p.start), p.kind, Object.assign({}, lg, { flights: fl, at: p.where }), pd(p.end));
      });
    });
    // Sectionals and Nationals every state shares (data/schedule/events-<year>.json; Shirin, 2026-12-09)
    (E || []).forEach(function (x) {
      var lg = Object.assign({}, x, { ev: 1 });
      add(pd(x.start), x.kind, lg, pd(x.end));
      if (x.deadline) add(pd(x.deadline), 'poreg', lg);
    });
    // one entry deadline for several Sectionals events (Mixed 55+ 6.0/8.0 and 7.0/9.0 play on different days) is one
    // line with all their levels (Shirin, 2026-12-10)
    Object.keys(ev).forEach(function (k) {
      var e = ev[k];
      if (e.kind !== 'poreg') return;
      var by = {}, out = [];
      e.lgs.forEach(function (lg) {
        var key = [lg.tag, lg.div, lg.where, lg.season].join('|'), m = by[key];
        if (!m) { by[key] = Object.assign({}, lg, { flights: (lg.flights || []).slice() }); out.push(by[key]); return; }
        m.flights = m.flights.concat(lg.flights || []).sort(function (a, b) { return a.div === b.div ? +a.level - +b.level : 0; });
        if (m.levels && lg.levels) m.levels = m.levels.concat(lg.levels).sort();
      });
      e.lgs = out;
    });
    return Object.keys(ev).map(function (k) { return ev[k]; }).sort(function (a, b) { return a.d - b.d || ORD[a.kind] - ORD[b.kind]; });
  }
  var ORD = { reg: 0, poreg: 1, start: 2, districts: 3, sectionals: 4, nationals: 5 };
  var KIND = { reg: 'Registration closes', poreg: 'Sectionals entry closes', start: 'First match', districts: 'Districts', sectionals: 'Sectionals', nationals: 'Nationals' };
  var KINDS = { reg: 'Reg closes', poreg: 'Entry closes', start: 'First match', districts: 'Districts', sectionals: 'Sectionals', nationals: 'Nationals' };
  function when(e) {  // "Sat 1/2", "Week of 1/25", "Mon 4/5–4/9"; phones break between the parts
    if (e.kind === 'start' && e.lgs[0].wk) return '<span class="nw">Week of</span> <span class="nw">' + md(e.d) + '</span>';
    return '<span class="nw">' + dow(e.d) + ' ' + md(e.d) + '</span>' + (e.d2 && +e.d2 !== +e.d ? '<wbr><span class="nw">–' + md(e.d2) + '</span>' : '');
  }
  // Sectionals / Nationals chips open this state's league for that level in the season the event closes (Shirin,
  // 2026-12-10): the season's year is the entry deadline's year, else the event's own (Jan Sectionals close fall)
  var IXD = null;
  function evHref(lg, f) {
    if (!IXD || !IXD.years || !TM.urls) return '';
    // a state league's chips open its own league, the teams forming while registration is open included
    // (Shirin, 2026-12-10): its year is the first match's
    var d = lg.ev ? (lg.deadline && pd(lg.deadline)) || (lg.start && pd(lg.start)) : (lg.start && pd(lg.start)) || (lg.deadline && pd(lg.deadline));
    if (!d) return '';
    var y = String(d.getFullYear()), Y = IXD.years[y] || {};
    // events without a season (Nationals) use whichever season of that year runs the league
    var ss = lg.season ? [lg.season] : Object.keys(Y);
    for (var i = 0; i < ss.length; i++) {
      var S = Y[ss[i]] || {};
      var lid = Object.keys(S).find(function (k) { var L = S[k]; return L.tag === lg.tag && L.div === f.div && L.level === f.level; });
      if (lid) return TM.urls.league(y, ss[i], lid);
    }
    return '';
  }
  function lgChips(lg) {
    // one line of level chips per gender: women, then men on the next line (Shirin, 2026-12-07)
    var seen = {};
    return ['W', 'M', 'X'].map(function (dv) {
      var fl = lg.flights.filter(function (f) { var k = f.div + f.level; if (f.div !== dv || seen[k]) return false; seen[k] = 1; return true; });
      return fl.length ? '<span class="sc-lvs">' + fl.map(function (f) { var h = evHref(f.lg || lg, f); return h ? '<a class="sc-cl" href="' + esc(h) + '">' + chip(f) + '</a>' : chip(f); }).join('') + '</span>' : '';
    }).join('');
  }
  // Key dates filter (Shirin, 2026-12-27): "quickly see" the playoffs. Its Playoffs list gives each place its own spot
  // right beside the date (pick K2), so one date in several cities is one row per city.
  var KF = [['', 'All'], ['reg', 'Registration'], ['start', 'First match'], ['po', 'Playoffs']];
  var KFK = { reg: ['reg', 'poreg'], start: ['start'], po: ['districts', 'sectionals', 'nationals'] };
  function kdPick() { var k = new URLSearchParams(location.search).get('kd'); return KFK[k] ? k : ''; }
  function byPlace(evs) {
    var out = [];
    evs.forEach(function (e) {
      var by = {};
      e.lgs.forEach(function (lg) {
        var w = lg.at || lg.where || '';
        if (!by[w]) out.push(by[w] = Object.assign({}, e, { lgs: [], where: w }));
        by[w].lgs.push(lg);
      });
    });
    return out;
  }
  // leagues that go on to Nationals but have no Sectionals date yet, so their gap doesn't read as "no Sectionals"
  function noSect(evs) {
    function names(k) { var o = []; evs.forEach(function (e) { if (e.kind === k) e.lgs.forEach(function (lg) { var n = lgName(lg, { season: false }); if (o.indexOf(n) < 0) o.push(n); }); }); return o; }
    var has = names('sectionals'), miss = names('nationals').filter(function (n) { return has.indexOf(n) < 0; }).sort(function (a, b) { return /Mixed/.test(a) - /Mixed/.test(b) || a.localeCompare(b); });
    if (!miss.length) return '';
    var last = miss.pop();
    return '<div class="sc-ns">Sectionals for ' + esc((miss.length ? miss.join(', ') + (miss.length > 1 ? ',' : '') + ' and ' : '') + last) + ' aren’t posted yet.</div>';
  }
  function keyDates(L, t, y, E, kf) {
    // each month is its own block, every other one shaded like the calendar's month bands, with a bold full month
    // name, so months don't blend together (Shirin, 2026-12-09)
    var cur = '', out = '', n = 0;
    var evs = events(L, E), po = kf === 'po';
    if (kf) evs = evs.filter(function (e) { return KFK[kf].indexOf(e.kind) >= 0; });
    (po ? byPlace(evs) : evs).forEach(function (e) {
      var mk = e.d.getFullYear() + '-' + e.d.getMonth();
      if (mk !== cur) { out += (cur ? '</div>' : '') + '<div class="sc-mo' + (n++ % 2 ? ' alt' : '') + '"><div class="sc-mh">' + MONF[e.d.getMonth()] + (e.d.getFullYear() !== +y ? ' ' + e.d.getFullYear() : '') + '</div>'; cur = mk; }
      out += '<div class="sc-ev' + (po ? ' po' : '') + ((e.d2 || e.d) < t ? ' past' : '') + '"><span class="sc-dt">' + when(e) + '</span>' +
        '<span class="sc-k sc-k-' + e.kind + '">' + KIND[e.kind] + '</span>' + (po ? '<span class="sc-pl">' + esc(e.where) + '</span>' : '') + '<span class="sc-ls">' +
        e.lgs.map(function (lg) { return '<span class="sc-l"><span class="sc-n">' + esc(lgName(lg, lg.ev ? { season: false } : null)) + '</span><span class="sc-lg">' + lgChips(lg) + '</span>' + (!po && (lg.at || lg.where) ? '<span class="sc-at">' + esc(lg.at || lg.where) + '</span>' : '') + '</span>'; }).join('') + '</span></div>';
    });
    return out ? out + '</div>' + (po ? noSect(evs) : '') : '<p class="mut">No dates match.</p>';
  }
  var MONF = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

  // ---------- timeline: registration window + play dates, one row per league and gender
  function timeline(L, y, t) {
    var y0 = new Date(+y, 0, 1), y1 = new Date(+y, 11, 31);
    L.forEach(function (lg) { [lg.numbers, lg.deadline].forEach(function (s) { var d = pd(s); if (d && d < y0) y0 = new Date(d.getFullYear(), d.getMonth(), 1); }); var e = pd(lg.end); if (e && e > y1) y1 = new Date(e.getFullYear(), e.getMonth() + 1, 0); });
    var span = (y1 - y0) / DAY + 1;
    function pct(d) { return Math.max(0, Math.min(100, ((d - y0) / DAY) / span * 100)); }
    var months = '';
    for (var m = new Date(y0); m <= y1; m = new Date(m.getFullYear(), m.getMonth() + 1, 1)) {
      var w = (new Date(m.getFullYear(), m.getMonth() + 1, 1) - m) / DAY / span * 100;
      months += '<span class="' + (t.getFullYear() === m.getFullYear() && t.getMonth() === m.getMonth() ? 'cur' : '') + '" style="left:' + pct(m) + '%;width:' + w + '%"><span class="mf">' + MON[m.getMonth()] + '</span><span class="ms">' + MON[m.getMonth()][0] + '</span>' + (m.getMonth() === 0 && m.getFullYear() !== +y ? ' ’' + String(m.getFullYear()).slice(2) : '') + '</span>';
    }
    // month grid behind the rows: alternate months shaded. Today is a dark orange line, so the orange tint is free for
    // the hovered month (Shirin, 2026-12-09)
    var grid = '', mi = 0;
    for (var g = new Date(y0); g <= y1; g = new Date(g.getFullYear(), g.getMonth() + 1, 1), mi++) {
      var gw = (new Date(g.getFullYear(), g.getMonth() + 1, 1) - g) / DAY / span * 100;
      var cur = t.getFullYear() === g.getFullYear() && t.getMonth() === g.getMonth();
      grid += '<span class="' + (mi % 2 ? 'alt' : '') + '" style="left:' + pct(g) + '%;width:' + gw + '%"></span>';
    }
    // a league that both women and men play shares its registration and start dates, so it gets ONE row under
    // "Women and men" (Shirin, 2026-12-08: collapse them when only the end differs); its bar runs to the later end.
    // Women-only (Weekday, 70+) and men-only leagues sit in the same group, sorted by date with the rest, their single
    // pink or blue bar telling them apart (Shirin, 2026-12-09). The heading names only the genders actually shown.
    function has(lg, d) { return lg.flights.some(function (f) { return f.div === d; }); }
    function grp(lg, dv) { return dv === 'X' ? has(lg, 'X') : has(lg, 'W') || has(lg, 'M'); }
    var GH = { WM: '<span class="W">Women</span> and <span class="M">men</span>', W: 'Women', M: 'Men', X: 'Mixed' };
    if (t >= y0 && t <= y1) grid += '<i class="sc-today" style="left:' + pct(t) + '%"></i>';
    var groups = ['WM', 'X'].map(function (grpK) {
      var seen = {};
      var rows = L.map(function (lg) {
        if (!grp(lg, grpK)) return '';
        var dv = grpK === 'X' ? 'X' : has(lg, 'W') && has(lg, 'M') ? 'WM' : has(lg, 'W') ? 'W' : 'M';
        if (dv === 'WM') { seen.W = seen.M = 1; } else seen[dv] = 1;
        // no published end: last year's typical last match for this league and gender, noted once in the key (Shirin, 2026-12-07:
        // fall play runs into December)
        var s = pd(lg.start), e = pd(lg.end), est = !e && lg.ee && (dv === 'WM' ? [pd(lg.ee.W), pd(lg.ee.M)].filter(Boolean).sort(function (a, b) { return b - a; })[0] : pd(lg.ee[dv])), r0 = pd(lg.numbers), r1 = pd(lg.deadline);
        if (est) e = est;
        var reg = r1 ? '<span class="sc-reg" style="left:' + pct(r0 || new Date(+r1 - 14 * DAY)) + '%;width:' + Math.max(0.6, pct(r1) - pct(r0 || new Date(+r1 - 14 * DAY))) + '%"></span><span class="sc-dl" style="left:' + pct(r1) + '%"></span>' : '';
        var playEnd = e || new Date(+s + 42 * DAY);  // no published end: a short bar that fades out
        var play = s ? '<span class="sc-play sc-' + dv + (e ? '' : ' open') + (est ? ' est' : '') + '" style="left:' + pct(s) + '%;width:' + Math.max(0.8, pct(playEnd) - pct(s)) + '%"></span>' : '';
        var rng = s ? md(s) + (e ? '–' + md(e) : '') : '';
        // dates after the bar; bars that end near the right edge carry them inside, in white
        // start date just before the bar, end date just after it (Shirin, 2026-12-08). fitRng() moves a label inside
        // the bar, in white, when it would hit the deadline dot or run off the right edge.
        var lab = !s ? '' : '<span class="sc-rng sc-rs" style="right:calc(' + (100 - pct(s)) + '% + 6px)">' + md(s) + '</span>' +
          (e ? '<span class="sc-rng sc-re" style="left:calc(' + pct(playEnd) + '% + 6px)">' + md(e) + '</span>' : '');
        return { s: s || r1, html: '<div class="sc-tr"><span class="sc-tn">' + tnName(lg) + (rng ? '<span class="sc-tnd">' + rng + '</span>' : '') + '</span><span class="sc-tt">' + reg + play + lab + '</span></div>' };
      }).filter(Boolean).sort(function (a, b) { return a.s - b.s; });
      var hk = grpK === 'X' ? 'X' : seen.W && seen.M ? 'WM' : seen.W ? 'W' : 'M';
      return rows.length ? '<div class="sc-tg"><div class="sc-tgh ' + hk + '">' + GH[hk] + '</div>' + rows.map(function (r) { return r.html; }).join('') + '</div>' : '';
    }).join('');
    return '<div class="sc-tl"><div class="sc-tr sc-mrow"><span class="sc-tn"></span><span class="sc-tt sc-months">' + months + '</span></div>' +
      '<div class="sc-tbody"><span class="sc-grid">' + grid + '</span>' + groups + '</div>' +
      '<div class="sc-key"><span><span class="sc-reg"></span>Registration</span><span><span class="sc-dl"></span>Deadline</span><span><span class="sc-play sc-W"></span><span class="sc-play sc-M"></span><span class="sc-play sc-X"></span>Play</span>' + (L.some(function (lg) { return !lg.end && lg.ee; }) ? '<span>End dates estimated from 2026</span>' : '') + '</div></div>';
  }

  // ---------- weekly: which flights play on each day of the week, one season at a time
  function curSeason(L, t) {
    var best = null;
    L.forEach(function (lg) { var e = pd(lg.end) || new Date(+pd(lg.start) + 70 * DAY); if (e >= t && (!best || pd(lg.start) < pd(best.start))) best = lg; });
    return best ? best.season : (L[0] && L[0].season);
  }
  function weekly(L, s) {
    var by = {}, tbd = [];
    L.filter(function (lg) { return lg.season === s; }).forEach(function (lg) {
      lg.flights.forEach(function (f) { var it = { lg: lg, f: f }; if (f.day) (by[f.day] = by[f.day] || []).push(it); else tbd.push(it); });
    });
    function cell(items) {
      // one row per league and start time. Clock times go in their own column on the left, rows earliest first, so a
      // day's times line up (Shirin, 2026-12-07); a time like "evenings" stays next to the league name.
      var rows = {}, order = [];
      items.forEach(function (it) {
        var clock = mins(it.f.time) < 9999 ? it.f.time : '', name = lgName(it.lg, { season: false }), k = clock + '|' + name;
        if (!rows[k]) { rows[k] = { clock: clock, name: name, note: '', fl: [] }; order.push(k); }
        if (!clock && it.f.time) rows[k].note = it.f.time;
        rows[k].fl.push(Object.assign({ lg: it.lg }, it.f));  // each chip opens its own league (Shirin, 2026-12-10)
      });
      var anyClock = order.some(function (k) { return rows[k].clock; });
      order.sort(function (a, b) { return mins(rows[a].clock) - mins(rows[b].clock); });  // stable: untimed rows keep their order, last
      return '<div class="sc-cell' + (anyClock ? ' has-tm' : '') + '">' + order.map(function (k) {
        var r = rows[k];
        return '<div class="sc-wl">' + (anyClock ? '<span class="sc-tm">' + esc(tfmt(r.clock)) + '</span>' : '') +
          '<span class="sc-wb"><span class="sc-n">' + esc(r.name) + (r.note ? ' <span class="sc-tm">' + esc(r.note) + '</span>' : '') + '</span>' +
          '<span class="sc-lg">' + lgChips({ flights: r.fl.sort(sortFl) }) + '</span></span></div>';  // women, then men on the next line (Shirin, 2026-12-07)
      }).join('') + '</div>';
    }
    var cols = DAYS.map(function (d) { return '<div class="sc-day' + (by[d] ? '' : ' empty') + '"><div class="sc-dh"><span class="dl">' + DAYL[d] + '</span><span class="ds">' + d + '</span></div>' + (by[d] ? cell(by[d]) : '') + '</div>'; }).join('');
    if (tbd.length) cols += '<div class="sc-day tbd"><div class="sc-dh"><span class="dl">Day not set</span><span class="ds">Day not set</span></div>' + cell(tbd) + '</div>';
    return '<div class="sc-week' + (tbd.length ? ' has-tbd' : '') + '">' + cols + '</div>';
  }

  // ---------- page
  // Season dates: the month row sticks under the top bar while the card scrolls (Shirin, 2026-12-07), so the Men and
  // Mixed rows still show their months. It sits just under the bar's faded bottom, which would hide it.
  function fitRng() {
    document.querySelectorAll('#main .sc-tt').forEach(function (tt) {
      var bar = tt.querySelector('.sc-play'), dl = tt.querySelector('.sc-dl'), rs = tt.querySelector('.sc-rs'), re = tt.querySelector('.sc-re');
      if (!bar) return;
      var b = bar.getBoundingClientRect(), T = tt.getBoundingClientRect(), edge = tt.closest('.sc-card').getBoundingClientRect().right - 6;  // end dates may use the card's padding
      if (rs) {
        rs.classList.remove('in'); rs.style.left = ''; rs.style.right = (T.right - b.left + 3) + 'px'; rs.style.letterSpacing = '';
        var r = rs.getBoundingClientRect(), d = dl && dl.getBoundingClientRect();
        if (d && r.left < d.right + 2 && r.left >= d.right - 8) { rs.style.letterSpacing = '-0.6px'; r = rs.getBoundingClientRect(); }  // a hair tighter beats going inside
        if (r.left < T.left || (d && r.left < d.right)) { rs.classList.add('in'); rs.style.right = ''; rs.style.left = (b.left - T.left + 8) + 'px'; }
      }
      if (re) {
        re.classList.remove('in'); re.style.right = ''; re.style.left = (b.right - T.left + 4) + 'px';
        if (re.getBoundingClientRect().right > edge) { re.classList.add('in'); re.style.left = ''; re.style.right = (T.right - b.right + 8) + 'px'; }
      }
    });
  }
  function stickTop() {
    var bar = document.querySelector('.tm-hdr');
    document.documentElement.style.setProperty('--sc-top', Math.max(0, (bar ? bar.offsetHeight : 0) - 6) + 'px');
  }
  window.addEventListener('resize', stickTop);
  function render(D) {
    var mainEl = document.getElementById('main');
    var q = new URLSearchParams(location.search), ys = Object.keys(D.years).sort(), t = today();
    var y = q.get('y') && D.years[q.get('y')] ? q.get('y') : (ys.filter(function (x) { return +x >= t.getFullYear(); })[0] || ys[ys.length - 1]);
    var Y = D.years[y], f = filt();
    var A = pickArea(Y, f.area);
    if (A) f.area = A; else delete f.area;
    var L = view(Y, f), E = view({ leagues: Y.events || [] }, f);
    var seas = SEAS.filter(function (s) { return L.some(function (lg) { return lg.season === s; }); });
    var ws = q.get('wk') && seas.indexOf(q.get('wk')) >= 0 ? q.get('wk') : (f.season || (seas.indexOf(curSeason(L, t)) >= 0 ? curSeason(L, t) : seas[0]));
    // areas where captains set each match (NorCal) publish no play days: no weekly card at all (Shirin, 2026-12-09)
    var hasDays = L.some(function (lg) { return (lg.flights || []).some(function (fl) { return fl.day; }); });
    var src = Y.source ? '<a class="sc-src" href="' + esc(Y.source) + '" target="_blank" rel="noopener">USTA schedule</a>' : '';
    mainEl.innerHTML = '<section class="sec col sc-top"><h1 class="t">' + esc(y) + ' schedule</h1>' + pills(D, y, f) + '</section>' +
      (L.length ? '<section class="sec ptabs-row sc-ptabs"><span class="tabs ptabs" role="tablist">' +
        [['w', 'Match days'], ['d', 'Calendar'], ['k', 'Key dates']].filter(function (x) { return hasDays || x[0] !== 'w'; }).map(function (x) { return '<button role="tab" data-sct="' + x[0] + '">' + x[1] + '</button>'; }).join('') + '</span></section>' +
        (hasDays ? '<section class="sec sc-sec" data-scp="w"><div class="card sc-card"><div class="sc-wh"><div class="ct">Weekly match schedule</div>' +
        (seas.length > 1 ? '<div class="hseg sc-seg" role="tablist">' + seas.map(function (s) { return '<button type="button" role="tab" data-wk="' + s + '"' + (s === ws ? ' class="on" aria-selected="true"' : ' aria-selected="false"') + '>' + cap(s) + '</button>'; }).join('') + '</div>' : '') + '</div>' +  // season picker sits right of the title (Shirin, 2026-12-08)
        '<div class="sc-wbody">' + weekly(L, ws) + '</div></div></section>' : '') +
        '<section class="sec sc-sec" data-scp="d"><div class="card sc-card"><div class="ct">League seasonal calendar</div>' + timeline(L, y, t) + '</div></section>' +
        '<section class="sec last sc-sec" data-scp="k"><div class="card sc-card"><div class="sc-wh"><div class="ct">Key dates: registration, playoffs, etc.</div><div class="hseg sc-seg sc-kf" role="tablist">' + KF.map(function (x) { var on = x[0] === kdPick(); return '<button type="button" role="tab" data-kd="' + x[0] + '"' + (on ? ' class="on" aria-selected="true"' : ' aria-selected="false"') + '>' + x[1] + '</button>'; }).join('') + '</div></div><div class="sc-kd">' + keyDates(L, t, y, E, kdPick()) + '</div>' + (src || Y.est ? '<div class="sc-foot">' + (Y.est ? '<span class="mut">Dates estimated from ' + (y - 1) + '</span>' + (src ? ' · ' : '') : '') + src + '</div>' : '') + '</div></section>'
        : '<section class="sec last"><div class="card"><p class="mut">No leagues match.</p></div></section>');
    stickTop();
    fitRng();
    // calendar hover: the month under the pointer lights up top to bottom, so bars line up with their month (Shirin, 2026-12-08)
    var tl = mainEl.querySelector('.sc-tl');
    if (tl) {
      var gs = [].slice.call(tl.querySelectorAll('.sc-grid > span:not(.sc-today)')), ms = [].slice.call(tl.querySelectorAll('.sc-months > span')), hi = -1;
      var setHi = function (i) {
        if (i === hi) return;
        if (hi >= 0) { gs[hi].classList.remove('hov'); if (ms[hi]) ms[hi].classList.remove('hov'); }
        hi = i;
        if (hi >= 0) { gs[hi].classList.add('hov'); if (ms[hi]) ms[hi].classList.add('hov'); }
        // leagues playing that month: names go bold, the rest fade (Shirin, 2026-12-08)
        var g = hi >= 0 && gs[hi].getBoundingClientRect();
        tl.classList.toggle('hovm', !!g);
        tl.querySelectorAll('.sc-tbody .sc-tr').forEach(function (row) {
          var bar = row.querySelector('.sc-play'), r = bar && bar.getBoundingClientRect();
          row.classList.toggle('live', !!(g && r && r.left < g.right && r.right > g.left));
        });
      };
      tl.addEventListener('pointermove', function (e) {
        var i = -1;
        gs.forEach(function (g, k) { var r = g.getBoundingClientRect(); if (e.clientX >= r.left && e.clientX < r.right) i = k; });
        setHi(i);
      });
      tl.addEventListener('pointerleave', function () { setHi(-1); });
    }
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitRng);  // label widths change once Inter loads
    window.addEventListener('resize', fitRng);
    // phones: one section at a time, picked like the team and league page tabs and kept in the URL hash
    // (Shirin, 2026-12-08); wider screens show all three and no tabs
    var tabs = mainEl.querySelector('.sc-ptabs');
    function showSec(k) {
      if (!tabs) return;
      if (!tabs.querySelector('[data-sct="' + k + '"]')) k = tabs.querySelector('[data-sct]').dataset.sct;
      mainEl.setAttribute('data-sct', k);
      tabs.querySelectorAll('button').forEach(function (b) { var on = b.dataset.sct === k; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
    }
    showSec((location.hash || '').slice(1));
    if (tabs) tabs.addEventListener('click', function (e) {
      var b = e.target.closest('button[data-sct]'); if (!b) return;
      showSec(b.dataset.sct);
      try { history.replaceState(null, '', location.pathname + location.search + '#' + b.dataset.sct); } catch (err) { location.hash = b.dataset.sct; }
    });
    // Key dates filter: kept in the URL, and by the pills up top, which are links
    var kf = mainEl.querySelector('.sc-kf');
    function keepKd() {
      var k = kdPick();
      mainEl.querySelectorAll('.chips a[href]').forEach(function (a) { var u = new URL(a.href); if (k) u.searchParams.set('kd', k); else u.searchParams.delete('kd'); a.href = u; });
    }
    if (kf) {
      keepKd();
      kf.addEventListener('click', function (e) {
        var b = e.target.closest('button[data-kd]'); if (!b) return;
        var k = b.getAttribute('data-kd'), u = new URL(location.href);
        if (k) u.searchParams.set('kd', k); else u.searchParams.delete('kd');
        history.replaceState(null, '', u);
        kf.querySelectorAll('button').forEach(function (x) { var on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-selected', on); });
        mainEl.querySelector('.sc-kd').innerHTML = keyDates(L, t, y, E, k);
        keepKd();
      });
    }
    var seg = mainEl.querySelector('.sc-seg:not(.sc-kf)');
    if (seg) seg.addEventListener('click', function (e) {
      var b = e.target.closest('button[data-wk]'); if (!b) return;
      seg.querySelectorAll('button').forEach(function (x) { var on = x === b; x.classList.toggle('on', on); x.setAttribute('aria-selected', on); });
      mainEl.querySelector('.sc-wbody').innerHTML = weekly(L, b.getAttribute('data-wk'));
      var u = new URL(location.href); u.searchParams.set('wk', b.getAttribute('data-wk')); history.replaceState(null, '', u);
    });
  }

  // ---------- Home card: the next registration deadlines and league starts, linking to the full schedule
  function inArea(Y, code) { var a = pickArea(Y, null, code); return a ? Y.leagues.filter(function (lg) { return !lg.area || lg.area === a; }) : Y.leagues; }
  TM.scheduleCard = function (code) {
    return TM.load((code || st()) + '/schedule').then(function () {
      var D = SCH[code || st()]; if (!D) return '';
      var t = today(), ys = Object.keys(D.years).sort(), E = [], y = null;
      ys.forEach(function (yy) { if (!y) { var e = events(inArea(D.years[yy], code)).filter(function (x) { return x.d >= t; }); if (e.length) { E = e; y = yy; } } });
      if (!E.length) return '';
      var rows = E.slice(0, 5).map(function (e) {
        return '<span class="mut dt">' + md(e.d) + '</span><span class="sc-k sc-k-' + e.kind + '">' + KINDS[e.kind] + '</span><span class="sc-hl">' + e.lgs.map(function (lg) { return esc(lgName(lg)); }).join(', ') + '</span>';
      }).join('');
      return '<div class="card watch sc-home" data-href="' + esc(link({ y: y })) + '"><div class="ct">' + esc(y) + ' Upcoming Deadlines</div><div class="sc-hg">' + rows + '</div>' +
        '<a class="hmore" href="' + esc(link({ y: y })) + '">Full schedule</a></div>';
    });
  };

  // the whole Home card opens the schedule (Shirin, 2026-12-07); its own link still works as a link
  document.addEventListener('click', function (e) {
    var c = e.target.closest && e.target.closest('.sc-home[data-href]');
    if (!c || e.target.closest('a')) return;
    if (window.getSelection && String(window.getSelection())) return;
    var h = c.getAttribute('data-href');
    if (e.metaKey || e.ctrlKey) window.open(h, '_blank'); else location.href = h;
  });

  function boot() {
    if (document.body.getAttribute('data-page') !== 'schedule') return;
    var code = st();
    Promise.all([TM.load(code + '/schedule'), TM.load(code + '/index').catch(function () { return null; })]).then(function (r) {
      IXD = r[1];
      var D = SCH[code];
      if (!D) { document.getElementById('main').innerHTML = '<div class="wrap"><p class="mut">No schedule for this state yet. <a href="' + ROOT + 'index.html">Home</a></p></div>'; return; }
      render(D);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
