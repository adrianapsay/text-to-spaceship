// The Benchmarks tab's arithmetic: each run's progress over search effort, the median and quartiles across seeds,
// and the standings per measurement. Pure functions, so the charts and the tests read the same numbers.
import type { BenchResult, BenchRunRow } from './types';

export type MetricId = 'score' | 'length' | 'balance' | 'inertia' | 'tilt' | 'heat' | 'first' | 'time' | 'valid';

export interface Metric {
  id: MetricId;
  label: string;
  axis: string;
  unit: string;
  better: 'lower' | 'higher';
  /** curve: drawn over search effort; final: one value per run; share: the share of runs */
  kind: 'curve' | 'final' | 'share';
  explain: string;
  digits: number;
  /** significant figures instead of fixed decimals (small values such as inertia) */
  sig?: number;
}

export const METRICS: Metric[] = [
  {
    id: 'score',
    label: 'Overall score',
    axis: 'Overall score',
    unit: '',
    better: 'lower',
    kind: 'curve',
    digits: 3,
    explain: 'What the algorithms try to lower. It combines length, balance and inertia with the balanced weights, each scaled against random layouts of these parts.',
  },
  {
    id: 'length',
    label: 'Length used',
    axis: 'Length of the best layout',
    unit: 'mm',
    better: 'lower',
    kind: 'curve',
    digits: 1,
    explain: 'How much of the CubeSat’s length the best layout fills. The best layout is the one with the lowest overall score, so its length can rise when its balance improves.',
  },
  {
    id: 'balance',
    label: 'Balance error',
    axis: 'Centre-of-mass offset',
    unit: 'mm',
    better: 'lower',
    kind: 'final',
    digits: 1,
    explain: 'How far the centre of mass of each run’s best layout sits from the centre of the CubeSat.',
  },
  {
    id: 'inertia',
    label: 'Inertia',
    axis: 'Largest moment of inertia',
    unit: 'kg·m²',
    better: 'lower',
    kind: 'final',
    digits: 4,
    sig: 3,
    explain: 'The largest principal moment of inertia about the centre of mass. Lower means the reaction wheels can turn the satellite more easily.',
  },
  {
    id: 'tilt',
    label: 'Inertia symmetry',
    axis: 'Products of inertia',
    unit: 'kg·m²',
    better: 'lower',
    kind: 'final',
    digits: 5,
    sig: 3,
    explain: 'How far the mass sits off the CubeSat’s own axes. Zero means the principal axes line up with the structure, so the satellite spins cleanly about them.',
  },
  {
    id: 'heat',
    label: 'Heat path',
    axis: 'Distance from part centres to the side panels',
    unit: 'mm',
    better: 'lower',
    kind: 'final',
    digits: 1,
    explain: 'A thermal proxy from the geometry, not a temperature. Heat leaves through the side panels, so parts that sit closer to them have a shorter path to conduct it out. This is the average over the parts, each counted the same, because packed parts carry no power data.',
  },
  {
    id: 'first',
    label: 'Time to a valid layout',
    axis: 'Seconds to the first valid layout',
    unit: 's',
    better: 'lower',
    kind: 'final',
    digits: 2,
    explain: 'How long each run took to find its first layout with no collisions and every rule met.',
  },
  {
    id: 'time',
    label: 'Run time',
    axis: 'Time to spend the whole budget',
    unit: 's',
    better: 'lower',
    kind: 'final',
    digits: 1,
    explain: 'Wall-clock time of each run on this computer. Every algorithm gets the same number of layouts, so this shows how costly each layout is.',
  },
  {
    id: 'valid',
    label: 'Runs valid',
    axis: 'Runs ending with a valid layout',
    unit: '%',
    better: 'higher',
    kind: 'share',
    digits: 0,
    explain: 'The share of runs whose best layout passed the re-check on the parts’ true shapes.',
  },
];

export const metricOf = (id: MetricId) => METRICS.find((m) => m.id === id) ?? METRICS[0];

/** Linear-interpolated percentile of sorted values. */
export function quantile(sorted: number[], q: number): number {
  if (!sorted.length) return NaN;
  const i = (sorted.length - 1) * q;
  const lo = Math.floor(i);
  const hi = Math.ceil(i);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (i - lo);
}

/** One run's best-so-far over effort: [effort, score, length], the score and length of the lowest-scoring valid
 * layout seen up to that effort (null before the first). Entries of two decoders at one mark are merged. */
export function runProgress(run: BenchRunRow): [number, number | null, number | null][] {
  const t = [...run.trace].sort((a, b) => a[0] - b[0]);
  const out: [number, number | null, number | null][] = [];
  let g: number | null = null;
  let L: number | null = null;
  for (let i = 0; i < t.length; i++) {
    const [e, l, s] = t[i];
    if (s != null && (g == null || s < g)) {
      g = s;
      L = l;
    }
    if (i === t.length - 1 || t[i + 1][0] !== e) out.push([e, g, L]);
  }
  return out;
}

export interface Band {
  effort: number;
  median: number;
  q1: number;
  q3: number;
  n: number;
}

/** Median and quartiles across seeds at every effort mark, for the score or the length. */
export function curveBands(runs: BenchRunRow[], metric: 'score' | 'length'): Band[] {
  const k = metric === 'score' ? 1 : 2;
  const series = runs.map(runProgress);
  const marks = [...new Set(series.flatMap((s) => s.map((p) => p[0])))].sort((a, b) => a - b);
  const out: Band[] = [];
  const idx = series.map(() => -1);
  for (const m of marks) {
    const vals: number[] = [];
    series.forEach((s, j) => {
      while (idx[j] + 1 < s.length && s[idx[j] + 1][0] <= m) idx[j]++;
      const v = idx[j] >= 0 ? s[idx[j]][k] : null;
      if (v != null) vals.push(v);
    });
    if (!vals.length) continue;
    vals.sort((a, b) => a - b);
    out.push({ effort: m, median: quantile(vals, 0.5), q1: quantile(vals, 0.25), q3: quantile(vals, 0.75), n: vals.length });
  }
  return out;
}

