// V3 CubeSat Builder — the manifest: what flies, loaded into the satellite's mass, power and volume as subsystem-
// coloured segments on one shared scale per stack. A recompute never moves the layout; segments slide to their new
// lengths and changed figures tick to their new values, then glow briefly so the change announces itself.
import { useEffect, useRef, useState, type ReactNode } from 'react';
import type { Analysis, PickItem, TradeRow } from './analysisTypes';
import { calcStatus, num, withUnit } from './analysisTypes';
import { Badge, StatusIcon } from '../components/ui';
import { SUBSYSTEMS, subsystemOf, type Subsystem } from './subsystems';

const reduceMotion = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

/** A number that ticks from its last value to the new one (ease-out, 420 ms) and glows while it changes. */
export function Tick({ value, format }: { value: number | null | undefined; format: (v: number) => string }) {
  const [shown, setShown] = useState<number | null>(value ?? null);
  const [changed, setChanged] = useState(false);
  const from = useRef<number | null>(value ?? null);
  useEffect(() => {
    if (value == null || !Number.isFinite(value)) {
      setShown(value ?? null);
      from.current = value ?? null;
      return;
    }
    const start = from.current;
    from.current = value;
    if (start == null || start === value || reduceMotion()) {
      setShown(value);
      if (start != null && start !== value) {
        setChanged(true);
        const t = setTimeout(() => setChanged(false), 900);
        return () => clearTimeout(t);
      }
      return;
    }
    setChanged(true);
    const t0 = performance.now();
    let raf = 0;
    const step = (t: number) => {
      const k = Math.min(1, (t - t0) / 420);
      const e = 1 - (1 - k) ** 3;
      setShown(start + (value - start) * e);
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    const off = setTimeout(() => setChanged(false), 900);
    return () => {
      cancelAnimationFrame(raf);
      clearTimeout(off);
      setShown(value);
    };
  }, [value]);
  if (shown == null) return <span className="tick tick-none">not computed</span>;
  return <span className={`tick${changed ? ' changed' : ''}`}>{format(shown)}</span>;
}

type Seg = { sub: Subsystem; value: number; note?: string };

function bySubsystem(items: { slot: string; it: PickItem }[], value: (it: PickItem) => number | null): { segs: Seg[]; missing: string[] } {
  const m = new Map<string, Seg>();
  const missing: string[] = [];
  for (const { slot, it } of items) {
    const v = value(it);
    if (v == null) {
      missing.push(it.name);
      continue;
    }
    const sub = subsystemOf(slot);
    const s = m.get(sub.id) ?? { sub, value: 0 };
    s.value += v * it.qty;
    m.set(sub.id, s);
  }
  const order = (s: Seg) => SUBSYSTEMS.findIndex((x) => x.id === s.sub.id);
  return { segs: [...m.values()].sort((x, y) => order(x) - order(y)), missing: [...new Set(missing)] };
}

/** One stack: segments by subsystem on a shared scale (the limit, or the total when there is none). */
function Stack(props: { label: string; value: ReactNode; status?: ReactNode; segs: Seg[]; scale: number; unit: string; marker?: { at: number; label: string }; note?: ReactNode; testid: string }) {
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    const r = requestAnimationFrame(() => setLoaded(true));
    return () => cancelAnimationFrame(r);
  }, []);
  const pct = (v: number) => (props.scale > 0 ? Math.max(0, Math.min(100, (100 * v) / props.scale)) : 0);
  return (
    <div className="stack-row" data-testid={props.testid}>
      <div className="stack-head">
        <span className="stack-label">{props.label}</span>
        <span className="stack-value num">{props.value}</span>
        {props.status}
      </div>
      <div className="stack-bar" role="img" aria-label={`${props.label}: ${props.segs.map((s) => `${s.sub.label} ${num(s.value)} ${props.unit}`).join(', ')}`}>
        {props.segs.map((s) => (
          <span
            key={s.sub.id}
            className="seg"
            title={`${s.sub.label}: ${num(s.value)} ${props.unit}${s.note ? ` (${s.note})` : ''}`}
            style={{ width: loaded ? `${pct(s.value)}%` : 0, background: s.sub.css }}
          />
        ))}
        {props.marker ? <span className="marker" style={{ left: `${pct(props.marker.at)}%` }} title={props.marker.label} /> : null}
      </div>
      {props.note ? <div className="stack-note">{props.note}</div> : null}
    </div>
  );
}

