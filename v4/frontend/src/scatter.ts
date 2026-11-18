// Pure rules for the variants explorer: which variants can be plotted, coincident points grouped (never jittered,
// so a position is always the measured value), nice axis ticks and the centre-of-mass margin.
import type { CompareRow, VariantRecord } from './types';

export interface Point {
  /** Variant ids at this exact (mass, fill), in the server's ranking order; the first opens on click. */
  ids: string[];
  mass_kg: number; fill_pct: number;
  /** all: every variant here is certified; none: none is; mixed: some are (a proposed layout can share a spot with a
   * certified one when its poses differ only where the certifier objects). The mark shows which. */
  certified: 'all' | 'none' | 'mixed';
  rows: CompareRow[];
}

/** Variants with a measured fill and mass, grouped where several sit on the same spot (V4 seeds often find the same
 * layout), so marks never hide each other and no position is moved off its measured value. */
export function plotPoints(rows: CompareRow[]): { points: Point[]; unplotted: CompareRow[] } {
  const points: Point[] = [];
  const unplotted: CompareRow[] = [];
  for (const r of rows) {
    if (r.fill_pct == null || r.mass_kg == null) { unplotted.push(r); continue; }
    const at = points.find((p) => Math.abs(p.mass_kg - r.mass_kg!) < 5e-4 && Math.abs(p.fill_pct - r.fill_pct!) < 0.05);
    if (at) { at.ids.push(r.variant_id); at.rows.push(r); } else points.push({ ids: [r.variant_id], mass_kg: r.mass_kg, fill_pct: r.fill_pct, certified: 'none', rows: [r] });
  }
  for (const p of points) {
    const n = p.rows.filter((r) => r.certified).length;
    p.certified = n === p.rows.length ? 'all' : n === 0 ? 'none' : 'mixed';
  }
  return { points, unplotted };
}

/** "3 certified and 2 not certified" for a mark's members. */
export function membersText(p: Point): string {
  const n = p.rows.filter((r) => r.certified).length;
  const m = p.rows.length - n;
  return [n ? `${n} certified` : '', m ? `${m} not certified` : ''].filter(Boolean).join(' and ');
}

/** Round tick values covering [lo, hi], about n of them (1, 2 or 5 times a power of ten apart). */
export function niceTicks(lo: number, hi: number, n = 5): number[] {
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return [];
  if (hi - lo < 1e-9) { const pad = Math.abs(lo) * 0.1 || 1; lo -= pad; hi += pad; }
  const raw = (hi - lo) / Math.max(1, n);
  const p = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * p).find((s) => s >= raw) ?? 10 * p;
  const start = Math.floor(lo / step) * step;
  const out: number[] = [];
  for (let v = start; v <= hi + step * 1e-6; v += step) out.push(+v.toFixed(10));
  if (out[out.length - 1] < hi - 1e-9) out.push(+(out[out.length - 1] + step).toFixed(10));
  return out;
}

/** The brief's centre-of-mass limit, from the variant's own check (null when the brief sets none). */
export function comLimit(v: VariantRecord | undefined): number | null {
  const c = v?.checks.find((x) => x.check === 'com_offset_max_mm');
  return typeof c?.limit === 'number' ? c.limit : null;
}

/** "24.9 mm inside the 40 mm limit" or "3.1 mm over the 40 mm limit"; null when there is no offset or no limit. */
export function comMarginText(offset: number | null | undefined, limit: number | null): string | null {
  if (offset == null) return null;
  if (limit == null) return `Centre of mass ${offset.toFixed(1)} mm from the centre, and the brief sets no limit`;
  const m = limit - offset;
  return m >= 0 ? `Centre of mass margin ${m.toFixed(1)} mm, offset ${offset.toFixed(1)} of ${+limit.toFixed(1)} mm`
    : `Centre of mass ${(-m).toFixed(1)} mm over the limit, offset ${offset.toFixed(1)} of ${+limit.toFixed(1)} mm`;
}
