// How the parts were packed, one part at a time (docs/agent/live/PACKING-STEPS-BRIEF.md): the walk's steps, where each
// part was when it went in, the sentence, the used length against its limit, the live view's step-through on the
// recorded run (test-data/steps-full, run-20261115-180419-57e7, recorded with the placement facts), the story showing
// the same sentence, and an older record (test-data/steps, no facts) still stepping through.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { LiveView, packFromSearch } from './LiveScreen';
import { screenFromSearch } from './data';
import { stageFor } from './liveScene';
import { PLAN, mockServer } from './liveMock';
import { loadLive, type RunView } from './data';
import { plainWords, theLayout, variantName, variantTip } from './model';
import { layoutName } from './activity';
import { decodedBox, finalBox, isShiftStep, packCount, packLabel, shortName, stepJson, usedLength, whySentence } from './packSteps';
import { CURRENT, PAPER_SUB, paperSub, stepView, type StoryInput } from './story';
import type { ActivityLine } from './activity';
import type { GetStepsOut, GetVariantOut } from './types';
import oldSteps from './test-data/steps/get_steps.v4-s1.json';
import oldVariant from './test-data/steps/get_variant.v4-s1.json';

const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');
const RUN_ID = 'run-20261115-180419-57e7';
const V4 = PLAN.find((p) => p.vid === 'v4-s1')!;
const S4 = V4.steps;
const OLD = oldSteps as unknown as GetStepsOut;

async function doneSample(): Promise<{ view: RunView; items: ActivityLine[] }> {
  const srv = mockServer({ offset: 40, hold: true, speed: 1, waiting: false }, () => Date.parse('2026-11-15T21:00:00Z'));
  const fetchImpl = async (url: string) => (await srv.handle(url)) ?? new Response('{}', { status: 404 });
  const view = await loadLive(RUN_ID, fetchImpl);
  const items = (await (await fetchImpl('/api/v4/activity?wait_s=0&limit=200')).json() as { items: ActivityLine[] }).items;
  return { view, items };
}

describe('the walk through the recorded packing', () => {
  it('has one step per part in the decoder\'s order, then the centre-of-mass shift', () => {
    const n = S4.placement.frames.length;
    expect(n).toBe(5);
    expect(S4.placement.shift?.mm).toBeCloseTo(48.611, 3);
    expect(packCount(S4)).toBe(n + 1);
    expect(packLabel(S4, 3)).toBe('Part 4 of 5');
    expect(isShiftStep(S4, n)).toBe(true);
    expect(packLabel(S4, n)).toBe('After the last part');
  });
  it('draws each part where the packer put it, before the shift, and in the final layout after it', () => {
    const f = S4.placement.frames[0];
    const shift = S4.placement.shift!.mm;
    expect(decodedBox(f).min[2]).toBeCloseTo(f.pose.world_min_mm[2] - shift, 3);
    expect(decodedBox(f).min[0]).toBeCloseTo(f.pose.world_min_mm[0], 3);
    expect(finalBox(f).min).toEqual(f.pose.world_min_mm);
  });
  it('says why in plain words, from the recorded facts only, with no colon constructions and no rejected corners', () => {
    for (const f of S4.placement.frames) {
      const s = whySentence(f, V4.get.parts);
      expect(s).not.toMatch(/[+-][xyz]\b|catalog orientation/);   // plain wall names; turned stays in the detail
      expect(s).toBe(f.why!.sentence);
      expect(s).not.toContain(':');
      expect(s).not.toMatch(/shorter than|better than|next corner/);
    }
    expect(S4.placement.frames[0].why!.sentence).toContain('Rests on the bottom end plate');
    expect(S4.placement.rule).toContain('free corner that keeps the used length shortest');
  });
  it('gives the used length against the room\'s length, growing or staying with each part', () => {
    const lens = S4.placement.frames.map((_, k) => usedLength(S4, k)!);
    expect(lens[0].before).toBeNull();
    expect(lens.every((l) => l.limit === 336.5)).toBe(true);
    for (let k = 1; k < lens.length; k += 1) {
      expect(lens[k].before).toBeCloseTo(lens[k - 1].value, 6);
      expect(lens[k].value).toBeGreaterThanOrEqual(lens[k - 1].value);
    }
    // after the shift the parts no longer start at the bottom end plate, so no length is shown against it
    expect(usedLength(S4, packCount(S4) - 1)).toBeNull();
  });
  it('shows the step\'s recorded numbers one click away, as get_steps gives them', () => {
    const j = JSON.parse(stepJson(S4, 1));
    expect(j.part_id).toBe(S4.placement.frames[1].part_id);
    expect(j.length_mm).toBe(S4.placement.frames[1].why!.length_mm);
    expect(JSON.parse(stepJson(S4, packCount(S4) - 1)).shift.mm).toBeCloseTo(48.611, 3);
  });
  it('names parts as the sentences do, without the parentheses', () => {
    expect(shortName('Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)')).toBe('Xiphos Q7 processor card');
    expect(shortName('GomSpace NanoCom AX100')).toBe('GomSpace NanoCom AX100');
  });
  it('steps through an older record without the facts: its own note, no length bar', () => {
    expect(OLD.placement.frames[0].why).toBeUndefined();
    expect(packCount(OLD)).toBe(OLD.placement.frames.length);
    expect(usedLength(OLD, 0)).toBeNull();
    const parts = (oldVariant as unknown as GetVariantOut).parts;
    expect(whySentence(OLD.placement.frames[0], parts)).not.toMatch(/^First of/);
    expect(decodedBox(OLD.placement.frames[0]).min).toEqual(OLD.placement.frames[0].pose.world_min_mm);
  });
});

