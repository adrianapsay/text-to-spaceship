// The cleanliness and transparency pass (docs/agent/04-story-brief.md, "What makes them easy on the eye" and
// "Transparency"): bare callouts with at most one short line, the longer text one hover away, one quiet "who decided"
// mark per step, failures worded from their proof, and step 5 moving one thing at a time.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { CompareVariantsOut, GetRunOut, GetStepsOut, GetVariantOut } from './types';
import { fromLive, type RunView } from './data';
import { N_STEPS, STEPS, stepView, type Callout, type StepsLoad } from './story';
import { CalloutCard } from './StageOverlay';
import { StoryScreen } from './StoryScreen';
import stRun from './test-data/steps/get_run.json';
import stCompare from './test-data/steps/compare.json';
import stVarV4 from './test-data/steps/get_variant.v4-s1.json';
import stStepsV4 from './test-data/steps/get_steps.v4-s1.json';
import stVarV1 from './test-data/steps/get_variant.v1-s1.json';
import stStepsV1 from './test-data/steps/get_steps.v1-s1.json';

const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/\s+/g, ' ');
const lb: RunView = fromLive({ run: stRun as unknown as GetRunOut, compare: stCompare as unknown as CompareVariantsOut, variants: [stVarV4, stVarV1] as unknown as GetVariantOut[] });
const S1 = stStepsV1 as unknown as GetStepsOut;
const S4 = stStepsV4 as unknown as GetStepsOut;
const rec = (s: GetStepsOut): StepsLoad => ({ kind: 'recorded', steps: s });
const inp = (vid: string, s: GetStepsOut) => ({ view: lb, vid, steps: rec(s), briefWords: null });

describe('callouts are bare annotation', () => {
  it('every short line on the model is a few words, never a paragraph', () => {
    for (const [vid, s] of [['v4-s1', S4], ['v1-s1', S1]] as const) {
      for (let i = 0; i < N_STEPS; i += 1) {
        for (const f of [0, 1, 3, 999]) {
          for (const c of stepView(inp(vid, s), i, f)!.callouts) if (c.short) expect(c.short.length, `${STEPS[i].key} ${c.id}: ${c.short}`).toBeLessThanOrEqual(44);
        }
      }
    }
  });
  it('a callout has no card markup, leaves out a key that repeats its title and keeps the long line for hover', () => {
    const c: Callout = { id: 'room', icon: 'room', title: 'Room', short: undefined, line: 'Inside the walls and the wall clearance.', anchor: { kind: 'none' }, value: { key: 'Room', value: '93.6', unit: 'mm' } };
    const h = renderToStaticMarkup(<CalloutCard c={c} />);
    expect(h).not.toContain('bv-key');
    expect(h).toContain('co-more');
    expect(h).toContain('tabindex="0"');
    const full = renderToStaticMarkup(<CalloutCard c={c} full />);
    expect(full).not.toContain('co-more');
    expect(text(full)).toContain('Inside the walls and the wall clearance.');
  });
  it('a key that adds meaning stays, on its own line under the title', () => {
    const c: Callout = { id: 'b', icon: 'box', title: 'Centre of mass box', anchor: { kind: 'none' }, value: { key: 'Outside by', value: '15.9', unit: 'mm' } };
    const h = renderToStaticMarkup(<CalloutCard c={c} />);
    expect(h).toContain('co-v');
    expect(text(h)).toContain('Outside by');
  });
  it('the phone list does not say the short line twice', () => {
    const c: Callout = { id: 'n', icon: 'next', title: 'Next', short: 'Dragonfly Aerospace Gecko', line: 'Dragonfly Aerospace Gecko goes in second.', anchor: { kind: 'none' } };
    expect(text(renderToStaticMarkup(<CalloutCard c={c} full />)).match(/Dragonfly Aerospace Gecko/g)).toHaveLength(1);
  });
});

describe('who decided each step', () => {
  it('every step carries at least one mark, and a packer\'s placing is a rule', () => {
    for (let i = 0; i < N_STEPS; i += 1) expect(stepView(inp('v4-s1', S4), i)!.who.length, STEPS[i].key).toBeGreaterThan(0);
    expect(stepView(inp('v4-s1', S4), 3)!.who.map((w) => w.kind)).toEqual(['rule']);
    expect(stepView(inp('v4-s1', S4), 6)!.who[0].kind).toBe('rule');
  });
  it('a proposed layout is marked as a model\'s proposal, never as a rule', () => {
    const proposed: RunView = { ...lb, variants: { ...lb.variants, 'v4-s1': { ...lb.variants['v4-s1'], record: { ...lb.variants['v4-s1'].record, packer: 'proposed' } } } };
    const sv = stepView({ view: proposed, vid: 'v4-s1', steps: rec(S4), briefWords: null }, 3)!;
    expect(sv.who.map((w) => w.kind)).toEqual(['model']);
    expect(sv.who[0].text).toMatch(/proposal/);
  });
  it('the marks render as a glyph and a word with the sentence for hover and screen readers', () => {
    const h = renderToStaticMarkup(<StoryScreen view={lb} search={`?run=${lb.runId}&step=4`} exploreHref={() => '?explore'} stepsOverride={rec(S4)} briefOverride={null} />);
    expect(h).toContain('class="who"');
    expect(h).toMatch(/aria-label="Rule\. The packer placed them by a fixed rule \(the Search layout, try 1 of 3\)\. The same try always gives the same layout\./);
  });
});

describe('failures are worded from their proof', () => {
  it('a check without a proof of impossibility never says it fails for any layout', () => {
    const sv = stepView(inp('v1-s1', S1), 6)!;
    for (const c of sv.callouts) if (c.status === 'unproven') expect(c.short).toBe('Fails in this layout');
    expect(JSON.stringify([sv.callouts, sv.facts])).not.toContain('Fails for any layout');
    expect(JSON.stringify(sv)).not.toMatch(/not proven/i);
  });
});

describe('step 5 moves one thing at a time', () => {
  it('no recorded frame draws ghosts or a move trace', () => {
    for (let f = 0; f < S4.search.improvements.length; f += 1) {
      const sv = stepView(inp('v4-s1', S4), 4, f)!;
      expect(sv.scene.ghosts).toHaveLength(0);
      expect(sv.scene.moveFrom).toBeNull();
      expect(sv.scene.boxes.filter((b) => b.flash).length).toBeLessThanOrEqual(1);
    }
  });
});
