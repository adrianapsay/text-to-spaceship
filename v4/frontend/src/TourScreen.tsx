// The tour of a finished run (?run=<id>&tour, &play to play itself): the design told in steps on the model alone,
// after the explainer references (CDFAM "how it flies", nTop): one full-bleed model, the one accent on what the step is
// about, a few tags on it, one caption card with the step counter and a segmented progress bar, a title top left and
// a one-line legend top right. The steps and their numbers come from the run (tourScene.ts).
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import { loadPipeline, loadRun, loadSteps, type RunView } from './data';
import type { GetPipelineOut, GetStepsOut } from './types';
import { hasSteps } from './story';
import type { Projected, StageBus } from './StoryStage';
import type { Callout } from './story';
import { tourSteps, type TourExtras, type TourCatalog } from './tourScene';

const NO_EXTRAS: TourExtras = {};
import './tour.css';

const StoryStage = lazy(() => import('./StoryStage'));

/** The agents' own words for the agents demo, put on the page by the recorder (e2e/demo-tour.mjs) from the saved run:
 * per stage agent its calls with their reasons and the first lines of its report, verbatim. */
export interface TourConvo {
  prompt: string; answer: string | null;
  stages: Record<string, { title: string; agent: string; calls: { op: string; args: string; reason: string | null; result: string | null }[]; report: string[] }>;
  /** The whole conversation in order (the mcp demo): the person, the lead, each hand-off and each agent's calls. */
  transcript?: TEntry[];
}
type TEntry = { k: 'you'; text: string } | { k: 'claude'; text: string } | { k: 'agent'; agent: string }
  | { k: 'call'; stage: string; op: string; args: string; reason: string | null; result: string | null; n: number };

/** How far into the conversation each step is: the step's own calls (by its agent), found after the previous step's
 * place; a step with none keeps the previous place. The first step is the prompt, the last the whole conversation. */
function transcriptPlaces(keys: string[], tr: TEntry[]): number[] {
  let at = 0;
  return keys.map((key, n) => {
    if (n === 0) return (at = 0);
    if (n === keys.length - 1) return (at = tr.length - 1);
    const ops = STEP_OPS[key] ?? []; const who = AGENT_OF[key];
    const mine = (e: TEntry) => e.k === 'call' && ops.includes(e.op) && (!who || e.stage === who);
    let j = tr.findIndex((e, x) => x > at && mine(e));
    if (j < 0) return at;
    while (j + 1 < tr.length && mine(tr[j + 1])) j += 1;
    return (at = j);
  });
}
const AGENT_OF: Record<string, string> = {
  read: 't2s-requirements', requirements: 't2s-requirements', catalog: 't2s-subsystems', parts: 't2s-subsystems', packing: 't2s-layout', com: 't2s-layout',
  mounts: 't2s-verification', loads: 't2s-verification', power: 't2s-verification', thermal: 't2s-verification', radiation: 't2s-verification', cables: 't2s-verification',
  link: 't2s-verification', open: 't2s-verification', worst: 't2s-verification', estimates: 't2s-verification',
  www: 't2s-verification', build: 't2s-build',
};
/** Steps whose check V4 gained after a recorded run: the operation the agents would call (none: computed with the
 * pipeline). When the recorded conversation does not call it, the terminal says so instead of replaying a report that
 * predates the check. */
const AFTER_RUN: Record<string, string | null> = { cables: 'route_harness', radiation: 'check_radiation' };
/** The calls each step comes from, shown first in the terminal (the agent's other calls follow, then "… more"). */
const STEP_OPS: Record<string, string[]> = {
  read: ['read_sentence'], requirements: ['validate_brief', 'check_design'], catalog: ['list_catalog'], parts: ['list_catalog', 'check_design'],
  packing: ['recommend_packers', 'start_run', 'get_run', 'generate_variants', 'compare_variants'], com: ['compare_variants', 'get_variant'],
  cables: ['route_harness'], loads: ['check_structure'], power: ['check_power', 'check_battery'], worst: ['check_power'],
  estimates: ['check_thermal', 'check_orbit_life', 'check_battery'], thermal: ['check_thermal'], link: ['get_pipeline'],
  radiation: ['check_radiation'], open: ['get_pipeline', 'certify_layout', 'explain_check'], www: ['what_would_work'],
  build: ['get_outputs', 'export_package', 'generate_build_log'],
};
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
/** Hold multipliers: the team demo reads slower, the one-minute demo faster. */
const PACE: Record<string, number> = { team: 1.45, minute: 0.5, agents: 1.6, mcp: 0.75 };
/** Paces that leave out the detail steps. */
const SHORT = new Set(['minute', 'mcp']);

