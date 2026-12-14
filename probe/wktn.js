const { webkit, devices } = require('playwright');
(async () => {
  const b = await webkit.launch();
  const path = 'team.html?st=nv&y=2026&s=fall&t=fall-weekday-w-3.0-dtc3';
  for (const base of ['https://tennismenace.app/', 'http://localhost:8765/']) for (const dev of ['iPhone 15 Pro Max', 'iPhone 13']) {
    const ctx = await b.newContext({ ...devices[dev] }); const p = await ctx.newPage();
    await p.goto(base + path, { waitUntil: 'networkidle' }); await p.waitForTimeout(1500);
    await p.evaluate(() => { document.body.style.paddingBottom = '1500px'; });
    const h = await p.$('[data-sqnow]') || await p.$('[data-now]');
    if (!h) { console.log(base, dev, 'no toggle'); await ctx.close(); continue; }
    const bb0 = await h.boundingBox();
    await p.evaluate(y => window.scrollTo(0, y), Math.max(0, bb0.y - 200)); await p.waitForTimeout(500);
    for (let i = 0; i < 3; i++) {
      const y0 = await p.evaluate(() => scrollY);
      const hh = await p.$('[data-sqnow]') || await p.$('[data-now]'); const bb = await hh.boundingBox();
      await p.touchscreen.tap(bb.x + bb.width / 2, bb.y + bb.height / 2); await p.waitForTimeout(800);
      console.log(base, dev, 'tap', i, 'scrollY', y0, '->', await p.evaluate(() => scrollY), 'label', await p.evaluate(() => (document.querySelector('[data-sqnow]') || document.querySelector('[data-now]')).textContent));
    }
    await ctx.close();
  }
  await b.close();
})();
