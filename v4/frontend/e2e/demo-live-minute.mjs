// The one-minute demo (docs/agent/live/DEMO-MINUTE-BRIEF.md), recorded from a saved real run.
//
//   node e2e/demo-live-minute.mjs --capture <dir> --out <dir> [--port 8831] [--speed auto|<n>] [--fit 24]
//                                 [--name T2S-demo-1min] [--vid <variant>] [--steps 4] [--env <tools/env.sh>]
//
// <capture> is what v4/e2e/demo_minute_run.sh saved: timeline/ (the data folder's changes over time, from
// capture_timeline.py), session.jsonl (the agent's conversation) and meta.json. Nothing is mocked: this script starts
// the real V4 API on its own empty data folder (T2S_V4_DATA under <out>, port 8831 by default, never 8769) and writes
// the recorded changes back into that folder at their recorded times, sped up by one factor (said on screen once). The
// browser shows the real live view (v4/frontend/dist, so run `npm run build` first) following that folder, exactly as
// it followed the real run. The terminal beside it shows the recorded prompt, the agent's calls with their reasons and
// its words, verbatim; long values are cut and marked with an ellipsis, never reworded.
// Rendering is on the GPU (ANGLE on Metal); the script stops if WebGL falls back to software (SwiftShader).
// Writes <out>/<name>.webm (1920 x 1080), <out>/<name>-poster.png and <out>/<name>.json (scene times, the speed-up,
// the run's real length, console errors). ffmpeg then makes the mp4 (see v4/README.md, "The one-minute demo").
import { chromium } from '@playwright/test';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// ------------------------------------------------------------------------------------------------ arguments
const argv = process.argv.slice(2);
const opt = (k, d) => (argv.includes(`--${k}`) ? argv[argv.indexOf(`--${k}`) + 1] : d);
const capture = opt('capture');
const out = opt('out');
if (!capture || !out) { console.error('usage: node e2e/demo-live-minute.mjs --capture <dir> --out <dir> [--port 8831] [--speed auto|n]'); process.exit(2); }
const port = Number(opt('port', '8831'));
if (port === 8769) { console.error('port 8769 is the owner app; use 8831+'); process.exit(2); }
const name = opt('name', 'T2S-demo-1min');
const fitS = Number(opt('fit', '24'));
const nSteps = Number(opt('steps', '4'));
const stepMs = Number(opt('beat', '2600'));   // how long each part of the step-through holds
const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '../../..');
const envSh = opt('env', process.env.T2S_TOOLS ? path.join(process.env.T2S_TOOLS, 'env.sh') : path.join(repo, 'tools/env.sh'));
fs.mkdirSync(out, { recursive: true });
const W = 1920, H = 1080, LEFT = 600;

// ------------------------------------------------------------------------------------------------ the saved run
const readJsonl = (f) => fs.readFileSync(f, 'utf8').split('\n').filter(Boolean).map((l) => JSON.parse(l));
const timeline = readJsonl(path.join(capture, 'timeline/timeline.jsonl')).map((e) => ({ ...e, ms: Date.parse(e.wall) }));
const session = readJsonl(path.join(capture, 'session.jsonl'));
const meta = JSON.parse(fs.readFileSync(path.join(capture, 'meta.json'), 'utf8'));

/** The terminal's events from the conversation, in order, each at its recorded wall time. */
const TOOL = /^mcp__t2s-v4__/;
const events = [];
const resultOf = new Map();
for (const r of session) {
  const ms = Date.parse(r.timestamp);
  const c = r.message.content;
  if (r.type === 'user' && typeof c === 'string') { events.push({ ms, kind: 'prompt', text: c }); continue; }
  if (!Array.isArray(c)) continue;
  for (const b of c) {
    if (b.type === 'text' && r.type === 'assistant' && b.text.trim()) events.push({ ms, kind: 'text', text: b.text.trim() });
    else if (b.type === 'tool_use') events.push({ ms, kind: 'call', id: b.id, op: b.name.replace(TOOL, ''), input: b.input });
    else if (b.type === 'tool_result') resultOf.set(b.tool_use_id, { ms, error: !!b.is_error, text: Array.isArray(b.content) ? b.content.map((x) => x.text ?? '').join('') : String(b.content ?? '') });
  }
}
for (const [id, res] of resultOf) events.push({ ms: res.ms, kind: 'result', id, ...res, op: events.find((e) => e.id === id)?.op });
events.sort((a, b) => a.ms - b.ms);
const promptEv = events.find((e) => e.kind === 'prompt');
const realStart = promptEv ? promptEv.ms : Date.parse(meta.started);
const realEnd = Math.max(...events.map((e) => e.ms), ...timeline.map((e) => e.ms));
const realS = (realEnd - realStart) / 1000;
const mmss = (s) => { const m = Math.floor(s / 60); const r = Math.round(s - m * 60); return m ? `${m} min ${r} s` : `${r} s`; };

