// Interaction checks on the packing story against a running V4 app: click a part on the model (step 3), the turn
// buttons, the step 6 replay under reduced motion, a Tab walk, and a scan of the rendered copy for "Label: text" colon
// constructions. Prints JSON. Usage: node e2e/probe-story.mjs <base-url> <out-dir> <run-id> [<run-id without a certified layout>]
//   PW_CHROMIUM may point at a Chromium binary.
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [base, out, run, nocert] = process.argv.slice(2);
fs.mkdirSync(out, { recursive: true });
const b = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const report = {};
const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
const p = await ctx.newPage();
const errors = [];
p.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
p.on('pageerror', (e) => errors.push(e.message));

// 1. click a part on step 3: the part nearest the stage centre-right is a bench part
await p.goto(`${base}/?run=${run}&step=3`, { waitUntil: 'networkidle' });
await p.waitForSelector('.stage3d canvas'); await p.waitForTimeout(2000);
const box = await p.locator('.stage3d canvas').boundingBox();
let picked = null;
for (const [fx, fy] of [[0.53, 0.68], [0.6, 0.66], [0.66, 0.7], [0.48, 0.7], [0.72, 0.7]]) {
  await p.mouse.click(box.x + box.width * fx, box.y + box.height * fy);
  await p.waitForTimeout(400);
  picked = await p.evaluate(() => ({
    tab: document.querySelector('[role="tab"][aria-selected="true"]')?.textContent,
    row: document.querySelector('.prow[aria-pressed="true"] .prow-n')?.textContent ?? null,
    callout: [...document.querySelectorAll('.slot .co-t')].map((x) => x.textContent)[0] ?? null,
  }));
  if (picked.row) break;
}
await p.screenshot({ path: `${out}/probe-pick-part.png` });
report.click_part = picked;

// 2. turn buttons move the camera
const before = await p.screenshot();
await p.click('button[aria-label="Turn the model right"]'); await p.waitForTimeout(300);
const after = await p.screenshot();
report.turn_changes_view = !before.equals(after);
await p.screenshot({ path: `${out}/probe-turned.png` });

// 3. Tab walk on step 7
await p.goto(`${base}/?run=${run}&step=7`, { waitUntil: 'networkidle' }); await p.waitForTimeout(1500);
const stops = [];
for (let i = 0; i < 40; i += 1) {
  await p.keyboard.press('Tab');
  stops.push(await p.evaluate(() => { const a = document.activeElement; const s = a && getComputedStyle(a); return a ? `${a.tagName.toLowerCase()}|${(a.getAttribute('aria-label') || a.textContent || '').trim().slice(0, 32)}|${s.outlineStyle} ${s.outlineWidth}` : null; }));
}
report.tab_stops = stops;

// 4. copy scan: "Label: text" at the start of any text node, on every step
const colons = [];
for (let s = 1; s <= 8; s += 1) {
  await p.goto(`${base}/?run=${run}&step=${s}`, { waitUntil: 'networkidle' }); await p.waitForTimeout(s === 6 ? 7500 : 1200);
  for (const t of ['Overview', 'Numbers', 'Sources']) {
    await p.click(`[role="tab"]:has-text("${t}")`); await p.waitForTimeout(100);
    const hits = await p.evaluate(() => {
      const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); const out = [];
      for (let n = w.nextNode(); n; n = w.nextNode()) { const x = n.textContent.trim(); if (/^[A-Z][\w ,'()-]{1,40}: \S/.test(x) && !/^\d/.test(x)) out.push(x.slice(0, 80)); }
      return out;
    });
    for (const h of hits) colons.push(`step ${s} ${t}: ${h}`);
  }
}
report.colon_constructions = [...new Set(colons)];
await ctx.close();

// 5. reduced motion: the step 6 replay still runs, frame by frame, and its button stays
const rctx = await b.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce' });
const r = await rctx.newPage();
await r.goto(`${base}/?run=${run}&step=6`, { waitUntil: 'networkidle' });
await r.waitForTimeout(1500);
const mid = await r.evaluate(() => document.querySelector('.v-clock')?.textContent ?? null);
await r.waitForTimeout(8000);
report.reduced_motion = { clock_midway: mid, replay_button_after: await r.locator('.v-ghost').count() };
await r.screenshot({ path: `${out}/probe-reduced-6.png` });
await rctx.close();

// 6. the run with no certified layout: what step 7 says
if (nocert) {
  const nctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
  const n = await nctx.newPage();
  await n.goto(`${base}/?run=${nocert}&step=7`, { waitUntil: 'networkidle' }); await n.waitForTimeout(1800);
  report.nocert_step7 = await n.evaluate(() => ({
    sentence: document.querySelector('.p-sentence')?.textContent,
    callouts: [...document.querySelectorAll('.slot .co')].map((c) => ({ title: c.querySelector('.co-t')?.textContent, ok: !!c.querySelector('.shape-ok'), line: c.querySelector('.co-l')?.textContent })),
  }));
  await nctx.close();
}
report.console_errors = errors;
await b.close();
console.log(JSON.stringify(report, null, 1));
