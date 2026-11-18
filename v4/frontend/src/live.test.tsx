// The Run screen against payloads recorded from the real V4 API (test-data/*.json, two runs made with v4/t2s4 run on
// 2026-11-15): one certified run (v4-demo-3u-small-modules) and one that ends with no certified layout
// (simple-3u-amateur-relay). Checks that the client types match the real keys and that the screen reads plainly.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import demo from './test-data/live-demo-certified.json';
import relay from './test-data/live-relay-no-certified.json';
import custom from './test-data/live-custom-container.json';
import type { CompareVariantsOut, GetRunOut, GetVariantOut } from './types';
import { fromLive, verdictReason, type RunView } from './data';
import { PartWhy, RunScreen } from './RunScreen';
import { checkMeta, checkNamesToWords, fmtVal, hintText, startVariant } from './model';

type Rec = { run: GetRunOut; compare: CompareVariantsOut; variants: GetVariantOut[] };
const DEMO = demo as unknown as Rec;
const RELAY = relay as unknown as Rec;
const CUSTOM = custom as unknown as Rec;
const view = (r: Rec): RunView => fromLive({ run: r.run, compare: r.compare, variants: r.variants });
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');
const page = (r: Rec, vid?: string) => renderToStaticMarkup(<RunScreen view={view(r)} initialVariant={vid} />);

// The keys contract.py sends for each model (pydantic serialises every field, None as null). If the server adds or
// drops a field, this fails and types.ts must follow.
const KEYS: Record<string, string[]> = {
  GetRunOut: ['run_id', 'status', 'verdict', 'brief_rev', 'best_variant_id', 'events', 'last_seq'],
  CompareVariantsOut: ['run_id', 'brief_rev', 'rows'],
  CompareRow: ['variant_id', 'certified', 'checks_passed', 'checks_total', 'fill_pct', 'mass_kg', 'com_offset_mm',
    'min_clearance_mm', 'min_clearance_exact', 'packer', 'seed', 'status', 'verdict', 'idealized_parts'],
  GetVariantOut: ['run_id', 'brief_rev', 'stale', 'variant', 'parts', 'envelope', 'labels'],
  VariantRecord: ['variant_id', 'run_id', 'brief_rev', 'packer', 'seed', 'form_factor', 'status', 'verdict', 'certified',
    'checks_passed', 'checks_total', 'checks', 'failures', 'metrics', 'placements', 'unplaced', 'pairs', 'levels',
    'violations', 'budget_evals', 'evals_used', 'setup_s', 'pack_s', 'certify_s', 'bom'],
  CheckResult: ['check', 'passed', 'sentence', 'measured', 'limit', 'unit', 'parts', 'level', 'source', 'conclusive'],
  Failure: ['check', 'parts', 'measured', 'limit', 'unit', 'level', 'hint'],
  Hint: ['axis', 'mm', 'direction'],
  VariantMetrics: ['fill_pct', 'mass_kg', 'mass_packed_kg', 'mass_external_kg', 'mass_frame_kg', 'mass_limit_kg', 'com_mm',
    'com_offset_mm', 'min_clearance_mm', 'min_clearance_exact', 'min_clearance_pair', 'overflow_mm'],
  Placement: ['part_id', 'orient', 'position_mm', 'world_min_mm', 'world_max_mm'],
  PairCheck: ['a', 'b', 'level', 'gap_lb_mm', 'required_mm', 'ok'],
  BomRow: ['part_id', 'name', 'qty', 'mass_kg', 'line_mass_kg', 'vendor', 'source_url', 'role', 'mass_source'],
  RunPart: ['part_id', 'catalog_id', 'name', 'vendor', 'category', 'subsystem', 'role', 'mass_kg', 'mass_source',
    'source_url', 'dimensions_mm', 'bbox_min_mm', 'bbox_max_mm', 'shape', 'labels', 'source'],
  Envelope: ['form_factor', 'envelope_mm', 'lo_mm', 'hi_mm', 'com_box_mm', 'wall_clearance_mm', 'part_clearance_mm', 'source',
    'container'],
  RunEvent: ['seq', 'ts', 'run_id', 'brief_rev', 'stage', 'kind', 'actor', 'variant_id', 'summary', 'data', 'evidence',
    'cost', 'wall_s', 'supersedes'],
};
// Keys the server added after a recording was made: an older recording may lack them (Envelope.container came with
// custom containers, 2026-11-15; the two CubeSat recordings predate it).
const ADDED: Record<string, string[]> = { Envelope: ['container'] };
const keysOf = (o: object) => Object.keys(o).sort();
const expectKeys = (o: object, model: string) => {
  const want = KEYS[model].filter((k) => k in o || !(ADDED[model] ?? []).includes(k));
  expect(keysOf(o), model).toEqual([...want].sort());
};

