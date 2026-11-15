// V3 CubeSat Builder — how a design comes together, step by step, on the Mission page and before a mission starts.
// Each step says in one line what happens (the backend's real pipeline: intake, questions, engine, recommend, compat,
// send), a toggle opens how it works, and once a design exists each step shows what it produced for this design.
import { useState } from 'react';
import type { Analysis } from './analysisTypes';
import { num } from './analysisTypes';
import type { BuilderView } from './types';
import { StatusIcon, type BadgeTone } from '../components/ui';

export type StepState = 'done' | 'now' | 'live' | 'next';

interface Step {
  id: string;
  title: string;
  line: string;
  how: string;
}

export const PROCESS_STEPS: Step[] = [
  {
    id: 'describe',
    title: 'You describe it',
    line: 'The Builder reads your sentence for the mission type and the target.',
    how: 'It matches keywords, without an AI model, and shows which of your words each finding came from. You confirm or change every one.',
  },
  {
    id: 'answer',
    title: 'You answer questions',
    line: 'Only the ones your mission needs. Skip one and it takes a default, marked ASSUMED.',
    how: 'The questions adapt to your answers. Imaging questions appear only for Earth observation, and the local time only for a sun-synchronous orbit.',
  },
  {
    id: 'orbit',
    title: 'It picks an orbit',
    line: 'The lowest orbit that keeps the satellite up long enough.',
    how: 'Unless you choose one, it is sun-synchronous, at the lowest altitude between 400 and 660 km where the satellite stays up 1.5 times the mission length. Orbit and mass affect each other, so this repeats until the altitude settles.',
  },
  {
    id: 'parts',
    title: 'It chooses parts',
    line: 'One real catalog part for each job, ranked by your priorities.',
    how: 'For every CubeSat size, parts that cannot do the job are dropped and the rest are ranked by price, mass, power, performance and volume. A value the maker does not publish counts as unknown, never as good. Solar panels are sized for the worst day and the battery for the longest eclipse.',
  },
  {
    id: 'check',
    title: 'It checks every size',
    line: 'Mass, power, data and volume, and whether the parts work together.',
    how: 'Each check reads published values or a calculation, and anything unpublished stays unverified. The smallest size that passes every hard check is recommended. The others stay in Trade-offs.',
  },
  {
    id: 'pack',
    title: 'You pack it in 3D',
    line: 'The optimiser arranges the parts inside the structure.',
    how: 'Every part inside the structure goes over with its catalog mass and its CAD, or a box of its published size. The optimiser packs 3U, 6U and 12U.',
  },
];

interface Result {
  text: string;
  tone?: BadgeTone;
}

/** Where each step stands for this design, and what it produced. */
export function processState(view: BuilderView | null, a: Analysis | null, stale: boolean, analysing: boolean): { state: StepState; result: Result | null }[] {
  if (!view) return PROCESS_STEPS.map((_, i) => ({ state: i === 0 ? 'now' : 'next', result: null }));
  const engine: StepState = a ? (stale ? 'live' : 'done') : analysing ? 'live' : 'next';
  const pending = engine === 'next' ? { text: 'After your first answer' } : engine === 'live' && !a ? { text: 'Working…' } : null;
  const updating = engine === 'live' && a ? { text: 'Updating…' } : null;
  const parts = a ? a.slots.reduce((n, s) => n + (a.picks[s.id]?.items ?? []).reduce((k, it) => k + it.qty, 0), 0) : 0;
  const anyPasses = a ? a.trade.some((t) => t.feasible) : false;
  const { answered, total } = view.completeness;
  return [
    { state: 'done', result: null },
    { state: view.next ? 'now' : 'done', result: { text: `${answered} of ${total} answered` } },
    {
      state: engine,
      result: updating ?? pending ?? (a ? { text: `${num(a.orbit.alt_km)} km${a.orbit.sso ? ', sun-synchronous' : ''}` } : null),
    },
    { state: engine, result: updating ?? pending ?? (a ? { text: `${parts} part${parts === 1 ? '' : 's'} in a ${a.size_label}` } : null) },
    {
      state: engine,
      result:
        updating ??
        pending ??
        (a
          ? !anyPasses
            ? { text: 'No size passes yet', tone: 'err' }
            : a.failures.length
              ? { text: `${a.size_label} fails ${a.failures.length} check${a.failures.length === 1 ? '' : 's'}`, tone: 'err' }
              : { text: `${a.size_label} passes`, tone: 'ok' }
          : null),
    },
    { state: 'next', result: null },
  ];
}

const HOW_KEY = 't2s.builder.processHow';
function readHow(): boolean {
  try {
    return localStorage.getItem(HOW_KEY) === '1';
  } catch {
    return false;
  }
}

export function ProcessSteps(props: { view: BuilderView | null; a: Analysis | null; stale?: boolean; analysing?: boolean; compact?: boolean; /** a compact rail: titles and results, the descriptions on request */ rail?: boolean }) {
  const [how, setHow] = useState(readHow);
  const toggle = () => {
    setHow(!how);
    try {
      localStorage.setItem(HOW_KEY, how ? '0' : '1');
    } catch {
      /* the toggle still works for this visit */
    }
  };
  const states = processState(props.view, props.a, !!props.stale, !!props.analysing);
  return (
    <section className={`process${props.compact ? ' compact' : ''}${props.rail ? ' rail' : ''}${how ? ' open' : ''}`} aria-labelledby="process-h" data-testid="process">
      <div className="process-head">
        <div>
          <h2 id="process-h">How your satellite gets designed</h2>
          <p className="muted">
            {props.view
              ? 'Steps 3 to 5 run again after every answer, so the satellite model updates as you go.'
              : 'You describe it and answer a few questions. The Builder does the rest, and you can change any answer later.'}
          </p>
        </div>
        <button type="button" className="btn ghost small" aria-expanded={how} aria-controls="process-steps" onClick={toggle} data-testid="process-how">
          {how ? 'Hide the details' : 'How each step works'}
        </button>
      </div>
      <ol className="process-steps" id="process-steps">
        {PROCESS_STEPS.map((s, i) => {
          const { state, result } = states[i];
          return (
            <li key={s.id} className="p-step" data-state={state} aria-current={state === 'now' ? 'step' : undefined} data-testid={`process-${s.id}`}>
              <div className="p-track" aria-hidden>
                <span className="p-mark">{state === 'done' ? <StatusIcon tone="ok" size={12} /> : i + 1}</span>
              </div>
              <h3>
                <span className="sr-only">Step {i + 1}, {state === 'done' ? 'done' : state === 'now' ? 'now' : state === 'live' ? 'in progress' : 'to come'}. </span>
                {s.title}
              </h3>
              <p className="p-line">{s.line}</p>
              {how ? <p className="p-how">{s.how}</p> : null}
              {result ? (
                <p className={`p-result num${result.tone ? ` t-${result.tone}` : ''}`}>
                  {result.tone ? <StatusIcon tone={result.tone} size={14} /> : null}
                  {result.text}
                </p>
              ) : null}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
