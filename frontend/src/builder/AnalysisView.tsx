// V3 CubeSat Builder — Engineering Analysis: every calculation in plain words first (its value, whether it meets the
// need, one sentence), with the working one click away — or always open in Expert mode: the equation, each input
// with where it came from, the assumptions, the sources and the fidelity. Stale results are dimmed and labelled while
// the analysis recomputes, never shown as current.
import type { Analysis, Calc, Check, RefInfo } from './analysisTypes';
import { calcStatus, prose, withUnit } from './analysisTypes';
import { Badge, Notice, Panel } from '../components/ui';

/** The verdict in words: the calculation's own, qualified by the compatibility check that judges the same thing, so
 *  the Analysis never says "meets" where the checks say a part's data is missing. */
export function VerdictBadge({ c, checks = [] }: { c: Calc; checks?: Check[] }) {
  const s = calcStatus(c, checks);
  if (!s) return null;
  return (
    <Badge tone={s.tone} title={s.detail ?? undefined}>
      {s.text}
    </Badge>
  );
}

function inputText(i: { value: unknown; unit: string | null }): string {
  if (i.value == null) return '—';
  if (typeof i.value === 'string') return i.value;
  return withUnit(i.value, i.unit);
}

/** The working behind a value: equation, inputs and their sources, assumptions, references, fidelity. */
export function Working({ c, refs }: { c: Calc; refs: Record<string, RefInfo> }) {
  const inputs = Object.entries(c.inputs ?? {});
  return (
    <div className="stack small" style={{ gap: 6 }} data-testid={`working-${c.id}`}>
      {c.equation ? <code className="bq-eq">{c.equation}</code> : null}
      {inputs.length ? (
        <table className="data small">
          <thead>
            <tr>
              <th>Input</th>
              <th>Value</th>
              <th>From</th>
            </tr>
          </thead>
          <tbody>
            {inputs.map(([k, i]) => (
              <tr key={k}>
                <td>{k}</td>
                <td>{inputText(i)}</td>
                <td className="muted">{i.source}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
      {c.assumptions?.length ? (
        <div>
          <div className="muted">Assumptions</div>
          <ul style={{ margin: '2px 0 0 16px' }}>
            {c.assumptions.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {c.refs?.length ? (
        <div>
          <div className="muted">Sources</div>
          <ul style={{ margin: '2px 0 0 16px' }}>
            {c.refs.map((k) => {
              const r = refs[k];
              return (
                <li key={k}>
                  {r ? (
                    <>
                      <a href={r.url} target="_blank" rel="noreferrer">
                        {r.title}
                      </a>{' '}
                      <span className="muted">
                        {' '}from {r.publisher}, accessed {r.accessed}
                      </span>
                    </>
                  ) : (
                    k
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ) : null}
      <span className="muted">
        Fidelity: {c.fidelity === 'preliminary' ? 'preliminary (traceable equation on verified data)' : 'conceptual (rough sizing, simplified physics)'}
      </span>
    </div>
  );
}

/** The same sentence, ignoring case and the closing full stop. */
const same = (x: string | null | undefined, y: string | null | undefined) =>
  !!x && !!y && x.trim().replace(/\.$/, '').toLowerCase() === y.trim().replace(/\.$/, '').toLowerCase();

/** One calculation as a row: label, value and verdict, its one plain sentence, and the working when the row opens
 *  (always open in Expert mode). */
export function CalcCard({ c, refs, expert, checks = [] }: { c: Calc; refs: Record<string, RefInfo>; expert: boolean; checks?: Check[] }) {
  const status = calcStatus(c, checks);
  const shown = c.value == null ? (c.missing ? 'not computed' : typeof c.text === 'string' ? c.text : '—') : withUnit(c.value, c.unit);
  return (
    <details className="calc" open={expert || undefined} data-testid={`calc-${c.id}`}>
      <summary>
        <span className="calc-top">
          <span className="calc-label">{c.label}</span>
          <span className="calc-value">
            <strong className="num">{shown}</strong>
            <VerdictBadge c={c} checks={checks} />
          </span>
        </span>
        {c.missing ? <span className="calc-line muted">It can't be computed because {lowerFirst(prose(c.missing))}.</span> : null}
        {typeof c.need === 'number' ? <span className="calc-line muted">The need is {withUnit(c.need, c.unit)}.</span> : null}
        {c.explain ? <span className="calc-line">{prose(c.explain)}</span> : null}
        {status?.detail && ![c.missing, c.explain].some((t) => same(t, status.detail)) ? <span className="calc-line muted">{prose(status.detail)}</span> : null}
        <span className="sr-only">Show the working</span>
      </summary>
      <div className="calc-working">
        <Working c={c} refs={refs} />
      </div>
    </details>
  );
}

const lowerFirst = (t: string) => (t.length > 1 && t[1] === t[1].toLowerCase() ? t[0].toLowerCase() + t.slice(1) : t);

/** The analysis by subsystem. */
export function AnalysisSection(props: { a: Analysis; stale: boolean; expert: boolean }) {
  const { a, stale } = props;
  return (
    <div className="stack" data-testid="analysis" aria-busy={stale}>
      {stale ? (
        <Notice tone="info" role="status">
          Recomputing for your latest change. The numbers below are from design version {a.design_version} and are not current.
        </Notice>
      ) : null}
      <Notice tone="warn">{prose(a.disclaimer)}</Notice>
      <div className="grid-2" style={{ opacity: stale ? 0.55 : 1 }}>
        {a.groups.map((g) => (
          <Panel key={g.id} title={g.label} id={`calc-group-${g.id}`}>
            <div className="calcs">
              {g.calcs.map((id) => (a.calcs[id] ? <CalcCard key={id} c={a.calcs[id]} refs={a.refs} expert={props.expert} checks={a.checks} /> : null))}
            </div>
          </Panel>
        ))}
      </div>
    </div>
  );
}
