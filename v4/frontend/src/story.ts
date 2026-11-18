// The packing story: pure rules for the eight steps (docs/agent/04-story-design.md section 4). Given a run, the
// variant being told and its recorded steps (t2s-steps/1, or none), this module says what every step shows: the 3D
// scene, at most four callouts, the panel's answer and one sentence, the numbers, the sources and the CLI call. It
// also holds the playback rules. Nothing here touches the DOM or three.js, so the tests check every rule directly.
import type { CheckResult, Envelope, GetStepsOut, Pose, RunPart, SearchImprovement, StepPose, Vec3, VariantRecord, Hardware } from './types';
import type { RunView } from './data';
import { decodedBox } from './packSteps';
import {
  CLEAR_WORD, LAYOUT_FREE, plainWords, checkLabel, failPhrase, failureFor, failureKind, fmtVal, humanize, layoutText, layoutVerdict,
  packerKind, partName, proofOf, sourceChip, subLabel, variantName,
} from './model';

// ---------------------------------------------------------------------------------------------- the eight steps
export const STEPS = [
  { key: 'brief', name: 'The brief' },
  { key: 'space', name: 'Design space' },
  { key: 'parts', name: 'The parts' },
  { key: 'placing', name: 'Placing' },
  { key: 'search', name: 'The search' },
  { key: 'variants', name: 'Variants' },
  { key: 'checks', name: 'The checks' },
  { key: 'result', name: 'The result' },
] as const;
export type StepKey = typeof STEPS[number]['key'];
export const N_STEPS: number = STEPS.length;

// ---------------------------------------------------------------------------------------------- colours (paper)
/** DESIGN.md paper system: subsystem hexes re-tuned for paper, and the dark-section hexes for step 6. */
export const PAPER_SUB: Record<string, string> = {
  payload: '#c2306f', adcs: '#1b7f55', comms: '#0b7f9c', gnss: '#0b7f9c', obc: '#6d43d9', power: '#a87a00',
  structure: '#64748b', propulsion: '#c2560c',
};
export const DARK_SUB: Record<string, string> = {
  payload: '#e0458a', adcs: '#22a06b', comms: '#0ea5c6', gnss: '#0ea5c6', obc: '#8b5cf6', power: '#f5b700',
  structure: '#94a3b8', propulsion: '#f97316',
};
export const paperSub = (s?: string | null) => (s && PAPER_SUB[s]) || '#767b85';
export const darkSub = (s?: string | null) => (s && DARK_SUB[s]) || '#cbd5e1';
export const INK = '#18213d';
export const SPACE = { mayUse: '#8c877d', mustKeep: '#1f519b', mustAvoid: '#c0471a' } as const;
export const STATUS_HEX = { ok: '#1e7a46', fail: '#b42318', unproven: '#8a5a00', unchecked: '#6e6a62' } as const;
/** The part going in at this step of the packing step-through: drawn in the ink (#18213d, --p-ink), a colour no
 * subsystem uses, so it never reads as a category (the earlier teal matched comms and GNSS), with light edges
 * (CURRENT_EDGE) so its form still reads. */
export const CURRENT = '#18213d';
/** The tour's one explanatory accent (TourScreen): the part, mount, channel or load a step is about. No subsystem or
 * status uses it, and the tour never shows the story's "must avoid" encoding, its nearest colour. */
export const ACCENT = '#d4622a';
export const CURRENT_EDGE = '#c9cfe0';
/** The frame model's wall (V3 t2s.core.formfactor: 2 mm walls, 8.5 mm corner rails, ASSUMED for every size). */
export const WALL_MM = 2;
export const RAIL_MM = 8.5;

// ---------------------------------------------------------------------------------------------- loaded steps
/** What the story has for the placing and search steps. */
export type StepsLoad =
  | { kind: 'recorded'; steps: GetStepsOut }
  | { kind: 'none'; reason: string }
  | { kind: 'loading' };
export const hasSteps = (s: StepsLoad): s is { kind: 'recorded'; steps: GetStepsOut } => s.kind === 'recorded' && s.steps.available;

// ---------------------------------------------------------------------------------------------- geometry
export type Box = { min: Vec3; max: Vec3 };
const v3 = (a: number, b: number, c: number): Vec3 => [a, b, c];
export const centre = (b: Box): Vec3 => v3((b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, (b.min[2] + b.max[2]) / 2);
export const dims = (b: Box): Vec3 => v3(b.max[0] - b.min[0], b.max[1] - b.min[1], b.max[2] - b.min[2]);

/** V3's 24 proper axis rotations in t2s.core.rotations order (identity first, then the rest sorted by their
 * flattened entries), so a pose's orient index means the same here. */
export const ROTATIONS: number[][] = (() => {
  const perms = [[0, 1, 2], [0, 2, 1], [1, 0, 2], [1, 2, 0], [2, 0, 1], [2, 1, 0]];
  const out: number[][] = [];
  for (const p of perms) for (const s0 of [1, -1]) for (const s1 of [1, -1]) for (const s2 of [1, -1]) {
    const m = [0, 0, 0, 0, 0, 0, 0, 0, 0];
    [s0, s1, s2].forEach((s, row) => { m[row * 3 + p[row]] = s; });
    const det = m[0] * (m[4] * m[8] - m[5] * m[7]) - m[1] * (m[3] * m[8] - m[5] * m[6]) + m[2] * (m[3] * m[7] - m[4] * m[6]);
    if (det === 1) out.push(m);
  }
  const id = [1, 0, 0, 0, 1, 0, 0, 0, 1];
  const key = (m: number[]) => (m.every((x, i) => x === id[i]) ? 0 : 1);
  out.sort((a, b) => key(a) - key(b) || a.reduce((acc, x, i) => acc || x - b[i], 0));
  return out;
})();

/** The world box of a pose: the recorded one (t2s-steps/1 always carries it), else the part's file box rotated by
 * ROTATIONS[orient] about the file origin and moved by position_mm (contract.py GetVariantOut); the tests use the
 * second path to check the rotation table against the recorded boxes. */
export function poseBox(pose: Pose & Partial<Pick<StepPose, 'world_min_mm' | 'world_max_mm'>>, part: RunPart | undefined): Box | null {
  if (pose.world_min_mm && pose.world_max_mm) return { min: pose.world_min_mm, max: pose.world_max_mm };
  if (!part) return null;
  const R = ROTATIONS[pose.orient] ?? ROTATIONS[0];
  const lo = [Infinity, Infinity, Infinity]; const hi = [-Infinity, -Infinity, -Infinity];
  for (const x of [part.bbox_min_mm[0], part.bbox_max_mm[0]]) for (const y of [part.bbox_min_mm[1], part.bbox_max_mm[1]]) for (const z of [part.bbox_min_mm[2], part.bbox_max_mm[2]]) {
    for (let r = 0; r < 3; r += 1) {
      const w = R[r * 3] * x + R[r * 3 + 1] * y + R[r * 3 + 2] * z + pose.position_mm[r];
      lo[r] = Math.min(lo[r], w); hi[r] = Math.max(hi[r], w);
    }
  }
  return { min: lo as Vec3, max: hi as Vec3 };
}

/** The room parts may use across the frame: the envelope less the frame model's walls and the wall clearance on each
 * side (3U: 100 - 2 x 2 - 2 x 1.2 = 93.6 mm). */
export function roomMm(env: Envelope): Vec3 {
  // A custom container has no frame walls: the room is its inside less the wall clearance at every face.
  if (env.container) { const w = 2 * env.wall_clearance_mm; return v3(env.envelope_mm[0] - w, env.envelope_mm[1] - w, env.envelope_mm[2] - w); }
  const c = WALL_MM + env.wall_clearance_mm;
  return v3(env.envelope_mm[0] - 2 * c, env.envelope_mm[1] - 2 * c, env.envelope_mm[2] - 2 * env.wall_clearance_mm);
}

const SUB_ORDER = ['payload', 'adcs', 'obc', 'comms', 'gnss', 'power', 'propulsion', 'structure'];
const subRank = (s?: string | null) => { const i = SUB_ORDER.indexOf(s ?? ''); return i < 0 ? 99 : i; };

/** Where each packed part waits before it goes in: standing on the floor beside the frame, in the orientation it ends up
 * in, in rows along the screen's horizontal (world (1, 1, 0)) and grouped by subsystem inside each row. More than four
 * parts make two rows: the taller parts behind (world (-1, 1, 0), up the screen), the flatter ones in front, so the
 * front row hides little. */
export function benchBoxes(packed: { id: string; size: Vec3; sub?: string | null; mass?: number | null }[], env: Envelope): Map<string, Box> {
  const [ex, ey, ez] = env.envelope_mm;
  const floor = -ez / 2;
  const half = (s: Vec3) => (s[0] + s[1]) / 2 / Math.SQRT2; // half extent along (1, 1, 0) or (-1, 1, 0), over sqrt 2
  const byTall = [...packed].sort((a, b) => b.size[2] - a.size[2] || a.id.localeCompare(b.id));
  const nBack = packed.length > 4 ? Math.ceil(packed.length / 2) : 0;
  const order = (xs: typeof packed) => [...xs].sort((a, b) => subRank(a.sub) - subRank(b.sub) || (b.mass ?? 0) - (a.mass ?? 0) || a.id.localeCompare(b.id));
  const back = order(byTall.slice(0, nBack)); const front = order(byTall.slice(nBack));
  const out = new Map<string, Box>();
  const depth = Math.max(0, ...front.map((r) => half(r.size))) + Math.max(0, ...back.map((r) => half(r.size))) + 18;
  const lay = (row: typeof packed, off: number) => {
    let t = (ex + ey) / 2 / Math.SQRT2 + 30; // past the frame's corner
    let prevSub: string | null | undefined = row[0]?.sub;
    for (const r of row) {
      if (r.sub !== prevSub) t += 14;
      prevSub = r.sub;
      const h = half(r.size);
      t += h;
      const c = [(t - off) / Math.SQRT2, (t + off) / Math.SQRT2];
      out.set(r.id, { min: v3(c[0] - r.size[0] / 2, c[1] - r.size[1] / 2, floor), max: v3(c[0] + r.size[0] / 2, c[1] + r.size[1] / 2, floor + r.size[2]) });
      t += h + 14;
    }
  };
  lay(front, 0);
  if (back.length) lay(back, depth);
  return out;
}

/** Facing points of two boxes, for a measure line: between facing sides on each axis where they are apart, through the
 * middle of the shared span where they are not. */
export function facing(A: Box, B: Box): [Vec3, Vec3] {
  const from: Vec3 = [0, 0, 0]; const to: Vec3 = [0, 0, 0];
  for (let i = 0; i < 3; i += 1) {
    if (A.max[i] <= B.min[i]) { from[i] = A.max[i]; to[i] = B.min[i]; } else if (B.max[i] <= A.min[i]) { from[i] = A.min[i]; to[i] = B.max[i]; } else {
      const m = (Math.max(A.min[i], B.min[i]) + Math.min(A.max[i], B.max[i])) / 2; from[i] = m; to[i] = m;
    }
  }
  return [from, to];
}

// ---------------------------------------------------------------------------------------------- part kinds
/** The simplified form a part is drawn as when it has no mesh: a circuit board with chips and a header, a battery of
 * cells, a camera with a lens barrel, a reaction wheel's disc, a thin plate (antenna, panel), an L-bracket, or a closed
 * box. Drawn inside the part's catalog box, so the size and every check are unchanged; it is still a simplified shape. */
export type PartKind = 'board' | 'battery' | 'camera' | 'wheel' | 'plate' | 'bracket' | 'box';
const BOARD_CATS = new Set(['obc', 'radio', 'gnss', 'eps', 'adcs_unit', 'payload_computer', 'transceiver', 'modem']);
export function partKind(p: Pick<RunPart, 'category' | 'name' | 'dimensions_mm'> | undefined): PartKind {
  if (!p) return 'box';
  const cat = (p.category ?? '').toLowerCase(); const name = (p.name ?? '').toLowerCase();
  if (/bracket/.test(name) || cat === 'bracket') return 'bracket';
  if (cat === 'battery' || /battery|batteries/.test(name)) return 'battery';
  if (cat === 'camera' || /camera|imager|telescope/.test(name)) return 'camera';
  if (cat === 'reaction_wheel' || /wheel/.test(name)) return 'wheel';
  if (cat === 'antenna' || cat === 'solar_panel' || /antenna|panel/.test(name)) return 'plate';
  const d = [...(p.dimensions_mm ?? [1, 1, 1])].sort((a, b) => a - b);
  if (BOARD_CATS.has(cat)) return d[0] / d[1] < 0.35 ? 'board' : 'box';
  return d[0] / d[1] < 0.2 ? 'board' : 'box';
}

// ---------------------------------------------------------------------------------------------- scene
export type BoxState = 'placed' | 'bench' | 'moving' | 'left_out';
export interface SceneBox {
  id: string; min: Vec3; max: Vec3; sub: string | null;
  state: BoxState;
  /** V3 rotation index of the pose (ROTATIONS), so a mesh turns the way the recorded box does. */
  orient?: number;
  /** The part's own STL, served by the API, for parts with imported CAD; null draws the simplified shape. */
  stl?: string | null;
  /** The simplified shape drawn when there is no STL: a recognisable form for the part's kind, sized to its box. */
  kind?: PartKind;
  /** Outline: solid, dashed for "not proven", or the error tone for a part in a proven failing pair or overlap. */
  edge: 'solid' | 'dashed' | 'error';
  /** Step 5: the part that moved most since the last recorded frame, outlined for a moment so the eye finds it. */
  flash?: boolean;
  /** Overlap hatch in the error colour (step 7). */
  hatch?: boolean;
  /** The part going in at this step of the packing step-through, drawn in the one accent colour. */
  lit?: boolean;
  /** The tour's accent (ACCENT): the part a step is about. */
  accent?: boolean;
  /** Where the box starts when it first appears, so it travels in (the packing step-through lowers the part going in
   * from above the frame); without it a new box appears in place. */
  from?: Box;
}
/** A measure line. onCard: its value is on a callout card, so no label is drawn over the parts. */
export interface Measure { id: string; from: Vec3; to: Vec3; label: string; tone: 'ink' | 'err' | 'unproven'; onCard?: boolean }
export interface Label3D { id: string; at: Vec3; text: string; swatch?: string }
export interface Scene {
  boxes: SceneBox[];
  envelope: 'edges' | 'frame';
  space: { mayUse: boolean; mustKeep: boolean; mustAvoid: boolean };
  measures: Measure[];
  labels: Label3D[];
  com: Vec3 | null;
  /** Radius of the centre-of-mass limit drawn at the centre (step 1), mm. */
  comLimit: number | null;
  /** Fit the camera to the frame alone, or to the frame and the parts waiting beside it. */
  fit: 'frame' | 'bench';
  /** Step 8: one slow turn, then still. */
  turn: boolean;
  /** Step 6 is the dark section: the stage shows the variants grid instead of the model. */
  dark: boolean;
  /** Seconds a moving box takes to reach its target (0 under reduced motion). */
  travelS: number;
  /** Faint outlines of a target layout (step 5 draws the final layout, so the reader sees where the search goes). */
  ghosts: Box[];
  /** The part that moved most since the last recorded frame, and where it was (step 5). */
  moveFrom: { id: string; from: Box } | null;
  /** The centre-of-mass mark's tone: ink, or the error tone when this layout's centre of mass is outside the CDS box. */
  comTone: 'ink' | 'err' | 'unproven';
  /** Fixed boxes to fit the camera to with the frame (the live view's whole bench), so parts moving do not refit it. */
  fitBoxes?: Box[];
  /** A finished layout's mounts (plates with their screws) and harness channel; focus draws them in the accent while
   * a stage that is about them (Verification, Build package) is open. */
  hardware?: { items: Hardware[]; focus: boolean; accent?: boolean };
  /** Load or direction arrows in the tour's accent, growing in from their foot. */
  arrows?: { id: string; from: Vec3; to: Vec3 }[];
  /** The parts see-through (an outline and a fifth of their fill), so what is inside or behind them shows. */
  ghost?: boolean;
}

// ---------------------------------------------------------------------------------------------- callouts
export type Icon = 'brief' | 'size' | 'mass' | 'com' | 'subsystems' | 'room' | 'rail' | 'box' | 'gap' | 'part'
  | 'next' | 'order' | 'search' | 'score' | 'move' | 'variants' | 'check' | 'unchecked' | 'bom' | 'source' | 'eval' | 'warn';
/** Where a callout's leader ends. A point marked xray is drawn over the model (a measure label, the centre of mass), so
 * the stage does not hide its leader when parts stand in front of it. */
export type Anchor = { kind: 'point'; p: Vec3; xray?: boolean } | { kind: 'part'; id: string; xray?: boolean } | { kind: 'none' };
export interface CalloutValue { key: string; value: string; unit?: string; swatch?: string; pattern?: 'solid' | 'hatch' | 'outline' | 'dotted' }
export interface Callout {
  id: string; icon: Icon;
  /** Sentence case; the screen uppercases it with CSS so screen readers read words. */
  title: string;
  /** At most one short line, always shown on the model (a few words). */
  short?: string;
  /** The longer explanation: shown on hover or focus of the callout, and in full in the phone's list. */
  line?: string;
  value?: CalloutValue;
  anchor: Anchor;
  /** nTop's bare tag: the value row alone, no card. */
  bare?: boolean;
  status?: 'ok' | 'fail' | 'unproven' | 'unchecked';
  /** Show `line` on the model in full, not on hover (the packing step-through's one callout). */
  expanded?: boolean;
}
export interface Fact { icon: Icon; text: string; value?: string }
/** Who decided what a step shows: a deterministic rule, a language model, you, the parts catalog, or a simplified
 * stand-in. One quiet mark style for all of them; the sentence says which rule or source, one hover away. */
export type WhoKind = 'rule' | 'model' | 'you' | 'catalog' | 'simplified';
export interface Who { kind: WhoKind; text: string }
export interface NumberRow { label: string; measured: string; limit?: string; status?: 'ok' | 'fail' | 'unproven' | 'na'; rule?: string; bar?: { value: number; limit: number } }
/** One source: a plain sentence, and the code names (functions, events, files) on their own mono line. */
export interface SourceRow { what: string; from: string; code?: string }

export interface StepView {
  key: StepKey; index: number; name: string;
  /** Frames the scrub moves through in this step (parts placed, improvements); 1 for a still step. */
  frames: number;
  frameLabel: string | null;
  answer: string;
  sentence: string;
  /** The recorded account of how this was done (step 4, the packer's own placing sentence), shown under the sentence. */
  how?: string | null;
  callouts: Callout[];
  /** Who decided this step, as one or two quiet marks under the step label. */
  who: Who[];
  facts: Fact[];
  numbers: NumberRow[];
  sources: SourceRow[];
  cli: string[];
  scene: Scene;
  /** A plain notice drawn on the stage (no recorded steps, a live run not there yet). */
  notice: { title: string; line: string } | null;
  /** Search replay chart data (step 5). */
  chart: { points: { evals: number; cv: number; g: number | null; index: number }[]; evalsTotal: number; current: number } | null;
}

// ---------------------------------------------------------------------------------------------- formatting
const mm = (x: number, d = 1) => `${+x.toFixed(d)}`;
const kgs = (x: number) => x.toFixed(3);
const thousands = (n: number) => Math.round(n).toLocaleString('en-US');
const ORDINAL = ['first', 'second', 'third', 'fourth', 'fifth', 'sixth', 'seventh', 'eighth', 'ninth', 'tenth', 'eleventh', 'twelfth'];
export const ordinal = (i: number) => ORDINAL[i] ?? `number ${i + 1}`;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const lowerFirst = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);
const joinAnd = (xs: string[]) => (xs.length <= 1 ? xs.join('') : `${xs.slice(0, -1).join(', ')} and ${xs[xs.length - 1]}`);
const plural = (n: number, w: string, ws = `${w}s`) => `${n} ${n === 1 ? w : ws}`;

