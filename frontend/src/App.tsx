import { Tabs, Tooltip } from 'radix-ui';
import { lazy, Suspense, useEffect, useRef } from 'react';
import { useApp, type TabId } from './store/store';
import { AppHeader, DropZone, LiveRegion, MockBanner, PackControls, StatusBar } from './components/Shell';
import { UnitsDialog } from './components/UnitsDialog';
import { OverviewTab } from './tabs/Overview';
import { ErrorBoundary } from './components/ErrorBoundary';

const ComponentsTab = lazy(() => import('./tabs/Components').then((m) => ({ default: m.ComponentsTab })));
const OptimizationTab = lazy(() => import('./tabs/Optimization').then((m) => ({ default: m.OptimizationTab })));
const PhysicsTab = lazy(() => import('./tabs/Physics').then((m) => ({ default: m.PhysicsTab })));
const ComparisonTab = lazy(() => import('./tabs/Comparison').then((m) => ({ default: m.ComparisonTab })));
const SizeStudyTab = lazy(() => import('./tabs/SizeStudy').then((m) => ({ default: m.SizeStudyTab })));
const ExplainTab = lazy(() => import('./tabs/Explain').then((m) => ({ default: m.ExplainTab })));
const EngineeringTab = lazy(() => import('./tabs/Engineering').then((m) => ({ default: m.EngineeringTab })));
const HardwareTab = lazy(() => import('./tabs/Hardware').then((m) => ({ default: m.HardwareTab })));
const BomTab = lazy(() => import('./tabs/Bom').then((m) => ({ default: m.BomTab })));
const DrawingsTab = lazy(() => import('./tabs/Drawings').then((m) => ({ default: m.DrawingsTab })));
const ManufacturableTab = lazy(() => import('./tabs/Manufacturable').then((m) => ({ default: m.ManufacturableTab })));
const CadValidationTab = lazy(() => import('./tabs/CadValidation').then((m) => ({ default: m.CadValidationTab })));
const ResultsTab = lazy(() => import('./tabs/Results').then((m) => ({ default: m.ResultsTab })));
const BuilderTab = lazy(() => import('./tabs/Builder').then((m) => ({ default: m.BuilderTab })));
const BenchmarksTab = lazy(() => import('./tabs/Benchmarks').then((m) => ({ default: m.BenchmarksTab })));

export const TABS: { id: TabId; label: string }[] = [
  { id: 'builder', label: 'CubeSat Builder' },
  { id: 'bench', label: 'Benchmarks' },
  // the Pack step's five views
  { id: 'overview', label: 'Layout' },
  { id: 'checks', label: 'Checks' },
  { id: 'hw', label: 'Hardware' },
  { id: 'drawings', label: 'Drawings' },
  { id: 'export', label: 'Export' },
  // Expert only: the search's machinery and the studies (Claude and the CLI answer these too)
  { id: 'optimization', label: 'Optimization' },
  { id: 'explain', label: 'Explain' },
  { id: 'comparison', label: 'Algorithm comparison' },
  { id: 'size', label: 'Size study' },
  // sections inside a combined view
  { id: 'physics', label: 'Centre of mass and inertia' },
  { id: 'engineering', label: 'Engineering constraints' },
  { id: 'bom', label: 'Bill of materials' },
  { id: 'hardware', label: 'Mounting hardware' },
  { id: 'components', label: 'Parts and designed brackets' },
  { id: 'manufacturable', label: 'Manufacturable design' },
  { id: 'results', label: 'Layouts and reports' },
  { id: 'cad', label: 'Fusion 360 package' },
];

/** The Pack step's views. One row, each answering one question: where is everything, does it pass, what holds it,
 *  how is it drawn, what do I take away. */
const PACK_VIEWS: TabId[] = ['overview', 'checks', 'hw', 'drawings', 'export'];
/** Expert only, after a divider: the search's machinery and the long studies. */
const RESEARCH_VIEWS: TabId[] = ['optimization', 'explain', 'comparison', 'size'];

/** Views that show several former tabs one after another, each under its own heading. */
const COMBINED: Partial<Record<TabId, TabId[]>> = {
  checks: ['physics', 'engineering'],
  hw: ['bom', 'hardware', 'components', 'manufacturable'],
  export: ['results', 'cad'],
};

/** The view that shows a tab: itself, or the combined view it is a section of. */
export function viewOf(id: TabId): TabId {
  for (const [view, sections] of Object.entries(COMBINED)) if (sections?.includes(id)) return view as TabId;
  return id;
}

const labelOf = (id: TabId) => TABS.find((t) => t.id === id)?.label ?? id;

/** A combined view: its sections in order, each under a heading. Opening a section's id (from a link, or the idea
 *  map) scrolls to that section. */
