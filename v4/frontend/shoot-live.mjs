// Screenshots and checks of the Run screen on live V4 runs, served by the V4 API itself (it serves dist/).
// Usage: node shoot-live.mjs <base-url> <out-dir> <certified-run-id> <no-certified-run-id>
// Desktop 1440 x 900 and phone 390 x 844. Prints console messages, failed requests and sideways scroll per shot as JSON.
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [base, out, certRun, failRun] = process.argv.slice(2);
if (!failRun) { console.error('usage: node shoot-live.mjs <base-url> <out-dir> <certified-run-id> <no-certified-run-id>'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'],
});
const report = [];

async function open(ctx, query) {
  const page = await ctx.newPage();
  const msgs = [];
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') msgs.push(`${m.type()}: ${m.text()}`); });
  page.on('pageerror', (e) => msgs.push(`pageerror: ${e.message}`));
  page.on('requestfailed', (r) => msgs.push(`requestfailed: ${r.url()}`));
  page.on('response', (r) => { if (r.status() >= 400) msgs.push(`HTTP ${r.status()}: ${r.url()}`); });
  await page.goto(`${base}/${query}`, { waitUntil: 'networkidle' });
  await page.waitForSelector('canvas');
  await page.waitForTimeout(1500);
  return { page, msgs };
}
const hscroll = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
const errorsOnly = (msgs) => msgs.filter((m) => !m.startsWith('warning:'));
async function record(page, msgs, shot) {
  report.push({ shot, hscroll: await hscroll(page), errors: errorsOnly(msgs), warnings: [...new Set(msgs.filter((m) => m.startsWith('warning:')))] });
}

/** Tabs until the focused element matches, then returns its outline as computed (visible focus check). */
async function tabTo(page, test, max = 60) {
  for (let i = 0; i < max; i += 1) {
    await page.keyboard.press('Tab');
    const hit = await page.evaluate(test);
    if (hit) break;
  }
  return page.evaluate(() => {
    const el = document.activeElement; const cs = el && getComputedStyle(el);
    return el ? { tag: el.tagName, cls: el.className, label: el.getAttribute('aria-label') ?? el.textContent?.trim().slice(0, 60), outline: `${cs.outlineStyle} ${cs.outlineWidth} ${cs.outlineColor}`, boxShadow: cs.boxShadow } : null;
  });
}

for (const [name, w, h] of [['desktop', 1440, 900], ['phone', 390, 844]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: name === 'phone' ? 2 : 1, hasTouch: name === 'phone' });

  // the certified run, best variant
  let { page, msgs } = await open(ctx, `?run=${certRun}`);
  await page.screenshot({ path: `${out}/${name}-certified.png` });
  await page.screenshot({ path: `${out}/${name}-certified-full.png`, fullPage: true });
  await record(page, msgs, `${name}-certified`);
  if (name === 'desktop') {
    const btn = await tabTo(page, () => document.activeElement?.classList.contains('btn-primary'));
    await page.screenshot({ path: `${out}/${name}-certified-focus-button.png` });
    const row = await tabTo(page, () => document.activeElement?.classList.contains('vrow'));
    await page.keyboard.press('Tab');
    await page.screenshot({ path: `${out}/${name}-certified-focus-rail.png` });
    const stage = await tabTo(page, () => document.activeElement?.classList.contains('stage-view'));
    await page.keyboard.press('ArrowLeft'); await page.keyboard.press('ArrowLeft');
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${out}/${name}-certified-focus-stage.png` });
    report.push({ shot: `${name}-focus`, focused: { btn, row, stage } });
  }
  await page.close();

  // the run with no certified layout: opens on the closest variant with its first failing check open
  ({ page, msgs } = await open(ctx, `?run=${failRun}`));
  await page.screenshot({ path: `${out}/${name}-no-certified.png` });
  await page.screenshot({ path: `${out}/${name}-no-certified-full.png`, fullPage: true });
  if (name === 'phone') {
    await page.getByRole('button', { name: 'See what failed' }).click();
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${out}/${name}-no-certified-check.png` });
  }
  await record(page, msgs, `${name}-no-certified`);
  await page.close();

  // a V1 variant that could not place two parts
  ({ page, msgs } = await open(ctx, `?run=${failRun}&variant=v1-s1`));
  await page.screenshot({ path: `${out}/${name}-no-certified-v1-unplaced.png` });
  await record(page, msgs, `${name}-no-certified-v1-unplaced`);
  await page.close();
  await ctx.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 1));
