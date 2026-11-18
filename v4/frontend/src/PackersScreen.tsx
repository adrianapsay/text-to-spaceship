// The packer explorer (the advisor's request, 2026-11-12: "for every Explorer, you could swipe the packing algorithms
// and see each one animated and the difference between them"). One layout at a time on the live view's stage: its own
// recorded search (steps.json) replays on the same frame, one better layout per beat, the part that moved outlined,
// nothing else moving. Arrows, the toolbar or a swipe on the strip change packer or seed. The panel says in one sentence
// what that packer does and how it did here, then "How these packers did elsewhere" with the source named. Only the
// certifier certifies, whichever packer made the layout.
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import { loadPackers, loadSteps, type RunView } from './data';
import type { ListPackersOut } from './types';
import { stageFor } from './liveScene';
import { HONESTY_LINE, PACKER_KIND, kindsSaid, packerKind, statusLook, subLabel, variantName, variantTip, whyItFails } from './model';
import { hasSteps, paperSub, type StepsLoad } from './story';
import { explorerRows, hereValues, linesFromSteps, packerInfo } from './packerData';
import { BenchChart } from './BenchChart';
import { IsoSvg, type IsoBox } from './IsoSvg';
import { BoxedValue, CalloutCard, StageOverlay } from './StageOverlay';
import type { StageBus } from './StoryStage';
import { StatusShape, StoryIcon, ToolIcon, verdictKind } from './StoryIcons';
import { Trail, TrailButton } from './Trail';
import './packers.css';

const StoryStage = lazy(() => import('./StoryStage'));
const PACE_MS = 700;
const PAD = { top: 20, foot: 92 };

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

export interface PackersProps {
  view: RunView; search: string; onHome?: () => void;
  /** For tests and screenshots: given instead of fetched. */
  packersOverride?: ListPackersOut | null;
  stepsOverride?: Record<string, StepsLoad>;
}

