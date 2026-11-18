// Screenshots of the Phase 3e views (Brief screen, 3D view, variants explorer) at desktop 1440 x 900 and phone 390 x 844,
// against a running V4 app (Vite or the API serving dist/). Prints console errors and sideways scroll per shot as JSON.
// Usage: node e2e/shoot-ui2.mjs <base-url> <out-dir> [section ...]   sections: brief, stage, explorer (default: all)
//   <base-url> must reach a V4 API (for the Brief screen and live runs), e.g. http://127.0.0.1:5183
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [base, out, ...want] = process.argv.slice(2);
if (!out) { console.error('usage: node e2e/shoot-ui2.mjs <base-url> <out-dir> [brief|stage|explorer ...]'); process.exit(2); }
const sections = want.length ? want : ['brief', 'stage', 'explorer'];
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
const report = [];
const SIZES = [['desktop', 1440, 900], ['phone', 390, 844]];

async function page(name, w, h) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: name === 'phone' ? 2 : 1, hasTouch: name === 'phone' });
  const p = await ctx.newPage();
  const errors = [];
  p.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  p.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  p.on('response', (r) => { if (r.status() >= 400 && !r.url().includes('/briefs/validate')) errors.push(`HTTP ${r.status()} ${r.url()}`); });
  return { p, ctx, errors };
}
async function shot(p, errors, file, opts = {}) {
  await p.screenshot({ path: `${out}/${file}`, ...opts });
  report.push({ shot: file, hscroll: await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), errors: [...errors] });
}
const settle = (p, ms = 1200) => p.waitForTimeout(ms);

/** Starts the demo brief from the Brief screen and waits for the finished run. Returns its run id. */
async function runDemo(p) {
  await p.goto(`${base}/`, { waitUntil: 'networkidle' });
  await p.getByRole('button', { name: 'Start from the demo brief' }).click();
  await p.getByRole('button', { name: 'Design it' }).and(p.locator(':not([disabled])')).waitFor();
  await p.getByRole('button', { name: 'Design it' }).click();
  await p.waitForURL(/\?run=/);
  await p.waitForSelector('canvas', { timeout: 180000 });
  await p.waitForFunction(() => !document.body.innerText.includes('still going'), null, { timeout: 300000 });
  await settle(p, 1500);
  return new URL(p.url()).searchParams.get('run');
}

/** Proposes two layouts on a run through the API, from its best variant: one pair moved 1 mm apart (closer than the
 * 2.2 mm rule) and the same pair moved 3 mm into each other (an overlap). Returns their variant ids. */
async function proposeFailures(run) {
  const api = `${base}/api/v4/runs/${run}`;
  const j = async (u, init) => (await fetch(u, { headers: { 'Content-Type': 'application/json' }, ...init })).json();
  const best = (await j(`${api}/compare`)).rows[0].variant_id;
  const g = await j(`${api}/variants/${best}`);
  const pl = Object.fromEntries(g.variant.placements.map((p) => [p.part_id, p]));
  const qty = {};
  for (const p of g.parts) if (p.role !== 'frame') qty[p.catalog_id] = (qty[p.catalog_id] ?? 0) + 1;
  let pick = null;
  for (const a of Object.keys(pl)) for (const b of Object.keys(pl)) {
    if (a >= b) continue;
    for (let i = 0; i < 3; i += 1) {
      const A = pl[a]; const B = pl[b];
      const d = A.world_max_mm[i] <= B.world_min_mm[i] ? [B.world_min_mm[i] - A.world_max_mm[i], 1]
        : B.world_max_mm[i] <= A.world_min_mm[i] ? [A.world_min_mm[i] - B.world_max_mm[i], -1] : null;
      if (d && d[0] >= 2.5 && (!pick || d[0] < pick.gap)) pick = { b, axis: i, gap: d[0], sign: d[1] };
    }
  }
  const ids = [];
  for (const target of [1, -3]) {
    const poses = g.variant.placements.map((p) => ({ part_id: p.part_id, orient: p.orient, position_mm: [...p.position_mm] }));
    const m = poses.find((p) => p.part_id === pick.b);
    m.position_mm[pick.axis] -= pick.sign * (pick.gap - target);
    const out = await j(`${api}/proposals`, { method: 'POST', body: JSON.stringify({ parts: Object.entries(qty).map(([part_id, n]) => ({ part_id, qty: n })), poses }) });
    ids.push(out.variant_id);
  }
  return ids;
}

