# 00 Orientation (Phase 0)

Written 2026-11-15 from seven code-scout reports (Builder, frontend, nesting bench, parts library, packing engine,
brackets and FEA, CLI/MCP with REST and storage). All scouts were read-only and ran no tests or servers.
Test results for Phase 0 are recorded separately in `docs/agent/evidence/phase0/` (`backend-pytest.log`,
`tests-summary.txt`). Nothing here claims a test passed.

## 1. Architecture

```
  Browser (React 19 + Vite, frontend/)         Claude Code / Desktop          Terminal
  Design tab = Builder | Pack (5 views)        MCP stdio: run_mcp.py          t2s CLI: run_cli.py, t2s.cmd
  Benchmarks step | Expert group                     |                              |
        | REST /api/* + WebSocket /ws                 +---------- client/core.py (T2S, httpx) ---+
        v                                                         | HTTP to T2S_URL (127.0.0.1:8768)
  FastAPI app  backend/src/t2s/api/  (app.py, projects.py, builder.py)  <-------------+
        |                                   |
  Builder (V3)  builder/                    Optimiser service (V2)  service/ (coordinator, worker, project)
  intake -> questions -> analysis/          optimise/ (brkga, selector, compact) -> collision/validate
  -> engine (iterate, analyse)              constraints/stage2 -> proof/certificate -> massprops
  -> recommend -> compat -> cad -> send ---> new project data/projects/builder-<name>
                                            mfg/brackets, fea/ (ccx + ngs), gd/ (SIMP/BESO), bench/
  Research (read-only, no app needed)  client/research.py
     ../t2s-nesting-bench/nesting_bench/results/*  and  ../t2s-satellite-parts/satellite_parts/catalog.csv
```

- **Builder (V3)**, `backend/src/t2s/builder/`, described in `docs/V3.md` sections 1 to 5. `intake.py` reads the
  mission statement with keyword rules (no LLM). `questions.py` holds about 40 adaptive questions with ASSUMED
  defaults. Every value carries a source (user, statement, default, derived; `model.py` SOURCES). `analysis/`
  covers orbit (two-body plus J2), lifetime, imaging (GSD), power, attitude, comms (Eb/N0), thermal, propulsion and
  structure, each returning calc records with equation, inputs and sources. `engine.analyse()` (engine.py:495)
  builds every size in `SIZES` and recommends the smallest that passes all hard checks. `recommend.py` picks one
  part per slot (filter, prefer fully published budgets, rank by sliders). `compat.py` gives four statuses:
  compatible, with assumptions, incompatible, insufficient information.
- **Builder catalog**: `builder/catalog/data/*.json`, 70 parts (adcs 14, bus 16, comms 16, imaging 10, power 14),
  sourced and dated 2026-10-25; unpublished values are null.
- **CAD**: `builder/cad.py` + `cad_worker.py` import STEP/IGES/BREP/STL/zip in an isolated OpenCASCADE subprocess
  (300 s limit, memory reserve, mm units, per-import checks). The app never downloads CAD.
- **Send**: `builder/send.py` writes a new optimiser project per send (never overwrites) with one STL per part and
  `builder.json` listing what was not packed and what the optimiser does not enforce. Endpoint
  `POST /designs/{did}/send` (api/builder.py:275) refuses sizes outside `PACKED_SIZES` (3U, 6U, 12U).
- **Packing engine (V2)** (`docs/V2.md`, `docs/PROTOCOL.md`): BRKGA/LAHC/NSGA-II over deterministic decoders (numba
  extreme-point box decoder, or height map for curved parts). Decoding is weight-independent, so raw objectives
  are cached and re-scored on slider change (`optimise/scalarize.py`). Only `collision/validate.py` may mark a layout
  VALIDATED (ladder G0 AABB to G4 exact mesh via FCL + manifold3d; separating planes accepted after float64 checks).
  Stage 1 = idealised geometry (gap 0, 5 um placement gap). Stage 2 adds a frame (2 mm walls, 8.5 mm rails), 2.2 mm
  part and 1.2 mm wall clearances, a PC/104 stack, harness keep-outs, bracket reserves (40 mm reach), a COM shift
  and assembly order (`constraints/stage2*.py`). Mass properties by exact tetrahedron integration.
- **Proof**: `proof/certificate.py` writes a version-2 JSON certificate (STL hashes, transforms, per-pair separating
  planes, statics, brackets, frame) plus markdown; `tools/check_certificate.py` (stdlib only) re-checks Lemmas 1-4.
