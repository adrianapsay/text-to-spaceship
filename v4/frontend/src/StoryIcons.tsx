// Line icons for the story (20px, 1.5px stroke, ink), and the four status shapes (DESIGN.md paper system: Certified a
// filled circle with a tick, Fails a filled triangle with a cross, Not proven a hollow diamond with a question mark,
// Not checked yet a dashed hollow circle). Status is always shape, word and colour together; the word is the
// caller's.
import type { Icon, Who, WhoKind } from './story';

const P = { width: 20, height: 20, viewBox: '0 0 20 20', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };

const PATHS: Record<Icon, React.ReactNode> = {
  brief: <><path d="M5 2.5h7l3 3v12H5z" /><path d="M12 2.5v3h3M7.5 9h5M7.5 12h5M7.5 15h3" /></>,
  size: <><path d="M10 2.5l6.5 3.7v7.6L10 17.5l-6.5-3.7V6.2z" /><path d="M3.5 6.2L10 10l6.5-3.8M10 10v7.5" /></>,
  mass: <><path d="M6.5 7.5h7l2 9h-11z" /><circle cx="10" cy="5" r="2" /></>,
  com: <><circle cx="10" cy="10" r="6.5" /><path d="M10 3.5v13M3.5 10h13" /><path d="M10 3.5a6.5 6.5 0 0 1 6.5 6.5H10zM10 16.5A6.5 6.5 0 0 1 3.5 10H10z" fill="currentColor" stroke="none" /></>,
  subsystems: <><rect x="3" y="3" width="6" height="6" rx="1" /><rect x="11" y="3" width="6" height="6" rx="1" /><rect x="3" y="11" width="6" height="6" rx="1" /><rect x="11" y="11" width="6" height="6" rx="1" /></>,
  room: <><path d="M3 6l7-3.5L17 6v8l-7 3.5L3 14z" strokeDasharray="2 2" /><path d="M6.5 8.5l3.5 1.8 3.5-1.8" /></>,
  rail: <><rect x="4" y="2.5" width="4" height="15" /><path d="M4 7l4-4M4 11l4-4M4 15l4-4M5 17.5l3-3" /><path d="M12 17.5h4" /></>,
  box: <><rect x="4.5" y="3" width="11" height="14" rx="1" /><circle cx="10" cy="10" r="2.2" /></>,
  gap: <><path d="M4 3v14M16 3v14" /><path d="M6.5 10h7" /><path d="M7.5 8.5l-1 1.5 1 1.5M12.5 8.5l1 1.5-1 1.5" /></>,
  part: <><path d="M3.5 7l6.5-3.5L16.5 7v6L10 16.5 3.5 13z" /><path d="M3.5 7L10 10.5 16.5 7M10 10.5v6" /></>,
  next: <><path d="M4 10h11" /><path d="M11 6l4 4-4 4" /></>,
  order: <><path d="M8 5h9M8 10h9M8 15h9" /><path d="M3.5 4.5l1-.8V7M3.3 9.4c.4-.6 1.8-.6 1.8.4 0 .8-1.8 1.3-1.8 2.2h1.9M3.3 14.2h1.8l-1 1.2c.8 0 1.2.4 1.2.9s-.6.9-1.2.9-.9-.2-1-.5" strokeWidth="1.1" /></>,
  search: <><circle cx="8.5" cy="8.5" r="5" /><path d="M12.2 12.2L17 17" /></>,
  score: <><path d="M3 16.5h14" /><path d="M4 5h3v4h3v3h3v2.5h3" /></>,
  move: <><path d="M3 10h14M10 3v14" /><path d="M6 7.5L3 10l3 2.5M14 7.5l3 2.5-3 2.5M7.5 6L10 3l2.5 3M7.5 14l2.5 3 2.5-3" /></>,
  variants: <><rect x="2.5" y="2.5" width="6" height="6" /><rect x="11.5" y="2.5" width="6" height="6" /><rect x="2.5" y="11.5" width="6" height="6" /><rect x="11.5" y="11.5" width="6" height="6" /></>,
  check: <><circle cx="10" cy="10" r="7" /><path d="M6.7 10.2l2.2 2.2 4.4-4.6" /></>,
  unchecked: <><circle cx="10" cy="10" r="7" strokeDasharray="2.2 2.2" /></>,
  bom: <><path d="M4 3.5h12v13H4z" /><path d="M7 7h6M7 10h6M7 13h4" /></>,
  source: <><path d="M4 4.5h5l1 1.5h6v9.5H4z" /></>,
  eval: <><path d="M3 15l4-5 3 3 6-7" /><path d="M13 6h3v3" /></>,
  warn: <><path d="M10 3l7.5 13.5h-15z" /><path d="M10 8.5v3.5" /><circle cx="10" cy="14.2" r=".6" fill="currentColor" /></>,
};

export const StoryIcon = ({ name, size = 20 }: { name: Icon; size?: number }) => <svg {...P} width={size} height={size}>{PATHS[name]}</svg>;

