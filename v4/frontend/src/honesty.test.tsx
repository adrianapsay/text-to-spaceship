// Story copy built from the run's own data (story review, 2026-11-15, items 1 to 10) and the two features merged from
// t2s/v4: a check that does not apply, and a custom container that is never called a CubeSat.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import custom from './test-data/live-custom-container.json';
import type { CheckResult, CompareVariantsOut, GetRunOut, GetStepsOut, GetVariantOut } from './types';
import { fromLive, type RunView } from './data';
import { N_STEPS, runWord, stepView, tiedFirst, type StepsLoad } from './story';
import { StoryScreen } from './StoryScreen';
import { spreadPins } from './StageOverlay';
import stRun from './test-data/steps/get_run.json';
import stCompare from './test-data/steps/compare.json';
import stVarV4 from './test-data/steps/get_variant.v4-s1.json';
import stStepsV4 from './test-data/steps/get_steps.v4-s1.json';
import stVarV1 from './test-data/steps/get_variant.v1-s1.json';
import stStepsV1 from './test-data/steps/get_steps.v1-s1.json';

type Rec = { run: GetRunOut; compare: CompareVariantsOut; variants: GetVariantOut[] };
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');
const NONE: StepsLoad = { kind: 'none', reason: 'x' };

// The L-bracket run: three V4 variants certified and tied at 1.8 % fill, three V1 variants not certified.
const lb: RunView = fromLive({ run: stRun as unknown as GetRunOut, compare: stCompare as unknown as CompareVariantsOut, variants: [stVarV4, stVarV1] as unknown as GetVariantOut[] });
const S1 = stStepsV1 as unknown as GetStepsOut;
const S4 = stStepsV4 as unknown as GetStepsOut;
const lbIn = (vid: string, s: GetStepsOut | null) => ({ view: lb, vid, steps: s ? { kind: 'recorded', steps: s } as StepsLoad : NONE, briefWords: null });
const allText = (inp: Parameters<typeof stepView>[0]) => Array.from({ length: N_STEPS }, (_, i) => JSON.stringify(stepView(inp, i, 999))).join(' ');

describe('a variant that fails, in a run that has certified layouts (item 1)', () => {
  it('step 7 never says no layout passes, and names the one that does', () => {
    const sv = stepView(lbIn('v1-s1', S1), 6)!;
    expect(sv.sentence).not.toMatch(/found no layout that passes|No layout in this run passes/);
    expect(sv.sentence).toContain('Another layout in this run passes every check');
    expect(sv.sentence).toContain('Search layout, try 1 of 3 passes.');
  });
  it('step 8 never calls it the closest layout, and says the run has certified ones', () => {
    const sv = stepView(lbIn('v1-s1', S1), 7)!;
    expect(sv.sentence).not.toContain('closest');
    expect(sv.sentence).toContain('Builder layout, try 1 of 3 is not certified, but this run has 3 certified layouts; Search layout, try 1 of 3 is ranked first.');
  });
  it('the header says its verdict is the run\'s, so it never reads as the failing layout\'s', () => {
    expect(runWord('certified', 'Certified')).toBe('Run certified');
    expect(runWord('no_certified_layout', 'No certified layout')).toBe('No certified layout');
    const h = text(renderToStaticMarkup(<StoryScreen view={lb} search={`?run=${lb.runId}&step=7&variant=v1-s1`} exploreHref={() => '?explore'} stepsOverride={{ kind: 'recorded', steps: S1 }} briefOverride={null} />));
    expect(h).toContain('Run certified');
  });
});

describe('step 5 and step 7 agree on the centre of mass (item 2)', () => {
  it('the last recorded frame gives the certifier\'s number and axis, not the search\'s sum over the axes', () => {
    const n = S1.search.improvements.length;
    const last = stepView(lbIn('v1-s1', S1), 4, n - 1)!;
    const score = last.callouts.find((c) => c.id === 'score')!;
    expect(S1.search.improvements[n - 1].note).toContain('22.2 mm outside the CDS box');     // the old recorded note
    expect(score.line).toContain('the centre of mass sits 19.9 mm outside the CDS box along y');
    expect(score.line).not.toContain('22.2');
    const checks = stepView(lbIn('v1-s1', S1), 6)!;
    expect(checks.sentence).toContain('19.9 mm along y');
  });
});

describe('ties are said, never "best" (item 3)', () => {
  it('counts the rows tied with the first on verdict, checks and fill', () => {
    expect(tiedFirst(lb.rows)).toBe(2);
    expect(tiedFirst([{ certified: true, checks_passed: 9, fill_pct: 2 }, { certified: true, checks_passed: 9, fill_pct: 1.8 }])).toBe(0);
  });
  it('step 6 tags the first tile "Ranked first, tied on fill", never "Best certified"', () => {
    const h = text(renderToStaticMarkup(<StoryScreen view={lb} search={`?run=${lb.runId}&step=6`} exploreHref={() => '?explore'} stepsOverride={{ kind: 'recorded', steps: S4 }} briefOverride={null} />));
    expect(h).toContain('Ranked first, tied on fill');
    expect(h).not.toMatch(/Best certified|the winning/);
  });
  it('step 4 calls it the first-ranked layout, not the winning one', () => {
    expect(stepView(lbIn('v4-s1', S4), 3, 0)!.answer).toBe('How the first-ranked layout is built, one part at a time.');
  });
});

