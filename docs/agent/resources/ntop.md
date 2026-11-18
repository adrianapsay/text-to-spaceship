# nTop (display reference)

## 1. What it is
nTop is an engineering design platform sold to aerospace, propulsion, motorsport and energy teams. Its homepage claim is "Parametric models that never break": change inputs, get many geometry variants, and push each one through physics analysis automatically. The value it sells is reusable design logic that is captured once and redeployed across variants, missions and programs.

Sources read: https://www.ntop.com/ (homepage, via web fetch, 2026-11-15). This is a marketing page, so it shows how nTop presents itself, not the software UI.
Could not open or not read: the product itself, nTop Docs, Learn, Community, the blog and webinar pages (not fetched). `docs/third-brain-resources.md` has no nTop entry, so nothing here comes from it.
Not on the page: implicit modeling, field-driven design, notebooks and lattice tools appear only as a webinar title ("meshing-free FEA for implicit geometry") or not at all. Any claim about those is (unverified) and not used below.

## 2. Ideas T2S should use
- One claim, proven on the landing view. nTop leads with a single sentence plus three benefit statements. T2S: show "Mission brief -> certified CubeSat layout in minutes" above a real, pre-run V4 example (layout, check count, fill, mass), not a stock image. (Plan principle 5.)
- Variants as the default view. nTop's pitch is "explore thousands of variants in parallel". T2S: each run returns a set of candidates (packers, seeds, 3U/6U/12U form factors) in a thumbnail grid plus a scatter of fill vs. mass vs. CoM margin. Click opens the layout in the 3D view. Uses the existing packing optimiser; the data already exists in V2/V3 layouts. (Principle 4, Phase 3e item 3.)
- Geometry then analysis in one loop. Every nTop variant flows into a solver with no manual step. T2S: every variant gets certifier checks, mass properties, and (for brackets) the CalculiX/NGSolve result automatically, shown as pass/fail on the card itself. Recompute on input change, no Run button (matches CLAUDE.md "instant feedback").
- Reusable design logic. Matches T2S's "keep the engine, rewrite the shell". T2S: save a brief plus constraints as a named, re-runnable template (e.g. "6U Earth-observation") so a new mission reuses the same logic. Expose it as the same CLI command and MCP tool as the UI action.
- Scaled compute, shown honestly. nTop advertises distributed compute for throughput. T2S: show run time and variant count per run ("24 layouts in 41 s") as a status readout; parallelise packers in the engine before polishing the visual.
- Homepage structure as a quality bar for 3d: top nav with few items, hero with one call to action, three platform blurbs, evidence cards. T2S should borrow the restraint (few numbers on screen, generous space), not the sections.

## 3. Things to avoid
- Copying marketing visuals or wording. T2S users are engineers handed a brief; geometry, units and check results come before decoration (plan principle 9; CLAUDE.md "keep the model at the center").
- "Models that never break" style claims. T2S results are conceptual designs, never flight-ready; keep the visible "concept-level" label and the "not checked yet" list (principle 8).
- Showing variants without certification status. A pretty uncertified layout must look different from a certified one everywhere.
- Treating the page as spec for features. It says nothing about implicit modeling, lattices or an API; do not build those on its authority.
- Color for decoration. Color only for check status (with icon or word) and part job; colorblind-safe palette with units and scale bars on every map.
- A "Get a Demo" or sign-in funnel pattern. T2S is a working tool, so the first screen should be the brief box and a real run.

## 4. Plan phases affected
- Phase 3a (spec): landing claim, variants as default view, "Inspired by: nTop" notes.
- Phase 3b (vertical slice): one real run shown on the landing view.
- Phase 3c (CLI/MCP): templates and variant generation exposed as tools sharing the UI's API.
- Phase 3d (design multiples): nTop is part of the quality bar for designer subagents.
- Phase 3e: item 3 (variants explorer) mainly; items 1, 7 lightly.
- Phase 3f: audit that V4's first screen still states the claim and proves it.
- Phase 0 only reads it; Phases 1, 2, 4-7 are not affected.