- **Run model**: `service/coordinator.py` (3958 lines, one class) is a single writer that time-slices island
  workers, drops stale results by context id, validates every result and appends to `archive.jsonl`. It runs until
  Pause (`POST /api/run` start/pause/resume/rerun/reset) and also hosts bracket, FEA, mfg and benchmark jobs.
- **Brackets and FEA**: `mfg/rules.py` picks a mount type with an ASSUMED cost; `mfg/brackets.py` builds solids and
  checks clearance (FCL); `mfg/design.py run_mfg()` writes `mfg.json`. `gd/` fills a voxel design box (SIMP, BESO,
  rule baseline); `gd/evaluate.py` meshes it (gmsh tet10), solves with **both** CalculiX and NGSolve, and scores the
  more conservative against GEVS (68 g static, modes, random vibration, bolts, f1 >= 100 Hz). `fea/problem.py` is
  the solver-independent contract (mm, N, MPa, t/mm3, s). Only metal_am, cradle and clamp brackets are FEA-designed.
- **Frontend**: one zustand store (`frontend/src/store/store.ts`, slices dataset/physical/goals/solver/view/conn),
  REST client `src/api/rest.ts`, WebSocket client `src/api/ws.ts` (backoff 250 ms to 5 s, ping 15 s, close 4001 =
  project switched), pure reducer `src/api/protocol.ts` (VALIDATED only for current revisions), live/mock transport
  `src/api/transport.ts` with an in-browser mock `src/mock/mockBackend.ts`. 3D viewer in
  `src/components/viewport/` (react-three/fiber); 2D drawings in `src/components/drawing/`; FEA in
  `src/components/FeaView.tsx`.
- **Agent interface**: `client/mcp_server.py` (16 tools, stdio) and `client/cli.py` (`./t2s`) both call the running
  app over HTTP through `client/core.py` (`T2S`, httpx); no in-process mode. The UI uses the same REST plus `/ws`.
  `.mcp.json` runs `uv run --frozen --directory backend python run_mcp.py`.
- **Storage** is files only: `BuilderStore` (designs plus history), per-project `LayoutArchive` (`archive.jsonl`),
  bracket designs in `data/projects/<proj>/cache/items/<layout>/` (overwritten on redesign), pickled snapshots.

## 2. How to run and test

| What | Command (from repo root unless noted) |
|---|---|
| First setup | `bash setup.sh` (macOS/Linux) or `setup.cmd` |
| Start the app on :8768 | `./start.sh` or `start.cmd` |
| Backend tests | `cd backend && uv run pytest -m "not slow"` (marker `slow` in `backend/pyproject.toml`) |
| Toolchain smoke | `cd backend && uv run python tools_smoke.py` |
| Builder tests | `backend/tests/test_builder_{questions,analysis,cad,send}.py` |
| Agent interface tests | `backend/tests/test_client_{cli,core,research}.py` (5 + 9 + 9 tests) |
| Frontend dev | `cd frontend && npm run dev` (Vite :5173, proxies to 127.0.0.1:8768 or `T2S_BACKEND`; falls back to mock) |
| Frontend mock only | `cd frontend && npm run dev:mock` (or `?mock=1`) |
| Frontend unit tests | `cd frontend && npm test` (vitest, jsdom; about 190 cases in 30 files) |
| Typecheck / build | `cd frontend && npm run typecheck` / `npm run build` |
| Mock e2e | `cd frontend && npm run e2e` (Playwright :5199, SwiftShader WebGL) |
| Live e2e | `cd frontend && npx playwright test -c playwright.live.config.ts` (backend :8775, Vite :5198) |
| MCP server | `uv run --directory backend python run_mcp.py` (needs the app running) |
| CLI | `uv run --directory backend python run_cli.py status` (or `t2s.cmd`); `--json` for raw output |
| Maker CAD | `bash get-cad.sh` / `get-cad.cmd` (`--from <folder>` to copy) |
| Nesting bench (Dadmehr) | in `../t2s-nesting-bench/nesting_bench`: `python benchmark.py`, `viewer.py`, `replay.py` |
| Parts library check | in `../t2s-satellite-parts/satellite_parts`: `python check_library.py` |

The UI rules in `CLAUDE.md` also require `DO_NOT_TRACK=1 npx impeccable detect http://localhost:<port>` on the
running app before UI work counts as done.

## 3. What to reuse in V4, and what to rewrite

**Wrap (keep behind a clean Python API):**

