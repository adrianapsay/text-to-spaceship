import { useEffect, useState } from 'react';
import { session, hasSession } from '../api/session';
import { useApp } from '../store/store';
import { Badge } from './ui';
import { fmt } from '../lib/fmt';
import { runTime } from '../lib/runTime';

export function MockBanner() {
  const mode = useApp((s) => s.conn.mode);
  const reason = useApp((s) => s.conn.modeReason);
  const detected = useApp((s) => s.conn.backendDetected);
  if (mode !== 'mock') return null;
  return (
    <div className="mock-banner" role="note" data-testid="mock-banner">
      <span>MOCK DATA</span>
      <span style={{ fontWeight: 400 }}>
        In-browser mock backend ({reason}). Parts come from the synthetic dataset; layouts are placeholders, not optimisation results. Values marked MOCK are illustrative.
      </span>
      {detected ? (
        <button type="button" className="btn small" onClick={() => window.location.reload()}>
          A backend now answers /api/health. Reload to use it.
        </button>
      ) : null}
    </div>
  );
}

export function BackendStatus() {
  const mode = useApp((s) => s.conn.mode);
  const ws = useApp((s) => s.conn.wsState);
  const attempt = useApp((s) => s.conn.reconnectAttempt);
  const next = useApp((s) => s.conn.nextRetryMs);
  const tone = ws === 'open' ? 'ok' : ws === 'reconnecting' || ws === 'connecting' ? 'warn' : 'err';
  const text =
    ws === 'open'
      ? 'connected'
      : ws === 'reconnecting'
        ? `reconnecting${next ? ` in ${(next / 1000).toFixed(2)} s` : ''} (attempt ${attempt})`
        : ws === 'connecting'
          ? 'connecting…'
          : ws === 'closed'
            ? 'disconnected'
            : 'starting…';
  return (
    <span className="row" style={{ gap: 6 }} data-testid="backend-status">
      <span className="sr-only">Backend:</span>
      <Badge tone={tone} title="Connection to the local backend">
        {text}
      </Badge>
      {mode === 'mock' ? <Badge tone="mock">MOCK</Badge> : null}
    </span>
  );
}

/** The product mark: a CubeSat seen corner-on, its rails drawn as one continuous line. */
export function Mark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" aria-hidden>
      <path d="M12 2.5 20.5 7v10L12 21.5 3.5 17V7L12 2.5Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M3.5 7 12 11.5 20.5 7M12 11.5v10" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M6.2 9.6v5.6M8.9 11v5.6" stroke="#f5b700" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

/** The header band: the wordmark, the two steps of the work, and the detail level. */
export function AppHeader(props: { step: 'design' | 'pack' | 'bench'; onStep: (s: 'design' | 'pack' | 'bench') => void }) {
  const expert = useApp((s) => s.view.expert);
  const setExpert = useApp((s) => s.setExpert);
  // Pack and Benchmarks stay quieter until a design has been sent to packing (they still open: packing your own
  // STL files needs no mission). Read again whenever the step changes, so a send shows at once.
  const [sent, setSent] = useState<boolean | null>(null);
  useEffect(() => {
    if (!hasSession()) return;
    let alive = true;
    session()
      .api.builderDesigns()
      .then((r) => alive && setSent(r.designs.some((d) => (d.sent ?? 0) > 0)))
      .catch(() => alive && setSent(true));
    return () => {
      alive = false;
    };
  }, [props.step]);
  const quiet = sent === false && props.step === 'design';
  const later = quiet ? 'Comes after Send to packing. You can open it now to pack your own STL files.' : undefined;
  return (
    <header className="app-header" role="banner">
      <span className="wordmark" title="TEXT-TO-SPACESHIP">
        <Mark />
        <span className="wm-text">Text-to-Spaceship</span>
      </span>
      <nav className="steps" aria-label="Steps">
        <button type="button" aria-current={props.step === 'design' ? 'page' : undefined} onClick={() => props.onStep('design')} data-testid="tab-trigger-builder">
          <span className="n">1</span>
          <span className="long">Design the mission</span>
          <span className="short" aria-hidden>
            Design
          </span>
        </button>
        <button type="button" className={quiet ? 'later' : undefined} title={later} aria-current={props.step === 'pack' ? 'page' : undefined} onClick={() => props.onStep('pack')} data-testid="step-pack">
          <span className="n">2</span>
          <span className="long">Pack and verify</span>
          <span className="short" aria-hidden>
            Pack
          </span>
        </button>
      </nav>
      {/* Benchmarks is an Expert tool: the algorithm research behind the packing (also open to Claude and the CLI) */}
      {expert || props.step === 'bench' ? (
        <>
          <span className="steps-divider" aria-hidden />
          <nav className="steps" aria-label="Tools">
            <button type="button" className={quiet ? 'later' : undefined} title={quiet ? 'Compares the packing algorithms. Most useful once a design is sent to packing.' : 'Benchmarks'} aria-label="Benchmarks" aria-current={props.step === 'bench' ? 'page' : undefined} onClick={() => props.onStep('bench')} data-testid="step-bench">
              <svg className="n-icon" width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                <path d="M2 13.5h12" />
                <path d="M3 10.5 6.5 6l3 2.5L13.5 3" />
              </svg>
              <span className="bench-label">Benchmarks</span>
            </button>
          </nav>
        </>
      ) : null}
      <span className="spacer" />
      <div className="seg" role="group" aria-label="Detail level">
        <button type="button" className="btn small" aria-pressed={!expert} onClick={() => setExpert(false)}>
          Beginner
        </button>
        <button type="button" className="btn small" aria-pressed={expert} onClick={() => setExpert(true)} data-testid="expert-toggle">
          Expert
        </button>
      </div>
    </header>
  );
}