describe('client types match the real V4 payloads', () => {
  for (const [name, r] of [['certified demo run', DEMO], ['relay run, no certified layout', RELAY],
    ['custom container run', CUSTOM]] as const) {
    it(name, () => {
      expectKeys(r.run, 'GetRunOut');
      r.run.events.forEach((e) => expectKeys(e, 'RunEvent'));
      expectKeys(r.compare, 'CompareVariantsOut');
      r.compare.rows.forEach((row) => expectKeys(row, 'CompareRow'));
      for (const g of r.variants) {
        expectKeys(g, 'GetVariantOut');
        expectKeys(g.variant, 'VariantRecord');
        expectKeys(g.envelope, 'Envelope');
        g.parts.forEach((p) => expectKeys(p, 'RunPart'));
        g.variant.checks.forEach((c) => expectKeys(c, 'CheckResult'));
        g.variant.failures.forEach((f) => {
          expectKeys(f, 'Failure');
          if ('hint' in f && f.hint) expectKeys(f.hint, 'Hint');
        });
        if (g.variant.metrics) expectKeys(g.variant.metrics, 'VariantMetrics');
        g.variant.placements.forEach((p) => expectKeys(p, 'Placement'));
        g.variant.pairs.forEach((p) => expectKeys(p, 'PairCheck'));
        g.variant.bom.forEach((b) => expectKeys(b, 'BomRow'));
        expect(g.labels).toEqual(['Conceptual design only', 'not flight-qualified']);
        expect(g.stale).toBe(false);
      }
    });
  }
});

describe('certified live run', () => {
  const v = view(DEMO);
  const t = text(page(DEMO));
  it('opens the best variant with the certified mark', () => {
    expect(v.bestVariantId).toBe('v4-s1');
    expect(t).toContain('All 9 checks pass for Search layout, try 1 of 3, packed in 3U.');
    expect(t).toContain('VALIDATED, ENGINEERING-CONSTRAINED');
    expect(t).toContain('Conceptual design only, not flight-qualified');
    expect(page(DEMO)).toMatch(/<span class="honesty">.*?Conceptual design only, not flight-qualified<\/span>/s);
    expect(t).toContain('of 3 kg, with frame and external hardware');
    expect(t).not.toContain('antenna, ');
  });
  it('reads subsystems as words in the measured line', () => {
    expect(t).toContain('Measured payload, attitude control, comms, computer, GNSS, structure');
    expect(t).not.toMatch(/\b(adcs|obc)\b/);
  });
});

