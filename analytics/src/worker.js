// Tennis Menace analytics Worker.
//   POST tennismenace.app/_/e     page-view and search beacon from assets/site.js
//   GET  stats.tennismenace.app/  private dashboard (asks for the dashboard key once)
//   GET  .../api/stats            numbers for the dashboard (Authorization: Bearer <key>)
import DASHBOARD from './dashboard.html';
import FAVICON from './favicon.svg';
import { dayOf, addDays, daysBetween, isBot, device, browser, os, source, pageInfo, rolling, clean } from './lib.js';

const ORIGINS = new Set(['https://tennismenace.app', 'https://www.tennismenace.app']);
export const DIMS = ['device', 'browser', 'os', 'src', 'country', 'region', 'new', 'kind', 'st'];
const ID = /^x?[0-9a-f]{24}$/;

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (req.method === 'POST' && (url.pathname === '/_/e' || url.pathname === '/e')) return beacon(req, env, ctx);
    if (url.pathname === '/api/stats') return stats(req, env, url);
    if (url.pathname === '/' || url.pathname === '/index.html') {
      return new Response(DASHBOARD, { headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', 'x-robots-tag': 'noindex', 'referrer-policy': 'no-referrer' } });
    }
    // racket favicon (an inline data: icon broke on the '#' in its colors)
    if (url.pathname === '/favicon.svg' || url.pathname === '/favicon.ico') return new Response(FAVICON, { headers: { 'content-type': 'image/svg+xml', 'cache-control': 'public, max-age=86400' } });
    if (url.pathname === '/robots.txt') return new Response('User-agent: *\nDisallow: /\n');
    return new Response('Not found', { status: 404 });
  },
};

function allowedOrigin(req, env) {
  if (env.ALLOW_ANY_ORIGIN === '1') return true;
  const o = req.headers.get('origin');
  if (o) return ORIGINS.has(o);
  try { return ORIGINS.has(new URL(req.headers.get('referer') || '').origin); } catch { return false; }
}

async function beacon(req, env, ctx) {
  const ok = new Response(null, { status: 204 });
  if (!allowedOrigin(req, env)) return ok;
  const ua = req.headers.get('user-agent') || '';
  if (isBot(ua)) return ok;
  let b;
  try { b = JSON.parse((await req.text()).slice(0, 4000)); } catch { return ok; }
  if (!b || !ID.test(b.v || '') || !ID.test(b.s || '')) return ok;
  const now = Date.now(), day = dayOf(now), cf = req.cf || {};
  const country = clean(cf.country, 2), region = country === 'US' ? clean(cf.regionCode, 3) : '';
  const v = { device: device(ua, +b.w || 0), browser: browser(ua), os: os(ua), country, region };
  const page = pageInfo(clean(b.p, 300));
  const seen = env.DB.prepare('INSERT OR IGNORE INTO visitors (vid, first) VALUES (?, ?)').bind(b.v, day);
  const isNew = `(SELECT first FROM visitors WHERE vid = ?) = ?`;
  const stmts = [seen];
  if (b.t === 'pv') {
    stmts.push(env.DB.prepare(
      `INSERT INTO hits (ts, day, vid, sid, item, kind, st, src, device, browser, os, country, region, new)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ${isNew})`
    ).bind(now, day, b.v, b.s, page.item, page.kind, page.st, source(b.r), v.device, v.browser, v.os, v.country, v.region, b.v, day));
    const label = clean(b.l, 90);
    if (label && page.kind !== 'Home') {
      stmts.push(env.DB.prepare(
        'INSERT INTO pages (item, label, path) VALUES (?, ?, ?) ON CONFLICT(item) DO UPDATE SET label = excluded.label, path = excluded.path'
      ).bind(page.item, label, clean(b.p, 300)));
    }
  } else if (b.t === 'q') {
    const q = clean(b.q, 60).toLowerCase();
    if (q.length < 2) return ok;
    // the visit's source comes from its first page view
    stmts.push(env.DB.prepare(
      `INSERT INTO searches (ts, day, vid, sid, q, n, kind, st, src, device, browser, os, country, region, new)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, COALESCE((SELECT src FROM hits WHERE sid = ? ORDER BY id LIMIT 1), ''), ?, ?, ?, ?, ?, ${isNew})`
    ).bind(now, day, b.v, b.s, q, Math.max(0, Math.min(999, +b.k || 0)), page.kind, page.st, b.s, v.device, v.browser, v.os, v.country, v.region, b.v, day));
  } else return ok;
  ctx.waitUntil(env.DB.batch(stmts).catch((e) => console.error('beacon', e)));
  return ok;
}

