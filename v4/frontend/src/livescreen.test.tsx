// The live view (live view contract, section 3): the window onto the conversation with the person's own agent. Its
// feeds' helpers, which run it pins, how the conversation reads (begin and end merged, get_run polls collapsed, the
// agent's reason in its own words), the model advancing with the packer's live lines, the waiting state and the offer
// of the story once the run is done. The run, its variants and every live line come from the recorded steps fixture,
// served by the replayed sample (liveMock.ts, test-data/steps-full) on a held clock.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import {
  activityUrl, callSentence, callsOf, cliCode, followActivity, followLive, layoutName, liveUrl, mcpCode, mergeActivity, momentsOf,
  pinnedRun, plainNote, sessionCalls, statusText, tokenize, type ActivityLine,
} from './activity';
import { BROWSER_HEADERS, followRun, loadLive, screenFromSearch, type RunView } from './data';
import { LiveView, MCP_ADD, CLI_RUN, describeMoment, runChanges } from './LiveScreen';
import { stageFor } from './liveScene';
import { PLAN, SCRIPT, liveLinesOf, mockServer } from './liveMock';
import type { GetRunOut } from './types';

const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');
const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { 'content-type': 'application/json' } });
const RUN_ID = 'run-20261115-180419-57e7';

let seq = 0;
const line = (o: Partial<ActivityLine>): ActivityLine => ({
  seq: (seq += 1), ts: `2026-11-15T21:00:${String(seq).padStart(2, '0')}.000Z`, via: 'mcp', op: 'get_run', phase: 'end', run_id: RUN_ID,
  variant_id: null, reason: null, args: {}, ok: true, summary: null, error: null, ms: 10, ...o,
});

/** The replayed sample at time t (seconds), held there. */
function sampleAt(t: number) {
  const srv = mockServer({ offset: t, hold: true, speed: 1, waiting: false }, () => Date.parse('2026-11-15T21:00:00Z'));
  const fetchImpl = async (url: string) => (await srv.handle(url)) ?? json({}, 404);
  return { srv, fetchImpl };
}
async function viewAt(t: number): Promise<{ view: RunView; items: ActivityLine[]; fetchImpl: (u: string) => Promise<Response> }> {
  const { fetchImpl } = sampleAt(t);
  const view = await loadLive(RUN_ID, fetchImpl);
  const items = (await (await fetchImpl('/api/v4/activity?wait_s=0&limit=200')).json() as { items: ActivityLine[] }).items;
  return { view, items, fetchImpl };
}
const linesOf = (vid: string) => {
  const p = PLAN.find((x) => x.vid === vid)!;
  return liveLinesOf(p.steps, p.get.parts.filter((x) => x.role === 'packed').map((x) => x.part_id));
};

describe('routes', () => {
  it('opens the live view with no query, and a run, the sample or a variant otherwise', () => {
    expect(screenFromSearch('')).toBe('live');
    expect(screenFromSearch('?run=run-1')).toBe('run');
    expect(screenFromSearch('?sample')).toBe('run');
    expect(screenFromSearch('?variant=v4-s1')).toBe('run');
    expect(screenFromSearch('?run=%20')).toBe('live');
    expect(screenFromSearch('?mock')).toBe('live');
  });
});

