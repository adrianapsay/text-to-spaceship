// The packing story's rules (story.ts), its data mapping (data.ts loadSteps, findBriefWords) and what the screen says
// (StoryScreen.tsx), against answers recorded from the real V4 API: test-data/live-demo-certified.json, and the recorded
// steps of a real run in test-data/steps/ (get_steps, t2s-steps/1). makeSteps below builds edge cases in the test from
// the demo run's own placements (thinning, a display order); the "recorded fixture" block reads the real recording.
import fs from 'node:fs';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import demo from './test-data/live-demo-certified.json';
import relay from './test-data/live-relay-no-certified.json';
import type { CompareVariantsOut, GetRunOut, GetStepsOut, GetVariantOut, StepPose, Vec3 } from './types';
import { findBriefWords, fromLive, loadSteps, pyJsonDumps, recordUrl, runModeFromSearch, type RunView } from './data';
import {
  N_STEPS, ROTATIONS, STEPS, benchBoxes, brokenReason, calloutNumbers, fmtDelta, frameCounts, frameMs, improvementAt, packersText, partCallout,
  playFromSearch, playReducer, poseBox, reachedSteps, replayEvals, roomMm, splitUnchecked, stepView, stlUrl, type Play, type StepsLoad,
} from './story';
import { assignSlots } from './StageOverlay';
import { StoryScreen } from './StoryScreen';
import { exploreHref } from './App';
import stRun from './test-data/steps/get_run.json';
import stCompare from './test-data/steps/compare.json';
import stVarV4 from './test-data/steps/get_variant.v4-s1.json';
import stStepsV4 from './test-data/steps/get_steps.v4-s1.json';
import stVarV1 from './test-data/steps/get_variant.v1-s1.json';
import stStepsV1 from './test-data/steps/get_steps.v1-s1.json';

type Rec = { run: GetRunOut; compare: CompareVariantsOut; variants: GetVariantOut[] };
const DEMO = demo as unknown as Rec;
const RELAY = relay as unknown as Rec;
const view: RunView = fromLive({ run: DEMO.run, compare: DEMO.compare, variants: DEMO.variants });
const best = view.bestVariantId!;
const vrec = view.variants[best].record;
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');

/** A steps answer made in the test from the variant's own placements (bottom to top), with three search frames. */
function makeSteps(over: Partial<GetStepsOut> = {}, decoder = true): GetStepsOut {
  const pl = [...vrec.placements].sort((a, b) => a.world_min_mm[2] - b.world_min_mm[2]);
  const ids = pl.map((p) => p.part_id);
  const poses = (n: number, dx = 0): Record<string, StepPose> => Object.fromEntries(pl.slice(0, n).map((p) => [p.part_id, { ...p, world_min_mm: [p.world_min_mm[0] + dx, p.world_min_mm[1], p.world_min_mm[2]] as Vec3, world_max_mm: [p.world_max_mm[0] + dx, p.world_max_mm[1], p.world_max_mm[2]] as Vec3 }]));
  return {
    run_id: view.runId, variant_id: best, schema: 't2s-steps/1', available: true, reason: null, packer: 'V4', seed: 1, budget_evals: 2000,
    placement: { order: ids, is_decoder_order: decoder, how: 'The order the decoder placed the parts in.', frames: pl.map((p) => ({ part_id: p.part_id, pose: p, note: '' })) },
    search: {
      evals_total: 2000, recorded: 11, kept: 3, dropped: 8, how: 'Thinned evenly, first and last kept.',
      improvements: [
        { index: 1, evals: 12, score: { cv: 2, g: null }, placed: ids.slice(0, 3), poses: poses(3), note: '' },
        { index: 6, evals: 400, score: { cv: 0, g: 1.4 }, placed: ids, poses: poses(ids.length, 9), note: '' },
        { index: 11, evals: 1700, score: { cv: 0, g: 1.1 }, placed: ids, poses: poses(ids.length), note: '' },
      ],
    },
    ...over,
  };
}
const rec = (s = makeSteps()): StepsLoad => ({ kind: 'recorded', steps: s });
const inp = (steps: StepsLoad) => ({ view, vid: best, steps, briefWords: null });