/** The packing project and the optimiser's run controls, at the top of the Pack rail. */
export function PackControls() {
  const project = useApp((s) => s.dataset.project);
  const settings = useApp((s) => s.goals.settings);
  const runStatus = useApp((s) => s.solver.runStatus);
  const stage = settings?.stage ?? 1;
  const searching = runStatus === 'SEARCHING' || runStatus === 'REVALIDATING';
  return (
    <div className="pack-controls">
      <div className="pack-project">
        <span className="sr-only">Project</span>
        <strong data-testid="project-name">{project?.name ?? 'Loading project…'}</strong>
        <Badge tone="neutral">{settings?.form_factor ?? '3U'}</Badge>
        <BackendStatus />
      </div>
      <div className="pack-stage">
        <span className="sr-only" id="stage-label">
          Stage
        </span>
        <div className="seg stage-seg" role="group" aria-labelledby="stage-label" data-testid="stage-select">
          {([1, 2] as const).map((n) => (
            <button
              key={n}
              type="button"
              className="btn small"
              aria-pressed={stage === n}
              disabled={!settings}
              onClick={() => hasSession() && stage !== n && session().setStage(n)}
              data-testid={`stage-${n}`}
            >
              Stage {n}
            </button>
          ))}
        </div>
        <span className="small muted">{stage === 1 ? 'IDEALIZED, geometry only' : 'ENGINEERING-CONSTRAINED, an ASSUMED frame'}</span>
      </div>
      <div className="pack-run">
        <button
          type="button"
          className="btn primary"
          data-testid="optimise"
          disabled={searching || !hasSession()}
          onClick={() => session().run(runStatus === 'PAUSED' ? 'resume' : 'start')}
        >
          {runStatus === 'PAUSED' ? 'Resume' : searching ? 'Searching…' : 'Optimise'}
        </button>
        <button type="button" className="btn" data-testid="pause" disabled={!searching} onClick={() => session().run('pause')}>
          Pause
        </button>
      </div>
    </div>
  );
}

export function StatusBar() {
  const runStatus = useApp((s) => s.solver.runStatus);
  const detail = useApp((s) => s.solver.statusDetail);
  const progress = useApp((s) => s.solver.progress);
  const newest = useApp((s) => s.conn.newest);
  const lastAt = useApp((s) => s.conn.lastMessageAt);
  const applied = useApp((s) => s.conn.appliedClientSeq);
  const sent = useApp((s) => s.conn.lastClientSeqSent);
  const error = useApp((s) => s.solver.lastError);
  const fid = useApp((s) => s.solver.fidelityRuns);
  const running = Object.entries(fid).filter(([, r]) => r.status !== 'DONE').length;
  const rt = runTime(progress, runStatus);
  const [, force] = useState(0);
  useEffect(() => {
    const t = setInterval(() => force((x) => x + 1), 5000);
    return () => clearInterval(t);
  }, []);
  return (
    <footer className="statusbar" role="contentinfo" data-testid="status-bar">
      <span>
        The optimiser is <strong>{runStatus}</strong>
        {detail ? `, ${detail}` : ''}
      </span>
      {rt ? (
        <span title={rt.title} data-testid="run-time">
          {rt.text}
        </span>
      ) : null}
      {progress ? <span>evaluations {fmt(progress.evaluations, 'int')}</span> : null}
      {running ? <span data-testid="fidelity-running-status">detail study running for {running} part(s)</span> : null}
      <span>{applied >= sent ? 'in sync' : `updating… (edit ${sent}, applied ${applied})`}</span>
      <span title="newest revisions received">
        epoch {newest.epoch} · parts r{newest.parts_rev} · constraints r{newest.constraint_rev} · mass r{newest.mass_rev} · weights r{newest.weights_rev}
      </span>
      {lastAt ? <span>last message {new Date(lastAt).toLocaleTimeString()}</span> : null}
      {error ? <span style={{ color: 'var(--err)' }}>error: {error}</span> : null}
    </footer>
  );
}

/** Screen-reader announcements for selection and state changes. */
export function LiveRegion() {
  const text = useApp((s) => s.view.announce);
  return (
    <div className="sr-only" role="status" aria-live="polite" data-testid="live-region">
      {text}
    </div>
  );
}

/** Drop STL files anywhere on the window → POST /api/parts. */
export function DropZone() {
  const [over, setOver] = useState(false);
  useEffect(() => {
    let depth = 0;
    const hasFiles = (e: DragEvent) => !!e.dataTransfer && Array.from(e.dataTransfer.types).includes('Files');
    const enter = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      depth++;
      setOver(true);
      e.preventDefault();
    };
    const overH = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    };
    const leave = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      depth = Math.max(0, depth - 1);
      if (depth === 0) setOver(false);
    };
    const drop = (e: DragEvent) => {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth = 0;
      setOver(false);
      const files = Array.from(e.dataTransfer?.files ?? []);
      if (files.length && hasSession()) void session().addFiles(files);
    };
    window.addEventListener('dragenter', enter);
    window.addEventListener('dragover', overH);
    window.addEventListener('dragleave', leave);
    window.addEventListener('drop', drop);
    return () => {
      window.removeEventListener('dragenter', enter);
      window.removeEventListener('dragover', overH);
      window.removeEventListener('dragleave', leave);
      window.removeEventListener('drop', drop);
    };
  }, []);
  if (!over) return null;
  return <div className="drop-overlay">Drop STL files to add them as parts</div>;
}
