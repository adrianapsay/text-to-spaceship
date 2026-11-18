// The Benchmarks tab's two charts, drawn as SVG on the dark stage. The race: each algorithm's median over seeds
// against search effort, its quartile band behind it, labelled at the line's end; a crosshair reads every line at
// one effort. The columns: one column per algorithm, a dot per seed and a tick at the median (or a bar for a share).
// Colours follow the algorithm, never its rank (the palette is validated for the stage, dataviz/validate_palette).
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import type { Band, Metric, Standing } from './model';
import { fmtNumber, fmtValue } from './model';

/** Fixed colour per algorithm (categorical slots 1–5 of the reference palette, dark steps). */
export const ALGO_HEX: Record<string, string> = {
  V5: '#3987e5',
  V7: '#d95926',
  V5m: '#199e70',
  V9: '#c98500',
  V1: '#d55181',
};
export const algoHex = (id: string) => ALGO_HEX[id] ?? '#9aa8bf';

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.round(e.contentRect.width)));
    ro.observe(el);
    setW(el.clientWidth);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

/** Round ticks over [lo, hi]. */
export function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return [];
  if (hi === lo) return [lo];
  const raw = (hi - lo) / count;
  const p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((k) => k * p).find((s) => s >= raw) ?? raw;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(Number(v.toFixed(10)));
  return out;
}