let runId = null;
for (const [name, w, h] of SIZES) {
  if (sections.includes('brief')) {
    const { p, ctx, errors } = await page(name, w, h);
    await p.goto(`${base}/`, { waitUntil: 'networkidle' });
    await settle(p);
    await shot(p, errors, `${name}-brief-empty.png`);
    await p.getByRole('button', { name: 'Start from the demo brief' }).click();
    await settle(p);
    await shot(p, errors, `${name}-brief-demo.png`);
    await shot(p, errors, `${name}-brief-demo-full.png`, { fullPage: true });
    await p.locator('#f-constraints-max_mass_kg').fill('0');
    await p.locator('#f-title').fill('');
    await settle(p);
    await p.locator('#f-constraints-max_mass_kg').evaluate((el) => el.scrollIntoView({ block: 'center' }));
    await shot(p, errors, `${name}-brief-errors.png`);
    await p.locator('#f-constraints-max_mass_kg').fill('3');
    await p.locator('#f-title').fill('3U imager built from small catalog modules');
    await p.getByText('Brief as JSON, to write, paste or check by hand').click();
    await settle(p, 400);
    await p.locator('#f-brief').evaluate((el) => el.scrollIntoView({ block: 'center' }));
    await shot(p, errors, `${name}-brief-json.png`);
    if (name === 'desktop') {
      await p.getByRole('button', { name: 'Design it' }).click();
      await p.waitForURL(/\?run=/);
      await settle(p, 150);
      await shot(p, errors, `${name}-run-following.png`);
      await p.waitForSelector('canvas', { timeout: 180000 });
      await p.waitForFunction(() => !document.body.innerText.includes('still going'), null, { timeout: 300000 });
      await settle(p, 1500);
      runId = new URL(p.url()).searchParams.get('run');
      await shot(p, errors, `${name}-run-from-brief.png`);
    }
    await ctx.close();
  }
  if (sections.includes('stage') || sections.includes('explorer')) {
    const { p, ctx, errors } = await page(name, w, h);
    if (!globalThis.closeVid) {   // also when the brief section already made the run: it still needs the two proposals
      if (!runId) runId = await runDemo(p);
      const [close, overlap] = await proposeFailures(runId);
      if (!close || !overlap) throw new Error(`propose_layout gave no variant ids (${close}, ${overlap})`);
      Object.assign(globalThis, { closeVid: close, overlapVid: overlap });
    }
    const { closeVid, overlapVid } = globalThis;
    const open = async (q) => { await p.goto(`${base}/?run=${runId}${q}`, { waitUntil: 'networkidle' }); await p.waitForSelector('canvas'); await settle(p, 1800); };
    if (sections.includes('stage')) {
      await open('');
      await shot(p, errors, `${name}-stage-certified.png`);
      // click the middle of the stage, where the packed parts are: the part opens in the drawer with its source
      const box = await p.locator('.stage-view').boundingBox();
      await p.mouse.click(box.x + box.width * 0.5, box.y + box.height * 0.5);
      await settle(p, 900);
      await shot(p, errors, `${name}-stage-click-part.png`);
      await p.keyboard.press('Escape');
      await p.getByRole('button', { name: 'Exploded' }).click();
      await settle(p, 1500);
      await shot(p, errors, `${name}-stage-exploded.png`);
      await p.getByRole('button', { name: 'CoM box' }).click();
      await p.getByRole('button', { name: /^Payload/ }).click();
      await settle(p, 800);
      await shot(p, errors, `${name}-stage-isolate-com-box.png`);
      await open(`&variant=${closeVid}`);
      await shot(p, errors, `${name}-stage-too-close.png`);
      await open(`&variant=${overlapVid}`);
      await shot(p, errors, `${name}-stage-overlap.png`);
      await open('');
      await p.getByRole('button', { name: 'Get the BOM' }).click();
      await settle(p, 900);
      await p.locator('#bom').evaluate((el) => el.scrollIntoView({ block: 'start' }));
      await settle(p, 400);
      await shot(p, errors, `${name}-stage-bom.png`);
    }
    globalThis.page = p; globalThis.errs = errors; globalThis.ctx = ctx;
    if (!sections.includes('explorer')) await ctx.close();
  }
  if (sections.includes('explorer')) {
    const p = globalThis.page; const errors = globalThis.errs;
    await p.goto(`${base}/?run=${runId}`, { waitUntil: 'networkidle' });
    await p.waitForSelector('canvas'); await settle(p, 1500);
    const btn = p.getByRole('button', { name: 'Chart' });
    if (await btn.count()) {
      await btn.click();
      await settle(p, 800);
      await shot(p, errors, `${name}-explorer-chart.png`);
      const dot = p.locator('.scatter .pt').nth(1);
      if (await dot.count()) { await dot.hover(); await settle(p, 400); await shot(p, errors, `${name}-explorer-tooltip.png`); await dot.click(); await settle(p, 1500); await shot(p, errors, `${name}-explorer-opened.png`); }
    }
    await globalThis.ctx.close();
  }
}
console.log(JSON.stringify({ runId, report }, null, 1));
await browser.close();
