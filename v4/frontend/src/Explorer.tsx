// The variants explorer: every variant with a layout as a point, mass across and fill up, certified as a filled green
// circle and not certified as a hollow amber triangle (shape and colour, each with its word in the legend). Hover or
// focus shows the variant, its checks and its centre-of-mass margin; click or Enter opens that layout.
import { useEffect, useRef, useState } from 'react';
import type { RunView } from './data';
import { comLimit, comMarginText, membersText, niceTicks, plotPoints, type Point } from './scatter';
import { statusLook, variantName } from './model';
import { StatusIcon } from './Mark';

const M = { l: 56, r: 20, t: 18, b: 46 };
/** A triangle centred on (cx, cy) with its corners at distance r. */
const tri = (cx: number, cy: number, r: number) => `M${cx} ${cy - r} L${cx + r * 0.87} ${cy + r * 0.5} L${cx - r * 0.87} ${cy + r * 0.5} Z`;

export function Explorer({ view, current, onOpen, onClose }: { view: RunView; current: string | null; onOpen: (vid: string) => void; onClose: () => void }) {
  const box = useRef<HTMLDivElement | null>(null);
  const [w, setW] = useState(640);
  const [tip, setTip] = useState<{ p: Point; x: number; y: number } | null>(null);
  const root = useRef<HTMLElement | null>(null);
  // On a phone the chart opens above the list that holds its button, so bring it into view.
  useEffect(() => {
    const r = root.current?.getBoundingClientRect();
    if (r && (r.top < 0 || r.top > window.innerHeight * 0.6)) root.current?.scrollIntoView({ block: 'start' });
  }, []);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => setW(Math.max(280, Math.round(el.getBoundingClientRect().width))));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const h = Math.round(Math.min(420, Math.max(240, w * 0.56)));
  const { points, unplotted } = plotPoints(view.rows);
  const anyRec = Object.values(view.variants)[0]?.record;
  const massLimit = anyRec?.metrics?.mass_limit_kg ?? null;
  const masses = points.map((p) => p.mass_kg).concat(massLimit != null ? [massLimit] : []);
  const fills = points.map((p) => p.fill_pct);
  const xt = niceTicks(Math.min(...masses, Infinity) * 0.98, Math.max(...masses, -Infinity) * 1.02, w < 480 ? 3 : 5);
  const yt = niceTicks(0, Math.max(10, ...fills), 4);
  const [x0, x1] = [xt[0] ?? 0, xt[xt.length - 1] ?? 1];
  const [y0, y1] = [yt[0] ?? 0, yt[yt.length - 1] ?? 1];
  const X = (v: number) => M.l + ((v - x0) / (x1 - x0 || 1)) * (w - M.l - M.r);
  const Y = (v: number) => h - M.b - ((v - y0) / (y1 - y0 || 1)) * (h - M.t - M.b);
  const nCert = view.rows.filter((r) => r.certified).length;

  const show = (p: Point) => setTip({ p, x: X(p.mass_kg), y: Y(p.fill_pct) });
  return (
    <section className="explorer" aria-labelledby="explorer-h" ref={root}>
      <div className="explorer-head">
        <div>
          <h2 id="explorer-h">Variants by mass and fill</h2>
          <p className="muted small">{points.length ? `${view.rows.length} variants, ${nCert} certified. Variants on the same spot share one mark with their count. Select a mark to open that layout.` : 'No variant has a measured mass and fill yet.'}</p>
        </div>
        <button className="btn" onClick={onClose}>Back to the layout</button>
      </div>
      <ul className="explorer-legend" aria-label="Legend">
        <li><svg width="14" height="14" aria-hidden="true"><circle cx="7" cy="7" r="5" className="pt-cert" /></svg><StatusIcon icon="seal" size={12} />Certified</li>
        <li><svg width="14" height="14" aria-hidden="true"><path d="M7 2 L12.5 12 L1.5 12 Z" className="pt-not" /></svg><StatusIcon icon="triangle" size={12} />Not certified</li>
        {points.some((p) => p.certified === 'mixed') && <li><svg width="22" height="18" aria-hidden="true"><path d={tri(11, 10, 8.5)} className="pt-not" /><circle cx="11" cy="10" r="4" className="pt-cert" /></svg>Both on one spot</li>}
        {massLimit != null && <li><svg width="14" height="14" aria-hidden="true"><path d="M7 0 V14" className="limit-line" /></svg>Mass limit, {massLimit} kg</li>}
      </ul>
      <div className="scatter-box" ref={box}>
        <svg className="scatter" width={w} height={h} role="group" aria-label={`Scatter of ${points.length} marks, mass in kilograms across, fill in percent up`}
          onMouseLeave={() => setTip(null)}>
          {yt.map((t) => (<g key={`y${t}`}><line x1={M.l} x2={w - M.r} y1={Y(t)} y2={Y(t)} className="grid" /><text x={M.l - 8} y={Y(t)} className="tick" textAnchor="end" dominantBaseline="middle">{t} %</text></g>))}
          {xt.map((t) => (<text key={`x${t}`} x={X(t)} y={h - M.b + 18} className="tick" textAnchor="middle">{t}</text>))}
          <line x1={M.l} x2={w - M.r} y1={h - M.b} y2={h - M.b} className="axis" />
          <text x={(M.l + w - M.r) / 2} y={h - 6} className="axis-label" textAnchor="middle">{w < 520 ? 'Total mass, kg' : 'Total mass, kg (packed parts, external hardware and frame)'}</text>
          <text transform={`translate(14 ${(M.t + h - M.b) / 2}) rotate(-90)`} className="axis-label" textAnchor="middle">Fill, % of the usable envelope</text>
          {massLimit != null && <line x1={X(massLimit)} x2={X(massLimit)} y1={M.t} y2={h - M.b} className="limit-line" />}
          {points.map((p) => {
            const cx = X(p.mass_kg); const cy = Y(p.fill_pct);
            const on = p.ids.includes(current ?? '');
            const label = `${p.rows.map((r) => `${variantName(r, view.rows)}, ${statusLook(r.verdict, r.checks_passed, r.checks_total).full}`).join('; ')}. ${p.mass_kg.toFixed(3)} kg, ${p.fill_pct.toFixed(1)} % fill. Opens ${variantName(p.rows[0], view.rows)}.`;
            return (
              <g key={p.ids.join('|')} className={`pt${on ? ' pt-on' : ''}`} role="button" tabIndex={0} aria-label={label} aria-pressed={on}
                onMouseEnter={() => show(p)} onFocus={() => show(p)} onBlur={() => setTip(null)}
                onClick={() => onOpen(p.ids[0])} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onOpen(p.ids[0]); } }}>
                <circle cx={cx} cy={cy} r={14} className="hit" />
                {on && <circle cx={cx} cy={cy} r={10} className="pt-ring" />}
                {p.certified !== 'all' && <path d={tri(cx, cy, p.certified === 'mixed' ? 11 : 6.5)} className="pt-not" />}
                {p.certified !== 'none' && <circle cx={cx} cy={cy} r={5.5} className="pt-cert" />}
                {p.ids.length > 1 && <text x={cx + 10} y={cy - 8} className="pt-n">×{p.ids.length}</text>}
              </g>
            );
          })}
        </svg>
        {tip && <Tip view={view} p={tip.p} x={tip.x} y={tip.y} w={w} h={h} />}
      </div>
      {unplotted.length > 0 && <p className="muted small">{unplotted.length === 1 ? '1 variant has' : `${unplotted.length} variants have`} no layout to plot ({unplotted.map((r) => `${variantName(r, view.rows)}, ${r.status.replace('_', ' ')}`).join('; ')}).</p>}
    </section>
  );
}

