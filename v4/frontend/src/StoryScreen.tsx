// The packing story screen (docs/agent/04-story-design.md section 3): the default view of a run. An Arduino-style
// lesson on paper: a top bar with the run's verdict and a step counter, the isometric model in the centre with at most
// four callouts on dotted leaders, a right panel with tabs (answer first, one sentence, the numbers and sources on
// request), playback controls and a strip of the eight steps. Recorded data is labelled as recorded; a missing
// recording says so on the stage.
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import type { BomRow, Placement, RunPart } from './types';
import { briefRef, findBriefWords, generateBuildLog, getBom, loadSteps, recordUrl, type BriefWords, type RunView } from './data';
import {
  N_STEPS, REPLAY_S, STEPS, SPACE, calloutNumbers, frameCounts, frameMs, improvementAt, improvementBoxes, nextSpeed, paperSub, partCallout, playFromSearch, playReducer,
  reachedSteps, replayEvals, recordedAt, runWord, stamp, stepView, tiedFirst, whyHere, type Callout, type Play, type PlayAction, type StepView, type StepsLoad,
  splitUnchecked,
} from './story';
import { HONESTY_LINE, humanize, kg, startVariant, statusLook, subLabel, variantName, variantTip } from './model';
import { IsoSvg, type IsoBox } from './IsoSvg';
import { CalloutCard, StageOverlay, type OverlayPoint } from './StageOverlay';
import type { StageBus } from './StoryStage';
import { SearchChart } from './SearchChart';
import { Trail, TrailButton } from './Trail';
import { Chevron, STATUS_WORD, StatusShape, Tick, ToolIcon, WhoGlyph, WhoMark, verdictKind } from './StoryIcons';

const StoryStage = lazy(() => import('./StoryStage'));
const LOADING: StepsLoad = { kind: 'loading' };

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

type Tab = 'overview' | 'parts' | 'numbers' | 'sources';
const TABS: { key: Tab; label: string }[] = [
  { key: 'overview', label: 'Overview' }, { key: 'parts', label: 'Parts' }, { key: 'numbers', label: 'Numbers' }, { key: 'sources', label: 'Sources' },
];

export interface StoryProps {
  view: RunView;
  search: string;
  onHome?: () => void;
  /** Opens the detailed Run screen (&explore), keeping the variant. */
  exploreHref: (vid: string | null) => string;
  /** For tests: the steps answer to use instead of fetching. */
  stepsOverride?: StepsLoad;
  briefOverride?: BriefWords | null;
}

