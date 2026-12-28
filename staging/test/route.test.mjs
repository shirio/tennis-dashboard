import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { route } from '../src/worker.js';

test('a preview file is tried before the live one', () => {
  assert.deepEqual(route('/pr-12/players/nv/a-b.html'), { keys: ['_staging/pr-12/players/nv/a-b.html', 'players/nv/a-b.html'] });
  assert.deepEqual(route('/all/'), { keys: ['_staging/all/index.html', 'index.html'] });
});

test('short addresses redirect', () => {
  assert.deepEqual(route('/'), { redirect: '/all/' });
  assert.deepEqual(route('/pr-12'), { redirect: '/pr-12/' });
});

test('nothing outside the site is reachable', () => {
  for (const p of ['/index.html', '/pr-x/a', '/all/_deploy/live.json', '/all/_staging/pr-1/a.html', '/all/../x', '/all/%E0%A4%A'])
    assert.equal(route(p), null, p);
});

test('falls back to the live file, passes 304 on, and is never indexed or cached', async () => {
  const asked = [], real = globalThis.fetch;
  globalThis.fetch = async (r) => {
    asked.push(new URL(r.url).pathname);
    if (r.url.includes('_staging')) return new Response('no', { status: 404 });
    return r.headers.get('if-none-match') === '"x"' ? new Response(null, { status: 304, headers: { etag: '"x"' } })
      : new Response('live', { headers: { etag: '"x"' } });
  };
  const env = { R2_ACCOUNT_ID: 'acct', R2_BUCKET: 'b', R2_ACCESS_KEY_ID: 'k', R2_SECRET_ACCESS_KEY: 's' };
  try {
    const a = await worker.fetch(new Request('https://staging.tennismenace.app/pr-3/team.html?st=nv'), env);
    assert.equal(await a.text(), 'live');
    assert.equal(a.headers.get('content-type'), 'text/html; charset=utf-8');
    assert.equal(a.headers.get('cache-control'), 'no-cache');
    assert.match(a.headers.get('x-robots-tag'), /noindex/);
    assert.deepEqual(asked, ['/b/_staging/pr-3/team.html', '/b/team.html']);
    const b = await worker.fetch(new Request('https://staging.tennismenace.app/pr-3/team.html', { headers: { 'if-none-match': '"x"' } }), env);
    assert.equal(b.status, 304);
  } finally { globalThis.fetch = real; }
});

test('icons are staging\'s own, in every preview and with a ?v= hash', async () => {
  const env = { ICONS: { fetch: async (r) => new Response(new URL(r.url).pathname) } };
  for (const at of ['/all/assets/favicon.svg?v=1a', '/pr-3/assets/favicon.svg']) {
    const r = await worker.fetch(new Request('https://staging.tennismenace.app' + at), env);
    assert.equal(await r.text(), '/favicon.svg');
  }
});