// constant-time compare
function same(a, b) {
  if (!a || !b || a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

function json(o, status = 200) {
  return new Response(JSON.stringify(o), { status, headers: { 'content-type': 'application/json', 'cache-control': 'no-store' } });
}

const DAY = /^\d{4}-\d{2}-\d{2}$/;

async function stats(req, env, url) {
  const key = (req.headers.get('authorization') || '').replace(/^Bearer\s+/i, '');
  if (!env.DASH_KEY || !same(key, env.DASH_KEY)) return json({ error: 'key' }, 401);
  const today = dayOf(Date.now());
  let to = url.searchParams.get('to'), from = url.searchParams.get('from');
  if (!DAY.test(to || '')) to = today;
  if (!DAY.test(from || '')) from = addDays(to, -29);
  if (from > to) [from, to] = [to, from];
  const n = Math.min(daysBetween(from, to), 400);
  from = addDays(to, -(n - 1));
  const prevTo = addDays(from, -1), prevFrom = addDays(prevTo, -(n - 1));
  const filters = {};
  for (const d of DIMS) { const v = url.searchParams.get(d); if (v != null && v !== '') filters[d] = v; }
  const r = await query(env.DB, { from, to, prevFrom, prevTo, filters });
  return json({ from, to, prevFrom, prevTo, today, filters, ...r });
}

function where(filters, alias = '') {
  const parts = [], args = [];
  for (const [k, v] of Object.entries(filters)) {
    if (!DIMS.includes(k)) continue;
    parts.push(`${alias}${k} = ?`);
    args.push(k === 'new' ? +v : v);
  }
  return { sql: parts.length ? ' AND ' + parts.join(' AND ') : '', args };
}

export async function query(DB, { from, to, prevFrom, prevTo, filters }) {
  const w = where(filters), wh = where(filters, 'h.');
  const lo = addDays(prevFrom < addDays(from, -29) ? prevFrom : addDays(from, -29), 0);
  // one pass over the rows: everything else is counted in JS
  const grain = DB.prepare(
    `SELECT day, vid, sid, ${DIMS.join(', ')}, COUNT(*) AS v FROM hits
     WHERE day BETWEEN ? AND ?${w.sql} GROUP BY day, vid, sid, ${DIMS.join(', ')}`
  ).bind(lo, to, ...w.args);
  const top = (kind) => DB.prepare(
    `SELECT h.item, COALESCE(p.label, '') AS label, COALESCE(p.path, h.item) AS path, h.st,
            COUNT(DISTINCT h.vid) AS u, COUNT(*) AS v
     FROM hits h LEFT JOIN pages p ON p.item = h.item
     WHERE h.day BETWEEN ? AND ? AND h.kind = ?${wh.sql}
     GROUP BY h.item ORDER BY u DESC, v DESC LIMIT 25`
  ).bind(from, to, kind, ...wh.args);
  const searches = (zero) => DB.prepare(
    `SELECT q, COUNT(DISTINCT vid) AS u, COUNT(*) AS c, MAX(n) AS n FROM searches
     WHERE day BETWEEN ? AND ?${w.sql}${zero ? ' AND n = 0' : ''}
     GROUP BY q ${zero ? 'HAVING MAX(n) = 0 ' : ''}ORDER BY u DESC, c DESC LIMIT 25`
  ).bind(from, to, ...w.args);
  const [g, tp, tt, tl, sq, sz, first] = await DB.batch([
    grain, top('Player'), top('Team'), top('League'), searches(false), searches(true),
    DB.prepare('SELECT MIN(day) AS d FROM hits'),
  ]);
  const rows = g.results, firstDay = first.results[0]?.d || null;
  const cur = rows.filter((x) => x.day >= from && x.day <= to);
  const prev = rows.filter((x) => x.day >= prevFrom && x.day <= prevTo);
  const groups = ['', 'Phone', 'Desktop', 'Tablet'];
  const roll = rolling(rows.map((x) => ({ day: x.day, vid: x.vid, g: x.device })), from, to, groups);
  // daily page views (pv) and visits (vs) per device, next to the user counts
  const di = new Map(roll.days.map((d, i) => [d, i]));
  for (const g of groups) {
    const pv = roll.days.map(() => 0), vs = roll.days.map(() => new Set());
    for (const x of cur) { if (g !== '' && x.device !== g) continue; const i = di.get(x.day); pv[i] += x.v; vs[i].add(x.sid); }
    roll.series[g].pv = pv; roll.series[g].vs = vs.map((v) => v.size);
  }
  const rollPrev = rolling(rows.map((x) => ({ day: x.day, vid: x.vid, g: x.device })), prevFrom, prevTo, ['']);
  return {
    firstDay,
    totals: totals(cur, roll, firstDay), prevTotals: totals(prev, rollPrev, firstDay),
    chart: roll,
    breakdowns: Object.fromEntries(DIMS.map((d) => [d, breakdown(cur, prev, d)])),
    top: { Player: tp.results, Team: tt.results, League: tl.results },
    searches: { top: sq.results, zero: sz.results },
  };
}

function totals(rows, roll, firstDay) {
  const s = roll.series[''];
  // daily users: the average over days that have data (not days before tracking began)
  const live = s.d.filter((_, i) => firstDay && roll.days[i] >= firstDay);
  const users = new Set(), visits = new Set(), fresh = new Set();
  let views = 0;
  for (const x of rows) { users.add(x.vid); visits.add(x.sid); views += x.v; if (x.new) fresh.add(x.vid); }
  const avg = (a) => (a.length ? a.reduce((p, c) => p + c, 0) / a.length : 0);
  return {
    users: users.size, visits: visits.size, views, newUsers: fresh.size,
    daily: avg(live), weekly: s.w[s.w.length - 1] || 0, monthly: s.m[s.m.length - 1] || 0,
  };
}

function breakdown(cur, prev, dim) {
  const count = (rows) => {
    const m = new Map();
    for (const x of rows) {
      const k = String(x[dim] ?? '');
      let e = m.get(k);
      if (!e) m.set(k, (e = { u: new Set(), v: 0 }));
      e.u.add(x.vid); e.v += x.v;
    }
    return m;
  };
  const c = count(cur), p = count(prev);
  return [...c.entries()]
    .map(([k, e]) => ({ k, u: e.u.size, v: e.v, pu: p.get(k)?.u.size || 0 }))
    .sort((a, b) => b.u - a.u || b.v - a.v)
    .slice(0, 60);
}
