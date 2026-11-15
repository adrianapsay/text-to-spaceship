// V3 CubeSat Builder tab: from a mission idea to an engineering-informed CubeSat design. Sections: Mission Setup
// (adaptive questions), Recommended Architecture (parts and checks), Component Catalog, 3D Preview, Engineering
// Analysis, Trade Study and Design Summary. Every change to the design is analysed again; until the new analysis is
// in, the old one is dimmed and labelled with the design version it describes.
import { useCallback, useEffect, useRef, useState } from 'react';
import { session } from '../api/session';
import { reloadIntoPack, useApp } from '../store/store';
import { useAsync } from '../hooks';
import type { BuilderResponse, DesignSummary, Finding, QuestionView } from '../builder/types';
import type { Analysis, CadList, CatalogList, ProjectInfo, SlotInfo } from '../builder/analysisTypes';
import { Findings, QuestionCard, RequirementsPanel } from '../builder/MissionSetup';
import { AnalysisSection } from '../builder/AnalysisView';
import { ArchitectureSection } from '../builder/ArchitectureView';
import { CatalogSection } from '../builder/CatalogView';
import { Spacecraft3D } from '../builder/PreviewView';
import { SendSection } from '../builder/SendView';
import { SummarySection } from '../builder/SummaryView';
import { DesignStrip } from '../builder/DesignStrip';
import { ProcessSteps } from '../builder/Process';
import { TradeSection, type PrefsPatch } from '../builder/TradeView';
import { Button, EmptyState, Notice } from '../components/ui';

const LAST = 't2s.builder.design';

const LEAD_IN = /^i\s+(want|would like|need|plan)\s+to\s+(build|make|design|launch|fly)\s+(a|an|my|our)?\s*(cubesat|satellite|spacecraft)\s*(that|to|which|for)?\s*/i;

/** A design's title: what the satellite does, without the "I want to build a satellite that" lead-in. */
function missionTitle(name: string): string {
  const core = name.replace(LEAD_IN, '');
  return core ? core[0].toUpperCase() + core.slice(1) : name;
}

/** Words a cut name must not end on ("…storms or…"). */
const DANGLING = /(\s+(a|an|and|as|at|by|for|from|in|into|of|on|or|over|that|the|to|which|with))+$/i;

/** A design's name for the picker: whole words up to about 34 characters, then an ellipsis. */
function shortName(name: string): string {
  const core = name.replace(LEAD_IN, '');
  const n = core ? core[0].toUpperCase() + core.slice(1) : name;
  if (n.length <= 36 && !n.endsWith('…')) return n;
  const cut = n.length <= 36 ? n.slice(0, -1) : n.slice(0, 34);
  const words = n.length <= 36 ? cut : cut.slice(0, Math.max(cut.lastIndexOf(' '), 20));
  return `${words.replace(DANGLING, '').replace(/[\s,.;:]+$/, '')}…`;
}

function remember(id: string | null) {
  try {
    if (id) localStorage.setItem(LAST, id);
    else localStorage.removeItem(LAST);
  } catch {
    /* private window: not remembered */
  }
}
function recalled(): string | null {
  try {
    return localStorage.getItem(LAST);
  } catch {
    return null;
  }
}

export const BUILDER_SECTIONS = [
  { id: 'setup', label: 'Mission' },
  { id: 'architecture', label: 'Design' },
  { id: 'analysis', label: 'Analysis' },
  { id: 'trade', label: 'Trade-offs' },
  { id: 'catalog', label: 'Parts catalog' },
  { id: 'summary', label: 'Summary' },
  { id: 'send', label: 'Send to packing' },
] as const;
type SectionId = (typeof BUILDER_SECTIONS)[number]['id'];
const NEEDS_ANALYSIS: SectionId[] = ['architecture', 'analysis', 'trade', 'summary', 'send'];

