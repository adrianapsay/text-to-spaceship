// "How we got here" (pure, so it is tested without a browser): the chain from the brief to the result, one plain line
// per link and the evidence one click away, as the gripper build log tells a project. Brief, parts (why each one and
// who decided), container, packers (why these, from the benchmark), search (the recorded improvements), checks and
// result. Every number names where it comes from; a packer's benchmark rank is never a verdict.
import type { RunView } from './data';
import type { ListPackersOut, PackerInfo, RunPart, VariantRecord } from './types';
import { checkLabel, HONESTY_LINE, kindsSaid, packerKind, PACKER_KIND, sortChecks, variantName } from './model';
import { whyHere, type WhoKind } from './story';
import { sourceChip } from './model';
import { holderName } from './liveScene';
import { PACKER_ORDER } from './packerData';

export type LinkKey = 'brief' | 'parts' | 'container' | 'packers' | 'search' | 'checks' | 'result';
export interface TrailRow { label: string; value: string; who?: WhoKind; status?: 'ok' | 'fail' | 'na' }
export interface TrailLink {
  key: LinkKey;
  /** The kicker, a small caps label. */
  label: string;
  /** The one line shown in the chain. */
  line: string;
  who: { kind: WhoKind; text: string };
  /** One plain sentence first, then rows, then where it comes from. */
  sentence: string;
  rows: TrailRow[];
  sources: { what: string; from: string }[];
  /** The command that shows the same thing. */
  cli: string | null;
  /** A link one click on, when there is a page for it. */
  more?: { href: string; text: string } | null;
  /** A part of this link is inferred, not recorded: say so where it shows. */
  inferred?: string | null;
  /** The numbers behind `inferred`, with their spread and source, one click away. */
  inferredNumbers?: string | null;
}

const joinAnd = (xs: string[]) => (xs.length <= 1 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);
const plural = (n: number, w: string, ws = `${w}s`) => `${n} ${n === 1 ? w : ws}`;
const fmt = (x: number) => `${+x.toFixed(1)}`;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

/** Who decided a part: the brief (you or your agent), a V3 Builder rule, V4's default rule, a proposer (a model), or
 * your own STL. */
export function partWho(p: RunPart): { kind: WhoKind; text: string } {
  if (p.source === 'builder') return { kind: 'rule', text: sourceChip(p)?.tip ?? whyHere(p) };
  if (p.source === 'default') return { kind: 'rule', text: sourceChip(p)?.tip ?? whyHere(p) };
  if (p.source === 'proposed') return { kind: 'model', text: sourceChip(p)?.tip ?? whyHere(p) };
  return { kind: 'you', text: p.source === 'user' ? (sourceChip(p)?.tip ?? 'Your STL part.') : 'The brief names this part.' };
}

export interface TrailInput {
  view: RunView;
  packers: ListPackersOut | null;
  /** Where the packer explorer for this run is. */
  explorerHref: string | null;
  storyHref: string | null;
}

function bestOf(view: RunView): VariantRecord | null {
  const id = view.bestVariantId ?? view.rows[0]?.variant_id ?? null;
  return id ? view.variants[id]?.record ?? null : null;
}

