// The live view's data (spec: the live view contract, t2s-activity/1 and t2s-live-steps/1). People talk to their own
// agent (the t2s-v4 MCP server) or use the t2s4 CLI; the browser is the window onto that conversation. This module
// holds the two feeds' shapes, their typed long-poll helpers (sent with X-T2S-Client: browser, so the browser's own
// reads never land in the feed), and the pure logic the live screen draws from: which run to pin, the calls of the
// conversation with begin/end merged and get_run polls collapsed, the moments of the strip, and the words for each.
import { BROWSER_HEADERS, LoadError, getJson, type Fetch, type RunView } from './data';
import type { Placement, RunEvent, VariantRecord } from './types';
import { failPhrase, theLayout, variantName, type LayoutLike } from './model';

// ---------------------------------------------------------------------------------------------- shapes
export type Via = 'mcp' | 'cli' | 'browser' | 'rest';
export interface ActivityError { code: string; message: string }
/** One line of <data>/activity.jsonl (t2s-activity/1): one service call, or the begin of a slow one. */
export interface ActivityLine {
  seq: number; ts: string; via: Via; op: string; phase: 'begin' | 'end';
  run_id: string | null; variant_id: string | null;
  /** The sentence the agent gave for this call, in its own words, or null. */
  reason: string | null;
  args: Record<string, unknown>;
  ok?: boolean | null; summary?: string | null; error?: ActivityError | null; ms?: number | null;
}
export interface ActivityOut { items: ActivityLine[]; last_seq: number }
/** One line of steps.live.jsonl (t2s-live-steps/1): the packer's best layout so far. */
export interface LiveLine {
  k: number; evals: number; evals_budget: number; placed: number; total: number;
  placements: Placement[]; unplaced: string[]; moved: string[]; note: string;
}
export interface LiveOut { items: LiveLine[]; done: boolean }

const API = '/api/v4';
const enc = encodeURIComponent;
export const activityUrl = (sinceSeq: number | null, waitS: number, limit = 200) =>
  `${API}/activity?${sinceSeq == null ? '' : `since_seq=${sinceSeq}&`}wait_s=${Math.min(30, Math.max(0, waitS))}&limit=${limit}`;
export const liveUrl = (runId: string, vid: string, sinceK: number, waitS: number) =>
  `${API}/runs/${enc(runId)}/variants/${enc(vid)}/live?since_k=${sinceK}&wait_s=${Math.min(30, Math.max(0, waitS))}`;

/** One activity long-poll. Without sinceSeq it answers at once with the last `limit` lines. */
export const pollActivity = (sinceSeq: number | null, waitS: number, fetchImpl: Fetch = fetch) =>
  getJson<ActivityOut>(fetchImpl, activityUrl(sinceSeq, waitS), { headers: BROWSER_HEADERS });
/** One live-steps long-poll for a packing variant. */
export const pollLive = (runId: string, vid: string, sinceK: number, waitS: number, fetchImpl: Fetch = fetch) =>
  getJson<LiveOut>(fetchImpl, liveUrl(runId, vid, sinceK, waitS), { headers: BROWSER_HEADERS });

const sleep = (ms: number, signal?: AbortSignal) => new Promise<void>((res) => {
  if (signal?.aborted) { res(); return; }
  const t = setTimeout(res, ms);
  signal?.addEventListener('abort', () => { clearTimeout(t); res(); }, { once: true });
});

/** A plain reason for a feed the server does not serve (an older V4 server answers 404 with no error code). */
const unavailable = (e: unknown, what: string) => (e instanceof LoadError && e.status === 404 && !e.code
  ? `This V4 server does not serve ${what} yet. Update the server, then reload.` : e instanceof Error ? e.message : String(e));

/** Follows the activity feed: the last lines first, then a long-poll for each new batch, until the signal aborts.
 * A failed poll is reported (onError) and retried after a pause, so a restarted server is picked up again. */
