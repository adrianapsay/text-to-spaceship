// Saves one frame of the demo video as the page's poster image.  node poster.mjs <video path from repo root> <seconds> [out]
import { chromium } from 'playwright-core';
import { writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { serve } from './serve.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const repo = resolve(here, '..', '..', '..');
const [video = 'docs/agent/evidence/phase3/story/demo.webm', at = '20', outArg] = process.argv.slice(2);
const out = outArg || join(here, '..', 'assets', 'demo-poster.webp');
const port = Number(process.env.T2S_SITE_PORT || 8791);
const server = await serve(repo, port);
const browser = await chromium.launch({ executablePath: process.env.PW_CHROMIUM || undefined });
try {
  const page = await browser.newPage();
  // A video only paints after it has played: play it, then seek to the frame and draw it.
  await page.goto(`http://127.0.0.1:${port}/v4/site/tools/render.html`);
  const data = await page.evaluate(async ({ src, t }) => {
    const v = document.createElement('video');
    v.muted = true; v.src = src; document.body.appendChild(v);
    await new Promise((ok, no) => { v.onloadeddata = ok; v.onerror = () => no(new Error('video failed to load')); });
    // Drawing a paused, seeked video gives a blank frame in headless Chromium, so draw while it plays.
    v.playbackRate = 4;
    await v.play();
    await new Promise((ok) => { const tick = () => (v.currentTime >= t ? ok() : setTimeout(tick, 20)); tick(); });
    v.pause();
    const c = document.createElement('canvas'); c.width = v.videoWidth; c.height = v.videoHeight;
    c.getContext('2d').drawImage(v, 0, 0);
    return c.toDataURL('image/webp', 0.85);
  }, { src: `/${video}`, t: Number(at) });
  writeFileSync(out, Buffer.from(data.split(',')[1], 'base64'));
  console.log(`poster from ${video} at ${at} s written to ${out}`);
} finally {
  await browser.close(); server.close();
}