describe('the stage while stepping', () => {
  const view = { runId: RUN_ID, variants: { 'v4-s1': { record: V4.get.variant, parts: V4.get.parts, envelope: V4.get.envelope, stale: false } }, source: { kind: 'live', runId: RUN_ID } } as unknown as RunView;
  it('shows the parts already in, lights the one going in, lowered in from above, and keeps the next parts off-frame', () => {
    const st = stageFor({ view, vid: 'v4-s1', phase: 'final', pack: { steps: S4, k: 2 } });
    const order = S4.placement.order;
    const by = new Map(st.scene.boxes.map((b) => [b.id, b]));
    expect(by.get(order[0])!.state).toBe('placed');
    expect(by.get(order[0])!.lit).toBeFalsy();
    expect(by.get(order[0])!.from).toBeUndefined();
    const cur = by.get(order[2])!;
    expect(cur.lit).toBe(true);
    expect(cur.min).toEqual(S4.placement.frames[2].why!.decoded_min_mm);
    expect(cur.from!.min[2]).toBeGreaterThan(V4.get.envelope.envelope_mm[2] / 2);
    expect(cur.from!.min[0]).toBe(cur.min[0]);
    expect(by.has(order[3])).toBe(false);
    expect(st.scene.boxes.filter((b) => b.lit).length).toBe(1);
    // one callout, pinned to the part going in, with the sentence on the model
    expect(st.callouts.length).toBe(1);
    expect(st.callouts[0].anchor).toEqual({ kind: 'part', id: order[2], xray: true });
    expect(st.callouts[0].expanded).toBe(true);
    expect(st.callouts[0].title).not.toContain('(');
    expect(st.callouts[0].line).toBe(S4.placement.frames[2].why!.sentence);
    // the camera fits the frame alone at every step, so the model is the focal point and never refits
    expect(st.scene.fit).toBe('frame');
    expect(stageFor({ view, vid: 'v4-s1', phase: 'final', pack: { steps: S4, k: 0 } }).scene.fit).toBe('frame');
    // under reduced motion nothing travels
    expect(stageFor({ view, vid: 'v4-s1', phase: 'final', reduced: true, pack: { steps: S4, k: 2 } }).scene.travelS).toBe(0);
  });
  it('after the last part, moves everything to the final layout and says the shift once', () => {
    const st = stageFor({ view, vid: 'v4-s1', phase: 'final', pack: { steps: S4, k: packCount(S4) - 1 } });
    expect(st.scene.boxes.every((b) => b.state === 'placed' && !b.lit)).toBe(true);
    const f = S4.placement.frames[0];
    expect(st.scene.boxes.find((b) => b.id === f.part_id)!.min).toEqual(f.pose.world_min_mm);
    expect(st.callouts.length).toBe(1);
    expect(st.callouts[0].line).toBe(S4.placement.shift!.sentence);
    const others = S4.placement.frames.map((_, k) => stageFor({ view, vid: 'v4-s1', phase: 'final', pack: { steps: S4, k } }).callouts[0].line ?? '');
    expect(others.filter((l) => l.includes('48.6 mm')).length).toBe(0);
  });
  it('draws the part going in in a colour no subsystem uses, so it never reads as a category', () => {
    expect(CURRENT).toBe('#18213d');
    for (const hex of Object.values(PAPER_SUB)) expect(hex.toLowerCase()).not.toBe(CURRENT);
    expect(paperSub('comms')).not.toBe(CURRENT);
    expect(paperSub(null)).not.toBe(CURRENT);
  });
});