export function StoryScreen({ view, search, onHome, exploreHref, stepsOverride, briefOverride }: StoryProps) {
  const q = useMemo(() => new URLSearchParams(search), [search]);
  const [picked, setPicked] = useState<string | null>(() => q.get('variant'));
  const vid = startVariant(view.rows, (id) => !!view.variants[id], picked, view.bestVariantId);
  const reduced = useMedia('(prefers-reduced-motion: reduce)');
  const compact = useMedia('(max-width: 600px)');

  // ------------------------------------------------------------------ recorded steps, per variant
  const [stepsBy, setStepsBy] = useState<Record<string, StepsLoad>>({});
  useEffect(() => {
    if (stepsOverride || !vid || stepsBy[vid]) return;
    if (view.source.kind !== 'live') { setStepsBy((s) => ({ ...s, [vid]: { kind: 'none', reason: 'The sample run has no recorded steps.' } })); return; }
    const rec = view.variants[vid]?.record;
    if (rec && (rec.status === 'packing' || rec.status === 'queued')) return;
    let on = true;
    loadSteps(view.runId, vid).then((s) => { if (on) setStepsBy((x) => ({ ...x, [vid]: s })); });
    return () => { on = false; };
  }, [vid, view, stepsBy, stepsOverride]);
  const steps: StepsLoad = stepsOverride ?? (vid ? stepsBy[vid] : undefined) ?? LOADING;
  const stepsFor = useCallback((id: string): StepsLoad | undefined => (stepsOverride && id === vid ? stepsOverride : stepsBy[id]), [stepsOverride, stepsBy, vid]);

  // ------------------------------------------------------------------ the brief's own words
  const [briefWords, setBriefWords] = useState<BriefWords | null>(briefOverride ?? null);
  const ref = briefRef(view);
  useEffect(() => {
    if (briefOverride !== undefined) return;
    let on = true;
    findBriefWords(view.runId, ref.id, ref.sha).then((w) => { if (on) setBriefWords(w); }).catch(() => undefined);
    return () => { on = false; };
  }, [view.runId, ref.id, ref.sha, briefOverride]);

  // ------------------------------------------------------------------ playback
  const counts = useMemo(() => frameCounts(steps), [steps]);
  const reach = Math.max(1, reachedSteps(view, vid));
  const live = view.status === 'running' || view.status === 'queued';
  const [play, setPlay] = useState<Play>(() => { const p = playFromSearch(search); return { ...p, playing: false, speed: 1 }; });
  const dispatch = useCallback((a: PlayAction) => setPlay((s) => playReducer(s, a, counts, reach)), [counts, reach]);
  const [follow, setFollow] = useState(() => live && !q.has('step'));
  // Following a live run: the story moves to the newest step as events land, and to the result when the run ends.
  useEffect(() => {
    if (!follow) return;
    setPlay((s) => (s.step === reach - 1 ? s : { ...s, step: reach - 1, frame: 0 }));
    if (!live) setFollow(false);
  }, [follow, live, reach]);
  const userDispatch = useCallback((a: PlayAction) => { setFollow(false); dispatch(a); }, [dispatch]);
  useEffect(() => { // keep the frame inside the step's count once the steps answer has arrived (a deep link's frame waits for it)
    if (steps.kind === 'loading') return;
    setPlay((s) => { const n = playReducer(s, { type: 'goto', step: s.step, frame: s.frame }, counts, reach); return n.step === s.step && n.frame === s.frame ? s : n; });
  }, [counts, reach, steps.kind]);
  useEffect(() => {
    if (!play.playing) return;
    const t = window.setTimeout(() => dispatch({ type: 'tick' }), frameMs(play.step, play.speed));
    return () => window.clearTimeout(t);
  }, [play, dispatch]);

  // ------------------------------------------------------------------ step 6 replays every packer's recorded search side by side
  const onVariants = STEPS[play.step].key === 'variants';
  const recordedAll = view.rows.map((r) => stepsFor(r.variant_id)).filter((x): x is Extract<StepsLoad, { kind: 'recorded' }> => x?.kind === 'recorded' && x.steps.available);
  const anyRecorded = recordedAll.length > 0;
  const budget = Math.max(1, ...recordedAll.map((x) => x.steps.search.evals_total));
  // One clock, in evaluations, drives every tile and the large model, so the packers are compared at the same effort.
  // Under reduced motion it steps through the recorded frames without tweening instead of gliding.
  const [replay, setReplay] = useState({ p: 1, run: 0 });
  useEffect(() => {
    if (!onVariants || !anyRecorded) return;
    setReplay((r) => ({ ...r, p: 0 }));
    const t0 = performance.now();
    if (reduced) {
      const id = window.setInterval(() => {
        const q = Math.min(1, Math.floor((performance.now() - t0) / 700 + 1) / 10);
        setReplay((r) => ({ ...r, p: q }));
        if (q >= 1) window.clearInterval(id);
      }, 700);
      return () => window.clearInterval(id);
    }
    let raf = 0;
    const tick = (t: number) => { const q = Math.min(1, (t - t0) / (REPLAY_S * 1000)); setReplay((r) => ({ ...r, p: q })); if (q < 1) raf = requestAnimationFrame(tick); };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [onVariants, anyRecorded, replay.run, reduced]);
  const replayNow = replayEvals(replay.p, budget);
  const replaying = onVariants && anyRecorded && replay.p < 1;
  const restartReplay = useCallback(() => setReplay((r) => ({ p: 0, run: r.run + 1 })), []);

  // ------------------------------------------------------------------ a part clicked on the model
  const [pickedPart, setPickedPart] = useState<string | null>(null);
  const [trailOpen, setTrailOpen] = useState(() => q.has('trail'));
  useEffect(() => { setPickedPart(null); }, [play.step, vid]);
  useEffect(() => {
    if (!onVariants || stepsOverride || view.source.kind !== 'live') return;
    let on = true;
    for (const r of view.rows) {
      const rec = view.variants[r.variant_id]?.record;
      if (!rec || rec.status === 'packing' || rec.status === 'queued') continue;
      loadSteps(view.runId, r.variant_id).then((s) => { if (on) setStepsBy((x) => (x[r.variant_id] ? x : { ...x, [r.variant_id]: s })); });
    }
    return () => { on = false; };
  }, [onVariants, view, stepsOverride]);

  // ------------------------------------------------------------------ the URL follows the step, so a link points at it
  useEffect(() => {
    const u = new URLSearchParams(window.location.search);
    u.set('step', String(play.step + 1));
    if (counts[play.step] > 1) u.set('frame', String(play.frame + 1)); else u.delete('frame');
    if (picked) u.set('variant', picked);
    const next = `?${u.toString()}`;
    if (next !== window.location.search) window.history.replaceState(null, '', `${window.location.pathname}${next}`);
  }, [play.step, play.frame, picked, counts]);

  const inp = useMemo(() => ({ view, vid, steps, briefWords, reducedMotion: reduced }), [view, vid, steps, briefWords, reduced]);
  const base = useMemo(() => stepView(inp, play.step, play.frame), [inp, play.step, play.frame]);
  // Step 6 shows the picked variant large, at the same point of its recorded search as the tiles.
  const replayImp = replaying && vid ? improvementAt(stepsFor(vid), replayNow) : null;
  const replayKey = replaying ? (replayImp ? `i${replayImp.imp.index}` : 'none') : 'end';
  const sv = useMemo(() => {
    if (!base) return base;
    let out = base;
    if (base.key === 'variants' && replayKey !== 'end' && vid) {
      const boxes = improvementBoxes(inp, vid, replayImp?.imp ?? null);
      if (boxes) out = { ...out, scene: { ...out.scene, boxes } };
    }
    const pc = pickedPart ? partCallout(inp, pickedPart) : null;
    if (pc) out = { ...out, callouts: [pc, ...out.callouts.filter((c) => !(c.anchor.kind === 'part' && c.anchor.id === pickedPart))].slice(0, 4) };
    return out;
    // replayKey stands for replayImp
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base, replayKey, vid, inp, pickedPart]);
  const tiles = useMemo(() => STEPS.map((_, i) => stepView(inp, i, Math.floor(((counts[i] ?? 1) - 1) / 2))), [inp, counts]);

  // ------------------------------------------------------------------ keyboard: arrows change step, space plays
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (t && (t.closest('input, textarea, select, [role="tab"], summary, [contenteditable="true"]'))) return;
      if (e.key === 'ArrowRight') { userDispatch({ type: 'next' }); e.preventDefault(); } else if (e.key === 'ArrowLeft') { userDispatch({ type: 'prev' }); e.preventDefault(); } else if (e.key === 'Home') { userDispatch({ type: 'first' }); e.preventDefault(); } else if (e.key === 'End') { userDispatch({ type: 'last' }); e.preventDefault(); } else if (e.key === ' ' && !(t && t.closest('button, a'))) { userDispatch({ type: 'toggle' }); e.preventDefault(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [userDispatch]);

  // ------------------------------------------------------------------ panel tab: Parts opens by default on step 3
  const [tab, setTab] = useState<Tab>('overview');
  useEffect(() => { setTab(STEPS[play.step].key === 'parts' ? 'parts' : 'overview'); }, [play.step]);
  const onPick = useCallback((id: string) => { setPickedPart(id); setTab('parts'); setFollow(false); }, []);
  const [bom, setBom] = useState<{ vid: string; rows: BomRow[] } | null>(null);
  const [bomErr, setBomErr] = useState<string | null>(null);
  // The run record page (generate_build_log). It is written from the run's files each time it is opened (the same run
  // files give the same page), so it is never stale, then opened in a new tab.
  const [record, setRecord] = useState<{ href: string | null; note: string | null; busy: boolean }>({ href: null, note: null, busy: false });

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
  /** Turns the model about its long axis by deg (the keyboard's way to do what dragging does). */
  const turnBy = (deg: number) => {
    const c = ctrl.current as unknown as { object: { position: { x: number; y: number; z: number; sub(v: unknown): unknown }; up: unknown }; target: { x: number; y: number; z: number }; update(): void } | null;
    if (!c) return;
    const a = (deg * Math.PI) / 180; const p = c.object.position; const t = c.target;
    const dx = p.x - t.x; const dy = p.y - t.y;
    p.x = t.x + dx * Math.cos(a) - dy * Math.sin(a); p.y = t.y + dx * Math.sin(a) + dy * Math.cos(a);
    c.update();
  };

  const vv = vid ? view.variants[vid] : undefined;
  const runLook = statusLook(view.verdict, vv?.record.checks_passed ?? 0, vv?.record.checks_total ?? 0);
  const at = stamp(recordedAt(view));
  // The brief title without a trailing note in brackets ("(V4 slice demonstration)"), which is about the file, not the mission.
  const title = (briefWords?.title ?? view.title).replace(/\s*\([^)]*\)\s*$/, '');

  const chooseVariant = (id: string) => { setPicked(id); setBom(null); setFollow(false); restartReplay(); };
  const getTheBom = async () => {
    if (!vid) return;
    setBomErr(null);
    try { setBom({ vid, rows: await getBom(view, vid) }); setTab('parts'); } catch (e) { setBomErr(e instanceof Error ? e.message : String(e)); }
  };
  const openRecord = async () => {
    // The tab opens on the click itself, so no popup blocker stops it; it is pointed at the page once it is written.
    const tab = window.open('', '_blank');
    setRecord((x) => ({ ...x, busy: true, note: null }));
    try {
      const out = await generateBuildLog(view.runId);
      const href = recordUrl(view.runId);
      if (tab) tab.location.href = href;
      setRecord({ href, busy: false, note: `Written from the run's files, ${out.events} events and ${out.variants} variants.` });
    } catch (e) {
      tab?.close();
      setRecord({ href: null, busy: false, note: e instanceof Error ? e.message : String(e) });
    }
  };

  if (!vv || !sv) {
    return (
      <div className="paper story" data-step="waiting">
        <Header title={title} view={view} look={runLook} step={0} reach={reach} at={at} live={live} exploreHref={exploreHref(null)} onHome={onHome} />
        <main className="story-wait" role="status">
          <h1 className="p-title">{live ? 'The run has started.' : 'This run has no layout to tell.'}</h1>
          <p>{live ? 'The story fills in as the packer lands each layout; this page follows it live.' : (view.verdictReason ?? 'No variant was packed.')}</p>
        </main>
      </div>
    );
  }

  const env = vv.envelope;
  const parts = vv.parts;
  const points: OverlayPoint[] = [
    ...sv.scene.measures.filter((m) => m.label && !m.onCard).map((m) => ({ id: `m-${m.id}`, at: [(m.from[0] + m.to[0]) / 2, (m.from[1] + m.to[1]) / 2, (m.from[2] + m.to[2]) / 2] as [number, number, number], kind: 'measure' as const, text: m.label, tone: m.tone })),
    ...sv.scene.labels.map((l) => ({ id: `l-${l.id}`, at: l.at, kind: 'group' as const, text: l.text, swatch: l.swatch })),
    ...(sv.scene.com ? [{ id: 'com', at: sv.scene.com, kind: 'com' as const, tone: sv.scene.comTone === 'ink' ? undefined : sv.scene.comTone }] : []),
  ];
  const pinNumbers = calloutNumbers(sv.callouts, sv.scene.boxes);
  const onVariantsStep = sv.key === 'variants';
  const scaleLen = [200, 100, 50, 20, 10].find((l) => l * zoom <= 110) ?? 10;
  // Room kept at the top of the stage for a notice, so the model never sits under it. The search chart sits in the side
  // panel under the answer (as on a phone), so the model stays the stage's one focal point.
  const reserveTop = 24 + (sv.notice ? 84 : 0) + 8;
  const showSpaceLegend = sv.scene.space.mayUse || sv.scene.space.mustKeep;
  const subsShown = [...new Map(sv.scene.boxes.map((b) => [subLabel(b.sub), b.sub])).entries()];
  const anyStl = sv.scene.boxes.some((b) => b.stl); const anyBox = sv.scene.boxes.some((b) => !b.stl);
  const nextStep = play.step < N_STEPS - 1 && play.step + 1 < reach ? STEPS[play.step + 1] : null;

  return (
    <div className="paper story" data-step={sv.key} data-compact={compact}>
      <Header title={title} view={view} look={runLook} step={play.step + 1} reach={reach} at={at} live={live} exploreHref={exploreHref(vid)} onHome={onHome}
        onTrail={live ? undefined : () => setTrailOpen(true)} />
      {trailOpen && <Trail view={view} onClose={() => setTrailOpen(false)} storyHref={null} />}

      <section className={`stage-wrap${onVariantsStep ? ' is-variants' : ''}`} aria-label={`Step ${play.step + 1} of ${N_STEPS}, ${sv.name}`}>
        <div className="stage3d">
          <Suspense fallback={<div className="stage-loading">Drawing the model</div>}>
            <StoryStage scene={sv.scene} env={env} bus={bus} ctrlRef={ctrl} resetN={resetN} reserveTop={reserveTop} reduced={reduced} compact={compact} onZoom={onZoom}
              insetLeft={onVariantsStep && !compact ? VARIANTS_W : 0} onPick={onPick} />
          </Suspense>
          <StageOverlay callouts={sv.callouts} points={points} bus={bus} compact={compact} numbers={pinNumbers} stepKey={`${sv.key}-${play.frame}-${vid}-${pickedPart ?? ''}`} />
        </div>

        {onVariantsStep && <VariantsGrid view={view} vid={vid} onPick={chooseVariant} stepsFor={stepsFor} evalsNow={replayNow} budget={budget} playing={replaying} any={anyRecorded} onReplay={restartReplay} />}

        {sv.notice && (
          <div className="stage-notes">
            {sv.notice && <div className="note"><p className="note-t"><span className="sq" aria-hidden="true" />{sv.notice.title}</p><p className="note-l">{sv.notice.line}</p></div>}
          </div>
        )}

        {(
          <div className="s-legend" aria-label="Legend">
            {showSpaceLegend && (
              <ul className="legend-row">
                {sv.scene.space.mayUse && <li><span className="lg lg-may" aria-hidden="true" />May use</li>}
                {(sv.scene.space.mustAvoid || sv.scene.measures.some((m) => m.tone === 'err')) && <li><span className="lg lg-avoid" aria-hidden="true" />Must avoid</li>}
                {sv.scene.space.mustKeep && <li><span className="lg lg-keep" aria-hidden="true" />Must keep</li>}
              </ul>
            )}
            {subsShown.length > 0 && (
              <ul className="legend-row">
                {subsShown.map(([label, s]) => <li key={label}><span className="sq" style={{ background: paperSub(s) }} aria-hidden="true" />{label}</li>)}
              </ul>
            )}
            {anyStl && anyBox && <p className="legend-note"><WhoGlyph kind="simplified" />Parts without an STL are simplified shapes at their catalog size. The rest are drawn from your STL.</p>}
            {!anyStl && anyBox && sv.scene.boxes.length > 0 && <p className="legend-note"><WhoGlyph kind="simplified" />Parts are simplified shapes at their catalog size, not their real CAD.</p>}
            <div className="s-scale" aria-label={`Scale bar, ${scaleLen} mm`}><span className="s-scale-bar" style={{ width: `${scaleLen * zoom}px` }} /><span>{scaleLen} mm</span></div>
          </div>
        )}

        <Toolbar sv={sv} play={play} counts={counts} compact={compact}
          dispatch={userDispatch} onReset={() => setResetN((n) => n + 1)} onZoom={zoomBy} onTurn={turnBy} reach={reach} />
      </section>

      <aside className="panel" aria-label="About this step">
        <div className="tabs" role="tablist" aria-label="Step details">
          {TABS.map((t, i) => (
            <button key={t.key} role="tab" id={`tab-${t.key}`} aria-selected={tab === t.key} aria-controls="tabpanel" tabIndex={tab === t.key ? 0 : -1}
              onClick={() => setTab(t.key)}
              onKeyDown={(e) => {
                if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
                const n = TABS[(i + (e.key === 'ArrowRight' ? 1 : TABS.length - 1)) % TABS.length];
                setTab(n.key); document.getElementById(`tab-${n.key}`)?.focus(); e.preventDefault();
              }}>{t.label}</button>
          ))}
        </div>
        <div className="tabpanel" id="tabpanel" role="tabpanel" aria-labelledby={`tab-${tab}`} tabIndex={0}>
          {tab === 'overview' && (
            <Overview sv={sv} compact={compact} onBom={getTheBom} bomErr={bomErr} onRecord={openRecord} record={record}
              notChecked={view.notCheckedYet} parts={parts} numbers={pinNumbers}
              onCheck={() => userDispatch({ type: 'goto', step: 6 })}
              next={nextStep ? { name: nextStep.name, go: () => userDispatch({ type: 'next' }) } : null} />
          )}
          {tab === 'parts' && <PartsTab parts={parts} sv={sv} bom={bom && bom.vid === vid ? bom.rows : null} picked={pickedPart} onPick={setPickedPart} />}
          {tab === 'numbers' && <NumbersTab sv={sv} />}
          {tab === 'sources' && <SourcesTab sv={sv} />}
        </div>
        <details className="cli">
          <summary><span className="sq" aria-hidden="true" />Same data from the CLI</summary>
          <pre>{sv.cli.join('\n')}</pre>
        </details>
      </aside>

      <Strip tiles={tiles} env={env} step={play.step} reach={reach} live={live} onGo={(i) => userDispatch({ type: 'goto', step: i })} view={view} vid={vid} />
    </div>
  );
}

// ---------------------------------------------------------------------------------------------- header
function Header({ title, view, look, step, reach, at, live, exploreHref, onHome, onTrail }: {
  title: string; view: RunView; look: ReturnType<typeof statusLook>; step: number; reach: number; at: ReturnType<typeof stamp>;
  live: boolean; exploreHref: string; onHome?: () => void; onTrail?: () => void;
}) {
  const kind = live ? 'unchecked' : verdictKind(view.verdict);
  return (
    <header className="topbar">
      <a className="s-brand" href="?" onClick={(e) => { if (onHome) { e.preventDefault(); onHome(); } }}>
        <span className="brand-name">Text-to-Spaceship</span>
        <span className="brand-sub">Brief · Pack · Certify</span>
      </a>
      <div className="top-title">
        <h1>{title}</h1>
        <p className="honesty-line">{HONESTY_LINE}{view.sample ? '. Sample data with hand-placed poses' : ''}</p>
      </div>
      <div className="explore st-links">
        {onTrail && <TrailButton onOpen={onTrail} />}
        <a className="explore" href={exploreHref}>Explore the detailed run screen <span aria-hidden="true">→</span></a>
      </div>
      <div className="basics" aria-label="Run status">
        {/* The run's verdict, not the verdict of the layout on the stage: it says so, as a variant that fails can be picked. */}
        <div className={`verdict verdict-${kind}`} title="The run's verdict. Step 6 and step 8 give the verdict of the layout on the stage.">
          <StatusShape kind={kind} size={14} /><span>{live ? 'Running' : runWord(view.verdict, look.word)}</span>
        </div>
        <div className="counter">
          <span className="counter-t">Step <b>{step}/{N_STEPS}</b></span>
          <span className="progress" aria-hidden="true"><span style={{ width: `${(step / N_STEPS) * 100}%` }} /></span>
        </div>
        {/* The certificate is the layout's; the team's pipeline says where the whole design stands. */}
        {!view.sample && !live && <a className="st-where" href={`?run=${encodeURIComponent(view.runId)}&stage=verification`}>Where the design stands <span aria-hidden="true">→</span></a>}
        <div className="stamp">
          {live ? <><span className="live-dot" aria-hidden="true" />Live, {reach} of {N_STEPS} steps so far</> : at ? <><span>{at.date}</span><span>Recorded {at.time}</span></> : <span>Recorded data</span>}
        </div>
      </div>
    </header>
  );
}

// ---------------------------------------------------------------------------------------------- toolbar
function Toolbar({ sv, play, counts, compact, dispatch, onReset, onZoom, onTurn, reach }: {
  sv: StepView; play: Play; counts: number[]; compact: boolean; reach: number;
  dispatch: (a: PlayAction) => void; onReset: () => void; onZoom: (k: number) => void; onTurn: (deg: number) => void;
}) {
  const n = counts[play.step] ?? 1;
  const atEnd = play.step >= reach - 1 && play.frame >= n - 1;
  return (
    <div className="toolbar-wrap">
      {!compact && <p className="s-hint">Drag to turn · scroll to zoom · click a part · ← → steps · space plays</p>}
      <div className="toolbar" role="group" aria-label="Playback and view">
        {!compact && <>
          <button className="tb" onClick={() => onTurn(-20)} aria-label="Turn the model left" title="Turn left"><ToolIcon.turnL /></button>
          <button className="tb" onClick={() => onTurn(20)} aria-label="Turn the model right" title="Turn right"><ToolIcon.turnR /></button>
          <button className="tb" onClick={onReset} aria-label="Reset the view" title="Reset the view"><ToolIcon.reset /></button>
          <button className="tb" onClick={() => onZoom(1 / 1.2)} aria-label="Zoom out" title="Zoom out"><ToolIcon.minus /></button>
          <button className="tb" onClick={() => onZoom(1.2)} aria-label="Zoom in" title="Zoom in"><ToolIcon.plus /></button>
          <span className="tb-sep" aria-hidden="true" />
        </>}
        <button className="tb" onClick={() => dispatch({ type: 'prev' })} disabled={play.step === 0} aria-label="Previous step" title="Previous step"><ToolIcon.prev /></button>
        <button className="tb tb-play" onClick={() => dispatch({ type: 'toggle' })} aria-label={play.playing ? 'Pause' : atEnd ? 'Play the story again' : 'Play'} aria-pressed={play.playing} title={play.playing ? 'Pause' : 'Play'}>
          {play.playing ? <ToolIcon.pause /> : <ToolIcon.play />}
        </button>
        <button className="tb" onClick={() => dispatch({ type: 'next' })} disabled={play.step >= reach - 1} aria-label="Next step" title="Next step"><ToolIcon.next /></button>
        <span className="tb-sep" aria-hidden="true" />
        <button className="tb tb-speed" onClick={() => dispatch({ type: 'speed', speed: nextSpeed(play.speed) })} aria-label={`Speed ${play.speed} times, change`} title="Playback speed">{play.speed}×</button>
        <input className="scrub" type="range" min={1} max={n} step={1} value={play.frame + 1} disabled={n <= 1}
          onChange={(e) => dispatch({ type: 'frame', frame: Number(e.target.value) - 1 })}
          aria-label={sv.frameLabel ? `Recorded frame, ${sv.frameLabel}` : 'Frame, this step has one'} aria-valuetext={sv.frameLabel ?? 'one frame'} />
        <span className="tb-label" aria-live="polite">{sv.frameLabel ?? `${sv.name}`}</span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------------------------- panel tabs
function Overview({ sv, compact, onBom, bomErr, onRecord, record, notChecked, parts, onCheck, next, numbers }: {
  sv: StepView; compact: boolean; onBom: () => void; bomErr: string | null; onRecord: () => void;
  record: { href: string | null; note: string | null; busy: boolean };
  notChecked: string[]; parts: RunPart[]; onCheck: () => void; next: { name: string; go: () => void } | null;
  numbers: Map<string, number>;
}) {
  // On a phone the model sits above this panel, so the callouts come straight after the answer, before the facts.
  const pinned: Callout[] = compact ? [...sv.callouts].sort((a, b) => (numbers.get(a.id) ?? 99) - (numbers.get(b.id) ?? 99)) : [];
  return (
    <div className="overview">
      <div className="p-head">
        <p className="p-label"><span className="sq" aria-hidden="true" />Step {sv.index + 1}, {sv.name}</p>
        {sv.who.length > 0 && <p className="whos" aria-label="Who decided this step">{sv.who.map((w, i) => <WhoMark key={i} who={w} />)}</p>}
      </div>
      <h2 className={`p-title${sv.key === 'brief' && sv.answer.startsWith('“') ? ' p-quote' : ''}`}>{sv.answer}</h2>
      <p className="p-sentence">{sv.sentence}</p>
      {sv.chart && <div className="chart-wrap chart-inline"><SearchChart chart={sv.chart} /></div>}
      {pinned.length > 0 && (
        <ol className="pinned">
          {pinned.map((c) => <li key={c.id}><CalloutCard c={c} n={numbers.get(c.id)} full /></li>)}
        </ol>
      )}
      {sv.how && <details className="p-how"><summary>How the packer placed them</summary><p>{sv.how}</p></details>}
      {sv.facts.length > 0 && (
        <ul className="facts">
          {sv.facts.map((f, i) => (
            <li key={i}><span className="fact-t">{f.text}</span>{f.value && <span className="fact-v">{f.value}</span>}</li>
          ))}
        </ul>
      )}
      {sv.key === 'variants' && <div className="actions"><button className="p-primary" onClick={onCheck}>Check this layout</button></div>}
      {sv.key === 'result' && (
        <div className="result">
          <div className="actions">
            <button className="p-primary" onClick={onBom}>Get the BOM</button>
            <button className="p-link" onClick={onRecord} disabled={record.busy}>{record.busy ? 'Writing the run record' : 'Open the run record'} <span aria-hidden="true">↗</span></button>
          </div>
          {bomErr && <p className="p-err" role="alert">{bomErr}</p>}
          {record.note && <p className="p-note" role="status">{record.note}{record.href && <> It opened in a new tab; <a href={record.href} target="_blank" rel="noopener">open it again</a>.</>}</p>}
          <p className="p-note">The run record tells the whole run as a working record, with its timeline, issue log, drawings of every recorded step and the parts.</p>
          <Unchecked items={notChecked.map((c) => humanize(c, parts))} />
        </div>
      )}
      {next && sv.key !== 'variants' && <button className="p-next" onClick={next.go}>Next, {next.name.toLowerCase()} <Chevron /></button>}
    </div>
  );
}

/** What is not checked yet: the short list in one line, and the longer notes (a custom container's) behind More, so the
 * result screen never ends in a wall of text. */
function Unchecked({ items }: { items: string[] }) {
  const { short, more, box } = splitUnchecked(items);
  return (
    <div className="unchecked">
      <p className="p-label"><StatusShape kind="unchecked" />Not checked yet</p>
      <p>{short}{box ? ' No CubeSat rule applies to a plain box.' : ''}</p>
      {more.length > 0 && (
        <details className="p-how p-more"><summary>More</summary>{more.map((m, i) => <p key={i}>{m}</p>)}</details>
      )}
    </div>
  );
}

function PartsTab({ parts, sv, bom, picked, onPick }: { parts: RunPart[]; sv: StepView; bom: BomRow[] | null; picked: string | null; onPick: (id: string | null) => void }) {
  const groups = useMemo(() => {
    const m = new Map<string, RunPart[]>();
    for (const p of parts) m.set(p.catalog_id, [...(m.get(p.catalog_id) ?? []), p]);
    return [...m.values()];
  }, [parts]);
  const pickedCat = picked ? parts.find((x) => x.part_id === picked)?.catalog_id ?? null : null;
  const [own, setOwn] = useState<string | null>(null);
  const sel = pickedCat ?? own;
  const listRef = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (!pickedCat) return;
    const el = listRef.current?.querySelector(`[data-cat="${CSS.escape(pickedCat)}"]`) as HTMLElement | null;
    el?.scrollIntoView({ block: 'nearest' });
  }, [pickedCat]);
  const state = new Map(sv.scene.boxes.map((b) => [b.id, b.state]));
  const nBoxes = parts.filter((p) => p.shape === 'idealized_box' && p.role === 'packed').length;
  const p = sel ? parts.find((x) => x.catalog_id === sel) : null;
  const csv = () => {
    if (!bom) return;
    const qv = (s: unknown) => `"${String(s ?? '').replace(/"/g, '""')}"`;
    const text = ['part_id,name,qty,mass_kg_each,line_mass_kg,vendor,source_url,role,mass_source', ...bom.map((r) => [r.part_id, r.name, r.qty, r.mass_kg, r.line_mass_kg, r.vendor, r.source_url, r.role, r.mass_source].map(qv).join(','))].join('\n');
    const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
    const a = document.createElement('a'); a.href = url; a.download = 'bom.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  };
  const choose = (cat: string) => {
    const next = sel === cat ? null : cat;
    setOwn(next);
    // a row picked here marks the part on the model too
    onPick(next ? (parts.find((x) => x.catalog_id === next && x.role === 'packed')?.part_id ?? null) : null);
  };
  return (
    <div className="parts">
      <div className="parts-head">
        <p className="p-label"><span className="sq" aria-hidden="true" />{bom ? 'Bill of materials' : 'Parts'}</p>
        {nBoxes > 0 && <span className="review" title="No imported CAD, so each is drawn and checked as a box of its catalog size, which contains the real part."><WhoGlyph kind="simplified" />{nBoxes} drawn as boxes</span>}
      </div>
      <ul className="prows" ref={listRef}>
        {groups.map((g) => {
          const x = g[0];
          const st = g.map((u) => state.get(u.part_id));
          const placed = st.filter((s) => s === 'placed' || s === 'moving').length;
          const where = x.role !== 'packed' ? (x.role === 'external' ? 'Outside' : 'Frame') : placed === g.length ? 'In' : placed ? `${placed} in` : 'Waiting';
          return (
            <li key={x.catalog_id}>
              <button className="prow" data-cat={x.catalog_id} aria-pressed={sel === x.catalog_id} onClick={() => choose(x.catalog_id)}>
                <span className="sq" style={{ background: paperSub(x.subsystem) }} aria-hidden="true" />
                <span className="prow-n">{x.name}</span>
                {g.length > 1 && <span className="prow-q">×{g.length}</span>}
                <span className="prow-w">{whyHere(x)}</span>
                <span className="prow-m">{x.mass_kg != null ? `${(x.mass_kg * g.length).toFixed(3)} kg` : 'unpublished'}</span>
                <span className={`prow-s${where === 'In' ? ' is-in' : ''}`}>{where === 'In' ? <Tick /> : null}{where}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {p && (
        <dl className="props">
          <dt>Quantity</dt><dd>{groups.find((g) => g[0].catalog_id === p.catalog_id)?.length ?? 1}</dd>
          <dt>Job</dt><dd><span className="sq" style={{ background: paperSub(p.subsystem) }} aria-hidden="true" />{subLabel(p.subsystem)}</dd>
          <dt>Why it is here</dt><dd>{whyHere(p)}</dd>
          <dt>Mass</dt><dd>{kg(p.mass_kg)}{p.mass_source ? `, ${p.mass_source === 'user' ? 'given by you' : `source ${p.mass_source}`}` : ''}</dd>
          <dt>Size</dt><dd>{p.dimensions_mm.map((d) => +d.toFixed(1)).join(' × ')} mm</dd>
          <dt>Shape</dt><dd>{p.shape === 'idealized_box' ? 'Simplified box of catalog size (IDEALIZED)' : 'Your STL, drawn from its mesh'}</dd>
          <dt>Vendor</dt><dd>{p.vendor || 'not listed'}</dd>
          {p.source_url && <><dt>Source</dt><dd><a href={p.source_url} target="_blank" rel="noreferrer">Datasheet</a></dd></>}
        </dl>
      )}
      {bom && (
        <div className="bomfoot">
          <p>{bom.length} lines, {bom.reduce((s, r) => s + (r.line_mass_kg ?? 0), 0).toFixed(3)} kg at catalog masses.</p>
          <button className="p-link" onClick={csv}>Download the BOM as CSV</button>
        </div>
      )}
    </div>
  );
}

function NumbersTab({ sv }: { sv: StepView }) {
  if (!sv.numbers.length) return <p className="p-sentence">This step has no numbers beyond its answer.</p>;
  return (
    <ul className="nums">
      {sv.numbers.map((n, i) => (
        <li key={i}>
          <div className="num-h">
            {n.status && <span className={`st st-${n.status}`}><StatusShape kind={n.status} />{STATUS_WORD[n.status]}</span>}
            <span className="num-l">{n.label}</span>
            <span className="num-v">{n.measured}{n.limit ? <span className="num-lim">, limit {n.limit}</span> : null}</span>
          </div>
          {n.bar && <span className="mbar" aria-hidden="true"><span style={{ width: `${Math.min(100, (n.bar.value / n.bar.limit) * 100)}%` }} /></span>}
          {n.rule && <p className="num-r">{n.rule}</p>}
        </li>
      ))}
    </ul>
  );
}

function SourcesTab({ sv }: { sv: StepView }) {
  return (
    <ul className="srcs">
      {sv.frameLabel && <li><span className="src-w">On screen</span><span className="src-f">Recorded frame, {sv.frameLabel}.</span></li>}
      {sv.sources.map((s, i) => <li key={i}><span className="src-w">{s.what}</span><span className="src-f">{s.from}</span>{s.code && <code className="src-c">{s.code}</code>}</li>)}
    </ul>
  );
}

// ---------------------------------------------------------------------------------------------- variants (nTop grid, on paper)
/** Width kept on the stage's left for the variants grid, px. */
const VARIANTS_W = 440;

function variantBoxes(view: RunView, id: string, poses?: Placement[]): { boxes: IsoBox[]; half: [number, number, number] } | null {
  const v = view.variants[id];
  if (!v) return null;
  return {
    half: v.envelope.envelope_mm.map((x) => x / 2) as [number, number, number],
    boxes: (poses ?? v.record.placements).map((p) => ({ min: p.world_min_mm, max: p.world_max_mm, color: paperSub(v.parts.find((x) => x.part_id === p.part_id)?.subsystem) })),
  };
}

function VariantsGrid({ view, vid, onPick, stepsFor, evalsNow, budget, playing, any, onReplay }: {
  view: RunView; vid: string | null; onPick: (id: string) => void; stepsFor: (id: string) => StepsLoad | undefined;
  evalsNow: number; budget: number; playing: boolean; any: boolean; onReplay: () => void;
}) {
  const nCert = view.rows.filter((r) => r.certified).length;
  // contract.rank_key orders a tie (same verdict, checks passed and fill) by variant id, so a tie is said, never "best".
  const tied = tiedFirst(view.rows);
  const showFill = new Set(view.rows.map((r) => r.fill_pct?.toFixed(1))).size > 1;
  const budgets = [...new Set(view.rows.map((r) => stepsFor(r.variant_id)).filter((x): x is Extract<StepsLoad, { kind: 'recorded' }> => x?.kind === 'recorded' && x.steps.available).map((x) => x.steps.search.evals_total))];
  const runBudget = view.variants[view.rows[0]?.variant_id]?.record.budget_evals;
  return (
    <div className="variants" role="region" aria-label="Every variant of this run">
      <div className="v-head">
        <p className="v-cap"><span className="sq" aria-hidden="true" />{view.rows.length} variants · {nCert} certified</p>
        {any && (playing
          ? <p className="v-clock" aria-live="off">Evaluation <b>{Math.round(evalsNow).toLocaleString('en-US')}</b></p>
          : <button className="v-ghost" onClick={onReplay}><ToolIcon.play />Replay the searches</button>)}
      </div>
      <ul className="vgrid">
        {view.rows.map((r, i) => {
          const st = stepsFor(r.variant_id);
          const hasRec = st?.kind === 'recorded' && st.steps.available;
          const at = any && hasRec ? improvementAt(st, evalsNow) : null;
          const d = variantBoxes(view, r.variant_id, playing && hasRec ? (at ? Object.values(at.imp.poses) : []) : undefined);
          const look = statusLook(r.verdict, r.checks_passed, r.checks_total);
          const kind = verdictKind(r.verdict);
          // One line per tile: what tells this layout apart (its fill when fills differ, else how far off centre its mass
          // sits), or how many checks a layout that fails passes.
          const meta = r.certified
            ? (showFill && r.fill_pct != null ? `${r.fill_pct.toFixed(1)} % fill` : r.com_offset_mm != null ? `${r.com_offset_mm.toFixed(1)} mm off centre` : 'Every check passes')
            : `${r.checks_passed} of ${r.checks_total} checks pass`;
          const recLine = !hasRec ? 'Search not recorded' : playing ? (at ? `Improvement ${at.imp.index} of ${at.recorded}` : 'No layout yet') : `${st.steps.search.recorded} better layouts recorded`;
          const first = i === 0;
          return (
            <li key={r.variant_id}>
              <button className="vtile" aria-pressed={r.variant_id === vid} onClick={() => onPick(r.variant_id)}
                aria-label={`${variantName(r, view.rows)}, ${look.full}${r.com_offset_mm != null ? `, centre of mass ${r.com_offset_mm.toFixed(1)} mm off centre` : ''}${first ? (tied ? `, ranked first, tied on fill with ${tied} more` : ', ranked first') : ''}. Show it large.`}>
                <span className="vthumb-wrap">{d && <IsoSvg className="vthumb" boxes={d.boxes} envelope={d.half} ink="#18213d" pad={8} />}</span>
                <span className="vt-body">
                  <span className={`vst vst-${kind}`}><StatusShape kind={kind} />{kind === 'ok' ? 'Certified' : look.word}</span>
                  <span className="vt-name" title={variantTip(r, view.rows)}>{variantName(r, view.rows)}</span>
                  <span className="vt-meta">{any && playing ? recLine : meta}</span>
                  {first && <span className="vtag" title={tied ? `It ties with ${tied} more on verdict, checks passed and fill; a tie is ordered by variant id.` : 'First in the ranking, certified first, then by checks passed, then by fill.'}>{tied ? 'Ranked first, tied on fill' : 'Ranked first'}</span>}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {budgets.length > 1 && runBudget != null && (
        <p className="v-note">The clock runs to {Math.max(...budgets).toLocaleString('en-US')} evaluations, the longest recorded search. The run&apos;s budget was {runBudget.toLocaleString('en-US')}; {budget > runBudget ? 'the V1 packer finishes its last round a little past it.' : 'every packer stayed inside it.'}</p>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------------------------- step strip
function Strip({ tiles, env, step, reach, live, onGo, view, vid }: {
  tiles: (StepView | null)[]; env: { envelope_mm: number[] }; step: number; reach: number; live: boolean; onGo: (i: number) => void; view: RunView; vid: string | null;
}) {
  const rowRef = useRef<HTMLOListElement>(null);
  useEffect(() => {
    const row = rowRef.current; const el = row?.children[step] as HTMLElement | undefined;
    if (!row || !el || row.scrollWidth <= row.clientWidth) return;
    const r = row.getBoundingClientRect(); const e = el.getBoundingClientRect();
    row.scrollTo({ left: Math.max(0, row.scrollLeft + (e.left - r.left) - (row.clientWidth - e.width) / 2), behavior: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
  }, [step]);
  const half = env.envelope_mm.map((x) => x / 2) as [number, number, number];
  return (
    <nav className="strip" aria-label="The story of this run">
      <p className="strip-h"><span className="sq" aria-hidden="true" />The story of this run</p>
      <ol className="tiles" ref={rowRef}>
        {STEPS.map((s, i) => {
          const t = tiles[i];
          const off = i >= reach;
          const done = i < step;
          return (
            <li key={s.key}>
              <button className="tile" aria-current={i === step ? 'step' : undefined} disabled={off} onClick={() => onGo(i)}
                aria-label={`Step ${i + 1}, ${s.name}${done ? ', seen' : ''}${off ? (live ? ', not reached yet' : ', not available') : ''}`}>
                <span className="tile-img" aria-hidden="true">{t && <TileDrawing sv={t} half={half} view={view} vid={vid} />}</span>
                <span className="tile-txt">
                  <span className="tile-k">Step {i + 1}{done && <Tick />}</span>
                  <span className="tile-n">{s.name}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

/** A small drawing of a step's own model state for its tile, in the part colours. Each step draws what sets it apart
 * (dimension lines, the design space, the parts alone, half placed, the score curve, three variants, the centre of mass
 * against its box, the finished layout with its verdict), so the eight thumbnails read differently at a glance. */
function TileDrawing({ sv, half, view, vid }: { sv: StepView; half: [number, number, number]; view: RunView; vid: string | null }) {
  const ink = '#18213d';
  const boxes: IsoBox[] = sv.scene.boxes.map((b) => ({ min: b.min, max: b.max, color: paperSub(b.sub), faint: b.state === 'left_out' }));
  const cb = vid ? view.variants[vid]?.envelope.com_box_mm : null;
  const comBox = cb ? [{ min: [-cb[0], -cb[1], -cb[2]] as [number, number, number], max: [cb[0], cb[1], cb[2]] as [number, number, number], color: SPACE.mustKeep }] : [];
  if (sv.key === 'brief') {
    const o = Math.max(half[0], half[1]) * 0.45;
    const lines = [
      { a: [-half[0], -half[1] - o, -half[2]], b: [half[0], -half[1] - o, -half[2]] },
      { a: [half[0] + o, -half[1], -half[2]], b: [half[0] + o, half[1], -half[2]] },
      { a: [-half[0] - o, -half[1] - o, -half[2]], b: [-half[0] - o, -half[1] - o, half[2]] },
    ].map((l) => ({ ...l, color: ink })) as { a: [number, number, number]; b: [number, number, number]; color: string }[];
    return <IsoSvg boxes={[]} envelope={half} lines={lines} ink={ink} pad={4} />;
  }
  if (sv.key === 'space') {
    const r = [half[0] - 3.2, half[1] - 3.2, half[2] - 1.2];
    return <IsoSvg boxes={[]} envelope={half} outlines={[{ min: [-r[0], -r[1], -r[2]], max: [r[0], r[1], r[2]], color: SPACE.mayUse, dash: '3 3' }, ...comBox]} ink={ink} pad={4} />;
  }
  if (sv.key === 'parts') return <IsoSvg boxes={boxes} ink={ink} pad={4} />;
  if (sv.key === 'search' && sv.chart && sv.chart.points.length > 1) {
    // A glyph of the search, not its numbers: each recorded improvement is one step down, placed at its evaluation
    // on a log axis (the Numbers tab and step 5 carry the scores).
    const pts = sv.chart.points; const xs = pts.map((x) => Math.log10(Math.max(1, x.evals))); const ys = pts.map((_, i) => pts.length - i);
    const x0 = Math.min(...xs); const x1 = Math.max(...xs, x0 + 1e-6); const y0 = Math.min(...ys); const y1 = Math.max(...ys, y0 + 1e-9);
    const X = (x: number) => 8 + ((x - x0) / (x1 - x0)) * 48; const Y = (y: number) => 14 + (1 - (y - y0) / (y1 - y0)) * 36;
    let d = `M${X(xs[0]).toFixed(1)} ${Y(ys[0]).toFixed(1)}`;
    for (let i = 1; i < pts.length; i += 1) d += `H${X(xs[i]).toFixed(1)}V${Y(ys[i]).toFixed(1)}`;
    d += 'H56';
    return <svg viewBox="0 0 64 64" aria-hidden="true"><path d="M8 54H58M8 54V10" stroke="#c9bfae" fill="none" /><path d={d} stroke={ink} strokeWidth="1.4" fill="none" />{pts.map((_, i) => <circle key={i} cx={X(xs[i])} cy={Y(ys[i])} r="1.6" fill={ink} />)}</svg>;
  }
  if (sv.key === 'variants') {
    const ids = view.rows.slice(0, 3).map((r) => r.variant_id);
    return <span className="tile-trio">{ids.map((id) => { const d = variantBoxes(view, id); return d ? <IsoSvg key={id} boxes={d.boxes} envelope={d.half} ink={ink} pad={6} /> : null; })}</span>;
  }
  if (sv.key === 'checks') {
    const com = vid ? view.variants[vid]?.record.metrics?.com_mm ?? null : null;
    return <IsoSvg boxes={boxes.map((b) => ({ ...b, faint: true }))} envelope={half} outlines={comBox} dots={com ? [{ p: com, color: ink }] : []} ink={ink} pad={4} />;
  }
  if (sv.key === 'result') {
    const kind = vid ? verdictKind(view.variants[vid]?.record.verdict ?? '') : 'unchecked';
    return <span className="tile-result"><IsoSvg boxes={boxes} envelope={half} ink={ink} pad={4} /><span className={`tile-verdict vst-${kind}`}><StatusShape kind={kind} size={12} /></span></span>;
  }
  return <IsoSvg boxes={boxes} envelope={half} ink={ink} pad={4} />;
}
