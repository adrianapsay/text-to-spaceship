// The packer explorer's rules (pure, tested without a browser). Each layout's recorded search (steps.json,
// t2s-steps/1) becomes a list of frames in the live view's own line shape (t2s-live-steps/1), so the stage draws a
// replay exactly as it drew the search live. The benchmark chart's rows come from list_packers, source by source.
import type { RunView } from './data';
import type { LiveLine } from './activity';
import type { CompareRow, GetStepsOut, ListPackersOut, PackerInfo, V3Numbers, V4Numbers, Vec3 } from './types';

export const PACKER_ORDER = ['V1', 'V2', 'V3', 'V4', 'V5', 'V6', 'V9', 'V5m', 'V7', 'CPSAT'];

/** The run's packed layouts in packer order, then seed: the explorer swipes through them in this order. */
export function explorerRows(view: RunView): CompareRow[] {
  const rank = (p: string) => { const i = PACKER_ORDER.indexOf(p); return i < 0 ? 99 : i; };
  return view.rows.filter((r) => r.packer !== 'proposed').slice().sort((a, b) => rank(a.packer) - rank(b.packer) || (a.seed ?? 0) - (b.seed ?? 0) || a.variant_id.localeCompare(b.variant_id));
}

const same = (a: Vec3, b: Vec3) => a.every((x, i) => Math.abs(x - b[i]) < 1e-6);

/** steps.json's improvements as live lines: the placed parts' boxes, the parts left out, the parts whose box changed
 * since the previous improvement, and the recorded note. */
export function linesFromSteps(s: GetStepsOut, totalPacked: number): LiveLine[] {
  const budget = s.budget_evals ?? s.search.evals_total;
  let prev: Record<string, { min: Vec3; max: Vec3 }> = {};
  return s.search.improvements.map((imp) => {
    const placements = imp.placed.map((id) => imp.poses[id]).filter(Boolean);
    const now: Record<string, { min: Vec3; max: Vec3 }> = {};
    for (const p of placements) now[p.part_id] = { min: p.world_min_mm, max: p.world_max_mm };
    const moved = placements.filter((p) => { const o = prev[p.part_id]; return !o || !same(o.min, p.world_min_mm) || !same(o.max, p.world_max_mm); }).map((p) => p.part_id);
    prev = now;
    const all = Object.keys(imp.poses);
    return {
      k: imp.index, evals: imp.evals, evals_budget: budget, placed: placements.length, total: Math.max(totalPacked, all.length),
      placements, unplaced: all.filter((id) => !imp.placed.includes(id)), moved, note: imp.note,
    };
  });
}

/** One row of the "elsewhere" chart for the V3 benchmark: the mean rank (dot) and the middle half of the block ranks
 * (bar), for every packer V3 benchmarked. */
export interface V3Row { id: string; name: string; algorithm: string; runs: boolean; inRun: boolean; n: V3Numbers; sentence: string }
export function v3Rows(p: ListPackersOut, inRun: Set<string>): V3Row[] {
  const out: V3Row[] = [];
  for (const k of p.packers) {
    const e = k.evidence.find((x) => x.source === 'v3-benchmark');
    const n = e?.numbers as V3Numbers | undefined;
    if (!e || !n || n.mean_rank == null) continue;
    out.push({ id: k.id, name: k.name, algorithm: k.algorithm, runs: k.runs_in_v4, inRun: inRun.has(k.id), n, sentence: e.sentence });
  }
  return out.sort((a, b) => a.n.mean_rank - b.n.mean_rank);
}

export interface V4Row { id: string; name: string; algorithm: string; inRun: boolean; n: V4Numbers; sentence: string }
export function v4Rows(p: ListPackersOut, inRun: Set<string>): V4Row[] {
  return p.packers.flatMap((k) => {
    const e = k.evidence.find((x) => x.source === 'v4-briefs');
    const n = e?.numbers as V4Numbers | undefined;
    return e && n && n.variants ? [{ id: k.id, name: k.name, algorithm: k.algorithm, inRun: inRun.has(k.id), n, sentence: e.sentence }] : [];
  });
}

