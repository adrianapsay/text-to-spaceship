// Screenshots of the packing story: all eight steps of a real run at desktop 1440 x 900 and phone 390 x 844, against a
// running V4 app (Vite dev or the built app served by the API). Prints, per shot,
// console errors, failed requests and sideways scroll as JSON.
// Usage: node e2e/shoot-story.mjs <base-url> <out-dir> <run-id> [--prefix name] [--steps 1,4,5] [--frame 3]
//   [--variant v4-s2] [--sizes desktop,phone] [--brief (also the Brief screen)]
//   PW_CHROMIUM may point at a Chromium binary (the bundled headless shell is missing on some machines).
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const args = process.argv.slice(2);
const [base, out, run] = args;
if (!run) { console.error('usage: node e2e/shoot-story.mjs <base-url> <out-dir> <run-id> [--prefix name] [--steps 1,2] [--frame k] [--sizes desktop,phone]'); process.exit(2); }
const opt = (k, d) => { const i = args.indexOf(k); return i < 0 ? d : args[i + 1]; };
const prefix = opt('--prefix', 'story');
const stepsWanted = opt('--steps', '1,2,3,4,5,6,7,8').split(',').map(Number);
const frame = opt('--frame', null);
const sizesWanted = opt('--sizes', 'desktop,phone').split(',');
const variant = opt('--variant', null);
const withBrief = args.includes('--brief');
fs.mkdirSync(out, { recursive: true });

const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
const SIZES = [['desktop', 1440, 900, 1], ['phone', 390, 844, 2]].filter((s) => sizesWanted.includes(s[0]));
const report = [];
const NAMES = ['brief', 'space', 'parts', 'placing', 'search', 'variants', 'checks', 'result'];

for (const [size, w, h, dpr] of SIZES) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dpr, hasTouch: size === 'phone', reducedMotion: 'no-preference' });
  const p = await ctx.newPage();
  const errors = [];
  p.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`${m.type()}: ${m.text()}`); });
  p.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  p.on('response', (r) => { if (r.status() >= 400) errors.push(`HTTP ${r.status()} ${new URL(r.url()).pathname}`); });
  if (withBrief) {
    errors.length = 0;
    await p.goto(`${base}/`, { waitUntil: 'networkidle' });
    await p.waitForTimeout(800);
    const file = `brief-${size}.png`;
    await p.screenshot({ path: `${out}/${file}`, fullPage: size === 'phone' });
    report.push({ shot: file, hscroll: await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), errors: [...errors] });
  }
  for (const s of stepsWanted) {
    errors.length = 0;
    const q = new URLSearchParams({ run, step: String(s) });
    if (frame) q.set('frame', frame);
    if (variant) q.set('variant', variant);
    await p.goto(`${base}/?${q.toString()}`, { waitUntil: 'networkidle' });
    await p.waitForSelector('.story', { timeout: 60000 });
    if (s !== 6) await p.waitForSelector('.stage3d canvas', { timeout: 60000 });
    // parts travel 0.4 to 0.5 s, step 6 replays every packer's search for 6 s and step 8 turns for 2.4 s; wait until
    // every motion has settled
    await p.waitForTimeout(s === 8 ? 3600 : s === 6 ? 8000 : 2200);
    const file = `${prefix}-${size}-${s}-${NAMES[s - 1]}.png`;
    await p.screenshot({ path: `${out}/${file}`, fullPage: size === 'phone' });
    const hscroll = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    report.push({ shot: file, hscroll, errors: [...errors] });
  }
  await ctx.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 2));
