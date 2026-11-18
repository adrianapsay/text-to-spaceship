// The DOM layer over the 3D stage: bare callouts (no card) in four fixed slots with dotted leader lines to their projected
// anchors (Arduino), nTop boxed values, measure labels, subsystem group labels and the centre-of-mass mark. The stage
// projects the anchors every frame; this layer moves its elements directly (no React render per frame), hides a
// leader whose anchor is behind a part or off the stage, and under 600px turns the cards into numbered pins.
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { Callout, CalloutValue, Measure } from './story';
import type { Vec3 } from './types';
import type { Projected, StageBus } from './StoryStage';
import { StatusShape, StoryIcon } from './StoryIcons';

export type Slot = 'tl' | 'tr' | 'bl' | 'br';
const SLOTS: Slot[] = ['tl', 'tr', 'bl', 'br'];

export function BoxedValue({ v, showKey = true }: { v: CalloutValue; showKey?: boolean }) {
  return (
    <span className="bv">
      {showKey && <span className="bv-key">{v.key}</span>}
      <span className="bv-vu"><span className="bv-box">{v.value}</span>{v.unit && <span className="bv-unit">{v.unit}</span>}</span>
    </span>
  );
}

/** True when a value's key only repeats the callout's title ("Room" and "Room"), so the key is left out. */
const sameWords = (a: string, b: string) => { const x = a.toLowerCase(); const y = b.toLowerCase(); return x === y || y.includes(x) || x.includes(y); };

/** A callout as nTop and Arduino draw one on the model: no card. A square bullet (the category swatch or pattern) or
 * the status shape, a small-caps title, the boxed value with its unit on the same line, at most one short line under
 * it. The longer explanation shows on hover or keyboard focus (and in full in the phone's list, `full`). */
export function CalloutCard({ c, n, full, card }: { c: Callout; n?: number; full?: boolean; card?: boolean }) {
  const open = !!full || !!c.expanded;
  const more = !!c.line && !open;
  const showKey = !!c.value && !sameWords(c.value.key, c.title);
  return (
    <div className={`co${card ? ' co-card' : ''}${c.status ? ` co-${c.status}` : ''}`} tabIndex={more ? 0 : undefined} data-more={more ? 'true' : undefined}
      aria-label={more ? `${c.title}${c.value ? `, ${c.value.value}${c.value.unit ? ` ${c.value.unit}` : ''}` : ''}. ${c.short ? `${c.short}. ` : ''}${c.line}` : undefined}>
      <div className="co-row">
        {n != null && <span className="pin-n" aria-hidden="true">{n}</span>}
        {c.status
          ? <StatusShape kind={c.status} size={12} />
          : card ? <span className="co-ic" aria-hidden="true"><StoryIcon name={c.icon} size={18} /></span>
          : <span className={`co-sq bv-${c.value?.pattern ?? 'solid'}`} style={c.value?.swatch ? { color: c.value.swatch } : undefined} aria-hidden="true" />}
        <span className="co-t" title={card ? c.title : undefined}>{c.title}</span>
        {c.value && !showKey && <BoxedValue v={c.value} showKey={false} />}
      </div>
      {c.value && showKey && <div className="co-v"><BoxedValue v={c.value} /></div>}
      {/* In the full list the short line is left out when the sentence already says it. */}
      {c.short && !(open && c.line && c.line.toLowerCase().includes(c.short.toLowerCase())) && <p className="co-s">{c.short}</p>}
      {c.line && (open ? <p className="co-l">{c.line}</p> : <p className="co-more" aria-hidden="true">{c.line}</p>)}
    </div>
  );
}