/** Why a part is in the run, in the story's words. */
export function whyHere(p: RunPart): string {
  if (p.source === 'builder') return "Added by V3's Builder";
  if (p.source === 'default') return "V4's default frame";
  if (p.source === 'proposed') return 'Added by the proposer';
  if (p.source === 'user') return 'Your STL';
  return 'From your brief';
}
/** One plain line for why: the chip's tip where there is one. */
export const whyLine = (p: RunPart) => sourceChip(p)?.tip ?? 'The brief names this part.';

// ---------------------------------------------------------------------------------------------- inputs
export interface StoryInput {
  view: RunView;
  vid: string | null;
  steps: StepsLoad;
  /** The brief's own words when the screen could match them to the run (by its sha256). */
  briefWords: { title: string | null; summary: string | null; how: string } | null;
  reducedMotion?: boolean;
}

interface Ctx {
  view: RunView; v: VariantRecord; env: Envelope; parts: RunPart[]; packed: RunPart[];
  final: Map<string, Box>; bench: Map<string, Box>; steps: StepsLoad; reduced: boolean;
  briefWords: StoryInput['briefWords'];
}

const chk = (v: VariantRecord, name: string): CheckResult | undefined => v.checks.find((c) => c.check === name);
const num = (x: unknown): number | null => (typeof x === 'number' && Number.isFinite(x) ? x : null);

function context(inp: StoryInput): Ctx | null {
  const vv = inp.vid ? inp.view.variants[inp.vid] : undefined;
  if (!vv) return null;
  const v = vv.record; const parts = vv.parts;
  // The envelope's source in words, without the V3 module name it was read from.
  const env = { ...vv.envelope, source: plainWords(vv.envelope.source ?? '') };
  const packed = parts.filter((p) => p.role === 'packed');
  const final = new Map<string, Box>(v.placements.map((p) => [p.part_id, { min: p.world_min_mm, max: p.world_max_mm }]));
  const benchIn = packed.map((p) => {
    const f = final.get(p.part_id);
    return { id: p.part_id, size: f ? dims(f) : p.dimensions_mm, sub: p.subsystem, mass: p.mass_kg };
  });
  return {
    view: inp.view, v, env, parts, packed, final, bench: benchBoxes(benchIn, env), steps: inp.steps,
    reduced: !!inp.reducedMotion, briefWords: inp.briefWords,
  };
}

const baseScene = (c: Ctx, over: Partial<Scene>): Scene => ({
  boxes: [], envelope: 'frame', space: { mayUse: false, mustKeep: false, mustAvoid: false }, measures: [], labels: [],
  com: null, comLimit: null, fit: 'frame', turn: false, dark: false, travelS: c.reduced ? 0 : 0.4, ghosts: [],
  moveFrom: null, comTone: 'ink', ...over,
});

const sub = (c: Ctx, id: string) => c.parts.find((p) => p.part_id === id)?.subsystem ?? null;
/** The served STL of a part with imported CAD (a user STL part), for a live run; null draws the simplified box. */
export function stlUrl(view: RunView, p: RunPart | undefined): string | null {
  if (!p || p.shape !== 'cad' || view.source.kind !== 'live') return null;
  return `/api/v4/files/runs/${encodeURIComponent(view.runId)}/parts/${encodeURIComponent(p.part_id)}.stl`;
}
const look = (c: Ctx, id: string, orient: number | undefined) => {
  const p = c.parts.find((x) => x.part_id === id);
  return { sub: sub(c, id), orient, stl: stlUrl(c.view, p), kind: partKind(p) };
};
const finalOrient = (c: Ctx, id: string) => c.v.placements.find((p) => p.part_id === id)?.orient;
const benchBox = (c: Ctx, id: string): SceneBox | null => {
  const b = c.bench.get(id);
  return b ? { id, ...b, ...look(c, id, finalOrient(c, id)), state: 'bench', edge: 'solid' } : null;
};
const placedBox = (c: Ctx, id: string, b: Box | null | undefined, state: BoxState = 'placed', orient?: number): SceneBox | null =>
  (b ? { id, min: b.min, max: b.max, ...look(c, id, orient ?? finalOrient(c, id)), state, edge: 'solid' } : null);
const finalBoxes = (c: Ctx) => c.v.placements.map((p) => placedBox(c, p.part_id, c.final.get(p.part_id), 'placed', p.orient)!).filter(Boolean);
/** The packed parts the packer could not place, drawn faint beside the frame (as step 5 does), so a left-out part is
 * seen and named rather than missing from the picture. */
const leftOutBoxes = (c: Ctx): SceneBox[] => c.packed.filter((p) => !c.final.has(p.part_id))
  .map((p) => benchBox(c, p.part_id)).filter((b): b is SceneBox => !!b).map((b) => ({ ...b, state: 'left_out' as const }));
const massOf = (c: Ctx, id: string) => c.parts.find((p) => p.part_id === id)?.mass_kg ?? 0;
const name = (c: Ctx, id: string) => partName(c.parts, id);
/** A custom container (a plain box, never a CubeSat): no frame, rails or CDS box. */
const isBox = (c: Ctx) => !!c.env.container;
/** What the parts go in, in words: the frame of a CubeSat, or the user's container. */
const holder = (c: Ctx) => (isBox(c) ? 'container' : 'frame');
/** The variants that pass, in rank order (the run's rows are ranked certified first). */
const certifiedRows = (c: Ctx) => c.view.rows.filter((r) => r.certified);
/** How many rows tie with the first one on everything the ranking compares before the variant id (contract.rank_key:
 * verdict, checks passed, fill), so their order is only by id. */