/** One run's final value of a measurement (null when it has none, e.g. no valid layout). */
export function finalValue(run: BenchRunRow, metric: MetricId): number | null {
  switch (metric) {
    case 'score': {
      const p = runProgress(run);
      return p.length ? p[p.length - 1][1] : null;
    }
    case 'length':
      return run.L;
    case 'balance':
      return run.D;
    case 'inertia':
      return run.I_max ?? null;
    case 'tilt':
      return run.I_products ?? null;
    case 'heat':
      return run.heat_mean_mm ?? null;
    case 'first':
      return run.first_valid_s;
    case 'time':
      return run.seconds;
    case 'valid':
      return run.valid ? 100 : 0;
  }
}

export interface Standing {
  algorithm: string;
  runs: number;
  /** the values that exist (one per run with a value) */
  values: { seed: number; value: number }[];
  median: number | null;
  q1: number | null;
  q3: number | null;
  valid: number;
  /** runs whose best layout placed every part within every rule (only these have measurements) */
  feasible: number;
}

/** Every algorithm's result on one measurement, best first; algorithms with no value yet come last. */
export function standings(r: BenchResult, metric: MetricId): Standing[] {
  const m = metricOf(metric);
  const rows = r.config.algorithms.map((a) => {
    const runs = r.runs.filter((x) => x.algorithm === a.id);
    const values = runs.flatMap((x) => {
      const v = finalValue(x, metric);
      return v == null || !Number.isFinite(v) ? [] : [{ seed: x.seed, value: v }];
    });
    const sorted = values.map((v) => v.value).sort((p, q) => p - q);
    const share = m.kind === 'share' && runs.length ? (100 * runs.filter((x) => x.valid).length) / runs.length : null;
    return {
      algorithm: a.id,
      runs: runs.length,
      values,
      median: m.kind === 'share' ? share : sorted.length ? quantile(sorted, 0.5) : null,
      q1: sorted.length ? quantile(sorted, 0.25) : null,
      q3: sorted.length ? quantile(sorted, 0.75) : null,
      valid: runs.filter((x) => x.valid).length,
      feasible: runs.filter((x) => x.feasible).length,
    };
  });
  const sign = m.better === 'lower' ? 1 : -1;
  return rows.sort((a, b) => {
    if (a.median == null) return b.median == null ? 0 : 1;
    if (b.median == null) return -1;
    return sign * (a.median - b.median);
  });
}

/** The number alone, in the measurement's precision. */
export function fmtNumber(v: number, m: Metric): string {
  return m.sig && v !== 0 ? Number(v.toPrecision(m.sig)).toString() : v.toFixed(m.digits);
}

/** The number with its unit, kept on one line. */
export function fmtValue(v: number | null | undefined, m: Metric): string {
  if (v == null || !Number.isFinite(v)) return 'none yet';
  const s = fmtNumber(v, m);
  return m.unit ? `${s}\u00a0${m.unit}` : s;
}

/** One plain sentence on who leads and by how much, with how much the result can be trusted. */
export function verdict(r: BenchResult, metric: MetricId, name: (id: string) => string): string {
  const m = metricOf(metric);
  const s = standings(r, metric).filter((x) => x.median != null);
  if (!s.length) {
    if (r.status === 'RUNNING' && r.runs.length < r.jobs) return 'The first results arrive as each run finishes.';
    if (r.runs.length && !r.runs.some((x) => x.feasible)) {
      const rules = r.config.stage === 2 ? 'every Stage 2 rule' : 'the envelope';
      const clean = r.runs.filter((x) => x.valid).length;
      const broke = clean ? ` ${clean} of ${r.runs.length} packed every part without a collision but broke at least one rule.` : '';
      return `No run found a layout that fits all ${r.config.parts} parts within ${rules}, so there is nothing to rank.${broke}`;
    }
    return 'No run produced a value for this measurement.';
  }
  const [a, b] = s;
  const finished = r.runs.length === r.jobs && r.status === 'DONE';
  let lead = `${name(a.algorithm)} leads with ${fmtValue(a.median, m)}`;
  if (b && b.median != null && a.median != null) {
    if (m.kind === 'share') lead = a.median === b.median ? `${name(a.algorithm)} and ${name(b.algorithm)} tie at ${fmtValue(a.median, m)}` : `${lead}, against ${fmtValue(b.median, m)} for ${name(b.algorithm)}`;
    else if (b.median !== 0) {
      const pct = (100 * Math.abs(b.median - a.median)) / Math.abs(b.median);
      lead = pct < 0.5 ? `${name(a.algorithm)} and ${name(b.algorithm)} are level at about ${fmtValue(a.median, m)}` : `${lead}, ${pct.toFixed(pct < 10 ? 1 : 0)}\u00a0% ${m.better === 'lower' ? 'lower' : 'higher'} than ${name(b.algorithm)}`;
    }
  }
  const trust = !finished
    ? ' Still running, so this can change.'
    : r.config.seeds < 10
      ? ` With ${r.config.seeds} seeds each this is a first look. A thorough run tests the gaps.`
      : '';
  return `${lead}.${trust}`;
}
