# V4

V4 turns a mission brief into a certified CubeSat layout, or a certified layout in any plain rectangular box the brief
gives (a custom container, section below). The decisions behind it are in
`docs/agent/03-v4-spec.md`. V4 imports `backend/src/t2s` read-only and never touches V3's `backend/`, `frontend/` or
`data/`. It writes only under `v4/data/` (gitignored).

Everything V4 produces is a conceptual design. It is not flight-qualified.

Another team's agent can use V4 from its own project: `bash tools/setup-v4.sh` sets it up inside this repository, and
[docs/USE-FROM-YOUR-AGENT.md](../docs/USE-FROM-YOUR-AGENT.md) says how to add the MCP server and what to ask.

Inspired by (details in `docs/agent/resources/`): PLE's hard gate for certify, Hartmann's run records and multiples
for runs and variant sets, the gripper build log for `generate_build_log`, CAD as Code for `generate_part`, nTop for
drawing uncertified variants differently, and Impeccable for the UI audit.

## Run a brief

```sh
. tools/env.sh                       # or the main checkout's tools/env.sh from a worktree
v4/t2s4 run benchmarks/briefs/simple-3u-amateur-relay.json          # add --json for the raw output
v4/t2s4 compare <run_id>             # also: get-run, certify, explain, bom, generate, propose, validate
v4/t2s4 run benchmarks/briefs/custom-container-uav-avionics-bay.json # a custom container brief
v4/t2s4 run benchmarks/briefs/simple-3u-amateur-relay.json --container 600x400x300 --container-name "Lab case"
```

`run` validates the brief, starts a run (V1 and V4 packers x seeds 1 to 3 at the brief's size, 2000 box-decode
equivalents each, 120 s wall-time guard per variant), follows its events until it is done, then prints the ranked
variants. It exits 0 when the run finished, whatever the verdict ("No certified layout" is an answer), 1 for an error
payload, 2 for an invalid brief and 3 for a brief V4 cannot run yet. Runs land in `v4/data/runs/<run_id>/`
(`T2S_V4_DATA` moves it). `T2S_V4_WORKERS` sets the pool size (0 runs jobs inline).

## Packers

V4 runs seven of V3's packers through `bench/variants.run_variant`, each with the same step recording, live lines and
certification: the Builder (V1, constructive multistart) and the Search (V4, BRKGA plus local search) by default, and
the Breeder (V2, BRKGA), Climber (V3, LAHC), Relay (V5, full hybrid), Parallel (V6, independent portfolio) and
Trade-off (V9, NSGA-II) packers on request (`start_run`'s or `generate_variants`'
`packers`, `t2s4 run --packers V1,V9`). V5m and V7 need V3's height-map decoder, which V3 builds only for Stage 1
problems, and CP-SAT solves a single-box proxy, so V4 cannot run them. `t2s4 packers [--run ID]` (MCP `list_packers`
and resource `t2s-v4://packers`, REST `GET /api/v4/packers`) lists every packer with how it works, what it is good
and bad at and its benchmark evidence, each number with its source (`server/t2s_v4/packers.py`): V3's benchmark,
V4's brief benchmark, and Dadmehr's nesting benchmark as context only. Only the certifier certifies, whichever packer
made the layout. People and agents read the plain names (`server/t2s_v4/names.py`, `src/model.ts` PACKER_KIND);
the id and the algorithm are one step away. The MCP tool answers a summary, one line per packer (about 6,000
characters; `packer` gives one in full), as `get_steps` does; REST and the CLI give the whole catalog.

Why V1 and V4 by default is not written down anywhere (searched: the git history of `DEFAULT_PACKERS`, the V4 spec,
the parity note, PROGRESS.md, the execution plan, STATUS.md). `list_packers` says so and gives the reason the evidence
supports, marked as inferred: of the four packers V3 benchmarked inside a CubeSat frame (instance I2), V4 had the
lowest median score, not told apart from the hybrid V5 by the pairwise test (inconclusive), and V5 had failed its
adoption rule; V9 ranks best overall but was never
run in a frame; V1 is the plain baseline that shows what the search adds. People read that reason in plain words
("the Search scored best of the four inside a frame, by a margin too small to call"); the medians, their middle halves
and the pairwise test are `default_reason.numbers`, one click away in the trail and the explorer.