describe('the feeds', () => {
  it('asks for the activity feed and the live lines as the contract words them, as the browser', async () => {
    expect(activityUrl(null, 0)).toBe('/api/v4/activity?wait_s=0&limit=200');
    expect(activityUrl(12, 99)).toBe('/api/v4/activity?since_seq=12&wait_s=30&limit=200');
    expect(liveUrl('r 1', 'v4-s1', 3, 20)).toBe('/api/v4/runs/r%201/variants/v4-s1/live?since_k=3&wait_s=20');
    const seen: { url: string; headers: Record<string, string> }[] = [];
    const ctl = new AbortController();
    const got: number[][] = [];
    await followActivity((items) => { got.push(items.map((l) => l.seq)); if (got.length === 2) ctl.abort(); }, {
      signal: ctl.signal, waitS: 25,
      fetchImpl: async (url, init) => {
        seen.push({ url, headers: init?.headers as Record<string, string> });
        return json(url.includes('since_seq') ? { items: [line({ seq: 8 })], last_seq: 8 } : { items: [line({ seq: 6 }), line({ seq: 7 })], last_seq: 7 });
      },
    });
    expect(got).toEqual([[6, 7], [8]]);
    expect(seen[0].url).toBe('/api/v4/activity?wait_s=0&limit=200');
    expect(seen[1].url).toBe('/api/v4/activity?since_seq=7&wait_s=25&limit=200');
    for (const s of seen) expect(s.headers['X-T2S-Client']).toBe('browser');
    expect(BROWSER_HEADERS['X-T2S-Client']).toBe('browser');
  });
  it('follows a variant\'s live lines from the last k it has, until the variant is done', async () => {
    const urls: string[] = [];
    const answers = [{ items: [{ k: 1 }, { k: 2 }], done: false }, { items: [{ k: 3 }], done: true }];
    const got: number[] = []; let doneSeen = false;
    await followLive('r1', 'v4-s1', (ls, done) => { got.push(...ls.map((l) => l.k)); doneSeen = done; }, {
      fetchImpl: async (url) => { urls.push(url); return json(answers[urls.length - 1]); },
    });
    expect(got).toEqual([1, 2, 3]);
    expect(doneSeen).toBe(true);
    expect(urls[1]).toContain('since_k=2');
  });
  it('merges feed lines by seq, oldest first', () => {
    const a = [line({ seq: 1 }), line({ seq: 2 })];
    expect(mergeActivity(a, [line({ seq: 2 }), line({ seq: 3 })]).map((l) => l.seq)).toEqual([1, 2, 3]);
  });
  it('reloads a followed run on each new event and stops when the run is done', async () => {
    const run = (status: GetRunOut['status'], n: number): GetRunOut => ({
      run_id: 'r1', status, verdict: status === 'done' ? 'no_certified_layout' : 'not_checked_yet', brief_rev: 1, best_variant_id: null,
      events: Array.from({ length: n }, (_, i) => ({ seq: i + 1, ts: '2026-11-15T00:00:00Z', run_id: 'r1', brief_rev: 1, stage: 'brief', kind: 'note', actor: { role: 'system', who: 't' }, summary: `e${i + 1}`, data: {}, evidence: [], wall_s: 0 })),
      last_seq: n,
    });
    const answers = [run('running', 1), run('running', 2), run('done', 3)];
    let i = 0;
    const polls: string[] = [];
    const fetchImpl = async (url: string) => {
      if (url.endsWith('/compare')) return json({ run_id: 'r1', brief_rev: 1, rows: [] });
      if (url.includes('since_seq')) { polls.push(url); i += 1; return json(answers[Math.min(i, 2)]); }
      return json(answers[Math.min(i, 2)]);
    };
    const views: string[] = [];
    const last = await followRun('r1', (v) => views.push(`${v.status}:${v.events.length}`), { fetchImpl, waitS: 20 });
    expect(views).toEqual(['running:1', 'running:2', 'done:3']);
    expect(last.status).toBe('done');
    expect(polls[0]).toBe('/api/v4/runs/r1?since_seq=1&wait_s=20');
  });
});

