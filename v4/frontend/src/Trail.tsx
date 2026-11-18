// "How we got here": the chain from the brief to the result as a side sheet, one click from the live view and the
// story. One line per link on one rule (the gripper log's stages on a time axis), the who-decided mark beside it, and
// the evidence under the link only when it is opened, one link at a time. Nothing in it moves.
import { useEffect, useMemo, useRef, useState } from 'react';
import type { RunView } from './data';
import { loadPackers } from './data';
import type { ListPackersOut } from './types';
import { trail, type TrailLink } from './trailLinks';
import { StatusShape, WhoMark } from './StoryIcons';
import './packers.css';

export function explorerHref(runId: string, vid?: string | null, mock = false): string {
  return `?run=${encodeURIComponent(runId)}&packers${vid ? `&packer=${encodeURIComponent(vid)}` : ''}${mock ? '&mock=40&mock_hold' : ''}`;
}

/** The button that opens the chain, for a header or a panel. */
export function TrailButton({ onOpen, className = '' }: { onOpen: () => void; className?: string }) {
  return <button type="button" className={`trail-open ${className}`} onClick={onOpen} aria-haspopup="dialog">How we got here <span aria-hidden="true">→</span></button>;
}

export function Trail({ view, onClose, packers: given, storyHref, mock = false, initialOpen = null }: {
  view: RunView; onClose: () => void; packers?: ListPackersOut | null; storyHref?: string | null; mock?: boolean;
  /** For tests and screenshots: the link opened at first. */
  initialOpen?: string | null;
}) {
  const [packers, setPackers] = useState<ListPackersOut | null>(given ?? null);
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    if (given !== undefined || view.sample) return;
    let on = true;
    loadPackers(view.runId).then((p) => { if (on) setPackers(p); }).catch((e) => { if (on) setNote(e instanceof Error ? e.message : String(e)); });
    return () => { on = false; };
  }, [view, given]);
  const links = useMemo(() => trail({ view, packers, explorerHref: view.sample ? null : explorerHref(view.runId, null, mock), storyHref: storyHref ?? null }), [view, packers, mock, storyHref]);
  const [open, setOpen] = useState<string | null>(initialOpen);
  const sheet = useRef<HTMLDivElement>(null);
  const closer = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const back = document.activeElement as HTMLElement | null;
    closer.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { e.preventDefault(); onClose(); }
      if (e.key === 'Tab' && sheet.current) {           // keep focus inside the sheet while it is open
        const f = [...sheet.current.querySelectorAll<HTMLElement>('button, a[href], [tabindex="0"], summary')].filter((x) => !x.hasAttribute('disabled'));
        if (!f.length) return;
        const first = f[0]; const last = f[f.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); } else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    window.addEventListener('keydown', onKey, true);
    return () => { window.removeEventListener('keydown', onKey, true); back?.focus?.(); };
  }, [onClose]);

  return (
    <div className="trail-scrim" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="trail-sheet" role="dialog" aria-modal="true" aria-labelledby="trail-h" ref={sheet}>
        <div className="trail-head">
          <div>
            <p className="p-label"><span className="sq" aria-hidden="true" />How we got here</p>
            <h2 id="trail-h" className="trail-title">From the brief to the result, in {links.length} links.</h2>
          </div>
          <button type="button" className="tb trail-x" onClick={onClose} ref={closer} aria-label="Close" title="Close (Esc)">
            <svg width="14" height="14" viewBox="0 0 14 14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M3 3l8 8M11 3l-8 8" /></svg>
          </button>
        </div>
        {note && <p className="p-note trail-note">The packers’ evidence could not be loaded ({note}). The rest of the chain is from the run itself.</p>}
        <ol className="trail-chain">
          {links.map((l, i) => <Link key={l.key} l={l} n={i + 1} last={i === links.length - 1} open={open === l.key} onToggle={() => setOpen((o) => (o === l.key ? null : l.key))} />)}
        </ol>
      </div>
    </div>
  );
}

function Link({ l, n, last, open, onToggle }: { l: TrailLink; n: number; last: boolean; open: boolean; onToggle: () => void }) {
  const id = `trail-${l.key}`;
  return (
    <li className={`trail-link${open ? ' is-open' : ''}${last ? ' is-last' : ''}`}>
      <span className="trail-node" aria-hidden="true">{n}</span>
      <div className="trail-body">
        <div className="trail-row">
          <button type="button" className="trail-btn" aria-expanded={open} aria-controls={id} onClick={onToggle}>
            <span className="trail-k">{l.label}</span>
            <span className="trail-line">{l.line}</span>
          </button>
          <WhoMark who={l.who} />
        </div>
        {open && (
          <div className="trail-detail" id={id}>
            <p className="trail-sentence">{l.sentence}</p>
            {l.inferred && (
              <div className="trail-inferred">
                <p className="trail-tag">Inferred from the evidence, not a recorded decision</p>
                <p>{l.inferred}</p>
                {l.inferredNumbers && (
                  <details className="trail-numbers">
                    <summary>The numbers behind this</summary>
                    <p>{l.inferredNumbers}</p>
                  </details>
                )}
              </div>
            )}
            {l.rows.length > 0 && (
              <dl className="trail-rows">
                {l.rows.map((r, i) => (
                  <div key={i} className="trail-r">
                    <dt>{r.label}</dt>
                    <dd>{r.status && r.status !== 'na' ? <StatusShape kind={r.status} size={11} /> : null}{r.value}</dd>
                  </div>
                ))}
              </dl>
            )}
            {l.sources.length > 0 && (
              <p className="trail-src">{l.sources.map((s, i) => <span key={i}>{s.what}, from {s.from}{i < l.sources.length - 1 ? '. ' : '.'}</span>)}</p>
            )}
            {l.cli && <p className="trail-cli"><code>{l.cli}</code></p>}
            {l.more && <a className="trail-more" href={l.more.href}>{l.more.text} <span aria-hidden="true">→</span></a>}
          </div>
        )}
      </div>
    </li>
  );
}