| Module | Entry points |
|---|---|
| Builder analysis | `builder.engine.analyse(design)` -> size_u, slots, picks, checks; `engine.failures()` |
| Compatibility | `builder.compat.check_design(d)` (four statuses; unpublished is never "compatible") |
| Provenance | `builder/model.py` SOURCES (user / statement / default / derived, with reason) |
| Catalog | `builder.catalog.components()`, `by_id()`, `validate()` as the gate for new parts |
| CAD import | `builder.cad.CadStore`, `safe_extract`, `occ_convert`, `pick_model` |
| Hand-off to packer | `builder.send.send(design, analysis, cad_store)`; the `builder.json` contract |
| Fit proof (reuse unchanged) | `Validator(geoms).validate(poses, StageSpec)` -> `ValidationReport`; `build_certificate(...)`, `proof_markdown(cert, report, metrics)`; external `python tools/check_certificate.py cert.json <stl dir>` |
| Check rules as data | `constraints/stage2.py`: `stage2_spec(Stage2Config)` -> `StageSpec` (clearances, rails, harness, PC/104, bracket reserves) |
| Decoding and re-scoring | `BoxDecoder.decode`, `best_fit_all_orientations`; `objectives/metrics.py` `layout_metrics`, `raw_objectives`; `optimise/scalarize.py` |
| Mass properties | `massprops/core.py`: `integrate`, `principal`, `misalignment_deg`; `physics/assembly.py` (COM, inertia, `com_box_check`) |
| Algorithm choice | `optimise/selector.py`: `select_algorithm(stage, sliders, part_stats, mode)` -> `AlgorithmChoice` with reasons (a ready "why") |
| Run lifecycle | drive over HTTP, not by import: `POST /api/run {action}`, settings, `GET /api/layouts[/{lid}]`, `/final`, `/proof`, `/api/pareto`, `/api/export/{lid}` |
| Brackets (pre-screen) | `mfg/rules.py` `choose_mount` and cost model; `mfg/brackets.py` `simple_bracket`, `am_bracket`, `v2_bracket`, `clearance_ok` |
| FEA (verification step) | `fea/problem.py` `FeaProblem`/`FeaResult`; `fea.ccx.solve` and `fea.ngs.solve` (cross-checked, ~0.001 % stress agreement) |
| Bracket pass/fail | `gd.evaluate.evaluate(dom, gen, solvers=("ccx","ngs"), ...)` -> `Evaluation` (`passed`, `reason`, margins, `governing`, JSON-ready `summary()`); `gd/environment.py` (GEVS, cited), `materials.py`, `bolts.py` |
| Long-job pattern | `gd.design.design_job(snapshot_pkl, out_dir)` with progress.json (queued/running/done, ETA); `gd/contest.py` `_save` as a run-record template |
| Agent client | `client/core.py` `T2S` (extend it as the one shared client), its summary helpers (`_check`, `_layout`, `_progress`, `_left_out`), `mcp_server.py` `_do()` and READ/EDIT annotations |
| Research data | `client/research.py`: `nesting_benchmark()`, `search_parts()`, `part()` (errors list the valid values) |

Frontend pieces worth keeping: `protocol.ts` (pure, property-tested) and the `ws.ts`/`transport.ts` split; the
zustand slice split (physical and goal edits never touch each other, test T-UI4); the mock backend and fixtures;
`DualViewport`, `ThumbGrid`, the marker/label layer and `cadMouse.ts`; the status vocabulary (VALIDATED, VALIDATED
FOR PREVIOUS INPUTS, STALE, UNVERIFIED; meets / not met / cannot compute) from `PRODUCT.md`; tokens from `DESIGN.md`.

**Rewrite freely:** the app shell and tab list (App.tsx already folds Pack into five views plus an Expert group;
V4 can go further), the API layer, the run/event model (keep the coordinator behind HTTP rather than splitting it now), the brief flow (V3 questions become a way to write a brief),
and the agent loop, which does not exist yet (`LIMITATIONS.md`).

**Do not port without a decision:** Dadmehr's `algorithms.py` packers. No license file was found in the bench repo,
and he owns the code and its style rules (`nesting_bench/CLAUDE.md`). T2S reads the bench in place today.

## 4. Agent interface inventory

All tools go through `client/core.py`. Errors: an unreachable app raises `T2SError("The app is not running at
<url>. Start it with ./start.sh ...")`; an HTTP status of 400 or more raises `T2SError` with the API's `detail`
text. MCP wraps it as `ToolError(str(exc))`, which is plain text. The CLI prints `t2s: <message>` to stderr and
exits 1. Tools carry `readOnlyHint` annotations (READ or EDIT). There are no MCP resources or prompts; the rules
live in the server's `INSTRUCTIONS` string.