export async function followActivity(
  onItems: (items: ActivityLine[], lastSeq: number) => void,
  opts: { signal?: AbortSignal; fetchImpl?: Fetch; waitS?: number; onError?: (message: string | null) => void } = {},
): Promise<void> {
  const f = opts.fetchImpl ?? fetch;
  let seq: number | null = null;
  while (!opts.signal?.aborted) {
    try {
      const r = await pollActivity(seq, seq == null ? 0 : opts.waitS ?? 25, f);
      if (opts.signal?.aborted) return;
      opts.onError?.(null);
      if (r.items.length || seq == null) onItems(r.items, r.last_seq);
      seq = Math.max(seq ?? 0, r.last_seq);
    } catch (e) {
      if (opts.signal?.aborted) return;
      opts.onError?.(unavailable(e, 'the activity feed'));
      await sleep(4000, opts.signal);
    }
  }
}

/** Follows one variant's live packing lines until the variant has its final record (done) or the signal aborts. */
export async function followLive(
  runId: string, vid: string, onLines: (lines: LiveLine[], done: boolean) => void,
  opts: { signal?: AbortSignal; fetchImpl?: Fetch; waitS?: number; onError?: (message: string) => void } = {},
): Promise<void> {
  const f = opts.fetchImpl ?? fetch;
  let k = 0;
  while (!opts.signal?.aborted) {
    try {
      const r = await pollLive(runId, vid, k, opts.waitS ?? 20, f);
      if (opts.signal?.aborted) return;
      if (r.items.length || r.done) onLines(r.items, r.done);
      for (const l of r.items) k = Math.max(k, l.k);
      if (r.done) return;
    } catch (e) {
      if (opts.signal?.aborted) return;
      opts.onError?.(unavailable(e, 'live packing steps'));
      if (e instanceof LoadError && e.status === 404) return;
      await sleep(3000, opts.signal);
    }
  }
}

/** Adds new lines to the ones held, by seq, oldest first, keeping at most `cap`. */
export function mergeActivity(held: ActivityLine[], add: ActivityLine[], cap = 600): ActivityLine[] {
  if (!add.length) return held;
  const by = new Map(held.map((l) => [l.seq, l]));
  for (const l of add) by.set(l.seq, l);
  const out = [...by.values()].sort((a, b) => a.seq - b.seq);
  return out.length > cap ? out.slice(out.length - cap) : out;
}

/** Calls that open a new design session: once one of them comes after a run's lines (and names no run yet), the agent
 * has moved on to a new brief. */
const SESSION_OPS = new Set(['validate_brief', 'start_run']);

/** The run the live screen follows: the run of the newest line that names one, or null when a newer line opens a new
 * session (validate_brief, or a start_run still running) so the screen does not keep an older run on show as current. */
export function pinnedRun(items: ActivityLine[]): string | null {
  for (let i = items.length - 1; i >= 0; i -= 1) {
    const l = items[i];
    if (l.run_id) return l.run_id;
    if (SESSION_OPS.has(l.op)) return null;
  }
  return null;
}

/** The calls of one session: those that name the run, with the calls just before its first one that name no run (the
 * brief checked before start_run). With no run, the calls after the last one that named a run. */
export function sessionCalls(calls: Call[], runId: string | null): Call[] {
  if (!runId) { let i = calls.length; while (i > 0 && !calls[i - 1].runId) i -= 1; return calls.slice(i); }
  const first = calls.findIndex((c) => c.runId === runId);
  if (first < 0) return [];
  let last = first;
  calls.forEach((c, i) => { if (c.runId === runId) last = i; });
  let s = first;
  while (s > 0 && !calls[s - 1].runId) s -= 1;
  return calls.slice(s, last + 1).filter((c) => !c.runId || c.runId === runId);
}

/** The server's recent runs (GET /api/v4/runs), newest first; [] when the server has no such route. */
export async function loadRecentRuns(fetchImpl: Fetch = fetch, n = 5): Promise<{ runId: string; ts: string }[]> {
  try {
    const r = await getJson<{ runs: { run_id: string; started_at?: string | null }[] }>(fetchImpl, `${API}/runs?limit=${n}`, { headers: BROWSER_HEADERS });
    return (r.runs ?? []).map((x) => ({ runId: x.run_id, ts: x.started_at ?? '' }));
  } catch { return []; }
}

