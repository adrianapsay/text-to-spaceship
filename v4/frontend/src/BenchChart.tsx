// "How these packers did elsewhere": a small, honest chart of the benchmark evidence, one source at a time with its
// name and file on it. V3's benchmark is a dot (mean rank over 16 instance-preset blocks) on a thin bar (the middle half
// of the packer's block ranks), one row per packer, best first, so a long bar reads as "it swings" and overlapping bars
// as "not shown apart". V4's own brief benchmark is a count of certified layouts. Dadmehr's nesting benchmark has none
// of these packers, so it is words only, marked as context. Ink marks the packers in this run, grey the rest; the
// packer on the stage is ringed; every row has a hover/focus tip, and the table view holds the same numbers.
import { useMemo, useState } from 'react';
import type { ListPackersOut } from './types';
import { nestingRows, tieSentence, v3Rows, v4Rows, type V3Row } from './packerData';

type Tab = 'v3' | 'v4' | 'nesting';
const TAB_WORD: Record<Tab, string> = { v3: 'Benchmark', v4: 'Briefs', nesting: 'Nesting' };

export function BenchChart({ packers, inRun, current }: { packers: ListPackersOut; inRun: Set<string>; current: string | null }) {
  const [tab, setTab] = useState<Tab>('v3');
  const [table, setTable] = useState(false);
  const src = (id: string) => packers.sources.find((s) => s.id === id);
  return (
    <section className="bench" aria-labelledby="bench-h">
      <div className="bench-head">
        <p className="p-label" id="bench-h"><span className="sq" aria-hidden="true" />How these packers did elsewhere</p>
        <div className="lv-seg bench-tabs" role="tablist" aria-label="Benchmark">
          {(Object.keys(TAB_WORD) as Tab[]).map((t) => (
            <button key={t} type="button" role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{TAB_WORD[t]}</button>
          ))}
        </div>
      </div>
      {tab === 'v3' && <V3Chart packers={packers} inRun={inRun} current={current} table={table} />}
      {tab === 'v4' && <V4Chart packers={packers} inRun={inRun} current={current} table={table} />}
      {tab === 'nesting' && (
        <div className="bench-words">
          <p className="bench-tag">Context only, never evidence for a packer here</p>
          <p>Dadmehr’s nesting benchmark packs random part sets free-standing and scores them by density, a different problem and different code. None of its 18 algorithms is one of these packers, so only their nearest relatives are shown.</p>
          <ul>{nestingRows(packers).map((r) => <li key={r.algo}>{r.sentence}</li>)}</ul>
          <p className="bench-src">{src('nesting-benchmark')?.label}, {src('nesting-benchmark')?.file}. {src('nesting-benchmark')?.headline}</p>
        </div>
      )}
      {tab !== 'nesting' && (
        <button type="button" className="bench-table-btn" aria-pressed={table} onClick={() => setTable((x) => !x)}>{table ? 'Show the chart' : 'Show as a table'}</button>
      )}
    </section>
  );
}

const W = 340; const ROW = 26; const L = 112; const R = 14; const TOP = 8; const AX = 34;

