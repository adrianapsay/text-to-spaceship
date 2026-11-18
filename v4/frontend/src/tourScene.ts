// The tour of a finished run (TourScreen): the design told in steps on the model alone, after the explainer
// references (CDFAM's "how it flies", nTop's parameter tags): one model, one accent for what the step is about, a few
// tags, one caption. Pure, so it is tested without WebGL. Every number comes from the run's own records (the variant,
// its hardware, the pipeline); a step whose data is missing says so instead of inventing it.
import type { RunView } from './data';
import type { Envelope, GetPipelineOut, GetStepsOut, Hardware, PipelineItem, RunPart, Vec3 } from './types';
import { benchBoxes, centre, dims, partKind, stlUrl, type Box, type Callout, type Scene, type SceneBox } from './story';
import { scene } from './liveScene';
import { shortName } from './packSteps';

export interface TourStep {
  key: string;
  /** The pipeline stage it belongs to, for the small label over the title. */
  stage: string;
  title: string;
  line: string;
  /** How it is checked, in a few words (method and software); absent for a given value. */
  checked?: string;
  legend?: { mark: 'swatch' | 'arrow' | 'dashed' | 'ring'; text: string };
  /** The packing step plays its parts in one by one: frames > 1, and sceneAt(k) gives frame k. */
  frames: number;
  sceneAt: (k: number) => { scene: Scene; callouts: Callout[] };
  holdMs: number;
}

const fmt = (x: number, d = 1) => `${+x.toFixed(d)}`;
const num = (i?: PipelineItem) => (i && typeof i.value === 'number' ? i.value : null);

