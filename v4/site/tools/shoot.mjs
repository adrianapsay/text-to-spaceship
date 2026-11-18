// Screenshots of the front page for review, and side-by-side pairs with the reference sites.
//
//   PW_CHROMIUM=<chromium binary> node shoot.mjs <out dir> [reference screenshots dir]
//
// Serves the repository root on 127.0.0.1:8791 (T2S_SITE_PORT moves it), opens /v4/site/, and writes full-page and
// first-screen shots at 1440x900 and 390x844, first-screen shots at the other common widths (full-page at 1280 too),
// one shot per section at 1440x900, pair-*.png when a reference folder is given, and checks.json (console errors,
// sideways scroll, tags covering text, focus order, measured contrast of the main text pairs).
import { chromium } from 'playwright-core';
import { mkdirSync, writeFileSync, existsSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { serve } from './serve.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, '..', '..', '..');
const [outDir, refDir] = process.argv.slice(2);
if (!outDir) { console.error('usage: node shoot.mjs <out dir> [reference dir]'); process.exit(2); }
mkdirSync(outDir, { recursive: true });
const port = Number(process.env.T2S_SITE_PORT || 8791);
const url = `http://127.0.0.1:${port}/v4/site/`;
const server = process.env.T2S_SITE_EXTERNAL ? null : await serve(repo, port);
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
const report = {};

async function open(viewport, opts = {}) {
  const ctx = await browser.newContext({ viewport, deviceScaleFactor: 1, reducedMotion: opts.reducedMotion || 'no-preference' });
  const page = await ctx.newPage();
  const errors = [];
  page.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`${m.type()}: ${m.text()}`); });
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('requestfailed', (r) => errors.push(`requestfailed: ${r.url()}`));
  await page.goto(url, { waitUntil: 'networkidle' });
  await page.evaluate(async () => {
    // Load lazy images before full-page shots.
    for (const img of document.querySelectorAll('img[loading=lazy]')) img.loading = 'eager';
    await Promise.all([...document.images].map((i) => (i.complete ? null : new Promise((ok) => { i.onload = i.onerror = ok; }))));
    await document.fonts.ready;
  });
  await page.waitForTimeout(1800);
  return { ctx, page, errors };
}

function rgbOf(css) {
  // rgb()/rgba() in 0-255, or color(srgb r g b / a) in 0-1; anything translucent is blended onto the paper ground.
  const n = css.match(/\d*\.?\d+/g).map(Number);
  let [r, g, b, a = 1] = css.startsWith('color(') ? [n[0] * 255, n[1] * 255, n[2] * 255, n[3]] : n;
  const paper = [247, 239, 224];
  return [r, g, b].map((v, i) => v * a + paper[i] * (1 - a));
}
function lum(css) {
  const c = rgbOf(css).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
}

// Every callout tag must stay clear of the page's text and of the other tags, and inside the viewport.
async function tagHits(page) {
  return page.evaluate(() => {
    const hits = [];
    const box = (e) => e.getBoundingClientRect();
    const meet = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
    const tags = [...document.querySelectorAll('.tag')].filter((t) => box(t).width > 2);
    const texts = [...document.querySelectorAll('h1,h2,h3,p,li,a,blockquote,dt,dd,pre,button')]
      .filter((e) => !e.closest('.fig') && !e.querySelector('.fig') && box(e).width > 0);
    for (const t of tags) {
      const a = box(t);
      for (const e of texts) if (meet(a, box(e))) hits.push(`${t.dataset.tag} covers "${e.textContent.trim().slice(0, 32)}"`);
      if (a.left < 0 || a.right > innerWidth) hits.push(`${t.dataset.tag} leaves the viewport`);
    }
    for (let i = 0; i < tags.length; i++) for (let j = i + 1; j < tags.length; j++) {
      if (meet(box(tags[i]), box(tags[j]))) hits.push(`${tags[i].dataset.tag} overlaps ${tags[j].dataset.tag}`);
    }
    return hits;
  });
}

const widths = {};
for (const [w, h] of [[1024, 768], [1180, 820], [1280, 800], [1366, 768], [1920, 1080], [430, 932]]) {
  const { ctx, page, errors } = await open({ width: w, height: h });
  await page.screenshot({ path: join(outDir, `width-${w}x${h}-first-screen.png`) });
  if (w === 1280) await page.screenshot({ path: join(outDir, `width-${w}x${h}-full.png`), fullPage: true });
  const sideways = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }));
  widths[`${w}x${h}`] = { errors, sideways, tagHits: await tagHits(page) };
  await ctx.close();
}
report.widths = widths;