/** Replay time. Stretches with no call and no change in the data folder (mostly the agent thinking) longer than
 * GAP_S are cut to GAP_S, and the terminal says how long they really were; the rest plays at one speed. Both are
 * said on screen. compressed(ms) maps a recorded wall time to seconds of replay before the speed-up. */
const GAP_S = Number(opt('gap', '5'));
const moments = [...new Set([realStart, ...events.map((e) => e.ms), ...timeline.map((e) => e.ms)])].sort((a, b) => a - b);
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
const speedArg = opt('speed', 'auto');
const speed = speedArg === 'auto' ? Math.max(1, Math.ceil(playS / fitS)) : Number(speedArg);
const cuts = gaps.filter((g) => g.s - GAP_S >= 8);
const speedNote = `Sped up ${speed}x${cuts.length ? ', with long pauses cut short' : ''}.\nThe real run took ${mmss(realS)}.`;

// ------------------------------------------------------------------------------------------------ terminal lines
const cut = (s, n) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
const val = (v) => (typeof v === 'string' ? JSON.stringify(v) : v && typeof v === 'object' ? (Array.isArray(v) ? `[…]` : '{…}') : JSON.stringify(v));
/** A call as Claude Code shows it: the tool, then its arguments; the brief and long values are cut with an ellipsis,
 * the reason is kept whole (it is the agent's own sentence). */
