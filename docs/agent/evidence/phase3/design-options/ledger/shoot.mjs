// Screenshots and checks for the ledger direction. Run from this folder:
//   node shoot.mjs http://127.0.0.1:5182
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
const require = createRequire(new URL('../../../../../../frontend/package.json', import.meta.url))  // repo frontend/
const { chromium } = require('playwright')
const url = process.argv[2] ?? 'http://127.0.0.1:5182'
const out = path.dirname(fileURLToPath(import.meta.url))
const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] })
const report = []
async function session(name, vp, fn) {
  const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: 1 })
  const page = await ctx.newPage()
  const errors = []
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type())) errors.push(`${m.type()}: ${m.text()}`) })
  page.on('pageerror', (e) => errors.push('pageerror: ' + e.message))
  page.on('requestfailed', (r) => errors.push('requestfailed: ' + r.url()))
  await page.goto(url, { waitUntil: 'networkidle' })
  await page.waitForSelector('canvas')
  await page.waitForTimeout(1200)
  await fn(page)
  const hscroll = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
  report.push({ name, hscroll, errors })
  await ctx.close()
}
const shot = (page, f, full = false) => page.screenshot({ path: path.join(out, f), fullPage: full })

await session('desktop', { width: 1440, height: 900 }, async (p) => {
  await shot(p, 'desktop-1440x900-certified.png')
  await shot(p, 'desktop-1440x900-certified-full.png', true)
  // failed variant, first failing check is auto selected
  await p.getByRole('button', { name: /v1-s2/ }).first().click()
  await p.waitForTimeout(600)
  await shot(p, 'desktop-1440x900-not-certified-check.png')
  // part from the bom
  await p.getByRole('button', { name: 'CubeSpace CubeWheel CW0162' }).click()
  await p.waitForTimeout(600)
  await shot(p, 'desktop-1440x900-part-selected.png')
  // sort by fill ascending
  await p.getByRole('button', { name: /^Fill/ }).click()
  await p.waitForTimeout(200)
  // keyboard walk: report where focus lands after several tabs
  await p.mouse.click(5, 5)
  const stops = []
  for (let i = 0; i < 14; i++) {
    await p.keyboard.press('Tab')
    stops.push(await p.evaluate(() => {
      const e = document.activeElement
      const cs = getComputedStyle(e)
      return `${e.tagName.toLowerCase()} "${(e.getAttribute('aria-label') || e.textContent || '').trim().slice(0, 36)}" outline=${cs.outlineStyle} ${cs.outlineWidth}`
    }))
  }
  report.push({ name: 'keyboard tab stops', stops })
  // stage keyboard: focus the canvas group and rotate
  await p.locator('.stage-canvas').focus()
  for (let i = 0; i < 6; i++) await p.keyboard.press('ArrowLeft')
  await p.keyboard.press('+')
  await p.waitForTimeout(400)
  await shot(p, 'desktop-1440x900-keyboard-orbit.png')
  await p.keyboard.press('0')
})

await session('phone', { width: 390, height: 844 }, async (p) => {
  await shot(p, 'phone-390x844-top.png')
  await shot(p, 'phone-390x844-full.png', true)
  await p.getByRole('button', { name: /v1-s2/ }).first().click()
  await p.waitForTimeout(500)
  await shot(p, 'phone-390x844-not-certified-full.png', true)
})
await browser.close()
console.log(JSON.stringify(report, null, 2))