export function PackersScreen({ view, search, onHome, packersOverride, stepsOverride }: PackersProps) {
  const q = useMemo(() => new URLSearchParams(search), [search]);
  const compact = useMedia('(max-width: 600px)');
  const reduced = useMedia('(prefers-reduced-motion: reduce)');
  const rows = useMemo(() => explorerRows(view), [view]);
  const inRun = useMemo(() => new Set(rows.map((r) => r.packer as string)), [rows]);
  const [vid, setVid] = useState<string | null>(() => {
    const want = q.get('packer');
    return rows.find((r) => r.variant_id === want)?.variant_id ?? rows.find((r) => r.variant_id === view.bestVariantId)?.variant_id ?? rows[0]?.variant_id ?? null;
  });
  const idx = Math.max(0, rows.findIndex((r) => r.variant_id === vid));
  const row = rows[idx];
  const rec = vid ? view.variants[vid]?.record : undefined;

  const [packers, setPackers] = useState<ListPackersOut | null>(packersOverride ?? null);
  const [packersNote, setPackersNote] = useState<string | null>(null);
  useEffect(() => {
    if (packersOverride !== undefined || view.sample) return;
    let on = true;
    loadPackers(view.runId).then((p) => { if (on) setPackers(p); }).catch((e) => { if (on) setPackersNote(e instanceof Error ? e.message : String(e)); });
    return () => { on = false; };
  }, [view, packersOverride]);

  const [stepsBy, setStepsBy] = useState<Record<string, StepsLoad>>(stepsOverride ?? {});
  useEffect(() => {
    if (stepsOverride || view.sample) return;
    let on = true;
    for (const r of rows) {
      if (stepsBy[r.variant_id]) continue;
      loadSteps(view.runId, r.variant_id).then((s) => { if (on) setStepsBy((x) => (x[r.variant_id] ? x : { ...x, [r.variant_id]: s })); });
    }
    return () => { on = false; };
  }, [rows, view, stepsOverride]); // eslint-disable-line react-hooks/exhaustive-deps
  const steps = vid ? stepsBy[vid] : undefined;
  const recorded = steps && hasSteps(steps) ? steps.steps : null;
  const packed = (view.variants[vid ?? '']?.parts ?? view.parts).filter((p) => p.role === 'packed').length;
  const lines = useMemo(() => (recorded ? linesFromSteps(recorded, packed) : []), [recorded, packed]);

  // the replay: one better layout per beat, then the certified (or not) final layout
  const hold = q.has('mock_hold') || q.has('frame');
  const [k, setK] = useState(() => { const f = Number(q.get('frame')); return Number.isFinite(f) && f > 0 ? f - 1 : 0; });
  const [playing, setPlaying] = useState(!hold);
  useEffect(() => { if (!hold) { setK(0); setPlaying(!reduced); } }, [vid]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (reduced && lines.length) setK(lines.length - 1); }, [reduced, lines.length]);
  useEffect(() => {
    if (!playing || !lines.length) return;
    if (k >= lines.length - 1) { setPlaying(false); return; }
    const t = window.setTimeout(() => setK((x) => Math.min(lines.length - 1, x + 1)), k === 0 ? 400 : PACE_MS);
    return () => window.clearTimeout(t);
  }, [playing, k, lines.length]);
  const atEnd = !lines.length || (k >= lines.length - 1 && !playing);
  const line = lines.length ? lines[Math.min(k, lines.length - 1)] : null;
  const stage = useMemo(() => stageFor({ view, vid, phase: atEnd ? 'final' : 'live', line, reduced }), [view, vid, atEnd, line, reduced]);

  const go = useCallback((i: number) => {
    const r = rows[(i + rows.length) % rows.length];
    if (!r) return;
    setVid(r.variant_id);
    const s = new URLSearchParams(window.location.search);
    s.set('packer', r.variant_id); s.delete('frame');
    window.history.replaceState(null, '', `${window.location.pathname}?${s.toString().replace(/packers=(&|$)/, 'packers$1')}`);
  }, [rows]);
  const replay = useCallback(() => { setK(0); setPlaying(true); }, []);
  const [trailOpen, setTrailOpen] = useState(q.has('trail'));
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (trailOpen || e.metaKey || e.ctrlKey || e.altKey || (t && t.closest('input, textarea, select, [role="tab"], pre, summary, .trail-sheet'))) return;
      if (e.key === 'ArrowLeft') { go(idx - 1); e.preventDefault(); } else if (e.key === 'ArrowRight') { go(idx + 1); e.preventDefault(); } else if (e.key === ' ') {
        if (t && t.closest('button, a')) return;
        e.preventDefault(); if (playing) setPlaying(false); else if (atEnd) replay(); else setPlaying(true);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [go, idx, playing, atEnd, replay, trailOpen]);

  const bus = useRef<StageBus>({ anchors: [], points: [] });
  const ctrl = useRef<OrbitControlsImpl | null>(null);
  const [resetN, setResetN] = useState(0);
  const [zoom, setZoom] = useState(1);
  const onZoom = useCallback((z: number) => setZoom((o) => (Math.abs(o - z) / o > 0.01 ? z : o)), []);
  const zoomBy = (f: number) => {
    const c = ctrl.current as unknown as { object: { zoom: number; updateProjectionMatrix(): void }; update(): void } | null;
    if (!c) return;
    c.object.zoom = Math.min(14, Math.max(0.15, c.object.zoom * f)); c.object.updateProjectionMatrix(); c.update(); onZoom(c.object.zoom);
  };
  const pinNumbers = new Map(stage.callouts.filter((c) => c.anchor.kind !== 'none').map((c, i) => [c.id, i + 1]));
  const scaleLen = [200, 100, 50, 20, 10].find((l) => l * zoom <= 110) ?? 10;
  const mock = q.has('mock');
  const storyHref = `?run=${encodeURIComponent(view.runId)}${vid ? `&variant=${encodeURIComponent(vid)}` : ''}${mock ? '&mock=40&mock_hold' : ''}`;
  const info = row ? packerInfo(packers, row.packer) : undefined;
  const seeds = row ? rows.filter((r) => r.packer === row.packer) : [];
  const packerIds = [...new Set(rows.map((r) => r.packer))];
  const look = rec ? statusLook(rec.verdict, rec.checks_passed, rec.checks_total) : null;
  const frameLabel = !recorded ? (steps ? 'No recorded search' : 'Loading the search') : atEnd ? `Final layout, after ${recorded.search.recorded} improvements` : `Improvement ${line?.k ?? 1} of ${recorded.search.recorded}`;

  if (!rows.length) {
    return (
      <div className="paper story pk" data-state="empty">
        <Head view={view} onHome={onHome} n={0} total={0} onTrail={() => setTrailOpen(true)} />
        <main className="story-wait" role="status"><h1 className="p-title">This run has no packed layouts to compare.</h1><p><a href={storyHref}>Back to the run</a></p></main>
      </div>
    );
  }

  return (
    <div className="paper story live pk" data-compact={compact}>
      <Head view={view} onHome={onHome} n={packerIds.indexOf(row.packer) + 1} total={packerIds.length} onTrail={() => setTrailOpen(true)} />

      <section className="stage-wrap" aria-label={`${variantName(row)}, ${frameLabel}`}>
        <div className="stage3d">
          <Suspense fallback={<div className="stage-loading">Drawing the model</div>}>
            <StoryStage scene={stage.scene} env={stage.env} bus={bus} ctrlRef={ctrl} resetN={resetN} reserveTop={32} reduced={reduced} compact={compact} onZoom={onZoom} pad={PAD} />
          </Suspense>
          <StageOverlay callouts={stage.callouts} points={[]} bus={bus} compact={compact} card numbers={pinNumbers} stepKey={`${vid}-${line?.k ?? ''}-${atEnd}`} />
        </div>
        {compact && stage.callouts.length > 0 && (
          <ol className="pinned lv-pins" aria-label="On the model">{stage.callouts.map((c) => <li key={c.id}><CalloutCard c={c} n={pinNumbers.get(c.id)} full /></li>)}</ol>
        )}
        <div className="s-legend" aria-label="Legend">
          {stage.subs.length > 0 && <ul className="legend-row">{stage.subs.map((s) => <li key={s ?? 'none'}><span className="sq" style={{ background: paperSub(s) }} aria-hidden="true" />{subLabel(s)}</li>)}</ul>}
          {stage.simplified && <p className="legend-note">Parts are simplified shapes at their catalog size, not their real CAD.</p>}
          <div className="s-scale" aria-label={`Scale bar, ${scaleLen} mm`}><span className="s-scale-bar" style={{ width: `${scaleLen * zoom}px` }} /><span>{scaleLen} mm</span></div>
        </div>
        <div className="toolbar-wrap">
          {!compact && <p className="s-hint">Drag to turn · scroll to zoom · ← → another packer · space replays</p>}
          <div className="toolbar" role="toolbar" aria-label="Replay and view">
            {!compact && <>
              <button type="button" className="tb" onClick={() => setResetN((n) => n + 1)} aria-label="Back to the isometric view" title="Back to the isometric view"><ToolIcon.reset /></button>
              <button type="button" className="tb" onClick={() => zoomBy(1 / 1.25)} aria-label="Zoom out" title="Zoom out"><ToolIcon.minus /></button>
              <button type="button" className="tb" onClick={() => zoomBy(1.25)} aria-label="Zoom in" title="Zoom in"><ToolIcon.plus /></button>
              <span className="tb-sep" aria-hidden="true" />
            </>}
            <button type="button" className="tb" onClick={() => go(idx - 1)} aria-label="Previous layout" title="Previous layout"><ToolIcon.prev /></button>
            <button type="button" className="tb tb-play" onClick={() => (playing ? setPlaying(false) : atEnd ? replay() : setPlaying(true))} disabled={!lines.length}
              aria-label={playing ? 'Pause' : atEnd ? 'Replay the search' : 'Play'} aria-pressed={playing} title={playing ? 'Pause' : 'Replay the search'}>
              {playing ? <ToolIcon.pause /> : <ToolIcon.play />}
            </button>
            <button type="button" className="tb" onClick={() => go(idx + 1)} aria-label="Next layout" title="Next layout"><ToolIcon.next /></button>
            <span className="tb-sep" aria-hidden="true" />
            <input className="scrub" type="range" min={1} max={Math.max(1, lines.length)} step={1} value={Math.min(k, Math.max(0, lines.length - 1)) + 1} disabled={lines.length <= 1}
              onChange={(e) => { setPlaying(false); setK(Number(e.target.value) - 1); }} aria-label="Recorded improvement" aria-valuetext={frameLabel} />
            <span className="tb-label" aria-live="polite">{frameLabel}</span>
          </div>
        </div>
      </section>

      <aside className="panel pk-panel" aria-label="This packer">
        <section className="pk-now">
          <div className="p-head">
            <p className="p-label"><span className="sq" aria-hidden="true" />Layout {idx + 1} of {rows.length}</p>
            {rec && <span className={`pk-verdict vst-${rec.certified ? 'ok' : verdictKind(rec.verdict) === 'unchecked' ? 'unchecked' : 'fail'}`}><StatusShape kind={rec.certified ? 'ok' : verdictKind(rec.verdict)} size={12} />{look?.word}</span>}
          </div>
          <h2 className="p-title pk-title" title={variantTip(row, rows)}>{variantName(row, rows)}</h2>
          {seeds.length > 1 && (
            <div className="lv-seg pk-seeds" role="group" aria-label={`${packerKind(row.packer)} tries`}>
              {seeds.map((r, i) => <button key={r.variant_id} type="button" aria-pressed={r.variant_id === vid} onClick={() => go(rows.indexOf(r))}>Try {i + 1}</button>)}
            </div>
          )}
          <p className="p-sentence">{PACKER_KIND[row.packer]?.how ?? info?.how ?? 'This packer has no plain description yet.'}</p>
          <p className="pk-here-h">How it did here</p>
          <div className="pk-values">{hereValues(view, row.variant_id, recorded).map((v) => <BoxedValue key={v.key} v={v} />)}</div>
          {rec && !rec.certified && whyItFails(rec) && <p className="p-note">{whyItFails(rec)}</p>}
          {rec?.certified && <p className="p-note">The certifier passed every check on this layout. The packer only proposed it.</p>}
          {steps && !recorded && <p className="p-note">{steps.kind === 'none' ? steps.reason : ''}</p>}
          <details className="pk-how">
            <summary>How the {packerKind(row.packer).toLowerCase()} works</summary>
            {info ? <>
              <p>{info.how}</p>
              <p>{info.good_at}</p>
              <p>{info.bad_at}</p>
              <p className="pk-algo">{info.algorithm}, internally {info.id}{rec?.seed != null ? `, seed ${rec.seed}` : ''}</p>
            </> : <p>{packersNote ? 'What this packer does could not be loaded.' : view.sample ? 'The sample run has no packer evidence to show.' : 'Loading what this packer does.'}</p>}
          </details>
        </section>
        {packers ? <BenchChart packers={packers} inRun={inRun} current={row.packer} /> : packersNote ? <p className="p-note pk-pad">The benchmark evidence could not be loaded ({packersNote}).</p> : null}
        {packers && (
          <details className="pk-why">
            <summary>Why {kindsSaid(packers.default)} run by default</summary>
            <p className="trail-tag">{packers.default_reason.written_down ? 'Recorded decision' : 'Inferred from the evidence, not a recorded decision'}</p>
            <p>{packers.default_reason.reason}</p>
            {packers.default_reason.numbers && <p className="pk-numbers">{packers.default_reason.numbers}</p>}
          </details>
        )}
      </aside>

      <Strip rows={rows} view={view} idx={idx} onPick={go} />
      {trailOpen && <Trail view={view} packers={packers} onClose={() => setTrailOpen(false)} storyHref={storyHref} mock={mock} />}
    </div>
  );
}