/** Picks a slot for each callout so leaders are short and do not cross (all 24 ways tried; at most four cards). */
export function assignSlots(anchors: (Projected | null)[], w: number, h: number): Slot[] {
  const at: Record<Slot, [number, number]> = { tl: [w * 0.14, h * 0.22], tr: [w * 0.86, h * 0.22], bl: [w * 0.14, h * 0.72], br: [w * 0.86, h * 0.72] };
  const n = anchors.length;
  let best: Slot[] = SLOTS.slice(0, n); let bestCost = Infinity;
  const perms = (xs: Slot[], k: number): Slot[][] => (k === 0 ? [[]] : xs.flatMap((x, i) => perms([...xs.slice(0, i), ...xs.slice(i + 1)], k - 1).map((r) => [x, ...r])));
  const cross = (a: number[], b: number[], c: number[], d: number[]) => {
    const o = (p: number[], q: number[], r: number[]) => Math.sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
    return o(a, b, c) !== o(a, b, d) && o(c, d, a) !== o(c, d, b);
  };
  for (const p of perms(SLOTS, Math.min(n, 4))) {
    let cost = 0;
    const segs: number[][][] = [];
    p.forEach((s, i) => {
      const a = anchors[i];
      if (!a || !a.on) { cost += SLOTS.indexOf(s) * 0.01; return; }
      const q = at[s];
      cost += Math.hypot(q[0] - a.x, q[1] - a.y);
      segs.push([q, [a.x, a.y]]);
    });
    for (let i = 0; i < segs.length; i += 1) for (let j = i + 1; j < segs.length; j += 1) if (cross(segs[i][0], segs[i][1], segs[j][0], segs[j][1])) cost += 10000;
    if (cost < bestCost) { bestCost = cost; best = p; }
  }
  return best;
}

export interface OverlayPoint { id: string; at: Vec3; kind: 'measure' | 'group' | 'com'; text?: string; tone?: Measure['tone']; swatch?: string }

/** Phone pins never cover each other: a pin within `gap` px of one already placed moves down and right along the
 * diagonal until it is clear (the numbered list below the stage says what each pin is). Pure, for the tests. */
export function spreadPins(at: ({ x: number; y: number } | null)[], gap = 22): ({ x: number; y: number } | null)[] {
  const placed: { x: number; y: number }[] = [];
  return at.map((p) => {
    if (!p) return null;
    const q = { ...p };
    for (let n = 0; n < 12 && placed.some((o) => Math.hypot(o.x - q.x, o.y - q.y) < gap); n++) { q.x += gap * 0.75; q.y += gap * 0.75; }
    placed.push(q);
    return q;
  });
}

