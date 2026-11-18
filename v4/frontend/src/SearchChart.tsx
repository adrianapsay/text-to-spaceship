// Step 5's small chart: the search's score over evaluations as a step line, one dot per recorded improvement, the one
// on screen ringed (gripper build-log timeline style). Layouts that still break a rule (cv > 0) sit in a band at the
// top, hollow, because their weighted score is not what decides them. The evaluation axis is a square-root scale with
// labelled ticks: every packer finds most of its better layouts early, and a linear axis piles them on the left edge.
import type { StepView } from './story';

const W = 360; const H = 132; const L = 54; const R = 10; const T = 34; const B = 24;

/** A score, with enough digits to tell the two ends apart (hover text only: the axis is relative). */
const fmtG = (g: number) => g.toPrecision(5).replace(/0+$/, '').replace(/\.$/, '');

export function SearchChart({ chart }: { chart: NonNullable<StepView['chart']> }) {
  const pts = chart.points;
  const maxE = Math.max(chart.evalsTotal, ...pts.map((p) => p.evals), 1);
  const gs = pts.filter((p) => p.cv === 0 && p.g != null).map((p) => p.g as number);
  const g0 = gs.length ? Math.min(...gs) : 0; const g1 = gs.length ? Math.max(...gs) : 1;
  const span = g1 - g0 || Math.abs(g1) || 1;
  const x = (e: number) => L + Math.sqrt(Math.max(0, e) / maxE) * (W - L - R);
  const band = T - 12;
  const y = (p: { cv: number; g: number | null }) => (p.cv > 0 || p.g == null ? band : T + 4 + ((g1 - p.g) / span) * (H - T - B - 8));
  let d = '';
  pts.forEach((p, i) => {
    const px = x(p.evals); const py = y(p);
    d += i === 0 ? `M${px.toFixed(1)} ${py.toFixed(1)}` : `H${px.toFixed(1)}V${py.toFixed(1)}`;
  });
  d += `H${x(maxE).toFixed(1)}`;
  const cur = pts[chart.current];
  const fmt = (n: number) => Math.round(n).toLocaleString('en-US');
  const ticks = [0, ...[10, 100, 500, 5000].filter((t) => t < maxE * 0.4), maxE];
  const anyBroken = pts.some((p) => p.cv > 0 || p.g == null);
  return (
    <figure className="chart" aria-label={`Score over evaluations, ${pts.length} recorded improvements shown; improvement ${cur?.index} is on screen.`}>
      <figcaption className="chart-cap"><span className="sq" aria-hidden="true" />Relative score, lower is better</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-hidden="true">
        {anyBroken && <>
          <circle cx={L + 4} cy={8} r={2.6} className="cdot cdot-open" />
          <text x={L + 11} y={11} className="ax-t">breaks a rule</text>
          <circle cx={L + 104} cy={8} r={2.6} className="cdot" />
          <text x={L + 111} y={11} className="ax-t">breaks none</text>
          <line x1={L} x2={W - R} y1={band + 7} y2={band + 7} className="ax ax-dash" />
        </>}
        <line x1={L} x2={W - R} y1={H - B} y2={H - B} className="ax" />
        <line x1={L} x2={L} y1={band - 4} y2={H - B} className="ax" />
        {gs.length > 0 && <>
          <line x1={L - 3} x2={L} y1={T + 4} y2={T + 4} className="ax" />
          {/* The axis is stretched to the recorded scores, so it is labelled relative, never with figures that make a
              difference in the fifth digit look like a big drop. The figures are on hover and in the Numbers tab. */}
          <text x={L - 6} y={T + 7} className="ax-t" textAnchor="end"><title>{`Score ${fmtG(g1)}`}</title>higher</text>
          {g1 !== g0 && <>
            <line x1={L - 3} x2={L} y1={H - B - 4} y2={H - B - 4} className="ax" />
            <text x={L - 6} y={H - B - 1} className="ax-t" textAnchor="end"><title>{`Score ${fmtG(g0)}`}</title>lower</text>
          </>}
        </>}
        {ticks.map((t, i) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={H - B} y2={H - B + 3} className="ax" />
            <text x={x(t)} y={H - 8} className="ax-t" textAnchor={i === 0 ? 'start' : i === ticks.length - 1 ? 'end' : 'middle'}>{i === ticks.length - 1 ? `${fmt(t)} evaluations` : fmt(t)}</text>
          </g>
        ))}
        <path d={d} className="chart-line" />
        {pts.map((p, i) => (
          <circle key={p.index} cx={x(p.evals)} cy={y(p)} r={i === chart.current ? 3.4 : 2.4}
            className={p.cv > 0 || p.g == null ? 'cdot cdot-open' : 'cdot'} />
        ))}
        {cur && <circle cx={x(cur.evals)} cy={y(cur)} r={7} className="cdot-ring" />}
      </svg>
    </figure>
  );
}