export function TourScreen({ runId, play: autoplay, pace = null, only = null, variant = null }: { runId: string; play: boolean; pace?: string | null; only?: string | null; variant?: string | null }) {
  const convo = (window as unknown as { __T2S_CONVO?: TourConvo }).__T2S_CONVO ?? null;
  // V6's answers the agent got (read_sentence, what_would_work), passed in by a recording; the page never calls them
  // itself, since read_sentence loads V6's library into the server and changes its later answers
  const extras = (window as unknown as { __T2S_EXTRAS?: TourExtras }).__T2S_EXTRAS ?? NO_EXTRAS;
  const mult = PACE[pace ?? ''] ?? 1;
  const FRAME_MS = mult < 1 ? 900 : 1300;
  const [view, setView] = useState<RunView | null>(null);
  const [pipe, setPipe] = useState<GetPipelineOut | null>(null);
  const [steps, setSteps] = useState<GetStepsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    let on = true;
    (async () => {
      try {
        const v = await loadRun({ kind: 'live', runId });
        const p = await loadPipeline(runId, variant).catch(() => null);
        const vid = p?.variant_id ?? v.bestVariantId;
        const s = vid ? await loadSteps(runId, vid).catch(() => null) : null;
        if (!on) return;
        setView(v); setPipe(p); setSteps(s && hasSteps(s) ? s.steps : null); setReady(true);
      } catch (e) {
        if (on) setError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => { on = false; };
  }, [runId, variant]);
  const vid = pipe?.variant_id ?? view?.bestVariantId ?? null;
  const tour = useMemo(() => (view && vid ? tourSteps(view, vid, pipe, steps, extras).filter((t) => (!SHORT.has(pace ?? '') || !t.detail) && (!only || only.split(',').includes(t.key))) : []), [view, vid, pipe, steps, pace, only, extras]);
  const places = useMemo(() => (convo?.transcript ? transcriptPlaces(tour.map((t) => t.key), convo.transcript) : null), [tour, convo]);
  const [i, setI] = useState(0);
  const [k, setK] = useState(0);
  const [playing, setPlaying] = useState(autoplay);
  const step = tour[i];
  const go = useCallback((n: number) => { setI(Math.max(0, Math.min(tour.length - 1, n))); setK(0); }, [tour.length]);
  // the packing step plays its parts in one by one, then holds; any other step holds for its time
  useEffect(() => {
    if (!playing || !step) return;
    const more = k < step.frames - 1;
    const wait = more ? FRAME_MS : Math.max(mult < 1 ? 3800 : 1500, step.holdMs * mult - FRAME_MS * (step.frames - 1));
    const t = window.setTimeout(() => {
      if (more) setK((x) => x + 1);
      else if (i < tour.length - 1) go(i + 1);
      else setPlaying(false);
    }, wait);
    return () => window.clearTimeout(t);
  }, [playing, step, k, i, tour.length, go, mult, FRAME_MS]);
  const [done, setDone] = useState(false);
  useEffect(() => { if (autoplay && !playing && i === tour.length - 1 && tour.length) setDone(true); }, [autoplay, playing, i, tour.length]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'ArrowRight') { go(i + 1); e.preventDefault(); }
      else if (e.key === 'ArrowLeft') { go(i - 1); e.preventDefault(); }
      else if (e.key === ' ') { setPlaying((p) => !p); e.preventDefault(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [go, i]);
  // the packing step starts with every part beside the frame
  useEffect(() => { if (step && step.frames > 1 && !playing) setK(step.frames - 1); }, [step, playing]);

  const bus = useRef<StageBus>({ anchors: [], points: [] });
  const ctrl = useRef<OrbitControlsImpl | null>(null);
  const [resetN] = useState(0);
  const now = step ? step.sceneAt(k) : null;
  const env = view && vid ? view.variants[vid]?.envelope : null;
  const title = pipe?.stages.find((s) => s.key === 'prompt')?.answer || view?.title || '';
  if (error) return <main className="paper tour"><p className="tour-msg">The run could not be read ({error}).</p></main>;
  if (!ready || !view || !step || !now || !env) return <main className="paper tour"><p className="tour-msg">Reading the run.</p></main>;
  const holdS = (FRAME_MS * (step.frames - 1) + Math.max(mult < 1 ? 3800 : 1500, step.holdMs * mult - FRAME_MS * (step.frames - 1))) / 1000;
  const agent = convo ? (AGENT_OF[step.key] ? convo.stages[AGENT_OF[step.key]] : null) : null;
  const later = convo && step.key in AFTER_RUN
    && !Object.values(convo.stages).some((st) => st.calls.some((c) => c.op === AFTER_RUN[step.key]));
  // this step's own calls first, in the order the agent made them, then the agent's others
  const ops = STEP_OPS[step.key] ?? [];
  const stepCalls = agent ? [...agent.calls.filter((c) => ops.includes(c.op)), ...agent.calls.filter((c) => !ops.includes(c.op))] : [];
  const runDay = /run-(\d{4})(\d{2})(\d{2})/.exec(runId);
  return (
    <main className="paper tour" data-step={step.key} data-done={done ? 'yes' : undefined} data-agents={convo ? 'on' : undefined}>
      {convo && (
        <aside className={`tour-term${convo.transcript ? ' tt-full' : ''}`} key={convo.transcript ? 'c-convo' : `c-${AGENT_OF[step.key] ?? step.key}`} aria-label="The agents' conversation, as Claude Code showed it">
          <p className="tt-bar"><i /><i /><i /><span>claude · /t2s-design{runDay ? ` · the run of ${Number(runDay[3])} ${MONTHS[Number(runDay[2]) - 1]}` : ''}</span></p>
          {convo.transcript && places ? (
            <div className="tt-body tt-convo">
              {convo.transcript.slice(0, places[i] + 1).map((e, j) => {
                const fresh = j > (i > 0 ? places[i - 1] : -1);
                const delay = fresh ? `${Math.min(2.4, 0.12 * (j - (i > 0 ? places[i - 1] : -1)))}s` : undefined;
                const now = e.k === 'call' && (STEP_OPS[step.key] ?? []).includes(e.op) && (!AGENT_OF[step.key] || e.stage === AGENT_OF[step.key]);
                const cls = `${fresh ? 'tt-fresh' : ''}${now ? ' tt-now' : ''}`;
                if (e.k === 'you') return <p key={j} className={`tt-you ${cls}`} style={{ animationDelay: delay }}><span>&gt;</span> {e.text}</p>;
                if (e.k === 'claude') return <p key={j} className={`tt-said ${cls}`} style={{ animationDelay: delay }}><span className="tt-dot">⏺</span> {e.text}</p>;
                if (e.k === 'agent') return <p key={j} className={`tt-agent ${cls}`} style={{ animationDelay: delay }}><span className="tt-dot">⏺</span> Agent(<b>{e.agent}</b>)</p>;
                return (
                  <div key={j} className={`tt-call tt-in ${cls}`} style={{ animationDelay: delay }}>
                    <p><span className="tt-dot">⎿</span> <b>{e.op}</b>({e.args}){e.n > 1 && <span className="tt-n"> · {e.n} calls</span>}</p>
                    {e.reason && <p className="tt-reason">“{e.reason}”</p>}
                    {e.result && <p className="tt-res">{e.result}</p>}
                  </div>
                );
              })}
            </div>
          ) : (
          <div className="tt-body">
            {later ? (
              <>
                <p className="tt-agent"><span className="tt-dot">⏺</span> Added after this run</p>
                <div className="tt-msg"><p>The agents’ conversation predates this check, so it does not call it. The app computed it on the same layout before this replay.</p></div>
              </>
            ) : agent ? (
              <>
                <p className="tt-agent"><span className="tt-dot">⏺</span> Agent(<b>{agent.agent}</b>)</p>
                {stepCalls.slice(0, 5).map((c, j) => (
                  <div className="tt-call" key={j}>
                    <p><span className="tt-dot">⏺</span> <b>{c.op}</b>({c.args})</p>
                    {c.reason && <p className="tt-reason">“{c.reason}”</p>}
                    {c.result && <p className="tt-res">⎿ {c.result}</p>}
                  </div>
                ))}
                {stepCalls.length > 5 && <p className="tt-more">… {stepCalls.length - 5} more {stepCalls.length - 5 === 1 ? 'call' : 'calls'}</p>}
                {agent.report.length > 0 && <div className="tt-msg">{agent.report.map((l, j) => <p key={j}>{l}</p>)}</div>}
              </>
            ) : (
              <>
                <p className="tt-prompt"><span>&gt;</span> /t2s-design {convo.prompt}</p>
                {convo.answer && <p className="tt-prompt tt-later"><span>&gt;</span> {convo.answer}</p>}
              </>
            )}
          </div>
          )}
        </aside>
      )}
      <header className="tour-top">
        <div>
          <h1 className="tour-title">{title}</h1>
          <p className="tour-sub">How it was designed · Text-to-Spaceship</p>
        </div>
        {step.legend && (
          <p className="tour-legend" key={step.key}><span className={`tour-mark tour-mark-${step.legend.mark}`} aria-hidden="true" />{step.legend.text}</p>
        )}
      </header>
      <div className="tour-stage">
        <Suspense fallback={null}>
          <StoryStage scene={now.scene} env={env} bus={bus} ctrlRef={ctrl} resetN={resetN} reserveTop={96} reduced={false} compact={false} pad={{ top: 96, foot: 250 }} insetLeft={convo ? 560 : 0} />
        </Suspense>
        <TourTags callouts={now.callouts} bus={bus} stepKey={`${step.key}-${k}`} left={convo ? 600 : 40} />
        {step.panel === 'catalog' && extras.catalog && <CatalogPanel cat={extras.catalog} left={convo ? 600 : 40} />}
      </div>
      <section className="tour-cap" aria-live="polite" key={step.key}>
        <div className="tc-head">
          <p className="tc-n"><b>{String(i + 1).padStart(2, '0')}</b><span>/ {String(tour.length).padStart(2, '0')}</span></p>
          <div className="tc-text">
            <h2 className="tour-h">{step.title}</h2>
            <p className="tour-line">{step.line}</p>
            {step.checked && <p className="tour-checked"><span className="tour-k">Checked with</span> {step.checked}</p>}
          </div>
        </div>
        <div className="tc-ruler" aria-hidden="true">
          {stagesOf(tour).map((g) => (
            <div className="tc-seg" key={g.stage} style={{ flexGrow: g.n }} data-on={g.from + g.n <= i ? 'done' : g.from <= i ? 'now' : undefined}>
              <div className="tc-ticks">
                {Array.from({ length: g.n }, (_, t) => {
                  const j = g.from + t;
                  return <span key={j} data-on={j < i ? 'done' : j === i ? 'now' : undefined}>{j === i && <b style={{ animationDuration: `${playing ? holdS : 0.001}s` }} />}</span>;
                })}
              </div>
              <p className="tc-label">{g.stage}</p>
            </div>
          ))}
        </div>
      </section>
    </main>
  );
}

/** The tour's tags (after the reference's): a small card beside the point it is about, on a short leader with a dot
 * on the point, and a boxed value when it has one. Placed every frame from the stage's projected anchors: on the
 * side away from the model's centre, clear of the title, legend and caption card, and pushed apart so none overlap. */
function TourTags({ callouts, bus, stepKey, left = 40 }: { callouts: Callout[]; bus: React.MutableRefObject<StageBus>; stepKey: string; left?: number }) {
  const tags = useRef<(HTMLDivElement | null)[]>([]);
  const lines = useRef<(SVGLineElement | null)[]>([]);
  const dots = useRef<(SVGCircleElement | null)[]>([]);
  useEffect(() => {
    bus.current.anchors = callouts.map((c) => c.anchor);
    bus.current.onFrame = (anchors: Projected[], _points: Projected[], size: { w: number; h: number }) => {
      const placed: { i: number; side: 1 | -1; x: number; y: number; w: number; h: number; ax: number; ay: number }[] = [];
      anchors.forEach((a, i) => {
        const el = tags.current[i];
        if (!el) return;
        if (!a.on) { el.style.opacity = '0'; lines.current[i]?.setAttribute('opacity', '0'); dots.current[i]?.setAttribute('opacity', '0'); return; }
        const w = el.offsetWidth, h = el.offsetHeight;
        // the model sits in the room right of `left` (the agents' terminal, when shown): a tag goes on the side away
        // from that room's centre, and to the right when it would not fit left of its point
        const side: 1 | -1 = a.x >= (left + size.w) / 2 || a.x - 70 - w < left ? 1 : -1;
        const x = side > 0 ? Math.min(size.w - w - 40, a.x + 70) : Math.max(left, a.x - 70 - w);
        const y = Math.max(110, Math.min(size.h - 330 - h, a.y - 56 - h / 2));
        placed.push({ i, side, x, y, w, h, ax: a.x, ay: a.y });
      });
      for (const side of [1, -1] as const) {
        const col = placed.filter((p) => p.side === side).sort((p, q) => p.y - q.y);
        for (let j = 1; j < col.length; j += 1) col[j].y = Math.max(col[j].y, col[j - 1].y + col[j - 1].h + 12);
      }
      for (const p of placed) {
        const el = tags.current[p.i]!;
        el.style.transform = `translate(${p.x}px, ${p.y}px)`;
        el.style.opacity = '1';
        const ex = p.side > 0 ? p.x : p.x + p.w;
        const ey = p.y + p.h / 2;
        const ln = lines.current[p.i]; const dt = dots.current[p.i];
        if (ln) { ln.setAttribute('x1', String(p.ax)); ln.setAttribute('y1', String(p.ay)); ln.setAttribute('x2', String(ex)); ln.setAttribute('y2', String(ey)); ln.setAttribute('opacity', '1'); }
        if (dt) { dt.setAttribute('cx', String(p.ax)); dt.setAttribute('cy', String(p.ay)); dt.setAttribute('opacity', '1'); }
      }
    };
    return () => { bus.current.onFrame = undefined; };
  }, [callouts, bus]);
  return (
    <div className="tour-tags" key={stepKey}>
      <svg className="tour-leaders" aria-hidden="true">
        {callouts.map((c, i) => <line key={c.id} ref={(r) => { lines.current[i] = r; }} opacity="0" />)}
        {callouts.map((c, i) => <circle key={`d${c.id}`} ref={(r) => { dots.current[i] = r; }} r="4.5" opacity="0" />)}
      </svg>
      {callouts.map((c, i) => (
        <div key={c.id} ref={(r) => { tags.current[i] = r; }} className="tour-tag" data-status={c.status} style={{ opacity: 0 }}>
          <p className="tour-tag-t">{c.title}</p>
          {c.value && <p className="tour-tag-v"><span>{c.value.key}</span><b>{c.value.value}</b>{c.value.unit && <span>{c.value.unit}</span>}</p>}
          {c.short && <p className="tour-tag-s">{c.short}</p>}
        </div>
      ))}
    </div>
  );
}

/** The tour's steps grouped by the pipeline stage they belong to, in order, for the stage ruler. */
function stagesOf(steps: { stage: string }[]): { stage: string; from: number; n: number }[] {
  const out: { stage: string; from: number; n: number }[] = [];
  steps.forEach((s, j) => {
    const last = out[out.length - 1];
    if (last && last.stage === s.stage) last.n += 1; else out.push({ stage: s.stage, from: j, n: 1 });
  });
  return out;
}

/** The parts catalog the agents searched: its size by category (V6's library in the accent), then the parts picked
 * for this satellite with their makers' numbers and where each number comes from. */
function CatalogPanel({ cat, left }: { cat: TourCatalog; left: number }) {
  const cats = cat.cats.slice(0, 12);
  const most = Math.max(...cats.map((c) => c.n), 1);
  const picked = new Set(cat.picks.map((p) => p.label));
  return (
    <div className="tcat" style={{ left }}>
      <section className="tcat-cats" aria-label="The catalog by kind of part">
        <p className="tcat-k">The catalog · {cat.total} parts{cat.lib ? ` · ${cat.lib} from V6’s parts library` : ''}</p>
        {cats.map((c, j) => (
          <div className="tcat-row" key={c.label} style={{ animationDelay: `${0.05 * j}s` }} data-picked={picked.has(c.label) || undefined}>
            <span className="tcat-l">{c.label}</span>
            <span className="tcat-bar" aria-hidden="true">
              <i className="tcat-lib" style={{ width: `${(100 * c.lib) / most}%` }} />
              <i className="tcat-v4" style={{ width: `${(100 * (c.n - c.lib)) / most}%` }} />
            </span>
            <b className="tcat-n">{c.n}</b>
          </div>
        ))}
        {cat.cats.length > cats.length && <p className="tcat-more">and {cat.cats.length - cats.length} more kinds</p>}
      </section>
      <section className="tcat-picks" aria-label="The parts picked for this satellite">
        <p className="tcat-k">Picked for this satellite · {cat.picks.length}</p>
        {cat.picks.map((p, j) => (
          <div className="tcat-pick" key={p.id} style={{ animationDelay: `${0.6 + 0.12 * j}s` }}>
            <p className="tcat-name"><span className={`tcat-src${p.lib ? ' is-lib' : ''}`}>{p.lib ? 'V6 library' : 'V4 catalog'}</span>{p.name}</p>
            <p className="tcat-nums">
              {p.label}{p.mass_kg != null && ` · ${+(p.mass_kg * 1000).toFixed(1)} g`}{p.dims_mm && ` · ${p.dims_mm.map((d) => +d.toFixed(1)).join(' × ')} mm`}{p.host && <span className="tcat-host"> · {p.host}</span>}
            </p>
          </div>
        ))}
      </section>
    </div>
  );
}