describe('the eight steps', () => {
  it('has eight steps in the brief order', () => {
    expect(STEPS.map((s) => s.key)).toEqual(['brief', 'space', 'parts', 'placing', 'search', 'variants', 'checks', 'result']);
    expect(N_STEPS).toBe(8);
  });

  it('every step is a model state with at most four callouts, an answer and one sentence', () => {
    for (let i = 0; i < N_STEPS; i += 1) {
      const sv = stepView(inp(rec()), i)!;
      expect(sv.callouts.length).toBeLessThanOrEqual(4);
      expect(sv.answer.length).toBeGreaterThan(3);
      expect(sv.sentence.length).toBeGreaterThan(10);
      expect(sv.cli.length).toBeGreaterThan(0);
      if (i >= 2 && i !== 5) expect(sv.scene.boxes.length).toBeGreaterThan(0);
    }
    // step 6 is on paper now, with the picked variant drawn large on the stage
    expect(stepView(inp(rec()), 5)!.scene.dark).toBe(false);
    expect(stepView(inp(rec()), 5)!.scene.boxes.length).toBeGreaterThan(0);
  });

  it('copy has no "Label: explanation" colon constructions and no machine ids', () => {
    for (let i = 0; i < N_STEPS; i += 1) {
      const sv = stepView(inp(rec()), i, 1)!;
      for (const s of [sv.answer, sv.sentence, ...sv.callouts.flatMap((c) => [c.title, c.line ?? '']), ...sv.facts.map((f) => f.text)]) {
        expect(s).not.toMatch(/^[A-Z][\w ]{1,30}: /);
        expect(s).not.toMatch(/[a-z0-9]+(?:-[a-z0-9]+){2,}\.\d+/);
      }
    }
  });

  it('step 1 reads the limits from the checks and quotes the brief only when its words were matched', () => {
    const sv = stepView(inp(rec()), 0)!;
    expect(sv.callouts.map((c) => c.value?.value)).toEqual(['3U', '3.00', '40', '6']);
    expect(sv.answer).not.toMatch(/“/);
    const quoted = stepView({ ...inp(rec()), briefWords: { title: 'T', summary: 'A 3U imager.', how: 'matched' } }, 0)!;
    expect(quoted.answer).toBe('“A 3U imager.”');
  });

  it('step 2 states the 3U room as 93.6 mm, from the walls and the wall clearance', () => {
    expect(roomMm(view.variants[best].envelope)[0]).toBeCloseTo(93.6, 5);
    expect(stepView(inp(rec()), 1)!.answer).toContain('93.6 by 93.6 mm');
  });

  it('step 3 puts every packed part on the bench beside the frame, none inside it', () => {
    const env = view.variants[best].envelope;
    const b = benchBoxes(view.variants[best].parts.filter((p) => p.role === 'packed').map((p) => ({ id: p.part_id, size: p.dimensions_mm, sub: p.subsystem })), env);
    for (const box of b.values()) {
      const inside = box.max[0] > -env.envelope_mm[0] / 2 && box.min[0] < env.envelope_mm[0] / 2 && box.max[1] > -env.envelope_mm[1] / 2 && box.min[1] < env.envelope_mm[1] / 2;
      expect(inside).toBe(false);
      expect(box.min[2]).toBeCloseTo(-env.envelope_mm[2] / 2, 5);
    }
  });

  it('step 7 shows the smallest gap and the centre of mass, with Pass on each', () => {
    const sv = stepView(inp(rec()), 6)!;
    expect(sv.answer).toBe('All 9 checks pass.');
    expect(sv.scene.measures[0].id).toBe('smallest');
    expect(sv.scene.com).not.toBeNull();
    expect(sv.numbers.every((n) => n.status === 'ok')).toBe(true);
  });
});

describe('recorded frames and honest labels', () => {
  it('step 4 names the recorded frame "part k of n" and places parts in the recorded order', () => {
    const s = makeSteps();
    const sv = stepView(inp(rec(s)), 3, 2)!;
    expect(sv.frames).toBe(s.placement.frames.length);
    expect(sv.frameLabel).toBe(`part 3 of ${s.placement.frames.length}`);
    const st = Object.fromEntries(sv.scene.boxes.map((b) => [b.id, b.state]));
    expect(st[s.placement.order[0]]).toBe('placed');
    expect(st[s.placement.order[2]]).toBe('moving');
    expect(st[s.placement.order[3]]).toBe('bench');
    expect(sv.sentence).toBe('Parts go in one at a time, in the order the packer recorded.');
  });

  it('a display order says so, in the sentence and the sources', () => {
    const sv = stepView(inp(rec(makeSteps({}, false))), 3, 0)!;
    expect(sv.sentence).toBe('This is a display order; the packer did not record its sequence.');
    expect(sv.facts.find((f) => f.icon === 'order')?.value).toBe('display order');
  });

  it('step 5 names the recorded improvement by its index among all recorded, and says how many were left out', () => {
    const sv = stepView(inp(rec()), 4, 1)!;
    expect(sv.frameLabel).toBe('improvement 6 of 11');
    expect(sv.answer).toBe('10 better layouts after the first one tried.');
    expect(sv.facts.find((f) => f.text === 'Evaluations spent')?.value).toBe('2,000');
    expect(sv.sentence).toContain('8 of the 11 are left out of this replay');
    expect(sv.chart?.points).toHaveLength(3);
    expect(sv.callouts.find((c) => c.id === 'mover')?.line).toBe('Moved 9 mm since the last frame.');
  });

  it('parts a search frame did not place wait beside the frame, drawn faint', () => {
    const sv = stepView(inp(rec()), 4, 0)!;
    expect(sv.scene.boxes.filter((b) => b.state === 'left_out')).toHaveLength(vrec.placements.length - 3);
  });

  it('with no recorded steps, steps 4 and 5 say so and show the final layout instead', () => {
    const none: StepsLoad = { kind: 'none', reason: 'This V4 server does not serve recorded steps yet.' };
    for (const i of [3, 4]) {
      const sv = stepView(inp(none), i)!;
      expect(sv.notice?.title).toBe('This run has no recorded steps');
      expect(sv.notice?.line).toContain('This V4 server does not serve recorded steps yet.');
      expect(sv.frames).toBe(1);
      expect(sv.scene.boxes.every((b) => b.state === 'placed')).toBe(true);
    }
    // the other six steps do not need recorded steps
    for (const i of [0, 1, 2, 5, 6, 7]) expect(stepView(inp(none), i)!.notice).toBeNull();
  });
});

