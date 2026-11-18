# Example companies: Drafter, Cognitive Design Systems, InfinitForm

## 1. What it is
Three vendors that each solve one slice of hardware design. Drafter turns CAD parts and assemblies into ASME Y14.5 drawings with GD&T and a free drawing-review tool (Redliner). Cognitive Design (CDS) is an on-premise generative, simulation-driven and manufacturing-driven concept design platform with a Design Explorer that compares variants on cost, weight, CO2 and lead time. InfinitForm generates DFM-checked designs and exports parametric CAD, with an AI Co-Pilot that explains decisions in plain language.

Sources read (all three homepages, fetched 2026-11-15): drafterinc.com, cognitive-design-systems.com, infinitform.com. Only landing pages; no product docs, demos or pricing (none are listed, all say book a demo or trial). All metrics below are vendor marketing with no methodology.
Not opened: nothing blocked. The advisor's Slack framing ("solved different parts of the problem") comes from docs/third-brain-resources.md (unverified beyond that file).

## 2. Specific ideas T2S should use
1. **Review-style check report (Drafter Redliner: numbered findings against named standards).** In V4's check panel, show numbered findings, each with rule, measured value, limit, parts involved. Matches Phase 3c task 4 (structured failures) and 3e traceability panel. Same payload serves UI, CLI and MCP.
2. **Variants compared on engineering KPIs (CDS Design Explorer).** The V4 variants explorer should rank candidate layouts on mass, fill, CoM margin, energy margin and BOM cost, not only packing density. Fits Phase 3d/3e item 3 and Hartmann "multiples". Track the parameter history per variant.
3. **Decision log for traceability (CDS "decisions logged with parameter history").** Every V4 run keeps a structured event log (brief, picks, checks, changes). Feeds Phase 4 build log and the audit story.
4. **Generate, then make manufacturable (CDS, InfinitForm).** Two-step flow for the V2 BESO bracket contest: generate shape, then run a DFM pass (wall thickness, AM overhang or machining access) before the bracket counts as certified.
5. **Editable output, not a dead end (InfinitForm parametric CAD with history; CDS STEP export).** Export STEP/GLB plus the AssemblySpec JSON so the layout can be refined in a user's CAD. Maps to Phase 3c export tool and Phase 5.
6. **Design intent in, drawing out (Drafter).** Drawings for T2S: input is the certified layout plus part envelopes; output a per-part drawing sheet and an assembly drawing with units and tolerances taken from the catalog. Start with a minimal sheet (envelope dimensions, mass, mounting hole pattern) and a BOM. Compare against Drafter's level of GD&T and be explicit about what T2S does not callout.
7. **Plain-language explanation of each decision (InfinitForm Co-Pilot).** One sentence per pick or failure, math and sources on request. Fits the CLAUDE.md layered-detail rule and principle 10.
8. **Import an assembly or start fresh (InfinitForm Define step).** Brief editor should accept the user's own parts (STEP or catalog IDs) as well as a blank brief. Maps to Next product goal and 3e item 5.
9. **Positioning.** All three work on single parts or documents. None packs a multi-part assembly into a fixed envelope with a checkable proof. Landing claim "Mission brief to certified CubeSat layout in minutes" can cite this gap (principle 5), phrased as our scope, not as a claim they cannot do it.

## 3. Things to avoid
- Copying their headline numbers (95% less drafting time, 50x faster, 80% faster, 30-45% weight reduction). They are unsourced; T2S must show measured numbers from its own benchmark (Phase 1/3f).
- Black-box "AI generated" results. Our rule is LLM proposes, deterministic code certifies.
- Implying drawings are release-grade or flight-ready. Keep the concept-level label (principle 8).
- Building full GD&T or a generic generative-design engine; the overnight scope is packing, checks, brackets, BOM and basic drawings.
- Enterprise sprawl (PLM, MBSE, costing integrations, on-prem deployment). Out of scope.
- Logo walls and testimonial-style claims on screen; use a real run as proof instead.

## 4. Phases affected
- **Phase 0:** note positioning and benchmark targets (this file).
- **Phase 3a:** spec: check-report format, variant KPIs, decision log, export formats, "Inspired by" notes.
- **Phase 3c:** structured failure payloads, explain-check tool, export STEP/GLB, drawings/BOM tool.
- **Phase 3d:** variants explorer layout (KPI comparison).
- **Phase 3e:** traceability panel (item 2), variants explorer (3), brief editor with own parts (5), outputs/drawings (6).
- **Phase 3f:** compare our drawings/BOM quality against Drafter-level output, qualitatively.
- **Phase 4:** decision log as the raw material for build logs.
- **Phase 5:** parametric, editable output and DFM pass for generated parts.
- Little effect on Phases 1, 2, 6, 7.
