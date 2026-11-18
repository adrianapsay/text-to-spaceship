import { describe, expect, it } from 'vitest';
import run from '../../fixtures/run-sample/run.json';
import variants from '../../fixtures/run-sample/variants.json';
import eventsRaw from '../../fixtures/run-sample/events.jsonl?raw';
import type { RunEvent, RunRecord, Verdict, VariantRecord } from './types';
import { checkMeta, envelopeLine, explodedOffset, fmtVal, hintText, humanize, inconclusiveReason, pairMarks, railBoxes, isOverlap, levelText, partName, proofOf, sourceChip, statusLook, whyItFails, massSourceText, SUBSYSTEMS, subColor } from './model';

const R = run as unknown as RunRecord;
const V = variants as unknown as VariantRecord[];
const E = eventsRaw.split('\n').filter((l) => l.trim()).map((l) => JSON.parse(l) as RunEvent);
const byId = (id: string) => V.find((v) => v.variant_id === id)!;
const MACHINE = /[a-z0-9]+(?:-[a-z0-9]+){2,}(?:\.\d+)?/; // catalog-style ids such as cubespace-cubewheel-cw0162.3

describe('part names', () => {
  it('turns instance ids into the catalog name with the unit number', () => {
    expect(partName(R.parts, 'cubespace-cubewheel-cw0162.3')).toBe('CubeSpace CubeWheel CW0162 (3)');
    expect(partName(R.parts, 'dragonfly-aerospace-gecko')).toBe('Dragonfly Aerospace Gecko');
    expect(partName(R.parts, 'cubespace-cubewheel-cw0162')).toBe('CubeSpace CubeWheel CW0162');
    expect(partName(R.parts, 'wall')).toBe('the wall');
  });

  it('rewrites engine sentences for people', () => {
    const s = 'The layout is not VALIDATED: 2 problem(s), the worst cubespace-cubewheel-cw0162.3 sitting -3.4 mm from a wall where 1.2 mm is needed.';
    expect(humanize(s, R.parts)).toBe('The layout is not VALIDATED. 2 problems, the worst CubeSpace CubeWheel CW0162 (3) sitting 3.4 mm past a wall where 1.2 mm is needed.');
    expect(humanize('1 engineering violation(s): overflow: cubespace-cubewheel-cw0162.3 reaches 3.400 mm outside the envelope (y).', R.parts))
      .toBe('1 engineering violation. CubeSpace CubeWheel CW0162 (3) reaches 3.4 mm outside the envelope (y).');
    expect(humanize('between aac-clyde-space-optimus-40 and aac-clyde-space-starbuck-nano; the brief asks for 2.0 mm.', R.parts))
      .toBe('between AAC Clyde Space OPTIMUS-40 and AAC Clyde Space STARBUCK-NANO; the brief asks for 2 mm.');
  });

  it('leaves no machine id, "(s)" or colon construction in any fixture sentence, event or limit', () => {
    const texts = [
      ...V.flatMap((v) => v.checks.map((c) => c.sentence)),
      ...E.map((e) => e.summary),
      ...R.not_checked_yet,
    ].map((t) => humanize(t, R.parts));
    for (const t of texts) {
      expect(t, t).not.toMatch(MACHINE);
      expect(t, t).not.toContain('(s)');
      expect(t, t).not.toMatch(/:\s+[\p{L}\p{N}]/u);
    }
  });
});

