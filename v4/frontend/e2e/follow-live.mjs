// Follows a live run on the story screen: starts `t2s4 run` (the CLI prints "Watch it at <url>"), opens that URL
// while the run packs, and records what the page says every second (the header's live line, the step counter, the
// step on screen) with a few screenshots, until the run has ended and the page shows its result.
// Usage: node e2e/follow-live.mjs <brief.json> <out-dir> [budget]
// Needs: the V4 API serving the built screen at T2S_V4_UI_URL on the same T2S_V4_DATA as the CLI; PW_CHROMIUM.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const [brief, out, budget = '2000'] = process.argv.slice(2);
const repo = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');
fs.mkdirSync(out, { recursive: true });
const cli = spawn('bash', [path.join(repo, 'v4/t2s4'), 'run', brief, '--budget', budget], { cwd: repo, env: process.env });
let cliOut = ''; let ended = false;
cli.stdout.on('data', (d) => { cliOut += d; });
cli.stderr.on('data', (d) => { cliOut += d; });
cli.on('exit', () => { ended = true; });
const url = await new Promise((res, rej) => {
  const t = setInterval(() => { const m = /Watch it at (\S+)/.exec(cliOut); if (m) { clearInterval(t); res(m[1]); } if (ended) { clearInterval(t); rej(new Error(cliOut)); } }, 100);
});
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
const t0 = Date.now();
await page.goto(url);
const samples = [];
let shot = 0; let lastKey = '';
for (let i = 0; i < 300; i += 1) {
  const s = await page.evaluate(() => ({
    verdict: document.querySelector('.verdict')?.textContent?.trim() ?? null,
    stamp: document.querySelector('.stamp')?.textContent?.trim() ?? null,
    counter: document.querySelector('.counter-t')?.textContent?.trim() ?? null,
    step: document.querySelector('.story')?.getAttribute('data-step') ?? null,
    wait: document.querySelector('.story-wait h1')?.textContent ?? null,
  }));
  const row = { t_s: +((Date.now() - t0) / 1000).toFixed(1), cli_done: ended, ...s };
  samples.push(row);
  const key = `${s.verdict}|${s.stamp}|${s.step}`;
  if (key !== lastKey && shot < 12) { await page.screenshot({ path: path.join(out, `live-${String(shot).padStart(2, '0')}-${s.step ?? 'wait'}.png`) }); shot += 1; lastKey = key; }
  if (ended && samples.filter((x) => x.cli_done).length > 4) break;
  await page.waitForTimeout(1000);
}
await page.screenshot({ path: path.join(out, 'live-final.png') });
fs.writeFileSync(path.join(out, 'follow.json'), JSON.stringify({ url, samples, console_errors: errors, cli_tail: cliOut.split('\n').slice(-14) }, null, 1));
console.log(JSON.stringify({ url, n: samples.length, first: samples[0], last: samples.at(-1), errors: errors.length }, null, 1));
await browser.close();