| MCP tool | CLI | Purpose | Kind |
|---|---|---|---|
| `app_status` | `status` | current project, size, envelope, search state | read |
| `list_designs` | `designs` | saved Builder designs | read |
| `start_design` | `design new` | new design from a mission statement | edit |
| `answer_question` | `design answer` | answer one question (or mark unknown) | edit |
| `accept_defaults` | `design defaults` | answer open questions with defaults | edit |
| `get_requirements` | `design reqs` | requirements so far and next question | read |
| `get_design` | `design show` | size, orbit, picks, checks; `detail` = checks, calcs, trade, slot:<id> | read |
| `search_catalog` | `catalog` | search the 70-part Builder catalog | read |
| `get_component` | `component` | one catalog part in full | read |
| `choose_part` | `design choose` | put a part in a slot; returns the design again | edit |
| `send_to_layout` | `send` | send to the optimiser as a new project; refused with reason if a part cannot fit | edit |
| `run_layout` | `run` | blocks, polling `/api/health` every 2 s; pauses and returns the best layout (300 s search cap plus up to 600 s for part analysis; httpx 120 s per request; no progress, cancel or job id) | edit |
| `get_layout` | `layout` | status, algorithm, metrics, score, violations | read |
| `query_nesting_benchmark` | `nesting` | Dadmehr's packer benchmark, with 99% CIs | read, no app |
| `search_parts_library` | `library search` | 436-part library (`max_mass_g`, `fits_within_mm`) | read, no app |
| `get_library_part` | `library show` | one library part in full | read, no app |

`send_to_layout` always passes `switch=True` (the browser reloads). Layout tools act on the app's one global
project (no project id), so parallel or batch runs are unsafe. **REST serves, but no tool wraps:** layout `/final`
(409) and `/proof[/download]`, `/bom`, `/api/export/{id}?kind=json|csv|report_md|report_html|stl_zip`, `/api/mfg`,
`/design-brackets`, `/api/items/{iid}/fea`, `/api/cad/package/{lid}`, `/api/selector`, `/api/pareto`, `/api/bench`,
`/api/projects`, `PUT /api/settings`, `POST`/`PATCH /api/parts`. `/ws` is UI-only. `docs/api-contract.md` has no schemas.

**Gaps against plan Phase 3c:**
- No brief format, so no "validate a brief" tool (Phase 1 creates the format).
- No "certify a layout" tool; `get_layout` returns status and `engineering_violations`, while `/proof` and `/final`
  are not wrapped. No bracket or FEA tool at all.
- No agent-drivable part upload (STL only in REST; STEP/IGES only via Builder CAD import tied to catalog parts).
- No "propose a layout" with agent-given poses, no variants or compare, no hardware, BOM, drawings, build log,
  custom part or STEP/GLB export tools (REST serves some of this, listed above).
- "Explain a check" is partial: `get_design detail=checks|calcs` covers Builder checks, not layout violations with
  measured value, limit, parts and hint.
- Failures are free text, not the structured `{check, parts, overlap_mm3, hint}` payload 3c asks for. No MCP
  resources (catalog, brief schema, check rules) and no prompt template.
- Units are mixed: `search_catalog` returns `mass_kg`, the library `mass_g`; `answer_question.value` is `Any` and
  `get_design.detail` a free string, not an enum.
- Tests: one list-tools/error MCP test and about 8 core cases; no `run()` loop test, no end-to-end MCP test.
- No log of tool calls or agent sessions anywhere (`data/runs` holds only bench_tab, default, e2e_live).
- Every app tool needs the app running at `T2S_URL`; only the research tools work offline.

## 5. Gaps and risks

- **No LLM key and no agent loop** (`LIMITATIONS.md`). Phase 1 iterations, model and token cost, and all of Phase
  2, depend on a key and a harness that loops over the MCP tools.
- **Hand-off limits**: `send.py:49` lists what the optimiser does not enforce (external hardware, fields of view,
  CoM at geometry centre, simplified shapes, connectors and harness, thermal paths). V4 must show these.
- **ASSUMED constants** in analysis (C_D 2.2, data margin 1.2, 30% DoD, 20% power margin, residual dipole
  0.01 A·m², emissivity and absorptivity). They must never be presented as verified.