function callLines(e) {
  const args = Object.entries(e.input ?? {}).filter(([k]) => k !== 'reason').map(([k, v]) => `${k}: ${cut(val(v), 44)}`);
  const head = `t2s-v4 · ${e.op}(${args.join(', ')})`;
  return { head, reason: e.input?.reason ?? null };
}
/** A result, as a few of its own fields, verbatim, with an ellipsis for what is left out. */
const PICK = {
  list_catalog: ['count', 'returned'], validate_brief: ['ok', 'errors', 'packs_in'], start_run: ['run_id'],
  // fields that name a layout by its internal id (variant_id, best_variant_id, packer, seed) are left out
  get_run: ['status', 'verdict'], compare_variants: ['verdict'],
  certify_layout: ['certified', 'checks_passed', 'checks_total'], get_variant: [], get_steps: [],
  get_outputs: ['kind'], explain_check: ['check'], generate_variants: [], generate_build_log: ['path'],
};
/** Paths in results are shown from the repository folder, never the home folder they were written under. */
const relPaths = (t) => t.replace(/\/(?:Users|home)\/[^"\s]*?\/(?=v4\/)/g, '').replace(/\/(?:Users|home)\/[^/"\s]+\//g, '~/');
function resultLine(e) {
  let j = null;
  try { j = JSON.parse(relPaths(e.text)); } catch { /* plain text */ }
  if (!j || typeof j !== 'object') return cut(relPaths(e.text).replace(/\s+/g, ' '), 90);
  if (j.error) return cut(`error: ${j.error.message ?? j.error.code}`, 110);
  const keys = (PICK[e.op] ?? []).filter((k) => k in j);
  if (e.op === 'validate_brief' && Array.isArray(j.errors) && j.errors.length) return cut(`ok: false, errors: ${j.errors.map((x) => `${x.path}: ${x.message}`).join('; ')}`, 110);
  const parts = keys.map((k) => `${k}: ${cut(typeof j[k] === 'object' ? JSON.stringify(j[k]) : JSON.stringify(j[k]), 48)}`);
  return parts.length ? `{${parts.join(', ')}, …}` : '{…}';
}
/** The agent's words, verbatim. A long message keeps its first line, the lines matching --keep (default: this run's
 * packing order with its first three steps, the reason it gives and its first option), and the last question it asks;
 * each stretch left out is one ellipsis line. Markdown is drawn as Claude Code draws it (bold, headings). */
const keepArgs = argv.flatMap((a, i) => (a === '--keep' ? [argv[i + 1]] : []));
const KEEP = (keepArgs.length ? keepArgs : ['Here is the order', '^Real 3U buses', 'Move to 6U']).map((r) => new RegExp(r));
const MAX_TEXT = 520;
function shorten(text) {
  const lines = text.split('\n');
  if (text.length <= MAX_TEXT) return lines;
  const keep = new Set([0]);
  let lastQ = -1;
  lines.forEach((l, i) => {
    const t = l.trim();
    if (/\?$/.test(t)) lastQ = i;
    if (!KEEP.some((r) => r.test(t))) return;
    keep.add(i);
    if (/Here is the order/.test(t)) for (let j = i + 1; j <= i + 3 && j < lines.length; j += 1) keep.add(j);
  });
  if (lastQ >= 0) keep.add(lastQ);
  const out = [];
  let skipped = false;
  lines.forEach((l, i) => {
    if (keep.has(i)) { if (skipped) out.push('…'); skipped = false; out.push(l); } else if (l.trim()) skipped = true;
  });
  if (skipped) out.push('…');
  return out;
}
const md = (line) => {
  const h = /^#{1,4}\s+(.*)$/.exec(line);
  const body = esc(h ? h[1] : line).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  return h ? `<b>${body}</b>` : body;
};
const termEvents = events.filter((e) => e.kind !== 'prompt').map((e) => {
  if (e.kind === 'text') return { ms: e.ms, html: `<div class="t-text">${shorten(e.text).map(md).join('\n')}</div>` };
  if (e.kind === 'call') {
    const { head, reason } = callLines(e);
    return { ms: e.ms, html: `<div class="t-call"><span class="dot">●</span> <b>${esc(head)}</b>${reason ? `<div class="t-reason">reason: “${esc(reason)}”</div>` : ''}</div>` };
  }
  return { ms: e.ms, html: `<div class="t-res${e.error ? ' err' : ''}">⎿ ${esc(resultLine(e))}</div>` };
});
function esc(s) { return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])); }

// ------------------------------------------------------------------------------------------------ the API
const data = fs.mkdtempSync(path.join(out, '.replay-data-'));
const base = `http://127.0.0.1:${port}`;
const api = spawn('bash', ['-c', `. "${envSh}" >/dev/null; cd "${repo}/backend" && export PYTHONPATH="${repo}/v4/server:${repo}:${repo}/backend/src" && unset VIRTUAL_ENV && exec uv run --quiet --frozen python -m t2s_v4.api`], {
  env: { ...process.env, T2S_V4_DATA: data, T2S_V4_PORT: String(port), T2S_V4_WORKERS: '1' }, detached: true, stdio: ['ignore', 'ignore', fs.openSync(path.join(out, 'api.log'), 'w')],
});
const stopApi = () => { try { process.kill(-api.pid, 'SIGKILL'); } catch { /* gone */ } };
process.on('exit', stopApi);
process.on('uncaughtException', (e) => { console.error(e); stopApi(); process.exit(1); });
process.on('unhandledRejection', (e) => { console.error(e); stopApi(); process.exit(1); });
for (let i = 0; ; i += 1) {
  try { const r = await fetch(`${base}/api/v4/activity?limit=1`); if (r.ok) break; } catch { /* starting */ }
  if (i > 120) { console.error('the API did not start; see api.log'); stopApi(); process.exit(1); }
  await new Promise((res) => setTimeout(res, 500));
}