describe('live run with no certified layout', () => {
  const v = view(RELAY);
  const html = page(RELAY);
  const t = text(html);
  it('leads with the run verdict, red cross and reason, and check names read as words', () => {
    expect(v.verdict).toBe('no_certified_layout');
    expect(html).toMatch(/<div class="bar-mark"><span class="mark mark-no_certified_layout"/);
    expect(t).toContain('No variant in this run is certified.');
    expect(v.verdictReason).toMatch(/^None of the 6 variants passed every check\./);
    expect(t).toContain("The checks that failed most often were the layout check (6 of 6), the engineering rules (6 of 6), placing every part (3 of 6).");
    expect(t).not.toMatch(/layout_validated \(|engineering_violations \(|all_parts_placed \(/);
  });
  it('opens the closest variant: the server ranks more checks passed before fill, and unranked lists still work', () => {
    expect(v.rows[0].variant_id).toBe('v4-s1');
    expect(v.rows[v.rows.length - 1].checks_passed).toBe(4);
    expect(startVariant(v.rows, (id) => !!v.variants[id], null, v.bestVariantId)).toBe('v4-s1');
    const byFill = [...v.rows].sort((a, b) => (b.fill_pct ?? 0) - (a.fill_pct ?? 0)).reverse();
    expect(startVariant(byFill, (id) => !!v.variants[id], null, null)).toMatch(/^v4-s/);
    expect(t).toContain("Search layout, try 1 of 3 fails 2 of 8 checks, the layout check and the engineering rules.");
  });
  it('says each failed check is inconclusive, search found none, not proven', () => {
    expect(t).toContain('Inconclusive, search found none');
    expect(t).not.toContain('Proven for every layout');
    expect(t).toContain('This search found no layout that passes, which is not a proof that none exists.');
  });
  it("marks the frame V3's Builder filled, in the part detail and the BOM", () => {
    const frame = v.parts.find((p) => p.role === 'frame')!;
    expect(frame.source).toBe('builder');
    expect(t).toContain("Filled by V3's Builder");
    expect(html).toMatch(/<td data-label="Part">.*?Filled by V3&#x27;s Builder/s);
    const rec = v.variants['v4-s1'];
    const detail = text(renderToStaticMarkup(<PartWhy view={v} v={rec.record} p={frame} parts={rec.parts} units={1} onCheck={() => undefined} />));
    expect(detail).toContain("Filled by V3's Builder The brief named no part for this job, so V3's Builder engine picked it");
    const own = rec.parts.find((p) => p.source === 'brief')!;
    expect(text(renderToStaticMarkup(<PartWhy view={v} v={rec.record} p={own} parts={rec.parts} units={1} onCheck={() => undefined} />))).not.toContain('Builder');
  });
  it('gives a centre-of-mass hint for the packed parts, never one part', () => {
    const rec = v.variants['v4-s1'];
    const h = hintText(rec.record, 'engineering_violations', rec.parts)!;
    expect(h).toBe('Shifting the centre of mass of the packed parts by 5.12 mm along +x would fix it. Move heavy parts that way, or light ones the other way.');
    expect(hintText(rec.record, 'layout_validated', rec.parts)).toBe(h);
  });
  it('lists unplaced parts as not on the stage, with singular units', () => {
    const v1 = text(page(RELAY, 'v1-s1'));
    expect(v1).toContain('Measured 1 part, limit 3 parts, 2 parts named');
    expect(v1).toContain('2 parts not placed, so not on the stage');
    expect(v1).not.toContain('The pair lit on the stage');
    expect(v1).toContain('the certifier measured no gap for this layout');
    expect(v1).not.toMatch(/\b1 parts\b/);
  });
});

describe('3D view controls', () => {
  it('has layer toggles, rails on by default, and a legend that names each colour with its unit count', () => {
    const html = page(DEMO);
    expect(html).toMatch(/role="group" aria-label="Show on the stage"/);
    expect(html).toMatch(/<button aria-pressed="false">Exploded<\/button><button aria-pressed="true">Rails<\/button><button aria-pressed="false">CoM box<\/button>/);
    const t = text(html);
    expect(t).toContain('Payload 1');
    expect(t).toContain('Comms and GNSS 2');
    expect(t).toContain('Corner rails, 8.5 mm square');
    expect(t).not.toContain('closer than the gap rule');
  });
});

describe('a live run that is still going', () => {
  it('never reads an unchecked variant as a result, and offers no action until there is one', () => {
    const running: Rec = {
      ...RELAY, run: { ...RELAY.run, status: 'running', verdict: 'not_checked_yet' },
      compare: { ...RELAY.compare, rows: RELAY.compare.rows.map((r) => ({ ...r, status: 'packing', verdict: 'not_checked_yet', certified: false, checks_passed: 0, checks_total: 0 })) },
      variants: RELAY.variants.map((g) => ({ ...g, variant: { ...g.variant, status: 'packing', verdict: 'not_checked_yet', certified: false, checks: [], failures: [], checks_passed: 0, checks_total: 0, metrics: null, placements: [] } })),
    };
    const html = page(running);
    const t = text(html);
    expect(t).toContain('is still packing, so it has no result yet.');
    expect(t).toContain('The run is still going, and this page follows it live.');
    expect(t).not.toContain('has no certified layout');
    expect(t).not.toContain('No variant in this run is certified');
    expect(html).not.toContain('See what failed');
    expect(html).toContain('class="fig num fig-none"');
  });
});

describe('small display rules', () => {
  it('singular count units and subsystem words', () => {
    expect(fmtVal(1, 'parts')).toBe('1 part');
    expect(fmtVal(1, 'violations')).toBe('1 violation');
    expect(fmtVal(2, 'parts')).toBe('2 parts');
    expect(fmtVal(1, 'mm')).toBe('1 mm');
    expect(fmtVal('comms, obc, adcs, gnss', 'subsystems')).toBe('comms, computer, attitude control, GNSS');
  });
  it('check names in prose only', () => {
    expect(checkNamesToWords('were max_mass_kg (2 of 6)')).toBe('were the mass limit (2 of 6)');
    expect(checkNamesToWords('brief constraints.max_mass_kg')).toBe('brief constraints.max_mass_kg');
  });
  it('trims the parts of the closing note the bar already says', () => {
    expect(verdictReason('Run finished in 3.4 s. No certified layout. None passed.')).toBe('None passed.');
    expect(verdictReason(null)).toBeNull();
  });
  it('a stale variant is labelled out of date', () => {
    const stale: Rec = { ...RELAY, variants: RELAY.variants.map((g) => ({ ...g, stale: true })) };
    const t = text(page(stale));
    expect(t).toContain('Made for an older brief revision, so this result is out of date');
    expect(t).toContain('Out of date, made for an older brief revision.');
  });
  it('checkMeta names the parts it counts', () => {
    const rec = view(RELAY).variants['v1-s1'].record;
    expect(checkMeta(rec, rec.checks.find((c) => c.check === 'all_parts_placed')!)).toBe('Measured 1 part, limit 3 parts, 2 parts named');
  });
});
