// The one data module. It loads a run either from the committed fixture (v4/fixtures/run-sample, the default) or
// from the V4 REST API (?run=<run_id>), and maps both to the same RunView, so the screen never knows which it got.
// REST routes used (v4/server/t2s_v4/api.py): GET /api/v4/runs/{id}, GET /compare, GET /variants/{vid},
// POST /variants/{vid}/certify, GET /variants/{vid}/checks/{check}, GET /variants/{vid}/outputs/bom.
// Checked against real payloads: src/test-data/*.json are answers recorded from the live API (live.test.tsx).
import type { BomRow, CertifyLayoutOut, CompareRow, CompareVariantsOut, Envelope, ErrorPayload, ExplainCheckOut, GetOutputsOut, GetPipelineOut, GetRunOut, GetStepsOut, GetVariantOut, ListPackersOut, RunEvent, RunPart, RunRecord, RunStatus, Verdict, VariantRecord, Hardware } from './types';
import type { StepsLoad } from './story';
import { CUSTOM_NOT_CHECKED_YET_BASE, HONESTY_LABELS, NOT_CHECKED_YET_BASE } from './types';

export type RunSource = { kind: 'fixture' } | { kind: 'live'; runId: string };

export interface VariantView {
  record: VariantRecord; parts: RunPart[]; envelope: Envelope;
  /** Mounts and the harness channel of the finished layout (get_variant), drawn with it. */
  hardware?: Hardware[];
  /** Made for an older brief revision than the run's current one: never shown as current. */
  stale: boolean;
}

export interface RunView {
  source: RunSource;
  /** True for the committed fixture: its poses were placed by hand. */
  sample: boolean;
  runId: string;
  title: string;
  missionSummary: string | null;
  status: RunStatus;
  verdict: Verdict;
  verdictReason: string | null;
  bestVariantId: string | null;
  briefRev: number;
  /** Every part in the run, the union over variants (one list in the fixture). */
  parts: RunPart[];
  notCheckedYet: string[];
  /** False when the source only gave the base list (the REST API does not serve the run's own extra lines yet). */
  notCheckedYetComplete: boolean;
  labels: string[];
  wallS: number | null;
  rows: CompareRow[];
  variants: Record<string, VariantView>;
  events: RunEvent[];
}

const API = '/api/v4';

/** Which screen a query opens. No query is the live screen (it follows the activity feed); ?run=<id>, ?sample or
 * ?variant=<id> is a run (the live screen while that run packs, the story once it is done). */
export function screenFromSearch(search: string): 'live' | 'run' {
  const q = new URLSearchParams(search);
  return q.get('run')?.trim() || q.has('sample') || q.has('variant') ? 'run' : 'live';
}

/** A run opens on the packing story; &explore (or the variants chart, &chart) opens the detailed Run screen, and
 * &packers the packer explorer (each packer's recorded search, animated, and its benchmark evidence). */
export function runModeFromSearch(search: string): 'story' | 'explore' | 'packers' {
  const q = new URLSearchParams(search);
  return q.has('packers') ? 'packers' : q.has('explore') || q.has('chart') ? 'explore' : 'story';
}

/** ?run=<id> loads that run from the API; anything else loads the fixture. */
export function sourceFromSearch(search: string): RunSource {
  const id = new URLSearchParams(search).get('run')?.trim();
  return id ? { kind: 'live', runId: id } : { kind: 'fixture' };
}

export class LoadError extends Error {
  constructor(message: string, readonly status?: number, readonly code?: string) { super(message); }
}

export type Fetch = (input: string, init?: RequestInit) => Promise<Response>;

/** Every REST call the browser makes says so, so the server logs the browser's own reads as "browser" and leaves
 * them out of the activity feed (live view contract, section 1). */
export const BROWSER_HEADERS: Record<string, string> = { Accept: 'application/json', 'X-T2S-Client': 'browser' };

export async function getJson<T>(fetchImpl: Fetch, url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetchImpl(url, { ...init, headers: { ...BROWSER_HEADERS, ...(init?.headers as Record<string, string> | undefined) } });
  } catch {
    throw new LoadError(`The V4 server did not answer at ${url}. Is it running on port 8769?`);
  }
  const body = await res.json().catch(() => null) as unknown;
  if (!res.ok) {
    const err = (body as ErrorPayload | null)?.error;
    if (err) throw new LoadError(err.message, res.status, err.code);
    if (res.status === 404 && /\/variants\/[^/]+$/.test(url)) {
      throw new LoadError(`The V4 server has no GET route for one variant yet (${url}). Update the server, then reload.`, 404);
    }
    if (res.status >= 500) throw new LoadError(`The V4 server is not answering at ${url} (HTTP ${res.status}). Start it on port 8769, then reload.`, res.status);
    throw new LoadError(`The V4 server answered HTTP ${res.status} for ${url}.`, res.status);
  }
  return body as T;
}