function Combined({ sections, focus }: { sections: TabId[]; focus: TabId | null }) {
  useEffect(() => {
    if (focus) document.getElementById(`section-${focus}`)?.scrollIntoView({ block: 'start' });
  }, [focus]);
  return (
    <div className="tab-scroll combined">
      {sections.map((s) => (
        <section key={s} id={`section-${s}`} className="combined-section" aria-labelledby={`section-h-${s}`}>
          <h2 id={`section-h-${s}`} className="combined-h">
            {labelOf(s)}
          </h2>
          <ErrorBoundary label={labelOf(s)} resetKey={s}>
            <Suspense fallback={<div className="muted">Loading…</div>}>
              <TabBody id={s} />
            </Suspense>
          </ErrorBoundary>
        </section>
      ))}
    </div>
  );
}

function TabBody({ id }: { id: TabId }) {
  switch (id) {
    case 'builder':
      return <BuilderTab />;
    case 'bench':
      return <BenchmarksTab />;
    case 'overview':
      return <OverviewTab />;
    case 'components':
      return <ComponentsTab />;
    case 'optimization':
      return <OptimizationTab />;
    case 'physics':
      return <PhysicsTab />;
    case 'comparison':
      return <ComparisonTab />;
    case 'size':
      return <SizeStudyTab />;
    case 'explain':
      return <ExplainTab />;
    case 'engineering':
      return <EngineeringTab />;
    case 'hardware':
      return <HardwareTab />;
    case 'bom':
      return <BomTab />;
    case 'drawings':
      return <DrawingsTab />;
    case 'manufacturable':
      return <ManufacturableTab />;
    case 'cad':
      return <CadValidationTab />;
    case 'results':
      return <ResultsTab />;
    default:
      return null; // a combined view (checks, hw, export) is drawn by Combined
  }
}

export function App() {
  const tab = useApp((s) => s.view.tab);
  const setTab = useApp((s) => s.setTab);
  const expert = useApp((s) => s.view.expert);
  const view = viewOf(tab);
  const focus = view !== tab ? tab : null;          // a section of a combined view was opened directly
  const lastPack = useRef<TabId>('overview');
  if (view !== 'builder' && view !== 'bench') lastPack.current = view;
  const step = view === 'builder' ? 'design' : view === 'bench' ? 'bench' : 'pack';
  useEffect(() => {
    document.documentElement.dataset.density = expert ? 'expert' : 'beginner';
  }, [expert]);
  // Beginner has no way back to an Expert-only view, so leaving Expert leaves it too
  useEffect(() => {
    if (expert) return;
    if (view === 'bench') setTab('builder');
    else if (RESEARCH_VIEWS.includes(view)) setTab('overview');
  }, [expert, view, setTab]);
  const shown: TabId[] = ['builder', 'bench', ...PACK_VIEWS, ...RESEARCH_VIEWS];
  return (
    <Tooltip.Provider delayDuration={250}>
      <div className="app" data-step={step}>
        <MockBanner />
        <AppHeader step={step} onStep={(s) => setTab(s === 'design' ? 'builder' : s === 'bench' ? 'bench' : lastPack.current)} />
        <Tabs.Root value={view} onValueChange={(v) => setTab(v as TabId)} orientation="horizontal" asChild>
          <div className="workspace">
            {step === 'pack' ? (
              <div className="pack-bar" role="region" aria-label="Pack and verify">
                <PackControls />
                <Tabs.List className="subnav pack-nav" aria-label="Pack views">
                  <div className="nav-group" role="presentation">
                    {PACK_VIEWS.map((id) => (
                      <Tabs.Trigger key={id} value={id} data-testid={`tab-trigger-${id}`}>
                        {labelOf(id)}
                      </Tabs.Trigger>
                    ))}
                  </div>
                  {expert ? (
                    <div className="nav-group" role="presentation">
                      <span className="group-label" role="presentation">
                        Expert
                      </span>
                      {RESEARCH_VIEWS.map((id) => (
                        <Tabs.Trigger key={id} value={id} data-testid={`tab-trigger-${id}`}>
                          {labelOf(id)}
                        </Tabs.Trigger>
                      ))}
                    </div>
                  ) : null}
                </Tabs.List>
              </div>
            ) : null}
            <main className="tab-content" style={{ minHeight: 0 }}>
              {shown.map((id) => (
                <Tabs.Content key={id} value={id} className="tab-content" style={{ height: '100%' }} forceMount={undefined}>
                  {view === id ? (
                    <ErrorBoundary label={`The ${labelOf(id)} view`} resetKey={view}>
                      <Suspense fallback={<div className="tab-scroll muted">Loading…</div>}>
                        {COMBINED[id] ? <Combined sections={COMBINED[id]} focus={focus} /> : <TabBody id={id} />}
                      </Suspense>
                    </ErrorBoundary>
                  ) : null}
                </Tabs.Content>
              ))}
            </main>
          </div>
        </Tabs.Root>
        {step === 'pack' ? <StatusBar /> : <div />}
      </div>
      <UnitsDialog />
      <DropZone />
      <LiveRegion />
    </Tooltip.Provider>
  );
}