/** Runs named in the feed, newest first (the waiting screen's links). */
export function recentRuns(items: ActivityLine[], n = 5): { runId: string; ts: string }[] {
  const seen = new Map<string, string>();
  for (let i = items.length - 1; i >= 0 && seen.size < n; i -= 1) { const r = items[i].run_id; if (r && !seen.has(r)) seen.set(r, items[i].ts); }
  return [...seen.entries()].map(([runId, ts]) => ({ runId, ts }));
}

// ---------------------------------------------------------------------------------------------- who acted
export type Who = 'agent' | 'you' | 'browser' | 'script' | 'packer' | 'certifier';
export const whoOf = (via: Via): Who => (via === 'mcp' ? 'agent' : via === 'cli' ? 'you' : via === 'browser' ? 'browser' : 'script');
/** The quiet mark's word. */
export const WHO_WORD: Record<Who, string> = {
  agent: 'Your agent', you: 'You', browser: 'You, in this page', script: 'A script', packer: 'Packer', certifier: 'Certifier',
};
/** Where it came from, for the mark's longer line. */
export const WHO_HOW: Record<Who, string> = {
  agent: 'Your agent, through the t2s-v4 MCP server.', you: 'You, with the t2s4 command line.', browser: 'You, from a button in this page.',
  script: 'A program calling the REST API.', packer: 'The packer, a deterministic search. No language model.',
  certifier: 'The certifier, one deterministic check gate. No language model.',
};

// ---------------------------------------------------------------------------------------------- calls
/** One call of the conversation: a begin and its end merged, or several get_run polls in a row collapsed. */
export interface Call {
  id: string; seq: number; ts: string; via: Via; who: Who; op: string;
  runId: string | null; variantId: string | null; reason: string | null; args: Record<string, unknown>;
  /** Still running: a begin line with no end yet. */
  pending: boolean;
  ok: boolean | null; summary: string | null; error: ActivityError | null; ms: number | null;
  /** Polls collapsed into this row (1 for a single call). */
  count: number;
  /** The last line's time, for a collapsed row. */
  lastTs: string;
  lines: ActivityLine[];
}

/** Reads that an agent repeats while it waits; a run of them in a row is one row. */
export const POLL_OPS = new Set(['get_run']);

/** The conversation as calls: each slow call's begin line is answered by its end line (same op, variant and client), consecutive get_run polls from the same client on the same run collapse into one call with a count. */
export function callsOf(items: ActivityLine[]): Call[] {
  const out: Call[] = [];
  const open = new Map<string, number[]>();
  // The run id is left out: a start_run begins before its run exists, so only its end line names it.
  const keyOf = (l: ActivityLine) => `${l.op}|${l.variant_id ?? ''}|${l.via}`;
  const fromLine = (l: ActivityLine): Call => ({
    id: `c${l.seq}`, seq: l.seq, ts: l.ts, via: l.via, who: whoOf(l.via), op: l.op, runId: l.run_id, variantId: l.variant_id,
    reason: l.reason ?? null, args: l.args ?? {}, pending: l.phase === 'begin', ok: l.phase === 'begin' ? null : l.ok ?? !l.error,
    summary: l.summary ?? null, error: l.error ?? null, ms: l.ms ?? null, count: 1, lastTs: l.ts, lines: [l],
  });
  for (const l of [...items].sort((a, b) => a.seq - b.seq)) {
    const k = keyOf(l);
    if (l.phase === 'begin') { out.push(fromLine(l)); open.set(k, [...(open.get(k) ?? []), out.length - 1]); continue; }
    const waiting = open.get(k);
    if (waiting?.length) {
      const i = waiting.pop()!;
      const begun = out[i];
      out[i] = { ...fromLine(l), id: begun.id, seq: begun.seq, ts: begun.ts, reason: l.reason ?? begun.reason, lines: [...begun.lines, l] };
      open.set(k, waiting);
      continue;
    }
    const prev = out[out.length - 1];
    if (POLL_OPS.has(l.op) && prev && prev.op === l.op && !prev.pending && prev.via === l.via && prev.runId === l.run_id) {
      out[out.length - 1] = { ...prev, count: prev.count + 1, lastTs: l.ts, summary: l.summary ?? prev.summary, ok: l.ok ?? prev.ok, error: l.error ?? null, lines: [...prev.lines, l] };
      continue;
    }
    out.push(fromLine(l));
  }
  return out;
}