const parseJsonl = (text: string): RunEvent[] =>
  text.split('\n').map((l) => l.trim()).filter(Boolean).map((l) => JSON.parse(l) as RunEvent);

// ---------------------------------------------------------------------------------------------- fixture
export interface FixtureFiles { run: RunRecord; variants: VariantRecord[]; compare: CompareVariantsOut; events: RunEvent[] }

export function fromFixture(f: FixtureFiles): RunView {
  const { run } = f;
  const variants: Record<string, VariantView> = {};
  for (const v of f.variants) variants[v.variant_id] = { record: v, parts: run.parts, envelope: run.envelope, stale: v.brief_rev < run.brief_rev };
  return {
    source: { kind: 'fixture' },
    sample: true,
    runId: run.run_id,
    title: cleanTitle(run.brief.title ?? run.run_id),
    missionSummary: run.brief.mission_summary ?? null,
    status: run.status,
    verdict: run.verdict,
    verdictReason: run.verdict_reason ?? null,
    bestVariantId: run.best_variant_id ?? null,
    briefRev: run.brief_rev,
    parts: run.parts,
    notCheckedYet: run.not_checked_yet,
    notCheckedYetComplete: true,
    labels: run.labels,
    wallS: run.wall_s ?? null,
    rows: withLayoutFacts(f.compare.rows, variants),
    variants,
    events: f.events,
  };
}

export async function loadFixture(): Promise<RunView> {
  const [run, variants, compare, events] = await Promise.all([
    import('../../fixtures/run-sample/run.json'),
    import('../../fixtures/run-sample/variants.json'),
    import('../../fixtures/run-sample/compare.json'),
    import('../../fixtures/run-sample/events.jsonl?raw'),
  ]);
  return fromFixture({
    run: run.default as unknown as RunRecord,
    variants: variants.default as unknown as VariantRecord[],
    compare: compare.default as unknown as CompareVariantsOut,
    events: parseJsonl(events.default),
  });
}

// ---------------------------------------------------------------------------------------------- live API
export interface LiveParts { run: GetRunOut; compare: CompareVariantsOut; variants: GetVariantOut[] }

/** What a custom container leaves out, as service/core.py custom_not_checked() words it from the envelope (the live
 * API does not serve the run's own list). Empty for a CubeSat envelope. */
export function containerNotChecked(env: Envelope | undefined): string[] {
  const c = env?.container;
  if (!env || !c) return [];
  const dims = c.inner_mm.map((x) => +x.toFixed(1)).join(' x ');
  const out = [`This is a custom container, ${c.name ? `${c.name}, ` : ''}a plain box ${dims} mm inside, not a CubeSat frame. The CubeSat checks do not apply and were not run. They are V3's CubeSat frame model (corner rails, 2 mm walls, end plates, harness channel, PC/104 stack), bracket mounting and the CDS centre-of-mass box.`];
  out.push(c.wall_mm != null
    ? `The container's walls (${c.wall_mm} mm) only set the outer size that is drawn; their strength and mass are not modelled, and the mass limit does not count them.`
    : "The container's walls and their mass are not modelled; parts are checked against its inside faces only, and the mass limit does not count the container.");
  out.push('How each part is fixed to the container (brackets, rails, fasteners) is not checked.');
  if (!env.com_box_mm) out.push('No centre-of-mass box is checked, because the brief gives none.');
  return out;
}

/** Maps the three REST answers to a RunView. GET /runs/{id} does not carry the brief or the run's own
 * "not checked yet" lines, so the title comes from the brief id in the event log and the list is the base list. */
