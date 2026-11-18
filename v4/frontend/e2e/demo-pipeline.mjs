// The three pipeline demos (docs/agent/live/PIPELINE-DEMOS-BRIEF.md), recorded from one saved real run.
//
//   node e2e/demo-pipeline.mjs --capture <dir> --out <dir> --mode team|minute|agents
//                              [--port 8832] [--name <file stem>] [--fit <s>] [--shots] [--no-video]
//
// <capture> is what v4/e2e/pipeline_demo_run.sh saved (both parts: stream-*.jsonl, meta-*.json, timeline/<part>/).
// Nothing is mocked: the real V4 API starts on its own empty data folder (port 8832 by default, never 8769) and
// serves v4/frontend/dist-demo (npx vite build --outDir dist-demo), so a rebuild never changes another running app.
//   team    the finished run, toured stage by stage with one caption at a time (about 3 min)
//   minute  the run replayed fast: the prompt, the answer, the stages, the result (about 1 min)
//   agents  the run replayed with every stage agent's calls and words, verbatim, beside the live view
// Text from the run is verbatim; long values are cut and marked with an ellipsis, never reworded. Speed-ups are said
// on screen. Rendering is on the GPU (ANGLE on Metal); the script stops if WebGL falls back to software.
import { chromium } from '@playwright/test';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadCapture, STAGES } from './pipeline-capture.mjs';