export function tiedFirst(rows: { certified: boolean; checks_passed: number; fill_pct?: number | null }[]): number {
  if (!rows.length) return 0;
  const k = (r: typeof rows[number]) => `${r.certified}|${r.checks_passed}|${r.fill_pct ?? -1}`;
  return rows.slice(1).filter((r) => k(r) === k(rows[0])).length;
}
/** What a step builder returns: everything but the step's name, place and who decided it (whoFor). */
type Body = Omit<StepView, 'key' | 'index' | 'name' | 'who'>;
/** A variant the packer has not finished yet (a live run): it has no layout and no recorded steps yet. */
const packingNow = (c: Ctx) => c.v.status === 'packing' || c.v.status === 'queued';
/** Steps 4 and 5 while the variant on the stage is still packing: what is happening now, never a stale or empty
 * result shown as current. */
function stillPacking(c: Ctx, what: 'placing' | 'search'): Body {
  const queued = c.v.status === 'queued';
  return {
    frames: 1, frameLabel: null,
    answer: queued ? `${variantName(c.v, c.view.rows)} is waiting for a free worker.` : `${variantName(c.v, c.view.rows)} is packing now.`,
    sentence: what === 'placing'
      ? 'The packer is placing the parts and searching for better layouts. The order it placed them in appears here when it finishes.'
      : `The search runs for up to ${thousands(c.v.budget_evals)} evaluations. Each better layout it finds appears here when it finishes.`,
    callouts: [], facts: [{ icon: 'search', text: 'Packer', value: variantName(c.v, c.view.rows) }, { icon: 'eval', text: 'Evaluation budget', value: thousands(c.v.budget_evals) }],
    numbers: [], sources: [{ what: 'What is on screen', from: 'The parts waiting beside the ' + holder(c) + '. The run is live, and this page follows it.' }],
    cli: [`v4/t2s4 get-run ${c.view.runId} --json`],
    scene: baseScene(c, { fit: 'bench', boxes: c.packed.map((p) => benchBox(c, p.part_id)).filter((b): b is SceneBox => !!b) }),
    notice: null, chart: null,
  };
}
/** A check's result in two or three plain words, for the short line under a callout's title. */
const shortWord = (cr: CheckResult, proposed: boolean) => {
  if (cr.passed) return 'Passes';
  if (LAYOUT_FREE.has(cr.check)) return 'Fails for any layout';
  const k = proofOf(cr, proposed)?.kind;
  return k === 'proven' ? 'Fails for any layout' : k === 'not_found' ? 'Fails in this layout' : 'Fails';
};
/** A check's state on the model: passes, fails (proven, or a check that depends only on the parts, so every layout of
 * them fails it), or fails in this layout only (the search found none, which proves nothing about other layouts). */
const checkState = (cr: CheckResult, proposed: boolean): 'ok' | 'fail' | 'unproven' => {
  if (cr.passed) return 'ok';
  if (LAYOUT_FREE.has(cr.check)) return 'fail';
  return proofOf(cr, proposed)?.kind === 'not_found' ? 'unproven' : 'fail';
};
/** The run is still going: what it has not finished yet must never read as its result. */
const runLive = (c: Ctx) => c.view.status === 'running' || c.view.status === 'queued';
/** The variants of a live run that have no verdict yet. */
const stillOpen = (c: Ctx) => c.view.rows.filter((r) => r.status === 'packing' || r.status === 'queued' || r.verdict === 'not_checked_yet').length;
/** The centre-of-mass box in words. */
const boxName = (c: Ctx) => (isBox(c) ? "the brief's centre-of-mass box" : 'the CDS box');
/** A check that measured nothing for this layout (applies: false): shown as Does not apply, never as a pass. */
const na = (cr: CheckResult) => cr.applies === false;

// ---------------------------------------------------------------------------------------------- step builders
function stepBrief(c: Ctx): Body {
  const [ex, ey, ez] = c.env.envelope_mm; const [hx, hy, hz] = [ex / 2, ey / 2, ez / 2];
  const mass = chk(c.v, 'max_mass_kg'); const com = chk(c.v, 'com_offset_max_mm'); const subs = chk(c.v, 'required_subsystems');
  const massLimit = num(mass?.limit) ?? c.v.metrics?.mass_limit_kg ?? null;
  const comLimit = num(com?.limit);
  const subList = typeof subs?.limit === 'string' ? subs.limit.split(',').map((s) => s.trim()).filter(Boolean) : [];
  const o = 14; // measure lines sit this far outside the frame
  const words = c.briefWords;
  const answer = words?.summary ? `“${words.summary}”` : words?.title ? `“${words.title}”` : c.view.title;
  return {
    frames: 1, frameLabel: null,
    answer,
    sentence: 'The brief sets four limits that every layout has to meet.',
    callouts: [
      isBox(c)
        ? { id: 'size', icon: 'size', title: 'Container', bare: true, anchor: { kind: 'point', p: [-hx, -hy, hz] }, value: { key: 'Inside', value: c.env.envelope_mm.map((x) => mm(x, 0)).join(' × '), unit: 'mm' } }
        : { id: 'size', icon: 'size', title: 'Size', bare: true, anchor: { kind: 'point', p: [-hx, -hy, hz] }, value: { key: 'Size', value: c.env.form_factor } },
      { id: 'mass', icon: 'mass', title: 'Mass limit', bare: true, anchor: { kind: 'point', p: [hx, -hy, -hz] }, value: { key: 'Mass limit', value: massLimit != null ? massLimit.toFixed(2) : 'not set', unit: massLimit != null ? 'kg' : undefined } },
      { id: 'com', icon: 'com', title: 'Centre of mass within', bare: true, anchor: { kind: 'point', p: [0, 0, 0] }, line: comLimit != null ? `The centre of mass of the packed parts must lie within ${mm(comLimit)} mm of the ${isBox(c) ? 'container' : 'envelope'} centre, the dashed ring.` : undefined, value: { key: 'Centre of mass within', value: comLimit != null ? mm(comLimit) : 'not set', unit: comLimit != null ? 'mm' : undefined } },
      { id: 'subs', icon: 'subsystems', title: 'Required subsystems', bare: true, anchor: { kind: 'point', p: [hx, hy, hz * 0.45] }, value: { key: 'Required subsystems', value: String(subList.length || '0') } },
    ],
    facts: [
      { icon: 'size', text: isBox(c) ? `${c.env.container?.name ?? 'Your container'}, ${mm(ex)} by ${mm(ey)} by ${mm(ez)} mm inside, a plain box, not a CubeSat` : `${c.env.form_factor} frame, ${mm(ex)} by ${mm(ey)} by ${mm(ez)} mm` },
      { icon: 'mass', text: massLimit != null ? `At most ${massLimit.toFixed(2)} kg in all` : 'No mass limit in the brief' },
      { icon: 'subsystems', text: subList.length ? `Needs ${joinAnd(subList.map((s) => lowerFirst(subLabel(s))).filter((s, i, a) => a.indexOf(s) === i))}` : 'No required subsystems listed' },
    ],
    numbers: [
      isBox(c)
        ? { label: 'Container', measured: `${mm(ex)} × ${mm(ey)} × ${mm(ez)} mm inside`, rule: "Your container's inside size, from the brief. It is a plain box, so no CubeSat rule applies." }
        : { label: 'Envelope', measured: `${mm(ex)} × ${mm(ey)} × ${mm(ez)} mm`, rule: `CubeSat ${c.env.form_factor} rail envelope, ${c.env.source}.` },
      ...(massLimit != null ? [{ label: 'Mass limit', measured: `${massLimit.toFixed(2)} kg`, rule: isBox(c) ? "Packed parts and external hardware together, at catalog masses. The container's own mass is not counted." : 'Packed parts, external hardware and the frame together, at catalog masses.' }] : []),
      ...(comLimit != null ? [{ label: 'Centre of mass limit', measured: `${mm(comLimit)} mm from the centre`, rule: `The centre of mass of the packed parts must lie within this distance of the ${isBox(c) ? 'container' : 'envelope'} centre.` }] : []),
      ...(subList.length ? [{ label: 'Required subsystems', measured: String(subList.length), rule: fmtVal(subs?.limit ?? null, 'subsystems') }] : []),
    ],
    sources: [
      { what: 'The mission words', from: words ? words.how : 'The V4 API does not serve the brief text, and no brief file in this repo matched the run.' },
      { what: 'The limits', from: "The brief's constraints, as the certifier read them for this variant's checks." },
      { what: isBox(c) ? 'The container' : 'The envelope', from: c.env.source },
    ],
    cli: [`v4/t2s4 get-run ${c.view.runId} --json`],
    scene: baseScene(c, {
      envelope: 'edges', comLimit,
      measures: [
        { id: 'mx', from: [-hx, -hy - o, -hz], to: [hx, -hy - o, -hz], label: `${mm(ex)} mm`, tone: 'ink' },
        { id: 'my', from: [hx + o, -hy, -hz], to: [hx + o, hy, -hz], label: `${mm(ey)} mm`, tone: 'ink' },
        { id: 'mz', from: [-hx - o, -hy - o, -hz], to: [-hx - o, -hy - o, hz], label: `${mm(ez)} mm`, tone: 'ink' },
      ],
    }),
    notice: null, chart: null,
  };
}

function stepSpace(c: Ctx): Body {
  const [ex, ey, ez] = c.env.envelope_mm; const [hx, hy, hz] = [ex / 2, ey / 2, ez / 2];
  const room = roomMm(c.env); const cb = c.env.com_box_mm; const box = isBox(c);
  const wc = c.env.wall_clearance_mm; const pc = c.env.part_clearance_mm;
  const cbText = cb ? `±${mm(cb[0], 0)} / ±${mm(cb[1], 0)} / ±${mm(cb[2], 0)}` : '';
  const callouts: Callout[] = [
    { id: 'room', icon: 'room', title: 'Room', line: box ? 'Inside your container, less the wall clearance.' : 'Inside the walls and the wall clearance.', anchor: { kind: 'point', p: [-room[0] / 2, -room[1] / 2, room[2] / 2 - Math.min(30, room[2] / 4)] }, value: { key: 'Room', value: mm(room[0]), unit: 'mm', swatch: SPACE.mayUse, pattern: 'dotted' } },
    ...(box ? [] : [{ id: 'rails', icon: 'rail' as Icon, title: 'Rails', line: 'Four corner rails the parts must keep off.', anchor: { kind: 'point', p: [hx - RAIL_MM / 2, -hy + RAIL_MM / 2, hz * 0.55] } as Anchor, value: { key: 'Rail', value: `${mm(RAIL_MM)} × ${mm(RAIL_MM)}`, unit: 'mm', swatch: SPACE.mustAvoid, pattern: 'hatch' as const } }]),
    ...(cb ? [{ id: 'combox', icon: 'box' as Icon, title: 'Centre of mass box', line: box ? "The brief's own box for the centre of mass." : 'This is a second, stricter rule from the CubeSat spec (CDS Rev 14.1).', anchor: { kind: 'point', p: [cb[0], -cb[1], cb[2]] } as Anchor, value: { key: 'Box', value: cbText, unit: 'mm', swatch: SPACE.mustKeep, pattern: 'outline' as const } }] : []),
    { id: 'gap', icon: 'gap', title: 'Clearances', line: `Parts keep ${mm(pc)} mm apart and ${mm(wc)} mm off the ${box ? 'inside faces' : 'walls'}.`, anchor: { kind: 'none' }, value: { key: 'Part gap', value: mm(pc), unit: 'mm' } },
  ];
  const sentence = box
    ? (cb ? 'The tan box is the room the parts may use, and blue is the box the centre of mass must stay inside. A plain container has no rails to avoid.'
      : 'The tan box is the room the parts may use. A plain container has no rails to avoid, and the brief gives no centre-of-mass box.')
    : 'The tan box is the room the parts may use, hatched is what they must avoid, and blue is the box the centre of mass must stay inside.';
  return {
    frames: 1, frameLabel: null,
    answer: box ? `Parts may use your container, ${mm(room[0])} by ${mm(room[1])} by ${mm(room[2])} mm inside the wall clearance.`
      : `Parts may use a room ${mm(room[0])} by ${mm(room[1])} mm across, the length of the frame.`,
    sentence,
    callouts,
    facts: [
      { icon: 'room', text: box ? 'May use, the room inside your container' : 'May use, the room inside the frame', value: `${mm(room[0])} × ${mm(room[1])}${box ? ` × ${mm(room[2])}` : ''} mm` },
      ...(box ? [] : [{ icon: 'rail' as Icon, text: 'Must avoid, the four corner rails', value: `${mm(RAIL_MM)} mm square` }]),
      ...(cb ? [{ icon: 'box' as Icon, text: box ? "Must keep, the centre of mass inside the brief's box" : 'Must keep, the centre of mass inside the CDS box', value: `${cbText} mm` }] : []),
      ...(box && !cb ? [{ icon: 'box' as Icon, text: 'No centre-of-mass box, the brief gives none' }] : []),
    ],
    numbers: [
      { label: 'Room across', measured: `${mm(room[0])} mm`, rule: box ? `${mm(ex)} mm inside, less ${mm(wc)} mm wall clearance on each side.` : `${mm(ex)} mm envelope, less ${WALL_MM} mm walls and ${mm(wc)} mm wall clearance on each side.` },
      { label: 'Wall clearance', measured: `${mm(wc)} mm` },
      { label: 'Gap between parts', measured: `${mm(pc)} mm`, rule: 'The certifier proves every packed part at least this far from every other part.' },
      ...(cb ? [{ label: 'Centre of mass box', measured: `${mm(cb[0] * 2, 0)} × ${mm(cb[1] * 2, 0)} × ${mm(cb[2] * 2, 0)} mm`, rule: box ? "The brief's centre-of-mass box, centred in the container." : 'CDS Rev 14.1 centre-of-mass box, centred in the envelope.' }] : []),
    ],
    sources: box ? [
      { what: 'The container', from: c.env.source },
      { what: 'Walls and rails', from: 'A plain box has no CubeSat frame, rails or harness channel. Parts are checked against its inside faces only.' },
      { what: 'Clearances', from: `The certifier rules, ${mm(pc)} mm between parts and ${mm(wc)} mm from the inside faces.` },
    ] : [
      { what: 'Envelope and centre of mass box', from: c.env.source },
      { what: 'Walls and rails', from: "The frame is V3's model, with 2 mm walls and solid 8.5 mm corner rails. It is an assumption, applied to every size.", code: 't2s.core.formfactor' },
      { what: 'Clearances', from: 'The certifier rules, 2.2 mm between parts and 1.2 mm from the walls, rails, harness channel and bracket reserves.' },
    ],
    cli: [`v4/t2s4 variant ${c.view.runId} ${c.v.variant_id} --json`],
    scene: baseScene(c, { space: { mayUse: true, mustKeep: !!cb, mustAvoid: !box } }),
    notice: null, chart: null,
  };
}

