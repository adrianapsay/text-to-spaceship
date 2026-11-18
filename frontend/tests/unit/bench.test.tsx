import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render } from '@testing-library/react';

const api = vi.hoisted(() => ({
  bench: vi.fn(),
  benchOptions: vi.fn(),
  benchRun: vi.fn(),
  benchStop: vi.fn(),
}));
vi.mock('../../src/api/session', () => ({ session: () => ({ api }) }));
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});
const OPTIONS = {
  project: { name: 'default', parts: 9, stage: 1, form_factor: '3U', algorithms: [] },
  dataset: [{ id: 'I1', label: 'All 19 test parts', stage: 1 }],
  modes: { quick: { budget: 1500, seeds: 3 }, thorough: { budget: 5000, seeds: 10 } },
};
api.benchOptions.mockResolvedValue(OPTIONS);
api.benchRun.mockResolvedValue({ status: 'RUNNING', id: 'x' });
import { curveBands, finalValue, fmtValue, metricOf, quantile, runProgress, standings, verdict } from '../../src/bench/model';
import { niceTicks, tickDigits } from '../../src/bench/Charts';
import type { BenchResult, BenchRunRow } from '../../src/bench/types';

const run = (algorithm: string, seed: number, over: Partial<BenchRunRow> = {}): BenchRunRow => ({
  algorithm,
  seed,
  L: 150,
  D: 40,
  feasible: true,
  valid: true,
  seconds: 3,
  effort: 300,
  first_valid_effort: 100,
  first_valid_s: 1,
  trace: [
    [100, null, null],
    [200, 170, 0.3],
    [300, 150, 0.2],
  ],
  ...over,
});

const result = (runs: BenchRunRow[], over: Partial<BenchResult> = {}): BenchResult => ({
  id: '20261105T120000Z',
  status: 'DONE',
  progress: 1,
  error: null,
  config: {
    source: 'dataset',
    mode: 'quick',
    label: '8 of the test parts',
    parts: 8,
    stage: 1,
    preset: 'balanced',
    budget: 300,
    seeds: 3,
    known_optimum_mm: null,
    algorithms: [
      { id: 'V5', selector: 'hybrid_box', label: 'Hybrid search', about: '' },
      { id: 'V1', selector: 'box_constructive', label: 'Constructive best-fit', about: '' },
    ],
    started: '2026-11-05T12:00:00+00:00',
  },
  runs,
  jobs: 6,
  errors: [],
  tests: [],
  history: [],
  ...over,
});

