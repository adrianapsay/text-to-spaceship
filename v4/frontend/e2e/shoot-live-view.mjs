// Screenshots of the live view on the replayed sample conversation (?mock, no V4 server needed): waiting, mid-pack and
// done, at desktop 1440 x 900 and phone 390 x 844, in the light and dark OS themes. Prints console errors and sideways
// scroll per shot as JSON.
// Usage: node e2e/shoot-live-view.mjs <base-url> <out-dir> [mid-seconds]
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const [base, out, midS = '22'] = process.argv.slice(2);
if (!out) { console.error('usage: node e2e/shoot-live-view.mjs <base-url> <out-dir> [mid-seconds]'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'],
});
const STATES = {
  waiting: '?mock=waiting',
  mid: `?mock=${midS}&mock_hold`,
  done: '?mock=40&mock_hold',
};
const SIZES = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } };
const report = [];
const only = process.env.ONLY ? process.env.ONLY.split(',') : null;
for (const [state, q] of Object.entries(STATES)) {
  for (const [size, vp] of Object.entries(SIZES)) {
    for (const scheme of ['light', 'dark']) {
      const name = `live-${state}-${size}-${scheme}`;
      if (only && !only.some((o) => name.includes(o))) continue;
      if (process.env.SKIP_EXISTING && fs.existsSync(path.join(out, `${name}.png`))) continue;
      // WebGL runs in software here, so a busy machine can stall a shot: each gets two tries.
      for (let attempt = 1; attempt <= 2; attempt += 1) {
        const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: size === 'phone' ? 2 : 1, colorScheme: scheme, reducedMotion: 'reduce' });
        const page = await ctx.newPage();
        const errors = [];
        page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
        page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
        try {
          await page.goto(`${base}/${q}`, { waitUntil: 'networkidle', timeout: 120000 });
          await page.waitForSelector('canvas', { state: 'attached', timeout: 120000 });
          await page.waitForTimeout(state === 'waiting' ? 2000 : 4500);
          const hscroll = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
          await page.screenshot({ path: path.join(out, `${name}.png`), fullPage: size === 'phone', timeout: 180000 });
          report.push({ shot: name, hscroll, errors });
          await ctx.close();
          break;
        } catch (e) {
          await ctx.close().catch(() => undefined);
          if (attempt === 2) report.push({ shot: name, failed: String(e).split('\n')[0] });
        }
      }
    }
  }
}
await browser.close();
console.log(JSON.stringify(report, null, 1));