export function fromLive(l: LiveParts): RunView {
  const variants: Record<string, VariantView> = {};
  const parts = new Map<string, RunPart>();
  for (const g of l.variants) {
    variants[g.variant.variant_id] = { record: g.variant, parts: g.parts, envelope: g.envelope, stale: g.stale, hardware: g.hardware ?? [] };
    for (const p of g.parts) if (!parts.has(p.part_id)) parts.set(p.part_id, p);
  }
  const ev = l.run.events;
  const briefEv = [...ev].reverse().find((e) => e.kind === 'brief.validated');
  const briefId = (briefEv?.data as { brief_id?: string } | undefined)?.brief_id;
  const reasonNote = l.run.verdict === 'no_certified_layout'
    ? verdictReason([...ev].reverse().find((e) => e.kind === 'note')?.summary ?? null) : null;
  return {
    source: { kind: 'live', runId: l.run.run_id },
    sample: false,
    runId: l.run.run_id,
    title: briefId ? `Brief ${briefId}` : `Run ${l.run.run_id}`,
    missionSummary: null,
    status: l.run.status,
    verdict: l.run.verdict,
    verdictReason: reasonNote,
    bestVariantId: l.run.best_variant_id,
    briefRev: l.run.brief_rev,
    parts: [...parts.values()],
    notCheckedYet: l.variants.some((g) => g.envelope.container)
      ? [...CUSTOM_NOT_CHECKED_YET_BASE, ...containerNotChecked(l.variants.find((g) => g.envelope.container)?.envelope)]
      : [...NOT_CHECKED_YET_BASE],
    notCheckedYetComplete: false,
    labels: l.variants[0]?.labels?.length ? [...l.variants[0].labels] : [...HONESTY_LABELS],
    wallS: eventSpanS(ev),
    rows: withLayoutFacts(l.compare.rows, variants),
    variants,
    events: ev,
  };
}

/** The rows with each layout's budget and size from its record, so names can say how a layout differs (model.ts
 * variantName: "a longer search, 10,000 evaluations"). */
function withLayoutFacts(rows: CompareRow[], variants: Record<string, VariantView>): CompareRow[] {
  return rows.map((r) => {
    const rec = variants[r.variant_id]?.record;
    return rec ? { ...r, budget_evals: rec.budget_evals, form_factor: rec.form_factor } : r;
  });
}

/** The run's closing note without the parts the verdict bar already says ("Run finished in 3.4 s. No certified
 * layout."), so the reason reads once. */
export function verdictReason(note: string | null): string | null {
  if (!note) return null;
  const s = note.replace(/^Run finished in [\d.]+ s\.\s*/, '').replace(/^No certified layout\.\s*/, '').trim();
  return s || null;
}

/** Seconds from the first event to the last certify verdict (or the last event), from the event log. */
export function eventSpanS(ev: RunEvent[]): number | null {
  if (ev.length < 2) return null;
  const last = [...ev].reverse().find((e) => e.kind === 'certify.verdict') ?? ev[ev.length - 1];
  const s = (Date.parse(last.ts) - Date.parse(ev[0].ts)) / 1000;
  return Number.isFinite(s) && s >= 0 ? s : null;
}

const enc = encodeURIComponent;
const runUrl = (runId: string) => `${API}/runs/${enc(runId)}`;
const variantUrl = (runId: string, vid: string) => `${runUrl(runId)}/variants/${enc(vid)}`;

export async function loadLive(runId: string, fetchImpl: Fetch = fetch): Promise<RunView> {
  const [run, compare] = await Promise.all([
    getJson<GetRunOut>(fetchImpl, runUrl(runId)),
    getJson<CompareVariantsOut>(fetchImpl, `${runUrl(runId)}/compare`),
  ]);
  const variants = await Promise.all(compare.rows.map((r) => getJson<GetVariantOut>(fetchImpl, variantUrl(runId, r.variant_id))));
  return fromLive({ run, compare, variants });
}

export function loadRun(source: RunSource, fetchImpl: Fetch = fetch): Promise<RunView> {
  return source.kind === 'live' ? loadLive(source.runId, fetchImpl) : loadFixture();
}

/** Re-runs the one certify gate on a variant (POST, the server recomputes). */
export const certifyVariant = (runId: string, vid: string, fetchImpl: Fetch = fetch) =>
  getJson<CertifyLayoutOut>(fetchImpl, `${variantUrl(runId, vid)}/certify`, { method: 'POST' });

/** One get_run long-poll: answers at once when there are events after sinceSeq or the run is over, else waits up to
 * waitS (at most 30) seconds. */
export const pollRun = (runId: string, sinceSeq: number, waitS: number, fetchImpl: Fetch = fetch) =>
  getJson<GetRunOut>(fetchImpl, `${runUrl(runId)}?since_seq=${sinceSeq}&wait_s=${Math.min(30, Math.max(0, waitS))}`);