- **Sizing is rule-based**, fixed slot list (`recommend.py` SLOTS), not a joint optimisation. Do not call it optimal.
- **Two catalogs, two schemas**: Builder in kg with its own fields; library in g with flat records. Library parts
  cannot fill a Builder slot without an adapter.
- **Library data quality**: `SCHEMA.md` does not match the JSON; `README.md` says 406 parts and about 60 vendors;
  155 records carry `mass_note`, 76 `dimensions_note`; 70 records are `source.type = unverified`.
- **Bench coverage holes**: `genetic_box` has no large-pool results; `dblf_24` has only 18 trial rows at k=30 and
  no summary; `grasp_ems` has no order-study rows. `leaderboard.csv` mixes n=100 search runs with n=300 fast runs
  and does not flag ties, so check overlapping CIs before quoting a winner.
- **Frontend test gaps**: no eslint, no `@axe-core/playwright`, no scene-graph or screenshot regression tests.
- **Mock drift**: `mockBackend.ts` (880 lines) must mirror the live API; only the 7 live e2e tests check it.
- **Expert flag** lives in localStorage and as `?expert=1` on some Builder endpoints; server and client must agree.
- **Catalog CATEGORIES** includes `thermal` with no parts (harmless).
- **Coordinator is hard to wrap**: one 3958-line class mixing packing, brackets, FEA, mfg and benchmarks. Wrap it
  over HTTP. The search never stops by itself, so V4 needs its own time/budget cap and a stale-result guard.
- **The proof is geometry only**: no launch loads, thermal, power or pointing; simple brackets are not
  strength-checked (`docs/V2.md` section 11); the one-piece bracket distance is numeric, not proven.
- **More ASSUMED values**: Stage 2 rod size, stack reserve, harness, bracket reach; AlSi10Mg values, M3 bolts,
  build volume, bracket cost (relative, not a quote); selector thresholds without benchmark evidence (Stage 2
  always picks `hybrid_box`). Concept-level only.
- **No bracket/FEA run records**: contest results, progress.json and designs are overwritten. Phase 6: append a
  record (inputs hash, environment, material, generator, `Evaluation.summary()`, seconds, versions) per evaluation.
- **FEA is slow and fragile**: minutes per bracket (up to 1100 s per contest solve), so agent tools need async
  jobs. pyMOTO PardisoError at low volume fractions, a pytopo3d degenerate-tet failure, a thin winner P1 yield margin
  (+0.09); `ccx` was not on PATH for the scout, so CalculiX tests may skip until setup runs.
- **build123d** may lack wheels for the backend's Python 3.14 (`LIMITATIONS.md`), which affects Phase 5.

## 6. Where the plan's assumptions are wrong

