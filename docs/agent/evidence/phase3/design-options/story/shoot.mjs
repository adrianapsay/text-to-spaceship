// Screenshots + console and overflow check for the Run story. Usage: node shoot.mjs <outdir>
import { createRequire } from "node:module";
// Playwright from the repo's v4/frontend (this script first ran from the v4-design-story worktree)
const { chromium } = createRequire(new URL("../../../../../../v4/frontend/package.json", import.meta.url))("@playwright/test");
const out = process.argv[2];
const url = "http://127.0.0.1:5183/";
const browser = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
const logs = [];
async function run(name, vp, steps) {
  const ctx = await browser.newContext({ viewport: vp, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  page.on("console", (m) => { if (["error", "warning"].includes(m.type())) logs.push(`${name} ${m.type()} ${m.text()}`); });
  page.on("pageerror", (e) => logs.push(`${name} pageerror ${e.message}`));
  page.on("requestfailed", (r) => logs.push(`${name} requestfailed ${r.url()}`));
  await page.goto(url); await page.waitForSelector("canvas"); await page.waitForTimeout(1500);
  await steps(page);
  const hs = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  logs.push(`${name} horizontal overflow px ${hs}`);
  await ctx.close();
}
await run("desktop", { width: 1440, height: 900 }, async (p) => {
  await p.screenshot({ path: `${out}/desktop-verdict.png` });
  await p.getByRole("button", { name: /Minimum part gap|Parts keep their minimum gap/ }).first().click().catch(() => {});
  await p.getByRole("button", { name: /v1-s2/ }).click(); await p.waitForTimeout(600);
  await p.getByRole("button", { name: /Parts keep their minimum gap/ }).click(); await p.waitForTimeout(800);
  await p.screenshot({ path: `${out}/desktop-failed-check.png` });
  await p.getByRole("button", { name: /v4-s1/ }).click(); await p.waitForTimeout(500);
  await p.getByRole("button", { name: /Dragonfly Aerospace Gecko/ }).first().click(); await p.waitForTimeout(800);
  await p.screenshot({ path: `${out}/desktop-part.png` });
  await p.keyboard.press("Tab"); await p.screenshot({ path: `${out}/desktop-focus.png` });
  await p.screenshot({ path: `${out}/desktop-full.png`, fullPage: true });
});
await run("phone", { width: 390, height: 844 }, async (p) => {
  await p.screenshot({ path: `${out}/phone-verdict.png` });
  await p.screenshot({ path: `${out}/phone-full.png`, fullPage: true });
  await p.getByRole("button", { name: /v1-s2/ }).click();
  await p.getByRole("button", { name: /Parts keep their minimum gap/ }).click(); await p.waitForTimeout(500);
  await p.locator(".crow[aria-pressed=true]").scrollIntoViewIfNeeded();
  await p.screenshot({ path: `${out}/phone-check.png` });
});
await browser.close();
console.log(logs.join("\n"));