/** The family relatives in Dadmehr's benchmark (context, never evidence), one sentence per relative, naming the packers
 * it is related to: "A genetic algorithm, the nearest relative of the Breeder and the Search, had mean rank 4.22 ...". */
export function nestingRows(p: ListPackersOut): { algo: string; ids: string[]; sentence: string }[] {
  const by = new Map<string, { names: string[]; ids: string[]; n: Record<string, unknown> }>();
  for (const k of p.packers) {
    for (const e of k.evidence.filter((x) => x.source === 'nesting-benchmark')) {
      const algo = String(e.numbers.relative ?? '');
      const g = by.get(algo) ?? { names: [], ids: [], n: e.numbers };
      g.names.push(`the ${k.name}`); g.ids.push(k.id); by.set(algo, g);
    }
  }
  return [...by.entries()].map(([algo, g]) => {
    const o = (g.n.overall ?? {}) as { mean_rank?: number; groups?: number };
    const what = algo.replace(/_/g, ' ');
    const names = g.names.length > 1 ? `${g.names.slice(0, -1).join(', ')} and ${g.names[g.names.length - 1]}` : g.names[0];
    return { algo, ids: g.ids, sentence: `${/algorithm$/.test(what) ? `${/^[aeiou]/i.test(what) ? 'An' : 'A'} ${what}` : what.charAt(0).toUpperCase() + what.slice(1)}, the nearest relative of ${names}, had mean rank ${o.mean_rank ?? '?'} over ${o.groups ?? '?'} groups, led ${Number(g.n.led ?? 0)} and was within the leader’s 99 % interval in ${Number(g.n.tied_with_leader ?? 0)} more.` };
  });
}

/** The packers the relay's pairwise tests could not tell apart from it, said plainly for the chart's caption. Only
 * the relay (V5) was tested pair by pair against the others. */
export function tieSentence(rows: V3Row[]): string {
  const top = rows.slice(0, 3);
  const relay = rows.find((r) => r.id === 'V5');
  const incon = top.filter((r) => r.id !== 'V5' && r.n.vs_hybrid);
  if (!relay || !incon.length) return 'Which packers differ pair by pair was not tested.';
  const parts = incon.map((r) => `the ${r.name} packer in ${r.n.vs_hybrid!.inconclusive ?? 0} of ${Object.values(r.n.vs_hybrid!).reduce((s, x) => s + x, 0)} blocks`);
  return `The top three are not shown apart. Tested pair by pair against the ${relay.name} packer, the result was inconclusive for ${parts.join(' and ')}.`;
}

export const packerInfo = (p: ListPackersOut | null, id: string): PackerInfo | undefined => p?.packers.find((x) => x.id === id);

/** How a variant did here, as boxed values. */
export function hereValues(view: RunView, vid: string, steps: GetStepsOut | null): { key: string; value: string; unit?: string }[] {
  const r = view.variants[vid]?.record;
  if (!r) return [];
  const out: { key: string; value: string; unit?: string }[] = [];
  if (r.checks_total) out.push({ key: 'Checks', value: `${r.checks_passed}/${r.checks_total}` });
  if (r.metrics?.fill_pct != null) out.push({ key: 'Fill', value: r.metrics.fill_pct.toFixed(1), unit: '%' });
  if (r.evals_used != null) out.push({ key: 'Evaluations', value: r.evals_used.toLocaleString('en-US') });
  if (r.pack_s != null) out.push({ key: 'Packing', value: r.pack_s < 10 ? r.pack_s.toFixed(1) : String(Math.round(r.pack_s)), unit: 's' });
  if (steps?.available) out.push({ key: 'Improvements', value: String(steps.search.recorded) });
  return out;
}
