import test from 'node:test';
import assert from 'node:assert/strict';
import { dayOf, addDays, daysBetween, device, browser, os, source, pageInfo, rolling, isBot } from '../src/lib.js';

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1';
const MAC = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const IPAD = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15';
const FB = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 [FBAN/FBIOS;FBAV/450.0]';

test('days are Pacific time', () => {
  assert.equal(dayOf(Date.parse('2026-12-03T07:59:00Z')), '2026-12-02');
  assert.equal(dayOf(Date.parse('2026-12-03T08:00:00Z')), '2026-12-03');
  assert.equal(addDays('2026-03-07', 2), '2026-03-09');  // across the DST change
  assert.equal(daysBetween('2026-11-04', '2026-12-03'), 30);
});

test('devices, browsers and systems', () => {
  assert.equal(device(IPHONE, 390), 'Phone');
  assert.equal(device(MAC, 1512), 'Desktop');
  assert.equal(device(IPAD, 820), 'Tablet');
  assert.equal(device(IPAD, 1512), 'Desktop');  // real Mac Safari
  assert.equal(browser(IPHONE), 'Safari');
  assert.equal(browser(MAC), 'Chrome');
  assert.equal(browser(FB), 'Facebook app');
  assert.equal(os(IPHONE), 'iOS');
  assert.equal(os(MAC), 'macOS');
  assert.ok(isBot('Googlebot/2.1'));
  assert.ok(!isBot(IPHONE));
});

test('sources', () => {
  assert.equal(source(''), 'Direct');
  assert.equal(source('www.google.com'), 'Google');
  assert.equal(source('out.reddit.com'), 'Reddit');
  assert.equal(source('l.facebook.com'), 'Facebook');
  assert.equal(source('reddit'), 'Reddit');  // utm_source
  assert.equal(source('tennisbump.com'), 'tennisbump.com');
});

test('page keys keep only what picks the page', () => {
  assert.deepEqual(pageInfo('/players/nv/seda-x.html'), { item: '/players/nv/seda-x.html', kind: 'Player', st: 'nv' });
  assert.deepEqual(pageInfo('/team.html?st=ut&y=2026&s=fall&t=123&utm_source=x'), { item: '/team.html?st=ut&y=2026&s=fall&t=123', kind: 'Team', st: 'ut' });
  assert.equal(pageInfo('/').kind, 'Home');
  assert.equal(pageInfo('/nv_directory.html').st, 'nv');
  assert.equal(pageInfo('/nv_directory.html').kind, 'Players list');
});

test('rolling unique users count each visitor once per window', () => {
  const rows = [
    { day: '2026-12-01', vid: 'a', g: 'Phone' }, { day: '2026-12-02', vid: 'a', g: 'Phone' },
    { day: '2026-12-02', vid: 'b', g: 'Desktop' }, { day: '2026-11-20', vid: 'c', g: 'Desktop' },
    { day: '2026-11-01', vid: 'd', g: 'Desktop' },
  ];
  const r = rolling(rows, '2026-12-01', '2026-12-03', ['', 'Phone', 'Desktop']);
  assert.deepEqual(r.days, ['2026-12-01', '2026-12-02', '2026-12-03']);
  assert.deepEqual(r.series[''].d, [1, 2, 0]);
  assert.deepEqual(r.series[''].w, [1, 2, 2]);
  assert.deepEqual(r.series[''].m, [2, 3, 3]);  // d (11/01) is outside 30 days
  assert.deepEqual(r.series.Phone.w, [1, 1, 1]);
  assert.deepEqual(r.series.Desktop.m, [1, 2, 2]);
});
