// A custom container run (form factor 'custom', recorded from the real V4 service in test-data/live-custom-container.json):
// the Run screen draws a plain box with its inside size, never CubeSat rails or the CDS box, and says so in words.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import custom from './test-data/live-custom-container.json';
import demo from './test-data/live-demo-certified.json';
import type { CompareVariantsOut, GetRunOut, GetVariantOut } from './types';
import { fromLive, ruleFallback, RULE_TEXT, type RunView } from './data';
import { RunScreen } from './RunScreen';
import { stageFor, holderName } from './liveScene';
import { checkLabel } from './model';

type Rec = { run: GetRunOut; compare: CompareVariantsOut; variants: GetVariantOut[] };
const CUSTOM = custom as unknown as Rec;
const DEMO = demo as unknown as Rec;
const view = (r: Rec): RunView => fromLive({ run: r.run, compare: r.compare, variants: r.variants });
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');
const page = (r: Rec, vid?: string) => renderToStaticMarkup(<RunScreen view={view(r)} initialVariant={vid} />);

describe('custom container run', () => {
  const v = view(CUSTOM);
  const html = page(CUSTOM);
  const t = text(html);
  it('carries the container in the envelope, and no frame', () => {
    const env = v.variants[v.bestVariantId!].envelope;
    expect(env.form_factor).toBe('custom');
    expect(env.container?.inner_mm).toEqual([600, 400, 300]);
    expect(env.container?.cubesat).toBe(false);
    expect(env.com_box_mm).toEqual([40, 40, 150]);
    expect(v.parts.some((p) => p.role === 'frame')).toBe(false);
  });
  it('names the plain box and its inside size, never a CubeSat envelope', () => {
    expect(t).toContain('Flatsat lab case, 600 × 400 × 300 mm inside, a plain box, not a CubeSat');
    expect(t).toContain('packed in the custom container Flatsat lab case.');
    expect(t).not.toContain('custom envelope');
    expect(t).not.toContain('packed in custom');
  });
  it('offers no rails layer and labels the centre-of-mass box as the brief\'s', () => {
    expect(html).not.toMatch(/aria-pressed="(true|false)">Rails</);
    expect(t).not.toContain('Corner rails');
    expect(html).toMatch(/aria-pressed="false">CoM box</);
    expect(t).not.toMatch(/CDS centre-of-mass box, \d/);      // the legend line; Not checked yet names the CDS box as not applied
  });
  it('never shows CubeSat-only wording: the Stage 2 tag, the frame in the mass, the orbit in Not checked yet', () => {
    expect(t).toContain('VALIDATED for a plain box, not a CubeSat');
    expect(t).not.toContain('VALIDATED, ENGINEERING-CONSTRAINED');
    expect(t).toContain('of 6 kg, not counting the container');
    expect(t).not.toContain('with frame');
    expect(t).toContain('This is a custom container, Flatsat lab case, a plain box 600 x 400 x 300 mm inside, not a CubeSat frame.');
    expect(t).toContain('The CubeSat checks do not apply and were not run.');
    expect(t).not.toContain('Power over an orbit');
    expect(t).not.toContain('Launch loads');
  });
  it('reads the container check as words', () => {
    expect(checkLabel('container')).toBe('Custom container');
    expect(t).toContain('Custom container');
  });
  it('keeps the CubeSat run as it was', () => {
    const d = text(page(DEMO));
    expect(d).toContain('3U envelope, 100 × 100 × 340.5 mm');
    expect(page(DEMO)).toMatch(/>Rails</);
  });
});

// The rule text shown before explain_check answers (always, in a static render: effects do not run) or when it fails.
const CUBESAT_RULE_WORDS = /from the walls, rails|harness channel and bracket reserves|the frame, at catalog masses|frame and external hardware excluded|Nothing may reach past the end plate|CDS Rev 14.1 box/;

/** The custom recording with its best variant changed: one check failing (so its detail opens) and, optionally,
 * engineering_violations marked as not applying, the way the service writes it for a brief with no centre-of-mass box. */
