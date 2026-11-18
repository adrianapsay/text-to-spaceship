// Audit helper for the V4 app: keyboard focus walk, measured text contrast and sideways scroll, at desktop 1440 x 900
// and phone 390 x 844, on any list of pages. Prints one JSON report.
// Usage: node e2e/audit-v4.mjs <base-url> <path> [path ...]     e.g. node e2e/audit-v4.mjs http://127.0.0.1:8769 / '/?sample'
// Contrast: each visible text element's computed colour against the first opaque background found up its ancestors,
// alpha-composited. Background images and the WebGL canvas are not sampled, so text over the 3D stage is measured
// against the stage panel's own colour, which is a close stand-in for its dark backdrop.
import { chromium } from '@playwright/test';

const [base, ...paths] = process.argv.slice(2);
if (!paths.length) { console.error('usage: node e2e/audit-v4.mjs <base-url> <path> [path ...]'); process.exit(2); }
const browser = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist'] });
const SIZES = [['desktop', 1440, 900], ['phone', 390, 844]];
const TABS = 40;
const out = [];

for (const path of paths) {
  for (const [name, w, h] of SIZES) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: 'dark' });
    const p = await ctx.newPage();
    const errors = [];
    p.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') errors.push(`${m.type()}: ${m.text()}`); });
    p.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
    p.on('response', (r) => { if (r.status() >= 400 && !r.url().includes('/briefs/validate')) errors.push(`HTTP ${r.status()} ${r.url()}`); });
    await p.goto(`${base}${path}`, { waitUntil: 'networkidle' });
    await p.waitForTimeout(2500);
    const hscroll = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

    const contrast = await p.evaluate(() => {
      const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; };
      const lum = ([r, g, b]) => { const f = (x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
      const over = (top, bot) => { const a = top[3]; return [top[0] * a + bot[0] * (1 - a), top[1] * a + bot[1] * (1 - a), top[2] * a + bot[2] * (1 - a), 1]; };
      const bgOf = (el) => {
        const layers = [];
        for (let e = el; e; e = e.parentElement) {
          const c = parse(getComputedStyle(e).backgroundColor);
          if (c && c[3] > 0) { layers.push(c); if (c[3] >= 1) break; }
        }
        let bg = [0, 0, 0, 1];
        for (const c of layers.reverse()) bg = over(c, bg);
        return bg;
      };
      const rows = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      const seen = new Set();
      for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        const el = n.parentElement;
        if (!el || seen.has(el) || !n.textContent.trim()) continue;
        seen.add(el);
        const cs = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        if (cs.visibility === 'hidden' || cs.display === 'none' || r.width === 0 || r.height === 0 || +cs.opacity === 0) continue;
        if (el.closest('[aria-hidden="true"]') || el.closest('.sr-only')) continue;
        const fg0 = parse(cs.color); if (!fg0) continue;
        const bg = bgOf(el);
        const fg = over(fg0, bg);
        const L1 = lum(fg), L2 = lum(bg);
        const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
        const px = parseFloat(cs.fontSize); const bold = +cs.fontWeight >= 700;
        const large = px >= 24 || (bold && px >= 18.66);
        rows.push({ text: n.textContent.trim().slice(0, 48), px, ratio: +ratio.toFixed(2), need: large ? 3 : 4.5, color: cs.color, bg: `rgb(${bg.slice(0, 3).map(Math.round).join(',')})` });
      }
      rows.sort((a, b) => a.ratio - b.ratio);
      const KEY = /^(Certified|Not certified|Pass|Fails|Conceptual design only|Ready to design|Not checked yet|Launch loads|Write the brief|Say what the CubeSat|In plain words|Inconclusive|Proven|Mass|Fill|Centre of mass|Smallest gap|Checks|V4 seed|V1 seed|Click a part|Certified first)/;
      const key = {}; for (const r of rows) { const k = r.text.match(KEY)?.[1]; if (k && !(k in key)) key[k] = r; }
      return { measured: rows.length, failing: rows.filter((r) => r.ratio < r.need), lowest: rows.slice(0, 6), key: Object.values(key) };
    });

    const focus = [];
    await p.locator('body').click({ position: { x: 1, y: 1 } }).catch(() => {});
    for (let i = 0; i < TABS; i += 1) {
      await p.keyboard.press('Tab');
      const f = await p.evaluate(() => {
        const el = document.activeElement;
        if (!el || el === document.body) return null;
        const cs = getComputedStyle(el);
        const r = el.getBoundingClientRect();
        const ring = (cs.outlineStyle !== 'none' && parseFloat(cs.outlineWidth) > 0) || (cs.boxShadow && cs.boxShadow !== 'none')
          || !!el.querySelector?.('.pt-ring')   // chart marks draw their focus ring on an SVG circle
          || (el.querySelector?.('.hit') && getComputedStyle(el.querySelector('.hit')).stroke !== 'none');
        const by = el.getAttribute('aria-labelledby');
        const label = (el.getAttribute('aria-label') || (by && document.getElementById(by)?.innerText) || el.labels?.[0]?.innerText || el.innerText || el.getAttribute('title') || el.getAttribute('placeholder') || '').trim().replace(/\s+/g, ' ').slice(0, 40);
        const onScreen = r.bottom > 0 && r.right > 0 && r.left < innerWidth;
        return { tag: el.tagName.toLowerCase(), label, ring, onScreen };
      });
      if (!f) break;
      focus.push(f);
    }
    out.push({ page: path, size: name, hscroll, errors, contrast, focus: { stops: focus.length, noRing: focus.filter((f) => !f.ring), unnamed: focus.filter((f) => !f.label), list: focus.map((f) => `${f.tag}:${f.label}${f.ring ? '' : ' (no ring)'}`) } });
    await ctx.close();
  }
}
await browser.close();
console.log(JSON.stringify(out, null, 1));
