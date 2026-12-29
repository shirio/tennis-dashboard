// an element's font for canvas measuring: the computed "font" shorthand is empty when digits are fixed-width
// (tabular-nums can't be written in it), and the canvas would quietly measure in 10px sans-serif (2026-12-24)
function fontOf(el) { var c = getComputedStyle(el); return [c.fontStyle, c.fontWeight, c.fontSize, c.fontFamily].join(' '); }

// Player page: filter pills (each option shows its record), Columns menu,
// match count, playoff-run corners. Rows carry data-y / lv / lg / ln / pt / w.
(function () {
  var TM = window.TM, esc = TM.esc;
  var tbody = document.querySelector('table.pm tbody');
  if (!tbody) return;
  var rows = Array.prototype.slice.call(tbody.rows);
  var F = { y: '', lv: '', lg: '', ln: '', pt: '' };
  var CHEV = function (c) { return '<svg width="9" height="9" viewBox="0 0 10 10" aria-hidden="true"><path d="M2 3.5l3 3 3-3" stroke="' + c + '" stroke-width="1.5" fill="none"/></svg>'; };

  // partner labels from the rows themselves
  var ptName = { S: 'Singles' };
  rows.forEach(function (r) {
    var k = r.dataset.pt;
    if (k && !ptName[k]) {
      var a = r.querySelectorAll('.c-pt .pn .fn');
      ptName[k] = Array.prototype.map.call(a, function (x) { return x.textContent; }).join(' / ') || k;
    }
  });

  // search text per row: partner names, own team, opponent names, opponent team
  function txt(r, sel) { return Array.prototype.map.call(r.querySelectorAll(sel), function (x) { return x.textContent.trim(); }); }
  rows.forEach(function (r) {
    r._s = { pt: txt(r, '.c-pt .pn .fn'), tm: txt(r, '.c-pt .tm'), op: txt(r, '.c-op .pn .fn'), ot: txt(r, '.c-op .tm') };
  });
  var Q = '';
  function hits(r) {
    var out = {};
    ['pt', 'tm', 'op', 'ot'].forEach(function (k) {
      var m = r._s[k].filter(function (s) { return TM.fold(s).indexOf(Q) >= 0; });
      if (m.length) out[k] = m;
    });
    return out;
  }
  function lineMatch(r, v) {
    if (!v) return true;
    if (v === 'S' || v === 'D') return r.dataset.ln.charAt(0) === v;
    return r.dataset.ln === v;
  }
  // a row's League filter values: its own league word, plus Mixed for every mixed line, so Mixed Tri shows under both
  // Mixed and Tri-Level (Shirin, 2026-12-10)
  function lgKeys(r) { var k = r.dataset.lg.split(' ')[0]; return r.dataset.x && k !== 'Mixed' ? [k, 'Mixed'] : [k]; }
  function pass(r, skip) {
    if (Q && skip !== 'q') { var h = hits(r); if (!Object.keys(h).length) return false; }
    for (var k in F) {
      if (k === skip || !F[k]) continue;
      if (k === 'ln') { if (!lineMatch(r, F.ln)) return false; }
      else if (k === 'lg') { if (lgKeys(r).indexOf(F.lg) < 0) return false; }
      else if (r.dataset[k] !== F[k]) return false;
    }
    return true;
  }
  function rec(list) {
    var w = 0, l = 0;
    list.forEach(function (r) { if (r.dataset.w === '1') w++; else if (r.dataset.w === '0') l++; });
    return w + '–' + l;
  }
  function opts(key) {
    var base = rows.filter(function (r) { return pass(r, key); });
    var seen = {}, out = [];
    base.forEach(function (r) {
      (key === 'lg' ? lgKeys(r) : [r.dataset[key]]).forEach(function (v) { if (v && !seen[v]) { seen[v] = 1; out.push(v); } });
    });
    if (key === 'lv') out.sort(function (a, b) { return parseFloat(a) - parseFloat(b); });
    if (key === 'y') out.sort().reverse();
    var items = out.map(function (v) {
      return { v: v, label: key === 'lv' ? TM.lvChip(v, document.body.dataset.g || 'W') : key === 'pt' ? esc(ptName[v] || v) : esc(v),
        rec: rec(base.filter(function (r) { return key === 'lg' ? lgKeys(r).indexOf(v) >= 0 : r.dataset[key] === v; })) };
    });
    if (key === 'ln') {
      var order = ['S1', 'S2', 'S3', 'D1', 'D2', 'D3', 'D4', 'D5'];
      items.sort(function (a, b) { return order.indexOf(a.v) - order.indexOf(b.v); });
      items = items.map(function (it) { return { v: it.v, label: TM.lnChip(it.v), rec: it.rec }; });
      var s = base.filter(function (r) { return r.dataset.ln.charAt(0) === 'S'; });
      var d = base.filter(function (r) { return r.dataset.ln.charAt(0) === 'D'; });
      var pre = [];
      if (s.length) pre.push({ v: 'S', label: 'Singles', rec: rec(s) });
      if (d.length) pre.push({ v: 'D', label: 'Doubles', rec: rec(d) });
      items = pre.concat(pre.length && items.length ? [{ hr: 1 }] : [], items);
    }
    if (key === 'pt') {
      // same order as the Partners card: singles last, then most matches, most wins, name (Shirin, 2026-12-02)
      var cnt = {};
      base.forEach(function (r) {
        if (r.dataset.w === '') return;  // defaults and DQ lines aren't in the record
        var c = cnt[r.dataset.pt] = cnt[r.dataset.pt] || [0, 0, 0]; c[0]++; if (r.dataset.w === '1') c[1]++; c[2] += +(r.dataset.d || 0);
      });
      items.sort(function (a, b) {
        var ca = cnt[a.v] || [0, 0, 0], cb = cnt[b.v] || [0, 0, 0];
        return (a.v === 'S') - (b.v === 'S') || cb[0] - ca[0] || cb[1] - ca[1] || Math.round(cb[2] * 100) - Math.round(ca[2] * 100) ||
          String(ptName[a.v] || a.v).localeCompare(String(ptName[b.v] || b.v));
      });
    }
    return { all: rec(base), items: items };
  }
  var LAB = { y: ['Year', 'All years'], lv: ['Level', 'All levels'], lg: ['League', 'All leagues'], ln: ['Line', 'All lines'], pt: ['Partner', 'All partners'] };
  var nav = document.getElementById('pf');
  function render() {
    var html = '';
    ['y', 'lv', 'lg', 'ln', 'pt'].forEach(function (k) {
      var o = opts(k);
      if (o.items.filter(function (i) { return !i.hr; }).length < 2 && !F[k]) return;
      var on = !!F[k];
      var label = on ? (k === 'pt' ? (ptName[F[k]] || F[k]) : k === 'ln' ? ({ S: 'Singles', D: 'Doubles' }[F[k]] || F[k]) : F[k]) : LAB[k][0];
      var menu = '<span class="menu" hidden><button type="button" data-k="' + k + '" data-v=""' + (on ? '' : ' class="on"') + '><span>' + LAB[k][1] + '</span><span>' + o.all + '</span></button>' +
        o.items.map(function (it) {
          return it.hr ? '<hr>' : '<button type="button" data-k="' + k + '" data-v="' + esc(it.v) + '"' + (F[k] === it.v ? ' class="on"' : '') + '><span>' + it.label + '</span><span class="rv">' + it.rec + '</span></button>';
        }).join('') + '</span>';
      html += '<span class="pill' + (on ? ' on' : '') + '" data-menu="1" role="button" tabindex="0">' + esc(label) + ' ' + CHEV(on ? '#FFFFFF' : '#A84C1C') + menu + '</span>';
    });
    nav.innerHTML = html;
    var vis = rows.filter(function (r) { return pass(r); });
    rows.forEach(function (r) { r.hidden = vis.indexOf(r) < 0; });
    var c = document.getElementById('cnt');
    if (c) c.innerHTML = rec(vis) + phrase(vis);
    // playoff runs: one continuous wash with rounded outer corners
    // search matches get an accent wash on the matched letters (names and teams)
    rows.forEach(function (r) {
      if (!Q && !r._hl) return;
      r._hl = false;
      r.querySelectorAll('.c-pt .pn .fn, .c-pt .pn .sn, .c-pt .tm, .c-op .pn .fn, .c-op .pn .sn, .c-op .tm').forEach(function (el) {
        if (TM.hl(el, r.hidden ? '' : Q)) r._hl = true;
      });
    });
    alignHeads();
    vis.forEach(function (r, i) {
      var p = r.classList.contains('post');
      r.classList.toggle('pf', p && !(vis[i - 1] && vis[i - 1].classList.contains('post')));
      r.classList.toggle('po-l', p && !(vis[i + 1] && vis[i + 1].classList.contains('post')));
    });
  }

  // Short headers sit centered over the ink of the cells below them (Date, Level, League, Line,
  // Score), and shIQ over its change + value pair. Partner / Opponents stay left-aligned.
  function textNodes(el) {
    var w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), n, out = [];
    while ((n = w.nextNode())) { if (n.data.trim()) out.push(n); }
    return out;
  }
  function inkX(cells, whole) {
    var lo = Infinity, hi = -Infinity, rg = document.createRange();
    for (var i = 0; i < cells.length; i++) {
      var c = cells[i];
      if (!c.offsetParent || !c.textContent.trim()) continue;
      // whole: measure the cell's text too, not just its child elements (League: "Sectionals" is a bare text node)
      // (text nodes only: the block-level 40+ line's own box is as wide as the cell)
      var kids = !whole ? (c.children.length ? c.children : [c]) : textNodes(c);
      for (var j = 0; j < kids.length; j++) {
        rg.selectNodeContents(kids[j]);
        var rs = rg.getClientRects();
        for (var k = 0; k < rs.length; k++) { if (rs[k].width) { lo = Math.min(lo, rs[k].left); hi = Math.max(hi, rs[k].right); } }
      }
    }
    return lo < hi ? [lo, hi] : null;
  }
  var LG_SHORT = { Sectionals: 'Sec', Districts: 'Dist', Regionals: 'Reg', Nationals: 'Nat' };
  function lgText(td) {
    var w = document.createTreeWalker(td, NodeFilter.SHOW_TEXT), n;
    while ((n = w.nextNode())) { if (n.data.trim()) return n; }
    return null;
  }
  function lgLabels(tds, short) {
    tds.forEach(function (td) {
      var n = lgText(td); if (!n) return;
      if (!td.dataset.full) { var k = n.data.trim(); if (!LG_SHORT[k]) return; td.dataset.full = k; }
      n.data = short ? LG_SHORT[td.dataset.full] : td.dataset.full;
    });
  }
  function squeezed(t, vis) {
    // how far each other cell's text ink runs past its own box, before vs after widening League
    var out = {}, rg = document.createRange(), k = 0;
    for (var i = 0; i < vis.length; i++) {
      var tds = vis[i].querySelectorAll('td');
      for (var j = 0; j < tds.length; j++, k++) {
        var c = tds[j];
        if (!c.offsetParent || c.classList.contains('c-lg')) continue;
        var box = c.getBoundingClientRect();
        rg.selectNodeContents(c);
        var rs = rg.getClientRects();
        for (var m = 0; m < rs.length; m++) {
          if (rs[m].width) out[k] = Math.max(out[k] || 0, rs[m].right - box.right, box.left - rs[m].left);
        }
      }
    }
    return out;
  }
  // phones: Partner is only as wide as its widest line (a long name drops its rating underneath), Opponents take what
  // a name with its rating needs, and Score gets the rest, so it sits evenly between the two (Shirin, 2026-12-23)
  var bcv = document.createElement('canvas').getContext('2d');
  function balance(t, vis, sch) {
    var pt = t.querySelector('th.c-pt'), op = t.querySelector('th.c-op');
    if (!pt || !op || !sch) return;
    if (window.matchMedia('(max-width: 760px)').matches && pt.offsetParent && op.offsetParent && sch.offsetParent) {
      var fonts = {};
      var wide = function (el) {
        var k = el.className + '|' + el.parentNode.className; bcv.font = fonts[k] || (fonts[k] = fontOf(el));
        return bcv.measureText(el.textContent).width;
      };
      var most = function (cls, oneLine, wrapped) {
        var w = 0;
        vis.forEach(function (r) {
          r.querySelectorAll('td.' + cls + ' .pn').forEach(function (p) {
            var nm = p.querySelector('.sn') || p.querySelector('.mel') || p, rp = p.querySelector('.rp'), rw = rp ? rp.getBoundingClientRect().width : 0;
            var one = !wrapped && (oneLine || p.classList.contains('me'));
            w = Math.max(w, one ? wide(nm) + (rw ? rw + 6 : 0) : Math.max(wide(nm), rw));
          });
          r.querySelectorAll('td.' + cls + ' .tm').forEach(function (m) { w = Math.max(w, wide(m)); });
        });
        var cs = getComputedStyle(t.querySelector('td.' + cls));
        return Math.ceil(w + parseFloat(cs.paddingLeft) + parseFloat(cs.paddingRight)) + 2;
      };
      var pw = pt.getBoundingClientRect().width, all = pw + op.getBoundingClientRect().width;
      var a = most('c-pt');
      if (a > pw) a = Math.min(most('c-pt', false, true), pw);  // the player's own rating has to drop under too
      var b = Math.min(most('c-op', true), all - a), sw = sch.getBoundingClientRect().width;
      pt.style.width = a + 'px'; op.style.width = b + 'px'; sch.style.width = sw + all - a - b + 'px';
    }
    if (window.TM && TM.evenRows) TM.evenRows();
  }
  function alignHeads() {
    var t = document.querySelector('table.pm');
    if (!t || !t.offsetParent) return;
    var vis = rows.filter(function (r) { return !r.hidden; }).slice(0, 150);
    function cells(cls) { return vis.map(function (r) { return r.querySelector('td.' + cls); }).filter(Boolean); }
    ['c-pt', 'c-op', 'c-sc'].forEach(function (c) { var h = t.querySelector('th.' + c); if (h) h.style.width = ''; });
    // phones: League is only as wide as its widest word (Wkday, Districts...), not an even share (Shirin, 2026-12-02)
    var lgh = t.querySelector('th.c-lg');
    if (lgh) {
      lgh.style.width = '';
      if (window.matchMedia('(max-width: 760px)').matches && lgh.offsetParent) {
        // every visible row, not just the first 150, and the cell's own padding, so a long word
        // (Sectionals) never spills past its column (Shirin, 2026-12-02)
        var all = rows.filter(function (r) { return !r.hidden; }).map(function (r) { return r.querySelector('td.c-lg'); }).filter(Boolean);
        var fit = function () {
          var li = inkX(all, true), pcs = getComputedStyle(lgh);
          lgh.style.width = li ? Math.ceil(li[1] - li[0] + parseFloat(pcs.paddingLeft) + parseFloat(pcs.paddingRight) + 5) + 'px' : '';
        };
        // full words unless they squeeze another column past its edge; then Sec, Dist, Nat (Shirin, 2026-12-02)
        lgLabels(all, true); fit();
        var base = squeezed(t, vis);
        lgLabels(all, false); fit();
        var now = squeezed(t, vis);
        // any cell that spills (or spills further) with full words -> short words
        if (Object.keys(now).some(function (k) { return now[k] > Math.max(0, base[k] || 0) + 1; })) { lgLabels(all, true); fit(); }
      }
    } else lgLabels(Array.prototype.slice.call(t.querySelectorAll('td.c-lg')), false);
    // phones: Score is at least as wide as its widest result (a defaulted line's "default"), so nothing
    // spills into Opponents and every chip and result shares one centre line (Shirin, 2026-12-03)
    var sch = t.querySelector('th.c-sc');
    if (sch) {
      sch.style.width = '';
      if (window.matchMedia('(max-width: 760px)').matches && sch.offsetParent) {
        var scs = rows.filter(function (r) { return !r.hidden; }).map(function (r) { return r.querySelector('td.c-sc'); }).filter(Boolean);
        var si = inkX(scs, true), scc = getComputedStyle(sch);
        var need = si ? Math.ceil(si[1] - si[0] + parseFloat(scc.paddingLeft) + parseFloat(scc.paddingRight) + 5) : 0;
        if (need > sch.getBoundingClientRect().width) sch.style.width = need + 'px';
      }
    }
    balance(t, vis, sch);
    [['c-date'], ['c-lv'], ['c-lg'], ['c-line'], ['c-sc']].forEach(function (g) {
      var th = t.querySelector('th.' + g[0] + ' .hl');
      if (g[0] === 'c-sq' && t.classList.contains('no-c-sq')) th = t.querySelector('th.c-dl .hl2');
      if (!th || !th.offsetParent) return;
      var cs = []; g.forEach(function (c) { cs = cs.concat(cells(c)); });
      th.style.transform = '';
      var ink = inkX(cs);
      if (!ink) return;
      var r = th.getBoundingClientRect();
      th.style.transform = 'translateX(' + Math.round((ink[0] + ink[1]) / 2 - (r.left + r.width / 2)) + 'px)';
    });
  }
  window.addEventListener('resize', function () { clearTimeout(alignHeads.t); alignHeads.t = setTimeout(alignHeads, 120); });
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(alignHeads);
  // The record reads the filters back: "15–13 in Weekday 2026 at 3.0 with Margaret Bruno vs DTC2"
  function phrase(vis) {
    var p = [], when = [F.lg, F.y].filter(Boolean).join(' ');
    if (when) p.push('in ' + esc(when));
    var at = [F.lv, F.ln && F.ln.length > 1 ? F.ln : ''].filter(Boolean).join(' ');
    if (at) p.push('at ' + esc(at));
    if (F.ln === 'S' || F.ln === 'D') p.push('in ' + (F.ln === 'S' ? 'singles' : 'doubles'));
    if (F.pt) p.push(F.pt === 'S' ? 'in singles' : 'with <b>' + esc(ptName[F.pt] || F.pt) + '</b>');
    // the search never adds words to the record line (Shirin, 2026-12-02)
    return p.length ? ' ' + p.join(' ') : '';
  }
  (function () {
    var q = document.getElementById('mq'), x = document.getElementById('mqx');
    if (!q) return;
    q.addEventListener('input', function () { Q = TM.fold(q.value.trim()); x.hidden = !q.value; render(); });
    x.addEventListener('click', function () { q.value = ''; Q = ''; x.hidden = true; render(); q.focus(); });
  })();
  nav.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-k]');
    if (!b) return;
    e.stopPropagation();
    F[b.dataset.k] = b.dataset.v;
    render();
  });
  render();

  // Columns menu
  var COLS = [['c-lv', 'Level'], ['c-lg', 'League'], ['c-line', 'Line'], ['c-pt', 'Partner'], ['c-op', 'Opponents']];
  var table = document.querySelector('table.pm');
  var hidden = {};
  try { hidden = JSON.parse(localStorage.getItem('tmCols1')) || {}; } catch (e) {}
  var cm = document.getElementById('colmenu'), cb = document.getElementById('colbtn');
  // Phones start with Level, League and the shIQ columns off; a choice made
  // in the menu wins on any screen, so the ticks always match what shows.
  var PHONE_OFF = {'c-lg': 1};  // Level is on by default everywhere; on phones it shows under the league, or under the date when League is off
  function off(k) {
    if (k in hidden) return !!hidden[k];
    return !!PHONE_OFF[k] && window.matchMedia('(max-width: 760px)').matches;
  }
  function applyCols() {
    COLS.forEach(function (c) { table.classList.toggle('no-' + c[0], off(c[0])); });
    if (TM.fitPins) setTimeout(TM.fitPins, 0);
    cm.innerHTML = COLS.map(function (c) {
      return '<button type="button" data-col="' + c[0] + '"><span>' + c[1] + '</span><span>' + (off(c[0]) ? '' : '✓') + '</span></button>';
    }).join('');
  }
  applyCols();
  alignHeads();
  cb.addEventListener('click', function (e) { e.stopPropagation(); cm.hidden = !cm.hidden; if (!cm.hidden) TM.fitMenu(cm); });
  cm.addEventListener('click', function (e) {
    var b = e.target.closest('button[data-col]');
    if (!b) return;
    e.stopPropagation();
    hidden[b.dataset.col] = !off(b.dataset.col);
    try { localStorage.setItem('tmCols1', JSON.stringify(hidden)); } catch (x) {}
    applyCols();
    alignHeads();
  });
  document.addEventListener('click', function (e) { if (!e.target.closest('.colw')) cm.hidden = true; });

  // follow star reflects this browser's saved follows
  var st = document.querySelector('.phd .star[data-follow]');
  if (st) {
    var item = JSON.parse(st.getAttribute('data-follow'));
    var tmp = document.createElement('span');
    tmp.innerHTML = TM.starButton(item, 24);
    st.replaceWith(tmp.firstChild);
  }
})();