/** "v4-s1" as people say it: "Search layout, try 1 of 3" (model.ts variantName; with the run's layouts as peers, else
 * "try 1"); p1, p2 are "Your agent's layout" (2). Other ids stay as they are. */
export function layoutName(vid: string | null | undefined, rec?: Pick<VariantRecord, 'packer' | 'seed'> | null, peers?: readonly LayoutLike[] | null): string {
  if (rec) return variantName({ ...rec, variant_id: vid ?? undefined }, peers);
  const m = vid ? /^v(\d+)-s(\d+)(.*)$/i.exec(vid) : null;
  if (m) return variantName({ packer: `V${m[1]}`, seed: Number(m[2]), variant_id: vid! }, peers);
  return vid && /^p\d+$/.test(vid) ? variantName({ packer: 'proposed', variant_id: vid }, peers) : (vid ?? 'a layout');
}

/** The call in plain words, in the past for a finished call and in the present while it runs. */
export function callWords(c: Pick<Call, 'op' | 'variantId' | 'args' | 'pending' | 'count'>, peers?: readonly LayoutLike[] | null): string {
  const name = layoutName(c.variantId, null, peers);
  // 'the Search layout, try 1 of 3'; an id the names do not cover stays 'layout p1'
  const v = theLayout(name);
  const check = typeof c.args.check === 'string' ? failPhrase(c.args.check) : 'a check';
  const W: Record<string, [string, string]> = {
    validate_brief: ['checked the brief', 'is checking the brief'],
    start_run: ['started a run', 'is starting a run'],
    get_run: [c.count > 1 ? `checked progress ×${c.count}` : 'checked progress', 'is checking progress'],
    compare_variants: ['compared the layouts', 'is comparing the layouts'],
    get_variant: [`looked at ${v}`, `is looking at ${v}`],
    get_steps: [`read how ${v} was packed`, `is reading how ${v} was packed`],
    generate_variants: ['asked for more layouts', 'is asking for more layouts'],
    propose_layout: ['proposed a layout', 'is proposing a layout'],
    certify_layout: [`asked the certifier to check ${v}`, `is asking the certifier to check ${v}`],
    explain_check: [`asked how ${check} was checked`, `is asking how ${check} was checked`],
    get_outputs: [`got the parts list of ${v}`, `is getting the parts list of ${v}`],
    list_catalog: ['searched the parts catalog', 'is searching the parts catalog'],
    list_packers: ['read about the packers', 'is reading about the packers'],
    recommend_packers: ['asked which packers to use', 'is asking which packers to use'],
    generate_build_log: ['wrote the run record', 'is writing the run record'],
    generate_part: ['made a part from a script', 'is making a part from a script'],
    get_pipeline: ['read where the design stands', 'is reading where the design stands'],
    check_structure: [`checked the structure of ${v}`, `is checking the structure of ${v}`],
    attribute_constraints: ['measured what limits the layouts', 'is measuring what limits the layouts'],
    export_package: [`packaged ${v} for Fusion`, `is packaging ${v} for Fusion`],
  };
  const w = W[c.op] ?? [`called ${c.op.replace(/_/g, ' ')}`, `is calling ${c.op.replace(/_/g, ' ')}`];
  return c.pending ? w[1] : w[0];
}
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
/** "Your agent started a run." / "You are starting a run." */
export function callSentence(c: Pick<Call, 'op' | 'variantId' | 'args' | 'pending' | 'count' | 'who'>, peers?: readonly LayoutLike[] | null): string {
  const w = callWords(c, peers);
  const subject = WHO_WORD[c.who];
  const verb = c.who === 'you' || c.who === 'browser' ? w.replace(/^is /, 'are ') : w;
  return `${cap(c.who === 'browser' ? 'You' : subject)} ${verb}.`;
}

