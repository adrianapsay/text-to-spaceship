// The team's pipeline on the live view (docs/agent/live/PIPELINE-BRIEF.md): six stage tiles under the header, one
// stage's detail in the panel (not a modal), the whole-pipeline sentence once the run is done, and the certifier's
// centre of mass on the finished layout. The data is the service's own answer on two real runs
// (test-data/pipeline): the 6U wildfire run and the 3U run the mock replays.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { loadLive, type RunView } from './data';
import { LiveView, liveRunFromSearch, stageFromSearch, whilePacking } from './LiveScreen';
import { PipelineRow, STAGE_WORD, StageDetail, fmtValue, restLabel, shapeOf } from './Pipeline';
import { stageFor } from './liveScene';
import { mockServer } from './liveMock';
import type { ActivityLine } from './activity';
import type { GetPipelineOut, StageKey } from './types';
import wildfireJson from './test-data/pipeline/wildfire-6u.json';
import mockJson from './test-data/pipeline/mock-3u.json';

const WILDFIRE = wildfireJson as unknown as GetPipelineOut;
const MOCK = mockJson as unknown as GetPipelineOut;
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/\s+/g, ' ');
const json = (b: unknown, status = 200) => new Response(JSON.stringify(b), { status, headers: { 'content-type': 'application/json' } });
const RUN_ID = 'run-20261115-180419-57e7';

async function doneView(): Promise<{ view: RunView; items: ActivityLine[] }> {
  const srv = mockServer({ offset: 40, hold: true, speed: 1, waiting: false }, () => Date.parse('2026-11-15T21:00:00Z'));
  const fetchImpl = async (url: string) => (await srv.handle(url)) ?? json({}, 404);
  const view = await loadLive(RUN_ID, fetchImpl);
  const items = (await (await fetchImpl('/api/v4/activity?wait_s=0&limit=200')).json() as { items: ActivityLine[] }).items;
  return { view, items };
}

