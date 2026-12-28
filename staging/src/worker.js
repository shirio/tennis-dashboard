// staging.tennismenace.app/<preview>/<page>
//   <preview> is pr-<number> (one pull request) or all (the staging branch: every open change together).
// A preview holds only the files that differ from the live site (the bucket's _staging/<preview>/ folder, filled by
// .github/workflows/preview.yml). Anything it doesn't hold comes from the live site's files in the same bucket.
import { AwsClient } from 'aws4fetch';

const TYPES = { html: 'text/html; charset=utf-8', js: 'text/javascript; charset=utf-8', css: 'text/css; charset=utf-8',
  json: 'application/json', svg: 'image/svg+xml', png: 'image/png', woff2: 'font/woff2', xml: 'application/xml' };

// Tab and home screen icons are staging's own (icons/, a blue ball), so its tabs are easy to tell from the live site's.
const ICON = /^\/(?:pr-\d+|all)\/assets\/(favicon\.svg|favicon-32\.png|apple-touch-icon\.png)$/;

/** Where a request goes: {redirect} or {keys}, the bucket files to try in order; null when it's no preview address. */
export function route(pathname) {
  let path;
  try { path = decodeURIComponent(pathname); } catch { return null; }
  if (path === '/') return { redirect: '/all/' };
  const m = /^\/(pr-\d+|all)(\/.*)?$/.exec(path);
  if (!m) return null;
  if (!m[2]) return { redirect: `/${m[1]}/` };
  let file = m[2].slice(1);
  if (file === '' || file.endsWith('/')) file += 'index.html';
  if (file.startsWith('_') || file.split('/').includes('..')) return null;
  return { keys: [`_staging/${m[1]}/${file}`, file] };
}

export default {
  async fetch(req, env) {
    if (req.method !== 'GET' && req.method !== 'HEAD') return new Response('Method not allowed', { status: 405 });
    const url = new URL(req.url);
    if (url.pathname === '/robots.txt') return new Response('User-agent: *\nDisallow: /\n');
    const icon = ICON.exec(url.pathname);
    if (icon) return env.ICONS.fetch(new Request(new URL('/' + icon[1], url), req));
    const to = route(url.pathname);
    if (!to) return new Response('Not found', { status: 404 });
    if (to.redirect) return new Response(null, { status: 302, headers: { location: to.redirect + url.search } });

    const r2 = new AwsClient({ accessKeyId: env.R2_ACCESS_KEY_ID, secretAccessKey: env.R2_SECRET_ACCESS_KEY, service: 's3', region: 'auto' });
    const ask = {};
    if (req.headers.get('if-none-match')) ask['if-none-match'] = req.headers.get('if-none-match');
    for (const key of to.keys) {
      const at = `https://${env.R2_ACCOUNT_ID}.r2.cloudflarestorage.com/${env.R2_BUCKET}/${key.split('/').map(encodeURIComponent).join('/')}`;
      const got = await r2.fetch(at, { method: req.method, headers: ask });
      if (got.status === 404) continue;
      if (got.status !== 200 && got.status !== 304) return new Response('Storage error', { status: 502 });
      const headers = new Headers({
        'content-type': TYPES[key.split('.').pop()] || got.headers.get('content-type') || 'application/octet-stream',
        'cache-control': 'no-cache',        // always the newest push
        'x-robots-tag': 'noindex, nofollow',
      });
      if (got.headers.get('etag')) headers.set('etag', got.headers.get('etag'));
      return new Response(got.status === 304 ? null : got.body, { status: got.status, headers });
    }
    return new Response('Not found', { status: 404 });
  },
};