for (const [name, viewport] of [['desktop', { width: 1440, height: 900 }], ['phone', { width: 390, height: 844 }]]) {
  const { ctx, page, errors } = await open(viewport);
  await page.screenshot({ path: join(outDir, `site-${name}-first-screen.png`) });
  await page.screenshot({ path: join(outDir, `site-${name}-full.png`), fullPage: true });
  const sideways = await page.evaluate(() => ({ scrollWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth }));
  // Contrast of every visible text element against its effective background.
  const contrast = await page.evaluate(() => {
    const out = [];
    const bgOf = (el) => { for (let e = el; e; e = e.parentElement) { const b = getComputedStyle(e).backgroundColor; if (b && !/rgba\(0, 0, 0, 0\)|transparent/.test(b) && !/, 0\)$/.test(b) && !/\/ 0\)$/.test(b)) return b; } return 'rgb(247, 239, 224)'; };
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const seen = new Set();
    while (walker.nextNode()) {
      const el = walker.currentNode.parentElement;
      if (!el || seen.has(el) || !walker.currentNode.textContent.trim()) continue;
      seen.add(el);
      const r = el.getBoundingClientRect(); const cs = getComputedStyle(el);
      if (r.width === 0 || cs.visibility === 'hidden' || cs.opacity === '0' || el.closest('.sr-only,[aria-hidden=true]')) continue;
      out.push({ text: walker.currentNode.textContent.trim().slice(0, 40), color: cs.color, bg: bgOf(el), size: cs.fontSize, weight: cs.fontWeight });
    }
    return out;
  });
  const pairs = {};
  for (const c of contrast) {
    const l1 = lum(c.color), l2 = lum(c.bg);
    const ratio = Math.round(((Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05)) * 100) / 100;
    const key = `${c.color} on ${c.bg}`;
    if (!pairs[key] || pairs[key].ratio > ratio) pairs[key] = { ratio, example: c.text, size: c.size };
  }
  // Keyboard: the first focus stops and whether each shows a visible outline.
  const focus = [];
  for (let i = 0; i < 14; i++) {
    await page.keyboard.press('Tab');
    focus.push(await page.evaluate(() => { const a = document.activeElement; const cs = getComputedStyle(a); return `${a.tagName.toLowerCase()} "${(a.textContent || a.getAttribute('aria-label') || '').trim().slice(0, 36)}" outline=${cs.outlineStyle !== 'none' ? cs.outlineWidth + ' ' + cs.outlineColor : 'none'}`; }));
  }
  report[name] = { errors, sideways, tagHits: await tagHits(page), contrast: pairs, focus };
  if (name === 'desktop') {
    for (const id of ['top', 'how', 'proof', 'variants', 'container', 'use', 'demo', 'status']) {
      await page.evaluate((i) => { const el = document.getElementById(i); window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - (i === 'top' ? 80 : 0)); }, id);
      await page.waitForTimeout(300);
      await page.screenshot({ path: join(outDir, `section-${id}.png`) });
    }
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(outDir, 'section-footer.png') });
  }
  await ctx.close();
}

if (refDir && existsSync(refDir)) {
  const pairs = [['ntop-00', 'site-desktop-first-screen'], ['arduino-00', 'site-desktop-first-screen'], ['ntop-02', 'section-how'],
    ['ntop-03', 'section-variants'], ['ntop-07', 'section-footer']];
  const ctx = await browser.newContext({ viewport: { width: 2904, height: 960 } });
  const page = await ctx.newPage();
  for (const [ref, ours] of pairs) {
    const uri = (f) => `data:image/png;base64,${readFileSync(f).toString('base64')}`;
    const a = uri(resolve(refDir, ref + '.png')); const b = uri(resolve(outDir, ours + '.png'));
    await page.setContent(`<body style="margin:0;background:#222;display:flex;gap:24px;padding:30px 0 0;font:500 13px monospace;color:#ddd">
      <div><div style="padding:0 0 6px">REFERENCE ${ref}</div><img src="${a}" width="1440"></div>
      <div><div style="padding:0 0 6px">T2S FRONT PAGE</div><img src="${b}" width="1440"></div></body>`);
    await page.waitForTimeout(300);
    await page.screenshot({ path: join(outDir, `pair-${ref}.png`) });
  }
  await ctx.close();
}

writeFileSync(join(outDir, 'checks.json'), JSON.stringify(report, null, 1));
const brief = (r) => ({ errors: r.errors.length, sideways: r.sideways.scrollWidth > r.sideways.innerWidth, tagHits: r.tagHits });
console.log(JSON.stringify({ desktop: brief(report.desktop), phone: brief(report.phone),
  widths: Object.fromEntries(Object.entries(widths).map(([k, v]) => [k, brief(v)])) }, null, 1));
await browser.close();
server?.close();
