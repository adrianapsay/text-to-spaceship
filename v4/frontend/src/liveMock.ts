// A replayed sample conversation for the live view, served in the browser with no V4 server (?mock). It answers the
// same REST routes the live view reads (activity, get_run, compare, get_variant, get_steps, the live packing lines and
// the parts' STL) from committed recordings: run-20261115-180419-57e7 (test-data/steps-full, answers recorded from the
// V4 service: a 3U imager from small catalog modules, 24.6 % fill, certified) for the run, the variants and every live
// packing line, which are the recorded search improvements replayed on a clock. The agent's calls and reasons are written for the sample; the page labels it as a replay.
// Query: ?mock (start waiting, the agent arrives after 2 s), ?mock=waiting (no agent), ?mock=<seconds> (start that far
// in), &mock_hold (stop the clock there, for screenshots), &mock_speed=<x>.
import type { ActivityLine, LiveLine, LiveOut } from './activity';
import type { CompareRow, CompareVariantsOut, GetRunOut, GetStepsOut, GetVariantOut, Placement, RunEvent, VariantRecord } from './types';
import runJson from './test-data/steps-full/get_run.json';
import compareJson from './test-data/steps-full/compare.json';
import v4Json from './test-data/steps-full/get_variant.v4-s1.json';
import v1Json from './test-data/steps-full/get_variant.v1-s1.json';
import s4Json from './test-data/steps-full/get_steps.v4-s1.json';
import s1Json from './test-data/steps-full/get_steps.v1-s1.json';

const RUN = runJson as unknown as GetRunOut;
const RUN_ID = RUN.run_id;
const BRIEF = {
  title: '3U imager built from small catalog modules',
  mission_summary: 'A 3U Earth-imaging demonstrator with a compact camera, one reaction wheel, a flight computer, a GNSS receiver and a UHF radio, all small catalog modules.',
  form_factor: '3U',
};

/** The two variants of the sample with recorded steps, packed one after the other: [start, packed, verdict] in s. */
interface Plan { vid: string; get: GetVariantOut; steps: GetStepsOut; start: number; packed: number; verdict: number }
export const PLAN: Plan[] = [
  { vid: 'v1-s1', get: v1Json as unknown as GetVariantOut, steps: s1Json as unknown as GetStepsOut, start: 6, packed: 13, verdict: 13.6 },
  { vid: 'v4-s1', get: v4Json as unknown as GetVariantOut, steps: s4Json as unknown as GetStepsOut, start: 14.5, packed: 30, verdict: 30.6 },
];
const RUN_START = 4; const RUN_DONE = 31.2;

/** The live packing lines of one variant, from its recorded search: one line per improvement of the best layout, the
 * exact recorded poses, the parts whose box changed since the line before, and the recorded note. */
export function liveLinesOf(steps: GetStepsOut, packedIds: string[]): LiveLine[] {
  const imps = steps.search.improvements;
  let prev: Record<string, Placement> = {};
  return imps.map((imp) => {
    const poses = imp.poses as Record<string, Placement>;
    const moved = Object.keys(poses).filter((id) => {
      const a = prev[id]; const b = poses[id];
      return !a || a.world_min_mm.some((x, i) => Math.abs(x - b.world_min_mm[i]) > 0.05) || a.orient !== b.orient;
    });
    prev = poses;
    return {
      k: imp.index, evals: imp.evals, evals_budget: steps.budget_evals ?? steps.search.evals_total,
      placed: imp.placed.length, total: packedIds.length, placements: Object.values(poses),
      unplaced: packedIds.filter((id) => !poses[id]), moved, note: imp.note,
    };
  });
}

interface Scripted { at: number; line: Omit<ActivityLine, 'seq' | 'ts'> }
const call = (at: number, op: string, o: Partial<ActivityLine> = {}): Scripted => ({
  at, line: { via: 'mcp', op, phase: 'end', run_id: RUN_ID, variant_id: null, reason: null, args: {}, ok: true, summary: null, error: null, ms: 40, ...o },
});
const poll = (at: number, since: number): Scripted => call(at, 'get_run', { args: { run_id: RUN_ID, since_seq: since, wait_s: 20 }, summary: 'The run is still packing.', ms: 900 });

