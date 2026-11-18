// The one-minute demo video in the advisor's format (2026-11-12 check-in): the prompt, the CLI calls shown cleanly,
// the assembly packing step by step, then the finished certified layout with its numbers.
// Usage: node e2e/demo-minute.mjs <base-url> <out-dir> <run-id> [--name demo]
//   <base-url> is the V4 app (Vite dev with the API behind /api, or the API serving dist/). The run must exist there
//   and have recorded steps. Nothing is mocked: steps 4 and 5 replay what the packer recorded. The terminal overlay
//   shows the recorded output of two real commands, shortened (lines left out are marked with an ellipsis), from
//   docs/agent/evidence/phase3/story-merge/demo-runs/v4-demo-3u-small-modules.txt and `v4/t2s4 steps <run> v4-s1`.
//   PW_CHROMIUM may point at a Chromium binary.
// Writes <out-dir>/<name>.webm (1440 x 900) and <out-dir>/<name>-poster.png, and prints the length, the steps passed
// through and any console errors as JSON.
import { chromium } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const [base, out, run] = args;
if (!run) { console.error('usage: node e2e/demo-minute.mjs <base-url> <out-dir> <run-id> [--name demo]'); process.exit(2); }
const name = args.includes('--name') ? args[args.indexOf('--name') + 1] : 'demo';
fs.mkdirSync(out, { recursive: true });
const tmp = fs.mkdtempSync(path.join(out, '.rec-'));
const size = { width: 1440, height: 900 };
// GPU rendering (ANGLE on Metal), never software WebGL: SwiftShader plus a packing run froze the machine (2026-11-15).
const browser = await chromium.launch({
  executablePath: process.env.PW_CHROMIUM || undefined,
  channel: process.env.PW_CHROMIUM ? undefined : 'chromium',
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist'],
});
const ctx = await browser.newContext({ viewport: size, recordVideo: { dir: tmp, size }, reducedMotion: 'no-preference' });
const page = await ctx.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
const beat = (ms) => page.waitForTimeout(ms);
const t0 = Date.now();

// The recorded terminal session, shortened. '$ ' lines are typed; the rest appear line by line.
const TERM = [
  `$ v4/t2s4 run v4/fixtures/briefs/v4-demo-3u-small-modules.json`,
  `Run ${run} started (V1 and V4 packers, 3 seeds each). Conceptual design only, not flight-qualified.`,
  `  v1-s1 is not certified: 5 of 9 checks pass.`,
  `  v4-s1 packed by V4 seed 1: 5 parts placed.`,
  `  v4-s1 is certified: all 9 checks pass.`,
  `  …`,
  `  Run finished in 6.5 s with 3 of 6 variants certified; v4-s1 ranks first, tied on fill with 2 others.`,
  ``,
  `$ v4/t2s4 steps ${run} v4-s1`,
  `  First of 5. GomSpace NanoMind A3200 goes in from z -118.4 to -78.4 mm, fixed to the +y wall.`,
  `  Second of 5. Dragonfly Aerospace Gecko goes in from z -76.2 to 28.8 mm, fixed to the -x wall.`,
  `  …`,
  `  Improvement 19 of 19, after 1,492 evaluations. The search score drops by 0.00000033 to 0.329553 (lower is better).`,
];

// Overlay styles in the paper system: a caption pill where the stage's hint line sits, and an nTop-style dark band
// for the terminal over the stage.
await page.addInitScript(() => {
  const css = `
  .demo-cap{position:fixed;left:calc((100vw - 392px)/2);bottom:188px;transform:translateX(-50%);z-index:50;pointer-events:none;padding:7px 12px;border-radius:4px;background:#18213d;color:#f7efe0;font:500 13px/1.2 'IBM Plex Mono',ui-monospace,Menlo,monospace;letter-spacing:.04em;white-space:nowrap;transition:opacity .3s ease-out}
  .story .s-hint{visibility:hidden}
  .demo-term{position:fixed;left:24px;top:96px;width:calc(100vw - 392px - 48px);height:calc(100vh - 96px - 160px);z-index:40;box-sizing:border-box;padding:28px 32px;background:#0d0c0b;color:#f6f2ef;border-radius:4px;font:400 14px/1.75 'IBM Plex Mono',ui-monospace,Menlo,monospace;overflow:hidden;opacity:0;transition:opacity .35s ease-out}
  .demo-term.on{opacity:1}
  .demo-term .h{display:flex;align-items:center;gap:8px;margin-bottom:18px;font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:#a1a1a6}
  .demo-term .h i{display:inline-block;width:8px;height:8px;background:#f6f2ef}
  .demo-term .l{white-space:pre-wrap;min-height:1.75em}
  .demo-term .c{color:#f6f2ef}.demo-term .o{color:#c9c4bd}.demo-term .d{color:#a1a1a6}`;
  const add = () => { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); };
  if (document.head) add(); else document.addEventListener('DOMContentLoaded', add);
});
const caption = (text) => page.evaluate((t) => {
  let el = document.querySelector('.demo-cap');
  if (!el) { el = document.createElement('div'); el.className = 'demo-cap'; el.setAttribute('aria-hidden', 'true'); document.body.appendChild(el); }
  el.textContent = t;
}, text);

