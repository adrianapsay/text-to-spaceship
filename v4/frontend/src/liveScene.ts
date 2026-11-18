// What the live view's stage draws for one moment (pure, so it is tested without WebGL): the frame, the run's parts
// waiting beside it, the packer's best layout so far from steps.live.jsonl (the part that just moved outlined for a
// moment), or a finished layout, with at most three Arduino-style callouts on the model.
import type { RunView } from './data';
import type { LiveLine } from './activity';
import { layoutName, plainNote, verdictSentence } from './activity';
import type { Envelope, GetStepsOut, Hardware, PipelineItem, Placement, RunPart, Vec3 } from './types';
import { decodedBox, finalBox, isShiftStep, mm1, packCount, shortName, whySentence } from './packSteps';
import { benchBoxes, dims, partKind, stlUrl, type Box, type Callout, type Scene, type SceneBox } from './story';
import { partName, plainWords, subLabel } from './model';

/** A 3U CubeSat envelope (CDS Rev 14.1), drawn empty while the live view waits for an agent. */
export const DEFAULT_3U: Envelope = {
  form_factor: '3U', envelope_mm: [100, 100, 340.5], lo_mm: [-50, -50, -170.25], hi_mm: [50, 50, 170.25],
  com_box_mm: [20, 20, 70], wall_clearance_mm: 1.2, part_clearance_mm: 2.2, source: 'CDS Rev 14.1',
};

export type Phase = 'empty' | 'bench' | 'live' | 'final';
export interface LiveStage {
  env: Envelope; scene: Scene; callouts: Callout[];
  /** Simplified shapes are on the stage (parts with no mesh), and parts drawn from their own STL. */
  simplified: boolean; meshes: boolean;
  /** Subsystems on the stage, for the legend, one per label (comms and GNSS share one). */
  subs: (string | null)[];
  /** Mounts and the harness channel drawn with the layout, for the legend. */
  hardware?: { mounts: number; harness: boolean };
}

/** What the open stage says about things drawn on the model (pipeline items by key), for its callouts there. */
export interface StageNotes {
  bolts?: PipelineItem; cycles?: PipelineItem; radiation?: PipelineItem; harness?: PipelineItem; brackets?: PipelineItem;
}

const fmt = (x: number) => `${+x.toFixed(1)}`;
const kg = (x: number) => x.toFixed(3);

export function scene(over: Partial<Scene>): Scene {
  return {
    boxes: [], envelope: 'frame', space: { mayUse: false, mustKeep: false, mustAvoid: false }, measures: [], labels: [],
    com: null, comLimit: null, fit: 'frame', turn: false, dark: false, travelS: 0.45, ghosts: [], moveFrom: null, comTone: 'ink', ...over,
  };
}

/** What holds the parts, in words: "3U frame", or the brief's own container (never called a CubeSat). */
export function holderName(env: Envelope): string {
  if (env.container) return env.container.name ? env.container.name : 'Container';
  return `${env.form_factor} CubeSat frame`;
}