function stepParts(c: Ctx): Body {
  const groups = new Map<string, RunPart[]>();
  for (const p of c.packed) { const k = subLabel(p.subsystem); groups.set(k, [...(groups.get(k) ?? []), p]); }
  const heavy = [...groups.entries()].map(([label, ps]) => ({ label, ps: [...ps].sort((a, b) => (b.mass_kg ?? 0) - (a.mass_kg ?? 0)) }))
    .sort((a, b) => (b.ps[0].mass_kg ?? 0) - (a.ps[0].mass_kg ?? 0));
  const total = c.v.metrics?.mass_kg ?? c.parts.reduce((s, p) => s + (p.mass_kg ?? 0), 0);
  const nUnits = c.parts.length;
  const external = c.parts.filter((p) => p.role === 'external');
  const frame = c.parts.find((p) => p.role === 'frame');
  return {
    frames: 1, frameLabel: null,
    answer: `${plural(nUnits, 'part')}, ${kgs(total)} kg.`,
    sentence: "Each part is here because the brief, V3's Builder, your STL or the proposer asked for it.",
    callouts: heavy.slice(0, 4).map((g) => {
      const p = g.ps[0];
      return {
        id: `part-${p.part_id}`, icon: 'part' as Icon, title: g.ps.length > 1 ? `${g.label}, ${g.ps.length} parts` : p.name,
        short: whyHere(p),
        line: `${whyHere(p)}. ${g.label}.`,
        anchor: { kind: 'part', id: p.part_id } as Anchor,
        value: { key: 'Mass', value: p.mass_kg != null ? kgs(g.ps.reduce((s, x) => s + (x.mass_kg ?? 0), 0)) : 'unpublished', unit: p.mass_kg != null ? 'kg' : undefined, swatch: paperSub(p.subsystem) },
      };
    }),
    facts: [
      { icon: 'part', text: `${plural(c.packed.length, 'part')} packed inside the ${holder(c)}` },
      { icon: 'brief', text: external.length ? `${plural(external.length, 'part')} outside it, ${external.map((p) => p.name).join(', ')}` : `Nothing mounted outside the ${holder(c)}` },
      { icon: 'size', text: isBox(c) ? 'No frame, your container is a plain box' : frame ? `The frame, ${frame.name}, ${whyHere(frame).toLowerCase()}` : 'No frame part listed' },
    ],
    numbers: [
      { label: 'Total mass', measured: `${kgs(total)} kg`, rule: isBox(c) ? "Packed parts and external hardware, at catalog masses. The container's own mass is not counted." : 'Packed parts, external hardware and the frame, at catalog masses.' },
      ...(c.v.metrics ? [
        { label: 'Packed', measured: `${kgs(c.v.metrics.mass_packed_kg)} kg` },
        { label: 'External', measured: `${kgs(c.v.metrics.mass_external_kg)} kg` },
        ...(isBox(c) ? [] : [{ label: 'Frame', measured: `${kgs(c.v.metrics.mass_frame_kg)} kg` }]),
      ] : []),
    ],
    sources: [
      { what: 'Masses and sizes', from: 'The Builder catalog, each with the source recorded on the part (Parts tab).' },
      { what: 'Why each part is here', from: "The run records why each part is here, from the brief, V3's Builder, your STL or the proposer.", code: 'parts.chosen event' },
      ...(c.parts.some((p) => p.shape === 'idealized_box') ? [{ what: 'Shapes', from: c.parts.some((p) => p.shape === 'cad') ? 'Parts with no imported CAD are boxes of their catalog size (IDEALIZED, simplified shape). Your STL parts are drawn from their own mesh.' : 'Parts with no imported CAD are boxes of their catalog size (IDEALIZED, simplified shape).' }] : []),
    ],
    cli: [`v4/t2s4 variant ${c.view.runId} ${c.v.variant_id} --json`],
    scene: baseScene(c, {
      fit: 'bench', travelS: c.reduced ? 0 : 0.5,
      boxes: c.packed.map((p) => benchBox(c, p.part_id)).filter((b): b is SceneBox => !!b),
    }),
    notice: null, chart: null,
  };
}

const noStepsNotice = (c: Ctx, what: string): StepView['notice'] => ({
  title: 'This run has no recorded steps',
  line: `${c.steps.kind === 'none' ? `${c.steps.reason} ` : ''}${what}`,
});

function stepPlacing(c: Ctx, frame: number): Body {
  const cli = [`v4/t2s4 steps ${c.view.runId} ${c.v.variant_id} --json`, `GET /api/v4/runs/${c.view.runId}/variants/${c.v.variant_id}/steps`];
  if (packingNow(c)) return stillPacking(c, 'placing');
  if (!hasSteps(c.steps)) {
    const loading = c.steps.kind === 'loading';
    return {
      frames: 1, frameLabel: null,
      answer: loading ? 'Loading the recorded steps.' : 'No recorded placing order for this layout.',
      sentence: loading ? 'The final layout shows until they arrive.' : 'The final layout is shown instead, with every part already in place.',
      callouts: [], facts: [{ icon: 'order', text: 'Placing order not recorded' }],
      numbers: [], sources: [{ what: 'What is on screen', from: 'The final layout from get_variant, not a replay.' }], cli,
      scene: baseScene(c, { fit: 'bench', boxes: finalBoxes(c) }),
      notice: loading ? null : noStepsNotice(c, 'Showing the final layout instead.'), chart: null,
    };
  }
  const s = c.steps.steps.placement;
  const n = s.frames.length;
  const k = Math.max(0, Math.min(n - 1, frame));
  const boxes: SceneBox[] = [];
  // where the decoder put each part when it went in (before any centre-of-mass shift), as the recorded facts give it
  const poseOf = (id: string) => { const f = s.frames.find((x) => x.part_id === id); return f ? (f.why ? decodedBox(f) : poseBox(f.pose, c.parts.find((p) => p.part_id === id))) : null; };
  s.frames.forEach((f, i) => {
    const b = i < k ? placedBox(c, f.part_id, poseOf(f.part_id), 'placed', f.pose.orient)
      : i === k ? placedBox(c, f.part_id, poseOf(f.part_id), 'moving', f.pose.orient) : benchBox(c, f.part_id);
    if (b) boxes.push(b);
  });
  // Packed parts the order leaves out (it should name them all) wait on the bench, so nothing vanishes.
  for (const p of c.packed) if (!s.order.includes(p.part_id)) { const b = benchBox(c, p.part_id); if (b) boxes.push({ ...b, state: 'left_out' }); }
  const cur = s.frames[k];
  const placedMass = s.frames.slice(0, k + 1).reduce((m, f) => m + massOf(c, f.part_id), 0);
  const next = s.frames[k + 1];
  const curBox = poseOf(cur.part_id);
  const first = c.v.variant_id === c.view.rows[0]?.variant_id;
  const sentence = s.is_decoder_order
    ? 'Parts go in one at a time, in the order the packer recorded.'
    : 'This is a display order; the packer did not record its sequence.';
  const curMass = c.parts.find((p) => p.part_id === cur.part_id)?.mass_kg;
  return {
    frames: n, frameLabel: `part ${k + 1} of ${n}`,
    answer: `How ${first ? 'the first-ranked' : 'this'} layout is built, one part at a time.`,
    sentence,
    how: humanize(s.how, c.parts),
    callouts: [
      { id: 'placing', icon: 'part', title: name(c, cur.part_id), short: `${cap(ordinal(k))} of ${n}`, line: cur.why ? `${cap(ordinal(k))} of ${n}. ${cur.why.sentence}` : placingLine(c, k, n, cur.note, curBox), expanded: !!cur.why, anchor: { kind: 'part', id: cur.part_id }, value: { key: 'Mass', value: curMass != null ? kgs(curMass) : 'unpublished', unit: curMass != null ? 'kg' : undefined, swatch: paperSub(sub(c, cur.part_id)) } },
      { id: 'mass', icon: 'mass', title: 'Mass placed', line: 'Catalog masses of the parts in so far.', anchor: { kind: 'none' }, value: { key: 'Mass', value: kgs(placedMass), unit: 'kg' } },
      next
        ? { id: 'next', icon: 'next', title: 'Next', short: name(c, next.part_id), line: `${name(c, next.part_id)} goes in ${ordinal(k + 1)}.`, anchor: { kind: 'part', id: next.part_id } }
        : { id: 'next', icon: 'check', title: 'All in', short: s.shift ? 'Then the centre-of-mass shift' : 'The final layout', line: s.shift ? `Every part in the order is placed. ${s.shift.sentence} The next step shows the layout after it.` : 'Every part in the order is placed. This is the final layout.', anchor: { kind: 'none' } },
    ],
    facts: [
      { icon: 'order', text: 'Order', value: s.is_decoder_order ? 'recorded' : 'display order' },
      { icon: 'search', text: 'Packer', value: variantName(c.v, c.view.rows) },
    ],
    numbers: s.frames.map((f, i) => {
      const b = poseOf(f.part_id);
      return { label: `${i + 1}. ${name(c, f.part_id)}`, measured: b ? `centre at ${centre(b).map((x) => mm(x)).join(', ')} mm` : 'no pose', rule: f.note ? humanize(f.note, c.parts) : undefined };
    }),
    sources: [
      { what: 'Placing order', from: humanize(s.how, c.parts) },
      ...(s.rule ? [{ what: 'Why each part went there', from: s.rule }] : []),
      { what: 'On screen now', from: `Recorded frame ${k + 1} of ${n} (part ${k + 1}). The travel between the bench and the ${holder(c)} is drawn for the eye; only the end pose is recorded.${s.shift ? ' Each part is drawn where the packer put it, before the centre-of-mass shift.' : ''}` },
    ],
    cli,
    scene: baseScene(c, { fit: 'bench', boxes }),
    notice: null, chart: null,
  };
}

