// The live view (live view contract, section 3): the window onto the conversation between a person and their own agent
// (the t2s-v4 MCP server) or the t2s4 command line. Built as Arduino's lesson page: a header with the name, three
// words, a progress box and a ticking date and time; the isometric model filling the stage with at most three callouts
// on dotted leaders; a right panel with what is happening now (a heading, the agent's reason in its own words) over
// the call itself as code; and a strip of the conversation, one tile per call or layout, with the gripper log's time
// axis of who acted. Nothing else moves while the packer works except the part that just moved.
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import { followRun, loadPipeline, loadSteps, type RunView } from './data';
import {
  WHO_HOW, WHO_WORD, axisMarks, packersOfCall, callSentence, callWords, callsOf, cliCode, followActivity, followLive, loadRecentRuns, followedVariant, layoutCount,
  layoutName, mcpCode, mergeActivity, momentsOf, pinnedRun, plainNote, recentRuns, resultCode, sessionCalls, statusText, tokenize, verdictSentence,
  type ActivityLine, type Call, type LiveLine, type Moment, type Who,
} from './activity';
import { DEFAULT_3U, stageFor, type LiveStage, type Phase, type StageNotes } from './liveScene';
import { HONESTY_LINE, PACKER_KIND, packerKind, subLabel, theLayout, variantTip } from './model';
import { CURRENT, paperSub, type StepsLoad } from './story';
import { decodedBox, finalBox, isShiftStep, mm1, packCount, packLabel, shortName, stepJson, usedLength, whySentence } from './packSteps';
import type { GetPipelineOut, GetStepsOut, StageKey } from './types';
import { PipelineRow, PipelineSummary, StageDetail } from './Pipeline';
import mockPipeline from './test-data/pipeline/mock-3u.json';
import { humanize, partName } from './model';
import { IsoSvg, type IsoBox } from './IsoSvg';
import { CalloutCard, StageOverlay } from './StageOverlay';
import type { StageBus } from './StoryStage';
import { StatusShape, StoryIcon, ToolIcon, WhoGlyph } from './StoryIcons';
import { Trail, TrailButton, explorerHref } from './Trail';

const StoryStage = lazy(() => import('./StoryStage'));

function useMedia(q: string): boolean {
  const get = () => typeof window !== 'undefined' && !!window.matchMedia?.(q).matches;
  const [m, setM] = useState(get);
  useEffect(() => {
    const mq = window.matchMedia?.(q);
    if (!mq) return;
    const f = () => setM(mq.matches);
    mq.addEventListener('change', f);
    return () => mq.removeEventListener('change', f);
  }, [q]);
  return m;
}

/** A conversation is stale when its newest line is older than this and nothing new came while the page was open: the
 * screen waits for the agent instead of showing yesterday's run as current. */
const STALE_MS = 30 * 60 * 1000;
/** The packer can improve its layout several times a second; the model shows each better layout for at least this long,
 * one step at a time, so only one thing moves at once. */
const PACE_MS = 650;

/** The live view frames the model to fill most of the stage height: just clear of the top and of the toolbar. */
const LIVE_PAD = { top: 20, foot: 92 };
/** While stepping through the packing, the model keeps clear of the counter and used-length bar over the stage. */
const PACK_PAD = { top: 72, foot: 92 };
/** ... and keeps a column on the left free for the one callout (its card is at most 300 px wide). */
const PACK_INSET = 300;

/** Calls that add layouts to a run, possibly after it finished. */
const RUN_CHANGING_OPS = new Set(['generate_variants', 'propose_layout']);
/** How many finished calls have changed this run so far (the live screen follows the run again after each). */
export function runChanges(items: ActivityLine[], runId: string | null): number {
  if (!runId) return 0;
  return items.filter((l) => l.run_id === runId && l.phase === 'end' && RUN_CHANGING_OPS.has(l.op)).length;
}

export const MCP_ADD ='claude mcp add --scope user t2s-v4 -- bash "$PWD/v4/t2s4-mcp"';
export const CLI_RUN = 'v4/t2s4 run benchmarks/briefs/simple-3u-amateur-relay.json';