describe('which run the live view pins', () => {
  it('pins the run of the newest line that names one, and switches when the agent starts another', () => {
    const items = [line({ run_id: 'run-a' }), line({ run_id: null, op: 'list_catalog' }), line({ run_id: 'run-b', op: 'start_run' }), line({ run_id: 'run-b' })];
    expect(pinnedRun(items)).toBe('run-b');
    expect(pinnedRun(items.slice(0, 2))).toBe('run-a');
    expect(pinnedRun([])).toBeNull();
  });
  it('lets go of the old run when a new session begins, so it is never shown as current', () => {
    const items = [line({ run_id: 'run-a' }), line({ run_id: null, op: 'validate_brief' })];
    expect(pinnedRun(items)).toBeNull();
    const calls = callsOf(items);
    expect(sessionCalls(calls, null).map((c) => c.op)).toEqual(['validate_brief']);
  });
  it('follows a finished run again when the agent adds layouts to it or proposes its own (2026-11-16 demo run)', () => {
    const items = [line({ run_id: 'run-a', op: 'start_run' }), line({ run_id: 'run-a', op: 'get_run' })];
    expect(runChanges(items, 'run-a')).toBe(0);
    const more = [...items, line({ run_id: 'run-a', op: 'generate_variants', phase: 'begin' }), line({ run_id: 'run-a', op: 'generate_variants' }),
      line({ run_id: 'run-b', op: 'propose_layout' }), line({ run_id: 'run-a', op: 'propose_layout' })];
    expect(runChanges(more, 'run-a')).toBe(2);
    expect(runChanges(more, null)).toBe(0);
  });
});

describe('the conversation', () => {
  it('collapses consecutive get_run polls into one row, kept off the strip', () => {
    const items = [line({ op: 'start_run', run_id: RUN_ID }), ...Array.from({ length: 5 }, () => line({ op: 'get_run', args: { run_id: RUN_ID, wait_s: 20 } })), line({ op: 'compare_variants' }), line({ op: 'get_run' })];
    const calls = callsOf(items);
    expect(calls.map((c) => `${c.op}×${c.count}`)).toEqual(['start_run×1', 'get_run×5', 'compare_variants×1', 'get_run×1']);
    expect(callSentence(calls[1])).toBe('Your agent checked progress ×5.');
    expect(calls[1].args.wait_s).toBe(20);
    expect(momentsOf(calls, null, RUN_ID).map((m) => (m.kind === 'call' ? m.call.op : m.kind))).toEqual(['start_run', 'compare_variants']);
  });
  it('merges a slow call\'s begin with its end, and says who acted', () => {
    const items = [
      line({ op: 'start_run', phase: 'begin', run_id: null, reason: 'Packing the radio.', ok: null }),
      line({ op: 'start_run', phase: 'end', run_id: RUN_ID, summary: `Started run ${RUN_ID}, 2 layouts packing in a 3U frame.`, ms: 1400 }),
      line({ op: 'certify_layout', via: 'cli', variant_id: 'v4-s1' }),
    ];
    const pending = callsOf(items.slice(0, 1))[0];
    expect(pending.pending).toBe(true);
    expect(callSentence(pending)).toBe('Your agent is starting a run.');
    expect(statusText({ waiting: false, view: null, pendingCall: pending, line: null, error: null })).toBe('Your agent is starting a run.');
    // only the brief checked, no run yet: the line says so, not "Loading the run." (seen in the 2026-11-16 e2e)
    const checked = callsOf([line({ op: 'validate_brief', run_id: null })])[0];
    expect(statusText({ waiting: false, view: null, pendingCall: null, line: null, error: null, lastCall: checked, runId: null })).toBe('Your agent checked the brief.');
    expect(statusText({ waiting: false, view: null, pendingCall: null, line: null, error: null, lastCall: checked, runId: RUN_ID })).toBe('Loading the run.');
    const [run, cert] = callsOf(items);
    expect(run.pending).toBe(false);
    expect(run.reason).toBe('Packing the radio.');
    expect(run.runId).toBe(RUN_ID);
    expect(callSentence(cert)).toBe('You asked the certifier to check the Search layout, try 1.');
    expect(callSentence(cert, [{ packer: 'V4', seed: 1 }, { packer: 'V4', seed: 2 }, { packer: 'V1', seed: 1 }])).toBe('You asked the certifier to check the Search layout, try 1 of 2.');
    expect(cliCode(cert)).toBe(`v4/t2s4 certify ${RUN_ID} v4-s1`);
    expect(mcpCode(run)).toContain('"reason": "Packing the radio."');
    expect(layoutName('v1-s3')).toBe('Builder layout, try 3');
  });
  it('says a packer line in plain words, never the search score to six decimals', () => {
    expect(plainNote({ k: 4, placed: 5, total: 5, note: 'Improvement 4 of 19, after 54 evaluations. The search score drops by 0.000018 to 0.32959 (lower is better).' }))
      .toBe('A slightly tighter layout, all 5 parts still inside.');
    expect(plainNote({ k: 1, placed: 4, total: 5, note: 'Improvement 1 of 19, the first layout the search tried. It still has 1 part left out and the centre of mass 44.0 mm outside the CDS box along z.' }))
      .toBe('1 part is still left out, and the centre of mass is 44 mm outside the CDS box along z.');
    expect(plainNote({ k: 3, placed: 5, total: 5, note: 'Improvement 3 of 19, after 8 evaluations. Every part is placed and held and the centre of mass is inside the CDS box, the first such layout shown. Its search score is 0.329608 (lower is better).' }))
      .toBe('Every part is in and held, and the centre of mass is inside the CDS box.');
    expect(plainNote({ k: 7, placed: 11, total: 11, note: 'Found a layout with all 11 parts inside; 3.2 mm of overlap left to remove.' }))
      .toBe('Found a layout with all 11 parts inside; 3.2 mm of overlap left to remove.');
    // the notes the live writer (engine/live.py) writes, as seen in the 2026-11-16 e2e
    expect(plainNote({ k: 14, placed: 5, total: 5, note: 'A better layout; the search score drops by 0.000000057 to 0.329553 (lower is better).' }))
      .toBe('A slightly tighter layout, all 5 parts still inside.');
    expect(plainNote({ k: 3, placed: 5, total: 5, note: 'Found a layout with all 5 parts placed and no rule broken by the search\'s own estimate; search score 0.329608 (lower is better).' }))
      .toBe('Found a layout with all 5 parts placed and no rule broken by the search\'s own estimate.');
  });
  it('colours the call like an editor: the tool, keys, strings, numbers and comments', () => {
    const toks = tokenize('start_run({\n  "run_id": "r1", "n": 4\n}) // done');
    const k = (t: string) => toks.find((x) => x.t === t)?.k;
    expect(k('start_run')).toBe('fn');
    expect(k('"run_id"')).toBe('key');
    expect(k('"r1"')).toBe('str');
    expect(k('4')).toBe('num');
    expect(k('// done')).toBe('com');
    expect(toks.map((x) => x.t).join('')).toBe('start_run({\n  "run_id": "r1", "n": 4\n}) // done');
  });
});