Which packers to run (`server/t2s_v4/guidance.py`; MCP `recommend_packers`, `t2s4 packers recommend <brief> | --run
ID`, REST `POST /api/v4/packers/recommend`). Deterministic rules over the catalog and the brief's features, no
language model: the default pair with one plain reason sentence for the agent's `reason`; a goal the user named
(quick, thorough at 5,000 evaluations with the packers that did best for this kind of problem, or compare every
packer); the Builder alone for one part; and `ask`, at most one goal-level question per session, only when the answer
changes the result (a custom box, the user's own shapes or more than 19 parts; more than 8 parts, quick or thorough,
because a longer search still paid off there in V3's curves; a failed run whose failures depend on the layout). A
failure no layout can fix gets neither a plan nor a question. Every evidence item names its source and carries its
numbers; the answer stays under 6,000 characters. The live view shows "Which packers, and what they do" under the
agent's reason on start_run and generate_variants.

Timing, measured 2026-11-16 (2,000 evaluations per variant, one process per brief, seed 1, warm numba cache) on an
8-core laptop whose load average stayed between 23 and 41 from other programs, so these are noisy upper bounds, not
benchmarks. `simple-3u-amateur-relay` (3 packed parts): every packer 0.1 to 3.3 s. `tight-fit-3u-wide-swath-imager`
(9 parts): V1 1.6 s, V6 8.8 s, V5 8.9 s, V4 10 s, V2 44 s, V3 61 s, V9 439 s. `user-parts-6u-hex-sensor-imager` (7
parts, run at the same time as the other): V1 1.3 s, V9 13 s, V2 120 s, V3 132 s, V6 162 s, V4 195 s, V5 344 s. Under
that load any packer, the default V4 included, can pass the 120 s wall-time guard and is then recorded `timed_out`,
never certified; raise `wall_limit_s` (at most 600) for the slower ones on a busy machine. A cold numba cache adds a
one-off compile (150 s under that load) to the first variant of a fresh checkout.

## Live view, packing story and Run screen (`v4/frontend`)

Vite, React and react-three-fiber. There is no text box: people design from their own agent (the t2s-v4 MCP server)
or the `t2s4` CLI, and the browser watches. No query opens the **live view** (`src/LiveScreen.tsx`, data in
`src/activity.ts`, the stage in `src/liveScene.ts`): it follows `GET /api/v4/activity` (`t2s-activity/1`), pins the
newest run, and while it packs draws the packer's best layout so far from
`GET /runs/{id}/variants/{vid}/live` (`t2s-live-steps/1`), the part that just moved outlined, with a status line, the
agent's call and its reason in its own words as code, and a strip of the conversation (one tile per call or layout,
get_run polls collapsed) under a time axis of who acted. Browser requests send `X-T2S-Client: browser`. With no
activity it waits for the agent and shows how to connect. `?mock` replays a sample conversation in the browser
(`src/liveMock.ts`, the recorded steps fixture), `?mock=waiting` stays waiting, `?mock=<s>&mock_hold` holds the
clock; `node e2e/shoot-live-view.mjs <base> <out>` takes its screenshots. `?run=<run_id>` of a run still packing
opens the live view pinned to it; of a finished run, the **packing story** (`src/StoryScreen.tsx`, rules in
`src/story.ts`): eight steps on the paper system (DESIGN.md, `docs/agent/04-story-design.md`), the brief, the design
space, the parts, placing, the search, the variants, the checks and the result, each a model state with at most four
callouts. `&step=N&frame=K` points at one step and recorded frame; arrows change step, space plays. Steps 4 and 5 read
`GET /runs/{id}/variants/{vid}/steps` (`t2s-steps/1`, recorded by the packer while it ran) and replay it: parts go in
in the decoder's order, then each better layout the search found, labelled by its recorded frame ("improvement 4 of
11"). Without recorded steps (a proposed layout, a variant packed before steps were recorded) they say so and show the
final layout. Step 8 writes the run record (`generate_build_log`) and links to it, served read-only at
`GET /api/v4/files/buildlogs/<run_id>/index.html` next to the run files it links to (`/api/v4/files/runs/...`).
`&packers` opens the **packer explorer** (`src/PackersScreen.tsx`, rules in `src/packerData.ts`, chart in
`src/BenchChart.tsx`): one layout at a time, its recorded search replayed on the live view's stage, ← → or a swipe on
the strip to change packer or seed, what the packer does and how it did here, and "How these packers did elsewhere"
from `list_packers`, source by source. "How we got here" (`src/Trail.tsx`, links in `src/trailLinks.ts`), one click
from the live view, the story and the explorer, chains brief, parts, frame, packers, search, checks and result, one line
each with the evidence on click. `&explore` (and `&chart`) open the detailed **Run screen**, which stays dark; it links back to the story.
`node e2e/shoot-story.mjs <base> <out> <run_id> [--brief]`
takes the story screenshots; `e2e/pair-refs.mjs` puts them beside the reference sites;
`node e2e/demo-story.mjs <base> <out> <run_id>` records the story playing end to end, then the run record, as a webm.

