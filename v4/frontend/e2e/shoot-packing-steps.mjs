// Screenshots and checks of "see how it was packed" (docs/agent/live/PACKING-STEPS-BRIEF.md), one shot at a time.
// The live view long-polls the activity feed, so pages are taken at domcontentloaded plus the selectors, never networkidle.
// Real server: the V4 API serving dist/ on a data folder whose newest activity line names the recorded UAV-bay run
// (custom container, no brackets, no shift). Replayed sample: ?mock=40&mock_hold (the 3U run 57e7, brackets and a
// centre-of-mass shift). Desktop 1440 x 900 and phone 390 x 844, light and dark OS themes, reduced motion so each
// shot is the step's end state. Prints, per shot, sideways scroll and console errors; then a keyboard probe (the
// control is reachable, focus is visible, arrows step, Escape returns to the live view with focus on the control).
// Usage: node e2e/shoot-packing-steps.mjs <base-url> <out-dir>
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const [base, out] = process.argv.slice(2);
if (!out) { console.error('usage: node e2e/shoot-packing-steps.mjs <base-url> <out-dir>'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  // the GPU through ANGLE on Metal (macOS): software WebGL (swiftshader) took five cores per shot on this machine
  args: process.env.PW_SOFTWARE_GL ? ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] : ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'],
});
const SIZES = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } };
// [name, query, steps to the right after opening (null: do not open; 'story': the story screen as it opens)]
const SHOTS = [
  ['uav-done', '', null],
  ['uav-part3', '', 2],
  ['uav-part6', '', 5],
  ['cubesat-part2', '?mock=40&mock_hold', 1],
  ['cubesat-shift', '?mock=40&mock_hold', 5],
  // the story's placing step on the same run and layout, which shows the same sentence
  ['story-part3', '?run=run-20261115-180434-4822&variant=v1-s1&step=4&frame=3', 'story'],
];
const only = process.env.ONLY ? process.env.ONLY.split(',') : null;
const report = [];

async function open(page, q, steps) {
  await page.goto(`${base}/${q}`, { waitUntil: 'domcontentloaded', timeout: 120000 });
  await page.waitForSelector('canvas', { state: 'attached', timeout: 120000 });
  if (steps === 'story') { await page.waitForTimeout(3500); return; }
  await page.waitForSelector('.pk-open', { timeout: 60000 });
  if (steps == null) { await page.waitForTimeout(2500); return; }
  await page.click('.pk-open');
  await page.waitForSelector('.pk-count', { timeout: 30000 });
  await page.waitForFunction(() => /Part 1 of/.test(document.querySelector('.pk-count')?.textContent ?? ''), null, { timeout: 30000 });
  for (let i = 0; i < steps; i += 1) await page.keyboard.press('ArrowRight');
  await page.waitForTimeout(2500);
}

for (const [shot, q, steps] of SHOTS) {
  for (const [size, vp] of Object.entries(SIZES)) {
    for (const scheme of ['light', 'dark']) {
      const name = `${shot}-${size}-${scheme}`;
      if (only && !only.some((o) => name.includes(o))) continue;
      const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: size === 'phone' ? 2 : 1, colorScheme: scheme, reducedMotion: 'reduce' });
      const page = await ctx.newPage();
      const errors = [];
      page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
      page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
      try {
        await open(page, q, steps);
        const hscroll = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
        const counter = await page.evaluate(() => document.querySelector('.pk-count')?.textContent ?? null);
        await page.screenshot({ path: path.join(out, `${name}.png`), fullPage: size === 'phone', timeout: 180000 });
        report.push({ shot: name, hscroll, counter, errors });
      } catch (e) {
        report.push({ shot: name, failed: String(e).split('\n')[0], errors });
      }
      await ctx.close();
    }
  }
}

// keyboard probe, desktop light, on the real server
if (!only || only.includes('probe')) {
  const ctx = await browser.newContext({ viewport: SIZES.desktop, colorScheme: 'light', reducedMotion: 'reduce' });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  const focused = () => page.evaluate(() => {
    const el = document.activeElement; const cs = el && getComputedStyle(el);
    return el ? { cls: String(el.className), text: (el.getAttribute('aria-label') ?? el.textContent ?? '').trim().slice(0, 50), outline: `${cs.outlineStyle} ${cs.outlineWidth} ${cs.outlineColor}` } : null;
  });
  const probe = {};
  try {
    await page.goto(`${base}/`, { waitUntil: 'domcontentloaded', timeout: 120000 });
    await page.waitForSelector('.pk-open', { timeout: 60000 });
    let f = null;
    for (let i = 0; i < 80; i += 1) { await page.keyboard.press('Tab'); f = await focused(); if (f?.cls.includes('pk-open')) break; }
    probe.controlByTab = f;
    await page.screenshot({ path: path.join(out, 'probe-focus-control.png') });
    await page.keyboard.press('Enter');
    await page.waitForSelector('.pk-count');
    probe.afterOpen = { focused: await focused(), counter: await page.textContent('.pk-count') };
    await page.keyboard.press('ArrowRight'); await page.keyboard.press('ArrowRight');
    probe.afterTwoRight = await page.textContent('.pk-count');
    await page.keyboard.press('End');
    probe.afterEnd = await page.textContent('.pk-count');
    probe.focusAtEnd = await focused();
    await page.keyboard.press('Home');
    probe.afterHome = await page.textContent('.pk-count');
    probe.stillFocused = await focused();
    await page.keyboard.press('Enter');
    probe.afterEnterOnNext = await page.textContent('.pk-count');
    await page.screenshot({ path: path.join(out, 'probe-focus-next.png') });
    await page.keyboard.press('Tab');
    probe.tabAfterNext = await focused();
    await page.keyboard.press('Escape');
    await page.waitForSelector('.pk-open', { timeout: 10000 });
    await page.waitForTimeout(200);
    probe.afterEscape = { focused: await focused(), hud: await page.$('.pk-hud') !== null };
  } catch (e) {
    probe.failed = String(e).split('\n')[0];
  }
  probe.errors = errors;
  report.push({ shot: 'probe', ...probe });
  await ctx.close();
}

await browser.close();
fs.writeFileSync(path.join(out, 'shots.json'), JSON.stringify(report, null, 2));
console.log(JSON.stringify(report, null, 2));