describe('the row', () => {
  it('names the six stages in the team\'s order, each with its status in shape and word and its answer', () => {
    const h = renderToStaticMarkup(<PipelineRow data={WILDFIRE} open={null} onOpen={() => {}} />);
    const t = text(h);
    const titles = ['Prompt', 'Requirements', 'Subsystems', 'Layout', 'Verification', 'Build package'];
    let at = -1;
    for (const x of titles) { const i = t.indexOf(x); expect(i).toBeGreaterThan(at); at = i; }
    for (const s of WILDFIRE.stages) {
      expect(t).toContain(STAGE_WORD[s.status]);
      expect(t).toContain(s.answer);
      expect(h).toContain(`data-stage="${s.key}"`);
    }
    expect(h.match(/aria-pressed="false"/g)?.length).toBe(6);
    expect(h).toContain('aria-label="The design, from the prompt to the build package"');
  });

  it('says what a status means to a screen reader, never a colour alone', () => {
    const h = renderToStaticMarkup(<PipelineRow data={WILDFIRE} open="subsystems" onOpen={() => {}} />);
    expect(h).toMatch(/aria-label="Stage 3 of 6, Subsystems\. Fails: at least one check here fails\./);
    expect(h.match(/aria-pressed="true"/g)?.length).toBe(1);
    for (const s of WILDFIRE.stages) if (shapeOf(s.status)) expect(h).toContain(`pl-s-${s.status}`);
  });

  it('waits with a sentence when the stages are not read yet', () => {
    expect(text(renderToStaticMarkup(<PipelineRow data={null} open={null} onOpen={() => {}} note="The stages could not be read (down)." />)))
      .toContain('The stages could not be read (down).');
  });
});

describe('a stage in the panel', () => {
  const render = (k: StageKey, data = WILDFIRE, onPack: (() => void) | null = null) =>
    renderToStaticMarkup(<StageDetail data={data} stage={k} onClose={() => {}} onStage={() => {}} onPack={onPack} />);

  it('gives the answer first, then the sentence, then the groups, and never calls the design verified', () => {
    const s = WILDFIRE.stages.find((x) => x.key === 'subsystems')!;
    const t = text(render('subsystems'));
    expect(t.indexOf('Stage 3 of 6')).toBeLessThan(t.indexOf(s.answer));
    expect(t.indexOf(s.answer)).toBeLessThan(t.indexOf(s.sentence));
    expect(t).toContain('What it sends back');
    expect(t).toContain('The camera reaches the pixel size');
    expect(t).toContain('Coarser than the requested 30 m.');
    expect(t).toContain('Back to the live view');
    expect(t.toLowerCase()).not.toContain('verified design');
    expect(t).toContain('not flight-qualified');
  });

  it('opens what needs work and keeps what passes closed with its sentence', () => {
    const h = render('verification');
    const groups = WILDFIRE.stages.find((x) => x.key === 'verification')!.groups;
    const power = groups.find((g) => g.key === 'power')!;
    const fit = groups.find((g) => g.key === 'fit')!;
    expect(power.status).toBe('fail');
    expect(h).toMatch(new RegExp(`<details class="pl-group pl-g-fail" open="">`));
    expect(h).toMatch(/<details class="pl-group pl-g-pass">/);
    expect(text(h)).toContain(fit.sentence);
    expect(text(h)).toContain('Structure and vibration');
    expect(text(h)).toContain('Nothing checks the structure yet.');
  });

  it('keeps the working one step away: the equation, each input with where it comes from', () => {
    const t = text(render('verification'));
    expect(t).toContain('margin = E_generated / E_needed − 1');
    expect(t).toContain('From');
    expect(t).toContain('power.generation');
    expect(t).toContain('Principal moments of inertia');
    expect(t).toContain('kg·m²');
  });

  it('offers the packing step-through from the layout when asked to, and names the layout plainly', () => {
    const t = text(render('layout', WILDFIRE, () => {}));
    expect(t).toContain('See how it was packed');
    expect(t).toContain(WILDFIRE.layout_name!);
    expect(t).not.toMatch(/\bv\d+-s\d+\b/);
    expect(text(render('layout'))).not.toContain('See how it was packed');
    expect(text(render('verification'))).toContain(`These checks are on the ${WILDFIRE.layout_name}.`);
  });

  it('walks to the stage before and after', () => {
    const t = text(render('layout'));
    expect(t).toContain('← Subsystems');
    expect(t).toContain('Verification →');
    expect(text(render('prompt'))).not.toContain('←');
    expect(text(render('build'))).not.toContain('→ ');
  });
});

describe('a group that needs work', () => {
  it('puts what needs work first and folds the passes and plain values under one line', () => {
    const h = renderToStaticMarkup(<StageDetail data={WILDFIRE} stage="verification" onClose={() => {}} onStage={() => {}} />);
    const thermal = WILDFIRE.stages.find((x) => x.key === 'verification')!.groups.find((g) => g.key === 'thermal')!;
    const rest = thermal.items.filter((i) => i.status === 'pass' || i.status === 'given');
    expect(rest.length).toBeGreaterThan(2);
    const t = text(h);
    expect(t).toContain(`Show ${restLabel(rest)}`);
    const firstWork = thermal.items.find((i) => i.status === 'unproven')!.title;
    expect(t.indexOf(firstWork)).toBeLessThan(t.indexOf(`Show ${restLabel(rest)}`));
    expect(restLabel(rest)).toMatch(/^\d+ that pass and \d+ values?$/);
  });
});

describe('numbers', () => {
  it('reads as people read them: whole numbers with separators, no 2.0, four significant figures', () => {
    expect(fmtValue(2, 'of 3')).toBe('2 of 3');
    expect(fmtValue(11000, 'cycles')).toBe('11,000 cycles');
    expect(fmtValue(4.44893, 'kg')).toBe('4.449 kg');
    expect(fmtValue(0.017801, 'kg·m²')).toBe('0.0178 kg·m²');
    expect(fmtValue('6U', null)).toBe('6U');
    expect(fmtValue(null, 'mm')).toBeNull();
  });
});

describe('the live view', () => {
  it('shows the row under the header and, once the run is done, where the design stands', async () => {
    const { view, items } = await doneView();
    const h = renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{}} shown={{}} loaded nowMs={0} pipeline={MOCK} />);
    expect(h).toContain('data-pipe="on"');
    const t = text(h);
    expect(t).toContain('Where the design stands');
    expect(t).toContain(MOCK.headline);
    expect(t.indexOf('Build package')).toBeLessThan(t.indexOf('Where the design stands'));
  });

  it('puts the chosen stage in the panel in place of the call, and keeps the model', async () => {
    const { view, items } = await doneView();
    const h = renderToStaticMarkup(<LiveView items={items} view={view} linesBy={{}} shown={{}} loaded nowMs={0} pipeline={MOCK} initialStage="verification" />);
    expect(h).toContain('pl-detail');
    expect(h).toContain('class="stage-wrap"');
    expect(h).not.toContain('lv-code');
    expect(h.match(/aria-pressed="true"/g)?.length).toBe(1);
  });

  it('opens a stage from a link, and only a real stage', () => {
    expect(stageFromSearch('?stage=verification')).toBe('verification');
    expect(stageFromSearch('?mock=40&stage=subsystems')).toBe('subsystems');
    expect(stageFromSearch('?stage=nope')).toBeNull();
    expect(stageFromSearch('')).toBeNull();
  });

  it('a finished run opens on the live view when the link names a stage, so the story can link to its pipeline', () => {
    expect(liveRunFromSearch('?run=run-1&stage=verification')).toBe('run-1');
    expect(liveRunFromSearch('?run=run-1&live')).toBe('run-1');
    expect(liveRunFromSearch('?run=run-1')).toBeNull();                  // the packing story, as before
    expect(liveRunFromSearch('?run=run-1&stage=verification&packers')).toBeNull();
    expect(liveRunFromSearch('?stage=verification')).toBeNull();
  });

  it('has no row while it waits for an agent', () => {
    const h = renderToStaticMarkup(<LiveView items={[]} view={null} linesBy={{}} shown={{}} loaded nowMs={0} pipeline={MOCK} />);
    expect(h).not.toContain('data-pipe');
    expect(h).not.toContain('pl-tiles');
  });

  it('while the mock packs, the layout is packing and the checks wait for it', () => {
    const w = whilePacking(MOCK);
    const by = Object.fromEntries(w.stages.map((s) => [s.key, s]));
    expect(by.layout.status).toBe('running');
    const fit = by.verification.groups.find((g) => g.key === 'fit')!;
    expect(fit.status).toBe('not_checked');
    expect(fit.items).toEqual([]);
    expect(by.verification.groups.find((g) => g.key === 'power')!.items.length).toBeGreaterThan(0);
    expect(by.requirements).toEqual(MOCK.stages.find((s) => s.key === 'requirements'));
    expect(w.mass_properties).toBeNull();
  });
});