```sh
cd v4/frontend && npm ci          # .npmrc sets legacy-peer-deps: npm 10.9 crashes resolving vitest 5's optional peers
npm run dev                       # http://127.0.0.1:5179/ shows the committed sample run (v4/fixtures/run-sample)
                                  # http://127.0.0.1:5179/?run=<run_id> loads a run from the V4 API (proxied to :8769)
npm test && npm run typecheck && npm run build
node shoot.mjs http://127.0.0.1:5179 <out-dir>   # screenshots; PW_CHROMIUM=<path> reuses an installed Chromium
```

`?variant=<id>` opens one variant. `src/data.ts` is the only module that fetches: it maps the fixture or the REST
answers (`GET /runs/{id}`, `/compare`, `/variants/{vid}`, and on demand `/checks/{check}`, `/outputs/bom`,
`POST /certify`) to one view model. `src/types.ts` mirrors `contract.py`. `src/model.ts` holds the display rules (part
names instead of ids, plain sentences, the one certified mark).

The V4 API serves the built screen itself, so one process is enough to look at a real run:

```sh
cd v4/frontend && npm run build                  # writes v4/frontend/dist (api.py mounts it at / when it exists at start)
cd backend && PYTHONPATH=../v4/server:..:src uv run --frozen python -m t2s_v4.api   # after . tools/env.sh
v4/t2s4 run benchmarks/briefs/simple-3u-amateur-relay.json   # prints the run id
# open http://127.0.0.1:8769/?run=<run_id>
node shoot-live.mjs http://127.0.0.1:8769 <out-dir> <certified-run-id> <no-certified-run-id>   # live screenshots
```

`src/test-data/` holds the answers of two real runs recorded from the API (one certified, one with no certified
layout); `src/live.test.tsx` checks that every key matches `types.ts` and that the screen reads plainly on them.
A run that ends with no certified layout leads with that verdict and opens on the variant that passes the most
checks; the rail keeps the server's ranking. A variant made for an older brief revision is labelled out of date.

## The one-minute demo

