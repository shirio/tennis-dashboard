// Player page view: draws the year-end chart, Teams / Partners cards and match table from the page's inline
// data (<script id="pd">), into the <i data-pv> slots the page leaves for them. Runs before site.js and player.js,
// which then work on the finished page. Template + data (Shirin, 2026-12-03): a UI change to these parts is an
// edit here (or in site.css), with no page rebuild.
(function () {
  // make(D, ROOT) holds every helper for one player's data; the Matchups page (assets/matchups.js) calls it through
  // window.TMPV for two players at once, with ROOT '' and hrefs made absolute (Shirin, 2026-12-14)
  function make(D, ROOT) {
  var POSTSEASON = { Playoff: 1, Districts: 1, Regionals: 1, Sectionals: 1, Nationals: 1 };
  var GBG = { W: [['#EDD4DF', '#E9C9D7'], ['#DB99B8', '#D27FA6'], ['#C66E9B', '#B84A82'], ['#A85685', '#922C67'], ['#8B4A73', '#6E1D50'], ['#6E415E', '#4A1236']],
    M: [['#D4DFEE', '#C9D7EA'], ['#99B5DD', '#7FA3D4'], ['#658FC8', '#3F73BA'], ['#5179AB', '#255796'], ['#48658F', '#1A3F73'], ['#405372', '#10284F']] };
  var GFG = { W: ['#6E2A4C', '#4A1232', '#FFF', '#FFF', '#FFF', '#FFF'], M: ['#23426A', '#0F2A4E', '#FFF', '#FFF', '#FFF', '#FFF'] };
  // mixed level chips (Shirin's pick B2, 2026-12-03): pink -> violet -> blue, deepening from 5.5 to 9.5
  var XST = [['#F2C4D8', '#DCC6F0', '#C2D6F2'], ['#EE8DB8', '#B795EC', '#8DB3EE'], ['#E35E9C', '#9A68E0', '#5E8FE3'],
    ['#C93D82', '#7D49CC', '#3D6FD0'], ['#A8286C', '#6330B0', '#2A55B4']];
  var SEASONS = { Fall: 1, Spring: 1, Summer: 1, Winter: 1, '18+': 1 };

  function esc(s) {
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#x27;');
  }
  // numbers print the way the old Python-built pages did: halves round to even
  function pyRound(v) {
    var f = Math.floor(v);
    if (v - f === 0.5) return f % 2 === 0 ? f : f + 1;
    return Math.round(v);
  }
  function fx(x, n) {
    var s = x.toFixed(n), ex = Math.abs(x).toFixed(20), dot = ex.indexOf('.');
    var tail = ex.slice(dot + 1 + n);
    if (/^50*$/.test(tail)) {  // an exact tie: toFixed rounded away from zero, Python rounds to even
      var dn = Math.floor(Math.abs(x) * Math.pow(10, n)) / Math.pow(10, n);
      var d = dn.toFixed(n), last = +d.charAt(d.length - 1);
      if (last % 2 === 0) s = (x < 0 ? '-' : '') + d;
    }
    return s;
  }
  function hx(n) { var s = n.toString(16); return s.length < 2 ? '0' + s : s; }
  function hexMix(a, b, t) {
    var p = parseInt(a.slice(1), 16), q = parseInt(b.slice(1), 16);
    return '#' + [16, 8, 0].map(function (s) { return hx(pyRound(((p >> s) & 255) * (1 - t) + ((q >> s) & 255) * t)); }).join('');
  }
  function xStops(x) {
    var f = Math.min(4, Math.max(0, x - 5.5)), i = Math.floor(f), t = f - i;
    return t ? XST[i].map(function (c, k) { return hexMix(c, XST[i + 1][k], t); }) : XST[i].slice();
  }
  function lvIx(x) { return pyRound((Math.min(5, Math.max(2.5, x)) - 2.5) * 2); }
  function mix(h, to, t) {
    var a = [1, 3, 5].map(function (i) { return parseInt(h.slice(i, i + 2), 16); });
    var b = to ? [1, 3, 5].map(function (i) { return parseInt(to.slice(i, i + 2), 16); }) : [255, 255, 255];
    return '#' + a.map(function (x, k) { return hx(pyRound(x + (b[k] - x) * t)); }).join('');
  }
  // saturation x k in HLS, clamped to 1: the same steps as Python's colorsys, so colors match to the digit
  function mod1(x) { var m = x % 1; return m && m < 0 ? m + 1 : m; }
  function sat(h, k) {
    var n = parseInt(h.slice(1), 16), r = (n >> 16) / 255, g = ((n >> 8) & 255) / 255, b = (n & 255) / 255;
    var mx = Math.max(r, g, b), mn = Math.min(r, g, b), l = (mx + mn) / 2, hh = 0, s = 0, rg = mx - mn;
    if (mn !== mx) {
      s = l <= 0.5 ? rg / (mx + mn) : rg / (2.0 - mx - mn);
      var rc = (mx - r) / rg, gc = (mx - g) / rg, bc = (mx - b) / rg;
      hh = mod1((r === mx ? bc - gc : g === mx ? 2.0 + rc - bc : 4.0 + gc - rc) / 6.0);
    }
    s = Math.min(1.0, s * k);
    var rgb;
    if (s === 0) rgb = [l, l, l];
    else {
      var m2 = l <= 0.5 ? l * (1.0 + s) : l + s - (l * s), m1 = 2.0 * l - m2;
      var v = function (u) {
        u = mod1(u);
        return u < 1 / 6 ? m1 + (m2 - m1) * u * 6.0 : u < 0.5 ? m2 : u < 2 / 3 ? m1 + (m2 - m1) * (2 / 3 - u) * 6.0 : m1;
      };
      rgb = [v(hh + 1 / 3), v(hh), v(hh - 1 / 3)];
    }
    return '#' + rgb.map(function (x) { return hx(Math.floor(x * 255 + .5)); }).join('');
  }
  function tag(href) { return href ? ['a href="' + esc(href) + '"', 'a'] : ['span', 'span']; }
  function num(s) { var x = parseFloat(s); return isNaN(x) || !/^\s*[-+]?(\d+\.?\d*|\.\d+)\s*$/.test(String(s)) ? null : x; }
  function lvChip(level, g, href) {
    var x = num(level), t = tag(href);
    if (x === null) return '<span class="lv" style="background:#ECE8DC;color:#3F4A40">' + esc(level) + '</span>';
    if (g === 'X') {
      var c = xStops(x);
      return '<' + t[0] + ' class="lv" style="background:linear-gradient(90deg,' + c[0] + ',' + c[1] + ',' + c[2] + ');color:' + (x < 7 ? '#3E2D58' : '#FFF') + '">' + esc(level) + '</' + t[1] + '>';
    }
    var G = g === 'M' ? 'M' : 'W';
    var i = lvIx(x > 5 ? x / 2 : x);  // combo 6.0-10.0 = same shade as its average single level (9.0 = 4.5; Shirin, 2026-12-08)
    var ab = GBG[G][i];
    return '<' + t[0] + ' class="lv" style="background:linear-gradient(135deg,' + ab[0] + ' 0%,' + ab[1] + ' 100%);color:' + GFG[G][i] + '">' + esc(level) + '</' + t[1] + '>';
  }
  function triChip(lo, hi, mid, g, href) {
    var G = g === 'M' ? 'M' : 'W', P = GBG[G], a = num(lo), c = num(hi), b = mid ? num(mid) : (a + c) / 2, t = tag(href);
    if (a === null || c === null || b === null) return lvChip(lo + '–' + hi, g);
    if (g === 'X') {
      var s = xStops(b);
      return '<' + t[0] + ' class="lv lvt" style="background:linear-gradient(90deg,' + mix(s[0], null, .45) + ' 0%,' + mix(s[1], null, .45) + ' 50%,' + mix(s[2], null, .45) + ' 100%);color:#3E2D58">' +
        esc(lo) + '–' + esc(hi) + '</' + t[1] + '>';
    }
    // "Brighter" (Shirin's pick B, 2026-12-03): less white, saturation x1.35, white text
    var bg = 'linear-gradient(90deg,' + sat(mix(P[lvIx(a)][1], null, .30), 1.35) + ' 0%,' + sat(mix(P[lvIx(b)][1], null, .18), 1.35) + ' 50%,' + sat(mix(P[lvIx(c)][1], null, .10), 1.35) + ' 100%)';
    return '<' + t[0] + ' class="lv lvt" style="background:' + bg + ';color:#fff">' + esc(lo) + '–' + esc(hi) + '</' + t[1] + '>';
  }
  // partner rating text color: the level's chip color, 18% deeper (Shirin's pick B, 2026-12-01)
  function ratingInk(u, g) {
    var x = num(String(u || '').slice(0, 3));
    if (x === null) return '';
    var G = g === 'M' ? 'M' : 'W';
    return mix(GBG[G][lvIx(x)][1], G === 'M' ? '#0E1A2E' : '#2A0E1E', .18);
  }
  function lineShort(line) {
    var m = /^(\d+)#\s*(Singles|Doubles)/.exec(line || '') || /^#(\d+)\s*(Singles|Doubles)/.exec(line || '');
    return m ? m[2].charAt(0) + m[1] : (line || '');
  }
  // a shIQ change that doesn't exist because mixed doesn't count toward shIQ: a quiet dash, never "±0" (Shirin, 2026-12-03)
  var NO_COUNT = '<span class="rt nd">–</span>';
  function delta(d, nd) {
    if (nd == null) nd = 3;
    if (d == null) return '';
    if (Math.abs(d) < 0.5 * Math.pow(10, -nd)) return '<span class="rt">±0</span>';
    var up = d > 0, n = fx(Math.abs(d), nd);
    if (n.slice(0, 2) === '0.') n = n.slice(1);
    return '<span class="dl ' + (up ? 'up' : 'dn') + '"><svg width="9" height="8" viewBox="0 0 8 7" aria-hidden="true" ' +
      'style="transform:rotate(' + (up ? 0 : 180) + 'deg)"><path d="M4 0.5L7.5 6.5H0.5Z" fill="currentColor"/></svg>' + n + '</span>';
  }
  // sets from the player's side, one per line; sets she won on a win are green, sets she lost on a loss are red
  // 1 = disqualified on this line. A 2 (TennisLink gave the line to the opponents without a DQ) gets no label by the
  // name: "overturned" under the score says it (Shirin, 2026-12-28)
  function dqWord(k) { return k === 1 ? ' <span class="dqt">(DQ)</span>' : ''; }
  // every set in one color, for a line whose official winner the score alone can't show
  function flat(s, played, won) {
    return String(s).split(/\s+/).filter(Boolean).map(function (x) {
      var p = x.split('-');
      return '<span class="set ' + (won ? 'sw' : 'sl') + '">' + esc(p.length === 2 && !played ? p[1] + '-' + p[0] : x) + '</span>';
    }).join('');
  }
  function score(sc, won, timed) {
    var sets = String(sc || '').split(/\s+/).filter(Boolean);
    var nums = sets.map(function (x) { return /^\d+-\d+$/.test(x) ? x.split('-').map(Number) : null; });
    // TennisLink stores scores winner first, even when the loser retired ahead ("2-3": the losers led 3-2 and
    // retired), so a loss always reads flipped (Shirin, 2026-12-14: Kristin's 2-3 win showed as 3-2)
    var flip = !won;
    return sets.map(function (x, i) {
      var n = nums[i];
      if (!n) return '<span class="set">' + esc(x) + '</span>';
      var mine = flip ? n[1] : n[0], theirs = flip ? n[0] : n[1];
      var cls = won && mine > theirs ? ' sw' : (!won && mine < theirs ? ' sl' : '');
      var t = mine + '-' + theirs;
      // time ran out during a set (counted from the last): a small clock beside it (Shirin, 2026-12-28)
      return '<span class="set' + cls + '">' + (timed && i === sets.length - timed ? '<span class="tmk">' + t + '</span>' : t) + '</span>';
    }).join('');
  }
  function wl(p) { return p[0] + '–' + p[1]; }
  function year(d) { var m = /(\d{4})\s*$/.exec(d || ''); return m ? m[1] : ''; }
  function mdy(d) {
    var m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})/.exec(d || '');
    if (!m) return d || '';
    var y = +m[3];
    return +m[1] + '/' + +m[2] + '/' + hx0(y % 100);
  }
  function hx0(n) { return n < 10 ? '0' + n : '' + n; }
  function title(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1).toLowerCase() : ''; }
  function team(i) { return i >= 0 ? D.tt[i] : null; }
  function teamHref(i) { var t = team(i); return t ? ROOT + 'team.html?st=' + t[0] + '&y=' + t[1] + '&s=' + t[2] + '&t=' + esc(t[3]) : null; }
  function leagueHref(i) { var t = team(i); return t ? ROOT + 'league.html?st=' + t[0] + '&y=' + t[1] + '&s=' + t[2] + '&l=' + esc(t[4]) : null; }

  var HN = 0;
  // Year-end level step graph (G2, Shirin 2026-12-01): the line blends through each year's level color,
  // solid level-colored dots with a white ring, labels in the level color deepened toward ink. A move of k half levels
  // is drawn as k stairs. A dashed green/red step leads to our estimate for next year when Bump calls a move.
  // tight = the phone's version: years sit close, and only the ratings that say something new get a label: the first and the
  // last, every level change, every appeal, and the first one after a skipped year (Shirin's Round 91 B, 2026-12-30)
  function histSvg(yrsIn, bump, level, letter, gender, tight) {
    var g = gender === 'M' ? 'M' : 'W', ink = g === 'M' ? '#0E1A2E' : '#2A0E1E', cur = D.cy;
    var known = [];
    // k[3] = the computer's level for an appealed year: an appeal down moved them 0.5 below it, an appeal up 0.5 above
    (yrsIn || []).forEach(function (t) {
      if (t[1] == null || (cur && t[0] > cur)) return;
      // a mid-season DQ (t[4] = level and letter before it, and how far into the year it came): the rating they started
      // the year with, then the D as its own dot in between (Shirin's board pick A, 2026-12-28)
      var q = t[4];
      if (q) known.push([t[0], +q[0], String(q[1] || '').toLowerCase(), null], [t[0], +t[1], String(t[2] || '').toLowerCase(), null, q[2]]);
      else known.push([t[0], +t[1], String(t[2] || '').toLowerCase(), t[3] === 'd' ? +t[1] + 0.5 : (t[3] === 'u' ? +t[1] - 0.5 : null)]);
    });
    var est = null;
    if (bump && /^(up|lean_up|down|lean_down)$/.test(bump.call) && level != null) {
      var n0 = bump.levels || 1;
      est = level + (bump.call.indexOf('up') >= 0 ? 0.5 : -0.5) * n0;
    }
    if (!known.length && level != null) known = [[cur || 2026, level, String(letter || '').toLowerCase()]];
    if (!known.length) return '';
    var years = [];
    for (var y = known[0][0]; y <= known[known.length - 1][0]; y++) years.push(y);
    if (est != null) years.push(years[years.length - 1] + 1);
    var w = Math.max(140, 44 * years.length);
    var vals = known.map(function (k) { return k[1]; }).concat(known.filter(function (k) { return k[3] != null; }).map(function (k) { return k[3]; }), est != null ? [est] : []);
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), span = Math.max(hi - lo, 0.5);
    // an appeal's ring needs 18px between it and its dot, or the two touch (Shirin, 2026-12-31: Andrew Erickson)
    var apl = known.some(function (k) { return k[3] != null; });
    var top = 20, ph = tight && hi === lo ? 4 : apl ? 36 * span : 18, xs = {};
    // an appeal down writes its rating under its own dot; at the chart's lowest level that takes one more line
    var under = known.some(function (k) { return k[3] > k[1] && k[1] === lo; }) ? 14 : 0, h = top + ph + 18 + under;
    // a DQ's year is at least 68px wide, so its two labels never touch; as the last year on the chart it gets its own room
    var gap = (w - 32) / Math.max(1, years.length - 1), wide = {}, xn = 16;
    known.forEach(function (k) { if (k[4] != null) wide[k[0]] = 1; });
    years.forEach(function (yy, i) { xs[yy] = xn; xn += i === years.length - 1 ? (wide[yy] ? 40 : 0) : wide[yy] ? Math.max(68, gap) : gap; });
    if (Object.keys(wide).length) w = Math.max(w, Math.round(xn + 16));
    if (tight) {
      var X = 16, at = [], lift = function (k) { return Math.max(k[1], k[3] || 0); };  // the level a label sits above
      known.forEach(function (k, i) {
        var p = known[i - 1], q = p && Math.abs(lift(k) - lift(p)) / span * ph;
        k.quiet = !!p && i < known.length - 1 && p[1] === k[1] && k[2] !== 'a' && k[3] == null && k[0] - p[0] <= 1;
        // a labeled drop needs room for its riser, and two labels at nearly one height need room for each other
        if (p) X += (!k.quiet && (k[1] < p[1] || (lift(p) > p[1] && k[1] > p[1]) || lift(k) > Math.max(k[1], p[1])) ? 34 : !p.quiet && !k.quiet && q < 14 ? 29 : 25) + 25 * Math.max(0, k[0] - p[0] - 1);
        at.push(X);
      });
      if (est != null) X += 34;
      // a short history has room to spare, so it doesn't bunch up
      var grow = X > 16 ? Math.max(1, (Math.min(120, 32 + 44 * (Math.max(years.length, known.length + (est != null ? 1 : 0)) - 1)) - 32) / (X - 16)) : 1;
      w = Math.ceil(16 + (X - 16) * grow + 16);
      known.forEach(function (k, i) { k.x = 16 + (at[i] - 16) * grow; if (k[4] == null) xs[k[0]] = k.x; });
      known.forEach(function (k, i) {  // skipped years, evenly between the ratings on either side
        var p = known[i - 1]; if (!p) return;
        for (var y = p[0] + 1; y < k[0]; y++) xs[y] = p.x + (k.x - p.x) * (y - p[0]) / (k[0] - p[0]);
      });
      if (est != null) xs[years[years.length - 1]] = w - 16;
    }
    function xk(k) {
      if (k.x != null) return k.x;
      if (k[4] == null) return xs[k[0]];
      var a = xs[k[0]], b = xs[k[0] + 1];
      return b == null ? a + 40 : Math.min(b - 32, Math.max(a + 32, a + k[4] * (b - a)));
    }
    function yv(v) { return top + (hi - v) / span * ph; }
    function yinv(yy) { return hi - (yy - top) / ph * span; }
    function col(v) { return GBG[g][lvIx(v)][1]; }
    function labCol(v) { return mix(col(v), ink, v <= 2.5 ? .45 : (v <= 3.0 ? .30 : .18)); }
    function step(x0, y0, x1, y1) {
      if (Math.abs(y1 - y0) < 0.01) return 'L' + fx(x1, 1) + ',' + fx(y1, 1);
      var k = Math.max(1, pyRound(Math.abs(yinv(y1) - yinv(y0)) / 0.5));
      // the last riser lands at least 26px before the next dot (Shirin, 2026-12-03)
      var b = Math.min(k === 1 ? 0.75 : 0.8, Math.max(0.5, 1 - 26 / Math.max(1e-6, x1 - x0)));
      var a = Math.max(b - 0.3, 0.35), fr = [];
      if (k === 1) fr = [b]; else for (var i = 0; i < k; i++) fr.push(a + i * (b - a) / (k - 1));
      var dy = (y1 - y0) / k, sg = dy > 0 ? 1 : -1;
      var segW = (x1 - x0) * (k > 1 ? (b - a) / (k - 1) : 1 - b);
      var r = Math.min(4, Math.abs(dy) / 2, segW / 2), out = [], yc = y0;
      fr.forEach(function (f) {
        var sx = x0 + (x1 - x0) * f, yn = yc + dy;
        out.push('L' + fx(sx - r, 1) + ',' + fx(yc, 1) + ' Q' + fx(sx, 1) + ',' + fx(yc, 1) + ' ' + fx(sx, 1) + ',' + fx(yc + sg * r, 1) +
          ' L' + fx(sx, 1) + ',' + fx(yn - sg * r, 1) + ' Q' + fx(sx, 1) + ',' + fx(yn, 1) + ' ' + fx(sx + r, 1) + ',' + fx(yn, 1));
        yc = yn;
      });
      out.push('L' + fx(x1, 1) + ',' + fx(y1, 1));
      return out.join(' ');
    }
    var last = known[known.length - 1], xFirst = xk(known[0]), xLast = xk(last);
    var d = 'M' + fx(xFirst, 1) + ',' + fx(yv(known[0][1]), 1);
    // an appealed year: the line goes to the level the computer gave, and carries on from the one they appealed to
    // (Shirin's Round 92 E, 2026-12-31)
    for (var j = 1; j < known.length; j++) {
      var kj = known[j], xj = xk(kj);
      d += ' ' + step(xk(known[j - 1]), yv(known[j - 1][1]), xj, yv(kj[3] != null ? kj[3] : kj[1]));
      if (kj[3] != null && j < known.length - 1) d += ' M' + fx(xj, 1) + ',' + fx(yv(kj[1]), 1);
    }
    // unique per svg: the phone and desktop graphs share a page, and a gradient inside a hidden svg won't paint
    var gid = 'hg' + (++HN), xspan = Math.max(1e-6, xLast - xFirst);
    var stops = known.map(function (k) { return '<stop offset="' + fx((xk(k) - xFirst) / xspan, 2) + '" stop-color="' + col(k[1]) + '"/>'; }).join('');
    var out = '<defs><linearGradient id="' + gid + '" x1="' + fx(xFirst, 1) + '" x2="' + fx(xLast, 1) + '" y1="0" y2="0" gradientUnits="userSpaceOnUse">' + stops + '</linearGradient></defs>';
    var stroke = known.length > 1 ? 'url(#' + gid + ')' : col(known[0][1]);
    out += '<path d="' + d + '" fill="none" stroke="' + stroke + '" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>';
    if (est != null) {
      var x0 = xk(last), x1 = xs[years[years.length - 1]], c = est > last[1] ? '#1E7B3A' : '#A33A2E';
      out += '<path d="M' + fx(x0, 1) + ',' + fx(yv(last[1]), 1) + ' ' + step(x0, yv(last[1]), x1, yv(est)) + '" fill="none" stroke="' + c + '" ' +
        'stroke-width="1.6" stroke-dasharray="3 3" stroke-linecap="round"/>' +
        '<circle cx="' + fx(x1, 1) + '" cy="' + fx(yv(est), 1) + '" r="3" fill="' + c + '" stroke="#FFFFFF" stroke-width="1.5"/>' +
        '<text x="' + fx(x1, 1) + '" y="' + fx(yv(est) - 8, 1) + '" font-size="12" font-weight="500" text-anchor="middle" fill="' + c + '">' + fx(est, 1) + '</text>';
    }
    known.forEach(function (k) {
      var x = xk(k), yd = yv(k[1]), ly = yd;
      // appealed year: a faint dashed ring at the computer's level, dotted to the level after the appeal (option C, Shirin 2026-12-16)
      if (k[3] != null) {
        var yg = yv(k[3]), sg = yg < yd ? 1 : -1;
        out += '<line x1="' + fx(x, 1) + '" x2="' + fx(x, 1) + '" y1="' + fx(yg + sg * 4, 1) + '" y2="' + fx(yd - sg * 5.5, 1) + '" stroke="' + col(k[1]) +
          '" stroke-width="1.3" stroke-dasharray="2 2"/>' +
          '<circle cx="' + fx(x, 1) + '" cy="' + fx(yg, 1) + '" r="3.5" fill="#FFFFFF" stroke="' + col(k[3]) + '" stroke-width="1.3" stroke-dasharray="2 1.6"/>';
        if (sg > 0) ly = yd + 25.5;  // under the dot: above the ring it would read as the computer's level
      }
      out += '<circle cx="' + fx(x, 1) + '" cy="' + fx(yd, 1) + '" r="4" fill="' + col(k[1]) + '" stroke="#FFFFFF" stroke-width="1.5"/>' + (k.quiet ? '' :
        '<text x="' + fx(x, 1) + '" y="' + fx(ly - 8, 1) + '" font-size="12" font-weight="500" text-anchor="middle" fill="' + labCol(k[1]) + '">' + fx(k[1], 1) + k[2] + '</text>');
    });
    out += years.map(function (yy) { return '<text x="' + fx(xs[yy], 1) + '" y="' + (h - 3) + '" font-size="11" text-anchor="middle" fill="#8E978B">’' + String(yy).slice(2) + '</text>'; }).join('');
    return '<svg class="hist-svg" width="' + w + '" height="' + h + '" viewBox="0 0 ' + w + ' ' + h + '" font-family="Inter, sans-serif" ' +
      'style="font-variant-numeric:tabular-nums" role="img" aria-label="Year-end USTA levels">' + out + '</svg>';
  }

  // (expanded label, collapsed label, level chip) for a team row (Teams list C2, 2026-12-01). The collapsed label
  // shows under the "Fall teams" heading, so it only says what the heading doesn't
  function teamLabels(t, g, href) {
    var lv = t.v, lg = t.lg || '', season = t.s || '';
    if (lg === 'Tri-Level') {
      var nu = t.nu || [];
      var chip = nu.length > 1 ? triChip(nu[0], nu[nu.length - 1], nu[nu.length >> 1], g, href) : lvChip(lv, g, href);
      // mixed teams say Mixed: "Mixed Tri" with room, "Mixed" when collapsed (Shirin, 2026-12-03)
      // women's/men's: "Tri-Level" where there's room (expanded, desktop), "Tri" otherwise (Shirin, 2026-12-04)
      return g === 'X' ? ['Tri', 'Tri', chip] : ['Tri-Level', 'Tri-Level', chip];
    }
    var ch = lvChip(lv, g, href);
    if (g === 'X') {  // 18+ mixed is just "Mixed": spring is the .0s, summer/fall the .5s (Shirin, 2026-12-04)
      // mixed rows sit under a "Mixed" heading, so the word isn't repeated: 18+, 40+, Tri (Shirin, 2026-12-09)
      if (lg && !SEASONS[lg] && lg !== 'Mixed' && lg !== '18+') { var mt = lg.replace(/^Mixed\s*/, '') || '18+'; return [mt, mt, ch]; }
      return ['18+', '18+', ch];
    }
    if (lg === 'Weekday') {
      // full season word on phones and desktop: the label only shows with Teams expanded (Shirin 2026-12-02)
      return [season ? title(season) + ' Wkday' : 'Wkday', 'Wkday', ch];
    }
    // collapsed rows never go blank: a blank reads like a sub-group of the row above (Shirin, 2026-12-09)
    if (lg && !SEASONS[lg]) return [lg, lg, ch];
    return [title(season), '18+', ch];
  }

  function hr(cells, href, cls) {
    // one row of a list card: subgrid wrapper so the whole line can take a hover wash and a click target
    var c = ['hr', cls].filter(Boolean).join(' ');
    return '<div class="' + c + '"' + (href ? ' data-href="' + esc(href) + '"' : '') + '>' + cells + '</div>';
  }
  // a line's % opens Matchups for the four (or two) who played it, this player's side on the left; the score is the
  // way to the match page (Shirin, 2026-12-23)
  var OWN = D._page || pageOf(location.href);
  function pageOf(h) { var p = new URL(h, location.href).pathname, i = p.indexOf('/players/'); return i >= 0 ? p.slice(i + 1) : null; }
  function muHref(r) {
    var a = (r.p || []), b = (r.o || []), pg = function (s) { var h = person(s[0]).h; return h && pageOf(h); };
    if (!OWN || a.length > 1 || b.length !== a.length + 1) return null;
    var q = [['a', OWN], ['b', pg(b[0])]].concat(a.length ? [['a2', pg(a[0])], ['b2', pg(b[1])]] : []);
    return q.every(function (x) { return x[1]; }) ? ROOT + 'matchups.html#' + q.map(function (x) { return x.join('='); }).join('&') : null;
  }
  function person(i) { var p = D.pp[i] || ['']; return { n: p[0], h: p[1] || null }; }
  var SUFFIX = /^(jr|sr|ii|iii|iv|v|vi)\.?$/i;  // "Mercedes Renteria IV" -> M. Renteria (Shirin, 2026-12-04)
  function shortName(n) { var parts = n.split(/\s+/).filter(Boolean); while (parts.length > 2 && SUFFIX.test(parts[parts.length - 1])) parts.pop(); return parts.length > 1 ? parts[0].charAt(0) + '. ' + parts[parts.length - 1] : n; }

  function render() {
    var g = D.g, out = {};
    // ---- year-end chart: desktop one graph; phone one graph per length, shortest first; player.js shows the
    // longest that fits beside the name (Shirin, 2026-12-02)
    var hist = histSvg(D.yrs, D.bp, D.lv, D.lt, g);
    var yrs = (D.yrs || []).filter(function (t) { return t[1] != null && (!D.cy || t[0] <= D.cy); });
    var mHist = histSvg(D.yrs, D.bp, D.lv, D.lt, g, true);
    if (yrs.length) {
      var base = Math.min(yrs.length, D.bv ? 2 : 3), vars = [];
      for (var k = base; k <= yrs.length; k++) vars.push(histSvg(yrs.slice(-k), D.bp, D.lv, D.lt, g, true));
      mHist = vars.map(function (v, i) { return v ? '<span class="mhv"' + (i === 0 ? '' : ' hidden') + '>' + v + '</span>' : ''; }).join('');
    }
    out.dh = hist ? '<div class="dhist">' + hist + '</div>' : '';
    out.mh = mHist ? '<div class="mhist">' + mHist + '</div>' : '';

    // ---- teams and partners
    var T = D.T.map(function (t) {
      var lh = leagueHref(t.t), L = teamLabels(t, t.x ? 'X' : g, lh);
      return { season: t.s, s: L[0], l: L[1], chip: L[2], nm: t.nm, th: teamHref(t.t), rec: t.r, mx: !!t.x, lk: t.s + '|' + (t.lg || '') + '|' + L[0] };
    });
    // one league at several levels sits together (both Fall Wkday teams next to each other), at the spot of its
    // newest team (Shirin, 2026-12-09)
    var lgAt = {};
    T.forEach(function (x, i) { if (!(x.lk in lgAt)) lgAt[x.lk] = i; x.i0 = i; });
    T.sort(function (a, b) { return lgAt[a.lk] - lgAt[b.lk] || a.i0 - b.i0; });
    var TOPN = 3, cy = D.cs[0], curSeason = D.cs[1];
    T.forEach(function (x) { x.cur = String(D.ly) === cy && x.season === curSeason; });
    // no team this season (NorCal's fall has few leagues): the card shows the player's newest season instead of
    // vanishing (Shirin, 2026-12-10: California profiles had no Teams section)
    // ...but only within the current year: an older year's teams would read as current (Shirin, 2026-12-11)
    if (String(D.ly) !== cy) T = [];
    // registering for next year and no team this season: the card shows only Registering (Shirin, 2026-12-12)
    if ((D.RT || []).length && !T.some(function (x) { return x.cur; })) T = [];
    if (T.length && !T.some(function (x) { return x.cur; })) {
      var SO = ['winter', 'spring', 'summer', 'fall'];
      curSeason = T.reduce(function (b, x) { return SO.indexOf(x.season) > SO.indexOf(b) ? x.season : b; }, T[0].season);
      cy = String(D.ly);
      T.forEach(function (x) { x.cur = x.season === curSeason; });
    }
    // women's/men's teams first, then mixed, each newest first; collapsed shows this season's of each
    // (Shirin, 2026-12-09)
    T = T.filter(function (x) { return !x.mx; }).concat(T.filter(function (x) { return x.mx; }));
    var nCur = T.filter(function (x) { return x.cur; }).length;
    var pTop = Math.max(TOPN, nCur);
    function pdelta(e) { return '<span class="pd"' + (e.w + e.l && e.c ? ' data-d="' + e.d + '"' : '') + '>' + (!(e.w + e.l) ? '' : !e.c ? NO_COUNT : delta(e.d, 2)) + '</span>'; }
    // one title for shIQ and mxQ changes; a tap sorts by impact (player.js; Shirin, 2026-12-29)
    var QD = '<button type="button" class="pdh" aria-label="Sort by rating change"><span class="hl">Q <svg width="9" height="8" viewBox="0 0 12 11" aria-hidden="true"><path d="M6 1.2L11 10H1Z" fill="none" ' +
      'stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg></span></button>';
    function tog(kind, n, shown, sp) { return n > shown ? (sp ? ' ' : '') + '<button type="button" class="seeall" data-x="' + kind + '" data-n="All ' + n + '">All ' + n + '</button>' : ''; }
    // desktop cards: this season's teams, best partners of all time; this season's rows keep only what the heading
    // doesn't say (Wkday), older rows say their season; "All N" opens every team and partner (Shirin, 2026-12-03)
    function dlab(x) {
      if (!x.cur) return x.s;
      // desktop has room: this season's mixed rows say "Mixed Tri" / "Mixed 40+" (the heading already says the season)
      return x.l;
    }
    function trow(x, lab, cls) {
      var nm = x.th ? '<a href="' + x.th + '">' + esc(x.nm) + '</a>' : esc(x.nm);
      // collapsed rows say only what the "Fall teams" heading doesn't; expanded ("2026 teams") every row says its
      // season, "Fall Wkday" like "Spring Wkday" (Shirin, 2026-12-09)
      if (x.mx && x.cur) lab = mxLab(x, 1);
      var lh = lab === x.s ? esc(lab) : '<span class="lc">' + esc(lab) + '</span><span class="le">' + esc(x.s) + '</span>';
      return hr('<span class="tl">' + lh + '</span><span class="tc">' + x.chip + '</span><span>' + nm + '</span><span class="tr">' + (x.rec ? wl(x.rec) : '') + '</span>', x.th, cls);
    }
    function gcls(x, i) { return x.cur ? '' : 'xt'; }
    // a "Mixed" heading row above the mixed teams; collapsed, it shows only when this season has a mixed team
    var mxAt = T.findIndex(function (x) { return x.mx; });
    // the heading shows only with Teams expanded; collapsed, mixed rows say Mixed themselves (Shirin, 2026-12-10)
    function mxHead(i) { return i === mxAt ? '<div class="mxh xt">Mixed</div>' : ''; }
    function mxLab(x, room) { return !room || x.l === '18+' ? 'Mixed' : 'Mixed ' + x.l; }
    var teamRows = nCur ? T.map(function (x, i) { return mxHead(i) + trow(x, dlab(x), gcls(x, i)); }).join('') : '';
    // teams being formed in registration: their own section under this season's teams; the whole card when the
    // player has no team this season (Shirin, 2026-12-12)
    var RG = (D.RT || []).map(function (t) {
      var L = teamLabels(t, t.x ? 'X' : g, leagueHref(t.t));
      return { s: t.x ? mxLab({ l: L[0] }, 1) : L[0], chip: L[2], nm: t.nm, th: teamHref(t.t) };
    });
    function rgRows() {
      return RG.map(function (x) {
        var nm = x.th ? '<a href="' + x.th + '">' + esc(x.nm) + '</a>' : esc(x.nm);
        return hr('<span class="tl">' + esc(x.s) + '</span><span class="tc">' + x.chip + '</span><span>' + nm + '</span><span class="tr"></span>', x.th, '');
      }).join('');
    }
    var rgHead = RG.length && nCur ? '<div class="mxh rgh">Registering</div>' : '';
    var teamsCard = teamRows ? '<div class="card pc-list"><div class="ct"><span class="lc">' + esc(title(curSeason)) + ' teams</span><span class="le">' + esc(cy) + ' teams</span>' + tog('t', T.length, nCur, 1) + '</div><div class="tg">' + teamRows + rgHead + rgRows() + '</div></div>'
      : RG.length ? '<div class="card pc-list"><div class="ct">Registering</div><div class="tg">' + rgRows() + '</div></div>' : '';
    var prow = '', mprow = '';
    D.P.forEach(function (e, i) {
      var p = person(e.p), href = p.h, pu = e.u || '', psq = e.q != null ? fx(e.q, 2) : '', ink = ratingInk(pu, e.g);
      var meta = (pu ? (ink ? '<span class="ru" style="color:' + ink + '">' + esc(pu) + '</span>' : esc(pu)) : '') + (psq ? (pu ? ' · ' : '') + psq : '');
      var label = '<span class="pn">' + (href ? '<a href="' + esc(href) + '">' + esc(p.n) + '</a>' : esc(p.n)) + (meta ? ' <span class="rt">' + meta + '</span>' : '') + '</span>';
      prow += hr(label + '<span class="rv b">' + e.w + '–' + e.l + '</span>' + pdelta(e), href, i >= pTop ? 'xp' : '');
      var lab = '<span class="fn">' + esc(p.n) + '</span><span class="sn">' + esc(shortName(p.n)) + '</span>';
      var nm = (href ? '<a href="' + esc(href) + '">' + lab + '</a>' : lab) + (pu ? ' <span class="rt"' + (ink ? ' style="color:' + ink + '"' : '') + '>' + esc(pu) + '</span>' : '');
      mprow += hr('<span class="pn">' + nm + '</span><span class="pr">' + e.w + '–' + e.l + '</span>' + pdelta(e), href, i + 1 > pTop ? 'xp' : '');
    });
    var partnersCard = prow ? '<div class="card pc-list"><div class="pg"><div class="ct">Partners' + tog('p', D.P.length, pTop, 1) + '</div>' + QD + prow + '</div></div>' : '';
    out.dc = teamsCard + partnersCard;
    // phone: one Teams | Partners card; collapsed teams = this season's only (Shirin, 2026-12-02)
    var mtrows = T.map(function (x, i) {
      var hid = gcls(x, i);
      var short = x.cur ? (x.mx ? mxLab(x, 0) : x.l) : x.s;  // the heading already says "Fall teams"; older rows say their season
      var tri = function (v) { return v === 'Tri-Level' ? '<span class="tlf">Tri-Level</span><span class="tls">Tri</span>' : esc(v); };
      var labH = '<span class="lc">' + tri(short) + '</span><span class="le">' + tri(x.s) + '</span>';
      var nm = x.th ? '<a href="' + x.th + '">' + esc(x.nm) + '</a>' : esc(x.nm);
      return mxHead(i) + hr('<span class="tl">' + labH + '</span><span class="tc">' + x.chip + '</span><span>' + nm + '</span><span class="tr">' + (x.rec ? wl(x.rec) : '') + '</span>', x.th, hid);
    }).join('');
    // expanded, the list is every team of the year, so the title names the year: "2026 teams" (Shirin, 2026-12-08)
    var tTitle = '<span class="hd"><span class="lc">' + esc(title(curSeason)) + ' teams</span><span class="le">' + esc(cy) + ' teams</span>' + tog('t', T.length, nCur) + '</span>';
    var mTeams = nCur > 0 ? '<div class="mtg">' + tTitle + mtrows + rgHead + rgRows() + '</div>'
      : RG.length ? '<div class="mtg"><span class="hd">Registering</span>' + rgRows() + '</div>' : '';
    var pTitle = '<span class="hd">Partners' + tog('p', D.P.length, pTop) + '</span>' + QD;
    var mParts = mprow ? '<div class="mpl">' + pTitle + mprow + '</div>' : '';
    out.mc = (mTeams || mParts) ? '<div class="card mtp' + (mTeams && mParts ? '' : ' one') + '">' + mTeams + (mTeams && mParts ? '<span class="mdiv"></span>' : '') + mParts + '</div>' : '';

    // ---- matches
    var nm0 = D.nm || '', meLab = nm0.split(/\s+/).filter(Boolean).length ? esc(nm0.split(/\s+/).filter(Boolean)[0]) : 'Me';
    out.tb = D.R.map(function (r) {
      var wko = r.k && !r.nw, ls = lineShort(r.n), sg = !r.x && r.sg, q = sg || r.q, mixed = r.x, lg = r.l || '';
      var dlt = q && !wko ? delta(q[1] - q[0]) : '';
      var before = q && !wko ? fx(q[0], 2) : '';  // going in, like partners and opponents (Shirin, 2026-12-02)
      // everyone's NTRP at the time, in their gender's ink, then the line's rating and its change: "3.5c · 4.02"
      // (Shirin, 2026-12-24); either one shows alone when the other isn't known
      function rates(u, rt, sgl, d) {
        var ink = u && ratingInk(u[0], u[1]);
        var nt = u ? '<span class="nt"' + (ink ? ' style="color:' + ink + '"' : '') + '>' + esc(u[0]) + '</span>' : '';
        if (!nt && !rt) return '';
        return ' <span class="rp">' + nt + (nt && rt ? '<span class="nts"> · </span>' : '') +
          (rt ? '<span class="rt' + (sgl ? ' rs' : '') + '">' + esc(rt) + '</span>' + (d ? '<span class="pd">' + d + '</span>' : '') : '') + '</span>';
      }
      // mixed lines with mxQ show it like any other line (Shirin, 2026-12-10); older ones show the NTRP alone
      var mxq = mixed && q;
      if (mixed && !wko && !mxq) { before = ''; dlt = ''; }
      var post = POSTSEASON[lg], lgh;
      if (post) {
        lgh = esc(lg) + (r.ls ? '<span class="lg2">' + esc(r.ls) + '</span>' : '');
      } else {
        var lhref = leagueHref(r.mh);
        var sh = { Weekday: 'Wkday', 'Tri-Level': 'Tri' }[lg];  // phones show the short league word (Shirin, 2026-12-02)
        var lgd = lg;
        if (mixed) {  // mixed lines say Mixed: "Mixed Tri" / "Mixed 40+", "Mixed" on phones (Shirin, 2026-12-03)
          lgd = lg === 'Tri-Level' ? 'Mixed Tri' : (!lg || SEASONS[lg] || lg === 'Mixed' || lg === '18+') ? 'Mixed' : lg.indexOf('Mixed') === 0 ? lg : 'Mixed ' + lg;
          // phones keep the age group, not the word Mixed: the level chip already says mixed (Shirin, 2026-12-16)
          sh = lgd !== 'Mixed' ? lgd.replace(/^Mixed\s+/, '') : null;
        }
        var lgt = sh ? '<span class="lgf">' + esc(lgd) + '</span><span class="lgs">' + esc(sh) + '</span>' : esc(lgd);
        lgh = lhref ? '<a href="' + lhref + '">' + lgt + '</a>' : lgt;
      }
      function names(side, us, sgl) {  // sgl: singles ratings on a singles line, [going in, after] per player
        return (side || []).map(function (s, i) {
          var p = person(s[0]), rt = s[1], d = rt ? s[2] : null, one = (sgl || [])[i];
          if (one) { rt = fx(one[0], 2); d = one[1] - one[0]; }
          return '<span class="pn">' + nameLink(p) +
            dqWord(s[3]) +
            rates((us || [])[i], rt, one, wko || d == null ? '' : delta(d)) + '</span>';
        }).join('');
      }
      function nameLink(p) {
        var lab = '<span class="fn">' + esc(p.n) + '</span><span class="sn">' + esc(shortName(p.n)) + '</span>';
        return p.h ? '<a href="' + esc(p.h) + '">' + lab + '</a>' : lab;
      }
      // "me line" (Shirin, 2026-12-02): the player's own going-in shIQ and change sit above the partner
      var meDq = dqWord(r.md);
      // it always shows, rating and change only when known: a match newer than the last ratings run has neither
      // (Shirin, 2026-12-08); on a default, only the side that showed up gets it (2026-12-03)
      var me = (wko && r.o && !before && !meDq) ? '' : '<span class="pn me"><span class="mel">' + meLab + '</span>' + meDq +
        rates(r.mu, before, sg, dlt) + '</span>';
      var partner = me + (names(r.p, r.pu) || (me ? '' : '<span class="mut">—</span>'));
      var opps = names(r.o, r.ou, r.os);
      var mth = teamHref(r.mh), oth = teamHref(r.oh);
      var mytH = mth ? '<a class="tm" href="' + mth + '">' + esc(r.mt) + '</a>' : '<span class="tm">' + esc(r.mt) + '</span>';
      var optH = oth ? '<a class="tm" href="' + oth + '">' + esc(r.ot) + '</a>' : '<span class="tm">' + esc(r.ot) + '</span>';
      // a default line reads like the match page (Shirin, 2026-12-03): the real score, a grey italic "default"
      var sc = r.s ? score(r.s, !!r.w, r.tm) : '<em class="dfm">default</em>';
      // winner missing on the scorecard (NorCal area playoffs): the sets as printed, no win/loss color
      if (r.nw) sc = String(r.s).split(/\s+/).filter(Boolean).map(function (x) { return '<span class="set">' + esc(x) + '</span>'; }).join('');
      // awarded to the side that lost on court: the score stays as played, in the official winner's or loser's color
      var over = r.aw != null && r.aw !== r.w && r.s;
      if (over) sc = flat(r.s, r.w, r.aw);
      // the losing side retired (Shirin, 2026-12-14): the partial score keeps the win/loss color on every set so it's
      // clear who won, and a grey italic "retired" sits next to the TEAM that retired the line (the data doesn't say
      // which player stopped)
      if (r.rt) {
        sc = flat(r.s, r.w, r.aw != null ? r.aw : r.w);
        var retT = function (href, name) { return '<span class="tm tmr">' + (href ? '<a href="' + href + '">' + esc(name) + '</a>' : esc(name)) + ' <em class="dfm">retired</em></span>'; };
        if (r.w) optH = retT(oth, r.ot); else mytH = retT(mth, r.mt);
      }
      if (wko && !r.o) opps = '<span class="pn"><em class="dfm">default</em></span>';
      else if (wko && !r.p && ls.charAt(0) === 'D') partner = me + '<span class="pn"><em class="dfm">default</em></span>';
      var mhref = r.u ? ROOT + 'match.html?st=' + r.u[0] + '&y=' + r.u[1] + '&s=' + r.u[2] + '&m=' + esc(r.m) : null;
      // this side's chance going in, arrow toward the winner (Shirin's W1, 2026-12-19)
      // (on profiles this runs before site.js: site.js draws it from data-wc)
      if (mhref) sc = '<a class="scl" href="' + mhref + '">' + sc + '</a>';
      if (over) sc += '<span class="ovr">overturned</span>';
      if (r.c != null && !wko && !r.nw) {
        var won = !!(r.aw != null ? r.aw : r.w), wc = won ? r.c : 100 - r.c, muh = muHref(r);
        sc += (muh ? '<a class="oddl" href="' + esc(muh) + '">' : '') + (window.TM && TM.winTag ? '<span class="wfr">' + TM.winTag(wc, won, !!over) + '</span>' : '<span class="wfr" data-wc="' + wc + '" data-wl="' + (won ? 1 : 0) + (over ? '" data-wp="1' : '') + '"></span>') + (muh ? '</a>' : '');
      }
      // ratings in color: mixed purple, doubles pink or blue, singles ratings (r.sg, r.os) the same with a soft wash (Shirin, 2026-12-23)
      var qk = mixed ? 'q-x' : g === 'M' ? 'q-m' : 'q-w';
      var cls = [post && 'post', wko && 'wko', qk].filter(Boolean).join(' ');
      // the level chip opens its league, as chips do elsewhere; phones hide the League column, so it's their only way there
      // (Shirin, 2026-12-30)
      var lvh = leagueHref(r.mh) || leagueHref(r.oh);
      var lvTxt = r.v, lvHtml = lvChip(r.v, mixed ? 'X' : g, lvh);
      if (lg === 'Tri-Level' && r.fn && r.fn.length > 1) {
        // a Tri-Level line shows the whole flight's range ("3.5–4.5", "6.0–8.0"), like the Leagues page
        // (Shirin, 2026-12-03 for mixed; 2026-12-04 for women's and men's too)
        lvTxt = r.fn[0] + '–' + r.fn[r.fn.length - 1];
        lvHtml = triChip(r.fn[0], r.fn[r.fn.length - 1], r.fn[r.fn.length >> 1], mixed ? 'X' : g, lvh);
      }
      return '<tr data-y="' + year(r.d) + '" data-lv="' + esc(lvTxt) + '" data-lg="' + esc(lg + (r.ls ? ' ' + r.ls : '')) + '" ' +
        'data-ln="' + esc(ls) + '" data-pt="' + esc(r.pt) + '"' + (mixed ? ' data-x="1"' : '') + (q && !wko ? ' data-d="' + fx(q[1] - q[0], 4) + '"' : '') +
        ' data-w="' + (wko || r.dq || r.nw ? '' : (r.w ? 1 : 0)) + '"' + (cls ? ' class="' + cls + '"' : '') + '>' +
        '<td class="c-date">' + esc(mdy(r.d)) + '</td><td class="c-lv">' + lvHtml + '</td><td class="c-lg">' + lgh + '</td>' +
        '<td class="c-line"><span class="ln ln-' + esc(ls) + '">' + esc(ls) + '</span></td>' +
        '<td class="c-pt">' + partner + mytH + '</td><td class="c-sc">' + sc + '</td><td class="c-op">' + opps + optH + '</td></tr>';
    }).join('');
    return out;
  }

  return render;
  }
  window.TMPV = function (D, root) { return make(D, root)(); };
  var D, pd = document.getElementById('pd');
  if (!pd) return;
  try { D = JSON.parse(pd.textContent); } catch (e) { return; }
  function fill(out) {
    Array.prototype.forEach.call(document.querySelectorAll('[data-pv]'), function (el) {
      var k = el.getAttribute('data-pv');
      if (k === 'tb') { el.removeAttribute('data-pv'); el.innerHTML = out.tb || ''; return; }
      if (out[k]) el.insertAdjacentHTML('beforebegin', out[k]);
      el.parentNode.removeChild(el);
    });
  }
  // January: the header record covers the past 12 months, so nobody drops to 1–0 after one match; from February 1 it
  // is the new year's, as built (Shirin's J1, 2026-12-28). The Singles & Doubles page does the same (site.js, xp12)
  function january() {
    var t = new Date(); if (t.getMonth() !== 0) return;
    var since = (t.getFullYear() - 1) * 10000 + 100 + t.getDate(), all = [0, 0], by = { Singles: [0, 0], Doubles: [0, 0] };
    (D.R || []).forEach(function (r) {
      var m = /^(\d+)\/(\d+)\/(\d{4})/.exec(r.d || '');
      if (!m || r.k || r.dq || r.nw || +m[3] * 10000 + +m[1] * 100 + +m[2] < since) return;
      var i = r.w ? 0 : 1; all[i]++; by[/singles/i.test(r.n) ? 'Singles' : 'Doubles'][i]++;
    });
    if (!(all[0] + all[1])) return;  // nothing in the past year: the last year they played stays
    function n(k) { return by[k][0] + by[k][1]; }
    Array.prototype.forEach.call(document.querySelectorAll('.msum'), function (card) {
      var mc = Array.prototype.filter.call(card.querySelectorAll('.mc'), function (c) { return /^20\d\d$/.test(c.querySelector('.l').textContent); })[0];
      if (!mc) return;
      var s = mc.querySelector('.s'), was = /^(Singles|Doubles) \d/.exec(s.textContent), a = s.querySelector('a');
      // the aside is the same kind as the rating's: doubles when the singles rating leads
      var k = was ? was[1] : card.querySelector('.v .rq.rs') ? 'Doubles' : 'Singles';
      mc.querySelector('.l').textContent = 'Past 12 mo.';
      mc.querySelector('.v').textContent = all[0] + '–' + all[1];
      if (!n('Singles') || !n('Doubles')) { s.textContent = n('Singles') ? 'No doubles' : 'No singles'; return; }
      var href = a ? a.getAttribute('href').replace(/([#&])y=\d+/, '$1y=12') : D.xw ? '../../explorer.html?st=' + D.xw[0] + '#' + new URLSearchParams({ y: '12', v: k === 'Singles' ? 'sg' : 'db', 'with': D.xw[1] }) : '';
      var t2 = k + ' ' + by[k][0] + '–' + by[k][1];
      if (!href) { s.textContent = t2; return; }
      a = document.createElement('a'); a.className = 'sdl'; a.href = href.replace(/([#&]v=)\w+/, '$1' + (k === 'Singles' ? 'sg' : 'db')); a.textContent = t2;
      s.textContent = ''; s.appendChild(a);
    });
  }
  try { january(); } catch (e) { if (window.console) console.error(e); }
  try {
    fill(make(D, '../../')());
  } catch (e) {
    // a broken render still leaves the header and summary card; the table says so instead of sitting empty
    try { fill({ tb: '<tr><td colspan="7" class="mut">Matches didn’t load. Try reloading the page.</td></tr>' }); } catch (e2) {}
    if (window.console) console.error(e);
  }
})();