describe('what the certifier proved, without claiming more (items 4 and 6)', () => {
  it('step 7 says how the gaps were proved and that masses are not weighed', () => {
    const sv = stepView(lbIn('v4-s1', S4), 6)!;
    expect(sv.sentence).not.toContain('taken on trust');
    expect(sv.sentence).not.toContain('exact boxes');
    expect(sv.sentence).toMatch(/^The certifier proved every gap (exactly|as a lower bound) on /);
    expect(sv.sentence).toContain('boxes of catalog size');
    expect(sv.sentence).toContain('The masses are catalog and brief figures, not weighed.');
  });
  it('step 8 has no code words and no "proof" for a layout that has none', () => {
    for (const vid of ['v4-s1', 'v1-s1']) {
      const s = JSON.stringify(stepView(lbIn(vid, null), 7));
      expect(s).not.toMatch(/VALIDATED|Stage 2|INFEASIBLE|Proof/);
    }
    // The gaps V1 placed are proven clear: the row says so, and the cause (a part left out) is named elsewhere.
    const sv8 = stepView(lbIn('v1-s1', null), 7)!;
    expect(sv8.facts.find((x) => x.text === 'Every gap')!.value).toBe('Proven clear');
    expect(sv8.facts.some((x) => /Parts clear each other/.test(x.text))).toBe(false);
  });
});

describe('one callout per check, and room for the mass (item 5)', () => {
  it('the brief\'s centre-of-mass distance shows once on step 7, and the mass keeps its slot', () => {
    const sv = stepView(lbIn('v1-s1', S1), 6)!;
    const dist = sv.callouts.filter((c) => /Centre of mass distance/.test(c.title) || /More than the brief/.test(c.line ?? ''));
    expect(dist).toHaveLength(1);
    expect(sv.callouts.some((c) => c.id === 'mass')).toBe(true);
  });
});

describe('step 2 names the colour it draws (item 8)', () => {
  it('the room is tan, not grey', () => {
    const sv = stepView(lbIn('v4-s1', null), 1)!;
    expect(sv.sentence).toContain('tan box is the room');
    expect(sv.sentence).not.toContain('Grey');
  });
});

describe('phone pins never cover each other (item 10)', () => {
  it('moves a pin that would sit on another', () => {
    const out = spreadPins([{ x: 100, y: 100 }, { x: 104, y: 102 }, null, { x: 300, y: 40 }]);
    expect(out[0]).toEqual({ x: 100, y: 100 });
    expect(Math.hypot(out[1]!.x - 100, out[1]!.y - 100)).toBeGreaterThanOrEqual(22);
    expect(out[2]).toBeNull();
    expect(out[3]).toEqual({ x: 300, y: 40 });
  });
});

// ---------------------------------------------------------------------------------------------- custom container
const CUSTOM = custom as unknown as Rec;
const cv = fromLive({ run: CUSTOM.run, compare: CUSTOM.compare, variants: CUSTOM.variants });
const cIn = (v: RunView = cv) => ({ view: v, vid: v.bestVariantId, steps: NONE, briefWords: null });

/** The same run with a brief that gives no centre-of-mass box: engineering_violations does not apply. */
function withoutComBox(): RunView {
  const r = JSON.parse(JSON.stringify(CUSTOM)) as Rec;
  for (const g of r.variants) {
    g.envelope.com_box_mm = null;
    const checks = g.variant.checks as CheckResult[];
    const ev = checks.find((c) => c.check === 'engineering_violations')!;
    ev.applies = false;
    ev.sentence = "Nothing to measure. The brief gives no centre-of-mass box (container.com_box_mm), and the CubeSat rules this check holds do not apply to a custom container.";
    g.variant.checks_total = checks.filter((c) => c.applies !== false).length;
    g.variant.checks_passed = checks.filter((c) => c.applies !== false && c.passed).length;
  }
  for (const row of r.compare.rows) { row.checks_total -= 1; row.checks_passed -= 1; }
  return fromLive({ run: r.run, compare: r.compare, variants: r.variants });
}