/** A command to type, with a button that copies it. */
function Cmd({ text, block }: { text: string; block?: boolean }) {
  const [copied, setCopied] = useState(false);
  const copy = () => {
    void navigator.clipboard?.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  };
  return (
    <span className={block ? 'cmd block' : 'cmd'}>
      <code>
        {text.split(' ').map((w, i) => (
          <span key={i}>
            {i ? ' ' : ''}
            <span className="cmd-word">{w}</span>
          </span>
        ))}
      </code>
      <button type="button" className="cmd-copy" onClick={copy} aria-label={`Copy ${text}`}>
        {copied ? 'Copied' : 'Copy'}
      </button>
    </span>
  );
}

function NewDesign(props: { onCreated: (r: BuilderResponse) => void; busy: boolean; setBusy: (b: boolean) => void; back?: { label: string; onClick: () => void } }) {
  const [text, setText] = useState('');
  const field = useRef<HTMLTextAreaElement>(null);
  const [err, setErr] = useState<string | null>(null);
  const [elsewhere, setElsewhere] = useState(false);
  const start = async (statement: string) => {
    props.setBusy(true);
    setErr(null);
    try {
      props.onCreated(await session().api.builderCreate({ statement: statement.trim() || undefined }));
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      props.setBusy(false);
    }
  };
  const go = () => {
    if (props.busy) return;
    if (!text.trim()) field.current?.focus();
    else void start(text);
  };
  return (
    <section className="reveal" aria-labelledby="composer-h">
      <div className="reveal-head">
        <h1 id="composer-h">
          Describe a mission.
          <span>Get a satellite you can check.</span>
        </h1>
        <p className="reveal-lede">The Builder reads one sentence, asks only what it still needs, and designs a CubeSat from real, published parts.</p>
        <div className="ask">
          <textarea
            ref={field}
            aria-label="Mission description"
            rows={1}
            placeholder="For example, I want to build a satellite that photographs California from orbit."
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                go();
              }
            }}
            data-testid="statement-input"
          />
          <Button variant="primary" disabled={props.busy} onClick={go} data-testid="start-mission">
            Start designing
          </Button>
        </div>
        <div className="reveal-links">
          <button type="button" className="reveal-skip" disabled={props.busy} onClick={() => void start('')}>
            Start without a description
          </button>
          <button type="button" className="reveal-skip" aria-expanded={elsewhere} aria-controls="elsewhere" onClick={() => setElsewhere((o) => !o)} data-testid="elsewhere-toggle">
            Describe it to Claude or in a terminal
          </button>
          {props.back ? (
            <button type="button" className="reveal-skip" onClick={props.back.onClick} data-testid="back-to-design">
              Back to “{props.back.label}”
            </button>
          ) : null}
        </div>
        {elsewhere ? (
          <div className="elsewhere" id="elsewhere" data-testid="elsewhere">
            <p>
              Claude reads the whole sentence, asks what it still needs and picks the parts with you. Open a terminal in this folder, run <Cmd text="claude" />, allow the
              text-to-spaceship tools once, then describe the mission. Come back to this page and the design is open.
            </p>
            <p>
              Or create it from the terminal (<code>t2s.cmd</code> on Windows).
              <Cmd block text={'./t2s design new "A 3U CubeSat that images California wildfires" --defaults'} />
            </p>
            <p className="elsewhere-note">Both use this running app. Claude works on your own Claude plan; the app itself never calls a language model.</p>
          </div>
        ) : null}
        {err ? <Notice tone="err">{err}</Notice> : null}
      </div>
      <div className="reveal-stage" aria-hidden>
        <RevealSatellite />
      </div>
      <dl className="specs-strip reveal-specs" aria-label="What the Builder works with">
        <div>
          <dt>70</dt>
          <dd>real commercial parts</dd>
        </div>
        <div>
          <dt>14</dt>
          <dd>makers’ own CAD files</dd>
        </div>
        <div>
          <dt>1U to 12U</dt>
          <dd>sizes weighed for every mission</dd>
        </div>
        <div>
          <dt>Every value</dt>
          <dd>with its source</dd>
        </div>
        <div>
          <dt>Offline</dt>
          <dd>runs on your own computer</dd>
        </div>
      </dl>
      <ProcessSteps view={null} a={null} compact />
    </section>
  );
}

