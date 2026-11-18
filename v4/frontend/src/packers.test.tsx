// Packer transparency: the explorer's replay frames (steps.json as live lines), the benchmark chart's rows and ties,
// the "How we got here" chain, and what the screens say, against answers recorded from a real V4 run (test-data/packers/:
// the certified 3U run 57e7, its Builder and Search layouts plus one Trade-off layout added with generate_variants,
// list_packers included; see its README) and the recorded V1/V4 steps (test-data/steps/).
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { CompareVariantsOut, GetRunOut, GetStepsOut, GetVariantOut, ListPackersOut } from './types';
import { fromLive, runModeFromSearch, type RunView } from './data';
import { explorerRows, hereValues, linesFromSteps, nestingRows, tieSentence, v3Rows, v4Rows } from './packerData';
import { trail } from './trailLinks';
import { Trail, explorerHref } from './Trail';
import { BenchChart } from './BenchChart';
import { PackersScreen } from './PackersScreen';
import type { StepsLoad } from './story';
import { PackerChoice } from './LiveScreen';
import { callWords, packersOfCall } from './activity';
import pkRun from './test-data/packers/get_run.json';
import pkCompare from './test-data/packers/compare.json';
import pkList from './test-data/packers/list_packers.json';
import pkVars from './test-data/packers/variants.json';
import pkSteps from './test-data/packers/steps.json';
import stStepsV4 from './test-data/steps/get_steps.v4-s1.json';
import stVarV4 from './test-data/steps/get_variant.v4-s1.json';

