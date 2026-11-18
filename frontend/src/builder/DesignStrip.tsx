// V3 CubeSat Builder — the design's readouts: the answer first (does this size pass, mass against the limit, energy
// margin, data returned, the checks), each value with its status in words. Figures tick to new values on a recompute;
// the strip is dimmed and labelled while the analysis of a newer version runs.
import type { Analysis, CheckStatus } from './analysisTypes';
import { calcStatus, listText, num, sentence, withUnit } from './analysisTypes';
import { Badge, type BadgeTone } from '../components/ui';
import { Tick } from './Manifest';
import type { ReactNode } from 'react';

const CHECK_WORDS: [CheckStatus, string, BadgeTone][] = [
  ['incompatible', 'incompatible', 'err'],
  ['unknown', 'insufficient information', 'warn'],
  ['assumptions', 'with assumptions', 'warn'],
];

function Readout(props: { label: string; value: ReactNode; tone?: BadgeTone; status?: string; note?: ReactNode; title?: string; testid: string }) {
  return (
    <div className="bq-readout" data-testid={props.testid} title={props.title}>
      <div className="k">{props.label}</div>
      <div className="v num">{props.value}</div>
      <div className="n">
        {props.status ? <Badge tone={props.tone ?? 'neutral'}>{props.status}</Badge> : null}
        {props.note ? <span>{props.note}</span> : null}
      </div>
    </div>
  );
}

export function DesignStrip({ a, stale, onChecks, compact }: { a: Analysis; stale: boolean; onChecks?: () => void; compact?: boolean }) {
  const mass = a.calcs['budget.mass'];
  const margin = a.calcs['power.margin'];
  const data = a.calcs['budget.data'];
  const ms = mass ? calcStatus(mass, a.checks) : null;
  const ps = margin ? calcStatus(margin, a.checks) : null;
  const ds = data ? calcStatus(data, a.checks) : null;
  const counts = a.check_summary.counts;
  const worst = CHECK_WORDS.find(([s]) => counts[s] > 0);
  const failing = a.failures.length;
  const total = CHECK_WORDS.reduce((n, [s]) => n + counts[s], counts.compatible);
  const n = (v: unknown) => (typeof v === 'number' ? v : null);
  return (
    <section
      className={`bq-strip${compact ? ' compact' : ''}`}
      aria-label="Design readouts"
      aria-busy={stale}
      style={{ opacity: stale ? 0.55 : 1 }}
      data-testid="design-strip"
    >
      {compact ? null : (
        <Readout
          testid="readout-size"
          label="Size"
          value={a.size_label}
          tone={failing ? 'err' : 'ok'}
          status={failing ? `${failing} failing` : 'passes'}
          note={`${num(a.orbit.alt_km)} km${a.orbit.sso ? ', sun-synchronous' : ''}`}
          title={failing ? sentence(`${listText(a.failures)}.`) : a.size_why}
        />
      )}
      <Readout
        testid="readout-mass"
        label="Mass with margin"
        value={<Tick value={n(mass?.with_margin_kg)} format={(x) => withUnit(x, 'kg')} />}
        tone={ms?.tone}
        status={ms?.text}
        note={mass ? `of ${withUnit(mass.limit_kg, 'kg')}` : undefined}
        title={ms?.detail ?? undefined}
      />
      <Readout
        testid="readout-power"
        label="Energy margin, worst day"
        value={<Tick value={n(margin?.value)} format={(x) => withUnit(x, margin?.unit ?? '%')} />}
        tone={ps?.tone}
        status={ps?.text}
        note={typeof margin?.target_pct === 'number' ? `need ${withUnit(margin.target_pct, '%')}` : undefined}
        title={ps?.detail ?? undefined}
      />
      <Readout
        testid="readout-data"
        label="Data returned daily"
        value={<Tick value={n(data?.value)} format={(x) => withUnit(x, data?.unit ?? '%')} />}
        tone={ds?.tone}
        status={ds?.text}
        note="of the data collected"
        title={ds?.detail ?? undefined}
      />
      <div className="bq-readout" data-testid="readout-checks">
        <div className="k">Compatibility checks</div>
        <div className="v num">
          <Tick value={counts.compatible} format={(x) => String(Math.round(x))} /> of {total} pass
        </div>
        <div className="n">
          {worst ? (
            <Badge tone={worst[2]}>
              {counts[worst[0]]} {worst[1]}
            </Badge>
          ) : (
            <Badge tone="ok">all compatible</Badge>
          )}
          {onChecks && worst ? (
            <button type="button" className="bq-link" onClick={onChecks}>
              See them
            </button>
          ) : null}
        </div>
      </div>
    </section>
  );
}
