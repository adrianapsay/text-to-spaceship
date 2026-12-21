// node shoot.js '[{"name":"x","q":"style=studio&design=n4-techdemo","w":2400,"h":1500}]'
const { chromium } = require('playwright');
const jobs = JSON.parse(process.argv[2]);
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  for (const j of jobs) {
    const p = await b.newPage({ viewport: { width: j.w || 2400, height: j.h || 1500 } });
    p.on('pageerror', e => console.log(j.name, 'ERROR', String(e).slice(0, 200)));
    await p.goto('http://127.0.0.1:8950/art.html?' + j.q);
    await p.waitForFunction(() => document.title === 'done', null, { timeout: 180000 }).catch(e => console.log(j.name, 'timeout'));
    await p.waitForTimeout(400);
    await p.screenshot({ path: '/home/claude/art/' + (j.dir || 'out') + '/' + j.name + '.png' });
    await p.close(); console.log(j.name);
  }
  await b.close();
})();