const argv = process.argv.slice(2);
const opt = (k, d) => (argv.includes(`--${k}`) ? argv[argv.indexOf(`--${k}`) + 1] : d);
// absolute: the API runs in backend/, so a relative data folder would point somewhere else
const capture = opt('capture') && path.resolve(opt('capture'));
const out = opt('out') && path.resolve(opt('out'));
const mode = opt('mode', 'team');
if (!capture || !out || !['team', 'minute', 'agents'].includes(mode)) {
  console.error('usage: node e2e/demo-pipeline.mjs --capture <dir> --out <dir> --mode team|minute|agents'); process.exit(2);
}
const port = Number(opt('port', '8832'));
if (port === 8769) { console.error('port 8769 is the owner app; use 8831+'); process.exit(2); }
const name = opt('name', { team: 'T2S-demo-team', minute: 'T2S-demo-1min', agents: 'T2S-demo-agents' }[mode]);
const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '../../..');
const dist = path.join(repo, 'v4/frontend/dist-demo');
if (!fs.existsSync(path.join(dist, 'index.html'))) { console.error('build the demo copy first: npx vite build --outDir dist-demo'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const W = 1920, H = 1080;
const LEFT = mode === 'agents' ? 760 : mode === 'minute' ? 600 : 0;
const BAND = mode === 'team' ? 150 : 0;

// ------------------------------------------------------------------------------------------------ the saved run
const cap = loadCapture(capture);
const { events, timeline } = cap;
const promptEv = events.find((e) => e.kind === 'prompt');
const answers = events.filter((e) => e.kind === 'answer');
const realStart = promptEv ? promptEv.ms : cap.realStart;
const realEnd = cap.realEnd;
const runId = (() => {
  for (const e of timeline) { const m = /^runs\/(run-[^/]+)\//.exec(e.path); if (m) return m[1]; }
  return null;
})();
if (!runId) { console.error('no run in the capture'); process.exit(1); }
const mmss = (s) => { const m = Math.floor(s / 60); const r = Math.round(s - m * 60); return m ? `${m} min ${r} s` : `${r} s`; };
const realS = (realEnd - realStart) / 1000;

// replay time: pauses longer than GAP_S (the agent thinking, the person answering) are cut to GAP_S, the rest plays at
// one speed; both are said on screen
const GAP_S = Number(opt('gap', '4'));
const moments = [...new Set([realStart, ...events.map((e) => e.ms), ...timeline.map((e) => e.ms)])].filter((x) => x >= realStart).sort((a, b) => a - b);
const gaps = [];
for (let i = 1; i < moments.length; i += 1) {
  const g = (moments[i] - moments[i - 1]) / 1000;
  if (g > GAP_S) gaps.push({ from: moments[i - 1], to: moments[i], s: g });
}
const compressed = (ms) => {
  let c = (ms - realStart) / 1000;
  for (const g of gaps) {
    if (ms >= g.to) c -= g.s - GAP_S;
    else if (ms > g.from) c -= Math.max(0, (ms - g.from) / 1000 - GAP_S);
  }
  return c;
};
const playS = compressed(realEnd);
const fitS = Number(opt('fit', mode === 'agents' ? '400' : '38'));
const speed = Math.max(1, Math.ceil(playS / fitS));
const speedNote = `${speed > 1 ? `Sped up ${speed}x` : 'Real speed'}, with long pauses cut short. The real run took ${mmss(realS)}.`;

// ------------------------------------------------------------------------------------------------ terminal lines
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }
const cut = (s, n) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
const val = (v) => (typeof v === 'string' ? JSON.stringify(v) : v && typeof v === 'object' ? (Array.isArray(v) ? '[…]' : '{…}') : JSON.stringify(v));
const relPaths = (t) => t.replace(/\/(?:Users|home)\/[^"\s]*?\/(?=v4\/)/g, '').replace(/\/(?:Users|home)\/[^/"\s]+\//g, '~/');
const PICK = {
  list_catalog: ['count'], validate_brief: ['ok', 'packs_in'], start_run: ['run_id'], check_design: ['headline'],
  get_run: ['status', 'verdict'], compare_variants: ['verdict'], certify_layout: ['certified', 'checks_passed', 'checks_total'],
  get_pipeline: ['headline'], check_structure: ['status', 'phase'], attribute_constraints: ['status', 'largest'],
  export_package: ['status'], recommend_packers: ['reason'], generate_build_log: ['path'], get_outputs: [],
};
function resultLine(e) {
  let j = null;
  try { j = JSON.parse(relPaths(e.text)); } catch { /* plain text */ }
  if (!j || typeof j !== 'object') return cut(relPaths(e.text).replace(/\s+/g, ' '), 110);
  if (j.error) return cut(`error: ${j.error.message ?? j.error.code}`, 120);
  const keys = (PICK[e.op] ?? []).filter((k) => k in j);
  const parts = keys.map((k) => `${k}: ${cut(typeof j[k] === 'object' ? JSON.stringify(j[k]) : JSON.stringify(j[k]), 70)}`);
  return parts.length ? `{${parts.join(', ')}, …}` : '{…}';
}
const md = (line) => {
  const h = /^#{1,4}\s+(.*)$/.exec(line);
  const body = esc(h ? h[1] : line).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  return h ? `<b>${body}</b>` : body;
};
/** The agent's words, verbatim, shortened to their first lines (each at most maxChars) with one ellipsis. */
function shorten(text, maxLines, maxChars = 10000) {
  const lines = text.split('\n').filter((l) => l.trim()).map((l) => cut(l, maxChars));
  return lines.length <= maxLines ? lines : [...lines.slice(0, maxLines), '…'];
}
/** A stage agent's report as Claude Code hands it back: the harness's own preamble (how to read a subagent's words)
 * comes first; only the report after "The report follows:" is the agent's, and its lines are indented. */
function reportBody(text) {
  const k = text.indexOf('The report follows:');
  const body = k >= 0 ? text.slice(k + 'The report follows:'.length) : text;
  return body.split('\n').map((l) => l.replace(/^ {1,4}/, '')).join('\n').trim();
}
const stageName = (s) => STAGES[s]?.title ?? s;
const showCall = (e) => mode === 'agents' || ['start_run', 'check_structure', 'attribute_constraints', 'export_package'].includes(e.op);
const term = [];
for (const e of events) {
  if (e.ms < realStart) continue;
  if (e.kind === 'prompt') continue;      // typed at the start
  if (e.kind === 'answer') {
    term.push({ ms: e.ms, html: `<div class="t-prompt"><span class="gt">&gt; </span>${esc(e.text)}</div>`, answer: true }); continue;
  }
  if (e.kind === 'delegate') {
    const st = STAGES[e.to];
    term.push({ ms: e.ms, stage: e.to, html: `<div class="t-stage">Stage ${st?.n ?? '?'} of 6 · ${esc(stageName(e.to))} agent</div>` });
    continue;
  }
  if (e.kind === 'stage_end') {
    if (mode === 'agents') {
      const first = shorten(reportBody(e.text), 6);
      term.push({ ms: e.ms, html: `<div class="t-text">${first.map(md).join('\n')}</div>` });
    }
    continue;
  }
  if (e.kind === 'call' && e.op === 'ToolSearch') continue;     // Claude Code loading a tool: plumbing, not a step
  if (e.kind === 'call' && e.op === 'SendMessage' && showCall(e)) {
    term.push({ ms: e.ms, html: `<div class="t-call"><span class="dot">●</span> <b>SendMessage</b>(“${esc(cut(String(e.input?.summary ?? ''), 70))}”)</div>` });
    continue;
  }
  if (e.kind === 'call' && showCall(e)) {
    const args = Object.entries(e.input ?? {}).filter(([k]) => k !== 'reason').map(([k, v]) => `${k}: ${cut(val(v), 30)}`);
    const reason = e.input?.reason;
    term.push({ ms: e.ms, html: `<div class="t-call"><span class="dot">●</span> <b>${esc(e.op)}</b>(${esc(cut(args.join(', '), 60))})${reason ? `<div class="t-reason">“${esc(reason)}”</div>` : ''}</div>` });
    continue;
  }
  if (e.kind === 'result' && e.op === 'ToolSearch') continue;
  if (e.kind === 'result' && mode === 'agents') {
    term.push({ ms: e.ms, html: `<div class="t-res${e.error ? ' err' : ''}">⎿ ${esc(resultLine(e))}</div>` }); continue;
  }
  if (e.kind === 'text' && e.stage === 'lead') {
    term.push({ ms: e.ms, html: `<div class="t-text">${(mode === 'agents' ? shorten(e.text, 14) : shorten(e.text, 3, 170)).map(md).join('\n')}</div>` });
  }
}
// where a long pause was cut, say so; the pause before the answer is the person's
for (const g of gaps.filter((x) => x.s - GAP_S >= 8)) {
  const human = answers.some((a) => g.to >= a.ms - 1000 && g.from <= a.ms);
  term.push({ ms: g.from + 1, html: `<div class="t-gap">${human ? `The person answered ${mmss(g.s)} later` : `${mmss(g.s)} with no new calls, cut short here`}</div>` });
}
term.sort((a, b) => a.ms - b.ms);

// ------------------------------------------------------------------------------------------------ the API
const data = fs.mkdtempSync(path.join(out, '.replay-data-'));
const base = `http://127.0.0.1:${port}`;
const api = spawn(path.join(repo, 'backend/.venv/bin/python'), ['-m', 't2s_v4.api'], {
  cwd: path.join(repo, 'backend'),
  env: { ...process.env, PYTHONPATH: path.join(repo, 'v4/server'), T2S_V4_DATA: data, T2S_V4_PORT: String(port),
         T2S_V4_DIST: dist, T2S_V4_WORKERS: '1' },
  detached: true, stdio: ['ignore', 'ignore', fs.openSync(path.join(out, `${name}.api.log`), 'w')],
});
const stopApi = () => { try { process.kill(-api.pid, 'SIGKILL'); } catch { /* gone */ } };
process.on('exit', stopApi);
process.on('uncaughtException', (e) => { console.error(e); stopApi(); process.exit(1); });
process.on('unhandledRejection', (e) => { console.error(e); stopApi(); process.exit(1); });
for (let i = 0; ; i += 1) {
  try { const r = await fetch(`${base}/api/v4/activity?limit=1`); if (r.ok) break; } catch { /* starting */ }
  if (i > 120) { console.error('the API did not start'); stopApi(); process.exit(1); }
  await new Promise((res) => setTimeout(res, 500));
}
const writeEntry = (e) => {
  const dst = path.join(data, e.path);
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  const body = fs.readFileSync(path.join(e.blobDir, e.blob));
  if (e.op === 'append') fs.appendFileSync(dst, body);
  else { const t = path.join(path.dirname(dst), `.${path.basename(dst)}.replay.tmp`); fs.writeFileSync(t, body); fs.renameSync(t, dst); }
};

// ------------------------------------------------------------------------------------------------ the director page
const fontCss = (() => {
  const f = fs.readdirSync(path.join(dist, 'assets'));
  const arch = f.find((x) => /^archivo-latin-wght-normal.*\.woff2$/.test(x));
  const mono = f.filter((x) => /^ibm-plex-mono-latin-(500|600)-normal.*\.woff2$/.test(x));
  return [arch && `@font-face{font-family:'Archivo Variable';src:url(/assets/${arch}) format('woff2');font-weight:100 900}`,
    ...mono.map((m) => `@font-face{font-family:'IBM Plex Mono';src:url(/assets/${m}) format('woff2');font-weight:${m.includes('600') ? 600 : 500}}`)].filter(Boolean).join('\n');
})();
const mission = (promptEv?.text ?? '').replace(/^\/t2s-design\s+/, '');
const DIRECTOR = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Text-to-Spaceship demo</title><style>
${fontCss}
:root{--paper:#f7efe0;--raised:#fbf6ec;--ink:#18213d;--ink2:#5b5f6b;--rule:#c9bfae;--dark:#0d0c0b;--dtext:#f6f2ef;--d2:#a1a1a6;
--disp:'Archivo Variable','Archivo',ui-sans-serif,-apple-system,sans-serif;--mono:'IBM Plex Mono',ui-monospace,Menlo,monospace}
*{box-sizing:border-box}html,body{margin:0;width:${W}px;height:${H}px;overflow:hidden;background:var(--paper);color:var(--ink)}
#left{position:absolute;left:0;top:0;width:${LEFT}px;height:${H}px;padding:36px 24px 28px 36px;display:${LEFT ? 'flex' : 'none'};flex-direction:column;gap:18px}
#cap{flex:none;min-height:${mode === 'agents' ? 120 : 170}px;display:flex;flex-direction:column;justify-content:flex-end;gap:8px}
#cap h2{margin:0;font:600 ${mode === 'agents' ? 30 : 34}px/1.14 var(--disp);letter-spacing:-.02em;transition:opacity .45s ease-out}
#cap p{margin:0;font:500 13px/1.5 var(--mono);letter-spacing:.02em;color:var(--ink2);white-space:pre-line;transition:opacity .45s ease-out}
.fade{opacity:0}
#term{flex:1;min-height:0;background:var(--dark);color:var(--dtext);border-radius:6px;display:flex;flex-direction:column;overflow:hidden}
#term .bar{display:flex;align-items:center;gap:10px;padding:12px 18px;font:500 11px/1 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--d2);border-bottom:1px solid #26231f}
#term .bar i{width:8px;height:8px;background:var(--dtext);display:inline-block}
#term .bar span:last-child{margin-left:auto;text-transform:none;letter-spacing:.02em}
#tbody{flex:1;min-height:0;overflow:hidden;padding:16px 18px;font:500 ${mode === 'agents' ? 13 : 14}px/1.55 var(--mono);display:flex;flex-direction:column;justify-content:flex-end}
#tbody>div{margin-top:8px;white-space:pre-wrap;word-break:break-word;animation:in .35s ease-out}
@keyframes in{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.t-prompt{color:var(--dtext)}.t-prompt .gt{color:var(--d2)}
.t-prompt .caret{display:inline-block;width:8px;height:1.1em;background:var(--dtext);vertical-align:-3px;margin-left:2px;animation:blink 1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
.t-stage{margin-top:16px!important;padding:6px 10px;border-radius:3px;background:#24211d;color:var(--dtext);font-weight:600;letter-spacing:.04em}
.t-call{color:var(--dtext)}.t-call b{font-weight:600}.t-call .dot{color:#7fb08a}
.t-reason{color:#e9d9b4;padding-left:18px}
.t-res{color:var(--d2);padding-left:18px;margin-top:2px!important}.t-res.err{color:#e0a59a}
.t-text{color:#d9d4cd;padding-left:16px;border-left:2px solid #3a3631}.t-text b{color:var(--dtext);font-weight:600}
.t-gap{color:#8d8a86;font-size:12px;letter-spacing:.04em;text-align:center;padding:2px 0}
#app{position:absolute;left:${LEFT}px;top:0;width:${W - LEFT}px;height:${H - BAND}px;border:0;background:var(--paper)}
#band{position:absolute;left:0;bottom:0;width:${W}px;height:${BAND}px;display:${BAND ? 'flex' : 'none'};align-items:center;gap:28px;padding:0 56px;background:var(--dark);color:var(--dtext)}
#band .n{flex:none;font:600 13px/1 var(--mono);letter-spacing:.12em;color:var(--d2);text-transform:uppercase;width:150px}
#band h2{margin:0;font:500 30px/1.3 var(--disp);letter-spacing:-.01em;max-width:1500px;transition:opacity .45s ease-out}
.card{position:absolute;inset:0;background:var(--paper);display:flex;flex-direction:column;justify-content:center;padding:0 160px;gap:26px;transition:opacity .6s ease-out;z-index:5}
.card h1{margin:0;font:600 60px/1.1 var(--disp);letter-spacing:-.025em;max-width:1400px}
.card .sub{margin:0;font:500 16px/1.5 var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--ink2)}
.card .lead{margin:0;font:400 26px/1.45 var(--disp);color:var(--ink);max-width:1350px}
.card .code{font:500 22px/1.5 var(--mono);background:var(--dark);color:var(--dtext);padding:22px 28px;border-radius:6px;max-width:1500px}
.card .code .c{color:var(--d2)}
.card.off{opacity:0;pointer-events:none}
</style></head><body>
<div id="left">
  <div id="cap"><h2 id="capH"></h2><p id="capP"></p></div>
  <div id="term"><div class="bar"><i></i><span>Claude Code · /t2s-design</span><span>one agent per stage</span></div><div id="tbody"></div></div>
</div>
<iframe id="app" title="The Text-to-Spaceship live view"></iframe>
<div id="band"><span class="n" id="bandN"></span><h2 id="bandH"></h2></div>
<div id="hook" class="card"></div>
<div id="end" class="card off"></div>
<script>
window.demo = {
  cap(h, p) { const H = document.getElementById('capH'), P = document.getElementById('capP');
    if (H.textContent === h && P.textContent === (p || '')) return;
    H.classList.add('fade'); P.classList.add('fade');
    setTimeout(() => { H.textContent = h; P.textContent = p || ''; H.classList.remove('fade'); P.classList.remove('fade'); }, 300); },
  band(n, h) { const N = document.getElementById('bandN'), T = document.getElementById('bandH');
    T.classList.add('fade'); setTimeout(() => { N.textContent = n; T.textContent = h; T.classList.remove('fade'); }, 300); },
  add(html) { const b = document.getElementById('tbody'); b.insertAdjacentHTML('beforeend', html);
    while (b.scrollHeight > b.clientHeight + 4 && b.children.length > 1) b.removeChild(b.firstElementChild); },
  card(id, on, html) { const c = document.getElementById(id); if (html != null) c.innerHTML = html; c.classList.toggle('off', !on); },
};
</script></body></html>`;

// ------------------------------------------------------------------------------------------------ the browser
const cacheDir = path.join(os.homedir(), 'Library/Caches/ms-playwright');
const build = fs.existsSync(cacheDir) ? fs.readdirSync(cacheDir).filter((d) => /^chromium-\d+$/.test(d)).sort().pop() : null;
const exe = process.env.PW_CHROMIUM || (build ? path.join(cacheDir, build, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing') : undefined);
const browser = await chromium.launch({ executablePath: exe, args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-gpu-rasterization'] });
const noVideo = argv.includes('--no-video');
const shotsDir = argv.includes('--shots') ? path.join(out, `${name}-shots`) : null;
if (shotsDir) fs.mkdirSync(shotsDir, { recursive: true });
const tmp = fs.mkdtempSync(path.join(out, '.rec-'));
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1, colorScheme: 'light',
  ...(noVideo ? {} : { recordVideo: { dir: tmp, size: { width: W, height: H } } }) });
const page = await ctx.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
if (process.env.DEMO_DEBUG) {
  page.on('response', (r) => { if (r.url().includes('/api/')) console.error(`${r.status()} ${r.url().replace(base, '')}`); });
  page.on('requestfailed', (r) => console.error(`FAILED ${r.url().replace(base, '')} ${r.failure()?.errorText}`));
}
const tRec = Date.now();
const at = () => (Date.now() - tRec) / 1000;
const scenes = [];
const scene = async (label) => {
  scenes.push({ label, t: +at().toFixed(2) }); console.error(`${at().toFixed(1)} s  ${label}`);
  if (shotsDir) await page.screenshot({ path: path.join(shotsDir, `${String(scenes.length).padStart(2, '0')}-${label}.png`) }).catch(() => {});
};
const beat = (ms) => page.waitForTimeout(ms);
await page.route(`${base}/__demo`, (r) => r.fulfill({ status: 200, contentType: 'text/html; charset=utf-8', body: DIRECTOR }));
await page.goto(`${base}/__demo`, { waitUntil: 'load' });
await page.evaluate(() => document.fonts.ready);
const renderer = await page.evaluate(() => {
  const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl');
  if (!gl) return 'no webgl';
  const x = gl.getExtension('WEBGL_debug_renderer_info');
  return x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
});
console.error(`WebGL renderer: ${renderer}`);
if (/swiftshader|llvmpipe|software|no webgl/i.test(renderer)) { console.error('software WebGL; stopping'); await ctx.close(); await browser.close(); stopApi(); process.exit(1); }
const card = (id, on, html) => page.evaluate(([i, o, h]) => window.demo.card(i, o, h), [id, on, html ?? null]);
let app;
async function openApp(url, ready) {
  await page.evaluate((u) => { document.getElementById('app').src = u; }, url);
  app = await (await page.waitForSelector('#app')).contentFrame();
  try {
    await app.waitForSelector(ready, { timeout: 60000 });
  } catch (e) {
    console.error(`the app did not show ${ready}: ${app.url()}`);
    console.error((await app.locator('body').innerText().catch(() => '')).slice(0, 600));
    throw e;
  }
  await app.addStyleTag({ content: '.s-hint{visibility:hidden}' });   // the mouse hint says nothing in a video
}

// ------------------------------------------------------------------------------------------------ replay (minute, agents)
async function typePrompt(text) {
  await page.evaluate(() => window.demo.add('<div class="t-prompt" id="tp"><span class="gt">&gt; </span><span id="tpt"></span><span class="caret"></span></div>'));
  for (let i = 0; i < text.length; i += 2) {
    await page.evaluate((s) => { document.getElementById('tpt').textContent = s; }, text.slice(0, i + 2));
    await beat(26);
  }
  await page.evaluate(() => document.querySelector('#tp .caret')?.remove());
}
async function replay(cues) {
  let ti = 0, ei = 0, ci = 0, capAt = -1e9, lastShot = 0;
  const t0 = Date.now();
  const now = () => ((Date.now() - t0) / 1000) * speed;
  while (ti < timeline.length || ei < term.length) {
    const c = now();
    while (ti < timeline.length && compressed(timeline[ti].ms) <= c) writeEntry(timeline[ti++]);
    while (ei < term.length && compressed(term[ei].ms) <= c) { const e = term[ei++]; await page.evaluate((h) => window.demo.add(h), e.html); }
    if (ci < cues.length && compressed(cues[ci].ms) <= c && Date.now() - capAt > 3000) {
      const q = cues[ci++]; capAt = Date.now();
      await page.evaluate(([h, p]) => window.demo.cap(h, p), [q.h, q.p ?? speedNote]);
      await scene(q.label);
    }
    if (shotsDir && Date.now() - lastShot > 4000) { lastShot = Date.now(); await page.screenshot({ path: path.join(shotsDir, `replay-${String(Math.round(c)).padStart(4, '0')}.png`) }); }
    await beat(40);
  }
}
const firstDelegate = (who) => events.find((e) => e.kind === 'delegate' && e.to === who);
const STAGE_LINE = {
  minute: {
    't2s-requirements': 'An agent turns the mission into requirements, and asks before it assumes.',
    't2s-subsystems': 'The next picks real catalog parts and checks power, voltage and the radio link.',
    't2s-layout': 'The packer places every part in the frame, live.',
    't2s-verification': 'Then every check runs, from the fit to launch vibration.',
    't2s-build': 'Last, the build package: what to buy, and a package for Fusion.',
  },
};

// ------------------------------------------------------------------------------------------------ team: the tour
const TEAM = [
  ['The pipeline', 'Six stages, one agent each. Every stage hands a checked result to the next, so you can see which one fails.'],
  ['Requirements', 'The agent asks before it assumes. Anything it assumes is labelled ASSUMED, with what it changes.'],
  ['Subsystems', 'Every part is a real catalog part with its maker’s published values. Voltage, battery, solar and the radio link are checked before anything is packed.'],
  ['Layout', 'This is what the packer sees, one part at a time, with the centre of mass.'],
  ['Layout', 'Re-running the search with each rule relaxed shows what limits the layout.'],
  ['Verification', 'Every check names its method and its software. The fit is proved with open-source FCL and Manifold, and anyone can recheck the proof with plain Python.'],
  ['Verification', 'The whole satellite is solved with finite elements under NASA’s GEVS launch levels. A part next to a wall is held by screws; a bracket is designed in CalculiX and NGSolve only when one is needed.'],
  ['Build package', 'What to buy, with sources, and a package that opens in Fusion. Nothing has been run in Fusion yet.'],
  ['Still open', 'Radiation, the harness and battery cycle life are not checked yet. It is a conceptual design, not flight-qualified.'],
];
const band = (i) => page.evaluate(([n, h]) => window.demo.band(n, h), TEAM[i]);
async function openStage(key) {
  // a tile toggles its stage, so click only when that stage is not the one already open
  const tile = app.locator(`.pl-tile[data-stage="${key}"]`);
  if ((await tile.getAttribute('aria-pressed')) !== 'true' || !(await app.locator('.pl-detail').count())) await tile.click();
  await app.waitForSelector('.pl-detail', { timeout: 10000 });
  await beat(500);
}
/** Scroll the stage sheet (only the sheet, never the page) so this element sits near its top. */
const toTop = (el) => {
  const c = el.closest('.pl-detail');
  if (!c) return;
  c.scrollBy({ top: el.getBoundingClientRect().top - c.getBoundingClientRect().top - 12, behavior: 'smooth' });
};
async function openGroup(title) {
  const g = app.locator('details.pl-group', { has: app.locator('summary', { hasText: title }) }).first();
  if (!(await g.count())) return null;
  await g.evaluate((el, f) => { el.open = true; (new Function(`return ${f}`))()(el); }, toTop.toString());
  return g;
}
async function openItem(g, title) {
  if (!g) return;
  const it = g.locator('li.pl-item', { hasText: title }).locator('details').first();
  if (!(await it.count())) return;
  await it.evaluate((el, f) => { el.open = true; (new Function(`return ${f}`))()(el); }, toTop.toString());
}
async function scrollSheet(px) {
  await app.locator('.pl-detail').evaluate((el, d) => el.scrollBy({ top: d, behavior: 'smooth' }), px);
}

const snap = async (label) => { if (shotsDir) await page.screenshot({ path: path.join(shotsDir, `${String(scenes.length).padStart(2, '0')}-${label}-end.png`) }); };
if (mode === 'team') {
  for (const e of timeline) writeEntry(e);       // the finished run, as it was written
  await card('hook', true, `<h1>What the team asked for,<br>and what the pipeline does now.</h1><p class="lead">One real run, start to finish: “${esc(mission)}”</p><p class="sub">Text-to-Spaceship V4 · six stages · one agent per stage</p>`);
  await openApp(`/?run=${encodeURIComponent(runId)}&live`, '.pl-tile');   // &live: the live view, not the story
  await scene('hook'); await beat(6500);
  await card('hook', false);
  await band(0); await scene('row'); await beat(12000); await snap('row');
  await openStage('requirements'); await band(1); await scene('requirements'); await beat(4000);
  await openGroup('The mission, as the Builder reads it'); await beat(7000); await scrollSheet(260); await beat(6000); await snap('requirements');
  await openStage('subsystems'); await band(2); await scene('subsystems'); await beat(4500);
  await openGroup('Size against the frame'); await beat(5500);
  await openGroup('Parts working together'); await beat(7500); await snap('subsystems');
  // layout: the step-through, then what limits it
  await openStage('layout'); await band(3); await scene('layout'); await beat(2500);
  // the step-through opens from the sheet, or from under the model when the toolbar already offers it
  const pk = (await app.locator('.pl-detail .pk-open').count()) ? app.locator('.pl-detail .pk-open') : app.locator('.toolbar-wrap .pk-open');
  if (await pk.count()) {
    await pk.click();
    await app.waitForSelector('.pk-hud .pk-count', { timeout: 15000 });
    await beat(3500);
    for (let k = 1; k < 6; k += 1) { await app.locator('.pk-nav button[aria-label="Next part"]').click(); await beat(3300); if (k === 3) await snap('steps'); }
    await page.keyboard.press('Escape'); await beat(600);
  }
  await openStage('layout'); await band(4); await scene('limits'); await beat(2500);
  await openItem(await openGroup('What limits the layout'), ''); await beat(11000); await snap('limits');     // the first row is the largest effect
  await openStage('verification'); await band(5); await scene('fit'); await beat(3000);
  await openItem(await openGroup('Fit'), 'Gaps between parts'); await beat(6500); await scrollSheet(360); await beat(8000); await snap('fit');
  await band(6); await scene('structure'); await beat(1500);
  await openItem(await openGroup('Structure and vibration'), 'First natural frequency'); await beat(8000); await scrollSheet(360); await beat(9000); await snap('structure');
  await openStage('build'); await band(7); await scene('build'); await beat(3000);
  await openItem(await openGroup('How to assemble'), 'Autodesk Fusion'); await beat(11000); await snap('build');
  await openStage('verification'); await band(8); await scene('open'); await beat(2500);
  await openGroup('Radiation'); await beat(8500); await snap('open');
  await card('end', true, `<h1>Every stage says what it checked, how, and with what.</h1><p class="lead">The methods, software and licences of every check are listed in docs/VERIFIERS.md. Conceptual designs from published data, not flight-qualified.</p><p class="sub">Text-to-Spaceship · UC Berkeley × NASA capstone</p>`);
  await scene('end'); await beat(6500);
}

if (mode === 'minute') {
  await card('hook', true, '<h1>Describe a satellite.<br>A team of agents designs it, packs it and checks it.</h1><p class="sub">Text-to-Spaceship · UC Berkeley × NASA capstone</p>');
  await openApp('/', '.live[data-state="waiting"]');
  await scene('hook'); await beat(4000);
  await card('hook', false);
  await page.evaluate(() => window.demo.cap('You ask in plain words.', 'Claude Code with the Text-to-Spaceship MCP server'));
  await typePrompt(promptEv?.text ?? '');
  await beat(500);
  const cues = Object.entries(STAGE_LINE.minute).map(([who, h]) => ({ who, h, ms: firstDelegate(who)?.ms, label: who }))
    .filter((c) => c.ms != null).sort((a, b) => a.ms - b.ms);
  await replay(cues);
  await scene('replay-done'); await beat(1200);
  await page.evaluate(() => window.demo.cap('Every stage says where the design stands.', 'Pass, fail, no published data, or not checked yet'));
  await app.locator('.pl-tile[data-stage="verification"]').click().catch(() => {});
  await scene('stages'); await beat(8000);
  await card('end', true, '<h1>Try it with your own agent.</h1><p class="lead">Clone the repository, run its setup, then add the MCP server to Claude Code and run /t2s-design.</p><div class="code"><span class="c"># github.com/adrianapsay/text-to-spaceship</span><br>claude mcp add --scope user t2s-v4 -- bash "$PWD/v4/t2s4-mcp"</div><p class="sub">Conceptual designs from published data, not flight-qualified</p>');
  await scene('ask'); await beat(5000);
}

if (mode === 'agents') {
  await card('hook', true, `<h1>The agents’ conversation, stage by stage.</h1><p class="lead">One real run of /t2s-design. Each stage has its own agent with only its own tools. Their calls and words are shown as they happened; long text is cut with an ellipsis, never reworded.</p><p class="sub">${esc(speedNote)}</p>`);
  await openApp('/', '.live[data-state="waiting"]');
  await scene('hook'); await beat(7000);
  await card('hook', false);
  await page.evaluate(() => window.demo.cap('The person asks the lead agent.', 'Claude Code · /t2s-design'));
  await typePrompt(promptEv?.text ?? '');
  await beat(400);
  const cues = Object.keys(STAGE_LINE.minute).map((who) => ({ who, ms: firstDelegate(who)?.ms, label: who,
    h: `Stage ${STAGES[who].n} of 6 · ${STAGES[who].title}` })).filter((c) => c.ms != null).sort((a, b) => a.ms - b.ms);
  answers.forEach((a, i) => cues.push({ ms: a.ms, h: i === 0 ? 'The person answers the questions.' : 'The person chooses how to go on.',
    label: `answer-${i + 1}`, p: 'Word for word, in the same conversation' }));
  cues.sort((a, b) => a.ms - b.ms);
  await replay(cues);
  await scene('replay-done'); await beat(6000);
}

const video = page.video();
await ctx.close();
await browser.close();
stopApi();
const webm = noVideo ? null : path.join(out, `${name}.webm`);
if (video) fs.copyFileSync(await video.path(), webm);
fs.rmSync(tmp, { recursive: true, force: true });
fs.rmSync(data, { recursive: true, force: true });
const report = { mode, webm, scenes, speed, speed_note: speedNote, real_run_s: Math.round(realS), run_id: runId, renderer, errors: [...new Set(errors)].slice(0, 30) };
fs.writeFileSync(path.join(out, `${name}.json`), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