describe('the recorded fixture (a real run, get_steps t2s-steps/1)', () => {
  const lb = fromLive({ run: stRun as unknown as GetRunOut, compare: stCompare as unknown as CompareVariantsOut, variants: [stVarV4, stVarV1] as unknown as GetVariantOut[] });
  const S4 = stStepsV4 as unknown as GetStepsOut;
  const S1 = stStepsV1 as unknown as GetStepsOut;
  const lbIn = (vid: string, s: GetStepsOut) => ({ view: lb, vid, steps: { kind: 'recorded', steps: s } as StepsLoad, briefWords: null });
  const close = (a: number[], b: number[]) => a.every((x, i) => Math.abs(x - b[i]) < 1e-6);

  it('is real recorded data in the contract shape: decoder order, one frame per part, first and last improvement kept', () => {
    for (const s of [S4, S1]) {
      expect(s.schema).toBe('t2s-steps/1');
      expect(s.available).toBe(true);
      expect(s.placement.is_decoder_order).toBe(true);
      expect(s.placement.frames.map((f) => f.part_id)).toEqual(s.placement.order);
      expect(s.search.improvements[0].index).toBe(1);
      expect(s.search.improvements.at(-1)!.index).toBe(s.search.recorded);
      expect(s.search.kept).toBe(s.search.improvements.length);
      expect(s.search.dropped).toBe(s.search.recorded - s.search.kept);
      expect(JSON.stringify(s)).not.toMatch(/stand.in/i);
    }
  });

  it('step 4 ends on the variant\'s own placements, part by part, in the decoder\'s order', () => {
    const v = lb.variants[S4.variant_id].record;
    const n = S4.placement.frames.length;
    const sv = stepView(lbIn(S4.variant_id, S4), 3, n - 1)!;
    expect(sv.frameLabel).toBe(`part ${n} of ${n}`);
    expect(sv.sentence).toBe('Parts go in one at a time, in the order the packer recorded.');
    for (const p of v.placements) {
      const b = sv.scene.boxes.find((x) => x.id === p.part_id)!;
      expect(close(b.min, p.world_min_mm) && close(b.max, p.world_max_mm)).toBe(true);
    }
    const first = stepView(lbIn(S4.variant_id, S4), 3, 0)!;
    expect(first.scene.boxes.find((b) => b.id === S4.placement.order[0])!.state).toBe('moving');
    expect(first.scene.boxes.filter((b) => b.state === 'bench')).toHaveLength(n - 1);
  });

  it('step 5 labels each frame by its recorded index, and its last frame is the final layout', () => {
    for (const s of [S4, S1]) {
      const v = lb.variants[s.variant_id].record;
      const k = s.search.improvements.length;
      const sv = stepView(lbIn(s.variant_id, s), 4, k - 1)!;
      expect(sv.frameLabel).toBe(`improvement ${s.search.recorded} of ${s.search.recorded}`);
      expect(sv.chart!.points).toHaveLength(k);
      for (const p of v.placements) {
        const b = sv.scene.boxes.find((x) => x.id === p.part_id)!;
        expect(close(b.min, p.world_min_mm) && close(b.max, p.world_max_mm)).toBe(true);
      }
      expect(stepView(lbIn(s.variant_id, s), 4, 0)!.frameLabel).toBe(`improvement 1 of ${s.search.recorded}`);
    }
  });

  it('the screen labels recorded frames and never shows a stand-in label', () => {
    for (const st of [4, 5]) {
      const h = text(renderToStaticMarkup(<StoryScreen view={lb} search={`?run=${lb.runId}&step=${st}&variant=${S4.variant_id}`} exploreHref={() => '?explore'} stepsOverride={{ kind: 'recorded', steps: S4 }} briefOverride={null} />));
      expect(h).toContain(st === 4 ? `part 1 of ${S4.placement.frames.length}` : `improvement 1 of ${S4.search.recorded}`);
      expect(h).not.toMatch(/stand.in/i);
    }
  });

  it('the stand-in is gone from the app: no source file loads or labels one', () => {
    const dir = path.dirname(new URL(import.meta.url).pathname);
    const files = fs.readdirSync(dir).filter((f) => /\.(ts|tsx)$/.test(f) && !f.endsWith('.test.tsx') && !f.endsWith('.test.ts'));
    for (const f of files) expect(fs.readFileSync(path.join(dir, f), 'utf8')).not.toMatch(/dev_stand_in|steps-dev|stand_in/);
    expect(fs.existsSync(path.join(dir, 'test-data', 'steps-dev'))).toBe(false);
  });

  it('step 6 replays every packer on one evaluation clock, ending on each one\'s last recorded improvement', () => {
    expect(replayEvals(0, 2000)).toBe(1);
    expect(replayEvals(1, 2000)).toBe(2000);
    expect(replayEvals(0.5, 2000)).toBeCloseTo(Math.sqrt(2000), 6);
    for (const s of [S4, S1]) {
      const ld: StepsLoad = { kind: 'recorded', steps: s };
      const end = improvementAt(ld, s.search.evals_total)!;
      expect(end.imp.index).toBe(s.search.recorded);
      const first = improvementAt(ld, s.search.improvements[0].evals)!;
      expect(first.imp.index).toBe(1);
    }
    expect(improvementAt({ kind: 'none', reason: 'x' }, 2000)).toBeNull();
    expect(frameMs(5, 1)).toBeGreaterThan(6000);
  });

  it('step 8 offers the run record, served next to the run files', () => {
    expect(recordUrl('run-1 x')).toBe('/api/v4/files/buildlogs/run-1%20x/index.html');
    const h = text(renderToStaticMarkup(<StoryScreen view={lb} search={`?run=${lb.runId}&step=8`} exploreHref={() => '?explore'} stepsOverride={{ kind: 'recorded', steps: S4 }} briefOverride={null} />));
    expect(h).toContain('Open the run record');
  });
});