| Plan says | Evidence |
|---|---|
| Nesting bench has "17 packers, ~46,700 packings" (Context) | `nesting_bench/algorithms.py:1315` BENCHMARK_ALGORITHMS has 19 packers (20 entries in ALGORITHMS with picture-only `random_scatter`). Large-pool summaries cover 18 at k=10/20 and 17 at k=30. `trials_*.csv` hold 120,018 benchmark rows (plus 32,362 verification, 39,141 order study). No file gives ~46,700. The MCP text says 18. |
| "Part order barely matters; largest-first is as good as anything" | `results/order_findings.md`: true among fixed orders (within about 0.003 of the best fixed order for 14 of 15 packers). But best-of-20 random orders beat the default for `skyline_3d` (+0.037, 99% CI 0.026 to 0.048), `box_bottom_left` (+0.016), `wall_building`, `heightfield_drop`, `simulated_annealing` (about +0.015). |
| Parts DB: "843 parts from 162 vendors, 523 fully verified" (plan lines 111 and 178) | `find satellite_parts -name part.json \| wc -l` = 436; `catalog.csv` 436 rows; 95 vendor strings; no "verified" field. `source.type`: datasheet 243, standard 80, derived 43, unverified 70. `needs_verification.csv` 230 rows. Closest to "verified" is datasheet + standard = 323. |
| "Reuse ... parts catalog (consider Daniel's 843-part catalog as the source)" | The library and the Builder catalog are separate (`research.py` says library parts cannot go in a Builder slot); units and schema differ. An adapter is needed. |
| "Daniel's branches" | Branches, the MCP text and `research.py` say Dadmehr. Same person and repos. |
| V3 sizes "every size from 1U to 12U" (`docs/V3.md` section 1) | `analysis/structure.py:20` `SIZES = (1, 1.5, 2, 3, 6, 12)`; 4U and 8U are not designed. |
| Phase 1 "simple 1U/3U with catalog parts" briefs, run end to end on V3 | `structure.py:21` `PACKED_SIZES` and `send.py:32` allow only 3U, 6U, 12U to pack. A 1U, 1.5U or 2U design raises `SendError`. 1U briefs can be sized but not packed on V3. |
| "LLM proposes; deterministic code checks" | V3 has no LLM in the loop (`PRODUCT.md`; `intake.py` is keyword rules). Claude drives it only from outside over MCP. |
| Bench worktree is a T2S checkout | `../t2s-nesting-bench` (branch `dadmehr_nesting_benchmarking`, HEAD de5127d) holds `nesting_bench/`, `datasets/`, `notes/`, not a full T2S tree. |
| BESO bracket contest | `gd/contest.py`: 4 generative entrants (rule baseline, pyMOTO SIMP, pytopo3d SIMP, BESO+CalculiX) plus block and sheet references on 3 problems. Winner is pytopo3d SIMP (3/3 passed, 68.3 g); BESO is 2nd. `docs/V2-GD-CONTEST.md` is generated from `data/gd_contest/results.json` (2026-10-23). |
| FEA "with CalculiX + NGSolve" | Both solve every design and margins use the more conservative one; they are a cross-check, not alternatives. |
| Brackets are "simple and metal AM" | Also cradle, tube clamp, machined block, sheet Z, spacer, standoff. Only metal_am, cradle and clamp are FEA-designed (`DESIGNED_KINDS`). |
| Runs and events are logged | Nothing logs runs, events or tool calls. Storage is `BuilderStore`, `archive.jsonl` (layouts), and latest-state bracket files. |
| Stage 1 is an engineering check; the proof is a document | Stage 1 is idealised geometry (clearance 0, 5 um gap). The proof is a JSON certificate (`CERT_VERSION` 2) plus markdown, checked by `tools/check_certificate.py`. |
| One run function | A run is a long-lived coordinator and worker session driven by `POST /api/run` actions until Pause. |
| CLI, MCP and UI "call the same backend functions" | They share the HTTP API, not in-process functions; the app must be running. |
| Sandboxing and time limits for agent work | No sandbox exists; the only limit is `run_layout`'s 300 s cap. |
| Brief with "the user's own parts (STL/STEP)" | No brief schema; REST takes STL only (`POST /api/parts`); STEP/IGES only via Builder CAD import. |
| Memory note: Benchmarks tab still pending | It already exists: `App.tsx` step `bench`, `tabs/Benchmarks.tsx`, `/api/bench/*`. It is not Dadmehr's nesting benchmark. |

Confirmed as stated: V3 on port 8768 (`vite.config.ts` proxy, `transport.ts` wsUrl, `start.sh`); the React
frontend in `frontend/`; the Python backend in `backend/src/t2s`; V2 packs 3U, 6U and 12U.

## 7. Resource ideas most relevant to V4

- **Two-number reporting and the hard gate**: report "fully certified" apart from "constraints met (%)", and rank
  only certified variants by fill. Run each brief 3 times. (`resources/ple-benchmark.md`)
- **Structured verifier feedback**: failed checks return rule, measured value, limit, parts and a hint, and Phase 2
  compares this against plain text. It fills the main gap in section 4. (`resources/ple-benchmark.md`,
  `resources/example-companies.md` item 1)
- **Multiples by default**: each brief yields candidates across packers, seeds and 3U/6U/12U, compared in the
  default view; also compare 2 or 3 tool designs. (`resources/hartmann-systems-paper.md` items 1 and 3,
  `resources/ntop.md`)
- **Run log as the event schema**: a versioned `t2s-run/1` JSON with fixed stages, evidence per step, and an
  "open items" stage that is always shown. (`resources/gripper-build-log.md` items 1, 2 and 5)
- **Evidence before claims**: every "pass" carries rule, value, limit and run id; TDD the shared API, starting with
  the end-to-end MCP test. (`resources/superpowers.md`)
- **Click a part or check to see why**: the 3D model highlights the parts involved, and a short "7/9 checks"
  readout sits beside the "not checked yet" list. (`resources/arduino-learning-site.md` items 2 and 4)
- **Pre-kernel parameter gate and geometry tests** for generated parts (volume, bounding box, wall, watertight).
  (`resources/cad-as-code.md` items 1 and 3)
- **Audit V3 before V4** and run the detector on the running app; avoid live mode and `hooks on`.
  (`resources/impeccable.md`)
