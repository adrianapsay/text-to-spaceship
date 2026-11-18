// The team's pipeline on the live view (docs/agent/live/PIPELINE-BRIEF.md): six stage tiles in a row under the
// header, and one stage's detail in the right-hand panel. Answer first (the status and the stage's answer), then one
// plain sentence, then the checks; each check's equation, inputs and sources open on request. Not a modal: the model
// stays in view.
import { useEffect, useRef } from 'react';
import type { GetPipelineOut, ItemStatus, PipelineGroup, PipelineItem, StageKey, StageStatus, Verifier } from './types';
import { Chevron, StatusShape, type StatusKind } from './StoryIcons';
import './pipeline.css';

export const STAGE_WORD: Record<StageStatus, string> = {
  given: 'Given', pass: 'Pass', fail: 'Fails', unproven: 'Not proven', not_checked: 'Not checked yet',
  running: 'Packing now', not_applicable: 'Does not apply',
};
/** What each status means, for the tile's and the item's accessible description. */
export const STAGE_MEANS: Record<StageStatus, string> = {
  given: 'set by the brief or the mission, nothing to check',
  pass: 'every check here passes',
  fail: 'at least one check here fails',
  unproven: 'no check fails, but some cannot be decided because the makers do not publish the data',
  not_checked: 'nothing checks part of this stage yet',
  running: 'the packers are placing the parts',
  not_applicable: 'these checks are for satellites in orbit, not a custom box',
};
const ORDER: Record<ItemStatus, number> = { fail: 0, unproven: 1, not_checked: 2, pass: 3, given: 4, not_applicable: 5 };

export function shapeOf(s: StageStatus | ItemStatus): StatusKind | null {
  return s === 'pass' ? 'ok' : s === 'fail' ? 'fail' : s === 'unproven' ? 'unproven' : s === 'not_checked' ? 'unchecked'
    : s === 'not_applicable' ? 'na' : null;
}

/** The status as shape and word; "given" is the paper system's ■, "running" the live dot. */
export function StatusMark({ status, word = true, size = 14 }: { status: StageStatus | ItemStatus; word?: boolean; size?: number }) {
  const k = shapeOf(status);
  return (
    <span className={`pl-mark pl-s-${status}`}>
      {k ? <StatusShape kind={k} size={size} /> : status === 'running' ? <span className="live-dot pl-dot" aria-hidden="true" /> : <span className="sq pl-given" aria-hidden="true" />}
      {word && <span className="pl-word">{STAGE_WORD[status]}</span>}
    </span>
  );
}

/** A number as people read it: whole numbers with separators, others to four significant figures, never 2.0. */
export function fmtValue(v: number | string | null, unit: string | null): string | null {
  if (v === null || v === undefined || v === '') return null;
  let t: string;
  if (typeof v === 'number') {
    if (!Number.isFinite(v)) return null;
    t = Number.isInteger(v) ? v.toLocaleString('en-US') : (+v.toPrecision(4)).toLocaleString('en-US', { maximumFractionDigits: 6 });
  } else t = v;
  return unit ? `${t} ${unit}` : t;
}