// Phone Teams | Partners card: "All N" / "Show less" toggles (expanding reflows to one column),
// and partner names drop to initial + last name, then the rating, only when the card would overflow.
(function () {
  var card = document.querySelector('.mtp');
  if (!card) return;
  function fit() {
    card.classList.remove('short', 'nort', 'stack', 'trishort');
    if (!card.offsetParent) return;
    var over = function () { return card.scrollWidth > card.clientWidth + 1; };
    if (over() && card.querySelector('.tlf')) card.classList.add('trishort');  // "Tri-Level" squeezes the names: "Tri"
    if (over()) card.classList.add('short');
    // still too wide side by side (long team names): Teams on top, Partners below, full names again
    if (over()) { card.classList.remove('short'); card.classList.add('stack'); }
    if (over()) card.classList.add('short');
    if (over()) card.classList.add('nort');
  }
  card.addEventListener('click', function (e) {
    var b = e.target.closest('.seeall');
    if (!b) return;
    var cls = b.dataset.x === 't' ? 'allt' : 'allp', on = !card.classList.contains(cls);
    card.classList.toggle(cls, on);
    b.textContent = on ? 'Show less' : b.dataset.n;
    fit();
  });
  window.addEventListener('resize', fit);
  window.addEventListener('load', fit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  fit();
})();

// Whole-row click on list cards (Teams, Partners): the row goes to its own page (team, partner); links inside a row
// keep their own targets. Match rows have no row click: the score opens the match, the % opens Matchups (Shirin, 2026-12-23).
document.addEventListener('click', function (e) {
  var r = e.target.closest('.hr[data-href]');
  if (!r || e.target.closest('a, button')) return;
  if (window.getSelection && String(window.getSelection())) return;  // let people select text
  var h = r.getAttribute('data-href');
  if (e.metaKey || e.ctrlKey) window.open(h, '_blank'); else location.href = h;
});


// phone rating history: show the longest year graph that fits beside the name (Shirin, 2026-12-02)
(function () {
  var box = document.querySelector('.mhist'); if (!box) return;
  var vs = [].slice.call(box.querySelectorAll('.mhv')); if (vs.length < 2) return;
  function fit() {
    if (getComputedStyle(box).display === 'none') return;
    var hd = box.parentNode, who = hd.querySelector('.who'), h1 = who && who.querySelector('h1');
    var need = 0;
    // only the name sits beside the graph; the city line has its own row above (P3, 2026-12-23)
    if (h1) { var r = document.createRange(); r.selectNodeContents(h1); need = Math.min(r.getBoundingClientRect().width, hd.clientWidth * 0.55); }
    var cs = getComputedStyle(hd), avail = hd.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - need - 14;
    var pick = 0;
    vs.forEach(function (v, i) { var s = v.querySelector('svg'); if (s && +s.getAttribute('width') <= avail) pick = i; });
    vs.forEach(function (v, i) { v.hidden = i !== pick; });
  }
  fit(); window.addEventListener('resize', fit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
})();

// phones: the line chip sits on top of the score, like the match page cards, under one "Line & Score" title;
// desktop keeps separate Line and Score columns (Shirin, 2026-12-02)
(function () {
  var t = document.querySelector('table.pm');
  if (!t) return;
  var th = t.querySelector('th.c-sc');
  if (th && !th.querySelector('.hl-m')) th.insertAdjacentHTML('beforeend', '<span class="hl hl-m">Score</span>');
  t.querySelectorAll('tbody tr').forEach(function (r) {
    var ln = r.querySelector('td.c-line .ln'), sc = r.querySelector('td.c-sc');
    if (!ln || !sc || sc.querySelector('.sc-ln')) return;
    var c = ln.cloneNode(true); c.classList.add('sc-ln');
    var host = sc.querySelector('.scl') || sc;
    host.insertBefore(c, host.firstChild);
  });
})();

// Date column: this calendar year shows m/d, older years m/d over yyyy (Shirin, 2026-12-02); rows sort on data, not this text
(function () {
  var yy = String(new Date().getFullYear() % 100).padStart(2, '0');
  document.querySelectorAll('table.pm td.c-date').forEach(function (td) {
    var m = /^(\d+\/\d+)\/(\d\d)$/.exec(td.textContent.trim());
    var lv = td.parentNode.querySelector('td.c-lv .lv'), lt = lv ? lv.outerHTML.replace(/class="lv/, 'class="lv lvx') : '';
    // phones: the level sits under the date (and year) instead of in its own column (Shirin, 2026-12-02)
    if (m) td.innerHTML = '<span class="dt">' + m[1] + (m[2] === yy ? '' : '<span class="yy">20' + m[2] + '</span>') +
      (lt ? '<span class="dlv">' + lt + '</span>' : '') + '</span>';  // older years: m/d over a centered yyyy
    // phones: the level chip sits under the league name, since it describes the league (Shirin, 2026-12-10);
    // the copy under the date only shows when the League column is turned off
    var lg = td.parentNode.querySelector('td.c-lg');
    if (lt && lg && !lg.querySelector('.dlv')) lg.insertAdjacentHTML('beforeend', '<span class="dlv">' + lt + '</span>');
  });
  // a Tri-Level range chip ("6.0–8.0") is wider than a level: the Date cell drops its inset to fit it (2026-12-04)
  document.querySelectorAll('table.pm').forEach(function (t) { if (t.querySelector('td.c-date .lvt')) t.classList.add('rng'); });
})();

// partner and opponent cells: names from the top, the team line pinned to the bottom so both sides' team
// lines share one line (Shirin, 2026-12-02)
(function () {
  document.querySelectorAll('table.pm td.c-pt, table.pm td.c-op').forEach(function (td) {
    if (td.firstElementChild && td.firstElementChild.classList.contains('cw')) return;
    var w = document.createElement('div'); w.className = 'cw';
    while (td.firstChild) w.appendChild(td.firstChild);
    td.appendChild(w);
  });
  // Each side is a tight stack (names, then team) centered in the row. The shorter side gets padded on top
  // to the taller side's height so both team lines share a line; a stack is never stretched open.
  var busy = false;
  // phones: each partner/opponent shows their full name when it fits on its line with the rating and change, else
  // initial + last name; decided per name, from the column widths the short names give (Shirin, 2026-12-04)
  var cv = document.createElement('canvas').getContext('2d'), phone = window.matchMedia('(max-width: 760px)');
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
      var full = cv.measureText(fn.textContent).width, sp = cv.measureText(' ').width, ex = 0;
      [p.querySelector('.rp'), p.querySelector('.dqt')].forEach(function (x) { if (x) ex += sp + x.getBoundingClientRect().width; });
      // when even the short name can't share a line with the ratings they drop under it, which leaves the line free
      // for the full name (Shirin, 2026-12-24)
      var under = !p.querySelector('.dqt') && cv.measureText(sn.textContent).width + ex > avail - 4;
      // a short name that alone is still wider than its column (S. LaGrange-Miranda) may break after its hyphen,
      // so it never runs into the score (2026-12-10)
      todo.push([p, full + (under ? 0 : ex) <= avail - 4, cv.measureText(sn.textContent).width > avail - 1]);
    });
    todo.forEach(function (t) {
      t[0].classList.toggle('full', t[1]);
      t[0].classList.toggle('wr', !t[1] && t[2]);
      if (t[2]) { var sn = t[0].querySelector('.sn'); sn.textContent = sn.textContent.replace(/^(\S+) /, '$1\u00A0'); }
    });
  }
  if (window.TM) window.TM.fitNames = names;
  function even() {
    busy = false;
    names();
    document.querySelectorAll('table.pm tbody tr').forEach(function (tr) {
      if (!tr.offsetParent) return;
      var cs = tr.querySelectorAll('td.c-pt > .cw, td.c-op > .cw');
      if (cs.length < 2) return;
      var h = 0;
      cs.forEach(function (c) { c.style.minHeight = ''; h = Math.max(h, c.offsetHeight); });
      cs.forEach(function (c) { c.style.minHeight = h + 'px'; });
    });
  }
  function later() { if (!busy) { busy = true; requestAnimationFrame(even); } }
  if (window.TM) window.TM.evenRows = later;
  even();
  window.addEventListener('resize', later);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(later);
  if (window.ResizeObserver) document.querySelectorAll('table.pm').forEach(function (t) {
    var w0 = 0, h0 = 0;
    new ResizeObserver(function (es) { var r = es[0].contentRect;
      if (Math.abs(r.width - w0) > 1 || Math.abs(r.height - h0) > 40) { w0 = r.width; h0 = r.height; later(); } }).observe(t);
  });
})();