describe('playback', () => {
  const counts = frameCounts(rec());
  const p0: Play = { step: 0, frame: 0, playing: false, speed: 1 };
  it('counts frames per step from the recorded steps', () => {
    expect(counts[3]).toBe(vrec.placements.length);
    expect(counts[4]).toBe(3);
    expect(frameCounts({ kind: 'none', reason: 'x' })).toEqual([1, 1, 1, 1, 1, 1, 1, 1]);
  });
  it('next and previous move a step and stay inside the eight', () => {
    expect(playReducer(p0, { type: 'prev' }, counts).step).toBe(0);
    let s = p0;
    for (let i = 0; i < 12; i += 1) s = playReducer(s, { type: 'next' }, counts);
    expect(s.step).toBe(7);
  });
  it('a tick plays through every recorded frame, then the next step, and stops at the end', () => {
    let s: Play = { ...p0, step: 3, playing: true };
    const seen: string[] = [];
    while (s.playing) { seen.push(`${s.step}.${s.frame}`); s = playReducer(s, { type: 'tick' }, counts); }
    expect(seen.slice(0, counts[3] + 1)).toEqual([...Array.from({ length: counts[3] }, (_, i) => `3.${i}`), '4.0']);
    expect(s.step).toBe(7);
  });
  it('play at the end starts the story again', () => {
    const s = playReducer({ ...p0, step: 7 }, { type: 'toggle' }, counts);
    expect([s.step, s.playing]).toEqual([0, true]);
  });
  it('a live run cannot go past the steps it has reached', () => {
    expect(playReducer({ ...p0, step: 4 }, { type: 'next' }, counts, 5).step).toBe(4);
    expect(playReducer(p0, { type: 'goto', step: 7 }, counts, 3).step).toBe(2);
  });
  it('the scrub picks a recorded frame and pauses', () => {
    const s = playReducer({ ...p0, step: 3, playing: true }, { type: 'frame', frame: 99 }, counts);
    expect([s.frame, s.playing]).toEqual([counts[3] - 1, false]);
  });
  it('a part travels and holds for one second at 1x; 2x halves it', () => {
    expect(frameMs(3, 1)).toBe(1000);
    expect(frameMs(3, 2)).toBe(500);
  });
  it('deep links are 1-based', () => {
    expect(playFromSearch('?step=4&frame=3')).toEqual({ step: 3, frame: 2 });
    expect(playFromSearch('?run=x')).toEqual({ step: 0, frame: 0 });
  });
  it('a finished run reaches every step; a run with no layout only the brief', () => {
    expect(reachedSteps(view, best)).toBe(8);
    const r = fromLive({ run: { ...DEMO.run, status: 'running' }, compare: { ...DEMO.compare, rows: [] }, variants: [] });
    expect(reachedSteps(r, null)).toBe(1);
  });
});