function Head({ view, onHome, n, total, onTrail }: { view: RunView; onHome?: () => void; n: number; total: number; onTrail: () => void }) {
  return (
    <header className="topbar">
      <a className="s-brand" href="?" onClick={(e) => { if (onHome) { e.preventDefault(); onHome(); } }}>
        <span className="brand-name">Text-to-Spaceship</span>
        <span className="brand-sub">Brief · Pack · Certify</span>
      </a>
      <div className="top-title">
        <h1 className="lv-status">How each packer searched</h1>
        <p className="honesty-line">{HONESTY_LINE}</p>
      </div>
      <div className="basics lv-basics" aria-label="Packers">
        <div className="lv-box">
          <StoryIcon name="search" size={18} />
          <span className="counter-t">Packer <b>{total ? `${n}/${total}` : '0/0'}</b></span>
          <span className="progress" aria-hidden="true"><span style={{ width: `${total ? (n / total) * 100 : 0}%` }} /></span>
        </div>
        <div className="pk-links">
          <TrailButton onOpen={onTrail} />
          <a className="trail-open" href={`?run=${encodeURIComponent(view.runId)}`}>Back to the run <span aria-hidden="true">→</span></a>
        </div>
      </div>
    </header>
  );
}

function Strip({ rows, view, idx, onPick }: { rows: ReturnType<typeof explorerRows>; view: RunView; idx: number; onPick: (i: number) => void }) {
  const ref = useRef<HTMLOListElement>(null);
  const touch = useRef<number | null>(null);
  useEffect(() => {
    const row = ref.current; const el = row?.children[idx] as HTMLElement | undefined;
    if (!row || !el || row.scrollWidth <= row.clientWidth) return;
    const r = row.getBoundingClientRect(); const e = el.getBoundingClientRect();
    row.scrollTo({ left: Math.max(0, row.scrollLeft + (e.left - r.left) - (row.clientWidth - e.width) / 2), behavior: 'auto' });
  }, [idx]);
  return (
    <nav className="strip lv-strip pk-strip" aria-label="The layouts, by packer"
      onTouchStart={(e) => { touch.current = e.touches[0]?.clientX ?? null; }}
      onTouchEnd={(e) => { const x0 = touch.current; const x1 = e.changedTouches[0]?.clientX; touch.current = null; if (x0 != null && x1 != null && Math.abs(x1 - x0) > 60) onPick(idx + (x1 < x0 ? 1 : -1)); }}>
      <div className="lv-strip-h">
        <p className="strip-h"><span className="sq" aria-hidden="true" />The layouts, by packer</p>
        <p className="lv-strip-n">{rows.length} layouts from {new Set(rows.map((r) => r.packer)).size} packers, {rows.filter((r) => r.certified).length} certified. Swipe or use ← → to change.</p>
      </div>
      <ol className="tiles lv-tiles" ref={ref}>
        {rows.map((r, i) => {
          const vv = view.variants[r.variant_id];
          const half = (vv?.envelope.envelope_mm ?? [100, 100, 340.5]).map((x) => x / 2) as [number, number, number];
          const boxes: IsoBox[] = (vv?.record.placements ?? []).map((p) => ({ min: p.world_min_mm, max: p.world_max_mm, color: paperSub(vv?.parts.find((x) => x.part_id === p.part_id)?.subsystem) }));
          const kind = r.certified ? 'ok' : verdictKind(r.verdict);
          return (
            <li key={r.variant_id}>
              <button className="tile" aria-current={i === idx ? 'step' : undefined} onClick={() => onPick(i)}
                aria-label={`${variantName(r, rows)}, ${statusLook(r.verdict, r.checks_passed, r.checks_total).full}`}>
                <span className="tile-img" aria-hidden="true"><span className="tile-result"><IsoSvg boxes={boxes} envelope={half} ink="#18213d" pad={4} />
                  <span className={`tile-verdict vst-${kind === 'ok' ? 'ok' : kind === 'unchecked' ? 'unchecked' : 'fail'}`}><StatusShape kind={kind} size={12} /></span></span></span>
                <span className="tile-txt">
                  <span className="tile-k">{packerKind(r.packer)}</span>
                  <span className="tile-n">{variantName(r, rows).replace(/^.*? layout, t/, 'T')}, {r.checks_total ? `${r.checks_passed} of ${r.checks_total} checks` : r.status.replace('_', ' ')}</span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
