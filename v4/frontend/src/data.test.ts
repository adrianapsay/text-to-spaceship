import { describe, expect, it } from 'vitest';
import run from '../../fixtures/run-sample/run.json';
import variants from '../../fixtures/run-sample/variants.json';
import compare from '../../fixtures/run-sample/compare.json';
import eventsRaw from '../../fixtures/run-sample/events.jsonl?raw';
import type { CompareVariantsOut, GetRunOut, GetVariantOut, RunEvent, RunRecord, VariantRecord } from './types';
import { CHECK_NAMES, HONESTY_LABELS, NOT_CHECKED_YET_BASE } from './types';
import { LoadError, certifyVariant, eventSpanS, fromFixture, getBom, loadFixture, loadLive, sourceFromSearch } from './data';

const R = run as unknown as RunRecord;
const V = variants as unknown as VariantRecord[];
const C = compare as unknown as CompareVariantsOut;
const E = eventsRaw.split('\n').filter((l) => l.trim()).map((l) => JSON.parse(l) as RunEvent);

// A fake V4 server: the same answers api.py gives, built from the fixture.
function fakeServer(over: Record<string, () => Response> = {}) {
  const calls: { url: string; method: string }[] = [];
  const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { 'content-type': 'application/json' } });
  const getRun: GetRunOut = { run_id: R.run_id, status: 'done', verdict: R.verdict, brief_rev: 1, best_variant_id: R.best_variant_id ?? null, events: E, last_seq: E.length };
  const fetchImpl = async (url: string, init?: RequestInit) => {
    calls.push({ url, method: init?.method ?? 'GET' });
    if (over[url]) return over[url]();
    const base = `/api/v4/runs/${R.run_id}`;
    if (url === base) return json(getRun);
    if (url === `${base}/compare`) return json(C);
    const m = url.match(/\/variants\/([^/]+)(\/.*)?$/);
    const v = m && V.find((x) => x.variant_id === m[1]);
    if (v && !m![2]) {
      return json({ run_id: R.run_id, brief_rev: 1, stale: false, variant: v, parts: R.parts, envelope: R.envelope, labels: [...HONESTY_LABELS] } satisfies GetVariantOut);
    }
    if (v && m![2] === '/certify') return json({ certified: v.certified, checks_passed: v.checks_passed, checks_total: v.checks_total, checks: v.checks, failures: v.failures, idealized_parts: [] });
    if (v && m![2] === '/outputs/bom') return json({ run_id: R.run_id, variant_id: v.variant_id, kind: 'bom', rows: v.bom });
    return json({ error: { code: 'unknown_run', message: `No run named ${url}.` } }, 404);
  };
  return { fetchImpl, calls };
}

describe('source selection', () => {
  it('uses the fixture by default and the API with ?run=', () => {
    expect(sourceFromSearch('')).toEqual({ kind: 'fixture' });
    expect(sourceFromSearch('?variant=v4-s3')).toEqual({ kind: 'fixture' });
    expect(sourceFromSearch('?run=run-1')).toEqual({ kind: 'live', runId: 'run-1' });
    expect(sourceFromSearch('?run=%20')).toEqual({ kind: 'fixture' });
  });
});

describe('fixture mapping', () => {
  it('mirrors the contract: every variant carries the fields contract.py requires', () => {
    for (const v of V) {
      for (const k of ['variant_id', 'run_id', 'brief_rev', 'packer', 'seed', 'form_factor', 'status', 'verdict', 'certified',
        'checks_passed', 'checks_total', 'checks', 'failures', 'metrics', 'placements', 'unplaced', 'pairs', 'levels',
        'violations', 'budget_evals', 'bom']) expect(v, `${v.variant_id}.${k}`).toHaveProperty(k);
      // a CubeSat fixture: every check name except container, which only a custom-container brief requires
      expect(v.checks.map((c) => c.check).sort()).toEqual(CHECK_NAMES.filter((c) => c !== 'container').sort());
      expect(v.checks_passed).toBe(v.checks.filter((c) => c.passed).length);
      expect(v.certified).toBe(v.verdict === 'certified');
    }
    expect(R.labels).toEqual([...HONESTY_LABELS]);
  });

  it('maps run, variants, compare and events to one RunView', async () => {
    const view = await loadFixture();
    expect(view.sample).toBe(true);
    expect(view.title).toBe('3U Earth imager with three reaction wheels');
    expect(view.bestVariantId).toBe(R.best_variant_id); // v1-s1 since the parity branch regenerated the fixture
    expect(Object.keys(view.variants).sort()).toEqual(V.map((v) => v.variant_id).sort());
    expect(view.rows.map((r) => r.variant_id)).toEqual(C.rows.map((r) => r.variant_id));
    expect(view.events).toHaveLength(70);
    expect(view.notCheckedYetComplete).toBe(true);
    expect(view.notCheckedYet.slice(0, 7)).toEqual([...NOT_CHECKED_YET_BASE]);
    expect(view.notCheckedYet.length).toBeGreaterThan(7);
    expect(view.variants['v4-s3'].envelope.form_factor).toBe('3U');
    expect(view).toEqual(fromFixture({ run: R, variants: V, compare: C, events: E }));
  });
});