// ---------------------------------------------------------------------------------------------- the call as code
const MCP_ARG_ORDER = ['brief', 'run_id', 'variant_id', 'check', 'reason'];
/** The call as your agent made it, a t2s-v4 MCP tool call with its arguments (long strings were cut by the server). */
export function mcpCode(c: Pick<Call, 'op' | 'args' | 'reason' | 'runId' | 'variantId'>): string {
  const a: Record<string, unknown> = { ...c.args };
  if (c.runId && a.run_id == null && c.op !== 'start_run' && c.op !== 'validate_brief') a.run_id = c.runId;
  if (c.variantId && a.variant_id == null) a.variant_id = c.variantId;
  if (c.reason && a.reason == null) a.reason = c.reason;
  const keys = Object.keys(a).sort((x, y) => (MCP_ARG_ORDER.indexOf(x) + 1 || 99) - (MCP_ARG_ORDER.indexOf(y) + 1 || 99));
  if (!keys.length) return `${c.op}()`;
  const body = keys.map((k) => `  "${k}": ${JSON.stringify(a[k], null, 2).replace(/\n/g, '\n  ')}`).join(',\n');
  return `${c.op}({\n${body}\n})`;
}

/** The same call from a terminal, with the t2s4 command line (null when the CLI has no single command for it). */
export function cliCode(c: Pick<Call, 'op' | 'args' | 'reason' | 'runId' | 'variantId'>): string | null {
  const r = c.runId ?? (c.args.run_id as string | undefined) ?? '<run>';
  const v = c.variantId ?? (c.args.variant_id as string | undefined) ?? '<variant>';
  const why = c.reason ? ` \\\n  --reason ${JSON.stringify(c.reason)}` : '';
  const briefFile = typeof c.args.brief_path === 'string' ? c.args.brief_path : 'brief.json';
  switch (c.op) {
    case 'validate_brief': return `v4/t2s4 validate ${briefFile}${why}`;
    case 'start_run': return `v4/t2s4 run ${briefFile}${why}`;
    case 'get_run': return `v4/t2s4 get-run ${r}${typeof c.args.since_seq === 'number' ? ` --since ${c.args.since_seq}` : ''}${typeof c.args.wait_s === 'number' ? ` --wait ${c.args.wait_s}` : ''}`;
    case 'compare_variants': return `v4/t2s4 compare ${r}`;
    case 'certify_layout': return `v4/t2s4 certify ${r} ${v}${why}`;
    case 'explain_check': return `v4/t2s4 explain ${r} ${v} ${String(c.args.check ?? '<check>')}`;
    case 'get_variant': return `v4/t2s4 variant ${r} ${v}`;
    case 'get_steps': return `v4/t2s4 steps ${r} ${v}`;
    case 'get_outputs': return `v4/t2s4 bom ${r} ${v}`;
    case 'generate_variants': return `v4/t2s4 generate ${r} --form-factor ${String(c.args.form_factor ?? '3U')}${why}`;
    case 'list_catalog': return `v4/t2s4 catalog${typeof c.args.category === 'string' ? ` --category ${c.args.category}` : ''}`;
    case 'generate_build_log': return `v4/t2s4 buildlog ${r}`;
    case 'get_pipeline': return `v4/t2s4 pipeline ${r}`;
    case 'check_structure': return `v4/t2s4 structure ${r}${c.variantId || c.args.variant_id ? ` --variant ${v}` : ''}`;
    case 'attribute_constraints': return `v4/t2s4 limits ${r}`;
    case 'export_package': return `v4/t2s4 export ${r}${c.variantId || c.args.variant_id ? ` --variant ${v}` : ''}`;
    default: return null;
  }
}

