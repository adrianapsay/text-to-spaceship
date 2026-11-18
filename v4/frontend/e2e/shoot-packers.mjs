// Screenshots and checks of packer transparency on a real run served by the V4 API (it serves dist/): the packer
// explorer mid-replay, the "How we got here" chain from the live view and the story, and the benchmark chart, at
// desktop 1440 x 900 and phone 390 x 844, in the light OS theme (the paper system is light in both themes; SCHEMES=light,dark
// to check). Prints console errors, sideways scroll and the keyboard focus ring per shot as JSON. WebGL on the GPU
// (ANGLE on Metal), never software GL: software rendering took five cores per shot and the machine froze under load.
// The live view long-polls the activity feed, so pages are taken at domcontentloaded plus a canvas, never networkidle.
// Usage: node e2e/shoot-packers.mjs <base-url> <out-dir> <run-id> [<variant-id>]
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [base, out, run, vid = 'v4-s1'] = process.argv.slice(2);
if (!run) { console.error('usage: node e2e/shoot-packers.mjs <base-url> <out-dir> <run-id> [<variant-id>]'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
const report = [];

async function open(ctx, query, canvas = true) {
  const page = await ctx.newPage();
  const msgs = [];
  page.on('console', (m) => { if (m.type() === 'error') msgs.push(`error: ${m.text()}`); });
  page.on('pageerror', (e) => msgs.push(`pageerror: ${e.message}`));
  page.on('response', (r) => { if (r.status() >= 400) msgs.push(`HTTP ${r.status()}: ${r.url()}`); });
  await page.goto(`${base}/${query}`, { waitUntil: 'domcontentloaded', timeout: 120000 });
  if (canvas) await page.waitForSelector('canvas', { state: 'attached', timeout: 120000 });
  await page.waitForTimeout(2500);
  const gl = await page.evaluate(() => { const c = document.createElement('canvas').getContext('webgl'); const d = c?.getExtension('WEBGL_debug_renderer_info'); return d ? c.getParameter(d.UNMASKED_RENDERER_WEBGL) : 'none'; });
  if (/swiftshader|llvmpipe|software/i.test(gl)) throw new Error(`software WebGL (${gl}); stopping`);
  return { page, msgs };
}
const hscroll = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
async function focusRing(page, selector) {
  for (let i = 0; i < 80; i += 1) {
    await page.keyboard.press('Tab');
    if (await page.evaluate((s) => !!document.activeElement?.closest(s), selector)) break;
  }
  return page.evaluate(() => { const el = document.activeElement; const cs = el && getComputedStyle(el); return el ? { tag: el.tagName, text: (el.getAttribute('aria-label') ?? el.textContent ?? '').trim().slice(0, 50), outline: `${cs.outlineStyle} ${cs.outlineWidth} ${cs.outlineColor}` } : null; });
}
async function shot(page, msgs, name, opts = {}) {
  await page.screenshot({ path: `${out}/${name}.png`, ...opts });
  report.push({ shot: name, hscroll: await hscroll(page), errors: msgs.splice(0) });
}

for (const scheme of (process.env.SCHEMES ?? 'light').split(',')) {
  for (const [dev, w, h] of [['desktop', 1440, 900], ['phone', 390, 844]]) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dev === 'phone' ? 2 : 1, hasTouch: dev === 'phone', colorScheme: scheme });
    const tag = `${dev}-${scheme}`;

    // the explorer, held on a recorded improvement mid-search (deterministic), then really playing
    let { page, msgs } = await open(ctx, `?run=${encodeURIComponent(run)}&packers&packer=${vid}&frame=4&mock_hold`);
    await shot(page, msgs, `explorer-mid-${tag}`, { fullPage: dev === 'phone' });
    if (scheme === 'light') {
      ({ page, msgs } = await open(ctx, `?run=${encodeURIComponent(run)}&packers&packer=v9-s1`));
      await page.waitForTimeout(1600);
      await shot(page, msgs, `explorer-playing-${tag}`);
      const label = await page.locator('.tb-label').innerText();
      report.push({ shot: `explorer-playing-${tag}`, frameLabel: label });
      await page.keyboard.press('ArrowRight');
      await page.waitForTimeout(900);
      report.push({ shot: `explorer-arrow-${tag}`, title: await page.locator('.pk-title').innerText(), url: page.url().replace(base, '') });
      report.push({ shot: `explorer-focus-${tag}`, focus: await focusRing(page, '.tile') });
      // the chart alone, then its table view
      const bench = page.locator('.bench');
      await bench.scrollIntoViewIfNeeded();
      await bench.screenshot({ path: `${out}/chart-v3-${tag}.png` });
      await page.getByRole('tab', { name: 'Briefs' }).click();
      await bench.screenshot({ path: `${out}/chart-v4-${tag}.png` });
      await page.getByRole('tab', { name: 'Nesting' }).click();
      await bench.screenshot({ path: `${out}/chart-nesting-${tag}.png` });
      await page.getByRole('tab', { name: 'Benchmark' }).click();
      await page.getByRole('button', { name: 'Show as a table' }).click();
      await bench.screenshot({ path: `${out}/chart-v3-table-${tag}.png` });
      report.push({ shot: `chart-${tag}`, errors: msgs.splice(0) });
    }

    // the live view on the finished run (no query pins the newest run in the feed): the two links on the panel
    ({ page, msgs } = await open(ctx, ''));
    await shot(page, msgs, `live-done-${tag}`, { fullPage: dev === 'phone' });
    // "How we got here" from there, the packers link open
    await page.getByRole('button', { name: /How we got here/ }).first().click();
    await page.getByRole('button', { name: /^Packers/ }).click();
    await page.waitForTimeout(300);
    await shot(page, msgs, `trail-live-${tag}`);
    report.push({ shot: `trail-focus-${tag}`, focus: await focusRing(page, '.trail-sheet') });
    await page.keyboard.press('Escape');
    report.push({ shot: `trail-closed-${tag}`, open: await page.locator('.trail-sheet').count() });

    // and from the story, the parts link open
    ({ page, msgs } = await open(ctx, `?run=${encodeURIComponent(run)}&trail`));
    await page.getByRole('button', { name: /^Parts/ }).click();
    await page.waitForTimeout(300);
    await shot(page, msgs, `trail-story-${tag}`);
    await ctx.close();
  }
}
await browser.close();
fs.writeFileSync(`${out}/report.json`, JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