describe('benchmark arithmetic', () => {
  it('quantile interpolates', () => {
    expect(quantile([1, 2, 3, 4], 0.5)).toBe(2.5);
    expect(quantile([5], 0.25)).toBe(5);
  });

  it('a run keeps its best score so far, and the length of that layout', () => {
    const r = run('V5', 1, {
      trace: [
        [100, 160, 0.4],
        [200, 175, 0.3],
        [200, 140, 0.35], // a second decoder at the same mark, worse score: ignored
        [300, 180, 0.5], // worse: the best stays
      ],
    });
    expect(runProgress(r)).toEqual([
      [100, 0.4, 160],
      [200, 0.3, 175],
      [300, 0.3, 175],
    ]);
    expect(finalValue(r, 'score')).toBe(0.3);
  });

  it('bands take the median and quartiles over seeds, skipping runs with no valid layout yet', () => {
    const runs = [run('V5', 1), run('V5', 2, { trace: [[100, 200, 0.6], [200, 180, 0.4], [300, 160, 0.3]] })];
    const b = curveBands(runs, 'score');
    expect(b[0]).toMatchObject({ effort: 100, median: 0.6, n: 1 });
    expect(b[2]).toMatchObject({ effort: 300, n: 2 });
    expect(b[2].median).toBeCloseTo(0.25);
    expect(curveBands(runs, 'length')[2].median).toBe(155);
  });

  it('standings rank by the measurement and put algorithms without a value last', () => {
    const r = result([run('V5', 1, { L: 140 }), run('V5', 2, { L: 150 }), run('V1', 1, { L: null, valid: false, feasible: false })]);
    const s = standings(r, 'length');
    expect(s.map((x) => x.algorithm)).toEqual(['V5', 'V1']);
    expect(s[0].median).toBe(145);
    expect(s[1].median).toBeNull();
    const v = standings(r, 'valid');
    expect(v[0]).toMatchObject({ algorithm: 'V5', median: 100 });
    expect(v[1]).toMatchObject({ algorithm: 'V1', median: 0 });
  });

  it('the verdict names the leader, the gap and how far to trust it', () => {
    const r = result([run('V5', 1, { L: 140 }), run('V1', 1, { L: 160 })]);
    const name = (id: string) => (id === 'V5' ? 'Hybrid search' : 'Constructive best-fit');
    expect(verdict({ ...r, jobs: 2 }, 'length', name)).toBe(
      'Hybrid search leads with 140.0\u00a0mm, 13\u00a0% lower than Constructive best-fit. With 3 seeds each this is a first look. A thorough run tests the gaps.',
    );
    expect(verdict({ ...r, status: 'RUNNING' }, 'length', name)).toMatch(/Still running, so this can change\.$/);
    expect(verdict(result([], { status: 'RUNNING' }), 'length', name)).toBe('The first results arrive as each run finishes.');
  });

  it('says plainly when no run met every rule, instead of an empty ranking', () => {
    const broke = { L: null, D: null, feasible: false };
    const r = result([run('V5', 1, { ...broke, valid: true }), run('V1', 1, { ...broke, valid: null })], { jobs: 2 });
    const name = (id: string) => id;
    expect(standings(r, 'length').map((x) => x.feasible)).toEqual([0, 0]);
    expect(verdict(r, 'length', name)).toMatch(/^No run found a layout that fits all \d+ parts within .*nothing to rank\. 1 of 2 packed every part without a collision but broke at least one rule\.$/);
  });

  it('inertia and symmetry rank like the other measurements, in significant figures', () => {
    const r = result([run('V5', 1, { I_max: 0.0412, I_products: 0.0021 }), run('V1', 1, { I_max: 0.03791, I_products: 0.0034 })]);
    const s = standings(r, 'inertia');
    expect(s[0]).toMatchObject({ algorithm: 'V1', median: 0.03791 });
    expect(fmtValue(s[0].median, metricOf('inertia'))).toBe('0.0379\u00a0kg·m²');
    expect(standings(r, 'tilt')[0].algorithm).toBe('V5');
    expect(finalValue(run('V5', 1, { seconds: 85.4 }), 'time')).toBe(85.4);
    expect(finalValue(run('V5', 1, { heat_mean_mm: 21.5 }), 'heat')).toBe(21.5);
    expect(finalValue(run('V5', 1), 'heat')).toBeNull(); // runs from before the measure existed show none
  });

  it('ticks are round numbers covering the range', () => {
    expect(niceTicks(0, 1500, 6)).toEqual([0, 250, 500, 750, 1000, 1250, 1500]);
    expect(niceTicks(0.12, 0.31, 5)).toEqual([0.15, 0.2, 0.25, 0.3]);
    expect(tickDigits([0.235, 0.24, 0.245])).toBe(3);
    expect(tickDigits([0, 250, 500])).toBe(0);
  });
});

describe('Benchmarks tab', () => {
  it('shows a finished run: the race, the standings in order, and the other measurements on request', async () => {
    const res = result([run('V5', 1, { L: 140 }), run('V5', 2, { L: 150 }), run('V1', 1, { L: 170, trace: [[100, 190, 0.5], [200, 180, 0.45], [300, 170, 0.4]] })], { jobs: 3 });
    api.bench.mockResolvedValue(res);
    const { BenchmarksTab } = await import('../../src/tabs/Benchmarks');
    const ui = render(<BenchmarksTab />);
    await act(async () => {});
    expect(ui.getByTestId('bench-status').textContent).toContain('3 of 3 runs');
    const names = [...ui.getByTestId('bench-standings').querySelectorAll('li .b-who')].map((x) => x.firstChild?.textContent);
    expect(names).toEqual(['Hybrid search', 'Constructive best-fit']);
    expect(ui.getByTestId('bench-standings').textContent).toContain('Hybrid search leads with 0.200');
    fireEvent.click(ui.getByTestId('bench-metric-valid'));
    expect(ui.getByRole('heading', { name: /Runs ending with a valid layout/ })).toBeTruthy();
    expect(ui.getByTestId('bench-standings').textContent).toContain('100');
  });

  it('starts a run with the chosen parts and length', async () => {
    api.bench.mockRejectedValueOnce(new Error('404'));
    const { BenchmarksTab } = await import('../../src/tabs/Benchmarks');
    const ui = render(<BenchmarksTab />);
    await act(async () => {});
    expect(ui.getByTestId('bench-empty')).toBeTruthy();
    fireEvent.click(ui.getByTestId('bench-source-dataset'));
    fireEvent.click(ui.getByTestId('bench-mode-thorough'));
    await act(async () => {
      fireEvent.click(ui.getByTestId('bench-run'));
    });
    expect(api.benchRun).toHaveBeenCalledWith({ source: 'dataset', instance: 'I1', mode: 'thorough' });
  });
});