// phone: the Matches search moves beside the title; desktop keeps it after the pills (Shirin, 2026-12-02)
(function () {
  var q = document.querySelector('.mfil .qwrap'), mtt = document.querySelector('.mtop .mtt'), fil = document.querySelector('.mfil');
  if (!q || !mtt || !fil || !window.matchMedia) return;
  var mq = window.matchMedia('(max-width: 760px)');
  var inp = q.querySelector('input'), full = 'Filter partner, opponent, team';  // in-page boxes filter; the top bar searches the site (Shirin, 2026-12-02)
  function place() {
    if (mq.matches) { if (q.parentNode !== mtt) mtt.appendChild(q); } else if (q.parentNode !== fil) fil.insertBefore(q, fil.querySelector('.colw'));
    if (inp) inp.placeholder = mq.matches ? 'Filter' : full; inp.setAttribute('aria-label', full);  // the long hint doesn't fit beside the title
  }
  place(); if (mq.addEventListener) mq.addEventListener('change', place); else mq.addListener(place);

  // phone sizing: at rest the box takes the room left after the title and record, shrinking to a round
  // magnifier when "Search" won't fit; on focus (or with text) it grows to half the row (min 170px) and
  // the record wraps to two lines. The title never wraps (Shirin, 2026-12-02).
  var h2 = mtt.querySelector('h2'), rec = document.getElementById('cnt');
  function size() {
    if (!mq.matches) { q.style.width = ''; q.classList.remove('qmin'); mtt.classList.remove('qopen', 'qwr', 'qone'); return; }
    var open = document.activeElement === inp || (inp && inp.value);
    mtt.classList.toggle('qopen', !!open);
    var gap = parseFloat(getComputedStyle(mtt).columnGap) || 12, row = mtt.clientWidth;
    if (open) {
      q.classList.remove('qmin');
      var avail = row - h2.offsetWidth - 2 * gap, target = Math.max(170, row * 0.5);
      mtt.classList.remove('qopen');  // measure the record on one line first
      var one = avail - (rec ? rec.scrollWidth : 0);
      mtt.classList.add('qopen');
      if (one >= 170 || !rec || (one >= 96 && !/\s/.test(rec.textContent.trim()))) { mtt.classList.add('qone'); q.style.width = Math.min(one, target) + 'px'; return; }
      mtt.classList.remove('qone');
      // the record wraps, but never past two lines: give back width until it fits
      var w = Math.min(target, avail - 60), lh = parseFloat(getComputedStyle(rec).lineHeight) || 18;
      q.style.transition = 'none';
      for (q.style.width = w + 'px'; w > 96 && rec.offsetHeight > lh * 2 + 2; w -= 6) q.style.width = (w - 6) + 'px';
      void q.offsetWidth; q.style.transition = '';
      return;
    }
    mtt.classList.remove('qwr');
    var free = row - h2.offsetWidth - (rec ? rec.scrollWidth + gap : 0) - gap - 4;
    if (free < 36) mtt.classList.add('qwr');
    var w = Math.max(36, free);
    q.classList.toggle('qmin', w < 104);
    q.style.width = (w < 104 ? 36 : w) + 'px';
  }
  if (inp) { inp.addEventListener('focus', size); inp.addEventListener('blur', function () { setTimeout(size, 0); }); inp.addEventListener('input', size); }
  if (rec && window.MutationObserver) new MutationObserver(size).observe(rec, { childList: true, characterData: true, subtree: true });
  window.addEventListener('resize', size);
  size();
})();
// Desktop: the filter row is as wide as the match table's card, so Columns sits at the table's right edge
// instead of the far right of a wide window (Shirin, 2026-12-03). The card is as wide as its table, and
// turning columns on or off changes that, so it follows the card's size. Phones: full width as before.
(function () {
  var card = document.querySelector('.mcard'), row = document.querySelector('.mtop .mfil'), head = document.querySelector('.mtop .mtt');
  if (!card || !row) return;
  function fit() {
    var w = window.innerWidth > 760 ? card.getBoundingClientRect().width + 'px' : '';
    row.style.maxWidth = w; if (head) head.style.maxWidth = w;
  }
  if (window.ResizeObserver) new ResizeObserver(fit).observe(card);
  window.addEventListener('resize', fit);
  fit();
})();