The video for people who have never seen T2S (`docs/agent/live/DEMO-MINUTE-BRIEF.md`): one real Claude Code run,
recorded, then replayed into the real live view beside the agent's terminal. The saved run is
`docs/agent/evidence/demo-minute/run/` (what it did and how the video shows it: that folder's README).

```sh
. tools/env.sh                      # from a worktree, the main checkout's tools/env.sh
# 1. the real run, alone (nothing else heavy meanwhile): headless Claude Code with only the t2s-v4 tools, its own
#    data folder, and capture_timeline.py recording every change to that folder with its time
v4/e2e/demo_minute_run.sh           # -> v4/data/demo-run/ and v4/data/demo-run-capture/ (copy the capture to evidence)
# 2. the video from the saved run: starts the V4 API on :8831 on an empty folder, replays the run into it, records
#    one 1920 x 1080 page (WebGL on Metal; it stops if WebGL is software)
cd v4/frontend && npm ci && npm run build
node e2e/demo-live-minute.mjs --capture ../../docs/agent/evidence/demo-minute/run --out <dir> \
  --tile '^9 · CERTIFIER Search layout, try 2 of 3$'      # the layout the agent explained; --no-video --shots to preview
# 3. the mp4 (the webm starts a moment before the first scene)
ffmpeg -ss 0.3 -i <dir>/T2S-demo-1min.webm -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -movflags +faststart -an T2S-demo-1min.mp4
```

The replay plays at one speed (auto: fits the run into about 24 s) and cuts stretches with no call and no change
longer than 5 s to 5 s; both are said on screen. Tool arguments, results and long agent messages are shortened with
an ellipsis, never reworded (`--keep <regex>` picks the lines of a long message to keep).

## Code map

- `server/t2s_v4/service/` the ten 3b operations as plain functions (`validate_brief`, `start_run`,
  `generate_variants`, `propose_layout`, `certify_layout`, `compare_variants`, `explain_check`, `get_run`,
  `get_outputs`, and the read-only `get_variant`, which returns a variant's record with its parts and envelope for
  drawing), plus Phase 4's `generate_build_log` and the read-only `list_catalog` (Builder catalog parts a brief can
  name; `t2s4 catalog`, `GET /api/v4/catalog`) and the read-only `get_steps` (what the
  packer really did for one variant, contract `t2s-steps/1`; `t2s4 steps <run_id> <variant_id>` and the MCP tool
  answer a short summary by default, `--detail full` and REST
  `GET /api/v4/runs/{run_id}/variants/{variant_id}/steps` the whole record), each `XIn -> XOut` from the contract. `service.call(name, args)` returns the output dict or the
  error payload; REST, MCP and the CLI use it.
- `server/t2s_v4/buildlog.py` the run record (Phase 4, redone 2026-11-15 as a CDFAM-style working record):
  `t2s4 buildlog <run_id or run folder> [--out DIR]` writes one self-contained `index.html` (inline CSS and SVG, the
  Archivo face embedded, a few lines of JS, nothing loaded from the network) from `run.json`, `events.jsonl`, the
  variant files, `geometry.json` and, when present, `steps.json` (`t2s-steps/1`). Status and "So far" totals first,
  then the process (a timeline of numbered stages on one time axis by actor, how the layout is decided with the
  design space drawn May use, Must keep and Must avoid, every variant as a drawing, step drawings), the issue log
  (what failed, whose, what it cost, where it stands), the latest layout with its checks and files, and the parts
  with relative file links and the BOM. `server/t2s_v4/buildlog_draw.py` makes the simplified isometric drawings on
  the server. It reads the fixture layout too (`t2s4 buildlog v4/fixtures/run-sample`). Default output
  `<V4 data>/buildlogs/<run_id>/`; it never writes into the run folder, links a certificate and proof only for
  certified variants and never overwrites a page it did not make. Examples: `docs/agent/evidence/phase4/`.
- `server/t2s_v4/engine/parts.py` the rules proposer and the brief-to-packer bridge: the brief's catalog parts as
  given; for a required subsystem the brief names no part for, V3's Builder picks (`engine/builder_fill.py`, V3's
  Builder engine in process, built as the V3 benchmark adapter builds a design), leaving out picks with no published
  mass or, when packed, no published size; and the Builder's frame (else the lightest catalog structure) when the
  brief names none. CAD from V3's CadStore (read-only) or an IDEALIZED box of the catalog size. Records as V3 builds a
  Builder send's parts: `build_part`, then `ProjectStore.apply_entry` with an in-memory `PartEntry` (catalog mass,
  `send.SUBSYSTEM`, `tags = []`). The `parts.chosen` event and each part's `source` say which parts came from the
  brief and which the Builder filled, and why.