/** Where a wall is in the story's isometric view (looking along (1, -1, 1), z up). */
const WALL_WORDS: Record<string, string> = {
  '-y': 'near left wall', '+x': 'near right wall', '+y': 'far right wall', '-x': 'far left wall', '-z': 'bottom end', '+z': 'top end',
};
/** One plain line for a part going in, from its recorded note and pose: which wall, how high, held or not. */
function placingLine(c: Ctx, k: number, n: number, note: string, b: Box | null): string {
  const head = `${cap(ordinal(k))} of ${n}.`;
  const ez = c.env.envelope_mm[2];
  const zc = b ? centre(b)[2] : 0;
  const h = holder(c);
  const height = !b ? '' : zc < -ez / 6 ? `low in the ${h}` : zc > ez / 6 ? `high in the ${h}` : `halfway up the ${h}`;
  if (/PC\/104 stack/.test(note)) return `${head} It goes in with the PC/104 stack${height ? `, ${height}` : ''}.`;
  const wall = /fixed to the ([+-][xyz]) wall/.exec(note)?.[1];
  const unheld = /no bracket can hold it/.test(note);
  if (wall && WALL_WORDS[wall]) return `${head} It goes against the ${WALL_WORDS[wall]}${height ? `, ${height}` : ''}, where a bracket can hold it.`;
  if (unheld) return `${head} It goes in ${height || `the ${h}`}, though no bracket can hold it there.`;
  return `${head} It goes in ${height || `the ${h}`}.`;
}

function stepSearch(c: Ctx, frame: number): Body {
  const cli = [`v4/t2s4 steps ${c.view.runId} ${c.v.variant_id} --json`, `GET /api/v4/runs/${c.view.runId}/variants/${c.v.variant_id}/steps`];
  if (packingNow(c)) return stillPacking(c, 'search');
  if (!hasSteps(c.steps) || !c.steps.steps.search.improvements.length) {
    const loading = c.steps.kind === 'loading';
    const used = c.v.evals_used;
    return {
      frames: 1, frameLabel: null,
      answer: loading ? 'Loading the recorded search.' : used != null ? `The search used ${thousands(used)} evaluations.` : `The search had a budget of ${thousands(c.v.budget_evals)} evaluations.`,
      sentence: loading ? 'The final layout shows until it arrives.' : 'Its better layouts along the way were not recorded, so only the layout it ended on is shown.',
      callouts: [], facts: [used != null ? { icon: 'eval', text: 'Evaluations used', value: thousands(used) } : { icon: 'eval', text: 'Evaluation budget', value: thousands(c.v.budget_evals) }],
      numbers: [{ label: 'Evaluations used', measured: used != null ? thousands(used) : 'not recorded', limit: thousands(c.v.budget_evals) }],
      sources: [{ what: 'What is on screen', from: 'The final layout from get_variant, not a replay.' }], cli,
      scene: baseScene(c, { boxes: finalBoxes(c) }),
      notice: loading ? null : noStepsNotice(c, 'Showing the layout the search ended on instead.'), chart: null,
    };
  }
  const s = c.steps.steps.search;
  const n = s.improvements.length;
  const k = Math.max(0, Math.min(n - 1, frame));
  const imp = s.improvements[k];
  const prev = k > 0 ? s.improvements[k - 1] : null;
  const boxes = improvementSceneBoxes(c, imp);
  const box = (id: string, pose: StepPose | undefined) => (pose ? poseBox(pose, c.parts.find((p) => p.part_id === id)) : null);
  // The part that moved most since the last recorded frame.
  let mover: { id: string; d: number; from: Box } | null = null;
  if (prev) {
    for (const id of imp.placed) {
      const a = box(id, prev.poses[id]); const b = box(id, imp.poses[id]);
      if (!a || !b) continue;
      const ca = centre(a); const cb = centre(b);
      const d = Math.hypot(ca[0] - cb[0], ca[1] - cb[1], ca[2] - cb[2]);
      if (!mover || d > mover.d) mover = { id, d, from: a };
    }
  }
  const leftOut = c.packed.length - imp.placed.filter((id) => c.packed.some((p) => p.part_id === id)).length;
  const label = `improvement ${imp.index} of ${s.recorded}`;
  const scoreText = imp.score.g == null ? 'not computed' : imp.score.g.toPrecision(4);
  const broken = imp.score.cv > 0;
  const last = k === n - 1;
  // The last frame is the final layout, which step 7 checks: its centre of mass is said in the certifier's numbers.
  const why = last ? lastFrameReason(c, brokenReason(imp.note)) : brokenReason(imp.note);
  const impLine = k === 0 ? 'The first layout the search tried.'
    : broken ? 'It breaks the rules by less than the frame before.'
      : !prev || prev.score.cv > 0 ? 'The first layout that breaks no rule.'
        : imp.score.g != null && prev.score.g != null ? `The score drops by ${fmtDelta(prev.score.g - imp.score.g)}.` : 'A better layout than the one before.';
  const sentence = k === 0
    ? (s.recorded <= 1
      ? `The search starts from the first layout it tried${broken ? ', which still breaks a rule' : ''}. It found none better, so this is the layout you just saw built.`
      : `The search starts from the first layout it tried${broken ? ', which still breaks a rule' : ''}. Each frame after it is a better layout, until it reaches the layout you just saw built.`)
    : last ? 'This last improvement is the layout you saw built, part by part, in the step before.'
      : s.dropped
        ? `Each frame is a better layout the search recorded; ${s.dropped} of the ${s.recorded} are left out of this replay to keep it short.`
        : 'Each frame is a better layout the search recorded, and every one is shown.';
  return {
    frames: n, frameLabel: label,
    // The first frame is the first layout tried, not a better one, so it is not counted as one.
    answer: s.recorded <= 1 ? 'No better layout after the first one tried.' : `${plural(s.recorded - 1, 'better layout')} after the first one tried.`,
    sentence,
    callouts: ([
      { id: 'imp', icon: 'search', title: cap(label), short: impLine.length <= 44 ? impLine.replace(/\.$/, '') : undefined, line: impLine, anchor: { kind: 'none' }, value: { key: 'Evaluation', value: thousands(imp.evals) } },
      { id: 'score', icon: 'score', title: 'Score', short: broken ? 'Still breaks a rule' : 'Breaks no rule', line: broken ? (why ? `It still breaks a rule, because ${why}.` : `The search's own estimate still counts a rule broken, a violation total of ${+imp.score.cv.toFixed(3)}.`) : 'It breaks no rule, so the lower score wins.', anchor: { kind: 'none' }, ...(broken ? {} : { value: { key: 'Lower is better', value: scoreText } }) },
      ...(mover && mover.d > 0.05
        ? [{ id: 'mover', icon: 'move' as Icon, title: name(c, mover.id), short: `Moved ${mm(mover.d)} mm`, line: `Moved ${mm(mover.d)} mm since the last frame.`, anchor: { kind: 'part', id: mover.id, xray: true } as Anchor }]
        : []),
      ...(leftOut > 0 && !(mover && mover.d > 0.05) ? [{ id: 'left', icon: 'part' as Icon, title: 'Not placed yet', short: `${plural(leftOut, 'part')} beside the ${holder(c)}`, line: `${plural(leftOut, 'part')} still beside the ${holder(c)} in this layout.`, anchor: { kind: 'none' } as Anchor }] : []),
    ] as Callout[]).slice(0, 4),
    facts: [
      { icon: 'eval', text: 'Evaluations spent', value: thousands(s.evals_total) },
      { icon: 'score', text: 'Shown in this replay', value: `${s.kept} of ${s.recorded}` },
      { icon: 'search', text: 'Packer', value: variantName(c.v, c.view.rows) },
    ],
    numbers: [
      { label: 'On screen', measured: `${cap(label)}, at evaluation ${thousands(imp.evals)}` },
      { label: 'Rule violation total', measured: String(+imp.score.cv.toFixed(3)), rule: isBox(c) ? "The search's own count of what this layout breaks in a plain box, such as parts left out, added up. Zero is none. Step 7 has the certifier's measurements." : "The search's own total of parts left out, parts no bracket can hold, overflow past the end plate and the centre of mass outside the CDS box, from its own mass estimates. Zero is none. Step 7 has the certifier's measurements." },
      { label: 'Score (lower is better)', measured: scoreText, rule: "The preset's weighted score. It decides between layouts that break no rule." },
      { label: 'Evaluations spent', measured: thousands(s.evals_total), limit: c.steps.steps.budget_evals != null ? thousands(c.steps.steps.budget_evals) : undefined },
    ],
    sources: [
      { what: 'Improvements', from: humanize(s.how, c.parts) },
      { what: 'On screen now', from: `Recorded ${label}. Moves between frames are drawn for the eye; each frame's poses are recorded.` },
    ],
    cli,
    scene: baseScene(c, {
      fit: leftOut > 0 ? 'bench' : 'frame', travelS: c.reduced ? 0 : 0.3,
      // One thing moves at a time: the part that moved most is outlined for a moment, with no ghosts or arrows.
      boxes: mover && mover.d > 0.05 ? boxes.map((b) => (b.id === mover!.id ? { ...b, flash: true } : b)) : boxes,
    }),
    notice: null,
    chart: { points: s.improvements.map((x) => ({ evals: x.evals, cv: x.score.cv, g: x.score.g, index: x.index })), evalsTotal: s.evals_total, current: k },
  };
}

/** Why a recorded layout still breaks a rule, from its note ("It still has the centre of mass 24.2 mm outside the CDS
 * box."), as the end of "It still breaks a rule, because ...". */
export function brokenReason(note: string): string | null {
  const m = /It still has (.+?)\.(?:\s|$)/.exec(note);
  if (!m) return null;
  return m[1].replace(/\bthe centre of mass (\d)/, 'the centre of mass sits $1')
    .replace(/(\d+) parts? left out/, (_m, k: string) => `${k} ${k === '1' ? 'part is' : 'parts are'} left out`)
    .replace(/(\d+) parts? no bracket can hold/, (_m, k: string) => `no bracket can hold ${k} ${k === '1' ? 'part' : 'parts'}`)
    .replace(/(\d+(?:\.\d+)?) mm past the end plate/, 'parts reach $1 mm past the end plate');
}
const COM_CLAUSE = /the centre of mass sits \d+(?:\.\d+)? mm outside (?:the CDS box|the brief's centre-of-mass box)(?: along [xyz])?(?: by the search's own estimate, all axes added)?/;
/** The reason the last recorded frame still breaks a rule, with its centre-of-mass clause taken from the certifier's
 * check of the same layout (step 7), never from the search's own estimate; null when nothing is left. */
function lastFrameReason(c: Ctx, why: string | null): string | null {
  if (!why || !COM_CLAUSE.test(why)) return why;
  const st = (cr: CheckResult) => checkState(cr, c.v.packer === 'proposed');
  const g = failGroups(c, st).find((x) => x.comBox);
  if (g?.comBox) return why.replace(COM_CLAUSE, `the centre of mass sits ${mm(g.comBox.outside)} mm outside ${isBox(c) ? "the brief's centre-of-mass box" : 'the CDS box'} along ${'xyz'[g.comBox.axis]}`);
  const rest = why.replace(COM_CLAUSE, '').replace(/^(?:, | and )|(?:, | and )$/g, '').replace(/, and |  +/g, ' and ').trim();
  return rest || null;
}
/** An absolute score change as a plain decimal, never a percentage or an exponent: 0.0000056. */
export function fmtDelta(d: number): string {
  const a = Math.abs(d);
  if (!(a > 0)) return '0';
  const places = Math.min(12, Math.max(4, 1 - Math.floor(Math.log10(a))));
  return a.toFixed(places).replace(/0+$/, '').replace(/\.$/, '');
}

/** The boxes of one recorded improvement: placed parts at their recorded poses, the rest faint beside the frame. */
function improvementSceneBoxes(c: Ctx, imp: SearchImprovement): SceneBox[] {
  const out: SceneBox[] = [];
  for (const p of c.packed) {
    const pose = imp.poses[p.part_id];
    const b = imp.placed.includes(p.part_id) && pose ? placedBox(c, p.part_id, poseBox(pose, p), 'placed', pose.orient) : null;
    if (b) out.push(b); else { const w = benchBox(c, p.part_id); if (w) out.push({ ...w, state: 'left_out' }); }
  }
  return out;
}
/** The same, for any variant of the run (the step 6 replay). Null when the variant has no view. */
export function improvementBoxes(inp: StoryInput, vid: string, imp: SearchImprovement | null): SceneBox[] | null {
  const c = context({ ...inp, vid });
  if (!c) return null;
  return imp ? improvementSceneBoxes(c, imp) : c.packed.map((p) => benchBox(c, p.part_id)).filter((b): b is SceneBox => !!b).map((b) => ({ ...b, state: 'left_out' as const }));
}

