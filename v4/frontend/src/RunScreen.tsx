import { Suspense, lazy, useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';
import type { OrbitControls as OrbitControlsImpl } from 'three-stdlib';
import type { CheckResult, RunEvent, RunPart, VariantRecord } from './types';
import { briefTitle, explainCheck, ruleFallback, type RunView } from './data';
import { Mark } from './Mark';
import { Thumb } from './Thumb';
import { Bom } from './Bom';
import { Steps } from './Steps';
import { Explorer } from './Explorer';
import {
  LEVEL_TIP, SUBSYSTEMS, checkEvents, checkLabel, checkMeta, checkParts, failureFor, hintText, humanize,
  isOverlap, kg, levelText, partEvents, partName, roleText, sentenceList, sortChecks, statusLook, subColor, subLabel,
  failPhrases, variantName, variantTip, wallText, whyItFails, VIEWS, type ViewName, checkNamesToWords, startVariant, proofOf, sourceChip, massSourceText,
  HONESTY_LINE, notApplicable,
} from './model';

const Stage = lazy(() => import('./Stage'));
type Layers = { exploded: boolean; rails: boolean; comBox: boolean };
const LAYERS: { key: keyof Layers; label: string }[] = [
  { key: 'exploded', label: 'Exploded' }, { key: 'rails', label: 'Rails' }, { key: 'comBox', label: 'CoM box' },
];

export { HONESTY_LINE } from './model';

const Tick = () => (<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 8.5l3.2 3.2L13 4.8" /></svg>);
const Cross = () => (<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" /></svg>);
const Dash = () => (<svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true"><path d="M4 8h8" /></svg>);

/** Pass is green, Fails is amber (a not-certified tone), and only an OVERLAP failure is red. A check that measured
 * nothing for this layout is grey "Does not apply", never a pass. */
export const Pill = ({ ok, overlap = false, na = false }: { ok: boolean; overlap?: boolean; na?: boolean }) => (na
  ? <span className="pill pill-na"><Dash />Does not apply</span>
  : <span className={`pill ${ok ? 'pill-ok' : overlap ? 'pill-overlap' : 'pill-fail'}`}>{ok ? <Tick /> : <Cross />}{ok ? 'Pass' : 'Fails'}</span>
);

function Term({ term, tip }: { term: string; tip: string }) {
  const id = useId();
  return (<span className="term" tabIndex={0} aria-describedby={id}>{term}<span role="tooltip" id={id} className="tip">{tip}</span></span>);
}

function EvidenceList({ events, parts }: { events: RunEvent[]; parts: RunPart[] }) {
  if (!events.length) return null;
  return (
    <details className="evidence">
      <summary>Evidence, {events.length} {events.length === 1 ? 'event' : 'events'} from the run log</summary>
      <ol>
        {events.map((e) => (
          <li key={e.seq}>
            <span className="num muted">#{e.seq}</span> {humanize(e.summary, parts)}
            {e.evidence.length > 0 && <span className="muted small"> Recorded in {e.evidence.map((x) => x.ref).join(', ')}.</span>}
          </li>
        ))}
      </ol>
    </details>
  );
}

type Sel = { open: string | null; ids: string[]; bom: string | null };

function firstFailing(v: VariantRecord | undefined) { return v?.checks.find((c) => !c.passed)?.check ?? null; }

export function RunScreen({ view, initialVariant, initialChart = false, onVariant, onHome, storyHref }: { view: RunView; initialVariant?: string | null; initialChart?: boolean; onVariant?: (vid: string) => void; onHome?: () => void; storyHref?: string }) {
  // Until someone picks a variant, the screen follows the run's own pick (best, else closest), which can change while a
  // live run lands new variants; a variant picked by hand stays open.
  const [picked, setPicked] = useState<string | null>(initialVariant ?? null);
  const title = useBriefTitle(view);
  const startVid = startVariant(view.rows, (id) => !!view.variants[id], picked, view.bestVariantId);
  const vid = startVid;
  const vv = vid ? view.variants[vid] : undefined;
  const v = vv?.record;
  const [tab, setTab] = useState<'checks' | 'parts'>('checks');
  const [openCheck, setOpenCheck] = useState<string | null>(() => firstFailing(v));
  const shownVid = useRef(vid);
  useEffect(() => {
    if (shownVid.current === vid) return;
    shownVid.current = vid;
    setOpenCheck(firstFailing(v));
    setSel({ open: null, ids: [], bom: null });
  }, [vid, v]);
  const [sel, setSel] = useState<Sel>({ open: null, ids: [], bom: null });
  const [hover, setHover] = useState<string | null>(null);
  const [zoom, setZoom] = useState(1);
  const [camView, setCamView] = useState<{ name: ViewName; n: number }>({ name: 'angled', n: 0 });
  const [layers, setLayers] = useState<Layers>({ exploded: false, rails: true, comBox: false });
  const [isolate, setIsolate] = useState<string | null>(null);
  const [chart, setChart] = useState(initialChart);
  const ctrl = useRef<OrbitControlsImpl | null>(null);
  const drawerRef = useRef<HTMLDivElement | null>(null);
  const barRef = useRef<HTMLElement | null>(null);
  const railRef = useRef<HTMLElement | null>(null);

  // When the rail scrolls by itself (wide screens), keep the open variant in view inside it, without moving the page:
  // with no certified layout the closest variant can sit below the server's fill ranking.
  useEffect(() => {
    const rail = railRef.current;
    if (!rail || getComputedStyle(rail).overflowY === 'visible' || rail.scrollHeight <= rail.clientHeight) return;
    const row = rail.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (!row) return;
    const d = row.getBoundingClientRect().top - rail.getBoundingClientRect().top;
    if (d < 0 || d + row.offsetHeight > rail.clientHeight) rail.scrollTop += d - 12;
  }, [vid]);

  // The sticky verdict bar changes height with its sentence; the stage grid fills the rest of the window.
  useEffect(() => {
    const el = barRef.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => document.documentElement.style.setProperty('--bar-h', `${Math.ceil(el.getBoundingClientRect().height)}px`));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const parts = vv?.parts ?? view.parts;
  const env = vv?.envelope;

  const chooseVariant = (id: string) => {
    shownVid.current = id;
    setPicked(id);
    setTab('checks');
    setSel({ open: null, ids: [], bom: null });
    setOpenCheck(firstFailing(view.variants[id]?.record));
    onVariant?.(id);
  };

  // On a wide screen the drawer scrolls by itself, so only it moves; on a phone the page scrolls under the sticky stage.
  const drawerScrolls = () => { const b = drawerRef.current; return !!b && getComputedStyle(b).overflowY !== 'visible'; };
  const scrollRowIntoView = (key: string) => {
    requestAnimationFrame(() => {
      const box = drawerRef.current;
      const el = box?.querySelector<HTMLElement>(`[data-row="${CSS.escape(key)}"]`);
      if (!box || !el) return;
      if (drawerScrolls()) {
        const d = el.getBoundingClientRect().top - box.getBoundingClientRect().top;
        if (d < 0 || d > box.clientHeight - 60) box.scrollBy({ top: d - 8, behavior: 'smooth' });
      } else el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    });
  };
  const pickPart = useCallback((id: string | null) => {
    if (!id) { setSel({ open: null, ids: [], bom: null }); return; }
    setSel({ open: id, ids: [id], bom: null });
    setTab('parts');
    setOpenCheck(null);
    scrollRowIntoView(`part:${id}`);
  }, []);
  const pickCheck = (c: string, toggle = true) => {
    setSel({ open: null, ids: [], bom: null });
    setTab('checks');
    setOpenCheck((o) => (toggle && o === c ? null : c));
    scrollRowIntoView(`check:${c}`);
  };
  const lightCatalog = (catalogId: string) => {
    if (!v) return;
    const ids = v.placements.map((p) => p.part_id).filter((id) => parts.find((x) => x.part_id === id)?.catalog_id === catalogId);
    if (sel.bom === catalogId) { setSel({ open: null, ids: [], bom: null }); return; }
    setSel({ open: ids[0] ?? null, ids, bom: catalogId });
    setTab('parts');
    setOpenCheck(null);
    if (drawerScrolls()) document.getElementById('run-main')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    if (ids[0]) scrollRowIntoView(`part:${ids[0]}`);
  };

  const onKey = (e: React.KeyboardEvent) => {
    const c = ctrl.current; if (!c) return;
    const step = Math.PI / 18; let used = true;
    if (e.key === 'ArrowLeft') c.setAzimuthalAngle(c.getAzimuthalAngle() - step);
    else if (e.key === 'ArrowRight') c.setAzimuthalAngle(c.getAzimuthalAngle() + step);
    else if (e.key === 'ArrowUp') c.setPolarAngle(Math.max(0.15, c.getPolarAngle() - step));
    else if (e.key === 'ArrowDown') c.setPolarAngle(Math.min(Math.PI - 0.15, c.getPolarAngle() + step));
    else if (e.key === '+' || e.key === '=' || e.key === '-' || e.key === '_') {
      const cam = c.object as unknown as { zoom: number; updateProjectionMatrix(): void };
      cam.zoom = Math.min(12, Math.max(0.4, cam.zoom * (e.key === '-' || e.key === '_' ? 1 / 1.15 : 1.15))); cam.updateProjectionMatrix(); setZoom(cam.zoom);
    } else if (e.key === 'Escape') { setSel({ open: null, ids: [], bom: null }); setOpenCheck(null); used = false; } else used = false;
    if (used) { e.preventDefault(); c.update(); }
  };

  const check: CheckResult | undefined = v?.checks.find((c) => c.check === openCheck);
  const highlight = useMemo(() => (v && check ? checkParts(v, check) : []), [v, check]);
  const overlap = !!v && isOverlap(v, openCheck);

  if (!v || !env) return <RunProgress view={view} onHome={onHome} />;

  const m = v.metrics;
  const nCert = view.rows.filter((r) => r.certified).length;
  const failed = v.checks.filter((c) => !c.passed);
  const nNa = v.checks.filter(notApplicable).length;
  const naNote = nNa ? ` ${nNa} more ${nNa === 1 ? 'check does' : 'checks do'} not apply here and ${nNa === 1 ? 'is' : 'are'} not counted.` : '';
  const chk = (n: string) => v.checks.find((c) => c.check === n);
  const hovered = hover ? parts.find((p) => p.part_id === hover) : null;
  const scaleLen = [200, 100, 50, 20, 10, 5].find((l) => l * zoom <= 120) ?? 5;
  const placedSubs = new Set(v.placements.map((p) => parts.find((x) => x.part_id === p.part_id)?.subsystem));
  // One legend entry per colour (comms and GNSS share one), with the subsystem keys it covers and its placed units.
  const legend = [...Object.entries(SUBSYSTEMS).filter(([k]) => placedSubs.has(k as never)).reduce((acc, [k, s]) => {
    const e = acc.get(s.label) ?? { ...s, keys: [] as string[], n: 0 };
    e.keys.push(k);
    e.n += v.placements.filter((p) => parts.find((x) => x.part_id === p.part_id)?.subsystem === k).length;
    return acc.set(s.label, e);
  }, new Map<string, { label: string; color: string; keys: string[]; n: number }>()).values()];
  const isoKeys = legend.find((s) => s.label === isolate)?.keys ?? [];
  const badPairs = v.pairs.filter((p) => !p.ok);
  const nOverlap = badPairs.filter((p) => p.level === 'OVERLAP').length;
  const nClose = badPairs.length - nOverlap;
  const caveats = view.notCheckedYet.map((c) => humanize(c, parts));
  const headline = caveats.filter((c) => c.length < 40);
  const more = caveats.filter((c) => c.length >= 40);
  const look = statusLook(v.verdict, v.checks_passed, v.checks_total);
  const layoutOk = chk('layout_validated')?.passed;
  const checked = view.rows.filter((r) => r.status === 'done' || r.status === 'timed_out' || r.status === 'failed').length;
  const running = view.status === 'running' || view.status === 'queued';
  const why = whyItFails(v);
  const noLayout = view.verdict === 'no_certified_layout';
  const stale = !!vv?.stale;
  // A custom container is a plain box the brief gives, never a CubeSat: no rails, and the brief's centre-of-mass box.
  const box = env.container ?? null;
  const dims = env.envelope_mm.map((x) => +x.toFixed(1)).join(' × ');
  const where = box ? `${box.name ?? 'Custom container'}, ${dims} mm inside, a plain box, not a CubeSat` : `${env.form_factor} envelope, ${dims} mm`;
  const shownLayers = LAYERS.filter((x) => !(box && x.key === 'rails') && !(x.key === 'comBox' && !env.com_box_mm));
  // Placed packed parts checked as boxes of catalog size; the chip says IDEALIZED only when there are some.
  const idealized = v.placements.some((pl) => parts.find((x) => x.part_id === pl.part_id)?.shape === 'idealized_box');

  const toBom = () => { const el = document.getElementById('bom'); el?.scrollIntoView({ behavior: 'smooth', block: 'start' }); el?.focus({ preventScroll: true }); };
  const toFailed = () => { const f = failed[0]; if (f) pickCheck(f.check, false); };

  const variantSentence = v.certified
    ? `All ${v.checks_total} checks pass for ${variantName(v, view.rows)}, packed in ${box ? `the custom container${box.name ? ` ${box.name}` : ''}` : v.form_factor}.${naNote}`
    : v.verdict === 'not_certified'
      ? `${variantName(v, view.rows)} fails ${failed.length} of ${v.checks_total} checks, ${failPhrases(v)}.${naNote}`
      : v.verdict === 'not_checked_yet'
        ? `${variantName(v, view.rows)} is ${v.status === 'certifying' ? 'being checked' : `still ${v.status}`}, so it has no result yet.`
        : `${variantName(v, view.rows)} has no certified layout. ${why ?? ''}`;
  // A run that ends with no certified layout says so first (spec section 6: red, cross, reason); the open variant follows.
  const sentence = noLayout ? `No variant in this run is certified. ${variantSentence}` : variantSentence;

  return (
    <div className="app paper run-app" data-certified={v.certified}>
      <header className="bar" ref={barRef}>
        <div className="brand">Text-to-Spaceship</div>
        <Steps current="run" onHome={onHome} />
        <div className="bar-main">
          <div className="bar-mark">{noLayout
            ? <Mark verdict="no_certified_layout" />
            : <Mark verdict={v.verdict} passed={v.checks_passed} total={v.checks_total} />}</div>
          <div className="bar-text">
            <h1>{title}</h1>
            <p className="bar-sentence">
              {sentence}{' '}
              <span className="muted">
                {running
                  ? `${checked} of ${view.rows.length} layouts checked so far, ${nCert} certified. The run is still going, and this page follows it live.`
                  : `${view.rows.length} layouts${view.wallS != null ? ` in ${wallText(view.wallS)}` : ''}, ${nCert} certified.`}
                {view.verdictReason ? ` ${humanize(checkNamesToWords(view.verdictReason), parts)}` : ''}
              </span>
            </p>
            <p className="tags">
              {layoutOk === true && (box
                ? <span className="tag tag-label" title="The certifier's verdict inside the brief's own container">VALIDATED for a plain box, not a CubeSat</span>
                : <span className="tag tag-label" title="The certifier's Stage 2 verdict for this layout">VALIDATED, ENGINEERING-CONSTRAINED</span>)}
              {layoutOk === false && <span className="tag tag-label">Not VALIDATED</span>}
              {stale && <span className="tag tag-stale">Made for an older brief revision, so this result is out of date</span>}
              {view.sample && <span className="tag tag-sample" title="The committed contract fixture. Its poses were placed by hand; the checks, masses and sources are computed from them and the catalog.">Sample data, hand-placed poses</span>}
              {view.source.kind === 'live' && <span className="tag">Live run {view.runId}</span>}
            </p>
          </div>
        </div>
        <div className="bar-side">
          {storyHref && <a className="story-link" href={storyHref}>Play the packing story</a>}
          <span className="honesty"><svg width="13" height="13" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true"><circle cx="8" cy="8" r="6.2" /><path d="M8 7.2v4" strokeLinecap="round" /><path d="M8 4.8v.1" strokeLinecap="round" /></svg>{HONESTY_LINE}</span>
          {v.certified
            ? <button className="btn-primary" onClick={toBom}>Get the BOM</button>
            : v.verdict !== 'not_checked_yet' && <button className="btn-primary" onClick={toFailed} disabled={!failed.length}>See what failed</button>}
        </div>
      </header>

      <main className="main" id="run-main">
        <nav className="rail" aria-label="Layout variants" ref={railRef}>
          <div className="rail-top">
            <h2 className="rail-h">Variants</h2>
            <button className="rail-chart" aria-pressed={chart} onClick={() => setChart((c) => !c)} title="Compare every variant by mass and fill">Chart</button>
          </div>
          <p className="rail-note muted small">Certified first, then most checks passed.</p>
          <ul>
            {view.rows.map((r, i) => {
              const rv = view.variants[r.variant_id];
              if (!rv) return null;
              const reason = whyItFails(rv.record);
              const s = statusLook(r.verdict, r.checks_passed, r.checks_total);
              return (
                <li key={r.variant_id}>
                  <button className={`vrow${s.dashed ? ' vrow-dashed' : ''}`} aria-pressed={r.variant_id === vid} onClick={() => chooseVariant(r.variant_id)}
                    data-verdict={r.verdict}
                    aria-label={`${variantName(r, view.rows)}, ${s.full}${r.fill_pct != null ? `, ${r.fill_pct} percent fill` : ''}.${reason ? ` ${reason}` : ''}${rv.stale ? ' Out of date.' : ''}`}>
                    <Thumb v={rv.record} env={rv.envelope} parts={rv.parts} />
                    <span className="vname" title={variantTip(r, view.rows)}>{variantName(r, view.rows)}</span>
                    <Mark verdict={r.verdict} passed={r.checks_passed} total={r.checks_total} compact />
                    <span className="vfill">{r.fill_pct != null ? `${r.fill_pct.toFixed(1)} % fill` : 'Fill not measured'}{i === 0 && r.certified ? ', best' : ''}</span>
                    {reason && <span className="vwhy">{reason}</span>}
                    {rv.stale && <span className="vwhy">Out of date, made for an older brief revision.</span>}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <section className="center" aria-label="Layout stage">
          {chart ? <Explorer view={view} current={vid} onOpen={(id) => { chooseVariant(id); setChart(false); }} onClose={() => setChart(false)} /> : (
          <div className="stage" data-dashed={look.dashed}>
            <div className="stage-top">
              <div className="chips">
                <Mark verdict={v.verdict} passed={v.checks_passed} total={v.checks_total} compact />
                <span className="chip glass">{where}{look.dashed ? ', dashed because not certified' : ''}</span>
                {idealized && <span className="chip glass">IDEALIZED, simplified shapes</span>}
              </div>
              <div className="stage-controls">
                <div className="views" role="group" aria-label="Camera view">
                  {VIEWS.map((x) => (
                    <button key={x.name} aria-pressed={camView.name === x.name} onClick={() => setCamView((c) => ({ name: x.name, n: c.n + 1 }))}>{x.label}</button>
                  ))}
                </div>
                <div className="views layers" role="group" aria-label="Show on the stage">
                  {shownLayers.map((x) => (
                    <button key={x.key} aria-pressed={layers[x.key]} onClick={() => setLayers((l) => ({ ...l, [x.key]: !l[x.key] }))}>{x.label}</button>
                  ))}
                </div>
              </div>
            </div>
            <div className="stage-view" tabIndex={0} onKeyDown={onKey} role="group"
              aria-label="3D stage. Arrow keys turn the view, plus and minus zoom, Escape clears the selection.">
              <div className="stage-floor" aria-hidden="true" />
              <Suspense fallback={<div className="stage-loading muted" role="status">Loading the 3D view</div>}>
                <Stage variant={v} env={env} parts={parts} highlight={highlight} overlap={overlap} selected={sel.ids}
                  isolate={isoKeys} layers={layers} onPart={pickPart} onHover={setHover} onZoom={setZoom} ctrlRef={ctrl} view={camView} />
              </Suspense>
            </div>
            <div className="stage-foot">
              <ul className="legend" aria-label="Legend. Press a subsystem to light only its parts.">
                {legend.map((s) => (
                  <li key={s.label}>
                    <button className="legend-btn" aria-pressed={isolate === s.label} onClick={() => { setIsolate((x) => (x === s.label ? null : s.label)); setOpenCheck(null); setSel({ open: null, ids: [], bom: null }); }}
                      title={isolate === s.label ? 'Show every part again' : `Light only the ${s.label.toLowerCase()} parts`}>
                      <i className="dot" style={{ background: s.color }} aria-hidden="true" />{s.label}<span className="legend-n num">{s.n}</span>
                    </button>
                  </li>
                ))}
                {m?.com_mm && <li><i className="com-dot" aria-hidden="true" />Centre of mass of the packed parts</li>}
                {layers.comBox && env.com_box_mm && <li><i className="key-dash" aria-hidden="true" />{box ? "The brief's" : 'CDS'} centre-of-mass box, {env.com_box_mm.map((x) => +(x * 2).toFixed(1)).join(' × ')} mm</li>}
                {layers.rails && !box && <li><i className="key-rail" aria-hidden="true" />Corner rails, 8.5 mm square</li>}
                {nClose > 0 && <li><i className="key-line key-close" aria-hidden="true" />Amber, {nClose === 1 ? 'a pair' : `${nClose} pairs`} closer than the gap rule</li>}
                {(nOverlap > 0 || overlap) && <li><i className="key-line key-overlap" aria-hidden="true" />Red, parts that overlap{nOverlap > 1 ? ` (${nOverlap} pairs)` : ''}</li>}
                {layers.exploded && <li className="legend-note">Exploded view. Parts are pushed apart to show them; gaps are not to scale and the measure lines are hidden.</li>}
              </ul>
              <div className="scale" aria-label={`Scale bar, ${scaleLen} millimetres`}>
                <span className="bar-line" style={{ width: scaleLen * zoom }} /><span>{scaleLen} mm</span>
              </div>
              <p className="stage-status" aria-live="polite">
                {hovered ? `${partName(parts, hovered.part_id)}, ${kg(hovered.mass_kg)}. Click for where it comes from.`
                  : 'Click a part or a check to see why. Drag or use the arrow keys to turn the view.'}
              </p>
            </div>
          </div>
          )}

          <dl className="specs" aria-label="Layout figures">
            <Spec k="Mass" v={m ? `${m.mass_kg.toFixed(3)} kg` : 'Not measured'} s={box ? (m?.mass_limit_kg != null ? `of ${m.mass_limit_kg} kg, not counting the container` : 'packed parts and external hardware') : m?.mass_limit_kg != null ? `of ${m.mass_limit_kg} kg, with ${m.mass_external_kg > 0 ? 'frame and external hardware' : 'frame'}` : 'packed parts, external hardware and frame'} ok={chk('max_mass_kg')?.passed} />
            <Spec k="Fill" v={m ? `${m.fill_pct.toFixed(1)} %` : 'Not measured'} s="part volume in the box around the parts" />
            <Spec k="Centre of mass distance" v={m?.com_offset_mm != null ? `${m.com_offset_mm.toFixed(1)} mm` : 'Not measured'}
              s={comBoxOut(v) != null ? `from the centre, but ${comBoxOut(v)!.toFixed(1)} mm outside the CDS box` : `from the centre${chk('com_offset_max_mm')?.limit != null ? `, the brief allows ${chk('com_offset_max_mm')!.limit} mm` : ''}`}
              ok={comBoxOut(v) != null ? false : chk('com_offset_max_mm')?.passed} />
            {m?.min_clearance_mm != null && m.min_clearance_mm < 0
              ? <Spec k="Smallest gap" v="Overlap" s="two packed parts intersect" ok={chk('min_clearance_mm')?.passed} />
              : <Spec k="Smallest gap" pre={m?.min_clearance_mm != null && !m.min_clearance_exact ? 'at least' : undefined} v={m?.min_clearance_mm != null ? `${m.min_clearance_mm.toFixed(1)} mm` : 'Not measured'}
                s={m?.min_clearance_mm == null ? 'the certifier measured no gap for this layout' : m.min_clearance_exact ? 'measured exactly (G4)' : 'a certified lower bound'} ok={chk('min_clearance_mm')?.passed} />}
            <Spec k="Checks" v={v.checks_total ? `${v.checks_passed} of ${v.checks_total}` : 'Not measured'} s={v.certified ? 'every hard check passes' : 'pass, certified needs all'} ok={v.checks_total ? v.certified : undefined} />
          </dl>
        </section>

        <aside className="drawer" aria-label="Checks and parts">
          <div className="seg" role="group" aria-label="Drawer view">
            <button aria-pressed={tab === 'checks'} onClick={() => setTab('checks')}>Checks <span className="muted">{v.checks_passed} of {v.checks_total} pass</span></button>
            <button aria-pressed={tab === 'parts'} onClick={() => setTab('parts')}>Parts <span className="muted">{parts.length}</span></button>
          </div>
          <div className="drawer-body" ref={drawerRef}>
            {tab === 'checks' ? (
              v.checks.length === 0 ? <p className="muted pad">This layout has not been checked yet.</p> : (
                <ul className="rows">
                  {sortChecks(v.checks).map((c) => {
                    const open = c.check === openCheck;
                    const ov = isOverlap(v, c.check);
                    const proof = proofOf(c, v.packer === 'proposed');
                    return (
                      <li key={c.check} className={open ? 'open' : ''} data-row={`check:${c.check}`}>
                        <button className="row check-row" aria-expanded={open} onClick={() => pickCheck(c.check)} data-passed={c.passed}>
                          <Pill ok={c.passed} overlap={ov} na={notApplicable(c)} />
                          <span className="row-body">
                            <span className="row-sentence">{humanize(c.sentence, parts)}</span>
                            <span className="row-meta"><span className="row-name">{checkLabel(c.check)}</span><span className="num">{checkMeta(v, c)}</span></span>
                            {proof && <span className={`proof proof-${proof.kind}`} title={proof.full}>{proof.short}</span>}
                          </span>
                        </button>
                        {open && <CheckDetail view={view} v={v} c={c} parts={parts} onPart={pickPart} />}
                      </li>
                    );
                  })}
                </ul>
              )
            ) : (
              <ul className="rows">
                {parts.map((p) => {
                  const open = sel.open === p.part_id;
                  return (
                    <li key={p.part_id} className={open ? 'open' : ''} data-row={`part:${p.part_id}`}>
                      <button className="row" aria-expanded={open} onClick={() => (open ? pickPart(null) : pickPart(p.part_id))}>
                        <i className="dot" style={{ background: subColor(p.subsystem) }} aria-hidden="true" />
                        <span className="row-name">{partName(parts, p.part_id)}</span>
                        <span className="row-val num">{kg(p.mass_kg)}</span>
                      </button>
                      {open && <PartWhy view={view} v={v} p={p} parts={parts} units={sel.ids.length} onCheck={(c) => pickCheck(c, false)} />}
                    </li>
                  );
                })}
              </ul>
            )}
            {tab === 'parts' && !sel.open && <p className="muted small pad">Select a part, here or on the stage, to see where its size, mass and place come from.</p>}
          </div>
          <section className="nchecked" aria-labelledby="nc-h">
            <h2 id="nc-h">Not checked yet</h2>
            <p>{sentenceList(headline)}.</p>
            {more.length > 0 && (
              <details><summary>{more.length} more limits of this model</summary><ul>{more.map((c) => <li key={c}>{c}</li>)}</ul></details>
            )}
            {!view.notCheckedYetComplete && <p className="small">The V4 API serves only this base list for now. The run's own extra limits are kept in its run record.</p>}
          </section>
        </aside>
      </main>

      <Bom v={v} rows={v.bom} parts={parts} lit={sel.bom} onLight={lightCatalog} peers={view.rows} />
      <footer className="foot muted small">
        {view.labels.join(', ')}. Run {view.runId}.{' '}
        {view.sample ? 'Sample data from the committed fixture. The poses were placed by hand and checked by the same rules as the engine.' : 'Live data from the V4 server.'}
      </footer>
    </div>
  );
}

/** How far this layout's centre of mass is outside the CDS box, mm, when a failed check says so; else null. The brief's
 * distance rule can pass while the box fails, so the centre-of-mass tile never shows a pass over a failing box. */
function comBoxOut(v: VariantRecord): number | null {
  const f = v.failures.find((x) => 'parts' in x && /CDS box/.test(v.checks.find((c) => c.check === x.check)?.sentence ?? '') && x.unit === 'mm' && x.hint?.mm != null);
  return f && 'hint' in f && f.hint?.mm != null ? f.hint.mm : null;
}

/** The brief's own title (not its file id), trailing file notes in brackets left out, as the story shows it. */
function useBriefTitle(view: RunView): string {
  const [t, setT] = useState(view.title);
  useEffect(() => {
    let on = true;
    briefTitle(view).then((x) => { if (on) setT(x.replace(/\s*\([^)]*\)\s*$/, '')); }).catch(() => undefined);
    return () => { on = false; };
    // the title depends on the run and its brief event only
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view.runId, view.events.length]);
  return t;
}

/** A live run with no variant to draw yet: what it is doing, from its own event log, and nothing that reads as a result. */
function RunProgress({ view, onHome }: { view: RunView; onHome?: () => void }) {
  const title = useBriefTitle(view);
  const running = view.status === 'running' || view.status === 'queued';
  return (
    <div className="app paper run-app">
      <header className="bar">
        <div className="brand">Text-to-Spaceship</div>
        <Steps current="run" onHome={onHome} />
        <div className="bar-main">
          <div className="bar-mark"><Mark verdict="not_checked_yet" /></div>
          <div className="bar-text">
            <h1>{title}</h1>
            <p className="bar-sentence">{running
              ? 'Choosing parts and packing. No layout is checked yet, and this page follows the run live.'
              : view.status === 'failed' ? 'The run stopped before it had a layout.' : 'This run has no layouts to show.'}</p>
          </div>
        </div>
        <div className="bar-side"><span className="honesty">{HONESTY_LINE}</span></div>
      </header>
      <main className="progress-main" aria-live="polite">
        <h2>What the run has done so far</h2>
        {view.events.length === 0 ? <p className="muted">Nothing yet.</p> : (
          <ol className="progress-list">
            {view.events.map((e) => <li key={e.seq}><span className="num muted">#{e.seq}</span> {humanize(e.summary, view.parts)}</li>)}
          </ol>
        )}
      </main>
    </div>
  );
}

function Spec({ k, v, s, ok, pre }: { k: string; v: string; s: string; ok?: boolean; pre?: string }) {
  return (
    <div className="spec">
      <dt>{k}{ok != null && <Pill ok={ok} />}</dt>
      <dd className={`fig num${v === 'Not measured' ? ' fig-none' : ''}`}>{pre && <span className="fig-pre">{pre} </span>}{v}</dd>
      <dd className="spec-s">{s}</dd>
    </div>
  );
}

function useRule(view: RunView, vid: string, check: string) {
  const [live, setLive] = useState<string | null>(null);
  useEffect(() => {
    if (view.source.kind !== 'live') return;
    let on = true;
    explainCheck(view.runId, vid, check).then((x) => { if (on) setLive(x.rule); }).catch(() => undefined);
    return () => { on = false; };
  }, [view, vid, check]);
  // Until explain_check answers, or when it cannot: the container wording for a run packed in a custom container.
  const container = !!view.variants[vid]?.envelope?.container || view.variants[vid]?.record.form_factor === 'custom';
  return live ?? ruleFallback(check, container);
}

function CheckDetail({ view, v, c, parts, onPart }: { view: RunView; v: VariantRecord; c: CheckResult; parts: RunPart[]; onPart: (id: string) => void }) {
  const f = failureFor(v, c.check);
  const rule = useRule(view, v.variant_id, c.check);
  const level = f?.level ?? c.level ?? null;
  const named = checkParts(v, c);
  const onStage = new Set(v.placements.map((p) => p.part_id));
  const involved = named.filter((id) => onStage.has(id) || !parts.some((p) => p.part_id === id));
  const unplaced = named.filter((id) => !involved.includes(id));
  const hint = hintText(v, c.check, parts);
  const ov = level === 'OVERLAP' && !c.passed;
  const proof = proofOf(c, v.packer === 'proposed');
  return (
    <div className="detail">
      {rule && <p className="rule">{humanize(rule, parts)}</p>}
      {proof && <p className={`proof-full proof-${proof.kind}`}>{proof.full}</p>}
      {level && <p className="level">Proof level <Term term={levelText(level)} tip={LEVEL_TIP} /></p>}
      {hint && <p className={`hint${ov ? ' hint-overlap' : ''}`}><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2.5 8h10M9 4.5L12.5 8 9 11.5" /></svg><span>{hint}</span></p>}
      {involved.length > 0 && (
        <div className={`callout${c.passed ? ' callout-pass' : ov ? ' callout-overlap' : ''}`}>
          <p className="callout-h">{involved.length === 2 ? 'The pair lit on the stage' : involved.length === 1 ? 'The part lit on the stage' : `The ${involved.length} parts lit on the stage`}</p>
          <ul>{involved.map((id) => (<li key={id}><button className="linkish" onClick={() => onPart(id)}>{partName(parts, id)}</button></li>))}</ul>
        </div>
      )}
      {unplaced.length > 0 && (
        <div className="callout callout-quiet">
          <p className="callout-h">{unplaced.length === 1 ? 'Not placed, so not on the stage' : `${unplaced.length} parts not placed, so not on the stage`}</p>
          <ul>{unplaced.map((id) => (<li key={id}><button className="linkish" onClick={() => onPart(id)}>{partName(parts, id)}</button></li>))}</ul>
        </div>
      )}
      <p className="muted small">It comes from {humanize(c.source ?? 'V4 certifier', parts)}. The rule's id is <code className="rule-id">{c.check}</code>.</p>
      <EvidenceList events={checkEvents(view.events, v.variant_id, c.check)} parts={parts} />
    </div>
  );
}

export function PartWhy({ view, v, p, parts, units, onCheck }: { view: RunView; v: VariantRecord; p: RunPart; parts: RunPart[]; units: number; onCheck: (c: string) => void }) {
  const pl = v.placements.find((x) => x.part_id === p.part_id);
  const named = v.checks.filter((c) => checkParts(v, c).includes(p.part_id));
  const f = (x: number) => +x.toFixed(1);
  const from = sourceChip(p);
  return (
    <div className="detail why" aria-label={`Why, ${partName(parts, p.part_id)}`}>
      {from && <p className="from"><span className="chip chip-from">{from.word}</span> <span className="muted small">{from.tip}</span></p>}
      <p>
        {p.vendor} part, {kg(p.mass_kg)}{units > 1 ? ' each' : ''}. {roleText(p.role)}.
        {units > 1 ? ` ${units} units of it are lit on the stage.` : ''}
      </p>
      <dl className="kv">
        <div><dt>Job</dt><dd><i className="dot" style={{ background: subColor(p.subsystem) }} aria-hidden="true" /> {subLabel(p.subsystem)}</dd></div>
        <div><dt>Mass source</dt><dd>{massSourceText(p.mass_source)}</dd></div>
        <div><dt>Size</dt><dd className="num">{p.dimensions_mm.map(f).join(' × ')} mm</dd></div>
        <div><dt>Vendor</dt><dd>{p.vendor}</dd></div>
      </dl>
      <p className="num">{pl
        ? `Placed at x ${f(pl.position_mm[0])}, y ${f(pl.position_mm[1])}, z ${f(pl.position_mm[2])} mm from the envelope centre.`
        : p.role === 'packed' ? 'Not placed in this layout.' : 'Not packed, so it has no place in the box.'}</p>
      {p.shape === 'idealized_box' && <p className="muted small">IDEALIZED, simplified shape. It is a box of the catalog dimensions because no CAD is imported.</p>}
      {named.length > 0 && (
        <div className="chips-row"><span>Checks that name this part</span>
          {named.map((c) => (<button key={c.check} className="chip btn-chip" onClick={() => onCheck(c.check)}><Pill ok={c.passed} overlap={isOverlap(v, c.check)} na={notApplicable(c)} />{checkLabel(c.check)}</button>))}
        </div>
      )}
      {p.source_url
        ? <p><a href={p.source_url} target="_blank" rel="noopener noreferrer">Open the datasheet<span className="sr"> for {p.name}, opens in a new tab</span></a></p>
        : <p className="muted small">The maker does not publish a datasheet link in the catalog.</p>}
      <EvidenceList events={partEvents(view.events, v.variant_id, p)} parts={parts} />
    </div>
  );
}