function customWith(failing: string, naEngineering = false): Rec {
  const r = JSON.parse(JSON.stringify(CUSTOM)) as Rec;
  const g = r.variants.find((x) => x.variant.variant_id === r.run.best_variant_id)!;
  const v = g.variant;
  v.checks = v.checks.map((c) => (c.check === failing ? { ...c, passed: false }
    : naEngineering && c.check === 'engineering_violations'
      ? { check: c.check, passed: true, sentence: 'A custom container has no CubeSat frame, mounting or CDS centre-of-mass rules, and the brief gives no centre-of-mass box, so this check has nothing to measure.', source: c.source, applies: false }
      : c));
  const counted = v.checks.filter((c) => c.applies !== false);
  v.checks_total = counted.length;
  v.checks_passed = counted.filter((c) => c.passed).length;
  v.certified = false;
  v.verdict = 'not_certified';
  return r;
}

describe('rule text for a custom container run', () => {
  it('falls back to container wording, never the CubeSat frame', () => {
    for (const check of ['layout_validated', 'max_mass_kg', 'com_offset_max_mm', 'engineering_violations', 'container']) {
      expect(ruleFallback(check, true)).not.toMatch(CUBESAT_RULE_WORDS);
    }
    expect(ruleFallback('layout_validated', true)).toContain("container's inside faces");
    expect(ruleFallback('max_mass_kg', true)).toContain("container's own mass is not counted");
    expect(ruleFallback('layout_validated', false)).toBe(RULE_TEXT.layout_validated);
    expect(ruleFallback('max_mass_kg', false)).toContain('the frame');
    expect(ruleFallback('no_such_check', true)).toBeNull();
  });
  for (const check of ['layout_validated', 'max_mass_kg', 'engineering_violations', 'container']) {   // the checks this recording has
    it(`shows the container rule in the open ${check} detail before explain_check answers`, () => {
      const r = customWith(check);
      const html = page(r, r.run.best_variant_id!);
      const rule = html.match(/<p class="rule">([^<]*)<\/p>/)?.[1] ?? '';
      expect(rule).not.toBe('');
      expect(rule.replace(/&#x27;/g, "'")).toBe(ruleFallback(check, true));
      expect(rule).not.toMatch(CUBESAT_RULE_WORDS);
    });
  }
  it('keeps the CubeSat rule text for a CubeSat run', () => {
    expect(ruleFallback('layout_validated', false)).toMatch(CUBESAT_RULE_WORDS);
    expect(ruleFallback('engineering_violations', false)).toMatch(CUBESAT_RULE_WORDS);
  });
});

describe('a check that does not apply', () => {
  const r = customWith('max_mass_kg', true);
  const html = page(r, r.run.best_variant_id!);
  const t = text(html);
  it('is shown as Does not apply, never as a pass, and is left out of the count', () => {
    const v = r.variants.find((x) => x.variant.variant_id === r.run.best_variant_id)!.variant;
    expect(v.checks_total).toBe(v.checks.length - 1);
    expect(html).toContain('pill pill-na');
    expect(t).toContain('Does not apply');
    expect(t).toContain('Nothing to measure here, so it is not counted');
    expect(t).toContain(`fails 1 of ${v.checks_total} checks`);
    expect(t).toContain('1 more check does not apply here and is not counted.');
    expect(t).toContain(`${v.checks_passed} of ${v.checks_total} pass`);
    const row = html.match(/data-row="check:engineering_violations"[\s\S]*?<\/li>/)?.[0] ?? '';
    expect(row).toContain('Does not apply');
    expect(row).not.toContain('pill-ok');
  });
});

describe('the live view with a container run', () => {
  it('names the container on the model and never calls it a CubeSat frame', () => {
    const v = view(CUSTOM);
    const vid = v.bestVariantId!;
    const env = v.variants[vid].envelope;
    expect(holderName(env)).not.toMatch(/CubeSat/);
    const st = stageFor({ view: v, vid, phase: 'final' });
    const frame = st.callouts.find((c) => c.id === 'frame')!;
    expect(frame.title).toMatch(/^(Search|Builder) layout, try \d of \d$/);
    const bench = stageFor({ view: v, vid, phase: 'bench' });
    const fc = bench.callouts.find((c) => c.id === 'frame')!;
    expect(fc.title).toBe(holderName(env));
    expect(fc.short).toBe('A plain box, not a CubeSat.');
    expect(`${fc.line}`).toContain('CubeSat frame rules do not apply');
    expect(holderName(view(DEMO).variants[view(DEMO).bestVariantId!].envelope)).toBe('3U CubeSat frame');
  });
});