/** Mass, power draw and volume, each filled by subsystem. */
export function ManifestStacks({ a }: { a: Analysis }) {
  const flown = a.slots.flatMap((s) => (a.picks[s.id]?.items ?? []).map((it) => ({ slot: s.id, it, place: a.picks[s.id].place })));
  const mass = a.calcs['budget.mass'];
  const ms = mass ? calcStatus(mass, a.checks) : null;
  const m = bySubsystem(flown, (it) => it.mass_kg);
  const harness = typeof mass?.harness_kg === 'number' ? mass.harness_kg : 0;
  const massSegs = harness ? [...m.segs, { sub: { id: 'harness', label: 'Harness (ASSUMED)', css: 'var(--border)', hex: '#7D8798' }, value: harness }] : m.segs;
  const limit = typeof mass?.limit_kg === 'number' ? mass.limit_kg : massSegs.reduce((n, s) => n + s.value, 0);
  const withMargin = typeof mass?.with_margin_kg === 'number' ? mass.with_margin_kg : null;

  const p = bySubsystem(flown, (it) => it.power_w?.typical ?? null);
  const pTotal = p.segs.reduce((n, s) => n + s.value, 0);

  const vol = a.calcs['structure.volume'];
  const vs = vol ? calcStatus(vol, a.checks) : null;
  const inside = flown.filter((x) => x.place === 'internal');
  const v = bySubsystem(inside, (it) => (it.dims_mm && it.dims_mm.length === 3 ? (it.dims_mm[0] * it.dims_mm[1] * it.dims_mm[2]) / 1e3 : null));
  const vTotal = v.segs.reduce((n, s) => n + s.value, 0);
  const fill = typeof vol?.value === 'number' ? vol.value : null;
  const inner = fill && fill > 0 ? vTotal / (fill / 100) : vTotal;

  const present = new Set([...m.segs, ...p.segs, ...v.segs].map((s) => s.sub.id));
  return (
    <section className="manifest-stacks" aria-label="What fills the satellite" data-testid="manifest-stacks">
      <Stack
        testid="stack-mass"
        label="Mass"
        value={
          <>
            <Tick value={withMargin ?? mass?.value as number} format={(x) => withUnit(x, 'kg')} /> <span className="muted">of {withUnit(limit, 'kg')}</span>
          </>
        }
        status={ms ? <Badge tone={ms.tone} title={ms.detail ?? undefined}>{ms.text}</Badge> : null}
        segs={massSegs}
        scale={limit}
        unit="kg"
        marker={withMargin != null ? { at: withMargin, label: `With the ${typeof mass?.margin_pct === 'number' ? mass.margin_pct : 20} % design margin: ${withUnit(withMargin, 'kg')}` } : undefined}
        note={m.missing.length ? `${m.missing.join(', ')} ${m.missing.length > 1 ? "don't" : "doesn't"} publish a mass.` : 'The line marks the total with the design margin.'}
      />
      <Stack
        testid="stack-power"
        label="Typical power draw"
        value={<Tick value={pTotal} format={(x) => withUnit(x, 'W')} />}
        segs={p.segs}
        scale={pTotal}
        unit="W"
        note={
          p.missing.length ? (
            <span className="warn-text" title={p.missing.join(', ')}>
              <StatusIcon tone="warn" /> {p.missing.length === 1 ? `${p.missing[0]} doesn't` : `${p.missing.length} parts don't`} publish their power, so this is a lower bound.
            </span>
          ) : (
            'Published typical draw of every part, before duty cycles.'
          )
        }
      />
      <Stack
        testid="stack-volume"
        label="Inner volume"
        value={
          <>
            <Tick value={fill} format={(x) => withUnit(x, '%')} /> <span className="muted">used</span>
          </>
        }
        status={vs ? <Badge tone={vs.tone} title={vs.detail ?? undefined}>{vs.text}</Badge> : null}
        segs={v.segs}
        scale={inner}
        unit="cm³"
        note={v.missing.length ? `${v.missing.join(', ')} ${v.missing.length > 1 ? "don't" : "doesn't"} publish a size.` : 'Parts inside the structure, by their published boxes.'}
      />
      <ul className="legend-row" aria-label="Subsystem colours">
        {SUBSYSTEMS.filter((s) => present.has(s.id)).map((s) => (
          <li key={s.id}>
            <span className="dot" style={{ background: s.css }} aria-hidden />
            {s.label}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The CubeSat size as a direct switch: every size with whether it passes, the recommendation first. */
export function SizeSwitch({ a, busy, onSize }: { a: Analysis; busy: boolean; onSize: (u: number | null) => void }) {
  const rec = a.trade.find((t) => t.feasible) ?? null;
  const option = (t: TradeRow) => (
    <button
      key={t.size_u}
      type="button"
      className="size-opt"
      aria-pressed={a.size_user && a.size_u === t.size_u}
      data-current={a.size_u === t.size_u ? 'true' : undefined}
      disabled={busy}
      onClick={() => onSize(t.size_u)}
      title={t.feasible ? `${t.label} passes every check` : `${t.label} fails ${t.failures.length}: ${t.failures.join('; ')}`}
      data-testid={`size-${t.size_u}`}
    >
      <span className={t.feasible ? 'i-ok' : 'i-err'}>
        <StatusIcon tone={t.feasible ? 'ok' : 'err'} />
      </span>
      {t.label}
      <span className="sr-only">{t.feasible ? ' passes' : ` fails ${t.failures.length} checks`}</span>
    </button>
  );
  return (
    <div className="size-switch" role="group" aria-label="CubeSat size">
      <button type="button" className="size-opt auto" aria-pressed={!a.size_user} disabled={busy} onClick={() => onSize(null)} data-testid="size-auto">
        Recommended{rec ? ` (${rec.label})` : ''}
      </button>
      {a.trade.map(option)}
    </div>
  );
}