function V3Chart({ packers, inRun, current, table }: { packers: ListPackersOut; inRun: Set<string>; current: string | null; table: boolean }) {
  const rows = useMemo(() => v3Rows(packers, inRun), [packers, inRun]);
  const [tip, setTip] = useState<V3Row | null>(null);
  const s = packers.sources.find((x) => x.id === 'v3-benchmark');
  const n = rows[0]?.n.of ?? 9;
  const X = (r: number) => L + ((r - 1) / (n - 1)) * (W - L - R);
  const H = TOP + rows.length * ROW + AX;
  if (!rows.length) return <p className="bench-src">The packer benchmark file is not in this checkout.</p>;
  return (
    <div className="bench-body">
      <p className="bench-read">Mean rank over {rows[0].n.blocks} problem-and-weighting blocks of the packer benchmark, 1 is best. The bar is the middle half of a packer’s block ranks.</p>
      {table ? (
        <table className="bench-table">
          <thead><tr><th scope="col">Packer</th><th scope="col">Mean rank</th><th scope="col">Middle half</th><th scope="col">First in</th><th scope="col">Here</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id} aria-current={r.id === current ? 'true' : undefined}>
              <th scope="row">{r.name} <span className="bench-algo">{r.algorithm}, {r.id}</span></th><td>{r.n.mean_rank.toFixed(2)}</td><td>{r.n.rank_q1} to {r.n.rank_q3}</td><td>{r.n.wins} of {r.n.blocks}</td>
              <td>{r.inRun ? 'In this run' : r.runs ? 'Can run' : 'Cannot run here'}</td>
            </tr>
          ))}</tbody>
        </table>
      ) : (
        <div className="bench-plot">
          <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="group" aria-label={`Mean rank of ${rows.length} packers in the packer benchmark, best first`} onMouseLeave={() => setTip(null)}>
            {Array.from({ length: n }, (_, i) => i + 1).map((t) => (
              <g key={t}>
                <line x1={X(t)} x2={X(t)} y1={TOP} y2={H - AX + 4} className="bench-grid" />
                <text x={X(t)} y={H - AX + 18} className="bench-tick" textAnchor="middle">{t}</text>
              </g>
            ))}
            <text x={(L + W - R) / 2} y={H - 3} className="bench-axis" textAnchor="middle">Rank among {n} packers, 1 is best</text>
            {rows.map((r, i) => {
              const y = TOP + i * ROW + ROW / 2;
              const tone = r.inRun ? 'in' : 'out';
              return (
                <g key={r.id} className={`bench-row bench-${tone}${r.id === current ? ' bench-cur' : ''}`} tabIndex={0} role="img"
                  aria-label={`${r.name}${r.inRun ? ', in this run' : r.runs ? '' : ', cannot run here'}. ${r.sentence}`}
                  onMouseEnter={() => setTip(r)} onFocus={() => setTip(r)} onBlur={() => setTip(null)}>
                  <rect x={0} y={y - ROW / 2} width={W} height={ROW} className="bench-hit" />
                  <text x={0} y={y} dominantBaseline="middle" className="bench-label">{r.name}</text>
                  <line x1={X(r.n.rank_q1)} x2={X(r.n.rank_q3)} y1={y} y2={y} className="bench-bar" />
                  {r.id === current && <circle cx={X(r.n.mean_rank)} cy={y} r={8.5} className="bench-ring" />}
                  {r.runs ? <circle cx={X(r.n.mean_rank)} cy={y} r={5} className="bench-dot" /> : <circle cx={X(r.n.mean_rank)} cy={y} r={4.4} className="bench-dot bench-hollow" />}
                </g>
              );
            })}
          </svg>
          {tip && (
            <div className="bench-tip" role="status" style={{ top: `${((TOP + rows.indexOf(tip) * ROW + ROW) / H) * 100}%` }}>
              <p><b>{tip.name}</b>{tip.runs ? '' : ', cannot run here'}</p>
              <p className="bench-algo">{tip.algorithm}, internally {tip.id}</p>
              <p className="num">Mean rank {tip.n.mean_rank.toFixed(2)}, middle half {tip.n.rank_q1} to {tip.n.rank_q3}, first in {tip.n.wins} of {tip.n.blocks}</p>
              {tip.n.i2 && <p>Inside the CubeSat frame {tip.n.i2.feasible} of {tip.n.i2.runs} runs found a layout that broke no rule.</p>}
              {!tip.n.i2 && <p>Never run inside a CubeSat frame.</p>}
            </div>
          )}
          <ul className="bench-key" aria-label="Key">
            <li><svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="4.5" className="bench-key-in" /></svg>In this run</li>
            <li><svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="4.5" className="bench-key-out" /></svg>Not in this run</li>
            <li><svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="4" className="bench-key-hollow" /></svg>Cannot run here</li>
          </ul>
        </div>
      )}
      <p className="bench-note">{tieSentence(rows)} {s?.caveats[0]}</p>
      <p className="bench-src">{s?.label} ({s?.date}), {s?.file}. {s?.headline.split('. ')[0]}.</p>
    </div>
  );
}

function V4Chart({ packers, inRun, current, table }: { packers: ListPackersOut; inRun: Set<string>; current: string | null; table: boolean }) {
  const rows = v4Rows(packers, inRun);
  const s = packers.sources.find((x) => x.id === 'v4-briefs');
  if (!rows.length) return <p className="bench-src">The brief benchmark file is not in this checkout.</p>;
  const max = Math.max(...rows.map((r) => r.n.variants));
  const X = (v: number) => L + (v / max) * (W - L - R - 40);
  const H = TOP + rows.length * 34 + 10;
  return (
    <div className="bench-body">
      <p className="bench-read">Layouts the certifier certified in this app’s brief benchmark, out of each packer’s layouts on {rows[0].n.briefs} briefs.</p>
      {table ? (
        <table className="bench-table">
          <thead><tr><th scope="col">Packer</th><th scope="col">Certified</th><th scope="col">Briefs certified</th><th scope="col">Checks passed, mean</th></tr></thead>
          <tbody>{rows.map((r) => (
            <tr key={r.id}><th scope="row">{r.name} <span className="bench-algo">{r.algorithm}, {r.id}</span></th><td>{r.n.certified} of {r.n.variants}</td><td>{r.n.briefs_certified.length}</td><td>{r.n.mean_checks_share != null ? `${Math.round(r.n.mean_checks_share * 100)} %` : '—'}</td></tr>
          ))}</tbody>
        </table>
      ) : (
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="group" aria-label="Certified layouts per packer in the brief benchmark">
          {rows.map((r, i) => {
            const y = TOP + i * 34 + 14;
            return (
              <g key={r.id} className={`bench-row bench-${r.inRun ? 'in' : 'out'}${r.id === current ? ' bench-cur' : ''}`} tabIndex={0} role="img" aria-label={`${r.name}. ${r.sentence}`}>
                <text x={0} y={y} dominantBaseline="middle" className="bench-label">{r.name}</text>
                <line x1={X(0)} x2={X(max)} y1={y} y2={y} className="bench-track" />
                {r.n.certified > 0 && <line x1={X(0)} x2={X(r.n.certified)} y1={y} y2={y} className="bench-fill" />}
                <text x={X(max) + 8} y={y} dominantBaseline="middle" className="bench-val">{r.n.certified} of {r.n.variants}</text>
              </g>
            );
          })}
        </svg>
      )}
      <p className="bench-note">Only the Builder and the Search ran in this benchmark, three tries per brief, so it is a small sample.{rows.filter((r) => r.n.only_packer_certified.length).map((r) => ` The ${r.name} packer was the only one to make a certified layout for ${r.n.only_packer_certified.length === 1 ? 'one brief' : `${r.n.only_packer_certified.length} briefs`} (${r.n.only_packer_certified.join(', ')}).`).join('')}</p>
      <p className="bench-src">{s?.label} ({s?.date}), {s?.file}.</p>
    </div>
  );
}
