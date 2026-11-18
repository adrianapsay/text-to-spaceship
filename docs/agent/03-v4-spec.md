# 03 V4 spec (Phase 3a)

Written 2026-11-15 on `t2s/v4-spec`, before any V4 code; revised after review (code facts checked in `backend/src/t2s`
and `t2s/p1-bench`). Inputs: plan Phase 3, `00-orientation.md`, `LIMITATIONS.md`, `resources/`, `PRODUCT.md`,
`DESIGN.md`, `CLAUDE.md`, the V3 audit and the Phase 1 brief format (`t2s-brief/1`). Each decision ends with
*Inspired by*. Core rule: the proposer (LLM or rules) proposes, deterministic code checks and certifies, and nothing
else can mark a layout certified.

## 1. Screens and flows

**One path, two screens:** Brief, then Run. Everything else is a layer on the Run screen or an Expert extra.

1. **Brief.** The claim "Mission brief to certified CubeSat layout in minutes" appears only beside a saved run that
   certified, with its measured wall time and variant count; otherwise the screen shows that run's true verdict.
   Three ways in: words, the V3 questions (ASSUMED defaults labelled), or brief JSON (Expert). Re-validates on every
   edit; one white pill, "Design it". *Inspired by:* nTop ("scaled compute, shown honestly"); plan principle 1; hard limit 6.
2. **Run.** Verdict bar; lit 3D stage; ranked variants left; checks and sources right; spec strip under the stage
   (mass of limit, fill, CoM offset, smallest clearance, "N of M checks pass"). Clearance reads "at least X mm"
   unless the pair was settled at level G4 (G0-G3 give a certified lower bound, `PairResult.gap_lb_mm`). "Not checked
   yet" always visible. Next action: "Get the BOM and files" when certified, "See what failed" when not.
   *Inspired by:* plan 3d; gripper build log items 2, 5; V3 audit KEEP ("43 of 53 pass").