- `server/t2s_v4/engine/setup.py` V3's coordinator Stage 2 model for a sent Builder project:
  `service.context.build_context` with V3's `DEFAULT_SETTINGS` at Stage 2 (bracket budget 50, so `am_level` 2),
  then `ctx.stage2_model()`, for packing and for proposed poses. `docs/agent/03-v4-parity.md` explains the parity
  and `tests/test_parity.py` proves it against V3's own send and context.
- `server/t2s_v4/engine/worker.py`, `pool.py` one process pool per form factor (workers pinned in the initializer);
  the coordinator's Stage 2 setup + `run_variant` under a SIGALRM wall-time guard (`timed_out`, never certified); then
  `Validator(...).validate(poses, model.spec(meta, relaxed=False))`, `build_certificate`, `proof_markdown`. The
  worker writes no file; the parent writes `certificate.json` and `proof.md` (with a V4 preface naming the gate's
  verdict, the IDEALIZED parts and what is Not checked yet) only when the gate certifies the variant, and a
  `failure_report.md` otherwise.
- `server/t2s_v4/engine/certify.py` the M checks and the failure payloads (hints from code), then the one gate:
  `benchmarks.runner.score()` decides `certified`.
- `server/t2s_v4/engine/steps.py` real step data (`t2s-steps/1`). While `run_variant` packs, V3's counting evaluator
  is swapped in process for a subclass that snapshots the best candidate each time it improves (nothing under
  `backend/` changes); after the search the worker keeps at most 60 (first and last always, the rest evenly spaced,
  the number dropped stated) and turns them into placements through the same functions as the final layout
  (`worker.layout_rows`, `certify.placements_from`), so the last frame equals the stored placements. The placement
  order is the decoder's own sequence. Overhead is within run-to-run noise (`docs/agent/evidence/steps/`).
- `server/t2s_v4/runs.py` run folder: `brief.json`, `run.json`, append-only `events.jsonl`, `parts/*.stl`,
  `variants/<id>/` (`variant.json`, `parts.json`, `geometry.json`, `steps.json` for a packed variant,
  `certificate.json` and `proof.md` for a certified variant or `failure_report.md` for any other, `bom.json`). Variant ids are claimed with an exclusive `mkdir`.
- `server/t2s_v4/cli.py` and the `v4/t2s4` wrapper.
- `server/t2s_v4/mcp_server.py` the MCP server `t2s-v4` (stdio): the 14 operations as tools, resources (brief
  schema, catalog, check rules, form factors) and the `design_from_brief` prompt. `v4/t2s4-mcp` starts it;
  `v4/mcp.json` and the repo's `.mcp.json` point Claude Code at it. Setup and examples: `docs/MCP.md`.
- `e2e/claude_mcp_e2e.sh` Claude Code (sonnet, `claude -p`) certifies a brief with only the `mcp__t2s-v4__*` tools;
  `e2e/verify_claude_run.py` then checks the run folders and re-runs `certify_layout`, never trusting the model's
  text. `--design A|B|C` picks the interface for the tool-design comparison (structured failures, plain failures,
  or only `start_run`, `get_run` and `compare_variants`); `T2S_V4_MCP_FEEDBACK` fixes the feedback mode in the
  server. `e2e/summarize_tool_design.py` tabulates the cells. Evidence: `docs/agent/evidence/phase3/mcp-e2e/` and
  `docs/agent/evidence/phase3/tool-design/`. V3's 16 MCP tools mapped to V4: `docs/agent/03-mcp-migration.md`.
- `server/t2s_v4/api.py` FastAPI on port 8769, routes under `/api/v4/` that call only the service; serves
  `v4/frontend/dist` when it is built.

## Known limits (3b)

