// Side-by-side pairs: a reference site screenshot next to a story screenshot, composed in a page and captured with
// Playwright, so anyone can judge the family resemblance at a glance (docs/agent/04-story-brief.md, "The bar").
// Usage: node e2e/pair-refs.mjs <refs-dir> <shots-dir> <out-dir> <ref.png>:<shot.png>:<name>:<what to compare> ...
//   PAIR_LABEL names the Text-to-Spaceship side (default: the packing story).
//   The reference screenshots are third-party pages (Arduino, nTop, Drafter); they are read from refs-dir, which is not
//   committed, and each pair names its source.
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const [refs, shots, out, ...pairs] = process.argv.slice(2);
if (!pairs.length) { console.error('usage: node e2e/pair-refs.mjs <refs-dir> <shots-dir> <out-dir> <ref>:<shot>:<name>:<caption> ...'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
const p = await (await b.newContext({ viewport: { width: 1480, height: 600 }, deviceScaleFactor: 1 })).newPage();
const data = (f) => `data:image/png;base64,${fs.readFileSync(f).toString('base64')}`;
const SITE = { arduino: 'Arduino learn site', ntop: 'nTop', drafter: 'Drafter', cdfam: 'CDFAM ClaudeBot case study', gripper: 'Gripper build log' };
for (const spec of pairs) {
  const [ref, shot, name, caption = ''] = spec.split(':');
  const site = SITE[ref.split('-')[0]] ?? ref;
  const html = `<!doctype html><meta charset="utf-8"><style>
    body{margin:0;background:#f7efe0;font:500 12px/1.4 'IBM Plex Mono',ui-monospace,Menlo,monospace;color:#18213d;letter-spacing:.06em}
    .w{display:grid;grid-template-columns:1fr 1fr;gap:16px;padding:16px 16px 12px}
    figure{margin:0} img{display:block;width:100%;height:auto;box-shadow:0 0 0 1px #d7cbb9}
    figcaption{margin-top:8px;text-transform:uppercase} .c{padding:0 16px 16px;color:#5b5f6b;text-transform:none;letter-spacing:0;font:400 13px/1.4 system-ui,sans-serif}
    .sq{display:inline-block;width:8px;height:8px;background:#18213d;margin-right:8px}</style>
    <div class="w"><figure><img src="${data(path.join(refs, ref))}"><figcaption><span class="sq"></span>Reference, ${site} (screenshot 2026-11-15, ${ref})</figcaption></figure>
    <figure><img src="${data(path.join(shots, shot))}"><figcaption><span class="sq"></span>${process.env.PAIR_LABEL ?? 'Text-to-Spaceship packing story'} (${shot})</figcaption></figure></div>
    <p class="c">${caption}</p>`;
  await p.setContent(html, { waitUntil: 'load' });
  const h = await p.evaluate(() => document.body.scrollHeight);
  await p.setViewportSize({ width: 1480, height: h });
  await p.screenshot({ path: path.join(out, `pair-${name}.png`) });
  console.log(`pair-${name}.png`);
}
await b.close();