/** The packers in words: V4 is the new one, V1 the baseline. */
export const packersText = (packers: string[]) => joinAnd([...new Set(packers)].sort((a, b) => b.localeCompare(a)).map((p) => (p === 'proposed' ? 'a proposed layout' : `the ${packerKind(p)} packer`)));

function stepVariants(c: Ctx): Body {
  const rows = c.view.rows;
  const nCert = rows.filter((r) => r.certified).length;
  const v = c.v; const m = v.metrics;
  return {
    frames: 1, frameLabel: null,
    answer: `${nCert} of ${plural(rows.length, 'variant')} ${nCert === 1 ? 'is' : 'are'} certified.`,
    sentence: "Every packer's recorded search replays on one evaluation clock. Pick a layout to watch it large; the rest of the story then tells that one.",
    callouts: [],
    facts: [
      { icon: 'variants', text: 'On the stage', value: variantName(v, c.view.rows) },
      { icon: 'check', text: 'Its verdict', value: v.certified ? 'Certified' : `Not certified, ${v.checks_passed} of ${v.checks_total} checks pass` },
      ...(m?.com_offset_mm != null ? [{ icon: 'com' as Icon, text: 'Centre of mass off centre', value: `${mm(m.com_offset_mm, 1)} mm` }] : []),
      { icon: 'search', text: 'Packers', value: packersText(rows.map((r) => r.packer)) },
    ],
    numbers: rows.map((r) => ({ label: variantName(r, c.view.rows), measured: `${r.checks_passed} of ${r.checks_total} checks${r.fill_pct != null ? `, ${r.fill_pct.toFixed(1)} % fill` : ''}${r.com_offset_mm != null ? `, ${mm(r.com_offset_mm, 1)} mm off centre` : ''}`, status: r.certified ? 'ok' : 'fail' })),
    sources: [
      { what: 'Ranking', from: 'Certified layouts rank first, then the ones with more checks passed, then the fuller ones.', code: 'compare_variants' },
      { what: 'The replay', from: "Each tile and the large model show the packer's recorded improvements at the same evaluation count. Moves between them are drawn for the eye." },
    ],
    cli: [`v4/t2s4 compare ${c.view.runId} --json`, `v4/t2s4 steps ${c.view.runId} ${v.variant_id} --json`],
    scene: baseScene(c, { boxes: finalBoxes(c), travelS: c.reduced ? 0 : 0.25 }),
    notice: null, chart: null,
  };
}

function pairBox(c: Ctx, id: string): Box | null { return c.final.get(id) ?? null; }

/** A failed check, or several failing for the same measured reason (the centre of mass outside the CDS box fails both
 * the layout check and the engineering rules), in the story's words. */
export interface FailGroup {
  checks: string[]; title: string; line: string;
  /** The end of "This layout ...": "fails the CDS centre-of-mass box by 5.1 mm along x". */
  short: string;
  status: 'fail' | 'unproven';
  /** At least one check in the group carries a proof that no layout of these parts can pass. */
  proven: boolean;
  /** For a centre-of-mass box failure: the axis and how far outside, mm. */
  comBox?: { axis: number; outside: number };
  /** For parts the packer could not place: the first of them, drawn beside the frame. */
  leftOut?: string;
}
const groupWord = (g: FailGroup) => (g.proven ? 'Fails for any layout' : g.status === 'unproven' ? 'Fails in this layout' : 'Fails');
function failGroups(c: Ctx, status: (cr: CheckResult) => 'ok' | 'fail' | 'unproven'): FailGroup[] {
  const v = c.v;
  const groups = new Map<string, { crs: CheckResult[] }>();
  for (const cr of v.checks.filter((x) => !x.passed)) {
    const f = failureFor(v, cr.check);
    const key = f ? `${f.measured}|${f.limit}|${f.unit}|${f.hint?.axis ?? ''}|${f.hint?.mm ?? ''}` : `s|${cr.sentence}`;
    groups.set(key, { crs: [...(groups.get(key)?.crs ?? []), cr] });
  }
  return [...groups.values()].map(({ crs }) => {
    const cr = crs[0];
    const f = failureFor(v, cr.check);
    const st = crs.some((x) => status(x) === 'fail') ? 'fail' : 'unproven';
    const proven = crs.some((x) => proofOf(x, v.packer === 'proposed')?.kind === 'proven' || LAYOUT_FREE.has(x.check));
    const isCom = /CDS box|centre-of-mass box/.test(cr.sentence) && f && f.unit === 'mm' && typeof f.measured === 'number' && typeof f.limit === 'number' && f.hint?.axis;
    if (isCom && f) {
      const axisL = f.hint!.axis!.slice(1);
      const outside = f.hint!.mm != null ? f.hint!.mm : (f.measured as number) - (f.limit as number);
      return {
        checks: crs.map((x) => x.check), title: 'Centre of mass box', status: st as FailGroup['status'], proven,
        line: `This layout's centre of mass sits ${mm(f.measured as number)} mm off centre along ${axisL}, ${mm(outside)} mm outside the ±${mm(f.limit as number, 0)} mm box.`,
        short: `fails ${isBox(c) ? "the brief's" : 'the CDS'} centre-of-mass box by ${mm(outside)} mm along ${axisL}`,
        comBox: { axis: 'xyz'.indexOf(axisL), outside },
      };
    }
    // Parts the packer could not place: named, never only "fails placing every part".
    if (f && f.unit === 'parts' && failureKind(v, f) === 'unplaced' && f.parts.length) {
      const names = joinAnd([...new Set(f.parts)].map((id) => name(c, id)));
      const one = f.parts.length === 1;
      return {
        checks: crs.map((x) => x.check), title: one ? 'Part not placed' : 'Parts not placed', status: st as FailGroup['status'], proven,
        line: `The packer could not place ${names}, so ${one ? 'it waits' : 'they wait'} beside the ${holder(c)}.`,
        short: `leaves out ${names}`, leftOut: f.parts.find((id) => c.bench.has(id)),
      };
    }
    // The layout check's first sentence is its verdict word; the problem is in the sentences after it.
    const sentences = humanize(cr.sentence, c.parts).split(/(?<=\.)\s+/);
    const line = cr.check === 'layout_validated' && sentences.length > 1 ? sentences.slice(1).join(' ') : sentences.join(' ');
    return {
      checks: crs.map((x) => x.check), title: checkLabel(cr.check), status: st as FailGroup['status'], proven, line,
      short: `fails ${joinAnd(crs.map((x) => failPhrase(x.check)))}`,
    };
  });
}

