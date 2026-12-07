const {webkit,devices}=require('playwright');(async()=>{const b=await webkit.launch();
for (const dev of ['iPhone 15','iPhone 15 Pro Max']){const ctx=await b.newContext({...devices[dev]});const p=await ctx.newPage();
p.on('pageerror',e=>console.log('ERR',e.message));p.on('console',m=>console.log('CONSOLE',m.text()));
await p.goto('http://localhost:8000/team.html?y=2026&s=fall&t=fall-weekday-w-4.0-summerlin-arbors-2#ro');await p.waitForTimeout(3000);
const info=await p.evaluate(()=>{const ro=document.querySelector('.ro');if(!ro)return 'no .ro';const sc=ro.closest('.scroll-x');const cs=getComputedStyle(ro);
const rows=[...ro.querySelectorAll('.hr')].slice(0,3).map(h=>{const c=h.firstElementChild,a=c.firstElementChild;const cc=getComputedStyle(c);return {txt:c.innerText,cell:c.getBoundingClientRect().width,cellDisp:cc.display,ws:cc.whiteSpace,a:a&&a.getBoundingClientRect().width,aws:a&&getComputedStyle(a).whiteSpace,pin:c.className,left:c.style.left,hrDisp:getComputedStyle(h).display,hrCols:getComputedStyle(h).gridTemplateColumns}});
return {vw:innerWidth,namecap:cs.getPropertyValue('--namecap'),inline:ro.style.gridTemplateColumns,computed:cs.gridTemplateColumns,scrollW:sc.scrollWidth,clientW:sc.clientWidth,head:ro.firstElementChild.getBoundingClientRect().width,rows}});
console.log(dev,JSON.stringify(info,null,1));await p.screenshot({path:'probe/'+dev.replace(/ /g,'_')+'.png'});
await p.evaluate(()=>{document.querySelector('.ro').closest('.scroll-x').scrollLeft=120});await p.waitForTimeout(300);await p.screenshot({path:'probe/'+dev.replace(/ /g,'_')+'-scrolled.png'});await ctx.close()}
await b.close()})();