describe('geometry', () => {
  it('has V3\'s 24 proper rotations, identity first', () => {
    expect(ROTATIONS).toHaveLength(24);
    expect(ROTATIONS[0]).toEqual([1, 0, 0, 0, 1, 0, 0, 0, 1]);
    expect(new Set(ROTATIONS.map((m) => m.join())).size).toBe(24);
  });
  it('rebuilds every world box of the real run from orient and position_mm', () => {
    for (const p of vrec.placements) {
      const part = view.variants[best].parts.find((x) => x.part_id === p.part_id)!;
      const b = poseBox({ part_id: p.part_id, orient: p.orient, position_mm: p.position_mm }, part)!;
      for (let i = 0; i < 3; i += 1) {
        expect(b.min[i]).toBeCloseTo(p.world_min_mm[i], 2);
        expect(b.max[i]).toBeCloseTo(p.world_max_mm[i], 2);
      }
    }
  });
  it('picks callout slots whose leaders do not cross', () => {
    const s = assignSlots([{ x: 900, y: 100, on: true }, { x: 100, y: 600, on: true }, null], 1000, 700);
    expect(s[0]).toBe('tr');
    expect(s[1]).toBe('bl');
  });
});

describe('data mapping', () => {
  const resp = (status: number, body: unknown) => async () => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  it('a server without the steps route reads as no recorded steps, with a plain reason', async () => {
    const s = await loadSteps('r', 'v', { fetchImpl: resp(404, { detail: 'Not Found' }) });
    expect(s).toEqual({ kind: 'none', reason: 'This V4 server does not serve recorded steps yet.' });
  });
  it('available false carries the server\'s reason', async () => {
    const s = await loadSteps('r', 'v', { fetchImpl: resp(200, { ...makeSteps(), available: false, reason: 'A proposed layout was not searched.' }) });
    expect(s).toEqual({ kind: 'none', reason: 'A proposed layout was not searched.' });
  });
  it('a recorded answer is recorded, and a missing route is none', async () => {
    expect((await loadSteps('r', 'v', { fetchImpl: resp(200, makeSteps()) })).kind).toBe('recorded');
    expect((await loadSteps('r', 'v', { fetchImpl: resp(404, {}) })).kind).toBe('none');
  });
  it('an unknown schema is not read', async () => {
    const s = await loadSteps('r', 'v', { fetchImpl: resp(200, { ...makeSteps(), schema: 't2s-steps/2' }) });
    expect(s.kind).toBe('none');
  });
  it('quotes the brief only when a copy hashes to the run\'s brief_sha256', async () => {
    const w = await findBriefWords('run-x', 'v4-demo-3u-small-modules', '17e9c00fb056de86047794eee25da2e410c7007958110124be5623426bf29549');
    expect(w?.summary).toMatch(/^A 3U CubeSat that takes colour images/);
    expect(await findBriefWords('run-x', 'v4-demo-3u-small-modules', '0'.repeat(64))).toBeNull();
  });
  it('writes JSON the way Python json.dumps(indent=2) does', () => {
    expect(pyJsonDumps('{"a": 3.0, "b": [1, 2], "c": {}, "d": "é", "e": 1e-5, "f": []}')).toBe('{\n  "a": 3.0,\n  "b": [\n    1,\n    2\n  ],\n  "c": {},\n  "d": "\\u00e9",\n  "e": 1e-05,\n  "f": []\n}\n');
  });
  it('a run opens on the story; &explore and &chart open the Run screen', () => {
    expect(runModeFromSearch('?run=r')).toBe('story');
    expect(runModeFromSearch('?run=r&explore')).toBe('explore');
    expect(runModeFromSearch('?run=r&chart')).toBe('explore');
    expect(exploreHref('?run=r&step=4&frame=2', 'v4-s1')).toBe('?run=r&variant=v4-s1&explore');
  });
});