// ------------------------------------------------------------------------------------------------ the director page
const fontCss = (() => {
  const dist = path.join(repo, 'v4/frontend/dist/assets');
  const f = fs.readdirSync(dist);
  const arch = f.find((x) => /^archivo-latin-wght-normal.*\.woff2$/.test(x));
  const mono = f.filter((x) => /^ibm-plex-mono-latin-(500|600)-normal.*\.woff2$/.test(x));
  return [arch && `@font-face{font-family:'Archivo Variable';src:url(/assets/${arch}) format('woff2');font-weight:100 900}`,
    ...mono.map((m) => `@font-face{font-family:'IBM Plex Mono';src:url(/assets/${m}) format('woff2');font-weight:${m.includes('600') ? 600 : 500}}`)].filter(Boolean).join('\n');
})();
const promptText = promptEv?.text ?? meta.prompt;
const DIRECTOR = `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Text-to-Spaceship demo</title><style>
${fontCss}
:root{--paper:#f7efe0;--raised:#fbf6ec;--ink:#18213d;--ink2:#5b5f6b;--rule:#c9bfae;--dark:#0d0c0b;--dtext:#f6f2ef;--d2:#a1a1a6;--accent:#3d55c4;
--disp:'Archivo Variable','Archivo',ui-sans-serif,-apple-system,sans-serif;--mono:'IBM Plex Mono',ui-monospace,Menlo,monospace}
*{box-sizing:border-box}html,body{margin:0;width:${W}px;height:${H}px;overflow:hidden;background:var(--paper);color:var(--ink)}
#left{position:absolute;left:0;top:0;width:${LEFT}px;height:${H}px;padding:40px 28px 32px 40px;display:flex;flex-direction:column;gap:22px}
#cap{height:178px;flex:none;overflow:hidden;display:flex;flex-direction:column;justify-content:flex-end;gap:10px}
#cap h2{margin:0;font:600 34px/1.14 var(--disp);letter-spacing:-.02em;transition:opacity .45s ease-out}
#cap p{margin:0;font:500 13px/1.5 var(--mono);letter-spacing:.02em;color:var(--ink2);min-height:20px;white-space:pre-line;transition:opacity .45s ease-out}
.fade{opacity:0}
#term{flex:1;min-height:0;background:var(--dark);color:var(--dtext);border-radius:6px;display:flex;flex-direction:column;overflow:hidden}
#term .bar{display:flex;align-items:center;gap:10px;padding:12px 18px;font:500 11px/1 var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--d2);border-bottom:1px solid #26231f}
#term .bar i{width:8px;height:8px;background:var(--dtext);display:inline-block}
#term .bar span:last-child{margin-left:auto;text-transform:none;letter-spacing:.02em}
#tbody{flex:1;min-height:0;overflow:hidden;padding:18px 20px;font:500 14px/1.6 var(--mono);display:flex;flex-direction:column;justify-content:flex-end}
#tbody>div{margin-top:10px;white-space:pre-wrap;word-break:break-word;animation:in .35s ease-out}
@keyframes in{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}
.t-prompt{color:var(--dtext)}.t-prompt .gt{color:var(--d2)}
.t-prompt .caret{display:inline-block;width:8px;height:1.1em;background:var(--dtext);vertical-align:-3px;margin-left:2px;animation:blink 1s steps(1) infinite}
@keyframes blink{50%{opacity:0}}
.t-call{color:var(--dtext)}.t-call b{font-weight:600}.t-call .dot{color:#7fb08a}
.t-reason{color:#e9d9b4;padding-left:18px}
.t-res{color:var(--d2);padding-left:18px;margin-top:2px!important}.t-res.err{color:#e0a59a}
.t-text{color:#d9d4cd;padding-left:18px;border-left:2px solid #3a3631}.t-text b{color:var(--dtext);font-weight:600}
.t-gap{color:#7d7a76;font-size:12px;letter-spacing:.04em;text-align:center;padding:2px 0}
#app{position:absolute;left:${LEFT}px;top:0;width:${W - LEFT}px;height:${H}px;border:0;background:var(--paper)}
.card{position:absolute;inset:0;background:var(--paper);display:flex;flex-direction:column;justify-content:center;padding:0 160px;gap:26px;transition:opacity .6s ease-out;z-index:5}
.card h1{margin:0;font:600 64px/1.08 var(--disp);letter-spacing:-.025em;max-width:1300px}
.card .sub{margin:0;font:500 16px/1.5 var(--mono);letter-spacing:.08em;text-transform:uppercase;color:var(--ink2)}
.card .code{font:500 22px/1.5 var(--mono);background:var(--dark);color:var(--dtext);padding:22px 28px;border-radius:6px;max-width:1500px}
.card .code .c{color:var(--d2)}
.card .lead{margin:0;font:400 26px/1.4 var(--disp);color:var(--ink);max-width:1300px}
.card.off{opacity:0;pointer-events:none}
</style></head><body>
<div id="left">
  <div id="cap"><h2 id="capH"></h2><p id="capP"></p></div>
  <div id="term"><div class="bar"><i></i><span>Claude Code</span><span>t2s-v4 MCP server</span></div><div id="tbody"></div></div>
</div>
<iframe id="app" title="The Text-to-Spaceship live view"></iframe>
<div id="hook" class="card"><h1>Describe a satellite.<br>Watch an agent design it and pack its parts.</h1><p class="sub">Text-to-Spaceship · UC Berkeley × NASA capstone</p></div>
<div id="ask" class="card off"><h1>Try it with your own agent.</h1>
<p class="lead">Clone the repository, run its setup, then add the MCP server to Claude Code and ask in plain words.</p>
<div class="code"><span class="c"># github.com/adrianapsay/text-to-spaceship</span><br>claude mcp add --scope user t2s-v4 -- bash "$PWD/v4/t2s4-mcp"</div>
<p class="sub">Conceptual designs from published data, not flight-qualified</p></div>
<script>
window.demo = {
  cap(h, p) { const H = document.getElementById('capH'), P = document.getElementById('capP');
    if (H.textContent === h && P.textContent === (p || '')) return;
    H.classList.add('fade'); P.classList.add('fade');
    setTimeout(() => { H.textContent = h; P.textContent = p || ''; H.classList.remove('fade'); P.classList.remove('fade'); }, 300); },
  sub(p) { const P = document.getElementById('capP'); P.textContent = p; },
  add(html) { const b = document.getElementById('tbody'); b.insertAdjacentHTML('beforeend', html);
    while (b.scrollHeight > b.clientHeight + 4 && b.children.length > 1) b.removeChild(b.firstElementChild); },
  card(id, on) { document.getElementById(id).classList.toggle('off', !on); },
};
</script></body></html>`;

