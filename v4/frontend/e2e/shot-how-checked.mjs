// Screenshots of one stage sheet group with one item opened (default: Verification › Structure and vibration ›
// First natural frequency, showing How it's checked), desktop and phone, light and dark.
// Usage: node e2e/shot-how-checked.mjs <base url> <run id> <out dir> [stage] [group title] [item title] [prefix]
import { chromium } from 'playwright';
const [base, run, out, stageKey = 'verification', groupTitle = 'Structure and vibration',
  itemTitle = 'First natural frequency', prefix = 'how'] = process.argv.slice(2);
import { existsSync, readdirSync } from 'node:fs';
import { homedir } from 'node:os';
// the Chromium Playwright installed, whatever build this Playwright expects (PW_CHROMIUM overrides)
const cache = `${homedir()}/Library/Caches/ms-playwright`;
const found = existsSync(cache) ? readdirSync(cache).filter((d) => /^chromium-\d+$/.test(d)).sort().pop() : null;
const exe = process.env.PW_CHROMIUM || (found ? `${cache}/${found}/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing` : undefined);
const browser = await chromium.launch({ executablePath: exe, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'] });
for (const [name, vp] of [['desktop', { width: 1440, height: 900 }], ['phone', { width: 390, height: 844 }]]) {
  for (const scheme of ['light', 'dark']) {
    const page = await browser.newPage({ viewport: vp, colorScheme: scheme });
    const errors = [];
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    await page.goto(`${base}/?run=${run}&stage=${stageKey}`, { waitUntil: 'domcontentloaded' });
    await page.waitForSelector('.pl-group', { timeout: 20000 });
    const g = page.locator('details.pl-group', { hasText: groupTitle });
    await g.evaluate((el) => { el.open = true; });
    const it = g.locator('li.pl-item', { hasText: itemTitle }).locator('details').first();
    await it.evaluate((el) => { el.open = true; });
    await it.scrollIntoViewIfNeeded();
    await page.waitForTimeout(400);
    await page.screenshot({ path: `${out}/${prefix}-${name}-${scheme}.png`, fullPage: false });
    const wide = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    console.log(name, scheme, 'console errors', errors.length, 'sideways scroll', wide);
    await page.close();
  }
}
await browser.close();
