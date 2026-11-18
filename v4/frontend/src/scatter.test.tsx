// The variants explorer: grouping, ticks, centre-of-mass margin, and the chart's render on a real recorded run.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import demo from './test-data/live-demo-certified.json';
import type { CompareRow, CompareVariantsOut, GetRunOut, GetVariantOut } from './types';
import { fromLive } from './data';
import { comLimit, comMarginText, membersText, niceTicks, plotPoints } from './scatter';
import { Explorer } from './Explorer';

const D = demo as unknown as { run: GetRunOut; compare: CompareVariantsOut; variants: GetVariantOut[] };
const view = fromLive(D);
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/\s+/g, ' ');
const row = (o: Partial<CompareRow>): CompareRow => ({ variant_id: 'x', certified: false, checks_passed: 0, checks_total: 9, fill_pct: 10, mass_kg: 1,
  com_offset_mm: 5, min_clearance_mm: 3, min_clearance_exact: false, packer: 'V4', seed: 1, status: 'done', verdict: 'not_certified', ...o });

describe('scatter rules', () => {
  it('groups variants on the same spot, never mixing certified with not certified, and keeps unplottable ones aside', () => {
    const { points, unplotted } = plotPoints([
      row({ variant_id: 'a', certified: true, verdict: 'certified' }), row({ variant_id: 'b', certified: true, verdict: 'certified' }),
      row({ variant_id: 'c' }), row({ variant_id: 'd', fill_pct: null, status: 'timed_out' }), row({ variant_id: 'e', mass_kg: 2 })]);
    expect(points.map((p) => p.ids)).toEqual([['a', 'b', 'c'], ['e']]);
    expect(points.map((p) => p.certified)).toEqual(['mixed', 'none']);
    expect(membersText(points[0])).toBe('2 certified and 1 not certified');
    expect(plotPoints([row({ certified: true, verdict: 'certified' })]).points[0].certified).toBe('all');
    expect(unplotted.map((r) => r.variant_id)).toEqual(['d']);
  });
  it('makes round ticks that cover the range', () => {
    expect(niceTicks(0, 24.6, 4)).toEqual([0, 10, 20, 30]);
    expect(niceTicks(1.17, 3.06, 5)).toEqual([1, 1.5, 2, 2.5, 3, 3.5]);
    const t = niceTicks(1.2, 1.2, 4);
    expect(t[0]).toBeLessThan(1.2);
    expect(t[t.length - 1]).toBeGreaterThan(1.2);
  });
  it('says the centre-of-mass margin against the brief limit', () => {
    expect(comMarginText(15.1, 40)).toBe('Centre of mass margin 24.9 mm, offset 15.1 of 40 mm');
    expect(comMarginText(43.1, 40)).toBe('Centre of mass 3.1 mm over the limit, offset 43.1 of 40 mm');
    expect(comMarginText(10, null)).toBe('Centre of mass 10.0 mm from the centre, and the brief sets no limit');
    expect(comMarginText(null, 40)).toBeNull();
    expect(comLimit(view.variants['v4-s1'].record)).toBe(40);
  });
});

describe('the explorer on a recorded run', () => {
  const html = renderToStaticMarkup(<Explorer view={view} current="v4-s1" onOpen={() => undefined} onClose={() => undefined} />);
  const t = text(html);
  it('draws one mark per spot with its count, certified and not certified in shape and word', () => {
    expect(t).toContain('6 variants, 3 certified.');
    expect((html.match(/class="pt-cert"/g) ?? []).length).toBe(2);   // one legend key, one mark for the three V4 seeds
    expect((html.match(/<path d="M[^"]+" class="pt-not"/g) ?? []).length).toBe(2);   // one legend key, one mark for V1
    expect(t).toContain('×3');
    expect(t).toContain('Certified');
    expect(t).toContain('Not certified');
    expect(t).toContain('Mass limit, 3 kg');
  });
  it('marks the open layout and names every variant at a spot for screen readers', () => {
    expect(html).toMatch(/aria-label="Search layout, try 1 of 3, Certified, all 9 checks pass; Search layout, try 2 of 3, [^"]*Opens Search layout, try 1 of 3\." aria-pressed="true"/);
  });
});