/** na: a check that measured nothing for this layout (applies: false); never a pass and never counted. */
export type StatusKind = 'ok' | 'fail' | 'unproven' | 'unchecked' | 'na';
/** The shape only; put the word beside it. */
export function StatusShape({ kind, size = 14 }: { kind: StatusKind; size?: number }) {
  const p = { width: size, height: size, viewBox: '0 0 16 16', 'aria-hidden': true as const, className: `shape shape-${kind}` };
  if (kind === 'ok') return <svg {...p}><circle cx="8" cy="8" r="7" fill="currentColor" /><path d="M4.8 8.3l2.1 2.1 4.3-4.5" fill="none" stroke="#fffaf1" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" /></svg>;
  if (kind === 'fail') return <svg {...p}><path d="M8 1.2l7.2 13.3H.8z" fill="currentColor" /><path d="M6.1 7.3l3.8 3.8M9.9 7.3l-3.8 3.8" stroke="#fffaf1" strokeWidth="1.5" strokeLinecap="round" /></svg>;
  if (kind === 'na') return <svg {...p}><circle cx="8" cy="8" r="6.3" fill="none" stroke="currentColor" strokeWidth="1.5" /><path d="M5 8h6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg>;
  if (kind === 'unproven') return <svg {...p}><path d="M8 1.2l6.8 6.8L8 14.8 1.2 8z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" /><path d="M6.4 6.5c0-1 .7-1.6 1.6-1.6s1.6.6 1.6 1.4c0 1.1-1.6 1.2-1.6 2.3" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" /><circle cx="8" cy="10.9" r=".8" fill="currentColor" /></svg>;
  return <svg {...p}><circle cx="8" cy="8" r="6.3" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.3 2.1" /></svg>;
}

export const STATUS_WORD: Record<StatusKind, string> = { ok: 'Pass', fail: 'Fails', unproven: 'Fails in this layout', unchecked: 'Not checked yet', na: 'Does not apply' };

/** The run or variant verdict as shape and word: Certified, Not certified, No certified layout, Not checked yet. */
export function verdictKind(verdict: string): StatusKind {
  return verdict === 'certified' ? 'ok' : verdict === 'not_checked_yet' ? 'unchecked' : 'fail';
}

export const Chevron = () => <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4.5 2.5L8 6l-3.5 3.5" /></svg>;
export const Tick = () => <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M2.5 6.3l2.3 2.3L9.5 3.8" /></svg>;

const T = { width: 16, height: 16, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
export const ToolIcon = {
  reset: () => <svg {...T}><path d="M3 8a5 5 0 1 0 1.5-3.6" /><path d="M3 2.5v2.5h2.5" /></svg>,
  turnL: () => <svg {...T}><path d="M13 9.5c0 1.7-2.2 3-5 3s-5-1.3-5-3" /><path d="M3 9.5c0-1.4 1.5-2.6 3.6-2.9" /><path d="M5.2 4.8l1.6 1.8-1.8 1.6" /><path d="M8 3.5v5" strokeDasharray="1.5 1.5" /></svg>,
  turnR: () => <svg {...T}><path d="M3 9.5c0 1.7 2.2 3 5 3s5-1.3 5-3" /><path d="M13 9.5c0-1.4-1.5-2.6-3.6-2.9" /><path d="M10.8 4.8L9.2 6.6l1.8 1.6" /><path d="M8 3.5v5" strokeDasharray="1.5 1.5" /></svg>,
  minus: () => <svg {...T}><path d="M3.5 8h9" /></svg>,
  plus: () => <svg {...T}><path d="M3.5 8h9M8 3.5v9" /></svg>,
  prev: () => <svg {...T}><path d="M10 3.5L5.5 8 10 12.5" /></svg>,
  next: () => <svg {...T}><path d="M6 3.5L10.5 8 6 12.5" /></svg>,
  play: () => <svg {...T}><path d="M5 3.2l7.5 4.8L5 12.8z" fill="currentColor" /></svg>,
  pause: () => <svg {...T}><path d="M5.5 3.5v9M10.5 3.5v9" strokeWidth="2" /></svg>,
};

// ---------------------------------------------------------------------------------------------- who decided
/** One quiet mark style for who decided a thing (docs/agent/04-story-brief.md, Transparency 3): a deterministic rule
 * (filled diamond), a language model (hollow four-point star, a proposal, never a verdict), you (filled circle), the
 * parts catalog (a sheet), or a simplified stand-in (dashed square). The glyph always comes with its word; the
 * sentence that names the rule or source shows on hover or keyboard focus. */
export const WHO_WORD: Record<WhoKind, string> = { rule: 'Rule', model: 'Model', you: 'You', catalog: 'Catalog', simplified: 'Simplified' };
export function WhoGlyph({ kind }: { kind: WhoKind }) {
  const p = { width: 10, height: 10, viewBox: '0 0 10 10', 'aria-hidden': true as const, className: 'who-g' };
  if (kind === 'rule') return <svg {...p}><path d="M5 .8L9.2 5 5 9.2.8 5z" fill="currentColor" /></svg>;
  if (kind === 'model') return <svg {...p}><path d="M5 .6C5.4 3.6 6.4 4.6 9.4 5 6.4 5.4 5.4 6.4 5 9.4 4.6 6.4 3.6 5.4.6 5 3.6 4.6 4.6 3.6 5 .6z" fill="none" stroke="currentColor" strokeWidth="1.1" strokeLinejoin="round" /></svg>;
  if (kind === 'you') return <svg {...p}><circle cx="5" cy="5" r="3.6" fill="currentColor" /></svg>;
  if (kind === 'catalog') return <svg {...p}><path d="M1.6 1.2h6.8v7.6H1.6z" fill="none" stroke="currentColor" strokeWidth="1.1" /><path d="M3.2 3.6h3.6M3.2 5.6h3.6" stroke="currentColor" strokeWidth="1" /></svg>;
  return <svg {...p}><path d="M1.2 1.2h7.6v7.6H1.2z" fill="none" stroke="currentColor" strokeWidth="1.1" strokeDasharray="1.7 1.3" /></svg>;
}
export function WhoMark({ who }: { who: Who }) {
  return (
    <span className="who" tabIndex={0} aria-label={`${WHO_WORD[who.kind]}. ${who.text}`}>
      <WhoGlyph kind={who.kind} /><span className="who-w" aria-hidden="true">{WHO_WORD[who.kind]}</span>
      <span className="who-tip" aria-hidden="true">{who.text}</span>
    </span>
  );
}