describe('the centre of mass on the model', () => {
  it('draws the certifier\'s centre of mass and the CDS box on the finished layout', async () => {
    const { view } = await doneView();
    const vid = view.bestVariantId!;
    const st = stageFor({ view, vid, phase: 'final' });
    const com = view.variants[vid].record.metrics!.com_mm!;
    expect(st.scene.com).toEqual(com);
    expect(st.scene.space.mustKeep).toBe(true);
    const c = st.callouts.find((x) => x.id === 'com')!;
    expect(c.anchor).toEqual({ kind: 'point', p: com, xray: true });
    expect(c.short).toBe('Inside the CDS box.');
    expect(c.status).toBe('ok');
    expect(st.callouts.length).toBeLessThanOrEqual(3);
    // the same point the pipeline's mass properties report
    MOCK.mass_properties!.com_mm.forEach((x, i) => expect(x).toBeCloseTo(com[i], 1));
  });
});

describe('how each check is computed', () => {
  it('names the method, each program with its version and licence, says closed source plainly, and cites the reference', () => {
    const data = structuredClone(WILDFIRE);
    const ver = data.stages.find((x) => x.key === 'verification')!;
    const item = ver.groups[0].items[0];
    item.checked_by = {
      method: 'Exact mesh distance by a bounding-volume hierarchy.',
      software: [
        { name: 'FCL (python-fcl)', version: '0.7.0.11', licence: 'BSD-3-Clause', open_source: true, url: 'https://github.com/flexible-collision-library/fcl' },
        { name: 'Autodesk Fusion', version: null, licence: 'proprietary (Autodesk)', open_source: false, url: null },
      ],
      reference: 'Gilbert, SIAM J. Control 4(1), 1966',
    };
    const t = text(renderToStaticMarkup(<StageDetail data={data} stage="verification" onClose={() => {}} onStage={() => {}} />));
    expect(t).toContain("How it's checked Exact mesh distance by a bounding-volume hierarchy.");
    expect(t).toContain('FCL (python-fcl) 0.7.0.11 BSD-3-Clause, open source');
    expect(t).toContain('Autodesk Fusion not reported proprietary (Autodesk), closed source');
    expect(t).toContain('Reference Gilbert, SIAM J. Control 4(1), 1966');
  });
});
