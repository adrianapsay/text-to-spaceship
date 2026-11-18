// Screenshots and checks for the packer guidance UI: "Which packers, and what they do" under the agent's reason on the
// live view (the replayed sample held just after start_run), and "The numbers behind this" in the trail's packers link
// (a finished run served by the V4 API), at desktop 1440 x 900 and phone 390 x 844, light and dark OS themes. Prints
// console errors, sideways scroll and the focus ring per shot as JSON. GPU WebGL only (see shoot-packers.mjs).
// Usage: node e2e/shoot-guidance.mjs <base-url> <out-dir> <run-id>
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [base, out, run] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const report = [];
async function open(ctx, query) {
  const page = await ctx.newPage();
  const msgs = [];
  page.on('console', (m) => { if (m.type() === 'error') msgs.push(`error: ${m.text()}`); });
  page.on('pageerror', (e) => msgs.push(`pageerror: ${e.message}`));
  await page.goto(`${base}/${query}`, { waitUntil: 'domcontentloaded', timeout: 120000 });
  await page.waitForTimeout(3000);
  const gl = await page.evaluate(() => { const c = document.createElement('canvas').getContext('webgl'); const d = c?.getExtension('WEBGL_debug_renderer_info'); return d ? c.getParameter(d.UNMASKED_RENDERER_WEBGL) : 'none'; });
  if (/swiftshader|llvmpipe|software/i.test(gl)) throw new Error(`software WebGL (${gl}); stopping`);
  return { page, msgs };
}
const hscroll = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
async function focusOf(page, selector) {
  for (let i = 0; i < 80; i += 1) {
    await page.keyboard.press('Tab');
    if (await page.evaluate((s) => !!document.activeElement?.closest(s), selector)) break;
  }
  return page.evaluate(() => { const el = document.activeElement; const cs = getComputedStyle(el); return { text: el.textContent.trim().slice(0, 40), outline: `${cs.outlineStyle} ${cs.outlineWidth} ${cs.outlineColor}`, shadow: cs.boxShadow }; });
}
for (const scheme of ['light', 'dark']) {
  for (const [dev, w, h] of [['desktop', 1440, 900], ['phone', 390, 844]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dev === 'phone' ? 2 : 1, colorScheme: scheme });
    const tag = `${dev}-${scheme}`;
    let { page, msgs } = await open(ctx, '?mock=5.6&mock_hold');
    await page.locator('button', { hasText: 'Started a run' }).first().click();   // back to the start_run moment
    await page.waitForTimeout(600);
    const sum = page.locator('.lv-choice summary');
    const found = await sum.count();
    let focus = null;
    if (found) { focus = await focusOf(page, '.lv-choice summary'); await sum.click(); await page.waitForTimeout(300); await page.locator('.lv-choice').scrollIntoViewIfNeeded(); }
    await page.screenshot({ path: `${out}/live-choice-${tag}.png`, fullPage: dev === 'phone' });
    report.push({ shot: `live-choice-${tag}`, found, text: found ? (await page.locator('.lv-choice').innerText()).slice(0, 400) : null, focus, hscroll: await hscroll(page), errors: msgs.splice(0) });
    await page.close();
    ({ page, msgs } = await open(ctx, `?run=${encodeURIComponent(run)}&packers&packer=v4-s1&mock_hold`));
    await page.locator('button.trail-open').first().click();
    await page.waitForTimeout(800);
    await page.locator('.trail-btn', { hasText: 'Packers' }).first().click();
    await page.waitForTimeout(400);
    const num = page.locator('.trail-numbers summary');
    const nfound = await num.count();
    let nfocus = null;
    if (nfound) { nfocus = await focusOf(page, '.trail-numbers summary'); await num.click(); await page.waitForTimeout(300); await page.locator('.trail-numbers').scrollIntoViewIfNeeded(); }
    await page.screenshot({ path: `${out}/trail-numbers-${tag}.png` });
    report.push({ shot: `trail-numbers-${tag}`, found: nfound, inferred: nfound ? (await page.locator('.trail-inferred').innerText()).slice(0, 900) : null, focus: nfocus, hscroll: await hscroll(page), errors: msgs.splice(0) });
    await ctx.close();
  }
}
await browser.close();
fs.writeFileSync(`${out}/report.json`, JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