describe('the story screen', () => {
  const page = (search: string, steps: StepsLoad = rec(), v: RunView = view) =>
    text(renderToStaticMarkup(<StoryScreen view={v} search={search} exploreHref={() => '?explore'} stepsOverride={steps} briefOverride={null} />));
  it('keeps the honesty line, the counter and Explore the run on every step', () => {
    for (let i = 1; i <= 8; i += 1) {
      const h = page(`?run=${view.runId}&step=${i}`);
      expect(h).toContain('Conceptual design only, not flight-qualified');
      expect(h).toContain(`Step ${i}/8`);
      expect(h).toContain('Explore the detailed run screen');
      expect(h.split('Explore the detailed run screen').length - 1).toBe(1);
    }
  });
  it('shows status by shape and word, never colour alone', () => {
    const h = renderToStaticMarkup(<StoryScreen view={view} search={`?run=${view.runId}&step=6`} exploreHref={() => '?explore'} stepsOverride={rec()} briefOverride={null} />);
    expect(h).toContain('shape-ok');
    expect(text(h)).toContain('Certified');
  });
  it('a run with no certified layout says Not certified on its result', () => {
    const r = fromLive({ run: RELAY.run, compare: RELAY.compare, variants: RELAY.variants });
    const h = page(`?run=${r.runId}&step=8`, { kind: 'none', reason: 'x' }, r);
    expect(h).toContain('Not certified');
    expect(h).not.toContain('Certified, 9 of 9');
  });
  it('step 4 without steps tells the reader plainly', () => {
    expect(page(`?run=${view.runId}&step=4`, { kind: 'none', reason: 'This V4 server does not serve recorded steps yet.' })).toContain('This run has no recorded steps');
  });
});

