// Renamed teams: tap shows the full TennisLink name (hover does on desktop)
document.addEventListener('click', function(e) {
  var t = e.target.closest && e.target.closest('.rn');
  document.querySelectorAll('.rn.open').forEach(function(x) { if (x !== t) x.classList.remove('open'); });
  if (t) t.classList.toggle('open');
});
document.querySelectorAll('.yr').forEach(function(b) {
  b.onclick = function() {
    var y = b.dataset.y;
    document.querySelectorAll('.yr').forEach(function(x) { x.classList.toggle('on', x === b); });
    document.querySelectorAll('.strip').forEach(function(s) { s.hidden = s.dataset.y !== y; });
    document.querySelectorAll('.hist tbody tr').forEach(function(tr) {
      tr.hidden = y !== 'all' && tr.dataset.y !== y; });
    runs();
    document.getElementById('cnt').textContent = COUNTS[y] || '';
  };
});
// Consecutive visible postseason rows form one block: mark each run's first and last row
function runs() {
  var vis = [].filter.call(document.querySelectorAll('.hist tbody tr'), function(tr) { return !tr.hidden; });
  vis.forEach(function(tr, i) {
    var p = tr.classList.contains('post');
    tr.classList.toggle('po-top', p && !(vis[i - 1] && vis[i - 1].classList.contains('post')));
    tr.classList.toggle('po-bot', p && !(vis[i + 1] && vis[i + 1].classList.contains('post')));
  });
}
runs();
// Phone drops the year from dates in the current year.
(function() { var cy = String(new Date().getFullYear());
  document.querySelectorAll('.hist tbody tr').forEach(function(tr) { if (tr.dataset.y === cy) tr.classList.add('cy'); }); })();
(function() {
  var ALL = ['sq','date','div','lg','team','line','score','partner','opp','oppteam'];
  var DEF = {sq:1, date:1, div:1, line:1, score:1, partner:1, opp:1};
  var KEY = 'nvPlayerCols4';  // bumped when the defaults changed
  var tbl = document.querySelector('table.hist'), btn = document.getElementById('colbtn'),
      menu = document.getElementById('colmenu'), on;
  try { on = JSON.parse(localStorage.getItem(KEY)); } catch (e) { on = null; }
  if (!on || typeof on !== 'object') on = Object.assign({}, DEF);
  function apply() {
    ALL.forEach(function(k) { tbl.classList.toggle('h-' + k, !on[k]); });
    ends();
    menu.querySelectorAll('input').forEach(function(i) { i.checked = !!on[i.dataset.c]; });
  }
  // first / last column actually showing (desktop shows them all), for the
  // rounded ends of washed rows
  function ends() {
    ALL.forEach(function(k) { tbl.classList.remove('fc-' + k, 'lc-' + k); });
    var vis = ALL.filter(function(k) { var th = tbl.querySelector('th.c-' + k);
      return th && getComputedStyle(th).display !== 'none'; });
    if (vis.length) tbl.classList.add('fc-' + vis[0], 'lc-' + vis[vis.length - 1]);
  }
  window.addEventListener('resize', ends);
  function save() { try { localStorage.setItem(KEY, JSON.stringify(on)); } catch (e) {} }
  function setOpen(v) { menu.hidden = !v; btn.setAttribute('aria-expanded', v); btn.textContent = v ? 'Columns ▴' : 'Columns ▾'; }
  btn.onclick = function(e) { e.stopPropagation(); setOpen(menu.hidden); };
  menu.addEventListener('change', function(e) { var c = e.target.dataset.c; if (!c) return;
    on[c] = e.target.checked ? 1 : 0; apply(); save(); });
  document.getElementById('colreset').onclick = function() { on = Object.assign({}, DEF); apply();
    try { localStorage.removeItem(KEY); } catch (e) {} };
  document.addEventListener('click', function(e) { if (!menu.hidden && !menu.contains(e.target) && e.target !== btn) setOpen(false); });
  apply();
})();
// Back / Forward buttons (the Claude preview has no browser buttons). The
// "Nevada players" link goes back in history when the directory is the page you
// came from, so its search, sort and scroll are just as you left them.
(function() {
  var back = document.getElementById('navback'), fwd = document.getElementById('navfwd'),
      dir = document.getElementById('dirlink');
  if (!back) return;
  if (history.length > 1) back.hidden = false;
  back.onclick = function() { history.back(); };
  fwd.onclick = function() { history.forward(); };
  dir.addEventListener('click', function(e) {
    var ref = document.referrer || '';
    if (/nv_directory\.html|\/index\.html$|\/$/.test(ref.split('?')[0]) && ref.indexOf('/players/') === -1 && history.length > 1) {
      e.preventDefault(); history.back();
    }
  });
})();
// Sticky column titles: the table sits in a sideways-scroll box, which stops CSS sticky
// from following the page, so slide the header cells down as the page scrolls.
(function() {
  var t = document.querySelector('table#tbl, table.hist'); if (!t) return;
  function stick() {
    var th = t.tHead; if (!th) return;
    // The count + Columns bar above the table is CSS-sticky; titles stick just under it.
    var cb = document.querySelector('.colbar'), top = cb ? cb.offsetHeight : 0;
    var r = t.getBoundingClientRect(), h = th.offsetHeight;
    var off = Math.max(0, Math.min(top - r.top, r.height - h * 2));
    var v = off ? 'translateY(' + off + 'px)' : '';
    t.classList.toggle('stuck', off > 0);
    th.querySelectorAll('th').forEach(function(c) { c.style.transform = v; });
  }
  window.addEventListener('scroll', stick, { passive: true });
  window.addEventListener('resize', stick);
  stick();
})();
