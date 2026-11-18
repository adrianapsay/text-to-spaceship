// Screenshots and checks for the Run screen. Usage: node shoot.mjs <base-url> <out-dir>
// Desktop 1440 x 900 and phone 390 x 844, each with a certified (v4-s1) and an uncertified (v4-s3) variant.
// Prints console errors and horizontal overflow per shot as JSON.
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [base = 'http://127.0.0.1:5179', out = '.'] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
// PW_CHROMIUM points at an already installed Chromium when this Playwright's own build is not downloaded.
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'],
});
const report = [];

async function open(ctx, query) {
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`${m.type()}: ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('requestfailed', (r) => errors.push(`requestfailed: ${r.url()}`));
  await page.goto(`${base}/${query}`, { waitUntil: 'networkidle' });
  await page.waitForSelector('canvas');
  await page.waitForTimeout(1200);
  return { page, errors };
}
const hscroll = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

for (const [name, w, h] of [['desktop', 1440, 900], ['phone', 390, 844]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: name === 'phone' ? 2 : 1, hasTouch: name === 'phone' });

  // certified
  let { page, errors } = await open(ctx, '?variant=v4-s1');
  await page.screenshot({ path: `${out}/${name}-certified.png` });
  await page.screenshot({ path: `${out}/${name}-certified-full.png`, fullPage: true });
  report.push({ shot: `${name}-certified`, hscroll: await hscroll(page), errors: [...errors] });

  // a BOM row lights its parts
  await page.getByRole('button', { name: /CubeSpace CubeWheel CW0162, light its 3 units/ }).click();
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${out}/${name}-bom-lights-parts.png` });
  await page.close();

  // uncertified: its first failing check opens by itself
  ({ page, errors } = await open(ctx, '?variant=v4-s3'));
  await page.screenshot({ path: `${out}/${name}-not-certified.png` });
  if (name === 'phone') {
    await page.getByRole('button', { name: 'See what failed' }).click();
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${out}/${name}-not-certified-check.png` });
  }
  report.push({ shot: `${name}-not-certified`, hscroll: await hscroll(page), errors: [...errors] });

  // a part's Why detail
  await page.getByRole('button', { name: /^Parts/ }).click();
  await page.locator('.rows .row').nth(3).click();
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${out}/${name}-part.png` });
  report.push({ shot: `${name}-part`, hscroll: await hscroll(page), errors: [...errors] });
  await page.close();

  // a pair failure with a proof level, and the Front view
  ({ page, errors } = await open(ctx, '?variant=v1-s2'));
  await page.getByRole('button', { name: 'Front', exact: true }).click();
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${out}/${name}-pair-front-view.png` });
  report.push({ shot: `${name}-pair-front-view`, hscroll: await hscroll(page), errors: [...errors] });

  if (name === 'desktop') {
    await page.keyboard.press('Tab');
    for (let i = 0; i < 40; i += 1) {
      const isStage = await page.evaluate(() => document.activeElement?.classList.contains('stage-view'));
      if (isStage) break;
      await page.keyboard.press('Tab');
    }
    await page.keyboard.press('ArrowLeft');
    await page.keyboard.press('ArrowLeft');
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${out}/${name}-keyboard-focus.png` });
  }
  await page.close();
  await ctx.close();
}
// live mode with no V4 server running: the page must say so plainly instead of showing sample data
{
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(`${base}/?run=run-that-needs-the-server`, { waitUntil: 'networkidle' });
  await page.waitForSelector('[role="alert"]');
  await page.screenshot({ path: `${out}/desktop-live-no-server.png` });
  report.push({ shot: 'desktop-live-no-server', text: (await page.locator('[role="alert"]').innerText()).replace(/\s+/g, ' ') });
  await ctx.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 1));