function stepChecks(c: Ctx): Body {
  const v = c.v; const m = v.metrics;
  const boxes = finalBoxes(c);
  const measures: Measure[] = [];
  const bad = v.pairs.filter((p) => !p.ok);
  const unproven = new Set<string>(); const errored = new Set<string>(); const hatch = new Set<string>();
  for (const p of bad.slice(0, 4)) {
    const A = pairBox(c, p.a); const B = pairBox(c, p.b);
    if (!A || !B) continue;
    const [from, to] = facing(A, B);
    const isUnproven = p.level === 'INDETERMINATE';
    const overlap = p.level === 'OVERLAP';
    measures.push({ id: `${p.a}|${p.b}`, from, to, tone: isUnproven ? 'unproven' : 'err',
      label: overlap ? 'Overlap' : isUnproven ? `Not proven, needs ${mm(p.required_mm)} mm` : `${p.level === 'G4' ? '' : '≥ '}${mm(Math.max(0, p.gap_lb_mm), 1)} mm, needs ${mm(p.required_mm)}` });
    for (const id of [p.a, p.b]) { (isUnproven ? unproven : errored).add(id); if (overlap) hatch.add(id); }
  }
  // The smallest gap, drawn even when it passes, so the reader sees what the certifier measured. Its value is on the
  // callout card, so the line carries no label of its own over the parts.
  const pair = m?.min_clearance_pair;
  let gapAt: Vec3 | null = null;
  if (pair && pair.length === 2 && m?.min_clearance_mm != null && !bad.some((p) => (p.a === pair[0] && p.b === pair[1]) || (p.a === pair[1] && p.b === pair[0]))) {
    const A = pairBox(c, pair[0]); const B = pairBox(c, pair[1]);
    if (A && B) {
      const [from, to] = facing(A, B);
      measures.unshift({ id: 'smallest', from, to, tone: 'ink', label: `${m.min_clearance_exact ? '' : '≥ '}${mm(m.min_clearance_mm, 1)} mm`, onCard: true });
      gapAt = [(from[0] + to[0]) / 2, (from[1] + to[1]) / 2, (from[2] + to[2]) / 2];
    }
  }
  for (const b of boxes) {
    if (errored.has(b.id)) b.edge = 'error'; else if (unproven.has(b.id)) b.edge = 'dashed';
    if (hatch.has(b.id)) b.hatch = true;
  }
  const status = (cr: CheckResult) => checkState(cr, v.packer === 'proposed');
  const naChecks = v.checks.filter(na);
  const massC = chk(v, 'max_mass_kg'); const comC = chk(v, 'com_offset_max_mm'); const gapC = chk(v, 'min_clearance_mm');
  const massLimit = num(massC?.limit) ?? m?.mass_limit_kg ?? null;
  const nPass = v.checks_passed; const nTot = v.checks_total;
  const failed = v.checks.filter((x) => !x.passed);
  const groups = failGroups(c, status);
  const allPass = failed.length === 0 && nTot > 0;
  const comPoint = m?.com_mm ?? null;
  // The centre of mass outside the CDS box: a measure from the box face to the mark, along each axis it is outside on.
  const cb = c.env.com_box_mm;
  const comOut = comPoint && cb ? [0, 1, 2].filter((i) => Math.abs(comPoint[i]) > cb[i] + 1e-6) : [];
  const comGroup = groups.find((g) => g.comBox);
  for (const i of comOut) {
    const from = [...comPoint!] as Vec3; from[i] = Math.sign(comPoint![i]) * cb![i];
    measures.push({ id: `com-${i}`, from, to: comPoint!, tone: comGroup?.status === 'unproven' ? 'unproven' : 'err', label: `${mm(Math.abs(comPoint![i]) - cb![i])} mm outside`, onCard: true });
  }
  const anyUnproven = groups.some((g) => g.status === 'unproven');
  const anyProven = groups.some((g) => g.status === 'fail');
  const lvNow = chk(v, 'layout_validated') ? layoutVerdict(v, c.parts, boxName(c)) : null;
  // The brief's centre-of-mass distance has its own callout below (comBrief), so a group of only that check is not
  // repeated as a failure callout; the slot goes to the mass instead.
  const briefComOnly = (g: FailGroup) => g.checks.length === 1 && g.checks[0] === 'com_offset_max_mm' && !!comC && m?.com_offset_mm != null;
  const failCallouts: Callout[] = groups.filter((g) => !briefComOnly(g)).map((g, i) => ({
    id: `fail-${i}`, icon: 'check', title: g.title, short: groupWord(g), line: g.line, status: g.status,
    anchor: g.comBox && comPoint ? { kind: 'point', p: comPoint, xray: true }
      : g.leftOut ? { kind: 'part', id: g.leftOut } : { kind: 'none' },
    ...(g.comBox ? { value: { key: 'Outside by', value: mm(g.comBox.outside), unit: 'mm', swatch: SPACE.mustKeep, pattern: 'outline' as const } } : {}),
  }));
  const comBrief = comC && m?.com_offset_mm != null ? [{
    id: 'com', icon: 'com' as Icon, title: 'Centre of mass distance', short: shortWord(comC, v.packer === 'proposed'),
    line: comC.passed ? `Within the brief's ${fmtVal(comC.limit, 'mm')} of the centre.` : `More than the brief's ${fmtVal(comC.limit, 'mm')} from the centre.`,
    // When the CDS box fails, the box callout owns the mark; this one points nowhere so two leaders never share a point.
    anchor: !comGroup && comPoint ? { kind: 'point', p: comPoint, xray: true } as Anchor : { kind: 'none' } as Anchor,
    value: { key: 'Offset', value: mm(m.com_offset_mm, 1), unit: 'mm' }, status: status(comC),
  }] : [];
  const gapCallout = gapC || m?.min_clearance_mm != null ? [{ id: 'gap', icon: 'gap' as Icon, title: 'Smallest gap', short: gapC ? shortWord(gapC, v.packer === 'proposed') : undefined, line: pair ? `Between ${name(c, pair[0])} and ${name(c, pair[1])}.` : undefined, anchor: gapAt ? { kind: 'point', p: gapAt, xray: true } as Anchor : { kind: 'none' } as Anchor, value: { key: 'Gap', value: m?.min_clearance_mm != null ? `${m.min_clearance_exact ? '' : '≥ '}${mm(m.min_clearance_mm, 1)}` : '—', unit: 'mm' }, status: gapC ? status(gapC) : undefined }] : [];
  const massCallout = m ? [{ id: 'mass', icon: 'mass' as Icon, title: 'Mass', short: massC ? shortWord(massC, v.packer === 'proposed') : undefined, line: massLimit != null ? `Against a ${massLimit.toFixed(2)} kg limit.` : 'No mass limit set.', anchor: { kind: 'none' } as Anchor, value: { key: 'Mass', value: kgs(m.mass_kg), unit: 'kg' }, status: massC ? status(massC) : undefined }] : [];
  const lead = groups.length ? `This layout ${joinAnd(groups.map((g) => g.short))}.` : '';
  const certRows = certifiedRows(c);
  const open = stillOpen(c);
  const tail = !groups.length ? ''
    // The run's own verdict decides what can be said about other layouts: never "none passes" when one does.
    : certRows.length ? ` Another layout in this run passes every check, so this one is a miss by its search; ${variantName(certRows[0], c.view.rows)} passes.`
      // A live run has not finished: say how far it is, never a final word about the run.
      : runLive(c) && !(anyProven && !anyUnproven) ? ` No layout has passed so far; ${open ? `${plural(open, 'variant')} ${open === 1 ? 'is' : 'are'} still packing` : 'the run is still checking'}.`
      : anyUnproven && !anyProven ? ' No layout in this run passes, which does not prove none exists.'
        : anyProven && !anyUnproven ? ' No layout of these parts can pass, so no search can fix it.'
          : anyProven ? ' Some of this is proven for every layout of these parts; the rest only means this run found none.' : '';
  const nIdeal = c.packed.filter((p) => p.shape === 'idealized_box').length;
  const proved = m?.min_clearance_exact ? 'proved every gap exactly' : 'proved every gap as a lower bound';
  const shapes = nIdeal === 0 ? 'on each part\'s own shape' : nIdeal === c.packed.length ? 'on boxes of catalog size, which contain the real parts' : `on each part's shape, ${plural(nIdeal, 'part')} as boxes of catalog size`;
  const naLine = naChecks.length ? ` ${joinAnd(naChecks.map((x) => checkLabel(x.check)))} ${naChecks.length === 1 ? 'does' : 'do'} not apply here and ${naChecks.length === 1 ? 'is' : 'are'} not counted.` : '';
  return {
    frames: 1, frameLabel: null,
    answer: allPass ? `All ${nTot} checks pass.` : `${nPass} of ${nTot} checks pass.`,
    sentence: allPass
      ? `The certifier ${proved} ${shapes}. The masses are catalog and brief figures, not weighed.${naLine}`
      : `${lead}${tail}${naLine}`,
    callouts: [...failCallouts, ...gapCallout, ...comBrief, ...massCallout].slice(0, 4),
    facts: [
      ...(allPass
        ? [{ icon: 'gap' as Icon, text: 'Gaps measured', value: m?.min_clearance_exact ? 'exactly' : 'as proven lower bounds' }]
        // One row per cause, then the gaps on their own, so a layout that fails on its centre of mass never reads as
        // a layout whose parts do not clear.
        : [...groups.map((g) => ({ icon: 'warn' as Icon, text: g.title, value: groupWord(g) })),
          ...(lvNow && v.placements.length ? [{ icon: 'gap' as Icon, text: 'Every gap', value: CLEAR_WORD[lvNow.clear] }] : [])]),
      ...naChecks.map((x) => ({ icon: 'unchecked' as Icon, text: checkLabel(x.check), value: 'Does not apply, not counted' })),
    ],
    numbers: v.checks.map((cr) => {
      const f = failureFor(v, cr.check);
      const unit = f?.unit ?? cr.unit;
      const meas = f?.measured ?? cr.measured; const lim = f?.limit ?? cr.limit;
      const isMass = cr.check === 'max_mass_kg' && typeof meas === 'number' && typeof lim === 'number';
      const word = (x: unknown) => cap(String(x).toLowerCase());
      const words = typeof meas === 'string' && typeof lim === 'string' && unit === 'status';
      if (cr.check === 'layout_validated' && cr.unit === 'status') return { label: checkLabel(cr.check), status: status(cr), measured: layoutText(v, cr.passed, c.parts, boxName(c)), rule: humanize(cr.sentence, c.parts) };
      if (na(cr)) return { label: checkLabel(cr.check), status: 'na' as const, measured: 'Does not apply', rule: `${humanize(cr.sentence, c.parts)} It is not counted in the ${nTot} checks.` };
      return {
        label: checkLabel(cr.check), status: status(cr),
        measured: words ? (meas === lim ? word(meas) : `${word(meas)}, needs ${word(lim)}`) : fmtVal(meas ?? null, unit),
        limit: words ? undefined : fmtVal(lim ?? null, unit),
        rule: humanize(cr.sentence, c.parts), ...(isMass ? { bar: { value: meas as number, limit: lim as number } } : {}),
      };
    }),
    sources: [
      { what: 'The checks', from: isBox(c) ? "One certify gate checks every layout, with V3's collision ladder G0 to G4 and the brief's limits. No CubeSat frame rule applies to a plain box." : "One certify gate checks every layout, with V3's collision ladder G0 to G4, V3's frame model and the brief's limits.", code: 'certify_layout' },
      { what: 'Gaps', from: m?.min_clearance_exact ? 'Measured exactly (G4).' : 'Certified lower bounds. The true gap is at least this big.' },
      { what: 'Masses', from: 'Catalog figures, or the mass you gave for your own STL part. Nothing is weighed.' },
      isBox(c)
        ? { what: 'Centre of mass', from: cb ? "The brief limits the distance from the centre, and its own box is tested by the engineering rules check. The CubeSat box does not apply." : "The brief limits the distance from the centre. It gives no box, so the engineering rules check does not apply and is not counted." }
        : { what: 'Two centre-of-mass rules', from: 'The brief limits the distance from the centre. The CubeSat spec (CDS Rev 14.1) adds a box, which the layout check and the engineering rules test.' },
      { what: 'For any layout, or this one', from: 'Fails for any layout means it is proven that no layout of these parts can pass. Fails in this layout means this layout fails, which does not prove that every layout would.' },
    ],
    cli: [`v4/t2s4 certify ${c.view.runId} ${v.variant_id} --json`],
    scene: baseScene(c, {
      boxes: [...boxes, ...leftOutBoxes(c)], fit: leftOutBoxes(c).length ? 'bench' : 'frame',
      measures, com: comPoint, space: { mayUse: false, mustKeep: true, mustAvoid: false },
      comTone: comGroup ? (comGroup.status === 'unproven' ? 'unproven' : 'err') : 'ink',
    }),
    notice: null, chart: null,
  };
}

function stepResult(c: Ctx): Body {
  const v = c.v;
  const certified = v.certified;
  const box = isBox(c);
  const nc = c.view.notCheckedYet.map((x) => humanize(x, c.parts));
  const total = v.metrics?.mass_kg ?? null;
  const status = (cr: CheckResult) => checkState(cr, v.packer === 'proposed');
  const groups = certified ? [] : failGroups(c, status);
  const failLine = groups.length ? `This layout ${groups[0].short}${groups.length > 1 ? `, and ${plural(groups.length - 1, 'other problem')}` : ''}.` : 'It is not certified.';
  const nLines = v.bom.length || c.parts.length;
  const rows = c.view.rows;
  const rank = rows.findIndex((r) => r.variant_id === v.variant_id);
  const certRows = certifiedRows(c);
  const naChecks = v.checks.filter(na);
  const naLine = naChecks.length ? ` ${joinAnd(naChecks.map((x) => checkLabel(x.check)))} ${naChecks.length === 1 ? 'does' : 'do'} not apply here and ${naChecks.length === 1 ? 'is' : 'are'} not counted.` : '';
  // Where this layout stands in the run, from the run's own ranking and verdict: never "closest" or "best" unless it is.
  const standing = certified
    ? `${variantName(v, c.view.rows)} is a conceptual layout that passes every check${box ? ' for a plain box. It is not a CubeSat certification' : ''}.`
    : certRows.length
      ? `${variantName(v, c.view.rows)} is not certified, but this run has ${plural(certRows.length, 'certified layout')}; ${variantName(certRows[0], c.view.rows)} is ranked first.`
      : runLive(c)
        ? `${variantName(v, c.view.rows)} is not certified, and no layout has passed so far; ${stillOpen(c) ? `${plural(stillOpen(c), 'variant')} ${stillOpen(c) === 1 ? 'is' : 'are'} still packing` : 'the run is still checking'}.`
      : rank === 0
        ? `${variantName(v, c.view.rows)} is ranked first of the ${plural(rows.length, 'layout')} this run made, and none of them is certified.`
        : `${variantName(v, c.view.rows)} is ranked ${rank + 1} of ${rows.length}, and no layout in this run is certified.`;
  const lv = chk(v, 'layout_validated');
  return {
    frames: 1, frameLabel: null,
    answer: certified ? `Certified, ${v.checks_passed} of ${v.checks_total} checks.` : `Not certified, ${v.checks_passed} of ${v.checks_total} checks.`,
    sentence: certified
      ? `${standing}${naLine} What is not checked yet is listed below.`
      : `${standing} ${failLine}`,
    callouts: [
      { id: 'verdict', icon: 'check', title: certified ? 'Certified' : 'Not certified', line: certified ? (box ? 'Every gap, the mass and the centre of mass pass, in your plain box.' : 'Every gap, the mass and the centre of mass pass.') : failLine, anchor: { kind: 'none' }, status: certified ? 'ok' : 'fail' },
      { id: 'bom', icon: 'bom', title: 'Bill of materials', line: c.parts.some((p) => p.source === 'user') ? `Catalog parts you can buy and your STL parts${box ? '' : ', and the frame'}.` : (box ? 'Catalog parts you can buy.' : 'Catalog parts you can buy, and the frame.'), anchor: { kind: 'none' }, value: { key: plural(nLines, 'line'), value: total != null ? kgs(total) : '—', unit: total != null ? 'kg' : undefined } },
    ],
    facts: [
      ...(lv && v.placements.length ? [{ icon: 'gap' as Icon, text: 'Every gap', value: lv.passed ? 'Proven clear' : CLEAR_WORD[layoutVerdict(v, c.parts, boxName(c)).clear] }] : []),
      ...(v.metrics ? [{ icon: 'size' as Icon, text: `Fill of the ${box ? 'container' : 'frame'}`, value: `${v.metrics.fill_pct.toFixed(1)} %` }] : []),
      ...naChecks.map((x) => ({ icon: 'unchecked' as Icon, text: checkLabel(x.check), value: 'Does not apply, not counted' })),
    ],
    numbers: [
      { label: 'Verdict', measured: certified ? (box ? 'Certified for a plain box' : 'Certified') : 'Not certified', status: certified ? 'ok' : 'fail' },
      { label: 'Checks', measured: `${v.checks_passed} of ${v.checks_total}${naChecks.length ? `, and ${naChecks.length} that ${naChecks.length === 1 ? 'does' : 'do'} not apply` : ''}` },
      ...(total != null ? [{ label: 'Mass', measured: `${kgs(total)} kg` }] : []),
      ...(v.metrics ? [{ label: 'Fill', measured: `${v.metrics.fill_pct.toFixed(1)} %` }] : []),
    ],
    sources: [
      { what: 'Verdict', from: "The same deterministic checks for every layout, never the proposer's word.", code: 'certify_layout' },
      ...(box ? [{ what: 'Container', from: 'A plain box from the brief. No CubeSat rule was checked, so this is not a CubeSat certification.' }] : []),
      { what: 'Not checked yet', from: (() => { const u = splitUnchecked(nc); return [u.short, ...u.more].filter(Boolean).join(' ') || 'Nothing listed.'; })() },
      { what: 'Claim', from: 'Conceptual design only, not flight-qualified.' },
    ],
    cli: [`v4/t2s4 bom ${c.view.runId} ${v.variant_id} --json`, `v4/t2s4 buildlog ${c.view.runId}`],
    scene: baseScene(c, { boxes: [...finalBoxes(c), ...leftOutBoxes(c)], fit: leftOutBoxes(c).length ? 'bench' : 'frame', turn: !c.reduced, com: null }),
    notice: null, chart: null,
  };
}

/** The "not checked yet" list split for the result screen: the short items as one line ("Loads and vibration,
 * thermal, power."), the longer notes (a custom container's, each a sentence) for a More disclosure, and whether the
 * run is a plain box. Items are joined with commas and one closing full stop, never ".,". */