// 1. The prompt: the brief in its author's words, on step 1.
await page.goto(`${base}/?run=${encodeURIComponent(run)}&step=1`, { waitUntil: 'networkidle' });
await page.waitForSelector('.stage3d canvas', { timeout: 60000 });
await caption('The prompt, a mission brief in plain words');
await beat(5500);

// 2. The same run from the terminal: the recorded output of two real commands, typed out cleanly.
await caption('The same run from the CLI, recorded output');
await page.evaluate(() => {
  const el = document.createElement('div'); el.className = 'demo-term'; el.setAttribute('aria-hidden', 'true');
  el.innerHTML = '<p class="h"><i></i>Terminal, recorded output, shortened</p>';
  document.body.appendChild(el); requestAnimationFrame(() => el.classList.add('on'));
});
await beat(400);
for (const line of TERM) {
  const cmd = line.startsWith('$ ');
  await page.evaluate(({ l, c }) => {
    const p = document.createElement('p'); p.className = `l ${c ? 'c' : l.trim() === '…' ? 'd' : 'o'}`; p.textContent = c ? '' : l;
    document.querySelector('.demo-term').appendChild(p);
  }, { l: line, c: cmd });
  if (cmd) {
    for (let i = 1; i <= line.length; i += 3) {
      await page.evaluate((t) => { const ps = document.querySelectorAll('.demo-term .l'); ps[ps.length - 1].textContent = t; }, line.slice(0, i));
      await beat(22);
    }
    await page.evaluate((t) => { const ps = document.querySelectorAll('.demo-term .l'); ps[ps.length - 1].textContent = t; }, line);
    await beat(500);
  } else {
    await beat(line ? 380 : 200);
  }
}
await beat(1800);
await page.evaluate(() => { const el = document.querySelector('.demo-term'); el.classList.remove('on'); setTimeout(() => el.remove(), 400); });
await beat(500);

// 3. The assembly, step by step: the story plays from the design space to the result. The search runs at 2x.
const CAPS = {
  space: 'The room the parts may use, and what they must avoid',
  parts: 'The parts, each with its mass and why it is here',
  placing: 'The parts go in one at a time, in the recorded order',
  search: 'The search, each better layout it recorded',
  variants: 'Six variants, compared on one evaluation clock',
  checks: 'Every check, measured on the model',
  result: 'Certified, all 9 checks pass. 1.202 kg, 24.6 % fill',
};
await page.keyboard.press('ArrowRight');
await page.getByRole('button', { name: 'Play', exact: true }).click();
const seen = [];
let last = '';
const deadline = Date.now() + 90000;
for (;;) {
  const st = await page.evaluate(() => ({ step: document.querySelector('.story')?.getAttribute('data-step'), label: document.querySelector('.tb-label')?.textContent, playing: document.querySelector('.tb-play')?.getAttribute('aria-pressed') }));
  const key = `${st.step}: ${st.label}`;
  if (seen[seen.length - 1] !== key) seen.push(key);
  if (st.step !== last) {
    if (CAPS[st.step]) await caption(CAPS[st.step]);
    // speed cycles 0.5, 1, 2: one press from 1 gives 2 for the search, two presses from 2 give 1 again
    if (st.step === 'search') await page.locator('.tb-speed').click();
    if (last === 'search') { await page.locator('.tb-speed').click(); await page.locator('.tb-speed').click(); }
    last = st.step;
  }
  if (st.step === 'result' && st.playing === 'false') break;
  if (Date.now() > deadline) { errors.push('playback did not reach the result in 90 s'); break; }
  await beat(120);
}

// 4. The finished product: hold on the certified result, then show the same data from the CLI.
await beat(2500);
await page.screenshot({ path: path.join(out, `${name}-poster.png`) });
await page.locator('details.cli summary').click();
await caption('The bill of materials and the run record, from the same CLI');
await beat(4000);

const video = await page.video().path();
await ctx.close();
const dest = path.join(out, `${name}.webm`);
fs.renameSync(video, dest);
fs.rmSync(tmp, { recursive: true, force: true });

// Its length, read by the browser from the file itself.
const b2 = await (await browser.newContext()).newPage();
await b2.setContent('<video></video>');
const seconds = await b2.evaluate(async (src) => {
  const v = document.querySelector('video'); v.src = src;
  await new Promise((r) => { v.onloadedmetadata = r; v.onerror = r; });
  if (!Number.isFinite(v.duration)) { v.currentTime = 1e6; await new Promise((r) => { v.ontimeupdate = r; setTimeout(r, 3000); }); }
  return v.duration;
}, `data:video/webm;base64,${fs.readFileSync(dest).toString('base64')}`);
await browser.close();
console.log(JSON.stringify({ video: path.basename(dest), seconds: Number.isFinite(seconds) ? +seconds.toFixed(1) : null, wall_seconds: +((Date.now() - t0) / 1000).toFixed(1), bytes: fs.statSync(dest).size, run, steps: seen, errors }, null, 1));
