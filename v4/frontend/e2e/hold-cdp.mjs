// Holds one page open in Chromium (GPU through Metal) with a DevTools port, for `impeccable detect --cdp`.
// Usage: node hold.mjs <url> <port> <width> <height> [click-selector-text]
import { chromium } from '@playwright/test';
const [url, port, w, h, click] = process.argv.slice(2);
const b = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', `--remote-debugging-port=${port}`] });
const p = await (await b.newContext({ viewport: { width: Number(w), height: Number(h) } })).newPage();
await p.goto(url, { waitUntil: 'domcontentloaded', timeout: 120000 });
await p.waitForSelector('canvas', { state: 'attached', timeout: 120000 });
await p.waitForTimeout(2500);
if (click) { await p.getByRole('button', { name: new RegExp(click) }).first().click(); await p.waitForTimeout(800); }
console.log('ready');
process.on('SIGTERM', async () => { await b.close(); process.exit(0); });
setInterval(() => {}, 1 << 30);