// ------------------------------------------------------------------------------------------------ the browser
const tmp = fs.mkdtempSync(path.join(out, '.rec-'));
const browser = await chromium.launch({
  channel: 'chromium',
  args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-gpu-rasterization'],
});
const noVideo = argv.includes('--no-video');
const shotsDir = argv.includes('--shots') ? path.join(out, 'shots') : null;
if (shotsDir) fs.mkdirSync(shotsDir, { recursive: true });
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1, colorScheme: 'light', reducedMotion: 'no-preference', ...(noVideo ? {} : { recordVideo: { dir: tmp, size: { width: W, height: H } } }) });
const page = await ctx.newPage();
const errors = [];
const watch = (p, where) => {
  p.on('pageerror', (e) => errors.push(`${where}: ${e.message}`));
  p.on('console', (m) => { if (m.type() === 'error') errors.push(`${where}: ${m.text()}`); });
};
watch(page, 'page');
const tRec = Date.now();
const at = () => (Date.now() - tRec) / 1000;
const scenes = [];
const scene = (label) => {
  scenes.push({ label, t: +at().toFixed(2) }); console.error(`${at().toFixed(1)} s  ${label}`);
  if (shotsDir) page.screenshot({ path: path.join(shotsDir, `${String(scenes.length).padStart(2, '0')}-${label}.png`) }).catch(() => {});
};
const beat = (ms) => page.waitForTimeout(ms);
await page.route(`${base}/__demo`, (r) => r.fulfill({ status: 200, contentType: 'text/html; charset=utf-8', body: DIRECTOR }));
await page.goto(`${base}/__demo`, { waitUntil: 'load' });
await page.evaluate(() => document.fonts.ready);
// GPU check: the renderer must not be software.
const renderer = await page.evaluate(() => {
  const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl');
  if (!gl) return 'no webgl';
  const x = gl.getExtension('WEBGL_debug_renderer_info');
  return x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
});
console.error(`WebGL renderer: ${renderer}`);
if (/swiftshader|llvmpipe|software|no webgl/i.test(renderer)) { console.error('software WebGL; stopping'); await ctx.close(); await browser.close(); stopApi(); process.exit(1); }
await page.evaluate(() => { document.getElementById('app').src = '/'; });
const app = await (await page.waitForSelector('#app')).contentFrame();
await app.waitForSelector('.live[data-state="waiting"]', { timeout: 60000 });
// the hint for mouse users ("Drag to turn ...") says nothing in a video and covers the legend at this width
await app.addStyleTag({ content: '.s-hint{visibility:hidden}' });
const hookAt = at();
scene('hook');

