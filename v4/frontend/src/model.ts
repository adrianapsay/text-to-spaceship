// Pure display rules for the Run screen: names, plain sentences and the one certified / not certified look.
// Nothing here touches the DOM, so the tests can check every rule without a browser.
import type { AnyFailure, CheckResult, Failure, Level, Measured, RunEvent, RunPart, Verdict, VariantRecord } from './types';
import { isStructured } from './types';

/** The spec's honesty labels by their exact names (spec section 6, types.ts HONESTY_LABELS), shown in every bar. */
export const HONESTY_LINE = 'Conceptual design only, not flight-qualified';

// ---------------------------------------------------------------------------------------------- status
export type Tone = 'ok' | 'warn' | 'err' | 'neutral';
export interface StatusLook {
  /** The word on the mark. */ word: string;
  /** Icon name for Mark.tsx. */ icon: 'seal' | 'triangle' | 'cross' | 'clock';
  tone: Tone;
  /** Enclosure line and mark border are dashed for anything that is not certified. */ dashed: boolean;
  /** One sentence for screen readers and tooltips. */ full: string;
}

/** The single source of truth for how a verdict looks, used by the bar, rail rows, stage chip, envelope and BOM. */
export function statusLook(verdict: Verdict, passed = 0, total = 0): StatusLook {
  switch (verdict) {
    case 'certified':
      return { word: 'Certified', icon: 'seal', tone: 'ok', dashed: false, full: `Certified, all ${total} checks pass` };
    case 'not_certified':
      return { word: 'Not certified', icon: 'triangle', tone: 'warn', dashed: true, full: `Not certified, ${passed} of ${total} checks pass` };
    case 'no_certified_layout':
      return { word: 'No certified layout', icon: 'cross', tone: 'err', dashed: true, full: 'No certified layout' };
    default:
      return { word: 'Not checked yet', icon: 'clock', tone: 'neutral', dashed: true, full: 'Not checked yet' };
  }
}

/** Enclosure colour and dash, shared by the 3D stage and the rail thumbnails. */
export function envelopeLine(certified: boolean) {
  return certified
    ? { color: '#8e8e93', dashed: false, dash: undefined as string | undefined }
    : { color: '#f6c46b', dashed: true, dash: '10 7' };
}

// ---------------------------------------------------------------------------------------------- subsystems
// The subsystem palette is DESIGN.md's (payload-magenta through propulsion-orange, unassigned-mist for none), which wins
// over the builder's own taste (CLAUDE.md). Its hexes are weak for colour-blind readers (attitude green and payload
// magenta reach only Delta E 3.2 under deuteranopia), so colour never works alone: every colour sits beside its
// subsystem's name, parts have dark edges, and a legend entry isolates its subsystem's parts. A colour-vision safe
// Okabe-Ito palette is proposed, not adopted, in docs/agent/evidence/phase3/ui2/colour-proposal.md.
export const SUBSYSTEMS: Record<string, { label: string; color: string }> = {
  payload: { label: 'Payload', color: '#e0458a' },
  adcs: { label: 'Attitude control', color: '#22a06b' },
  power: { label: 'Power', color: '#f5b700' },
  comms: { label: 'Comms and GNSS', color: '#0ea5c6' },
  gnss: { label: 'Comms and GNSS', color: '#0ea5c6' },
  obc: { label: 'Computer', color: '#8b5cf6' },
  structure: { label: 'Structure', color: '#94a3b8' },
  propulsion: { label: 'Propulsion', color: '#f97316' },
};
export const subColor = (s?: string | null) => (s && SUBSYSTEMS[s]?.color) || '#cbd5e1';
export const subLabel = (s?: string | null) => (s && SUBSYSTEMS[s]?.label) || 'Unassigned';
/** Red is kept for pairs the certifier found at level OVERLAP (spec section 6), nothing else on the stage. */
export const OVERLAP_RED = '#ef4444';
/** Amber outlines parts in a pair the certifier proved closer than the clearance rule (not an overlap). */
export const TOO_CLOSE_AMBER = '#f6c46b';

// ---------------------------------------------------------------------------------------------- stage geometry
type Box3 = { min: readonly number[]; max: readonly number[] };
export const boxCenter = (b: Box3): [number, number, number] => [0, 1, 2].map((i) => (b.min[i] + b.max[i]) / 2) as [number, number, number];

/** Where a part sits in the exploded view: pushed away from the envelope centre (the origin) along the line through
 * its own centre, by k times that distance, so neighbours separate without changing their order. */
export function explodedOffset(b: Box3, k: number): [number, number, number] {
  return boxCenter(b).map((c) => c * k) as [number, number, number];
}

export interface PairMark {
  a: string; b: string; overlap: boolean;
  /** The measure line between the two boxes' facing sides (the same point twice when they intersect). */
  from: [number, number, number]; to: [number, number, number];
  /** "Gap at least 1.6 mm, needs 2.2 mm" or "Overlap, the parts intersect". The number is the certifier's proved
   * gap (a lower bound below level G4), not the distance between the boxes. */
  label: string;
}

