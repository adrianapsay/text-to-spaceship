// The two places of the one path: the live view (what your agent is doing now), then a run. The current one is the
// soft white "you are here".
export function Steps({ current, runHref, onHome }: { current: 'live' | 'run'; runHref?: string | null; onHome?: () => void }) {
  return (
    <nav className="steps" aria-label="Steps">
      <a href="?" aria-current={current === 'live' ? 'step' : undefined}
        onClick={(e) => { if (onHome) { e.preventDefault(); onHome(); } }}>
        <span className="step-n" aria-hidden="true">1</span>Live view
      </a>
      {current === 'run' || !runHref
        ? <span className="step" aria-current={current === 'run' ? 'step' : undefined} aria-disabled={current !== 'run' || undefined}>
            <span className="step-n" aria-hidden="true">2</span>Run
          </span>
        : <a href={runHref}><span className="step-n" aria-hidden="true">2</span>Run</a>}
    </nav>
  );
}