- PC/104-size catalog boards (every EPS and battery, several radios) are IDEALIZED 96 x 90 mm boxes. In a 3U they
  cannot lie flat between the 8.5 mm corner rails of V3's Stage 2 frame, so they stand on edge beside the rails and the
  centre of mass of the packed parts tends to leave the CDS box (`simple-3u-amateur-relay`: 25.1 mm along x against
  20 mm). V3 does exactly the same for a Builder send: it tags no part for its PC/104 stack (`builder/send.py`), and
  its 60 s baseline found no Stage 2 VALIDATED layout for any 3U brief. Real boards have corner notches; imported CAD
  or V3's stack model would change this for both.
- A brief that names a catalog part with no published full size (the CubeSpace CR0004 rods, for example) is
  unsupported: V3 packs such a part as a 20 mm placeholder cube, V4 refuses to.
- Fill and certified-rate results on the Phase 1 briefs: `benchmarks/results/2026-11-15-v4-rules.md`.
- V3's V4 packer (BRKGA plus local search) raises on a one-part instance; such variants are recorded `failed`.
- A run is driven by the process that started it. If that process dies, `run.json` stays `running`.

## What is here so far

- `server/t2s_v4/contract.py` holds the pydantic models every V4 piece codes against: the ten service operations
  (inputs and outputs), the failure and error payloads, the run record (`t2s-run/1`), events, variants and BOM rows.
- `fixtures/run-sample/` is a sample run for a 3U brief with six variants (V1 and V4 packers, 3 seeds each). Three
  are certified and three are not. It holds `brief.json`, `run.json`, `events.jsonl`, `variants.json` and
  `compare.json`.
- `fixtures/make_run_sample.py` rebuilds that fixture. The poses were placed by hand, not by the packer. Every number
  is computed from those poses and from catalog data: boxes, gaps, mass, centre of mass and checks.
- `tests/test_contract.py` loads the fixture through the models. It also checks that the fixture's `certified` flag
  matches what `benchmarks.runner.score()` says, so the fixture follows the one gate.

## Run the tests

From the repo root:

```sh
. tools/env.sh
cd backend
PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests          # fast tests
PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests -m slow  # real slice runs (pool)
T2S_V4_CLAUDE_E2E=1 PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests/test_claude_e2e.py -m claude
```

The last line starts a real Claude Code session (Claude plan usage, up to 15 minutes). Without
`T2S_V4_CLAUDE_E2E=1` that test is skipped and only the verifier tests run.

`v4/pytest.ini` makes `v4/` the test root. `tests/conftest.py` puts `v4/server`, the repo root (for `benchmarks`)
and `backend/src` (for `t2s`) on the import path.

## Rebuild the fixture

```sh
. tools/env.sh
cd backend
uv run --frozen python ../v4/fixtures/make_run_sample.py
```

## Running V4 code that imports t2s

The backend project is not installed as a package (`package = false`), so `t2s` needs `backend/src` on the path:

```sh
cd backend && PYTHONPATH=../v4/server:..:src uv run --frozen python -m t2s_v4.api
```

## Contract conventions

- Units are in field names (`_mm`, `_kg`, `_s`, `_pct`, `_evals`). The failure payload is the exception: it has
  `measured` and `limit` with a separate `unit`.
- Coordinates are in millimetres, in V3's envelope frame with the origin at the envelope centre. A 3U layout fits in
  x and y from -50 to 50 and z from -170.25 to 170.25. A custom container uses the same frame: its inside spans
  -inner_mm/2 to +inner_mm/2, and `Envelope.container` describes it.
- A pose is `orient` (an index 0 to 23 into `t2s.core.rotations.ROTATIONS`) plus `position_mm`, the translation
  applied after rotating the part about its file origin. Each part's box is given in its own frame
  (`bbox_min_mm`, `bbox_max_mm`). Each placement also carries its world box, so a UI can draw boxes without meshes.
- A part id names one physical unit. It is the catalog id when the brief asks for one unit and `<catalog_id>.<n>`
  when it asks for several (`instance_id()`).