/** The agent's side of the sample conversation. */
export const SCRIPT: Scripted[] = [
  call(2, 'validate_brief', {
    run_id: null, args: { brief: BRIEF }, ms: 85,
    reason: 'Checking the brief is complete before spending any packing time on it.',
    summary: 'The brief is valid. It asks for a 3U CubeSat with 5 packed parts and an external antenna.',
  }),
  call(4, 'start_run', {
    phase: 'begin', run_id: null, args: { brief: BRIEF }, ok: null, ms: null,
    reason: 'Packing the camera, the wheel and the three boards in a 3U frame, to see whether a layout keeps the centre of mass inside the CDS box.',
  }),
  call(5.4, 'start_run', {
    args: { brief: BRIEF }, ms: 1400,
    reason: 'Packing the camera, the wheel and the three boards in a 3U frame, to see whether a layout keeps the centre of mass inside the CDS box.',
    summary: `Started run ${RUN_ID}, 2 layouts packing in a 3U frame.`,
  }),
  poll(8, 3), poll(10.5, 3), poll(13.8, 3), poll(17, 16), poll(20.5, 16), poll(24, 16), poll(27.5, 16), poll(31.4, 16),
  call(33, 'compare_variants', {
    args: { run_id: RUN_ID }, ms: 30, reason: 'Ranking the two layouts to pick the one to show you.',
    summary: 'Layout v4-s1 passes all 9 checks and ranks first; v1-s1 passes 6 of 9.',
  }),
  call(35, 'certify_layout', {
    variant_id: 'v4-s1', args: { run_id: RUN_ID, variant_id: 'v4-s1' }, ms: 60,
    reason: 'Re-running the certifier on the winning layout on its own before I report it.',
    summary: 'Layout v4-s1 passes all 9 checks.',
  }),
];

