// Demo video of the packing story: one real run played end to end, then its run record.
// Usage: node e2e/demo-story.mjs <base-url> <out-dir> <run-id> [--name story-demo]
//   <base-url> is the V4 API serving the built dist/ (or the Vite dev server with the API behind /api). The run must
//   exist on that server and should have recorded steps (any run packed by this V4 does). Nothing is mocked: steps 4
//   and 5 replay what the packer recorded, step 6 replays every packer's recorded search side by side.
//   PW_CHROMIUM may point at a Chromium binary (the bundled headless shell is missing on some machines).
// Writes <out-dir>/<name>.webm (1440 x 900) and prints its length, size, the steps it passed through and any console
// errors.
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const [base, out, run] = args;
if (!run) { console.error('usage: node e2e/demo-story.mjs <base-url> <out-dir> <run-id> [--name story-demo]'); process.exit(2); }
const name = args.includes('--name') ? args[args.indexOf('--name') + 1] : 'story-demo';
fs.mkdirSync(out, { recursive: true });
const tmp = fs.mkdtempSync(path.join(out, '.rec-'));
const size = { width: 1440, height: 900 };
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'],
});
const ctx = await browser.newContext({ viewport: size, recordVideo: { dir: tmp, size }, reducedMotion: 'no-preference' });
const page = await ctx.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
const beat = (ms) => page.waitForTimeout(ms);
const t0 = Date.now();

// 1. The story opens on the brief, in the mission's own words. The CLI drawer stays open, so each step shows the
//    command that gives the same data.
await page.goto(`${base}/?run=${encodeURIComponent(run)}&step=1`, { waitUntil: 'networkidle' });
await page.waitForSelector('.stage3d canvas', { timeout: 60000 });
await beat(1500);
await page.locator('details.cli summary').click();
await beat(1200);

// 2. Play: the story advances by itself through all eight steps (placing and the search frame by frame).
const seen = [];
await page.getByRole('button', { name: 'Play', exact: true }).click();
const deadline = Date.now() + 150000;
for (;;) {
  const st = await page.evaluate(() => ({ step: document.querySelector('.story')?.getAttribute('data-step'), label: document.querySelector('.tb-label')?.textContent, playing: document.querySelector('.tb-play')?.getAttribute('aria-pressed') }));
  const key = `${st.step}: ${st.label}`;
  if (seen[seen.length - 1] !== key) seen.push(key);
  if (st.step === 'result' && st.playing === 'false') break;
  if (Date.now() > deadline) { errors.push('playback did not reach the result in 150 s'); break; }
  await beat(250);
}
await beat(2500);

// 3. The result links to the run record: open it and scroll through the working record.
//    The button writes the record (generate_build_log) and opens it in a new tab; the video follows it in this tab.
const btn = page.getByRole('button', { name: /Open the run record/ });
await btn.hover();
await beat(1200);
const [tab] = await Promise.all([ctx.waitForEvent('page'), btn.click()]);
await page.getByRole('status').filter({ hasText: 'Written from the run' }).waitFor({ timeout: 60000 });
await beat(1200);
await tab.waitForURL(/buildlogs/, { timeout: 60000 });
const href = tab.url();
await tab.close();
await page.goto(href, { waitUntil: 'load' });
await beat(2200);
// status and totals first, then each of the record's tabs in turn
for (let i = 0; i < 2; i += 1) { await page.mouse.wheel(0, 600); await beat(1100); }
for (const t of ['process', 'issues', 'latest', 'parts']) {
  const a = page.locator(`.tabs a[data-tab="${t}"]`);
  if (!(await a.count())) continue;
  await a.click();
  await beat(900);
  await page.mouse.wheel(0, 500);
  await beat(1300);
  await page.evaluate(() => document.querySelector('.tabs').scrollIntoView({ block: 'start' }));
  await beat(400);
}
await beat(800);

const video = await page.video().path(); // the story tab's own recording, not the record tab's
await ctx.close();
const dest = path.join(out, `${name}.webm`);
fs.renameSync(video, dest);
fs.rmSync(tmp, { recursive: true, force: true });
await browser.close();
console.log(JSON.stringify({ video: dest, seconds: +((Date.now() - t0) / 1000).toFixed(1), bytes: fs.statSync(dest).size, run, steps: seen, errors }, null, 1));