/** What came back, as one commented line under the code. */
export function resultCode(c: Pick<Call, 'pending' | 'summary' | 'error' | 'ms'>): string {
  if (c.pending) return '// waiting for the answer';
  if (c.error) return `// error ${c.error.code}\n// ${c.error.message}`;
  const took = c.ms != null ? ` in ${c.ms < 1000 ? `${Math.round(c.ms)} ms` : `${(c.ms / 1000).toFixed(1)} s`}` : '';
  return `// answered${took}${c.summary ? `\n// ${c.summary}` : ''}`;
}

export type Tok = { t: string; k: 'fn' | 'key' | 'str' | 'num' | 'lit' | 'com' | 'flag' | 'p' };
/** A small tokenizer for the code panel's colours (JSON-ish calls, shell lines and // comments). */
export function tokenize(code: string): Tok[] {
  const out: Tok[] = [];
  const re = /(\/\/[^\n]*)|("(?:[^"\\]|\\.)*")(\s*:)?|(\b-?\d+(?:\.\d+)?\b)|(\btrue\b|\bfalse\b|\bnull\b)|(--[a-z-]+)|([A-Za-z_][\w/.-]*)(?=\()|([\s\S])/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(code))) {
    if (m[1]) out.push({ t: m[1], k: 'com' });
    else if (m[2]) { out.push({ t: m[2], k: m[3] ? 'key' : 'str' }); if (m[3]) out.push({ t: m[3], k: 'p' }); }
    else if (m[4]) out.push({ t: m[4], k: 'num' });
    else if (m[5]) out.push({ t: m[5], k: 'lit' });
    else if (m[6]) out.push({ t: m[6], k: 'flag' });
    else if (m[7]) out.push({ t: m[7], k: 'fn' });
    else { const last = out[out.length - 1]; if (last && last.k === 'p') last.t += m[8]; else out.push({ t: m[8], k: 'p' }); }
  }
  return out;
}

// ---------------------------------------------------------------------------------------------- moments
/** One tile of the strip: an agent call, a layout the packer packed (or is packing), or the run's result. Collapsed
 * get_run polls are not moments; they show on the time axis. */
export type Moment =
  | { kind: 'call'; id: string; ts: string; call: Call }
  | { kind: 'layout'; id: string; ts: string | null; vid: string; n: number; live: boolean }
  | { kind: 'result'; id: string; ts: string | null };

const isPacking = (s: string | undefined) => s === 'packing' || s === 'certifying';

/** A time as milliseconds, for ordering. The activity feed writes UTC ("...T09:08:26.810Z") and a run's events write
 * local time with an offset ("...T01:08:26.817511-08:00"), so the strings must never be compared as text. */
export const tsMs = (ts: string): number => { const t = Date.parse(ts); return Number.isNaN(t) ? Infinity : t; };

/** The strip's moments, in time order: the session's agent calls (polls left out), then a layout tile for each variant the packer has
 * finished (at its variant.packed event) or is packing now (at the end), and the result once the run is over (at its
 * closing note). */