describe('fixes from the critic (2026-11-15)', () => {
  const relayView = fromLive({ run: RELAY.run, compare: RELAY.compare, variants: RELAY.variants });
  const relayIn = (vid = 'v4-s1') => ({ view: relayView, vid, steps: { kind: 'none', reason: 'x' } as StepsLoad, briefWords: null });
  const lb = fromLive({ run: stRun as unknown as GetRunOut, compare: stCompare as unknown as CompareVariantsOut, variants: [stVarV4, stVarV1] as unknown as GetVariantOut[] });
  const S4 = stStepsV4 as unknown as GetStepsOut;
  const lbIn = (vid: string, s: GetStepsOut) => ({ view: lb, vid, steps: { kind: 'recorded', steps: s } as StepsLoad, briefWords: null });

  it('step 7 never shows a pass on the centre-of-mass rule a layout fails, and says what fails', () => {
    const sv = stepView(relayIn(), 6)!;
    const box = sv.callouts.find((c) => c.title === 'Centre of mass box')!;
    expect(box.status).toBe('unproven');
    expect(box.line).toContain('5.1 mm outside the ±20 mm box');
    expect(box.anchor.kind).toBe('point');
    const dist = sv.callouts.find((c) => c.id === 'com')!;
    expect(dist.title).toBe('Centre of mass distance');
    expect(dist.line).toBe("Within the brief's 40 mm of the centre.");
    expect(dist.anchor.kind).toBe('none');
    expect(sv.sentence).toBe('This layout fails the CDS centre-of-mass box by 5.1 mm along x. No layout in this run passes, which does not prove none exists.');
    expect(sv.scene.comTone).toBe('unproven');
    expect(sv.scene.measures.find((m) => m.id === 'com-0')?.label).toBe('5.1 mm outside');
    expect(sv.callouts.some((c) => /checks$/.test(c.title))).toBe(false);
    // One row for the cause, then the gaps on their own: proven clear, never "fails" beside a gap that passes.
    expect(sv.facts.map((f) => [f.text, f.value])).toEqual([['Centre of mass box', 'Fails in this layout'], ['Every gap', 'Proven clear']]);
    const lvRow = sv.numbers.find((n) => n.label === 'Layout check')!;
    expect(lvRow.measured).toBe('Gaps proven clear, but the centre of mass is outside the CDS box');
  });
  it('step 8 of a run that is not certified names the failure in one line', () => {
    const sv = stepView(relayIn(), 7)!;
    expect(sv.callouts[0].line).toBe('This layout fails the CDS centre-of-mass box by 5.1 mm along x.');
    expect(sv.callouts.filter((c) => /Not checked yet/.test(c.title))).toHaveLength(0);
    expect(sv.facts.filter((f) => /Not checked yet/.test(f.text))).toHaveLength(0);
  });
  it('the two centre-of-mass rules read differently: the brief distance and the CDS box', () => {
    const one = stepView(inp(rec()), 0)!.callouts.find((c) => c.id === 'com')!;
    expect([one.title, one.value?.value, one.value?.unit]).toEqual(['Centre of mass within', '40', 'mm']);
    expect(one.line).toBe('The centre of mass of the packed parts must lie within 40 mm of the envelope centre, the dashed ring.');
    const two = stepView(inp(rec()), 1)!.callouts.find((c) => c.id === 'combox')!;
    expect(two.value?.value).toBe('±20 / ±20 / ±70');
    expect(two.line).toBe('This is a second, stricter rule from the CubeSat spec (CDS Rev 14.1).');
  });
  it('step 4 builds the first-ranked layout in plain words, with the part mass boxed and the packer\'s own account', () => {
    const sv = stepView(lbIn(S4.variant_id, S4), 3, 0)!;
    expect(sv.answer).toBe('How the first-ranked layout is built, one part at a time.');
    expect(sv.callouts[0].line).toBe('First of 4. It goes against the near left wall, halfway up the frame, where a bracket can hold it.');
    expect(sv.callouts[0].value?.key).toBe('Mass');
    expect(sv.how).toContain('order the decoder placed the parts in');
    expect(sv.callouts.some((c) => c.id === 'in')).toBe(false);
    expect(sv.facts.some((f) => /Parts in|Mass placed/.test(f.text))).toBe(false);
  });
  it('step 5 starts by saying where it is going, names scores plainly and draws no ghosts', () => {
    const first = stepView(lbIn(S4.variant_id, S4), 4, 0)!;
    expect(first.sentence).toMatch(/^The search starts from the first layout it tried, which still breaks a rule\. .*the layout you just saw built\.$/);
    // A layout that breaks a rule shows why, never an unexplained violation total.
    expect(first.callouts.find((c) => c.id === 'score')?.value).toBeUndefined();
    expect(first.callouts.find((c) => c.id === 'score')?.line).toBe('It still breaks a rule, because the centre of mass sits 24.2 mm outside the CDS box.');
    expect(first.scene.ghosts).toHaveLength(0);
    expect(first.callouts.find((c) => c.id === 'score')?.short).toBe('Still breaks a rule');
    const later = stepView(lbIn(S4.variant_id, S4), 4, 7)!;
    expect(later.callouts.find((c) => c.id === 'score')?.value?.key).toBe('Lower is better');
    expect(later.callouts.find((c) => c.id === 'imp')?.line).toMatch(/^The score drops by 0\.0000\d+\.$/);
    expect(JSON.stringify(later.callouts)).not.toMatch(/%/);
    const last = stepView(lbIn(S4.variant_id, S4), 4, S4.search.improvements.length - 1)!;
    expect(last.scene.ghosts).toHaveLength(0);
    expect(fmtDelta(0.0000056)).toBe('0.0000056');
    expect(fmtDelta(0.024)).toBe('0.024');
    expect(brokenReason('Improvement 2 of 9, after 3 evaluations. It still has 1 part left out and the centre of mass 3.0 mm outside the CDS box.')).toBe('1 part is left out and the centre of mass sits 3.0 mm outside the CDS box');
  });
  it('the part that moved most is anchored to the model and outlined for a moment, with no trace or arrow', () => {
    const sv = stepView(inp(rec()), 4, 1)!;
    const mv = sv.callouts.find((c) => c.id === 'mover')!;
    expect(mv.anchor).toMatchObject({ kind: 'part', xray: true });
    expect(sv.scene.boxes.filter((b) => b.flash).map((b) => b.id)).toEqual([(mv.anchor as { id: string }).id]);
    expect(sv.scene.moveFrom).toBeNull();
    expect(mv.short).toBe('Moved 9 mm');
  });
  it('step 6 explains the packers and follows the picked variant', () => {
    expect(packersText(['V1', 'V4', 'V4'])).toBe('the Search packer and the Builder packer');
    const sv = stepView(relayIn('v4-s2'), 5)!;
    expect(sv.facts[0].value).toBe('Search layout, try 2 of 3');
    expect(sv.facts[1].value).toBe('Not certified, 6 of 8 checks pass');
  });
  it('pins are numbered 1, 2, 3 from left to right, only for callouts that point at the model', () => {
    const sv = stepView(inp(rec()), 2)!;
    const n = calloutNumbers(sv.callouts, sv.scene.boxes);
    expect([...n.values()].sort()).toEqual(Array.from({ length: n.size }, (_, i) => i + 1));
    const s7 = stepView(relayIn(), 6)!;
    expect(calloutNumbers(s7.callouts, s7.scene.boxes).has('com')).toBe(false);
  });
  it('a clicked part gets a callout saying what it is, its job, why it is here and how it is drawn', () => {
    const id = lb.variants[S4.variant_id].parts.find((p) => p.source === 'user')!.part_id;
    const c = partCallout(lbIn(S4.variant_id, S4), id)!;
    expect(c.title).toBe('Printed L-bracket 40 x 30 x 30 mm (2)'.replace('(2)', `(${id.split('.').pop()})`));
    expect(c.line).toMatch(/^Structure\. Your STL\. Drawn from your STL\.$/);
    expect(stlUrl(lb, lb.variants[S4.variant_id].parts.find((p) => p.part_id === id))).toBe(`/api/v4/files/runs/${lb.runId}/parts/${id}.stl`);
    expect(stlUrl(lb, lb.variants[S4.variant_id].parts.find((p) => p.shape === 'idealized_box'))).toBeNull();
  });
  it('sources keep code names on their own line, never as "name: explanation"', () => {
    for (let i = 0; i < 8; i += 1) {
      for (const src of stepView(relayIn(), i)!.sources) expect(src.from).not.toMatch(/\(t2s\.|certify_layout\)|compare_variants\)|parts\.chosen event:/);
    }
  });
});