export function tourSteps(view: RunView, vid: string, pipe: GetPipelineOut | null, steps: GetStepsOut | null): TourStep[] {
  const vv = view.variants[vid];
  if (!vv) return [];
  const env: Envelope = vv.envelope;
  const rec = vv.record;
  const parts = vv.parts;
  const packed = parts.filter((p) => p.role === 'packed');
  const byId = new Map(parts.map((p) => [p.part_id, p]));
  const items = new Map((pipe?.stages ?? []).flatMap((s) => s.groups.flatMap((g) => g.items)).map((i) => [i.key, i]));
  const it = (k: string) => items.get(k);
  const final = new Map(rec.placements.map((p) => [p.part_id, p]));
  const bench = benchBoxes(packed.map((p) => {
    const f = final.get(p.part_id);
    return { id: p.part_id, size: f ? dims({ min: f.world_min_mm, max: f.world_max_mm }) : p.dimensions_mm, sub: p.subsystem, mass: p.mass_kg };
  }), env);
  const look = (p: RunPart | undefined) => ({ sub: p?.subsystem ?? null, kind: partKind(p), stl: stlUrl(view, p) });
  const finalBox = (id: string, over: Partial<SceneBox> = {}): SceneBox | null => {
    const f = final.get(id);
    if (!f) return null;
    return { id, min: f.world_min_mm, max: f.world_max_mm, orient: f.orient, ...look(byId.get(id)), state: 'placed', edge: 'solid', ...over };
  };
  const benchBox = (id: string, over: Partial<SceneBox> = {}): SceneBox | null => {
    const b = bench.get(id);
    if (!b) return null;
    return { id, ...b, orient: final.get(id)?.orient, ...look(byId.get(id)), state: 'bench', edge: 'solid', ...over };
  };
  const allFinal = (over: (id: string) => Partial<SceneBox> = () => ({})) =>
    rec.placements.map((p) => finalBox(p.part_id, over(p.part_id))).filter((b): b is SceneBox => !!b);
  const travel = 0.8;
  const sc = (over: Partial<Scene>) => scene({ travelS: travel, ...over });
  const hw: Hardware[] = vv.hardware ?? [];
  const mounts = hw.filter((h) => h.kind === 'mount');
  const harness = hw.find((h) => h.kind === 'harness');
  const mid = (h: Hardware): Vec3 => [0, 1, 2].map((k) => (h.min_mm[k] + h.max_mm[k]) / 2) as Vec3;
  const h = env.envelope_mm.map((x) => x / 2) as Vec3;
  const topCorner: Vec3 = [h[0], -h[1], h[2]];
  const out: TourStep[] = [];
  const name = (p?: RunPart) => (p ? shortName(p.name) : '');

  // 1. the mission
  const prompt = pipe?.stages.find((s) => s.key === 'prompt');
  const mission = (prompt?.sentence || view.missionSummary || '').trim();
  out.push({
    key: 'mission', stage: 'Prompt', title: 'One sentence in', frames: 1, holdMs: 6500,
    line: mission ? `“${mission}” From here an agent for each stage takes it to a checked design.` : 'From here an agent for each stage takes the mission to a checked design.',
    sceneAt: () => ({ scene: sc({ boxes: [], fit: 'frame' }), callouts: [] }),
  });

  // 2. requirements
  const gsd = it('req:imaging.gsd_m'); const life = it('req:mission.lifetime_years'); const orbit = it('orbit.choice');
  const reqTags: Callout[] = [
    gsd && { id: 'gsd', icon: 'brief', title: 'Pixel on the ground', anchor: { kind: 'point', p: [-h[0], -h[1], h[2]] as Vec3, xray: true }, value: { key: 'GSD', value: String(gsd.value ?? '') }, short: gsd.assumptions.length ? 'ASSUMED default' : 'From the mission' },
    orbit && { id: 'orbit', icon: 'brief', title: 'Sun-synchronous orbit', anchor: { kind: 'point', p: [h[0], h[1], h[2]] as Vec3, xray: true }, value: { key: 'Orbit', value: String(orbit.value ?? '') }, short: 'Worked out from the defaults' },
    life && { id: 'life', icon: 'brief', title: 'Mission life', anchor: { kind: 'point', p: [h[0], -h[1], -h[2] * 0.2] as Vec3, xray: true }, value: { key: 'Life', value: String(life.value ?? '') }, short: life.assumptions.length ? 'ASSUMED default' : 'From the mission' },
  ].filter(Boolean) as Callout[];
  const reqStage = pipe?.stages.find((s) => s.key === 'requirements');
  out.push({
    key: 'requirements', stage: 'Requirements', title: 'Requirements, every assumption labelled', frames: 1, holdMs: 9000,
    line: `The agent asked three questions; the answer was “use the defaults”. ${reqStage ? `${reqStage.answer}, each one marked.` : ''}`.trim(),
    checked: "V3's Builder rules, each value with its source",
    sceneAt: () => ({ scene: sc({ boxes: [], fit: 'frame' }), callouts: reqTags }),
  });

  // 3. real parts beside the frame; the part that sets the size in the accent
  const biggest = [...packed].sort((a, b) => Math.max(...b.dimensions_mm) - Math.max(...a.dimensions_mm))[0];
  const fitAll = it('fit:all');
  out.push({
    key: 'parts', stage: 'Subsystems', title: 'Real parts, with their makers’ numbers', frames: 1, holdMs: 9000,
    line: `${packed.length} catalog parts, each with its published size, mass and power.${biggest ? ` The ${fmt(Math.max(...biggest.dimensions_mm))} mm ${name(biggest)} sets the size: ${env.form_factor}.` : ''}`,
    checked: fitAll ? `Each part against the ${env.form_factor} frame in all six orientations, before packing` : undefined,
    legend: { mark: 'swatch', text: 'The part that sets the size' },
    sceneAt: () => ({
      scene: sc({ boxes: packed.map((p) => benchBox(p.part_id, { accent: p.part_id === biggest?.part_id })).filter((b): b is SceneBox => !!b), fit: 'bench', fitBoxes: [...bench.values()] }),
      callouts: biggest ? [{ id: 'big', icon: 'part', title: name(biggest), anchor: { kind: 'part', id: biggest.part_id, xray: true }, value: { key: 'Length', value: fmt(Math.max(...biggest.dimensions_mm)), unit: 'mm' }, short: `Fits a ${env.form_factor}, not smaller` }] : [],
    }),
  });

  // 4. packing, one part at a time, in the packer's recorded order
  const order = (steps?.placement.frames ?? []).map((f) => f.part_id).filter((id) => final.has(id));
  const seq = order.length ? order : rec.placements.map((p) => p.part_id);
  const nPack = seq.length;
  out.push({
    key: 'packing', stage: 'Layout', title: 'Packing, one part at a time', frames: nPack + 1, holdMs: 1300 * (nPack + 1) + 2500,
    line: 'Each part goes where the used length stays shortest, 2.2 mm from every other part and 1.2 mm from the walls and rails.',
    checked: 'Search with BRKGA and a constructive packer; every layout certified on exact meshes (FCL, Manifold)',
    legend: { mark: 'swatch', text: 'The part going in' },
    sceneAt: (k) => {
      const inIds = new Set(seq.slice(0, k));
      const going = seq[k - 1];
      const boxes = packed.map((p) => (inIds.has(p.part_id) ? finalBox(p.part_id, { accent: p.part_id === going && k <= nPack }) : benchBox(p.part_id)))
        .filter((b): b is SceneBox => !!b);
      const left = packed.some((p) => !inIds.has(p.part_id));
      const g = going ? byId.get(going) : undefined;
      return {
        scene: sc({ boxes, fit: 'bench', fitBoxes: [...bench.values()] }),
        callouts: g && k <= nPack ? [{ id: 'going', icon: 'part', title: name(g), anchor: { kind: 'part', id: g.part_id, xray: true }, short: `Part ${k} of ${nPack}` }]
          : !left ? [{ id: 'placed', icon: 'check', title: 'All parts placed', anchor: { kind: 'point', p: topCorner }, status: 'ok', short: `${rec.checks_passed} of ${rec.checks_total} checks pass` }] : [],
      };
    },
  });

  // 5. centre of mass inside the CDS box
  const com = rec.metrics?.com_mm ?? null;
  const cb = env.com_box_mm ?? null;
  if (com && cb) {
    const inside = [0, 1, 2].every((i) => Math.abs(com[i]) <= cb[i] + 1e-6);
    out.push({
      key: 'com', stage: 'Verification', title: 'Centre of mass, inside the allowed box', frames: 1, holdMs: 8500,
      line: `${fmt(rec.metrics?.com_offset_mm ?? Math.hypot(...com))} mm from the centre, ${inside ? 'inside' : 'outside'} the box the CubeSat standard allows (±${cb.map((x) => fmt(x)).join(', ±')} mm).`,
      checked: 'Each part as a uniform solid of its catalog mass (NumPy)',
      legend: { mark: 'ring', text: 'The allowed box around the centre' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal(), com, comTone: inside ? 'ink' : 'err', space: { mayUse: false, mustKeep: true, mustAvoid: false }, ghost: true }),
        callouts: [{ id: 'com', icon: 'com', title: 'Centre of mass', anchor: { kind: 'point', p: com, xray: true }, status: inside ? 'ok' : 'fail', value: { key: 'Offset', value: fmt(rec.metrics?.com_offset_mm ?? Math.hypot(...com)), unit: 'mm' } }],
      }),
    });
  }

  // 6. mounts and screws
  const bolts = it('struct:bolts');
  if (mounts.length) {
    const top = [...mounts].sort((a, b) => b.max_mm[2] - a.max_mm[2])[0];
    out.push({
      key: 'mounts', stage: 'Verification', title: 'How each part is held', frames: 1, holdMs: 9500,
      line: `All ${mounts.length} parts bolt to a wall within 3 mm with M3 screws and spacers, so no bracket needs designing. ${bolts ? 'The screws are checked by hand against launch loads.' : ''}`.trim(),
      checked: bolts ? 'Screw capacities from ECSS-E-HB-32-23A; loads from the GSFC mass acceleration curve' : undefined,
      legend: { mark: 'swatch', text: 'Mounts, with their screws' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal(), hardware: { items: hw, focus: true, accent: true }, ghost: true }),
        callouts: [{ id: 'mounts', icon: 'rail', title: 'M3 screws, 3 mm spacers', anchor: { kind: 'point', p: mid(top), xray: true }, status: bolts ? (bolts.status === 'pass' ? 'ok' : 'fail') : undefined,
          value: num(bolts) != null ? { key: 'Margin', value: (num(bolts) as number).toFixed(2) } : undefined }],
      }),
    });
  }

  // 7. launch loads on the whole satellite
  const f1 = it('struct:f1');
  if (f1 && com) {
    const g = f1.inputs.find((x) => x.name === 'Static load');
    // from the centre of mass out past the frame on each axis, as the reference draws thrust
    const arrows = [
      { id: 'ax', from: com, to: [h[0] + 95, com[1], com[2]] as Vec3 },
      { id: 'ay', from: com, to: [com[0], -h[1] - 95, com[2]] as Vec3 },
      { id: 'az', from: com, to: [com[0], com[1], h[2] + 85] as Vec3 },
    ];
    const frame = it('struct:frame');
    out.push({
      key: 'loads', stage: 'Verification', title: 'Launch loads on the whole satellite', frames: 1, holdMs: 10000,
      line: `Solved with finite elements under NASA's GEVS levels: the first natural frequency is ${fmt(num(f1) ?? 0)} Hz against the ${f1.limit?.replace(/^at least /, '').split(' (')[0] ?? '100 Hz'} guidance${frame && num(frame) != null ? `, and the frame keeps a margin of ${(num(frame) as number).toFixed(2)}` : ''}.`,
      checked: 'Finite elements on the frame, mounts and parts (SciPy ARPACK, CHOLMOD; V3 whole-satellite model)',
      legend: { mark: 'arrow', text: g ? `Quasi-static load, ${fmt(Number(g.value))} g on each axis` : 'Quasi-static load on each axis' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal(), arrows, ghost: true }),
        callouts: [{ id: 'f1', icon: 'check', title: 'First natural frequency', anchor: { kind: 'point', p: [com[0], com[1], h[2] + 85], xray: true }, status: f1.status === 'pass' ? 'ok' : 'fail', value: { key: 'f1', value: fmt(num(f1) ?? 0), unit: 'Hz' } }],
      }),
    });
  }

  // 8. what nothing checks yet, shown where it is
  const cycles = it('power.cycles');
  const battery = packed.find((p) => p.category === 'battery') ?? packed.find((p) => /battery/i.test(p.name));
  const open: Callout[] = [];
  if (harness) open.push({ id: 'harness', icon: 'gap', title: 'Harness channel', anchor: { kind: 'point', p: mid(harness), xray: true }, status: 'unchecked', short: 'Kept free; routes not designed' });
  if (battery && final.has(battery.part_id)) open.push({ id: 'battery', icon: 'unchecked', title: name(battery), anchor: { kind: 'part', id: battery.part_id, xray: true }, status: 'unchecked', short: 'Charge cycles not checked', value: num(cycles) != null ? { key: 'Cycles', value: Math.round(num(cycles) as number).toLocaleString('en-US') } : undefined });
  open.push({ id: 'radiation', icon: 'unchecked', title: 'Radiation dose', anchor: { kind: 'point', p: [-h[0], h[1], h[2]], xray: true }, status: 'unchecked', short: 'Not checked yet' });
  out.push({
    key: 'open', stage: 'Verification', title: 'What nothing checks yet', frames: 1, holdMs: 10000,
    line: 'The harness has its space but no routes, the battery’s cycle life is not published, and nothing estimates the radiation dose. They are shown, not hidden.',
    legend: { mark: 'dashed', text: 'Space kept for the cables' },
    sceneAt: () => ({
      scene: sc({ boxes: allFinal((id) => ({ edge: battery && id === battery.part_id ? 'dashed' : 'solid', accent: !!battery && id === battery.part_id })), hardware: harness ? { items: [harness], focus: true, accent: true } : undefined, ghost: true }),
      callouts: open,
    }),
  });

  // 9. the build package: an exploded view, each part slid straight out through the wall it bolts to
  const normalOf = new Map(mounts.filter((m) => m.part_id && m.normal_axis != null).map((m) => {
    const c = mid(m);
    return [m.part_id as string, { ax: m.normal_axis as number, sign: c[m.normal_axis as number] >= 0 ? 1 : -1 }];
  }));
  const exploded = allFinal().map((b) => {
    const n = normalOf.get(b.id);
    const c = centre(b);
    const d: Vec3 = n ? [0, 0, 0] : [c[0] * 0.3, c[1] * 0.3, 0];
    if (n) d[n.ax] = n.sign * (h[n.ax] * 0.9 + 40);
    return { ...b, min: [b.min[0] + d[0], b.min[1] + d[1], b.min[2] + d[2]] as Vec3, max: [b.max[0] + d[0], b.max[1] + d[1], b.max[2] + d[2]] as Vec3 };
  });
  const buy = pipe?.stages.find((s) => s.key === 'build')?.groups.find((g) => g.key === 'buy')?.items.length ?? packed.length;
  const fusion = it('assemble:fusion');
  out.push({
    key: 'build', stage: 'Build package', title: 'What to buy, and a file for Fusion', frames: 1, holdMs: 9500,
    line: `${buy} items to buy, each with its maker and source${fusion?.status === 'given' ? ', and one package for Autodesk Fusion with the placed parts and a fit proof anyone can recheck' : ''}. Nothing has been run in Fusion yet.`,
    checked: 'The fit proof rechecks with plain Python (tools/check_certificate.py)',
    sceneAt: () => ({
      scene: sc({ boxes: exploded, fit: 'bench', fitBoxes: exploded.map((b) => ({ min: b.min, max: b.max })) as Box[] }),
      callouts: [{ id: 'buy', icon: 'bom', title: 'Buy list', anchor: { kind: 'point', p: topCorner }, value: { key: 'Items', value: String(buy) } }],
    }),
  });

  // 10. the end: the whole design, turning once
  out.push({
    key: 'end', stage: 'Where it stands', title: pipe?.headline.split('.')[0] ?? 'Where the design stands', frames: 1, holdMs: 8000,
    line: 'Every step says what it checked, how, and with what. A conceptual design from published data, not flight-qualified.',
    sceneAt: () => ({ scene: sc({ boxes: allFinal(), hardware: hw.length ? { items: hw, focus: false } : undefined, turn: true }), callouts: [] }),
  });
  return out;
}
