// Benchmarks: race the optimiser's packing algorithms on the same parts with the same effort, and watch the results
// arrive. The first screen in the dark, model-first direction: a stage, a race chart with a measurement switch, the
// standings beside it, and what each algorithm does underneath. Runs live in data/runs/bench_tab (backend
// t2s/bench/tab.py), never in the algorithm selector's evidence.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { session } from '../api/session';
import { useApp } from '../store/store';
import type { BenchOptions, BenchResult } from '../bench/types';
import { METRICS, curveBands, fmtNumber, metricOf, standings, verdict, type MetricId } from '../bench/model';
import { ColumnsChart, RaceChart, algoHex } from '../bench/Charts';
import { StatusIcon } from '../components/ui';
import '../styles/bench.css';

const SELECTOR_NAMES: Record<string, string> = {
  hybrid_box: 'Hybrid BRKGA + box decoder',
  hybrid_heightmap: 'Hybrid BRKGA + height-map decoder',
  portfolio: 'Portfolio of box and height-map islands',
  nsga2_box: 'NSGA-II + box decoder',
  box_constructive: 'Constructive best-fit, box decoder',
};

function elapsed(fromIso: string): string {
  const s = Math.max(0, Math.round((Date.now() - Date.parse(fromIso)) / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, '0')} s`;
}

export function BenchmarksTab() {
  const studyTick = useApp((s) => s.solver.studies.bench_tab?.at ?? null);
  const [opts, setOpts] = useState<BenchOptions | null>(null);
  const [res, setRes] = useState<BenchResult | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [source, setSource] = useState<'project' | 'dataset' | null>(null);
  const [instance, setInstance] = useState('I1');
  const [mode, setMode] = useState<'quick' | 'thorough'>('quick');
  const [metric, setMetric] = useState<MetricId>('score');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [, setNow] = useState(0);

  const load = useCallback(async () => {
    try {
      setRes(await session().api.bench());
    } catch {
      setRes(null);
    } finally {
      setLoaded(true);
    }
  }, []);
  useEffect(() => {
    session()
      .api.benchOptions()
      .then((o) => {
        setOpts(o);
        setSource((s) => s ?? (o.project.parts >= 2 ? 'project' : 'dataset'));
      })
      .catch((e: Error) => setErr(e.message));
    void load();
  }, [load]);
  const running = res?.status === 'RUNNING';
  // while a run goes: read it again every 1.5 s (and on every progress message), and keep the clock moving
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => {
      void load();
      setNow((n) => n + 1);
    }, 1500);
    return () => clearInterval(t);
  }, [running, load]);
  useEffect(() => {
    if (studyTick) void load();
  }, [studyTick, load]);

  const start = async () => {
    if (!source) return;
    setBusy(true);
    setErr(null);
    try {
      await session().api.benchRun({ source, instance: source === 'dataset' ? instance : undefined, mode });
      await load();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const stop = async () => {
    setBusy(true);
    try {
      await session().api.benchStop();
      await load();
    } finally {
      setBusy(false);
    }
  };

  const algos = res?.config.algorithms ?? [];
  const order = algos.map((a) => a.id);
  const name = useCallback((id: string) => algos.find((a) => a.id === id)?.label ?? id, [algos]);
  const m = metricOf(metric);
  const bands = useMemo(() => {
    if (!res || m.kind !== 'curve') return {};
    return Object.fromEntries(order.map((id) => [id, curveBands(res.runs.filter((r) => r.algorithm === id), m.id as 'score' | 'length')]));
  }, [res, m, order]);
  const rows = useMemo(() => (res ? standings(res, metric) : []), [res, metric]);
  const done = res?.runs.length ?? 0;
  const projectOk = (opts?.project.parts ?? 0) >= 2;
  const mins = (k: 'quick' | 'thorough') => (k === 'quick' ? 'the fast look' : 'about 3 times longer');
  // time left, from the runs finished so far and the number of workers running side by side
  const left = (() => {
    if (!res || res.status !== 'RUNNING' || !res.runs.length) return null;
    const avg = res.runs.reduce((n, r) => n + r.seconds, 0) / res.runs.length;
    const s = (avg * (res.jobs - res.runs.length)) / Math.max(1, res.config.workers ?? 4);
    return s < 90 ? 'under 2 min left' : `about ${Math.round(s / 60)} min left`;
  })();

  return (
    <div className="bench" data-testid="bench">
      <div className="bench-inner">
        <header className="bench-head">
          <h1>Benchmarks</h1>
          <p>Race the optimiser’s packing algorithms on the same parts, with the same search effort, and see which finds the best layouts.</p>
        </header>

        <div className="bench-controls" role="group" aria-label="Benchmark settings">
          <div className="b-field">
            <span className="b-label" id="b-parts">
              Parts to pack
            </span>
            <div className="b-seg" role="group" aria-labelledby="b-parts">
              <button type="button" aria-pressed={source === 'project'} disabled={!projectOk || running} onClick={() => setSource('project')} data-testid="bench-source-project" title={projectOk ? undefined : 'The project has fewer than two packable parts'}>
                Your project
                <span className="b-sub">{opts ? `${opts.project.name}, ${opts.project.parts} parts` : '…'}</span>
              </button>
              <button type="button" aria-pressed={source === 'dataset'} disabled={running} onClick={() => setSource('dataset')} data-testid="bench-source-dataset">
                A test set
                <span className="b-sub">same parts every time</span>
              </button>
            </div>
            {source === 'dataset' ? (
              <select className="b-select" aria-label="Test set" value={instance} disabled={running} onChange={(e) => setInstance(e.target.value)} data-testid="bench-instance">
                {(opts?.dataset ?? []).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.label}
                  </option>
                ))}
              </select>
            ) : null}
          </div>
          <div className="b-field">
            <span className="b-label" id="b-length">
              Run length
            </span>
            <div className="b-seg" role="group" aria-labelledby="b-length">
              {(['quick', 'thorough'] as const).map((k) => (
                <button key={k} type="button" aria-pressed={mode === k} disabled={running} onClick={() => setMode(k)} data-testid={`bench-mode-${k}`}>
                  {k === 'quick' ? 'Quick' : 'Thorough'}
                  <span className="b-sub">
                    {opts ? `${opts.modes[k].seeds} seeds, ${mins(k)}` : mins(k)}
                  </span>
                </button>
              ))}
            </div>
          </div>
          <div className="b-go">
            {running ? (
              <button type="button" className="b-btn" disabled={busy} onClick={() => void stop()} data-testid="bench-stop">
                Stop
              </button>
            ) : (
              <button type="button" className="b-btn primary" disabled={busy || !source || !opts} onClick={() => void start()} data-testid="bench-run">
                <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden>
                  <path d="M3 1.8v8.4L10 6z" fill="currentColor" />
                </svg>
                Run benchmark
              </button>
            )}
          </div>
        </div>
        {err ? (
          <p className="b-error" role="alert">
            <StatusIcon tone="err" size={14} /> {err}
          </p>
        ) : null}

        {!loaded ? (
          <div className="b-frame b-empty">Loading…</div>
        ) : !res ? (
          <div className="b-frame b-empty" data-testid="bench-empty">
            <h2>No benchmark yet</h2>
            <p>
              Choose the parts and a run length, then run it. Each algorithm searches the same parts several times with different random seeds, and every run’s best layout is re-checked on the parts’ true shapes. The lines draw in as runs finish.
            </p>
          </div>
        ) : (
          <>
            <div className="b-status" aria-live="polite" data-testid="bench-status">
              <span className={`b-state s-${res.status.toLowerCase()}`}>
                {res.status === 'RUNNING' ? <span className="b-pulse" aria-hidden /> : res.status === 'DONE' ? <StatusIcon tone="ok" size={12} /> : <StatusIcon tone="warn" size={12} />}
                {res.status === 'RUNNING' ? 'Running' : res.status === 'DONE' ? 'Finished' : res.status === 'FAILED' ? 'Failed' : 'Stopped'}
              </span>
              <span>
                {res.config.label.replace(/, Stage \d$/, '')}, Stage {res.config.stage}, {res.config.seeds} seeds, {res.config.budget.toLocaleString('en-US')} layouts per run
              </span>
              <span className="b-meter" aria-hidden>
                <span style={{ width: `${(100 * done) / Math.max(1, res.jobs)}%` }} />
              </span>
              <span className="num">
                {done} of {res.jobs} runs{res.status === 'RUNNING' ? `, ${elapsed(res.config.started)}${left ? `, ${left}` : ''}` : ''}
              </span>
              {res.config.mass_kg != null ? (
                <span title="Every algorithm packs the same parts, so the mass is the same for all of them">
                  Parts’ mass {res.config.mass_kg.toFixed(2)} kg, the same for every algorithm{res.config.mass_missing ? ` (${res.config.mass_missing} without a mass)` : ''}
                </span>
              ) : null}
            </div>
            {res.error ? (
              <p className="b-error">
                <StatusIcon tone="err" size={14} /> The run failed with {res.error}.
              </p>
            ) : null}
            {res.errors.length ? (
              <p className="b-error">
                <StatusIcon tone="warn" size={14} /> {res.errors.length} run{res.errors.length === 1 ? '' : 's'} ended in an error and {res.errors.length === 1 ? 'is' : 'are'} left out.
              </p>
            ) : null}

            <div className="bench-main">
              <section className="b-frame b-plot" aria-labelledby="b-metric-h">
                <div className="b-metrics" role="group" aria-label="Measurement">
                  {METRICS.map((x) => (
                    <button key={x.id} type="button" aria-pressed={metric === x.id} onClick={() => setMetric(x.id)} data-testid={`bench-metric-${x.id}`}>
                      {x.label}
                    </button>
                  ))}
                </div>
                <div className="b-plot-head">
                  <h2 id="b-metric-h">
                    {m.axis}
                    {m.unit ? <span className="b-unit"> ({m.unit})</span> : null}
                  </h2>
                  <span className="b-better">{m.better === 'lower' ? 'Lower is better' : 'Higher is better'}</span>
                </div>
                <p className="b-explain">{m.explain}</p>
                {done === 0 ? (
                  <div className="b-chart-empty">The first lines appear when the first runs finish.</div>
                ) : m.kind === 'curve' ? (
                  <RaceChart
                    bands={bands}
                    order={order}
                    name={name}
                    metric={m}
                    budget={res.config.budget}
                    reference={m.id === 'length' && res.config.known_optimum_mm ? { value: res.config.known_optimum_mm, label: `Best possible, ${res.config.known_optimum_mm} mm` } : null}
                  />
                ) : (
                  <ColumnsChart rows={rows} order={order} name={name} metric={m} />
                )}
                <p className="b-foot">
                  {m.kind === 'curve'
                    ? 'Each line is the median of the seeds finished so far. The shaded band holds the middle half of them.'
                    : m.kind === 'share'
                      ? 'Each bar is the share of that algorithm’s runs.'
                      : 'Each dot is one seed. The tick marks the median.'}
                </p>
              </section>

              <aside className="b-frame b-standings" aria-labelledby="b-standings-h" data-testid="bench-standings">
                <h2 id="b-standings-h">Standings</h2>
                <p className="b-verdict">{verdict(res, metric, name)}</p>
                <ol>
                  {rows.map((r, i) => (
                    <li key={r.algorithm} data-lead={i === 0 && r.median != null ? 'true' : undefined}>
                      <span className="b-rank num">{r.median != null ? i + 1 : '·'}</span>
                      <span className="b-dot" style={{ background: algoHex(r.algorithm) }} aria-hidden />
                      <span className="b-who">
                        {name(r.algorithm)}
                        <span className="b-sub">
                          {r.runs} of {res.config.seeds} runs, {r.feasible ? `${r.feasible} within every rule` : 'none within every rule'}
                        </span>
                      </span>
                      {r.median != null ? (
                        <span className="b-val num">
                          {fmtNumber(r.median, m)}
                          {m.unit ? <span className="b-u">{m.unit}</span> : null}
                        </span>
                      ) : <span className="b-val b-wait">{r.runs ? 'No value' : 'Waiting'}</span>}
                    </li>
                  ))}
                </ol>
                {metric === 'score' && res.tests.length && res.config.seeds >= 10 && rows.some((x) => x.median != null) ? (
                  <div className="b-tests">
                    <h3>Are the gaps real?</h3>
                    <ul>
                      {res.tests.map((t) => (
                        <li key={t.b}>
                          {t.verdict === 'hybrid better'
                            ? `${name(t.a)} beats ${name(t.b)}, and the gap holds up.`
                            : t.verdict === 'hybrid worse'
                              ? `${name(t.b)} beats ${name(t.a)}, and the gap holds up.`
                              : `${name(t.a)} and ${name(t.b)} are too close to call.`}
                          <span className="b-sub">
                            {' '}
                            (Wilcoxon p = {t.p_holm.toFixed(3)} after Holm correction, A12 = {t.a12.toFixed(2)}, {t.n} seeds)
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </aside>
            </div>

            <section className="b-algos" aria-labelledby="b-algos-h">
              <h2 id="b-algos-h">The contenders</h2>
              <ul>
                {algos.map((a) => (
                  <li key={a.id}>
                    <span className="b-swatch" style={{ background: algoHex(a.id) }} aria-hidden />
                    <div>
                      <strong>{a.label}</strong>
                      <span className="b-tech">{SELECTOR_NAMES[a.selector] ?? a.selector}</span>
                      <p>{a.about}</p>
                    </div>
                  </li>
                ))}
              </ul>
              {res.config.stage === 2 ? <p className="b-foot">On Stage 2 only the hybrid and constructive best-fit run, because the height-map decoder and NSGA-II work in Stage 1 only.</p> : null}
            </section>

            <details className="b-table">
              <summary>Every run as a table</summary>
              <div className="b-table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Algorithm</th>
                      <th className="num">Seed</th>
                      <th className="num">Score</th>
                      <th className="num">Length (mm)</th>
                      <th className="num">Balance (mm)</th>
                      <th className="num">Inertia, largest (kg·m²)</th>
                      <th className="num">Products of inertia (kg·m²)</th>
                      <th className="num">Heat path, mean (mm)</th>
                      <th className="num">Heat path, worst part (mm)</th>
                      <th className="num">First valid (s)</th>
                      <th className="num">Run time (s)</th>
                      <th>Re-checked</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...res.runs]
                      .sort((a, b) => order.indexOf(a.algorithm) - order.indexOf(b.algorithm) || a.seed - b.seed)
                      .map((r) => {
                        const s = curveBands([r], 'score');
                        return (
                          <tr key={`${r.algorithm}-${r.seed}`}>
                            <td>
                              <span className="b-dot" style={{ background: algoHex(r.algorithm) }} aria-hidden /> {name(r.algorithm)}
                            </td>
                            <td className="num">{r.seed}</td>
                            <td className="num">{s.length ? s[s.length - 1].median.toFixed(3) : 'none'}</td>
                            <td className="num">{r.L != null ? r.L.toFixed(1) : 'none'}</td>
                            <td className="num">{r.D != null ? r.D.toFixed(1) : 'none'}</td>
                            <td className="num">{r.I_max != null ? r.I_max.toPrecision(3) : 'none'}</td>
                            <td className="num">{r.I_products != null ? r.I_products.toPrecision(3) : 'none'}</td>
                            <td className="num">{r.heat_mean_mm != null ? r.heat_mean_mm.toFixed(1) : 'none'}</td>
                            <td className="num">{r.heat_max_mm != null ? r.heat_max_mm.toFixed(1) : 'none'}</td>
                            <td className="num">{r.first_valid_s != null ? r.first_valid_s.toFixed(2) : 'none'}</td>
                            <td className="num">{r.seconds.toFixed(1)}</td>
                            <td>{r.valid ? 'valid' : r.valid === false ? 'invalid' : 'no layout'}</td>
                          </tr>
                        );
                      })}
                  </tbody>
                </table>
              </div>
            </details>
          </>
        )}
      </div>
    </div>
  );
}
