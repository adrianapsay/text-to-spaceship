// Read-only screenshots of V3 (http://127.0.0.1:8768). Clicks only navigation buttons.
import { createRequire } from 'node:module';
const { chromium } = createRequire(new URL('../../../../../frontend/package.json', import.meta.url))('playwright');
import { dirname } from 'node:path'; import { fileURLToPath } from 'node:url';
const out = dirname(fileURLToPath(import.meta.url));
const screens = [['mission','Mission'],['design','Design'],['analysis','Analysis'],['tradeoffs','Trade-offs'],['parts','Parts catalog'],['summary','Summary'],['pack','Pack and verify']];
const b = await chromium.launch();
for (const [vn,vp] of [['desktop',{width:1440,height:900}],['phone',{width:390,height:844}]])
 for (const scheme of ['light','dark']) {
  const ctx = await b.newContext({viewport:vp, colorScheme:scheme}); const p = await ctx.newPage();
  const errs=[]; p.on('console',m=>{if(m.type()==='error')errs.push(m.text())});
  await p.goto('http://127.0.0.1:8768'); await p.waitForTimeout(2500);
  for (const [id,label] of screens) {
    const btn = p.getByRole('button',{name:label,exact:false}).first();
    try { await btn.click({timeout:3000}); await p.waitForTimeout(1500); } catch(e){ console.log('skip',vn,scheme,id); continue; }
    await p.screenshot({path:`${out}/${vn}-${scheme}-${id}.png`, fullPage: vn==='phone'});
    const sw = await p.evaluate(()=>document.documentElement.scrollWidth - window.innerWidth);
    console.log(vn,scheme,id,'hscroll',sw);
  }
  console.log(vn,scheme,'console errors',errs.length, errs.slice(0,3));
  await ctx.close();
 }
await b.close();