describe('certified and not certified look different everywhere', () => {
  const verdicts: Verdict[] = ['certified', 'not_certified', 'no_certified_layout', 'not_checked_yet'];
  it('gives each verdict its own word, icon and tone', () => {
    const looks = verdicts.map((v) => statusLook(v, 7, 9));
    expect(new Set(looks.map((l) => l.word)).size).toBe(4);
    expect(new Set(looks.map((l) => l.icon)).size).toBe(4);
    expect(new Set(looks.map((l) => l.tone)).size).toBe(4);
    expect(looks.filter((l) => !l.dashed).map((l) => l.word)).toEqual(['Certified']);
    expect(statusLook('not_certified', 7, 9).full).toBe('Not certified, 7 of 9 checks pass');
  });
  it('draws a solid grey enclosure only for a certified layout', () => {
    expect(envelopeLine(true)).toMatchObject({ dashed: false, color: '#8e8e93' });
    expect(envelopeLine(false)).toMatchObject({ dashed: true, color: '#f6c46b' });
  });
  it('writes a "why it fails" line only for variants that fail', () => {
    expect(whyItFails(byId('v4-s1'))).toBeNull();
    expect(whyItFails(byId('v1-s2'))).toBe("Fails the layout check and the minimum gap.");
    expect(whyItFails(byId('v4-s3'))).toBe("Fails the layout check and the engineering rules.");
    expect(whyItFails(byId('v1-s3'))).toBe('Fails the centre of mass limit.');
    expect(whyItFails({ ...byId('v1-s3'), certified: false, verdict: 'no_certified_layout', status: 'timed_out', checks: [] })).toMatch(/time limit/);
  });
});

describe('check details', () => {
  it('reads measured, limit and part count from the failure', () => {
    const v = byId('v1-s2');
    expect(checkMeta(v, v.checks.find((c) => c.check === 'min_clearance_mm')!)).toBe('Measured 1.6 mm, limit 2 mm, 2 parts named');
  });
  it('says who moves and which way, with names', () => {
    expect(hintText(byId('v4-s3'), 'layout_validated', R.parts)).toBe('Moving CubeSpace CubeWheel CW0162 (3) by 4.6 mm along -y would fix it.');
    expect(hintText(byId('v1-s3'), 'com_offset_max_mm', R.parts)).toBe('Shifting the centre of mass of the packed parts by 12.32 mm along +z would fix it. Move heavy parts that way, or light ones the other way.');
  });
  it('words the proof level and keeps red for OVERLAP only', () => {
    expect(levelText('G0')).toBe('G0, a certified lower bound');
    expect(levelText('G4')).toBe('G4, measured exactly');
    expect(isOverlap(byId('v1-s2'), 'min_clearance_mm')).toBe(false);
    const ov = { ...byId('v1-s2'), failures: [{ check: 'min_clearance_mm', parts: ['a', 'b'], measured: -1, limit: 2, unit: 'mm', level: 'OVERLAP' as const }] };
    expect(isOverlap(ov, 'min_clearance_mm')).toBe(true);
  });
});

describe('proven or inconclusive failures', () => {
  const base = { check: 'layout_validated', passed: false, sentence: 'x' };
  it('reads a conclusive failure as proven, an inconclusive one with its reason', () => {
    expect(proofOf({ ...base, conclusive: true })?.short).toBe('Proven for every layout');
    expect(proofOf({ ...base, conclusive: false })?.short).toBe('Inconclusive, search found none');
    expect(proofOf({ ...base, check: 'required_parts', conclusive: false })?.short).toBe("Inconclusive, depends on the proposer's parts");
    expect(proofOf({ ...base, conclusive: false, inconclusive_reason: 'not checked by the backend' })?.short).toBe('Inconclusive, depends on not checked by the backend');
  });
  it('says nothing for a passed check or when the certifier did not say', () => {
    expect(proofOf({ ...base, passed: true, conclusive: null })).toBeNull();
    expect(proofOf({ ...base })).toBeNull();
    expect(inconclusiveReason({ ...base, conclusive: true })).toBeNull();
  });
});

describe('part source chips', () => {
  it("names V3's Builder and V4's default frame, and nothing for the brief's own parts", () => {
    expect(sourceChip({ source: 'builder' })?.word).toBe("Filled by V3's Builder");
    expect(sourceChip({ source: 'default' })?.word).toBe("V4's default frame");
    expect(sourceChip({ source: 'brief' })).toBeNull();
    expect(sourceChip({})).toBeNull();
  });
  it('marks parts the proposer added and the user\'s own STL parts, so neither reads as asked for by the brief', () => {
    expect(sourceChip({ source: 'proposed' })?.word).toBe('Added by the proposer, not in the brief');
    expect(sourceChip({ source: 'user' })?.word).toBe('Your STL part, mass as given');
    expect(sourceChip({ source: 'user' })?.tip).toMatch(/mass you gave/);
  });
  it('says a user part\'s mass is given by the user, and keeps catalog sources as recorded', () => {
    expect(massSourceText('user')).toBe('Given by you');
    expect(massSourceText('catalog S1')).toBe('catalog S1');
    expect(massSourceText(null)).toBe('');
  });
});