export function momentsOf(calls: Call[], view: RunView | null, runId: string | null = view?.runId ?? null): Moment[] {
  const out: Moment[] = sessionCalls(calls, runId).filter((c) => !POLL_OPS.has(c.op))
    .map((c) => ({ kind: 'call' as const, id: c.id, ts: c.ts, call: c }));
  if (!view) return out;
  const packedAt = new Map<string, string>();
  for (const e of view.events) if (e.kind === 'variant.packed' && e.variant_id && !packedAt.has(e.variant_id)) packedAt.set(e.variant_id, e.ts);
  const done = [...packedAt.entries()].sort((a, b) => tsMs(a[1]) - tsMs(b[1]));
  const layouts: Moment[] = done.map(([vid, ts], i) => ({ kind: 'layout', id: `l-${vid}`, ts, vid, n: i + 1, live: false }));
  const live = view.status === 'running' || view.status === 'queued';
  if (live) {
    const now = followedVariant(view);
    if (now && !packedAt.has(now)) layouts.push({ kind: 'layout', id: `l-${now}`, ts: null, vid: now, n: layouts.length + 1, live: true });
  }
  const result: Moment[] = !live && view.status === 'done' ? [{ kind: 'result', id: 'result', ts: [...view.events].reverse().find((e) => e.kind === 'note')?.ts ?? view.events[view.events.length - 1]?.ts ?? null }] : [];
  const merged = [...out, ...layouts, ...result].map((m, i) => ({ m, i }));
  // A call or a finished layout sorts by its time; the layout packing now goes last.
  merged.sort((a, b) => {
    const ta = a.m.ts == null ? Infinity : tsMs(a.m.ts); const tb = b.m.ts == null ? Infinity : tsMs(b.m.ts);
    return ta === tb ? a.i - b.i : ta < tb ? -1 : 1;
  });
  return merged.map((x) => x.m);
}

/** The variant the model follows while a run packs: the first one packing (or being certified) in the run's order,
 * else the first still queued; null when none is open. */
export function followedVariant(view: RunView): string | null {
  const rows = view.rows;
  const packing = rows.find((r) => isPacking(view.variants[r.variant_id]?.record.status ?? r.status));
  if (packing) return packing.variant_id;
  const queued = rows.find((r) => (view.variants[r.variant_id]?.record.status ?? r.status) === 'queued');
  return queued?.variant_id ?? null;
}

/** How many layouts the packer has finished, of how many the run makes. */
export function layoutCount(view: RunView | null): { done: number; total: number } {
  if (!view) return { done: 0, total: 0 };
  const total = view.rows.length;
  const done = view.rows.filter((r) => { const s = view.variants[r.variant_id]?.record.status ?? r.status; return s === 'done' || s === 'timed_out' || s === 'failed'; }).length;
  return { done, total };
}

/** A plain sentence for what a finished layout's check came to, from its certify.verdict event or record. */
export function verdictSentence(view: RunView, vid: string): string | null {
  const rec = view.variants[vid]?.record;
  const ev = [...view.events].reverse().find((e) => e.kind === 'certify.verdict' && e.variant_id === vid);
  const d = (ev?.data ?? {}) as { checks_passed?: number; checks_total?: number; certified?: boolean; failed_checks?: string[] };
  const passed = d.checks_passed ?? rec?.checks_passed; const total = d.checks_total ?? rec?.checks_total;
  if (passed == null || !total || (!ev && rec?.verdict === 'not_checked_yet')) return null;
  if (passed === total) return `It passes all ${total} checks.`;
  const failed = (d.failed_checks ?? rec?.checks.filter((c) => !c.passed && c.applies !== false).map((c) => c.check) ?? []).map(failPhrase);
  return `It passes ${passed} of ${total} checks${failed.length ? `; it fails ${joinAnd(failed)}` : ''}.`;
}
const joinAnd = (xs: string[]) => (xs.length <= 1 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);

/** Who acted when, for the thin time axis over the strip: one mark per call, packed layout and verdict. */
export interface AxisMark { ts: string; who: 'agent' | 'packer' | 'certifier'; poll: boolean; tone?: 'ok' | 'fail' }
export function axisMarks(calls: Call[], events: RunEvent[]): AxisMark[] {
  const out: AxisMark[] = [];
  for (const c of calls) for (const l of c.lines) if (l.phase === 'end' || c.pending) out.push({ ts: l.ts, who: 'agent', poll: POLL_OPS.has(c.op) });
  for (const e of events) {
    if (e.kind === 'variant.packed') out.push({ ts: e.ts, who: 'packer', poll: false });
    if (e.kind === 'certify.verdict') out.push({ ts: e.ts, who: 'certifier', poll: false, tone: (e.data as { certified?: boolean }).certified ? 'ok' : 'fail' });
  }
  return out.sort((a, b) => tsMs(a.ts) - tsMs(b.ts));
}