/** A measure line for each pair the certifier failed: between the facing sides of the two boxes on each axis where they
 * are apart, through the middle of their shared span where they are not. */
export function pairMarks(pairs: { a: string; b: string; level: Level; gap_lb_mm: number; required_mm: number; ok: boolean }[],
  boxes: Map<string, Box3>): PairMark[] {
  const out: PairMark[] = [];
  for (const p of pairs) {
    if (p.ok) continue;
    const A = boxes.get(p.a); const B = boxes.get(p.b);
    if (!A || !B) continue;
    const from = [0, 0, 0] as [number, number, number]; const to = [0, 0, 0] as [number, number, number];
    for (let i = 0; i < 3; i += 1) {
      if (A.max[i] <= B.min[i]) { from[i] = A.max[i]; to[i] = B.min[i]; } else if (B.max[i] <= A.min[i]) { from[i] = A.min[i]; to[i] = B.max[i]; } else {
        const m = (Math.max(A.min[i], B.min[i]) + Math.min(A.max[i], B.max[i])) / 2; from[i] = m; to[i] = m;
      }
    }
    const overlap = p.level === 'OVERLAP';
    const gap = +Math.max(0, p.gap_lb_mm).toFixed(2);
    const label = overlap ? 'Overlap, the parts intersect'
      : `Gap ${p.level === 'G4' ? '' : 'at least '}${gap} mm, needs ${+p.required_mm.toFixed(2)} mm`;
    out.push({ a: p.a, b: p.b, overlap, from, to, label });
  }
  return out;
}

/** The four corner rails of the frame, as boxes in the envelope frame: `size` mm square, the full length of z. */
export function railBoxes(envelopeMm: readonly number[], size = 8.5): { min: number[]; max: number[] }[] {
  const [x, y, z] = envelopeMm.map((v) => v / 2);
  return [[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sy]) => {
    const xs = sx < 0 ? [-x, -x + size] : [x - size, x];
    const ys = sy < 0 ? [-y, -y + size] : [y - size, y];
    return { min: [xs[0], ys[0], -z], max: [xs[1], ys[1], z] };
  });
}

// ---------------------------------------------------------------------------------------------- names
const STATIC_NAMES: Record<string, string> = { wall: 'the wall', walls: 'the walls', rail: 'a rail', rails: 'the rails', frame: 'the frame' };

/** "cubespace-cubewheel-cw0162.3" reads "CubeSpace CubeWheel CW0162 (3)". Unknown ids stay as given. */
export function partName(parts: RunPart[], id: string): string {
  const p = parts.find((x) => x.part_id === id);
  if (!p) {
    const byCat = parts.find((x) => x.catalog_id === id);
    if (byCat) return byCat.name;
    return STATIC_NAMES[id] ?? id;
  }
  const n = id.startsWith(`${p.catalog_id}.`) ? id.slice(p.catalog_id.length + 1) : null;
  return n && /^\d+$/.test(n) ? `${p.name} (${n})` : p.name;
}

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** Older runs recorded the certifier's sentences with V3's status words in them (buildlog.plain_words does the
 * same for the run record): "The layout is INFEASIBLE, not VALIDATED, with 1 problem." reads as what was found. */
