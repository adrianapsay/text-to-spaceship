// The three pipeline demos, recorded from the tour of one saved real run (TourScreen, ?run=<id>&tour&play):
//
//   node e2e/demo-tour.mjs --capture <dir> --out <dir> --mode team|minute|agents [--port 8832] [--name <stem>]
//
// <capture> is what v4/e2e/pipeline_demo_run.sh saved. The real V4 API starts on its own data folder (never port 8769)
// holding the finished run as it was written, and serves v4/frontend/dist-demo (npx vite build --outDir dist-demo).
//   team    the tour at a reading pace (about 3 min)
//   minute  the tour at a quick pace, then how to try it (about 1 min)
//   mcp     the quick tour with the agents' MCP calls beside the model, each step's own calls first (about 1.5 min)
//   agents  the tour with each stage agent's own calls, reasons and report beside the model, verbatim
// Rendering is on the GPU (ANGLE on Metal); the script stops if WebGL falls back to software.
import { chromium } from '@playwright/test';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadCapture, STAGES } from './pipeline-capture.mjs';

const argv = process.argv.slice(2);
const opt = (k, d) => (argv.includes(`--${k}`) ? argv[argv.indexOf(`--${k}`) + 1] : d);
const capture = opt('capture') && path.resolve(opt('capture'));
const out = opt('out') && path.resolve(opt('out'));
const mode = opt('mode', 'team');
// --data <V4 data folder> --run <run id>: a run with no capture (no agents' conversation), copied and replayed as it is.
// --only <step keys, comma-separated>: just those steps of the tour (a short clip).
const dataIn = opt('data') && path.resolve(opt('data'));
const only = opt('only');
if ((!capture && !dataIn) || !out || !['team', 'minute', 'agents', 'mcp'].includes(mode) || (dataIn && ['agents', 'mcp'].includes(mode))) { console.error('usage: node e2e/demo-tour.mjs (--capture <dir> | --data <dir> --run <id>) --out <dir> --mode team|minute|agents|mcp [--only keys]'); process.exit(2); }
const port = Number(opt('port', '8832'));
if (port === 8769) { console.error('port 8769 is the owner app; use 8831+'); process.exit(2); }
const name = opt('name', { team: 'T2S-pipeline-demo-team', minute: 'T2S-pipeline-demo-1min', agents: 'T2S-pipeline-demo-agents', mcp: 'T2S-pipeline-demo-mcp' }[mode]);
const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.resolve(here, '../../..');
const dist = path.join(repo, 'v4/frontend/dist-demo');
if (!fs.existsSync(path.join(dist, 'index.html'))) { console.error('build the demo copy first: npx vite build --outDir dist-demo'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const W = 1920, H = 1080;

// ------------------------------------------------------------------------------------------------ the saved run
const cap = capture ? loadCapture(capture) : { timeline: [], events: [] };
const runId = opt('run') ?? (() => { for (const e of cap.timeline) { const m = /^runs\/(run-[^/]+)\//.exec(e.path); if (m) return m[1]; } return null; })();
if (!runId) { console.error('no run in the capture'); process.exit(1); }
/** A stage agent's report as Claude Code hands it back: only what follows its "The report follows:" preamble. */
const reportBody = (t) => { const k = t.indexOf('The report follows:'); return (k >= 0 ? t.slice(k + 19) : t).split('\n').map((l) => l.replace(/^ {1,4}/, '')).join('\n').trim(); };
const plain = (l) => l.replace(/\*\*(.+?)\*\*/g, '$1').replace(/^#+\s*/, '').replace(/^[-*]\s+/, '').replace(/`/g, '').trim();
const firstLines = (t, n) => { const ls = reportBody(t).split('\n').map(plain).filter(Boolean); return ls.length > n ? [...ls.slice(0, n - 1), `${ls[n - 1]} …`] : ls; };
// A call as Claude Code shows it: the tool and its arguments (ids, the brief and the reason left out: the reason has its
// own line), and a "⎿" line with the response's key fields, verbatim, cut with an ellipsis as Claude Code cuts.
const cut = (s, n) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
const HIDE_ARG = new Set(['reason', 'run_id', 'variant_id', 'brief', 'since_seq']);
const argText = (input) => Object.entries(input ?? {}).filter(([k]) => !HIDE_ARG.has(k))
  .map(([k, v]) => `${k}: ${typeof v === 'string' ? JSON.stringify(cut(v, 24)) : v && typeof v === 'object' ? (Array.isArray(v) ? '[…]' : '{…}') : JSON.stringify(v)}`).join(', ');
const PICK = {
  validate_brief: ['ok'], check_design: ['headline'], get_pipeline: ['headline'], list_catalog: ['count'],
  recommend_packers: ['ask'], get_run: ['status', 'verdict'], attribute_constraints: ['status', 'largest'],
  check_structure: ['status'], certify_layout: ['certified', 'checks_passed', 'checks_total'], explain_check: ['check', 'passed'],
  export_package: ['parts', 'mounts', 'status'],
  read_sentence: ['size', 'launch'], check_power: ['status', 'answer'], check_battery: ['status', 'answer'],
  check_thermal: ['status', 'answer'], check_orbit_life: ['status', 'answer'], check_radiation: ['status', 'answer'],
  route_harness: [], what_would_work: ['energy_margin_pct'], get_steps: ['variant_id'], compare_variants: [], get_outputs: [], generate_build_log: [], start_run: [],
};
// lines left out of a report on screen: internal ids, URLs, paths and code identifiers (snake_case), never reworded
const IDISH = /run-\d{8}-\d{6}-[0-9a-f]{4}|\bv\d-s\d\b|https?:\/\/|\/Users\/|~\/|\b[a-z]+_[a-z_]+\b/;
function resultLine(op, text) {
  let j = null;
  try { j = JSON.parse(text); } catch { return cut(text.replace(/\s+/g, ' '), 80); }
  if (!j || typeof j !== 'object') return '{…}';
  if (j.error) return cut(`error: ${j.error.message ?? j.error.code}`, 90);
  const out = {};
  for (const k of PICK[op] ?? []) if (k in j && k !== 'variant_id') out[k] = j[k];
  if (op === 'check_structure' && j.whole_satellite) out.f1_hz = +j.whole_satellite.f1_hz.toFixed(1);
  if (op === 'compare_variants' && Array.isArray(j.rows)) out.certified = `${j.rows.filter((r) => r.certified).length} of ${j.rows.length}`;
  if (op === 'get_steps' && j.placement?.frames) out.parts = j.placement.frames.length;
  if (op === 'read_sentence' && Array.isArray(j.found)) out.found = j.found.length;
  if (op === 'what_would_work' && Array.isArray(j.options)) out.options = j.options.length;
  if (op === 'route_harness' && Array.isArray(j.routes)) out.routed = `${j.routes.filter((r) => r.routed).length} of ${j.routes.length}`;
  if (op === 'recommend_packers' && j.plan) out.plan = (j.plan.names ?? j.plan.packers ?? []).join(' + ');
  const s = Object.entries(out).map(([k, v]) => `${k}: ${typeof v === 'string' ? JSON.stringify(cut(v, 60)) : JSON.stringify(v)}`).join(', ');
  return s ? `{${s}, …}` : '{…}';
}
const convo = { prompt: (cap.events.find((e) => e.kind === 'prompt')?.text ?? '').replace(/^\/t2s-design\s+/, ''), answer: cap.events.find((e) => e.kind === 'answer')?.text ?? null, stages: {} };
const resultOf = new Map(cap.events.filter((e) => e.kind === 'result').map((e) => [e.id, e]));
for (const [who, st] of Object.entries(STAGES)) {
  if (who === 'lead') continue;
  const calls = cap.events.filter((e) => e.stage === who && e.kind === 'call' && !['ToolSearch', 'ReadMcpResourceTool'].includes(e.op))
    .map((e) => ({ op: e.op, args: argText(e.input), reason: e.input?.reason ?? null, result: resultOf.has(e.id) ? resultLine(e.op, resultOf.get(e.id).text) : null }));
  const end = cap.events.find((e) => e.stage === who && e.kind === 'stage_end');
  // the report's opening lines, verbatim; a line that carries an internal id, a URL or a path is left out
  // markdown table rows are left out too (they read as pipes on screen), and the lines stop at the report's second
  // heading, so one section shows whole rather than the start of the next
  const kept = end ? reportBody(end.text).split('\n').map(plain).filter((l) => l && !IDISH.test(l) && !l.startsWith('|')) : [];
  const heading = (l) => l.length < 32 && !/[.…"”]$/.test(l);
  const cut2 = kept.findIndex((l, j) => j > 0 && heading(l) && kept.slice(0, j).some(heading));
  const report = cut2 > 0 ? kept.slice(0, cut2) : kept;
  if (calls.length || end) convo.stages[who] = { title: `${st.title} agent`, agent: who, calls, report: report.length > 4 ? [...report.slice(0, 3), `${report[3]} …`] : report };
}

// The whole conversation in order, as Claude Code showed it (the mcp mode's terminal): the person's prompt and answers,
// the lead's messages, each hand-off to a stage agent and that agent's calls. A message is cut to its first paragraph
// and its question, with an ellipsis, never reworded; paragraphs with a URL, a path or a run id are left out. Calls of
// one tool made back to back by one agent show once, with how many there were.
const sayLine = (t) => {
  const paras = t.split(/\n\s*\n/).map((p) => p.split('\n').map(plain).filter((l) => l && !l.startsWith('|')).join(' ')).filter((p) => p && !IDISH.test(p.replace(/\b[a-z]+_[a-z_]+\b/g, '')));
  if (!paras.length) return null;
  const first = paras[0].length < 90 && paras[1] ? `${paras[0]}. ${paras[1]}` : paras[0];
  const q = [...paras].reverse().find((p) => /\?["”]?$/.test(p));
  return `${cut(first, 230)}${q && !first.includes(q) ? ` … ${cut(q, 150)}` : ''}`;
};
convo.transcript = [];
for (const e of cap.events) {
  const last = convo.transcript[convo.transcript.length - 1];
  if (e.kind === 'prompt' || e.kind === 'answer') convo.transcript.push({ k: 'you', text: e.text });
  else if (e.kind === 'text' && e.stage === 'lead') { const t = sayLine(e.text); if (t) convo.transcript.push({ k: 'claude', text: t }); }
  else if (e.kind === 'delegate') convo.transcript.push({ k: 'agent', agent: e.to });
  else if (e.kind === 'call' && e.stage !== 'lead' && !['ToolSearch', 'ReadMcpResourceTool', 'ListMcpResourcesTool'].includes(e.op)) {
    const result = resultOf.has(e.id) ? resultLine(e.op, resultOf.get(e.id).text) : null;
    if (last && last.k === 'call' && last.op === e.op && last.stage === e.stage) { last.n += 1; last.result = result ?? last.result; }
    else convo.transcript.push({ k: 'call', stage: e.stage, op: e.op, args: argText(e.input), reason: e.input?.reason ?? null, result, n: 1 });
  }
}
console.log(`transcript: ${convo.transcript.length} entries`);

// V6's answers the agents got, verbatim (read_sentence on the person's words, what_would_work on the run): the tour
// shows them in its own steps. The last call that answered without an error counts.
const lastAnswer = (op) => {
  for (const c of cap.events.filter((e) => e.kind === 'call' && e.op === op).reverse()) {
    const r = resultOf.get(c.id);
    try { const j = r && JSON.parse(r.text); if (j && !j.error) return j; } catch { /* not JSON */ }
  }
  return null;
};
const extras = { read: lastAnswer('read_sentence'), www: lastAnswer('what_would_work') };
// The layout the agents checked (the last get_pipeline, check_structure or route_harness call that named one): a run
// with no certified layout has no best one, and the tour should show the layout the conversation was about.
const agentsVariant = [...cap.events].reverse().find((e) => e.kind === 'call' && ['get_pipeline', 'check_structure', 'route_harness'].includes(e.op) && e.input?.variant_id)?.input.variant_id ?? null;
console.log(`V6 answers in the capture: read_sentence ${extras.read ? 'yes' : 'no'}, what_would_work ${extras.www ? `yes (${extras.www.options.length} options)` : 'no'}`);

// ------------------------------------------------------------------------------------------------ the API
const data = fs.mkdtempSync(path.join(out, '.tour-data-'));
if (dataIn) fs.cpSync(dataIn, data, { recursive: true });
for (const e of cap.timeline) {
  const dst = path.join(data, e.path);
  fs.mkdirSync(path.dirname(dst), { recursive: true });
  const body = fs.readFileSync(path.join(e.blobDir, e.blob));
  if (e.op === 'append') fs.appendFileSync(dst, body); else fs.writeFileSync(dst, body);
}
const base = `http://127.0.0.1:${port}`;
const api = spawn(path.join(repo, 'backend/.venv/bin/python'), ['-m', 't2s_v4.api'], {
  cwd: path.join(repo, 'backend'),
  env: { ...process.env, PYTHONPATH: [path.join(repo, 'v6/server'), path.join(repo, 'v4/server')].join(path.delimiter), T2S_V4_DATA: data, T2S_V4_PORT: String(port), T2S_V4_DIST: dist, T2S_V4_WORKERS: '1' },
  detached: true, stdio: ['ignore', 'ignore', fs.openSync(path.join(out, `${name}.api.log`), 'w')],
});
const stopApi = () => { try { process.kill(-api.pid, 'SIGKILL'); } catch { /* gone */ } };
process.on('exit', stopApi);
process.on('uncaughtException', (e) => { console.error(e); stopApi(); process.exit(1); });
process.on('unhandledRejection', (e) => { console.error(e); stopApi(); process.exit(1); });
for (let i = 0; ; i += 1) {
  try { const r = await fetch(`${base}/api/v4/runs/${runId}/pipeline`); if (r.ok) break; } catch { /* starting */ }
  if (i > 120) { console.error('the API did not start'); stopApi(); process.exit(1); }
  await new Promise((res) => setTimeout(res, 500));
}
// Checks V4 gained after this run was recorded, computed now on the same layout before recording (the agents'
// conversation is the recorded one, so it does not show these calls). A check that fails to run is reported and the
// tour shows the step as not computed.
for (const op of ['harness']) {
  const r = await fetch(`${base}/api/v4/runs/${runId}/${op}`, { method: 'POST', headers: { 'content-type': 'application/json' }, body: '{}' });
  if (!r.ok) console.error(`${op}: ${r.status} ${(await r.text()).slice(0, 300)}`);
}

// The catalog the agents searched, as the server holds it (with T2S_V6_LIBRARY=1 it includes V6's parts library,
// catalog ids lib-…): its size by category, what the agents searched for, and the parts the brief ended with.
{
  const all = await (await fetch(`${base}/api/v4/catalog`)).json();
  const parts = all.parts ?? [];
  const isLib = (id) => id.startsWith('lib-');
  const byCat = new Map();
  for (const q of parts) { const c = byCat.get(q.category_label) ?? { label: q.category_label, n: 0, lib: 0 }; c.n += 1; if (isLib(q.catalog_id)) c.lib += 1; byCat.set(q.category_label, c); }
  let brief = null;
  try { brief = JSON.parse(fs.readFileSync(path.join(data, 'runs', runId, 'brief.json'), 'utf8')); } catch { /* none */ }
  const ids = (brief?.required_parts ?? []).map((q) => q.catalog_id).filter(Boolean);
  const host = (u) => { try { return new URL(u).hostname.replace(/^www\./, ''); } catch { return null; } };
  const picks = ids.map((id) => parts.find((q) => q.catalog_id === id)).filter(Boolean).map((q) => ({ id: q.catalog_id, name: q.name, vendor: q.vendor, label: q.category_label, mass_kg: q.mass_kg, dims_mm: q.dims_mm, host: host(q.source_url), lib: isLib(q.catalog_id) }));
  const searches = cap.events.filter((e) => e.kind === 'call' && e.op === 'list_catalog').map((e) => {
    let n = null; try { n = JSON.parse(resultOf.get(e.id)?.text ?? 'null')?.count ?? null; } catch { /* not JSON */ }
    return { q: e.input?.query ?? (e.input?.category ? `category ${e.input.category}` : 'every category'), n };
  });
  const pickCats = new Set(picks.map((q) => q.label));
  extras.catalog = { total: parts.length, lib: parts.filter((q) => isLib(q.catalog_id)).length, cats: [...byCat.values()].sort((a, b) => (pickCats.has(b.label) - pickCats.has(a.label)) || b.n - a.n), picks, searches };
  console.log(`catalog: ${parts.length} parts (${extras.catalog.lib} from V6's library), ${picks.length} picked, ${searches.length} searches`);
}

// ------------------------------------------------------------------------------------------------ record
const browser = await chromium.launch({ args: ['--use-angle=metal', '--enable-gpu', '--ignore-gpu-blocklist', '--enable-gpu-rasterization'] });
const noVideo = argv.includes('--no-video');
const tmp = fs.mkdtempSync(path.join(out, '.rec-'));
const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1, colorScheme: 'light', ...(noVideo ? {} : { recordVideo: { dir: tmp, size: { width: W, height: H } } }) });
if (['agents', 'mcp'].includes(mode)) await ctx.addInitScript((c) => { window.__T2S_CONVO = c; }, convo);
await ctx.addInitScript((x) => { window.__T2S_EXTRAS = x; }, extras);
const page = await ctx.newPage();
const errors = [];
page.on('pageerror', (e) => errors.push(e.message));
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
const t0 = Date.now();
await page.goto(`${base}/?run=${encodeURIComponent(runId)}&tour&play&pace=${mode}${only ? `&only=${encodeURIComponent(only)}` : ''}${agentsVariant ? `&variant=${encodeURIComponent(agentsVariant)}` : ''}`, { waitUntil: 'domcontentloaded' });
const renderer = await page.evaluate(() => {
  const gl = document.createElement('canvas').getContext('webgl2');
  const x = gl && gl.getExtension('WEBGL_debug_renderer_info');
  return gl ? (x ? gl.getParameter(x.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER)) : 'no webgl';
});
if (/swiftshader|llvmpipe|software|no webgl/i.test(renderer)) { console.error(`software WebGL (${renderer}); stopping`); stopApi(); process.exit(1); }
await page.waitForSelector('.tour-cap', { timeout: 60000 });
const startS = (Date.now() - t0) / 1000;
// --shots: a still of each step once its lines and tags have come in (about 3 s into it)
const shots = argv.includes('--shots') ? path.join(out, `${name}-shots`) : null;
if (shots) fs.mkdirSync(shots, { recursive: true });
const seen = new Set();
const until = Date.now() + 12 * 60 * 1000;
while (Date.now() < until) {
  const st = await page.evaluate(() => { const m = document.querySelector('main.tour'); return m ? { step: m.getAttribute('data-step'), done: m.getAttribute('data-done') } : null; });
  if (st?.done === 'yes') break;
  if (shots && st?.step && !seen.has(st.step)) {
    seen.add(st.step);
    const step = st.step;
    setTimeout(() => { page.screenshot({ path: path.join(shots, `${String(seen.size).padStart(2, '0')}-${step}.png`) }).catch(() => {}); }, 3000);
  }
  await page.waitForTimeout(400);
}
await page.waitForTimeout(1500);
if (['minute', 'mcp'].includes(mode)) {
  await page.evaluate(() => {
    const d = document.createElement('div');
    d.style.cssText = 'position:fixed;inset:0;z-index:20;display:flex;flex-direction:column;justify-content:center;gap:26px;padding:0 160px;background:#f7efe0;opacity:0;transition:opacity .7s ease-out;color:#18213d';
    d.innerHTML = '<h1 style="margin:0;font:650 60px/1.1 Archivo Variable,Archivo,ui-sans-serif,-apple-system,sans-serif;letter-spacing:-.02em">Try it with your own agent.</h1>'
      + '<p style="margin:0;font:400 26px/1.45 ui-sans-serif,-apple-system,Segoe UI,sans-serif;max-width:1300px">Clone the repository, run its setup, add the MCP server to Claude Code, then run /t2s-design with your mission.</p>'
      + '<p style="margin:0;font:500 22px/1.5 IBM Plex Mono,ui-monospace,Menlo,monospace;background:#0d0c0b;color:#f6f2ef;padding:22px 28px;border-radius:6px;max-width:1500px">claude mcp add --scope user t2s-v4 -- bash "$PWD/v4/t2s4-mcp"</p>'
      + '<p style="margin:0;font:500 15px/1.5 IBM Plex Mono,ui-monospace,Menlo,monospace;letter-spacing:.08em;text-transform:uppercase;color:#6e6a62">Conceptual designs from published data, not flight-qualified</p>';
    document.body.appendChild(d);
    requestAnimationFrame(() => { d.style.opacity = '1'; });
  });
  await page.waitForTimeout(6000);
}
await page.screenshot({ path: path.join(out, `${name}-last.png`) });
const video = page.video();
await ctx.close();
await browser.close();
stopApi();
const webm = noVideo ? null : path.join(out, `${name}.webm`);
if (video) fs.copyFileSync(await video.path(), webm);
fs.rmSync(tmp, { recursive: true, force: true });
fs.rmSync(data, { recursive: true, force: true });
const report = { mode, webm, start_s: +startS.toFixed(2), run_id: runId, renderer, errors: [...new Set(errors)].slice(0, 20), seconds: Math.round((Date.now() - t0) / 1000) };
fs.writeFileSync(path.join(out, `${name}.json`), JSON.stringify(report, null, 1));
console.log(JSON.stringify(report, null, 1));
