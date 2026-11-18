// Small isometric drawings in SVG (no WebGL): the step-strip thumbnails and the variants grid. The same view as the
// 3D stage (looking along (1, -1, 1), Z up), boxes drawn with their three visible faces, painted far to near.
import type { Vec3 } from './types';

export interface IsoBox { min: Vec3; max: Vec3; color: string; dashed?: boolean; faint?: boolean }

const S2 = Math.SQRT2; const S6 = Math.sqrt(6);
/** Screen x to the right and y downwards, in mm, for a world point. */
export const isoXY = (p: readonly number[]): [number, number] => [(p[0] + p[1]) / S2, -(-p[0] + p[1] + 2 * p[2]) / S6];
const depth = (b: { min: Vec3; max: Vec3 }) => ((b.min[0] + b.max[0]) - (b.min[1] + b.max[1]) + (b.min[2] + b.max[2])) / 2;

/** Mixes a hex colour toward white (t > 0) or black (t < 0). */
export function shade(hex: string, t: number): string {
  const n = parseInt(hex.slice(1), 16);
  const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((x) => Math.round(t >= 0 ? x + (255 - x) * t : x * (1 + t)));
  return `#${c.map((x) => x.toString(16).padStart(2, '0')).join('')}`;
}
/** Mixes a toward b by t. */
export function mix(a: string, b: string, t: number): string {
  const p = (h: string) => { const n = parseInt(h.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
  const x = p(a); const y = p(b);
  return `#${x.map((v, i) => Math.round(v + (y[i] - v) * t).toString(16).padStart(2, '0')).join('')}`;
}

function faces(b: IsoBox) {
  const [x0, y0, z0] = b.min; const [x1, y1, z1] = b.max;
  const P = (x: number, y: number, z: number) => isoXY([x, y, z]).map((v) => v.toFixed(1)).join(',');
  return {
    top: [P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)].join(' '),
    front: [P(x0, y0, z0), P(x1, y0, z0), P(x1, y0, z1), P(x0, y0, z1)].join(' '), // -y face
    side: [P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)].join(' '), // +x face
  };
}

/** The twelve edges of the envelope as one path, hidden back edges left out. */
function envelopePath(h: Vec3) {
  const [x, y, z] = h;
  const P = (a: number, b: number, c: number) => isoXY([a, b, c]).map((v) => v.toFixed(1)).join(' ');
  const seg = (a: number[], b: number[]) => `M${P(a[0], a[1], a[2])}L${P(b[0], b[1], b[2])}`;
  const c = (sx: number, sy: number, sz: number) => [sx * x, sy * y, sz * z];
  return [
    seg(c(-1, -1, -1), c(1, -1, -1)), seg(c(1, -1, -1), c(1, 1, -1)),
    seg(c(-1, -1, 1), c(1, -1, 1)), seg(c(1, -1, 1), c(1, 1, 1)), seg(c(1, 1, 1), c(-1, 1, 1)), seg(c(-1, 1, 1), c(-1, -1, 1)),
    seg(c(-1, -1, -1), c(-1, -1, 1)), seg(c(1, -1, -1), c(1, -1, 1)), seg(c(1, 1, -1), c(1, 1, 1)),
  ].join('');
}
function hiddenPath(h: Vec3) {
  const [x, y, z] = h;
  const P = (a: number, b: number, c: number) => isoXY([a, b, c]).map((v) => v.toFixed(1)).join(' ');
  return `M${P(-x, y, -z)}L${P(x, y, -z)}M${P(-x, y, -z)}L${P(-x, -y, -z)}M${P(-x, y, -z)}L${P(-x, y, z)}`;
}

export interface IsoSvgProps {
  boxes: IsoBox[];
  /** Half-widths of the envelope, drawn as edges; omit for none. */
  envelope?: Vec3;
  /** Extra boxes drawn as outlines only (the centre-of-mass box, the room). */
  outlines?: { min: Vec3; max: Vec3; color: string; dash?: string }[];
  ink: string;
  className?: string;
  /** Extra world points to include in the fit. */
  extent?: Vec3[];
  pad?: number;
  title?: string;
  /** Plain world-space line segments (dimension lines in a thumbnail). */
  lines?: { a: Vec3; b: Vec3; color: string }[];
  /** Small filled dots at world points (the centre of mass in a thumbnail). */
  dots?: { p: Vec3; color: string }[];
}

export function IsoSvg({ boxes, envelope, outlines = [], ink, className, extent = [], pad = 6, title, lines = [], dots = [] }: IsoSvgProps) {
  const pts: number[][] = [...extent, ...lines.flatMap((l) => [l.a, l.b])];
  if (envelope) for (const sx of [-1, 1]) for (const sy of [-1, 1]) for (const sz of [-1, 1]) pts.push([sx * envelope[0], sy * envelope[1], sz * envelope[2]]);
  for (const b of [...boxes, ...outlines]) for (const x of [b.min[0], b.max[0]]) for (const y of [b.min[1], b.max[1]]) for (const z of [b.min[2], b.max[2]]) pts.push([x, y, z]);
  if (!pts.length) pts.push([0, 0, 0]);
  const xy = pts.map(isoXY);
  const xs = xy.map((p) => p[0]); const ys = xy.map((p) => p[1]);
  const minX = Math.min(...xs) - pad; const minY = Math.min(...ys) - pad;
  const w = Math.max(...xs) - minX + pad; const h = Math.max(...ys) - minY + pad;
  const sorted = [...boxes].sort((a, b) => depth(a) - depth(b));
  const sw = Math.max(w, h) / 120;
  return (
    <svg className={className} viewBox={`${minX.toFixed(1)} ${minY.toFixed(1)} ${w.toFixed(1)} ${h.toFixed(1)}`} role={title ? 'img' : undefined} aria-label={title} aria-hidden={title ? undefined : true} preserveAspectRatio="xMidYMid meet">
      {envelope && <path d={hiddenPath(envelope)} fill="none" stroke={ink} strokeOpacity={0.28} strokeWidth={sw} strokeDasharray={`${sw * 3} ${sw * 3}`} />}
      {outlines.map((o, i) => {
        const f = faces({ ...o, color: o.color });
        return <g key={`o${i}`} fill={o.color} fillOpacity={0.08} stroke={o.color} strokeWidth={sw} strokeDasharray={o.dash}><polygon points={f.top} /><polygon points={f.front} /><polygon points={f.side} /></g>;
      })}
      {sorted.map((b, i) => {
        const f = faces(b);
        const edge = mix(b.color, ink, 0.45);
        return (
          <g key={i} stroke={edge} strokeWidth={sw} strokeLinejoin="round" strokeDasharray={b.dashed ? `${sw * 3} ${sw * 2}` : undefined} opacity={b.faint ? 0.4 : 1}>
            <polygon points={f.front} fill={shade(b.color, -0.1)} />
            <polygon points={f.side} fill={shade(b.color, -0.26)} />
            <polygon points={f.top} fill={shade(b.color, 0.16)} />
          </g>
        );
      })}
      {envelope && <path d={envelopePath(envelope)} fill="none" stroke={ink} strokeOpacity={0.6} strokeWidth={sw * 1.1} strokeLinecap="round" />}
      {lines.map((l, i) => { const a = isoXY(l.a); const b = isoXY(l.b); return <line key={`l${i}`} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={l.color} strokeWidth={sw * 1.2} />; })}
      {dots.map((d, i) => { const a = isoXY(d.p); return <circle key={`d${i}`} cx={a[0]} cy={a[1]} r={sw * 3.2} fill={d.color} />; })}
    </svg>
  );
}
