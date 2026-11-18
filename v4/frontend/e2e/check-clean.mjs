// Checks of the clean story screen against a running V4 app: keyboard focus order and visibility, the callout detail
// and the who-decided sentence one hover or focus away, console errors, and sideways scroll at both widths.
// Usage: node e2e/check-clean.mjs <base-url> <out-dir> <run-id>
//   PW_CHROMIUM may point at a Chromium binary. Writes hover and focus screenshots and prints a JSON report.
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [base, out, run] = process.argv.slice(2);
if (!run) { console.error('usage: node e2e/check-clean.mjs <base-url> <out-dir> <run-id>'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
const report = {};
const shown = (p, sel) => p.evaluate((s) => { const el = document.querySelector(s); if (!el) return null; const cs = getComputedStyle(el); return cs.visibility === 'visible' && Number(cs.opacity) > 0.9; }, sel);

for (const [size, w, h] of [['desktop', 1440, 900], ['phone', 390, 844]]) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1, reducedMotion: 'no-preference' });
  const p = await ctx.newPage();
  const errors = [];
  p.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  p.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  const r = { errors };
  await p.goto(`${base}/?run=${encodeURIComponent(run)}&step=7&variant=v1-s1`, { waitUntil: 'networkidle' });
  await p.waitForSelector('.stage3d canvas', { timeout: 60000 });
  await p.waitForTimeout(1500);
  r.hscroll = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

  // keyboard: the first twenty Tab stops, each with a visible focus ring
  const stops = [];
  for (let i = 0; i < 20; i += 1) {
    await p.keyboard.press('Tab');
    stops.push(await p.evaluate(() => {
      const a = document.activeElement; if (!a || a === document.body) return null;
      const cs = getComputedStyle(a);
      const label = (a.getAttribute('aria-label') || a.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 48);
      return { tag: a.tagName.toLowerCase(), cls: a.className && typeof a.className === 'string' ? a.className.split(' ')[0] : '', label, ring: cs.outlineStyle !== 'none' && cs.outlineWidth !== '0px' };
    }));
  }
  r.tabStops = stops;
  r.allStopsRinged = stops.filter(Boolean).every((s) => s.ring);

  if (size === 'desktop') {
    // a callout's longer sentence, on keyboard focus and on hover
    const co = p.locator('.overlay .co[data-more]').first();
    r.calloutWithMore = await co.count();
    if (r.calloutWithMore) {
      await co.focus();
      await p.waitForTimeout(700);
      r.calloutDetailOnFocus = await p.evaluate(() => { const el = document.activeElement?.querySelector('.co-more'); if (!el) return null; const cs = getComputedStyle(el); return cs.visibility === 'visible' && Number(cs.opacity) > 0.9; });
      await p.screenshot({ path: `${out}/${size}-callout-focus.png` });
      await p.mouse.move(5, 5); await p.locator('body').focus().catch(() => undefined);
      await co.hover();
      await p.waitForTimeout(700);
      r.calloutDetailOnHover = await shown(p, '.overlay .co[data-more]:hover .co-more');
      await p.screenshot({ path: `${out}/${size}-callout-hover.png` });
    }
    // the who-decided sentence
    const who = p.locator('.who').first();
    await who.focus();
    await p.waitForTimeout(700);
    r.whoDetailOnFocus = await shown(p, '.who:focus .who-tip');
    r.whoAria = await who.getAttribute('aria-label');
    await p.screenshot({ path: `${out}/${size}-who-focus.png` });
  }
  // the CLI drawer starts closed and opens from its summary
  r.cliClosedAtStart = await p.evaluate(() => !document.querySelector('details.cli')?.open);
  report[size] = r;
  await ctx.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 1));
