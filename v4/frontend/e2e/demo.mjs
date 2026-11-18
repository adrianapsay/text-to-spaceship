// Demo video: drives one run through the V4 app (brief, run, checks, exploded view, BOM) and records it.
// Usage: node e2e/demo.mjs <base-url> <out-dir>
//   <base-url> is the V4 app with its API behind /api, e.g. the Vite dev server (npm run dev, T2S_V4_API=...) or the
//   V4 API serving the built dist/ (http://127.0.0.1:8769). The run is real: the demo brief is packed and certified
//   by the V4 engine on this machine, so the video shows what the engine did, not a mock.
// Writes <out-dir>/v4-demo.webm (1280 x 800) and prints its length and size. Re-record by running it again.
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const [base, out] = process.argv.slice(2);
if (!out) { console.error('usage: node e2e/demo.mjs <base-url> <out-dir>'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const tmp = fs.mkdtempSync(path.join(out, '.rec-'));
const size = { width: 1280, height: 800 };
const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
const ctx = await browser.newContext({ viewport: size, recordVideo: { dir: tmp, size } });
const page = await ctx.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
const t0 = Date.now();
const beat = (ms) => page.waitForTimeout(ms);
const glide = async (sel) => { await page.locator(sel).first().evaluate((el) => el.scrollIntoView({ behavior: 'smooth', block: 'center' })); await beat(1100); };

// 1. Brief: start from the demo brief; it validates as it loads.
await page.goto(`${base}/`, { waitUntil: 'networkidle' });
await beat(1600);
await page.getByRole('button', { name: 'Start from the demo brief' }).click();
await page.getByRole('heading', { name: 'Ready to design' }).waitFor({ timeout: 20000 });
await beat(1200);
await glide('#parts-h');
await beat(1400);
await glide('#limits-h');
await beat(1200);
await page.getByRole('button', { name: 'Design it' }).click();

// 2. Run: followed live until the run is done.
await page.waitForURL(/\?run=/);
await page.waitForSelector('canvas', { timeout: 180000 });
await page.waitForFunction(() => !document.body.innerText.includes('still going'), null, { timeout: 300000 });
await beat(2500);

// 3. Checks: a variant that fails, its first failure, then the certified best.
const failing = page.locator('.vrow[data-verdict="not_certified"]').first();
if (await failing.count()) {
  await failing.click();
  await beat(1800);
  await page.getByRole('button', { name: 'See what failed' }).click();
  await beat(3000);
}
await page.locator('.vrow[data-verdict="certified"]').first().click();
await beat(1600);
await page.locator('.check-row').first().click();
await beat(2600);

// 4. The 3D view: exploded, turned with the keyboard, then back together.
await page.getByRole('button', { name: 'Exploded' }).click();
await beat(1800);
await page.locator('.stage-view').focus();
for (let i = 0; i < 6; i += 1) { await page.keyboard.press('ArrowLeft'); await beat(180); }
await beat(1500);
await page.getByRole('button', { name: 'Exploded' }).click();
await beat(1400);

// 5. BOM.
await page.getByRole('button', { name: 'Get the BOM' }).click();
await beat(3500);

const runUrl = page.url();
await ctx.close();
const video = fs.readdirSync(tmp).find((f) => f.endsWith('.webm'));
const dest = path.join(out, 'v4-demo.webm');
fs.renameSync(path.join(tmp, video), dest);
fs.rmSync(tmp, { recursive: true, force: true });
await browser.close();
const seconds = (Date.now() - t0) / 1000;
console.log(JSON.stringify({ video: dest, seconds: +seconds.toFixed(1), bytes: fs.statSync(dest).size, run: new URL(runUrl).searchParams.get('run'), errors }, null, 1));