export function StageOverlay({ callouts, points, bus, compact, stepKey, numbers, card }: {
  callouts: Callout[]; points: OverlayPoint[]; bus: React.MutableRefObject<StageBus>; compact: boolean; stepKey: string;
  /** Arduino's callout: a light card with a line icon, the small-caps title and one plain line (the live view). */
  card?: boolean;
  /** Pin numbers for the anchored callouts (story.ts calloutNumbers), shared with the phone's callout list. */
  numbers?: Map<string, number>;
}) {
  const layer = useRef<HTMLDivElement>(null);
  const cardEls = useRef<(HTMLDivElement | null)[]>([]);
  const pathEls = useRef<(SVGPathElement | null)[]>([]);
  const ringEls = useRef<(SVGCircleElement | null)[]>([]);
  const pinEls = useRef<(HTMLSpanElement | null)[]>([]);
  const pointEls = useRef<(HTMLElement | null)[]>([]);
  const [slots, setSlots] = useState<Slot[]>(() => SLOTS.slice(0, callouts.length));
  const assigned = useRef<string>('');
  const sig = `${stepKey}|${callouts.map((c) => c.id).join(',')}`;
  const rects = useRef<{ x: number; y: number; w: number; h: number }[]>([]);

  const measure = () => {
    const L = layer.current; if (!L) return;
    const lr = L.getBoundingClientRect();
    rects.current = cardEls.current.map((el) => {
      const row = (el?.querySelector('.co-card') ?? el?.querySelector('.co-row')) as HTMLElement | null;
      if (!row) return { x: 0, y: 0, w: 0, h: 0 };
      const r = row.getBoundingClientRect();
      return { x: r.left - lr.left, y: r.top - lr.top, w: r.width, h: r.height };
    });
  };
  useLayoutEffect(measure);
  useEffect(() => {
    const L = layer.current;
    if (!L || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(measure);
    ro.observe(L);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    bus.current.anchors = callouts.map((c) => c.anchor);
    bus.current.points = points.map((p) => p.at);
    bus.current.onFrame = (anchors, pts, size) => {
      if (!compact && assigned.current !== sig && anchors.length === callouts.length) {
        assigned.current = sig;
        const s = assignSlots(anchors.map((a, i) => (callouts[i].anchor.kind === 'none' ? null : a)), size.w, size.h);
        setSlots((old) => (old.join() === s.join() ? old : s));
      }
      const pinAt = compact ? spreadPins(anchors.map((a, i) => (a.on && callouts[i]?.anchor.kind !== 'none' ? a : null))) : [];
      anchors.forEach((a, i) => {
        const path = pathEls.current[i]; const ring = ringEls.current[i]; const pin = pinEls.current[i];
        const show = a.on && callouts[i]?.anchor.kind !== 'none';
        const pp = pinAt[i] ?? a;
        if (pin) { pin.style.transform = `translate(${pp.x.toFixed(1)}px, ${pp.y.toFixed(1)}px)`; pin.style.visibility = show ? 'visible' : 'hidden'; }
        if (!path || !ring) return;
        const r = rects.current[i];
        if (!show || !r || !r.w) { path.style.visibility = 'hidden'; ring.style.visibility = 'hidden'; return; }
        // The leader leaves the title row on the side that faces the model, runs a short level run, then goes
        // straight to the anchor (one elbow, as on a drawing).
        const left = r.x + r.w / 2 < size.w / 2;
        const sx = left ? r.x + r.w + 8 : r.x - 8;
        const sy = r.y + (card ? r.h / 2 : Math.min(r.h / 2, 9)); // the first line of the title, where the bullet is (a card's middle)
        const ex = left ? sx + 18 : sx - 18;
        path.setAttribute('d', `M${sx.toFixed(1)} ${sy.toFixed(1)}L${ex.toFixed(1)} ${sy.toFixed(1)}L${a.x.toFixed(1)} ${a.y.toFixed(1)}`);
        ring.setAttribute('cx', a.x.toFixed(1)); ring.setAttribute('cy', a.y.toFixed(1));
        path.style.visibility = 'visible'; ring.style.visibility = 'visible';
      });
      pts.forEach((p, i) => {
        const el = pointEls.current[i]; if (!el) return;
        el.style.transform = `translate(${p.x.toFixed(1)}px, ${p.y.toFixed(1)}px)`;
        el.style.visibility = p.on ? 'visible' : 'hidden';
      });
    };
  });
  useEffect(() => () => { bus.current.onFrame = undefined; }, [bus]);

  return (
    <div className="overlay" ref={layer} data-compact={compact}>
      {!compact && (
        <svg className="leaders" aria-hidden="true">
          {callouts.map((c, i) => (
            <g key={c.id}>
              <path ref={(el) => { pathEls.current[i] = el; }} className="leader" style={{ visibility: 'hidden' }} />
              <circle ref={(el) => { ringEls.current[i] = el; }} className="leader-end" r="3" style={{ visibility: 'hidden' }} />
            </g>
          ))}
        </svg>
      )}
      {points.map((p, i) => (
        <span key={p.id} ref={(el) => { pointEls.current[i] = el; }} className={`opt opt-${p.kind}${p.tone ? ` opt-${p.tone}` : ''}`} style={{ visibility: 'hidden' }} aria-hidden="true">
          {p.kind === 'com'
            ? (() => { const c = p.tone === 'err' ? '#b42318' : p.tone === 'unproven' ? '#8a5a00' : '#18213d'; return <svg width="16" height="16" viewBox="0 0 14 14"><circle cx="7" cy="7" r="6" fill="#fbf6ec" stroke={c} strokeWidth="1.4" /><path d="M7 1a6 6 0 0 1 6 6H7zM7 13a6 6 0 0 1-6-6h6z" fill={c} /></svg>; })()
            : p.kind === 'group'
              ? <><span className="sq" style={{ background: p.swatch }} />{p.text}</>
              : <span className="opt-box">{p.text}</span>}
        </span>
      ))}
      {compact
        ? callouts.map((c, i) => (c.anchor.kind === 'none' ? null : (
          <span key={c.id} ref={(el) => { pinEls.current[i] = el; }} className="pin" style={{ visibility: 'hidden' }} aria-hidden="true">{numbers?.get(c.id) ?? i + 1}</span>
        )))
        : callouts.map((c, i) => (
          <div key={c.id} ref={(el) => { cardEls.current[i] = el; }} className={`slot slot-${slots[i] ?? SLOTS[i]}`}>
            <CalloutCard c={c} card={card} />
          </div>
        ))}
    </div>
  );
}