export function splitUnchecked(items: string[]): { short: string; more: string[]; box: boolean } {
  const isNote = (x: string) => /[.!?]$/.test(x.trim()) || x.length > 60;
  const shortItems = items.filter((x) => !isNote(x));
  const more = items.filter(isNote).map((x) => x.trim());
  const short = shortItems.length ? `${shortItems.map((x, i) => (i ? x.charAt(0).toLowerCase() + x.slice(1) : x)).join(', ')}.` : '';
  return { short, more, box: more.some((x) => /custom container|plain box/.test(x)) };
}

/** Everything the story shows at one step and frame. Null when the run has no variant to tell yet. */
export function stepView(inp: StoryInput, step: number, frame = 0): StepView | null {
  const c = context(inp);
  if (!c) return null;
  const i = Math.max(0, Math.min(N_STEPS - 1, step));
  const key = STEPS[i].key;
  const body = key === 'brief' ? stepBrief(c) : key === 'space' ? stepSpace(c) : key === 'parts' ? stepParts(c)
    : key === 'placing' ? stepPlacing(c, frame) : key === 'search' ? stepSearch(c, frame) : key === 'variants' ? stepVariants(c)
      : key === 'checks' ? stepChecks(c) : stepResult(c);
  return { key, index: i, name: STEPS[i].name, who: whoFor(c, key), ...body };
}

/** Who decided each step, in one sentence each (the mark's hover text). A model's proposal is never shown as a rule. */
function whoFor(c: Ctx, key: StepKey): Who[] {
  const proposed = c.v.packer === 'proposed';
  const name = variantName(c.v, c.view.rows);
  const nBox = c.packed.filter((p) => p.shape === 'idealized_box').length;
  const simplified: Who[] = nBox ? [{ kind: 'simplified', text: nBox === c.packed.length ? 'Every part is drawn and checked as a box of its catalog size, which contains the real part.' : `${plural(nBox, 'part')} drawn and checked as boxes of catalog size.` }] : [];
  switch (key) {
    case 'brief': return [
      { kind: 'you', text: 'The mission words and the limits come from your brief.' },
      { kind: 'rule', text: isBox(c) ? "The container's inside size comes from your brief." : `The ${c.env.form_factor} envelope is the CubeSat rule, ${c.env.source}.` },
    ];
    case 'space': return [
      { kind: 'rule', text: isBox(c) ? 'The room is your container less the certifier\'s wall clearance.' : 'The room, rails and centre-of-mass box follow the CubeSat spec (CDS Rev 14.1) and the certifier\'s clearances.' },
      ...(isBox(c) ? [] : [{ kind: 'simplified' as WhoKind, text: "The frame is V3's model, with 2 mm walls and 8.5 mm corner rails, assumed for every size." }]),
    ];
    case 'parts': {
      const src = new Set(c.parts.map((p) => p.source));
      return [
        { kind: 'catalog', text: 'Masses and sizes come from the parts catalog, with the source on each part.' },
        ...(src.has('user') ? [{ kind: 'you' as WhoKind, text: 'You gave the STL parts and their masses.' }] : []),
        ...(src.has('proposed') ? [{ kind: 'model' as WhoKind, text: 'A language model proposed some parts. They are a proposal; the certifier still checks every one.' }] : []),
        ...simplified,
      ];
    }
    case 'placing': return proposed
      ? [{ kind: 'model', text: 'A language model proposed this layout. It is a proposal until the certifier checks it in step 7.' }]
      : [{ kind: 'rule', text: `The packer placed them by a fixed rule (the ${name}). The same try always gives the same layout.` }];
    case 'search': return proposed
      ? [{ kind: 'model', text: 'A language model proposed this layout; no search ran.' }]
      : [{ kind: 'rule', text: `The packer's search, a fixed algorithm (the ${name}), kept each layout that scored better than the last. The same try always gives the same layout.` }];
    case 'variants': return [{ kind: 'rule', text: 'The ranking rule puts certified layouts first, then more checks passed, then fuller. A tie goes by variant id.' }];
    case 'checks': return [{ kind: 'rule', text: 'One certify gate runs the same deterministic checks on every layout, never a model\'s word.' }, ...simplified];
    default: return [
      { kind: 'rule', text: 'The verdict is the certify gate\'s, never a model\'s word.' },
      { kind: 'catalog', text: 'The bill of materials lists catalog parts with their sources.' },
    ];
  }
}

/** Frames per step without building the whole view (playback needs only the counts). */
export function frameCounts(steps: StepsLoad): number[] {
  const ok = hasSteps(steps);
  return STEPS.map((s) => (s.key === 'placing' && ok ? Math.max(1, steps.steps.placement.frames.length)
    : s.key === 'search' && ok ? Math.max(1, steps.steps.search.improvements.length) : 1));
}

// ---------------------------------------------------------------------------------------------- step 6 side-by-side replay
/** Seconds the side-by-side search replay takes, and the evaluation it shows at a point of it: on a log scale, because
 * every packer finds most of its better layouts in its first few hundred evaluations. */
export const REPLAY_S = 6;
export const replayEvals = (p: number, budget: number) => (p >= 1 ? budget : Math.pow(Math.max(1, budget), Math.max(0, p)));

/** The recorded improvement a variant had reached by an evaluation count; null before its first. */
export function improvementAt(s: StepsLoad | undefined, evals: number) {
  if (!s || s.kind !== 'recorded' || !s.steps.available) return null;
  let cur = null;
  for (const imp of s.steps.search.improvements) { if (imp.evals <= evals + 1e-9) cur = imp; else break; }
  return cur ? { imp: cur, recorded: s.steps.search.recorded } : null;
}

// ---------------------------------------------------------------------------------------------- live runs
/** How many steps the run has reached, so a live run greys the tiles it has not reached. */
export function reachedSteps(view: RunView, vid: string | null): number {
  const ev = view.events;
  const has = (k: string) => ev.some((e) => e.kind === k);
  const v = vid ? view.variants[vid]?.record : undefined;
  if (view.status === 'done' || view.status === 'failed') return v ? N_STEPS : (has('brief.validated') ? 1 : 0);
  if (!has('brief.validated')) return 0;
  if (!v) return 1;
  if (v.status === 'packing' || v.status === 'queued') return 4;   // placing and searching now
  if (v.verdict === 'not_checked_yet') return 5;
  return 7;
}

// ---------------------------------------------------------------------------------------------- playback
export type Speed = 0.5 | 1 | 2;
export interface Play { step: number; frame: number; playing: boolean; speed: Speed }
export type PlayAction =
  | { type: 'next' } | { type: 'prev' } | { type: 'goto'; step: number; frame?: number } | { type: 'frame'; frame: number }
  | { type: 'tick' } | { type: 'toggle' } | { type: 'pause' } | { type: 'speed'; speed: Speed } | { type: 'first' } | { type: 'last' };

/** Milliseconds one frame stays on screen at 1x: a part travels 400 ms and holds 600 ms; a search frame 300 ms tween and
 * 500 ms hold; the variants 7 s (their side-by-side search replay takes 6 s); a still step 4 s. */
export function frameMs(step: number, speed: Speed): number {
  const key = STEPS[step]?.key;
  const base = key === 'placing' ? 1000 : key === 'search' ? 800 : key === 'variants' ? 7000 : 4000;
  return base / speed;
}

/** The one playback reducer. `counts` are the frames per step; `reach` the steps the run has reached (live runs). */
export function playReducer(s: Play, a: PlayAction, counts: number[], reach = N_STEPS): Play {
  const last = Math.max(0, Math.min(N_STEPS, reach) - 1);
  const clampStep = (x: number) => Math.max(0, Math.min(last, x));
  const clampFrame = (st: number, f: number) => Math.max(0, Math.min((counts[st] ?? 1) - 1, f));
  switch (a.type) {
    case 'next': return { ...s, step: clampStep(s.step + 1), frame: 0, playing: s.step + 1 <= last ? s.playing : false };
    case 'prev': return { ...s, step: clampStep(s.step - 1), frame: 0 };
    case 'first': return { ...s, step: 0, frame: 0, playing: false };
    case 'last': return { ...s, step: last, frame: clampFrame(last, (counts[last] ?? 1) - 1), playing: false };
    case 'goto': { const st = clampStep(a.step); return { ...s, step: st, frame: clampFrame(st, a.frame ?? 0) }; }
    case 'frame': return { ...s, frame: clampFrame(s.step, a.frame), playing: false };
    case 'toggle': {
      if (s.playing) return { ...s, playing: false };
      // Play from the start again once the story has ended.
      const atEnd = s.step === last && s.frame >= (counts[last] ?? 1) - 1;
      return atEnd && last === N_STEPS - 1 ? { ...s, step: 0, frame: 0, playing: true } : { ...s, playing: true };
    }
    case 'pause': return { ...s, playing: false };
    case 'speed': return { ...s, speed: a.speed };
    case 'tick': {
      if (!s.playing) return s;
      if (s.frame < (counts[s.step] ?? 1) - 1) return { ...s, frame: s.frame + 1 };
      if (s.step < last) return { ...s, step: s.step + 1, frame: 0 };
      return { ...s, playing: false };
    }
    default: return s;
  }
}

export const SPEEDS: Speed[] = [0.5, 1, 2];
export const nextSpeed = (s: Speed): Speed => SPEEDS[(SPEEDS.indexOf(s) + 1) % SPEEDS.length];

// ---------------------------------------------------------------------------------------------- deep links
/** &step=4&frame=3 (1-based in the URL, as people count). */
export function playFromSearch(search: string): { step: number; frame: number } {
  const q = new URLSearchParams(search);
  const st = Number(q.get('step')); const fr = Number(q.get('frame'));
  return { step: Number.isFinite(st) && st >= 1 ? Math.min(N_STEPS, Math.floor(st)) - 1 : 0, frame: Number.isFinite(fr) && fr >= 1 ? Math.floor(fr) - 1 : 0 };
}

// ---------------------------------------------------------------------------------------------- misc
/** The header's verdict words, which belong to the run: "Run certified" when at least one layout passes. */
export const runWord = (verdict: string, word: string) => (verdict === 'certified' ? 'Run certified' : word);
export const recordedAt = (view: RunView): string | null => view.events[0]?.ts ?? null;
/** "NOV 15, 2026" and "13:48:59" from an ISO time, in the time zone it was recorded in. */
export function stamp(ts: string | null): { date: string; time: string } | null {
  if (!ts) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})/.exec(ts);
  if (!m) return null;
  const mon = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][Number(m[2]) - 1];
  return { date: `${mon} ${Number(m[3])}, ${m[1]}`, time: `${m[4]}:${m[5]}:${m[6]}` };
}


// ---------------------------------------------------------------------------------------------- picks and pins
/** A callout for a part someone clicked on the model: what it is, its job, why it is here and how it is drawn. */
export function partCallout(inp: StoryInput, id: string): Callout | null {
  const vv = inp.vid ? inp.view.variants[inp.vid] : undefined;
  const p = vv?.parts.find((x) => x.part_id === id);
  if (!vv || !p) return null;
  const drawn = stlUrl(inp.view, p) ? 'Drawn from your STL.' : p.shape === 'cad' ? 'Drawn as its bounding box.' : 'Drawn as a simplified box.';
  return {
    id: `pick-${id}`, icon: 'part', title: partName(vv.parts, id),
    line: `${subLabel(p.subsystem)}. ${whyHere(p)}. ${drawn}`,
    anchor: { kind: 'part', id, xray: true },
    value: { key: 'Mass', value: p.mass_kg != null ? kgs(p.mass_kg) : 'unpublished', unit: p.mass_kg != null ? 'kg' : undefined, swatch: paperSub(p.subsystem) },
  };
}

/** Numbers for the callouts that point at the model, 1, 2, 3 from left to right as the isometric view shows them, so a
 * phone's pins and its list agree. Callouts that point nowhere get none. */
export function calloutNumbers(callouts: Callout[], boxes: SceneBox[]): Map<string, number> {
  const sx = (p: Vec3) => (p[0] + p[1]) / Math.SQRT2;
  const xs: { id: string; x: number }[] = [];
  for (const co of callouts) {
    if (co.anchor.kind === 'point') xs.push({ id: co.id, x: sx(co.anchor.p) });
    else if (co.anchor.kind === 'part') {
      const id = co.anchor.id;
      const b = boxes.find((x) => x.id === id);
      if (b) xs.push({ id: co.id, x: sx(centre(b)) });
    }
  }
  xs.sort((a, b) => a.x - b.x);
  return new Map(xs.map((x, i) => [x.id, i + 1]));
}