/** Decimals that tell neighbouring ticks apart (the step's own decimals). */
export function tickDigits(ticks: number[]): number {
  if (ticks.length < 2) return 0;
  const step = Number((ticks[1] - ticks[0]).toPrecision(6));
  const s = String(step);
  return s.includes('e-') ? Number(s.split('e-')[1]) : s.includes('.') ? s.split('.')[1].length : 0;
}
const fmtTick = (v: number, digits: number) => (Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en-US') : v.toFixed(digits));

function Tip({ x, y, w, children }: { x: number; y: number; w: number; children: ReactNode }) {
  const left = Math.min(Math.max(8, x + 14), Math.max(8, w - 220));
  return (
    <div className="b-tip" style={{ left, top: y }} role="presentation">
      {children}
    </div>
  );
}

export function RaceChart(props: {
  bands: Record<string, Band[]>;
  order: string[];
  name: (id: string) => string;
  metric: Metric;
  budget: number;
  reference?: { value: number; label: string } | null;
}) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const H = W < 560 ? 260 : 340;
  const narrow = W < 560;
  const m = { l: 52, r: narrow ? 16 : 168, t: 14, b: 44 };
  const iw = Math.max(10, W - m.l - m.r);
  const ih = H - m.t - m.b;
  const ids = props.order.filter((id) => props.bands[id]?.length);
  const all = ids.flatMap((id) => props.bands[id].flatMap((b) => [b.q1, b.q3]));
  if (props.reference) all.push(props.reference.value);
  const lo0 = Math.min(...all);
  const hi0 = Math.max(...all);
  const pad = (hi0 - lo0 || Math.abs(hi0) || 1) * 0.08;
  const yTicks = niceTicks(lo0 - pad, hi0 + pad, 5);
  const ylo = Math.min(lo0 - pad, yTicks[0] ?? lo0);
  const yhi = Math.max(hi0 + pad, yTicks[yTicks.length - 1] ?? hi0);
  const x = (e: number) => m.l + (e / props.budget) * iw;
  const y = (v: number) => m.t + ih - ((v - ylo) / (yhi - ylo || 1)) * ih;
  const xTicks = niceTicks(0, props.budget, narrow ? 3 : 6);
  const [hover, setHover] = useState<number | null>(null);

  // labels at the line ends, pushed apart so none overlap
  const ends = useMemo(() => {
    const e = ids.map((id) => {
      const b = props.bands[id];
      const last = b[b.length - 1];
      return { id, v: last.median, y: 0, ty: 0 };
    });
    e.forEach((p) => (p.y = p.ty = m.t + ih - ((p.v - ylo) / (yhi - ylo || 1)) * ih));
    e.sort((a, b) => a.y - b.y);
    for (let i = 1; i < e.length; i++) if (e[i].ty - e[i - 1].ty < 30) e[i].ty = e[i - 1].ty + 30;
    const over = e.length ? e[e.length - 1].ty - (m.t + ih) : 0;
    if (over > 0) e.forEach((p) => (p.ty -= over));
    return e;
  }, [ids, props.bands, ylo, yhi, ih, m.t]);

  const marks = ids.length ? props.bands[ids[0]].map((b) => b.effort) : [];
  const at = (id: string, e: number) => {
    const b = props.bands[id];
    let best: Band | null = null;
    for (const p of b) if (p.effort <= e) best = p;
    return best;
  };
  const onMove = (ev: React.PointerEvent<SVGRectElement>) => {
    const r = (ev.currentTarget as SVGRectElement).getBoundingClientRect();
    const e = ((ev.clientX - r.left) / r.width) * props.budget;
    const all = [...new Set(ids.flatMap((id) => props.bands[id].map((b) => b.effort)))];
    if (!all.length) return;
    setHover(all.reduce((p, q) => (Math.abs(q - e) < Math.abs(p - e) ? q : p)));
  };

  return (
    <div ref={ref} className="b-chart" data-testid="race-chart">
      {W > 0 ? (
        <svg width={W} height={H} role="img" aria-label={`${props.metric.axis} against search effort, the median of each algorithm`}>
          {yTicks.map((t) => (
            <g key={`y${t}`}>
              <line className="b-grid" x1={m.l} x2={m.l + iw} y1={y(t)} y2={y(t)} />
              <text className="b-tick" x={m.l - 8} y={y(t)} dy="0.32em" textAnchor="end">
                {fmtTick(t, tickDigits(yTicks))}
              </text>
            </g>
          ))}
          {xTicks.map((t) => (
            <text key={`x${t}`} className="b-tick" x={x(t)} y={m.t + ih + 18} textAnchor="middle">
              {fmtTick(t, 0)}
            </text>
          ))}
          <line className="b-axis" x1={m.l} x2={m.l + iw} y1={m.t + ih} y2={m.t + ih} />
          <text className="b-axis-title" x={m.l + iw} y={H - 6} textAnchor="end">
            Search effort, in layouts tried
          </text>
          {props.reference ? (
            <g>
              <line className="b-ref" x1={m.l} x2={m.l + iw} y1={y(props.reference.value)} y2={y(props.reference.value)} />
              <text className="b-ref-label" x={m.l + 6} y={y(props.reference.value) - 6}>
                {props.reference.label}
              </text>
            </g>
          ) : null}
          {ids.map((id) => {
            const b = props.bands[id];
            const area = `M${b.map((p) => `${x(p.effort)},${y(p.q3)}`).join('L')}L${[...b].reverse().map((p) => `${x(p.effort)},${y(p.q1)}`).join('L')}Z`;
            return <path key={`a${id}`} d={area} fill={algoHex(id)} opacity={0.14} />;
          })}
          {ids.map((id) => {
            const b = props.bands[id];
            const d = `M${b.map((p) => `${x(p.effort)},${y(p.median)}`).join('L')}`;
            const last = b[b.length - 1];
            return (
              <g key={`l${id}`}>
                <path className="b-line" d={d} stroke={algoHex(id)} pathLength={1} />
                <circle cx={x(last.effort)} cy={y(last.median)} r={4} fill={algoHex(id)} className="b-ring" />
              </g>
            );
          })}
          {narrow
            ? null
            : ends.map((p) => (
                <g key={`e${p.id}`} className="b-end">
                  <line className="b-leader" x1={x(props.bands[p.id][props.bands[p.id].length - 1].effort) + 6} x2={m.l + iw + 12} y1={p.y} y2={p.ty} />
                  <circle cx={m.l + iw + 18} cy={p.ty} r={4} fill={algoHex(p.id)} />
                  <text x={m.l + iw + 28} y={p.ty} dy="-0.15em" className="b-end-name">
                    {props.name(p.id)}
                  </text>
                  <text x={m.l + iw + 28} y={p.ty} dy="1.05em" className="b-end-value">
                    {fmtValue(p.v, props.metric)}
                  </text>
                </g>
              ))}
          {hover != null ? <line className="b-cross" x1={x(hover)} x2={x(hover)} y1={m.t} y2={m.t + ih} /> : null}
          {hover != null
            ? ids.map((id) => {
                const p = at(id, hover);
                return p ? <circle key={`h${id}`} cx={x(hover)} cy={y(p.median)} r={4.5} fill={algoHex(id)} className="b-ring" /> : null;
              })
            : null}
          <rect x={m.l} y={m.t} width={iw} height={ih} fill="transparent" onPointerMove={onMove} onPointerLeave={() => setHover(null)} />
        </svg>
      ) : null}
      {hover != null && W > 0 ? (
        <Tip x={x(hover)} y={m.t + 4} w={W}>
          <div className="b-tip-head">{Math.round(hover).toLocaleString('en-US')} layouts tried</div>
          {ids
            .map((id) => ({ id, p: at(id, hover) }))
            .filter((r) => r.p)
            .sort((a, b) => (props.metric.better === 'lower' ? 1 : -1) * (a.p!.median - b.p!.median))
            .map(({ id, p }) => (
              <div key={id} className="b-tip-row">
                <span className="b-dot" style={{ background: algoHex(id) }} />
                <span>{props.name(id)}</span>
                <span className="num">{fmtValue(p!.median, props.metric)}</span>
              </div>
            ))}
        </Tip>
      ) : null}
      {marks.length === 0 ? null : <span className="sr-only">{ids.map((id) => `${props.name(id)} ends at ${fmtValue(props.bands[id][props.bands[id].length - 1].median, props.metric)}`).join('. ')}.</span>}
    </div>
  );
}