// ------------------------------------------------------------------------------------------------ 1. the hook
await beat(4200);
await page.evaluate(() => window.demo.card('hook', false));
await page.evaluate(() => window.demo.cap('You ask your own agent, in plain words.', 'Claude Code with the Text-to-Spaceship MCP server'));
scene('prompt');
await beat(700);

// ------------------------------------------------------------------------------------------------ 2. the prompt, typed
await page.evaluate(() => window.demo.add('<div class="t-prompt" id="tp"><span class="gt">&gt; </span><span id="tpt"></span><span class="caret"></span></div>'));
for (let i = 0; i < promptText.length; i += 2) {
  await page.evaluate((s) => { document.getElementById('tpt').textContent = s; }, promptText.slice(0, i + 2));
  await beat(28);
}
await page.evaluate(() => document.querySelector('#tp .caret')?.remove());
await beat(500);

// ------------------------------------------------------------------------------------------------ 3. the run, replayed
fs.mkdirSync(data, { recursive: true });
const writeEntry = (e) => {
  const dst = path.join(data, e.path);
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  const body = fs.readFileSync(path.join(capture, 'timeline', e.blob));
  if (e.op === 'append') fs.appendFileSync(dst, body);
  else { const t = path.join(path.dirname(dst), `.${path.basename(dst)}.replay.tmp`); fs.writeFileSync(t, body); fs.renameSync(t, dst); }
};
let ti = 0, ei = 0;
// a quiet line in the terminal where a long pause was cut short
for (const g of cuts) termEvents.push({ ms: g.from + 1, html: `<div class="t-gap">${mmss(g.s)} with no new calls, cut short here</div>` });
termEvents.sort((a, b) => a.ms - b.ms);
// one caption per stage of the run, each held at least 3.5 s
const callsOfOp = (op) => events.filter((e) => e.kind === 'call' && e.op === op);
const cues = [
  { ms: realStart, h: 'Each call shows up in the browser as it happens.', label: 'calls' },
  callsOfOp('start_run')[0] && { ms: callsOfOp('start_run')[0].ms, h: 'The packer places the parts in the frame, live.', label: 'packing' },
  callsOfOp('start_run')[1] && { ms: callsOfOp('start_run')[1].ms, h: 'When a layout fails a check, the agent changes the parts and packs again.', label: 'retry' },
  callsOfOp('generate_variants')[0] && { ms: callsOfOp('generate_variants')[0].ms, h: 'When parts are left out, the agent asks for a longer search.', label: 'more-layouts' },
  callsOfOp('propose_layout')[0] && { ms: callsOfOp('propose_layout')[0].ms, h: 'The agent can place the parts itself. The certifier still checks.', label: 'own-layout' },
].filter(Boolean);
let ci = 0, capAt = -1e9;
const playStart = Date.now();
const playNow = () => ((Date.now() - playStart) / 1000) * speed;   // seconds of compressed run time
let lastShot = 0;
scene('replay');
while (ti < timeline.length || ei < termEvents.length) {
  const c = playNow();
  while (ti < timeline.length && compressed(timeline[ti].ms) <= c) writeEntry(timeline[ti++]);
  while (ei < termEvents.length && compressed(termEvents[ei].ms) <= c) { const e = termEvents[ei++]; await page.evaluate((h) => window.demo.add(h), e.html); }
  if (ci < cues.length && compressed(cues[ci].ms) <= c && Date.now() - capAt > 3500) {
    const q = cues[ci++];
    capAt = Date.now();
    await page.evaluate(([h, p]) => window.demo.cap(h, p), [q.h, speedNote]);
    scene(q.label);
  }
  if (shotsDir && Date.now() - lastShot > 2000) { lastShot = Date.now(); await page.screenshot({ path: path.join(shotsDir, `replay-${String(Math.round(c)).padStart(4, '0')}.png`) }); }
  await beat(40);
}
scene('replay-done');
await beat(1800);

