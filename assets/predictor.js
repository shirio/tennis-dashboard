// Predictor (Shirin, 2026-12-19): two teams' lineups, line by line, with each line's chance and the match's.
// Teams come from the season files (sitedata/<st>/<year>-<season>.js); each line starts from the team's Sharks lineup
// and every player is a dropdown of that team's roster. A finished team plays as it was then: each player's engine
// number after the team's last match (team.et); a team still playing uses today's (people.js [7]). Singles lines use
// singles strength instead (team.es then, people.js [10] today), like Matchups (Shirin, 2026-12-23). Same curves as
// the season pages' line "p" (TM.lineChance). The team dropdown lists every team in the league, both flights under
// shaded headers; its last item searches any team in any state, year, season, or league.
(function () {
  'use strict';
  var TM = window.TM = window.TM || {};
  var esc = TM.esc;
  var main = document.getElementById('main');
  var CHEV = '<svg class="pr-cv" width="10" height="10" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="#8C8577" stroke-width="1.5" fill="none"/></svg>';
  var MAG = '<svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#8E978B" stroke-width="2" fill="none"/><path d="M16.5 16.5L21 21" stroke="#8E978B" stroke-width="2"/></svg>';
  var DIVN = { W: 'Women', M: 'Men', X: 'Mixed' };
  function cap(s) { return s ? s[0].toUpperCase() + s.slice(1) : ''; }
  function st() { try { return (localStorage.getItem('tmState') || 'nv').toLowerCase(); } catch (e) { return 'nv'; } }
  function stateName(c) { var r = (window.TM_STATES || []).filter(function (s) { return s[0].toLowerCase() === c; })[0]; return r ? r[1] : c.toUpperCase(); }

  // ---------- URL: #a=nv~2026~fall~<team>&b=...
  function hashGet() {
    var o = {};
    location.hash.replace(/^#/, '').split('&').forEach(function (kv) { var p = kv.split('='); if ((p[0] === 'a' || p[0] === 'b' || p[0] === 'l') && p[1]) o[p[0]] = decodeURIComponent(p[1]); });
    return o;
  }
  function hashSet() {
    var h = ['a', 'b', 'l'].filter(function (k) { return S[k]; }).map(function (k) { return k + '=' + encodeURIComponent(S[k]).replace(/%7E/gi, '~'); }).join('&');
    history.replaceState(null, '', location.pathname + location.search + (h ? '#' + h : ''));
  }
  function key(stc, y, s, t) { return [stc, y, s, t].join('~'); }
  function parse(k) { var p = String(k || '').split('~'); return p.length === 4 ? { st: p[0], y: +p[1], s: p[2], t: p[3] } : null; }

  // ---------- data
  var ENG = {};  // player page -> engine shIQ
  var ENS = {};  // player page -> singles strength on the same scale
  var SD = {};  // player page -> [singles rating as shown, singles matches played]
  var MX = {};  // player page -> [internal mxQ, mixed lines, NTRP level, gender] for mixed lines
  function takePeople(d) {
    (d || []).forEach(function (p) {
      if (!p[1]) return;
      if (p[7] != null) ENG[p[1]] = p[7];
      if (p[10] != null) ENS[p[1]] = p[10];
      SD[p[1]] = [p[12] == null ? null : p[12], p[11] || 0];
      // no mixed lines yet: mxQ starts from shIQ, or from the NTRP level - 0.25 with no shIQ (engine/mxq.py)
      var lv = parseFloat(p[2]), mx = p[8] != null ? p[8] : p[7] != null ? p[7] : isNaN(lv) ? null : lv - 0.25;
      MX[p[1]] = [mx, p[9] || 0, isNaN(lv) ? null : lv, p[4] === 'M' ? 'M' : p[4] === 'F' ? 'F' : ''];
    });
  }
  var hook = TM.people;
  TM.people = function (d) { takePeople(d); if (hook) hook(d); };
  var peopleDone = {};
  function loadPeople(stc) { return peopleDone[stc] || (peopleDone[stc] = TM.load(stc + '/people').then(function (d) { if (Array.isArray(d)) takePeople(d); return d; })); }
  function loadTeam(k) {
    var x = parse(k); if (!x) return Promise.resolve(null);
    return Promise.all([TM.load(x.st + '/' + x.y + '-' + x.s), loadPeople(x.st)]).then(function (r) {
      var D = r[0], T = D && D.teams[x.t];
      if (!T) return null;
      return { k: k, x: x, D: D, T: T, L: D.leagues[T.lid] };
    });
  }

  // a league from its page's Compare (#l=st~year~season~league): both dropdowns list its teams
  function loadLeague(k) {
    var x = parse(k); if (!x) return Promise.resolve(null);
    return TM.load(x.st + '/' + x.y + '-' + x.s).then(function (D) {
      var L = D && D.leagues[x.t];
      return L ? { k: null, x: { st: x.st, y: x.y, s: x.s }, D: D, L: L } : null;
    });
  }

  // ---------- one team: its roster, records, and line labels
  function person(D, i) { var p = D.P[i] || []; return { i: i, n: p[1] || '', page: p[2] || '', u: p[3] || '', q: p[4], g: p[7] || '' }; }
  var PLAYED = {};  // lineups a team really used: "team|pair" and "team|line|pair"
  function pairKey(ids) { return ids.slice().sort(function (a, b) { return a - b; }).join(','); }
  function rosterOf(tm) {
    var D = tm.D, wl = {};
    // this season's W–L per player, from the team's own matches
    Object.keys(D.matches).forEach(function (mid) {
      var m = D.matches[mid], side = m.h === tm.T.t ? 'h' : m.a === tm.T.t ? 'a' : '';
      if (!side) return;
      (m.lines || []).forEach(function (l) {
        if (l.w !== 'h' && l.w !== 'a') return;
        PLAYED[tm.k + '|' + pairKey(l[side] || [])] = PLAYED[tm.k + '|' + l.l + '|' + pairKey(l[side] || [])] = 1;
        if (l.dv) return;  // awarded to the opponents: in no one's own W–L
        (l[side] || []).forEach(function (pi) { var r = wl[pi] = wl[pi] || [0, 0]; r[l.w === side ? 0 : 1]++; });
      });
    });
    // a finished team shows and plays every rating as it was then; one still playing or signing up, today's
    // (Shirin, 2026-12-22: "evaluate them based on that team at that point in time")
    var then = tm.T.et || null;
    return (tm.T.ro || []).map(function (r, k) {
      var p = person(D, r[0]);
      p.lv = r[1]; p.dq = then && r[2] != null ? r[2] : p.q;
      if (tm.L.div === 'X' && r.length > 3 && r[3] != null && !(then && r[2] != null)) p.dq = r[3];  // mixed teams show mxQ
      p.e = p.page ? ENG[p.page] : null; p.es = p.page ? ENS[p.page] : null; p.sd = p.page && SD[p.page] || [null, 0]; p.wl = wl[r[0]] || null;
      p.mx = p.page ? MX[p.page] || null : null;
      var t = then && then[k], lv = parseFloat(r[1]);
      if (t != null && tm.L.div === 'X') p.mx = [t[0], t[1], isNaN(lv) ? (p.mx || [])[2] : lv, p.g || (p.mx || [])[3] || ''];
      else if (t != null) { p.e = t; p.es = tm.T.es ? tm.T.es[k] : null; if (tm.T.sd && tm.T.sd[k]) p.sd = tm.T.sd[k]; }
      return p;
    }).sort(function (a, b) { return (b.dq || 0) - (a.dq || 0) || (a.n < b.n ? -1 : 1); });
  }
  function linesOf(tm) {
    if (tm.T.skl && tm.T.skl.length) return tm.T.skl.map(function (x) { return x[0]; });
    var mids = [];
    tm.L.flights.forEach(function (f) { f.mids.forEach(function (m) { mids.push(m); }); });
    var m = mids.map(function (k) { return tm.D.matches[k]; }).filter(function (m) { return m && (m.h === tm.T.t || m.a === tm.T.t) && m.lines && m.lines.length; })[0];
    return m ? m.lines.map(function (l) { return l.l; }) : ['S1', 'D1', 'D2', 'D3'];
  }
  function defaultLineup(tm, labels, ro) {
    var lu = {}, used = {};
    (tm.T.skl || []).forEach(function (x) { lu[x[0]] = x[1].slice(); x[1].forEach(function (p) { used[p] = 1; }); });
    var free = ro.filter(function (p) { return !used[p.i]; }), j = 0;
    labels.forEach(function (l) {
      if (lu[l]) return;
      var n = l.charAt(0) === 'S' ? 1 : 2, v = [];
      for (var k = 0; k < n; k++) v.push(free[j] ? free[j++].i : null);
      lu[l] = v;
    });
    return lu;
  }

  // ---------- state
  var S = hashGet(), LG = null, TA = null, TB = null, RA = [], RB = [], LA = {}, LB = {}, LABELS = [], OPEN = '';
  function setup(side, tm) {
    var ro = tm ? rosterOf(tm) : [];
    if (side === 'a') { TA = tm; RA = ro; } else { TB = tm; RB = ro; }
    var was = LABELS.join();
    LABELS = TA ? linesOf(TA) : TB ? linesOf(TB) : [];
    // a new team starts from its Sharks lineup; the other side keeps any changes unless the lines changed
    var redo = was !== LABELS.join();
    if (TA && (side === 'a' || redo)) LA = defaultLineup(TA, LABELS, RA);
    if (TB && (side === 'b' || redo)) LB = defaultLineup(TB, LABELS, RB);
  }
  function draw() {
    Promise.all([S.a ? loadTeam(S.a) : null, S.b ? loadTeam(S.b) : null, S.l ? loadLeague(S.l) : null]).then(function (r) {
      TA = null; TB = null; LABELS = []; LG = r[2];
      setup('a', r[0]); setup('b', r[1]);
      render();
    });
  }

  // ---------- lineup warnings (Shirin's rules and pick K4, 2026-12-23)
  // the level a line plays at: a tri-level league has one per line, highest on D1 (a few seasons ran them upwards)
  function lineLevel(tm, l) {
    var lv = String(tm.L.level).split('/').map(parseFloat);
    if (lv.length === 1) return lv[0];
    var k = +l.slice(1) - 1, first = (tm.T.skl || []).filter(function (x) { return x[0] === 'D1' || x[0] === 'D' + lv.length; });
    function sum(x) { return x[1].reduce(function (n, i) { var r = (tm.T.ro || []).filter(function (y) { return y[0] === i; })[0]; return n + (r && parseFloat(r[1]) || 0); }, 0); }
    if (first.length < 2 || sum(first[0]) >= sum(first[1])) lv.reverse();
    return lv[k];
  }
  // what's wrong with one side's line: rating (over the level, partners more than 1.0 apart, more than 1.0 under),
  // gender (two men or two women in mixed), and the same player twice. Combined leagues go by the pair's total.
  function flags(side, l) {
    var tm = side === 'a' ? TA : TB, ro = side === 'a' ? RA : RB, lu = side === 'a' ? LA : LB, ids = lu[l] || [];
    var out = { box: ids.map(function () { return ''; }), notes: [] };
    if (!tm) return out;
    var ps = ids.map(function (i) { return i == null ? null : find(ro, i); }), pair = ids.length === 2 && ps[0] && ps[1] && ps[0] !== ps[1];
    function mark(k, cls, text, slots) {
      slots.forEach(function (j) { out.box[j] = out.box[j] || cls; });
      if (!out.notes.some(function (n) { return n[1] === text; })) out.notes.push([k, text]);
    }
    var lv = lineLevel(tm, l), tri = String(tm.L.level).indexOf('/') > 0;
    var rt = ps.map(function (p) { return p ? parseFloat(p.lv) : NaN; }), sum = rt[0] + rt[1], gap = Math.abs(rt[0] - rt[1]);
    // a lineup the team really used was legal, even if someone's rating moved up since
    var used = PLAYED[tm.k + '|' + (tri ? l + '|' : '') + pairKey(ids)];
    if (lv && !used) {
      if (tm.L.div === 'X' || lv > 5 || /^(55|65|70)\+$|Senior/.test(tm.L.tag)) {
        if (pair && sum > lv) mark('r', 'pr-er', 'Over ' + lv.toFixed(1), [0, 1]);
        else if (pair && sum < lv - 1) mark('r', 'pr-er', 'Min ' + (lv - 1).toFixed(1) + ' required', [0, 1]);
      } else ps.forEach(function (p, j) {
        if (!p || (!tri && p.wl)) return;
        // 5.0s play in 4.5 leagues that are really 4.5+, so they're never flagged
        if (rt[j] > lv && !(lv === 4.5 && rt[j] === 5)) mark('r', 'pr-er', 'Over ' + lv.toFixed(1), [j]);
        else if (rt[j] < lv - 1) mark('r', 'pr-er', 'Min ' + (lv - 1).toFixed(1) + ' required', [j]);
      });
      if (pair && gap > 1) mark('r', 'pr-er', gap.toFixed(1) + ' apart, max 1.0', [0, 1]);
    }
    if (tm.L.div === 'X' && pair && sameGender(ps)) mark('g', 'pr-gn', sexOf(ps[0]) === 'M' ? 'Two men' : 'Two women', [0, 1]);
    ps.forEach(function (p, j) {
      if (p && Object.keys(lu).reduce(function (n, k) { return n + (lu[k] || []).filter(function (x) { return x === p.i; }).length; }, 0) > 1) mark('d', 'pr-dup', 'Picked twice', [j]);
    });
    return out;
  }
  function sexOf(p) { return p.g || (p.mx || [])[3] || ''; }
  function sameGender(ps) { return ps.length === 2 && !!sexOf(ps[0]) && sexOf(ps[0]) === sexOf(ps[1]); }

  // ---------- chances
  // mixed leagues use mxQ's own model (TM.mixedChance), everything else shIQ's curves (Shirin: the correct curves)
  var MIXED = function () { return (TA && TA.L.div === 'X') || (TB && TB.L.div === 'X'); };
  function find(ro, i) { return ro.filter(function (x) { return x.i === i; })[0]; }
  function lineP(l) {
    if (!TA || !TB) return null;
    var pa = (LA[l] || []).map(function (i) { return find(RA, i); }), pb = (LB[l] || []).map(function (i) { return find(RB, i); });
    if (!pa.length || pa.length !== pb.length || pa.concat(pb).some(function (p) { return !p; })) return null;
    if (MIXED() && pa.length === 2) {
      if (sameGender(pa) || sameGender(pb)) return null;  // mxQ only knows one man and one woman (Shirin, 2026-12-23)
      var ma = pa.map(function (p) { return p.mx; }), mb = pb.map(function (p) { return p.mx; });
      if (ma.concat(mb).some(function (v) { return !v || v[0] == null; })) return null;
      return TM.mixedChance(ma, mb);
    }
    var sg = pa.length === 1, val = function (p) { return sg && p.es != null ? p.es : p.e; };
    var a = pa.map(val), b = pb.map(val);
    if (a.concat(b).some(function (v) { return v == null; })) return null;
    return TM.lineChance(a, b);
  }

  // ---------- pieces
  function recOf(tm) {
    var r = null;
    tm.L.flights.forEach(function (f) { (f.st || []).forEach(function (x) { if (x[0] === tm.T.t) r = [x[1], x[2]]; }); });
    return r;
  }
  // a renamed playoff team carries its captain in its name ("Nevada · V. Witherspoon"): split it, so every team reads
  // name, then captain, in the same styles (Shirin, 2026-12-22)
  function nameCap(n, c) { var p = String(n || '').split('\u2009·\u2009'); return p.length > 1 ? [p[0], p.slice(1).join(' ')] : [n, c || '']; }
  function teamSub(tm, other) {
    // the context line names the league when there's one team, or two from the same league
    var same = !other || (other.L.lid === tm.L.lid && other.x.st === tm.x.st && other.x.y === tm.x.y);
    var bits = [nameCap(tm.T.n, tm.T.cap)[1]];
    if (same) { if (tm.T.f) bits.push(String(tm.T.f).replace(/ /g, '\u00a0')); }  // "Flight A" never splits across lines
    else bits.push(cap(tm.x.s) + ' ' + tm.x.y + ' · ' + DIVN[tm.L.div] + ' ' + tm.L.tag + ' ' + tm.L.level + (tm.x.st !== st() ? ' · ' + stateName(tm.x.st) : ''));
    return bits.filter(Boolean).join(' · ');
  }
  function teamBtn(side) {
    var tm = side === 'a' ? TA : TB, other = side === 'a' ? TB : TA;
    var inner = tm ? '<span class="pr-tx"><span class="pr-tn">' + esc(nameCap(tm.T.n)[0]) + '</span><span class="pr-r">' + esc(teamSub(tm, other)) + '</span></span>'
      : '<span class="pr-tx"><span class="pr-tn pr-ph">Pick a team</span></span>';
    return '<div class="pr-tw" data-side="' + side + '"><button type="button" class="pr-sel pr-tsel" aria-haspopup="listbox" aria-expanded="' + (OPEN === side) + '">' + inner + CHEV + '</button>' +
      (OPEN === side ? teamMenu(side) : '') + '</div>';
  }
  function teamMenu(side) {
    var base = (side === 'a' ? TA || TB : TB || TA) || LG, h = '<div class="pr-ddw"><div class="pr-dd" role="listbox">';
    var cur = side === 'a' ? TA : TB, other = side === 'a' ? TB : TA;
    if (base && !SEARCH[side]) {
      base.L.flights.forEach(function (f) {
        var ts = f.teams.slice();
        var recs = {}; (f.st || []).forEach(function (x) { recs[x[0]] = [x[1], x[2]]; });
        ts.sort(function (x, y) { var a = recs[x] || [0, 0], b = recs[y] || [0, 0]; return (b[0] - b[1]) - (a[0] - a[1]) || b[0] - a[0]; });
        if (base.L.flights.length > 1 || f.name) h += '<div class="pr-gh">' + esc(f.name || 'Teams') + '</div>';
        ts.forEach(function (t) {
          var T = base.D.teams[t]; if (!T) return;
          var k = key(base.x.st, base.x.y, base.x.s, t), rec = recs[t];
          if (other && other.k === k) return;
          var nc = nameCap(T.n, T.cap);
          h += '<button type="button" class="pr-it' + (cur && cur.k === k ? ' on' : '') + '" data-k="' + esc(k) + '"><span class="pr-in">' + esc(nc[0]) + (nc[1] ? ' <span class="pr-c">' + esc(nc[1]) + '</span>' : '') + '</span>' +
            (rec && rec[0] + rec[1] ? '<span class="pr-c pr-rec">' + rec[0] + '–' + rec[1] + '</span>' : '') + '</button>';
        });
      });
      h += '<button type="button" class="pr-more" data-more="' + side + '">Another league or state…</button>';
    } else {
      h += '<div class="pr-q">' + MAG + '<input type="search" data-q="' + side + '" placeholder="Team, player, level, year" autocomplete="off" value="' + esc(SEARCH[side] && SEARCH[side].q || '') + '"></div><div class="pr-res">' + resultsHtml(side) + '</div>';
    }
    return h + '</div></div>';
  }

  // ---------- any team: broad search over every state's team index (Shirin, 2026-12-19: "arbors witherspoon 7.0")
  var SEARCH = {}, IDX = null, FO = TM.fold || function (x) { return x.toLowerCase(); };
  function loadIndexes() {
    if (IDX) return IDX;
    var sts = (window.TM_STATES || [['NV']]).map(function (s) { return s[0].toLowerCase(); });
    return (IDX = Promise.all(sts.map(function (c) { return TM.load(c + '/index'); })).then(function (r) {
      var all = [];
      r.forEach(function (ix, i) {
        if (!ix) return;
        (ix.teams || []).forEach(function (t) {
          var row = { st: sts[i], n: t[0], y: t[1], s: t[2], t: t[3], div: t[4], lv: t[5], tag: t[6], cap: t[7] || '', ro: [] };
          row.f = FO([t[0], t[7] || '', t[5], t[1], t[2], t[6], DIVN[t[4]] || '', stateName(sts[i]), t[3].replace(/-/g, ' ')].join(' '));
          all.push(row);
        });
      });
      return all;
    }));
  }
  // each team's roster names, so anyone on the team finds it (Shirin, 2026-12-22); bigger files than the indexes, so
  // the first results show without waiting for them
  var ROS = null;
  function loadRosters() {
    return ROS || (ROS = loadIndexes().then(function (all) {
      var by = {};
      all.forEach(function (r) { (by[r.st] = by[r.st] || []).push(r); });
      return Promise.all(Object.keys(by).map(function (c) {
        return TM.load(c + '/rosters').then(function (x) {
          if (!x || !x.N) return;
          var N = x.N.map(function (n) { return FO(n).split(/[\s\-]+/); });
          by[c].forEach(function (r) {
            r.ro = (x.R[r.y + '~' + r.t] || []).map(function (k) { return N[k]; });
            // the captain as the roster spells her ("V. Witherspoon" is Valerie Witherspoon) counts as the captain's name
            var cp = FO(nameCap(r.n, r.cap)[1]).replace(/\./g, '').split(/[\s\-]+/).filter(Boolean), last = cp[cp.length - 1];
            if (last) r.ro.forEach(function (w) { if (w[w.length - 1] === last && (cp.length < 2 || w[0].indexOf(cp[0]) === 0)) r.f += ' ' + w.join(' '); });
          });
        });
      }));
    }));
  }
  function resultsHtml(side) {
    var sr = SEARCH[side];
    if (!sr || !sr.res) return '';
    if (!sr.res.length) return '<span class="pr-c pr-none">No teams</span>';
    return sr.res.slice(0, 40).map(function (r) {
      var nc = nameCap(r.n, r.cap);
      return '<button type="button" class="pr-it" data-k="' + esc(key(r.st, r.y, r.s, r.t)) + '"><span class="pr-in">' + esc(nc[0]) + (nc[1] ? ' <span class="pr-c">' + esc(nc[1]) + '</span>' : '') +
        '<span class="pr-d">' + esc(cap(r.s) + ' ' + r.y + ' · ' + (DIVN[r.div] || '') + ' ' + r.tag + ' ' + r.lv + (r.st !== st() ? ' · ' + stateName(r.st) : '')) + '</span></span></button>';
    }).join('');
  }
  function runSearch(side, q) {
    SEARCH[side] = { q: q, res: null };
    var f = FO(q.trim());
    if (f.length < 2) { paintResults(side); return; }
    var words = f.split(/\s+/);
    function has(p, w) { return p.some(function (x) { return x.indexOf(w) === 0; }); }
    // 0: the team's own details and captain; 1: one player on it; 2: several teammates ("shi valerie")
    function rank(r) {
      var left = words.filter(function (w) { return r.f.indexOf(w) < 0; });
      if (!left.length) return 0;
      if (r.ro.some(function (p) { return left.every(function (w) { return has(p, w); }); })) return 1;
      return left.every(function (w) { return r.ro.some(function (p) { return has(p, w); }); }) ? 2 : 9;
    }
    function show(all, done) {
      if (!SEARCH[side] || SEARCH[side].q !== q) return;
      var res = [];
      all.forEach(function (r) { var k = rank(r); if (k < 9) res.push([k, r]); });
      if (!res.length && !done) return;  // rosters still loading: not "No teams" yet
      res.sort(function (x, y) { var a = x[1], b = y[1]; return x[0] - y[0] || b.y - a.y || (a.st === st() ? 0 : 1) - (b.st === st() ? 0 : 1) || (a.n < b.n ? -1 : 1); });
      SEARCH[side].res = res.map(function (x) { return x[1]; }); paintResults(side);
    }
    loadIndexes().then(function (all) {
      show(all, false);
      loadRosters().then(function () { show(all, true); });
    });
  }
  function paintResults(side) { var el = main.querySelector('.pr-tw[data-side="' + side + '"] .pr-res'); if (el) el.innerHTML = resultsHtml(side); }

  // player dropdown: our own menu, one tight line per player: name, NTRP in its color, shIQ (mxQ on mixed) (Shirin, 2026-12-21)
  function pInk(p, tm) { return p && TM.ratingInk ? TM.ratingInk(p.lv, p.g === 'M' || p.g === 'F' ? (p.g === 'M' ? 'M' : 'W') : tm.L.div === 'M' ? 'M' : 'W') : ''; }
  // only the rating the line is played on: singles on the soft wash, doubles plain, mixed purple; a player with no
  // singles shows just the level on a singles line (Shirin, 2026-12-23)
  function pBits(p, tm, l, inMenu) {
    var X = tm.L.div === 'X', sg = l.charAt(0) === 'S' && !X, v = sg ? p.sd[0] : p.dq, g = sexOf(p) || (tm.L.div === 'M' ? 'M' : 'F');
    function val(t) { return ' · <span class="mq' + (sg ? ' rs' : '') + '">' + t + '</span>'; }
    return '<span class="' + (X ? 'q-x' : g === 'M' ? 'q-m' : 'q-w') + '"><span style="color:' + (pInk(p, tm) || 'inherit') + '">' + esc(p.u || p.lv || '') + '</span>' +
      (v != null ? val(v.toFixed(2)) : inMenu && sg ? '<span class="mq-0" aria-hidden="true">' + val('0.00') + '</span>' : '') + '</span>';
  }
  // the player list on a singles line: who plays singles (3+ matches) by singles rating, then everyone else (Shirin's
  // pick B, 2026-12-23); other lines keep the roster's order
  function menuOrder(ro, tm, l) {
    if (l.charAt(0) !== 'S' || tm.L.div === 'X') return ro;
    var by = ro.slice().sort(function (a, b) { return (b.sd[0] == null ? -1 : b.sd[0]) - (a.sd[0] == null ? -1 : a.sd[0]); });
    var yes = by.filter(function (p) { return p.sd[1] >= 3; }), no = by.filter(function (p) { return p.sd[1] < 3; });
    return yes.length && no.length ? [{ gh: 'Plays singles' }].concat(yes, [{ gh: 'Rarely or never' }], no) : by;
  }
  function playerSel(side, l, j, flag) {
    flag = dragCls(side, l, j) || flag;
    var ro = side === 'a' ? RA : RB, lu = side === 'a' ? LA : LB, pi = (lu[l] || [])[j], tm = side === 'a' ? TA : TB;
    var p = ro.filter(function (x) { return x.i === pi; })[0], ok = 'p~' + side + '~' + l + '~' + j, open = OPEN === ok;
    var face = p ? '<span class="pr-tx"><span class="pr-pn">' + esc(p.n) + '</span><span class="pr-r">' + pBits(p, tm, l) +
      (p.wl ? '<span class="pr-wl">' + p.wl[0] + '–' + p.wl[1] + '</span>' : '') + '</span></span>'
      : '<span class="pr-tx"><span class="pr-pn pr-ph">Pick a player</span></span>';
    var menu = '';
    if (open) {
      menu = '<div class="pr-ddw"><div class="pr-dd pr-pdd" role="listbox"><button type="button" class="pr-it pr-pi pr-none' + (p ? '' : ' on') + '" data-pi="">No player</button>' + menuOrder(ro, tm, l).map(function (x) {
        if (x.gh) return '<div class="pr-gh">' + x.gh + '</div>';
        return '<button type="button" role="option" class="pr-it pr-pi' + (x.i === pi ? ' on' : '') + '" data-pi="' + x.i + '"><span class="pr-in">' + esc(x.n) + '</span><span class="pr-pr">' + pBits(x, tm, l, 1) + '</span></button>';
      }).join('') + '</div></div>';
    }
    return '<div class="pr-pw" data-ps="' + esc(ok) + '" data-side="' + side + '"><button type="button" class="pr-sel pr-psel' + (flag ? ' ' + flag : '') + '" aria-haspopup="listbox" aria-expanded="' + open + '" aria-label="' + esc(l + ' player') + '">' + face + CHEV + '</button>' + menu + '</div>';
  }

  function render() {
    var title = TM.muHead('t');
    var same = TA && TB && TA.L.lid === TB.L.lid && TA.x.y === TB.x.y && TA.x.st === TB.x.st;
    var ctxTm = TA || TB || LG;
    var ctx = ctxTm && (same || !(TA && TB)) ? '<div class="pr-ctx"><a href="' + esc('league.html?' + new URLSearchParams({ st: ctxTm.x.st, y: ctxTm.x.y, s: ctxTm.x.s, l: ctxTm.L.lid })) + '">' +
      esc(cap(ctxTm.x.s) + ' ' + ctxTm.x.y + ' · ' + DIVN[ctxTm.L.div] + ' ' + ctxTm.L.tag + ' ' + ctxTm.L.level) + '</a></div>' : '';
    var PT = parts();
    var h2h = headToHead();
    var empty = !(TA || TB || LG) ? '<p class="mut pr-empty">Pick two teams to line them up.</p>' : '';
    var y = window.scrollY;
    main.innerHTML = '<section class="sec col pr">' + title + ctx + '<div class="card pr-card">' + PT.band + PT.rows + '</div>' + h2h + empty + '</section><div style="height:40px"></div>';
    window.scrollTo(0, y);
    var q = main.querySelector('.pr-dd input[data-q]');
    if (q) { q.focus(); var v = q.value; try { q.setSelectionRange(v.length, v.length); } catch (e) {} }
  }
  // the scoreboard and the lines, with odds for the lineups as they stand
  function parts() {
    var ps = LABELS.map(lineP), known = ps.filter(function (p) { return p != null; });
    var full = TA && TB && known.length === LABELS.length && known.length > 0;
    var mc = full ? TM.matchChance(known) : null, aw = mc ? Math.round(100 * mc.w) : null;
    function half(side) {
      var ex = mc ? (side === 'a' ? mc.ex : LABELS.length - mc.ex) : null, fav = aw != null && (side === 'a' ? aw > 50 : aw < 50);
      return '<div class="pr-h2' + (fav ? ' fav' : '') + '">' + teamBtn(side) + (ex != null ? '<div class="pr-xn">' + ex.toFixed(1) + '</div><div class="pr-xl">lines expected</div>' : '') + '</div>';
    }
    var foot = aw != null ? '<div class="pr-ft">' + (aw === 50 ? '<span class="wf">50%</span>' : TM.winTag(aw > 50 ? aw : 100 - aw, aw > 50, true)) + '</div>' : '';
    var band = '<div class="pr-sb' + (mc ? '' : ' bare') + '">' + half('a') + half('b') + '<div class="pr-med">vs</div>' + foot + '</div>';
    function mid(l) {
      var p = ps[LABELS.indexOf(l)], h = '<span class="ln ln-' + esc(l) + '">' + esc(l) + '</span>';
      if (p != null) { var hp = Math.round(100 * p); h += hp === 50 ? '<span class="wf">50%</span>' : TM.winTag(hp > 50 ? hp : 100 - hp, hp > 50, true); }
      return h;
    }
    function col(side, l) {
      if (!(side === 'a' ? TA : TB)) return '';
      var h = '', fl = flags(side, l), n = slots(l);
      for (var j = 0; j < n; j++) h += playerSel(side, l, j, fl.box[j]);
      fl.notes.forEach(function (x) { h += '<div class="pr-nt pr-nt-' + x[0] + '">' + esc(x[1]) + '</div>'; });
      return h;
    }
    // one grip per line on each team's outer edge (Shirin's pick G1, 2026-12-23)
    function grip(side, l) {
      return (side === 'a' ? TA : TB) && LABELS.length > 1 ? '<span class="pr-gp pr-gp-' + side + '" data-gp="' + side + '~' + esc(l) + '" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i></span>' : '';
    }
    var rows = TA || TB ? '<div class="pr-rows">' + LABELS.map(function (l) {
      return '<div class="pr-row" data-l="' + esc(l) + '"><div class="pr-sd">' + col('a', l) + '</div><div class="pr-md">' + mid(l) + '</div><div class="pr-sd">' + col('b', l) + '</div>' + grip('a', l) + grip('b', l) + '</div>';
    }).join('') + '</div>' : '';
    return { band: band, rows: rows, mid: mid, col: col };
  }

  // ---------- the two teams' own matches against each other, league and playoffs (Shirin, 2026-12-21)
  function headToHead() {
    if (!TA || !TB || TA.x.st !== TB.x.st || TA.x.y !== TB.x.y || TA.x.s !== TB.x.s) return '';
    var D = TA.D, a = TA.T.t, b = TB.T.t, rows = [], w = 0, l = 0;
    function sideTeam(m, k) {
      if (!m.x) return k === 'h' ? m.h : m.a;
      var C = D.champs[m.x], row = C && C.teams[k === 'h' ? m.hk : m.ak];
      return row ? row.t || row.r : null;
    }
    Object.keys(D.matches).forEach(function (mid) {
      var m = D.matches[mid], h = sideTeam(m, 'h'), aw = sideTeam(m, 'a');
      if (!m.r || !((h === a && aw === b) || (h === b && aw === a))) return;
      var home = h === a, r = m.r, won = r[2] === (home ? 'h' : 'a');
      if (won) w++; else l++;
      rows.push([m.d, mid, !home]);
    });
    if (!rows.length) return '';
    rows.sort(function (x, y) { return dk(y[0]) - dk(x[0]); });
    var rec = w > l ? esc(TA.T.n) + ' ' + w + '–' + l : l > w ? esc(TB.T.n) + ' ' + l + '–' + w : 'Even ' + w + '–' + l;
    return '<div class="mtop pr-hhs"><div class="mtt"><h2>Head to head</h2><span class="mrec">' + rec + '</span></div></div>' +
      // the league schedule's rows: tap one to open its lines in place (Shirin, 2026-12-21)
      // sides follow the page: the left team picked up top is always on the left here (Shirin, 2026-12-21)
      '<div class="card pr-hhc">' + TM.matchList(leftFirst(D, rows), rows.map(function (r) { return r[1]; }), { noHA: 1, dateCol: 1, pill: 1 }) + '</div>';
  }
  // a copy of D where each listed match the left team played away is turned around (home <-> away), so the list's
  // left column is always the left team. Set scores are winner-first, so they stay; who won flips.
  function leftFirst(D, rows) {
    var fw = function (w) { return w === 'h' ? 'a' : w === 'a' ? 'h' : w; }, ms = {};
    rows.forEach(function (r) {
      var m = D.matches[r[1]];
      if (!r[2]) { ms[r[1]] = m; return; }
      var o = {};
      for (var k in m) o[k] = m[k];
      o.h = m.a; o.a = m.h; o.hn = m.an; o.an = m.hn; o.hk = m.ak; o.ak = m.hk;
      if (m.r) o.r = [m.r[1], m.r[0], fw(m.r[2])];
      if (m.tb) o.tb = [m.tb[1], m.tb[0], m.tb[3], m.tb[2]];
      o.lines = (m.lines || []).map(function (l) {
        var c = {};
        for (var k in l) c[k] = l[k];
        c.h = l.a; c.a = l.h; c.w = fw(l.w);
        if (l.p != null) c.p = 100 - l.p;
        return c;
      });
      ms[r[1]] = o;
    });
    var D2 = Object.create(D);
    D2.matches = Object.create(D.matches);
    for (var id in ms) D2.matches[id] = ms[id];
    return D2;
  }
  function dk(d) { var m = /(\d+)\/(\d+)\/(\d+)/.exec(d || ''); return m ? +m[3] * 10000 + +m[1] * 100 + +m[2] : 0; }

  // ---------- drag a line by its grip to swap it with another line of the same team (Shirin, 2026-12-23)
  // The lineup is swapped live while dragging, so whoever you're over is already in your old spot and the odds are the
  // new ones; dropping anywhere else puts it all back. A singles player trades with the one doubles player they're
  // over, and a doubles line over a singles line trades only the player over it.
  var DR = null;
  function slots(l) { return l.charAt(0) === 'S' ? 1 : 2; }
  function sideLU(side, v) { if (v) { if (side === 'a') LA = v; else LB = v; } return side === 'a' ? LA : LB; }
  function dragCls(side, l, j) {
    if (!DR || !DR.on || DR.side !== side) return '';
    var k = l + '~' + j;
    return DR.gap[k] ? 'pr-gap' : DR.moved[k] ? 'pr-mv' : '';
  }
  // [from slot, to slot] pairs for a drop on line `to`; j is the player involved when a singles line is
  function pairsFor(from, to, j) {
    if (slots(from) === slots(to)) return slots(from) === 1 ? [[from + '~0', to + '~0']] : [[from + '~0', to + '~0'], [from + '~1', to + '~1']];
    return slots(from) === 1 ? [[from + '~0', to + '~' + j]] : [[from + '~' + j, to + '~0']];
  }
  function dragTo(pairs) {
    var key = pairs.map(function (p) { return p.join('>'); }).join();
    if (key === DR.key) return;
    DR.key = key; DR.gap = {}; DR.moved = {};
    var lu = {};
    LABELS.forEach(function (l) { lu[l] = (DR.base[l] || []).slice(); });
    function at(k) { var x = k.split('~'); return [x[0], +x[1]]; }
    pairs.forEach(function (p) {
      var f = at(p[0]), t = at(p[1]), v = lu[f[0]][f[1]];
      lu[f[0]][f[1]] = lu[t[0]][t[1]]; lu[t[0]][t[1]] = v;
      DR.gap[p[1]] = 1; DR.moved[p[0]] = p[1];
    });
    if (!pairs.length) for (var j = 0; j < slots(DR.from); j++) DR.gap[DR.from + '~' + j] = 1;
    // only the player who is trading stays in hand; a partner goes back to their own spot
    [].forEach.call(DR.el.children, function (c, i) { c.style.visibility = !pairs.length || DR.moved[DR.from + '~' + i] ? '' : 'hidden'; });
    sideLU(DR.side, lu);
    var PT = parts();
    main.querySelector('.pr-sb').outerHTML = PT.band;
    // the rows are repainted inside their cells: the grip being held has to stay in the page
    [].forEach.call(main.querySelectorAll('.pr-row'), function (r) {
      var l = r.getAttribute('data-l'), sd = r.querySelectorAll('.pr-sd');
      sd[0].innerHTML = PT.col('a', l); sd[1].innerHTML = PT.col('b', l);
      r.querySelector('.pr-md').innerHTML = PT.mid(l);
    });
    // whoever is in hand shows the rating they'll have where they'd land: singles over a singles spot, doubles over a
    // doubles one (Shirin, 2026-12-23)
    [].forEach.call(DR.el.children, function (c, i) {
      var k = DR.from + '~' + i, to = slotEl(DR.side, DR.moved[k] || k).querySelector('.pr-r'), r = c.querySelector('.pr-r');
      if (to && r) r.innerHTML = to.innerHTML;
    });
    Object.keys(DR.moved).forEach(function (k) { slide(slotEl(DR.side, k), DR.box[DR.moved[k]].top - window.scrollY); });
  }
  function slotEl(side, k) { return main.querySelector('.pr-pw[data-ps="p~' + side + '~' + k + '"] .pr-sel'); }
  function calm() { return !Element.prototype.animate || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches); }
  function slide(el, top) {
    if (!el || calm()) return;
    el.animate([{ transform: 'translateY(' + (top - el.getBoundingClientRect().top) + 'px)' }, { transform: 'none' }], { duration: 170, easing: 'ease-out' });
  }
  function dragStart() {
    if (OPEN) { OPEN = ''; delete SEARCH.a; delete SEARCH.b; [].forEach.call(main.querySelectorAll('.pr-ddw'), function (x) { x.remove(); }); }
    DR.on = true; DR.base = sideLU(DR.side); DR.key = null; DR.box = {}; DR.row = {};
    LABELS.forEach(function (l) {
      var top = Infinity, bot = -Infinity;
      for (var j = 0; j < slots(l); j++) {
        var r = slotEl(DR.side, l + '~' + j).getBoundingClientRect();
        DR.box[l + '~' + j] = { top: r.top + window.scrollY, mid: (r.top + r.bottom) / 2 + window.scrollY, left: r.left, w: r.width, h: r.height };
        top = Math.min(top, r.top + window.scrollY); bot = Math.max(bot, r.bottom + window.scrollY);
      }
      DR.row[l] = { top: top, bot: bot };
    });
    var b0 = DR.box[DR.from + '~0'], el = document.createElement('div');
    el.className = 'pr-fl'; el.style.width = b0.w + 'px';
    for (var j = 0; j < slots(DR.from); j++) el.appendChild(slotEl(DR.side, DR.from + '~' + j).cloneNode(true));
    document.body.appendChild(el);
    DR.el = el; DR.dx = DR.x0 - b0.left; DR.dy = DR.y0 - (b0.top - window.scrollY);
    document.documentElement.classList.add('pr-dragging');
    DR.raf = requestAnimationFrame(autoScroll);
  }
  function dragMove() {
    var R = DR.row[DR.from], h = R.bot - R.top, left = DR.x - DR.dx, top = DR.y - DR.dy;
    DR.el.style.transform = 'translate(' + left + 'px,' + top + 'px) rotate(-1deg)';
    var b0 = DR.box[DR.from + '~0'], mid = top + window.scrollY + h / 2, to = null, best = 28;  // up to 28px outside a line still counts
    if (Math.abs(left - b0.left) < b0.w) LABELS.forEach(function (l) {
      var d = Math.max(DR.row[l].top - mid, mid - DR.row[l].bot, 0);
      if (d < best) { best = d; to = l; }
    });
    if (!to || to === DR.from) { dragTo([]); return; }
    var j = 0;
    if (slots(DR.from) < slots(to)) j = Math.abs(DR.box[to + '~0'].mid - mid) <= Math.abs(DR.box[to + '~1'].mid - mid) ? 0 : 1;
    else if (slots(DR.from) > slots(to)) j = mid >= DR.box[to + '~0'].mid ? 0 : 1;  // the one of the pair nearer the singles spot
    dragTo(pairsFor(DR.from, to, j));
  }
  // near the top or bottom of the screen the page scrolls along
  function autoScroll() {
    if (!DR || !DR.on) return;
    var hd = document.querySelector('.tm-hdr'), t = (hd ? hd.getBoundingClientRect().bottom : 0) + 30 - DR.y, b = DR.y - (window.innerHeight - 50), v = t > 0 ? -Math.min(12, t / 4) : b > 0 ? Math.min(12, b / 4) : 0;
    if (v) { var y = window.scrollY; window.scrollBy(0, v); if (window.scrollY !== y) dragMove(); }
    DR.raf = requestAnimationFrame(autoScroll);
  }
  function dragEnd(drop) {
    var d = DR;
    if (!d) return;
    if (!d.on) { DR = null; return; }
    if (!drop) dragTo([]);
    cancelAnimationFrame(d.raf);
    document.documentElement.classList.remove('pr-dragging');
    var held = [], gold = Object.keys(d.moved);
    Object.keys(d.gap).forEach(function (k, i) { var c = d.el.children[gold.length ? +gold[i].split('~')[1] : i]; held.push([k, c.getBoundingClientRect().top]); });
    d.el.remove(); DR = null; render();
    // what was in hand settles into its spot, and the gold of a swap fades
    held.forEach(function (x) { slide(slotEl(d.side, x[0]), x[1]); });
    if (gold.length && !calm()) gold.concat(Object.keys(d.gap)).forEach(function (k) {
      var el = slotEl(d.side, k);
      if (el && !/pr-(er|gn|dup)/.test(el.className)) el.animate([{ backgroundColor: '#FBEBC2', borderColor: '#E6CB87' }, { backgroundColor: '#FFFFFF', borderColor: '#E3DBCD' }], { duration: 900, easing: 'ease-in' });
    });
  }
  main.addEventListener('pointerdown', function (e) {
    var g = e.target.closest('.pr-gp');
    if (!g || DR || e.button) return;
    e.preventDefault();
    var k = g.getAttribute('data-gp').split('~');
    DR = { side: k[0], from: k[1], id: e.pointerId, x0: e.clientX, y0: e.clientY, on: false, gap: {}, moved: {} };
  });
  // iPhones: no long-press selection or page swipe from a grip
  main.addEventListener('touchstart', function (e) { if (e.target.closest('.pr-gp')) e.preventDefault(); }, { passive: false });
  window.addEventListener('pointermove', function (e) {
    if (!DR|| e.pointerId !== DR.id) return;
    DR.x = e.clientX; DR.y = e.clientY;
    if (!DR.on) { if (Math.abs(DR.x - DR.x0) + Math.abs(DR.y - DR.y0) < 5) return; dragStart(); }
    dragMove();
  });
  window.addEventListener('pointerup', function (e) { if (DR && e.pointerId === DR.id) dragEnd(true); });
  window.addEventListener('pointercancel', function (e) { if (DR && e.pointerId === DR.id) dragEnd(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') dragEnd(false); });

  // ---------- events
  main.addEventListener('click', function (e) {
    var pb = e.target.closest('.pr-psel');
    if (pb) { var ok = pb.parentNode.getAttribute('data-ps'); OPEN = OPEN === ok ? '' : ok; render(); return; }
    var pit = e.target.closest('.pr-pi');
    if (pit) {
      var ps = pit.closest('.pr-pw').getAttribute('data-ps').split('~'), lu = ps[1] === 'a' ? LA : LB, l = ps[2], j = +ps[3], v = pit.getAttribute('data-pi');
      lu[l] = (lu[l] || []).slice(); lu[l][j] = v === '' ? null : +v; OPEN = ''; render(); return;
    }
    var tb = e.target.closest('.pr-tsel');
    if (tb) {
      var side = tb.parentNode.getAttribute('data-side');
      OPEN = OPEN === side ? '' : side;
      if (!(side === 'a' ? TA || TB : TB || TA) && !LG) SEARCH[side] = SEARCH[side] || { q: '', res: null };
      render(); return;
    }
    var more = e.target.closest('[data-more]');
    if (more) { SEARCH[more.getAttribute('data-more')] = { q: '', res: null }; render(); return; }
    var it = e.target.closest('.pr-it[data-k]');
    if (it) {
      var sd = it.closest('.pr-tw').getAttribute('data-side');
      S[sd] = it.getAttribute('data-k'); OPEN = ''; delete SEARCH[sd]; hashSet();
      loadTeam(S[sd]).then(function (tm) { setup(sd, tm); render(); });
      return;
    }
  });
  // a dropdown closes on any outside click (Shirin's dropdown rule)
  document.addEventListener('click', function (e) {
    if (OPEN && !e.target.closest('.pr-tw') && !e.target.closest('.pr-pw')) { OPEN = ''; delete SEARCH.a; delete SEARCH.b; render(); }
  });
  main.addEventListener('input', function (e) {
    var q = e.target.getAttribute && e.target.getAttribute('data-q');
    if (q) runSearch(q, e.target.value);
  });
  // and when the page scrolls (Shirin's dropdown rule), unless its search box is open (phones scroll to the keyboard)
  window.addEventListener('scroll', function () { if (OPEN && !main.querySelector('.pr-dd input[data-q]') && !(TM.popTooLong && TM.popTooLong())) { OPEN = ''; render(); } }, { passive: true });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && OPEN) { OPEN = ''; render(); } });
  window.addEventListener('hashchange', function () { var h = hashGet(); if (h.a !== S.a || h.b !== S.b) { S = h; draw(); } });
  draw();
})();