/** The landing's satellite: a 6U CubeSat with its panels deployed, drawn in isometric and lit from above. */
function RevealSatellite() {
  return (
    <svg viewBox="40 30 470 320" width="470" height="320" className="reveal-sat">
      <defs>
        <linearGradient id="rv-top" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#6b6f79" />
          <stop offset="1" stopColor="#3d4048" />
        </linearGradient>
        <linearGradient id="rv-right" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#3b3e46" />
          <stop offset="1" stopColor="#1c1d22" />
        </linearGradient>
        <linearGradient id="rv-left" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2a2c32" />
          <stop offset="1" stopColor="#131417" />
        </linearGradient>
        <radialGradient id="rv-sheen" cx="0.55" cy="0.3" r="0.7">
          <stop offset="0" stopColor="rgba(205,215,255,0.35)" />
          <stop offset="1" stopColor="rgba(205,215,255,0)" />
        </radialGradient>
        <linearGradient id="rv-cell" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22336b" />
          <stop offset="1" stopColor="#0d1530" />
        </linearGradient>
      </defs>
      <g className="rv-wing">
        <polygon points="339.8,87.4 475.3,165.6 475.3,306.4 339.8,228.2" fill="url(#rv-cell)" stroke="#3b4f9a" strokeWidth="1" />
        {[362.4, 385.0, 407.6, 430.1, 452.7].map((x, i) => (
          <line key={x} x1={x} y1={100.5 + 13 * i} x2={x} y2={241.2 + 13 * i} stroke="#3b4f9a" strokeWidth="0.8" />
        ))}
      </g>
      <g className="rv-wing">
        <polygon points="210,116.4 74.5,194.6 74.5,335.4 210,257.2" fill="url(#rv-cell)" stroke="#3b4f9a" strokeWidth="1" />
        {[187.4, 164.8, 142.2, 119.7, 97.1].map((x, i) => (
          <line key={x} x1={x} y1={129.5 + 13 * i} x2={x} y2={270.2 + 13 * i} stroke="#3b4f9a" strokeWidth="0.8" />
        ))}
      </g>
      <polygon points="339.8,246.6 249.8,298.6 249.8,130.2 339.8,78.2" fill="url(#rv-right)" />
      <polygon points="210,275.6 249.8,298.6 249.8,130.2 210,107.2" fill="url(#rv-left)" />
      <polygon points="300,55.2 339.8,78.2 249.8,130.2 210,107.2" fill="url(#rv-top)" />
      <polyline points="210,107.2 249.8,130.2 339.8,78.2" fill="none" stroke="rgba(255,255,255,0.35)" strokeWidth="1" />
      <line x1="249.8" y1="130.2" x2="249.8" y2="298.6" stroke="rgba(255,255,255,0.18)" strokeWidth="1" />
      {/* the softbox's rim light on the upper edges */}
      <polyline points="210,107.2 300,55.2 339.8,78.2" fill="none" stroke="rgba(190,204,255,0.9)" strokeWidth="1.4" strokeLinejoin="round" />
      <line x1="339.8" y1="78.2" x2="339.8" y2="246.6" stroke="rgba(169,184,255,0.55)" strokeWidth="1.2" />
      <line x1="339.8" y1="87.4" x2="475.3" y2="165.6" stroke="rgba(169,184,255,0.6)" strokeWidth="1.1" />
      <line x1="210" y1="116.4" x2="74.5" y2="194.6" stroke="rgba(169,184,255,0.45)" strokeWidth="1.1" />
      <polygon points="300,55.2 339.8,78.2 249.8,130.2 210,107.2" fill="url(#rv-sheen)" />
      <ellipse cx="229.9" cy="245.7" rx="11" ry="13" fill="#0a0a0c" stroke="#e0458a" strokeWidth="2" />
      <ellipse cx="229.9" cy="245.7" rx="4.5" ry="5.5" fill="#2b2f3a" />
    </svg>
  );
}