describe('a custom container run in the story', () => {
  it('never says CubeSat certified anywhere in the eight steps, and no main view shows the CDS box, rails or a frame', () => {
    const s = allText(cIn());
    expect(s).not.toMatch(/CubeSat certified|certified CubeSat|(?<!not a )CubeSat certification/);
    expect(s).toContain('not a CubeSat certification');
    for (let i = 0; i < N_STEPS; i += 1) {
      const sv = stepView(cIn(), i, 999)!;
      // "has no rails to avoid" and "No frame, your container is a plain box" say what is absent, so they are allowed
      const main = JSON.stringify([sv.answer, sv.sentence, sv.callouts, sv.facts]).replace('has no rails to avoid', '').replace('No frame, your container is a plain box', '');
      expect(main, sv.key).not.toMatch(/CDS|[Rr]ails?\b|\bframe\b|VALIDATED|Stage 2/);
    }
  });
  it('step 1 shows the container\'s inside size, not a CubeSat size', () => {
    const sv = stepView(cIn(), 0)!;
    const size = sv.callouts.find((c) => c.id === 'size')!;
    expect(size.title).toBe('Container');
    expect(size.value).toEqual({ key: 'Inside', value: '600 × 400 × 300', unit: 'mm' });
    expect(sv.facts[0].text).toBe('Flatsat lab case, 600 by 400 by 300 mm inside, a plain box, not a CubeSat');
  });
  it('step 2 shows the user\'s box: room inside the wall clearance, no rails, the brief\'s own centre-of-mass box', () => {
    const sv = stepView(cIn(), 1)!;
    expect(sv.answer).toBe('Parts may use your container, 597.6 by 397.6 by 297.6 mm inside the wall clearance.');
    expect(sv.callouts.map((c) => c.id)).toEqual(['room', 'combox', 'gap']);
    expect(sv.callouts.find((c) => c.id === 'combox')!.line).toBe("The brief's own box for the centre of mass.");
    expect(sv.scene.space).toEqual({ mayUse: true, mustKeep: true, mustAvoid: false });
  });
  it('step 8 says certified for a plain box', () => {
    const sv = stepView(cIn(), 7)!;
    expect(sv.sentence).toContain('passes every check for a plain box. It is not a CubeSat certification.');
    expect(sv.numbers[0].measured).toBe('Certified for a plain box');
  });
});

describe('a check that does not apply (applies: false)', () => {
  const v = withoutComBox();
  it('step 7 shows it as Does not apply, never a pass, and leaves it out of the count', () => {
    const sv = stepView(cIn(v), 6)!;
    const row = sv.numbers.find((n) => n.label === 'Engineering rules')!;
    expect(row.status).toBe('na');
    expect(row.measured).toBe('Does not apply');
    const rec = v.variants[v.bestVariantId!].record;
    expect(sv.answer).toBe(`All ${rec.checks_total} checks pass.`);
    expect(sv.sentence).toContain('Engineering rules does not apply here and is not counted.');
    expect(sv.facts.some((f) => f.text === 'Engineering rules' && f.value === 'Does not apply, not counted')).toBe(true);
  });
  it('step 8 says it too, and the count says one did not apply', () => {
    const sv = stepView(cIn(v), 7)!;
    expect(sv.facts.some((f) => f.value === 'Does not apply, not counted')).toBe(true);
    expect(sv.numbers.find((n) => n.label === 'Checks')!.measured).toMatch(/, and 1 that does not apply$/);
  });
  it('step 2 says the brief gives no centre-of-mass box and draws none', () => {
    const sv = stepView(cIn(v), 1)!;
    expect(sv.callouts.map((c) => c.id)).toEqual(['room', 'gap']);
    expect(sv.scene.space.mustKeep).toBe(false);
    expect(sv.sentence).toContain('the brief gives no centre-of-mass box');
  });
  it('the story screen renders it with the Does not apply word', () => {
    const h = text(renderToStaticMarkup(<StoryScreen view={v} search={`?run=${v.runId}&step=7`} exploreHref={() => '?explore'} stepsOverride={NONE} briefOverride={null} />));
    expect(h).toContain('Does not apply');
  });
});

// ---------------------------------------------------------------------------------------------- a live run
describe('a live run whose variant is still packing', () => {
  const live = (): RunView => {
    const v = JSON.parse(JSON.stringify(lb)) as RunView;
    v.status = 'running'; v.verdict = 'not_checked_yet';
    const r = v.variants['v4-s1'].record;
    r.status = 'packing'; r.verdict = 'not_checked_yet'; r.certified = false; r.placements = []; r.evals_used = null;
    r.checks = []; r.checks_passed = 0; r.checks_total = 0;
    return v;
  };
  it('reaches step 4 and says it is packing now, never "Loading" or the budget as evaluations used', async () => {
    const { reachedSteps } = await import('./story');
    const v = live();
    expect(reachedSteps(v, 'v4-s1')).toBe(4);
    const inp = { view: v, vid: 'v4-s1', steps: { kind: 'loading' } as StepsLoad, briefWords: null };
    for (const step of [3, 4]) {
      const sv = stepView(inp, step)!;
      expect(sv.answer).toMatch(/^Search layout, try 1( of \d)? is packing now\.$/);
      expect(JSON.stringify(sv)).not.toMatch(/Loading|Evaluations used|final layout shows/);
      expect(sv.scene.boxes.every((b) => b.state === 'bench')).toBe(true);
    }
  });
});
