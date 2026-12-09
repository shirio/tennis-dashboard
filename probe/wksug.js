const { webkit, devices } = require('playwright');
(async () => {
  const b = await webkit.launch();
  for (const dev of ['iPhone 15 Pro Max', 'iPhone 13']) {
    for (const where of ['index.html', 'nv_directory.html']) {
      const ctx = await b.newContext({ ...devices[dev] });
      const p = await ctx.newPage();
      await p.goto('https://tennismenace.app/' + where, { waitUntil: 'networkidle' });
      const sel = (await p.$('#hero-q')) ? '#hero-q' : '.tm-search input';
      if (sel !== '#hero-q') { const btn = await p.$('.tm-sbtn, [aria-label="Search"]'); }
      try { await p.tap(sel, { timeout: 4000 }); } catch (e) { await p.evaluate(s => { const i = document.querySelector(s); i && i.focus(); }, sel); }
      await p.keyboard.type('Lipp', { delay: 60 }); await p.waitForTimeout(2000);
      const a = await p.$('.tm-sugg:not([hidden]) a');
      if (!a) { console.log(dev, where, 'no sugg'); await ctx.close(); continue; }
      const bb = await a.boundingBox();
      const x = bb.x + bb.width * 0.62, y = bb.y + bb.height / 2;
      const info = await p.evaluate(([x, y]) => { const e = document.elementFromPoint(x, y); return e ? e.tagName + '.' + e.className + ' a=' + !!e.closest('a') + ' html=' + e.closest('.tm-sugg').innerHTML.slice(0, 300) : 'none'; }, [x, y]);
      console.log(dev, where, JSON.stringify(bb), info);
      await p.touchscreen.tap(x, y); await p.waitForTimeout(2000);
      console.log(dev, where, 'after tap url', p.url());
      await ctx.close();
    }
  }
  await b.close();
})();