const view: RunView = fromLive({ run: pkRun as unknown as GetRunOut, compare: pkCompare as unknown as CompareVariantsOut, variants: pkVars as unknown as GetVariantOut[] });
const LIST = pkList as unknown as ListPackersOut;
const STEPS = pkSteps as unknown as Record<string, GetStepsOut>;
const stepsBy: Record<string, StepsLoad> = Object.fromEntries(Object.entries(STEPS).map(([k, s]) => [k, { kind: 'recorded', steps: s } as StepsLoad]));
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');
const COLON = /[A-Za-z)]: /;
// Internal labels people never read on screen (Adrian, 2026-11-16): packer ids, seeds and algorithm acronyms. They stay
// one step away (a hover, an opened "How it works", the table view). "V3's Builder" and "V4's default frame" name the
// app's versions, as the other screens do, not a packer.
const LABEL = /\b(V\d+m?(?![’']s)|[Ss]eed \d|BRKGA|LAHC|NSGA-II|CP-SAT)\b/;

describe('the replay frames', () => {
  const s = stStepsV4 as unknown as GetStepsOut;
  const packed = (stVarV4 as unknown as GetVariantOut).parts.filter((p) => p.role === 'packed').length;
  const lines = linesFromSteps(s, packed);
  it('has one frame per kept improvement, in order, in the live line shape', () => {
    expect(lines.map((l) => l.k)).toEqual(s.search.improvements.map((i) => i.index));
    for (const l of lines) {
      expect(l.placed).toBe(l.placements.length);
      expect(l.total).toBeGreaterThanOrEqual(l.placed);
      expect(l.evals_budget).toBe(s.budget_evals);
    }
  });
  it('marks every part as moved in the first frame and only changed boxes after it', () => {
    expect(lines[0].moved.length).toBe(lines[0].placed);
    for (let i = 1; i < lines.length; i++) {
      const prev = new Map(lines[i - 1].placements.map((p) => [p.part_id, p]));
      for (const p of lines[i].placements) {
        const o = prev.get(p.part_id);
        const same = !!o && o.world_min_mm.every((x, j) => Math.abs(x - p.world_min_mm[j]) < 1e-6) && o.world_max_mm.every((x, j) => Math.abs(x - p.world_max_mm[j]) < 1e-6);
        expect(lines[i].moved.includes(p.part_id)).toBe(!same);
      }
    }
  });
  it('ends on the layout the variant stores', () => {
    const last = lines[lines.length - 1];
    const fin = (stVarV4 as unknown as GetVariantOut).variant.placements;
    expect(new Set(last.placements.map((p) => p.part_id))).toEqual(new Set(fin.map((p) => p.part_id)));
  });
});

describe('the recorded run with three packers', () => {
  it('has the default pair and the added Trade-off layout, swiped in packer order', () => {
    const rows = explorerRows(view);
    expect([...new Set(rows.map((r) => r.packer))]).toEqual(['V1', 'V4', 'V9']);
    expect(rows.map((r) => r.seed)).toEqual([1, 2, 3, 1, 2, 3, 1]);
  });
  it('says how a layout did here from its own record', () => {
    const vid = Object.keys(STEPS)[0];
    const vals = hereValues(view, vid, STEPS[vid]);
    const r = view.variants[vid].record;
    expect(vals.find((v) => v.key === 'Checks')?.value).toBe(`${r.checks_passed}/${r.checks_total}`);
    expect(vals.find((v) => v.key === 'Improvements')?.value).toBe(String(STEPS[vid].search.recorded));
  });
});

describe('the benchmark chart', () => {
  const inRun = new Set(['V1', 'V4', 'V9']);
  const rows = v3Rows(LIST, inRun);
  it('lists every packer the packer benchmark ran, best mean rank first, with its spread', () => {
    expect(rows.map((r) => r.id)).toEqual(['V9', 'V5', 'V4', 'V5m', 'V3', 'V6', 'V7', 'V2', 'V1']);
    expect(rows.map((r) => r.name)).toEqual(['Trade-off', 'Relay', 'Search', 'Mixed relay', 'Climber', 'Parallel', 'Drop relay', 'Breeder', 'Builder']);
    for (const r of rows) expect(r.n.rank_q1).toBeLessThanOrEqual(r.n.rank_q3);
    expect(rows.find((r) => r.id === 'V7')!.runs).toBe(false);
  });
  it('says the leaders are not shown apart', () => {
    expect(tieSentence(rows)).toMatch(/not shown apart/);
    expect(tieSentence(rows)).toMatch(/inconclusive for the Trade-off packer in \d+ of \d+ blocks and the Search packer/);
  });
  it('has V4 brief evidence only for the packers that ran there, and nesting rows only as context', () => {
    expect(v4Rows(LIST, inRun).map((r) => r.id)).toEqual(['V1', 'V4']);
    const nest = nestingRows(LIST);
    expect(nest.map((r) => r.algo)).toEqual(['genetic_algorithm', 'simulated_annealing']);   // one row per relative
    expect(nest[0].sentence).toMatch(/^A genetic algorithm, the nearest relative of the Breeder and the Search, had mean rank [\d.]+ over \d+ groups/);
    for (const r of nest) expect(r.sentence).not.toMatch(LABEL);
    expect(nest[1].sentence).toMatch(/^Simulated annealing, the nearest relative of the Climber, had/);
  });
  it('names its source and file on the chart', () => {
    const h = text(renderToStaticMarkup(<BenchChart packers={LIST} inRun={inRun} current="V4" />));
    expect(h).toContain('docs/benchmarks/full-b5000-benchmarks.json');
    expect(h).toContain('How these packers did elsewhere');
    expect(h).toContain('Rank among 9 packers, 1 is best');
    expect(h).toContain('Cannot run here');
    expect(h).not.toMatch(LABEL);
  });
});

describe('how we got here', () => {
  const links = trail({ view, packers: LIST, explorerHref: explorerHref(view.runId), storyHref: `?run=${view.runId}` });
  it('chains the brief to the result in seven links', () => {
    expect(links.map((l) => l.key)).toEqual(['brief', 'parts', 'container', 'packers', 'search', 'checks', 'result']);
  });
  it('keeps every link to one short line and plain sentences', () => {
    for (const l of links) {
      expect(l.line.length).toBeLessThan(240);
      expect(COLON.test(l.line)).toBe(false);
      expect(COLON.test(l.sentence)).toBe(false);
      expect(JSON.stringify(l).toLowerCase()).not.toContain('flight-ready');
    }
  });
  it('says who decided each part, and that packers rank nothing: only the certifier certifies', () => {
    const parts = links.find((l) => l.key === 'parts')!;
    expect(parts.rows.length).toBe(view.parts.length);
    expect(parts.rows.every((r) => r.who)).toBe(true);
    expect(links.find((l) => l.key === 'checks')!.sentence).toMatch(/whichever packer made the layout/);
  });
  it('names the packers plainly, never by id', () => {
    const pk = links.find((l) => l.key === 'packers')!;
    expect(pk.line).toBe('The Builder, Search and Trade-off packers, 3, 3 and 1 tries respectively.');
    expect(pk.rows.map((r) => r.label)).toEqual(['Builder', 'Search', 'Trade-off']);
    for (const l of links) for (const t of [l.line, l.sentence, ...l.rows.map((r) => `${r.label} ${r.value}`)]) expect(t).not.toMatch(LABEL);
  });
  it('links the packers and the search to the explorer', () => {
    expect(links.find((l) => l.key === 'packers')!.more?.href).toBe(explorerHref(view.runId));
    expect(links.find((l) => l.key === 'search')!.line).toMatch(/recorded improvements/);
  });
  it('marks the default pair’s reason as inferred', () => {
    const def = view.rows.length ? trail({ view: { ...view, rows: view.rows.filter((r) => r.packer === 'V1' || r.packer === 'V4') }, packers: LIST, explorerHref: null, storyHref: null }) : [];
    const pk = def.find((l) => l.key === 'packers')!;
    expect(pk.inferred).toBe(LIST.default_reason.summary);
    // plain words in the line people read (no IQR, no median score); the numbers one click further
    expect(pk.inferred).toMatch(/by a margin too small to call/);
    expect(pk.inferred).not.toMatch(/IQR|median|A12|Holm/);
    expect(pk.inferredNumbers).toBe(LIST.default_reason.numbers);
    expect(pk.inferredNumbers).toMatch(/middle half/);
    const h = text(renderToStaticMarkup(<Trail view={{ ...view, rows: view.rows.filter((r) => r.packer === 'V1' || r.packer === 'V4') }} packers={LIST} onClose={() => {}} initialOpen="packers" />));
    expect(h).toContain('Inferred from the evidence, not a recorded decision');
    expect(h).toContain('The numbers behind this');
    expect(h).toContain('How we got here');
  });
});

describe('the explorer screen', () => {
  const vid = 'v9-s1';
  const h = text(renderToStaticMarkup(<PackersScreen view={view} search={`?run=${view.runId}&packers&packer=${vid}&mock_hold`} packersOverride={LIST} stepsOverride={stepsBy} />));
  it('opens on the layout asked for, with what that packer does and how it did here', () => {
    expect(h).toContain('Trade-off layout, try 1 of 1');
    expect(h).toContain('The trade-off search keeps the layouts that trade length');
    expect(h).toContain('How the trade-off works');
    expect(h).toContain('How it did here');
    expect(h).toContain('How each packer searched');
    expect(h).toContain('The certifier passed every check on this layout. The packer only proposed it.');
  });
  it('shows every layout on the strip and the default reason as inferred', () => {
    expect(h).toContain(`${view.rows.length} layouts from 3 packers`);
    expect(h).toContain('Why the Builder and Search packers run by default');
    expect(h).toContain('Inferred from the evidence, not a recorded decision');
  });
  it('keeps ids, seeds and algorithm names out of what is shown, one step away', () => {
    const shown = text(renderToStaticMarkup(<PackersScreen view={view} search={`?run=${view.runId}&packers&packer=${vid}&mock_hold`} packersOverride={LIST} stepsOverride={stepsBy} />)
      .replace(/<details[^>]*>[\s\S]*?<\/details>/g, '').replace(/ title="[^"]*"/g, '').replace(/ aria-label="[^"]*"/g, ''));
    expect(shown).not.toMatch(LABEL);
    expect(h).toContain('NSGA-II (multi-objective genetic algorithm), internally V9, seed 1');
  });
  it('is reached with &packers', () => {
    expect(runModeFromSearch('?run=r&packers')).toBe('packers');
    expect(runModeFromSearch('?run=r&packers&packer=v4-s1')).toBe('packers');
    expect(explorerHref('run-1', 'v4-s1')).toBe('?run=run-1&packers&packer=v4-s1');
  });
});

describe('the packer choice, one click from the agent’s reason (packer guidance)', () => {
  it('names the packers of start_run and generate_variants, the default pair when none are given', () => {
    expect(packersOfCall({ op: 'start_run', args: {} })).toEqual(['V1', 'V4']);
    expect(packersOfCall({ op: 'start_run', args: { packers: ['V4', 'V5'] } })).toEqual(['V4', 'V5']);
    expect(packersOfCall({ op: 'generate_variants', args: { packers: ['V9'] } })).toEqual(['V9']);
    expect(packersOfCall({ op: 'get_run', args: {} })).toBeNull();
  });
  it('says what each packer does in plain words, the algorithm and id one step further', () => {
    const h = renderToStaticMarkup(<PackerChoice packers={['V4', 'V5']} explorer={null} />);
    const summary = text(h.replace(/<ul>[\s\S]*<\/ul>/, ''));
    expect(summary).toContain('Which packers, and what they do');
    expect(text(h)).toContain('Search The search breeds better part orders and polishes the best.');
    expect(text(h)).toContain('Island hybrid (two BRKGA with local search, one LAHC, one NSGA-II), internally V5');
    expect(text(h)).toContain('opens when the run is done');
    const done = text(renderToStaticMarkup(<PackerChoice packers={['V1', 'V4']} explorer={explorerHref('run-1')} />));
    expect(done).toContain('Compare them with their benchmark evidence');
  });
  it('puts the agent’s choosing call in plain words', () => {
    expect(callWords({ op: 'recommend_packers', args: {}, pending: false, count: 1, variantId: null })).toBe('asked which packers to use');
    expect(callWords({ op: 'list_packers', args: {}, pending: true, count: 1, variantId: null })).toBe('is reading about the packers');
  });
});