/** The status line's words: what is happening now, in one line. */
export function statusText(o: {
  waiting: boolean; view: RunView | null; pendingCall: Call | null; line: LiveLine | null; error: string | null;
  /** The session's newest finished call and the run it names, if any: before a run exists (the agent has only
   * checked the brief) the line says that call, not "Loading the run." */
  lastCall?: Call | null; runId?: string | null;
}): string {
  if (o.error && o.waiting) return o.error;
  // A get_run long-poll is pending most of the time an agent watches a run; it never takes the line from the packer.
  if (o.pendingCall && !(o.view && POLL_OPS.has(o.pendingCall.op))) return callSentence(o.pendingCall, o.view?.rows);
  const v = o.view;
  if (!v) {
    if (o.waiting) return 'Waiting for your agent.';
    return !o.runId && o.lastCall ? callSentence(o.lastCall) : 'Loading the run.';
  }
  if (v.status === 'failed') return 'The run stopped with an error.';
  if (v.status === 'done') {
    const { total } = layoutCount(v);
    const ok = v.rows.filter((r) => r.certified).length;
    return `Run finished. ${ok} of ${total} layouts pass every check.`;
  }
  if (v.status === 'queued') return 'The run is waiting for a free worker.';
  const vid = followedVariant(v);
  const { done, total } = layoutCount(v);
  const n = Math.min(total, done + 1);
  const st = vid ? v.variants[vid]?.record.status : undefined;
  if (st === 'certifying') return `Checking layout ${n} of ${total}.`;
  if (o.line && o.line.evals_budget > 0) return `Packing layout ${n} of ${total} · ${Math.min(100, Math.round((o.line.evals / o.line.evals_budget) * 100))}% of the search budget used`;
  return `Packing layout ${n} of ${total}.`;
}

/** A packer line's note in plain words: the "Improvement k of n, after e evaluations." lead (the screen says that
 * already) and the search's own score are left out, since a score to six decimals means nothing to a reader; what is
 * left says what changed in the layout (parts left out, the centre of mass against its box). */
export function plainNote(l: Pick<LiveLine, 'note' | 'placed' | 'total' | 'k'>): string {
  let s = l.note
    .replace(/^Improvement \d+ of \d+,\s*(after [\d,]+ evaluations|the first layout the search tried)\.\s*/i, '')
    .replace(/\s*Its search score is [\d.e-]+ \(lower is better\)\.?/i, '')
    .replace(/,? the first such layout shown/i, '')
    .replace(/;\s*search score [\d.e+-]+ \(lower is better\)\.?$/i, '.')
    .trim();
  const scoreOnly = /^The search score/i.test(s) || /^A better layout; the search score/i.test(s);
  if (scoreOnly || !s) {
    s = l.placed >= l.total
      ? `A slightly tighter layout, all ${l.total} parts still inside.`
      : `A slightly better layout, ${l.placed} of ${l.total} parts inside so far.`;
  } else {
    s = s.replace(/^It still has (\d+) parts? left out and/i, (_, n) => `${n} ${n === '1' ? 'part is' : 'parts are'} still left out, and`)
      .replace(/the centre of mass (-?[\d.]+) mm outside/i, (_, x) => `the centre of mass is ${+(+x).toFixed(1)} mm outside`)
      .replace(/^Every part is placed and held and the centre of mass is inside/i, 'Every part is in and held, and the centre of mass is inside');
    s = s.charAt(0).toUpperCase() + s.slice(1);
    if (!/[.!]$/.test(s)) s += '.';
  }
  return s;
}

/** The packers a call packs with, for "Which packers, and why" one click from the agent's reason: start_run and
 * generate_variants name them in `packers` (the default pair when they do not). Null for any other call. */
export function packersOfCall(c: Pick<Call, 'op' | 'args'>): string[] | null {
  if (c.op !== 'start_run' && c.op !== 'generate_variants') return null;
  const p = c.args.packers;
  return Array.isArray(p) && p.length && p.every((x) => typeof x === 'string') ? (p as string[]) : ['V1', 'V4'];
}