// desktop Teams / Partners cards: "All N" shows every row, "Show less" goes back (Shirin, 2026-12-03)
document.addEventListener('click', function (e) {
  var b = e.target.closest && e.target.closest('.pc-list .seeall');
  if (!b) return;
  var card = b.closest('.pc-list'), cls = b.dataset.x === 't' ? 'allt' : 'allp', on = !card.classList.contains(cls);
  card.classList.toggle(cls, on);
  b.textContent = on ? 'Show less' : b.dataset.n;
});

// Partners: "Q △" sorts by what each partner did for the rating: most gained, then most lost, then back to most
// matches. A partner with no change stays last; the collapsed list keeps its length (Shirin, 2026-12-29)
document.addEventListener('click', function (e) {
  var b = e.target.closest && e.target.closest('.pdh');
  if (!b) return;
  var rows = [].slice.call(b.parentNode.querySelectorAll('.hr')), shown = rows.filter(function (r) { return !r.classList.contains('xp'); }).length;
  rows.forEach(function (r, i) { if (r._i == null) { r._i = i; var d = r.querySelector('.pd').getAttribute('data-d'); r._d = d == null ? null : +d; } });
  var dir = !b.classList.contains('sorted') ? -1 : b.classList.contains('up') ? 0 : 1;
  rows.sort(function (x, y) { return (dir && ((x._d == null) - (y._d == null) || dir * (x._d - y._d))) || x._i - y._i; });
  rows.forEach(function (r, i) { r.classList.toggle('xp', i >= shown); b.parentNode.appendChild(r); });
  b.classList.toggle('sorted', !!dir); b.classList.toggle('up', dir === 1);
});