export interface MockOpts { offset: number; hold: boolean; speed: number; waiting: boolean }
export function mockOptsFromSearch(search: string): MockOpts | null {
  const q = new URLSearchParams(search);
  if (!q.has('mock')) return null;
  const m = q.get('mock') ?? '';
  const n = Number(m);
  return {
    waiting: m === 'waiting', offset: m && Number.isFinite(n) ? n : 0, hold: q.has('mock_hold'),
    speed: Math.max(0.1, Number(q.get('mock_speed') ?? '1') || 1),
  };
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const isoAt = (t0: number, s: number) => new Date(t0 + s * 1000).toISOString();

/** A clock-driven copy of the sample's server. now() is the sample's time in seconds. */
export function mockServer(opts: MockOpts, wallNow: () => number = () => Date.now()) {
  const t0 = wallNow() - opts.offset * 1000;
  let held: number | null = opts.hold ? opts.offset : null;
  const now = () => (held != null ? held : ((wallNow() - t0) / 1000) * opts.speed);
  const lines = new Map(PLAN.map((p) => [p.vid, liveLinesOf(p.steps, p.get.parts.filter((x) => x.role === 'packed').map((x) => x.part_id))]));
  /** When line i of a variant appears: spread over its packing time, the first soon after it starts. */
  const lineAt = (p: Plan, i: number, n: number) => p.start + 0.6 + (i / Math.max(1, n - 1)) * (p.packed - p.start - 1.2);

  // the run's own events, for the two variants, at sample times
  const keep = new Set(PLAN.map((p) => p.vid));
  const events: { at: number; e: RunEvent }[] = [];
  for (const e of RUN.events) {
    if (e.variant_id && !keep.has(e.variant_id)) continue;
    const p = PLAN.find((x) => x.vid === e.variant_id);
    let at = RUN_START;
    if (p) at = e.kind === 'variant.packed' ? p.packed : p.packed + (e.kind === 'certify.verdict' ? p.verdict - p.packed : 0.3);
    else if (e.stage === 'certify' || e.stage === 'output') at = RUN_DONE;
    let summary = e.summary;
    if (e.kind === 'note' && /Run finished/.test(summary)) summary = 'Run finished with 1 of 2 variants certified; the best is v4-s1.';
    events.push({ at, e: { ...e, summary } });
  }
  events.sort((a, b) => a.at - b.at);

  const statusOf = (p: Plan, t: number): VariantRecord['status'] => (t < p.start ? 'queued' : t < p.packed ? 'packing' : t < p.verdict ? 'certifying' : 'done');
  const variantAt = (p: Plan, t: number): GetVariantOut => {
    const st = statusOf(p, t);
    if (st === 'done') return p.get;
    const v = p.get.variant;
    return { ...p.get, variant: { ...v, status: st, verdict: 'not_checked_yet', certified: false, checks: [], failures: [], checks_passed: 0, metrics: st === 'certifying' ? v.metrics : null, placements: st === 'certifying' ? v.placements : [], unplaced: [], pairs: [], levels: {}, violations: [], evals_used: null } };
  };
  const rowAt = (r: CompareRow, t: number): CompareRow => {
    const p = PLAN.find((x) => x.vid === r.variant_id)!;
    const st = statusOf(p, t);
    return st === 'done' ? r : { ...r, status: st, verdict: 'not_checked_yet', certified: false, checks_passed: 0, fill_pct: null, mass_kg: null, com_offset_mm: null, min_clearance_mm: null };
  };
  const runAt = (t: number): GetRunOut => {
    const shown = events.filter((x) => x.at <= t).map((x, i) => ({ ...x.e, seq: i + 1, ts: isoAt(t0, x.at) }));
    return { run_id: RUN_ID, status: t < RUN_DONE ? 'running' : 'done', verdict: t < RUN_DONE ? 'not_checked_yet' : 'certified', brief_rev: 1, best_variant_id: t < RUN_DONE ? null : 'v4-s1', events: shown, last_seq: shown.length };
  };
  const activityAt = (t: number): ActivityLine[] => (opts.waiting ? [] : SCRIPT.filter((s) => s.at <= t).map((s, i) => ({ ...s.line, seq: i + 1, ts: isoAt(t0, s.at) })));
  const liveAt = (p: Plan, t: number): LiveOut => {
    const ls = lines.get(p.vid) ?? [];
    return { items: ls.filter((_, i) => lineAt(p, i, ls.length) <= t), done: t >= p.packed };
  };

  const wait = async (ready: () => boolean, waitS: number) => {
    const end = Date.now() + Math.min(waitS, 1.2) * 1000;
    while (!ready() && Date.now() < end) await new Promise((r) => setTimeout(r, 120));
  };

  async function handle(url: string): Promise<Response | null> {
    const u = new URL(url, 'http://mock.local');
    const path = u.pathname; const q = u.searchParams;
    const waitS = Number(q.get('wait_s') ?? '0') || 0;
    if (path === '/api/v4/activity') {
      const since = q.has('since_seq') ? Number(q.get('since_seq')) : null;
      const limit = Number(q.get('limit') ?? '200') || 200;
      if (since != null) await wait(() => activityAt(now()).length > since, waitS);
      const all = activityAt(now());
      const items = since == null ? all.slice(-limit) : all.filter((l) => l.seq > since).slice(0, limit);
      return json({ items, last_seq: all.length });
    }
    const m = /^\/api\/v4\/runs\/([^/]+)(\/.*)?$/.exec(path);
    if (!m) {
      return path.startsWith('/api/') ? json({ error: { code: 'unknown_run', message: 'The replayed sample serves only its own run.' } }, 404) : null;
    }
    if (decodeURIComponent(m[1]) !== RUN_ID) return json({ error: { code: 'unknown_run', message: `No run named ${m[1]} in the replayed sample.` } }, 404);
    const rest = m[2] ?? '';
    if (!rest) {
      const since = q.has('since_seq') ? Number(q.get('since_seq')) : null;
      if (since != null) await wait(() => runAt(now()).last_seq > since || runAt(now()).status === 'done', waitS);
      return json(runAt(now()));
    }
    if (rest === '/compare') {
      const c = compareJson as unknown as CompareVariantsOut;
      return json({ ...c, rows: c.rows.filter((r) => keep.has(r.variant_id)).map((r) => rowAt(r, now())) } satisfies CompareVariantsOut);
    }
    const vm = /^\/variants\/([^/]+)(\/.*)?$/.exec(rest);
    const p = vm ? PLAN.find((x) => x.vid === decodeURIComponent(vm[1])) : undefined;
    if (!vm || !p) return json({ error: { code: 'unknown_variant', message: 'No such variant in the replayed sample.' } }, 404);
    const sub = vm[2] ?? '';
    if (!sub) return json(variantAt(p, now()));
    if (sub === '/steps') return json(statusOf(p, now()) === 'done' ? p.steps : { ...p.steps, available: false, reason: 'The variant is still packing.' });
    if (sub === '/live') {
      const sinceK = Number(q.get('since_k') ?? '0') || 0;
      await wait(() => liveAt(p, now()).items.some((l) => l.k > sinceK) || liveAt(p, now()).done, waitS);
      const r = liveAt(p, now());
      return json({ items: r.items.filter((l) => l.k > sinceK), done: r.done } satisfies LiveOut);
    }
    return json({ error: { code: 'not_ready', message: 'The replayed sample does not serve this.' } }, 404);
  }

  return { now, handle, hold: (t: number | null) => { held = t; } };
}

/** Puts the sample server in front of fetch for /api/v4 URLs (the rest goes to the network as usual). */
export function installMock(opts: MockOpts): void {
  const real = globalThis.fetch.bind(globalThis);
  const server = mockServer(opts);
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.toString() : input.url;
    if (url.includes('/api/v4/')) { const r = await server.handle(url); if (r) return r; }
    return real(input, init);
  }) as typeof fetch;
}