/** Questions the analysis answered with their defaults, with a way back to them. */
function OpenQuestions({ a, onAnswer }: { a: Analysis; onAnswer: () => void }) {
  const basic = a.open_questions.filter((q) => !q.advanced);
  if (!basic.length) return null;
  return (
    <Notice tone="info">
      {basic.length} question{basic.length > 1 ? 's are' : ' is'} still open; the analysis uses {basic.length > 1 ? 'their defaults' : 'its default'} (ASSUMED):{' '}
      {basic
        .slice(0, 4)
        .map((q) => `${q.prompt} → ${q.default}`)
        .join('; ')}
      {basic.length > 4 ? '; …' : ''}.{' '}
      <Button size="small" onClick={onAnswer}>
        Answer them
      </Button>
    </Notice>
  );
}

export function BuilderTab() {
  const expert = useApp((s) => s.view.expert);
  const designs = useAsync(() => session().api.builderDesigns(), []);
  const meta = useAsync(() => session().api.builderMeta(), []);
  const [current, setCurrent] = useState<BuilderResponse | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<QuestionView | null>(null);
  const [section, setSection] = useState<SectionId>('setup');
  const [analysis, setAnalysis] = useState<Analysis | null>(null);
  const [analysing, setAnalysing] = useState(false);
  const [aErr, setAErr] = useState<string | null>(null);
  const [catalog, setCatalog] = useState<CatalogList | null>(null);
  const [cad, setCad] = useState<CadList | null>(null);
  const [geometryRev, setGeometryRev] = useState(0);
  const [projects, setProjects] = useState<{ projects: ProjectInfo[]; current: string } | null>(null);
  const [sentNote, setSentNote] = useState<string | null>(null);
  const request = useRef(0);
  const shownId = useRef<string | null>(null);         // the design on screen (its findings survive a list refresh)
  const list: DesignSummary[] = designs.data?.designs ?? [];
  const slots: SlotInfo[] = meta.data?.slots ?? [];

  const open = useCallback(
    async (id: string) => {
      setErr(null);
      try {
        const r = await session().api.builderGet(id, expert);
        setCurrent(r);
        if (shownId.current !== id) setFindings([]);
        shownId.current = id;
        setEditing(null);
        remember(id);
      } catch (e) {
        setErr((e as Error).message);
        remember(null);
      }
    },
    [expert],
  );
  // open the last design (or the newest) once the list is in; reload it when expert mode changes
  useEffect(() => {
    if (designs.loading || creating) return;
    const id = current?.design.id ?? recalled() ?? list[0]?.id;
    if (id && list.some((d) => d.id === id)) void open(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [designs.loading, expert]);

  // Claude (MCP) or the t2s command may have changed the designs while this window was in the background: when it
  // comes back, open a design made meanwhile (the newest), and reload the one on screen if it changed
  const latest = useRef({ list, current });
  latest.current = { list, current };
  useEffect(() => {
    const check = async () => {
      if (document.visibilityState !== 'visible') return;
      const { list: before, current: cur } = latest.current;
      let fresh: DesignSummary[];
      try {
        fresh = (await session().api.builderDesigns()).designs;
      } catch {
        return;
      }
      const known = new Set(before.map((d) => d.id));
      const added = fresh.filter((d) => !known.has(d.id));
      const mine = cur ? fresh.find((d) => d.id === cur.design.id) : undefined;
      const changed = !!cur && (!mine || mine.version !== cur.design.version);
      if (added.length) {
        const newest = [...added].sort((a, b) => b.updated.localeCompare(a.updated))[0];
        remember(newest.id);
        setCurrent(null);
        setCreating(false);
        setSection('setup');
      }
      if (added.length || changed || fresh.length !== before.length) designs.reload();
    };
    window.addEventListener('focus', check);
    document.addEventListener('visibilitychange', check);
    return () => {
      window.removeEventListener('focus', check);
      document.removeEventListener('visibilitychange', check);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // analyse every new version of the design; an answer that arrives late for an older version is dropped
  const did = current?.design.id;
  const version = current?.design.version;
  useEffect(() => {
    if (!did) {
      setAnalysis(null);
      return;
    }
    const n = ++request.current;
    setAnalysing(true);
    session()
      .api.builderAnalysis(did)
      .then((a) => {
        if (n !== request.current) return;
        setAnalysis(a);
        setAErr(null);
      })
      .catch((e: Error) => {
        if (n === request.current) setAErr(e.message);
      })
      .finally(() => {
        if (n === request.current) setAnalysing(false);
      });
  }, [did, version, geometryRev]);
  useEffect(() => {
    if (catalog || !(section === 'catalog' || section === 'architecture')) return;
    session()
      .api.builderCatalog()
      .then(setCatalog)
      .catch((e: Error) => setErr(e.message));
  }, [section, catalog]);
  useEffect(() => {
    if (section !== 'catalog') return;
    session()
      .api.builderCad()
      .then(setCad)
      .catch((e: Error) => setErr(e.message));
  }, [section, geometryRev]);
  useEffect(() => {
    if (section !== 'send') return;
    session()
      .api.projects()
      .then(setProjects)
      .catch((e: Error) => setErr(e.message));
  }, [section, version]);
  /** sending, or switching project: the server closes the page's connection (4001) and the page reloads onto it */
  const sendToOptimization = async () => {
    if (!did) return;
    setBusy(true);
    setErr(null);
    try {
      const r = await session().api.builderSend(did, true);
      setSentNote(`Sent as ${r.project}. The optimiser now runs on it, reloading…`);
      setTimeout(reloadIntoPack, 1500);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(false);
    }
  };
  const switchProject = async (name: string) => {
    setBusy(true);
    setErr(null);
    try {
      await session().api.projectSwitch(name);
      setSentNote(`The optimiser now runs on ${name}, reloading…`);
      setTimeout(reloadIntoPack, 800);
    } catch (e) {
      setErr((e as Error).message);
      setBusy(false);
    }
  };
  /** a part's imported model for the 3D preview (stable: the preview keeps one parse per model) */
  const loadStl = useCallback((cid: string, v?: string) => session().api.builderCadStl(cid, v), []);
  /** a CAD change: then the geometry list and the analysis's geometry labels are read again */
  const cadAct = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setErr(null);
    try {
      await fn();
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
      setGeometryRev((v) => v + 1);
    }
  };

  const act = async (fn: () => Promise<BuilderResponse>) => {
    setBusy(true);
    setErr(null);
    try {
      const r = await fn();
      setCurrent(r);
      setEditing(null);
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const editQuestion = async (qid: string) => {
    if (!current) return;
    const all = await session().api.builderQuestions(current.design.id, true);
    setEditing(all.questions.find((q) => q.id === qid) ?? null);
    setSection('setup');
  };

  if (designs.loading && !designs.data) return <div className="tab-scroll muted">Loading…</div>;
  const id = current?.design.id;
  const defaults = current?.view.requirements.filter((r) => r.qid && r.source === 'default').length ?? 0;
  const q = editing ?? current?.view.next ?? null;
  const shown = analysis && analysis.design_id === id ? analysis : null;
  const stale = !!shown && (analysing || shown.design_version !== current?.design.version);
  const select = (slot: string, component: string | null, qty: number) => {
    if (id) void act(() => session().api.builderSelect(id, slot, component, qty, expert));
  };
  const unselect = (slot: string) => {
    if (id) void act(() => session().api.builderUnselect(id, slot, expert));
  };
  const prefs = (p: PrefsPatch) => {
    if (id) void act(() => session().api.builderPrefs(id, p, expert));
  };
  const goChecks = () => {
    setSection('architecture');
    setTimeout(() => {
      const d = document.getElementById('compat');
      if (d instanceof HTMLDetailsElement) d.open = true;
      d?.scrollIntoView({ block: 'start', behavior: 'smooth' });
    }, 0);
  };
  const subbar = (
    <div className="subbar builder-bar">
      {list.length ? (
        <select aria-label="Design" value={id ?? ''} onChange={(e) => void open(e.target.value)} data-testid="design-select" className="design-select" title={id ?? undefined}>
          {!id ? <option value="">Choose a design…</option> : null}
          {list.map((d) => (
            <option key={d.id} value={d.id} title={d.id}>
              {shortName(d.name)}
            </option>
          ))}
        </select>
      ) : null}
      <Button size="small" className="ghost" onClick={() => setCreating(true)} data-testid="new-design">
        New design
      </Button>
      {current && !creating ? (
        <nav className="subnav" aria-label="Builder sections">
          {BUILDER_SECTIONS.map((x) => (
            <button key={x.id} type="button" aria-current={section === x.id ? 'page' : undefined} onClick={() => setSection(x.id)} data-testid={`section-${x.id}`}>
              {x.label}
            </button>
          ))}
        </nav>
      ) : null}
      <span className="spacer" />
      {current ? (
        <span className="small muted" role="status">
          {analysing ? 'Analysing…' : shown ? `Analysis of version ${shown.design_version}` : null}
        </span>
      ) : null}
    </div>
  );
  return (
    <>
      {creating || !list.length ? null : subbar}
      <div className="tab-scroll builder" data-testid="tab-builder">
        {err ? <Notice tone="err">{err}</Notice> : null}
        {creating || !list.length ? (
          <NewDesign
            busy={busy}
            setBusy={setBusy}
            back={current ? { label: shortName(current.design.name), onClick: () => setCreating(false) } : undefined}
            onCreated={(r) => {
              setCurrent(r);
              shownId.current = r.design.id;
              setFindings(r.findings ?? []);
              setCreating(false);
              setSection('setup');
              remember(r.design.id);
              designs.reload();
            }}
          />
        ) : null}
        {!current && !creating && list.length ? <EmptyState title="Choose a design">Pick one above, or start a new mission.</EmptyState> : null}
        {current && !creating && section === 'setup' ? (
          <div className="mission-page" data-testid="mission-setup">
          <div className="mission">
            <div className="mission-talk">
              <header className="mission-head">
                <h1>{missionTitle(current.design.statement || current.design.name)}</h1>
                <p className="muted">Answer what you know. Say "I don't know" for the rest and the Builder takes a documented default, marked ASSUMED.</p>
              </header>
              <ProcessSteps view={current.view} a={shown} stale={stale} analysing={analysing} rail />
              <div className="bq-chat">
                <Findings statement={current.design.statement} findings={findings} view={current.view} />
                {q ? (
                  <QuestionCard
                    q={q}
                    busy={busy}
                    onAnswer={(v) => void act(() => session().api.builderAnswer(current.design.id, q.id, { value: v }, expert))}
                    onUnknown={() => void act(() => session().api.builderAnswer(current.design.id, q.id, { unknown: true }, expert))}
                    onCancel={editing ? () => setEditing(null) : undefined}
                    focusOnMount={!!editing}
                  />
                ) : (
                  <div className="done-card">
                    <p>
                      Every question that applies has a value{defaults ? `, ${defaults} of them defaults (ASSUMED)` : ''}.{expert ? '' : ' Switch to Expert for the advanced questions.'}
                    </p>
                    <Button variant="primary" onClick={() => setSection('architecture')} data-testid="to-architecture">
                      See the design
                    </Button>
                  </div>
                )}
                {current.view.next && !editing ? (
                  <div className="row small" style={{ gap: 12 }}>
                    <Button size="small" className="ghost" disabled={busy} onClick={() => void act(() => session().api.builderDefaults(current.design.id, expert))} data-testid="accept-defaults">
                      Use the defaults for the rest
                    </Button>
                    <span className="muted">{current.view.pending.length} question(s) left</span>
                  </div>
                ) : null}
              </div>
            </div>
            <div className="mission-reqs">
              <RequirementsPanel view={current.view} busy={busy} onEdit={(qid) => void editQuestion(qid)} />
            </div>
            <aside className="mission-model" aria-label="Your satellite so far">
              <div className="mission-model-inner">
                <div className="row" style={{ justifyContent: 'space-between' }}>
                  <h2 className="side-title">Your satellite so far</h2>
                  {stale ? <span className="small muted">Updating…</span> : null}
                </div>
                {shown ? (
                  <>
                    <Spacecraft3D a={shown} stale={stale} loadStl={loadStl} height={440} hint={false} />
                    <DesignStrip a={shown} stale={stale} compact onChecks={goChecks} />
                  </>
                ) : (
                  <div className="stage-empty">{analysing ? 'Designing…' : 'Answer the first question to see it take shape.'}</div>
                )}
              </div>
            </aside>
          </div>
          </div>
        ) : null}
        {current && !creating && section === 'catalog' ? (
          <CatalogSection
            catalog={catalog}
            slots={slots}
            busy={busy}
            onUse={(slot, c) => select(slot, c, 1)}
            cad={cad}
            onCadImport={(cid, f) => void cadAct(() => session().api.builderCadImport(cid, f))}
            onCadSimplified={(cid) => void cadAct(() => session().api.builderCadSimplified(cid))}
            onCadDelete={(cid) => void cadAct(() => session().api.builderCadDelete(cid))}
            onCadModel={(cid, m) => void cadAct(() => session().api.builderCadModel(cid, m))}
          />
        ) : null}
        {current && !creating && NEEDS_ANALYSIS.includes(section) ? (
          <div className="stack">
            {aErr ? <Notice tone="err">The analysis failed. {aErr}</Notice> : null}
            {!shown ? (
              <span className="muted">{analysing ? 'Analysing the design…' : 'No analysis yet.'}</span>
            ) : (
              <>
                {section !== 'architecture' ? <DesignStrip a={shown} stale={stale} onChecks={goChecks} /> : null}
                <OpenQuestions a={shown} onAnswer={() => setSection('setup')} />
                {section === 'architecture' ? (
                  <ArchitectureSection
                    a={shown}
                    stale={stale}
                    busy={busy}
                    catalog={catalog}
                    slots={slots}
                    onSelect={select}
                    onUnselect={unselect}
                    onSize={(u) => prefs({ size_u: u })}
                    onEditQuestion={(qid) => void editQuestion(qid)}
                    onTrade={() => setSection('trade')}
                    onSend={() => setSection('send')}
                    onChecks={goChecks}
                    loadStl={loadStl}
                  />
                ) : null}
                {section === 'analysis' ? <AnalysisSection a={shown} stale={stale} expert={expert} /> : null}
                {section === 'trade' ? <TradeSection a={shown} stale={stale} busy={busy} onPrefs={prefs} /> : null}
                {section === 'summary' ? <SummarySection r={current} a={shown} stale={stale} /> : null}
                {section === 'send' ? (
                  <>
                    {sentNote ? <Notice tone="ok">{sentNote}</Notice> : null}
                    <SendSection
                      a={shown}
                      stale={stale}
                      busy={busy}
                      projects={projects}
                      sentBy={current.design.sent ?? []}
                      onSend={() => void sendToOptimization()}
                      onSwitch={(n) => void switchProject(n)}
                    />
                  </>
                ) : null}
              </>
            )}
          </div>
        ) : null}
      </div>
    </>
  );
}