describe('final review fixes (2026-11-15)', () => {
  const relayView = fromLive({ run: RELAY.run, compare: RELAY.compare, variants: RELAY.variants });
  const relayIn = (v: RunView = relayView, vid = 'v4-s1') => ({ view: v, vid, steps: { kind: 'none', reason: 'x' } as StepsLoad, briefWords: null });
  const lb = fromLive({ run: stRun as unknown as GetRunOut, compare: stCompare as unknown as CompareVariantsOut, variants: [stVarV4, stVarV1] as unknown as GetVariantOut[] });

  it('a live run never says no layout passes while variants are still packing', () => {
    const rows = relayView.rows.map((r, i) => (i < 2 ? { ...r, status: 'packing' as const, verdict: 'not_checked_yet' as const, certified: false } : r));
    const live: RunView = { ...relayView, status: 'running', rows };
    const sv = stepView(relayIn(live), 6)!;
    expect(sv.sentence).toContain('No layout has passed so far; 2 variants are still packing.');
    expect(sv.sentence).not.toMatch(/No layout in this run passes|does not prove none exists/);
    expect(stepView(relayIn(live), 7)!.sentence).toContain('no layout has passed so far; 2 variants are still packing');
    // the finished run keeps the final wording
    expect(stepView(relayIn(), 6)!.sentence).toContain('No layout in this run passes, which does not prove none exists.');
  });

  it('the layout check names its real cause: a part left out, with the gaps proven clear', () => {
    const v1 = stepView({ view: lb, vid: 'v1-s1', steps: { kind: 'none', reason: 'x' } as StepsLoad, briefWords: null }, 6)!;
    const row = v1.numbers.find((n) => n.label === 'Layout check')!;
    expect(row.measured).toBe('Gaps proven clear, but the centre of mass is outside the CDS box');
    expect(JSON.stringify(v1)).not.toMatch(/Parts clear each other and the walls|Not proven clear/);
  });

  it('a check that depends only on the parts fails for any layout, never "in this layout"', () => {
    const base = relayView.variants['v4-s1'];
    const checks = base.record.checks.map((c) => (c.check === 'required_subsystems' ? { ...c, passed: false, conclusive: false, sentence: 'The parts cover 3 of the 4 required subsystems.' } : c));
    const v: RunView = { ...relayView, variants: { ...relayView.variants, 'v4-s1': { ...base, record: { ...base.record, checks } } } };
    const sv = stepView(relayIn(v), 6)!;
    const sub = sv.facts.find((f) => f.text === 'Required subsystems')!;
    expect(sub.value).toBe('Fails for any layout');
    expect(sv.sentence).not.toContain('which does not prove none exists');
  });

  it('step 5 does not count the first layout tried as a better one', () => {
    const one = makeSteps();
    const s1 = { ...one, search: { ...one.search, recorded: 1, kept: 1, dropped: 0, improvements: [one.search.improvements[0]] } };
    const sv = stepView(inp(rec(s1)), 4, 0)!;
    expect(sv.answer).toBe('No better layout after the first one tried.');
    expect(sv.sentence).toContain('It found none better');
    expect(sv.sentence).not.toContain('Each frame after it');
  });

  it('the not-checked list of a custom container is one short line, with the notes behind More', () => {
    const items = ['Loads and vibration', 'Thermal', 'Power', 'Harness routing', 'Fields of view', 'Insertion order',
      "This is a custom container, a plain box 300 x 200 x 120 mm inside, not a CubeSat frame. They are V3's CubeSat frame model and the CDS centre-of-mass box.",
      'How each part is fixed to the container (brackets, rails, fasteners) is not checked.'];
    const u = splitUnchecked(items);
    expect(u.short).toBe('Loads and vibration, thermal, power, harness routing, fields of view, insertion order.');
    expect(u.more).toHaveLength(2);
    expect(u.box).toBe(true);
    expect(u.short).not.toContain('.,');
  });
});
