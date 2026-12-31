/* Tennis Menace: league, playoff, team, match, home and Leagues pages.
   Each page is a small shell; data comes from sitedata/<state>/<year>-<season>.js
   (engine/build_site.py). Design: boards v209 (2026-11-30). */
(function () {
  // Sharks is still a work in progress: a handwritten "beta" (Shirin picked C3, 2026-12-21)
  'use strict';
  var ROOT = document.documentElement.getAttribute('data-root') || '';
  // Home has one address, the bare folder, so a link shared from any visit gets the same preview: phones keep a saved
  // title and icon for each address, and /index.html still showed the old ones (Shirin, 2026-12-29)
  var HOME = ROOT || './';
  if (/^http/.test(location.protocol) && /\/index\.html$/.test(location.pathname)) history.replaceState(history.state, '', location.pathname.slice(0, -10) + location.search + location.hash);
  var TM = window.TM = window.TM || {};
  var Q = new URLSearchParams(location.search);
  var SEAS = ['winter', 'spring', 'summer', 'fall'];
  var DIVN = { W: 'Women', M: 'Men', X: 'Mixed' };

  // ---------- data loading (script tags work on every host, even file://)
  var cache = {}, waiting = {};
  TM.season = function (d) { var k = d.state.toLowerCase() + '/' + d.year + '-' + d.season; cache[k] = d; };
  TM.index = function (d) { cache[d.state.toLowerCase() + '/index'] = d; };
  TM.people = function (d) { cache._people = d; };
  TM.rosters = function (d) { cache[d.state.toLowerCase() + '/rosters'] = d; };
  TM.xp = function (d) {
    // NorCal: keep the picked area's lines; section-wide flights and playoffs (no area) stay in every area (Shirin, 2026-12-17)
    var a = hasAreas(d.state) ? areaCur(d.state) : '';
    if (a) d.R = d.R.filter(function (r) { var m = d.M[r[0]]; return !m[6] || m[6] === a; });
    cache[d.state.toLowerCase() + '/xp-' + d.year] = d;
  };
  function load(path) {
    if (cache[path]) return Promise.resolve(cache[path]);
    if (waiting[path]) return waiting[path];
    return (waiting[path] = new Promise(function (res) {
      var s = document.createElement('script');
      // Data files change on every deploy but keep their names, and phones kept serving a saved
      // copy for hours (Shirin, 2026-12-03: Tamara Vargas missing from search in a new tab).
      // A query that changes every 5 minutes makes browsers and the CDN fetch a fresh copy.
      s.src = ROOT + 'sitedata/' + path + '.js?t=' + Math.floor(Date.now() / 300000);
      s.onload = function () { res(cache[path] || cache._people || null); };
      s.onerror = function () { res(null); };
      document.head.appendChild(s);
    }));
  }
  TM.load = load;
  // sitedata/<st>/schedule.js: the Schedule page (assets/schedule.js) and league pages' playoff dates
  TM.SCH = {};
  TM.schedule = function (d) { TM.SCH[d.state.toLowerCase()] = d; };

  // ---------- small helpers
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function dk(d) { var m = /(\d+)\/(\d+)\/(\d+)/.exec(d || ''); return m ? +m[3] * 10000 + +m[1] * 100 + +m[2] : 0; }
  // dates this calendar year drop the year (11/14); older ones keep it (10/26/25). Decided in the browser,
  // so it stays right after Jan 1 (Shirin, 2026-12-02)
  var THIS_YY = new Date().getFullYear() % 100;
  function mdy(d) { var m = /(\d+)\/(\d+)\/(\d+)/.exec(d || ''); if (!m) return d || ''; var yy = +m[3] % 100; return (+m[1]) + '/' + (+m[2]) + (yy === THIS_YY ? '' : '/' + String(yy).padStart(2, '0')); }
  TM.mdy = mdy;
  function md(d) { var m = /(\d+)\/(\d+)\//.exec(d || ''); return m ? (+m[1]) + '/' + (+m[2]) : (d || ''); }
  function ord(n) { var s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); }
  function wl(a, b) { return a + '–' + b; }
  function initials(n) { var w = String(n || '').trim().split(/\s+/); while (w.length > 2 && /^(jr|sr|ii|iii|iv|v|vi)\.?$/i.test(w[w.length - 1])) w.pop(); return w.length > 1 ? w[0][0] + '. ' + w[w.length - 1] : n; }
  function f3(x) { return Math.abs(x).toFixed(3).replace(/^0/, ''); }
  function f2(x) { return x == null ? '' : (+x).toFixed(2); }
  TM.esc = esc; TM.mdy = mdy; TM.md = md;

  var CHEV = function (c) { return '<svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="' + (c || 'currentColor') + '" stroke-width="1.5" fill="none"/></svg>'; };
  var TRI = function (open) { return '<svg width="10" height="10" viewBox="0 0 10 10" aria-hidden="true" style="transform:rotate(' + (open ? 90 : 0) + 'deg)"><path d="M2 1L9 5 2 9Z" fill="#8E978B"/></svg>'; };
  var DELTA = function (d) {
    if (d == null) return '';
    if (Math.abs(d) < 0.0005) return '<span class="rt">±0</span>';
    var up = d > 0;
    return '<span class="dl ' + (up ? 'up' : 'dn') + '"><svg width="9" height="8" viewBox="0 0 8 7" aria-hidden="true" style="transform:rotate(' + (up ? 0 : 180) + 'deg)"><path d="M4 0.5L7.5 6.5H0.5Z" fill="currentColor"/></svg>' + f3(d) + '</span>';
  };
  TM.delta = DELTA;

  // level chips: gender ombré ramps (boards' GBG/GFG)
  var GBG = { W: [['#EDD4DF', '#E9C9D7'], ['#DB99B8', '#D27FA6'], ['#C66E9B', '#B84A82'], ['#A85685', '#922C67'], ['#8B4A73', '#6E1D50'], ['#6E415E', '#4A1236']],
              M: [['#D4DFEE', '#C9D7EA'], ['#99B5DD', '#7FA3D4'], ['#658FC8', '#3F73BA'], ['#5179AB', '#255796'], ['#48658F', '#1A3F73'], ['#405372', '#10284F']] };
  var GFG = { W: ['#6E2A4C', '#4A1232', '#FFF', '#FFF', '#FFF', '#FFF'], M: ['#23426A', '#0F2A4E', '#FFF', '#FFF', '#FFF', '#FFF'] };
  // mixed level chips (Shirin's pick B2, 2026-12-03): pink -> violet -> blue at every level, deepening from 5.5 to 9.5;
  // whole levels sit between their neighbors, 5.0 and below take 5.5's colors; dark text through 6.5, white from 7.0
  var XST = [['#F2C4D8', '#DCC6F0', '#C2D6F2'], ['#EE8DB8', '#B795EC', '#8DB3EE'], ['#E35E9C', '#9A68E0', '#5E8FE3'],
             ['#C93D82', '#7D49CC', '#3D6FD0'], ['#A8286C', '#6330B0', '#2A55B4']];
  function hexMix(a, b, t) {
    var p = parseInt(a.slice(1), 16), q = parseInt(b.slice(1), 16);
    return '#' + [16, 8, 0].map(function (s) { var v = Math.round(((p >> s) & 255) * (1 - t) + ((q >> s) & 255) * t).toString(16); return v.length < 2 ? '0' + v : v; }).join('');
  }
  function xStops(x) {
    var f = Math.min(4, Math.max(0, x - 5.5)), i = Math.floor(f), t = f - i;
    return t ? XST[i].map(function (c, k) { return hexMix(c, XST[i + 1][k], t); }) : XST[i].slice();
  }
  function xStyle(x) {
    var c = xStops(x);
    return 'background:linear-gradient(90deg,' + c[0] + ',' + c[1] + ',' + c[2] + ');color:' + (x < 7 ? '#3E2D58' : '#FFF');
  }
  function lvStyle(level, div) {
    var x = parseFloat(level), i;
    if (isNaN(x)) return 'background:#ECE8DC;color:#3F4A40';  // unknown level ("?"): a plain chip, never a crash
    if (div === 'X') return xStyle(x);
    // combo levels (6.0-10.0) sit on the same ramp as their average single level: 9.0 = 4.5's shade, so the darkest
    // (5.0) stays for the rare 10.0 (Shirin, 2026-12-08: 9.0 was too dark)
    if (x > 5) x = x / 2;
    i = Math.round((Math.min(5, Math.max(2.5, x)) - 2.5) * 2);
    var g = GBG[div === 'M' ? 'M' : 'W'][i];
    return 'background:linear-gradient(135deg,' + g[0] + ' 0%,' + g[1] + ' 100%);color:' + GFG[div === 'M' ? 'M' : 'W'][i];
  }
  function lvChip(level, div, href) {
    var tag = href ? 'a href="' + esc(href) + '"' : 'span';
    return '<' + tag + ' class="lv" style="' + lvStyle(level, div) + '">' + esc(level) + '</' + (href ? 'a' : 'span') + '>';
  }
  // Tri-Level flight = ONE calm pill showing the range (Shirin's picks C1 + C2, 2026-12-01): a soft blend of the three
  // levels' colors eased toward white (low 65%, middle 45%, top 42%), one text color, medium weight
  function tint(hex, t) {
    var n = parseInt(hex.slice(1), 16), c = [n >> 16, (n >> 8) & 255, n & 255];
    return '#' + c.map(function (v) { var x = Math.round(v + (255 - v) * t).toString(16); return x.length < 2 ? '0' + x : x; }).join('');
  }
  // "Brighter" Tri pill (Shirin's pick B, 2026-12-03): less white, saturation x1.35, white text
  function sat(hex, k) {
    var n = parseInt(hex.slice(1), 16), r = (n >> 16) / 255, g = ((n >> 8) & 255) / 255, b = (n & 255) / 255;
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, h = 0, s = 0, d = mx - mn;
    if (d) {
      s = l <= .5 ? d / (mx + mn) : d / (2 - mx - mn);
      h = mx === r ? (g - b) / d : mx === g ? 2 + (b - r) / d : 4 + (r - g) / d;
      h = (h / 6) % 1; if (h < 0) h += 1;
    }
    s = Math.min(1, s * k);
    var q = l <= .5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
    var f = function (t) { t = ((t % 1) + 1) % 1; return t < 1 / 6 ? p + (q - p) * t * 6 : t < .5 ? q : t < 2 / 3 ? p + (q - p) * (2 / 3 - t) * 6 : p; };
    return '#' + [f(h + 1 / 3), f(h), f(h - 1 / 3)].map(function (v) { var x = Math.floor(v * 255 + .5).toString(16); return x.length < 2 ? '0' + x : x; }).join('');
  }
  function triChips(level, div, href) {
    var ls = String(level).split('/');
    if (ls.length < 2) return ls.map(function (l) { return lvChip(l, div, href); }).join('');
    if (div === 'X') {  // mixed Tri-Level: one pill on the mixed pink-to-blue ramp at the middle level, eased toward white
      var xm = xStops(parseFloat(ls[ls.length >> 1]));
      var xt = href ? 'a href="' + esc(href) + '"' : 'span';
      return '<' + xt + ' class="lv lvt" style="background:linear-gradient(90deg,' + tint(xm[0], .45) + ' 0%,' + tint(xm[1], .45) + ' 50%,' + tint(xm[2], .45) + ' 100%);color:#3E2D58">' +
        esc(ls[0]) + '\u2013' + esc(ls[ls.length - 1]) + '</' + (href ? 'a' : 'span') + '>';
    }
    var G = GBG[div === 'M' ? 'M' : 'W'];
    var ix = function (l) { return Math.round((Math.min(5, Math.max(2.5, parseFloat(l))) - 2.5) * 2); };
    var lo = ix(ls[0]), mid = ix(ls[ls.length >> 1]), hi = ix(ls[ls.length - 1]);
    var bg = 'linear-gradient(90deg,' + sat(tint(G[lo][1], .30), 1.35) + ' 0%,' + sat(tint(G[mid][1], .18), 1.35) + ' 50%,' + sat(tint(G[hi][1], .10), 1.35) + ' 100%)';
    var nums = esc(ls[0]) + '\u2013' + esc(ls[ls.length - 1]);  // range only, C2 (Shirin, 2026-12-01)
    var tag = href ? 'a href="' + esc(href) + '"' : 'span';
    return '<' + tag + ' class="lv lvt" style="background:' + bg + ';color:#fff">' + nums + '</' + (href ? 'a' : 'span') + '>';
  }
  TM.lvChip = lvChip; TM.triChips = triChips;
  // line chips always go S1, S2, D1, D2, D3 (then D4, D5), whatever the counts (Shirin, 2026-12-07)
  function lineOrder(a, b) {
    var ka = (/^S/i.test(a) ? 0 : 1) * 100 + (parseInt(String(a).replace(/\D/g, ''), 10) || 0), kb = (/^S/i.test(b) ? 0 : 1) * 100 + (parseInt(String(b).replace(/\D/g, ''), 10) || 0);
    return ka - kb || (a < b ? -1 : a > b ? 1 : 0);
  }
  function lnChip(l) { return '<span class="ln ln-' + esc(l) + '">' + esc(l) + '</span>'; }
  TM.lnChip = lnChip;
  // win chance (Shirin's W1, 2026-12-19): the arrow points at whoever won, with the chance they had going in;
  // an expected win stays plain grey, a surprise (under 50%) gets a small gold bolt and dark text
  var WC_L = '<svg class="wa" viewBox="0 0 7 9" aria-hidden="true"><path d="M5.5 1L1.5 4.5 5.5 8"/></svg>';
  var WC_R = '<svg class="wa" viewBox="0 0 7 9" aria-hidden="true"><path d="M1.5 1L5.5 4.5 1.5 8"/></svg>';
  var WC_BOLT = '<svg class="wb" viewBox="0 0 12 12" aria-hidden="true"><path d="M6.8 0.5L2 7h3.2L4.6 11.5 10 4.8H6.6z"/></svg>';
  function winTag(pct, left, plain) {
    if (pct == null) return '';
    var up = !plain && pct < 50;
    // a hidden copy of the bolt on the far side keeps a surprise centered like the rest (Shirin, 2026-12-22: arrow + number
    // centered as before; only the bolt pushed it off center)
    var g = up ? '<span class="wg" aria-hidden="true">' + WC_BOLT + '</span>' : '';
    return '<span class="wf' + (up ? ' up' : '') + (left ? '' : ' wr') + '">' + (up ? WC_BOLT : '') + (left ? WC_L + pct + '%' : pct + '%' + WC_R) + g + '</span>';
  }
  TM.winTag = winTag;
  // team list (Shirin's round 21, 2026-12-21): the opponent's chance beside its name, no arrow:
  // "vs DTC2 62% fav" = DTC2 is the favorite, "41% dog" = the underdog
  // the odds open Team matchups for the two teams, the first one on the left (Shirin, 2026-12-21)
  function oddsUrl(D, a, b) {
    var k = function (t) { return [ST, D.year, D.season, t].join('~'); };
    return ROOT + 'team-matchups.html#a=' + k(a) + '&b=' + k(b);
  }
  // a start time not posted yet shows nothing, not "TBD" (Shirin, 2026-12-22)
  // nor does a played match: its start time no longer matters
  function mTime(m) { return m.t && m.t !== 'TBD' && !m.r ? m.t : ''; }
  // split starts ("11am / 12:30pm": two lines, then two more) stack, so the time column stays narrow (2026-12-22)
  function mTimeH(m) { return esc(mTime(m)).replace(' / ', '<br>'); }
  // C3 (Shirin's pick, round 30, 2026-12-22): grey at 50%, turning red as the odds drop and green as they rise
  function oddsInk(c) {
    var mix = Math.round(100 * Math.pow(Math.min(1, Math.abs(c - 50) / 42), 0.65));
    return 'color:color-mix(in oklab, ' + (c < 50 ? '#C4161C' : '#0B7A33') + ' ' + mix + '%, #7D776C)';
  }
  // a played match's odds going in, for the home team: from the lines that have one, at everyone's rating before it
  function goingIn(m) {
    var lp = (m.lines || []).filter(function (l) { return l.p != null; });
    return m.r && lp.length ? Math.round(100 * matchChance(lp.map(function (l) { return l.p / 100; })).w) : null;
  }
  // the same on a team's own list, for that team: the match page's blue, so grey, red and green only ever mean odds still
  // to come; the bolt marks an upset either way, a win under 50% or a loss over it (T1a, Shirin's pick, round 34, 2026-12-22)
  function wentIn(m, home) {
    var c = goingIn(m); if (c == null) return '';
    if (!home) c = 100 - c;
    var won = m.r[2] === (home ? 'h' : 'a'), lost = m.r[2] === (home ? 'a' : 'h');
    return '<span class="wf fvx">' + ((won && c < 50) || (lost && c > 50) ? WC_BOLT : '') + c + '%</span>';
  }
  function favTag(D, m, home) {
    if (m.fp == null) return '';
    var c = home ? m.fp : 100 - m.fp;  // fp is the home team's chance; this column is this page's team's own (Shirin, 2026-12-22)
    return '<a class="wf fvx" style="' + oddsInk(c) + '" href="' + esc(oddsUrl(D, home ? m.h : m.a, home ? m.a : m.h)) + '">' + c + '%</a>';
  }
  // Matchups umbrella: Players | Teams tabs beside the title (Shirin picked M2, 2026-12-21)
  TM.muHead = function (k) {
    return '<div class="mu-top"><h1 class="mu-h">Matchups</h1><span class="tabs mu-tabs"><a class="xtb' + (k === 'p' ? ' on' : '') + '" href="matchups.html">Players</a><a class="xtb' + (k === 't' ? ' on' : '') + '" href="team-matchups.html">Teams</a></span></div>';
  };
  // profile rows are drawn by pview.js before this file loads: they leave the chance in data-wc for us to draw
  function fillWin(root) {
    Array.prototype.forEach.call((root || document).querySelectorAll('.wfr[data-wc]'), function (el) {
      el.innerHTML = winTag(+el.getAttribute('data-wc'), el.getAttribute('data-wl') === '1', el.getAttribute('data-wp') === '1');
      el.removeAttribute('data-wc');
    });
  }
  TM.fillWin = fillWin;
  fillWin(document);
  document.addEventListener('DOMContentLoaded', function () { fillWin(document); });
  // chance to win the match from its lines' chances: Poisson-binomial, a 2–2 split counts as half
  function matchChance(ps) {
    var dist = [1];
    ps.forEach(function (p) {
      var n = []; for (var k = 0; k <= dist.length; k++) n.push(0);
      dist.forEach(function (v, k) { n[k] += v * (1 - p); n[k + 1] += v * p; });
      dist = n;
    });
    var N = ps.length, w = 0, ex = 0;
    dist.forEach(function (v, k) { if (2 * k > N) w += v; else if (2 * k === N) w += v / 2; ex += k * v; });
    return { w: w, ex: ex };
  }
  TM.matchChance = matchChance;
  var CMP_ICON = '<svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 5h10M9 2l3 3-3 3M14 11H4M7 8l-3 3 3 3" stroke="currentColor" stroke-width="1.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  function cmpLink(href) { return '<span class="cmp-div"></span><a class="cmp-go" href="' + esc(ROOT + href) + '">' + CMP_ICON + 'Compare</a>'; }
  // a line's chance from engine shIQ (people.js [7]): a pair is the mean of its two. Same curves as the season
  // pages' line "p" (engine/build_site.py XP_SLOPE_* / XP_FLOOR_*; keep in step)
  // a mixed line's chance (engine/mxq.py PCT; keep in step): each side's internal mxQ sum, half the gap, plus 0.2
  // per NTRP level the man is above the woman; the curve sharpens with the fewest mixed lines anyone has played.
  // a / b: [[mxQ, lines, level, gender], ...] per pair
  TM.mixedChance = function (a, b) {
    function sum(s) { return s[0][0] + s[1][0]; }
    function manAbove(s) {
      if (s[0][3] && s[1][3] && s[0][3] !== s[1][3] && s[0][2] && s[1][2]) { var m = s[0][3] === 'M' ? s[0] : s[1], w = m === s[0] ? s[1] : s[0]; return m[2] - w[2]; }
      return 0;
    }
    var gap = (sum(a) - sum(b)) / 2 + 0.2 * (manAbove(a) - manAbove(b)) / 2;
    var n = Math.min.apply(null, a.concat(b).map(function (x) { return x[1] || 0; }));
    var slope = 1.47 * (2 + 2.5 * (1 - Math.exp(-n / 3))), floor = 0.073;
    return floor + (1 - 2 * floor) / (1 + Math.exp(-slope * gap));
  };
  TM.lineChance = function (a, b) {
    var s = a.length === 1, mean = function (v) { return v.reduce(function (x, y) { return x + y; }, 0) / v.length; };
    var slope = s ? 4.04 : 4.21, floor = s ? 0.035 : 0.01;
    return floor + (1 - 2 * floor) / (1 + Math.exp(-slope * (mean(a) - mean(b))));
  };

  // ---------- follow stars (saved in this browser)
  var FKEY = 'tmFollow1';
  function follows() { try { return JSON.parse(localStorage.getItem(FKEY)) || []; } catch (e) { return []; } }
  function saveFollows(a) { try { localStorage.setItem(FKEY, JSON.stringify(a)); } catch (e) {} }
  // a followed player whose second record was joined to their real one keeps the follow, now under the real page
  // (sitedata/moved.js {old id: [page, id, name]}; Shirin, 2026-12-29: John Shook had two pages). Old ids start "x:".
  TM.moved = function (o) { cache.moved = o; };
  function moveFollows() {
    if (!follows().some(function (f) { return f.pid && (/^x:/.test(f.pid) || /-\d+\.html$/.test(f.page || '')); })) return Promise.resolve();
    return load('moved').then(function () {
      var mv = cache.moved || {}, seen = {}, hit = 0;
      var a = follows().map(function (f) {
        var to = mv[f.pid]; if (!to || to[0] === f.page) return f;
        hit++; return Object.assign({}, f, { id: 'p:' + to[0].replace(/^players\/(nv\/)?|\.html$/g, ''), page: to[0], pid: to[1], n: to[2] });
      }).filter(function (f) { return seen[f.id] ? false : (seen[f.id] = 1); });
      if (hit) saveFollows(a);
    });
  }
  function isFollowed(id) { return follows().some(function (f) { return f.id === id; }); }
  function toggleFollow(item) {
    var a = follows(), i = a.findIndex(function (f) { return f.id === item.id; });
    if (i >= 0) a.splice(i, 1); else a.push(item);
    saveFollows(a); return i < 0;
  }
  function starSvg(on, size) {
    size = size || 22;
    return '<svg width="' + size + '" height="' + size + '" viewBox="0 0 24 24" aria-hidden="true"><defs><linearGradient id="sf" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#F3E2AE"/><stop offset="1" stop-color="#DDB866"/></linearGradient><linearGradient id="ss" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#E2C47E"/><stop offset="1" stop-color="#B98F3A"/></linearGradient></defs>' +
      '<path d="M12 2.8l2.75 5.57 6.15.9-4.45 4.33 1.05 6.12L12 16.83l-5.5 2.89 1.05-6.12L3.1 9.27l6.15-.9z" fill="' + (on ? 'url(#sf)' : 'none') + '" stroke="' + (on ? 'url(#ss)' : '#8E978B') + '" stroke-width="1.4" stroke-linejoin="round"/></svg>';
  }
  TM.starButton = function (item, size) {
    return '<button class="star" type="button" data-follow="' + esc(JSON.stringify(item)) + '" aria-label="' + (isFollowed(item.id) ? 'On your homepage. Click to unfollow' : 'Follow: show on your homepage') + '">' + starSvg(isFollowed(item.id), size) + '</button>';
  };
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-follow]');
    if (!b) return;
    e.preventDefault(); e.stopPropagation();
    var item = JSON.parse(b.getAttribute('data-follow'));
    var on = toggleFollow(item);
    b.innerHTML = starSvg(on, b.querySelector('svg') ? +b.querySelector('svg').getAttribute('width') : 22);
    b.setAttribute('aria-label', on ? 'On your homepage. Click to unfollow' : 'Follow: show on your homepage');
    if (b.closest('.fc') && !on) { var fe = b.closest('#fol'); b.closest('.fc').remove(); if (fe) capFol(fe); }
  });

  // ---------- menus (filter pills)
  document.addEventListener('click', function (e) {
    var p = e.target.closest && e.target.closest('.pill[data-menu], .gpill[data-menu], .tm-bm[data-menu], .tm-pm[data-menu]');
    document.querySelectorAll('.menu').forEach(function (m) { if (!p || m !== p.querySelector('.menu')) m.hidden = true; });
    if (p && !e.target.closest('.menu')) { var m = p.querySelector('.menu'); if (m) { m.hidden = !m.hidden; if (!m.hidden) fitMenu(m); } }
  });
  // ---------- every dropdown and popover closes when the page scrolls (Shirin's drop-down rule, 2026-12-04): menus,
  // the Section/State maps, search suggestions. Scrolling inside an open list doesn't; small nudges (a phone keyboard
  // opening) don't either.
  var openY = window.scrollY;
  function markOpen() { openY = window.scrollY; }
  document.addEventListener('click', markOpen, true);
  document.addEventListener('focusin', markOpen, true);
  document.addEventListener('input', markOpen, true);
  function closeAll() {
    document.querySelectorAll('.menu:not([hidden])').forEach(function (m) { m.hidden = true; });
    document.querySelectorAll('[aria-expanded="true"]:not(.tb)').forEach(function (b) {  // in-card toggles (team summary buttons) aren't popups
      b.setAttribute('aria-expanded', 'false');
      if (/▴/.test(b.textContent) && !b.children.length) b.textContent = b.textContent.replace('▴', '▾');
    });
    var pp = document.querySelector('.mp-pop'); if (pp) pp.remove();
    document.querySelectorAll('.tm-sugg:not([hidden])').forEach(function (g) { g.hidden = true; });
  }
  TM.closePopups = closeAll;
  // one dropdown at a time: opening any menu (filter pills, Columns, the site menu, Section/State) closes the others.
  // Capture phase, so a menu whose own handler stops the click still closes the rest (Shirin, 2026-12-04)
  document.addEventListener('click', function (e) {
    var t = e.target;
    if (!t || !t.closest || t.closest('.menu, .mp-pop, .tm-sugg')) return;  // a click inside an open list
    var trig = t.closest('.pill[data-menu], .gpill, .tm-bm[data-menu], [aria-haspopup], .colbtn, .dpill, .tm-pm[data-menu]');  // .dpill: the directory's Gender/Rating/Special pills
    var ac = trig && trig.getAttribute('aria-controls');  // a trigger whose menu sits elsewhere names it (e.g. the directory's All time picker)
    var own = trig ? ((ac && document.getElementById(ac)) || trig.querySelector('.menu') || (trig.parentNode && trig.parentNode.querySelector(':scope > .menu'))) : null;
    document.querySelectorAll('.menu:not([hidden])').forEach(function (m) { if (m !== own) m.hidden = true; });
    document.querySelectorAll('[aria-expanded="true"]:not(.tb)').forEach(function (b) {  // in-card toggles (team summary buttons) aren't popups
      if (b === trig) return;
      b.setAttribute('aria-expanded', 'false');
      if (/▴/.test(b.textContent) && !b.children.length) b.textContent = b.textContent.replace('▴', '▾');
    });
    if (!(trig && trig.classList.contains('gpill'))) { var pp = document.querySelector('.mp-pop'); if (pp) pp.remove(); }
    if (!t.closest('.tm-search-box, .tm-search, input')) document.querySelectorAll('.tm-sugg:not([hidden])').forEach(function (g) { g.hidden = true; });
  }, true);
  // a scroll that starts ON an open dropdown (finger or wheel over it) keeps it open, e.g. scrolling down to
  // the Bay Area close-up of the NorCal map on a phone (Shirin, 2026-12-17)
  var gestIn = false, POPS = '.mp-pop, .menu:not([hidden]), .tm-sugg:not([hidden])';
  // an open dropdown too long for the screen stays open while the page scrolls, so you can scroll to the rest of it;
  // it still closes on an outside tap or a second tap of its trigger (Shirin, 2026-12-21)
  TM.popTooLong = function () {
    var long = false;
    document.querySelectorAll(POPS + ', .pr-dd').forEach(function (el) {
      var r = el.getBoundingClientRect();
      if (r.height && (el._tooLong || r.bottom > window.innerHeight + 1 || r.top < 0)) { el._tooLong = true; long = true; }
    });
    return long;
  };
  function gest(e) { gestIn = !!(e.target && e.target.closest && e.target.closest(POPS)); }
  document.addEventListener('touchstart', gest, { passive: true, capture: true });
  document.addEventListener('wheel', gest, { passive: true, capture: true });
  document.addEventListener('mousedown', gest, { capture: true });
  window.addEventListener('scroll', function (e) {
    var t = e.target;
    if (t && t.nodeType === 1 && t !== document.scrollingElement) return;  // a list or box scrolling inside the page
    if (gestIn) { openY = window.scrollY; return; }
    if (Math.abs(window.scrollY - openY) < 24) return;
    if (TM.popTooLong()) return;
    closeAll();
  }, { passive: true, capture: true });

  // ---------- Section / State map pickers (Shirin, 2026-11-27 board MapPickers; 2026-12-02 build)
  // The Section pill opens a US map of the USTA sections; a section with data opens its states' map.
  // Picking a state there is an explicit pick: it saves the state and goes to that state's Home.
  var SEC_STATES = { 'New England': 'Connecticut, Maine, Massachusetts, New Hampshire, Rhode Island, Vermont', 'Eastern': 'New York, northern New Jersey',
    'Middle States': 'Pennsylvania, Delaware, southern New Jersey', 'Mid-Atlantic': 'Virginia, Maryland, D.C., West Virginia',
    'Southern': 'Alabama, Arkansas, Georgia, Kentucky, Louisiana, Mississippi, North Carolina, South Carolina, Tennessee', 'Florida': 'Florida',
    'Midwest': 'Illinois, Indiana, Michigan, Ohio, Wisconsin', 'Northern': 'Minnesota, North Dakota, South Dakota', 'Missouri Valley': 'Iowa, Kansas, Missouri, Nebraska, Oklahoma',
    'Texas': 'Texas', 'Southwest': 'Arizona, New Mexico', 'Intermountain': 'Colorado, Idaho, Montana, Nevada, Utah, Wyoming',
    'Pacific Northwest': 'Washington, Oregon, Alaska', 'Hawaii Pacific': 'Hawaii', 'Northern California': 'Northern California', 'Southern California': 'Southern California' };
  var SEC_ABBR = { Connecticut: 'CT', Maine: 'ME', Massachusetts: 'MA', 'New Hampshire': 'NH', 'Rhode Island': 'RI', Vermont: 'VT', 'New York': 'NY', 'New Jersey': 'NJ',
    Pennsylvania: 'PA', Delaware: 'DE', Virginia: 'VA', Maryland: 'MD', 'West Virginia': 'WV', Alabama: 'AL', Arkansas: 'AR', Georgia: 'GA', Kentucky: 'KY', Louisiana: 'LA',
    Mississippi: 'MS', 'North Carolina': 'NC', 'South Carolina': 'SC', Tennessee: 'TN', Illinois: 'IL', Indiana: 'IN', Michigan: 'MI', Ohio: 'OH', Wisconsin: 'WI', Minnesota: 'MN',
    'North Dakota': 'ND', 'South Dakota': 'SD', Iowa: 'IA', Kansas: 'KS', Missouri: 'MO', Nebraska: 'NE', Oklahoma: 'OK', Arizona: 'AZ', 'New Mexico': 'NM', Colorado: 'CO', Idaho: 'ID',
    Montana: 'MT', Nevada: 'NV', Utah: 'UT', Wyoming: 'WY', Washington: 'WA', Oregon: 'OR', Alaska: 'AK' };
  // areas outside Intermountain and the USTA section each sits in (Shirin, 2026-12-08: NorCal on the site)
  var AREA_SEC = { SF: 'Northern California', DC: 'Mid-Atlantic', MD: 'Mid-Atlantic', VA: 'Mid-Atlantic' }, SEC_SHORT = { 'Northern California': 'NorCal', 'Southern California': 'SoCal' };
  function secOf(st) { return AREA_SEC[String(st || '').toUpperCase()] || 'Intermountain'; }
  function secHasData(k) { return (window.TM_STATES || [['NV', 'Nevada']]).some(function (s) { return secOf(s[0]) === k; }); }
  // Pages in a section we don't crawl hold only the matches seen at playoffs or against covered teams, so a band under the
  // header says the whole page is incomplete (Shirin's board pick U4, 2026-12-28). It goes away by itself once one of the
  // section's areas is in TM_STATES. Player folder (engine SECTION_SLUGS) -> section name on the map, name in the band.
  var UNSUP = { caribbean: ['Caribbean', 'The Caribbean'], eastern: ['Eastern', 'The Eastern section'], florida: ['Florida', 'Florida'],
    hawaii: ['Hawaii Pacific', 'Hawaii'], midatlantic: ['Mid-Atlantic', 'The Mid-Atlantic'], middlestates: ['Middle States', 'The Middle States section'],
    midwest: ['Midwest', 'The Midwest'], movalley: ['Missouri Valley', 'The Missouri Valley'], newengland: ['New England', 'New England'],
    norcal: ['Northern California', 'Northern California'], northern: ['Northern', 'The Northern section'],
    pnw: ['Pacific Northwest', 'The Pacific Northwest'], socal: ['Southern California', 'Southern California'],
    southern: ['Southern', 'The Southern section'], southwest: ['Southwest', 'The Southwest'], texas: ['Texas', 'Texas'] };
  // the other spellings Nationals team names start with ("SoCal \u00b7 Roberts")
  var UNSUP_AS = { 'Pacific NW': 'pnw', 'Pnw': 'pnw', 'Hawaii': 'hawaii', 'NorCal': 'norcal', 'SoCal': 'socal' };
  function teamSec(name) {
    var m = /^(.+?)\s\u00b7\s/.exec(name || ''); if (!m) return '';
    return UNSUP_AS[m[1]] || Object.keys(UNSUP).filter(function (k) { return UNSUP[k][0] === m[1]; })[0] || '';
  }
  function unsupBand(k) {
    var r = UNSUP[k], mn = document.getElementById('main');
    if (!r || !mn || !window.TM_STATES || secHasData(r[0]) || document.querySelector('.unsup')) return;
    var d = document.createElement('div'); d.className = 'unsup'; d.setAttribute('role', 'note');
    d.innerHTML = '<span class="ut"><span>Incomplete page:</span> <span>' + esc(r[1]) + ' isn\u2019t supported yet</span></span>' +
      '<span class="uc" aria-hidden="true"><img src="' + ROOT + 'assets/ball.svg" alt="" width="34" height="34"></span>';
    mn.parentNode.insertBefore(d, mn);
  }
  if (document.body.dataset.page === 'player') unsupBand((/\/players\/([a-z]+)\/[^/]*$/.exec(location.pathname) || [])[1]);
  // sections whose states have their own map: shapes in TM_MAPS[key], drawn w by h
  var STATE_MAPS = { 'Intermountain': { key: 'im', w: 540, h: 500 }, 'Mid-Atlantic': { key: 'ma', w: 540, h: 330 } };
  var MAP_GRAD = '<linearGradient id="mpon" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#E39A4C"/><stop offset="1" stop-color="#B4521F"/></linearGradient>' +
    // hover on a section or state with data: the same clay, a step deeper (Shirin, 2026-12-09: they had no hover)
    '<linearGradient id="mponh" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#C97A30"/><stop offset="1" stop-color="#8E3C12"/></linearGradient>';
  function loadMaps(cb) {
    if (window.TM_MAPS) return cb();
    var sc = document.createElement('script'); sc.src = ROOT + 'assets/maps.js'; sc.onload = cb; document.head.appendChild(sc);
  }
  // ---------- NorCal areas (Shirin, 2026-12-17: split NorCal into its USTA areas, like Intermountain's states;
  // board pick A2 = real map with the Bay Area blown up). Names mirror data/norcal_areas.json. The area picked is
  // saved like the state (last pick wins, "All areas" = ''); pages show only its flights, section-wide leagues
  // (Tri-Level, Mixed 65+) in every area, and the Players directory everyone who played there.
  var NC_AREAS = { DN: 'Diablo North', DS: 'Diablo South', EB: 'East Bay', SF: 'San Francisco', MA: 'Marin', SM: 'Sonoma',
    NS: 'Napa-Solano', UP: 'Upper Peninsula', MP: 'Mid-Peninsula', LP: 'Lower Peninsula', SB: 'South Bay', MB: 'Monterey Bay',
    SA: 'Sacramento', FA: 'Fresno', CV: 'Central Valley', RT: 'Reno-Tahoe' };
  // Virginia and Maryland get the same picker over their league areas (Shirin, 2026-12-28); names mirror
  // engine/midatlantic.py AREA_CODES, maps in assets/mamap.js
  var MA_AREAS = {
    va: { NO: 'NOVA', LO: 'Loudoun', RI: 'Richmond', CV: 'Charlottesville', FB: 'Fredericksburg', HR: 'Hampton Roads',
      PE: 'Peninsula', HB: 'Harrisonburg', SH: 'Shenandoah', LY: 'Lynchburg', RO: 'Roanoke' },
    md: { MO: 'Montgomery', PG: "Prince George's", HO: 'Howard', AA: 'Anne Arundel', BA: 'Baltimore', HF: 'Harford',
      FR: 'Frederick', HG: 'Hagerstown', CA: 'Calvert', CH: 'Charles', SM: "St. Mary's" } };
  var ST_AREAS = { sf: NC_AREAS, va: MA_AREAS.va, md: MA_AREAS.md };
  var NC_SEC = 'Northern California';
  function stAreas(st) { return ST_AREAS[String(st || '').toLowerCase()] || null; }
  function hasAreas(st) { return !!stAreas(st); }
  // each state's pick is saved on its own (NorCal's kept its first key)
  function areaKey(st) { st = String(st || ST).toLowerCase(); return st === 'sf' ? 'tmArea' : 'tmArea.' + st; }
  function areaNow(st) {
    st = String(st || ST).toLowerCase();
    var A = stAreas(st); if (!A) return '';
    var q = st === ST ? Q.get('area') : null;
    if (q == null) { try { q = localStorage.getItem(areaKey(st)); } catch (e) { q = null; } }
    q = String(q || '').toUpperCase();
    return A[q] ? q : '';
  }
  // the area a player, team, match, league or playoff page belongs to (Shirin's board pick A1, 2026-12-28): the State pill
  // names it whatever the saved pick is. null = not such a page; '' = several areas, or a state-wide league
  var PG_AREA = document.body && document.body.getAttribute('data-page') === 'player' ? String(document.body.getAttribute('data-area') || '') : null;
  function areaCur(st) { st = String(st || ST).toLowerCase(); return PG_AREA !== null && st === ST ? PG_AREA : areaNow(st); }
  function pageArea(page, D) {
    var all = [], c = function (id) { return ((D.champs || {})[id] || {}).ac || ''; };
    Object.keys(D.leagues || {}).forEach(function (k) { all = all.concat(D.leagues[k].flights); });
    var of = function (ok) { var f = all.filter(ok)[0]; return (f && f.ar) || ''; };
    if (page === 'playoff') return c(Q.get('c'));
    if (page === 'match') {
      var mid = Q.get('m'), m = (D.matches || {})[mid];
      return m && m.x ? c(m.x) : of(function (f) { return f.mids.indexOf(mid) >= 0; });
    }
    if (page === 'team') {
      var tid = Q.get('t'), t = (D.teams || {})[tid];
      return t && t.po ? c(t.po) : of(function (f) { return f.st.some(function (r) { return r[0] === tid; }); });
    }
    // a league: the picked area where it plays there, else its only area
    var fl = ((D.leagues || {})[Q.get('l')] || {}).flights || [], a = areaNow(D.state);
    if (a && fl.some(function (f) { return f.ar === a; })) return a;
    return fl.length && fl.every(function (f) { return f.ar && f.ar === fl[0].ar; }) ? fl[0].ar : '';
  }
  // the State pill's words: the area where one is picked; NorCal "All areas", Virginia and Maryland their own name
  function stName(st, nm) {
    var A = stAreas(st); if (!A) return nm;
    return A[areaCur(st)] || (String(st).toLowerCase() === 'sf' ? 'All areas' : nm || mapStates()[String(st).toUpperCase()] || nm);
  }
  TM.area = areaNow;
  function pickArea(a, st) {
    st = String(st || 'sf').toLowerCase();
    try { localStorage.setItem(areaKey(st), a); localStorage.setItem('tmState', st); } catch (err) {}
    // pages that follow the area redraw for it; any other page goes to the area's Home
    var pg = document.body.getAttribute('data-page'), dir = location.pathname.slice(-(st.length + 15)) === st + '_directory.html';
    var p = new URLSearchParams((dir || pg === 'home' || pg === 'leagues') && ST === st ? location.search : '');
    p.set('st', st); p.set('area', a.toLowerCase());
    location.href = (dir ? ROOT + st + '_directory.html' : pg === 'leagues' ? ROOT + 'leagues.html' : HOME) + '?' + p.toString();
  }
  function loadMaMap(cb) {
    if (window.TM_MAMAP) return cb();
    var sc = document.createElement('script'); sc.src = ROOT + 'assets/mamap.js'; sc.onload = cb; document.head.appendChild(sc);
  }
  // Virginia's or Maryland's areas on the state's real map (counties in no area grey)
  // Names sit around the map, each tied to its area by a thin line, and "See all Virginia" is a small button in the header
  // (Shirin's board pick Z2, 2026-12-28). A name and its area work as one: pointing at or tapping either does the same.
  // Per layout: w/h the drawing, k/x/y the map's scale and place in it, fs the type size, and per area the name's x, y,
  // anchor and the point its line runs to; an area with no entry is big enough to carry its name.
  var MA_LAY = {
    va: {
      d: { w: 444, h: 185, k: 1, x: 0, y: 0, fs: 8.1, t: { SH: [196, 15, 'end', 252, 28], HB: [184, 40, 'end', 226, 60], CV: [172, 58, 'end', 246, 92], LO: [346, 6, 'start', 306, 24], NO: [346, 29, 'start', 322, 42],
        FB: [346, 52, 'start', 316, 78], PE: [403, 142, 'start', 350, 138], RO: [140, 104, 'end', 180, 132], HR: [389, 168, 'start', 368, 168] } },
      p: { w: 343, h: 222, k: .74, x: 2, y: 40, fs: 13, t: { SH: [118, 32, 'end', 178, 64], HB: [112, 67, 'end', 168, 90], CV: [104, 95, 'end', 184, 112], LO: [249, 6, 'start', 226, 51], NO: [249, 41, 'start', 238, 70],
        FB: [249, 74, 'start', 236, 96], PE: [272, 102, 'start', 264, 137], RO: [57, 203, 'middle', 126, 142], LY: [131, 203, 'middle', 172, 152], RI: [205, 203, 'middle', 226, 148], HR: [294, 203, 'middle', 272, 171] } } },
    md: {
      d: { w: 444, h: 220, k: 1, x: 0, y: 0, fs: 8.1, t: { HO: [366, 48, 'start', 258, 58], HG: [100, 62, 'end', 163, 13], MO: [150, 104, 'end', 196, 82], PG: [162, 128, 'end', 240, 112], CH: [172, 152, 'end', 218, 148],
        SM: [196, 188, 'end', 264, 172], AA: [366, 70, 'start', 280, 86], CA: [366, 92, 'start', 278, 140] } },
      p: { w: 343, h: 232, k: .74, x: 0, y: 48, fs: 13, t: { HG: [72, 9, 'middle', 115, 56], FR: [148, 9, 'middle', 146, 62], BA: [215, 9, 'middle', 200, 64], HF: [280, 9, 'middle', 223, 60], MO: [102, 108, 'end', 150, 108],
        PG: [116, 142, 'end', 182, 131], CH: [116, 176, 'end', 168, 160], SM: [128, 210, 'end', 196, 180], HO: [258, 68, 'start', 187, 91], AA: [258, 102, 'start', 206, 110], CA: [258, 136, 'start', 206, 155] } } }
  };
  var MA_IN = { LY: [-9, 0], HO: [-7, 0], BA: [-2, 6] };  // nudges that center a name inside its area
  // main towns under the names that aren't a city's (Shirin's board pick M1, 2026-12-28)
  var MA_TOWN = { va: { NO: 'Arlington, Vienna', LO: 'Leesburg, Ashburn', SH: 'Winchester', HR: 'Virginia Beach', PE: 'Williamsburg' },
    md: { MO: 'Bethesda, Potomac', PG: 'Bowie, Hyattsville', HO: 'Ellicott City', AA: 'Annapolis', HF: 'Bel Air', CA: 'Huntingtown', CH: 'La Plata, Waldorf', SM: 'Leonardtown' } };  // where most of each area's players live
  function maSvg(st) {
    var S = TM_MAMAP[st], m = S.main, cur = ST === st ? areaCur(st) : '', L = MA_LAY[st][window.matchMedia('(max-width: 760px)').matches ? 'p' : 'd'], fs = L.fs, sh = '', lb = '';
    sh = m.n.map(function (d) { return '<path class="ma-n" d="' + d + '"/>'; }).join('');
    Object.keys(m.a).forEach(function (a) {
      var v = m.a[a], t = L.t[a], n = S.names[a], tw = MA_TOWN[st][a], on = a === cur ? ' on' : '', at = ' data-area="' + a + '"';
      sh += '<path class="ma-a' + on + '"' + at + ' d="' + v[0] + '"/>';
      if (!t) {
        var o = MA_IN[a] || [0, 0];
        lb += '<text class="ma-in" font-size="' + fs + '" x="' + (v[1] + o[0]) + '" y="' + (v[2] + o[1] + fs * (tw ? -.1 : .35)) + '" text-anchor="middle">' + esc(n) +
          (tw ? '<tspan x="' + (v[1] + o[0]) + '" dy="1.15em" font-size="' + fs * .82 + '" font-weight="400">' + esc(tw) + '</tspan>' : '') + '</text>';
        return;
      }
      var mid = t[2] === 'middle', end = t[2] === 'end', up = t[1] < L.y, wd = Math.max(n.length * .58, tw ? tw.length * .44 : 0) * fs, x0 = mid ? t[0] - wd / 2 : end ? t[0] - wd : t[0], hh = L.k === 1 ? 16 : 28;
      lb += '<g class="ma-l' + on + '"' + at + '><rect x="' + (x0 - 4) + '" y="' + (t[1] - hh / 2) + '" width="' + (wd + 8) + '" height="' + (hh + (tw ? fs * .7 : 0)) + '"/>' +
        '<path d="M' + (mid ? t[0] : t[0] + (end ? 1 : -1) * fs * .4) + ' ' + (mid ? t[1] + (up ? (tw ? 9 + fs * 1.1 : 9) : -10) : t[1]) + 'L' + t[3] + ' ' + t[4] + '"/>' +
        '<text font-size="' + fs + '" text-anchor="' + t[2] + '" x="' + t[0] + '" y="' + (t[1] + fs * .35) + '">' + esc(n) + '</text>' +
        (tw ? '<text class="ma-t" font-size="' + fs * (L.k === 1 ? .82 : .8) + '" text-anchor="' + t[2] + '" x="' + t[0] + '" y="' + (t[1] + fs * 1.47) + '">' + esc(tw) + '</text>' : '') + '</g>';
    });
    return '<svg class="mp-svg ma-map" viewBox="0 0 ' + L.w + ' ' + L.h + '" role="img" aria-label="' + esc(S.name) + ' areas"><defs><linearGradient id="mag" gradientUnits="userSpaceOnUse" x1="120" y1="0" x2="380" y2="190">' +
      '<stop offset="0" stop-color="#E9AE72"/><stop offset="1" stop-color="#C87440"/></linearGradient></defs><g transform="translate(' + L.x + ' ' + L.y + ') scale(' + L.k + ')">' + sh + '</g>' + lb + '</svg>';
  }
  function loadNcMap(cb) {
    if (window.TM_NCMAP) return cb();
    var sc = document.createElement('script'); sc.src = ROOT + 'assets/ncmap.js'; sc.onload = cb; document.head.appendChild(sc);
  }
  function ncSvg() {
    var M = TM_NCMAP, cur = ST === 'sf' ? areaCur('sf') : '', bay = {};
    M.bay.forEach(function (a) { bay[a] = 1; });
    function part(m, lab, cls) {
      var sh = m.n.map(function (d) { return '<path class="mp-a nd" d="' + d + '"/>'; }).join(''), lb = '';
      Object.keys(m.a).forEach(function (a) {
        var v = m.a[a], on = a === cur ? ' on' : '';
        sh += '<path class="mp-a' + on + '" data-area="' + a + '" d="' + v[0] + '"/>';
        if (!lab(a)) return;
        var w = M.names[a].replace(/-/g, '- ').split(' '), fs = 13;
        lb += '<text class="mp-t nc-t' + on + '" x="' + v[1] + '" y="' + v[2] + '" text-anchor="middle">' + w.map(function (ln, i) {
          return '<tspan x="' + v[1] + '" dy="' + (i ? fs * 1.1 : -(w.length - 1) * fs * 0.55 + fs * 0.35) + '">' + esc(ln) + '</tspan>';
        }).join('') + '</text>';
      });
      return '<svg class="mp-svg ' + cls + '" viewBox="0 0 ' + m.w + ' ' + m.h + '" role="img" aria-label="NorCal areas"><defs>' + MAP_GRAD + '</defs>' + sh + lb + '</svg>';
    }
    var b = M.main.box;
    // the close-up's outline is drawn ON TOP of the areas, inside a rounded clip, so no shape covers it (Shirin, 2026-12-17)
    var iw = M.inset.w, ih = M.inset.h, r = 14;
    var bayClip = '<clipPath id="ncbc"><rect width="' + iw + '" height="' + ih + '" rx="' + r + '"/></clipPath>';
    var baySvg = part(M.inset, function (a) { return bay[a]; }, 'nc-bay')
      .replace('</defs>', bayClip + '</defs><g clip-path="url(#ncbc)"><rect class="nc-sea" width="' + iw + '" height="' + ih + '"/>')
      .replace('</svg>', '</g><rect class="nc-ol" x="1" y="1" width="' + (iw - 2) + '" height="' + (ih - 2) + '" rx="' + (r - 1) + '"/></svg>');
    return '<div class="nc-maps">' + baySvg +
      part(M.main, function (a) { return !bay[a]; }, 'nc-main').replace('</svg>', '<rect class="nc-box" x="' + b[0] + '" y="' + b[1] + '" width="' + (b[2] - b[0]) + '" height="' + (b[3] - b[1]) + '" rx="3"/></svg>') + '</div>';
  }
  function mapStates() { var o = {}; (window.TM_STATES || [['NV', 'Nevada']]).forEach(function (s) { o[s[0]] = s[1]; }); return o; }
  // phones: names at a size you can read (Shirin, 2026-12-28: "font too tiny"), so only the sections you can open are named,
  // beside the map with a line to each, as on the area maps; tapping a grey section names it in the line under the title.
  // [x, y, anchor, line from x, y, to x, y]
  var SEC_PH = { 'Intermountain': [246, -20, 'middle', 246, -8, 246, 72], 'Northern California': [-4, 300, 'start', 52, 272, 82, 196], 'Mid-Atlantic': [846, 306, 'end', 748, 278, 652, 222] };
  function secSvg() {
    var M = TM_MAPS, c = M.ca, sh = '', lb = '', ph = window.matchMedia('(max-width: 760px)').matches;
    var defs = '<defs>' + MAP_GRAD + '<clipPath id="mpnc"><polygon points="0,0 400,0 400,' + c[2][1] + ' ' + c[2][0] + ',' + c[2][1] + ' ' + c[1][0] + ',' + c[1][1] + ' ' + c[0][0] + ',' + c[0][1] + ' 0,' + c[0][1] + '"/></clipPath>' +
      '<clipPath id="mpsc"><polygon points="0,' + c[0][1] + ' ' + c[0][0] + ',' + c[0][1] + ' ' + c[1][0] + ',' + c[1][1] + ' ' + c[2][0] + ',' + c[2][1] + ' 400,' + c[2][1] + ' 400,520 0,520"/></clipPath></defs>';
    Object.keys(M.sec).forEach(function (s) {
      var on = secHasData(s), clip = s === 'Northern California' ? ' clip-path="url(#mpnc)"' : s === 'Southern California' ? ' clip-path="url(#mpsc)"' : '';
      sh += '<path class="mp-a' + (on ? ' on' : ' nd') + '" data-sec="' + esc(s) + '" d="' + M.sec[s].d + '"' + clip + '/>';
    });
    Object.keys(M.sec).forEach(function (s) {
      var x = M.sec[s].c[0], y = M.sec[s].c[1], on = secHasData(s);
      if (ph) {
        var P = on && (SEC_PH[s] || [x, y, 'middle']); if (!P) return;
        lb += (P.length > 3 ? '<path d="M' + P[3] + ' ' + P[4] + 'L' + P[5] + ' ' + P[6] + '" stroke="#AEB8A8" stroke-width="2" fill="none"/>' : '') +
          '<text class="mp-t mp-pt' + (P.length > 3 ? ' mp-e ond' : ' on') + '" data-sec="' + esc(s) + '" x="' + P[0] + '" y="' + P[1] + '" text-anchor="' + P[2] + '">' + esc(SEC_SHORT[s] || s) + '</text>';
        return;
      }
      if (M.east[s]) {
        var e = M.east[s];
        lb += '<path d="M' + (x + 8) + ' ' + y + 'L' + (e[0] - 6) + ' ' + (e[1] - 4) + '" stroke="#AEB8A8" stroke-width="1" fill="none"/><text class="mp-t mp-e' + (on ? ' ond' : '') + '" data-sec="' + esc(s) + '" x="' + e[0] + '" y="' + e[1] + '">' + esc(s) + '</text>';
        return;
      }
      // the two California sections are too narrow for a label: NorCal / SoCal sit off the coast in the ocean, with a
      // leader line like the East Coast sections (Shirin, 2026-12-09: unreadable on the map)
      if (SEC_SHORT[s]) {
        var off = s === 'Northern California' ? [x - 34, y + 5] : [x - 42, y + 22];
        lb += '<path d="M' + (off[0] + 4) + ' ' + (off[1] - 5) + 'L' + (x - 4) + ' ' + y + '" stroke="#AEB8A8" stroke-width="1" fill="none"/>' +
          '<text class="mp-t mp-e mp-ca' + (on ? ' ond' : '') + '" data-sec="' + esc(s) + '" x="' + off[0] + '" y="' + off[1] + '" text-anchor="end">' + esc(SEC_SHORT[s]) + '</text>';
        return;
      }
      var nm = s, w = nm.split(' '), lines = nm.length < 12 ? [nm] : [w.slice(0, -1).join(' '), w[w.length - 1]];
      lb += '<text class="mp-t' + (on ? ' on' : '') + '" data-sec="' + esc(s) + '" x="' + x + '" y="' + y + '" text-anchor="middle">' + lines.map(function (ln, i) { return '<tspan x="' + x + '" dy="' + (i ? '1.1em' : 0) + '">' + esc(ln) + '</tspan>'; }).join('') + '</text>';
    });
    if (!ph) lb += '<g class="mp-a nd" data-sec="Caribbean"><rect x="690" y="410" width="88" height="26" rx="8"/><text class="mp-t" x="734" y="427" text-anchor="middle">Caribbean</text></g>';
    return '<svg class="mp-svg" viewBox="' + (ph ? '-6 -48 856 518' : '0 0 900 470') + '" role="img" aria-label="USTA sections">' + defs + sh + lb + '</svg>';
  }
  function stSvg(sec) {
    var m = STATE_MAPS[sec], S = TM_MAPS[m.key], have = mapStates(), cur = ST.toUpperCase(), sh = '', lb = '';
    Object.keys(S).forEach(function (a) {
      var cls = a === cur ? ' on' : have[a] ? '' : ' nd';
      var x = S[a].c[0], y = S[a].c[1];
      // DC's real outline is too small to tap or label, so it is a circle where DC sits
      sh += a === 'DC' ? '<circle class="mp-a' + cls + '" data-st="DC" cx="' + x + '" cy="' + y + '" r="19"/>'
        : '<path class="mp-a' + cls + '" data-st="' + a + '" d="' + S[a].d + '"/>';
      lb += '<text class="mp-s' + cls + '" data-st="' + a + '" x="' + x + '" y="' + y + '" dy=".36em" text-anchor="middle">' + a + '</text>';
      if (!have[a] && a !== 'WV') lb += '<text class="mp-nd" x="' + x + '" y="' + (y + 8) + '" dy="1.15em" text-anchor="middle">no data yet</text>';
    });
    return '<svg class="mp-svg mp-st" viewBox="0 0 ' + m.w + ' ' + m.h + '" role="img" aria-label="' + sec + ' states"><defs>' + MAP_GRAD + '</defs>' + sh + lb + '</svg>';
  }
  function openMap(pill, which) {
    var old = document.querySelector('.mp-pop'); if (old) { var same = old._pill === pill && old._which === which; old.remove(); if (same) return; }
    loadMaps(function () {
      var pop = document.createElement('div'); pop.className = 'mp-pop'; pop._pill = pill; pop._which = which;
      function show(w) {  // w: sec, nc (NorCal's areas), va / md (their areas), or a section with a state map
        pop._which = w;
        pop._st = w === 'nc' ? 'sf' : MA_AREAS[w] ? w : '';
        pop.classList.toggle('mp-nc', w === 'nc' || !!MA_AREAS[w]);
        if (MA_AREAS[w]) {
          pop.innerHTML = '<div class="mp-hd"><button type="button" class="mp-back" aria-label="Mid-Atlantic states">‹</button>' + esc(TM_MAMAP[w].name) +
            '<button type="button" class="ma-all" data-area="">See all ' + esc(TM_MAMAP[w].name) + '</button><span class="mp-hov" hidden></span></div>' + maSvg(w);
          return;
        }
        if (w === 'nc') {
          var cur = ST === 'sf' ? areaCur('sf') : null;
          pop.innerHTML = '<div class="mp-hd"><button type="button" class="mp-back" aria-label="All sections">‹</button>NorCal' +
            '<button type="button" class="nc-all' + (cur === '' ? ' on' : '') + '" data-area="">All areas</button><span class="mp-hov"></span></div>' + ncSvg();
          return;
        }
        pop.innerHTML = '<div class="mp-hd">' + (w === 'sec' ? 'USTA sections' : '<button type="button" class="mp-back" aria-label="All sections">‹</button>' + w) +
          '<span class="mp-hov"></span></div>' + (w === 'sec' ? secSvg() : stSvg(w));
      }
      if (which === 'nc' && !window.TM_NCMAP) { loadNcMap(function () { openMap(pill, which); }); return; }
      if (MA_AREAS[which] && !window.TM_MAMAP) { loadMaMap(function () { openMap(pill, which); }); return; }
      show(which);
      document.body.appendChild(pop);
      var r = pill.getBoundingClientRect(), W = document.documentElement.clientWidth;
      pop.style.top = (r.bottom + 8 + window.scrollY) + 'px';
      // under the pill, right-aligned to it, but never past either edge of the window
      var left = Math.min(r.right - pop.offsetWidth, W - 8 - pop.offsetWidth);
      pop.style.left = Math.max(8, left) + 'px';
      pop.addEventListener('mouseleave', function () {  // nothing stays lit once the pointer is off the card
        pop.querySelectorAll('.hov').forEach(function (x) { x.classList.remove('hov'); });
        var h = pop.querySelector('.mp-hov'); if (h) h.textContent = '';
      });
      pop.addEventListener('mouseover', function (e) {
        var t = e.target.closest('[data-sec], [data-st], path[data-area], .ma-l, .ma-all'), h = pop.querySelector('.mp-hov');
        pop.querySelectorAll('.hov').forEach(function (x) { x.classList.remove('hov'); });
        if (!t) { h.textContent = ''; return; }
        if (t.classList.contains('ma-all')) { pop.querySelectorAll('.ma-a').forEach(function (x) { x.classList.add('hov'); }); return; }  // the whole state lights up
        if (t.hasAttribute('data-area')) {  // the same area in the full map and the Bay Area close-up
          var ar = t.getAttribute('data-area');
          pop.querySelectorAll('[data-area="' + ar + '"]').forEach(function (x) { x.classList.add('hov'); });
          h.textContent = (stAreas(pop._st) || {})[ar] || '';
          return;
        }
        var k = t.getAttribute('data-sec'), st = t.getAttribute('data-st');
        pop.querySelectorAll(k ? '[data-sec="' + k + '"]' : '[data-st="' + st + '"]').forEach(function (x) { x.classList.add('hov'); });
        if (k) {
          var sl = SEC_STATES[k] && SEC_STATES[k] !== k ? SEC_STATES[k] : '', kt = k + (secHasData(k) ? '' : ' · no data yet');
          h.textContent = kt + (sl ? ' · ' + sl : '');
          // the line under the title never grows to two: that moved the map from under the pointer, over and over
          // (Shirin, 2026-12-28, New England). A long list of states goes to their postal codes
          if (h.scrollWidth > h.clientWidth) h.textContent = kt + ' · ' + sl.split(', ').map(function (n) { return n.replace(/^(northern|southern) /, '').replace(/^.*$/, function (x) { return (n !== x ? n.charAt(0).toUpperCase() + '. ' : '') + (SEC_ABBR[x] || x); }); }).join(', ');
        }
        else h.textContent = st === 'WV' ? 'West Virginia · no USTA league players' : (mapStates()[st] || st) + (mapStates()[st] ? '' : ' · no data yet');
      });
      pop.addEventListener('click', function (e) {
        e.stopPropagation();
        if (e.target.closest('.mp-back')) { show(MA_AREAS[pop._which] ? 'Mid-Atlantic' : 'sec'); return; }
        var ta = e.target.closest('[data-area]');
        if (ta) { pickArea(ta.getAttribute('data-area'), pop._st); return; }
        var t = e.target.closest('[data-sec], [data-st]'); if (!t) return;
        var k = t.getAttribute('data-sec'), st = t.getAttribute('data-st');
        t.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));  // a tap on a grey one says what it is
        if (STATE_MAPS[k] && secHasData(k)) { show(k); return; }
        if (k === NC_SEC && secHasData(k)) { loadNcMap(function () { show('nc'); }); return; }
        if (k && secHasData(k)) {  // a section with one area (NorCal) goes straight to it
          var a = (window.TM_STATES || []).filter(function (x) { return secOf(x[0]) === k; })[0];
          if (a) st = a[0];
        }
        if (st && mapStates()[st] && MA_AREAS[st.toLowerCase()]) { loadMaMap(function () { show(st.toLowerCase()); }); return; }
        if (st && mapStates()[st]) {
          try { localStorage.setItem('tmState', st.toLowerCase()); } catch (err) {}
          location.href = HOME + '?st=' + st.toLowerCase();
        }
      });
    });
  }
  document.addEventListener('click', function (e) {
    var g = e.target.closest && e.target.closest('.tm-gold .gpill');
    if (!g) { var pp = document.querySelector('.mp-pop'); if (pp && !pp.contains(e.target)) pp.remove(); return; }
    e.preventDefault(); e.stopPropagation();
    document.querySelectorAll('.menu').forEach(function (m) { m.hidden = true; });
    openMap(g, !g.hasAttribute('data-statename') ? 'sec' : MA_AREAS[ST] ? ST : STATE_MAPS[secOf(ST)] ? secOf(ST) : secOf(ST) === NC_SEC ? 'nc' : 'sec');
  }, true);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { var pp = document.querySelector('.mp-pop'); if (pp) pp.remove(); } });
  // keep an open menu inside the window: flip it to right-align when it would run off the edge
  function fitMenu(m) {
    m.style.left = ''; m.style.right = '';
    var r = m.getBoundingClientRect(), W = document.documentElement.clientWidth;
    if (r.right > W - 8) { m.style.left = 'auto'; m.style.right = '0'; r = m.getBoundingClientRect(); if (r.left < 8) { m.style.right = ''; m.style.left = (8 - m.parentNode.getBoundingClientRect().left) + 'px'; } }
  }
  TM.fitMenu = fitMenu;
  // league tags: ages ascending (18+, 40+, 55+ ...), then Senior, Weekday, Tri-Level, others
  function tagCmp(a, b) {
    var na = parseInt(a, 10), nb = parseInt(b, 10), o = ['Senior', 'Weekday', 'Singles', 'Weekday Singles', 'Doubles', 'Weekday Doubles', 'Tri-Level'];
    if (!isNaN(na) || !isNaN(nb)) return isNaN(na) ? 1 : isNaN(nb) ? -1 : na - nb || String(a).length - String(b).length;
    var ia = o.indexOf(a), ib = o.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || String(a).localeCompare(b);
  }
  function pill(label, on, items) {
    // items: [{label, href, on, right, dim}]; label shown on the pill
    var menu = items && items.length ? '<span class="menu" hidden>' + items.map(function (it) {
      if (it.hr) return '<hr>';
      var cls = (it.on ? 'on' : '') + (it.dim ? ' dim' : '');
      // filter picks are views of a page Google already has: don't send it through every combination
      var nf = /[?&](season|tag|level|div)=[^&]/.test(it.href || '') ? ' rel="nofollow"' : '';
      return it.href ? '<a class="' + cls + '"' + nf + ' href="' + esc(it.href) + '"><span>' + it.label + '</span>' + (it.right ? '<span class="lab">' + it.right + '</span>' : '') + '</a>'
        : '<span class="' + cls + '" style="display:flex;justify-content:space-between;gap:18px;padding:6px 10px;border-radius:8px">' + it.label + '</span>';
    }).join('') + '</span>' : '';
    return '<span class="pill' + (on ? ' on' : '') + '"' + (menu ? ' data-menu="1" role="button" tabindex="0"' : '') + '>' + esc(label) + ' ' + CHEV(on ? '#FFFFFF' : '#3F4A40') + menu + '</span>';
  }
  TM.pill = pill;
  // the last level looked at for each gender, so switching gender goes back to it: Women 3.5, Mixed 7.0, Women again
  // is 3.5 (Shirin, 2026-12-23). Newest first, so a level the next league doesn't have (65+ Women 7.0) gives way to
  // the one before it. A Tri-Level set ("6.0/7.0/8.0") is not one level, so it isn't kept.
  function lastLevels() { try { return JSON.parse(localStorage.getItem('tmLevels')) || {}; } catch (e) { return {}; } }
  function seenLevels(o, div) { return Array.isArray(o[div]) ? o[div] : []; }
  function lastLevel(div, has) { return seenLevels(lastLevels(), div).find(has) || ''; }
  function keepLevel(div, level) {
    if (!div || !level || String(level).indexOf('/') >= 0) return;
    var o = lastLevels(), was = seenLevels(o, div);
    if (was[0] === level) return;
    o[div] = [level].concat(was.filter(function (l) { return l !== level; })).slice(0, 6);
    try { localStorage.setItem('tmLevels', JSON.stringify(o)); } catch (e) {}
  }
  // the level a filter moves to with a gender: the last one looked at, else the same one, else all of them
  function levelFor(div, level, has) {
    return !level ? '' : lastLevel(div, has) || (has(level) ? level : '');
  }
  TM.keepLevel = keepLevel; TM.levelFor = levelFor;

  // ---------- URLs
  // a player page shows its own area (players/ut/... = Utah), like any other state's page; only a pick in the
  // State pill changes the saved state (Shirin, 2026-12-02)
  function pageState() {
    var m = /\/players\/([a-z]+)\/[^/]*$/.exec(location.pathname), f = m && ({ norcal: 'sf' }[m[1]] || m[1]);
    return f && (window.TM_STATES || []).some(function (s) { return s[0].toLowerCase() === f; }) ? f : null;
  }
  var ST = (Q.get('st') || document.documentElement.getAttribute('data-st') || pageState() || savedState() || 'nv').toLowerCase();
  function savedState() { try { return localStorage.getItem('tmState'); } catch (e) { return null; } }
  // each state's Players directory (Shirin, 2026-12-02: every Intermountain state gets one)
  function dirFile(st) { return String(st || ST).toLowerCase() + '_directory.html'; }
  TM.dirFile = dirFile;
  function u(page, o) { var p = new URLSearchParams(Object.assign({ st: ST }, o)); return ROOT + page + '?' + p.toString(); }
  function leagueUrl(y, s, lid) { 
    // from a page of one area, its league opens on that area
    var p = { y: y, s: s, l: lid }; if (PG_AREA) p.area = PG_AREA.toLowerCase();
    return u('league.html', p);
  }
  function teamUrl(y, s, t) { return u('team.html', { y: y, s: s, t: t }); }
  // another state's team page ([st, year, season, team] from a playoff row's x), Shirin 2026-12-08
  function xTeamUrl(x) { return u('team.html', { st: String(x[0]).toLowerCase(), y: x[1], s: x[2], t: x[3] }); }
  function matchUrl(y, s, m) { return u('match.html', { y: y, s: s, m: m }); }
  function playoffUrl(y, s, c) { return u('playoff.html', { y: y, s: s, c: c }); }
  TM.urls = { league: leagueUrl, team: teamUrl, match: matchUrl, playoff: playoffUrl };

  function leagueTitle(L) { return DIVN[L.div] + ' ' + L.level; }
  function seasonLine(D, L) { return D.year + ' ' + cap(L.season) + (L.tag !== '18+' ? ' · ' + L.tag : ''); }
  function cap(s) { return s ? s[0].toUpperCase() + s.slice(1) : ''; }
  // the tab and Google title: what the page is about, then the league it belongs to (Shirin, 2026-12-25)
  function setTitle() { document.title = [].slice.call(arguments).filter(Boolean).concat('Tennis Menace').join(' \u00b7 '); }
  // The page's one address for Google (rel=canonical): https, the keys that name the page in a fixed order, no
  // filters. Home, Leagues and Schedule keep only the state and NorCal area. Player, FAQ and Players pages carry
  // theirs in the HTML (engine/site_pages.py canonical_html), so they are left alone here.
  var CANON = { home: ['', []], leagues: ['leagues.html', []], schedule: ['schedule.html', []], explorer: ['explorer.html', []], matchups: ['matchups.html'], predictor: ['team-matchups.html'],
    league: ['league.html', ['y', 's', 'l']], team: ['team.html', ['y', 's', 't']], match: ['match.html', ['y', 's', 'm']], playoff: ['playoff.html', ['y', 's', 'c']] };
  function canonical(page, q) {
    var c = CANON[page], p = new URLSearchParams(), st = (q.get('st') || 'nv').toLowerCase(), ar = (q.get('area') || '').toLowerCase();
    if (!c || (c[1] || []).some(function (k) { return !q.get(k); })) return '';
    if (c[1] && (c[1].length || st !== 'nv')) p.set('st', st);  // plain Home, Leagues and Schedule are Nevada's
    if (c[1] && !c[1].length && (stAreas(st) || {})[ar.toUpperCase()]) p.set('area', ar);
    (c[1] || []).forEach(function (k) { p.set(k, q.get(k)); });
    var s = p.toString();
    return 'https://tennismenace.app/' + c[0] + (s ? '?' + s : '');
  }
  TM.canonical = canonical;
  function setCanonical(page) {
    var h = canonical(page, Q);
    if (!h || document.querySelector('link[rel="canonical"]')) return;
    var l = document.createElement('link'); l.rel = 'canonical'; l.href = h; document.head.appendChild(l);
  }
  function plain(h) { var d = document.createElement('div'); d.innerHTML = h; return d.textContent; }
  function leagueName(D, L) { return L ? DIVN[L.div] + ' ' + L.tag + ' ' + L.level + ', ' + cap(D.season) + ' ' + D.year : ''; }

  // ---------- people + teams
  function person(D, ref) {
    if (ref == null || ref === '') return { n: '' };
    if (typeof ref === 'number') { var p = D.P[ref]; return p ? { id: p[0], n: p[1], page: p[2], usta: p[3], sq: p[4], bump: p[5], now: p[6] || '', g: p[7] || '' } : { n: '' }; }
    return { n: ref[0] === '~' ? ref.slice(1) : ref };
  }
  function pidx(D, pid) {
    if (!D._pix) { D._pix = {}; D.P.forEach(function (p, i) { D._pix[p[0]] = i; }); }
    return D._pix[pid];
  }
  // phones cap the roster's name column (--namecap, Shirin 2026-12-07 option B): the column is as wide as the longest
  // full name, up to the cap; longer names wrap onto a second line at word breaks (never shortened)
  function capCol(root) {
    var cap = parseFloat(getComputedStyle(root).getPropertyValue('--namecap')) || 0;
    // only a grid that caps its names (the roster) gets inline columns: the standings grid (.sg) carries its own
    // inline grid-template-columns, which must stay (Shirin, 2026-12-07: standings collapsed into one column)
    if (!cap) { if (root._capped) { root.style.gridTemplateColumns = ''; root._capped = 0; } return; }
    root.style.gridTemplateColumns = '';
    root._capped = 1;
    root.classList.add('measure');  // names on one line: the max-content column is the longest full name
    var want = parseFloat(getComputedStyle(root).gridTemplateColumns.split(' ')[0]) || 0;
    root.classList.remove('measure');
    // names stay on one line while the Lines column is empty (registration) or the roster fits the card that way;
    // once line chips fill in and need the room, the column caps and long names wrap (Shirin, 2026-12-14)
    root.style.gridTemplateColumns = getComputedStyle(root).gridTemplateColumns.split(' ').map(function (w, k) { return k ? 'max-content' : Math.ceil(want) + 'px'; }).join(' ');
    var box = root.closest('.scroll-x') || root.parentNode, fits = box.scrollWidth <= box.clientWidth + 1;
    if (fits || !root.querySelector('.chipsrow > *')) return;
    root.style.gridTemplateColumns = getComputedStyle(root).gridTemplateColumns.split(' ').map(function (w, k) { return k ? 'max-content' : Math.ceil(Math.min(cap, want)) + 'px'; }).join(' ');
  }
  function plink(D, ref, short) {
    var p = person(D, ref), n = short ? initials(p.n) : p.n;
    return p.page ? '<a href="' + esc(ROOT + p.page) + '" class="nw">' + esc(n) + '</a>' : '<span class="nw">' + esc(n) + '</span>';
  }
  // the full name, carrying its initial + last for fitLines (Shirin, 2026-12-21: full names when they fit)
  // who officially won a line: the side TennisLink awarded it to, else whoever won on court. The score stays as
  // played, with "overturned" under it when the two differ; "(DQ)" goes only by a disqualified player's name (Shirin,
  // 2026-12-28)
  function offW(l) { return l.aw || l.w; }
  function dqMark(l, p) {
    return l.dq && l.dq.indexOf && l.dq.indexOf(p) >= 0 ? ' <span class="dqt">(DQ)</span>' : '';
  }
  function flipped(l) { return !!(l.aw && l.w && l.aw !== l.w); }
  function ovr(l) { return flipped(l) ? '<span class="ovr">overturned</span>' : ''; }
  function plinkFit(D, ref) {
    var p = person(D, ref), sh = initials(p.n), d = sh !== p.n ? ' data-sh="' + esc(sh) + '"' : '';
    return p.page ? '<a href="' + esc(ROOT + p.page) + '" class="nw"' + d + '>' + esc(p.n) + '</a>' : '<span class="nw"' + d + '>' + esc(p.n) + '</span>';
  }
  // an open match's lines: start from full names; while the lines are wider than their box, the widest full name
  // shortens to initial + last
  function fitLines(ln) {
    if (!ln || ln.hidden) return;
    var g = ln.querySelector('.lg-lines') || ln, ns = [].slice.call(g.querySelectorAll('.nw[data-sh]'));
    ns.forEach(function (a) { if (a.dataset.full) a.textContent = a.dataset.full; });
    var room = ln.clientWidth;
    for (var i = 0; i < ns.length && g.scrollWidth > room + 1; i++) {
      var w = ns.filter(function (a) { return !a.dataset.full || a.textContent === a.dataset.full; })
        .sort(function (a, b) { return b.getBoundingClientRect().width - a.getBoundingClientRect().width; })[0];
      if (!w) break;
      w.dataset.full = w.textContent; w.textContent = w.dataset.sh;
    }
  }
  TM.fitLines = fitLines;
  window.addEventListener('resize', function () { document.querySelectorAll('.mx.open .mx-lines').forEach(fitLines); });
  function teamName(D, tid, fallback, short) {
    var t = D.teams[tid];
    return t ? (short ? t.sh || t.n : t.n) : (fallback || '');
  }
  function tlink(D, tid, fallback, opts) {
    opts = opts || {};
    var t = D.teams[tid];
    if (!t) return '<span class="nw">' + esc(fallback || '') + '</span>';
    // opts.both: full name on desktop, the short one (Summerlin 2, SoHi 1) on phones (Shirin, 2026-12-02)
    var nm = opts.both && t.sh && t.sh !== t.n ? '<span class="snf">' + esc(t.n) + '</span><span class="sns">' + esc(t.sh) + '</span>' : esc(opts.short ? (t.sh || t.n) : t.n);
    return '<a class="nw" href="' + esc(teamUrl(D.year, D.season, tid)) + '">' + nm + '</a>' +
      (opts.cap && t.cap && t.n.indexOf('\u00b7') < 0 ? ' <span class="cap">' + esc(t.cap) + '</span>' : '');  // renamed "NV · Edge" already names the captain
  }
  function sideName(D, m, side, short) {
    var tid = m[side], fb = m[side + 'n'];
    return tid ? teamName(D, tid, fb, short) : fb;
  }

  // ---------- pinned name columns in sideways-scrolling tables (Shirin, 2026-12-04: roster names stay put)
  // scroller: a .scroll-x around a grid (.ro roster, .sg standings). Every cell that ends at or before the name
  // column's right edge is pinned at its own left offset; the edge shadow shows once something scrolls under.
  function pinNames(scroller) {
    var grid = scroller && scroller.firstElementChild, card = scroller && scroller.closest('.card');
    if (!grid || !card) return;
    function paint() {
      capCol(grid);  // phones cap the roster name column; longer names wrap
      var names = grid.querySelectorAll('.nw, .wrapn');
      if (!names.length || scroller.scrollWidth <= scroller.clientWidth + 1) {  // fits: nothing to pin
        grid.querySelectorAll('.pin').forEach(function (c) { c.classList.remove('pin', 'pin-e'); c.style.left = c.style.backgroundImage = c.style.backgroundSize = c.style.backgroundPosition = ''; });
        return;
      }
      // offsets from the grid's own left edge: the grid moves with the scroll, so no scrollLeft here (Shirin, 2026-12-06:
      // a repaint while scrolled sideways, e.g. iPhone Safari's toolbar resize, pinned the names at the scroll offset)
      var gr = grid.getBoundingClientRect(), cr = card.getBoundingClientRect(), R = 0;
      grid.style.setProperty('--pg', getComputedStyle(grid).columnGap);
      grid.querySelectorAll('.pin').forEach(function (c) { c.classList.remove('pin', 'pin-e'); c.style.left = ''; });
      names.forEach(function (n) { R = Math.max(R, n.getBoundingClientRect().right - gr.left); });
      var cells = [];
      Array.prototype.forEach.call(grid.children, function (k) {
        if (k.classList.contains('hr')) Array.prototype.push.apply(cells, k.children); else cells.push(k);
      });
      var bg = getComputedStyle(card).backgroundImage;
      // measure every cell first, then pin: pinning changes the name column's width a little, and measuring
      // as we went left the later rows unpinned (Shirin, 2026-12-08: the bottom rows scrolled away)
      var rects = cells.map(function (c) { return c.getBoundingClientRect(); });
      cells.forEach(function (c, i) {
        var r = rects[i], x0 = r.left - gr.left, x1 = r.right - gr.left;
        if (!r.width && !r.height) return;
        if (x1 > R + 1) return;
        c.classList.add('pin');
        if (x1 > R - 1) c.classList.add('pin-e');
        c.style.left = x0 + 'px';
        c.style.backgroundImage = bg;
        c.style.backgroundSize = '100% ' + cr.height + 'px';
        c.style.backgroundPosition = '0 ' + (cr.top - r.top) + 'px';
      });
    }
    if (!scroller._pin) {
      scroller._pin = 1;
      scroller.addEventListener('scroll', function () { scroller.classList.toggle('sx', scroller.scrollLeft > 0); }, { passive: true });
      new MutationObserver(paint).observe(grid, { childList: true });
      window.addEventListener('resize', paint);
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(paint);
    }
    paint();
  }
  TM.pinNames = pinNames;

  // ---------- standings grid
  function stHeads(rows, cols) {
    var h = '';
    for (var i = 0; i < 6; i++) {
      var nd = Math.max(1, Math.max.apply(null, rows.map(function (r) { return String(r[i]).length; })));
      h += '<span class="sh"' + (i % 2 === 0 ? ' style="padding-left:18px"' : ' style="padding-left:5px"') + '><span style="display:inline-block;width:' + (nd * 0.62 * (i % 2 === 0 ? 14 : 13)).toFixed(1) + 'px;text-align:center">' + (i % 2 === 0 ? 'W' : 'L') + '</span></span>';
    }
    return h;
  }
  function stCells(r) {
    return '<span class="w w1">' + r[0] + '</span><span class="l">' + r[1] + '</span><span class="w w2">' + r[2] + '</span><span class="l">' + r[3] + '</span><span class="w w2">' + r[4] + '</span><span class="l">' + r[5] + '</span>';
  }
  // rows: [{place, label (html), tag (html), st:[6, or 7 with the points a flight is ranked by], me}]
  function standings(rows, opts) {
    opts = opts || {};
    // the playoff tag sits right after the team name, not in a column of its own (Shirin, 2026-12-02)
    var hasTag = false, pts = rows.some(function (r) { return r.st.length > 6; });
    var cols = 'max-content ' + (opts.wrap ? 'minmax(0, 1fr)' : 'minmax(min-content, max-content)') + (hasTag ? ' max-content' : '') + (pts ? ' max-content' : '') + ' repeat(6, max-content)';
    var E = '<span></span><span></span>' + (hasTag ? '<span></span>' : '');
    // opts.title (playoff cards): title with where + dates tucked right under it, in the left columns beside the
    // link / Matches / W L header rows; team rows start below whichever side is taller (Shirin, 2026-12-02)
    var h;
    if (opts.title) {
      h = '<div class="sttl" style="grid-column:1 / ' + (hasTag ? 4 : 3) + ';grid-row:1 / 4">' + opts.title + (opts.sub ? '<span class="sm mut dt stsub">' + opts.sub + '</span>' : '') + '</div>' +
        (opts.more ? '<span class="stmore" style="grid-column:' + (hasTag ? 4 : 3) + ' / -1">' + opts.more + '</span>' : '<span style="grid-column:' + (hasTag ? 4 : 3) + ' / -1"></span>') +
        '<span class="gh"><span>Matches</span></span><span class="gh"><span>Lines</span></span><span class="gh"><span>Sets</span></span>' + stHeads(rows.map(function (r) { return r.st; }));
    } else {
      h = E + (pts ? '<span class="gh gp"><span>Points</span></span>' : '') + '<span class="gh"><span>Matches</span></span><span class="gh"><span>Lines</span></span><span class="gh"><span>Sets</span></span>' + E + (pts ? '<span></span>' : '') + stHeads(rows.map(function (r) { return r.st; }));
    }
    rows.forEach(function (r, i) {
      if (opts.sepAfter != null && i === opts.sepAfter) h += '<span class="sep"></span>';
      var cells = '<span class="pl">' + r.place + (opts.dot ? '.' : '') + '</span><span class="' + (r.me ? 'me ' : '') + (opts.wrap ? 'wrapn' : 'nw') + '">' + r.label + (r.tag ? ' ' + r.tag : '') + '</span>' + (hasTag ? (r.tag || '<span></span>') : '') + (pts ? '<span class="w w1 sg-pt">' + r.st[6] + '</span>' : '') + stCells(r.st);
      h += opts.rows ? '<div class="hr' + (r.href ? '" data-href="' + esc(r.href) : ' nolink') + '">' + cells + '</div>' : cells;
    });
    return (opts.wrap ? '<div>' : '<div class="scroll-x">') + '<div class="sg" style="grid-template-columns:' + cols + '">' + h + '</div></div>';
  }
  // preseason (registration): no zeros; each forming team's roster size, team average and Sharks lineup average
  // instead (Shirin, 2026-12-10), each column sortable like the roster (second sort = the previous column)
  var REG = { D: null, st: {} };
  function regTable(D, f, fi) {
    REG.D = D;
    var st = REG.st[fi] || (REG.st[fi] = { f: f, k: null, desc: true, k2: null, d2: true });
    var SV = {
      n: function (t) { return String(t.n || '').toLowerCase(); },
      p: function (t) { return (t.ro || []).length; },
      a: function (t) { return t.ta != null ? t.ta : null; },
      s: function (t) { return t.sk != null ? t.sk : null; }
    };
    var ts = f.teams.map(function (tid, i) { return { tid: tid, t: D.teams[tid] || {}, i: i }; });
    if (st.k) {
      var sv = SV[st.k], sv2 = st.k2 && st.k2 !== st.k ? SV[st.k2] : null;
      ts.sort(function (a, b) { return sortCmp(sv(a.t), sv(b.t), st.desc) || (sv2 ? sortCmp(sv2(a.t), sv2(b.t), st.d2) : 0) || a.i - b.i; });
    }
    var h = [['n', ''], ['p', 'Players'], ['a', 'Team avg'], ['s', 'Sharks']].map(function (x) {
      return '<span class="h rs' + (x[0] === st.k ? ' sorted' + (st.desc ? ' desc' : '') : '') + '" data-k="' + x[0] + '" role="button" tabindex="0"><span class="hl">' + (x[1] || 'Team') + '</span></span>';
    }).join('');
    ts.forEach(function (x) {
      var t = x.t;
      // a click anywhere on the row opens the team, not only on its name (Shirin, 2026-12-14)
      var th = D.teams[x.tid] ? ' data-href="' + esc(teamUrl(D.year, D.season, x.tid)) + '"' : '';
      h += '<span class="nw"' + th + '>' + tlink(D, x.tid, '', { cap: true, both: true }) + '</span>' +
        '<span class="w w1"' + th + '>' + (t.ro || []).length + '</span><span class="w w1"' + th + '>' + (t.ta != null ? f2(t.ta) : '–') + '</span><span class="w w1 le"' + th + '>' + (t.sk != null ? f2(t.sk) : '–') + '</span>';
    });
    return '<div class="scroll-x"><div class="sg sgr" data-reg="' + fi + '" style="grid-template-columns:minmax(min-content, max-content) repeat(3, max-content)">' + h + '</div></div>';
  }
  function regSort(e) {
    var hd = e.target.closest && e.target.closest('.sgr .h[data-k]');
    if (!hd || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
    e.preventDefault();
    var g = hd.closest('.sgr'), fi = g.dataset.reg, st = REG.st[fi], k = hd.dataset.k;
    if (k === st.k) st.desc = !st.desc; else { st.k2 = st.k; st.d2 = st.desc; st.k = k; st.desc = k !== 'n'; }
    g.parentNode.outerHTML = regTable(REG.D, st.f, fi);
  }
  document.addEventListener('click', regSort);
  // A row opens its page from ANYWHERE across its card, including the blank space past its last cell, not only
  // on its cells (Shirin, 2026-12-14). Rows are .hr[data-href], or registration cells that share a data-href.
  // A card with data-cardlink opens that link's target from any other blank spot (Home Bumped card -> its "All N").
  var NOROW = 'a, button, input, select, textarea, label, [data-k], .hseg, .dpill, .scroll-x[data-drag]';
  function bandRow(card, y) {
    var hit = null;
    card.querySelectorAll('.hr[data-href], .sgr [data-href]').forEach(function (el) {
      if (hit || el.closest('[hidden]')) return;  // a hidden tab's rows (Standings behind Schedule) keep their height
      var r = el.getBoundingClientRect();
      if (r.height && y >= r.top && y < r.bottom) hit = el;
    });
    return hit;
  }
  function bandTarget(e) {
    var card = e.target.closest && e.target.closest('.card');
    if (!card || e.target.closest(NOROW)) return null;
    var row = bandRow(card, e.clientY);
    if (row) return { row: row, href: row.getAttribute('data-href') };
    var more = card.getAttribute('data-cardlink'), m = more && card.querySelector(more);
    return m ? { href: m.getAttribute('href') } : null;
  }
  document.addEventListener('click', function (e) {
    if (e.defaultPrevented || (window.getSelection && String(window.getSelection()))) return;
    var t = bandTarget(e);
    if (!t) return;
    if (e.metaKey || e.ctrlKey) window.open(t.href, '_blank'); else location.href = t.href;
  });
  // the whole row lights up while the pointer is anywhere on its band
  document.addEventListener('mouseover', function (e) {
    document.querySelectorAll('.rowhov').forEach(function (x) { x.classList.remove('rowhov'); });
    // on a registration row's own link (team or captain) too: the row lights up wherever the pointer is on it
    // (Shirin, 2026-12-16: hovering the team name lit only the name)
    var own = e.target.closest && e.target.closest('.sgr [data-href]');
    var t = own ? { row: own, href: own.getAttribute('data-href') } : bandTarget(e);
    if (!t || !t.row) return;
    var g = t.row.closest('.sgr');
    if (g) g.querySelectorAll('[data-href="' + t.href.replace(/"/g, '\\"') + '"]').forEach(function (x) { x.classList.add('rowhov'); });
    else t.row.classList.add('rowhov');
  });
  document.addEventListener('keydown', regSort);
  // players disqualified while on this team (the line's dq refs on the team's side), and whether the team had one
  // (Shirin, 2026-12-08: Mia Hatfield was DQ'd off DTC1)
  function dqPlayers(D, tid) {
    var out = {};
    Object.keys(D.matches).forEach(function (x) {
      var m = D.matches[x], side = m.h === tid ? 'h' : m.a === tid ? 'a' : null;
      if (!side) return;
      (m.lines || []).forEach(function (l) {
        if (l.dq && l.dq.forEach) l.dq.forEach(function (p) { if ((l[side] || []).indexOf(p) >= 0) out[p] = 1; });
      });
    });
    return out;
  }
  var _dqT = {};
  function dqTag(D, tid) {
    var k = D.year + D.season + tid;
    if (!(k in _dqT)) _dqT[k] = Object.keys(dqPlayers(D, tid)).length > 0;
    return _dqT[k] ? ' <span class="dqt">(DQ)</span>' : '';
  }
  // team page Standings tab: under the flight, each playoff this team played (Districts, Sectionals, Nationals) with
  // its full standings and this team marked, like the playoff page (Shirin, 2026-12-09)
  // a stage's tables: NorCal's Districts are one area playoff per area (ch.areas), each its own table
  // (Shirin, 2026-12-09); with a team, only the one it played in
  // Playoffs (one area's flight winners) and Regionals (MD/DC and VA/WV championships before Sectionals) are Mid-Atlantic's
  var STAGES = ['Playoffs', 'Districts', 'Regionals', 'Sectionals', 'Nationals'];
  var LOCAL = { Playoffs: 1, Districts: 1 };  // our own league teams under their own names
  function stageChamps(D, L, s, tid) {
    var ch = (L && L.champs) || {}, ids = LOCAL[s] && ch[s] && ch.areas ? ch.areas : ch[s] ? [ch[s]] : [];
    return ids.map(function (c) { return D.champs[c]; }).filter(function (C) {
      return C && (!tid || C.teams.some(function (r) { return r.t === tid || r.r === tid; }));
    });
  }
  function stageChamp(D, L, s, tid) { return stageChamps(D, L, s, tid)[0]; }
  function teamPlayoffStandings(D, L, tid) {
    var ch = (L && L.champs) || {}, lv = (D.leagues[L.lid] || {}).level, out = '';
    STAGES.forEach(function (s) {
      var C = stageChamp(D, L, s, tid);
      if (!C) return;
      var k = C.teams.findIndex(function (r) { return r.t === tid || r.r === tid; });
      if (k < 0) return;
      var show = C.teams.map(function (r, j) { return j; }), sep = null;
      if (s === 'Nationals' && C.teams.length > 5 && k > 3) { show = [0, 1, 2, 3, k]; sep = 4; }
      else if (s === 'Nationals' && C.teams.length > 5) show = [0, 1, 2, 3];
      var rows = show.map(function (j) {
        var r = C.teams[j], href = r.t && D.teams[r.t] ? teamUrl(D.year, D.season, r.t) : r.x ? xTeamUrl(r.x) : r.r && D.teams[r.r] ? teamUrl(D.year, D.season, r.r) : '';
        return { place: j + 1, label: champLabel(D, r, LOCAL[s], lv), st: r.st, me: j === k, href: href };
      });
      // the stage name sits in the left columns beside the Matches / Lines / Sets titles, like the league page's
      // playoff cards, so no row is spent on it (Shirin, 2026-12-09)
      out += '<div class="tpo">' + standings(rows, { rows: true, sepAfter: sep, title: '<a class="t" href="' + esc(playoffUrl(D.year, D.season, C.cid)) + '">' + s + '</a>' }) + '</div>';
    });
    return out;
  }
  function tagHtml(far) { return far ? '<span class="tag tag-' + far[0] + '">' + far[0] + ' <i>' + (far[0] === 'Nationals' && far[1] === 1 ? 'Won' : ord(far[1])) + '</i></span>' : ''; }

  // a club name's trailing level that just repeats the flight's ("The Volley Vixens 3.5" in a 3.5 flight) is
  // dropped; only a final token equal to the level goes, so "Team 4 Love" stays (Shirin, 2026-12-07)
  function clubName(n, lv) {
    n = String(n || ''); lv = String(lv || '');
    return lv && n.length > lv.length + 1 && n.slice(-(lv.length + 1)) === ' ' + lv ? n.slice(0, -(lv.length + 1)) : n;
  }
  // champ team row label: our team (alias) / renamed name + captain
  function champLabel(D, row, local, lv) {
    if (row.t && D.teams[row.t] && (local || !row.n)) return tlink(D, row.t, '', { cap: true });
    var nm = esc(row.n || '') + (row.cap ? ' <span class="capn">' + esc(row.cap) + '</span>' : '');
    if (row.t && D.teams[row.t]) {
      var tn = D.teams[row.t].n, same = tn.replace(/[\s\u2009·]+/g, ' ').trim() === ((row.n || '') + ' ' + (row.cap || '')).trim();
      // the club it came from sits as a small muted line under the state, no dot (Shirin, 2026-12-01 / 12-03);
      // a team renamed in place goes by its home club's short name (DTC for Darling, Shirin 2026-12-03)
      // the whole label (state, captain, club line) is one link and lights up as one (Shirin, 2026-12-08)
      return '<a href="' + esc(teamUrl(D.year, D.season, row.t)) + '">' + nm + (same || (!row.club && tn.indexOf('\u00b7') >= 0) ? '' : '<span class="clubl">' + esc(clubName(row.club || tn, lv)) + '</span>') + '</a>';
    }
    if (row.x) return '<a href="' + esc(xTeamUrl(row.x)) + '">' + nm + '</a>';  // other state's team page
    if (row.r && D.teams[row.r]) return '<a href="' + esc(teamUrl(D.year, D.season, row.r)) + '">' + nm + '</a>';  // its roster-only page
    return nm;
  }
  function champSide(D, C, k, local, link) {
    var row = C.teams[k];
    if (!row) return '';
    var nm = (row.t && D.teams[row.t] && (local || !row.n)) ? esc(D.teams[row.t].n)
      : esc(row.n || '') + (row.cap ? ' <span class="capn">' + esc(row.cap) + '</span>' : '');
    // team names link to their team page wherever we have one (Shirin, 2026-12-02)
    if (link && row.x && !(row.t && D.teams[row.t])) return '<a href="' + esc(xTeamUrl(row.x)) + '">' + nm + '</a>';
    if (link && row.r && D.teams[row.r] && !(row.t && D.teams[row.t])) return '<a href="' + esc(teamUrl(D.year, D.season, row.r)) + '">' + nm + '</a>';
    return link && row.t && D.teams[row.t] ? '<a href="' + esc(teamUrl(D.year, D.season, row.t)) + '">' + nm + '</a>' : nm;
  }

  // ---------- schedule (league flights + playoff pages)
  // the league schedule's match rows, shared so Team matchups' head to head expands the same way (Shirin, 2026-12-21)
  TM.matchList = function (D, mids, opts) { return schedule(D, mids, opts); };
  function schedule(D, mids, opts) {
    opts = opts || {};
    var out = '', lastDay = '', lastRd = '';
    // opts.dateCol: each match's date in the left column, no date headers (Team matchups head to head: one match a
    // date); opts.pill: the score as a W / L pill for the left side, so the row reads as tappable (Shirin, 2026-12-21)
    // a day whose matches all start at the same time says it once, beside the date (Shirin, 2026-12-22: Mixed plays
    // whole levels at 12pm or 3pm). A day with a single match does too when no other day needs times on its rows
    var dayT = {}, dayN = {};
    mids.forEach(function (x) { var m = D.matches[x]; if (!m) return; var t = mTime(m); dayN[m.d] = (dayN[m.d] || 0) + 1; dayT[m.d] = dayT[m.d] == null || dayT[m.d] === t ? t : ''; });
    var days = Object.keys(dayT), allOne = days.every(function (d) { return dayT[d] || !mids.some(function (x) { var m = D.matches[x]; return m && m.d === d && mTime(m); }); });
    function shared(d) { return !opts.dateCol && dayT[d] && (dayN[d] > 1 || allOne) ? dayT[d] : ''; }
    var tms = opts.dateCol || mids.some(function (x) { var m = D.matches[x]; return m && mTime(m) && !shared(m.d); });
    // a flight's teams without a match on a play date have a bye that day (Shirin, 2026-12-21)
    var byDay = {};
    if (opts.flightTeams) mids.forEach(function (x) { var m = D.matches[x]; if (m) (byDay[m.d] = byDay[m.d] || {})[m.h] = (byDay[m.d][m.a] = 1); });
    function byeRow(day) {
      if (!day || !opts.flightTeams) return '';
      var off = opts.flightTeams.filter(function (t) { return !byDay[day][t]; });
      return off.length ? '<div class="mx bye"><div class="mx-row">' + (tms ? '<span></span>' : '') + '<span class="side r">' + off.map(function (t) { return tlink(D, t, ''); }).join(', ') + '</span><span class="sc"><span class="mut">Bye</span></span><span class="side l"></span><span class="rd"></span></div></div>' : '';
    }
    // unplayed matches on one day run in start-time order, ones without a posted time last (2026-12-22)
    function mins(x) { var m = D.matches[x], t = m && !m.r && !m.rd && /^(\d+)(?::(\d+))?([ap])m/.exec(mTime(m)); return t ? (+t[1] % 12 + (t[3] === 'p' ? 12 : 0)) * 60 + +(t[2] || 0) : 1e4; }
    if (tms && !opts.dateCol) {
      var dayAt = {}; mids.forEach(function (x, i) { var m = D.matches[x]; if (m && dayAt[m.d] == null) dayAt[m.d] = i; });
      mids = mids.map(function (x, i) { return [x, i, D.matches[x] ? dayAt[D.matches[x].d] : i, mins(x)]; }).sort(function (x, y) { return x[2] - y[2] || x[3] - y[3] || x[1] - y[1]; }).map(function (x) { return x[0]; });
    }
    mids.forEach(function (mid) {
      var m = D.matches[mid];
      if (!m) return;
      if (m.d !== lastDay && !opts.dateCol) { out += byeRow(lastDay) + '<div class="dh">' + esc(wdDate(m.d)) + (shared(m.d) ? ' <span class="dht">' + esc(shared(m.d)).replace(' / ', ', ') + '</span>' : '') + '</div>'; lastDay = m.d; lastRd = ''; }
      if (m.rd && m.rd !== lastRd && !opts.dateCol) { out += '<div class="dh rdh">' + esc(m.rd) + '</div>'; lastRd = m.rd; }
      // phones show each team's short name (S. Trail, SoHi 1) so a name stays on one line (Shirin, 2026-12-02)
      function both(side) {
        var f = sideName(D, m, side), sh = sideName(D, m, side, true);
        var nm = sh && sh !== f ? '<span class="snf">' + esc(f) + '</span><span class="sns">' + esc(sh) + '</span>' : esc(f);
        return up && D.teams[m[side]] ? '<a href="' + esc(teamUrl(D.year, D.season, m[side])) + '">' + nm + '</a>' : nm;
      }
      // a match with no lines yet has nothing to open, so its team names go to the team pages (Shirin, 2026-12-22);
      // tapping a played one opens its lines
      var up = !(m.lines || []).length;
      var hn = opts.champ ? champSide(D, opts.champ, m.hk, opts.local, up) : both('h');
      var an = opts.champ ? champSide(D, opts.champ, m.ak, opts.local, up) : both('a');
      var r = m.r, hw = r && r[2] === 'h', aw = r && r[2] === 'a';
      // before it's played: the arrow points at the favorite with its chance, from both Sharks lineups (Shirin's round 21)
      var score = r && opts.pill ? '<span class="scp ' + (r[2] === 'h' ? 'wp' : r[2] === 'a' ? 'lp' : 'np') + '">' + r[0] + '–' + r[1] + '</span>' : r ? (r[0] + '–' + r[1]) : m.fp != null && m.h && m.a ? '<a class="oddl" href="' + esc(oddsUrl(D, m.h, m.a)) + '">' + winTag(m.fp >= 50 ? m.fp : 100 - m.fp, m.fp >= 50, true) + '</a>' : '<span class="mut">–</span>';
      // the games number centers under the match score; the word hangs off to its left (Shirin, 2026-12-02)
      var by = m.tb && tieBy(m, true), tb = by ? tieTwo(by, hw) : '';
      // round 31 B (Shirin's pick, 2026-12-22): the odds going in sit under a played score, arrow at the winner like the
      // match page. Team matchups' head to head (opts.dateCol) keeps its one-line rows
      var gi = !opts.dateCol && (hw || aw) ? goingIn(m) : null;
      // expanded lines stack like player pages: one player per line, one set per line (Shirin, 2026-12-03)
      var lines = (m.lines || []).map(function (l) {
        var sc = l.w === 'a' ? flip(l.s) : l.s;
        // a defaulted line says "default" on the empty side, with its score in grey italics, like the match page (Shirin, 2026-12-22)
        var none = '<em class="dfm">default</em>', dflt = !l.h.length || !l.a.length;
        return lnChip(l.l) + '<span class="side r' + (offW(l) === 'h' ? ' won' : '') + '">' + (l.h.map(function (x) { return plinkFit(D, x) + dqMark(l, x); }).join('') || none) + '</span>' +
          '<span class="sc" style="color:#3F4A40">' + (sc ? String(sc).split(/\s+/).map(function (x, i, all) { return '<span class="st' + (dflt ? ' set dset' : '') + '">' + tmSet(l, i, all, esc(x)) + '</span>'; }).join('') : '—') + ovr(l) + '</span><span class="side l' + (offW(l) === 'a' ? ' won' : '') + '">' + (l.a.map(function (x) { return plinkFit(D, x) + dqMark(l, x); }).join('') || none) + '</span>';
      }).join('');
      // start times get their own column on the left, by the date (Shirin, 2026-12-21); the center stays for the score
      out += '<div class="mx' + (up ? ' up' : '') + '" data-m="' + esc(mid) + '"><div class="mx-row"' + (up ? '' : ' role="button" tabindex="0"') + '>' + (tms ? '<span class="tm0">' + (opts.dateCol ? esc(md(m.d)) : shared(m.d) ? '' : mTimeH(m)) + '</span>' : '') +
        '<span class="side r' + (hw ? ' won' : '') + '">' + hn + '</span><span class="sc">' + score + '</span>' +
        '<span class="side l' + (aw ? ' won' : '') + '">' + an + '</span><span class="rd">' + tb + '</span>' + (gi != null ? '<span class="gi">' + winTag(hw ? gi : 100 - gi, hw) + '</span>' : '') + '</div>' +
        (lines ? '<div class="mx-lines" hidden><div class="lg-lines">' + lines + '</div><a class="go" href="' + esc(matchUrl(D.year, D.season, mid)) + '">Match page ›</a></div>' : '') + '</div>';
    });
    out += byeRow(lastDay);
    // round 12 A (Shirin's pick, 2026-12-21): the home team is the left column, said once over the columns
    // before any score is in, the center column is the favorite's odds: say so (Shirin, 2026-12-21)
    var odds = mids.some(function (x) { var m = D.matches[x]; return m && m.fp != null; }) &&
      !mids.some(function (x) { var m = D.matches[x]; return m && m.r; }) ? 'Odds' : '';
    var hah = out && !opts.champ && !opts.noHA ? '<div class="mx"><div class="mx-row hah">' + (tms ? '<span></span>' : '') + '<span class="side r">Home</span><span class="sc">' + odds + '</span><span class="side l">Away</span><span class="rd"></span></div></div>' : '';
    return '<div class="sch' + (tms ? ' tms' : '') + '">' + hah + out + '</div>';
  }
  // schedule date headers read "Sat, Jan 2" (Shirin picked round 22 C, 2026-12-22)
  function wdDate(d) {
    var x = /^(\d+)\/(\d+)\/(\d+)$/.exec(d || ''); if (!x) return mdy(d);
    var t = new Date(+x[3] < 100 ? 2000 + +x[3] : +x[3], x[1] - 1, +x[2]);
    return ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][t.getDay()] + ', ' +
      ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][t.getMonth()] + ' ' + t.getDate();
  }
  // what settled a tied match, winner or `home` side first: ['sets', '5–4'], ['games', '43–38'] or ['', '#1 doubles']
  // (Shirin's pick, 2026-12-21). tb = [home sets, away sets, home games, away games]
  function tieBy(m, home) {
    var t = m.tb, k = t[0] !== t[1] ? 0 : 2;
    if (k && t[2] === t[3] && m.r && m.r[2]) return ['', 'D1'];
    return [k ? 'games' : 'sets', home ? t[k] + '–' + t[k + 1] : t[k + 1] + '–' + t[k]];
  }
  // what decided a 2–2, in the order the teams show: "5–4 sets", "39–31 games"; a #1 doubles decision is "‹ D1 win",
  // the arrow pointing at the team that won it (Shirin, 2026-12-22). One team on the line (team list): "D1 win" / "D1 loss"
  function tieText(by, won) { return by[0] ? by[1] + ' ' + by[0] : 'D1 ' + (won ? 'win' : 'loss'); }
  // the number centers under the match score and the word hangs off to its right (Shirin, 2026-12-22)
  function tieTwo(by, leftWon) { return by[0] ? '<span class="tb"><span class="tbg" aria-hidden="true">' + by[0] + ' </span>' + by[1] + ' ' + by[0] + '</span>' : leftWon ? WC_L + ' D1 win' : 'D1 win ' + WC_R; }
  // time ran out during a set (l.tm counts from the last): a small clock beside it, drawn by .tmk (Shirin, 2026-12-28)
  function tmSet(l, i, sets, h) { return l.tm && i === sets.length - l.tm ? '<span class="tmk">' + h + '</span>' : h; }
  function flip(s) { return String(s || '').split(/\s+/).map(function (x) { var p = x.split('-'); return p.length === 2 ? p[1] + '-' + p[0] : x; }).join(' '); }
  document.addEventListener('click', function (e) {
    // anywhere on the match's top row toggles its lines, gaps included (Shirin, 2026-12-02)
    var mx = e.target.closest && e.target.closest('.mx');
    if (!mx || e.target.closest('a') || e.target.closest('.mx-lines')) return;
    var ln = mx.querySelector('.mx-lines');
    if (!ln) return;
    ln.hidden = !ln.hidden; mx.classList.toggle('open', !ln.hidden);
    fitLines(ln);
  });
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('.tabs button');
    if (!b) return;
    var card = b.closest('.card');
    if (!card) return;
    card.querySelectorAll('.tabs button').forEach(function (x) { x.classList.toggle('on', x === b); });
    card.querySelectorAll('[data-panel]').forEach(function (p) { p.hidden = p.getAttribute('data-panel') !== b.getAttribute('data-tab'); });
    liftHeads();
  });

  // Standings cards: the Matches / Lines / Sets titles move up into the card's title row when
  // nothing there is in their way, else just under whatever is (the tabs), so the table starts
  // higher (Shirin, 2026-12-02)
  function inkBox(e) { var r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect(); }
  function liftHeads() {
    document.querySelectorAll('.card .sg').forEach(function (sg) {
      var wrap = sg.parentNode, card = sg.closest('.card'), ghs = sg.querySelectorAll('.gh');
      wrap.style.marginTop = '';
      if (!ghs.length || !sg.offsetParent) return;
      var g0 = ghs[0].getBoundingClientRect(), g1 = ghs[ghs.length - 1].getBoundingClientRect();
      var obs = Array.prototype.filter.call(card.querySelectorAll('.ct, .tabs, .more'), function (e) {
        return !wrap.contains(e) && e.offsetParent && (e.compareDocumentPosition(wrap) & Node.DOCUMENT_POSITION_FOLLOWING);
      });
      if (!obs.length) return;
      var t = inkBox(obs[0]), top = t.top + (t.height - g0.height) / 2;
      obs.forEach(function (e) {
        var r = e.classList.contains('ct') || e.classList.contains('sm') ? inkBox(e) : e.getBoundingClientRect();
        if (r.right + 12 > g0.left && r.left - 12 < g1.right) top = Math.max(top, r.bottom + 4);
      });
      var lift = g0.top - top;
      if (lift > 1) wrap.style.marginTop = (-lift).toFixed(1) + 'px';
    });
  }
  (function () {
    var m = document.getElementById('main');
    if (m && window.MutationObserver) new MutationObserver(function () { requestAnimationFrame(liftHeads); }).observe(m, { childList: true });
    window.addEventListener('resize', function () { requestAnimationFrame(liftHeads); });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(liftHeads);
  })();

  // years with matches, newest first: a year whose teams are still forming in registration (IX.reg) is in the
  // pickers but never the default (Shirin, 2026-12-10)
  function playYears(IX) { var r = IX.reg || []; var ys = Object.keys(IX.years).sort().reverse(); var p = ys.filter(function (y) { return r.indexOf(y) < 0; }); return p.length ? p : ys; }
  TM.playYears = playYears;

  // ---------- filter chips for a league context
  function leagueChips(D, IX, L, extra) {
    keepLevel(L.div, L.level);
    // the league here for this gender and tag at the last level looked at
    function lastHit(dv, t) {
      var at = function (lv) { return Object.keys(here).find(function (k) { var x = here[k]; return x.div === dv && x.tag === t && x.level === lv; }); };
      return at(lastLevel(dv, at));
    }
    var ys = Object.keys(IX.years).sort().reverse();
    var yItems = ys.map(function (y) {
      var s = IX.years[y][L.season], ok = s && s[L.lid];
      var tgt = ok ? leagueUrl(y, L.season, L.lid) : u('leagues.html', { y: y });
      return { label: y, href: tgt, on: +y === D.year };
    });
    var cur = IX.years[String(D.year)] || {};
    var sItems = SEAS.filter(function (s) { return cur[s]; }).map(function (s) {
      var hit = Object.keys(cur[s]).find(function (k) { var x = cur[s][k]; return x.div === L.div && x.level === L.level && x.tag === L.tag; }) ||
                Object.keys(cur[s]).find(function (k) { var x = cur[s][k]; return x.div === L.div && x.level === L.level; });
      return hit ? { label: cap(s), href: leagueUrl(D.year, s, hit), on: s === D.season } : { label: cap(s), dim: 1 };
    });
    var here = cur[D.season] || {};
    var tags = []; Object.keys(here).forEach(function (k) { if (tags.indexOf(here[k].tag) < 0) tags.push(here[k].tag); });
    tags.sort(tagCmp);
    var tItems = tags.map(function (t) {
      var hit = Object.keys(here).find(function (k) { var x = here[k]; return x.tag === t && x.div === L.div && x.level === L.level; }) ||
                lastHit(L.div, t) ||
                Object.keys(here).find(function (k) { var x = here[k]; return x.tag === t && x.div === L.div; });
      return hit ? { label: t, href: leagueUrl(D.year, D.season, hit), on: t === L.tag } : { label: t, dim: 1 };
    });
    var lvls = Object.keys(here).filter(function (k) { return here[k].div === L.div && here[k].tag === L.tag; })
      .sort(function (a, b) { return parseFloat(here[a].level) - parseFloat(here[b].level); })
      .map(function (k) { return { label: here[k].level, href: leagueUrl(D.year, D.season, k), on: k === L.lid, right: here[k].n + ' teams' }; });
    var dItems = ['W', 'M', 'X'].map(function (dv) {
      var hit = dv === L.div ? L.lid : lastHit(dv, L.tag) ||
                Object.keys(here).find(function (k) { var x = here[k]; return x.div === dv && x.level === L.level && x.tag === L.tag; }) ||
                Object.keys(here).find(function (k) { var x = here[k]; return x.div === dv && x.tag === L.tag; });
      return hit ? { label: DIVN[dv], href: leagueUrl(D.year, D.season, hit), on: dv === L.div } : null;
    }).filter(Boolean);
    return '<nav class="chips" aria-label="Filters">' + pill(String(D.year), true, yItems) +
      pill(cap(D.season), true, sItems) + (tags.length > 1 || L.tag !== '18+' ? pill(L.tag, true, tItems) : '') +
      pill(DIVN[L.div], true, dItems) +  // gender beside level: the two switched most (Shirin, 2026-12-23)
      pill(L.level, true, lvls) + (extra || '') + '</nav>';
  }
  function stateItems(IX) {
    var sts = (window.TM_STATES || [[IX.state, IX.name]]).filter(function (s) { return secOf(s[0]) === secOf(IX.state); });
    return sts.map(function (s) { return { label: s[1], href: HOME + '?st=' + s[0].toLowerCase(), on: s[0] === IX.state }; });
  }

  function need(keys) {
    var y = Q.get('y'), s = Q.get('s');
    return Promise.all([load(ST + '/' + y + '-' + s), load(ST + '/index')]);
  }
  function main() { return document.getElementById('main'); }
  function notFound(msg) { main().innerHTML = '<div class="wrap"><p class="mut">' + esc(msg || 'Nothing here yet.') + ' <a href="' + HOME + '">Home</a></p></div>'; }

  // =====================================================================
  // League page
  // =====================================================================
  // ---------- page tabs (team + league pages): one pill above the cards, the chosen tab kept in the URL hash
  function pageTabs(tabs) {
    return '<section class="sec ptabs-row"><span class="tabs ptabs" role="tablist">' + tabs.map(function (x) {
      return '<button role="tab" data-ptab="' + x[0] + '">' + x[1] + '</button>';
    }).join('') + '</span></section>';
  }
  function wireTabs(dflt) {
    var bar = main().querySelector('.ptabs');
    if (!bar) return;
    function show(k) {
      if (!bar.querySelector('[data-ptab="' + k + '"]')) k = dflt;
      bar.querySelectorAll('button').forEach(function (b) { var on = b.dataset.ptab === k; b.classList.toggle('on', on); b.setAttribute('aria-selected', on); });
      main().querySelectorAll('[data-psec]').forEach(function (s) { s.hidden = s.dataset.psec.split(' ').indexOf(k) < 0; });  // a section can serve several tabs
      main().querySelectorAll('[data-panel]').forEach(function (p) { p.hidden = p.dataset.panel !== k; });
      if (window.TM && TM.fitPins) TM.fitPins();
      liftHeads();
      main().querySelectorAll('.scroll-x').forEach(function (x) {  // a tab shown for the first time pins its names now
        var g = x.firstElementChild;
        if (g && x.offsetParent && (g.classList.contains('ro') || g.classList.contains('sg'))) pinNames(x);
      });
    }
    bar.addEventListener('click', function (e) {
      var b = e.target.closest('button[data-ptab]');
      if (!b) return;
      show(b.dataset.ptab);
      try { history.replaceState(null, '', '#' + b.dataset.ptab); } catch (err) { location.hash = b.dataset.ptab; }
    });
    window.addEventListener('hashchange', function () { show(location.hash.slice(1)); });
    show(location.hash.slice(1) || dflt);
  }

  function renderLeague(D, IX) {
    var L = D.leagues[Q.get('l')];
    if (!L) return notFound('That league isn’t in our data.');
    setTitle(leagueName(D, L), D.stateName);
    var nfl = L.flights.length;
    var head = '<section class="sec col">' + leagueChips(D, IX, L) +
      '<div class="col" style="gap:4px"><div class="cmp-row"><h1 class="t">' + esc(leagueTitle(L)) + '</h1>' + cmpLink('team-matchups.html#l=' + [ST, D.year, D.season, L.lid].join('~')) + '</div>' +
      // the pills already say year, season, league and state: only what they don't (Shirin, 2026-12-02)
      '<div class="sub">' + (nfl > 1 ? nfl + ' flights' : '1 flight') + ((L.champs || {}).Districts || L.status === 'registration' || secOf(ST) === 'Mid-Atlantic' ? '' : ' · No Districts') +
      ' · <span class="st-pill st-' + L.status + '">' + (L.status === 'complete' ? 'Complete' : L.status === 'registration' ? 'Registration' : 'In progress') + '</span></div></div></section>';
    var fl = L.flights.map(function (f, i) {
      var rows = f.st.map(function (r, j) {
        var t = D.teams[r[0]];
        // teams still forming in registration have no places yet (Shirin, 2026-12-10)
        return { place: L.status === 'registration' ? '' : j + 1, label: tlink(D, r[0], '', { cap: true, both: true }) + dqTag(D, r[0]), tag: tagHtml(t && t.far), st: r.slice(1), href: t ? teamUrl(D.year, D.season, r[0]) : '' };
      });
      // the page tabs say Standings / Matches, so a card is titled only by its flight's name
      return '<div class="card col" data-fl="' + i + '" style="flex:0 1 auto;gap:14px">' + (f.name ? '<span class="ct">' + esc(f.name) + '</span>' : '') +
        '<div data-panel="st">' + (L.status === 'registration' ? regTable(D, f, i) : standings(rows, { rows: true })) + '</div><div data-panel="sc" hidden style="width:0;min-width:100%">' + (f.mids.length ? schedule(D, f.mids) /* byes show on team pages only (Shirin, 2026-12-21) */ : '<span class="mut">No schedule posted yet</span>') + '</div></div>';
    }).join('');
    // Schedule's "All" tab: every flight's matches in one list by date (Shirin, 2026-12-21: stacked cards read as
    // Flight A only)
    if (L.flights.length > 1) {
      var dkey = function (d) { var t = Date.parse(d); return isNaN(t) ? 0 : t; };
      var allM = [].concat.apply([], L.flights.map(function (f) { return f.mids; }))
        .filter(function (x) { return D.matches[x]; })
        .sort(function (a, b) { return dkey(D.matches[a].d) - dkey(D.matches[b].d); });
      if (allM.length) fl += '<div class="card col" data-fl="all" hidden style="flex:0 1 auto;gap:14px"><div data-panel="sc" style="width:0;min-width:100%">' + schedule(D, allM) + '</div></div>';
    }
    // Singles / Doubles: the old dashboard's explorer, one tab each (Shirin, 2026-12-07)
    // Singles / Doubles tabs appear only once the league has played lines (Shirin, 2026-12-16), and they are the
    // state explorer itself, limited to this league (Shirin, 2026-12-16: "we should never have to do double duty")
    var xpOn = (IX.xp || []).map(String).indexOf(String(D.year)) >= 0 && leagueMids(D, L).some(function (x) {
      var m = D.matches[x]; return m && (m.lines || []).some(function (ln) { return ln.w === 'h' || ln.w === 'a'; });
    });
    // F1 (Shirin's pick, 2026-12-21): flights become tabs under Standings / Schedule. The schedule always uses them;
    // standings stay stacked so every team shows at once, until the league has 20+ teams in all
    var nTeams = L.flights.reduce(function (a, f) { return a + f.st.length; }, 0), stTabs = nTeams >= 20;
    // before any schedule is posted, the Schedule tab is one short note, not an empty card per flight (Shirin, 2026-12-21)
    var noSched = L.flights.every(function (f) { return !f.mids.length; });
    // Playoffs: dates and places still to come sit after the matches (under them on phones). The flights row ends with a
    // Playoffs tab: those dates and every stage played so far (Shirin, 2026-12-27: "All, Flight A, B, Playoffs", not up
    // beside Standings and Matches)
    var PD = poDates(D, L, IX), PR = playoffs(D, L), poTab = !!(PD.rows.length || PR);
    var ftPs = (stTabs ? ['st'] : []).concat(noSched ? [] : ['sc']).join(' ');
    var ftabs = (nfl > 1 || poTab) && ftPs ? '<section class="sec ftabs-row" data-psec="' + ftPs + '"><span class="tabs ftabs"><a class="xtb" href="#" data-ft="-1">All</a>' + (nfl > 1 ? L.flights : []).map(function (f, i) {
      return '<a class="xtb" href="#" data-ft="' + i + '">' + esc(f.name || 'Flight ' + (i + 1)) + '</a>';
    }).join('') + (poTab ? '<a class="xtb" href="#" data-ft="po">Playoffs</a>' : '') + '</span></section>' : '';
    main().innerHTML = head + pageTabs([['st', 'Standings'], ['sc', 'Matches']].concat(xpOn ? [['sg', 'Singles'], ['db', 'Doubles']] : [])) + ftabs +
      '<section class="sec row" data-psec="st sc">' + fl + poDatesCard(PD, ' data-panel="sc"') + '</section>' +
      (PD.rows.length ? '<section class="sec row po-only" hidden>' + poDatesCard(PD) + '</section>' : '') + '<div class="po-res" data-psec="st sc">' + PR + '</div>' +
      (xpOn ? '<div data-psec="sg" hidden></div><div data-psec="db" hidden></div>' : '') + '<div style="height:40px"></div>';
    if (xpOn) {
      var years = (IX.xp || []).map(String).sort().reverse();
      load(ST + '/xp-' + D.year).then(function (X) {
        if (!X) return;
        ['sg', 'db'].forEach(function (k) {
          var root = main().querySelector('[data-psec="' + k + '"]');
          xpPaint(IX, X, { y: String(D.year), v: k }, years, { root: root, lid: L.lid, L: { season: D.season, div: L.div, tag: L.tag, level: L.level } });
        });
      });
      // a hidden tab can't measure its names: paint again when it opens
      main().querySelector('.ptabs').addEventListener('click', function (e) {
        var b = e.target.closest('button[data-ptab]'), root = b && main().querySelector('[data-psec="' + b.dataset.ptab + '"]');
        if (root && root._xpRepaint) setTimeout(function () { root._xpRepaint(root._xpF); }, 0);
      });
    }
    wireTabs('st');
    if (nfl > 1 || ftabs) {
      // "All" first and on by default: every flight stacked with its title (Shirin, 2026-12-21)
      var FL = -1;
      var paintFl = function () {
        var on = main().querySelector('.ptabs button.on'), k = on ? on.dataset.ptab : 'st';
        var po = FL === 'po' && ftPs.split(' ').indexOf(k) >= 0;  // a tab without the flights row shows everything
        var FLn = k === 'sc' && noSched ? 0 : FL === 'po' ? -1 : FL, tabbed = (k === 'sc' || (k === 'st' && stTabs)) && FLn >= 0;
        main().querySelectorAll('.ftabs .xtb').forEach(function (a) { a.classList.toggle('on', a.dataset.ft === String(FL)); });
        var oneList = nfl > 1 && k === 'sc' && FLn < 0;  // Schedule + All: the merged list only
        main().querySelectorAll('.card[data-fl]').forEach(function (c) {
          if (c.dataset.fl === 'all') { c.hidden = !oneList; c.classList.toggle('fl-one', oneList); return; }
          c.hidden = oneList || (tabbed && +c.dataset.fl !== FLn);
          c.classList.toggle('fl-one', tabbed);
        });
        main().classList.toggle('po-on', po);  // Playoffs: only its dates and stages (site.css)
      };
      var ftEl = main().querySelector('.ftabs');
      if (ftEl) ftEl.addEventListener('click', function (e) {
        var a = e.target.closest('[data-ft]'); if (!a) return;
        e.preventDefault(); FL = a.dataset.ft === 'po' ? 'po' : +a.dataset.ft; paintFl();
        if (window.TM && TM.fitPins) TM.fitPins();
      });
      main().querySelector('.ptabs').addEventListener('click', function () { setTimeout(paintFl, 0); });
      window.addEventListener('hashchange', function () { setTimeout(paintFl, 0); });
      paintFl();
    }
  }

  function xpDate(d) { var m = /(\d+)\/(\d+)\/(\d+)/.exec(d || ''); return m ? +m[3] * 10000 + +m[1] * 100 + +m[2] : 0; }
  function leagueMids(D, L) {
    var out = [];
    L.flights.forEach(function (f) { out = out.concat(f.mids); });
    STAGES.forEach(function (s) { stageChamps(D, L, s).forEach(function (C) { out = out.concat(C.mids); }); });
    return out;
  }

  // =====================================================================
  // Singles & Doubles explorer, a whole state (Shirin, 2026-12-07: "directory level for an entire state")
  // =====================================================================
  // Filters live in the hash (the staging viewer drops query strings): y, v (sg/db), season, div, tag, level,
  // with (partner's id), vs (opponent's id), pair (with's partner: opens that pair and scrolls to it). One year loads at a time (sitedata/<st>/xp-<year>.js).
  function xpHash() { var o = {}; new URLSearchParams(location.hash.slice(1)).forEach(function (v, k) { o[k] = v; }); return o; }
  function xpHref(f, o) {
    var x = Object.assign({}, f, o), p = new URLSearchParams();
    Object.keys(x).forEach(function (k) { if (x[k] !== '' && x[k] != null) p.set(k, x[k]); });
    return '#' + p.toString();
  }
  // a Tri-Level line plays at one level of the set: D1 the top, D2 the middle, D3 the bottom (Shirin, 2026-12-04)
  function xpLineLevel(lv, line) {
    var ls = String(lv).split('/');
    if (ls.length < 2) return lv;
    ls.sort(function (a, b) { return parseFloat(b) - parseFloat(a); });
    var i = /^D(\d)$/.exec(line); return i && ls[+i[1] - 1] ? ls[+i[1] - 1] : lv;
  }
  function xpFavText(p) { return p == null ? '' : p >= 50 ? p + '% fav' : p + '% underdog'; }
  function renderExplorer(IX) {
    var years = (IX.xp || []).map(String).sort().reverse();
    if (!years.length) return notFound('No match data for this state yet.');
    var f = xpHash();
    // January opens on the past 12 months, so the list isn't one match deep; from February 1 it opens on the new year
    // (Shirin's J1, 2026-12-28). Both years' lines, "12" in the address
    var now = new Date(), ny = now.getFullYear(), ys12 = [ny, ny - 1].map(String).filter(function (y) { return years.indexOf(y) >= 0; });
    if (now.getMonth() === 0 && ys12.length) years.unshift('12');
    if (years.indexOf(f.y) < 0) f.y = years[0];
    if (f.v !== 'db') f.v = 'sg';
    main().innerHTML = '<section class="sec"><p class="mut">Loading…</p></section>';
    (f.y === '12' ? Promise.all(ys12.map(function (y) { return load(ST + '/xp-' + y); })).then(function (Xs) {
      return xpJoin(Xs.filter(Boolean), (ny - 1) * 10000 + 100 + now.getDate());
    }) : load(ST + '/xp-' + f.y)).then(function (X) {
      if (!X) return notFound('No match data for that year.');
      xpPaint(IX, X, f, years);
    });
  }
  // several years' lines (newest first) as one, from a day on: people once, as the newest year has them; teams and
  // leagues keep their own year, which their links need
  function xpJoin(Xs, since) {
    if (!Xs.length) return null;
    var O = { state: Xs[0].state, year: Xs[0].year, P: [], T: [], L: [], M: [], R: [] }, pix = {};
    Xs.forEach(function (X) {
      var pm = X.P.map(function (p) { if (pix[p[0]] == null) { pix[p[0]] = O.P.length; O.P.push(p); } return pix[p[0]]; });
      var t0 = O.T.length, l0 = O.L.length, mm = {};
      X.T.forEach(function (t) { var c = t.slice(); c[4] = X.year; O.T.push(c); });
      X.L.forEach(function (l) { var c = l.slice(); c[5] = X.year; O.L.push(c); });
      function tm(v) { return typeof v === 'number' ? v + t0 : v; }
      function pr(v) { return typeof v === 'number' ? pm[v] : v; }
      X.R.forEach(function (r) {
        var m = X.M[r[0]]; if (xpDate(m[1]) < since) return;
        if (mm[r[0]] == null) { mm[r[0]] = O.M.length; var c = m.slice(); c[2] += l0; c[3] = tm(c[3]); c[4] = tm(c[4]); O.M.push(c); }
        var q = r.slice(); q[0] = mm[r[0]]; q[2] = r[2].map(pr); q[3] = r[3].map(pr); O.R.push(q);
      });
    });
    return O;
  }
  // opt (league page tabs, Shirin 2026-12-16: "it should reuse the same code"): { root, lid } paints this same
  // explorer inside the league's Singles/Doubles tab, its lines limited to that league, with no state filter menus
  function xpPaint(IX, X, f, years, opt) {
    var R = opt ? opt.root : main();
    var OLD = f.y !== '12' && f.y !== years.filter(function (y) { return y !== '12'; })[0];  // a past year: NTRP and shIQ headers say "then" (Shirin, 2026-12-08)
    var kind = f.v, P = X.P, pairId = f.pair;
    delete f.pair;  // used once, so the filter links on the page don't carry it along
    function pref(r) { return typeof r === 'number' ? P[r] : null; }
    function pname(r) { var p = pref(r); return p ? p[1] : String(r).replace(/^~/, ''); }
    var LEFT = {}; (IX.lefty || []).forEach(function (pg) { LEFT[pg] = 1; });
    function lefty(p) { return p && p[2] && LEFT[p[2]] ? '<img class="lefty" src="' + esc(ROOT) + 'assets/lefty.png" alt="Lefty" width="10" height="14">' : ''; }  // Shirin's L hand (2026-12-09)
    // with a partner picked, she's just her first name in the rows below: the pill above has her full name (Shirin, 2026-12-22)
    function plk1(r) {
      var p = pref(r); if (withIx == null || r !== withIx || !p) return plk(r);
      var fn = esc(String(p[1]).split(' ')[0]) + lefty(p);
      return p[2] ? '<a href="' + esc(ROOT + p[2]) + '" class="nw">' + fn + '</a>' : '<span class="nw">' + fn + '</span>';
    }
    function plk(r, cls) { var p = pref(r), c = cls == null ? 'nw' : cls; return p && p[2] ? '<a href="' + esc(ROOT + p[2]) + '" class="' + c + '">' + esc(p[1]) + lefty(p) + '</a>' : '<span class="' + c + '">' + esc(pname(r)) + '</span>'; }
    var pidIx = {}; P.forEach(function (p, i) { pidIx[p[0]] = i; });
    // a pair lists the higher NTRP first, then the higher shIQ, then by name (Shirin, 2026-12-08)
    function pairOrder(a, b) {
      var pa = pref(a), pb = pref(b), na = pa ? parseFloat(pa[3]) || 0 : 0, nb = pb ? parseFloat(pb[3]) || 0 : 0;
      var qa = pa ? (pa[6] != null ? pa[6] : pa[4]) || 0 : 0, qb = pb ? (pb[6] != null ? pb[6] : pb[4]) || 0 : 0;
      return nb - na || qb - qa || pname(a).localeCompare(pname(b));
    }
    var withIx = f.with != null ? pidIx[f.with] : null, vsIx = f.vs != null && kind === 'db' ? pidIx[f.vs] : null;  // singles has no opponent search: a player's own page covers it (Shirin, 2026-12-08)
    // ---- filter pills, built from what this year has
    var Ls = X.L, seasons = [], divs = [], tags = [], lvls = [];
    // menus offer only leagues and levels that have lines of this kind: no singles at combo levels like 9.0
    // (Shirin, 2026-12-16)
    var kindCh = kind === 'db' ? 'D' : 'S', hasL = {}, lineLv = {};
    X.R.forEach(function (r) {
      if (r[1].charAt(0) !== kindCh) return;
      var li = X.M[r[0]][2], l = Ls[li];
      hasL[li] = 1;
      (lineLv[li] || (lineLv[li] = {}))[xpLineLevel(l[4], r[1])] = 1;
    });
    var Lk = Ls.map(function (l, i) { return hasL[i] ? [l, i] : null; }).filter(Boolean);
    seasons = SEAS.filter(function (s) { return Lk.some(function (x) { return x[0][0] === s; }); });
    Lk.forEach(function (x) {
      var l = x[0];
      if (f.season && l[0] !== f.season) return;
      if (divs.indexOf(l[3]) < 0) divs.push(l[3]);
      if (f.div && l[3] !== f.div) return;
      if (tags.indexOf(l[2]) < 0) tags.push(l[2]);
      if (f.tag && l[2] !== f.tag) return;
      Object.keys(lineLv[x[1]]).forEach(function (v) { if (lvls.indexOf(v) < 0) lvls.push(v); });
    });
    divs = ['W', 'M', 'X'].filter(function (d) { return divs.indexOf(d) >= 0; });
    tags.sort(tagCmp); lvls.sort(function (a, b) { return parseFloat(a) - parseFloat(b); });
    keepLevel(f.div, f.level);
    function hasLv(d, lv) { return Lk.some(function (x) { var l = x[0]; return l[3] === d && (!f.season || l[0] === f.season) && (!f.tag || l[2] === f.tag) && lineLv[x[1]][lv]; }); }
    function items(key, vals, lab) {
      var o0 = {}; o0[key] = '';
      return [{ label: 'All', href: xpHref(f, o0), on: !f[key] }].concat(vals.map(function (v) { var o = {}; o[key] = v; if (key === 'div' && v !== f.div) o.level = levelFor(v, f.level, function (lv) { return hasLv(v, lv); }); return { label: lab ? lab(v) : v, href: xpHref(f, o), on: f[key] === v }; }));
    }
    var pills = '<nav class="chips">' +
      pill(f.y === '12' ? '12 mo.' : f.y, true, years.map(function (y) { return { label: y === '12' ? 'Past 12 months' : y, href: xpHref(f, { y: y, with: f.with, vs: f.vs }), on: y === f.y }; })) +
      pill(f.season ? cap(f.season) : 'Season', !!f.season, items('season', seasons, cap)) +
      pill(f.tag || 'League', !!f.tag, items('tag', tags)) +
      pill(f.div ? DIVN[f.div] : 'Gender', !!f.div, items('div', divs, function (d) { return DIVN[d]; })) +
      pill(f.level || 'Level', !!f.level, items('level', lvls)) + '</nav>';
    // ---- lines in scope
    var want = kind === 'db' ? 'D' : 'S';
    var box = {};
    X.R.forEach(function (r) {
      if (r[1].charAt(0) !== want) return;
      var m = X.M[r[0]], l = Ls[m[2]];
      if (opt && l[1] !== opt.lid) return;
      if (f.season && l[0] !== f.season) return;
      if (f.div && l[3] !== f.div) return;
      if (f.tag && l[2] !== f.tag) return;
      if (f.level && xpLineLevel(l[4], r[1]) !== f.level) return;
      var n = r[2].length;
      ['h', 'a'].forEach(function (s, si) {
        var me = si ? r[3] : r[2], op = si ? r[2] : r[3];
        if (!me.length || (want === 'S' ? me.length !== 1 : me.length !== 2)) return;
        if (withIx != null && kind === 'db' && me.indexOf(withIx) < 0) return;
        if (withIx != null && kind === 'sg' && me[0] !== withIx) return;  // singles: one player's lines (from their profile, Shirin 2026-12-08)
        if (vsIx != null && op.indexOf(vsIx) < 0) return;
        var won = r[5] === s, tm = si ? m[4] : m[3], otm = si ? m[3] : m[4];
        if (typeof tm !== 'number') return;  // only this state's teams get rows; other states' playoff teams are opponents
        var q = r[7] || [], mq = me.map(function (_, i) { return q[si ? n + i : i] || null; }), oq = op.map(function (_, i) { var v = q[si ? i : n + i]; return v ? v[0] : null; });
        var refs = me.length > 1 ? me.slice().sort(pairOrder) : me;
        var k = refs.join('|');
        var row = box[k] || (box[k] = { refs: refs, teams: {}, games: [] });
        if (typeof tm === 'number') row.teams[tm] = (row.teams[tm] || 0) + 1;
        var sc = String(r[4] || '').split(/\s+/).filter(Boolean).map(function (x) { var p = x.split('-'); return p.length === 2 && !won ? p[1] + '-' + p[0] : x; }).join(' ');
        row.games.push({ mi: r[0], mid: m[0], d: m[1], dk: xpDate(m[1]), l: r[1], won: won, s: sc, opp: op, otm: otm, lg: l, stage: m[5],
          fav: r[6] == null ? null : (s === 'h' ? r[6] : 100 - r[6]), q: mq, oq: oq, dflt: !op.length });
      });
    });
    var rows = Object.keys(box).map(function (k) {
      var r = box[k];
      r.games.sort(function (a, b) { return b.dk - a.dk || b.mi - a.mi; });  // newest first, like the rest of the site (Shirin, 2026-12-08)
      var tk = Object.keys(r.teams).sort(function (a, b) { return r.teams[b] - r.teams[a]; });
      r.tid = tk.length ? +tk[0] : null; r.nt = tk.length;
      r.w = r.games.filter(function (g) { return g.won; }).length; r.lo = r.games.length - r.w;
      var oqs = [];
      r.games.forEach(function (g) { if (g.oq.length && g.oq.every(function (x) { return x != null; })) oqs.push(g.oq.reduce(function (a, b) { return a + b; }, 0) / g.oq.length); });
      r.opp = oqs.length ? oqs.reduce(function (a, b) { return a + b; }, 0) / oqs.length : null;
      var sq = r.refs.map(function (x) { var p = pref(x); return !p ? null : kind === 'sg' ? (p[7] != null ? p[7] : null) : p[6] != null ? p[6] : p[4]; });  // singles: the singles rating (Shirin, 2026-12-24)
       // shIQ then: at that year's end (Shirin, 2026-12-08)
      r.sq = sq.every(function (x) { return x != null; }) ? sq.reduce(function (a, b) { return a + b; }, 0) / sq.length : null;
      r.usta = r.refs.length === 1 && pref(r.refs[0]) ? pref(r.refs[0])[3] || '' : '';
      r.n = r.refs.map(pname).join(' / ');
      r.lines = {}; r.games.forEach(function (g) { r.lines[g.l] = (r.lines[g.l] || 0) + 1; });
      var lv = {}; r.games.forEach(function (g) { var k = xpLineLevel(g.lg[4], g.l) + '|' + g.lg[3]; lv[k] = (lv[k] || 0) + 1; });
      r.lvls = Object.keys(lv).sort(function (a, b) { return parseFloat(a) - parseFloat(b); }).map(function (k) { return k.split('|'); });
      r.lvl = r.lvls.length ? parseFloat(r.lvls[r.lvls.length - 1][0]) : null;
      return r;
    });
    function tname(ti) { var t = X.T[ti]; return t ? t[2] : ''; }
    function tlk(ti) {
      var t = X.T[ti]; if (!t) return '';
      return '<a class="xp-tm" href="' + esc(teamUrl(t[4] || X.year, t[0], t[1])) + '">' + esc(t[2]) + '</a>';
    }
    var st = { key: 'w', desc: true, min: 3,  /* 3+ matches by default (Shirin, 2026-12-08) */ q: '', open: {}, all: false };
    if (withIx != null || vsIx != null) st.min = 1;
    // early in a year hardly anyone has 3 yet: fewer, so the list never opens empty or nearly so
    if (!opt && !f.season && !f.div && !f.tag && !f.level) while (st.min > 1 && rows.filter(function (r) { return r.games.length >= st.min; }).length < 10) st.min--;
    // from a pair's record in Matchups: their row starts open and in view (Shirin, 2026-12-23)
    var pairIx = kind === 'db' && withIx != null && pairId != null ? pidIx[pairId] : null, goRow = '';
    if (pairIx != null) { goRow = [withIx, pairIx].sort(pairOrder).join('|'); if (box[goRow]) st.open[goRow] = 1; else goRow = ''; }
    // ---- person filters (partner / opponent): pick from everyone in this year
    function chip(key, ix, label) {
      var o = {}; o[key] = '';
      return '<a class="xp-pf on" href="' + esc(xpHref(f, o)) + '" title="Clear">' + label + ' <b>' + esc(P[ix][1]) + '</b> <span class="x">×</span></a>';
    }
    var pfs = (kind === 'sg' && withIx != null ? chip('with', withIx, 'Player') : '') + (kind === 'db' ? (withIx != null ? chip('with', withIx, 'With') : '<span class="qwrap xp-pick" data-pk="with"><input placeholder="Partner" aria-label="Partner"><span class="tm-sugg" hidden></span></span>') : '') +
      (kind !== 'db' ? '' : vsIx != null ? chip('vs', vsIx, 'Vs') : '<span class="qwrap xp-pick" data-pk="vs"><input placeholder="Opponent" aria-label="Opponent"><span class="tm-sugg" hidden></span></span>');
    // Columns menu (like Players'): Team and Level start hidden (Shirin, 2026-12-07)
    var ALLC = [['t', 'Team'], ['u', 'NTRP']].concat(  // NTRP its own column for pairs too (Shirin, 2026-12-08)
      [['q', 'sh<span class="iq">I</span>Q'], ['v', 'Level'], ['w', 'W–L'], ['p', 'Win %'], ['o', 'Opp avg']], kind === 'db' ? [['l', 'Lines']] : [], [['r', 'Results']]);
    var CKEY = 'tmXpCols5' + kind, OFF = { t: 1, v: 1, p: 1, r: 1 };  // Results hidden by default too (Shirin, 2026-12-08)  // Win % hidden too: it only restates the record (Shirin, 2026-12-07)
    try { var sav = JSON.parse(localStorage.getItem(CKEY)); if (sav && typeof sav === 'object') OFF = sav; } catch (e) {}
    function heads() { return [['n', kind === 'db' ? 'Pair' : 'Player']].concat(ALLC.filter(function (c) { return !OFF[c[0]]; })); }
    var sv = {
      n: function (r) { return r.n.toLowerCase(); },
      t: function (r) { return r.tid == null ? null : tname(r.tid).toLowerCase(); },
      u: function (r) { var xs = r.refs.map(function (x) { var p = pref(x); return p ? parseFloat(p[3]) : NaN; }); if (xs.some(isNaN)) return null; return xs.reduce(function (a, b) { return a + b; }, 0) / xs.length; },
      v: function (r) { return r.lvl; },
      q: function (r) { return r.sq; },
      w: function (r) { return r.w - r.lo / 1000; },  // most wins, then fewest losses (Shirin, 2026-12-16)
      p: function (r) { return r.w / (r.w + r.lo) + (r.w + r.lo) / 1e4; },
      o: function (r) { return r.opp; },
      l: function (r) { return r.games.length; },
      r: function (r) { return r.games.length; }
    };
    var srch = '<span class="qwrap xp-q"><svg width="14" height="14" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#8E978B" stroke-width="2" fill="none"/><path d="M16.5 16.5L21 21" stroke="#8E978B" stroke-width="2"/></svg><input type="search" placeholder="Filter players or teams" aria-label="Filter"><button type="button" class="qx" aria-label="Clear" hidden>×</button></span>';
    var cols = '<span class="colwrap xp-cw"><button type="button" class="colbtn" aria-haspopup="true" aria-expanded="false">Columns</button><span class="colmenu" hidden>' +
      ALLC.map(function (c) { return '<label><span class="cl">' + c[1] + '</span><input type="checkbox" class="vh" data-c="' + c[0] + '"' + (OFF[c[0]] ? '' : ' checked') + '><span class="ck">✓</span></label>'; }).join('') + '</span></span>';
    // the tabs name the page (no title); the search sits beside them; partner, opponent, matches and Columns share one row (Shirin, 2026-12-07)
    // tabs first, then the filter pills, as on All players (Shirin, 2026-12-08)
    var vpi = [['All players', ROOT + dirFile(ST), 0], ['Singles', xpHref(f, { v: 'sg', with: '' }), kind === 'sg'], ['Doubles', xpHref(f, { v: 'db' }), kind === 'db']];
    var vp = '<span class="pill on xp-vp" data-menu="1" role="button" tabindex="0" aria-haspopup="true">' + (kind === 'db' ? 'Doubles' : 'Singles') + ' ' + CHEV('#FFFFFF') + '<span class="menu" hidden>' +
      vpi.map(function (x) { return '<a' + (x[2] ? ' class="on"' : '') + ' href="' + esc(x[1]) + '"><span>' + x[0] + '</span></a>'; }).join('') + '</span></span>';  // phones (option A, Shirin 2026-12-08)
    R.innerHTML = (opt ? '' : '<section class="sec ptabs-row xp-top">' + vp + '<span class="tabs ptabs" role="tablist"><a class="xtb" href="' + esc(ROOT + dirFile(ST)) + '">All<span class="xtb-pl"> players</span></a><a class="xtb' + (kind === 'sg' ? ' on' : '') + '" href="' + esc(xpHref(f, { v: 'sg', with: '' })) + '">Singles</a><a class="xtb' + (kind === 'db' ? ' on' : '') + '" href="' + esc(xpHref(f, { v: 'db' })) + '">Doubles</a></span>' + srch + '</section>' +
      '<section class="sec col">' + pills + '</section>') +
      '<section class="sec row last"><div class="card col xp-card" style="flex:0 1 auto;gap:12px">' + (opt ? '<div class="xp-ctl xp-srow">' + srch + '</div>' : '') + '<div class="xp-ctl">' + pfs +
      '<span class="tabs" data-xm>' + [1, 2, 3].map(function (n) { return '<button data-v="' + n + '"' + (n === st.min ? ' class="on"' : '') + '>' + (n === 1 ? 'All' : n + '+') + '</button>'; }).join('') + '</span>' + (opt ? '<a class="go xp-whole" href="' + esc(u('explorer.html', {}) + xpHref({}, { y: f.y, v: kind, season: opt.L.season || '', div: opt.L.div, tag: opt.L.tag, level: opt.L.level })) + '">All of ' + esc(IX.name || ST.toUpperCase()) + ' ›</a>' : '') + cols +
      '</div><div class="scroll-x"><div class="ro xp xps' + (kind === 'db' ? ' xpd' : '') + '"></div></div></div></section><div style="height:40px"></div>';
    var grid = R.querySelector('.xp'), inp = R.querySelector('.xp-q input'), qx = R.querySelector('.xp-q .qx');
    function detail(r) {
      // a league's own tab drops the level chip: the league already names its level (Shirin, 2026-12-16)
      return '<div class="xp-dw"><div class="xp-det xp-det2' + (opt ? ' nolv' : '') + '">' + r.games.map(function (g, gi) {
        // playoff rows sit on lavender like a player's postseason run; the run's outer corners round (Shirin, 2026-12-08)
        var pp = gi > 0 && !!r.games[gi - 1].stage, pn = gi < r.games.length - 1 && !!r.games[gi + 1].stage;
        var opp = g.dflt ? '<em class="dfm">default</em>' : g.opp.slice().sort(pairOrder).map(function (x) { return plk(x, 'xp-l'); }).join(' / ');
        var oq = g.oq.length && g.oq.every(function (x) { return x != null; }) ? f2(g.oq.reduce(function (a, b) { return a + b; }, 0) / g.oq.length) : '';
        var ot = typeof g.otm === 'number' ? tname(g.otm) : String(g.otm || '').replace(/^~/, '');
        var dq = g.q.map(function (x) { return x ? x[1] - x[0] : null; }).filter(function (x) { return x != null; });
        var mu = esc(u('match.html', { y: g.lg[5] || X.year, s: g.lg[0], m: g.mid }));
        var lgl = lvChip(xpLineLevel(g.lg[4], g.l), g.lg[3]);  // the level's colored chip (Shirin, 2026-12-08)
        return '<div class="xg' + (g.stage ? ' post' + (pp ? '' : ' po-f') + (pn ? '' : ' po-l') : '') + '"><a class="mut dt" href="' + mu + '">' + esc(md(g.d)) + '</a>' + (opt ? '' : '<span class="nw xp-lv">' + lgl + '</span>') +
          '<a class="' + (g.won ? 'wp' : 'lp') + '" href="' + mu + '">' + (g.won ? 'W' : 'L') + '</a>' +
          '<span class="xp-op">' + opp + (oq ? ' <span class="lab">' + (kind === 'sg' ? rate(+oq, (pref(r.refs[0]) || [])[5] === 'M') : oq) + '</span>' : '') + (g.stage ? ' <span class="lab">· ' + g.stage + '</span>' : '') + '</span>' +
          '<a class="xp-sc" href="' + mu + '">' + esc(g.s) + '</a><span class="xp-fv' + (g.fav == null ? '' : g.fav >= 50 ? ' fav' : ' dog') + '">' + xpFavText(g.fav) + '</span>' +
          '<span class="xp-dq">' + (dq.length === 1 ? DELTA(dq[0]) : '') + '</span><span class="xp-lc">' + lnChip(g.l) + '</span></div>';  // the line, always, as the last column (Shirin, 2026-12-08)
      }).join('') + '</div></div>';
    }
    var CAP = 150, DOTS = 20;
    // singles ratings sit on the soft wash everywhere, in the player's color (Shirin, 2026-12-23)
    function rate(v, man) { return v == null ? '' : kind === 'sg' ? '<span class="' + (man ? 'q-m' : 'q-w') + '"><span class="mq rs xp-sr">' + f2(v) + '</span></span>' : f2(v); }
    function draw() {
      var qw = st.q.toLowerCase().split(/\s+/).filter(Boolean);
      var list = rows.filter(function (r) {
        if (r.games.length < st.min) return false;
        if (qw.length) {
          var hay = (r.n + ' ' + Object.keys(r.teams).map(tname).join(' ')).toLowerCase();
          if (!qw.every(function (w) { return hay.indexOf(w) >= 0; })) return false;
        }
        return true;
      });
      var fn = sv[st.key], fn2 = st.k2 && st.k2 !== st.key ? sv[st.k2] : null;
      list.sort(function (a, b) {
        return sortCmp(fn(a), fn(b), st.desc) || sortTie(fn2, st.d2, a, b) || (vsIx != null ? b.games[0].dk - a.games[0].dk : 0) || a.n.localeCompare(b.n);  // vs an opponent: ties by most recent match first (Shirin, 2026-12-08)
      });
      var hs = heads();
      grid.style.gridTemplateColumns = 'repeat(' + hs.length + ', max-content)';
      var h = hs.map(function (x) {
        return '<span class="h rs h-' + x[0] + (x[0] === st.key ? ' sorted' + (st.desc ? ' desc' : '') : '') + '" data-k="' + x[0] + '" role="button" tabindex="0"><span class="hl">' + (x[0] === 'o' ? 'Opp<br>avg' : OLD && (x[0] === 'u' || x[0] === 'q') ? x[1] + '<br>then' : x[1]) + '</span></span>';
      }).join('');
      h = '<div class="hr xp-hh">' + h + '</div>';  // header cells share the rows' overhang, so a pinned name title keeps up with the names
      var shown = st.all ? list : list.slice(0, CAP);
      shown.forEach(function (r) {
        var k = r.refs.join('|'), open = !!st.open[k];
        // each partner's NTRP for the year picked, in their level's ink, beside the name (Shirin, 2026-12-07)
        var nt = function (x) { var p = pref(x); if (!p || !p[3]) return ''; var ik = ratingInk(p[3], p[5] === 'M' ? 'M' : 'W'); return '<span class="xp-u"' + (ik ? ' style="color:' + ik + '"' : '') + '>' + ntrpSlot(p[3]) + '</span>'; };
        // number and letter each line up: the letter sits in a fixed slot, empty when there's none (as on Players; Shirin, 2026-12-08)
        function ntrpSlot(v) { var m = String(v || '').match(/^(\d\.\d)(.*)$/); return m ? esc(m[1]) + '<span class="xlt">' + esc(m[2]) + '</span>' : esc(v); }
        var names = r.refs.length > 1 ? '<span class="xp-pr">' + r.refs.map(function (x) { return '<span class="xp-pp">' + plk1(x) + '</span>'; }).join('<span class="xp-sl"> / </span>') + '</span>' : plk(r.refs[0]);
        var chips = kind === 'db' ? '<span class="chipsrow">' + Object.keys(r.lines).sort(function (a, b) { return r.lines[b] - r.lines[a] || a.localeCompare(b); }).map(function (l) { return '<span class="ln ln-' + l + '">' + l + (r.lines[l] > 1 ? '×' + r.lines[l] : '') + '</span>'; }).join('') + '</span>' : '';
        var gs = r.games.length > DOTS ? r.games.slice(-DOTS) : r.games;
        var dots = '<span class="xp-dots">' + (r.games.length > DOTS ? '<span class="lab xs">+' + (r.games.length - DOTS) + '</span>' : '') + gs.map(function (g) {
          var tip = md(g.d) + ' · ' + g.l + ' · ' + (g.dflt ? 'default' : g.opp.map(pname).join(' / ')) + ' · ' + g.s + (g.fav != null ? ' · ' + xpFavText(g.fav) : '');
          return '<a class="xd ' + (g.won ? 'w' : 'l') + '" href="' + esc(u('match.html', { y: g.lg[5] || X.year, s: g.lg[0], m: g.mid })) + '" title="' + esc(tip) + '">' + (g.won ? 'W' : 'L') + '</a>';
        }).join('') + '</span>';
        var p0 = r.refs.length === 1 ? pref(r.refs[0]) : null, ink = p0 && r.usta ? ratingInk(r.usta, p0[5] === 'M' ? 'M' : 'W') : '';
        var man = p0 && p0[5] === 'M';
        var cell = {
          t: '<span class="c-t">' + (r.tid != null ? tlk(r.tid) + (r.nt > 1 ? ' <span class="lab">+' + (r.nt - 1) + '</span>' : '') : '') + '</span>',
          v: '<span class="chipsrow c-v">' + r.lvls.map(function (x) { return lvChip(x[0], x[1]); }).join('') + '</span>',
          u: r.refs.length > 1 ? '<span class="c-n xp-pr xp-uc">' + r.refs.map(function (x) { return '<span class="xp-pp">' + nt(x) + '</span>'; }).join('<span class="xp-sl"> / </span>') + '</span>'
            : '<span class="c-n"' + (ink ? ' style="color:' + ink + '"' : '') + '>' + ntrpSlot(r.usta) + '</span>',
          q: '<span class="c-n">' + rate(r.sq, man) + '</span>', w: '<span class="c-n"><button type="button" class="xp-rec' + (open ? ' on' : '') + '" aria-expanded="' + open + '">' + wl(r.w, r.lo) + '</button></span>',
          p: '<span class="c-n">' + Math.round(100 * r.w / (r.w + r.lo)) + '%</span>', o: '<span class="c-n">' + f2(r.opp) + '</span>',
          l: chips, r: dots
        };
        h += '<div class="hr xp-r' + (open ? ' open' : '') + '" data-x="' + esc(k) + '"><span class="nw xp-n">' + names + '</span>' +
          hs.slice(1).map(function (c) { return cell[c[0]]; }).join('') + '</div>' + (open ? detail(r) : '');

      });
      if (!list.length) h += '<span class="mut xp-none">' + (rows.length ? 'No one matches.' : 'No ' + (kind === 'db' ? 'doubles' : 'singles') + ' lines for these filters.') + '</span>';
      if (list.length > shown.length) h += '<button type="button" class="xp-more" data-more>Show all ' + list.length + '</button>';
      grid.innerHTML = h;
      // open rows add no column width (.xp-dw); on wider screens the card still grows to fit them, columns unchanged
      grid.style.minWidth = '';
      var dws = grid.querySelectorAll('.xp-dw > .xp-det'), dmax = 0;
      dws.forEach(function (d) { dmax = Math.max(dmax, d.scrollWidth); });
      if (dmax && !(window.matchMedia && window.matchMedia('(max-width: 760px)').matches)) grid.style.minWidth = dmax + 'px';
      sizeOpen();  // before fitNames: an unsized open panel would count as table width and squeeze the names (Shirin, 2026-12-09)
      fitNames();
      if (st.q.trim()) grid.querySelectorAll('.xp-r > .xp-n, .xp-r .xp-tm').forEach(function (c) { TM.hlWords(c, st.q); });  // the filter's matched letters (Shirin, 2026-12-08)
      pinNames(grid.parentNode);
    }
    // phones: an open player's rows get their own sideways scroll, pinned to the card's visible width, so they
    // always open at the left edge whatever the table's scroll (Shirin, 2026-12-08)
    function sizeOpen() {
      var sc = grid.parentNode, ph = window.matchMedia && window.matchMedia('(max-width: 760px)').matches;
      // an open player widens the card to the whole screen, so its matches aren't cut at the table's width (Shirin, 2026-12-16)
      var card = grid.closest('.xp-card'); if (card) card.classList.toggle('wide', !!(ph && grid.querySelector('.xp-dw')));
      var w = sc.clientWidth - (parseFloat(getComputedStyle(sc).paddingLeft) || 0) - (parseFloat(getComputedStyle(sc).paddingRight) || 0);
      grid.querySelectorAll('.xp-dw').forEach(function (d) { d.classList.toggle('own', !!ph); d.style.width = ph ? w + 'px' : ''; d.scrollLeft = 0; });
    }
    window.addEventListener('resize', sizeOpen);
    // phones: a name that doesn't fit on one line shows as first initial + last name (Shirin, 2026-12-08)
    function fitNames() {
      if (!window.matchMedia || !window.matchMedia('(max-width: 760px)').matches) return;
      var sc = grid.parentNode, cells = grid.querySelectorAll('.xp-r > .xp-n');
      if (!cells.length) return;
      var nameW = cells[0].getBoundingClientRect().width, rest = grid.scrollWidth - nameW;
      var room = Math.max(120, sc.clientWidth - rest - 2);
      if (nameW <= room) return;
      grid.querySelectorAll('.xp-r > .xp-n a, .xp-r > .xp-n span.nw').forEach(function (a) {
        if (a.getBoundingClientRect().width > room) { var n = a.textContent, s = initials(n); if (s !== n) { a.textContent = s; a.setAttribute('data-full', n); } }
      });
      // still too long (S. LaGrange-Miranda): cap the column and let that name wrap
      var over = Array.prototype.filter.call(grid.querySelectorAll('.xp-r > .xp-n a, .xp-r > .xp-n span.nw'), function (a) { return a.getBoundingClientRect().width > room; });
      if (over.length) {
        over.forEach(function (a) { a.classList.add('xwrap'); });
        grid.querySelectorAll('.xp-r > .xp-n').forEach(function (c) { c.style.maxWidth = Math.ceil(room) + 14 + 'px'; /* + the pinned edge's 12px padding, added after this runs */ });
      }
    }
    function resort(e) {
      var hd = e.target.closest('.h[data-k]');
      if (!hd || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
      e.preventDefault();
      var k = hd.dataset.k;
      if (k === st.key) st.desc = !st.desc; else { st.k2 = st.key; st.d2 = st.desc; st.key = k; st.desc = k !== 'n' && k !== 't'; }
      draw();
    }
    grid.addEventListener('keydown', resort);
    grid.addEventListener('click', function (e) {
      if (e.target.closest('.h[data-k]')) return resort(e);
      if (e.target.closest('[data-more]')) { st.all = true; return draw(); }
      if (e.target.closest('a')) return;
      var r = e.target.closest('.xp-r');
      if (!r || (window.getSelection && String(window.getSelection()))) return;
      var k = r.dataset.x;
      if (st.open[k]) delete st.open[k]; else st.open[k] = 1;
      draw();
    });
    inp.addEventListener('input', function () { st.q = inp.value; qx.hidden = !inp.value; st.all = false; draw(); });
    qx.addEventListener('click', function () { inp.value = ''; st.q = ''; qx.hidden = true; draw(); inp.focus(); });
    var cw = R.querySelector('.xp-cw'), cb = cw.querySelector('.colbtn'), cm = cw.querySelector('.colmenu');
    cb.addEventListener('click', function (e) { e.stopPropagation(); cm.hidden = !cm.hidden; cb.setAttribute('aria-expanded', !cm.hidden); });
    TM._xpcw = cw;  // one outside-click closer for whichever Columns menu is on the page now
    if (!TM._xpcwOn) {
      TM._xpcwOn = 1;
      document.addEventListener('click', function (e) {
        var w = TM._xpcw; if (!w || w.contains(e.target)) return;
        w.querySelector('.colmenu').hidden = true; w.querySelector('.colbtn').setAttribute('aria-expanded', 'false');
      });
    }
    cm.addEventListener('change', function (e) {
      var c = e.target.dataset.c; if (!c) return;
      if (e.target.checked) delete OFF[c]; else OFF[c] = 1;
      try { localStorage.setItem(CKEY, JSON.stringify(OFF)); } catch (err) {}
      draw();
    });
    var mbar = R.querySelector('.tabs[data-xm]');
    mbar.addEventListener('click', function (e) {
      var b = e.target.closest('button'); if (!b) return;
      mbar.querySelectorAll('button').forEach(function (x) { x.classList.toggle('on', x === b); });
      st.min = +b.dataset.v; draw();
    });
    // partner / opponent pickers: type a name, pick a person (everyone who played a line this year)
    var played = {};
    X.R.forEach(function (r) { if (opt && Ls[X.M[r[0]][2]][1] !== opt.lid) return; r[2].concat(r[3]).forEach(function (x) { if (typeof x === 'number') played[x] = 1; }); });  // a league tab picks from that league's players
    R.querySelectorAll('.xp-pick').forEach(function (pk) {
      var pin = pk.querySelector('input'), sug = pk.querySelector('.tm-sugg');
      pin.addEventListener('input', function () {
        var q = TM.fold ? TM.fold(pin.value.trim()) : pin.value.trim().toLowerCase();
        if (q.length < 2) { sug.hidden = true; return; }
        var ws = q.split(/\s+/), out = [];
        Object.keys(played).forEach(function (i) {
          var nm = TM.fold ? TM.fold(P[i][1]) : P[i][1].toLowerCase();
          if (ws.every(function (w) { return nm.indexOf(w) >= 0; })) out.push(+i);
        });
        out.sort(function (a, b) { return P[a][1].localeCompare(P[b][1]); });
        sug.innerHTML = out.slice(0, 8).map(function (i) {
          var o = {}; o[pk.dataset.pk] = P[i][0];
          return '<a href="' + esc(xpHref(f, o)) + '"><span>' + esc(P[i][1]) + '</span>' + (P[i][3] ? '<span class="lab">' + esc(P[i][3]) + '</span>' : '') + '</a>';
        }).join('') || '<span class="mut" style="padding:6px 10px">No one</span>';
        sug.hidden = false;
      });
      pin.addEventListener('blur', function () { setTimeout(function () { sug.hidden = true; }, 200); });
    });
    if (opt) {
      // league tab: partner and opponent picks and clears repaint in place (the page hash belongs to the tabs)
      R._xpF = f;
      R._xpRepaint = function (f2) { xpPaint(IX, X, f2, years, opt); };
      if (!R._xpWired) {
        R._xpWired = 1;
        R.addEventListener('click', function (e) {
          var a = e.target.closest('a[href^="#"]');
          if (!a || !R.contains(a)) return;
          e.preventDefault();
          var o = {}; new URLSearchParams(a.getAttribute('href').slice(1)).forEach(function (v, k) { o[k] = v; });
          o.y = f.y; o.v = kind;
          R._xpRepaint(o);
        });
      }
    }
    draw();
    if (goRow) showPair();
    // the pair's row near the top of the screen, only when it and its matches don't already fit
    function showPair() {
      var row = Array.prototype.filter.call(grid.querySelectorAll('.xp-r'), function (r) { return r.dataset.x === goRow; })[0]; if (!row) return;
      var hd = document.querySelector('.tm-hdr'), top = (hd ? hd.offsetHeight : 0) + 56, a = row.firstElementChild.getBoundingClientRect();
      var dw = row.nextElementSibling, b = dw ? dw.getBoundingClientRect().bottom : a.bottom;
      if (a.top < top || b > window.innerHeight) window.scrollTo(0, window.scrollY + a.top - top);
    }
  }

  // When and where this league's Districts, Sectionals and Nationals are (Shirin, 2026-12-27), from the state's schedule.
  // A stage that has been played has its own card with its date and place (playoffs() below), so it isn't repeated here.
  // The schedule says nothing about which leagues go on, so Sectionals and Nationals show only for a league with
  // Districts this year or any playoffs last year (summer and fall 18+ stop at the season's end).
  var PO_KIND = { districts: 'Districts', sectionals: 'Sectionals', nationals: 'Nationals' };
  function poDates(D, L, IX) {
    var S = TM.SCH[ST], ys = (S && S.years) || {}, Y = ys[D.year] || {}, seen = {}, out = [];
    function hit(x) { return x.tag === L.tag && (x.flights || []).some(function (f) { return f.div === L.div && f.level === L.level; }); }
    function add(p) { var k = [p.kind, p.start, p.where].join('|'); if (!seen[k]) { seen[k] = 1; out.push({ s: PO_KIND[p.kind], a: p.start, b: p.end, where: p.where }); } }
    (Y.leagues || []).forEach(function (lg) {
      if (lg.season === D.season && hit(lg)) (lg.po || []).forEach(function (p) { if (!p.levels || p.levels.indexOf(L.level) >= 0) add(p); });
    });
    var prev = (((IX.years || {})[D.year - 1] || {})[D.season] || {})[L.lid], was = (prev && prev.champs) || {};
    var goes = out.length || Object.keys(was).length;
    // an event with an entry deadline closes the season it names, that year (January's Mixed 55+ Sectionals close fall)
    Object.keys(ys).forEach(function (y) {
      (ys[y].events || []).forEach(function (e) {
        if (!hit(e)) return;
        if (e.deadline ? e.season === D.season && /\d{4}$/.exec(e.deadline)[0] === String(D.year) : goes && y === String(D.year)) add(e);
      });
    });
    function has(s) { return out.some(function (x) { return x.s === s; }); }
    if (goes && !has('Sectionals') && (was.Sectionals || has('Nationals'))) {
      var l = (Y.last || []).filter(hit)[0];
      if (l) out.push({ s: 'Sectionals', last: l });
    }
    out = out.filter(function (x) { return !stageChamps(D, L, x.s).length; });
    out.sort(function (a, b) { return STAGES.indexOf(a.s) - STAGES.indexOf(b.s) || dk(a.a) - dk(b.a); });
    return { rows: out, est: Y.est && out.some(function (x) { return x.s === 'Districts'; }) };
  }
  function poDatesCard(P, attrs) {
    if (!P.rows.length) return '';
    var MN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    function rng(a, b) {  // Apr 5–9, Apr 30–May 2
      var x = /(\d+)\/(\d+)/.exec(a), z = /(\d+)\/(\d+)/.exec(b || a);
      return MN[x[1] - 1] + ' ' + x[2] + (x[0] === z[0] ? '' : '–' + (x[1] === z[1] ? '' : MN[z[1] - 1] + ' ') + z[2]);
    }
    return '<div class="card col po-dates"' + (attrs || '') + '><span class="ct">Playoffs</span><div class="po-g">' + P.rows.map(function (r) {
      return '<span class="po-s">' + r.s + '</span>' + (r.last
        ? '<span class="po-w mut">Not posted yet (' + rng(r.last.start, r.last.end) + ' in ' + esc(r.last.where.replace(/,.*$/, '')) + ' last year)</span>'
        : '<span class="nw">' + rng(r.a, r.b) + '</span><span>' + esc(r.where || '') + '</span>');
    }).join('') + '</div>' + (P.est ? '<span class="mut po-e">Districts dates estimated from last year</span>' : '') + '</div>';
  }

  function playoffs(D, L) {
    var ch = L.champs || {};
    var st = [];
    STAGES.forEach(function (s) { stageChamps(D, L, s).forEach(function (C) { st.push([s, C]); }); });
    if (!st.length) return '';
    var cards = st.map(function (sc, i) {
      var s = sc[0], C = sc[1], rows = C.teams, local = !!LOCAL[s];
      var show = rows.map(function (r, j) { return j; }), sep = null;
      if (s === 'Nationals' && rows.length > 5) {
        var sect = ch.Sectionals && D.champs[ch.Sectionals], ours = -1;
        if (sect && sect.teams[0]) ours = rows.findIndex(function (r) { return r.cap && r.cap === sect.teams[0].cap; });
        show = [0, 1, 2, 3]; if (ours > 3) { show.push(ours); sep = 4; }
      }
      var srows = show.map(function (j) { var r = rows[j]; return { place: j + 1, label: champLabel(D, r, local, (D.leagues[C.lid] || {}).level), st: r.st }; });
      var pu = esc(playoffUrl(D.year, D.season, C.cid));
      // the arrow marks the next stage; one area's Districts beside another's gets none
      return (i ? (st[i - 1][0] === s ? '' : '<span class="arrow">›</span>') : '') + '<div class="card stage">' +
        standings(srows, { dot: true, sepAfter: sep, wrap: true,
          title: '<a class="t" href="' + pu + '">' + s + '</a>',
          more: '<a class="more" href="' + pu + '">Standings &amp; matches <svg width="8" height="10" viewBox="0 0 8 10" aria-hidden="true"><path d="M2 1.5L5.5 5 2 8.5" stroke="currentColor" stroke-width="1.6" fill="none"/></svg></a>',
          sub: '<span class="nw">' + esc(C.where) + ' ·</span> <span class="nw">' + esc(md(C.from)) + (C.to !== C.from ? '–' + esc(md(C.to)) : '') + '</span>' }) + '</div>';
    }).join('');
    return '<section class="sec col"><div class="h2 po-h" style="margin-top:8px">Playoffs</div><div class="stages">' + cards + '</div></section>';
  }

  // =====================================================================
  // Playoff stage page (Districts / Sectionals / Nationals)
  // =====================================================================
  // Sectionals/Nationals sit in every playing state's file. When the saved state's team played, show that
  // state's copy so the State pill stays on the saved pick (Shirin, 2026-12-03: Suzette's match opened Wyoming)
  function homeCopy(D, C, find) {
    var sv = (savedState() || '').toLowerCase();
    if (!C || LOCAL[C.stage] || !sv || sv === ST) return;
    load(sv + '/' + D.year + '-' + D.season).then(function (H) {
      if (!H || !C.teams.some(function (t) { return t.n === H.stateName; })) return;
      var q = find(H);
      if (!q) return;
      var u = new URL(location.href);
      u.searchParams.set('st', sv);
      Object.keys(q).forEach(function (k) { u.searchParams.set(k, q[k]); });
      location.replace(u.toString());
    });
  }
  function renderPlayoff(D, IX) {
    var C = D.champs[Q.get('c')];
    if (!C) return notFound('That playoff isn’t in our data.');
    homeCopy(D, C, function (H) {
      var cid = Object.keys(H.champs || {}).find(function (k) { var x = H.champs[k]; return x.stage === C.stage && x.mids.some(function (m) { return C.mids.indexOf(m) >= 0; }); });
      return cid ? { c: cid } : null;
    });
    var L = D.leagues[C.lid], local = LOCAL[C.stage];
    setTitle(C.stage, leagueName(D, L));
    var rows = C.teams.map(function (r, j) { return { place: j + 1, label: champLabel(D, r, local, L && L.level), st: r.st }; });
    var hasRounds = C.mids.some(function (x) { return D.matches[x] && D.matches[x].rd; });
    main().innerHTML = '<section class="sec col">' + leagueChips(D, IX, L) +
      '<div class="col" style="gap:4px"><a class="go" style="margin:0" href="' + esc(leagueUrl(D.year, D.season, L.lid)) + '">‹ ' + esc(cap(D.season) + ' ' + leagueTitle(L)) + '</a>' +
      '<h1 class="t">' + C.stage + '</h1>' +  // the pills and the link above already name the league (Shirin, 2026-12-02)
      '<div class="sub">' + D.year + ' · ' + esc(C.where) + ' · ' + esc(md(C.from)) + (C.to !== C.from ? '–' + esc(md(C.to)) : '') + '</div></div></section>' +
      // same layout as the league page: Standings / Matches tabs at the top, one card, no title repeating the tab (Shirin, 2026-12-02)
      pageTabs([['st', 'Standings'], ['sc', 'Matches']]) +
      '<section class="sec row last"><div class="card col" style="flex:0 1 auto;gap:14px"><div data-panel="st">' + standings(rows, { dot: true }) + '</div>' +
      '<div data-panel="sc" hidden style="width:0;min-width:100%">' + schedule(D, C.mids, { champ: C, local: local, rounds: hasRounds }) + '</div></div></section>';
    wireTabs('st');
  }

  // =====================================================================
  // Team page
  // =====================================================================
  function teamMatches(D, tid) {
    var t = D.teams[tid], L = D.leagues[t.lid];
    var f = L.flights.find(function (fl) { return fl.teams.indexOf(tid) >= 0; });
    return { L: L, f: f, mids: (f ? f.mids : []).filter(function (x) { var m = D.matches[x]; return m && (m.h === tid || m.a === tid); }) };
  }
  function renderTeam(D, IX) {
    var tid = Q.get('t'), t = D.teams[tid];
    if (!t) return notFound('That team isn’t in our data.');
    var tm = teamMatches(D, tid), L = tm.L, f = tm.f;
    setTitle(t.n, leagueName(D, L));
    unsupBand(teamSec(t.n));  // another section's playoff team
    // teams still forming in registration have no standing yet, so no "1st of 10"
    var place = f && L.status !== 'registration' ? f.st.findIndex(function (r) { return r[0] === tid; }) + 1 : 0;
    var srow = f ? f.st[place - 1] : null, rec = srow ? srow.slice(1) : [0, 0, 0, 0, 0, 0];
    // another state's playoff team we only have a roster for (t.po = its championship): record and line stats come
    // from that playoff's matches (Shirin, 2026-12-09)
    var PO = t.po && D.champs[t.po], pok = PO ? PO.teams.findIndex(function (r) { return r.r === tid; }) : -1;
    if (PO && pok >= 0) rec = PO.teams[pok].st.slice(0, 6);
    var left = tm.mids.filter(function (x) { return !D.matches[x].r; }).length;
    // roster stats from the matches
    var stats = {};
    (PO && pok >= 0 ? PO.mids.filter(function (x) { var m = D.matches[x]; return m && (m.hk === pok || m.ak === pok); }) : tm.mids).forEach(function (x) {
      var m = D.matches[x]; if (!m.r) return;
      var side = PO ? (m.hk === pok ? 'h' : 'a') : m.h === tid ? 'h' : 'a';
      m.lines.forEach(function (l) {
        if (!l.w || l.dv) return;  // a line awarded to the opponents counts for no one's own W–L
        l[side].forEach(function (p) {
          var s = stats[p] || (stats[p] = { w: 0, l: 0, lines: {} });
          if (l.w === side) s.w++; else s.l++;
          s.lines[l.l] = (s.lines[l.l] || 0) + 1;
        });
      });
    });
    var roster = (t.ro || []).map(function (r) { return r[0]; });
    var sqThen = {}; (t.ro || []).forEach(function (r) { if (r[2] != null) sqThen[r[0]] = r[2]; });
    // mixed teams show mxQ, the mixed rating, then and now (Shirin, 2026-12-10)
    var MXT = L.div === 'X', mxNow = {}; (t.ro || []).forEach(function (r) { if (r.length > 3) mxNow[r[0]] = r[3]; });
    var QLAB = MXT ? 'mxQ' : 'sh<span class="iq">I</span>Q';
    var roLv = {}; (t.ro || []).forEach(function (r) { if (r[1]) roLv[r[0]] = r[1]; });  // the roster's level (no letter)
    Object.keys(stats).forEach(function (p) { var r = /^\d+$/.test(p) ? +p : p; if (roster.indexOf(r) < 0) roster.push(r); });
    var dqp = dqPlayers(D, tid);
    // the singles rating beside shIQ for people who play singles, as [then, now, hardly plays doubles], and everyone's
    // past-year [singles, doubles] lines until the first match (Shirin's BC2, 2026-12-24)
    var sgl = {}, year = {}; (t.ro || []).forEach(function (r, i) { if (t.sr && t.sr[i]) sgl[r[0]] = t.sr[i]; if (t.yr) year[r[0]] = t.yr[i]; });
    var people = roster.map(function (ref) {
      var p = person(D, ref); p.ref = ref; p.st = stats[ref]; p.sqt = sqThen[ref] != null ? sqThen[ref] : null;
      if (MXT) p = Object.assign({}, p, { sq: mxNow[ref] != null ? mxNow[ref] : p.sq });
      if (!p.usta && roLv[ref]) p.usta = roLv[ref];
      // disqualified off this team: USTA "then" carries the D (disqualification) letter, and the row gets the DQ look
      if (dqp[ref]) { p = Object.assign({}, p, { dq: true }); if (p.usta) p.usta = String(p.usta).replace(/[a-z]$/i, '') + 'd'; }
      return p;
    });
    people.sort(function (a, b) { return (b.sq || 0) - (a.sq || 0) || a.n.localeCompare(b.n); });
    var lw = rec[2], ll = rec[3];
    // one summary card like the player page's (Shirin, 2026-12-04, L4): Record, then a gold Lineup Avg button that
    // opens the per-line strip, then a peach Sharks button that opens the lineup. One arrow per button, centered on
    // its right edge (▸ closed, ▾ open). Opening one closes the other.
    var TAR = '<span class="tar" aria-hidden="true"><svg width="12" height="12" viewBox="0 0 10 10"><path d="M2.5 1.5L8.5 5 2.5 8.5Z" fill="currentColor"/></svg></span>';
    var lvKeys = Object.keys(t.lv || {}).sort(function (a, b) { return (a[0] === b[0] ? 0 : a[0] === 'S' ? -1 : 1) || a.localeCompare(b, undefined, { numeric: true }); });
    var useLa = t.la != null && (t.lan || 0) >= 3, avgV = useLa ? t.la : t.ta;
    var col1 = '<div class="tc"><div class="l">Record</div><div class="v">' + wl(rec[0], rec[1]) + '</div>' +
      (place ? '<div class="s">' + ord(place) + ' of ' + f.teams.length + '</div>' : '') +
      (left ? '<div class="s">' + left + (left === 1 ? ' match' : ' matches') + ' left</div>' : '') + '</div>';
    var col2In = '<div class="l">' + (useLa ? 'Lineup Avg' : 'Team avg') + '</div><div class="v">' + (avgV != null ? f2(avgV) : '–') + '</div>' +
      (lw + ll ? '<div class="s">' + wl(lw, ll) + '</div>' : '');
    var col2 = avgV == null && !(lw + ll) ? '' : lvKeys.length
      ? '<button type="button" class="tc tb gold" data-open="lv" aria-expanded="false">' + col2In + TAR + '</button>'
      : '<div class="tc">' + col2In + '</div>';
    var col3 = t.sk != null ? '<button type="button" class="tc tb peach" data-open="sk" aria-expanded="false"><div class="l">Sharks</div><div class="v">' + f2(t.sk) + '</div><span class="beta">beta</span>' + TAR + '</button>' : '';
    var nCols = 1 + (col2 ? 1 : 0) + (col3 ? 1 : 0);
    var lvHtml = lvKeys.length ? '<div class="tdraw tstrip" data-pane="lv" hidden style="grid-template-columns:repeat(' + lvKeys.length + ',minmax(0,1fr))">' + lvKeys.map(function (k) {
      var v = t.lv[k];
      return '<div class="tl">' + lnChip(k) + '<div class="v">' + (v[0] != null ? f2(v[0]) : '–') + '</div><div class="s">' + wl(v[1], v[2]) + '</div></div>';
    }).join('') + '</div>' : '';
    var skHtml = col3 ? '<div class="tdraw tlu" data-pane="sk" hidden>' + (t.skl || []).map(function (r) {
      // names only: each player's shIQ/mxQ is already in the roster below (Shirin, 2026-12-14)
      var refs = r[1] || [];
      return '<div class="tlr">' + lnChip(r[0]) + '<span class="tln">' + refs.map(function (ref, i) {
        var p = person(D, ref);
        var nm = '<span class="nf">' + esc(p.n) + '</span><span class="ni" hidden>' + esc(initials(p.n)) + '</span>';
        return '<span class="tlp">' + (p.page ? '<a href="' + esc(ROOT + p.page) + '">' + nm + '</a>' : nm) + '</span>';
      }).join('<span class="mut"> · </span>') + '</span></div>';
    }).join('') + '</div>' : '';
    var cards = '<div class="card tsum"><div class="tcols" style="--nc:' + nCols + '">' + col1 + col2 + col3 + '</div>' + lvHtml + skHtml + '</div>';
    // the sub-line links back to the league (Shirin, 2026-12-02); say the captain once
    // league link sits above the title, same as the playoff pages' back link (Shirin, 2026-12-02)
    var lgLink = '<a class="go" style="margin:0" href="' + esc(leagueUrl(D.year, D.season, L.lid)) + '">‹ ' + esc(cap(D.season) + ' ' + leagueTitle(L)) + '</a>';
    // Compare (the Predictor, this team on the left) right of the breadcrumb, after a thin divider (Shirin's O2, 2026-12-19)
    lgLink = '<div class="cmp-row">' + lgLink + cmpLink('team-matchups.html#a=' + [ST, D.year, D.season, tid].join('~')) + '</div>';
    // under the title: the captain; a renamed playoff team ("NV · Edge", the title already names the captain) shows
    // its original team name instead, or its club when that's unknown (Shirin, 2026-12-04)
    var sub = t.n.indexOf('\u00b7') >= 0 ? esc(t.og || t.fac || '') : t.cap ? esc(t.cap) : '';
    // Roster: sortable titles, whole row opens the player, USTA rating in its level's ink (Shirin, 2026-12-02)
    var div = L.div;
    // USTA column toggles between the rating they played on ("then") and their newest one ("now") (Shirin, 2026-12-02)
    var roNow = false;
    function uOf(p) { return roNow ? p.now : p.usta; }
    // shIQ column: same then/now toggle, "then" = as of the team's last match (Shirin, 2026-12-07)
    var sqNow = false;
    function qOf(p) { return sqNow || p.sqt == null ? p.sq : p.sqt; }
    // each column offers then/now only once the two can differ (Shirin, 2026-12-11): USTA once a newer year-end list
    // is out than the one the team played on (fall teams play on the previous year's list); shIQ/mxQ once the
    // season is over ("then" = end of season, "now" = today). Until then the column shows the one value.
    var uTN = people.some(function (p) { return !p.dq && p.usta && p.now && String(p.usta) !== String(p.now); });
    var qTN = L.status === 'complete' && people.some(function (p) { return p.sqt != null; });
    if (!qTN) sqNow = true;
    function sOf(p) { var s = sgl[p.ref]; return s ? s[sqNow ? 1 : 0] : null; }
    function dOf(p) { return sgl[p.ref] && sgl[p.ref][2] ? null : qOf(p); }  // someone who only plays singles has just that rating
    var two = Object.keys(sgl).length > 0, pre = !!t.yr && !people.some(function (p) { return p.st; });
    function roHtml(key, desc) {
      var ps = people.slice(), SV = {
        n: function (p) { return p.n.toLowerCase(); },
        u: function (p) { var x = parseFloat(uOf(p)); return isNaN(x) ? null : x; },
        q: function (p) { var v = dOf(p); return v == null ? sOf(p) : v; },
        w: function (p) { return p.st ? p.st.w - p.st.l + (p.st.w + p.st.l) / 1000 : null; },
        l: function (p) { return p.st ? p.st.w + p.st.l : null; },
        y: function (p) { var y = year[p.ref]; return y ? y[0] * 1000 + y[1] : null; }  // most singles first
      }, sv = SV[key], sv2 = roKey2 && roKey2 !== key ? SV[roKey2] : null;
      if (sv) ps.sort(function (a, b) {
        return sortCmp(sv(a), sv(b), desc) || sortTie(sv2, roDesc2, a, b) || a.n.localeCompare(b.n);
      });
      var heads = [['n', 'Player'], ['u', 'USTA' + (uTN ? '<br><span class="unow" data-now role="button" tabindex="0">' + (roNow ? 'now' : 'then') + '</span>' : '')], ['q', QLAB + (qTN ? '<br><span class="unow" data-sqnow role="button" tabindex="0">' + (sqNow ? 'now' : 'then') + '</span>' : '')]].concat(pre ? [['y', 'Past year']] : [['w', 'W–L'], ['l', 'Lines']]);
      var h = heads.map(function (x) {
        return '<span class="h rs' + (x[0] === key ? ' sorted' + (desc ? ' desc' : '') : '') + '" data-k="' + x[0] + '" role="button" tabindex="0"><span class="hl">' + x[1] + '</span></span>';
      }).join('');
      ps.forEach(function (p) {
        var s = p.st, chips = '';
        if (s) chips = Object.keys(s.lines).sort(lineOrder).map(function (k) { return '<span class="ln ln-' + k + '">' + k + (s.lines[k] > 1 ? '×' + s.lines[k] : '') + '</span>'; }).join('');
        var y = pre && year[p.ref] || [0, 0];
        if (pre) chips = [['S', 'S1', y[0]], ['D', 'D2', y[1]]].map(function (c) { return c[2] ? '<span class="ln ln-' + c[1] + '">' + c[0] + (c[2] > 1 ? '×' + c[2] : '') + '</span>' : ''; }).join('');
        var q = f2(two ? dOf(p) : qOf(p)), sv1 = sOf(p);
        if (two) q = '<span class="q2 ' + (ownDiv(person(D, p.ref), div) === 'M' ? 'q-m' : 'q-w') + '"><span>' + (dOf(p) == null && sv1 != null ? '' : q) + '</span><span>' + (sv1 != null ? '<span class="mq rs">' + f2(sv1) + '</span>' : '') + '</span></span>';
        var ink = ratingInk(uOf(p), ownDiv(person(D, p.ref), div));
        h += '<div class="hr' + (p.dq ? ' dq' : '') + (p.page ? '" data-href="' + esc(ROOT + p.page) : ' nolink') + '"><span class="nw">' + plink(D, p.ref) + (p.dq ? ' <span class="dqt">(DQ)</span>' : '') + '</span><span' + (ink ? ' style="color:' + ink + '"' : '') + '>' + esc(uOf(p) || '') + '</span><span>' + q + '</span>' + (pre ? '' : '<span>' + (s ? wl(s.w, s.l) : '<span class="lab">–</span>') + '</span>') + '<span class="chipsrow">' + chips + '</span></div>';
      });
      return h;
    }
    var roKey = 'q', roDesc = true, roKey2 = null, roDesc2 = false, rh = roHtml(roKey, roDesc);
    // the team page's Standings tab carries the same DQ mark and playoff tags as the league page (Shirin, 2026-12-08)
    var srows = f ? f.st.map(function (r, j) { return { place: L.status === 'registration' ? '' : j + 1, label: tlink(D, r[0], '', { cap: true, both: true }) + dqTag(D, r[0]), tag: tagHtml(D.teams[r[0]] && D.teams[r[0]].far), st: r.slice(1), me: r[0] === tid, href: D.teams[r[0]] ? teamUrl(D.year, D.season, r[0]) : '' }; }) : [];
    var played = tm.mids.filter(function (x) { return D.matches[x].r; });
    var mlist = played.map(function (x) {
      var m = D.matches[x], home = m.h === tid, opp = home ? m.a : m.h, r = m.r;
      var mine = home ? r[0] : r[1], theirs = home ? r[1] : r[0], won = r[2] === (home ? 'h' : 'a');
      return '<div class="hr" data-href="' + esc(matchUrl(D.year, D.season, x)) + '"><span class="mut dt">' + esc(md(m.d)) + '</span><span class="nw">' + tlink(D, opp, home ? m.an : m.hn, { cap: true }) + '</span>' + (m.tb
        // tied matches: what decided it sits beside the pill on the same line, "38–43 games" (Shirin's pick A, 2026-12-10; sets and #1 doubles 2026-12-21)
        ? '<span class="pw pwa"><a class="' + (won ? 'wp' : 'lp') + '" href="' + esc(matchUrl(D.year, D.season, x)) + '">' + (won ? 'W ' : 'L ') + wl(mine, theirs) + '</a><span class="tbs' + (tieBy(m, home)[0] ? '' : ' tbd') + '">' + tieText(tieBy(m, home), won) + '</span></span>'
        : '<a class="' + (won ? 'wp' : 'lp') + '" href="' + esc(matchUrl(D.year, D.season, x)) + '">' + (won ? 'W ' : 'L ') + wl(mine, theirs) + '</a>') + '<span class="odc">' + wentIn(m, home) + '</span></div>';
    }).join('');
    // with start times, the date and time share one cell as two columns: dates left, times right so the pm's line
    // up, and a bye reads "Bye" in the time column (Shirin, 2026-12-21)
    var anyT = tm.mids.some(function (x) { return !D.matches[x].r && mTime(D.matches[x]); });
    var todoRows = tm.mids.filter(function (x) { return !D.matches[x].r; }).map(function (x) {
      var m = D.matches[x], home = m.h === tid, opp = home ? m.a : m.h;
      var orow = f.st.findIndex(function (r) { return r[0] === opp; });
      // a posted schedule before the season starts (registration): no 0–0 records or places yet (Shirin, 2026-12-10)
      if (L.status === 'registration') orow = -1;
      // H1 (Shirin's pick, 2026-12-21): "vs" at home, "@" away, and the start time once the schedule posts it
      var ha = m.ho ? '<span class="ha">' + (home ? 'vs' : '@') + '</span>' : '';
      // the start time sits with the date, on the left (Shirin, 2026-12-21)
      var cap = orow >= 0 ? wl(f.st[orow][1], f.st[orow][2]) + ' · ' + ord(orow + 1) : '';
      return [xpDate(m.d), '<div class="hr' + (D.teams[opp] ? '" data-href="' + esc(teamUrl(D.year, D.season, opp)) : ' nolink') + '"><span class="mut dt">' + esc(md(m.d)) + (anyT ? '<span class="tmx">' + mTimeH(m) + '</span>' : '') + '</span><span class="nw">' + ha + tlink(D, opp, home ? m.an : m.hn) + '</span><span class="cap">' + cap + '</span><span class="odc">' + favTag(D, m, home) + '</span></div>'];
    });
    // a flight play date with no match for this team is its bye (Shirin, 2026-12-21: "you should show the BYEs")
    if (f && todoRows.length) {
      var mine = {}, seenBye = {};
      tm.mids.forEach(function (x) { mine[D.matches[x].d] = 1; });
      var first = Math.min.apply(null, todoRows.map(function (r) { return r[0]; }));
      (f.mids || []).forEach(function (x) {
        var m = D.matches[x];
        if (!m || m.r || mine[m.d] || seenBye[m.d] || xpDate(m.d) < first) return;
        seenBye[m.d] = 1;
        todoRows.push([xpDate(m.d), '<div class="hr nolink byr"><span class="mut dt">' + esc(md(m.d)) + '<span class="tmx">Bye</span></span><span class="nw"></span><span class="cap"></span><span></span></div>']);
      });
    }
    var todo = todoRows.sort(function (a, b) { return a[0] - b[0]; }).map(function (r) { return r[1]; }).join('');
    // the odds are their own right-hand column, titled with this team's short name (Shirin's pick, round 29 A, 2026-12-22)
    var anyOdds = tm.mids.some(function (x) { return !D.matches[x].r && D.matches[x].fp != null; });
    var odt = '<span class="odt">' + esc(t.sh || t.n) + '<br>Odds</span>';
    // played matches carry the odds going in, in the same column; the title is said once, over the first list with odds
    var anyWent = played.some(function (x) { return goingIn(D.matches[x]) != null; });
    var playedHead = anyWent ? '<div class="grp odh odp"><span></span>' + odt + '</div>' : '';
    var todoHead = '<div class="grp' + (anyOdds && !anyWent ? ' odh' : '') + '"><span>Still to play</span>' + (anyOdds && !anyWent ? odt : '') + '</div>';
    // postseason groups
    var post = '';
    STAGES.forEach(function (s) {
      var C = stageChamp(D, L, s, tid);
      if (!C) return;
      var k = C.teams.findIndex(function (r) { return r.t === tid || r.r === tid; });
      if (k < 0) return;
      var r = C.teams[k].st, rows = '';
      C.mids.forEach(function (x) {
        var m = D.matches[x]; if (!m || (m.hk !== k && m.ak !== k) || !m.r) return;
        var home = m.hk === k, ok = home ? m.ak : m.hk, won = m.r[2] === (home ? 'h' : 'a');
        rows += '<div class="hr" data-href="' + esc(matchUrl(D.year, D.season, x)) + '"><span class="mut dt">' + esc(md(m.d)) + '</span><span class="nw">' + champSide(D, C, ok, LOCAL[s], true) + '</span><span class="pw pwa"><a class="' + (won ? 'wp' : 'lp') + '" href="' + esc(matchUrl(D.year, D.season, x)) + '">' + (won ? 'W ' : 'L ') + wl(home ? m.r[0] : m.r[1], home ? m.r[1] : m.r[0]) + '</a>' + (m.rd ? '<span class="tbs">' + esc(m.rd) + '</span>' : '') + '</span><span class="odc">' + wentIn(m, home) + '</span></div>';
      });
      post += '<div class="grp"><a href="' + esc(playoffUrl(D.year, D.season, C.cid)) + '">' + s + '</a> <span class="n">' + wl(r[0], r[1]) + ' · ' + ord(k + 1) + '</span></div><div class="tm-list">' + rows + '</div>';
    });
    var item = { id: 't:' + ST + ':' + tid, type: 'team', st: ST, y: D.year, s: D.season, t: tid, n: t.n };
    main().innerHTML = '<section class="sec col">' + leagueChips(D, IX, L) +
      '<div class="row" style="align-items:flex-start;column-gap:28px;row-gap:16px"><div class="col" style="gap:4px">' + lgLink + '<h1 class="t" style="display:flex;align-items:center;gap:10px">' + esc(t.n) + ' ' + TM.starButton(item, 26) + '</h1>' +
      (sub ? '<div class="sub">' + sub + '</div>' : '') + '</div><div class="tsumw">' + cards + '</div></div></section>' +
      // one tab per section, so nothing waits below the fold (Shirin, 2026-12-02); the tab is the title
      pageTabs([['ro', 'Roster']].concat(f || PO ? [['st', 'Standings']] : [], [['ma', 'Matches']])) +
      '<section class="sec row last" data-psec="ro"><div class="card col" style="flex:0 1 auto"><div class="scroll-x"><div class="ro' + (two ? ' two' : '') + (pre ? ' pre' : '') + '">' + rh + '</div></div></div></section>' +
      (f || PO ? '<section class="sec row last" data-psec="st" hidden><div class="card col" style="flex:0 1 auto">' + (f ? standings(srows, { rows: true }) : '') + teamPlayoffStandings(D, L, tid) + '</div></section>' : '') +
      '<section class="sec row last" data-psec="ma" hidden><div class="card col" style="flex:0 1 auto">' + playedHead + (mlist || (!PO && !todo) ? '<div class="tm-list">' + (mlist || '<span class="mut">No matches yet</span>') + '</div>' : '') +
      (todo ? todoHead + '<div class="tm-list">' + todo + '</div>' : '') + post + '</div></section>';
    wireTabs('ro');
    // summary card buttons: each opens its pane inside the card, one at a time
    var tsum = main().querySelector('.tsum');
    if (tsum) tsum.addEventListener('click', function (e) {
      var b = e.target.closest('.tb[data-open]'); if (!b) return;
      var open = b.getAttribute('aria-expanded') !== 'true';
      tsum.querySelectorAll('.tb[data-open]').forEach(function (x) { x.setAttribute('aria-expanded', 'false'); });
      tsum.querySelectorAll('.tdraw').forEach(function (x) { x.hidden = true; });
      if (!open) return;
      b.setAttribute('aria-expanded', 'true');
      var pane = tsum.querySelector('.tdraw[data-pane="' + b.getAttribute('data-open') + '"]'); pane.hidden = false;
      // a name shortens to initial + last name only when its row overflows
      pane.querySelectorAll('.tln').forEach(function (row) {
        row.querySelectorAll('.nf').forEach(function (x) { x.hidden = false; });
        row.querySelectorAll('.ni').forEach(function (x) { x.hidden = true; });
        var tlp = [].slice.call(row.querySelectorAll('.tlp'));
        for (var k = 0; k < tlp.length && row.scrollWidth > row.clientWidth + 1; k++) {
          tlp[k].querySelector('.nf').hidden = true; tlp[k].querySelector('.ni').hidden = false;
        }
      });
    });
    var ro = main().querySelector('.ro');
    function resort(e) {
      var hd = e.target.closest('.h[data-k]');
      if (!hd || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
      e.preventDefault();
      if (e.target.closest('[data-now]')) { roNow = !roNow; redraw(); return; }
      if (e.target.closest('[data-sqnow]')) { sqNow = !sqNow; redraw(); return; }
      var k = hd.dataset.k;
      if (k === roKey) roDesc = !roDesc; else { roKey2 = roKey; roDesc2 = roDesc; roKey = k; roDesc = k !== 'n'; }
      redraw();
    }
    // redrawing the roster never moves the page: then/now and sorting keep the scroll where it was, and focus
    // stays on the same header control (Shirin, 2026-12-14: then/now jumped her phone to the top)
    function redraw() {
      var a = document.activeElement, fk = a && ro.contains(a) ? (a.hasAttribute('data-now') ? '[data-now]' : a.hasAttribute('data-sqnow') ? '[data-sqnow]' : null) : null;
      if (a && ro.contains(a)) a.blur();
      var x = window.scrollX, y = window.scrollY, sx = ro.parentNode.scrollLeft;
      ro.innerHTML = roHtml(roKey, roDesc);
      ro.parentNode.scrollLeft = sx;
      window.scrollTo(x, y);
      var f = fk && ro.querySelector(fk);
      if (f) try { f.focus({ preventScroll: true }); } catch (err) { /* old browsers */ }
      requestAnimationFrame(function () { if (window.scrollY !== y) window.scrollTo(x, y); });
    }
    ro.addEventListener('click', function (e) { if (e.target.closest('.h[data-k]')) resort(e); });
    pinNames(ro.parentNode);
    ro.addEventListener('keydown', resort);
    // every row opens its own page: roster → player, standings → team, matches → scorecard (Shirin, 2026-12-02)
    var mn = main();
    if (!mn._rows) {
      mn._rows = 1;
      mn.addEventListener('auxclick', function (e) {
        var r = e.target.closest('.hr[data-href]');
        if (document.body.dataset.page === 'team' && e.button === 1 && r && !e.target.closest('a')) window.open(r.getAttribute('data-href'), '_blank');
      });
    }
  }
  // a rating's text color: its level chip color, 18% deeper (same as partner ratings on player pages)
  // a person's rating takes the ink of their OWN gender (Shirin, 2026-12-03: Tyler had the women's color in a
  // mixed flight); the flight's division only when we don't know theirs
  function ownDiv(p, div) { return p && p.g ? (p.g === 'M' ? 'M' : 'W') : div; }
  TM.ratingInk = function (u, d) { return ratingInk(u, d); };
  // a player's ratings after their level, with no labels: the color says which is which (Shirin, 2026-12-24). Someone
  // who plays a lot of mixed: the better of singles and doubles, then mixed. Everyone else: singles, then doubles.
  // Singles sits on the soft wash and mixed is purple. A rating needs 3 matches behind it, as on the player's own page.
  // p = a people.js row; near = drop a singles rating within this much of the doubles one (Home cards, Shirin, 2026-12-24)
  TM.ratingVals = function (p, near) {
    var q = p[4] === 'M' ? 'q-m' : 'q-w', out = [];
    function v(x, c, wash) { return '<span class="' + c + '"><span class="mq-v mq' + (wash ? ' rs' : '') + '">' + f2(x) + '</span></span>'; }
    var s = p[12] != null && p[11] >= 3 ? p[12] : null, d = p[5] != null && (s == null || p[14] == null || p[14] >= 3) ? p[5] : null;
    if (near && s != null && d != null && Math.abs(s - d) <= near + 1e-9) s = null;
    if (p[6] != null && s != null && d != null) { if (s > d) d = null; else s = null; }
    if (s != null) out.push(v(s, q, 1));
    if (d != null) out.push(v(d, q));
    if (p[6] != null) out.push(v(p[6], 'q-x'));
    return out;
  };
  // text color for a player's mxQ: the middle (violet) stop of the mixed chip ramp at the pair level (2 x mxQ),
  // deepened toward ink like ratingInk (Matchups Q1c, Shirin 2026-12-17)
  TM.mixedInk = function (x) { x = parseFloat(x); return isNaN(x) ? '' : hexMix(xStops(2 * x)[1], '#2A1E3E', .18); };
  function ratingInk(usta, div) {
    var x = parseFloat(usta); if (isNaN(x)) return '';
    var g = div === 'M' ? 'M' : 'W', c = GBG[g][Math.round((Math.min(5, Math.max(2.5, x)) - 2.5) * 2)][1];
    var to = g === 'M' ? [14, 26, 46] : [42, 14, 30];
    return '#' + [1, 3, 5].map(function (i, j) { var v = parseInt(c.substr(i, 2), 16); return ('0' + Math.round(v + (to[j] - v) * .18).toString(16)).slice(-2); }).join('');
  }
  function bumpHtml(p, inline) {
    var b = p.bump; if (!b) return '';
    var lvl = parseFloat(p.usta);
    if (b[0] === 'hold') return '<span>' + (inline || isNaN(lvl) ? 'holds' : lvl.toFixed(1)) + '</span>';
    if (isNaN(lvl)) return '';
    var up = b[0] === 'up', to = lvl + (up ? 0.5 : -0.5) * (b[1] || 1), sure = b[2] === 'likely';
    var cls = up ? (sure ? 'bump-up' : 'bump-upm') : (sure ? 'bump-dn' : 'bump-dnm');
    return '<span class="bump ' + cls + ' nw">' + caret(up, b[1]) + ' ' + to.toFixed(1) + ' <span class="cf">' + b[2] + '</span></span>';
  }
  function caret(up, n) {
    var pts = n === 2 ? (up ? ['2.5,7.5 7,3.5 11.5,7.5', '2.5,12.5 7,8.5 11.5,12.5'] : ['2.5,2.5 7,6.5 11.5,2.5', '2.5,7.5 7,11.5 11.5,7.5']) : [up ? '2.5,10 7,6 11.5,10' : '2.5,5 7,9 11.5,5'];
    return '<svg viewBox="0 0 14 15" width="12" height="13" style="vertical-align:-1px" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">' + pts.map(function (q) { return '<polyline points="' + q + '"/>'; }).join('') + '</g></svg>';
  }
  TM.bumpHtml = bumpHtml; TM.caret = caret;
  // Bump forecasts only make sense July to November (Shirin, 2026-12-03); engine/season.py has the same months
  // for the pages built ahead of time. ?bs=1 / ?bs=0 previews either side.
  TM.bumpSeason = function () {
    var f = Q.get('bs'); if (f === '1' || f === '0') return f === '1';
    var m = new Date().getMonth() + 1; return m >= 7 && m <= 11;
  };

  // =====================================================================
  // Match page
  // =====================================================================
  function renderMatch(D, IX) {
    var mid = Q.get('m'), m = D.matches[mid];
    if (!m) return notFound('That match isn’t in our data.');
    var C = m.x ? D.champs[m.x] : null, L = C ? D.leagues[C.lid] : null, f = null;
    homeCopy(D, C, function (H) { return H.matches && H.matches[mid] ? {} : null; });
    if (!L) {
      Object.keys(D.leagues).some(function (k) { var lg = D.leagues[k]; return lg.flights.some(function (fl) { if (fl.mids.indexOf(mid) >= 0) { L = lg; f = fl; return true; } }); });
    }
    var hn = C ? champSide(D, C, m.hk, LOCAL[C.stage]) : esc(sideName(D, m, 'h'));
    var an = C ? champSide(D, C, m.ak, LOCAL[C.stage]) : esc(sideName(D, m, 'a'));
    setTitle(plain(hn) + ' vs ' + plain(an), mdy(m.d), leagueName(D, L));
    // headline sides (Shirin, 2026-12-02): state + captain at Sectionals/Nationals with the club as a small line
    // under it; the captain is the first thing to wrap, never the score or the other team
    function headSide(k) {
      var row = C.teams[k];
      if (!row) return '';
      var local = LOCAL[C.stage];
      var main = champSide(D, C, k, local, true);
      return '<span class="tl"><span class="tl-main">' + main + '</span></span>';
    }
    // second headline row (Shirin, 2026-12-02): under each team its captain (initial + last name), or at
    // Sectionals/Nationals the club under the state team; the date sits at the far right of the same row
    function subOf(k, tid) {
      if (C) {
        var row = C.teams[k];
        if (!row) return '';
        if (!LOCAL[C.stage]) {
          if (row.club) return esc(clubName(row.club, L && L.level));
          // renamed in place (no separate club team): its home club's short name (DTC for Darling, Shirin 2026-12-03)
          var ft = row.t && D.teams[row.t];
          return ft && ft.raw && ft.raw.split('/').length > 2 && ft.n.indexOf('\u00b7') < 0 ? esc(ft.n) : '';
        }
        var tt = row.t && D.teams[row.t];
        return tt && tt.cap ? esc(tt.cap) : '';
      }
      var t = tid && D.teams[tid];
      return t && t.cap && t.n.indexOf('\u00b7') < 0 ? esc(t.cap) : '';
    }
    var hl = C ? headSide(m.hk) : '<span class="tl">' + (m.h ? '<a href="' + esc(teamUrl(D.year, D.season, m.h)) + '">' + hn + '</a>' : hn) + '</span>';
    var al = C ? headSide(m.ak) : '<span class="tl">' + (m.a ? '<a href="' + esc(teamUrl(D.year, D.season, m.a)) + '">' + an + '</a>' : an) + '</span>';
    var r = m.r || [0, 0, null], homeLeft = r[2] !== 'a';
    var Ls = homeLeft ? 'h' : 'a', Rs = homeLeft ? 'a' : 'h';
    var crumbs = '<span class="crumb">›</span>' + (C ? '<a href="' + esc(playoffUrl(D.year, D.season, C.cid)) + '">' + C.stage + '</a>' : (f && f.name ? '<a href="' + esc(leagueUrl(D.year, D.season, L.lid)) + '">' + esc(f.name) + '</a>' : '')) +
      (C ? '' : '<span class="crumb">›</span>' + (m.a ? tlink(D, m.a) : esc(an))) + '<span class="crumb">› ' + esc(mdy(m.d)) + ' at ' + (C ? '' : esc(sideName(D, m, 'h'))) + '</span>';
    if (C) crumbs = '<span class="crumb">›</span><a href="' + esc(playoffUrl(D.year, D.season, C.cid)) + '">' + C.stage + '</a><span class="crumb">› ' + esc(mdy(m.d)) + (m.rd ? ' · ' + esc(m.rd) : '') + '</span>';
    // the trail sits right above the match card, not after the pills (Shirin, 2026-12-02); the title already links both teams
    var SEP = ' <span class="crumb">·</span> ';
    var trail = C ? '<a href="' + esc(playoffUrl(D.year, D.season, C.cid)) + '">' + C.stage + '</a>' + SEP + esc(mdy(m.d)) + (m.rd ? SEP + esc(m.rd) : '')
      : (f && f.name ? '<a href="' + esc(leagueUrl(D.year, D.season, L.lid)) + '">' + esc(f.name) + '</a>' + SEP : '') + esc(mdy(m.d)) + ' at ' + esc(sideName(D, m, 'h'));
    // the league / playoff link lives above the title now; the date (and round) stays under the card (Shirin, 2026-12-08)
    var dateH = esc(mdy(m.d)) + (C && m.rd ? SEP + esc(m.rd) : '');
    var upLink = L ? '<a class="go" style="margin:0" href="' + esc(C ? playoffUrl(D.year, D.season, C.cid) : leagueUrl(D.year, D.season, L.lid)) + '">‹ ' +
      esc(cap(D.season) + ' ' + leagueTitle(L) + (C ? ' ' + C.stage : '')) + '</a>' : '';
    var subH = C ? subOf(m.hk) : subOf(null, m.h), subA = C ? subOf(m.ak) : subOf(null, m.a);
    // each side's captain / club line sits right under its own name, inside the side, so both sides share one
    // structure and neither reserves an empty row (Shirin, 2026-12-07)
    function withSub(side, sub) { return sub ? side.replace(/<\/span>$/, '<span class="tl-sub">' + sub + '</span></span>') : side; }
    hl = withSub(hl, subH); al = withSub(al, subA);
    // the whole side ("Nevada J. Edge" + "Spanish Oaks") opens the team page, not just the state (Shirin, 2026-12-08)
    // ours: the local team page; another state's playoff team: its own state's page (row.x, Shirin 2026-12-08)
    function sideHref(k, tid) {
      var row = C ? C.teams[k] : null, t = C ? row && row.t : tid;
      if (t && D.teams[t]) return teamUrl(D.year, D.season, t);
      return row && row.x ? xTeamUrl(row.x) : row && row.r && D.teams[row.r] ? teamUrl(D.year, D.season, row.r) : null;
    }
    function wholeLink(side, href) {
      if (!href) return side;
      side = side.replace(/<a href="[^"]*">([\s\S]*?)<\/a>/g, '$1');
      return side.replace(/^<span class="tl">/, '<a class="tl" href="' + esc(href) + '">').replace(/<\/span>$/, '</a>');
    }
    hl = wholeLink(hl, sideHref(m.hk, m.h)); al = wholeLink(al, sideHref(m.ak, m.a));
    // a line's % opens Matchups for those players, the left side first, partners for doubles (Shirin, 2026-12-22)
    function muLink(a, b, tag) {
      var pg = function (x) { return person(D, x).page; };
      if (!a || !b || !a.length || a.length !== b.length || a.concat(b).some(function (x) { return !pg(x); })) return tag;
      var q = [['a', a[0]], ['b', b[0]]].concat(a.length > 1 ? [['a2', a[1]], ['b2', b[1]]] : []);
      return '<a class="oddl" href="' + esc(ROOT + 'matchups.html#' + q.map(function (k) { return k[0] + '=' + pg(k[1]); }).join('&')) + '">' + tag + '</a>';
    }
    var lines = m.lines.map(function (l) {
      var sets = String(l.s || '').split(/\s+/).filter(Boolean).map(function (x) { var p = x.split('-'); if (p.length !== 2) return x; var hp = l.w === 'a' ? [p[1], p[0]] : p; return homeLeft ? hp[0] + '-' + hp[1] : hp[1] + '-' + hp[0]; });
      var q = l.q || {};
      function ps(side, right) {
        // a defaulted line: the empty side reads a small grey "default" where the player would be, the way the old
        // dashboard showed it; the score keeps TennisLink's 6-0 6-0 (Shirin, 2026-12-03)
        if (!(l[side] && l[side].length)) return '<div class="ps"><div class="p"><em class="dfm">default</em></div></div>';
        return '<div class="ps">' + l[side].map(function (p) {
          var pre = q[p] ? q[p][0] : null;
          // USTA rating in effect on the match date (Shirin's option A, 2026-12-03): the line's own value when a
          // newer year-end list was out by then, else the season's; none = shIQ alone
          var u = l.u && l.u[p] != null ? l.u[p] : person(D, p).usta || '';
          // each player's own change: the display scale moves each person differently (Shirin, 2026-12-02)
          return '<div class="p">' + plink(D, p) + dqMark(l, p) + (u || pre != null ? '<span class="prt">' + (u ? '<span class="ru" style="color:' + (ratingInk(u, ownDiv(person(D, p), L && L.div)) || 'inherit') + '">' + esc(u) + '</span>' + (pre != null ? '<span class="rsep"> · </span>' : '') : '') +
            (pre != null ? '<span class="rt">' + pre.toFixed(2) + '</span><span class="pd">' + DELTA(q[p][1] - q[p][0]) + '</span>' : '') + '</span>' : '') + '</div>';
        }).join('') + '</div>';
      }
      var ow = offW(l);
      // a default line's score isn't a real double bagel: grey italic sets (Shirin's pick C, 2026-12-03)
      var dflt = !(l.h && l.h.length) || !(l.a && l.a.length);
      return '<div class="mt-side l' + (ow === Ls ? ' won' : '') + '"><span></span>' + ps(Ls) + '</div>' +
        '<div class="mt-mid">' + lnChip(l.l) + sets.map(function (s, i) { return '<span class="set' + (dflt ? ' dset' : '') + '">' + tmSet(l, i, sets, esc(s)) + '</span>'; }).join('') +
        // the odds follow the official winner; an overturned line is no upset on court, so no bolt (Shirin's O1, 2026-12-28)
        ovr(l) + (l.p != null && (ow === 'h' || ow === 'a') && !dflt ? muLink(l[Ls], l[Rs], winTag(ow === 'h' ? l.p : 100 - l.p, ow === Ls, flipped(l))) : '') +
        // the losing side retired (Shirin, 2026-12-14): "<team> retired" under the partial score, naming the team, not a player
        (l.rt && l.w ? '<em class="dfm">' + esc(sideName(D, m, l.w === 'h' ? 'a' : 'h', true)) + ' retired</em>' : '') + '</div>' +
        '<div class="mt-side r' + (ow === Rs ? ' won' : '') + '">' + ps(Rs) + '<span></span></div>';
    }).join('');
    // "Favored: <team> 85%" over the lines (Shirin, 2026-12-19): the match chance from every line that has one
    var lp = m.lines.filter(function (l) { return l.p != null; });
    // round 28 (Shirin, 2026-12-22): the match chance sits under the headline score in the line tag's style (arrow at the
    // winner with its chance going in; before play, at the favorite), replacing the "Favorite:" line in the card
    var hw = lp.length ? Math.round(100 * matchChance(lp.map(function (l) { return l.p / 100; })).w) : null;
    var wS = m.r && (m.r[2] === 'h' || m.r[2] === 'a') ? m.r[2] : null, mtag = '';
    if (hw != null && wS) mtag = winTag(wS === 'h' ? hw : 100 - hw, wS === Ls);
    else if (hw != null && !m.r && hw !== 50) mtag = winTag(hw > 50 ? hw : 100 - hw, (hw > 50 ? 'h' : 'a') === Ls, true);
    var lw = homeLeft ? r[0] : r[1], lr = homeLeft ? r[1] : r[0];
    var tb = m.tb ? '<span class="mt-sets">' + tieTwo(tieBy(m, homeLeft), m.r && m.r[2] === (homeLeft ? 'h' : 'a')) + '</span>' : '';
    // TennisLink gave the whole match to one side: the lines under it add up differently
    if (m.aw) tb = '<span class="mt-sets"><span class="ovr">overturned</span></span>';
    // the headline score sits over the set scores, team names reaching out left and right (Shirin, 2026-12-02)
    // headline (round 28, Shirin 2026-12-22): names one weight, the winner in the line cards' green wash; names wrap in
    // their own half; captains and the tie line share one row under them; score, tie line and chance centered
    function cut(side) { var mm = /<span class="tl-sub">[\s\S]*?<\/span>(?=<\/(a|span)>$)/.exec(side); return mm ? [side.replace(mm[0], ''), mm[0]] : [side, '']; }
    var LH = cut(homeLeft ? hl : al), RH = cut(homeLeft ? al : hl);
    // "Norman/Skinner" may wrap after its slash, so two long captains' names stay on a phone's screen
    var slash = function (html) { return ('>' + html + '<').replace(/>([^<]+)</g, function (_, t) { return '>' + t.replace(/\//g, '/<wbr>') + '<'; }).slice(1, -1); };
    LH[0] = slash(LH[0]); RH[0] = slash(RH[0]);
    // names stay plain ink; only a 2–2 marks its winner with the green wash, since the score alone can't say who won
    // (Shirin, 2026-12-22)
    var tied = m.r && m.r[0] === m.r[1];
    var hxw = function (sd) { return tied && wS && wS === sd ? ' w' : ''; };
    main().innerHTML = (L ? '<section class="sec col">' + leagueChips(D, IX, L, '') + upLink + '</section>' : '') +
      '<section class="sec last"><div class="mt-wrap"><div class="mt-hx">' +
        '<div class="hn l' + hxw(Ls) + '">' + LH[0] + '</div><div class="hs">' + (m.r ? lw + '–' + lr : 'vs') + '</div><div class="hn r' + hxw(Rs) + '">' + RH[0] + '</div>' +
        '<div class="hc l">' + LH[1] + '</div><div class="hc m">' + tb + (mtag ? '<span class="mt-ch">' + (m.h && m.a && D.teams[m.h] && D.teams[m.a] ? '<a class="oddl" href="' + esc(oddsUrl(D, homeLeft ? m.h : m.a, homeLeft ? m.a : m.h)) + '">' + mtag + '</a>' : mtag) + '</span>' : '') + '</div><div class="hc r">' + RH[1] + '</div></div>' +
      // the stage and date sit under the card at the right, a quiet reference (Shirin, 2026-12-02)
      (lines ? '<div class="card mt-lines">' + lines + '</div>' : '<p class="mut">Not played yet.</p>') + '<div class="mt-when">' + dateH + '</div></div></section>';
    fitMatchHead();
  }
  function alignMatchHead() {
    var t = document.querySelector('.mt-title.mt-c'); if (!t) return;
    // the left team's sub-line (its club) starts where the team name starts (Shirin, 2026-12-02)
    var ml = t.querySelector('.ms-l');
    if (ml) {
      ml.style.width = '';
      var nr = document.createRange(); nr.selectNodeContents(t.children[0]);
      ml.style.width = Math.ceil(Math.max(nr.getBoundingClientRect().width, ml.getBoundingClientRect().width)) + 'px';
    }
    var mid = document.querySelector('.mt-lines .mt-mid'), sc = t.children[1];
    t.style.gridTemplateColumns = '';
    if (!mid || !sc) return;
    var tr = t.getBoundingClientRect(), mr = mid.getBoundingClientRect(), sw = sc.getBoundingClientRect().width;
    var gap = parseFloat(getComputedStyle(t).columnGap) || 0;
    var a = Math.round(mr.left + mr.width / 2 - tr.left - sw / 2 - gap);
    if (a > 40) t.style.gridTemplateColumns = a + 'px max-content minmax(0, 1fr)';
  }
  // long team names wrap at full size; never shrink or swap to short names (Shirin, 2026-12-22)
  function fitMatchHead() { alignMatchHead(); }
  window.addEventListener('resize', function () { fitMatchHead(); });
  // =====================================================================
  // Seasons block (home + Leagues page)
  // =====================================================================
  // Season columns are exactly as wide as the widest league card needs with every row's chips on one
  // line, so all four seasons share a row down to the narrowest width where that still fits; below
  // it a season drops to the next row (Shirin, 2026-12-01).
  function fitSeasons() {
    document.querySelectorAll('.seasons').forEach(function (sec) {
      // the full word "Weekday" where every row still fits on one line; "Wkday" where it would wrap (Shirin, 2026-12-03)
      sec.classList.remove('wkshort');
      sec.classList.add('measure');
      var w = 0;
      sec.querySelectorAll('.dcard').forEach(function (c) { w = Math.max(w, c.getBoundingClientRect().width); });
      if (w > sec.clientWidth + 0.5 && sec.querySelector('.wkf')) {
        sec.classList.add('wkshort'); w = 0;
        sec.querySelectorAll('.dcard').forEach(function (c) { w = Math.max(w, c.getBoundingClientRect().width); });
      }
      sec.classList.remove('measure');
      if (w) sec.style.setProperty('--cw', Math.ceil(w) + 'px');
    });
  }
  window.addEventListener('load', fitSeasons);
  window.addEventListener('resize', fitSeasons);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitSeasons);
  // The seasons a leagues block shows, newest first, as {s: season, y: year, lg: its leagues}. With a year picked, that
  // year's. Otherwise the four newest whatever the year ("Winter 2027", "Fall 2026", ...): when the next one opens
  // registration it joins at the left and the oldest drops off the right (Shirin's board pick Y1, 2026-12-28)
  function seasonList(IX, y) {
    var all = [];
    Object.keys(IX.years).forEach(function (yy) {
      if (y && yy !== String(y)) return;
      SEAS.forEach(function (s, i) { if (IX.years[yy][s]) all.push({ s: s, y: yy, lg: IX.years[yy][s], at: yy * 4 + i }); });
    });
    all.sort(function (a, b) { return b.at - a.at; });
    // by the calendar, so a season a region doesn't play never brings back a year-old one
    return y ? all : all.filter(function (x) { return x.at > all[0].at - 4; });
  }
  // an opened league's list is its top teams: a small trophy by each says so without a label row (Shirin's T3, 2026-12-28)
  var TROPHY = '<svg class="tpi" width="13" height="13" viewBox="0 0 16 16" role="img" aria-label="Top team"><path d="M4.5 1.5h7v4.2a3.5 3.5 0 0 1-7 0z" fill="#C9962E"/><path d="M4.5 2.8H2.2c0 2.4.9 3.6 2.6 3.9M11.5 2.8h2.3c0 2.4-.9 3.6-2.6 3.9" stroke="#C9962E" stroke-width="1.2" fill="none"/><path d="M7.3 9h1.4v2.6H7.3zM5 11.8h6v2H5z" fill="#B07F1F"/></svg>';
  function seasonsBlock(IX, year, opts) {
    setTimeout(fitSeasons, 0);
    opts = opts || {};
    var f = opts.filter || {};
    var maxN = 0;  // count column sized to the biggest count in view (Colorado has 3 digits)
    var cols = seasonList(IX, year).filter(function (x) { return !f.season || f.season === x.s; }).map(function (x) {
      var s = x.s, y = x.y, lg = x.lg, keys = Object.keys(lg);
      var allDone = keys.every(function (k) { return lg[k].status === 'complete'; });
      var allReg = keys.every(function (k) { return lg[k].status === 'registration'; });  // teams still forming: no matches yet
      var divs = ['W', 'M', 'X'].filter(function (d) { return (!f.div || f.div === d) && keys.some(function (k) { return lg[k].div === d; }); });
      var cards = divs.map(function (dv) {
        var tags = {};
        keys.forEach(function (k) { var x = lg[k]; if (x.div !== dv) return; if (f.tag && x.tag !== f.tag) return; if (f.level && x.level.split('/').indexOf(f.level) < 0) return; (tags[x.tag] = tags[x.tag] || []).push(k); });
        var tl = Object.keys(tags).sort(function (a, b) { return cnt(b) - cnt(a); function cnt(t) { return tags[t].reduce(function (s, k) { return s + lg[k].n; }, 0); } });
        if (!tl.length) return '';
        var rows = tl.map(function (t) {
          var ks = tags[t].sort(function (a, b) { return parseFloat(lg[a].level) - parseFloat(lg[b].level); });
          var n = ks.reduce(function (s, k) { return s + lg[k].n; }, 0);
          maxN = Math.max(maxN, n);
          var chips = ks.map(function (k) { var x = lg[k]; return t === 'Tri-Level' ? '<span class="lvs">' + triChips(x.level, dv, leagueUrl(y, s, k)) + '</span>' : lvChip(x.level, dv, leagueUrl(y, s, k)); }).join('');
          var wins = ks.map(function (k) {
            var x = lg[k], w = x.win;
            return (t === 'Tri-Level' ? '<span class="lvs">' + triChips(x.level, dv, leagueUrl(y, s, k)) + '</span>' : lvChip(x.level, dv, leagueUrl(y, s, k))) +
              '<span class="nw" style="overflow:hidden;text-overflow:ellipsis">' + (w ? TROPHY + '<a href="' + esc(teamUrl(y, s, w[0])) + '">' + esc(w[1] || '') + '</a>' + (w[2] && String(w[1] || '').indexOf('\u00b7') < 0 ? ' <span class="cap">' + esc(w[2]) + '</span>' : '') : '') + '</span>' +
              (w && w[3] ? '<span class="natl">Nationals</span>' : '<span></span>');
          }).join('');
          var id = 'lr-' + y + s + dv + t.replace(/\W/g, '');
          // a tap on Wkday / Tri only opens the group: no full-name card over the rows below (Shirin, 2026-12-03)
          // any level still undecided: nothing to open (Shirin, 2026-12-04, "no expand until done"). One-level leagues
          // open like the rest (Shirin, 2026-12-28: 70+ and Tri), and a level counts once its first place can't change;
          // its chips already link to the leagues, the triangle's room stays so the
          // rows line up (Shirin, 2026-12-04)
          if (!ks.some(function (k) { return lg[k].win; }) || ks.some(function (k) { return lg[k].status !== 'complete' && !lg[k].win; })) return '<div class="lrow"><span class="tri" aria-hidden="true" style="visibility:hidden">' + TRI(false) + '</span><span class="tg" style="cursor:default"' + ({ Weekday: 1, 'Tri-Level': 1 }[t] ? ' aria-label="' + esc(t) + '"' : '') + '>' + (t === 'Weekday' ? '<span class="wkf">Weekday</span><span class="wks">Wkday</span>' : esc({ 'Tri-Level': 'Tri' }[t] || t)) + '</span>' +
            '<span class="lvs' + (t === 'Tri-Level' ? ' lvtri' : '') + '">' + chips + '</span><span class="cnt">' + n + '</span></div>';
          return '<div class="lrow"><button class="tri" type="button" data-open="' + id + '" aria-label="Show winners">' + TRI(false) + '</button><span class="tg" data-open="' + id + '"' + ({ Weekday: 1, 'Tri-Level': 1 }[t] ? ' aria-label="' + esc(t) + '"' : '') + '>' + (t === 'Weekday' ? '<span class="wkf">Weekday</span><span class="wks">Wkday</span>' : esc({ 'Tri-Level': 'Tri' }[t] || t)) + '</span>' +
            '<span class="lvs' + (t === 'Tri-Level' ? ' lvtri' : '') + '">' + chips + '</span><span class="cnt">' + n + '</span><div class="lwin" id="' + id + '" hidden>' + wins + '</div></div>';
        }).join('');
        return '<div class="dcard"><div class="dh"><span>' + DIVN[dv] + (dv === 'X' ? ' <span style="color:#6E4BB0">⚥</span>' : '') + '</span><span class="xs mut">teams</span></div>' + rows + '</div>';
      }).join('');
      if (!cards) return '';
      var coll = allDone && !year && !(f.season || f.tag || f.level || f.div);  // a filter shows everything open  // phone: completed seasons start collapsed, unless a year is picked
      return '<div class="season' + (coll ? ' coll' : '') + '"><h3' + (coll ? ' class="szh" role="button" tabindex="0"' : '') + '>' +
        (coll ? '<span class="sz-chev"><svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M3 1.5l3.5 3.5L3 8.5" stroke="#66706A" stroke-width="1.8" fill="none"/></svg></span>' : '') + cap(s) + (year ? '' : ' ' + y) + ' <span class="st-pill st-' + (allDone ? 'complete' : allReg ? 'registration' : 'progress') + '">' + (allDone ? 'Complete' : allReg ? 'Registration' : 'In progress') + '</span></h3>' + cards + '</div>';
    }).join('');
    return '<div class="seasons" style="--cntw:' + Math.max(1, String(maxN).length) + 'ch">' + (cols || '<p class="mut">No leagues match.</p>') + '</div>';
  }
  document.addEventListener('click', function (e) {
    var h = e.target.closest && e.target.closest('.season.coll > h3');
    if (h) h.parentNode.classList.toggle('open');
  });
  document.addEventListener('click', function (e) {
    var o = e.target.closest && e.target.closest('[data-open]');
    if (!o) return;
    var el = document.getElementById(o.getAttribute('data-open'));
    if (!el) return;
    el.hidden = !el.hidden;
    var b = o.parentNode.querySelector('.tri'); if (b) b.innerHTML = TRI(!el.hidden);
  });
  function leagueFilters(IX, y, f, page) {
    var Y = {}; seasonList(IX, y).forEach(function (x) { Y[x.s] = x.lg; });
    // always the same order and no blank filters, so one view has one address
    var href = function (o) {
      var a = Object.assign({ y: y }, f, o), b = {};
      ['y', 'season', 'tag', 'level', 'div'].forEach(function (k) { if (a[k]) b[k] = a[k]; });
      return u(page, b);
    };
    var ys = [{ label: 'Current', href: href({ y: '' }), on: !y }].concat(Object.keys(IX.years).sort().reverse().map(function (yy) { return { label: yy, href: href({ y: yy }), on: yy === y }; }));
    var tags = [], lvls = [];
    SEAS.forEach(function (s) { Object.keys(Y[s] || {}).forEach(function (k) { var x = Y[s][k]; if (tags.indexOf(x.tag) < 0) tags.push(x.tag); x.level.split('/').forEach(function (l) { if (lvls.indexOf(l) < 0) lvls.push(l); }); }); });
    tags.sort(tagCmp);
    lvls.sort(function (a, b) { return parseFloat(a) - parseFloat(b); });
    function items(key, vals, lab) {
      return [{ label: 'All', href: href(obj(key, '')), on: !f[key] }].concat(vals.map(function (v) { var o = obj(key, v); if (key === 'div' && v !== f.div) o.level = levelFor(v, f.level, function (lv) { return hasLv(v, lv); }); return { label: lab ? lab(v) : v, href: href(o), on: f[key] === v }; }));
    }
    function obj(k, v) { var o = {}; o[k] = v; return o; }
    keepLevel(f.div, f.level);
    function hasLv(d, lv) {
      return SEAS.some(function (s) { return (!f.season || s === f.season) && Object.keys(Y[s] || {}).some(function (k) { var x = Y[s][k]; return x.div === d && (!f.tag || x.tag === f.tag) && x.level.split('/').indexOf(lv) >= 0; }); });
    }
    return '<nav class="chips">' + pill(y || 'Year', !!y, ys) + pill(f.season ? cap(f.season) : 'Season', !!f.season, items('season', SEAS.filter(function (s) { return Y[s]; }), cap)) +
      pill(f.tag || 'League', !!f.tag, items('tag', tags)) +
      pill(f.div ? DIVN[f.div] : 'Gender', !!f.div, items('div', ['W', 'M', 'X'].filter(function (d) { return SEAS.some(function (s) { return Object.keys(Y[s] || {}).some(function (k) { return Y[s][k].div === d; }); }); }), function (d) { return DIVN[d]; })) +
      pill(f.level || 'Level', !!f.level, items('level', lvls)) + '</nav>';
  }
  function filtersFromQuery() { var f = {}; ['season', 'tag', 'level', 'div'].forEach(function (k) { if (Q.get(k)) f[k] = Q.get(k); }); return f; }


  // ---------- Home ratings panel: changes with the season (Shirin, 2026-12-01)
  // Dec-Jan "Bumped" (newest year-end list vs the one before), Feb-Jun "shIQ watch",
  // Jul-Nov "EoY Bump watch" (TM.bumpSeason). ?panel=bumped|shiq|bump previews a mode.
  var HP_UP2 = '#145A2A', HP_DN2 = '#7E2219';
  function homeMode(IX) {
    var H = IX.home || {}, q = TM._panel || Q.get('panel'), m = new Date().getMonth() + 1;
    var mode = q === 'bumped' || q === 'shiq' || q === 'bump' ? q : (m === 12 || m === 1) ? 'bumped' : TM.bumpSeason() ? 'bump' : 'shiq';
    if (mode === 'bumped' && !(H.bumped || []).length) mode = 'bump';
    if (mode === 'shiq' && !(H.rising || []).length && !(H.winning || []).length) mode = 'bump';
    return mode;
  }
  // a row's NTRP in its level color, women's or men's, like ratings everywhere else (Shirin, 2026-12-21)
  function hpLevel(u, g) {
    var ink = g ? ratingInk(u, g === 'M' ? 'M' : 'W') : '';
    return '<span class="rt" style="font-size:14px' + (ink ? ';color:' + ink : '') + '">' + esc(u) + '</span>';
  }
  function hpSeg(name, items, on) {
    return '<div class="hseg" role="tablist">' + items.map(function (t) {
      return '<button type="button" role="tab" data-' + name + '="' + t[0] + '" aria-selected="' + (t[0] === on) + '"' + (t[0] === on ? ' class="on"' : '') + '>' + t[1] + '</button>';
    }).join('') + '</div>';
  }
  function hpBumpedBody(IX, g) {
    var H = IX.home, ar = hasAreas(IX.state) ? areaNow(IX.state) : '', rows = H.bumped.filter(function (b) { return (!g || b[5] === g) && (!ar || (' ' + (b[6] || '') + ' ').indexOf(' ' + ar + ' ') >= 0); });
    var n = { u2: 0, u: 0, d: 0, d2: 0 };
    rows.forEach(function (b) { n[b[2] >= 2 ? 'u2' : b[2] > 0 ? 'u' : b[2] <= -2 ? 'd2' : 'd']++; });
    // each count and "All N" open Players sorted by the change into this year, with the panel's gender
    // (hash params: the staging viewer drops query strings; Players reads both) (Shirin, 2026-12-02)
    function dirUrl(dir) { return ROOT + dirFile(IX.state) + '#sort=d' + H.y + '&dir=' + dir + (g ? '&sex=' + g : ''); }
    var dir = true;  // every state has a Players directory now
    var sum = [[n.u2, 'double up', HP_UP2, 'desc'], [n.u, 'up', '#1E7B3A', 'desc'], [n.d, 'down', '#A33A2E', 'asc'], [n.d2, 'double down', HP_DN2, 'asc']]
      .filter(function (x) { return x[0]; }).map(function (x) {
        return dir ? '<a class="hsl" href="' + esc(dirUrl(x[3])) + '" style="color:' + x[2] + '">' + x[0] + ' ' + x[1] + '</a>'
          : '<span class="hsl" style="color:' + x[2] + '">' + x[0] + ' ' + x[1] + '</span>'; }).join('<span class="mut"> · </span>');
    var all = dirUrl('desc');
    // ups only by name: calling out the downs is rude (Shirin, 2026-12-01); counts and "All N" still include them
    // someone who appealed back to last year's level counts, but isn't a name to lead with
    var show = rows.filter(function (b) { return b[2] > 0 && parseFloat(b[1]) > parseFloat(b[0]); }).slice(0, 8);
    var g2 = show.map(function (b) {
      var up = b[2] > 0, k = Math.abs(b[2]), col = up ? (k > 1 ? HP_UP2 : '#1E7B3A') : (k > 1 ? HP_DN2 : '#A33A2E');
      // no player page: plain text, no link, no row highlight
      // blank space opens the Players directory sorted by the change (the "All N" view); the name opens the
      // player (Shirin, 2026-12-14)
      return '<div class="hr" data-href="' + esc(all) + '">' + hpLevel(b[0], b[5]) + '<span class="nw" style="color:' + col + '">' + caret(up, Math.min(k, 2)) + ' ' + esc(b[1]) + '</span>' +
        (b[4] ? '<a href="' + esc(ROOT + b[4]) + '" class="nw">' + esc(b[3]) + '</a>' : '<span class="nw">' + esc(b[3]) + '</span>') + '</div>';
    }).join('');
    return '<div class="hsum">' + sum + '</div>' + hpSeg('hg', [['', 'All'], ['F', 'Women'], ['M', 'Men']], g) +
      '<div class="g">' + g2 + '</div>' + (dir ? '<a class="hmore" href="' + esc(all) + '">All ' + rows.length + '</a>' : '');
  }
  function hpShiqBody(IX, tab) {
    var H = IX.home, tri = '<svg width="7" height="6" viewBox="0 0 8 7" aria-hidden="true"><path d="M4 0.5L7.5 6.5H0.5Z" fill="#1E7B3A"/></svg>';
    // NorCal: an area's Home lists its own players (each row ends with the player's areas)
    var ar = hasAreas(IX.state) ? areaNow(IX.state) : '';
    var rows = (tab === 'w' ? H.winning : H.rising).filter(function (r) {
      return !ar || (' ' + (r[6] || '') + ' ').indexOf(' ' + ar + ' ') >= 0;
    }).slice(0, 5).map(function (r) {
      var right = tab === 'w' ? '<span class="r">' + r[3] + '–' + r[4] + '</span>'
        : '<span class="r">' + r[3].toFixed(2) + ' <span class="hdl">' + tri + String(r[4].toFixed(2)).replace(/^0/, '') + '</span></span>';
      return '<div class="hr" data-href="' + esc(ROOT + r[2]) + '">' + hpLevel(r[0], r[5]) + '<a href="' + esc(ROOT + r[2]) + '" class="nw">' + esc(r[1]) + '</a>' + right + '</div>';
    }).join('');
    var all = ROOT + dirFile(IX.state) + (tab === 'w' ? '' : '?sort=q');
    return hpSeg('ht', [['r', 'Rising'], ['w', 'Winning']], tab) + '<div class="g g3">' + rows + '</div><a class="hmore" href="' + esc(all) + '">See all</a>';
  }
  function homePanel(IX) {
    var mode = homeMode(IX), H = IX.home || {};
    if (mode === 'bumped')
      return '<div class="card watch hpanel" data-mode="bumped" data-cardlink=".hmore"><div class="ct">Bumped</div><div class="hsub">' + H.y + ' year-end ratings vs ' + (H.y - 1) + '</div>' +
        '<div class="hbody">' + hpBumpedBody(IX, '') + '</div></div>';
    if (mode === 'shiq')
      return '<div class="card watch hpanel" data-mode="shiq"><div class="ct">sh<span class="iq">I</span>Q watch</div><div class="hsub" data-r="' + esc(H.season) + ' · last 30 days" data-w="' + esc(H.season) + '">' + esc(H.season) + ' · last 30 days</div>' +
        '<div class="hbody">' + hpShiqBody(IX, 'r') + '</div></div>';
    var war = hasAreas(IX.state) ? areaNow(IX.state) : '';
    var watch = (IX.bumpWatch || []).filter(function (w) { return !war || (' ' + (w[6] || '') + ' ').indexOf(' ' + war + ' ') >= 0; }).slice(0, 10).map(function (w) {
      return '<div class="hr" data-href="' + esc(ROOT + w[3]) + '">' + hpLevel(w[0], w[5]) + '<span class="bump bump-up nw">' + caret(true, w[1]) + ' ' + (parseFloat(w[0]) + 0.5 * w[1]).toFixed(1) + '</span><a href="' + esc(ROOT + w[3]) + '" class="nw">' + esc(w[2]) + '</a></div>';
    }).join('');
    return watch ? '<div class="card watch hpanel" data-mode="bump"><div class="ct">EoY Bump watch</div><div class="hsub">Likely year-end moves, updated weekly</div><div class="g">' + watch + '</div>' +
      '<a class="hmore" href="' + esc(ROOT + dirFile(IX.state) + '?sort=b') + '">See all</a></div>' : '';
  }
  // switch the panel mode in place (used by the staging preview, which can't pass ?panel=)
  TM.setHomePanel = function (m) {
    var c = document.querySelector('.hpanel');
    if (!c || !TM._homeIX) return;
    TM._panel = m;
    var tmp = document.createElement('div'); tmp.innerHTML = homePanel(TM._homeIX);
    if (tmp.firstChild) { c.replaceWith(tmp.firstChild); wireHomePanel(TM._homeIX); }
  };
  function wireHomePanel(IX) {
    TM._homeIX = IX;
    var card = document.querySelector('.hpanel');
    if (!card) return;
    card.addEventListener('click', function (e) {
      var b = e.target.closest('.hseg button');
      if (!b) return;
      var body = card.querySelector('.hbody');
      if (b.hasAttribute('data-hg')) body.innerHTML = hpBumpedBody(IX, b.getAttribute('data-hg'));
      else {
        var t = b.getAttribute('data-ht'), sub = card.querySelector('.hsub');
        body.innerHTML = hpShiqBody(IX, t);
        sub.textContent = sub.getAttribute(t === 'w' ? 'data-w' : 'data-r');
      }
    });
  }
  // =====================================================================
  // Home
  // =====================================================================
  function renderHome(IX) {
    var y = Q.get('y') || '', f = filtersFromQuery();
    // every follow shows in every region, each card drawn from its own state's data (Shirin, 2026-12-09:
    // "show followed players always on the homepage, no matter what region"; teams too: "feels weird to be inconsistent")
    var fol = follows();
    var watch = homePanel(IX);
    main().innerHTML = '<div class="hero"><div class="hero-s tm-search-box"><svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" stroke="#C4622D" stroke-width="2.2" fill="none"/><path d="M16.5 16.5L21 21" stroke="#C4622D" stroke-width="2.2"/></svg>' +
      '<input id="hero-q" placeholder="Search players, teams, leagues" autocomplete="off" aria-label="Search"><div class="tm-sugg" hidden></div></div></div>' +
      '<section class="sec row' + (fol.length ? '' : ' solo') + '" style="align-items:flex-start">' + (fol.length ? '<div class="fol" id="fol" style="flex:1 1 600px"><span class="loading">Loading…</span></div>' : '') +
      // with follows, Bumped and Deadlines stack in one column at the right, so the follow cards get the width
      // (Shirin, 2026-12-09: one lone column of cards beside two side-by-side panels was "not great layout")
      (fol.length ? '<div class="hside">' + watch + '</div>' : watch) + '</section>' +
      '<section class="sec last"><div class="card">' + leagueFilters(IX, y, f, './') + seasonsBlock(IX, y, { filter: f }) + '</div></section>';
    wireSearch(document.querySelector('.hero-s'), IX);
    wireHomePanel(IX);
    homeSchedule();
    if (fol.length) renderFollowing(IX, fol);
  }

  // Schedule card next to the ratings panel: the next registration deadlines and league starts (Shirin, 2026-12-07).
  // assets/schedule.js draws it; Home loads that file only here.
  function homeSchedule() {
    var go = function () {
      if (!TM.scheduleCard) return;
      TM.scheduleCard(ST).then(function (html) {
        var row = document.querySelector('.hero + .sec.row .hside') || document.querySelector('.hero + .sec.row');
        if (!html || !row || row.querySelector('.sc-home')) return;
        row.insertAdjacentHTML('beforeend', html);
      });
    };
    if (TM.scheduleCard) return go();
    var sc = document.createElement('script'); sc.src = ROOT + 'assets/schedule.js'; sc.onload = go; document.head.appendChild(sc);
  }

  // the state whose data has a followed player's matches: their page's folder (players/norcal/... = NorCal, sf)
  // when the site has that state, else the selected one
  // a follow from another area than the one picked names its area on the card ("Nevada", "Northern California"), like the
  // State pill (Shirin, 2026-12-09: cross-region follows on Home)
  function folStName(st) {
    if (!st || String(st).toLowerCase() === String(ST).toLowerCase()) return '';
    var a = (window.TM_STATES || []).filter(function (s) { return s[0].toLowerCase() === String(st).toLowerCase(); })[0];
    return a ? a[1] : String(st).toUpperCase();
  }
  function folSt(f) {
    var fo = String(f.page || '').split('/')[1], st = fo && ({ norcal: 'sf' }[fo] || fo);
    return st && (window.TM_STATES || []).some(function (s) { return s[0].toLowerCase() === st; }) ? st : ST;
  }
  function renderFollowing(IX, fol) {
    // A followed player's card shows their latest 2 lines. Start with the newest year; for anyone with fewer
    // than 2 lines there, step back a year at a time (Shirin, 2026-12-03: Tamara's last lines are from 2025
    // and her card came up empty). Each player's lines come from their own state's files.
    var sts = {}; sts[ST] = 1;
    fol.forEach(function (f) { if (f.type !== 'team') sts[folSt(f)] = 1; });
    var IXS = {}, YS = {}, upto = {}, PEOPLE = {};
    IXS[ST] = IX;
    function yearKeys(st, y) { return SEAS.filter(function (s) { return IXS[st].years[y][s]; }).map(function (s) { return st + '/' + y + '-' + s; }); }
    function yrs(st) { return (YS[st] || []).slice(0, upto[st] || 0); }
    function rowsOf(f) { var st = folSt(f); return playerRows(f, yrs(st), st); }
    Promise.all(Object.keys(sts).map(function (st) {
      return (IXS[st] ? Promise.resolve(IXS[st]) : load(st + '/index')).then(function (ix) {
        if (!ix || !ix.years) return null;
        IXS[st] = ix; YS[st] = playYears(ix); upto[st] = 1;
        var needs = {};
        if (st === ST) fol.forEach(function (f) { if (f.type === 'team') needs[String(f.st || ST).toLowerCase() + '/' + f.y + '-' + f.s] = 1; });
        yearKeys(st, YS[st][0]).forEach(function (k) { needs[k] = 1; });
        var mine = fol.filter(function (f) { return f.type !== 'team' && folSt(f) === st; });
        function more() {
          if (upto[st] >= YS[st].length || !mine.some(function (f) { return rowsOf(f).rows.length < 2; })) return Promise.resolve();
          var keys = yearKeys(st, YS[st][upto[st]++]);
          return Promise.all(keys.map(load)).then(more);
        }
        return Promise.all(Object.keys(needs).map(load)).then(more).then(function () {
          // the people list also carries mxQ for the card header (Shirin, 2026-12-11), so any player follow loads it
          var noP = mine.length > 0;
          // each state's people list arrives through the one TM.people hook: keep it per state
          return noP ? load(st + '/people').then(function (pp) { PEOPLE[st] = pp || []; }) : null;
        });
      });
    })).then(function () {
      var html = fol.map(function (f) { return f.type === 'team' ? teamCard(f) : playerCard(f, yrs(folSt(f)), folSt(f), PEOPLE[folSt(f)]); }).join('');
      var fe = document.getElementById('fol'); if (fe) { fe.innerHTML = html; fitNames(fe); }
    });
  }
  // Follow cards: each name shows in full when it fits on its row with its rating, else initial + last (Shirin,
  // 2026-12-05: "C. Vu" had room for "Chantel Vu"). Judged per name, again on resize.
  // The follow block grows only as wide as its cards can get, so a lone card doesn't leave an empty column
  // before Bumped (Shirin, 2026-12-08: "why is there a gap between these follow cards"). Phones: no cap.
  // Desktop: the cards stack in as many columns as fit beside the right-hand panels, each card going to the
  // shortest column (masonry), so a tall card never leaves an empty strip beside it (Shirin, 2026-12-09: "this is not
  // optimal layout"). The block is only as wide as its columns, so Bumped sits right after it. Phones: one column.
  function capFol(fe) {
    var cs = [].slice.call(fe.querySelectorAll('.fc'));
    cs.sort(function (x, y) { return (+x.getAttribute('data-i') || 0) - (+y.getAttribute('data-i') || 0); });
    cs.forEach(function (c, i) { if (!c.hasAttribute('data-i')) c.setAttribute('data-i', i); fe.appendChild(c); });
    [].slice.call(fe.querySelectorAll('.fcol')).forEach(function (c) { c.remove(); });
    fe.style.maxWidth = ''; fe.style.flex = '';
    if (!cs.length || getComputedStyle(cs[0]).maxWidth === 'none') return;  // phones: cards take the full width
    var G = 14, row = fe.parentElement, rg = parseFloat(getComputedStyle(row).columnGap) || 20;
    // the room left of the panels, with each panel at its preferred width
    var avail = row.clientWidth - parseFloat(getComputedStyle(row).paddingLeft) - parseFloat(getComputedStyle(row).paddingRight);
    [].slice.call(row.children).forEach(function (el) { if (el !== fe) avail -= (parseFloat(getComputedStyle(el).flexBasis) || el.getBoundingClientRect().width) + rg; });
    var W = 0; cs.forEach(function (c) { W = Math.max(W, c.getBoundingClientRect().width); });
    var n = Math.max(1, Math.min(cs.length, Math.floor((avail + G) / (W + G))));
    var cols = [], hs = [];
    for (var i = 0; i < n; i++) { var d = document.createElement('div'); d.className = 'fcol'; fe.appendChild(d); cols.push(d); hs.push(0); }
    cs.forEach(function (c) {
      var k = hs.indexOf(Math.min.apply(null, hs));
      cols[k].appendChild(c); hs[k] += c.getBoundingClientRect().height + G;
    });
    var w = 0; cols.forEach(function (c) { w += c.getBoundingClientRect().width; });
    fe.style.flex = '0 0 auto'; fe.style.maxWidth = Math.ceil(w + G * (n - 1) + 1) + 'px';
  }
  function fitNames(root) {
    if (root.id === 'fol') capFol(root);
    root.querySelectorAll('.fc .fn').forEach(function (fn) {
      var nf = fn.querySelector('.nf'), ni = fn.querySelector('.ni'); if (!nf || !ni) return;
      nf.hidden = false; ni.hidden = true;
    });
    root.querySelectorAll('.fc .fn').forEach(function (fn) {
      var nf = fn.querySelector('.nf'), ni = fn.querySelector('.ni'); if (!nf || !ni) return;
      fn.style.whiteSpace = 'nowrap';
      if (fn.scrollWidth > fn.clientWidth + 1) { nf.hidden = true; ni.hidden = false; }
      fn.style.whiteSpace = '';
    });
  }
  var fitT = 0;
  window.addEventListener('resize', function () {
    clearTimeout(fitT);
    fitT = setTimeout(function () { var fe = document.getElementById('fol'); if (fe) fitNames(fe); }, 120);
  });
  function cardLink(href) { return ' data-href="' + esc(href) + '"'; }
  function fcMatchRow(card, x, y) {
    var rows = [].slice.call(card.querySelectorAll('.frow[data-href]')), hit = null;
    rows.forEach(function (r, i) {
      var b = r.getBoundingClientRect(), s = r.querySelector('.fsets'), right = (s ? s.getBoundingClientRect().right : b.left) + 12;
      var top = i ? (rows[i - 1].getBoundingClientRect().bottom + b.top) / 2 : b.top;
      var bot = i < rows.length - 1 ? (b.bottom + rows[i + 1].getBoundingClientRect().top) / 2 : b.bottom;
      if (y >= top && y < bot && x <= right) hit = r;
    });
    return hit;
  }
  TM.fcMatchRow = fcMatchRow;
  // a team's grey captain (and its wrapped second line) opens the team, same as the name before it: standings,
  // team lists, Leagues rows, schedules (Shirin, 2026-12-04: "even if I tap the captain's name")
  function capTeamLink(el, e) {
    if (!el.closest) return null;
    var c = el.closest('.cap, .capn');
    if (!c && el.children) {  // the gap between the name and the captain counts too
      var k = [].filter.call(el.children, function (x) { return x.matches('.cap, .capn'); });
      if (k.length === 1 && !el.closest('a')) c = k[0];
      // only the gap up to the captain's end: blank space past it belongs to the row (a match row opens the match;
      // Shirin, 2026-12-08)
      if (c && e) {
        var rs = [].slice.call(c.getClientRects()), end = rs.reduce(function (m, r) { return Math.max(m, r.right); }, -1);
        var bot = rs.reduce(function (m, r) { return Math.max(m, r.bottom); }, -1);
        if (e.clientX > end + 2 || e.clientY > bot + 2) c = null;
      }
    }
    if (!c || c.closest('a')) return null;
    for (var s = c.previousElementSibling; s; s = s.previousElementSibling) {
      var a = s.matches('a[href]') ? s : s.querySelector('a[href]');
      if (a) return /team\.html/.test(a.getAttribute('href')) ? a : null;
    }
    return null;
  }
  document.addEventListener('click', function (e) {
    var a = capTeamLink(e.target, e);
    if (!a) return;
    e.preventDefault(); e.stopPropagation();
    if (e.metaKey || e.ctrlKey) window.open(a.href, '_blank'); else location.href = a.href;
  }, true);
  document.addEventListener('mouseover', function (e) { var a = capTeamLink(e.target, e); if (a) e.target.style.cursor = 'pointer'; });
  document.addEventListener('click', function (e) {
    var c = e.target.closest && e.target.closest('.fc[data-href]');
    if (!c || e.target.closest('a,button')) return;
    // Each match row's left block opens that match: the row's full height (out to halfway to the next row) from
    // the card's left edge to 12px past the scores. Everything else opens the profile; names and the level chip
    // are their own links (Shirin, 2026-12-03: "it shouldn't be difficult to tap on the score")
    location.href = (fcMatchRow(c, e.clientX, e.clientY) || c).getAttribute('data-href');
  });
  function teamCard(f) {
    var tst = String(f.st || ST).toLowerCase(), D = cache[tst + '/' + f.y + '-' + f.s], t = D && D.teams[f.t];
    // links open the team's own state, whatever area is selected
    var mUrl = function (y, s, m) { return u('match.html', { st: tst, y: y, s: s, m: m }); };
    if (!t) return '';
    var L = D.leagues[t.lid], tm = teamMatches(D, f.t), fl = tm.f;
    var place = fl ? fl.st.findIndex(function (r) { return r[0] === f.t; }) + 1 : 0, rec = fl ? fl.st[place - 1] : null;
    // the last two played matches, playoffs included (Districts, Sectionals, Nationals), by date (Shirin, 2026-12-07)
    function dk(m) { var d = /(\d+)\/(\d+)\/(\d+)/.exec(m.d || ''); return d ? (+d[3] < 100 ? 2000 + +d[3] : +d[3]) * 10000 + d[1] * 100 + +d[2] : 0; }
    var played = tm.mids.filter(function (x) { return D.matches[x].r; }).map(function (x) { return { mid: x }; });
    STAGES.forEach(function (s) {
      var C = stageChamp(D, L, s, f.t);
      if (!C) return;
      var k = C.teams.findIndex(function (r) { return r.t === f.t; });
      if (k < 0) return;
      C.mids.forEach(function (x) { var m = D.matches[x]; if (m && m.r && (m.hk === k || m.ak === k)) played.push({ mid: x, C: C, k: k }); });
    });
    played.sort(function (a, b) { return dk(D.matches[a.mid]) - dk(D.matches[b.mid]) || (a.mid < b.mid ? -1 : 1); });
    // a playoff team's header shows its place at the farthest stage it reached ("3rd at Nationals"), not its flight
    // place (Shirin, 2026-12-10)
    var far = null;
    STAGES.forEach(function (s) {
      var C = stageChamp(D, L, s, f.t), k = C ? C.teams.findIndex(function (r) { return r.t === f.t || r.r === f.t; }) : -1;
      if (k >= 0) far = ord(k + 1) + ' at ' + s;
    });
    // a past year's dates carry their year on one line, "10/27/24"; this year's stay m/d (Shirin, 2026-12-07)
    var thisYear = new Date().getFullYear();
    function fdate(m) { var y = Math.floor(dk(m) / 10000); return md(m.d) + (y && y !== thisYear ? '/' + String(y).slice(-2) : ''); }
    // Next = the first unscored match on or after today; a past match with no score yet is skipped (Shirin, 2026-12-07)
    var today = new Date(); today.setHours(0, 0, 0, 0);
    var next = tm.mids.filter(function (x) {
      var m = D.matches[x], d = /(\d+)\/(\d+)\/(\d+)/.exec(m.d || '');
      return !m.r && d && new Date(+d[3] < 100 ? 2000 + +d[3] : +d[3], d[1] - 1, +d[2]) >= today;
    });
    function oppInfo(opp) { var i = fl.st.findIndex(function (r) { return r[0] === opp; }); return i >= 0 ? wl(fl.st[i][1], fl.st[i][2]) + ' · ' + ord(i + 1) : ''; }
    // option A (Shirin, 2026-12-07): name · record · place, a level chip + "Women · Fall 18+" (the card has no season column, so every league keeps its season word; 18+ Mixed is just "Mixed"), then one grid of
    // single-line rows: the last two played matches (oldest first) and the next one, date | score or Next | vs | opponent
    function prow(p) {
      // a playoff match: the opponent as the playoff names it (state + captain), with its playoff record and place
      var m = D.matches[p.mid], C = p.C, home = m.hk === p.k, ok = home ? m.ak : m.hk, won = m.r[2] === (home ? 'h' : 'a'), tie = !m.r[2];
      var o = C.teams[ok], info = o && o.st ? wl(o.st[0], o.st[1]) + ' · ' + ord(ok + 1) : '';
      // the playoff look of the player follow card: lavender row, the stage at the right (Shirin, 2026-12-10)
      return '<div class="frow post" data-href="' + esc(mUrl(D.year, D.season, p.mid)) + '"><span class="mut dt">' + fdate(m) + '</span>' +
        '<span class="' + (tie ? 'tie' : won ? 'sw' : 'sl') + '">' + wl(home ? m.r[0] : m.r[1], home ? m.r[1] : m.r[0]) + '</span><span class="lab">vs</span>' +
        '<span class="topp">' + champSide(D, C, ok, LOCAL[C.stage], true) + (info ? ' <span class="lab">' + info + '</span>' : '') + '</span>' +
        '<span class="fstg">' + esc(C.stage) + '</span></div>';
    }
    function row(mid, upcoming) {
      // a 2–2 shows green or red by who won the match (r[2]: USTA tiebreak: sets, games, then #1 doubles, done in the build); neutral only when still undecided
      var m = D.matches[mid], home = m.h === f.t, opp = home ? m.a : m.h, res;
      if (upcoming) res = '<span class="mut">Next</span>';
      else { var won = m.r[2] === (home ? 'h' : 'a'), tie = !m.r[2]; res = '<span class="' + (tie ? 'tie' : won ? 'sw' : 'sl') + '">' + wl(home ? m.r[0] : m.r[1], home ? m.r[1] : m.r[0]) + '</span>'; }
      var info = oppInfo(opp);
      return '<div class="frow" data-href="' + esc(mUrl(D.year, D.season, mid)) + '"><span class="mut dt">' + fdate(m) + '</span>' + res + '<span class="lab">vs</span>' +
        '<span class="topp">' + tlink(D, opp, home ? m.an : m.hn, { both: true }) + (info ? ' <span class="lab">' + info + '</span>' : '') + '</span><span></span></div>';
    }
    var rows = played.slice(-2).map(function (p) { return p.C ? prow(p) : row(p.mid, false); }).join('') + (next[0] ? row(next[0], true) : '');
    // a past year's card names its year in the league line: "Women · Spring 2024 18+" (Shirin, 2026-12-07)
    function lgLine() {
      var yr = +D.year !== thisYear ? ' ' + D.year : '';
      return L.div === 'X' && L.tag === '18+' ? DIVN.X + (yr ? ' · ' + cap(L.season) + yr : '') : DIVN[L.div] + ' · ' + cap(L.season) + yr + ' ' + L.tag;
    }
    var url = u('team.html', { st: tst, y: f.y, s: f.s, t: f.t });
    var REGT = L.status === 'registration', nro = (t.ro || []).length;
    if (REGT) rows = '<div class="freg">' + (nro ? '<span><span class="tnum">' + nro + '</span> <span class="lab">' + (nro === 1 ? 'player' : 'players') + '</span></span>' +
      (t.ta != null ? '<span><span class="lab">Team avg</span> <span class="tnum">' + f2(t.ta) + '</span></span>' : '') +
      (t.sk != null ? '<span><span class="lab">Sharks</span> <span class="tnum">' + f2(t.sk) + '</span></span>' : '') : '<span class="lab">No players yet</span>') + '</div>';
    return '<div class="card fc"' + cardLink(url) + '>' + TM.starButton(f, 20) +
      // a team still forming says so, with its roster stats instead of a record and place (Shirin, 2026-12-11)
      '<div class="fh"><a class="nm" href="' + esc(url) + '">' + esc(t.n) + '</a>' + (REGT ? ' <span class="st-pill st-registration">Registration</span>' : rec ? '<span class="lab tnum"> ' + wl(rec[1], rec[2]) + ' · ' + (far || ord(place)) + '</span>' : '') + '</div>' +
      '<div class="tsub">' + triChips(L.level, L.div, u('league.html', { st: tst, y: f.y, s: f.s, l: t.lid })) + '<span class="mut">' + esc((folStName(f.st) ? folStName(f.st) + ' · ' : '') + lgLine()) + '</span></div>' +
      (REGT ? rows : '<div class="ms tms">' + rows + '</div>') + '</div>';
  }
  // a player's lines in the given years' loaded seasons (newest year first), and the person record from the
  // newest year that has them
  function playerRows(f, years, st) {
    var rows = [], P = null; st = st || ST;
    years.forEach(function (y) {
      if (rows.length >= 2) return;  // enough from the newer years
      SEAS.forEach(function (s) {
        var D = cache[st + '/' + y + '-' + s]; if (!D) return;
        var me = pidx(D, f.pid);
        if (me == null && f.page) {  // a follow saved before the player's id changed (alias -> TennisLink id): find them by page
          if (!D._pgx) { D._pgx = {}; D.P.forEach(function (p, i) { if (p[2]) D._pgx[p[2]] = i; }); }
          me = D._pgx[f.page];
        }
        if (me == null) return;
        if (!P) P = person(D, me);
        Object.keys(D.matches).forEach(function (mid) {
          var m = D.matches[mid];
          m.lines.forEach(function (ln) {
            var side = ln.h.indexOf(me) >= 0 ? 'h' : ln.a.indexOf(me) >= 0 ? 'a' : null;
            if (!side || !ln.w) return;
            rows.push({ D: D, m: m, mid: mid, ln: ln, side: side, me: me });
          });
        });
      });
    });
    return { rows: rows, P: P };
  }
  function playerCard(f, years, st, people) {
    st = st || ST;
    var got = playerRows(f, years, st), rows = got.rows, P = got.P;
    // links on another state's card open that state's league and match pages
    var lUrl = function (y, s, l) { return u('league.html', { st: st, y: y, s: s, l: l }); };
    var mUrl = function (y, s, m) { return u('match.html', { st: st, y: y, s: s, m: m }); };
    if (!P || P.sq == null) {  // not in a loaded season, or no shIQ there: the people list has their current NTRP and shIQ
      var pp = (people || cache._people || []).find(function (x) { return x[1] === f.page; });
      if (pp && !P) P = { n: pp[0], usta: pp[2] || '', sq: pp[5] == null ? null : pp[5], g: pp[4] || '' };
      else if (pp && pp[5] != null) P = Object.assign({}, P, { sq: pp[5] });
    }
    rows.sort(function (a, b) { return dk(b.m.d) - dk(a.m.d); });
    var p = P || { n: f.n, usta: '', sq: null };
    var ppx = (people || cache._people || []).find(function (x) { return x[1] === f.page; });
    // the same ratings as Matchups (Shirin, 2026-12-24); someone not on the people list has just the one number
    var rv = TM.ratingVals(ppx || [p.n, '', '', '', p.g, p.sq], 0.02), DOT = '<span class="lab"> · </span>';
    // Follow card (Shirin, 2026-12-03, "side by side"): header = name, USTA now · shIQ; each row = date with the
    // player's shIQ change for that line, set scores, partner then vs then opponents (each with the USTA rating in
    // effect that season and the shIQ going into the match), and the level + line chips side by side
    function rate(D, ref, div, q, ln) {
      var o = person(D, ref), u = o.usta || '', ink = ratingInk(u, ownDiv(o, div)), sq = q && q[ref] ? q[ref][0] : null;
      // the full name whenever it fits; only a name whose row would overflow shortens to initial + last (fitNames)
      var fp = person(D, ref), fnm = '<span class="nf">' + esc(fp.n) + '</span><span class="ni" hidden>' + esc(initials(fp.n)) + '</span>';
      return '<span class="fn">' + (fp.page ? '<a href="' + esc(ROOT + fp.page) + '" class="nw">' + fnm + '</a>' : '<span class="nw">' + fnm + '</span>') + dqMark(ln, ref) + (u || sq != null ? ' <span class="fr">' + (u ? '<span' + (ink ? ' style="color:' + ink + '"' : '') + '>' + esc(u) + '</span>' : '') +
        (sq != null ? '<span class="lab">' + (u ? ' · ' : '') + f2(sq) + '</span>' : '') + '</span>' : '') + '</span>';
    }
    // Tri-Level shows its range ("3.5–4.5": the range says Tri, no word needed, Shirin 2026-12-03); a combo flight (7.0/8.0) keeps its combined label
    function fcLevel(lvl, div, href) { return String(lvl).split('/').length === 2 ? lvChip(lvl, div, href) : triChips(lvl, div, href); }
    var ms = rows.slice(0, 2).map(function (r) {
      var ln = r.ln, mine = ln[r.side], opp = ln[r.side === 'h' ? 'a' : 'h'], won = offW(ln) === r.side, flat = ln.rt || flipped(ln);
      var sets = String(ln.s || '').split(/\s+/).filter(Boolean).map(function (x) {
        var q = x.split('-'); if (q.length !== 2) return x;
        var wf = ln.w === 'a' ? [q[1], q[0]] : q, mineFirst = r.side === 'h' ? wf : [wf[1], wf[0]];
        var wonSet = +mineFirst[0] > +mineFirst[1];
        return '<span class="' + (!opp.length ? 'set dset' : flat ? (won ? 'sw' : 'sl') : won && wonSet ? 'sw' : !won && !wonSet ? 'sl' : '') + '">' + mineFirst[0] + '-' + mineFirst[1] + '</span>';
      }).join('<br>');
      // playoff matches carry the championship (x), not team ids: its league gives the level (Shirin, 2026-12-03: Seda's
      // Sectionals rows had no level chip); a championship from another season's file falls back to its id (winter-40-m-3.0-nationals)
      var T = r.D.teams[r.m.h] || r.D.teams[r.m.a] || {}, C = (r.D.champs || {})[r.m.x] || {};
      var lid = T.lid || C.lid, L = r.D.leagues[lid] || {}, div = L.div, lvl = L.level;
      var lhref = L.level ? lUrl(r.D.year, r.D.season, lid) : null;
      if (!lvl && r.m.x) { var mx = /-([mwx])-(\d\.\d(?:-\d\.\d)*)(?:-|$)/.exec(r.m.x); if (mx) { div = mx[1].toUpperCase(); lvl = mx[2].replace(/-/g, '/'); } }
      var qq = ln.q || {}, mq = qq[r.me], dl = '';
      if (mq && mq[1] != null && mq[0] != null) {  // mixed lines carry mxQ, which mixed does move (Shirin, 2026-12-10)
        var d = Math.round((mq[1] - mq[0]) * 1000) / 1000;
        // a zero change shows ±0, same as the player page (Shirin, 2026-12-08); only mixed / unrated rows stay blank
        dl = !d ? '<span class="fd z">±0</span>' : '<span class="fd ' + (d > 0 ? 'up' : 'dn') + '">' + '<i>' + (d > 0 ? '\u25B2' : '\u25BC') + '</i>' + String(Math.abs(d).toFixed(3)).replace(/^0/, '') + '</span>';
      }
      var partner = mine.filter(function (x) { return x !== r.me; });
      // a playoff match: lavender row like the player page's match table; level + line chips side by side with the
      // stage under them (Shirin, 2026-12-10: "8.0 D3 / Sectionals")
      var stg = /-(districts|sectionals|nationals)$/.exec(String(r.m.x || ''));
      stg = stg ? stg[1].charAt(0).toUpperCase() + stg[1].slice(1) : '';
      return '<div class="frow' + (stg ? ' post' : '') + '" data-href="' + esc(mUrl(r.D.year, r.D.season, r.mid)) + '"><span class="fdt"><span class="mut dt">' + md(r.m.d) + '</span>' + dl + '</span><span class="fsets">' + sets + ovr(ln) + '</span><span class="who">' +
        partner.map(function (x) { return rate(r.D, x, div, qq, ln); }).join('') + (ln.rt && !won ? '<em class="dfm">' + esc(sideName(r.D, r.m, r.side, true)) + ' retired</em>' : '') +
        '<span class="lab fvs">vs</span>' + (opp.length ? opp.map(function (x) { return rate(r.D, x, div, qq, ln); }).join('') : '<em class="dfm">default</em>') + (ln.rt && won ? '<em class="dfm">' + esc(sideName(r.D, r.m, r.side === 'h' ? 'a' : 'h', true)) + ' retired</em>' : '') + '</span>' +
        (stg ? '<span class="fch fpo"><span class="fpr">' + (lvl ? fcLevel(lvl, div, lhref) : '') + (ln.l ? lnChip(ln.l) : '') + '</span><span class="fstg">' + stg + '</span></span></div>'
          : '<span class="fch' + (String(lvl).split('/').length > 2 ? ' rng' : '') + '">' + (lvl ? fcLevel(lvl, div, lhref) : '') + lnChip(ln.l) + '</span></div>');
    }).join('');
    var now = p.now || p.usta || '', r0 = rows[0], T0 = r0 ? (r0.D.teams[r0.m.h] || r0.D.teams[r0.m.a] || {}) : {};
    var hdiv = ((r0 && r0.D.leagues[T0.lid]) || {}).div;
    // the page path from this season's data wins: a follow saved before pages moved folders keeps working
    var home = ROOT + ((P && P.page) || f.page);
    return '<div class="card fc"' + cardLink(home) + '>' + TM.starButton(f, 20) + '<div class="fh"><a class="nm" href="' + esc(home) + '">' + esc(p.n) + '</a>' +
      (now || rv.length ? ' <span class="fhr">' + (now ? ['<span style="color:' + (ratingInk(now, ownDiv(p, hdiv)) || 'inherit') + '">' + esc(now) + '</span>'] : []).concat(rv).join(DOT) + '</span>' : '') +
      (TM.bumpSeason() && p.bump && p.bump[0] !== 'hold' ? ' ' + bumpHtml(p) : '') + (folStName(st) ? ' <span class="fst">' + esc(folStName(st)) + '</span>' : '') + '</div>' +  // in season: the forecast arrow beside the ratings
      '<div class="ms">' + ms + '</div></div>';
  }

  // =====================================================================
  // Leagues page
  // =====================================================================
  function renderLeagues(IX) {
    var y = Q.get('y') || '', f = filtersFromQuery();
    main().innerHTML = '<section class="sec col"><h1 class="t">Leagues</h1></section>' +
      '<section class="sec last"><div class="card">' + leagueFilters(IX, y, f, 'leagues.html') + seasonsBlock(IX, y, { filter: f }) + '</div></section>';
  }

  // Sorting by a new column keeps the previous one as the tiebreaker (Shirin, 2026-12-09): x/y from the
  // new column, then the old column's own values; blanks last either way
  function sortCmp(x, y, desc) {
    if (x == null && y == null) return 0;
    if (x == null) return 1; if (y == null) return -1;
    var c = x < y ? -1 : x > y ? 1 : 0;
    return desc ? -c : c;
  }
  function sortTie(fn2, desc2, a, b) { return fn2 ? sortCmp(fn2(a), fn2(b), desc2) : 0; }

  // =====================================================================
  // Search (header + home hero)
  // =====================================================================
  // player-page folders of the section the site covers (the Intermountain pill)
  var SECTION_FOLDERS = secOf(ST) === 'Northern California' ? ['norcal'] : secOf(ST) === 'Mid-Atlantic' ? ['dc', 'md', 'va', 'midatlantic'] : ['nv', 'ut', 'id', 'co', 'mt', 'wy'];
  function wireSearch(box, IX) {
    if (!box) return;
    var inp = box.querySelector('input'), sug = box.querySelector('.tm-sugg'), sel = -1;
    if (!inp || !sug) return;
    var ready = null;
    function prep() { return ready || (ready = Promise.all([IX ? Promise.resolve(IX) : load(ST + '/index'), load(ST + '/people')]).then(function (r) { return { ix: r[0], people: cache._people || [] }; })); }
    inp.addEventListener('focus', prep);
    inp.addEventListener('input', function () {
      var q = inp.value.trim().toLowerCase();
      if (q.length < 2) { sug.hidden = true; return; }
      prep().then(function (d) {
        var out = [], words = q.split(/\s+/);
        function hit(s) { s = String(s || '').toLowerCase(); return words.every(function (w) { return s.indexOf(w) >= 0; }); }
        // Rank people before keeping 8 (Shirin, 2026-12-03): name match first (whole name, then name
        // start, then every word starting a name word, then anywhere), then players from the state being
        // viewed, then the rest of its section (Intermountain), then everyone else; then current NTRP high
        // to low (none last); then A-Z.
        var here = 'players/' + String(ST).split('/').pop() + '/';
        var ranked = [];
        (d.people || []).forEach(function (p) {
          var n = String(p[0] || '').toLowerCase();
          if (!hit(n)) return;
          var parts = n.split(/[\s\-]+/);
          var r = n === q ? 0 : n.indexOf(q) === 0 ? 1
            : words.every(function (w) { return parts.some(function (x) { return x.indexOf(w) === 0; }); }) ? 2 : 3;
          var pg = String(p[1] || ''), fo = pg.split('/')[1] || '', lv = parseFloat(p[2]);
          ranked.push([r, pg.indexOf(here) === 0 ? 0 : SECTION_FOLDERS.indexOf(fo) >= 0 ? 1 : 2, n, p, isNaN(lv) ? -1 : lv]);
        });
        ranked.sort(function (a, b) { return a[0] - b[0] || a[1] - b[1] || b[4] - a[4] || (a[2] < b[2] ? -1 : a[2] > b[2] ? 1 : 0); });
        // each player: name, current NTRP in their gender's ink, registered city + state on the right (Shirin, 2026-12-03)
        ranked.slice(0, 8).forEach(function (x) {
          var p = x[3], ink = ratingInk(p[2], p[4] === 'M' ? 'M' : 'W');
          out.push('<a class="sp" href="' + esc(ROOT + p[1]) + '"><span class="spn"><span class="spt">' + esc(p[0]) + '</span>' +
            (p[2] ? '<span class="spr"' + (ink ? ' style="color:' + ink + '"' : '') + '>' + esc(p[2]) + '</span>' : '') + '</span>' +
            (p[3] ? '<span class="k">' + esc(p[3]) + '</span>' : '') + '</a>');
        });
        var seen = {};
        ((d.ix && d.ix.teams) || []).slice().sort(function (a, b) { return b[1] - a[1]; }).forEach(function (t) {
          if (out.length >= 14 || !hit(t[0] + ' ' + (t[7] || ''))) return;
          var key = t[0] + t[1] + t[2] + t[5] + t[6]; if (seen[key]) return; seen[key] = 1;
          out.push('<a href="' + esc(teamUrl(t[1], t[2], t[3])) + '"><span>' + esc(t[0]) + (t[7] ? ' <span class="cap">' + esc(t[7]) + '</span>' : '') + '</span><span class="k">' + esc(t[1] + ' ' + cap(t[2]) + ' · ' + DIVN[t[4]] + ' ' + t[5] + (t[6] !== '18+' ? ' ' + t[6] : '')) + '</span></a>');
        });
        sug.innerHTML = out.join('') || '<span class="mut" style="padding:6px 10px;display:block">No matches</span>';
        if (TM.trackSearch) TM.trackSearch(q, out.length);
        sug.hidden = false; sel = -1;
      });
    });
    inp.addEventListener('keydown', function (e) {
      var as = sug.querySelectorAll('a'); if (!as.length) return;
      if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); sel = (sel + (e.key === 'ArrowDown' ? 1 : -1) + as.length) % as.length; as.forEach(function (a, i) { a.classList.toggle('sel', i === sel); }); }
      if (e.key === 'Enter') { e.preventDefault(); location.href = (as[Math.max(0, sel)]).href; }
      if (e.key === 'Escape') sug.hidden = true;
    });
    document.addEventListener('click', function (e) { if (!box.contains(e.target)) sug.hidden = true; });
  }
  TM.wireSearch = wireSearch;

  // =====================================================================
  // pinned filter row + table titles (Shirin, 2026-12-01)
  // The filter row (.pinrow) pins under the top bar, and a table's titles (table.pinhead)
  // pin under it. Plain CSS sticky; offsets are measured only on load and resize. A table
  // wider than its box keeps its sideways scroll, and its titles follow the page in JS.
  // =====================================================================
  // match rows in a window too narrow for them (between phone and full desktop): Partner and Opponents share the squeeze
  // and a rating drops under its name, instead of Opponents running off the card (Shirin, 2026-12-28)
  function fitRows() {
    var ts = [].slice.call(document.querySelectorAll('table.pm:not(.pin-copy)')).filter(function (t) { return t.offsetParent; });
    ts.forEach(function (t) { t.classList.remove('tight'); });
    if (window.matchMedia('(max-width: 760px)').matches) return;  // phones have their own fixed columns
    var over = ts.filter(function (t) { return t.offsetWidth > t.parentNode.clientWidth + 1; });
    over.forEach(function (t) { t.classList.add('tight'); });
  }
  // a match row is two bands: the players and the score, then the team names and the chance. When a team name wraps, --tx
  // tells the row how much taller its bottom band is, so the last set stays level with the last player (Shirin, 2026-12-30).
  // That lineup gives way when it would cost a line: a side whose names can drop into the empty line above its own team
  // does, and a score standing above everyone else comes down toward the chance (Shirin, 2026-12-30)
  TM.teamLines = function () {
    var LINE = 15.6, rows = [].slice.call(document.querySelectorAll('table.pm:not(.pin-copy) tbody tr')).filter(function (tr) { return tr.offsetParent; });
    rows.forEach(function (tr) { [tr].concat([].slice.call(tr.cells)).forEach(function (x) { x.style.removeProperty('--tx'); }); });
    rows.map(function (tr) {
      var cells = [].slice.call(tr.cells), sc = tr.querySelector('.c-sc');
      // how tall the row would be for this cell alone
      function need(td, el) { return td.offsetHeight - (el.getBoundingClientRect().top - td.getBoundingClientRect().top - parseFloat(getComputedStyle(td).paddingTop)); }
      var sides = cells.map(function (td) {
        var w = td.querySelector('.cw'), m = w && w.querySelector(':scope > .tm'); if (!m) return null;
        var t = m.getBoundingClientRect().height;
        return { td: td, tm: t, names: w.getBoundingClientRect().height - t, need: need(td, w) };
      }).filter(Boolean);
      var most = function (k) { return Math.max.apply(null, [0].concat(sides.map(function (s) { return s[k]; }))); };
      var tx = most('tm') - 17.6; if (!(tx > 1)) return null;
      var top = sc && [].filter.call(sc.children, function (c) { return c.offsetHeight; })[0], score = top ? need(sc, top) : 0;
      var level = Math.max.apply(null, sides.map(function (s) { return s.need + most('tm') - s.tm; })), least = Math.max(most('need'), score);
      var pack = level - least > 10, tall = pack ? least : Math.max(level, least), sx = tx;
      if (pack) sx = Math.max(0, sides.reduce(function (a, b) { return b.names > a.names ? b : a; }).tm - 17.6);
      while (sx > 0 && score + sx > tall + 6) sx = Math.max(0, sx - LINE);
      return { tr: tr, tx: tx, pack: pack, sides: sides, sc: sc, sx: sx };
    }).forEach(function (r) {
      if (!r) return;
      r.tr.style.setProperty('--tx', r.tx.toFixed(1) + 'px');
      if (r.pack) r.sides.forEach(function (s) { s.td.style.setProperty('--tx', '0px'); });
      if (r.sc && r.sx !== r.tx) r.sc.style.setProperty('--tx', r.sx.toFixed(1) + 'px');
    });
  };
  // phones: each partner/opponent shows their full name when it fits on its line with the rating and change, else
  // initial + last name; decided per name, from the column widths the short names give (Shirin, 2026-12-04)
  (function () {
    var cv = document.createElement('canvas').getContext('2d'), phone = window.matchMedia('(max-width: 760px)');
    function fontOf(el) { var c = getComputedStyle(el); return [c.fontStyle, c.fontWeight, c.fontSize, c.fontFamily].join(' '); }
    function names() {
      var pns = [].slice.call(document.querySelectorAll('table.pm .pn'));
      if (!phone.matches) { pns.forEach(function (p) { p.classList.remove('full'); }); return; }
      var todo = [], tdw = new Map(), fonts = new Map();
      pns.forEach(function (p) {
        var fn = p.querySelector('.fn'), sn = p.querySelector('.sn');
        if (!fn || !sn || !p.offsetParent) return;
        var td = p.closest('td'), avail = tdw.get(td);
        if (avail == null) { var cs = getComputedStyle(td); avail = td.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight); tdw.set(td, avail); }
        var host = p.classList.contains('full') ? fn : sn, font = fonts.get(host.className + p.parentNode.className);
        if (!font) { font = fontOf(host); fonts.set(host.className + p.parentNode.className, font); }
        cv.font = font;
        var full = cv.measureText(fn.textContent).width, sp = cv.measureText(' ').width;
        var wd = function (x) { return x ? sp + x.getBoundingClientRect().width : 0; }, dq = wd(p.querySelector('.dqt')), ex = wd(p.querySelector('.rp')) + dq;
        // when even the short name can't share a line with the ratings they drop under it, which leaves the line free
        // for the full name (Shirin, 2026-12-24)
        var under = !p.querySelector('.dqt') && cv.measureText(sn.textContent).width + ex > avail - 4;
        // a short name that alone is still wider than its column (S. LaGrange-Miranda) may break after its hyphen,
        // so it never runs into the score (2026-12-10)
        todo.push([p, full + (under ? 0 : ex) <= avail - 4, cv.measureText(sn.textContent).width > avail - 1, full + dq > avail - 4]);
      });
      todo.forEach(function (t) {
        t[0].classList.toggle('full', t[1]);
        t[0].classList.toggle('wr', !t[1] && t[2]);
        if (t[2]) { var sn = t[0].querySelector('.sn'); sn.textContent = sn.textContent.replace(/^(\S+) /, '$1\u00A0'); }
      });
      return todo.filter(function (t) { return !t[1] && t[0].querySelector('.fn').textContent !== t[0].querySelector('.sn').textContent.replace(/\u00A0/g, ' '); });
    }
    // a short name grows to the full name when the row is already tall enough that this side has the lines to spare: the
    // rating drops under it, and in singles a name wider than its column takes two lines (Shirin, 2026-12-30)
    function spare(todo) {
      var room = new Map(), h = function (p) { return p.getBoundingClientRect().height; };
      todo = todo.map(function (t) {
        var w = t[0].closest('.cw'), td = w && w.parentNode; if (!w) return null;
        if (!room.has(w)) room.set(w, w.getBoundingClientRect().top - td.getBoundingClientRect().top - parseFloat(getComputedStyle(td).paddingTop) + 1);
        return { p: t[0], w: w, two: t[3], one: td.querySelectorAll('.pn').length < 2, wr: t[0].classList.contains('wr'), was: h(t[0]), line: parseFloat(getComputedStyle(t[0]).lineHeight) };
      }).filter(function (x) { return x && room.get(x.w) >= x.line && (x.one || !x.two); });
      // try them all, measure once, then put back the ones that don't fit
      todo.forEach(function (x) {
        x.p.classList.add('full'); x.p.classList.toggle('wr', x.two);
        if (x.two) { var fn = x.p.querySelector('.fn'); fn.textContent = fn.textContent.replace(/-/g, '\u2011'); }  // Lara / Norman-Stowers, not Lara Norman- / Stowers
      });
      todo.forEach(function (x) { x.more = h(x.p) - x.was; x.over = x.p.scrollWidth > x.p.clientWidth + 1; });
      todo.forEach(function (x) {
        if (!x.over && x.more <= room.get(x.w)) { room.set(x.w, room.get(x.w) - x.more); return; }
        x.p.classList.remove('full'); x.p.classList.toggle('wr', x.wr);
      });
    }
    TM.rowNames = function () {
      var short = names();
      TM.teamLines();
      if (short) spare(short);
    };
  })();
  var rowsT = 0;
  window.addEventListener('resize', function () { if (!rowsT) rowsT = requestAnimationFrame(function () { rowsT = 0; fitRows(); }); });
  var pinIO = [];
  function fitPins() {
    fitRows();
    var bar = document.querySelector('.tm-hdr'), barH = bar ? bar.offsetHeight : 0;
    var row = document.querySelector('.pinrow'), stack = barH;
    var tables = document.querySelectorAll('table.pinhead:not(.pin-copy)');  // never the pinned copy itself
    if (!tables.length) return;
    pinIO.forEach(function (o) { o.disconnect(); }); pinIO = [];
    if (row) {
      row.classList.add('pinned'); row.style.top = barH + 'px';
      var th0 = tables[0].tHead ? tables[0].tHead.offsetHeight : 0;
      // phones: the pinned stack stays within about a quarter of the screen
      if (barH + row.offsetHeight + th0 > window.innerHeight * 0.25 && window.innerWidth < 761) { row.classList.remove('pinned'); row.style.top = ''; }  // an unpinned row must not keep the offset: it pushed the filters down over the table
      else stack = barH + row.offsetHeight;
    }
    tables.forEach(function (t) {
      var w = t.parentNode;
      w.classList.remove('pin-ok');
      var fits = t.offsetWidth <= w.clientWidth + 1;
      w.classList.toggle('pin-ok', fits);
      t.classList.toggle('pin-js', !fits);
      t.style.setProperty('--pin-top', stack + 'px');
      t._pinTop = stack;
      // first and last visible titles of the bottom title row stretch over the card's side padding
      var hr = t.tHead && t.tHead.rows[t.tHead.rows.length - 1];
      if (hr) {
        var vis = Array.prototype.filter.call(hr.cells, function (c) { c.classList.remove('pin-f', 'pin-l'); return getComputedStyle(c).display !== 'none'; });
        if (vis.length) { vis[0].classList.add('pin-f'); vis[vis.length - 1].classList.add('pin-l'); }
      }
      if (!fits) return;
      t.tHead.querySelectorAll('th').forEach(function (c) { c.style.transform = ''; });
      var s = w.previousElementSibling;
      if (!s || !s.classList.contains('pin-s')) { s = document.createElement('div'); s.className = 'pin-s'; w.parentNode.insertBefore(s, w); }
      if (!('IntersectionObserver' in window)) return;
      var io = new IntersectionObserver(function (es) {
        es.forEach(function () { pinJS(); });
      }, { rootMargin: (-stack) + 'px 0px 0px 0px', threshold: 0 });
      io.observe(s); pinIO.push(io);
    });
    pinJS();
  }
  // fallback for tables that scroll sideways: CSS sticky can't follow the page from inside
  // a scroll box, so the titles slide down as the page scrolls
  // Safari doesn't paint a moved table cell's background, so rows showed through the titles. Instead of
  // moving the cells, a copy of the title row is laid over the page while the table is under the bar
  // (Shirin, 2026-12-02). It follows the box's sideways scroll and hands clicks to the real titles.
  function pinClone(t) {
    var w = t.parentNode, card = w.closest('.card') || w, th = t.tHead;
    var c = t._clone;
    if (!c) {
      c = t._clone = document.createElement('div'); c.className = 'pin-clone'; c.hidden = true;
      c.innerHTML = '<div class="pin-in"></div>';
      document.body.appendChild(c);
      c.addEventListener('click', function (e) {
        var cell = e.target.closest('th'); if (!cell) return;
        var ri = cell.parentNode.rowIndex, ci = cell.cellIndex, real = th.rows[ri] && th.rows[ri].cells[ci];
        if (real) { (real.querySelector('button, a') || real).click(); setTimeout(function () { t._cloneKey = ''; pinJS(); }, 0); }
      });
      w.addEventListener('scroll', function () { pinJS(); }, { passive: true });
    }
    var key = t.className.replace(/\bstuck\b/g, '') + '|' + t.offsetWidth + '|' + th.innerHTML.length;
    if (t._cloneKey !== key) {  // columns, width or titles changed: copy again
      t._cloneKey = key;
      var tb = document.createElement('table');
      // same id and classes as the real table, so its id-scoped styles (weights, bands, the line under the titles) apply (Shirin, 2026-12-02)
      if (t.id) tb.id = t.id;
      tb.className = t.className + ' stuck pin-copy';
      tb.style.width = t.offsetWidth + 'px';
      tb.appendChild(th.cloneNode(true));
      // each column copies its real width from the bottom title row; spanning cells above follow (a fixed layout
      // would size columns from the spanning top row and split them evenly)
      var src = th.querySelectorAll('th'), dst = tb.querySelectorAll('th');
      for (var i = 0; i < src.length; i++) {
        dst[i].style.transform = '';
        if (src[i].colSpan > 1) continue;
        var cw = src[i].getBoundingClientRect().width + 'px';
        dst[i].style.boxSizing = 'border-box'; dst[i].style.width = cw; dst[i].style.minWidth = cw; dst[i].style.maxWidth = cw;
      }
      var inr = c.firstChild; inr.innerHTML = ''; inr.appendChild(tb);
    }
    return c;
  }
  function pinJS() {
    document.querySelectorAll('table.pinhead:not(.pin-js):not(.pin-copy)').forEach(function (t) {  // CSS sticky: mark stuck on every scroll
      if (t._pinTop == null || !t.tHead) return;
      var r = t.getBoundingClientRect();
      t.classList.toggle('stuck', r.top < t._pinTop - 0.5 && r.bottom - t.tHead.offsetHeight * 2 > t._pinTop);
    });
    document.querySelectorAll('table.pinhead.pin-js:not(.pin-copy)').forEach(function (t) {
      var th = t.tHead; if (!th) return;
      var r = t.getBoundingClientRect(), h = th.offsetHeight;
      var on = t._pinTop - r.top > 0 && r.height - h * 2 > t._pinTop - r.top;
      t.classList.toggle('stuck', on);
      th.querySelectorAll('th').forEach(function (c) { c.style.transform = ''; });
      if (!on) { if (t._clone) t._clone.hidden = true; return; }
      var c = pinClone(t), w = t.parentNode, card = w.closest('.card') || w;
      var cr = card.getBoundingClientRect(), wr = w.getBoundingClientRect();
      c.hidden = false;
      c.style.top = t._pinTop + 'px'; c.style.left = cr.left + 'px'; c.style.width = cr.width + 'px';
      c.firstChild.style.marginLeft = (wr.left - cr.left) + 'px'; c.firstChild.style.width = wr.width + 'px';
      c.firstChild.firstChild.style.transform = 'translateX(' + (-w.scrollLeft) + 'px)';
      // a frozen (position: sticky) Name column stays put in the copy too: undo the sideways slide for it
      var sl = w.scrollLeft;
      c.classList.toggle('xs', sl > 0);
      c.querySelectorAll('thead tr.ch th.c-n').forEach(function (x) {
        var td = t.querySelector('tbody td.c-n'), fr = !!td && getComputedStyle(td).position === 'sticky';  // body names frozen (phones)
        var put = function (k, v) { if (fr && v) x.style.setProperty(k, v, 'important'); else x.style.removeProperty(k); };
        put('transform', sl ? 'translateX(' + sl + 'px)' : '');
        put('position', 'relative'); put('z-index', '6'); put('background', '#FEFCF7');
        put('box-shadow', '0 -20px 0 #FEFCF7, 0 -41px 0 #FEFCF7' + (sl ? ', 1px 0 0 #E4DFD2' : ''));
      });
    });
  }
  window.addEventListener('scroll', pinJS, { passive: true });
  window.addEventListener('resize', function () { clearTimeout(fitPins._t); fitPins._t = setTimeout(fitPins, 80); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { fitPins(); });
  TM.fitPins = fitPins;

  // =====================================================================
  // boot
  // =====================================================================
  // the Section pill names the current area's section, and the State menu lists only that section's areas
  function secPill(st) {
    var k = secOf(st);
    // pages built with a short State list (player pages) get every area with data from TM_STATES
    document.querySelectorAll('[data-statename] .menu').forEach(function (m) {
      if (!window.TM_STATES) return;
      var have = {};
      m.querySelectorAll('a[href*="st="]').forEach(function (a) { var x = /[?&]st=([a-z]{2})/i.exec(a.getAttribute('href')); if (x) have[x[1].toUpperCase()] = 1; });
      TM_STATES.forEach(function (s) {
        if (have[s[0]]) return;
        var a = document.createElement('a'); a.href = HOME + '?st=' + s[0].toLowerCase();
        a.innerHTML = '<span>' + esc(s[1]) + '</span>'; m.appendChild(a);
      });
    });
    document.querySelectorAll('.tm-gold .gpill:not([data-statename])').forEach(function (el) { el.firstChild.textContent = (SEC_SHORT[k] || k) + ' '; });
    document.querySelectorAll('[data-statename] .menu a[href*="st="]').forEach(function (a) {
      var m = /[?&]st=([a-z]{2})/i.exec(a.getAttribute('href'));
      a.hidden = !!m && secOf(m[1]) !== k;
    });
    if (hasAreas(st)) document.querySelectorAll('[data-statename]').forEach(function (el) { el.firstChild.textContent = stName(st) + ' '; });
  }
  // NorCal with an area picked: the index counts only that area's teams (plus section-wide flights) and names
  // the area's winner; leagues with none there drop out
  function areaIX(IX) {
    var a = IX && hasAreas(IX.state) ? areaCur(IX.state) : '';
    if (!a || IX._area === a) return IX;
    IX._area = a;
    Object.keys(IX.years || {}).forEach(function (y) {
      Object.keys(IX.years[y]).forEach(function (s) {
        var lg = IX.years[y][s];
        Object.keys(lg).forEach(function (k) {
          var x = lg[k], ar = x.ar;
          if (!ar) return;
          var mine = ar[a], all = ar[''];
          if (!mine && !all) { delete lg[k]; return; }
          x.n = (mine ? mine[0] : 0) + (all ? all[0] : 0);
          if (mine) { x.win = mine[1]; x.status = mine[2]; }
          else { x.win = null; x.status = all[2]; }
        });
        if (!Object.keys(lg).length) delete IX.years[y][s];
      });
    });
    return IX;
  }
  // ...and a season's league pages show only the area's flights and Districts (section-wide flights stay)
  function areaD(D) {
    var a = D && hasAreas(D.state) ? areaCur(D.state) : '';
    if (!a || D._area === a) return D;
    D._area = a;
    Object.keys(D.leagues || {}).forEach(function (k) {
      var L = D.leagues[k];
      if (!L.flights.some(function (f) { return f.ar; })) return;
      var keep = L.flights.filter(function (f) { return !f.ar || f.ar === a; });
      if (keep.length) L.flights = keep;
      var ch = L.champs || {};
      if (ch.areas) {  // NorCal's Districts, Mid-Atlantic's Playoffs: one per area
        var stg = ((D.champs[ch.areas[0]] || {}).stage) || 'Districts';
        ch.areas = ch.areas.filter(function (c) { var C = D.champs[c] || {}; return (C.ac || String(C.area || '').split(/\s*-\s*/)[0]) === a; });
        if (ch.areas.length) ch[stg] = ch.areas[0]; else { delete ch.areas; delete ch[stg]; }
      }
    });
    return D;
  }
  function boot() {
    // only an explicit pick in the State pill changes the saved state; visiting another state's page
    // (e.g. a Sectionals opponent) shows that state there but Home keeps the saved pick (Shirin, 2026-12-02)
    document.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('[data-statename] .menu a[href*="st="]');
      if (!a) return;
      var m = /[?&]st=([a-z]{2})/i.exec(a.getAttribute('href'));
      try { if (m) localStorage.setItem('tmState', m[1].toLowerCase()); } catch (err) {}
    }, true);
    secPill(ST);
    if (document.body.getAttribute('data-page') === 'player') {
      // Compare: opens Matchups with this player on the left (Shirin, 2026-12-14), beside the city line above the name,
      // laid out like team pages (her pick P3, 2026-12-23)
      (function () {
        var sub = document.querySelector('.phd .who .sub'), i = location.pathname.indexOf('/players/');
        if (!sub || i < 0 || sub.querySelector('.cmp-w')) return;
        var me = location.pathname.slice(i + 1);
        sub.insertAdjacentHTML('beforeend', '<span class="cmp-w">' + cmpLink('matchups.html#a=' + me) + '</span>');
      })();
      var nm = mapStates()[ST.toUpperCase()];
      if (nm) document.querySelectorAll('[data-statename]').forEach(function (el) { el.firstChild.textContent = stName(ST, nm) + ' '; });
    }
    wireSearch(document.querySelector('.tm-hdr .tm-search'));
    // pages built before Schedule joined the nav (player pages are only rebuilt by a full build) get it here, before the
    // phone ball menu copies the nav (Shirin, 2026-12-09: Leagues Players Schedule FAQ)
    (function () {
      var nav = document.querySelector('.tm-hdr .tm-nav'), faq = nav && nav.querySelector('a[href$="faq.html"]');
      if (!faq || nav.querySelector('a[href*="schedule.html"]')) return;
      var a = document.createElement('a');
      a.href = faq.getAttribute('href').replace(/faq\.html$/, 'schedule.html');
      a.textContent = 'Schedule';
      nav.insertBefore(a, faq);
    })();
    // the Players tab opens the current state's directory
    document.querySelectorAll('.tm-nav a[href$="_directory.html"]').forEach(function (a) {
      a.setAttribute('href', a.getAttribute('href').replace(/[a-z]{2}_directory\.html$/, dirFile(ST)));
    });
    // Players is a menu: All players, Singles, Doubles (Shirin, 2026-12-07). Phones' ball menu lists the three.
    document.querySelectorAll('.tm-nav a[href$="_directory.html"]').forEach(function (a) {
      var base = a.getAttribute('href').replace(/[a-z]{2}_directory\.html$/, ''), pg = document.body.getAttribute('data-page');
      var here = a.classList.contains('on') || pg === 'explorer' || pg === 'matchups' || pg === 'predictor', xv = pg === 'explorer' ? (xpHash().v === 'db' ? 'db' : 'sg') : '';
      // Matchups compares two players (Shirin, 2026-12-14)
      var it = [['All', base + dirFile(ST), a.classList.contains('on')], ['Singles', base + 'explorer.html?st=' + ST + '#v=sg', xv === 'sg'], ['Doubles', base + 'explorer.html?st=' + ST + '#v=db', xv === 'db'], ['Matchups', base + 'matchups.html', pg === 'matchups' || pg === 'predictor']];
      var pm = document.createElement('span');
      pm.className = 'tm-pm' + (here ? ' on' : ''); pm.setAttribute('data-menu', '1'); pm.setAttribute('role', 'button'); pm.setAttribute('tabindex', '0'); pm.setAttribute('aria-haspopup', 'true');
      pm.innerHTML = 'Players ' + CHEV(here ? '#A84C1C' : '#3F5244') + '<span class="menu" hidden>' + it.map(function (x) { return '<a' + (x[2] ? ' class="on"' : '') + ' href="' + esc(x[1]) + '"><span>' + x[0] + '</span></a>'; }).join('') + '</span>';
      a.parentNode.replaceChild(pm, a);
    });
    (function () {  // phone: the Players filter box sits beside the title, as on a player's Matches (Shirin, 2026-12-02)
      var top = document.querySelector('.dir-top'), ctl = document.querySelector('.controls'), q = ctl && ctl.querySelector('.qwrap');
      if (!top || !q || !window.matchMedia) return;
      var mq = window.matchMedia('(max-width: 760px)'), inp = q.querySelector('input');
      function place() {
        if (mq.matches) { if (q.parentNode !== top) top.appendChild(q); }
        else if (q.parentNode !== ctl) ctl.insertBefore(q, ctl.querySelector('.colwrap'));
        if (inp) inp.placeholder = mq.matches ? 'Filter' : 'Filter players';
      }
      place(); if (mq.addEventListener) mq.addEventListener('change', place); else if (mq.addListener) mq.addListener(place);
    })();
    (function () {  // phone: magnifier opens the top bar search over the logo row (Shirin, 2026-12-02)
      var hdr = document.querySelector('.tm-hdr'), btn = hdr && hdr.querySelector('.tm-sbtn'), box = hdr && hdr.querySelector('.tm-search');
      if (!btn || !box) return;
      var inp = box.querySelector('input'), x = box.querySelector('.tm-sx');
      // the wordmark gives way when Section + State are too long for the logo row, so the magnifier never wraps under
      // the ball (Shirin, 2026-12-17: "NorCal" + "Northern California" on a 430px iPhone)
      var logo = hdr.querySelector('.tm-logo');
      function fitRow() {
        hdr.classList.remove('nowm');
        if (logo && btn.offsetParent && btn.getBoundingClientRect().top > logo.getBoundingClientRect().bottom - 4) hdr.classList.add('nowm');
      }
      fitRow(); setTimeout(fitRow, 0); window.addEventListener('resize', fitRow);
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitRow);
      function close() { hdr.classList.remove('sopen'); var sg = box.querySelector('.tm-sugg'); if (sg) sg.hidden = true; }
      btn.addEventListener('click', function (e) { e.stopPropagation(); hdr.classList.add('sopen'); inp.focus(); });
      if (x) x.addEventListener('click', function (e) { e.stopPropagation(); inp.value = ''; close(); });
      inp.addEventListener('keydown', function (e) { if (e.key === 'Escape') { close(); inp.blur(); } });
      document.addEventListener('click', function (e) { if (hdr.classList.contains('sopen') && !box.contains(e.target)) close(); });
    })();
    (function () {  // phones: the ball opens a menu with Leagues / Players / FAQ; the wordmark still goes Home (Shirin, 2026-12-02)
      var logo = document.querySelector('.tm-hdr .tm-logo'), nav = document.querySelector('.tm-hdr .tm-nav');
      var ball = logo && logo.querySelector('img, svg');
      if (!ball || !nav) return;
      var bm = document.createElement('span');
      bm.className = 'tm-bm'; bm.setAttribute('data-menu', '1'); bm.setAttribute('role', 'button'); bm.setAttribute('tabindex', '0');
      bm.setAttribute('aria-label', 'Menu'); bm.setAttribute('aria-haspopup', 'true');
      bm.appendChild(ball);
      bm.insertAdjacentHTML('beforeend', '<svg class="tm-car" width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="#1F2E22" stroke-width="1.5" fill="none"/></svg>'
        + '<span class="menu" hidden>' + Array.prototype.map.call(nav.children, function (el) {
          // Players is a sub menu: a Players heading over All / Singles / Doubles (Shirin, 2026-12-08)
          var sub = el.classList.contains('tm-pm'), as = el.tagName === 'A' ? [el] : Array.prototype.slice.call(el.querySelectorAll('a'));
          return (sub ? '<span class="tm-bmh' + (el.classList.contains('on') ? ' on' : '') + '">' + el.firstChild.textContent.trim() + '</span>' : '')
            + as.map(function (a) { return '<a class="' + (sub ? 'tm-bms' : '') + (a.classList.contains('on') ? ' on' : '') + '" href="' + a.getAttribute('href') + '"><span>' + a.textContent + '</span></a>'; }).join('');
        }).join('') + '</span>');
      logo.parentNode.insertBefore(bm, logo);
      var home = logo.getAttribute('href');
      // wider screens keep the nav row, so the ball stays a Home link there
      bm.addEventListener('click', function (e) {
        if (!window.matchMedia('(max-width: 760px)').matches && !e.target.closest('.menu')) { location.href = home; }
      });
      bm.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); bm.click(); } });
      document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { var m = bm.querySelector('.menu'); if (!m.hidden) { m.hidden = true; bm.focus(); } } });
    })();
    (function () {  // phones: a Tri-Level pill reads "3.0–4.0" instead of "3.0/3.5/4.0" when the pill row would wrap (Shirin, 2026-12-02)
      var mq = window.matchMedia && window.matchMedia('(max-width: 760px)'), busy = false;
      function wraps(row) { var ps = row.querySelectorAll(':scope > .pill'); return ps.length > 1 && ps[ps.length - 1].offsetTop > ps[0].offsetTop + 4; }
      function fit() {
        busy = false;
        document.querySelectorAll('.chips').forEach(function (row) {
          row.querySelectorAll(':scope > .pill').forEach(function (p) {
            var t = p.firstChild; if (!t || t.nodeType !== 3) return;
            if (p.dataset.full) t.nodeValue = p.dataset.full;
            var m = /^(\d\.\d)(?:\/\d\.\d)*\/(\d\.\d)(\s*)$/.exec(t.nodeValue);
            if (m) { p.dataset.full = t.nodeValue; if (mq && mq.matches && wraps(row)) t.nodeValue = m[1] + '\u2013' + m[2] + m[3]; }
          });
        });
      }
      var mn = document.getElementById('main');
      if (mn && window.MutationObserver) new MutationObserver(function () { if (!busy) { busy = true; requestAnimationFrame(fit); } }).observe(mn, { childList: true, subtree: true });
      window.addEventListener('resize', function () { if (!busy) { busy = true; requestAnimationFrame(fit); } });
    })();
    fitPins();
    var page = document.body.getAttribute('data-page');
    setCanonical(page);
    if (page === 'schedule' || page === 'static') {
      // the State pill names the state whose schedule this is (?st=ut), not the page's built-in Nevada
      // (Shirin, 2026-12-09: picked Utah, opened Schedule, the pill said Nevada)
      var sa = (window.TM_STATES || []).filter(function (s) { return s[0].toLowerCase() === ST; })[0];
      if (sa) { document.querySelectorAll('[data-statename]').forEach(function (el) { el.firstChild.textContent = stName(sa[0], sa[1]) + ' '; }); secPill(sa[0]); }
    }
    if (!page || page === 'player' || page === 'static' || page === 'schedule' || page === 'matchups' || page === 'predictor') return;  // schedule.html: assets/schedule.js; matchups.html: assets/matchups.js
    if (page === 'explorer') {
      load(ST + '/index').then(function (IX) {
        if (!IX) return notFound('No data for this state yet.');
        document.querySelectorAll('[data-statename]').forEach(function (el) { el.firstChild.textContent = stName(IX.state, IX.name) + ' '; });
        renderExplorer(IX);
        window.addEventListener('hashchange', function () { renderExplorer(IX); });
      });
      return;
    }
    if (page === 'home' || page === 'leagues') {
      load(ST + '/index').then(function (IX) {
        if (!IX) return notFound('No leagues for this state yet.');
        IX = areaIX(IX);
        document.querySelectorAll('[data-statename]').forEach(function (el) { el.firstChild.textContent = stName(IX.state, IX.name) + ' '; });
        secPill(IX.state);
        if (page === 'home') moveFollows().then(function () { renderHome(IX); }); else renderLeagues(IX);
      });
      return;
    }
    Promise.all([need(), page === 'league' ? load(ST + '/schedule') : null]).then(function (all) {
      var r = all[0];
      if (r[0] && hasAreas(r[0].state)) PG_AREA = pageArea(page, r[0]);
      var D = areaD(r[0]), IX = areaIX(r[1]);
      if (!D || !IX) return notFound('That season isn’t in our data.');
      // the State pill names the state this page is about (e.g. an Idaho team), not the saved pick
      if (IX.name) document.querySelectorAll('[data-statename]').forEach(function (el) { el.firstChild.textContent = stName(IX.state, IX.name) + ' '; });
      if (IX.state) secPill(IX.state);
      ({ league: renderLeague, playoff: renderPlayoff, team: renderTeam, match: renderMatch })[page](D, IX);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();

// Search highlight: wraps matched letters in <mark class="hit">, ignoring case and accents.
// TM.hl(el, q) marks inside el's text; TM.hl(el, '') clears. TM.fold(s) is the comparable form.
(function () {
  var TM = window.TM = window.TM || {};
  function fold(s) { return String(s).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
  TM.fold = fold;
  function clear(el) {
    var ms = el.querySelectorAll('mark.hit');
    for (var i = 0; i < ms.length; i++) { var m = ms[i], p = m.parentNode; p.replaceChild(document.createTextNode(m.textContent), m); p.normalize(); }
  }
  TM.hl = function (el, q) {
    if (!el) return false;
    clear(el);
    q = fold(q || '').trim();
    if (!q) return false;
    return mark(el, q);
  };
  // TM.hlWords(el, 'mary l'): marks each word on its own (filters that match words in any order)
  TM.hlWords = function (el, q) {
    if (!el) return false;
    clear(el);
    var ws = fold(q || '').split(/\s+/).filter(Boolean).sort(function (x, y) { return y.length - x.length; }), any = false;
    ws.forEach(function (w) { if (mark(el, w, true) || mark(el, w)) any = true; });  // word starts first ("l" marks Lind, not every l)
    return any;
  };
  function mark(el, q, starts) {
    var found = false, walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, null), nodes = [];
    while (walk.nextNode()) if (!(walk.currentNode.parentNode.closest && walk.currentNode.parentNode.closest('mark.hit'))) nodes.push(walk.currentNode);
    nodes.forEach(function (n) {
      var t = n.nodeValue, map = [], f = '';
      for (var i = 0; i < t.length; i++) { var c = fold(t[i]); for (var j = 0; j < c.length; j++) map.push(i); f += c; }
      var parts = [], last = 0, k = f.indexOf(q);
      while (k >= 0) {
        var a = map[k], b = map[k + q.length - 1] + 1;
        if (a >= last && (!starts || !a || !/[a-z0-9]/i.test(t[a - 1]))) { parts.push([a, b]); last = b; }
        k = f.indexOf(q, k + q.length);
      }
      if (!parts.length) return;
      found = true;
      var frag = document.createDocumentFragment(), at = 0;
      parts.forEach(function (ab) {
        if (ab[0] > at) frag.appendChild(document.createTextNode(t.slice(at, ab[0])));
        var m = document.createElement('mark'); m.className = 'hit'; m.textContent = t.slice(ab[0], ab[1]); frag.appendChild(m);
        at = ab[1];
      });
      if (at < t.length) frag.appendChild(document.createTextNode(t.slice(at)));
      n.parentNode.replaceChild(frag, n);
    });
    return found;
  }
})();

// Tooltips, one shared component (Shirin, 2026-12-02: our own card, instant, never the slow native title).
//  - .tt label + hidden .ttb child: a rich card centered under the label (shIQ, WTN).
//  - [data-tip="text"]: a small one-line card left-aligned just under the element (full names).
// Hover or keyboard focus shows it on desktop. On phones a tap pins it open, except a plain
// [data-tip] inside a link, where the link wins. A second tap, an outside tap or Esc closes it.
// The card lives on <body> so table scroll boxes never clip it, and it stays inside the screen.
(function () {
  var TM = window.TM = window.TM || {};
  var pop = null, cur = null, pinned = false, hideT = 0;
  var hover = window.matchMedia && window.matchMedia('(hover: hover)').matches;
  function trig(el) { return el && el.closest ? el.closest('.tt, [data-tip]') : null; }
  function place() {
    if (!pop || !cur) return;
    var r = cur.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight, vw = document.documentElement.clientWidth;
    var rich = !pop.classList.contains('sm');
    var x = rich ? r.left + r.width / 2 - w / 2 : r.left;
    x = Math.max(16, Math.min(x, vw - 16 - w));
    var gap = rich ? 8 : 4, y = r.bottom + gap;
    if (y + h > window.innerHeight - 8 && r.top - gap - h > 8) y = r.top - gap - h;
    pop.style.left = Math.round(x) + 'px'; pop.style.top = Math.round(y) + 'px';
  }
  function show(t, pin) {
    clearTimeout(hideT);
    if (cur !== t) {
      hide();
      var b = t.querySelector('.ttb'), txt = t.getAttribute('data-tip');
      if (!b && !txt) return;
      pop = document.createElement('div');
      pop.className = b ? 'tm-tt' : 'tm-tt sm';
      pop.setAttribute('role', 'tooltip');
      if (b) pop.innerHTML = b.innerHTML; else pop.textContent = txt;
      pop.addEventListener('mouseenter', function () { clearTimeout(hideT); });
      pop.addEventListener('mouseleave', function () { if (!pinned) later(); });
      document.body.appendChild(pop);
      cur = t;
      if (b) t.setAttribute('aria-expanded', 'true');
    }
    if (pin) pinned = true;
    place();
  }
  function hide() {
    clearTimeout(hideT);
    if (pop) pop.remove();
    if (cur && cur.hasAttribute('aria-expanded')) cur.setAttribute('aria-expanded', 'false');
    pop = null; cur = null; pinned = false;
  }
  TM.hideTip = hide;
  function later() { clearTimeout(hideT); hideT = setTimeout(hide, 120); }
  document.addEventListener('mouseover', function (e) {
    if (!hover) return;
    var t = trig(e.target);
    if (t) show(t, false);
  });
  document.addEventListener('mouseout', function (e) {
    if (!hover || pinned || !cur) return;
    if (trig(e.target) !== cur) return;
    var to = e.relatedTarget;
    if (to && (cur.contains(to) || (pop && pop.contains(to)))) return;
    if (pop && pop.classList.contains('sm')) hide(); else later();
  });
  document.addEventListener('focusin', function (e) {
    var t = trig(e.target);
    if (t && t.matches(':focus-visible')) show(t, false);
  });
  document.addEventListener('focusout', function (e) {
    if (!cur || pinned) return;
    if (trig(e.target) === cur && !(e.relatedTarget && pop && pop.contains(e.relatedTarget))) later();
  });
  document.addEventListener('click', function (e) {
    var t = trig(e.target);
    if (t && t.classList.contains('tt')) {
      e.preventDefault(); e.stopPropagation();
      if (cur === t && pinned) hide(); else show(t, true);
      return;
    }
    if (t && !hover && !e.target.closest('a')) {
      if (cur === t && pinned) hide(); else show(t, true);
      return;
    }
    if (pop && !pop.contains(e.target)) hide();
  }, true);
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && cur) { var c = cur; hide(); if (c.focus) c.focus(); }
    else if ((e.key === 'Enter' || e.key === ' ') && e.target.classList && e.target.classList.contains('tt')) {
      e.preventDefault(); if (cur === e.target && pinned) hide(); else show(e.target, true);
    }
  });
  window.addEventListener('scroll', function () { if (pinned) place(); else if (cur) hide(); }, { passive: true, capture: true });
  window.addEventListener('resize', function () { if (cur) place(); });
})();

// "Nevada · J. Edge": a renamed playoff team is its state, then the captain. One style everywhere,
// titles included: the state in the surrounding text, the captain smaller, grey, upright and
// never bold, with no dot (Shirin, 2026-12-02). The names carry the plain dot; this sets the
// captain in <span class="capn"> wherever such a name lands on the page, including later renders.
(function () {
  var SEP = '\u2009·\u2009', SKIP = { OPTION: 1, SCRIPT: 1, STYLE: 1, TEXTAREA: 1, TITLE: 1 };
  function fix(root) {
    if (!root || !root.ownerDocument && root !== document) return;
    var w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null), hits = [];
    while (w.nextNode()) { var n = w.currentNode; if (n.nodeValue.indexOf(SEP) >= 0 && !SKIP[n.parentNode.nodeName] && !(n.parentNode.classList && n.parentNode.classList.contains('capn'))) hits.push(n); }
    hits.forEach(function (n) {
      var t = n.nodeValue, k = t.indexOf(SEP), rest = t.slice(k + SEP.length), m = rest.match(/^[^,()·–]+/);
      if (!m || !m[0].trim()) return;
      var cap = m[0].replace(/\s+$/, ''), frag = document.createDocumentFragment(), i = document.createElement('span');
      frag.appendChild(document.createTextNode(t.slice(0, k) + ' '));
      i.className = 'capn'; i.textContent = cap; frag.appendChild(i);
      var tail = rest.slice(cap.length);
      if (tail) frag.appendChild(document.createTextNode(tail));
      n.parentNode.replaceChild(frag, n);
    });
  }
  function boot() {
    fix(document.body);
    new MutationObserver(function (ms) {
      ms.forEach(function (m) { m.addedNodes.forEach(function (n) { if (n.nodeType === 1) fix(n); else if (n.nodeType === 3 && n.parentNode) fix(n.parentNode); }); });
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();


// Site analytics (Shirin, 2026-12-03): one small beacon per page view to our own Cloudflare
// Worker (analytics/). A random visitor id lives in this browser only (no name, email or IP is
// kept) so daily, weekly and monthly unique users can be counted. Runs only on the public domain,
// never on staging or GitHub Pages. tennismenace.app/?notrack=1 turns it off for this browser
// (?notrack=0 turns it back on).
(function () {
  var TM = window.TM = window.TM || {};
  var H = location.hostname;
  if (H !== 'tennismenace.app' && H !== 'www.tennismenace.app') return;
  if (navigator.webdriver) return;
  var END = '/_/e';
  function ls(k, v) { try { if (v === undefined) return localStorage.getItem(k); if (v === null) localStorage.removeItem(k); else localStorage.setItem(k, v); } catch (e) { return null; } }
  function ss(k, v) { try { if (v === undefined) return sessionStorage.getItem(k); sessionStorage.setItem(k, v); } catch (e) { return null; } }
  var nt = new URLSearchParams(location.search).get('notrack');
  if (nt === '1') ls('tmNoTrack', '1'); else if (nt === '0') ls('tmNoTrack', null);
  if (ls('tmNoTrack')) return;
  function rid() { var a = new Uint8Array(12); (window.crypto || {}).getRandomValues ? crypto.getRandomValues(a) : a.forEach(function (_, i) { a[i] = Math.random() * 256; }); return Array.prototype.map.call(a, function (b) { return ('0' + b.toString(16)).slice(-2); }).join(''); }
  var vid = ls('tmVid'), fresh = 0;
  if (!vid) { vid = rid(); fresh = 1; if (ls('tmVid', vid) === null && !ls('tmVid')) vid = 'x' + vid; }  // no storage: counted, but as a one-off
  var sid = ss('tmSid'), src = ss('tmSrc');
  if (!sid) {  // first page of this visit: remember where it came from
    sid = rid(); ss('tmSid', sid);
    var q = new URLSearchParams(location.search), r = '';
    try { r = document.referrer ? new URL(document.referrer).hostname : ''; } catch (e) { r = ''; }
    if (r === H) r = '';
    src = (q.get('utm_source') || r || '').toLowerCase().slice(0, 80);
    ss('tmSrc', src);
  }
  function send(o) {
    o.v = vid; o.s = sid; o.w = screen.width || 0;
    var body = JSON.stringify(o);
    try { if (navigator.sendBeacon && navigator.sendBeacon(END, body)) return; } catch (e) {}
    try { fetch(END, { method: 'POST', body: body, keepalive: true, credentials: 'omit' }); } catch (e) {}
  }
  var sent = false;
  function view() {
    if (sent) return; sent = true;
    var h = document.querySelector('h1.t'), label = h ? h.textContent.replace(/\s+/g, ' ').trim().slice(0, 90) : '';
    send({ t: 'pv', p: location.pathname + location.search, l: label, r: src || '', n: fresh });
  }
  // wait briefly for pages that draw their title in JS, but never lose a quick visit
  function ready() { if (document.querySelector('h1.t')) view(); }
  var mo = new MutationObserver(ready);
  function boot() { ready(); if (!sent) { mo.observe(document.body, { childList: true, subtree: true }); setTimeout(view, 2500); } }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
  document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'hidden') view(); });
  // searches: one event per search once typing settles, with how many results it showed
  var st = null, lastQ = '';
  TM.trackSearch = function (q, n) {
    clearTimeout(st);
    st = setTimeout(function () { if (q !== lastQ) { lastQ = q; send({ t: 'q', q: q.slice(0, 60), k: n, p: location.pathname + location.search }); } }, 1200);
  };
})();
