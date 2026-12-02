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
  function pass(r, skip) {
    if (Q && skip !== 'q') { var h = hits(r); if (!Object.keys(h).length) return false; }
    for (var k in F) {
      if (k === skip || !F[k]) continue;
      if (k === 'ln') { if (!lineMatch(r, F.ln)) return false; }
      else if (k === 'lg') { if (r.dataset.lg.split(' ')[0] !== F.lg) return false; }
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
      var v = key === 'lg' ? r.dataset.lg.split(' ')[0] : r.dataset[key];
      if (v && !seen[v]) { seen[v] = 1; out.push(v); }
    });
    if (key === 'lv') out.sort(function (a, b) { return parseFloat(a) - parseFloat(b); });
    if (key === 'y') out.sort().reverse();
    var items = out.map(function (v) {
      return { v: v, label: key === 'lv' ? TM.lvChip(v, document.body.dataset.g || 'W') : key === 'pt' ? esc(ptName[v] || v) : esc(v),
        rec: rec(base.filter(function (r) { return (key === 'lg' ? r.dataset.lg.split(' ')[0] : r.dataset[key]) === v; })) };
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
    if (key === 'pt') items.sort(function (a, b) { return (a.v === 'S') - (b.v === 'S'); });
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
      r.classList.toggle('pl', p && !(vis[i + 1] && vis[i + 1].classList.contains('post')));
    });
  }

  // Short headers sit centered over the ink of the cells below them (Date, Level, League, Line,
  // Score), and shIQ over its change + value pair. Partner / Opponents stay left-aligned.
  function inkX(cells) {
    var lo = Infinity, hi = -Infinity, rg = document.createRange();
    for (var i = 0; i < cells.length; i++) {
      var c = cells[i];
      if (!c.offsetParent || !c.textContent.trim()) continue;
      var kids = c.children.length ? c.children : [c];
      for (var j = 0; j < kids.length; j++) {
        rg.selectNodeContents(kids[j]);
        var rs = rg.getClientRects();
        for (var k = 0; k < rs.length; k++) { if (rs[k].width) { lo = Math.min(lo, rs[k].left); hi = Math.max(hi, rs[k].right); } }
      }
    }
    return lo < hi ? [lo, hi] : null;
  }
  function alignHeads() {
    var t = document.querySelector('table.pm');
    if (!t || !t.offsetParent) return;
    var vis = rows.filter(function (r) { return !r.hidden; }).slice(0, 150);
    function cells(cls) { return vis.map(function (r) { return r.querySelector('td.' + cls); }).filter(Boolean); }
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
  var PHONE_OFF = {'c-lv': 1, 'c-lg': 1};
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
    card.classList.remove('short', 'nort', 'stack');
    if (!card.offsetParent) return;
    var over = function () { return card.scrollWidth > card.clientWidth + 1; };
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

// Whole-row click on list cards (Teams, Partners) and the Matches table: the row goes to its own
// page (team, partner, match); links inside a row keep their own targets.
document.addEventListener('click', function (e) {
  var r = e.target.closest('.hr[data-href], table.pm tr[data-href]');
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
    if (who) [].forEach.call(who.children, function (c) { var r = document.createRange(); r.selectNodeContents(c); need = Math.max(need, Math.min(r.getBoundingClientRect().width, hd.clientWidth * 0.55)); });
    var cs = getComputedStyle(hd), avail = hd.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight) - need - 14;
    var pick = 0;
    vs.forEach(function (v, i) { var s = v.querySelector('svg'); if (s && +s.getAttribute('width') <= avail) pick = i; });
    vs.forEach(function (v, i) { v.hidden = i !== pick; });
  }
  fit(); window.addEventListener('resize', fit);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
})();

// phone: the Matches search moves beside the title; desktop keeps it after the pills (Shirin, 2026-12-02)
(function () {
  var q = document.querySelector('.mfil .qwrap'), mtt = document.querySelector('.mtop .mtt'), fil = document.querySelector('.mfil');
  if (!q || !mtt || !fil || !window.matchMedia) return;
  var mq = window.matchMedia('(max-width: 760px)');
  var inp = q.querySelector('input'), full = inp ? inp.placeholder : '';
  function place() {
    if (mq.matches) { if (q.parentNode !== mtt) mtt.appendChild(q); } else if (q.parentNode !== fil) fil.insertBefore(q, fil.querySelector('.colw'));
    if (inp) inp.placeholder = mq.matches ? 'Search' : full;  // the long hint doesn't fit beside the title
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
