// Records the live test data the vitest suite reads (src/test-data/*.json) from a running V4 API.
// Usage: node e2e/record-test-data.mjs <api-base> <brief.json> <out.json>
//   e.g. node e2e/record-test-data.mjs http://127.0.0.1:8771 ../fixtures/briefs/v4-demo-3u-small-modules.json src/test-data/live-demo-certified.json
// Starts one run (POST /api/v4/runs), follows it with the get_run long-poll until it is done, then saves
// GET /runs/{id}, /compare and /variants/{vid} for every variant, exactly as the API answered.
import fs from 'node:fs';

const [base, briefPath, out] = process.argv.slice(2);
if (!out) { console.error('usage: node e2e/record-test-data.mjs <api-base> <brief.json> <out.json>'); process.exit(2); }
const brief = JSON.parse(fs.readFileSync(briefPath, 'utf8'));
const api = `${base.replace(/\/$/, '')}/api/v4`;

async function j(url, init) {
  const r = await fetch(url, { headers: { 'Content-Type': 'application/json', Accept: 'application/json' }, ...init });
  const body = await r.json();
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status} ${JSON.stringify(body)}`);
  return body;
}

const started = await j(`${api}/runs`, { method: 'POST', body: JSON.stringify({ brief }) });
const id = encodeURIComponent(started.run_id);
let seq = 0;
const t0 = Date.now();
for (;;) {
  const r = await j(`${api}/runs/${id}?since_seq=${seq}&wait_s=20`);
  seq = r.last_seq;
  process.stderr.write(`${((Date.now() - t0) / 1000).toFixed(0)} s ${r.status} last_seq ${seq}\n`);
  if (r.status === 'done' || r.status === 'failed') break;
  if (Date.now() - t0 > 15 * 60 * 1000) throw new Error('the run did not finish in 15 minutes');
}
const run = await j(`${api}/runs/${id}`);
const compare = await j(`${api}/runs/${id}/compare`);
const variants = [];
for (const row of compare.rows) variants.push(await j(`${api}/runs/${id}/variants/${encodeURIComponent(row.variant_id)}`));
const day = new Date().toISOString().slice(0, 10);
fs.writeFileSync(out, `${JSON.stringify({
  _about: `Recorded from the live V4 API (GET /runs/{id}, /compare, /variants/{vid}) on ${day}, run ${started.run_id}, brief ${brief.id}, by e2e/record-test-data.mjs. Test data only.`,
  run, compare, variants,
}, null, 1)}\n`);
console.log(JSON.stringify({ run_id: started.run_id, verdict: run.verdict, best: run.best_variant_id, variants: variants.length }));
