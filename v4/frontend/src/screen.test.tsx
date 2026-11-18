// Renders the whole Run screen to HTML (no browser, the 3D stage shows its loading fallback) and checks that a
// certified and an uncertified variant are shown differently in every place the status appears.
import { describe, expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { loadFixture, type RunView } from './data';
import { HONESTY_LINE, RunScreen } from './RunScreen';
import { Bom } from './Bom';
import { variantName } from './model';

const view: RunView = await loadFixture();
const html = (vid: string) => renderToStaticMarkup(<RunScreen view={view} initialVariant={vid} />);
const text = (h: string) => h.replace(/<[^>]+>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/\s+/g, ' ');
const MACHINE = /[a-z0-9]+(?:-[a-z0-9]+){2,}\.\d+|\(s\)/;

const cert = html('v4-s1');
const fail = html('v4-s3');

describe('certified vs not certified, shown differently everywhere', () => {
  it('verdict bar mark', () => {
    expect(cert).toMatch(/class="mark mark-certified"[^>]*aria-label="Certified, all 9 checks pass"/);
    expect(fail).toMatch(/class="mark mark-not_certified"[^>]*aria-label="Not certified, 7 of 9 checks pass"/);
    expect(text(fail)).toContain('Not certified 7 of 9 checks pass');
    expect(text(cert)).not.toContain('Not certified');
  });

  it('verdict sentence and next action', () => {
    expect(text(cert)).toContain('All 9 checks pass for Search layout, try 1 of 3, packed in 3U.');
    expect(text(fail)).toContain("Search layout, try 3 of 3 fails 2 of 9 checks, the layout check and the engineering rules.");
    expect(cert).toMatch(/<button class="btn-primary">Get the BOM<\/button>/);
    expect(fail).toMatch(/<button class="btn-primary">See what failed<\/button>/);
  });

  it('stage chip, enclosure and page flag', () => {
    expect(cert).toContain('class="stage" data-dashed="false"');
    expect(fail).toContain('class="stage" data-dashed="true"');
    expect(text(fail)).toContain('dashed because not certified');
    expect(text(cert)).not.toContain('dashed because not certified');
    expect(cert).toContain('class="app paper run-app" data-certified="true"');
    expect(fail).toContain('class="app paper run-app" data-certified="false"');
  });

  it('VALIDATED label in the verdict sub-line', () => {
    expect(text(cert)).toContain('VALIDATED, ENGINEERING-CONSTRAINED');
    expect(text(fail)).toContain('Not VALIDATED');
    expect(text(fail)).not.toContain('VALIDATED, ENGINEERING-CONSTRAINED Sample');
  });

  it('variant rail rows: solid with no reason when certified, dashed with a reason when not', () => {
    for (const r of view.rows) {
      const row = cert.match(new RegExp(`<button class="vrow[^"]*"[^>]*data-verdict="${r.verdict}"[^>]*aria-label="${variantName(r, view.rows)},[^"]*"`));
      expect(row, r.variant_id).not.toBeNull();
      if (r.certified) expect(row![0]).not.toContain('vrow-dashed');
      else expect(row![0]).toContain('vrow-dashed');
    }
    expect((cert.match(/class="vwhy"/g) ?? []).length).toBe(view.rows.filter((r) => !r.certified).length);
    expect(cert.match(/data-dashed="true"/g)!.length).toBe(view.rows.filter((r) => !r.certified).length); // thumbnails
  });

  it('spec strip and check pills', () => {
    expect(text(cert)).toContain('every hard check passes');
    expect(text(fail)).toContain('pass, certified needs all');
    expect((fail.match(/class="pill pill-fail"/g) ?? []).length).toBeGreaterThanOrEqual(2);
    expect(cert).not.toContain('pill-fail');
    expect(fail).not.toContain('pill-overlap'); // red is for OVERLAP only, and this run has none
  });

  it('bill of materials', () => {
    expect(text(cert)).toContain('This layout is certified.');
    expect(text(fail)).toContain('This layout is not certified, so treat this list as a draft.');
  });
});

describe('the uncertified variant explains itself', () => {
  it('opens its first failing check with names, proof context, hint and evidence', () => {
    const t = text(fail);
    expect(t).toContain('The part lit on the stage');
    expect(t).toContain('CubeSpace CubeWheel CW0162 (3)');
    expect(t).toContain('Moving CubeSpace CubeWheel CW0162 (3) by 4.6 mm along -y would fix it.');
    expect(t).toMatch(/Evidence, \d+ events from the run log/);
    expect(t).toContain('2 problems');
  });
  it('shows the proof level when a check has one', () => {
    expect(text(html('v1-s2'))).toContain('Proof level G0, a certified lower bound');
  });
});

describe('honesty and names', () => {
  it('keeps the honesty labels, the sample chip and the full not-checked list on screen', () => {
    for (const h of [cert, fail]) {
      const t = text(h);
      expect(t).toContain(HONESTY_LINE);
      expect(t).toContain('Conceptual design only, not flight-qualified.');
      expect(t).toContain('Sample data, hand-placed poses');
      expect(t).toContain('Launch loads and vibration, thermal, power over an orbit, pointing, harness routing, fields of view, insertion order.');
      expect(t).toMatch(/\d+ more limits of this model/);
      expect(t).toContain("The structure is the optimiser's own frame model");
    }
  });
  it('never shows a machine part id or "(s)" in visible text', () => {
    for (const vid of Object.keys(view.variants)) {
      const t = text(html(vid));
      expect(t, vid).not.toMatch(MACHINE);
    }
  });
});

describe('user and proposed parts are marked, not shown as asked for by the brief', () => {
  it('the BOM labels a user STL part and a proposer-added part, and says the user gave the mass', () => {
    const v = view.variants['v4-s1'].record;
    const [a, b] = view.parts.filter((p) => p.role === 'packed');
    const parts = [{ ...a, source: 'user' as const, mass_source: 'user' }, { ...b, source: 'proposed' as const }];
    const rows = parts.map((p) => ({ part_id: p.catalog_id, name: p.name, qty: 1, mass_kg: p.mass_kg, line_mass_kg: p.mass_kg,
      vendor: p.vendor, source_url: null, role: p.role, mass_source: p.mass_source }));
    const t = text(renderToStaticMarkup(<Bom v={v} rows={rows} parts={parts} lit={null} onLight={() => {}} />));
    expect(t).toContain('Your STL part, mass as given');
    expect(t).toContain('Added by the proposer, not in the brief');
    expect(t).toContain('Given by you');
    expect(t).toContain('except your own STL parts, which carry the mass you gave');
    expect(t).not.toMatch(/Mass source\s+user\b/);
  });
});