describe('the live view on the replayed sample', () => {
  it('waits for the agent with how to connect, and no text box', () => {
    const h = renderToStaticMarkup(<LiveView items={[]} view={null} linesBy={{}} shown={{}} loaded nowMs={Date.parse('2026-11-15T21:00:00Z')} />);
    const t = text(h);
    expect(t).toContain('Waiting for your agent.');
    expect(h).toContain('data-state="waiting"');
    expect(t).toContain('claude mcp add --scope user t2s-v4 -- bash "$PWD/v4/t2s4-mcp"');
    expect(MCP_ADD).toContain('t2s4-mcp');
    expect(CLI_RUN).toBe('v4/t2s4 run benchmarks/briefs/simple-3u-amateur-relay.json');
    expect(h).not.toMatch(/<textarea|<input/);
    expect(t).toContain('Conceptual design only, not flight-qualified');
  });
  it('waits again when the newest call is old, with small links to the recent runs instead of an old run shown as current', async () => {
    const { view, items } = await viewAt(40);
    const t = text(renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{}} shown={{}} loaded stale nowMs={0} />));
    expect(t).toContain('Waiting for your agent.');
    expect(t).toContain('Recent runs');
    expect(t).toContain(RUN_ID);
    expect(t).not.toContain('Run finished.');
  });
  it('mid-pack: says what is happening in one line, shows the agent\'s reason, and draws the packer\'s best layout', async () => {
    const { view, items } = await viewAt(22);
    expect(view.status).toBe('running');
    expect(pinnedRun(items)).toBe(RUN_ID);
    const ls = linesOf('v4-s1');
    const h = renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{ 'v4-s1': ls.slice(0, 7) }} shown={{ 'v4-s1': 6 }} loaded nowMs={0} />);
    const t = text(h);
    expect(t).toContain('Packing layout 2 of 2 · ');
    expect(t).toContain('% of the search budget used');
    expect(t).toMatch(/checked progress ×\d/);
    expect(h).toContain('data-state="live"');
    // the strip: the agent's calls and the layouts, polls left out
    expect(t).toContain('Checked the brief');
    expect(t).toContain('Started a run');
    expect(t).toContain('Packing layout 2');
    expect(t).not.toMatch(/VALIDATED|INFEASIBLE|Stage 2|flight-ready|lower is better|search score/);
    // the packer makes no call: the code panel shows the agent's last call and what the packer is doing meanwhile
    expect(t).toContain('Your agent’s last call');
    expect(h).toContain('<span class="tk-fn">get_run</span>');
    expect(t).toContain('meanwhile the packer is on improvement 7');
    // picking the start_run tile shows the agent's reason in its own words
    const startId = callsOf(items).find((c) => c.op === 'start_run')!.id;
    const t2 = text(renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{ 'v4-s1': ls }} shown={{}} loaded nowMs={0} initialPick={startId} />));
    expect(t2).toContain(`“${SCRIPT.find((s) => s.line.op === 'start_run')!.line.reason}”`);
    expect(t2).toContain('Your agent’s reason, in its own words');
    expect(t2).toContain('Your agent started a run.');
    expect(renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{ 'v4-s1': ls }} shown={{}} loaded nowMs={0} initialPick={startId} />)).toContain('<span class="tk-fn">start_run</span>');
  });
  it('orders the strip by time, though the run writes local time with an offset and the feed writes UTC (2026-11-16 e2e)', async () => {
    const { view, items } = await viewAt(30);
    const local = (iso: string) => {
      const d = new Date(Date.parse(iso) - 8 * 3600e3).toISOString().replace('Z', '');
      return `${d}123-08:00`;
    };
    const asServer: RunView = { ...view, events: view.events.map((e) => ({ ...e, ts: local(e.ts) })) };
    const order = (v: RunView) => momentsOf(callsOf(items), v).map((m) => m.id);
    expect(order(asServer)).toEqual(order(view));
    const kinds = momentsOf(callsOf(items), asServer).map((m) => m.kind);
    expect(kinds.indexOf('call')).toBeLessThan(kinds.indexOf('layout'));
  });
  it('keeps the status line on the packer while the agent\'s get_run long-poll is pending (2026-11-16 e2e)', async () => {
    const { view, items } = await viewAt(22);
    const last = items[items.length - 1];
    const polling = [...items, { ...last, seq: last.seq + 1, op: 'get_run', phase: 'begin' as const, run_id: RUN_ID, ok: null, summary: null }];
    const ls = linesOf('v4-s1');
    const t = text(renderToStaticMarkup(<LiveView items={polling} view={view} linesBy={{ 'v4-s1': ls.slice(0, 7) }} shown={{ 'v4-s1': 6 }} loaded nowMs={0} />));
    expect(t).toContain('Packing layout 2 of 2 · ');
    expect(t).not.toContain('Your agent is checking progress.');
  });
  it('advances the model with each live line: placed parts move, the moved part is outlined, the rest wait', () => {
    const ls = linesOf('v4-s1');
    expect(ls.length).toBe(19);
    const v4 = PLAN.find((p) => p.vid === 'v4-s1')!;
    const view = { runId: RUN_ID, variants: { 'v4-s1': { record: { ...v4.get.variant, placements: [], status: 'packing' }, parts: v4.get.parts, envelope: v4.get.envelope, stale: false } }, source: { kind: 'live', runId: RUN_ID } } as unknown as RunView;
    const before = stageFor({ view, vid: 'v4-s1', phase: 'live', line: null });
    expect(before.scene.boxes.every((b) => b.state === 'bench')).toBe(true);
    const a = stageFor({ view, vid: 'v4-s1', phase: 'live', line: ls[3] });
    const b = stageFor({ view, vid: 'v4-s1', phase: 'live', line: ls[4] });
    const pos = (s: typeof a) => Object.fromEntries(s.scene.boxes.map((x) => [x.id, x.min.join(',')]));
    expect(pos(a)).not.toEqual(pos(b));
    const moved = b.scene.boxes.filter((x) => x.flash).map((x) => x.id);
    expect(moved.length).toBeGreaterThan(0);
    for (const id of moved) expect(ls[4].moved).toContain(id);
    expect(b.callouts.length).toBeLessThanOrEqual(3);
    expect(b.callouts.find((c) => c.id === 'frame')?.line).not.toMatch(/t2s\.core/);
    expect(b.callouts.find((c) => c.id === 'moved')?.short).toBe(`Moved in improvement ${ls[4].k}.`);
    // the last live line is the variant's final layout, exactly
    const last = ls[ls.length - 1];
    expect(last.placements.map((p) => p.world_min_mm)).toEqual(v4.get.variant.placements.map((p) => last.placements.find((q) => q.part_id === p.part_id)!.world_min_mm));
  });
  it('serves the live lines on the clock, more of them as the packer goes on', async () => {
    const early = await (await sampleAt(16).fetchImpl(`/api/v4/runs/${RUN_ID}/variants/v4-s1/live?since_k=0&wait_s=0`)).json() as { items: unknown[]; done: boolean };
    const later = await (await sampleAt(26).fetchImpl(`/api/v4/runs/${RUN_ID}/variants/v4-s1/live?since_k=0&wait_s=0`)).json() as { items: unknown[]; done: boolean };
    const end = await (await sampleAt(31).fetchImpl(`/api/v4/runs/${RUN_ID}/variants/v4-s1/live?since_k=0&wait_s=0`)).json() as { items: unknown[]; done: boolean };
    expect(early.items.length).toBeGreaterThan(0);
    expect(later.items.length).toBeGreaterThan(early.items.length);
    expect(end.items.length).toBe(19);
    expect([early.done, end.done]).toEqual([false, true]);
  });
  it('done: says the run finished and offers the story, step by step', async () => {
    const { view, items } = await viewAt(40);
    expect(view.status).toBe('done');
    const h = renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{}} shown={{}} loaded nowMs={0} />);
    const t = text(h);
    expect(t).toContain('Run finished. 1 of 2 layouts pass every check.');
    expect(t).toContain('Replay this run step by step');
    expect(h).toContain(`href="?run=${RUN_ID}"`);
    expect(h).toContain('data-state="done"');
    expect(t).toContain('Search layout, try 1 of 1');
    expect(t).toContain('9 of 9 checks pass.');
    expect(t).not.toMatch(/flight-ready|CubeSat certification/);
    // the result moment sits at the run's closing note, before the agent's later calls
    const ms = momentsOf(callsOf(items), view);
    const kinds = ms.map((m) => (m.kind === 'call' ? m.call.op : m.kind));
    expect(kinds.indexOf('result')).toBeLessThan(kinds.indexOf('compare_variants'));
    const res = describeMoment(ms.find((m) => m.kind === 'result')!, { view, line: () => null, moments: ms, total: 2 }, 0);
    expect(res.phase).toBe('final');
    expect(res.vid).toBe('v4-s1');
  });
});
