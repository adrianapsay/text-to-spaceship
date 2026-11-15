# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

**Primary: the capstone team.** Engineers on a mixed EECS and MechE team who use the app to design and pack a
CubeSat. Each is an expert in one field and a newcomer in the others: the MechE reading a link budget, the EECS
engineer reading a bracket's FEA. They work in it repeatedly, at a desk, alongside CAD and their own notes.

**Secondary: a beginner with a mission idea.** Someone with no spacecraft background who states a mission ("I want to
build a satellite that photographs California from orbit"), answers or says "I don't know" to adaptive questions, and
gets a preliminary design. Every screen the team uses must stay understandable to this person too.

## Product Purpose

Text-to-Spaceship takes a CubeSat from a mission idea to an engineering-informed, packed preliminary design:

1. **CubeSat Builder (V3):** mission questions → requirements with sources → orbit, size and real commercial parts →
   analyses with traceable equations → compatibility checks → trade study → summary → sent to the optimiser.
2. **Packing optimiser (V1/V2):** any STL parts, analysed and classified, packed into the 1U–12U envelope by several
   search algorithms, every reported layout certified on the exact meshes, then brackets, FEA, BOM and drawings.

Success means the team trusts its numbers enough to make real design decisions with it, and the interface becomes
much more intuitive, clean and easy to understand **without losing what the tool is for**: the engineering content,
its precision and its honesty stay; the noise goes.

## Positioning

- **Certified, not just optimised.** Only a strict checker on the exact meshes can mark a layout valid, and every fit
  comes with an independently checkable proof. Unchecked layouts are shown only as UNVERIFIED.
- **Traceable from idea to geometry.** Every requirement, part value and analysis result says where it came from
  (You, From your description, Default (ASSUMED), Derived, a maker's datasheet with link and access date).
- **Real parts, real CAD.** About 70 published commercial parts, the makers' own CAD for 14 of them, and unpublished
  values stated as "not published", never filled in.
- **No language model in the loop.** The mission statement is read by keyword rules; the analyses are explicit
  physics with cited models.

## Operating Context

- A local web app (Python backend, React / three.js front end) served on 127.0.0.1. V1 (8765), V2 (8766) and V3 (8768)
  can run side by side. It runs on Windows, Apple-silicon Macs, Linux and GitHub Codespaces; setup keeps everything
  inside the repository folder.
- Inputs: STL files (drag and drop, Add parts, or `--add`) with a unit confirmation; Builder designs saved as
  versioned JSON under `data/builder`; optimiser projects under `data/projects`.
- Outputs: Markdown design summary, Markdown / HTML reports, placed-STL ZIP, saved STL of the designed assembly,
  BOM and drawings, a Fusion 360 export package (prepared only; the app never calls Fusion 360).
- Long-running work: searches run until paused, results stream in, Size Study runs for up to hours, FEA solves take
  real time. Sliders and edits recompute live.
- Builder sections: Mission Setup, Recommended Architecture, Component Catalog, 3D Preview, Engineering Analysis,
  Trade Study, Design Summary, Send to Optimization. Pack and verify has five views: Layout; Checks (centre of mass,
  inertia, engineering constraints); Hardware (BOM, mounting hardware and brackets with FEA, manufacturable design);
  Drawings; Export (layouts, reports, the Fusion 360 package). Expert adds Optimization, Explain, Algorithm
  Comparison, Size Study and Benchmarks; Claude (MCP) and the CLI answer those questions too.

## Capabilities and Constraints

- **Runs locally, no cloud services or accounts.** Makers' CAD is fetched only with approval and checked against
  recorded hashes.
- **Stale results are never shown as current.** Until a new analysis or layout arrives, the old one is dimmed and
  labelled with the inputs or design version it describes (e.g. VALIDATED FOR PREVIOUS INPUTS).
- **Result kinds keep their names:** Stage 1 IDEALIZED, Stage 2 ENGINEERING-CONSTRAINED, MANUFACTURABLE DESIGN.
- **Check states keep their words:** meets / not met / cannot compute; compatible / with assumptions / insufficient
  information / incompatible; VALID / UNVERIFIED / STALE.
- **Domain terms stay on screen** (ground sample distance, sun-synchronous orbit, energy margin, centre of mass,
  CDS box, PC/104, depth of discharge), explained by tooltips, never replaced by them.
- **Fidelity is stated:** analyses are conceptual or preliminary; Stage 2's frame is ASSUMED; bracket costs are a
  relative concept, not a quote.
- Expert mode exposes advanced questions and keeps the working of every analysis open.

## Brand Commitments

- Name: **TEXT-TO-SPACESHIP** (written in capitals in the docs). MIT licence © 2026 Sebastian Shunda.
- **Honesty labels are binding and must stay visible:** ASSUMED, "Conceptual design only", "not flight-qualified",
  "not published", "quote required", "FUSION 360 VALIDATION: NOT CONFIGURED". The app never calls a design
  flight-ready.
- **Sources on every value.** No number appears without its origin one step away.
- Voice (observed in the docs, not separately confirmed): plain, precise sentences; units always given; limits and
  failures stated rather than hidden.

## Evidence on Hand

- The California demonstration (design `D-20261026-efdc79`), with screenshots in `docs/images/`
  (`v3-california-12u-architecture.jpg`, `v3-california-12u-preview.jpg`, `v3-california-12u-optimiser.jpg`).
- Measured results and test runs: `docs/STATUS.md`, `docs/FINAL-REPORT.md`, `docs/benchmarks/` (1,480 benchmark runs),
  `docs/V2-GD-CONTEST.md`.
- The 19-part STL test set (`data/`), the 70-part component catalog, 14 makers' CAD files (fetched, not committed).
- **Absent, and not to be fabricated:** flight heritage or flight qualification, Fusion 360 validation results,
  firm prices for "quote required" parts, user testimonials, external adoption.

## Product Principles

1. **Simplify the usage, never the meaning.** Hide the machinery (iterations, solvers, ranking) behind a result and a
   short "why"; keep the real concepts, terms and units.
2. **Answer first, then one plain sentence, then the math and sources on request.**
3. **Trust is the product.** Sources, assumptions, fidelity and status are never dropped to make a screen cleaner.
4. **Clear at a glance to someone outside the specialty,** whether that is a teammate from the other discipline or a
   beginner.
5. **Live and current.** Inputs recompute immediately; nothing stale passes for current.