// ---------------------------------------------------------------------------------------------- the container
export function LiveScreen({ pin = null, mock = false }: { pin?: string | null; mock?: boolean }) {
  const [items, setItems] = useState<ActivityLine[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [feedError, setFeedError] = useState<string | null>(null);
  const firstSeq = useRef<number | null>(null);
  const [fresh, setFresh] = useState(false);
  useEffect(() => {
    const ctl = new AbortController();
    followActivity((add, last) => {
      if (firstSeq.current == null) firstSeq.current = last;
      else if (add.length) setFresh(true);
      setItems((h) => mergeActivity(h, add));
      setLoaded(true);
    }, { signal: ctl.signal, onError: setFeedError });
    return () => ctl.abort();
  }, []);

  const [serverRecent, setServerRecent] = useState<{ runId: string; ts: string }[]>([]);
  useEffect(() => { if (!mock) loadRecentRuns().then(setServerRecent); }, [mock]);

  const runId = pin ?? pinnedRun(items);
  const [view, setView] = useState<RunView | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  // A finished run can change again: the agent adds layouts (generate_variants) or proposes its own (propose_layout).
  // Each such call follows the run anew, so the screen never keeps the finished run's older result on show as current.
  const wake = runChanges(items, runId);
  const followed = useRef<string | null>(null);
  useEffect(() => {
    if (followed.current !== runId) { setView(null); setRunError(null); followed.current = runId; }
    if (!runId) return;
    const ctl = new AbortController();
    followRun(runId, (v) => setView(v), { signal: ctl.signal }).catch((e) => { if (!ctl.signal.aborted) setRunError(e instanceof Error ? e.message : String(e)); });
    return () => ctl.abort();
  }, [runId, wake]);

  // the packing lines of the variant the run is packing now (and the ones already followed, kept for the strip)
  const [linesBy, setLinesBy] = useState<Record<string, LiveLine[]>>({});
  const [liveNote, setLiveNote] = useState<string | null>(null);
  const following = view && (view.status === 'running' || view.status === 'queued') ? followedVariant(view) : null;
  useEffect(() => { setLinesBy({}); }, [runId]);
  useEffect(() => {
    if (!runId || !following) return;
    const ctl = new AbortController();
    followLive(runId, following, (ls) => {
      if (ls.length) setLinesBy((x) => ({ ...x, [following]: [...(x[following] ?? []), ...ls.filter((l) => !(x[following] ?? []).some((o) => o.k === l.k))] }));
    }, { signal: ctl.signal, onError: setLiveNote });
    return () => ctl.abort();
  }, [runId, following]);

  // one better layout at a time
  const reduced = useMedia('(prefers-reduced-motion: reduce)');
  const [shown, setShown] = useState<Record<string, number>>({});
  useEffect(() => {
    const pending = Object.entries(linesBy).find(([vid, ls]) => ls.length && (shown[vid] ?? -1) < ls.length - 1);
    if (!pending) return;
    const [vid, ls] = pending;
    const cur = shown[vid] ?? -1;
    const next = reduced || ls.length - 1 - cur > 4 ? ls.length - 1 : cur + 1;
    const t = window.setTimeout(() => setShown((s) => ({ ...s, [vid]: next })), cur < 0 ? 0 : PACE_MS);
    return () => window.clearTimeout(t);
  }, [linesBy, shown, reduced]);

  const newest = items[items.length - 1];
  const stale = !pin && !fresh && !!newest && Date.now() - Date.parse(newest.ts) > STALE_MS;

  return (
    <LiveView items={items} view={view} linesBy={linesBy} shown={shown} loaded={loaded} stale={stale}
      feedError={feedError} runError={runError} liveNote={liveNote} mock={mock} reduced={reduced} pin={pin} serverRecent={serverRecent}
      initialPack={packFromSearch(typeof window !== 'undefined' ? window.location.search : '')}
      initialStage={stageFromSearch(typeof window !== 'undefined' ? window.location.search : '')} syncUrl />
  );
}

const STAGE_KEYS: StageKey[] = ['prompt', 'requirements', 'subsystems', 'layout', 'verification', 'build'];
/** &stage=<key> opens that stage of the pipeline in the panel, so a link points at one stage (e.g. &stage=verification). */
export function stageFromSearch(search: string): StageKey | null {
  const k = new URLSearchParams(search).get('stage');
  return k && (STAGE_KEYS as string[]).includes(k) ? k as StageKey : null;
}

/** ?run=<id>&stage=<key> (or &live): the live view pinned to that run, even when it is done, so a link opens one stage
 * of its pipeline. Not with &packers or &explore, which open their own screens. */
export function liveRunFromSearch(search: string): string | null {
  const q = new URLSearchParams(search);
  const id = q.get('run')?.trim();
  if (!id || q.has('packers') || q.has('explore') || q.has('chart')) return null;
  return q.has('live') || stageFromSearch(search) ? id : null;
}

/** &pack=<variant>&part=<n> (1-based, as people count) opens the packing step-through there, so a link points at one
 * part going in. */
export function packFromSearch(search: string): { vid: string; k: number } | null {
  const q = new URLSearchParams(search);
  const vid = q.get('pack')?.trim();
  if (!vid) return null;
  const n = Number(q.get('part'));
  return { vid, k: Number.isFinite(n) && n >= 1 ? Math.floor(n) - 1 : 0 };
}

// ---------------------------------------------------------------------------------------------- one moment, described
export interface MomentInfo {
  id: string; phase: Phase; vid: string | null; line: LiveLine | null;
  /** The tile's words. */
  kicker: string; label: string;
  who: Who; heading: string;
  /** The agent's own words for the call, quoted, or the packer's note. */
  reason: string | null; note: string | null; result: string | null; tone: 'ok' | 'fail' | 'pending' | null;
  code: { mcp: string | null; cli: string | null; result: string; primary: 'mcp' | 'cli'; title: string; single?: boolean } | null;
  status?: 'ok' | 'fail' | 'unchecked';
  /** The packers a start_run or generate_variants call packs with: what each is, one click from the reason. */
  packers?: string[] | null;
}

interface Ctx { view: RunView | null; line: (vid: string) => LiveLine | null; moments: Moment[]; total: number; calls?: Call[] }

/** What the stage, the panel and the tile show for one moment of the conversation. */
export function describeMoment(m: Moment, ctx: Ctx, index: number): MomentInfo {
  const { view } = ctx;
  const best = view?.bestVariantId ?? view?.rows[0]?.variant_id ?? null;
  const vDone = (vid: string) => { const s = view?.variants[vid]?.record.status; return s === 'done' || s === 'timed_out' || s === 'failed'; };
  if (m.kind === 'call') {
    const c = m.call;
    let phase: Phase = 'empty'; let vid: string | null = null;
    if (c.variantId && view?.variants[c.variantId]) { vid = c.variantId; phase = vDone(vid) ? 'final' : 'live'; }
    else if (view && c.runId === view.runId && c.op !== 'validate_brief') {
      if (c.op === 'start_run') phase = 'bench';
      else if (view.status === 'done' && best) { vid = best; phase = 'final'; }
      else {
        const before = ctx.moments.slice(0, index).reverse().find((x) => x.kind === 'layout');
        if (before && before.kind === 'layout') { vid = before.vid; phase = vDone(vid) ? 'final' : 'live'; } else phase = 'bench';
      }
    }
    return {
      id: m.id, phase, vid, line: vid && phase === 'live' ? ctx.line(vid) : null,
      kicker: WHO_WORD[c.who], label: cap(callWords({ ...c, pending: c.pending }, view?.rows)),
      who: c.who, heading: callSentence(c, view?.rows), reason: c.reason, note: null, packers: packersOfCall(c),
      result: c.error ? c.error.message : c.summary, tone: c.pending ? 'pending' : c.error || c.ok === false ? 'fail' : null,
      code: { mcp: mcpCode(c), cli: cliCode(c), result: resultCode(c), primary: c.via === 'cli' ? 'cli' : 'mcp', title: c.via === 'cli' ? 'The command' : 'The call' },
    };
  }
  if (m.kind === 'layout') {
    const rec = view?.variants[m.vid]?.record;
    const name = layoutName(m.vid, rec, view?.rows);
    if (m.live) {
      const l = ctx.line(m.vid);
      const pct = l && l.evals_budget > 0 ? Math.min(100, Math.round((l.evals / l.evals_budget) * 100)) : null;
      return {
        id: m.id, phase: 'live', vid: m.vid, line: l, kicker: 'Packer', label: `Packing layout ${m.n}`, who: 'packer',
        heading: `Packing layout ${m.n} of ${ctx.total}, ${theLayout(name)}.`, reason: null,
        note: l ? plainNote(l) : 'The packer is placing the parts. Its best layout so far shows on the model each time it improves.',
        result: l ? `Improvement ${l.k}, ${l.placed} of ${l.total} parts inside${pct != null ? `, ${pct}% of the search budget used` : ''}.` : null,
        tone: 'pending',
        code: packerCode(l, ctx.calls ?? [], view),
      };
    }
    const ev = view ? [...view.events].reverse().find((e) => e.kind === 'certify.verdict' && e.variant_id === m.vid) : undefined;
    const d = (ev?.data ?? {}) as { checks_passed?: number; checks_total?: number; certified?: boolean };
    const passed = d.checks_passed ?? rec?.checks_passed ?? 0; const total = d.checks_total ?? rec?.checks_total ?? 0;
    const checked = !!ev || (rec && rec.verdict !== 'not_checked_yet');
    const ok = checked && total > 0 && passed === total;
    const packedEv = view ? view.events.find((e) => e.kind === 'variant.packed' && e.variant_id === m.vid) : undefined;
    const pd = (packedEv?.data ?? {}) as { placed?: number; evals_used?: number };
    return {
      id: m.id, phase: 'final', vid: m.vid, line: null, kicker: checked ? 'Certifier' : 'Packer', label: name,
      who: checked ? 'certifier' : 'packer',
      heading: checked ? `${theLayout(name, true)} ${ok ? `passes all ${total} checks` : `passes ${passed} of ${total} checks`}.` : `${theLayout(name, true)} is packed.`,
      reason: null,
      note: [view && checked ? verdictSentence(view, m.vid) : null, pd.placed != null ? `The packer placed ${pd.placed} parts${pd.evals_used ? ` in ${pd.evals_used.toLocaleString('en-US')} evaluations` : ''}.` : null].filter(Boolean).join(' ') || null,
      result: null, tone: checked ? (ok ? 'ok' : 'fail') : null, status: checked ? (ok ? 'ok' : 'fail') : 'unchecked',
      code: view ? {
        mcp: ev ? `// the certifier's verdict, event ${ev.seq} of the run\n${JSON.stringify(ev.data, null, 2)}` : `get_variant({\n  "run_id": "${view.runId}",\n  "variant_id": "${m.vid}"\n})`,
        cli: `v4/t2s4 variant ${view.runId} ${m.vid}`, result: '// one deterministic check gate, no language model', primary: 'mcp', title: ev ? 'The verdict' : 'The layout',
      } : null,
    };
  }
  const nOk = view?.rows.filter((r) => r.certified).length ?? 0; const n = view?.rows.length ?? 0;
  return {
    id: m.id, phase: best ? 'final' : 'empty', vid: best, line: null, kicker: 'Result', label: 'Run finished', who: 'certifier',
    heading: `Run finished. ${nOk} of ${n} layouts pass every check.`, reason: null,
    note: best ? `The best is ${theLayout(layoutName(best, view?.variants[best]?.record, view?.rows))}. Every step the packer took was recorded, and the story replays it.` : null,
    result: null, tone: nOk ? 'ok' : 'fail', status: nOk ? 'ok' : 'fail',
    code: view ? { mcp: `compare_variants({\n  "run_id": "${view.runId}"\n})`, cli: `v4/t2s4 compare ${view.runId}`, result: `// ${nOk} of ${n} pass every check; ranked best first`, primary: 'mcp', title: 'Compare the layouts' } : null,
  };
}
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** The code panel while the packer works: the packer makes no call, so the panel shows your agent's last real call
 * (often a get_run poll) with one quiet line on what the packer is doing; with no call to show, a short form of the
 * packer's newest line (part names, never long ids cut off at the edge). */
function packerCode(l: LiveLine | null, calls: Call[], view: RunView | null): MomentInfo['code'] {
  const parts = view ? Object.values(view.variants)[0]?.parts ?? [] : [];
  const nameOf = (id: string) => parts.find((p) => p.part_id === id)?.name ?? id;
  const doing = l ? `// meanwhile the packer is on improvement ${l.k}, ${l.placed} of ${l.total} parts inside`
    : '// meanwhile the packer is placing the parts; no layout to show yet';
  const last = [...calls].reverse().find((c) => !c.pending) ?? null;
  if (last) {
    return { mcp: mcpCode(last), cli: cliCode(last), result: `${resultCode(last)}\n${doing}`, primary: last.via === 'cli' ? 'cli' : 'mcp', title: last.via === 'cli' ? 'Your last command' : 'Your agent’s last call' };
  }
  if (!l) return null;
  const short = { k: l.k, evals: Math.round(l.evals), placed: `${l.placed} of ${l.total}`, moved: l.moved.map(nameOf) };
  return { mcp: `// the packer's best layout so far\n${JSON.stringify(short, null, 2)}`, cli: null, result: '', primary: 'mcp', title: 'The packer’s newest line', single: true };
}

// ---------------------------------------------------------------------------------------------- the view
export interface LiveViewProps {
  items: ActivityLine[]; view: RunView | null; linesBy: Record<string, LiveLine[]>; shown: Record<string, number>;
  loaded: boolean; stale?: boolean; feedError?: string | null; runError?: string | null; liveNote?: string | null;
  mock?: boolean; reduced?: boolean;
  /** The run asked for in the URL (?run=<id>), instead of the newest one in the feed. */
  pin?: string | null;
  /** Recent runs from the server, for the waiting screen when the feed names none. */
  serverRecent?: { runId: string; ts: string }[];
  /** For tests and screenshots: the moment picked on the strip. */
  initialPick?: string | null;
  /** For tests: the time the clock shows. */
  nowMs?: number;
  /** For tests and screenshots: open "How we got here" on this link at first. */
  initialTrail?: string | null;
  /** For tests and screenshots: open the packing step-through on this layout at this step, with these steps. */
  initialPack?: { vid: string; k: number } | null;
  steps?: Record<string, StepsLoad>;
  /** Keep &pack and &part in the address bar in step with the step-through (the browser, not tests). */
  syncUrl?: boolean;
  /** For tests and screenshots: the run's pipeline (otherwise read from the server, or the mock's own). */
  pipeline?: GetPipelineOut | null;
  /** For tests and screenshots: open this stage in the panel at first. */
  initialStage?: StageKey | null;
}

/** While the mock replays its run, its stages read as the server's do before the layouts land: the brief's stages are
 * known, the layout is packing and the checks wait for it. */
export function whilePacking(p: GetPipelineOut): GetPipelineOut {
  return {
    ...p, run_status: 'running', variant_id: null, layout_name: null, mass_properties: null,
    headline: 'The parts are being packed; the checks follow on the finished layout.',
    stages: p.stages.map((s) => s.key === 'layout'
      ? { ...s, status: 'running', answer: 'Best so far on the model', sentence: 'The packers are placing the parts; the live view shows the best layout so far.', groups: [], on_fail: null }
      : s.key === 'verification' ? {
        ...s, answer: 'Fit waits for the layout', sentence: 'Power, link, thermal and orbit are checked already; fit and the layout’s centre of mass wait for it.',
        groups: s.groups.map((g) => (g.key === 'fit' ? { ...g, status: 'not_checked' as const, sentence: 'Checked on the packed layout, which is not there yet.', items: [] }
          : g.key === 'mass_balance' ? { ...g, items: g.items.filter((i) => !i.key.startsWith('check:') && !i.key.startsWith('mass:')) } : g)),
      }
        : s.key === 'build' ? { ...s, status: 'not_checked', answer: 'Not started', sentence: 'Waits for a layout.', groups: [] } : s),
  };
}

export function LiveView(p: LiveViewProps) {
  const { items, view, linesBy, shown, mock = false, reduced = false } = p;
  const compact = useMedia('(max-width: 600px)');
  const calls = useMemo(() => callsOf(items), [items]);
  const runId = view?.runId ?? p.pin ?? pinnedRun(items);
  const moments = useMemo(() => momentsOf(calls, view, runId), [calls, view, runId]);
  const { done: nDone, total } = layoutCount(view);
  const line = useCallback((vid: string): LiveLine | null => {
    const ls = linesBy[vid]; if (!ls?.length) return null;
    return ls[Math.max(0, Math.min(ls.length - 1, shown[vid] ?? ls.length - 1))];
  }, [linesBy, shown]);
  const sessionForCtx = useMemo(() => sessionCalls(calls, view?.runId ?? p.pin ?? pinnedRun(items)), [calls, view, p.pin, items]);
  const ctx: Ctx = { view, line, moments, total, calls: sessionForCtx };
  const infos = useMemo(() => moments.map((m, i) => describeMoment(m, ctx, i)), [moments, view, line, total]); // eslint-disable-line react-hooks/exhaustive-deps

  const [pick, setPick] = useState<string | null>(p.initialPick ?? null);
  const [trailOpen, setTrailOpen] = useState(p.initialTrail != null);
  const pickedIdx = pick ? infos.findIndex((x) => x.id === pick) : -1;
  const idx = pickedIdx >= 0 ? pickedIdx : infos.length - 1;
  const cur = idx >= 0 ? infos[idx] : null;
  const live = !!view && (view.status === 'running' || view.status === 'queued');
  const session = sessionCalls(calls, runId);
  const pendingCall = [...session].reverse().find((c) => c.pending) ?? null;
  const waiting = (p.loaded || !!p.feedError) && !pendingCall && (!!p.stale || (!view && !runId && !session.length));
  const nowLine = view ? (followedVariant(view) ? line(followedVariant(view)!) : null) : null;
  const status = statusText({ waiting, view: waiting ? null : view, pendingCall, line: nowLine, error: p.feedError ?? p.runError ?? null, lastCall: session[session.length - 1] ?? null, runId });

  // the packing step-through (docs/agent/live/PACKING-STEPS-BRIEF.md): one finished layout, part by part
  const [pack, setPack] = useState<{ vid: string; k: number } | null>(p.initialPack ?? null);
  const [stepsBy, setStepsBy] = useState<Record<string, StepsLoad>>(p.steps ?? {});
  // the pipeline stage open in the panel (set below, read by the address bar's sync here)
  const [stageKey, setStageKey] = useState<StageKey | null>(p.initialStage ?? null);
  const packVid = pack?.vid ?? null;
  useEffect(() => {
    if (!packVid || !runId || stepsBy[packVid]) return;
    let on = true;
    setStepsBy((x) => ({ ...x, [packVid]: { kind: 'loading' } }));
    loadSteps(runId, packVid).then((s) => { if (on) setStepsBy((x) => ({ ...x, [packVid]: s })); });
    return () => { on = false; };
  }, [packVid, runId]); // eslint-disable-line react-hooks/exhaustive-deps
  const packLoad: StepsLoad | null = pack ? stepsBy[pack.vid] ?? { kind: 'loading' } : null;
  const packSteps: GetStepsOut | null = packLoad?.kind === 'recorded' && packLoad.steps.available && packLoad.steps.placement.frames.length ? packLoad.steps : null;
  const packN = packSteps ? packCount(packSteps) : 0;
  const packK = pack && packSteps ? Math.max(0, Math.min(packN - 1, pack.k)) : 0;
  const canPack = !waiting && !!cur && cur.phase === 'final' && !!cur.vid && view?.variants[cur.vid]?.record.status === 'done'
    && view?.variants[cur.vid]?.record.packer !== 'proposed';
  const openBtn = useRef<HTMLButtonElement>(null);
  const nextRef = useRef<HTMLButtonElement>(null);
  const openPack = () => { if (cur?.vid) setPack({ vid: cur.vid, k: 0 }); };
  const closePack = useCallback(() => { setPack(null); window.setTimeout(() => openBtn.current?.focus(), 0); }, []);
  const stepTo = useCallback((k: number) => setPack((x) => (x ? { ...x, k: Math.max(0, Math.min(Math.max(packN - 1, 0), k)) } : x)), [packN]);
  /** One part on or back, from the step shown now (key repeats never read a stale step). */
  const packNRef = useRef(0);
  packNRef.current = packN;
  const stepBy = useCallback((d: number) => setPack((x) => {
    const n = packNRef.current;   // read when the key lands, so a key pressed as the steps arrive is never lost
    return x && n ? { ...x, k: Math.max(0, Math.min(n - 1, Math.min(x.k, n - 1) + d)) } : x;
  }), []);
  // opening the step-through puts focus on its next-part button, so Enter (or the arrows) goes on part by part
  useEffect(() => { if (pack && packSteps) nextRef.current?.focus(); }, [packVid, !!packSteps]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!p.syncUrl) return;
    const q = new URLSearchParams(window.location.search);
    if (pack) { q.set('pack', pack.vid); q.set('part', String((packSteps ? packK : pack.k) + 1)); } else { q.delete('pack'); q.delete('part'); }
    if (stageKey && !pack) q.set('stage', stageKey); else q.delete('stage');
    const next = q.toString().replace(/(^|&)(mock_hold|mock)=(?=&|$)/g, '$1$2');
    if (next !== window.location.search.replace(/^\?/, '')) window.history.replaceState(null, '', `${window.location.pathname}${next ? `?${next}` : ''}`);
  }, [pack, packK, packSteps, p.syncUrl, stageKey]);

  // the team's pipeline (docs/agent/live/PIPELINE-BRIEF.md): six stages in a row under the header, one in the panel
  const [pipe, setPipe] = useState<GetPipelineOut | null>(p.pipeline ?? null);
  const [pipeNote, setPipeNote] = useState<string | null>(null);
  // V3's long checks (check_structure, attribute_constraints) change the stages without changing the run: read them
  // again when one starts or ends, and every 4 s while one is running
  const computeSig = calls.filter((c) => (c.op === 'check_structure' || c.op === 'attribute_constraints') && c.runId === view?.runId)
    .map((c) => `${c.id}${c.pending ? 'p' : 'd'}`).join(',');
  const [pipeTick, setPipeTick] = useState(0);
  const pipeRunning = !!pipe?.stages.some((s) => s.groups.some((g) => g.items.some((i) => i.key.endsWith(':running'))));
  useEffect(() => {
    if (!pipeRunning || mock || p.pipeline !== undefined) return;
    const t = window.setTimeout(() => setPipeTick((n) => n + 1), 4000);
    return () => window.clearTimeout(t);
  }, [pipeRunning, pipe, mock, p.pipeline]);
  const pipeKey = view ? `${view.runId}|${view.status}|${view.bestVariantId ?? ''}|${view.rows.length}|${computeSig}|${pipeTick}` : null;
  useEffect(() => {
    if (p.pipeline !== undefined) return;
    if (!view || !pipeKey) { setPipe(null); return; }
    if (mock) { setPipe(view.status === 'done' ? mockPipeline as unknown as GetPipelineOut : whilePacking(mockPipeline as unknown as GetPipelineOut)); return; }
    let on = true;
    setPipeNote(null);
    loadPipeline(view.runId).then((x) => { if (on) setPipe(x); })
      .catch((e) => { if (on) { setPipe(null); setPipeNote(`The stages could not be read (${e instanceof Error ? e.message : String(e)}).`); } });
    return () => { on = false; };
  }, [pipeKey, mock]); // eslint-disable-line react-hooks/exhaustive-deps
  // a stage describes the run's best layout, so opening one brings the model back to the latest moment
  const openStage = useCallback((k: StageKey) => { setPack(null); setPick(null); setStageKey((o) => (o === k ? null : k)); }, []);
  const closeStage = useCallback(() => {
    setStageKey((k) => { if (k) window.setTimeout(() => document.querySelector<HTMLElement>(`.pl-tile[data-stage="${k}"]`)?.focus(), 0); return null; });
  }, []);
  const pipeVid = pipe?.variant_id ?? null;
  const pipeRec = pipeVid && view ? view.variants[pipeVid]?.record : undefined;
  // the Layout stage offers the step-through only when the toolbar under the model does not already
  const packFromStage = pipeVid && pipeRec && pipeRec.status === 'done' && pipeRec.packer !== 'proposed'
    ? () => { setStageKey(null); setPack({ vid: pipeVid, k: 0 }); } : null;
  const showPipe = !waiting && !!view;

  // Verification and Build are about things drawn on the model (mounts, the harness channel, the battery, radiation):
  // while one is open on the layout the stages describe, its callouts move onto them
  const focus = !pack && pipe && cur && pipe.variant_id === cur.vid && (stageKey === 'verification' || stageKey === 'build') ? stageKey : null;
  const notes = useMemo<StageNotes>(() => {
    const all = new Map((pipe?.stages ?? []).flatMap((s) => s.groups.flatMap((g) => g.items)).map((i) => [i.key, i]));
    return { bolts: all.get('struct:bolts'), cycles: all.get('power.cycles'), radiation: all.get('gap:radiation'),
      harness: all.get('make:harness'), brackets: all.get('make:brackets') };
  }, [pipe]);
  const stage: LiveStage = useMemo(() => (pack
    ? stageFor({ view, vid: pack.vid, phase: 'final', reduced, pack: packSteps ? { steps: packSteps, k: packK } : null })
    : cur && !waiting
      ? stageFor({ view, vid: cur.vid, phase: cur.phase, line: cur.line, reduced, focus, notes })
      : stageFor({ view: null, vid: null, phase: 'empty', reduced })), [cur, view, waiting, reduced, pack, packSteps, packK, focus, notes]);

  // keyboard: arrows move along the strip
  // going to a moment closes any open stage, so the panel always describes what the model shows
  const go = useCallback((i: number) => {
    const t = infos[Math.max(0, Math.min(infos.length - 1, i))];
    if (t) { setPick(t.id === infos[infos.length - 1]?.id ? null : t.id); setStageKey(null); }
  }, [infos]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (e.metaKey || e.ctrlKey || e.altKey || (t && t.closest('input, textarea, select, [role="tab"], pre, summary'))) return;
      if (pack) {
        if (e.key === 'ArrowLeft') { stepBy(-1); e.preventDefault(); } else if (e.key === 'ArrowRight') { stepBy(1); e.preventDefault(); }
        else if (e.key === 'Home') { stepTo(0); e.preventDefault(); } else if (e.key === 'End') { stepTo(packN - 1); e.preventDefault(); }
        else if (e.key === 'Escape') { closePack(); e.preventDefault(); }
        return;
      }
      if (e.key === 'ArrowLeft') { go(idx - 1); e.preventDefault(); } else if (e.key === 'ArrowRight') { go(idx + 1); e.preventDefault(); } else if (e.key === 'End') { setPick(null); e.preventDefault(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [go, idx, pack, packN, stepTo, stepBy, closePack]);

  const bus = useRef<StageBus>({ anchors: [], points: [] });
  const ctrl = useRef<OrbitControlsImpl | null>(null);
  const [resetN, setResetN] = useState(0);
  const [zoom, setZoom] = useState(1);
  const onZoom = useCallback((z: number) => setZoom((o) => (Math.abs(o - z) / o > 0.01 ? z : o)), []);
  const zoomBy = (k: number) => {
    const c = ctrl.current as unknown as { object: { zoom: number; updateProjectionMatrix(): void }; update(): void } | null;
    if (!c) return;
    c.object.zoom = Math.min(14, Math.max(0.15, c.object.zoom * k)); c.object.updateProjectionMatrix(); c.update(); onZoom(c.object.zoom);
  };
  const pinNumbers = new Map(stage.callouts.filter((c) => c.anchor.kind !== 'none').map((c, i) => [c.id, i + 1]));
  const scaleLen = [200, 100, 50, 20, 10].find((l) => l * zoom <= 110) ?? 10;
  const storyHref = view ? `?run=${encodeURIComponent(view.runId)}${mock ? '&mock=40&mock_hold' : ''}` : null;
  const fromFeed = waiting ? recentRuns(items) : [];
  const recent = fromFeed.length ? fromFeed : (waiting ? (p.serverRecent ?? []).slice(0, 5) : []);
  const atEnd = pickedIdx < 0;

  return (
    <div className="paper story live" data-state={waiting ? 'waiting' : !view ? 'session' : live ? 'live' : 'done'} data-compact={compact} data-pack={pack ? 'on' : undefined} data-pipe={showPipe ? 'on' : undefined}>
      <Header status={status} done={nDone} total={total} live={live || !!pendingCall} waiting={waiting} mock={mock} nowMs={p.nowMs} />
      {showPipe && <PipelineRow data={pipe} open={pack ? null : stageKey} onOpen={openStage} note={pipeNote}
        past={!pack && !atEnd ? { n: idx + 1, total: infos.length, back: live ? 'Back to live' : 'Back to the latest', onBack: () => setPick(null) } : null} />}

      <section className="stage-wrap" aria-label={pack ? 'The model, how the layout was packed' : cur ? `The model, ${cur.label}` : 'The model, an empty frame'}>
        {pack && <PackHud load={packLoad} steps={packSteps} k={packK} onStep={stepTo} onExit={closePack} nextRef={nextRef} />}
        <div className="stage3d">
          <Suspense fallback={<div className="stage-loading">Drawing the model</div>}>
            <StoryStage scene={stage.scene} env={stage.env} bus={bus} ctrlRef={ctrl} resetN={resetN} reserveTop={32} reduced={reduced} compact={compact} onZoom={onZoom} pad={pack ? PACK_PAD : LIVE_PAD} insetLeft={pack && !compact ? PACK_INSET : 0} />
          </Suspense>
          <StageOverlay callouts={stage.callouts} points={[]} bus={bus} compact={compact} card numbers={pinNumbers} stepKey={pack ? `pack-${pack.vid}-${packK}` : `${cur?.id ?? 'empty'}-${cur?.line?.k ?? ''}`} />
        </div>
        {compact && stage.callouts.length > 0 && (
          <ol className="pinned lv-pins" aria-label="On the model">
            {stage.callouts.map((c) => <li key={c.id}><CalloutCard c={c} n={pinNumbers.get(c.id)} full /></li>)}
          </ol>
        )}
        <div className="s-legend" aria-label="Legend">
          {pack && packSteps && (
            <ul className="legend-row pk-key">
              {!isShiftStep(packSteps, packK) && <li><span className="pk-swatch" aria-hidden="true" />The part going in now, drawn dark</li>}
            </ul>
          )}
          {stage.subs.length > 0 && (
            <ul className="legend-row">
              {stage.subs.map((s) => <li key={s ?? 'none'}><span className="sq" style={{ background: paperSub(s) }} aria-hidden="true" />{subLabel(s)}</li>)}
            </ul>
          )}
          {stage.hardware && (
            <ul className="legend-row lv-hw-key">
              {stage.hardware.mounts > 0 && <li><span className="sq" style={{ background: '#c3c6c9', boxShadow: 'inset 0 0 0 1px #3d4756' }} aria-hidden="true" />Mounts, M3 screws and 3 mm spacers</li>}
              {stage.hardware.harness && <li><span className="sq" style={{ background: 'rgba(184, 173, 153, 0.35)', outline: '1px dashed #3d4756', outlineOffset: '-1px' }} aria-hidden="true" />Space kept for cables, routes not designed</li>}
            </ul>
          )}
          {stage.simplified && <p className="legend-note"><WhoGlyph kind="simplified" />{stage.meshes ? 'Parts without an STL are simplified shapes at their catalog size. The rest are drawn from your STL.' : 'Parts are simplified shapes at their catalog size, not their real CAD.'}</p>}
          <div className="s-scale" aria-label={`Scale bar, ${scaleLen} mm`}><span className="s-scale-bar" style={{ width: `${scaleLen * zoom}px` }} /><span>{scaleLen} mm</span></div>
        </div>
        <div className="toolbar-wrap">
          {canPack && !pack && (
            <button type="button" ref={openBtn} className="pk-open" onClick={openPack}>See how it was packed <span aria-hidden="true">→</span></button>
          )}
          {!compact && !(canPack && !pack) && <p className="s-hint">{pack ? 'Drag to turn · scroll to zoom · ← → part by part · Esc back to the live view' : 'Drag to turn · scroll to zoom · ← → move through the run'}</p>}
          <div className="toolbar" role="toolbar" aria-label="View">
            <button type="button" className="tb" onClick={() => setResetN((n) => n + 1)} aria-label="Back to the isometric view" title="Back to the isometric view"><ToolIcon.reset /></button>
            <button type="button" className="tb" onClick={() => zoomBy(1 / 1.25)} aria-label="Zoom out" title="Zoom out"><ToolIcon.minus /></button>
            <button type="button" className="tb" onClick={() => zoomBy(1.25)} aria-label="Zoom in" title="Zoom in"><ToolIcon.plus /></button>
            {!pack && <>
              <span className="tb-sep" aria-hidden="true" />
              <button type="button" className="tb" onClick={() => go(idx - 1)} disabled={idx <= 0} aria-label="Earlier moment" title="Earlier moment"><ToolIcon.prev /></button>
              <button type="button" className="tb" onClick={() => go(idx + 1)} disabled={idx < 0 || idx >= infos.length - 1} aria-label="Later moment" title="Later moment"><ToolIcon.next /></button>
              <span className="tb-label">{infos.length ? `${idx + 1} of ${infos.length}` : 'No calls yet'}</span>
              {!atEnd && <button type="button" className="tb tb-live" onClick={() => setPick(null)}>{live ? 'Back to live' : 'Latest'}</button>}
            </>}
          </div>
        </div>
      </section>

      <aside className="panel lv-panel" aria-label="What is happening">
        {/* Screen readers hear each new moment once, not every better layout. */}
        <p className="sr-only" aria-live="polite">{pack ? packAnnounce(packLoad, packSteps, packK, view) : waiting ? 'Waiting for your agent.' : cur?.heading ?? ''}</p>
        {!pack && stageKey && pipe && showPipe ? (
          <StageDetail data={pipe} stage={stageKey} onClose={closeStage} onStage={(k) => setStageKey(k)} onPack={canPack ? null : packFromStage} />
        ) : (
          <section className="lv-now">
            {pack ? <PackNow steps={packSteps} vid={pack.vid} view={view} /> : waiting ? <Waiting recent={recent} error={p.feedError ?? null} mock={mock} /> : cur ? (
              <Now info={cur} index={idx} count={infos.length} atEnd={atEnd} live={live} storyHref={view?.status === 'done' ? storyHref : null} note={p.liveNote ?? null}
                onTrail={view && view.status === 'done' ? () => setTrailOpen(true) : undefined}
                packersHref={view && view.status === 'done' && view.rows.length ? explorerHref(view.runId, null, mock) : null}
                pipeline={atEnd && view?.status === 'done' && pipe && pipe.run_status === 'done' ? pipe : null} onStage={openStage} />
            ) : (
              <>
                <p className="p-label"><span className="sq" aria-hidden="true" />Now</p>
                <h2 className="p-title">{status}</h2>
              </>
            )}
          </section>
        )}
        {!(stageKey && pipe && showPipe && !pack) && (
          <CodePanel key={pack ? `pack-${pack.vid}` : waiting ? 'connect' : cur?.id ?? 'none'} connect={waiting && !pack}
            code={pack && view ? packCode(view.runId, pack.vid, packSteps, packK, layoutName(pack.vid, view.variants[pack.vid]?.record, view.rows)) : waiting ? { mcp: MCP_ADD, cli: CLI_RUN, result: '', primary: 'mcp', title: 'Connect your agent' } : cur?.code ?? null} />
        )}
      </aside>

      {pack && packSteps && view
        ? <PackStrip steps={packSteps} k={packK} view={view} vid={pack.vid} env={stage.env} onPick={stepTo} />
        : <Strip infos={infos} idx={idx} view={view} env={stage.env} calls={session} onPick={(i) => go(i)} waiting={waiting} live={live} />}
      {trailOpen && view && <Trail view={view} onClose={() => setTrailOpen(false)} storyHref={storyHref} mock={mock} initialOpen={p.initialTrail ?? null} />}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------- header
function Header({ status, done, total, live, waiting, mock, nowMs }: { status: string; done: number; total: number; live: boolean; waiting: boolean; mock: boolean; nowMs?: number }) {
  const [now, setNow] = useState(() => nowMs ?? Date.now());
  useEffect(() => {
    if (nowMs != null) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [nowMs]);
  const d = new Date(now);
  const date = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
  const time = d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  return (
    <header className="topbar">
      <a className="s-brand" href="?">
        <span className="brand-name">Text-to-Spaceship</span>
        <span className="brand-sub">Brief · Pack · Certify</span>
      </a>
      <div className="top-title">
        <h1 className="lv-status">{live && <span className="live-dot" aria-hidden="true" />}{status}</h1>
        <p className="honesty-line">{HONESTY_LINE}{mock ? '. A replayed sample, not a live run' : ''}</p>
      </div>
      <div className="basics lv-basics" aria-label="Progress">
        <div className="lv-box">
          <StoryIcon name="variants" size={18} />
          <span className="counter-t">Layouts <b>{waiting || !total ? '0/0' : `${done}/${total}`}</b></span>
          <span className="progress" aria-hidden="true"><span style={{ width: `${total ? (done / total) * 100 : 0}%` }} /></span>
        </div>
        <div className="stamp lv-stamp" aria-label={`${date}, ${time}`}>
          <span>{date}</span><span>{time}</span>
        </div>
      </div>
    </header>
  );
}

// ---------------------------------------------------------------------------------------------- panel, top
function WhoTag({ who }: { who: Who }) {
  const glyph = who === 'agent' ? 'model' : who === 'you' || who === 'browser' ? 'you' : 'rule';
  return (
    <span className="who" tabIndex={0} aria-label={`${WHO_WORD[who]}. ${WHO_HOW[who]}`}>
      <WhoGlyph kind={glyph} /><span className="who-w" aria-hidden="true">{WHO_WORD[who]}</span>
      <span className="who-tip" aria-hidden="true">{WHO_HOW[who]}</span>
    </span>
  );
}

function Now({ info, index, count, atEnd, live, storyHref, note, onTrail, packersHref, pipeline, onStage }: { info: MomentInfo; index: number; count: number; atEnd: boolean; live: boolean; storyHref: string | null; note: string | null; onTrail?: () => void; packersHref?: string | null; pipeline?: GetPipelineOut | null; onStage?: (k: StageKey) => void }) {
  return (
    <>
      <div className="p-head">
        <p className="p-label"><span className="sq" aria-hidden="true" />{atEnd ? (live ? 'Now' : 'Latest') : `Moment ${index + 1} of ${count}`}</p>
        <WhoTag who={info.who} />
      </div>
      <h2 className="p-title lv-title">{info.heading}</h2>
      {info.reason && (
        <figure className="lv-reason">
          <blockquote>“{info.reason}”</blockquote>
          <figcaption>Your agent’s reason, in its own words</figcaption>
        </figure>
      )}
      {info.packers && <PackerChoice packers={info.packers} explorer={packersHref ?? null} />}
      {info.note && <p className="p-sentence">{info.note}</p>}
      {info.result && (
        <p className={`lv-result${info.tone ? ` lv-${info.tone}` : ''}`}>
          {info.tone === 'fail' ? <StatusShape kind="fail" size={12} /> : info.tone === 'ok' ? <StatusShape kind="ok" size={12} /> : info.tone === 'pending' ? <StatusShape kind="unchecked" size={12} /> : null}
          <span>{info.result}</span>
        </p>
      )}
      {note && info.phase === 'live' && <p className="p-note">{note}</p>}
      {pipeline && onStage && <PipelineSummary data={pipeline} onOpen={onStage} />}
      {storyHref && (
        <div className="actions"><a className="p-primary lv-replay" href={storyHref}>Replay this run step by step <span aria-hidden="true">→</span></a></div>
      )}
      {(onTrail || packersHref) && (
        <div className="lv-more">
          {onTrail && <TrailButton onOpen={onTrail} />}
          {packersHref && <a className="trail-open" href={packersHref}>Compare the packers <span aria-hidden="true">→</span></a>}
        </div>
      )}
    </>
  );
}

/** "Which packers, and why", one click from the agent's reason: each packer's plain name and what it does, the
 * algorithm and internal id one step further, and the explorer once the run is done. The evidence itself is the
 * explorer's and list_packers', so nothing here is a number without its source. */
export function PackerChoice({ packers, explorer }: { packers: string[]; explorer: string | null }) {
  return (
    <details className="lv-choice">
      <summary>Which packers, and what they do</summary>
      <ul>
        {packers.map((p) => (
          <li key={p}>
            <span className="lv-choice-n">{packerKind(p)}</span> {PACKER_KIND[p]?.how ?? 'A packer from V3.'}
            <span className="lv-choice-a">{PACKER_KIND[p]?.algorithm ?? p}, internally {p}</span>
          </li>
        ))}
      </ul>
      {explorer
        ? <a className="trail-open" href={explorer}>Compare them with their benchmark evidence <span aria-hidden="true">→</span></a>
        : <p className="lv-choice-a">The packer explorer, with each packer’s benchmark evidence and sources, opens when the run is done.</p>}
    </details>
  );
}

function Waiting({ recent, error, mock }: { recent: { runId: string; ts: string }[]; error: string | null; mock: boolean }) {
  return (
    <>
      <h2 className="p-title lv-title lv-first">Waiting for your agent.</h2>
      <p className="p-sentence">Design from your own agent or the command line. Each call it makes appears here as it happens, and the CubeSat builds on the model as the packer works.</p>
      {error && <p className="p-note">{error}</p>}
      {recent.length > 0 && (
        <div className="lv-recent">
          <p className="src-w">Recent runs</p>
          <ul>{recent.map((r) => <li key={r.runId}><a href={`?run=${encodeURIComponent(r.runId)}${mock ? '&mock=40&mock_hold' : ''}`}>{r.runId}</a></li>)}</ul>
        </div>
      )}
    </>
  );
}

// ---------------------------------------------------------------------------------------------- panel, the code
const TOK_CLASS: Record<string, string> = { fn: 'tk-fn', key: 'tk-key', str: 'tk-str', num: 'tk-num', lit: 'tk-num', com: 'tk-com', flag: 'tk-flag', p: '' };
export function Code({ text, wrap = false }: { text: string; wrap?: boolean }) {
  const lines = text.split('\n');
  return (
    <pre className={`lv-pre${wrap ? ' lv-wrap' : ''}`} tabIndex={0}>
      <code>
        {lines.map((ln, i) => (
          <span className="lv-ln" key={i}>
            <span className="lv-n" aria-hidden="true">{i + 1}</span>
            <span className="lv-c">{tokenize(ln).map((t, j) => (TOK_CLASS[t.k] ? <span key={j} className={TOK_CLASS[t.k]}>{t.t}</span> : t.t))}{ln === '' ? ' ' : ''}</span>
          </span>
        ))}
      </code>
    </pre>
  );
}

function CodePanel({ code, connect }: { code: MomentInfo['code']; connect: boolean }) {
  const [mode, setMode] = useState<'mcp' | 'cli'>(code?.primary ?? 'mcp');
  const [copied, setCopied] = useState(false);
  if (!code) return <section className="lv-code lv-code-empty" aria-label="The call" />;
  const text = (mode === 'cli' ? code.cli : code.mcp) ?? code.mcp ?? code.cli ?? '';
  const shown = connect
    ? (mode === 'cli' ? `# or run a brief yourself, from the repository folder\n${text}`
      : `# once, from the repository folder\n${text}\n\n# then ask your agent in your own words, e.g.\n# "Design a 3U amateur radio relay with t2s-v4."`)
    : `${text}${code.result ? `\n${code.result}` : ''}`;
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setCopied(true); window.setTimeout(() => setCopied(false), 1600); } catch { setCopied(false); }
  };
  return (
    <section className="lv-code" aria-label={code.title}>
      <div className="lv-code-h">
        <p className="p-label">{code.title}</p>
        {!code.single && code.cli && <div className="lv-seg" role="group" aria-label="Show it as">
          <button type="button" aria-pressed={mode === 'mcp'} onClick={() => setMode('mcp')}>{connect ? 'Claude Code' : 'MCP'}</button>
          <button type="button" aria-pressed={mode === 'cli'} onClick={() => setMode('cli')}>CLI</button>
        </div>}
        <button type="button" className="tb lv-copy" onClick={copy} aria-label={copied ? 'Copied' : 'Copy'} title={copied ? 'Copied' : 'Copy'}>
          {copied ? <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3.5 8.3l3 3 6-6.6" /></svg>
            : <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" aria-hidden="true"><rect x="5.5" y="5.5" width="8" height="8" rx="1" /><path d="M10.5 5.5V3.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2" /></svg>}
        </button>
      </div>
      <Code text={shown} />
      <span className="sr-only" aria-live="polite">{copied ? 'Copied to the clipboard.' : ''}</span>
    </section>
  );
}

// ---------------------------------------------------------------------------------------------- how it was packed
/** Over the stage, as Adrian sketched it: "Part 4 of 6" with the arrows on the left, the used length against the room's
 * length on the right (the stretch this part added in ink, the rest grey), and the way back to the live view. */
function PackHud({ load, steps, k, onStep, onExit, nextRef }: {
  load: StepsLoad | null; steps: GetStepsOut | null; k: number; onStep: (k: number) => void; onExit: () => void;
  nextRef: React.RefObject<HTMLButtonElement | null>;
}) {
  const n = steps ? packCount(steps) : 0;
  const len = steps ? usedLength(steps, k) : null;
  const pct = (x: number) => `${Math.max(0, Math.min(100, (x / (len?.limit || 1)) * 100)).toFixed(2)}%`;
  const grew = len && len.before != null && !(steps && isShiftStep(steps, k)) ? Math.max(0, len.value - len.before) : len && !(steps && isShiftStep(steps, k)) && len.before == null ? len.value : 0;
  const message = !steps ? (load?.kind === 'none' ? `No recorded placing order for this layout. ${load.reason}` : load?.kind === 'recorded' ? 'No recorded placing order for this layout.' : 'Loading the recorded steps.') : null;
  return (
    <div className="pk-hud">
      <div className="pk-nav">
        <p className="pk-count">{steps ? packLabel(steps, k) : 'How it was packed'}</p>
        {steps && <>
          {/* aria-disabled, not disabled: a button that turns disabled under keyboard focus drops the focus to the page */}
          <button type="button" className="tb" onClick={() => { if (k > 0) onStep(k - 1); }} aria-disabled={k <= 0} aria-label="Previous part" title="Previous part"><ToolIcon.prev /></button>
          <button type="button" ref={nextRef} className="tb" onClick={() => { if (k < n - 1) onStep(k + 1); }} aria-disabled={k >= n - 1} aria-label="Next part" title="Next part"><ToolIcon.next /></button>
        </>}
        <button type="button" className="pk-exit" onClick={onExit}>Back to the live view<kbd aria-hidden="true">Esc</kbd></button>
      </div>
      {message && <p className="pk-msg">{message}</p>}
      {len && (
        <div className="pk-len" role="img" aria-label={`Used length ${mm1(len.value)} of ${mm1(len.limit)} mm${grew > 0.05 ? `, ${mm1(grew)} mm of it added by this part` : ''}`}>
          <span className="pk-len-k">Used length</span>
          <span className="pk-bar" aria-hidden="true">
            <span className="pk-bar-was" style={{ width: pct(len.value - grew) }} />
            {grew > 0.05 && <span className="pk-bar-add" style={{ left: pct(len.value - grew), width: pct(grew) }} />}
          </span>
          <span className="pk-len-v" aria-hidden="true"><span className="bv-box">{mm1(len.value)}</span> / {mm1(len.limit)} mm</span>
        </div>
      )}
    </div>
  );
}

function packAnnounce(load: StepsLoad | null, steps: GetStepsOut | null, k: number, view: RunView | null): string {
  if (!steps) return load?.kind === 'loading' ? 'Loading the recorded steps.' : 'No recorded placing order for this layout.';
  if (isShiftStep(steps, k)) return `${packLabel(steps, k)}. ${steps.placement.shift?.sentence ?? ''}`;
  const f = steps.placement.frames[k];
  const parts = view ? Object.values(view.variants)[0]?.parts ?? [] : [];
  return `${packLabel(steps, k)}, ${shortName(partName(parts, f.part_id))}. ${whySentence(f, parts)}`;
}

/** The panel while stepping: the rule, said once, the way the Arduino page explains a lesson beside the board. */
function PackNow({ steps, vid, view }: { steps: GetStepsOut | null; vid: string; view: RunView | null }) {
  const rec = view?.variants[vid]?.record;
  const parts = view?.variants[vid]?.parts ?? [];
  return (
    <>
      <div className="p-head">
        <p className="p-label"><span className="sq" aria-hidden="true" />How it was packed</p>
        <WhoTag who="packer" />
      </div>
      <h2 className="p-title lv-title">{theLayout(layoutName(vid, rec, view?.rows), true)}, one part at a time.</h2>
      {rec && (
        <details className="pk-name">
          <summary><span aria-hidden="true">ⓘ</span> What the name means</summary>
          <p>{variantTip(rec, view?.rows)}</p>
        </details>
      )}
      {steps && <p className="p-sentence">{steps.placement.rule ?? humanize(steps.placement.how, parts)}</p>}
      {steps && <p className="p-note">Each step shows where the packer put the part when it went in. The packer does not record the corners it passed over, so the steps say what each part rests on, not what it beat.</p>}
    </>
  );
}

/** The code panel while stepping: the call that returns these facts, and this step's part of the answer. */
function packCode(runId: string, vid: string, steps: GetStepsOut | null, k: number, name: string): MomentInfo['code'] {
  return {
    mcp: `get_steps({\n  "run_id": "${runId}",\n  "variant_id": "${vid}"\n})`, cli: `v4/t2s4 steps ${runId} ${vid} --json`,
    result: steps ? `// ${theLayout(name)}; ${isShiftStep(steps, k) ? 'placement.shift' : `placement.frames[${k}], trimmed`}\n${stepJson(steps, k)}` : '',
    primary: 'mcp', title: 'The call that returns this',
  };
}

/** The strip while stepping: the packing order, one tile per part (Arduino's lesson cards), the current one marked. */
function PackStrip({ steps, k, view, vid, env, onPick }: { steps: GetStepsOut; k: number; view: RunView; vid: string; env: LiveStage['env']; onPick: (k: number) => void }) {
  const rowRef = useRef<HTMLOListElement>(null);
  const parts = view.variants[vid]?.parts ?? [];
  const frames = steps.placement.frames;
  const n = packCount(steps);
  useEffect(() => {
    const row = rowRef.current; const el = row?.children[k] as HTMLElement | undefined;
    if (!row || !el || row.scrollWidth <= row.clientWidth) return;
    const r = row.getBoundingClientRect(); const e = el.getBoundingClientRect();
    row.scrollTo({ left: Math.max(0, row.scrollLeft + (e.left - r.left) - (row.clientWidth - e.width) / 2), behavior: 'auto' });
  }, [k]);
  const half = env.envelope_mm.map((x) => x / 2) as [number, number, number];
  const thumb = (i: number) => {
    const shift = isShiftStep(steps, i);
    const boxes: IsoBox[] = frames.slice(0, shift ? frames.length : i + 1).map((f, j) => {
      const b = shift ? finalBox(f) : decodedBox(f);
      return { min: b.min, max: b.max, color: !shift && j === i ? CURRENT : paperSub(parts.find((p) => p.part_id === f.part_id)?.subsystem) };
    });
    return <span className="tile-result"><IsoSvg boxes={boxes} envelope={half} ink="#18213d" pad={4} /></span>;
  };
  return (
    <nav className="strip lv-strip" aria-label="The packing order">
      <div className="lv-strip-h">
        <p className="strip-h"><span className="sq" aria-hidden="true" />The packing order</p>
        <p className="lv-strip-n">{frames.length} parts, in the order the packer placed them{steps.placement.shift ? ', then the centre-of-mass shift' : ''}</p>
      </div>
      <ol className="tiles lv-tiles" ref={rowRef}>
        {Array.from({ length: n }, (_, i) => {
          const shift = isShiftStep(steps, i);
          const label = shift ? 'Centre-of-mass shift' : shortName(partName(parts, frames[i].part_id));
          return (
            <li key={i}>
              <button className="tile" aria-current={i === k ? 'step' : undefined} onClick={() => onPick(i)} aria-label={`${shift ? 'After the last part' : `Part ${i + 1} of ${frames.length}`}, ${label}`}>
                <span className="tile-img" aria-hidden="true">{thumb(i)}</span>
                <span className="tile-txt">
                  <span className="tile-k">{shift ? 'Then' : `Part ${i + 1}`}</span>
                  <span className="tile-n">{label}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

// ---------------------------------------------------------------------------------------------- the strip
function Thumb({ info, view, env }: { info: MomentInfo; view: RunView | null; env: LiveStage['env'] }) {
  const st = stageFor({ view, vid: info.vid, phase: info.phase, line: info.line, reduced: true });
  const half = (st.env ?? env ?? DEFAULT_3U).envelope_mm.map((x) => x / 2) as [number, number, number];
  const boxes: IsoBox[] = st.scene.boxes.filter((b) => b.state !== 'bench' && b.state !== 'left_out').map((b) => ({ min: b.min, max: b.max, color: paperSub(b.sub) }));
  return (
    <span className="tile-result">
      <IsoSvg boxes={boxes} envelope={half} ink="#18213d" pad={4} />
      {info.status && <span className={`tile-verdict vst-${info.status}`}><StatusShape kind={info.status} size={12} /></span>}
    </span>
  );
}

function Axis({ calls, view }: { calls: Call[]; view: RunView | null }) {
  const marks = axisMarks(calls, view?.events ?? []);
  if (marks.length < 2) return null;
  const t0 = Date.parse(marks[0].ts); const t1 = Math.max(t0 + 1000, Date.parse(marks[marks.length - 1].ts));
  const rows: { who: AxisRow; label: string }[] = [{ who: 'agent', label: 'Your agent' }, { who: 'packer', label: 'Packer' }, { who: 'certifier', label: 'Certifier' }];
  return (
    <div className="lv-axis" aria-label="Who acted, on one time axis">
      {rows.map((r) => (
        <div className="lv-axis-row" key={r.who}>
          <span className="lv-axis-l">{r.label}</span>
          <span className="lv-axis-track">
            {marks.filter((m) => m.who === r.who).map((m, i) => (
              <i key={i} className={`lv-mk lv-mk-${m.who}${m.poll ? ' lv-mk-poll' : ''}${m.tone ? ` lv-mk-${m.tone}` : ''}`} style={{ left: `${(((Date.parse(m.ts) - t0) / (t1 - t0)) * 100).toFixed(2)}%` }} />
            ))}
          </span>
        </div>
      ))}
    </div>
  );
}
type AxisRow = 'agent' | 'packer' | 'certifier';

function Strip({ infos, idx, view, env, calls, onPick, waiting, live }: {
  infos: MomentInfo[]; idx: number; view: RunView | null; env: LiveStage['env']; calls: Call[]; onPick: (i: number) => void; waiting: boolean; live: boolean;
}) {
  const rowRef = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const row = rowRef.current; const el = row?.children[idx] as HTMLElement | undefined;
    if (!row || !el || row.scrollWidth <= row.clientWidth) return;
    const r = row.getBoundingClientRect(); const e = el.getBoundingClientRect();
    row.scrollTo({ left: Math.max(0, row.scrollLeft + (e.left - r.left) - (row.clientWidth - e.width) / 2), behavior: 'auto' });
  }, [idx, infos.length]);
  const polls = calls.filter((c) => c.op === 'get_run').reduce((n, c) => n + c.count, 0);
  return (
    <nav className="strip lv-strip" aria-label="Replay the run">
      <div className="lv-strip-h">
        <p className="strip-h"><span className="sq" aria-hidden="true" />Replay the run</p>
        {!waiting && infos.length > 0 && <p className="lv-strip-n">{infos.length} {infos.length === 1 ? 'moment' : 'moments'} in order{polls ? `, and your agent checked progress ×${polls}` : ''}. Choose one to see the model as it was then.</p>}
      </div>
      {!waiting && <Axis calls={calls} view={view} />}
      {waiting || !infos.length ? (
        <p className="lv-strip-empty">Each call your agent makes appears here as a tile, with the model as it stood then.</p>
      ) : (
        <ol className="tiles lv-tiles" ref={rowRef}>
          {infos.map((t, i) => (
            <li key={t.id}>
              <button className="tile" aria-current={i === idx ? 'step' : undefined} onClick={() => onPick(i)}
                aria-label={`${i + 1}. ${t.label}. ${t.kicker}${i === infos.length - 1 && live ? ', now' : ''}`}>
                <span className="tile-img" aria-hidden="true"><Thumb info={t} view={view} env={env} /></span>
                <span className="tile-txt">
                  <span className="tile-k">{i + 1} · {t.kicker}</span>
                  <span className="tile-n">{t.label}</span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </nav>
  );
}