export function ColumnsChart(props: { rows: Standing[]; order: string[]; name: (id: string) => string; metric: Metric }) {
  const [ref, W] = useWidth<HTMLDivElement>();
  const H = W < 560 ? 260 : 320;
  const m = { l: 52, r: 12, t: 22, b: 56 };
  const iw = Math.max(10, W - m.l - m.r);
  const ih = H - m.t - m.b;
  const share = props.metric.kind === 'share';
  const rows = props.order.map((id) => props.rows.find((r) => r.algorithm === id)).filter((r): r is Standing => !!r);
  const vals = rows.flatMap((r) => r.values.map((v) => v.value));
  let lo = share ? 0 : Math.min(...vals);
  let hi = share ? 100 : Math.max(...vals);
  if (!share) {
    const pad = (hi - lo || Math.abs(hi) || 1) * 0.12;
    lo = Math.max(0, lo - pad);
    hi += pad;
  }
  const yTicks = niceTicks(lo, hi, 5);
  if (!share && yTicks.length) {
    lo = Math.min(lo, yTicks[0]);
    hi = Math.max(hi, yTicks[yTicks.length - 1]);
  }
  const band = iw / Math.max(1, rows.length);
  const cx = (i: number) => m.l + band * (i + 0.5);
  const y = (v: number) => m.t + ih - ((v - lo) / (hi - lo || 1)) * ih;
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null);
  const bw = Math.min(24, band * 0.4);
  return (
    <div ref={ref} className="b-chart" data-testid="columns-chart">
      {W > 0 && vals.length + (share ? rows.length : 0) > 0 ? (
        <svg width={W} height={H} role="img" aria-label={`${props.metric.axis} by algorithm, ${share ? 'the share of runs' : 'one dot per seed and a tick at the median'}`}>
          {yTicks.map((t) => (
            <g key={`y${t}`}>
              <line className="b-grid" x1={m.l} x2={m.l + iw} y1={y(t)} y2={y(t)} />
              <text className="b-tick" x={m.l - 8} y={y(t)} dy="0.32em" textAnchor="end">
                {fmtTick(t, tickDigits(yTicks))}
              </text>
            </g>
          ))}
          <line className="b-axis" x1={m.l} x2={m.l + iw} y1={m.t + ih} y2={m.t + ih} />
          {rows.map((r, i) => {
            const c = algoHex(r.algorithm);
            return (
              <g key={r.algorithm}>
                <text className="b-col-name" x={cx(i)} y={m.t + ih + 20} textAnchor="middle">
                  {props.name(r.algorithm)}
                </text>
                <text className="b-tick" x={cx(i)} y={m.t + ih + 36} textAnchor="middle">
                  {r.runs} run{r.runs === 1 ? '' : 's'}
                </text>
                {share && r.median != null ? (
                  <g>
                    <path
                      d={`M${cx(i) - bw / 2},${y(0)}V${y(r.median) + 4}a4,4 0 0 1 4,-4H${cx(i) + bw / 2 - 4}a4,4 0 0 1 4,4V${y(0)}Z`}
                      fill={c}
                      onPointerEnter={() => setTip({ x: cx(i), y: y(r.median!) - 40, text: `${r.valid} of ${r.runs} runs valid` })}
                      onPointerLeave={() => setTip(null)}
                    />
                    <text className="b-cap" x={cx(i)} y={y(r.median) - 8} textAnchor="middle">
                      {fmtValue(r.median, props.metric)}
                    </text>
                  </g>
                ) : null}
                {!share
                  ? r.values.map((v, k) => {
                      const jitter = r.values.length > 1 ? ((k / (r.values.length - 1)) - 0.5) * Math.min(28, band * 0.35) : 0;
                      return (
                        <circle
                          key={v.seed}
                          cx={cx(i) + jitter}
                          cy={y(v.value)}
                          r={4.5}
                          fill={c}
                          className="b-ring"
                          onPointerEnter={() => setTip({ x: cx(i) + jitter, y: y(v.value) - 40, text: `Seed ${v.seed}, ${fmtValue(v.value, props.metric)}` })}
                          onPointerLeave={() => setTip(null)}
                        />
                      );
                    })
                  : null}
                {!share && r.median != null ? (
                  <g>
                    <line className="b-median" x1={cx(i) - Math.min(26, band * 0.3)} x2={cx(i) + Math.min(26, band * 0.3)} y1={y(r.median)} y2={y(r.median)} />
                    <text className="b-cap" x={cx(i) + Math.min(26, band * 0.3) + 6} y={y(r.median)} dy="0.32em">
                      {fmtNumber(r.median, props.metric)}
                    </text>
                  </g>
                ) : null}
              </g>
            );
          })}
        </svg>
      ) : W > 0 ? (
        <div className="b-chart-empty">No run has a value for this measurement yet.</div>
      ) : null}
      {tip ? (
        <Tip x={tip.x} y={tip.y} w={W}>
          {tip.text}
        </Tip>
      ) : null}
    </div>
  );
}
