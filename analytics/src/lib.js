// Pure helpers for the analytics Worker (tested in test/lib.test.mjs).

export const TZ = 'America/Los_Angeles';

// YYYY-MM-DD for a unix-ms time, in Pacific time
export function dayOf(ms, tz = TZ) {
  return new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date(ms));
}

export function addDays(day, n) {
  const d = new Date(day + 'T12:00:00Z');
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function daysBetween(a, b) {  // inclusive count of days a..b
  return Math.round((Date.parse(b + 'T12:00:00Z') - Date.parse(a + 'T12:00:00Z')) / 864e5) + 1;
}

const BOT = /bot|crawl|spider|slurp|headless|lighthouse|pingdom|preview|facebookexternalhit|embedly|monitor|curl|wget|python|java\/|httpclient|axios|node-fetch/i;
export function isBot(ua) { return !ua || BOT.test(ua); }

export function device(ua, w) {
  if (/iPad|Tablet|PlayBook|Silk|Kindle/i.test(ua)) return 'Tablet';
  if (/Android/i.test(ua) && !/Mobile/i.test(ua)) return 'Tablet';
  if (/Mobi|iPhone|iPod|Android|Windows Phone/i.test(ua)) return 'Phone';
  // iPadOS reports itself as a Mac; its screens are 744-1032 pt wide
  if (/Macintosh/i.test(ua) && w && w <= 1100 && /Safari/i.test(ua) && !/Chrome/i.test(ua) && w >= 700) return 'Tablet';
  return 'Desktop';
}

export function browser(ua) {
  if (/FBAN|FBAV|FB_IAB/i.test(ua)) return 'Facebook app';
  if (/Instagram/i.test(ua)) return 'Instagram app';
  if (/Reddit/i.test(ua)) return 'Reddit app';
  if (/Edg\//.test(ua)) return 'Edge';
  if (/SamsungBrowser/.test(ua)) return 'Samsung Internet';
  if (/OPR\/|Opera/.test(ua)) return 'Opera';
  if (/Firefox|FxiOS/.test(ua)) return 'Firefox';
  if (/CriOS|Chrome\//.test(ua)) return 'Chrome';
  if (/Safari/.test(ua)) return 'Safari';
  return 'Other';
}

export function os(ua) {
  if (/iPhone|iPad|iPod/.test(ua)) return 'iOS';
  if (/Android/.test(ua)) return 'Android';
  if (/CrOS/.test(ua)) return 'ChromeOS';
  if (/Mac OS X|Macintosh/.test(ua)) return 'macOS';
  if (/Windows/.test(ua)) return 'Windows';
  if (/Linux/.test(ua)) return 'Linux';
  return 'Other';
}

// referrer host or utm_source -> a readable source name
const SOURCES = [
  [/(^|\.)google\./, 'Google'], [/(^|\.)bing\.com$/, 'Bing'], [/duckduckgo\.com$/, 'DuckDuckGo'],
  [/(^|\.)yahoo\./, 'Yahoo'], [/(^|\.)ecosia\.org$/, 'Ecosia'], [/(^|\.)brave\.com$/, 'Brave Search'],
  [/(^|\.)reddit\.com$|^redd\.it$|^reddit$/, 'Reddit'], [/(^|\.)facebook\.com$|^fb$|^facebook$|^l\.messenger\.com$/, 'Facebook'],
  [/(^|\.)instagram\.com$|^instagram$/, 'Instagram'], [/^t\.co$|(^|\.)x\.com$|(^|\.)twitter\.com$/, 'X'],
  [/(^|\.)linkedin\.com$|^lnkd\.in$/, 'LinkedIn'], [/(^|\.)nextdoor\.com$/, 'Nextdoor'],
  [/(^|\.)chatgpt\.com$|(^|\.)openai\.com$|(^|\.)claude\.ai$|(^|\.)perplexity\.ai$/, 'AI chat'],
  [/(^|\.)usta\.com$|(^|\.)tennislink/, 'USTA'], [/(^|\.)tennisrecord\.com$/, 'TennisRecord'],
  [/(^|\.)mail\.|gmail|outlook/, 'Email'],
];
export function source(raw) {
  const s = String(raw || '').toLowerCase().trim().replace(/^www\./, '');
  if (!s) return 'Direct';
  for (const [re, name] of SOURCES) if (re.test(s)) return name;
  return s.slice(0, 60);
}

// path + query -> { item, kind, st }. item is a stable key for "top pages":
// the page plus only the query params that pick what it shows.
const KEEP = { 'team.html': ['st', 'y', 's', 't'], 'league.html': ['st', 'y', 's', 'l'], 'match.html': ['st', 'y', 's', 'm'], 'playoff.html': ['st', 'y', 's', 'c'] };
const KIND = {
  '': 'Home', 'index.html': 'Home', 'team.html': 'Team', 'league.html': 'League', 'leagues.html': 'Leagues',
  'match.html': 'Match', 'playoff.html': 'Playoffs', 'faq.html': 'FAQ', 'nv_directory.html': 'Players list',
};
export function pageInfo(p) {
  let url;
  try { url = new URL(String(p || '/'), 'https://tennismenace.app'); } catch { url = new URL('https://tennismenace.app/'); }
  const path = url.pathname.replace(/\/+/g, '/');
  const m = /^\/players\/([a-z]{2})\/([^/]+?)(\.html)?$/.exec(path);
  if (m) return { item: `/players/${m[1]}/${m[2]}.html`, kind: 'Player', st: m[1] };
  const file = path.replace(/^\//, '');
  const keep = KEEP[file];
  const qs = new URLSearchParams();
  if (keep) for (const k of keep) { const v = url.searchParams.get(k); if (v) qs.set(k, v.slice(0, 40)); }
  let st = (url.searchParams.get('st') || '').toLowerCase().slice(0, 2);
  if (!/^[a-z]{2}$/.test(st)) st = '';
  if (!st && /^([a-z]{2})_directory\.html$/.test(file)) st = file.slice(0, 2);
  const kind = KIND[file] || (/^[a-z]{2}_directory\.html$/.test(file) ? 'Players list' : 'Other');
  const q = qs.toString();
  return { item: '/' + file + (q ? '?' + q : ''), kind, st };
}

// Rolling unique users. rows: [{ day, vid, g }] (g = group, e.g. device; '' for all).
// Returns { days: [...], series: { [g]: { d: [...], w: [...], m: [...] } } } for days from..to,
// where d = daily, w = trailing 7 days, m = trailing 30 days (each counts a visitor once).
export function rolling(rows, from, to, groups = ['']) {
  const n = daysBetween(from, to), start = addDays(from, -29);
  const total = daysBetween(start, to);
  const idx = (d) => daysBetween(start, d) - 1;
  const days = [];
  for (let i = 0; i < n; i++) days.push(addDays(from, i));
  const series = {};
  for (const g of groups) {
    const byDay = Array.from({ length: total }, () => new Set());
    for (const r of rows) {
      if (g !== '' && r.g !== g) continue;
      const i = idx(r.day);
      if (i >= 0 && i < total) byDay[i].add(r.vid);
    }
    const out = { d: [], w: [], m: [] };
    for (const [win, key] of [[1, 'd'], [7, 'w'], [30, 'm']]) {
      const cnt = new Map();
      const add = (i, s) => { for (const v of byDay[i]) cnt.set(v, (cnt.get(v) || 0) + s); };
      for (let i = 0; i < total; i++) {
        add(i, 1);
        if (i - win >= 0) { for (const v of byDay[i - win]) { const c = cnt.get(v) - 1; if (c) cnt.set(v, c); else cnt.delete(v); } }
        if (i >= total - n) out[key].push(cnt.size);
      }
    }
    series[g] = out;
  }
  return { days, series };
}

export function clean(s, max) { return String(s == null ? '' : s).replace(/[\u0000-\u001f]/g, ' ').trim().slice(0, max); }