const isRunning = (s: RunStatus) => s === 'running' || s === 'queued';

/** Follows a live run: loads it, then long-polls get_run and reloads the whole view whenever a new event lands or the
 * status changes, until the run is over or the signal aborts. Every view handed to onView is complete and current
 * at the moment it was read, so a screen never keeps an older result on show as the current one. */
export async function followRun(
  runId: string, onView: (v: RunView) => void,
  opts: { signal?: AbortSignal; fetchImpl?: Fetch; waitS?: number } = {},
): Promise<RunView> {
  const f = opts.fetchImpl ?? fetch;
  let view = await loadLive(runId, f);
  if (opts.signal?.aborted) return view;
  onView(view);
  let seq = view.events.length ? view.events[view.events.length - 1].seq : 0;
  let status = view.status;
  while (isRunning(status) && !opts.signal?.aborted) {
    const r = await pollRun(runId, seq, opts.waitS ?? 20, f);
    if (opts.signal?.aborted) break;
    if (r.last_seq !== seq || r.status !== status) {
      view = await loadLive(runId, f);
      if (opts.signal?.aborted) break;
      onView(view);
    }
    seq = Math.max(seq, r.last_seq);
    status = r.status;
  }
  return view;
}

const postJson = <T>(fetchImpl: Fetch, url: string, body: unknown) =>
  getJson<T>(fetchImpl, url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

export const explainCheck = (runId: string, vid: string, check: string, fetchImpl: Fetch = fetch) =>
  getJson<ExplainCheckOut>(fetchImpl, `${variantUrl(runId, vid)}/checks/${enc(check)}`);

export async function getBom(view: RunView, vid: string, fetchImpl: Fetch = fetch): Promise<BomRow[]> {
  if (view.source.kind === 'fixture') return view.variants[vid]?.record.bom ?? [];
  return (await getJson<GetOutputsOut>(fetchImpl, `${variantUrl(view.runId, vid)}/outputs/bom`)).rows;
}

/** The rule each check enforces, as service/core.py RULE_TEXT words it. The live API serves it per check
 * (explain_check); the fixture has no server, so this copy fills in. */
export const RULE_TEXT: Record<string, string> = {
  layout_validated: 'The certifier must prove every packed part at least 2.2 mm from every other part and at least 1.2 mm from the walls, rails, harness channel and bracket reserves, with no engineering violation (Stage 2, VALIDATED, ENGINEERING-CONSTRAINED).',
  form_factor: 'The layout must be packed in the CubeSat size the brief asks for.',
  container: "The layout must be packed for the brief's custom container, a plain rectangular box that is not a CubeSat frame. Whether every part sits inside it is the layout check.",
  required_parts: 'Every part the brief requires must be in the design, in the asked quantity.',
  required_subsystems: 'Every subsystem the brief requires must have at least one part.',
  max_mass_kg: "Packed parts, external hardware and the frame, at catalog masses, must not exceed the brief's mass limit.",
  com_offset_max_mm: "The centre of mass of the packed parts (frame and external hardware excluded) must lie within the brief's distance of the envelope centre.",
  min_clearance_mm: "The smallest certified gap between packed parts must be at least the brief's clearance.",
  engineering_violations: 'Nothing may reach past the end plate, every part must be mounted, and the centre of mass of the packed parts must sit inside the CDS Rev 14.1 box.',
  all_parts_placed: 'The packer must place every packed part.',
};

/** A custom container has no CubeSat frame, so these rules read differently there (service/core.py
 * CUSTOM_RULE_TEXT). Without them a container run would show walls, rails, the harness channel and the frame
 * until explain_check answers, or for good when it fails. */
export const CUSTOM_RULE_TEXT: Record<string, string> = {
  layout_validated: "The certifier must prove every packed part at least 2.2 mm (or the brief's larger min_clearance_mm) from every other part and at least 1.2 mm from the container's inside faces. No CubeSat frame rules apply (no rails, end plates, harness channel or brackets).",
  max_mass_kg: "Packed parts and external hardware, at catalog masses, must not exceed the brief's mass limit. The container's own mass is not counted.",
  com_offset_max_mm: "The centre of mass of the packed parts (external hardware excluded) must lie within the brief's distance of the container centre.",
  engineering_violations: 'When the brief gives a centre-of-mass box, the centre of mass of the packed parts must sit inside it. When it gives none, this check does not apply and is not counted. The CubeSat rules this check holds for a CubeSat (end plate overflow, mounting, the CDS box) do not apply.',
};

/** The rule text shown before explain_check answers (or when it cannot): the container wording for a run packed in
 * a custom container, the CubeSat wording otherwise. */
export const ruleFallback = (check: string, container: boolean): string | null =>
  (container ? CUSTOM_RULE_TEXT[check] : undefined) ?? RULE_TEXT[check] ?? null;

export const cleanTitle = (t: string) => t.replace(/\s*\(V4 fixture\)\s*$/, '');

// ---------------------------------------------------------------------------------------------- recorded steps
const stepsUrl = (runId: string, vid: string) => `${variantUrl(runId, vid)}/steps`;

/** get_steps for one variant. A server without the route, a variant with no recording (available false) and a failed
 * request all come back as kind 'none' with a plain reason, so the story still tells steps 1-3 and 6-8. */
export async function loadSteps(runId: string, vid: string, opts: { fetchImpl?: Fetch } = {}): Promise<StepsLoad> {
  const f = opts.fetchImpl ?? fetch;
  try {
    const s = await getJson<GetStepsOut>(f, stepsUrl(runId, vid));
    if (s.schema !== 't2s-steps/1') return { kind: 'none', reason: `The server answered with steps schema ${String(s.schema)}, which this page does not read.` };
    if (s.available) return { kind: 'recorded', steps: s };
    return { kind: 'none', reason: s.reason ?? 'The packer did not record steps for this layout.' };
  } catch (e) {
    const le = e instanceof LoadError ? e : null;
    return { kind: 'none', reason: le?.status === 404 && !le.code ? 'This V4 server does not serve recorded steps yet.' : (le?.message ?? 'The recorded steps could not be loaded.') };
  }
}

// ---------------------------------------------------------------------------------------------- the packers
/** list_packers: every packer, its benchmark evidence with the source named, and (with a run) how each did there. */
export const loadPackers = (runId: string | null, fetchImpl: Fetch = fetch) =>
  getJson<ListPackersOut>(fetchImpl, `${API}/packers${runId ? `?run_id=${encodeURIComponent(runId)}` : ''}`);

/** The team's six stages for a run (GET /runs/{id}/pipeline, t2s-pipeline/1): every check with its source. */
export const loadPipeline = (runId: string, variantId: string | null = null, fetchImpl: Fetch = fetch) =>
  getJson<GetPipelineOut>(fetchImpl, `${API}/runs/${encodeURIComponent(runId)}/pipeline${variantId ? `?variant_id=${encodeURIComponent(variantId)}` : ''}`);

// ---------------------------------------------------------------------------------------------- the brief's words
/** Brief files in this repo, read as raw text so their sha256 can be checked against the run's. */
const BRIEF_FILES: Record<string, () => Promise<unknown>> = import.meta.glob(
  ['../../fixtures/briefs/*.json', '../../../benchmarks/briefs/*.json'], { query: '?raw', import: 'default' },
);

export interface BriefWords { title: string | null; summary: string | null; how: string }

/** Python's json.dumps(obj, indent=2) + "\n" of a JSON text, number literals kept as Python would print them: the
 * bytes V4 hashes when a brief arrives as an object (t2s_v4/briefs.py brief_bytes). */
export function pyJsonDumps(text: string): string {
  let i = 0;
  const ws = () => { while (i < text.length && /\s/.test(text[i])) i += 1; };
  const str = (): string => {
    const start = i; i += 1;
    while (text[i] !== '"') i += text[i] === '\\' ? 2 : 1;
    i += 1;
    const v = JSON.parse(text.slice(start, i)) as string;
    return JSON.stringify(v).replace(/[\u007f-￿]/g, (ch) => `\\u${ch.charCodeAt(0).toString(16).padStart(4, '0')}`);
  };
  const numLit = (lit: string): string => {
    if (!/[.eE]/.test(lit)) return BigInt(lit).toString();
    const x = Number(lit);
    if (Number.isInteger(x) && Math.abs(x) < 1e16) return `${x.toFixed(0)}.0`;
    const a = Math.abs(x);
    if (a >= 1e-4 && a < 1e16) return String(x);
    const [mant, ex] = x.toExponential().split('e');
    const n = Number(ex);
    return `${mant}e${n < 0 ? '-' : '+'}${String(Math.abs(n)).padStart(2, '0')}`;
  };
  const val = (ind: string): string => {
    ws();
    const ch = text[i];
    if (ch === '{' || ch === '[') {
      const close = ch === '{' ? '}' : ']';
      i += 1; ws();
      if (text[i] === close) { i += 1; return ch + close; }
      const inner = `${ind}  `; const items: string[] = [];
      for (;;) {
        ws();
        if (ch === '{') { const k = str(); ws(); i += 1; items.push(`${inner}${k}: ${val(inner)}`); } else items.push(`${inner}${val(inner)}`);
        ws();
        if (text[i] === ',') { i += 1; continue; }
        i += 1; break;
      }
      return `${ch}\n${items.join(',\n')}\n${ind}${close}`;
    }
    if (ch === '"') return str();
    const m = /^(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null)/.exec(text.slice(i));
    if (!m) throw new Error(`not JSON at ${i}`);
    i += m[0].length;
    return /^[tfn]/.test(m[0]) ? m[0] : numLit(m[0]);
  };
  return `${val('')}\n`;
}

async function sha256Hex(text: string): Promise<string | null> {
  const subtle = globalThis.crypto?.subtle;
  if (!subtle) return null;
  const d = await subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(d)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

/** The brief's own title and mission summary, when a copy this page can see hashes to the run's brief_sha256: a brief
 * file in the repo named after the brief id (or text an older version of this page kept for its tab). Null when nothing matches, so
 * the story never quotes words that are not the run's. */
export async function findBriefWords(runId: string, briefId: string | null, sha: string | null): Promise<BriefWords | null> {
  if (!sha) return null;
  const tries: { text: string; how: string }[] = [];
  try { const t = globalThis.sessionStorage?.getItem(`t2s-brief:${runId}`); if (t) tries.push({ text: t, how: 'The brief this browser tab sent, matched to the run by its sha256.' }); } catch { /* no storage */ }
  if (briefId) {
    const key = Object.keys(BRIEF_FILES).find((k) => k.endsWith(`/${briefId}.json`));
    if (key) {
      const t = await BRIEF_FILES[key]() as string;
      tries.push({ text: t, how: `The brief file ${key.replace(/^(\.\.\/)+/, '')}, matched to the run by its sha256.` });
    }
  }
  for (const t of tries) {
    const raw = await sha256Hex(t.text);
    let py: string | null = null;
    try { py = await sha256Hex(pyJsonDumps(t.text)); } catch { py = null; }
    if (raw === sha || py === sha) {
      try {
        const b = JSON.parse(t.text) as { title?: string; mission_summary?: string };
        return { title: b.title ? cleanTitle(b.title) : null, summary: b.mission_summary ?? null, how: t.how };
      } catch { return null; }
    }
  }
  return null;
}

/** The brief's own title for a header: its words when matched by sha256, else the brief.json the run wrote (served
 * read-only next to the run's files), else the title the view was built with. */
export async function briefTitle(view: RunView): Promise<string> {
  const ref = briefRef(view);
  const w = await findBriefWords(view.runId, ref.id, ref.sha).catch(() => null);
  if (w?.title) return w.title;
  if (view.source.kind === 'live') {
    try {
      const r = await fetch(`${API}/files/runs/${encodeURIComponent(view.runId)}/brief.json`, { headers: BROWSER_HEADERS });
      if (r.ok) { const b = await r.json() as { title?: string }; if (b.title) return cleanTitle(b.title); }
    } catch { /* fall back */ }
  }
  return view.title;
}

/** The brief id and sha256 the run recorded (its brief.validated event). */
export function briefRef(view: RunView): { id: string | null; sha: string | null } {
  const e = [...view.events].reverse().find((x) => x.kind === 'brief.validated');
  const d = (e?.data ?? {}) as { brief_id?: string; brief_sha256?: string };
  return { id: d.brief_id ?? null, sha: d.brief_sha256 ?? null };
}

/** generate_build_log: writes the run's record as one static page in the V4 data folder (buildlogs/<run_id>/). */
export interface BuildLogOut { run_id: string; path: string; size_bytes: number; sha256: string; events: number; variants: number; verdict: Verdict; steps: string[]; gaps: string[] }
/** Where the API serves the run record page that generate_build_log writes (GET /api/v4/files/buildlogs/...). */
export const recordUrl = (runId: string) => `/api/v4/files/buildlogs/${encodeURIComponent(runId)}/index.html`;
export const generateBuildLog = (runId: string, fetchImpl: Fetch = fetch) => postJson<BuildLogOut>(fetchImpl, `${runUrl(runId)}/buildlog`, {});
