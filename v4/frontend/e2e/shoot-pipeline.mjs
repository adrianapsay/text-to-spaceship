// Screenshots of the pipeline on the live view (docs/agent/live/PIPELINE-BRIEF.md): the row of six stages, the
// whole-pipeline sentence, a stage opened in the panel, and the centre of mass on the model. Desktop 1440 x 900 and
// phone 390 x 844, light and dark OS themes (paper in both). Prints console errors and sideways scroll per shot as JSON.
// Usage: node e2e/shoot-pipeline.mjs <base-url> <out-dir> [query]   (query: '' follows the feed, '?mock=40&mock_hold')
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const [base, out, query = ''] = process.argv.slice(2);
if (!out) { console.error('usage: node e2e/shoot-pipeline.mjs <base-url> <out-dir> [query]'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'],
});
const SIZES = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } };
const SHOTS = [
  { name: 'done', stage: null },
  { name: 'subsystems', stage: 'subsystems' },
  { name: 'verification', stage: 'verification' },
  { name: 'layout', stage: 'layout' },
];
const report = [];
const tag = query.includes('mock') ? 'mock' : 'real';
for (const scheme of ['light', 'dark']) {
  for (const [size, vp] of Object.entries(SIZES)) {
    for (const shot of SHOTS) {
      if (scheme === 'dark' && shot.stage && shot.stage !== 'verification') continue;
      const ctx = await browser.newContext({ viewport: vp, colorScheme: scheme, deviceScaleFactor: 1 });
      const page = await ctx.newPage();
      const errors = [];
      page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
      page.on('pageerror', (e) => errors.push(String(e)));
      await page.goto(`${base}/${query}`, { waitUntil: 'domcontentloaded' });
      await page.waitForSelector('.pl-tile', { timeout: 20000 });
      await page.waitForTimeout(1500);
      if (shot.stage) {
        await page.click(`.pl-tile[data-stage="${shot.stage}"]`);
        await page.waitForSelector('.pl-detail');
        await page.waitForTimeout(300);
      }
      const file = path.join(out, `${tag}-${shot.name}-${size}-${scheme}.png`);
      await page.screenshot({ path: file, fullPage: size === 'phone' });
      const sideways = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      const focused = shot.stage ? await page.evaluate(() => document.activeElement?.id || document.activeElement?.className || '') : null;
      report.push({ file: path.basename(file), errors, sideways, focused });
      await ctx.close();
    }
  }
}
// keyboard: Tab reaches the tiles, Enter opens one, Esc closes it and returns focus to the tile
{
  const ctx = await browser.newContext({ viewport: SIZES.desktop });
  const page = await ctx.newPage();
  await page.goto(`${base}/${query}`, { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.pl-tile');
  await page.focus('.pl-tile[data-stage="verification"]');
  await page.keyboard.press('Enter');
  await page.waitForSelector('.pl-detail');
  const opened = await page.evaluate(() => document.activeElement?.id);
  await page.keyboard.press('Escape');
  await page.waitForTimeout(100);
  const back = await page.evaluate(() => document.activeElement?.getAttribute('data-stage'));
  const closed = await page.evaluate(() => !document.querySelector('.pl-detail'));
  report.push({ keyboard: { opened, closed, focusBackOn: back } });
  await ctx.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 1));