// ------------------------------------------------------------------------------------------------ 4. how it was packed
await page.evaluate(() => window.demo.cap('Then see how it was packed, one part at a time.', 'Each sentence comes from where the packer really put the part'));
scene('steps');
const tiles = app.locator('.lv-tiles .tile');
const tileTexts = [];
for (let i = 0; i < await tiles.count(); i += 1) tileTexts.push((await tiles.nth(i).innerText()).replace(/\s+/g, ' ').trim());
console.error(`strip tiles: ${tileTexts.join(' | ')}`);
const tileRe = opt('tile', null);
if (tileRe) {
  const i = tileTexts.map((t, j) => (new RegExp(tileRe, 'i').test(t) ? j : -1)).filter((j) => j >= 0).pop();
  if (i == null) throw new Error(`no strip tile matches ${tileRe}: ${tileTexts.join(' | ')}`);
  await tiles.nth(i).click();
  await beat(1200);
}
const open = app.locator('.pk-open');
await open.click();
await app.waitForSelector('.pk-hud .pk-count', { timeout: 15000 });
await beat(stepMs);
for (let k = 1; k < nSteps; k += 1) { await app.locator('.pk-nav button[aria-label="Next part"]').click(); await beat(stepMs); }
await page.screenshot({ path: path.join(out, `${name}-poster.png`) });
await app.locator('.pk-nav').getByText(/back to the live view/i).click().catch(async () => { await page.keyboard.press('Escape'); });
await beat(400);
const latest = app.locator('.tb-live');
if (await latest.isVisible().catch(() => false)) await latest.click();
await beat(700);

// ------------------------------------------------------------------------------------------------ 5. the result
const verdict = await app.locator('.lv-status').innerText();
await page.evaluate((v) => window.demo.cap('A deterministic certifier checks every layout, even the agent’s own.', v), verdict);
scene('result');
const box = await app.locator('.stage3d canvas').boundingBox();
if (box) {
  const cx = box.x + box.width / 2, cy = box.y + box.height / 2;   // boundingBox is in the main page's coordinates
  await page.mouse.move(cx, cy); await page.mouse.down();
  for (let i = 1; i <= 120; i += 1) { await page.mouse.move(cx + (i / 120) * 380, cy, { steps: 1 }); await beat(45); }
  await page.mouse.up();
}
await beat(1500);

// ------------------------------------------------------------------------------------------------ 6. the ask
await page.evaluate(() => window.demo.card('ask', true));
scene('ask');
await beat(5200);
scene('end');

const video = page.video();
await ctx.close();
await browser.close();
stopApi();
const webm = noVideo ? null : path.join(out, `${name}.webm`);
if (video) fs.copyFileSync(await video.path(), webm);   // the file is complete once the context is closed
fs.rmSync(tmp, { recursive: true, force: true });
const report = { webm, trim_start_s: +hookAt.toFixed(2), scenes, speed, speed_note: speedNote, real_run_s: Math.round(realS), replay_s_before_speedup: +playS.toFixed(1), cuts: cuts.map((g) => ({ at_s: +((g.from - realStart) / 1000).toFixed(1), real_s: +g.s.toFixed(1), shown_s: GAP_S })), tiles: tileTexts, prompt: promptText, renderer, errors: [...new Set(errors)].slice(0, 30), data };
fs.writeFileSync(path.join(out, `${name}.json`), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
