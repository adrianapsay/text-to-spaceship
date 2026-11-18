# V3 compute in V4 (started 2026-11-17)

Written before the work so it survives a context summary or a reboot. Branch `t2s/v4-pipeline` (worktree
`.worktrees/v4-pipeline`). Nothing is pushed.

## Adrian's words

"what does v3 do that v4 doesn't have? i want to maintain the transparency and cleanliness of v4 but maybe use some
of the compute and verifiers that v3 has" — then, after the comparison: "let's do all of these things then".

Earlier the same evening: "users want verifiable actions by knowing the algorithms/software that it's using. i know we
mentioned integrating fusion as a verifier, but we should also probably have open-source software too? kind of like
our v3".

## The rule

V3's compute comes in; V3's screens do not. Each capability enters V4 the way the pipeline already works:

1. **A tool with a typed contract**, the same answer over MCP, the CLI and REST. Long jobs run in the background like
   packing and report progress.
2. **Rows in a pipeline stage**: status (icon and word), one sentence, value against limit. One click deeper: how it
   is checked (method, software, open source or not), sources, assumptions. No new tabs, sliders or panels.
3. **On the model when the result is spatial** (designed brackets on their parts). Stress colours only on request.

## Work, in order

1. **Brackets designed and checked (V3 `gd.design.design_job`).** Topology-optimised metal-AM brackets, machined
   cradles and clamp bands inside each reserved box; CalculiX 2.23 and NGSolve on the same mesh (the worse result
   counts); launch environment GEVS by default; bolts; mass, first natural frequency, margins. Then the whole
   satellite's first natural frequency (`gd.layouts.frame_check_job` / `gd.frame_eval`). Feeds Verification ›
   Structure and vibration, and Build › What to make. First a timed test on one finished V4 layout
   (run-20261117-030337-904d, v4-s1), one bracket at a time (no heavy parallel jobs).
2. **Constraint attribution (V3 `constraints.attribution`)**: which rule costs the most length, by re-running the
   search with each rule relaxed. Feeds Layout as "what limits this layout".
3. **Makers' CAD (V3 `builder.maker_cad` / `builder.cad`)**: real shapes instead of boxes where the maker publishes
   CAD, each fetched file checked by SHA-256; every part labelled real CAD or a simplified box.
4. **Fusion 360 export package (V3 `report.build`)**: placed STLs and the package, prepared only (no Fusion API call).
   Feeds Build › What to make / How to assemble.
5. **"How it's checked" on every pipeline check** (method, software and version, open source or not) and
   `docs/VERIFIERS.md` listing every verifier.
6. **The three demos** (team ~3 min with captions; 1 min general; the agent conversation per stage), from one new
   recorded run. Brief: `docs/agent/live/DEMO-MINUTE-BRIEF.md` for the capture rules.

## Standing rules

- Real runs only; never fake an agent or a result. Never call a design flight-ready.
- Never touch port 8769 or processes not started here; demo servers on 8831+.
- No heavy parallel jobs: one bracket at a time unless measured safe.
- Transcript and team names stay out of git (public repo). Don't push.
- UI changes follow CLAUDE.md (Impeccable, PRODUCT.md, DESIGN.md) and are checked in the running app.

## Progress

- **Structure (step 1), server side done.** `check_structure` (MCP, CLI `t2s4 structure`, REST
  `/api/v4/runs/{id}/structure`): rebuilds the layout's records, poses and V3 mounts from the run folder, designs any
  metal-AM / cradle / clamp bracket with V3's `design_job` in a fresh V3-only process, then V3's whole-satellite check;
  plus a screw hand check (V3's `gd.bolts` capacities). Stored as `structure-<env>.json` beside the layout, keyed by
  the geometry hash. Run-20261117-030337-904d v4-s1 (6U): f1 113.1 Hz (GEVS guidance 100 Hz), frame MS 6.26 (static),
  mounts MS 4.40 (random limit, mounts estimated as blocks), screws MS 5.75 (XACT-15, bearing); 55 s, 1.9 GB peak.
- Findings: (a) V3's 2 GB free-memory reserve refused the 6U check on this Mac (psutil counts 2.8 GB available while
  macOS says 41 % free); the job sets `T2S_MEM_RESERVE_MB=1000` in its own process. (b) At V4's default bracket
  budget V3 never chooses a metal-AM bracket: direct mounts (≤ 3 mm), machined spacer blocks (≤ ~12 mm), sheet-metal
  Z-brackets beyond; only metal-AM, cradles and clamps are designed. 82 of 88 stored parts are direct. (c) Gmsh
  segfaulted when V3's bracket design ran inside the V4 engine process; in a fresh V3-only process the same bracket
  designs in 13 s (baseline generator), so V4 runs it as a subprocess.
- **Fit proof bug fixed.** V4 never passed the mounts to `build_certificate`, so `tools/check_certificate.py` failed
  `every_part_held` and `exemptions_follow_rules` on every CubeSat certificate (only the custom-container one was ever
  checked). The worker now passes `mfg.brackets.cert_entry` per mount; re-certified v4-s1 passes all 13 lemmas. Older
  stored certificates still lack the list.
- **Attribution (step 2), server side done** (`attribute_constraints`, CLI `t2s4 limits`, REST `/limits`); Layout ›
  What limits the layout. Not yet timed on a real run.
- **Fusion package (step 4), server side done** (`export_package`, CLI `t2s4 export`): placed and canonical STLs, the
  original STLs, mounts, assembly.json, certificate + proof + checker, V3's draft import script, README. The
  packaged checker passes on a fresh certificate.
- **How it's checked (step 5), server side done:** `checked_by` on pipeline items (dropped from the MCP summary for
  size), `t2s_v4/verifiers.py`, `docs/VERIFIERS.md` generated by `t2s4 verifiers`.
- **UI:** the stage sheet shows How it's checked (method, software table with licence, reference); the live view
  re-reads the stages when check_structure or attribute_constraints starts or ends, and every 4 s while one runs.
  Checked at 1440 and 390 px, both themes, no console errors, no sideways scroll.
- **Attribution timed:** 50 s on the 6U run; the 3 mm mounting layer costs 20.6 mm, clearances 3.4 mm.
- **SIMP on this Mac:** V3's PyTopo3D topology optimiser segfaults (exit 139) even in a V3-only process; V4 falls
  back to V3's rule-based bracket shape and says so on the bracket. Not reached at V4's default bracket budget.
- **Makers' CAD (step 3):** V3's get_cad fetching and importing the 14 recorded files into the worktree's
  data/builder/cad (gitignored); V4's parts pick them up automatically (engine/parts.part_stl).
- Demos: see PIPELINE-DEMOS-BRIEF.md.
