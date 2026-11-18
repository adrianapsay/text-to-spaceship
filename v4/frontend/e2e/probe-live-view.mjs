// Probes the live view on the replayed sample with the clock running: the status line and the moved part change as
// the packer's lines arrive, the screen ends on the story offer, keyboard focus is visible on the strip, no console
// errors. Usage: node e2e/probe-live-view.mjs <base-url>
import { chromium } from '@playwright/test';

const [base] = process.argv.slice(2);
const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
const page = await (await b.newContext({ viewport: { width: 1440, height: 900 } })).newPage();
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(e.message));
await page.goto(`${base}/?mock=0&mock_speed=2`, { waitUntil: 'networkidle' });
const seen = [];
for (let i = 0; i < 26; i += 1) {
  const s = await page.evaluate(() => ({
    status: document.querySelector('.lv-status')?.textContent,
    moved: document.querySelector('.co-card .co-s')?.textContent,
    state: document.querySelector('.live')?.getAttribute('data-state'),
    tiles: document.querySelectorAll('.lv-tiles li').length,
  }));
  const last = seen[seen.length - 1];
  if (!last || last.status !== s.status || last.state !== s.state || last.tiles !== s.tiles) seen.push({ t: i, ...s });
  await page.waitForTimeout(1000);
}
const offer = await page.locator('.lv-replay').getAttribute('href').catch(() => null);
// keyboard: tab to the first strip tile and read its focus outline
let focus = null;
for (let i = 0; i < 40; i += 1) {
  await page.keyboard.press('Tab');
  focus = await page.evaluate(() => { const a = document.activeElement; return a?.classList.contains('tile') ? getComputedStyle(a).outlineStyle + ' ' + getComputedStyle(a).outlineWidth : null; });
  if (focus) break;
}
await page.keyboard.press('ArrowLeft');
const afterLeft = await page.evaluate(() => document.querySelector('.lv-now .p-label')?.textContent);
console.log(JSON.stringify({ seen, offer, focus, afterLeft, errors }, null, 1));
await b.close();