3. **Live, never stale.** After "Design it", an edit re-runs after an 800 ms pause; older results stay dimmed with
   "VALIDATED FOR PREVIOUS INPUTS" (V3's label; the run record keeps it as `brief_rev`). *Inspired by:* `CLAUDE.md`.
4. **Click to see why.** A check highlights its parts and shows measured, limit and hint; a part shows source, mass
   and the sizing equation. *Inspired by:* `arduino-learning-site.md` item 2; plan principle 10.

## 2. One service layer; API, CLI and MCP on top

`v4/server/t2s_v4/service/` holds plain functions with pydantic inputs and outputs. FastAPI (`/api/v4/...`), the CLI
(`t2s4 <command> --json`) and the MCP server (`t2s-v4`, stdio) only translate arguments. `t2s4 run <brief>` is a
composite of table rows (`validate_brief`, `start_run`, `get_run` until done, `compare_variants`), so CLI = MCP =
REST holds. `benchmarks/backends/v4.py` calls the same functions in process. Units sit in field names. Rows for
Phase 4/5 tools and the MCP resources and prompt are in `03-mcp-migration.md`.
*Inspired by:* plan principle 3, 3c item 2; orientation §6; `cad-as-code.md` item 8.

| Operation | Inputs | Outputs |
|---|---|---|
| `validate_brief` | `brief` (JSON or path) | `ok`, `errors[{path, message}]`, `brief_sha256`, `unsupported_reason?`, `packs_in?` |
| `start_run` | `brief`, `budget_evals` (default 2000), `wall_limit_s` (default 120), `feedback: structured\|plain` | `run_id`, `brief_rev`, `job_id`; launches the default variant job |
| `generate_variants` | `run_id`, `form_factor` (`3U`, `6U`, `12U`; `custom` for a container run only), `seeds` (1-5), `packers` (`V1`, `V4`), `budget_evals` | `job_id`; `variant_ids` as they land |
| `propose_layout` | `run_id`, `parts[{part_id, qty}]`, `poses?[{part_id, orient, position_mm[3]}]` | `variant_id` (engine packs when poses are omitted) |
| `certify_layout` | `run_id`, `variant_id` | `certified`, `checks_passed`, `checks_total`, `checks[]`, `failures[]` |
| `compare_variants` | `run_id` | `rows[{variant_id, certified, checks_passed, checks_total, fill_pct, mass_kg, com_offset_mm, min_clearance_mm, min_clearance_exact, packer, seed}]` |
| `explain_check` | `run_id`, `variant_id`, `check` | `rule`, `sentence`, `measured`, `limit`, `unit`, `parts[]`, `source`, `hint?` |
| `get_run` | `run_id`, `since_seq?`, `wait_s` (max 30) | `status`, `brief_rev`, `best_variant_id`, `events[]` |
| `get_outputs` | `run_id`, `variant_id`, `kind: bom` (later `hardware`, `drawings`) | `[{part_id, qty, mass_kg, vendor, source_url}]` |
| `search_parts`, `draft_brief` | as in `03-mcp-migration.md` (not in 3b) | |

**Budget is evaluations, not seconds.** `run_variant(setup, variant, seed, budget)` counts box-decode equivalents
(V3 runner default 2000) and has no time limit, so V4 exposes `budget_evals` and adds a hard `wall_limit_s` guard in
the pool worker; a variant that hits it is recorded `timed_out`, never certified. `make_setup` itself runs about 320
decodes (cost calibration and normaliser) before packing starts; its time is logged separately.

**Pose convention** (`propose_layout`, as V3's `(pid, orient, t)`): `orient` is an int index into the 24-entry
`core/rotations.ROTATIONS`; `position_mm` is the translation applied after rotating the mesh about its file origin.

**Failure payload.** Every failed check, in `certify_layout.failures`, `explain_check` and the log, is
`{check, parts, measured, limit, unit, level?, hint?}`, built in code from `ValidationReport.pairs`, `.statics`,
`.static_pairs` (`PairResult`: `a`, `b`, `level`, `gap_lb_mm`, `required_mm`), `.containment` and the mass
properties. `violations` (free text) is shown, never parsed. Example: `{"check":"layout_validated",
"parts":["battery","rw_x"],"measured":0.8,"limit":1.2,"unit":"mm","level":"G2","hint":{"axis":"+z","mm":0.4}}`.
Hints: clearance and containment give axis plus mm (`required_mm - gap_lb_mm`); CoM gives axis plus mm; overlap
(`level OVERLAP`, `gap_lb_mm = -1`) gives a direction only, from `collision/validate.separating_direction`; anything
else gets none. V3 does not measure overlap volume, so 3b has no `overlap_mm3`. With `feedback: plain`, failures
carry only `{check, sentence}`, so Phase 2 can ablate structured feedback without code changes. Misuse returns
`{error: {code, message, valid_values?}}`. *Inspired by:* plan 3c items 4, 7; `ple-benchmark.md` items 2-3.

## 3. Runs and events: every run is a story

Files only, under `v4/data/runs/<run_id>/` (gitignored): `run.json` (`t2s-run/1`: brief and sha256, `brief_rev`,
engine commit, catalog version, proposer, model, seeds, `budget_evals`, `feedback`), `events.jsonl` (append-only; a
correction is a new event with `supersedes`), `variants/<variant_id>/` (poses, certificate, placed meshes). Event:
`{seq, ts, run_id, brief_rev, stage, kind, actor{role, who, model?}, variant_id?, summary, data, evidence[],
cost{tokens, usd}?, wall_s}`; `summary` is generated from `data`. Kinds: `brief.validated`, `brief.revised`,
`parts.chosen`, `variant.packed`, `check.result`, `certify.verdict`, `fix.proposed`, `output.made`, `note`. Ranking:
certified first, then fill; an uncertified variant never ranks above a certified one.
*Inspired by:* gripper build log items 1-4, 7; Hartmann items 1, 8; PLE item 2.

## 4. Wrapping V3: import in process

**Decision, overriding orientation §3** ("drive over HTTP, not by import"; "keep the coordinator behind HTTP"): V4
imports `backend/src/t2s` read-only in its own process pool and never calls V3's HTTP API or coordinator. Why: the
coordinator is one global project that runs until Pause and `send` switches the browser, so driving :8768 would hijack
the user's V3 and serialise every run; V3 must stay untouched; `bench/runner._job` already packs without it. What V4
loses: bracket and mfg reserves (`mfg=False`), the coordinator's stale-result guard (rebuilt with `brief_rev`) and
insertion-order metrics (listed under "Not checked yet"). The conductor logs this in `PROGRESS.md`. Each pool worker
is pinned to one form factor in its initializer (`core/formfactor.py` mutates envelopes per process, as
`bench/runner._init`). V4 writes only under `v4/data/`.

**Brief to packer (no Builder design, no `send()` in 3b).** For each catalog part: STL bytes from V3's existing
`data/builder/cad` via `CadStore.entry(cid)` and `stl_path(cid)` only (`geometry()` falls back to `simplified()`,
which writes there), else a box of `catalog.dims_mm`, labelled IDEALIZED, "simplified shape"; then
`parts.build.build_part`, set `mass_override_kg` and `subsystem` as `ProjectStore.apply_entry` does, `tags = []` (no
PC/104 tag, as `send.py`). External parts (the brief's antenna) and the frame are not packed. Build
`bench.instances.Instance(id, label, stage=2, records)`, then `make_setup` and `run_variant`. "Not checked yet" adds
`send.unenforced({}, sent, external, frame)` (it never reads `analysis`). Never instantiated: `BuilderStore`,
`ProjectStore` (default root `data/projects`) or any store that writes V3's `data/`.

**Certify.** `Validator(geoms).validate(poses, model.spec(meta, relaxed=False))`, always `relaxed=False` (the
runner's `relaxed=overflow_mm > 0` widens `hi` to `dec_hi`, outside the envelope). `layout_validated` is the Stage 2
verdict V3 calls VALIDATED (ENGINEERING-CONSTRAINED): `report.valid`, certificate `certified`, and
`engineering_violations` empty, whose components are the coordinator's (`service/coordinator.py` ~1160-1197):
`overflow_mm > 0`; non-empty `meta['unmounted']`; `Stage2Model.feasible(meta)` false; CoM outside the CDS box on the
packed parts only, frame excluded (decision U7); "NOT ASSESSABLE" when any mass is withheld. Stage 2 options: V4
uses `make_setup`'s `Stage2Model(recs, "default")` (no fixed parts, `am_level` 1, `com_first` and `mfg` false); the
coordinator passes `stage2_mode`, `fixed`, `am_allowed`, `am_level`, `com_first` from the project. The 3f write-up
records the V3 baseline's actual values. Then `build_certificate`, `proof_markdown`.

**Mass and CoM scope.** `max_mass_kg` = packed parts + external hardware + frame catalog mass, each source shown (V3's
backend uses the Builder budget with harness allowance; the 3f write-up records the gap). `com_offset_max_mm` = packed
parts only, as V3, labelled "centre of mass of the packed parts (frame and external hardware excluded)" in UI, CLI
and benchmark.

**One gate.** `certify_layout` builds the runner's `Outcome` and calls `benchmarks.runner.score()` itself; it reads
`certified` and never applies a rule of its own, so the UI mark and the benchmark headline cannot drift. M =
`required_checks(brief)` + `engineering_violations` + `all_parts_placed`. `builder_checks`, `builder_hard_checks`,
`required_parts_sent` and `send_to_layout` stay V3-only (they test the Builder over HTTP).

**Brief and Phase 1.** `benchmarks/` is committed on `t2s/p1-bench` (`0251f93`), not yet on integration; 3b branches
from integration after that merge. V4's `validate_brief` wraps `benchmarks.brief.Brief` and ignores `expected`,
`category`, `difficulty` (a `BenchmarkBrief` split is welcome, not a blocker). Library or user-STL parts, and sizes
1U to 2U (no envelope), return `unsupported_reason`, not a failure. Dadmehr's packers are not ported (no licence).
*Inspired by:* orientation §3 reuse table and §5; plan "Keep vs. rewrite"; hard limits 6 and 7.

## 5. Layout

`v4/`: `server/t2s_v4/` (`service/`, `engine/`, `api.py`, `cli.py`, `mcp_server.py`, `runs.py`), `frontend/` (own
Vite + React app with its own `package.json` and lockfile; DESIGN.md tokens and V3 `viewport/` pieces copied with
their commit noted), `tests/`, `data/` (gitignored), `run.sh`. Port 8769, Vite 5179. Python: `cd backend &&
PYTHONPATH=../v4/server:.. uv run --frozen python -m t2s_v4.api`, so no new Python lockfile. The only edit to a
shared V3 file is an added `t2s-v4` entry in `.mcp.json`; V3's entry stays byte-identical. Docs: `docs/MCP.md` (3c).

## 6. Visual direction

Base: `DESIGN.md` as written, dark only (`color-scheme: dark`). Status always pill plus icon plus word.
- **One certified mark** (verdict bar, rows, stage chip, CLI): *Certified* (ok-green, seal icon) means Stage 2
  VALIDATED (ENGINEERING-CONSTRAINED) plus every brief check passes, "all M checks pass"; *Not certified* (amber,
  dashed, "N of M checks pass", never rounded up); *No certified layout* (red, cross, reason); *Not checked yet*
  (neutral). An uncertified enclosure is drawn dashed. *Inspired by:* PLE item 1; V3 audit AVOID (no single mark).
- **Honesty labels by their exact names:** "Conceptual design only" and "not flight-qualified" in the verdict bar;
  VALIDATED, ENGINEERING-CONSTRAINED, IDEALIZED and ASSUMED stay visible; boxes are IDEALIZED, "simplified shape";
  "Not checked yet" lists loads and vibration, thermal, orbit power, pointing, harness, fields of view, insertion
  order, plus `send.unenforced()` lines. *Inspired by:* `PRODUCT.md`; DESIGN.md Sentence Case Rule; Hartmann item 9.
- **3D stage:** no floating labels; callouts in the side list with a leader line. Red only for pairs the certifier
  found at level OVERLAP. Scale bar in mm, axis gizmo, keyboard camera parity. *Inspired by:* V3 audit AVOID.
- **Readability:** body at least 14 px, every number with a sentence, no colon labels, zero console errors; phone is
  one column with no sideways scroll. *Inspired by:* `impeccable.md`; user memory; `CLAUDE.md`.

## 7. Vertical slice for 3b

**Brief:** `benchmarks/briefs/simple-3u-amateur-relay.json` (swap for whichever brief the V3 baseline certifies, if
different). Negative test: `infeasible-3u-multiscape200.json` must end "No certified layout" with failure payloads.

**In 3b:** `start_run` with the rules proposer (the brief's catalog parts) launches V1 and V4 × 3 seeds at 3U, then
certifies each. MCP exposes the nine slice rows above. The Run screen: stage, variant list with the mark, check panel
with click-to-highlight, spec strip, "Not checked yet", BOM.
**Out of 3b:** the Brief screen, the 800 ms live re-run and dimming, the step strip, certificate and proof export,
compare sort options, `draft_brief`, `search_parts`, an in-app LLM loop (no API key), FEA, brackets, drawings, STEP,
`generate_part`, 1U-2U packing, a light theme, accounts, deployment.

**Acceptance.** `t2s4 run <brief> --json` exits 0; at least 1 of 6 variants is certified within 10 minutes wall time,
with `events.jsonl` written. A scripted MCP test (no LLM) reaches the same verdict. `benchmarks/backends/v4.py`
writes a results file through the same functions. 3c adds a test where a Claude Code subagent drives `t2s-v4` alone
(`claude -p --mcp-config v4/mcp.json`; Claude plan, not the $25 app budget) and certifies the brief.

**Builder split (parallel subagents):** (a) engine adapter and certify, TDD; (b) runs, events, service and CLI, and
a fixture JSON of one run; (c) MCP and REST; (d) the Run screen against (b)'s fixture; (e) the benchmark backend.
*Inspired by:* plan 3b; Hartmann (a variant set, not one layout); `superpowers.md` (slice as the first red test).

## Addendum (2026-11-15): custom containers

Asked for at the 2026-11-12 check-in, so other teams (the plane team's avionics bay, a lab case) can use T2S. A brief
may give `container {inner_mm[3], wall_mm?, name?, com_box_mm?[3]}` with `form_factor: "choose"`. Sides run from
10 mm to 20 m. t2s-brief/1 stays compatible, since `form_factor` is still required with the same values. The
contract adds form factor `custom`, `Envelope.container` (with `cubesat: false`), a nullable `Envelope.com_box_mm`,
the check `container`, `ValidateBriefOut.packs_in` and `CUSTOM_NOT_CHECKED_YET_BASE`. `POSITION_LIMIT_MM` grows to
10,000 mm.

Section 4 still holds: V3 is imported, never changed. A custom run packs with `run_variant` (V1, V4) on a
`BoxDecoder` bounded by the brief's box. It uses V3's Stage 1 weights, plus the brief's centre-of-mass box as a hard
term. It certifies with `Validator` on a plain `StageSpec` (wall clearance 1.2 mm; part gap 2.2 mm or the brief's
larger `min_clearance_mm`). `Stage2Model` is not used. The one gate (section 4) decides as before. The CubeSat checks
(Stage 2 frame, mounting, end plate overflow, the CDS box) are not applicable. They are named as such in
`not_checked_yet`, the proof preface and the failure report. A custom-container layout is never called a CubeSat
certification. Details: `v4/README.md`, section Custom containers.
