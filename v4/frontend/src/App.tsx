import { useCallback, useEffect, useMemo, useState } from 'react';
import { LoadError, followRun, loadRun, runModeFromSearch, screenFromSearch, sourceFromSearch, type RunView } from './data';
import { RunScreen } from './RunScreen';
import { StoryScreen } from './StoryScreen';
import { LiveScreen, liveRunFromSearch } from './LiveScreen';
import { TourScreen } from './TourScreen';
import { PackersScreen } from './PackersScreen';

// One path (live view contract, section 3). People design from their own agent (the t2s-v4 MCP server) or the t2s4
// command line, never from a text box here. No query opens the live view, which follows the activity feed and pins the
// newest run; ?run=<id> while that run packs shows the same live view pinned to it, and once it is done opens the
// packing story (StoryScreen.tsx); ?sample (or ?variant=<id> alone) opens the story on the committed sample fixture.
// &explore opens the detailed Run screen instead, and &chart its variants explorer, as before. ?variant=<id> opens
// that variant, so a link points at one layout; on the story, &step=N&frame=K point at one step and recorded frame.
// &packers opens the packer explorer (PackersScreen.tsx) for a finished run, &packer=<variant> on one layout.
// ?mock replays a sample conversation in the browser (liveMock.ts), for a look without a V4 server.
// ?run=<id>&stage=<key> (or &live) opens the live view pinned to that run even when it is done, with that stage of the
// team's pipeline open in the panel: the story links there ("Where the design stands").
export default function App() {
  const [search, setSearch] = useState(() => window.location.search);
  useEffect(() => {
    const f = () => setSearch(window.location.search);
    window.addEventListener('popstate', f);
    return () => window.removeEventListener('popstate', f);
  }, []);
  const go = useCallback((q: string) => {
    window.history.pushState(null, '', `${window.location.pathname}${q}`);
    setSearch(q);
    window.scrollTo(0, 0);
  }, []);

  const mock = new URLSearchParams(search).has('mock');
  if (screenFromSearch(search) === 'live') return <LiveScreen key="live" mock={mock} />;
  const tq = new URLSearchParams(search);
  if (tq.get('run') && tq.has('tour')) return <TourScreen key={`tour-${tq.get('run')}`} runId={String(tq.get('run'))} play={tq.has('play')} pace={tq.get('pace')} only={tq.get('only')} variant={tq.get('variant')} />;
  const pinned = liveRunFromSearch(search);
  if (pinned) return <LiveScreen key={`live-${pinned}`} pin={pinned} mock={mock} />;
  return <RunLoader key={search} search={search} onHome={() => go('')} mock={mock} />;
}

function RunLoader({ search, onHome, mock }: { search: string; onHome: () => void; mock: boolean }) {
  const source = useMemo(() => sourceFromSearch(search), [search]);
  const initialVariant = useMemo(() => new URLSearchParams(search).get('variant'), [search]);
  const initialChart = useMemo(() => new URLSearchParams(search).has('chart'), [search]);
  const [view, setView] = useState<RunView | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [packing, setPacking] = useState(false);
  const mode = runModeFromSearch(search);
  const story = mode === 'story' || mode === 'packers';

  useEffect(() => {
    const ctl = new AbortController();
    const fail = (e: unknown) => { if (!ctl.signal.aborted) setError(e instanceof LoadError || e instanceof Error ? e.message : String(e)); };
    if (source.kind === 'live') {
      // A run still packing opens on the live view, pinned to it, which follows it to the end (and then offers the
      // story). A finished run opens on the story. The detailed Run screen follows a live run itself, with the get_run
      // long-poll: each new event reloads the whole view, so what is on screen is always the run as it stands.
      followRun(source.runId, (v) => {
        if (story && (v.status === 'running' || v.status === 'queued')) { setPacking(true); ctl.abort(); return; }
        setView(v); setError(null);
      }, { signal: ctl.signal }).catch(fail);
    } else {
      loadRun(source).then((v) => { if (!ctl.signal.aborted) setView(v); }).catch(fail);
    }
    return () => ctl.abort();
  }, [source, story]);

  const onVariant = (vid: string) => {
    const q = new URLSearchParams(window.location.search);
    q.set('variant', vid);
    window.history.replaceState(null, '', `${window.location.pathname}?${q.toString()}`);
  };

  if (error) {
    return (
      <div className="loading" role="alert">
        <h1 className="err-h">Could not load {source.kind === 'live' ? `run ${source.runId}` : 'the sample run'}</h1>
        <p>{error}</p>
        <p><a href="?sample">Open the sample run instead</a>, or <a href="?" onClick={(e) => { e.preventDefault(); onHome(); }}>open the live view</a>.</p>
      </div>
    );
  }
  if (packing && source.kind === 'live') return <LiveScreen pin={source.runId} mock={mock} />;
  if (!view) return <div className="loading" role="status">Loading the run</div>;
  if (mode === 'packers') return <PackersScreen view={view} search={search} onHome={onHome} />;
  if (story) return <StoryScreen view={view} search={search} onHome={onHome} exploreHref={(vid) => exploreHref(search, vid)} />;
  return <RunScreen view={view} initialVariant={initialVariant} initialChart={initialChart} onVariant={onVariant} onHome={onHome} storyHref={storyHref(search)} />;
}

/** The detailed Run screen's link for the story's "Explore the run": the same run and variant, with &explore. */
export function exploreHref(search: string, vid: string | null): string {
  const q = new URLSearchParams(search);
  q.delete('step'); q.delete('frame');
  if (vid) q.set('variant', vid);
  q.set('explore', '');
  return `?${q.toString().replace(/explore=(&|$)/, 'explore$1')}`;
}

/** The story's link from the Run screen: the same run and variant, without &explore and &chart. */
export function storyHref(search: string): string {
  const q = new URLSearchParams(search);
  q.delete('explore'); q.delete('chart');
  return `?${q.toString()}`;
}