export function trail(inp: TrailInput): TrailLink[] {
  const { view, packers } = inp;
  const anyV = Object.values(view.variants)[0];
  const env = anyV?.envelope ?? null;
  const parts = view.parts;
  const packed = parts.filter((p) => p.role === 'packed');
  const fromBrief = parts.filter((p) => !p.source || p.source === 'brief' || p.source === 'user');
  const byRule = parts.filter((p) => p.source === 'builder' || p.source === 'default');
  const byModel = parts.filter((p) => p.source === 'proposed');
  const runPackers = [...new Set(view.rows.map((r) => r.packer).filter((p) => p !== 'proposed'))].sort((a, b) => PACKER_ORDER.indexOf(a) - PACKER_ORDER.indexOf(b));
  const info = (id: string): PackerInfo | undefined => packers?.packers.find((p) => p.id === id);
  const best = bestOf(view);
  const out: TrailLink[] = [];

  // 1. brief
  const rec = (view.events.find((e) => e.kind === 'brief.validated')?.data ?? {}) as { brief_sha256?: string; brief_id?: string };
  out.push({
    key: 'brief', label: 'Brief', who: { kind: 'you', text: 'Written by you or your agent. V4 only checks that it is valid.' },
    line: view.missionSummary ? `“${view.title}”. ${view.missionSummary}` : `“${view.title}”.`,
    sentence: 'Everything after this follows from the brief. It was checked against the brief format before the run started.',
    rows: [
      { label: 'Brief id', value: rec.brief_id ?? '—' },
      ...(rec.brief_sha256 ? [{ label: 'sha256', value: `${rec.brief_sha256.slice(0, 12)}…` }] : []),
      { label: 'Packed in', value: env ? holderName(env) : '—' },
    ],
    sources: [{ what: 'The brief', from: 'brief.json in the run folder, byte for byte as it arrived' }],
    cli: `v4/t2s4 get-run ${view.runId}`,
  });

  // 2. parts
  const counts = [
    fromBrief.length ? `${fromBrief.length} from the brief` : '',
    byRule.length ? `${byRule.length} added by rules` : '',
    byModel.length ? `${byModel.length} added by a proposer` : '',
  ].filter(Boolean);
  out.push({
    key: 'parts', label: 'Parts', who: byModel.length ? { kind: 'model', text: 'A proposer added some parts; the rest came from the brief and V3’s Builder rules.' }
      : { kind: 'rule', text: 'The brief’s own parts, plus V3’s Builder picks for any required job the brief names no part for. No language model chose parts.' },
    line: `${plural(parts.length, 'part')}, ${joinAnd(counts)}. ${packed.length} go inside, the rest outside or as the frame.`,
    sentence: 'Each part says who put it in the design and why. A rule is deterministic code; you means the brief named it.',
    rows: parts.map((p) => ({ label: p.name, value: `${whyHere(p)}${p.role !== 'packed' ? `, ${p.role === 'external' ? 'outside the frame' : 'the frame'}` : ''}`, who: partWho(p).kind })),
    sources: [{ what: 'Sizes and masses', from: 'V3’s Builder catalog, which takes them from makers’ datasheets (the mass source is on each part)' },
      { what: 'Who chose each part', from: 'the parts.chosen event of the run' }],
    cli: `v4/t2s4 variant ${view.runId} ${best?.variant_id ?? view.rows[0]?.variant_id ?? '<variant>'}`,
  });

  // 3. container
  if (env) {
    const inside = (env.container ? env.container.inner_mm : env.envelope_mm).map(fmt).join(' × ');
    out.push({
      key: 'container', label: env.container ? 'Container' : 'Frame', who: { kind: 'rule', text: env.container ? 'The brief’s own box.' : 'The CubeSat Design Specification.' },
      line: `${holderName(env)}, ${inside} mm inside${env.container ? ', a plain box with no CubeSat rules' : ''}.`,
      sentence: env.container ? 'The parts must sit inside the box with the gaps below. Rails, end plates and the CDS centre-of-mass box do not apply.'
        : 'The parts must fit between the rails and end plates of V3’s CubeSat frame model, with the centre of mass inside the CDS box.',
      rows: [
        { label: 'Inside', value: `${inside} mm` },
        ...(env.com_box_mm ? [{ label: 'Centre-of-mass box (half-widths)', value: `${env.com_box_mm.map(fmt).join(' × ')} mm` }] : []),
        { label: 'Gap between parts', value: `${fmt(env.part_clearance_mm ?? 2.2)} mm or more` },
        { label: 'Gap to the walls', value: `${fmt(env.wall_clearance_mm ?? 1.2)} mm or more` },
      ],
      sources: [{ what: 'The envelope', from: env.source || 'CDS Rev 14.1, through t2s.core.formfactor' }],
      cli: null,
    });
  }

  // 4. packers
  const dflt = packers?.default_reason;
  const hasDefault = runPackers.includes('V1') && runPackers.includes('V4');
  const isDefault = hasDefault && runPackers.length === 2;
  const perPacker = runPackers.map((p) => view.rows.filter((r) => r.packer === p).length);
  const tries = perPacker.every((c) => c === perPacker[0]) ? `${plural(perPacker[0] ?? 0, 'try', 'tries')} each` : `${joinAnd(perPacker.map(String))} tries respectively`;
  out.push({
    key: 'packers', label: 'Packers', who: { kind: 'rule', text: 'Deterministic search code from V3, run with fixed seeds.' },
    line: `${cap(kindsSaid(runPackers))}, ${tries}${isDefault ? ', the default pair' : ''}.`,
    sentence: hasDefault && dflt
      ? `The Builder and the Search run by default${isDefault ? '' : ', and the other packers were added later by your agent or you'}. The explorer has the numbers and their sources.`
      : 'These are the packers your agent or you asked for. How each did in the benchmarks is in the explorer, with its source.',
    rows: runPackers.map((p) => ({ label: packerKind(p), value: PACKER_KIND[p]?.how ?? info(p)?.how ?? 'A packer from V3.' })),
    sources: (packers?.sources ?? []).filter((s) => s.id !== 'nesting-benchmark').map((s) => ({ what: s.label, from: s.file })),
    cli: `v4/t2s4 packers --run ${view.runId}`,
    more: inp.explorerHref ? { href: inp.explorerHref, text: 'Watch each packer search' } : null,
    inferred: hasDefault && dflt && !dflt.written_down ? (dflt.summary || dflt.reason) : null,
    inferredNumbers: hasDefault && dflt && !dflt.written_down ? dflt.numbers ?? null : null,
  });

  // 5. search
  const run = (packers?.packers ?? []).flatMap((p) => p.evidence.filter((e) => e.source === 'this-run').map((e) => ({ id: p.id, n: e.numbers as { improvements?: number; evals_used?: number; pack_s?: number } })));
  const imps = run.reduce((s, r) => s + (r.n.improvements ?? 0), 0);
  const evals = run.reduce((s, r) => s + (r.n.evals_used ?? 0), 0);
  const packS = run.reduce((s, r) => s + (r.n.pack_s ?? 0), 0);
  out.push({
    key: 'search', label: 'Search', who: { kind: 'rule', text: 'Each packer’s own search, recorded while it ran.' },
    line: run.length ? `${plural(view.rows.length, 'layout')}, ${imps.toLocaleString('en-US')} recorded improvements in ${evals.toLocaleString('en-US')} evaluations (${fmt(packS)} s of packing).`
      : `${plural(view.rows.length, 'layout')} searched.`,
    sentence: 'An improvement is a layout better than every layout that search had tried before it. Each one was recorded as it happened.',
    rows: (packers?.packers ?? []).flatMap((p) => p.evidence.filter((e) => e.source === 'this-run').map((e) => ({ label: p.name, value: e.sentence }))),
    sources: [{ what: 'Recorded steps', from: 'steps.json of each layout (t2s-steps/1), written by the packer while it packed' }],
    cli: best ? `v4/t2s4 steps ${view.runId} ${best.variant_id}` : null,
    more: inp.explorerHref ? { href: inp.explorerHref, text: 'Replay the searches' } : null,
  });

  // 6. checks
  if (best) {
    out.push({
      key: 'checks', label: 'Checks', who: { kind: 'rule', text: 'One deterministic check gate. No language model decides a verdict.' },
      line: `The best layout, ${variantName(best)}, passes ${best.checks_passed} of ${best.checks_total} checks.`,
      sentence: 'The certifier measured the layout on its own. It certifies only when every hard check passes, whichever packer made the layout.',
      rows: sortChecks(best.checks).map((c) => ({ label: checkLabel(c.check), value: c.applies === false ? 'Does not apply' : c.passed ? 'Pass' : 'Fails', status: c.applies === false ? 'na' : c.passed ? 'ok' : 'fail' })),
      sources: [{ what: 'Each check', from: 'the certifier, measured on the placed parts with the catalog data' }],
      cli: `v4/t2s4 certify ${view.runId} ${best.variant_id}`,
    });
  }

  // 7. result
  const nCert = view.rows.filter((r) => r.certified).length;
  out.push({
    key: 'result', label: 'Result', who: { kind: 'rule', text: 'The certifier’s verdict.' },
    line: view.verdict === 'certified' && best ? `Certified, ${variantName(best)}. ${nCert} of ${plural(view.rows.length, 'layout')} pass every check.`
      : view.status === 'done' ? `No certified layout. ${nCert} of ${plural(view.rows.length, 'layout')} pass every check.` : 'Not finished yet.',
    sentence: `${HONESTY_LINE}. A certified layout passed the checks listed above and nothing more.`,
    rows: [
      ...(view.verdictReason ? [{ label: 'Why', value: view.verdictReason }] : []),
      ...view.notCheckedYet.slice(0, 3).map((t) => ({ label: 'Not checked yet', value: cap(t) })),
    ],
    sources: [{ what: 'The ranking', from: 'the comparison of layouts, certified first, then most checks passed, then fill' }],
    cli: `v4/t2s4 compare ${view.runId}`,
    more: inp.storyHref ? { href: inp.storyHref, text: 'Replay this run step by step' } : null,
  });
  return out;
}