describe('live mapping', () => {
  it('loads a run through GET /runs/{id}, /compare and /variants/{vid}', async () => {
    const { fetchImpl, calls } = fakeServer();
    const view = await loadLive(R.run_id, fetchImpl);
    expect(calls.map((c) => c.url)).toEqual(expect.arrayContaining([
      `/api/v4/runs/${R.run_id}`, `/api/v4/runs/${R.run_id}/compare`, `/api/v4/runs/${R.run_id}/variants/v4-s3`,
    ]));
    expect(calls.every((c) => c.method === 'GET')).toBe(true);
    expect(view.source).toEqual({ kind: 'live', runId: R.run_id });
    expect(view.sample).toBe(false);
    expect(view.title).toBe('Brief fixture-3u-earth-imager');
    expect(view.parts.map((p) => p.part_id)).toEqual(R.parts.map((p) => p.part_id));
    expect(view.variants['v1-s2'].record.failures).toEqual(V.find((v) => v.variant_id === 'v1-s2')!.failures);
    // The API does not serve the run's own extra lines yet: base list, flagged as incomplete.
    expect(view.notCheckedYet).toEqual([...NOT_CHECKED_YET_BASE]);
    expect(view.notCheckedYetComplete).toBe(false);
    expect(view.labels).toEqual([...HONESTY_LABELS]);
    expect(view.wallS).toBeCloseTo(eventSpanS(E)!, 6);
  });

  it('turns an API error payload into a plain LoadError', async () => {
    const { fetchImpl } = fakeServer();
    await expect(loadLive('nope', fetchImpl)).rejects.toThrow(LoadError);
    await expect(loadLive('nope', fetchImpl)).rejects.toThrow('No run named /api/v4/runs/nope.');
  });

  it('says plainly when the one-variant route is missing or the proxy gets no answer', async () => {
    const vUrl = `/api/v4/runs/${R.run_id}/variants/v4-s1`;
    const { fetchImpl } = fakeServer({ [vUrl]: () => new Response('Not Found', { status: 404 }) });
    await expect(loadLive(R.run_id, fetchImpl)).rejects.toThrow(/no GET route for one variant/);
    const proxy = fakeServer({ [`/api/v4/runs/${R.run_id}`]: () => new Response('', { status: 500 }) });
    await expect(loadLive(R.run_id, proxy.fetchImpl)).rejects.toThrow(/not answering.*port 8769/);
  });

  it('says when the server is not running', async () => {
    const down = async () => { throw new TypeError('fetch failed'); };
    await expect(loadLive('x', down)).rejects.toThrow(/did not answer.*8769/);
  });

  it('certifies with POST and reads the BOM from the outputs route', async () => {
    const { fetchImpl, calls } = fakeServer();
    const out = await certifyVariant(R.run_id, 'v4-s3', fetchImpl);
    expect(out.certified).toBe(false);
    expect(calls.at(-1)).toEqual({ url: `/api/v4/runs/${R.run_id}/variants/v4-s3/certify`, method: 'POST' });
    const view = await loadLive(R.run_id, fetchImpl);
    const bom = await getBom(view, 'v4-s1', fetchImpl);
    expect(calls.at(-1)!.url).toBe(`/api/v4/runs/${R.run_id}/variants/v4-s1/outputs/bom`);
    expect(bom).toEqual(V[0].bom);
  });

  it('measures wall time from the event log', () => {
    expect(eventSpanS([])).toBeNull();
    expect(eventSpanS(E)).toBeGreaterThan(200);
  });
});