function Tip({ view, p, x, y, w, h }: { view: RunView; p: Point; x: number; y: number; w: number; h: number }) {
  const r = p.rows[0];
  const rec = view.variants[r.variant_id]?.record;
  const com = comMarginText(r.com_offset_mm, comLimit(rec));
  const left = x > w * 0.6;
  return (
    <div className="scatter-tip" role="status" style={w < 480 ? { left: 0, right: 0, top: 0, maxWidth: 'none' }
      : { left: left ? undefined : x + 16, right: left ? w - x + 16 : undefined, ...(y > h * 0.5 ? { bottom: h - y - 12 } : { top: Math.max(4, y - 12) }) }}>
      <p className="tip-v num"><strong>{p.fill_pct.toFixed(1)} %</strong> fill, <strong>{p.mass_kg.toFixed(3)} kg</strong></p>
      {p.rows.length > 1 && <p>{p.rows.length} variants here, {membersText(p)}.</p>}
      {p.rows.map((x) => (
        <p key={x.variant_id} className="tip-name"><span className={`tip-key ${x.certified ? 'pt-cert' : 'pt-not'}`} />{variantName(x, view.rows)}, {statusLook(x.verdict, x.checks_passed, x.checks_total).full.replace(/^./, (c) => c.toLowerCase())}</p>
      ))}
      {com && <p>{com}{p.rows.length > 1 ? `, for ${variantName(r, view.rows)}` : ''}.</p>}
      {r.min_clearance_mm != null && <p className="num">Smallest gap {r.min_clearance_exact ? '' : 'at least '}{r.min_clearance_mm < 0 ? 'none, parts overlap' : `${r.min_clearance_mm.toFixed(1)} mm`}.</p>}
    </div>
  );
}