- Certified means every hard check passed, as `benchmarks.runner.score()` decides. The checks are
  `required_checks(brief)`, then `engineering_violations` and `all_parts_placed`. A failed check's `conclusive` is
  true only with a proof that every layout of the brief's own parts fails it (a part that fits the Stage 2 room in
  no orientation, more packed volume than the room, or the brief's parts and the lightest frame already over the
  mass limit, or the wrong size or container); otherwise it is a "not found".
- Ranking: certified first, then most checks passed, then fill (placed volume over the usable envelope).
- A placement's `orient` is the orientation the packer decoded, which also fixes the side facing its bracket, so
  placements passed back to `propose_layout` reproduce the layout and its mounting.

## Generated parts (Phase 5)

`generate_part` (CLI `t2s4 part generate`, MCP tool `generate_part`, REST `POST /api/v4/parts`) takes a build123d
script for a bracket, adapter plate or panel standoff, runs it sandboxed and checks the part. The script runs only in
the CAD environment `v4/cad/` (Python 3.13, build123d 0.13.0 pinned in `uv.lock`; OCP has no wheels for the backend's
Python), built once with `. tools/env.sh && cd v4/cad && uv sync --frozen`.

- `cad/runner.py` checks the script against an AST allowlist (imports build123d, math, typing only; no file,
  process or network access, no dynamic code, no dunders), then runs it in a fresh temporary folder under macOS
  `sandbox-exec` (no network, no forks, writes only in that folder, no reads under the home folder except the CAD
  environment), rlimits, a resident-memory watchdog and a wall-clock limit (default 60 s). Without `sandbox-exec`
  the result says `sandbox: rlimits-only`.
- Checks: script_allowed, time_limit, memory_limit, script_ran, single_solid, valid_solid (BRepCheck), watertight
  (the STL's edges), min_wall_mm (inward ray casting, an estimate; default 1.0 mm), print_volume (additive materials,
  default 250 x 210 x 210 mm), envelope (when given). Failures carry measured, limit, unit and a hint sentence.
- Each part lands in `v4/data/parts/<part_id>/` (script.py, part.json, part.stl, part.step); the same inputs give
  the same `part_id` and the same STL. A valid part inside the repo comes back as a brief user part (`stl_path`,
  `mass_g`, `name`). Mass is volume x the nominal density in `cad/materials.json` (solid, 100 % infill).
- Examples written with the CAD-as-code idioms: `cad/examples/` (PC/104 standoff, L-bracket, adapter plate);
  `cad/examples/build_examples.py` rebuilds their STLs in `cad/examples/out/`, which the `custom-part-*` briefs use.
- V4 runs briefs with user STL parts (next section), so the `custom-part-*` briefs now pack and get checked.

## User STL parts in briefs

A t2s-brief/1 user part is `{stl_path, mass_g, name, qty, slot?, subsystem?}`: a repo-relative `.stl` (mm) and the
mass of one unit in grams.

- `validate_brief` reads the STL with V3's part loader (`t2s.parts.build.build_part`). A missing file, a path that
  resolves outside the repo, a mesh V3 withholds mass properties for (an open mesh) and a slot that is not a Builder
  slot are brief errors.
- The part's id is `user-<slug of its name>` (`engine.parts.user_part_ids`); units are `<id>.<n>` when `qty > 1`.
  `propose_layout` takes that id in `parts` like a catalog id.
- It is always packed, with its real mesh: `shape` "cad", `source` "user", `category` "user", `mass_source` "user",
  the label "user part". V3 gets it as an upload with the user's mass as a fixed mass (`USER_MASS`), `tags = []`
  (no PC/104 stack, as for Builder parts), and the brief subsystem mapped to V3's project subsystem.
- `required_parts` counts it by its id, the BOM lists it (vendor "user-supplied", mass source "user"), and
  `get_variant` and the build log show it (shape "User STL mesh").
- "Not checked yet" adds that V4 takes the user's mesh and mass as given (no check of the mass, the material, or
  where the part looks or connects). Units the brief did not ask for (a higher qty in `propose_layout`) are
  `source` "proposed".
