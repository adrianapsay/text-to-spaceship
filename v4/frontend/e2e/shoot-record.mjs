// Screenshots and checks of a run record page (t2s_v4.buildlog) at desktop 1440 x 900 and phone 390 x 844.
// Usage: node e2e/shoot-record.mjs <page-url> <out-dir>
//   <page-url> is the served index.html, e.g. http://127.0.0.1:8783/docs/agent/evidence/phase4/smooth/index.html
// Writes <name>-top.png, <name>-full.png (the first tab), <name>-tab-<tab>.png per tab and one viewport shot per section, and prints a JSON report: sideways scroll,
// console messages, requests that left the page's origin, whether an event link opens the event table, where focus
// lands after three Tabs, and whether the part picker isolates a part. Honours PW_CHROMIUM (a Chromium binary).
import { chromium } from '@playwright/test';
import fs from 'node:fs';

const [url, out] = process.argv.slice(2);
if (!out) { console.error('usage: node e2e/shoot-record.mjs <page-url> <out-dir>'); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const browser = await chromium.launch(process.env.PW_CHROMIUM ? { executablePath: process.env.PW_CHROMIUM } : {});
const origin = new URL(url).origin;
const SECTIONS = [['timeline', '#timeline'], ['decided', '#decided'], ['variants', '#variants'], ['steps', '#steps'],
  ['issues', '#issues'], ['latest', '#latest'], ['parts', '#parts']];
const report = {};
for (const [name, width, height] of [['desktop', 1440, 900], ['phone', 390, 844]]) {
  const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: name === 'phone' ? 2 : 1 });
  const p = await ctx.newPage();
  const consoleMsgs = [];
  const offsite = [];
  p.on('console', (m) => { if (m.type() === 'error' || m.type() === 'warning') consoleMsgs.push(m.text()); });
  p.on('pageerror', (e) => consoleMsgs.push(`pageerror: ${e.message}`));
  p.on('request', (r) => { const u = r.url(); if (!u.startsWith(origin) && !u.startsWith('data:')) offsite.push(u); });
  await p.goto(url, { waitUntil: 'load' });
  await p.waitForTimeout(400);
  await p.screenshot({ path: `${out}/${name}-top.png` });
  await p.screenshot({ path: `${out}/${name}-full.png`, fullPage: true });
  const overflow = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  const fontLoaded = await p.evaluate(() => document.fonts.check("700 40px 'T2S Archivo'"));
  // The record shows one tab at a time (The process, Issue log, Latest layout, Parts): open the tab that holds a section
  // before scrolling to it, and shoot the top of each tab.
  const openTab = (sel) => p.evaluate((s) => {
    const el = document.querySelector(s); const pane = el?.closest('.pane[data-pane]');
    if (pane) document.querySelector(`.tabs a[data-tab="${pane.getAttribute('data-pane')}"]`)?.click();
  }, sel);
  for (const tab of ['process', 'issues', 'latest', 'parts']) {
    const t = await p.$(`.tabs a[data-tab="${tab}"]`);
    if (!t) continue;
    await t.click();
    await p.evaluate(() => document.querySelector('.tabs').scrollIntoView({ block: 'start' }));
    await p.waitForTimeout(150);
    await p.screenshot({ path: `${out}/${name}-tab-${tab}.png` });
  }
  for (const [sec, sel] of SECTIONS) {
    if (await p.$(sel)) {
      await openTab(sel);
      await p.evaluate((s) => document.querySelector(s).scrollIntoView({ block: 'start' }), sel);
      await p.waitForTimeout(150);
      await p.screenshot({ path: `${out}/${name}-${sec}.png` });
    }
  }
  // the part picker isolates one part
  let picker = null;
  const btn = await p.$('#latest button.pk[data-part]:not([data-part=""])');
  if (btn) {
    await openTab('#latest');
    await p.evaluate(() => document.querySelector('#latest').scrollIntoView({ block: 'start' }));
    await btn.click();
    await p.waitForTimeout(300);
    picker = await p.evaluate(() => ({ picking: document.getElementById('latest').classList.contains('picking'),
      on: document.querySelectorAll('#latest .pick-target .part.on').length }));
    await p.screenshot({ path: `${out}/${name}-latest-picked.png` });
    await p.click('#latest button.pk[data-part=""]');
  }
  // an event link opens the event table
  let opened = null;
  await openTab('#issues');
  const link = await p.$('#issues a.seq') || await p.$('a.seq');
  if (link) {
    await link.click();
    await p.waitForTimeout(400);
    opened = await p.evaluate(() => document.getElementById('events-d').open && !document.getElementById('events-d').closest('.pane').hidden);
  }
  // keyboard focus
  await p.goto(url, { waitUntil: 'load' });
  for (let i = 0; i < 3; i++) await p.keyboard.press('Tab');
  const focus = await p.evaluate(() => {
    const a = document.activeElement;
    if (!a) return null;
    const s = getComputedStyle(a);
    return { tag: a.tagName, text: (a.textContent || '').trim().slice(0, 40), outline: `${s.outlineStyle} ${s.outlineWidth} ${s.outlineColor}` };
  });
  if (name === 'desktop') await p.screenshot({ path: `${out}/${name}-keyboard-focus.png` });
  const tabsWork = await p.evaluate(() => {
    const a = document.querySelector('.tabs a[data-tab="parts"]'); a.click();
    const shown = [...document.querySelectorAll('.pane[data-pane]')].filter((x) => !x.hidden).map((x) => x.getAttribute('data-pane'));
    return { shown, hash: location.hash, selected: a.getAttribute('aria-selected') };
  });
  report[name] = { tabs: tabsWork, overflow_px: overflow, console: consoleMsgs, offsite_requests: offsite, font_loaded: fontLoaded,
    event_link_opens_table: opened, part_picker: picker, focus_after_3_tabs: focus };
  await ctx.close();
}
await browser.close();
console.log(JSON.stringify(report, null, 1));
