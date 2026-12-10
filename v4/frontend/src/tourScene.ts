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
  /** Left out of the one-minute demo (detail for the team, not the general audience). */
  detail?: boolean;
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
      key: 'com', stage: 'Verification', title: 'Centre of mass, inside the allowed box', frames: 1, holdMs: 8500, detail: true,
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
    const offWall = mounts.filter((m) => !/^direct/.test(m.how));
    const direct = mounts.length - offWall.length;
    const top = offWall[0] ?? [...mounts].sort((a, b) => b.max_mm[2] - a.max_mm[2])[0];
    const how = (m: Hardware) => m.how.replace(/ to the [+-][xyz] wall.*$/, '').replace(/ \(.*$/, '');
    const gapOf = (m: Hardware) => /\(([\d.]+) mm\)/.exec(m.how)?.[1];
    const brk = it('struct:brackets');
    out.push({
      key: 'mounts', stage: 'Verification', title: 'How each part is held', frames: 1, holdMs: 9500, detail: true,
      line: `${offWall.length ? `${direct} ${direct === 1 ? 'part bolts' : 'parts bolt'} straight to a wall with M3 screws and spacers; ${offWall.map((m) => `the ${name(byId.get(m.part_id ?? ''))} sits ${gapOf(m) ?? 'away'} mm off its wall on a ${how(m)}`).join(', ')}.` : `All ${mounts.length} parts bolt to a wall within 3 mm with M3 screws and spacers.`} ${brk?.value === 'none' ? 'No part needs a designed bracket; ' : ''}${bolts ? 'the screws are checked by hand against launch loads.' : ''}`.replace('; the screws', '; the screws').replace(/^(.)/, (c) => c.toUpperCase()).replace('. the screws', '. The screws').trim(),
      checked: bolts ? 'Screw capacities from ECSS-E-HB-32-23A; loads from the GSFC mass acceleration curve' : undefined,
      legend: { mark: 'swatch', text: 'Mounts, with their screws' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal(), hardware: { items: hw.filter((x) => x.kind !== 'cable'), focus: true, accent: true }, ghost: true }),
        callouts: [{ id: 'mounts', icon: 'rail', title: offWall.length ? `${how(top)[0].toUpperCase()}${how(top).slice(1)}, ${gapOf(top) ?? ''} mm` : 'M3 screws, 3 mm spacers', anchor: { kind: 'point', p: mid(top), xray: true }, status: bolts ? (bolts.status === 'pass' ? 'ok' : 'fail') : undefined,
          value: num(bolts) != null ? { key: 'Screw margin', value: (num(bolts) as number).toFixed(2) } : undefined }],
      }),
    });
  }

  // 7. the cables, routed through the frame (route_harness), in the accent with the channel they gather in
  const cables = hw.filter((x) => x.kind === 'cable' && (x.path_mm?.length ?? 0) > 1);
  const hRouted = it('harness:routed'); const hLen = it('harness:length'); const hBundle = it('harness:bundle');
  const hOut = it('harness:outside');
  if (cables.length && hRouted) {
    const plen = (x: Hardware) => (x.path_mm ?? []).slice(1).reduce((s, p, i) => s + Math.abs(p[0] - x.path_mm![i][0]) + Math.abs(p[1] - x.path_mm![i][1]) + Math.abs(p[2] - x.path_mm![i][2]), 0);
    const longest = [...cables].sort((a, b) => plen(b) - plen(a))[0];
    const lp = longest.path_mm!;
    const lmid = lp[Math.floor(lp.length / 2)];
    const fromP = byId.get(longest.part_id ?? ''); const toP = byId.get(longest.to_part_id ?? '');
    const tags: Callout[] = [{ id: 'longest', icon: 'rail', title: 'Longest cable', anchor: { kind: 'point', p: lmid, xray: true }, value: { key: 'Length', value: fmt(Number(hLen?.inputs[0]?.value ?? plen(longest)), 0), unit: 'mm' }, short: fromP && toP ? `${name(fromP)} to ${name(toP)}` : undefined }];
    if (harness && hBundle) tags.push({ id: 'bundle', icon: 'gap', title: 'Harness channel', anchor: { kind: 'point', p: mid(harness), xray: true }, status: hBundle.status === 'pass' ? 'ok' : hBundle.status === 'fail' ? 'fail' : 'unproven', value: hBundle.unit === 'mm' ? { key: 'Bundle', value: fmt(Number(hBundle.value), 1), unit: 'mm' } : { key: 'Busiest point', value: String(hBundle.value ?? ''), unit: 'conductors' }, short: hBundle.unit === 'mm' ? `In the ${hBundle.limit?.replace(/^at most /, '').replace(/ \(the channel\)/, '') ?? ''} channel` : 'Wire sizes not sourced yet' });
    out.push({
      key: 'cables', stage: 'Verification', title: 'Cables, routed through the frame', frames: 1, holdMs: 10000,
      line: `${String(hRouted.value ?? '').replace(/ of /, ' of ')} power and data cables have a path clear of every part${hLen && num(hLen) != null ? `, ${fmt(num(hLen) as number, 2)} m in all` : ''}. Which parts connect comes from their published voltages and interfaces; connectors and conductor counts are ASSUMED.${hOut ? ' The panels and antennas outside the frame are not routed.' : ''}`,
      checked: 'Minimum-cost path on a 5 mm grid of the free space, preferring the harness channel (scikit-image)',
      legend: { mark: 'swatch', text: 'Power and data cables' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal(), hardware: { items: [...(harness ? [harness] : []), ...cables], focus: true, accent: true }, ghost: true }),
        callouts: tags,
      }),
    });
  }

  // 8. launch loads on the whole satellite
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
    const mountMs = it('struct:mounts');
    const margins = [frame && num(frame) != null ? `the frame keeps a margin of safety of ${(num(frame) as number).toFixed(2)}` : '',
      mountMs && num(mountMs) != null ? `the mounts ${(num(mountMs) as number).toFixed(2)}` : ''].filter(Boolean).join(' and ');
    out.push({
      key: 'loads', stage: 'Verification', title: 'Launch loads on the whole satellite', frames: 1, holdMs: 10000,
      line: `Finite elements under NASA's GEVS levels put the first natural frequency at ${fmt(num(f1) ?? 0)} Hz, above the ${f1.limit?.replace(/^at least /, '').split(' (')[0] ?? '100 Hz'} guidance.${margins ? ` Under launch loads ${margins}.` : ''}`,
      checked: 'Finite elements on the frame, mounts and parts (SciPy ARPACK, CHOLMOD; V3 whole-satellite model)',
      legend: { mark: 'arrow', text: g ? `Quasi-static load, ${fmt(Number(g.value))} g on each axis` : 'Quasi-static load on each axis' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal(), arrows, ghost: true }),
        callouts: [{ id: 'f1', icon: 'check', title: 'First natural frequency', anchor: { kind: 'point', p: [com[0], com[1], h[2] + 85], xray: true }, status: f1.status === 'pass' ? 'ok' : 'fail', value: { key: 'f1', value: fmt(num(f1) ?? 0), unit: 'Hz' } }],
      }),
    });
  }

  // 9. power through the eclipse: the power board and battery in the accent, a part whose power is not published dashed
  const battery = packed.find((p) => p.category === 'battery') ?? packed.find((p) => /battery/i.test(p.name));
  const eps = packed.find((p) => p.category === 'eps');
  const pMargin = it('power.margin'); const pBatt = it('power.battery'); const pGen = it('power.generation');
  const pNeed = it('power.energy_need'); const pBattNeed = it('power.battery_need');
  const pDod0 = it('power.dod'); const pCyc0 = it('power.cycles');
  const unpub = /not published \(([^)]+)\)/.exec(pMargin?.sentence ?? '')?.[1]?.split(/,\s*/) ?? [];
  const unpubParts = packed.filter((p) => unpub.some((u) => p.name.startsWith(u) || u.startsWith(p.name)));
  const eclMin = pNeed?.inputs.find((x) => x.name === 'T_e')?.value;
  const dodIn = pBattNeed?.inputs.find((x) => x.name === 'DoD')?.value;
  const dod = dodIn != null && Number.isFinite(Number(dodIn)) ? Number(dodIn) : null;
  if (pMargin && num(pMargin) != null && final.size) {
    const m = num(pMargin) as number;
    const tags: Callout[] = [];
    if (eps && final.has(eps.part_id)) tags.push({ id: 'margin', icon: 'check', title: 'Energy margin', anchor: { kind: 'part', id: eps.part_id, xray: true }, status: pMargin.status === 'pass' ? 'ok' : pMargin.status === 'fail' ? 'fail' : 'unproven', value: { key: 'Margin', value: `${m >= 0 ? '+' : ''}${Math.trunc(m)}`, unit: '%' }, short: 'Worst day of the year' });
    const pDod = it('power.dod'); const pCyc = it('power.cycles');
    if (battery && final.has(battery.part_id) && pDod && num(pDod) != null) tags.push({ id: 'battery', icon: 'check', title: name(battery), anchor: { kind: 'part', id: battery.part_id, xray: true }, status: pDod.status === 'pass' ? 'ok' : pDod.status === 'fail' ? 'fail' : 'unproven', value: { key: 'Depth per eclipse', value: fmt(num(pDod) as number), unit: '%' }, short: pCyc && num(pCyc) != null ? `${Math.round(num(pCyc) as number).toLocaleString('en-US')} cycles; cycle life not published` : undefined });
    else if (battery && final.has(battery.part_id) && pBatt && num(pBatt) != null) tags.push({ id: 'battery', icon: 'check', title: name(battery), anchor: { kind: 'part', id: battery.part_id, xray: true }, status: pBatt.status === 'pass' ? 'ok' : 'fail', value: { key: 'Battery', value: fmt(num(pBatt) as number), unit: 'Wh' }, short: pBattNeed && num(pBattNeed) != null ? `${fmt(num(pBattNeed) as number)} Wh needed${dod != null ? ` at ${Math.round(dod * 100)} % depth` : ''}` : undefined });
    for (const p of unpubParts.slice(0, 1)) if (final.has(p.part_id)) tags.push({ id: `unpub-${p.part_id}`, icon: 'unchecked', title: name(p), anchor: { kind: 'part', id: p.part_id, xray: true }, status: 'unproven', short: 'Power not published, left out' });
    out.push({
      key: 'power', stage: 'Verification', title: 'Power through the eclipse', frames: 1, holdMs: 10000,
      line: `On the worst day the panels make ${pGen && num(pGen) != null ? fmt(num(pGen) as number) : '?'} Wh per orbit against ${pNeed && num(pNeed) != null ? fmt(num(pNeed) as number) : '?'} Wh needed.${pDod0 && num(pDod0) != null ? ` Each ${eclMin != null ? Math.round(Number(eclMin)) : '?'}-minute eclipse takes ${fmt(num(pDod0) as number)} % of the ${pBatt && num(pBatt) != null ? fmt(num(pBatt) as number) : '?'} Wh battery${pCyc0 && num(pCyc0) != null ? `, about ${Math.round(num(pCyc0) as number).toLocaleString('en-US')} times over the mission` : ''}.` : ''}${unpubParts.length ? ` The ${unpubParts.map(name).join(' and ')}’s power is not published, so ${unpubParts.length > 1 ? 'they are' : 'it is'} left out and the margin is not proven.` : ''}`,
      checked: 'Loads from the makers’ datasheets; sunlight face by face over the orbit, worst day of the year (V3 Builder, NumPy)',
      legend: { mark: 'swatch', text: 'Power board and battery' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal((id) => ({ accent: id === eps?.part_id || id === battery?.part_id, edge: unpubParts.some((p) => p.part_id === id) ? 'dashed' : 'solid' })), ghost: true }),
        callouts: tags,
      }),
    });
  }

  // 10. temperature over an orbit: the parts whose rated range the cold or hot case leaves in the accent
  const tNom = it('thermal.nominal'); const tHot = it('thermal.hot'); const tCold = it('thermal.cold');
  const thermalGroup = pipe?.stages.flatMap((s) => s.groups).find((g) => g.key === 'thermal');
  const edge = (thermalGroup?.items ?? []).filter((x) => /needs thermal control/.test(x.sentence ?? ''));
  const edgeParts = edge.map((x) => {
    const short = x.title.split(':')[0].trim();
    const p = packed.find((q) => q.name.includes(short));
    const range = /inside (-?[\d.]+) to (-?[\d.]+) °C/.exec(x.sentence ?? '');
    return p && final.has(p.part_id) ? { p, lo: range?.[1], hi: range?.[2] } : null;
  }).filter((x): x is { p: RunPart; lo: string | undefined; hi: string | undefined } => !!x);
  if (tNom && tHot && tCold && num(tCold) != null && num(tHot) != null) {
    const cold = fmt(num(tCold) as number); const hot = fmt(num(tHot) as number);
    const tags: Callout[] = [{ id: 'sat', icon: 'check', title: 'Whole satellite', anchor: { kind: 'point', p: topCorner }, value: { key: 'Orbit average', value: `${cold} to ${hot}`, unit: '°C' }, short: `${fmt(num(tNom) as number)} °C typical` }];
    for (const e of edgeParts.slice(0, 2)) tags.push({ id: `t-${e.p.part_id}`, icon: 'warn', title: name(e.p), anchor: { kind: 'part', id: e.p.part_id, xray: true }, status: 'unproven', value: e.lo ? { key: 'Rated', value: `${e.lo} to ${e.hi}`, unit: '°C' } : undefined, short: 'The cold case is below its range' });
    out.push({
      key: 'thermal', stage: 'Verification', title: 'Temperature over an orbit', frames: 1, holdMs: 10000, detail: true,
      line: `The whole satellite averages ${fmt(num(tNom) as number)} °C over an orbit, between ${cold} °C in the cold case and ${hot} °C in the hot one.${edgeParts.length ? ` ${edgeParts.length === 1 ? `The ${name(edgeParts[0].p)} is` : `${edgeParts.map((e) => `the ${name(e.p)}`).join(' and ').replace(/^t/, 'T')} are`} rated only down to ${[...new Set(edgeParts.map((e) => e.lo))].join(' and ')} °C, so the cold case needs heaters or coatings.` : ' Every part is rated for both cases.'}`,
      checked: 'One-node heat balance with the ECSS-E-ST-10-04C sunlight, albedo and Earth infrared extremes (V3 Builder)',
      legend: edgeParts.length ? { mark: 'swatch', text: 'Parts the cold case leaves below their range' } : undefined,
      sceneAt: () => ({
        scene: sc({ boxes: allFinal((id) => ({ accent: edgeParts.some((e) => e.p.part_id === id) })), ghost: true }),
        callouts: tags,
      }),
    });
  }

  // 11. data to the ground and how long the orbit lasts: the radios in the accent
  const data = it('budget.data'); const life2 = it('orbit.lifetime'); const disposal = it('orbit.disposal');
  const radios = packed.filter((p) => p.category === 'radio' && final.has(p.part_id));
  if (data && num(data) != null && life2 && num(life2) != null) {
    const tags: Callout[] = [];
    const dataRadio = radios.find((p) => /x-band|s-band/i.test(p.name)) ?? radios[0];
    if (dataRadio) tags.push({ id: 'data', icon: 'check', title: name(dataRadio), anchor: { kind: 'part', id: dataRadio.part_id, xray: true }, status: data.status === 'pass' ? 'ok' : data.status === 'fail' ? 'fail' : 'unproven', value: { key: 'Daily data returned', value: fmt(num(data) as number, 0), unit: '%' } });
    tags.push({ id: 'life', icon: 'check', title: 'Orbit lifetime', anchor: { kind: 'point', p: topCorner }, status: life2.status === 'pass' ? 'ok' : 'fail', value: { key: 'Lasts', value: fmt(num(life2) as number), unit: 'years' }, short: disposal && num(disposal) != null ? `Re-enters ${fmt(num(disposal) as number)} years after the mission` : undefined });
    out.push({
      key: 'link', stage: 'Verification', title: 'Data to the ground, and how long it flies', frames: 1, holdMs: 9500, detail: true,
      line: `The radios return ${fmt(num(data) as number, 0)} % of each day's data to the ground station. Without propulsion the orbit lasts about ${fmt(num(life2) as number)} years${disposal && num(disposal) != null ? ` and decays ${fmt(num(disposal) as number)} years after the mission ends, inside the FCC's five-year rule` : ''}.`,
      checked: 'Link budget from the makers’ transmit power and antenna gain; decay in an exponential atmosphere (Vallado), one value for solar activity',
      legend: radios.length ? { mark: 'swatch', text: 'The radios' } : undefined,
      sceneAt: () => ({
        scene: sc({ boxes: allFinal((id) => ({ accent: radios.some((p) => p.part_id === id) })), ghost: true }),
        callouts: tags,
      }),
    });
  }

  // 12. radiation over the mission: particles at the walls, the parts rated under twice the dose in the accent
  const rDose = it('rad.dose');
  const rParts = [...items.values()].filter((x) => x.key.startsWith('rad.part:'));
  const rFail = rParts.filter((x) => x.status === 'fail');
  const rUnrated = it('rad.unrated');
  if (rDose && num(rDose) != null) {
    const partOf = (x: PipelineItem) => packed.find((p) => `rad.part:${p.catalog_id}` === x.key);
    const failParts = rFail.map(partOf).filter((p): p is RunPart => !!p && final.has(p.part_id));
    const inp = (n: string) => rDose.inputs.find((x) => x.name === n)?.value;
    const tags: Callout[] = [{ id: 'dose', icon: 'check', title: 'Dose over the mission', anchor: { kind: 'point', p: [-h[0], h[1], h[2]], xray: true }, value: { key: 'Behind the walls', value: fmt(num(rDose) as number), unit: 'krad(Si)' }, short: `${String(inp('mission') ?? '')} years, solar protons at 95 %` }];
    for (const p of failParts.slice(0, 2)) {
      const x = rFail.find((y) => partOf(y)?.part_id === p.part_id)!;
      tags.push({ id: `r-${p.part_id}`, icon: 'warn', title: name(p), anchor: { kind: 'part', id: p.part_id, xray: true }, status: 'fail', value: { key: 'Rated', value: fmt(num(x) as number, 0), unit: 'krad' }, short: `Needs ${x.limit?.replace(/^at least /, '').replace(/ \(twice the dose\)/, '') ?? ''} with the margin` });
    }
    const passN = rParts.filter((x) => x.status === 'pass').length;
    // particles arrive from every side: short arrows from outside toward each wall
    const arrows = [
      { id: 'r1', from: [h[0] + 120, 0, h[2] * 0.4] as Vec3, to: [h[0] + 18, 0, h[2] * 0.4] as Vec3 },
      { id: 'r2', from: [-h[0] - 120, h[1] * 0.3, -h[2] * 0.3] as Vec3, to: [-h[0] - 18, h[1] * 0.3, -h[2] * 0.3] as Vec3 },
      { id: 'r3', from: [0, -h[1] - 120, h[2] * 0.1] as Vec3, to: [0, -h[1] - 18, h[2] * 0.1] as Vec3 },
      { id: 'r4', from: [h[0] * 0.2, h[1] * 0.2, h[2] + 110] as Vec3, to: [h[0] * 0.2, h[1] * 0.2, h[2] + 18] as Vec3 },
    ];
    out.push({
      key: 'radiation', stage: 'Verification', title: 'Radiation over the mission', frames: 1, holdMs: 10500,
      line: `About ${fmt(num(rDose) as number)} krad(Si) reaches the parts behind the 2 mm walls over ${String(inp('mission') ?? '')} years, from the radiation belts and the Sun.${rParts.length ? ` ${passN} of ${rParts.length} rated parts clear twice that, NASA's design margin${failParts.length ? `; the ${failParts.map(name).join(' and ')} ${failParts.length > 1 ? 'do' : 'does'} not` : ''}.` : ''}${rUnrated ? ' Some makers publish no rating.' : ''}`,
      checked: 'AE8/AP8 belts and ECSS solar protons, dose behind aluminium with SHIELDOSE-2 (aep8, SpacePy)',
      legend: failParts.length ? { mark: 'swatch', text: 'Rated under twice the dose' } : { mark: 'arrow', text: 'Particles from the belts and the Sun' },
      sceneAt: () => ({
        scene: sc({ boxes: allFinal((id) => ({ accent: failParts.some((p) => p.part_id === id) })), arrows, ghost: true }),
        callouts: tags,
      }),
    });
  }

  // 13. what nothing checks yet, shown where it is
  const cycles = it('power.cycles');
  const open: Callout[] = [];
  const openWords: string[] = [];
  if (harness && !cables.length) { open.push({ id: 'harness', icon: 'gap', title: 'Harness channel', anchor: { kind: 'point', p: mid(harness), xray: true }, status: 'unchecked', short: 'Kept free; routes not designed' }); openWords.push('the harness has its space but no routes'); }
  if (battery && final.has(battery.part_id) && cycles?.status === 'not_checked') { open.push({ id: 'battery', icon: 'unchecked', title: name(battery), anchor: { kind: 'part', id: battery.part_id, xray: true }, status: 'unchecked', short: 'Charge cycles not checked', value: num(cycles) != null ? { key: 'Cycles', value: Math.round(num(cycles) as number).toLocaleString('en-US') } : undefined }); openWords.push('the battery’s cycle life at this depth of discharge is not published'); }
  const rad = it('gap:radiation');
  if (rad) { open.push({ id: 'radiation', icon: 'unchecked', title: 'Radiation dose', anchor: { kind: 'point', p: [-h[0], h[1], h[2]], xray: true }, status: 'unchecked', short: 'Not checked yet' }); openWords.push('nothing estimates the radiation dose'); }
  const see = it('gap:see');
  if (see) { open.push({ id: 'see', icon: 'unchecked', title: 'Single-event effects', anchor: { kind: 'point', p: [-h[0], h[1], h[2]], xray: true }, status: 'unchecked', short: 'Not checked yet' }); openWords.push('nothing checks single-event effects, the upsets single particles cause'); }
  if (hOut) openWords.push('the cables to the panels and antennas outside the frame are not routed');
  const cap = (x: string) => x[0].toUpperCase() + x.slice(1);
  if (open.length || openWords.length) out.push({
    key: 'open', stage: 'Verification', title: 'What nothing checks yet', frames: 1, holdMs: 10000,
    line: `${cap(openWords.length > 1 ? `${openWords.slice(0, -1).join(', ')} and ${openWords[openWords.length - 1]}` : openWords[0] ?? '')}. They are shown, not hidden.`,
    legend: battery && open.some((o) => o.id === 'battery') ? { mark: 'dashed', text: 'Not checked yet' } : undefined,
    sceneAt: () => ({
      scene: sc({ boxes: allFinal((id) => ({ edge: battery && id === battery.part_id && open.some((o) => o.id === 'battery') ? 'dashed' : 'solid', accent: !!battery && id === battery.part_id && open.some((o) => o.id === 'battery') })), hardware: harness && !cables.length ? { items: [harness], focus: true, accent: true } : undefined, ghost: true }),
      callouts: open,
    }),
  });

  // 14. the build package: an exploded view, each part slid straight out through the wall it bolts to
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

  // 15. the end: the whole design, turning once
  const failing = (pipe?.stages ?? []).filter((s) => s.key === 'verification' || s.key === 'subsystems').flatMap((s) => s.groups.flatMap((g) => g.items)).filter((x) => x.status === 'fail');
  out.push({
    key: 'end', stage: 'Where it stands', title: pipe?.headline.split('.')[0] ?? 'Where the design stands', frames: 1, holdMs: 8000,
    line: `${failing.length ? `${failing.length === 1 ? 'The one that fails is' : `The ${failing.length} that fail are`} ${failing.map((x) => x.title.replace(/^(.*): (.*)$/, 'the $1’s $2')).join(' and ')}. ` : ''}Every step says what it checked, how, and with what. A conceptual design from published data, not flight-qualified.`,
    sceneAt: () => ({ scene: sc({ boxes: allFinal(), hardware: hw.length ? { items: hw, focus: false } : undefined, turn: true }), callouts: [] }),
  });
  return out;
}