describe('the live view\'s step-through on the recorded run', () => {
  it('offers one control to see how the finished layout was packed', async () => {
    const { view, items } = await doneSample();
    const h = renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{}} shown={{}} loaded nowMs={0} />);
    expect(text(h)).toContain('See how it was packed');
    expect((h.match(/class="pk-open"/g) ?? []).length).toBe(1);
  });
  it('turns the stage into Adrian\'s sketch: part k of n with arrows, the used length against its limit, the way back', async () => {
    const { view, items } = await doneSample();
    const h = renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{}} shown={{}} loaded nowMs={0}
      initialPack={{ vid: 'v4-s1', k: 3 }} steps={{ 'v4-s1': { kind: 'recorded', steps: S4 } }} />);
    const t = text(h);
    expect(h).toContain('data-pack="on"');
    expect(t).toContain('Part 4 of 5');
    expect(h).toContain('aria-label="Previous part"');
    expect(h).toContain('aria-label="Next part"');
    expect(t).toContain('Back to the live view');
    const len = S4.placement.frames[3].why!;
    expect(t).toContain(`${len.length_mm.toFixed(1)} / ${len.limit_mm.toFixed(1)} mm`);
    expect(t).toContain('Used length');
    // the panel says the rule once, and the code panel gives the call that returns the facts
    expect(t).toContain(S4.placement.rule!);
    expect(t).toContain('get_steps');
    expect(t).toContain(`"run_id" : "${RUN_ID}"`);
    expect(t).toContain('The Search layout, try 1 of 1, one part at a time.');
    expect(t).toContain('(Internally: packer V4, seed 1.)');
    // the code panel's comment names the layout plainly; the packer and seed stay in the hover text
    expect(t).toContain('// the Search layout, try 1 of 1; placement.frames[3], trimmed');
    expect(t).not.toContain('packer V4, seed 1;');
    // the strip is the packing order, the current part marked
    expect(t).toContain('The packing order');
    expect(t).toContain('5 parts, in the order the packer placed them, then the centre-of-mass shift');
    expect((h.match(/aria-current="step"/g) ?? []).length).toBe(1);
    // the legend says what the accent colour means
    expect(t).toContain('The part going in now, drawn dark');
    expect(t).not.toContain('See how it was packed');
  });
  it('says plainly when a layout has no recorded order', async () => {
    const { view, items } = await doneSample();
    const t = text(renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{}} shown={{}} loaded nowMs={0}
      initialPack={{ vid: 'v4-s1', k: 0 }} steps={{ 'v4-s1': { kind: 'none', reason: 'This variant was packed before V4 recorded the packer\'s steps.' } }} />));
    expect(t).toContain('No recorded placing order for this layout.');
    expect(t).toContain('Back to the live view');
  });
});

describe('the story shows the same sentence', () => {
  it('in its placing step, from the same recorded facts', async () => {
    const { view } = await doneSample();
    const v = view.variants['v4-s1'];
    const inp: StoryInput = { view, vid: 'v4-s1', steps: { kind: 'recorded', steps: S4 }, briefWords: null, reducedMotion: true };
    const sv = stepView(inp, 3, 1);
    expect(v).toBeTruthy();
    expect(sv).not.toBeNull();
    const c = sv!.callouts.find((x) => x.id === 'placing')!;
    expect(c.line).toContain(S4.placement.frames[1].why!.sentence);
    expect(c.expanded).toBe(true);    // on the model, not only on hover
  });
});