// ---------------------------------------------------------------------------------------------- the row
export function PipelineRow({ data, open, onOpen, note, past }: {
  data: GetPipelineOut | null; open: StageKey | null; onOpen: (k: StageKey) => void;
  /** Why there is no pipeline yet (loading, or the server's error), shown in place of the tiles. */
  note?: string | null;
  /** The model shows an earlier moment of the run: the stages still describe the latest, and the row says so. */
  past?: { n: number; total: number; back: string; onBack: () => void } | null;
}) {
  return (
    <nav className="pl-row" aria-label="The design, from the prompt to the build package" data-past={past ? 'on' : undefined}>
      {data ? (
        <ol className="pl-tiles">
          {data.stages.map((s) => (
            <li key={s.key}>
              <button type="button" className="pl-tile" data-stage={s.key} aria-pressed={open === s.key}
                aria-label={`Stage ${s.n} of 6, ${s.title}. ${STAGE_WORD[s.status]}: ${STAGE_MEANS[s.status]}. ${s.answer}.`}
                onClick={() => onOpen(s.key)}>
                <span className="pl-tile-h"><span className="pl-n">{s.n}</span><span className="pl-name">{s.title}</span></span>
                <StatusMark status={s.status} />
                <span className="pl-ans">{s.answer}</span>
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="pl-wait">{note ?? 'Reading the stages of this design.'}</p>
      )}
      {data && past && (
        <p className="pl-past" role="status">
          <span>These stages describe the latest moment. The model below shows moment {past.n} of {past.total}.</span>
          <button type="button" className="pl-past-go" onClick={past.onBack}>{past.back}</button>
        </p>
      )}
    </nav>
  );
}

// ---------------------------------------------------------------------------------------------- the panel
/** The answer over the whole pipeline, for the panel once the run is done: the headline and where to look first. */
export function PipelineSummary({ data, onOpen }: { data: GetPipelineOut; onOpen: (k: StageKey) => void }) {
  const first = data.stages.find((s) => s.status === 'fail') ?? data.stages.find((s) => s.status === 'unproven')
    ?? data.stages.find((s) => s.status === 'not_checked');
  return (
    <section className="pl-sum" aria-label="Where the design stands">
      <p className="p-label"><span className="sq" aria-hidden="true" />Where the design stands</p>
      <p className="pl-head">{data.headline}</p>
      {first && (
        <button type="button" className="trail-open pl-go" onClick={() => onOpen(first.key)}>
          Open {first.title} <span aria-hidden="true">→</span>
        </button>
      )}
    </section>
  );
}

export function StageDetail({ data, stage: key, onClose, onStage, onPack }: {
  data: GetPipelineOut; stage: StageKey; onClose: () => void; onStage: (k: StageKey) => void;
  /** Layout only: open the packing step-through. */
  onPack?: (() => void) | null;
}) {
  const i = data.stages.findIndex((s) => s.key === key);
  const s = data.stages[i];
  const head = useRef<HTMLHeadingElement>(null);
  useEffect(() => { head.current?.focus(); }, [key]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); onClose(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  if (!s) return null;
  const prev = data.stages[i - 1];
  const next = data.stages[i + 1];
  return (
    <section className="lv-now pl-detail" aria-labelledby="pl-detail-h">
      <div className="p-head">
        <p className="p-label"><span className="sq" aria-hidden="true" />Stage {s.n} of 6</p>
        <button type="button" className="pk-exit" onClick={onClose}>Back to the live view <kbd>Esc</kbd></button>
      </div>
      <h2 id="pl-detail-h" className="p-title pl-title" tabIndex={-1} ref={head}>{s.title}</h2>
      <p className="pl-verdict"><StatusMark status={s.status} /><span className="pl-verdict-a">{s.answer}</span></p>
      {s.sentence && <p className="p-sentence">{s.sentence}</p>}
      {s.key === 'verification' && data.layout_name && <p className="pl-note">These checks are on the {data.layout_name}.</p>}
      {s.key === 'layout' && onPack && (
        <div className="actions"><button type="button" className="pk-open" onClick={onPack}>See how it was packed <span aria-hidden="true">→</span></button></div>
      )}
      {s.on_fail && (s.status === 'fail' || s.status === 'unproven') && (
        <div className="pl-back">
          <p className="pl-k">What it sends back</p>
          <p>{s.on_fail}</p>
        </div>
      )}
      {s.groups.map((g) => <Group key={g.key} g={g} />)}
      {s.key === 'verification' && data.mass_properties && data.mass_properties.left_out.length > 0 && (
        <p className="pl-note">The mass properties leave out {leftOut(data.mass_properties.left_out)}.</p>
      )}
      <p className="pl-disc">{data.disclaimer}</p>
      <div className="pl-nav">
        {prev ? <button type="button" className="trail-open" onClick={() => onStage(prev.key)}><span aria-hidden="true">←</span> {prev.title}</button> : <span />}
        {next ? <button type="button" className="trail-open" onClick={() => onStage(next.key)}>{next.title} <span aria-hidden="true">→</span></button> : <span />}
      </div>
    </section>
  );
}

const NEEDS_WORK = new Set<ItemStatus>(['fail', 'unproven', 'not_checked']);

/** "4 × AAC Clyde Space PHOTON-SIDE (3U) (external, not packed) and …": repeated parts once, with their count. */
export function leftOut(items: string[]): string {
  const n = new Map<string, number>();
  for (const x of items) n.set(x, (n.get(x) ?? 0) + 1);
  const said = [...n].map(([x, k]) => (k > 1 ? `${k} × ${x}` : x));
  return said.length > 1 ? `${said.slice(0, -1).join('; ')} and ${said[said.length - 1]}` : said[0] ?? '';
}

/** "6 that pass and 4 values": what the folded rest of a group holds. */
export function restLabel(items: PipelineItem[]): string {
  const pass = items.filter((i) => i.status === 'pass').length;
  const given = items.length - pass;
  const v = (n: number) => `${n} ${n === 1 ? 'value' : 'values'}`;
  return pass && given ? `${pass} that pass and ${v(given)}` : pass ? `${pass} that pass` : v(given);
}

function Group({ g }: { g: PipelineGroup }) {
  const items = [...g.items].sort((a, b) => ORDER[a.status] - ORDER[b.status]);
  const opens = g.status === 'fail' || g.status === 'unproven' || (g.status === 'not_checked' && g.items.length <= 3);
  // In a group that needs work, what needs work comes first; the passes and plain values fold under one line.
  const work = items.filter((i) => NEEDS_WORK.has(i.status));
  const rest = items.filter((i) => !NEEDS_WORK.has(i.status));
  const fold = work.length > 0 && rest.length > 2;
  return (
    <details className={`pl-group pl-g-${g.status}`} open={opens}>
      <summary>
        <span className="pl-g-t"><StatusMark status={g.status} word={false} />{g.title}</span>
        <span className="pl-g-w">{STAGE_WORD[g.status]}<Chevron /></span>
      </summary>
      {g.sentence && <p className="pl-g-s">{g.sentence}</p>}
      {items.length > 0 && <ul className="pl-items">{(fold ? work : items).map((it) => <Item key={it.key} it={it} />)}</ul>}
      {fold && (
        <details className="pl-rest">
          <summary>Show {restLabel(rest)}<Chevron /></summary>
          <ul className="pl-items">{rest.map((it) => <Item key={it.key} it={it} />)}</ul>
        </details>
      )}
    </details>
  );
}

/** Values longer than this go on their own line under the title, so the title keeps its width. */
const LONG_VALUE = 18;

function Item({ it }: { it: PipelineItem }) {
  const value = fmtValue(it.value, it.unit);
  const long = !!value && value.length > LONG_VALUE;
  const says = it.status === 'fail' || it.status === 'unproven' || it.status === 'not_checked';
  const more = !!(it.equation || it.inputs.length || it.assumptions.length || it.source || it.limit || it.checked_by || (!says && it.sentence));
  const body = (
    <>
      <StatusMark status={it.status} word={false} size={12} />
      <span className="pl-i-t">{it.title}<span className="sr-only">, {STAGE_WORD[it.status]}</span></span>
      {value ? <span className="pl-i-v">{value}</span> : <span aria-hidden="true" />}
      {more ? <span className="pl-i-c" aria-hidden="true"><Chevron /></span> : <span aria-hidden="true" />}
      {says && it.sentence && <span className="pl-i-s">{it.sentence}</span>}
      {says && it.fix && <span className="pl-i-s pl-fix"><span className="pl-k">Fix</span> {it.fix}</span>}
    </>
  );
  return (
    <li className={`pl-item pl-i-${it.status}${long ? ' pl-i-long' : ''}`}>
      {more ? (
        <details>
          <summary className="pl-i-sum">{body}</summary>
          <Working it={it} />
        </details>
      ) : <div className="pl-i-sum">{body}</div>}
    </li>
  );
}

/** The working of one item: its limit, the plain sentence when it passed, the equation, the inputs and where each
 * comes from, the assumptions (ASSUMED stays a label), and who computed it. */
function Working({ it }: { it: PipelineItem }) {
  const says = it.status === 'fail' || it.status === 'unproven' || it.status === 'not_checked';
  // an assumption that only repeats the item's sentence is said once
  const same = (a: string) => a.trim().replace(/\.$/, '') === it.sentence.trim().replace(/\.$/, '');
  const asm = it.assumptions.filter((a) => !same(a));
  return (
    <div className="pl-work">
      {!says && it.sentence && <p>{it.sentence}</p>}
      {it.limit && <p><span className="pl-k">Held against</span> {it.limit}</p>}
      {it.equation && <p className="pl-eq"><code>{it.equation}</code></p>}
      {it.inputs.length > 0 && (
        <table className="pl-in">
          <caption className="sr-only">Inputs to {it.title}</caption>
          <thead><tr><th scope="col">Input</th><th scope="col">Value</th><th scope="col">From</th></tr></thead>
          <tbody>
            {it.inputs.map((x) => (
              <tr key={x.name}><th scope="row"><code>{x.name}</code></th><td>{fmtValue(x.value, x.unit) ?? 'not published'}</td><td>{x.source || 'not stated'}</td></tr>
            ))}
          </tbody>
        </table>
      )}
      {asm.length > 0 && <ul className="pl-asm">{asm.map((a) => <li key={a}>{a}</li>)}</ul>}
      {it.source && <p className="pl-src"><span className="pl-k">Source</span> {it.source}</p>}
      {it.checked_by && <HowChecked v={it.checked_by} title={it.title} />}
    </div>
  );
}

/** How the item is computed: the method in a sentence, the software it runs with its version and licence (closed
 * source said plainly), and the reference it follows, so anyone can rerun or audit it (docs/VERIFIERS.md). */
function HowChecked({ v, title }: { v: Verifier; title: string }) {
  return (
    <>
      <p className="pl-how"><span className="pl-k">How it's checked</span> {v.method}</p>
      {v.software.length > 0 && (
        <table className="pl-in pl-sw">
          <caption className="sr-only">Software behind {title}</caption>
          <thead><tr><th scope="col">Software</th><th scope="col">Version</th><th scope="col">Licence</th></tr></thead>
          <tbody>
            {v.software.map((s) => (
              <tr key={s.name}>
                <th scope="row">{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.name}</a> : s.name}</th>
                <td>{s.version ?? 'not reported'}</td>
                <td>{s.licence}, {s.open_source ? 'open source' : 'closed source'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {v.reference && <p><span className="pl-k">Reference</span> {v.reference}</p>}
    </>
  );
}