export function plainWords(text: string): string {
  return text
    // text a server wrote before layouts had plain names ('V4 seed 1') reads as the screens name them
    .replace(/\b(V\d+) seed (\d+)\b/g, (_, p: string, n: string) => variantName({ packer: p, seed: Number(n) }))
    .replace(/The layout is (?:INFEASIBLE|REJECTED), not VALIDATED, with (\d+ problems?)\./g, 'The certifier found $1 with this layout.')
    .replace(/ \(VALIDATED, ENGINEERING-CONSTRAINED\)/g, '')
    .replace(/, VALIDATED for a plain box with no CubeSat frame rules\./g, '. It is a plain box, so no CubeSat frame rules apply.')
    .replace(/\bV3's Stage 2 frame model\b/g, "V3's CubeSat frame model").replace(/\bthe Stage 2 model\b/g, "V3's frame model")
    .replace(/ \(container\.com_box_mm\)/g, '')
    .replace(/ \(IDEALIZED, simplified shape\)/g, ', a simplified shape').replace(/,? labelled IDEALIZED\b/g, '').replace(/\ban IDEALIZED\b/g, 'a simplified').replace(/\bIDEALIZED\b/g, 'simplified')
    .replace(/ \(simplified shape\)/g, '')
    .replace(/,? as t2s\.core\.formfactor\b/g, '').replace(/ \((?:BRKGA|box-decode equivalents|local search)\)/g, '')
    .replace(/\bStage 2 frame model\b/g, 'CubeSat frame model').replace(/\bStage 2 model\b/g, "V3's frame model")
    .replace(/\bthe Stage 2 (frame )?room\b/g, 'the frame room').replace(/ \(Stage 2, VALIDATED, ENGINEERING-CONSTRAINED\)/g, '')
    .replace(/\bthe layout_validated check\b/g, 'the layout check');
}

/** Rewrites engine text for people: machine ids become part names, "2 problem(s)" becomes "2 problems",
 * "3.400 mm" becomes "3.4 mm", "-3.4 mm from a wall" becomes "3.4 mm past a wall", and "x: y" colon
 * constructions become two sentences. */
export function humanize(text: string, parts: RunPart[]): string {
  let s = plainWords(text);
  const ids = [...new Set(parts.flatMap((p) => [p.part_id, p.catalog_id]))].sort((a, b) => b.length - a.length);
  if (ids.length) {
    const re = new RegExp(`(?<![\\w-])(${ids.map(esc).join('|')})(?![\\w-]|\\.\\d)`, 'g');
    s = s.replace(re, (id) => partName(parts, id));
  }
  s = s.replace(/\b(\d+(?:\.\d+)?)\s+([A-Za-z][A-Za-z -]*?)\(s\)/g, (_, n: string, w: string) => `${n} ${w}${Number(n) === 1 ? '' : 's'}`);
  s = s.replace(/\(s\)/g, 's');
  s = s.replace(/(\d+\.\d*?[1-9])0+(?![\d])/g, '$1').replace(/(\d+)\.0+(?![\d])/g, '$1');
  s = s.replace(/-(\d+(?:\.\d+)?) mm from (a|the) wall/g, '$1 mm past $2 wall');
  s = s.replace(/\b(overflow|containment|unmounted|com|pair): /gi, '');
  s = s.replace(/\badcs\b/g, 'attitude control').replace(/\bobc\b/g, 'computer').replace(/\bgnss\b/g, 'GNSS');
  s = s.replace(/:\s+([\p{L}\p{N}])/gu, (_, c: string) => `. ${c.toUpperCase()}`);
  return s.replace(/ — /g, ', ').replace(/—/g, ', ');
}

// ---------------------------------------------------------------------------------------------- checks
export const CHECK_LABEL: Record<string, string> = {
  layout_validated: 'Layout check',
  form_factor: 'Size',
  container: 'Custom container',
  required_parts: 'Required parts',
  required_subsystems: 'Required subsystems',
  max_mass_kg: 'Total mass',
  com_offset_max_mm: 'Centre of mass distance (brief)',
  min_clearance_mm: 'Smallest gap',
  engineering_violations: 'Engineering rules',
  all_parts_placed: 'All parts placed',
};
export const checkLabel = (c: string) => CHECK_LABEL[c] ?? c.replace(/_/g, ' ');

/** How a failed check reads in "Fails ... and ...". */
const FAIL_PHRASE: Record<string, string> = {
  layout_validated: 'the layout check',
  form_factor: 'the size',
  container: 'the container',
  required_parts: 'the required parts',
  required_subsystems: 'the required subsystems',
  max_mass_kg: 'the mass limit',
  com_offset_max_mm: 'the centre of mass limit',
  min_clearance_mm: 'the minimum gap',
  engineering_violations: 'the engineering rules',
  all_parts_placed: 'placing every part',
};

/** How one failed check reads in a sentence: "the engineering rules". */
export const failPhrase = (check: string) => FAIL_PHRASE[check] ?? checkLabel(check).toLowerCase();

/** Check names inside engine prose ("failed most often were layout_validated (6 of 6)") read as their phrase
 * ("the layout check (6 of 6)"). Only for prose: source lines such as "brief form_factor" keep the name. */
export function checkNamesToWords(text: string): string {
  // only ids with an underscore: "container" is also a plain word ("the custom container's room")
  const names = Object.keys(FAIL_PHRASE).filter((n) => n.includes('_')).sort((a, b) => b.length - a.length);
  return text.replace(new RegExp(`(?<![\\w.])(${names.join('|')})(?![\\w])`, 'g'), (n) => FAIL_PHRASE[n]);
}

const joinAnd = (xs: string[]) => (xs.length <= 1 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);

/** One line under a variant that is not certified, saying why. Null for a certified variant. */
export function whyItFails(v: VariantRecord): string | null {
  if (v.certified) return null;
  if (v.verdict === 'no_certified_layout') return v.status === 'timed_out' ? 'Hit the time limit before it had a layout.' : 'Stopped before it had a layout.';
  if (v.verdict === 'not_checked_yet') return `Still ${v.status}, not checked yet.`;
  const failed = failPhrases(v);
  return failed ? `Fails ${failed}.` : null;
}

/** "the layout check and the engineering rules", or '' when nothing failed. */
export const failPhrases = (v: VariantRecord) =>
  joinAnd(v.checks.filter((c) => !c.passed).map((c) => FAIL_PHRASE[c.check] ?? checkLabel(c.check).toLowerCase()));

export const failureFor = (v: VariantRecord, check: string): Failure | undefined =>
  v.failures.find((f): f is Failure => isStructured(f) && f.check === check);
export const plainFailureFor = (v: VariantRecord, check: string): AnyFailure | undefined => v.failures.find((f) => f.check === check);

/** Checks whose result depends only on the parts, never on where they sit: when one fails, every layout of the same
 * parts fails it too (service/core.py names them when they fail in every variant). */
export const LAYOUT_FREE = new Set(['form_factor', 'container', 'required_parts', 'required_subsystems', 'max_mass_kg']);

/** What one failure payload of the layout check (or the engineering rules) is about, read from the payload the
 * certifier recorded (engine/certify.py): the layout check carries the clearance, containment and placement
 * failures and a copy of each engineering failure. */
export type FailureKind = 'unplaced' | 'overlap' | 'unproven' | 'gap' | 'wall' | 'com' | 'overflow' | 'mount' | 'com_na' | 'infeasible' | 'other';
const sameFailure = (a: Failure, b: Failure) => a.unit === b.unit && a.measured === b.measured && a.limit === b.limit
  && [...a.parts].sort().join('|') === [...b.parts].sort().join('|')
  && (a.hint?.axis ?? null) === (b.hint?.axis ?? null) && (a.hint?.mm ?? null) === (b.hint?.mm ?? null);
export function failureKind(v: VariantRecord, f: Failure): FailureKind {
  if (f.unit === 'parts') return 'unplaced';
  if (f.level === 'OVERLAP') return 'overlap';
  if (f.level === 'INDETERMINATE') return 'unproven';
  const eng = f.check === 'engineering_violations'
    || v.failures.some((g) => isStructured(g) && g.check === 'engineering_violations' && sameFailure(f, g));
  if (eng) {
    if (f.unit === 'mm') return typeof f.limit === 'number' && f.limit > 0 ? 'com' : 'overflow';
    if (f.limit === 'mounted') return 'mount';
    if (f.measured === 'NOT ASSESSABLE') return 'com_na';
    if (f.measured === 'infeasible') return 'infeasible';
    return 'other';
  }
  if (f.unit === 'mm' && f.parts.length === 2) return 'gap';
  if (f.unit === 'mm' && f.parts.length === 1) return 'wall';
  if (f.unit === 'mm' && f.parts.length > 2) return 'com';
  return 'other';
}
const CLEARANCE_KINDS = new Set<FailureKind>(['overlap', 'unproven', 'gap', 'wall']);

/** What the layout check found, from its failure payloads: whether every gap is proven clear, and each other cause
 * in words ("GomSpace NanoMind A3200 is not placed", "the centre of mass is outside the CDS box"). */
export interface LayoutVerdict {
  /** proven: every measured gap holds; none: no part is placed, so there is no gap to speak of. */
  clear: 'proven' | 'overlap' | 'unproven' | 'close' | 'none';
  /** Causes other than a gap, as clauses. */
  causes: string[];
  kinds: FailureKind[];
}
export function layoutVerdict(v: VariantRecord, parts: RunPart[], boxName = 'the CDS box'): LayoutVerdict {
  const fs = v.failures.filter((f): f is Failure => isStructured(f) && f.check === 'layout_validated');
  const kinds = fs.map((f) => failureKind(v, f));
  const bad = v.pairs.filter((p) => !p.ok);
  const has = (k: FailureKind) => kinds.includes(k);
  const clear: LayoutVerdict['clear'] = !v.placements.length ? 'none'
    : has('overlap') || bad.some((p) => p.level === 'OVERLAP') ? 'overlap'
      : has('unproven') || bad.some((p) => p.level === 'INDETERMINATE') ? 'unproven'
        : has('gap') || has('wall') || bad.length ? 'close' : 'proven';
  const names = (ids: string[]) => joinAnd([...new Set(ids)].map((id) => partName(parts, id)));
  const causes: string[] = [];
  const add = (x: string) => { if (!causes.includes(x)) causes.push(x); };
  fs.forEach((f, i) => {
    const k = kinds[i];
    if (CLEARANCE_KINDS.has(k)) return;
    if (k === 'unplaced') add(`${names(f.parts)} ${f.parts.length === 1 ? 'is' : 'are'} not placed`);
    else if (k === 'com') add(`the centre of mass is outside ${boxName}`);
    else if (k === 'overflow') add('parts reach past the end plate');
    else if (k === 'mount') add(`no bracket can hold ${names(f.parts)}`);
    else if (k === 'com_na') add('the centre of mass cannot be worked out');
    else if (k === 'infeasible') add("V3's frame model marks the layout infeasible");
  });
  return { clear, causes, kinds };
}
/** The gaps alone, in two words: "Proven clear", "Overlap", "Not proven", "Too close". */
export const CLEAR_WORD: Record<LayoutVerdict['clear'], string> = {
  proven: 'Proven clear', overlap: 'Parts overlap', unproven: 'Not proven', close: 'Too close', none: 'No part placed',
};
/** The layout check's result in one line, from its payloads: "Proven clear" when it passes; "Gaps proven clear, but
 * the centre of mass is outside the CDS box" when the gaps hold and something else fails. */
export function layoutText(v: VariantRecord, passed: boolean, parts: RunPart[], boxName = 'the CDS box'): string {
  if (passed) return 'Proven clear';
  const lv = layoutVerdict(v, parts, boxName);
  const gapClause = lv.clear === 'overlap' ? 'parts overlap' : lv.clear === 'unproven' ? 'a gap is not proven'
    : lv.clear === 'close' ? 'parts are closer than allowed' : null;
  if (lv.clear === 'proven' && lv.causes.length) return `Gaps proven clear, but ${joinAnd(lv.causes)}`;
  const all = [...(gapClause ? [gapClause] : []), ...lv.causes];
  if (!all.length) return 'Fails';
  const s = joinAnd(all);
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** The parts a check is about: its failure's list, else the check's own. */
export function checkParts(v: VariantRecord, c: CheckResult): string[] {
  return failureFor(v, c.check)?.parts ?? c.parts ?? [];
}

/** True for a check that measured nothing for this layout (`applies: false`): never a pass, never counted. */
export const notApplicable = (c: CheckResult) => c.applies === false;
const checkRank = (c: CheckResult) => (notApplicable(c) ? 2 : c.passed ? 1 : 0);
/** Failing checks first, then passing ones, then the ones that do not apply. */
export const sortChecks = (cs: CheckResult[]) => [...cs].sort((a, b) => checkRank(a) - checkRank(b));

/** Count units that take the singular for one: "1 part", "1 violation". */
const COUNT_UNITS: Record<string, string> = { parts: 'part', violations: 'violation', problems: 'problem', subsystems: 'subsystem', units: 'unit' };
const SUBSYSTEM_WORDS: Record<string, string> = { adcs: 'attitude control', obc: 'computer', gnss: 'GNSS' };

export function fmtVal(v: Measured | undefined, unit?: string | null): string {
  if (v == null) return 'not measured';
  if (typeof v === 'boolean') return v ? 'yes' : 'no';
  if (v === -1 && unit === 'mm') return 'an overlap';
  if (typeof v === 'string') return unit === 'subsystems' ? v.replace(/\b(adcs|obc|gnss)\b/g, (w) => SUBSYSTEM_WORDS[w]) : v;
  if (unit === 'size') return String(v);
  const n = +v.toFixed(unit === 'kg' ? 3 : 2);
  if (!unit) return String(n);
  return `${n} ${n === 1 && COUNT_UNITS[unit] ? COUNT_UNITS[unit] : unit}`;
}

/** The quiet line under a check sentence: "Measured 1.6 mm, limit 2.2 mm, 2 parts named". */
export function checkMeta(v: VariantRecord, c: CheckResult): string {
  if (notApplicable(c)) return 'Nothing to measure here, so it is not counted';
  const f = failureFor(v, c.check);
  const unit = f?.unit ?? c.unit;
  const bits = [`Measured ${fmtVal(f?.measured ?? c.measured, unit)}`, `limit ${fmtVal(f?.limit ?? c.limit, unit)}`];
  const n = checkParts(v, c).length;
  if (n) bits.push(`${n} ${n === 1 ? 'part' : 'parts'} named`);
  return bits.join(', ');
}

/** The proof level as a plain phrase: "G0, a certified lower bound". */
export function levelText(level: Level): string {
  if (level === 'G4') return 'G4, measured exactly';
  if (level === 'OVERLAP') return 'OVERLAP, the parts intersect';
  if (level === 'INDETERMINATE') return 'INDETERMINATE, the certifier could not settle it';
  return `${level}, a certified lower bound`;
}
export const LEVEL_TIP = 'The certifier works up a ladder from G0 to G4. G0 to G3 prove a gap is at least this big; G4 measures it exactly. OVERLAP means the two parts intersect.';

export function hintText(v: VariantRecord, check: string, parts: RunPart[]): string | null {
  const f = failureFor(v, check);
  const h = f?.hint;
  if (!f || !h) return null;
  const mover = f.parts.length ? partName(parts, f.parts[f.parts.length - 1]) : null;
  if (h.axis && h.mm != null) {
    const mm = +h.mm.toFixed(2);
    // A centre-of-mass hint is how far the CoM of the packed parts must shift; moving one part of mass m by d moves
    // it by only (m / M) d, so it never names one part (as the CLI, t2s_v4/cli.py _hint_text). A pair failure names
    // at most two parts, so a hint over more parts, or an engineering failure over several, is the centre of mass.
    const com = check === 'com_offset_max_mm' || f.parts.length > 2 || (check === 'engineering_violations' && f.parts.length !== 1);
    if (com) return `Shifting the centre of mass of the packed parts by ${mm} mm along ${h.axis} would fix it. Move heavy parts that way, or light ones the other way.`;
    if (!mover) return `Moving the packed parts together by ${mm} mm along ${h.axis} would fix it.`;
    return `Moving ${mover} by ${mm} mm along ${h.axis} would fix it.`;
  }
  if (h.direction) return `${mover ?? 'The part'} overlaps another part. Moving it along (${h.direction.map((d) => +d.toFixed(2)).join(', ')}) would separate them.`;
  return null;
}

// ---------------------------------------------------------------------------------------------- proven or not found
/** Why an inconclusive failure is not a "no", as benchmarks/backends/v4.py REASONS words it. */
export const INCONCLUSIVE_REASONS: Record<string, string> = {
  layout_validated: 'search found none', engineering_violations: 'search found none', all_parts_placed: 'search found none',
  com_offset_max_mm: 'search found none', min_clearance_mm: 'search found none',
  required_parts: "the proposer's parts", required_subsystems: "the proposer's parts",
  max_mass_kg: "the proposer's parts or unpublished masses",
};
export const inconclusiveReason = (c: CheckResult): string | null =>
  c.passed || c.conclusive !== false ? null : (c.inconclusive_reason ?? INCONCLUSIVE_REASONS[c.check] ?? 'not proven');

export interface Proof { kind: 'proven' | 'not_found'; short: string; full: string }
/** How sure a failed check is. Proven means it fails for every layout of the brief's own parts; not found means
 * this search found no passing layout, which is not a proof that none exists. Null for a passed check, or when
 * the certifier did not say (feedback plain, older run files). */
export function proofOf(c: CheckResult, proposed = false): Proof | null {
  if (c.passed || c.conclusive == null) return null;
  if (c.conclusive) {
    return { kind: 'proven', short: 'Proven for every layout', full: "Proven. This check fails for every layout of the brief's own parts, so no search can fix it." };
  }
  const why = inconclusiveReason(c) ?? 'not proven';
  // A proposed layout was not found by a search: it fails for these poses, and other poses of the same parts may pass.
  if (proposed && why === 'search found none') {
    return { kind: 'not_found', short: 'Inconclusive, this layout only', full: 'Inconclusive. These poses fail it; another layout of the same parts might pass.' };
  }
  return why === 'search found none'
    ? { kind: 'not_found', short: 'Inconclusive, search found none', full: 'Inconclusive. This search found no layout that passes, which is not a proof that none exists.' }
    : { kind: 'not_found', short: `Inconclusive, depends on ${why}`, full: `Inconclusive. The result depends on ${why}, so it is not a proof about the brief itself.` };
}

// ---------------------------------------------------------------------------------------------- part sources
/** The chip for a part that is not a plain catalog part the brief named: V3's Builder filled it, it is V4's default
 * frame, the proposer added it, or it is the user's own STL part. contract.py PartSource. */
export function sourceChip(p: { source?: string | null }): { word: string; tip: string } | null {
  if (p.source === 'builder') return { word: "Filled by V3's Builder", tip: "The brief named no part for this job, so V3's Builder engine picked it from the catalog, as V3 fills a design." };
  if (p.source === 'default') return { word: "V4's default frame", tip: "The brief named no frame, so V4 used its default frame for this size." };
  if (p.source === 'proposed') return { word: 'Added by the proposer, not in the brief', tip: 'A proposed layout added this part. The brief does not ask for it, so proofs about the brief\'s own parts leave it out.' };
  if (p.source === 'user') return { word: 'Your STL part, mass as given', tip: 'You supplied this part as an STL mesh. V4 packs its real shape and uses the mass you gave; it does not weigh or check that mass.' };
  return null;
}

/** A part's mass source in words: "Given by you" for a user part's own mass, else the catalog's source as recorded. */
export function massSourceText(s: string | null | undefined): string {
  if (s === 'user') return 'Given by you';
  return s ?? '';
}

/** True when the open check's failure was settled at OVERLAP: the only case the stage paints red. */
export const isOverlap = (v: VariantRecord, check: string | null) => !!check && failureFor(v, check)?.level === 'OVERLAP';

// ---------------------------------------------------------------------------------------------- evidence
export function checkEvents(events: RunEvent[], vid: string, check: string): RunEvent[] {
  return events.filter((e) => e.variant_id === vid && (
    (e.kind === 'check.result' && (e.data as { result?: { check?: string } }).result?.check === check)
    || e.kind === 'certify.verdict'));
}

export function partEvents(events: RunEvent[], vid: string, part: RunPart): RunEvent[] {
  return events.filter((e) => {
    if (e.kind === 'parts.chosen') return ((e.data as { parts?: { catalog_id: string }[] }).parts ?? []).some((p) => p.catalog_id === part.catalog_id);
    if (e.kind === 'note') return e.summary.includes(part.name) || e.summary.includes(part.catalog_id);
    if (e.variant_id !== vid) return false;
    if (e.kind === 'variant.packed') return true;
    if (e.kind === 'check.result') {
      const d = e.data as { result?: { parts?: string[] }; failure?: { parts?: string[] } | null };
      return [...(d.result?.parts ?? []), ...(d.failure?.parts ?? [])].includes(part.part_id);
    }
    return false;
  });
}

// ---------------------------------------------------------------------------------------------- misc
export type ViewName = 'angled' | 'front' | 'side' | 'top';
export const VIEWS: { name: ViewName; label: string }[] = [
  { name: 'angled', label: 'Angled' }, { name: 'front', label: 'Front' }, { name: 'side', label: 'Side' }, { name: 'top', label: 'Top' },
];
export function wallText(s: number) {
  const m = Math.floor(s / 60);
  return m ? `${m} min ${Math.round(s - m * 60)} s` : `${Math.round(s)} s`;
}
// ---------------------------------------------------------------------------------------------- layout names
// Adrian, 2026-11-16: "how would the user know what a v# seed # is". A layout is named by the kind of packer and which
// try it is: "Search layout, try 1 of 3". The internal name (packer V4, seed 1, BRKGA) stays one hover or click away
// (variantTip, the code panel). The server says the same (v4/server/t2s_v4/names.py); machine fields do not change.
export interface LayoutLike { packer: string; seed?: number | null; variant_id?: string; budget_evals?: number | null; form_factor?: string | null }
/** Each packer id's plain kind and what it does, in one sentence. Another id reads "Packer V#" until it is named here. */
export const PACKER_KIND: Record<string, { name: string; how: string; algorithm: string }> = {
  V1: { name: 'Builder', how: 'The builder builds layouts part by part from many part orders and keeps the best.', algorithm: 'Constructive multistart' },
  V2: { name: 'Breeder', how: 'The breeder breeds better part orders from the best so far, without polishing them.', algorithm: 'BRKGA (biased random-key genetic algorithm)' },
  V3: { name: 'Climber', how: 'The climber changes one layout a little at a time and keeps each change that is not worse than where it stood a while ago.', algorithm: 'LAHC (late acceptance hill climbing)' },
  V4: { name: 'Search', how: 'The search breeds better part orders and polishes the best.', algorithm: 'BRKGA with local search' },
  V5: { name: 'Relay', how: 'The relay lets four searches take turns on one budget and passes the best layout between them.', algorithm: 'Island hybrid (two BRKGA with local search, one LAHC, one NSGA-II)' },
  V6: { name: 'Parallel', how: "The parallel packer runs the relay's four searches side by side; they never share layouts.", algorithm: 'Independent portfolio' },
  V9: { name: 'Trade-off', how: 'The trade-off search keeps the layouts that trade length, centre-of-mass offset and inertia against each other.', algorithm: 'NSGA-II (multi-objective genetic algorithm)' },
  V5m: { name: 'Mixed relay', how: 'The mixed relay is the relay with one search that drops parts onto a surface.', algorithm: 'Island hybrid with one height-map island' },
  V7: { name: 'Drop relay', how: 'The drop relay is the relay with every search dropping parts onto a surface.', algorithm: 'Height-map island hybrid' },
  CPSAT: { name: 'Solver', how: 'The solver solves a simplified, box-only version of the problem exactly.', algorithm: 'CP-SAT (Google OR-Tools constraint solver)' },
};
/** "the Builder and Search packers", as names.py kinds_said. */
export function kindsSaid(packers: readonly string[]): string {
  const k = packers.map(packerKind);
  return `the ${k.length <= 1 ? k.join('') : `${k.slice(0, -1).join(', ')} and ${k[k.length - 1]}`} packer${k.length > 1 ? 's' : ''}`;
}
export const packerKind = (packer: string) => PACKER_KIND[packer]?.name ?? `Packer ${packer}`;
const NUM = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten', 'eleven', 'twelve'];
/** A layout your agent made through propose_layout: ids p1, p2 (it chose the parts, or placed them itself). */
const proposalNo = (v: LayoutLike) => { const m = /^p(\d+)$/.exec(v.variant_id ?? ''); return m ? Number(m[1]) : null; };
const isProposal = (v: LayoutLike) => v.packer === 'proposed' || proposalNo(v) != null;
/** The order tries were made in: the run's first layouts (no suffix after the seed) first, then each later batch
 * ("-r2", "-6u") in id order, by seed within a batch. */
function tryKey(v: LayoutLike): [number, string, number] {
  const m = /^v\d+-s\d+(.*)$/i.exec(v.variant_id ?? '');
  const suffix = m ? m[1] : '';
  return [suffix ? 1 : 0, suffix.replace(/\d+/g, (d) => d.padStart(6, '0')), v.seed ?? 0];
}
const cmpKey = (a: LayoutLike, b: LayoutLike) => { const x = tryKey(a); const y = tryKey(b); return x[0] - y[0] || (x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0) || x[2] - y[2]; };
/** Which try a layout is: k counts it among all the run's layouts of the same packer, in the order they were made, so
 * every name in a run is different; n is how many there are. Without the run's layouts (peers), k is the seed. */
export function layoutTry(v: LayoutLike, peers?: readonly LayoutLike[] | null): { k: number; n: number | null } | null {
  if (v.seed == null) return null;
  const same = (peers ?? []).filter((p) => p.packer === v.packer && p.seed != null && !isProposal(p)).sort(cmpKey);
  const i = same.findIndex((p) => (v.variant_id && p.variant_id ? p.variant_id === v.variant_id : p.seed === v.seed));
  return i >= 0 ? { k: i + 1, n: same.length } : { k: v.seed, n: null };
}
/** How a layout differs from the run's first ones, when it does: a longer or shorter search, or another size. */
function differs(v: LayoutLike, peers?: readonly LayoutLike[] | null): string {
  const me = (peers ?? []).find((p) => p.variant_id === v.variant_id) ?? v;
  const base = (peers ?? []).filter((p) => !isProposal(p) && tryKey(p)[0] === 0);
  const b0 = base.find((p) => p.budget_evals != null)?.budget_evals; const f0 = base.find((p) => p.form_factor)?.form_factor;
  const out: string[] = [];
  if (me.form_factor && f0 && me.form_factor !== f0) out.push(`in a ${me.form_factor}`);
  if (me.budget_evals != null && b0 != null && me.budget_evals !== b0) {
    out.push(`a ${me.budget_evals > b0 ? 'longer' : 'shorter'} search, ${me.budget_evals.toLocaleString('en-US')} evaluations`);
  }
  return out.map((x) => `, ${x}`).join('');
}
/** "Search layout, try 1 of 3"; "Search layout, try 4 of 6, a longer search, 10,000 evaluations" for a later, longer
 * one; "Builder layout, try 2" when the run's layouts are not at hand; "Your agent's layout" (2, 3 ...) for one your
 * agent made through propose_layout. Every name in a run is different. */
export function variantName(v: LayoutLike, peers?: readonly LayoutLike[] | null): string {
  if (isProposal(v)) { const n = proposalNo(v); return `Your agent's layout${n && n > 1 ? ` ${n}` : ''}`; }
  const t = layoutTry(v, peers);
  return `${packerKind(v.packer)} layout${t ? `, try ${t.k}${t.n ? ` of ${t.n}` : ''}` : ''}${differs(v, peers)}`;
}
/** A layout's name inside a sentence: 'the Search layout, try 1 of 3', 'your agent's layout 2' (capitalised to open
 * one). */
export function theLayout(name: string, capital = false): string {
  const s = name.startsWith("Your agent's") ? `y${name.slice(1)}` : / layout\b/.test(name) ? `the ${name}` : `layout ${name}`;
  return capital ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}
/** The name's hover text: what made the layout, why tries differ, and the internal name. */
export function variantTip(v: LayoutLike, peers?: readonly LayoutLike[] | null): string {
  if (isProposal(v)) {
    return v.packer === 'proposed'
      ? `A layout your agent placed itself, part by part, through propose_layout; the certifier only checked it. (Internally: ${v.variant_id ?? 'a proposal'}.)`
      : `Parts your agent chose through propose_layout, packed by the ${packerKind(v.packer).toLowerCase()}. (Internally: ${v.variant_id}, packer ${v.packer}${v.seed != null ? `, seed ${v.seed}` : ''}.)`;
  }
  const t = layoutTry(v, peers);
  const how = PACKER_KIND[v.packer]?.how ?? `Packer ${v.packer} has no plain description yet.`;
  const tries = t?.n ? `the ${NUM[t.n] ?? t.n} tries` : 'the tries';
  // the id is said when the name alone does not show the batch (a later try, from generate_variants)
  const id = v.variant_id && tryKey(v)[0] ? `${v.variant_id}, ` : '';
  return `${how} Each try starts from a different random point, so ${tries} can end up different. (Internally: ${id}packer ${v.packer}${v.seed != null ? `, seed ${v.seed}` : ''}.)`;
}

/** The variant a run opens on: the asked one, else the run's best, else the one that passes the most checks
 * (ties keep the server's order). The server already ranks certified first, then more checks passed, then fill
 * (contract.py rank_key), so with a ranked list this is its first row; the scan keeps the closest attempt first
 * for lists that are not ranked that way (older run files). */
export function startVariant(
  rows: { variant_id: string; checks_passed: number }[], has: (id: string) => boolean, asked?: string | null, best?: string | null,
): string | null {
  if (asked && has(asked)) return asked;
  if (best && has(best)) return best;
  let pick: { variant_id: string; checks_passed: number } | null = null;
  for (const r of rows) if (has(r.variant_id) && (!pick || r.checks_passed > pick.checks_passed)) pick = r;
  return pick?.variant_id ?? null;
}
export const kg = (x?: number | null) => (x == null ? 'unpublished' : `${x.toFixed(3)} kg`);
export const roleText = (r: string) => (r === 'packed' ? 'Packed in the box' : r === 'external' ? 'External, not packed' : 'Frame, not packed');
/** "Launch loads and vibration, thermal, power over an orbit." */
export function sentenceList(items: string[]) {
  return items.map((c, i) => (i ? c.charAt(0).toLowerCase() + c.slice(1) : c)).join(', ');
}