export function stageFor(o: {
  view: RunView | null; vid: string | null; phase: Phase; line?: LiveLine | null; reduced?: boolean;
  /** The packing step-through on a finished layout: its recorded steps and the step shown (packSteps.ts). */
  pack?: { steps: GetStepsOut; k: number } | null;
  /** The open stage when it is about what is drawn on the model: its callouts move to the mounts, the harness
   * channel, the battery and what is not checked yet. */
  focus?: 'verification' | 'build' | null;
  notes?: StageNotes;
}): LiveStage {
  const vv = o.vid && o.view ? o.view.variants[o.vid] : undefined;
  const anyV = o.view ? Object.values(o.view.variants)[0] : undefined;
  const env = vv?.envelope ?? anyV?.envelope ?? DEFAULT_3U;
  const parts: RunPart[] = vv?.parts ?? anyV?.parts ?? [];
  const packed = parts.filter((p) => p.role === 'packed');
  const reduced = !!o.reduced;
  const travelS = reduced ? 0 : 0.45;
  const h = env.envelope_mm.map((x) => x / 2) as Vec3;
  const corner: Vec3 = [h[0], -h[1], h[2]];
  const inside = (env.container ? env.container.inner_mm : env.envelope_mm).map(fmt).join(' × ');
  const view = o.view;

  const final = new Map<string, Placement>((vv?.record.placements ?? []).map((p) => [p.part_id, p]));
  const bench = benchBoxes(packed.map((p) => {
    const f = final.get(p.part_id);
    return { id: p.part_id, size: f ? dims({ min: f.world_min_mm, max: f.world_max_mm }) : p.dimensions_mm, sub: p.subsystem, mass: p.mass_kg };
  }), env);
  const look = (p: RunPart | undefined) => ({ sub: p?.subsystem ?? null, kind: partKind(p), stl: view ? stlUrl(view, p) : null });
  const byId = new Map(parts.map((p) => [p.part_id, p]));
  const benchBox = (id: string, state: SceneBox['state'] = 'bench'): SceneBox | null => {
    const b = bench.get(id); if (!b) return null;
    return { id, ...b, ...look(byId.get(id)), orient: final.get(id)?.orient, state, edge: 'solid' };
  };
  const placed = (pl: Placement, flash: boolean): SceneBox => ({
    id: pl.part_id, min: pl.world_min_mm, max: pl.world_max_mm, orient: pl.orient, ...look(byId.get(pl.part_id)), state: 'placed', edge: 'solid', flash,
  });
  const frameCallout = (over: Partial<Callout>): Callout => ({
    id: 'frame', icon: 'size', title: holderName(env), anchor: { kind: 'point', p: corner },
    short: env.container ? 'A plain box, not a CubeSat.' : 'Rails, end frames and 2 mm walls.',
    line: env.container ? `The brief's own container, ${inside} mm inside. CubeSat frame rules do not apply to it.` : `${inside} mm, the CubeSat rail envelope from ${plainWords(env.source || 'CDS Rev 14.1')}.`,
    ...over,
  });
  const benchFit = (boxes: SceneBox[]): Box[] | undefined => {
    const out = boxes.filter((b) => b.state === 'bench' || b.state === 'left_out');
    return out.length ? [...bench.values()] : undefined;
  };
  const out = (boxes: SceneBox[], callouts: Callout[], extra: Partial<Scene> = {}): LiveStage => ({
    env, callouts: callouts.slice(0, 3),
    scene: scene({ boxes, travelS, fitBoxes: benchFit(boxes), fit: benchFit(boxes) ? 'bench' : 'frame', ...extra }),
    simplified: boxes.some((b) => !b.stl), meshes: boxes.some((b) => !!b.stl), subs: [...new Map(boxes.map((b) => [subLabel(b.sub), b.sub])).values()],
    hardware: extra.hardware ? { mounts: extra.hardware.items.filter((h) => h.kind === 'mount').length,
      harness: extra.hardware.items.some((h) => h.kind === 'harness') } : undefined,
  });

  /** The packing step-through (Adrian's sketch, 2026-11-16): the parts already in where the packer put them, the one going
   * in now in the accent colour, lowered in from above the frame (the only thing that moves), the next parts off-frame
   * (the strip lists them), and one callout on it with the plain sentence. The camera stays fitted to the frame, so the
   * model is the focal point and never refits between steps. After the last part, the centre-of-mass shift moves
   * everything together. */
  function packStageOf(steps: GetStepsOut, k0: number): LiveStage {
    const frames = steps.placement.frames;
    const n = frames.length;
    const k = Math.max(0, Math.min(packCount(steps) - 1, k0));
    const shift = isShiftStep(steps, k);
    const inOrder = new Set(frames.map((f) => f.part_id));
    const boxes: SceneBox[] = [];
    const top = h[2];
    frames.forEach((f, i) => {
      if (!(shift || i <= k)) return;
      const b = shift ? finalBox(f) : decodedBox(f);
      const lit = !shift && i === k;
      const lift = top + 12 - b.min[2];
      boxes.push({
        id: f.part_id, min: b.min, max: b.max, orient: f.pose.orient, ...look(byId.get(f.part_id)), state: 'placed', edge: 'solid', lit,
        ...(lit ? { from: { min: [b.min[0], b.min[1], b.min[2] + lift], max: [b.max[0], b.max[1], b.max[2] + lift] } } : {}),
      });
    });
    // packed parts the order leaves out (the packer could not place them) wait faint beside the frame, named
    for (const p of packed) if (!inOrder.has(p.part_id)) { const b = benchBox(p.part_id, 'left_out'); if (b) boxes.push(b); }
    const leftOut = boxes.some((b) => b.state === 'left_out');
    const sh = steps.placement.shift;
    const callouts: Callout[] = [];
    if (shift && sh) {
      callouts.push({
        id: 'pack-shift', icon: 'move', title: 'Centre of mass', anchor: { kind: 'none' }, expanded: true,
        line: sh.sentence, value: { key: sh.mm > 0 ? 'Moved up' : 'Moved down', value: mm1(Math.abs(sh.mm)), unit: 'mm' },
      });
    } else {
      const f = frames[Math.min(k, n - 1)];
      callouts.push({
        id: `pack-${f.part_id}`, icon: 'part', title: shortName(partName(parts, f.part_id)), anchor: { kind: 'part', id: f.part_id, xray: true },
        expanded: true, line: whySentence(f, parts),
      });
    }
    return {
      env, callouts,
      scene: scene({ boxes, travelS: reduced ? 0 : 0.6, ...(leftOut ? { fitBoxes: [...bench.values()], fit: 'bench' as const } : { fit: 'frame' as const }) }),
      simplified: boxes.some((b) => !b.stl), meshes: boxes.some((b) => !!b.stl), subs: [...new Map(boxes.map((b) => [subLabel(b.sub), b.sub])).values()],
    };
  }

  if (o.phase === 'empty' || !packed.length) {
    return out([], [frameCallout({ short: 'Empty. Your agent’s parts go in here.', value: { key: 'Inside', value: inside, unit: 'mm' } })]);
  }

  if (o.phase === 'bench' || (o.phase === 'live' && !o.line)) {
    const boxes = packed.map((p) => benchBox(p.part_id)).filter((b): b is SceneBox => !!b);
    const first = boxes[0];
    return out(boxes, [
      frameCallout({ value: { key: 'Inside', value: inside, unit: 'mm' } }),
      ...(first ? [{
        id: 'waiting', icon: 'part' as const, title: 'Parts to pack', anchor: { kind: 'part' as const, id: first.id },
        short: `${packed.length} parts wait beside the ${env.container ? 'container' : 'frame'}.`,
        line: 'The parts chosen for the brief, at their catalog sizes. The packer places them next.',
      }] : []),
    ]);
  }

  if (o.phase === 'live' && o.line) {
    const l = o.line;
    const movedSet = new Set(l.moved.slice(0, 2));
    const inLayout = new Set(l.placements.map((p) => p.part_id));
    const boxes: SceneBox[] = [
      ...l.placements.map((p) => placed(p, movedSet.has(p.part_id))),
      ...packed.filter((p) => !inLayout.has(p.part_id)).map((p) => benchBox(p.part_id)).filter((b): b is SceneBox => !!b),
    ];
    const movedId = l.moved.find((id) => inLayout.has(id));
    const mp = movedId ? byId.get(movedId) : undefined;
    const pct = l.evals_budget > 0 ? Math.min(100, Math.round((l.evals / l.evals_budget) * 100)) : null;
    const callouts: Callout[] = [];
    if (movedId) {
      callouts.push({
        id: 'moved', icon: 'move', title: partName(parts, movedId), anchor: { kind: 'part', id: movedId, xray: true },
        short: l.k <= 1 ? 'Placed in the first layout.' : `Moved in improvement ${l.k}.`,
        line: plainNote(l), value: mp?.mass_kg != null ? { key: 'Mass', value: kg(mp.mass_kg), unit: 'kg' } : undefined,
      });
    }
    callouts.push(frameCallout({ short: `${l.placed} of ${l.total} parts inside.`, value: undefined }));
    if (pct != null) {
      callouts.push({
        id: 'search', icon: 'search', title: 'Search', anchor: { kind: 'none' },
        short: `${Math.round(l.evals).toLocaleString('en-US')} of ${Math.round(l.evals_budget).toLocaleString('en-US')} evaluations.`,
        line: 'Each evaluation decodes one candidate layout and scores it. A line appears here each time the best one improves.',
        value: { key: 'Budget used', value: String(pct), unit: '%' },
      });
    }
    return out(boxes, callouts);
  }

  if (o.phase === 'final' && o.pack && o.pack.steps.placement.frames.length) return packStageOf(o.pack.steps, o.pack.k);

  // final: the variant's own layout, as get_variant records it
  const rec = vv?.record;
  const boxes: SceneBox[] = [
    ...(rec?.placements ?? []).map((p) => placed(p, false)),
    ...packed.filter((p) => !final.has(p.part_id)).map((p) => benchBox(p.part_id, 'left_out')).filter((b): b is SceneBox => !!b),
  ];
  const callouts: Callout[] = [];
  if (rec && o.vid && view) {
    const ok = rec.checks_total > 0 && rec.checks_passed === rec.checks_total && rec.verdict === 'certified';
    const done = rec.verdict !== 'not_checked_yet';
    callouts.push(frameCallout({
      title: layoutName(o.vid, rec, view?.rows), status: done ? (ok ? 'ok' : 'fail') : 'unchecked',
      short: done ? `${rec.checks_passed} of ${rec.checks_total} checks pass.` : 'Not checked yet.',
      line: verdictSentence(view, o.vid) ?? undefined,
    }));
    if (rec.metrics) {
      callouts.push({
        id: 'mass', icon: 'mass', title: 'Packed mass', anchor: { kind: 'none' },
        short: `${rec.placements.length} parts inside, ${fmt(rec.metrics.fill_pct)}% of the room filled.`,
        line: 'Catalog masses of the packed parts. The frame and external hardware are left out of this number.',
        value: { key: 'Mass', value: kg(rec.metrics.mass_packed_kg), unit: 'kg' },
      });
    }
  }
  // The finished layout's mounts and harness channel, drawn with it; while Verification or Build is open, the callouts
  // move onto them (and onto the battery and what nothing checks yet), so the model shows what the sheet says.
  const hw = rec?.status === 'done' && vv?.hardware?.length ? { items: vv.hardware, focus: !!o.focus } : undefined;
  if (hw && o.focus) {
    const n = o.notes ?? {};
    const mounts = hw.items.filter((h) => h.kind === 'mount');
    const harness = hw.items.find((h) => h.kind === 'harness');
    const centre = (h: Hardware): Vec3 => [0, 1, 2].map((k) => (h.min_mm[k] + h.max_mm[k]) / 2) as Vec3;
    const named = (s?: string) => mounts.find((m) => s && partName(parts, m.part_id ?? '') && s.includes(partName(parts, m.part_id ?? '')));
    // the callout sits on the highest mount, clear of the legend under the model; its sentence names the part whose
    // screws carry the most
    const heavy = [...mounts].sort((a, b) => b.max_mm[2] - a.max_mm[2])[0] ?? named(n.bolts?.sentence);
    const fc: Callout[] = [];
    if (heavy) {
      const ok = n.bolts ? n.bolts.status === 'pass' : undefined;
      fc.push({
        id: 'mounts', icon: 'rail', title: 'Mounts', anchor: { kind: 'point', p: centre(heavy), xray: true },
        status: ok == null ? undefined : ok ? 'ok' : 'fail',
        short: `${mounts.length} ${mounts.length === 1 ? 'part bolts' : 'parts bolt'} to the walls with M3 screws.`,
        line: n.bolts?.sentence ?? (o.focus === 'build' ? n.brackets?.sentence : undefined) ?? 'M3 screws with 3 mm spacer washers; no bracket needs designing.',
        value: n.bolts && typeof n.bolts.value === 'number' ? { key: 'Margin', value: n.bolts.value.toFixed(2) } : undefined,
      });
    }
    if (o.focus === 'build' && harness) {
      fc.push({
        id: 'harness', icon: 'gap', title: 'Harness channel', anchor: { kind: 'point', p: centre(harness), xray: true }, status: 'unchecked',
        short: 'Kept free for the cables.',
        line: n.harness?.sentence ?? 'The cable routes, connectors and lengths are not designed yet.',
      });
    }
    if (o.focus === 'verification') {
      const battery = packed.find((p) => p.category === 'battery') ?? packed.find((p) => /battery/i.test(p.name));
      if (battery && final.has(battery.part_id)) {
        fc.push({
          id: 'cycles', icon: 'unchecked', title: shortName(battery.name), anchor: { kind: 'part', id: battery.part_id, xray: true }, status: 'unchecked',
          short: 'Charge cycles not checked yet.',
          line: n.cycles?.sentence ?? 'The battery charges and discharges about once an orbit; its rated cycle life is not published.',
          value: n.cycles && typeof n.cycles.value === 'number' ? { key: 'Cycles', value: Math.round(n.cycles.value).toLocaleString('en-US') } : undefined,
        });
      }
      fc.push({
        id: 'radiation', icon: 'unchecked', title: 'Radiation', anchor: { kind: 'none' }, status: 'unchecked',
        short: 'Not checked yet.',
        line: n.radiation?.sentence ?? 'Nothing checks the dose over the mission or the parts\u2019 radiation tolerance.',
      });
    }
    return out(boxes, fc, { hardware: hw });
  }
  // The certifier's centre of mass on the finished layout, with the box the CubeSat standard allows around the centre
  // (Must keep: blue, solid edge), as the story's check step draws it. A custom box has no such box.
  const com = rec?.status === 'done' && rec.placements.length ? rec.metrics?.com_mm ?? null : null;
  if (com) {
    const cb = env.container ? null : env.com_box_mm ?? null;
    const outside = cb ? [0, 1, 2].some((i) => Math.abs(com[i]) > cb[i] + 1e-6) : false;
    callouts.push({
      id: 'com', icon: 'com', title: 'Centre of mass', anchor: { kind: 'point', p: com, xray: true },
      status: cb ? (outside ? 'fail' : 'ok') : undefined,
      short: cb ? (outside ? 'Outside the CDS box.' : 'Inside the CDS box.') : 'Measured from the box centre.',
      line: cb
        ? `The certifier's centre of mass of the packed parts. The blue box is where the CubeSat standard allows it, ±${cb.map(fmt).join(', ±')} mm around the centre.`
        : "The certifier's centre of mass of the packed parts. A custom box has no centre-of-mass box to keep it in.",
      value: { key: 'Offset', value: fmt(rec?.metrics?.com_offset_mm ?? Math.hypot(com[0], com[1], com[2])), unit: 'mm' },
    });
    return out(boxes, callouts, { com, comTone: outside ? 'err' : 'ink', space: { mayUse: false, mustKeep: !!cb, mustAvoid: false }, hardware: hw });
  }
  return out(boxes, callouts, { hardware: hw });
}