describe('a link to one part going in', () => {
  it('opens the live view on the step-through at that part, counted from 1', () => {
    expect(screenFromSearch('?pack=v4-s1&part=3')).toBe('live');
    expect(packFromSearch('?pack=v4-s1&part=3')).toEqual({ vid: 'v4-s1', k: 2 });
    expect(packFromSearch('?mock=40&mock_hold&pack=v4-s1')).toEqual({ vid: 'v4-s1', k: 0 });
    expect(packFromSearch('?pack=v4-s1&part=0')).toEqual({ vid: 'v4-s1', k: 0 });
    expect(packFromSearch('?mock')).toBeNull();
  });
});

describe('layout names people can read (Adrian, 2026-11-16)', () => {
  const run = [{ packer: 'V4', seed: 1, variant_id: 'v4-s1' }, { packer: 'V4', seed: 2, variant_id: 'v4-s2' }, { packer: 'V4', seed: 3, variant_id: 'v4-s3' },
    { packer: 'V1', seed: 1, variant_id: 'v1-s1' }, { packer: 'V1', seed: 2, variant_id: 'v1-s2' }, { packer: 'V1', seed: 3, variant_id: 'v1-s3' }];
  it('names a layout by its packer kind and which try it is, the internal name one hover away', () => {
    expect(variantName(run[0], run)).toBe('Search layout, try 1 of 3');
    expect(variantName(run[4], run)).toBe('Builder layout, try 2 of 3');
    expect(variantName(run[0])).toBe('Search layout, try 1');
    expect(variantName({ packer: 'V8', seed: 2, variant_id: 'v8-s2' }, [...run, { packer: 'V8', seed: 2, variant_id: 'v8-s2' }])).toBe('Packer V8 layout, try 1 of 1');
    expect(variantName({ packer: 'V9', seed: 1, variant_id: 'v9-s1' }, [...run, { packer: 'V9', seed: 1, variant_id: 'v9-s1' }])).toBe('Trade-off layout, try 1 of 1');
    // your agent's own layouts, in plain words, the id one hover away
    expect(variantName({ packer: 'proposed', seed: null, variant_id: 'p1' })).toBe("Your agent's layout");
    expect(variantName({ packer: 'proposed', seed: null, variant_id: 'p2' })).toBe("Your agent's layout 2");
    expect(variantName({ packer: 'V4', seed: 1, variant_id: 'p3' })).toBe("Your agent's layout 3");
    expect(variantTip({ packer: 'proposed', seed: null, variant_id: 'p1' })).toContain('(Internally: p1.)');
    expect(layoutName('p2')).toBe("Your agent's layout 2");
    expect(theLayout("Your agent's layout 2", true)).toBe("Your agent's layout 2");
    expect(theLayout('Search layout, try 1 of 3')).toBe('the Search layout, try 1 of 3');
    // layouts added later with a longer search: every name in the run is different, and says how it differs
    const more = [...run.map((r) => ({ ...r, budget_evals: 2000, form_factor: '3U' })),
      ...[1, 2, 3].map((k) => ({ packer: 'V4', seed: k, variant_id: `v4-s${k}-r2`, budget_evals: 10000, form_factor: '3U' }))];
    const names = more.map((r) => variantName(r, more));
    expect(new Set(names).size).toBe(names.length);
    expect(variantName(more[0], more)).toBe('Search layout, try 1 of 6');
    expect(variantName(more[6], more)).toBe('Search layout, try 4 of 6, a longer search, 10,000 evaluations');
    expect(variantTip(more[6], more)).toContain('(Internally: v4-s1-r2, packer V4, seed 1.)');
    expect(variantTip(more[0], more)).toContain('(Internally: packer V4, seed 1.)');
    expect(variantTip(run[0], run)).toBe('The search breeds better part orders and polishes the best. Each try starts from a different random point, so the three tries can end up different. (Internally: packer V4, seed 1.)');
    expect(layoutName('v1-s2', null, run)).toBe('Builder layout, try 2 of 3');
    // text a server stored before the names reads the same way
    expect(plainWords('v4-s1 started packing with V4 seed 1.')).toBe('v4-s1 started packing with Search layout, try 1.');
    // a layout added at another size counts on from the run's tries, and says the size
    const sized = [...run.map((r) => ({ ...r, form_factor: '3U' })), { packer: 'V4', seed: 1, variant_id: 'v4-s1-6u', form_factor: '6U' }];
    expect(variantName(sized[6], sized)).toBe('Search layout, try 4 of 4, in a 6U');
  });
});
