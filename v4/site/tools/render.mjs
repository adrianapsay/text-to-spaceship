// Renders the front page's pictures from a real run, with the callout leaders that sit on them.
//
//   python3 export_scene.py <run folder> scene/scene.json      (once per run)
//   PW_CHROMIUM=<chromium binary> node render.mjs [only-this-figure]
//
// For each figure it writes ../assets/renders/<name>.webp (the picture), <name>.svg (dotted leaders ending in small
// circles on the exact projected 3D points, plus any centre-of-mass mark or dimension line) and one figures.css that
// places each HTML tag at the end of its leader. The tag text lives in index.html; only positions are generated.
import { chromium } from 'playwright-core';
import { mkdirSync, writeFileSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { serve } from './serve.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, '..', 'assets', 'renders');
const PORT = Number(process.env.T2S_SITE_PORT || 8791);
const loadScene = (name) => JSON.parse(readFileSync(join(here, 'scene', `${name}.json`), 'utf8'));
const scene = loadScene('scene');                 // the hero run
const SCENES = { scene, uav: loadScene('uav') };  // uav: the custom-container run
const best = 'v4-s1';
const others = Object.keys(scene.variants).filter((k) => k !== best);

// Tag positions are fractions of the picture (x, y); `side` says which edge of the tag the leader meets.
// Part ids below are the hero run's (v4-demo-3u-small-modules); change them with the run.
const GECKO = 'dragonfly-aerospace-gecko', WHEEL = 'cubespace-cubewheel-cw0162', OBC = 'gomspace-nanomind-a3200';
const GNSS = 'spacemanic-celeste', RADIO = 'gomspace-nanocom-ax100';

// The parts laid out in a row on the ground, centred, in the order of the best variant's placements.
const ROW_ORDER = [GECKO, WHEEL, OBC, RADIO, GNSS];  // grouped by job: payload, attitude, then the three boards
const rowParts = ROW_ORDER.map((id) => scene.variants[best].placements.find((p) => p.part_id === id));
const ROW_GAP = 12;
const rowW = rowParts.reduce((a, p) => a + (p.hi[0] - p.lo[0]), 0) + ROW_GAP * (rowParts.length - 1);
const rowD = Math.max(...rowParts.map((p) => p.hi[1] - p.lo[1]));
const rowH = Math.max(...rowParts.map((p) => p.hi[2] - p.lo[2]));

// Every variant's thumbnail shares one fit, the whole frame, so they compare at a glance.

const FIGURES = [
  {
    name: 'hero', palette: 'paper', width: 1600, height: 1600, variant: best, show: { comBox: true },
    margin: { l: 520, r: 520, t: 60, b: 120 },
    tags: [
      { key: 'mass', anchor: 'frameTop', at: [0.29, 0.138], side: 'right' },
      // Right-hand tags stay in the top half so they never reach the plain line under them (checked 1024 to 1920).
      { key: 'checks', anchor: 'top:' + WHEEL, at: [0.71, 0.20], side: 'left' },
      { key: 'com', anchor: 'com', at: [0.71, 0.34], side: 'left' },
      { key: 'gap', anchor: 'gap', at: [0.80, 0.47], side: 'left' },
    ],
    marks: ['com'],
  },
  {
    name: 'step-parts', palette: 'paper', width: 720, height: 720, variant: best, show: { frame: false },
    row: { x0: -rowW / 2, y: 0, z: 0, gap: ROW_GAP, order: ROW_ORDER }, groundZ: 0, shadowAt: [0, 0], shadowSize: [rowW * 1.3, rowD * 1.4],
    fit: { lo: [-rowW / 2, -rowD / 2, 0], hi: [rowW / 2, rowD / 2, rowH] }, margin: { l: 30, r: 30, t: 150, b: 150 },
    tags: [
      { key: 'p-gecko', anchor: 'top:' + GECKO, at: [0.10, 0.20], side: 'up' },
      { key: 'p-wheel', anchor: 'top:' + WHEEL, at: [0.50, 0.30], side: 'up' },
      { key: 'p-boards', anchor: 'part:' + RADIO, at: [0.46, 0.80], side: 'down' },
    ],
  },
  {
    name: 'step-search', palette: 'paper', width: 720, height: 720, variant: best, ghosts: others,
    margin: { l: 220, r: 220, t: 30, b: 50 },
    tags: [
      { key: 's-best', anchor: 'top:' + WHEEL, at: [0.64, 0.22], side: 'left' },
      { key: 's-ghost', anchor: 'ghost', at: [0.64, 0.78], side: 'left' },
    ],
  },
  {
    name: 'step-check', palette: 'paper', width: 720, height: 720, variant: best,
    detail: 'cluster', detailPad: 8, margin: { l: 30, r: 30, t: 30, b: 30 }, show: { comBox: true }, marks: ['com'],
    tags: [
      { key: 'c-com', anchor: 'com', at: [0.40, 0.10], side: 'up' },
      { key: 'c-gap', anchor: 'gap', at: [0.52, 0.88], side: 'down' },
    ],
  },
  {
    // The custom-container run: the best layout in the brief's plain box.
    name: 'container', scene: 'uav', palette: 'paper', width: 1200, height: 900, variant: SCENES.uav.best || 'v1-s1',
    show: { comBox: true }, margin: { l: 60, r: 60, t: 120, b: 140 }, marks: ['com'],
    tags: [
      // Both tags read rightwards from the left third, so they fit on a phone too.
      { key: 'k-size', anchor: 'boxEdgeX', at: [0.30, 0.90], side: 'down' },
      { key: 'k-checks', anchor: 'top:kp-labs-leopard-dpu', at: [0.24, 0.10], side: 'up' },
    ],
  },
  ...Object.keys(scene.variants).map((vid) => ({
    name: `variant-${vid}`, palette: 'dark', width: 520, height: 600, variant: vid, show: { comBox: true, shadow: false },
    // the whole frame, top to bottom, so no rail is cut at the picture's edge (review 2026-11-15)
    fit: { lo: scene.envelope.lo, hi: scene.envelope.hi }, margin: { l: 20, r: 20, t: 12, b: 12 }, tags: [], marks: ['com'], lineScale: 1.6,
  })),
];

function pointsFor(fig) {
  const sc = SCENES[fig.scene || 'scene'];
  const lo = sc.envelope.lo, hi = sc.envelope.hi;
  const p = {
    xLo: [lo[0], lo[1], lo[2]], xHi: [hi[0], lo[1], lo[2]],
    zLo: [hi[0], lo[1], lo[2]], zHi: [hi[0], lo[1], hi[2]],
    boxEdgeX: [0, lo[1], lo[2]], boxTopFar: [hi[0], hi[1], hi[2]],
  };
  if (fig.scene) return p;
  // A point on the V1 variants' ghost parts, for the "other layouts" tag.
  const g = scene.variants[others.find((k) => k.startsWith('v1'))];
  if (g) { const q = g.placements[0]; p.ghost = q.lo.map((x, i) => (x + q.hi[i]) / 2); }
  return p;
}

function fitFor(fig) {
  const sc = SCENES[fig.scene || 'scene'];
  if (fig.fit) return fig.fit;
  if (fig.detail) {
    const v = sc.variants[fig.variant];
    const lo = [0, 1, 2].map((i) => Math.min(...v.placements.map((p) => p.lo[i])));
    const hi = [0, 1, 2].map((i) => Math.max(...v.placements.map((p) => p.hi[i])));
    const pad = fig.detailPad || 0;
    return { lo: lo.map((x) => x - pad), hi: hi.map((x) => x + pad) };
  }
  return { lo: sc.envelope.lo, hi: sc.envelope.hi };
}

const f1 = (n) => Math.round(n * 10) / 10;
function leader(a, t, side) {
  // From the tag edge horizontally (or, for tags above or below, vertically), then one 45-degree run to the anchor:
  // at most one elbow.
  if (side === 'up' || side === 'down') {
    const dx = a[0] - t[0];
    const dir = side === 'up' ? 1 : -1;  // a tag above the point sends its line downwards
    let ey = a[1] - dir * Math.abs(dx);
    if ((ey - t[1]) * dir < 0) ey = t[1];
    return `M${f1(t[0])} ${f1(t[1])}L${f1(t[0])} ${f1(ey)}L${f1(a[0])} ${f1(a[1])}`;
  }
  const dy = a[1] - t[1];
  const dir = side === 'right' ? 1 : -1;  // tag's right edge faces the model: the line leaves rightwards
  let ex = a[0] - dir * Math.abs(dy);
  if ((ex - t[0]) * dir < 0) ex = t[0];
  return `M${f1(t[0])} ${f1(t[1])}L${f1(ex)} ${f1(t[1])}L${f1(a[0])} ${f1(a[1])}`;
}

function overlay(fig, res) {
  const W = fig.width, H = fig.height;
  const sc = fig.lineScale || 2;
  const ink = fig.palette === 'dark' ? '#f6f2ef' : '#18213d';
  const ground = fig.palette === 'dark' ? '#0d0c0b' : '#f7efe0';
  const parts = [];
  for (const tag of fig.tags) {
    const a = res.anchors[tag.anchor];
    const t = [tag.at[0] * W, tag.at[1] * H];
    parts.push(`<path d="${leader(a, t, tag.side)}" fill="none" stroke="${ink}" stroke-opacity=".7" stroke-width="${sc}" stroke-dasharray="${2 * sc} ${3 * sc}"/>`);
    parts.push(`<circle cx="${f1(a[0])}" cy="${f1(a[1])}" r="${3.5 * sc}" fill="${ground}" stroke="${ink}" stroke-width="${1.5 * sc}"/>`);
  }
  for (const mk of fig.marks || []) {
    if (mk !== 'com' || !res.anchors.com) continue;
    // The standard centre-of-mass symbol: a quartered circle.
    const [x, y] = res.anchors.com; const r = 6 * sc;
    parts.push(`<g><circle cx="${x}" cy="${y}" r="${r}" fill="${ground}" stroke="${ink}" stroke-width="${sc}"/>` +
      `<path d="M${x} ${y}L${x} ${f1(y - r)}A${r} ${r} 0 0 1 ${f1(x + r)} ${y}Z" fill="${ink}"/>` +
      `<path d="M${x} ${y}L${x} ${f1(y + r)}A${r} ${r} 0 0 1 ${f1(x - r)} ${y}Z" fill="${ink}"/></g>`);
  }
  for (const d of fig.dims || []) {
    const a = res.anchors[d.from], b = res.anchors[d.to];
    const o = res.anchors[d.from + 'O'], ob = res.anchors[d.to + 'O'];
    parts.push(`<path d="M${a[0]} ${a[1]}L${o[0]} ${o[1]}M${b[0]} ${b[1]}L${ob[0]} ${ob[1]}" stroke="${ink}" stroke-opacity=".45" stroke-width="${sc * 0.75}"/>`);
    parts.push(dimLine(o, ob, ink, sc));
  }
  if (fig.dimGap) {
    const a = res.anchors.gapA, b = res.anchors.gapB;
    const ao = res.anchors.gapAO, bo = res.anchors.gapBO;
    parts.push(`<path d="M${a[0]} ${a[1]}L${ao[0]} ${ao[1]}M${b[0]} ${b[1]}L${bo[0]} ${bo[1]}" stroke="${ink}" stroke-opacity=".55" stroke-width="${sc * 0.75}"/>`);
    parts.push(dimLine(ao, bo, ink, sc));
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" aria-hidden="true">${parts.join('')}</svg>\n`;
}

function dimLine(a, b, ink, sc) {
  // A drawing dimension line with 45-degree slash terminators.
  const s = 5 * sc;
  return `<path d="M${a[0]} ${a[1]}L${b[0]} ${b[1]}M${f1(a[0] - s)} ${f1(a[1] + s)}L${f1(a[0] + s)} ${f1(a[1] - s)}M${f1(b[0] - s)} ${f1(b[1] + s)}L${f1(b[0] + s)} ${f1(b[1] - s)}" stroke="${ink}" stroke-width="${sc}" fill="none"/>`;
}

const only = process.argv[2];
const server = await serve(here, PORT);
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
try {
  const page = await browser.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon|404/.test(m.text())) errors.push(m.text()); });
  await page.goto(`http://127.0.0.1:${PORT}/render.html`);
  await page.waitForFunction(() => window.ready === true, null, { timeout: 30000 });
  mkdirSync(out, { recursive: true });
  const css = [];
  const meta = {};
  for (const fig of FIGURES) {
    if (only && fig.name !== only) continue;
    const pts = pointsFor(fig);
    // Offset points for dimension lines, pushed away from the body along `off`.
    for (const d of fig.dims || []) {
      const k = 14;
      pts[d.from + 'O'] = pts[d.from].map((x, i) => x + d.off[i] * k);
      pts[d.to + 'O'] = pts[d.to].map((x, i) => x + d.off[i] * k);
    }
    if (fig.dimGap) {
      const v = scene.variants[fig.variant];
      // Pull the gap's witness lines out along -y (towards the viewer) so the dimension sits in clear space.
      const lift = [0, 0, 0];
      pts.gapAO = v.gap.pa.map((x, i) => x + lift[i]);
      pts.gapBO = v.gap.pb.map((x, i) => x + lift[i]);
    }
    const spec = { ...fig, fit: fitFor(fig), points: pts, format: 'image/webp' };
    delete spec.tags;
    const res = await page.evaluate((s) => window.renderView(s), spec);
    const b64 = res.image.split(',')[1];
    writeFileSync(join(out, `${fig.name}.webp`), Buffer.from(b64, 'base64'));
    writeFileSync(join(out, `${fig.name}.svg`), overlay(fig, res));
    css.push(`.fig[data-fig="${fig.name}"]{aspect-ratio:${fig.width}/${fig.height}}`);
    for (const tag of fig.tags) {
      const shift = { right: 'translate(calc(-100% - 6px),-50%)', left: 'translate(6px,-50%)',
        up: 'translate(-10px,calc(-100% - 4px))', down: 'translate(-10px,4px)' }[tag.side];
      css.push(`.fig[data-fig="${fig.name}"] [data-tag="${tag.key}"]{left:${(tag.at[0] * 100).toFixed(2)}%;top:${(tag.at[1] * 100).toFixed(2)}%;--shift:${shift}}`);
    }
    for (const d of fig.dims || []) {
      const a = res.anchors[d.from + 'O'], b = res.anchors[d.to + 'O'];
      css.push(`.fig[data-fig="${fig.name}"] [data-dim="${d.label}"]{left:${f1(((a[0] + b[0]) / 2 / fig.width) * 1000) / 10}%;top:${f1(((a[1] + b[1]) / 2 / fig.height) * 1000) / 10}%}`);
    }
    if (fig.dimGap) {
      const a = res.anchors.gapAO, b = res.anchors.gapBO;
      css.push(`.fig[data-fig="${fig.name}"] [data-dim="gap"]{left:${f1(((a[0] + b[0]) / 2 / fig.width) * 1000) / 10}%;top:${f1(((a[1] + b[1]) / 2 / fig.height) * 1000) / 10}%}`);
    }
    meta[fig.name] = { width: fig.width, height: fig.height, pxPerMm: res.pxPerMm, anchors: res.anchors };
    console.log(`${fig.name}: ${fig.width}x${fig.height}, ${Math.round(b64.length * 0.75 / 1024)} KB`);
  }
  if (!only) {
    writeFileSync(join(out, 'figures.css'), `/* Generated by tools/render.mjs from ${scene.run_id}. Do not edit by hand. */\n${css.join('\n')}\n`);
    writeFileSync(join(here, 'out-meta.json'), JSON.stringify(meta, null, 1));
  }
  if (errors.length) { console.error(errors.join('\n')); process.exitCode = 1; }
} finally {
  await browser.close();
  server.close();
}