- Library parts (`library_id`, the 436-part library on another branch) are still unsupported.

## Custom containers

A brief may give a custom container in place of a CubeSat size, so other teams can pack their own enclosure, such as
the avionics bay of a UAV or a lab case. It asks for `"form_factor": "choose"` and
`"container": {"inner_mm": [x, y, z], "wall_mm"?: n, "name"?: "...", "com_box_mm"?: [hx, hy, hz]}`. Sides are JSON
numbers from 10 mm to 20 m, walls 0 to 1 m. The centre-of-mass half-widths are each at most half the inside size.
The field table is in `benchmarks/README.md`.

```json
{"format": "t2s-brief/1", "id": "my-bay", "title": "My bay", "category": "custom_container", "difficulty": 1,
 "mission_summary": "Arrange a GNSS receiver and a radio in a small avionics bay.", "form_factor": "choose",
 "container": {"name": "Avionics bay", "inner_mm": [300, 200, 120], "wall_mm": 2, "com_box_mm": [15, 15, 60]},
 "required_parts": [{"catalog_id": "skyfox-labs-pinav-ng-fm"}, {"catalog_id": "gomspace-nanocom-ax100"}],
 "constraints": {"max_mass_kg": 2.0, "min_clearance_mm": 3.0}, "expected": {"feasible": true}}
```

- The run's form factor is `custom` (`engine/container.py`). The parts are exactly the brief's, with no Builder fill
  (the Builder designs CubeSats) and no frame; a CubeSat frame part is a brief error.
- Packing uses V3's V1 and V4 packers and its box decoder, bounded by the brief's box instead of the Stage 2 frame
  room, and V3's Stage 1 objective weights (length from the -z face, centre of mass, inertia). The brief's
  centre-of-mass box is a hard term of the search, so V4 centres it where V1's constructive pass may not.
  `backend/` is unchanged.
- The certifier is V3's collision ladder on a plain spec. Parts must stay 1.2 mm inside the walls and keep a part
  gap of 2.2 mm or the brief's larger `min_clearance_mm`. The checks are `layout_validated`, the new `container`
  check, `all_parts_placed` and the brief's own limits. The `container` check says the variant was packed for the
  brief's box, as `form_factor` does for a CubeSat; that every part is inside it is `layout_validated`'s
  containment proof. `engineering_violations` holds only the brief's centre-of-mass box, and when the brief gives
  none it does not apply. The mass limit counts packed parts and external hardware, never the container.
- A check with nothing to measure for a layout (that `engineering_violations`, or `min_clearance_mm` with fewer
  than two packed parts placed) carries `applies: false`. Every screen shows it as not applicable, never as a pass,
  and `checks_passed` / `checks_total` leave it out. It reaches the gate as passed, so it cannot block. The key is
  written only when false, so a result where every check applies is byte for byte what it was before.
- Not applicable, and listed in `not_checked_yet`, the proof's preface and the failure report: the Stage 2 frame
  model (rails, 2 mm walls, end plates, harness channel, PC/104 stack), bracket mounting and the CDS centre-of-mass
  box. The walls, their mass and how parts are fixed are not modelled. The certificate is a plain-box certificate
  (`extra.container`, no `frame` block) that `tools/check_certificate.py` re-checks. It is never a CubeSat
  certification.
- Transports: the brief goes through `validate_brief` (its `packs_in` says where it will pack) and `start_run` on
  REST, MCP and the CLI. `t2s4 run <brief> --container XxYxZ [--container-wall-mm N] [--container-name NAME]`
  overrides a brief's size. `generate_variants` takes `form_factor: "custom"` for a container run and only for one.
  The MCP resource `t2s-v4://form-factors` describes the custom option.
- The Run screen draws a custom container as a plain box with its inside size, without rails or the CDS box.
- Evidence: `docs/agent/evidence/custom-container/` (both example briefs end to end, and through the runner).