describe('stage geometry', () => {
  const A = { min: [0, 0, 0], max: [10, 10, 10] };
  it('draws a measure line between facing sides, the certifier number in the label', () => {
    const B = { min: [11, 2, 4], max: [20, 8, 6] };
    const [m] = pairMarks([{ a: 'a', b: 'b', level: 'G4', gap_lb_mm: 1, required_mm: 2.2, ok: false }], new Map([['a', A], ['b', B]]));
    expect(m.from).toEqual([10, 5, 5]);
    expect(m.to).toEqual([11, 5, 5]);
    expect(m.label).toBe('Gap 1 mm, needs 2.2 mm');
    expect(m.overlap).toBe(false);
    const [lb] = pairMarks([{ a: 'a', b: 'b', level: 'G1', gap_lb_mm: 1.6, required_mm: 2.2, ok: false }], new Map([['a', A], ['b', B]]));
    expect(lb.label).toBe('Gap at least 1.6 mm, needs 2.2 mm');
  });
  it('marks an overlap at the shared middle, and skips passing pairs and missing boxes', () => {
    const B = { min: [5, 5, 5], max: [15, 15, 15] };
    const pairs = [{ a: 'a', b: 'b', level: 'OVERLAP' as const, gap_lb_mm: -1, required_mm: 2.2, ok: false },
      { a: 'a', b: 'c', level: 'G0' as const, gap_lb_mm: 3, required_mm: 2.2, ok: true },
      { a: 'a', b: 'zz', level: 'G0' as const, gap_lb_mm: 0.5, required_mm: 2.2, ok: false }];
    const ms = pairMarks(pairs, new Map([['a', A], ['b', B]]));
    expect(ms).toHaveLength(1);
    expect(ms[0]).toMatchObject({ overlap: true, from: [7.5, 7.5, 7.5], to: [7.5, 7.5, 7.5], label: 'Overlap, the parts intersect' });
  });
  it('explodes each part out along the line through its centre', () => {
    expect(explodedOffset({ min: [10, -20, 0], max: [30, 0, 0] }, 0.5)).toEqual([10, -5, 0]);
    expect(explodedOffset(A, 0)).toEqual([0, 0, 0]);
  });
  it('puts four 8.5 mm rails in the corners of the envelope', () => {
    const r = railBoxes([100, 100, 340.5]);
    expect(r).toHaveLength(4);
    expect(r[0]).toEqual({ min: [-50, -50, -170.25], max: [-41.5, -41.5, 170.25] });
    expect(r[3]).toEqual({ min: [41.5, 41.5, -170.25], max: [50, 50, 170.25] });
  });
  it('a proposed layout fails for its poses only', () => {
    expect(proofOf({ check: 'layout_validated', passed: false, sentence: 'x', conclusive: false }, true)?.short).toBe('Inconclusive, this layout only');
    expect(fmtVal(-1, 'mm')).toBe('an overlap');
  });
});

describe('subsystem colours', () => {
  it("are DESIGN.md's tokens until a palette change is signed off", () => {
    const want = { payload: '#e0458a', adcs: '#22a06b', comms: '#0ea5c6', gnss: '#0ea5c6', obc: '#8b5cf6', power: '#f5b700',
      structure: '#94a3b8', propulsion: '#f97316' };
    expect(Object.fromEntries(Object.entries(SUBSYSTEMS).map(([k, v]) => [k, v.color]))).toEqual(want);
    expect(subColor(null)).toBe('#cbd5e1');
  });
});
