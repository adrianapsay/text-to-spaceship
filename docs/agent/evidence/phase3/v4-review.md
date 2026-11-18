# V4 review (wf_343725fa-5e1 reviewer, 2026-11-15)

Reviewer's report on t2s/v4-contract, t2s/v4-core, t2s/v4-surface and t2s/v4-bench, kept as written. Repro scripts referenced below were in the session scratchpad and are not committed.

V4 review of t2s/v4-contract, t2s/v4-core, t2s/v4-surface and t2s/v4-bench, all diffed against their bases

I found two ways to get a layout marked certified when the brief is not actually met. Both were reproduced end to end through `service.call`, the same entry point MCP and REST use. Every certified result does go through the one gate (`benchmarks.runner.score()`), but the facts that feed the gate can be spoofed. Two fixes are needed before merge: deduplicate part ids, and check slot against category.

Scratch worktree: <home>/berkeley-capstone/text-to-spaceship/.worktrees/v4-review. It is a local branch `review/v4-review`: t2s/v4-core with v4-surface and v4-bench merged in (the merges were clean). Nothing was committed to any shared branch.

**Tests on the merged tree**
- v4 fast tests: 72 passed.
- v4 slow tests (`-m slow`): 4 passed.
- `backend/tests/test_benchmarks.py`: all passed.
- No V3 code was changed: nothing under `backend/src`, `frontend` or `data`. The `.mcp.json` change only adds a `t2s-v4` entry; V3's entry is byte-identical.
- After the tests, the only new untracked files were caches: pycache, plus a `.venv` and Python install that uv created on first use in the fresh worktree. Nothing was written to V3's data.

**What holds up against spec §4**
- Validation always uses `relaxed=False` (`worker.py:118`).
- One gate: `certify.gate()` calls `score()`, and `certified` is taken from its result.
- The `engineering_violations` components match the coordinator's: overflow, unmounted parts, `feasible()`, CoM on the packed parts only, and NOT ASSESSABLE.
- The contract validators refuse `certified` unless every check passed.
- A timed-out or failed variant is never certified.
- `CadStore` is only read (it is never created when its folder is missing).
- `BuilderStore` and `ProjectStore` are never instantiated.

## Verdicts
- **t2s/v4-contract: fix** (small, items 9 and 10).
- **t2s/v4-core: fix** (items 1–8, 11–14). On its own it also lacks a0ccef4 (the RunPart rounding fix for 95.89 mm boards), which is only on v4-bench.
- **t2s/v4-surface: approve.** Nothing blocking. Item 15 is minor; two Phase 3c pieces are still missing (see the end).
- **t2s/v4-bench: fix** (items 16–18). a0ccef4 must also land in core; either merge core and bench together or cherry-pick it.

## Fixes, most severe first

**1. Duplicate part ids certify a design that is missing a part** (core, reproduced)
- **Where:** `engine/parts.py` `plan_parts` (lines ~140-168) and `service/core.py` `propose_layout` (lines 262-270).
- **How:** a propose_layout call with `parts=[{X,1},{X,1},…]` and no poses gives two RunParts both named `part_id="X"`. The records dict keeps one, so only one X is packed. But `required_parts` counts both, and `all_parts_placed` checks part names (`certify.py:113`), so both pass.
- **Seen:** a brief requiring 2× `gomspace-nanomind-a3200` was marked certified 7/7, with all_parts_placed "3 of 3", while only 2 parts were placed. The BOM still lists 2 OBCs.
- **Brief variant:** a brief that lists the same catalog id twice passes `validate_brief` as `ok`. `start_run` then fails with an internal ValidationError (`RunRecord` requires unique part ids).
- **Fix:**
  - Merge duplicate entries in `plan_parts` by summing qty per catalog id, and assert unique part ids.
  - Reject duplicates in `validate_brief` and in `propose_layout`.
  - Add the unique-part_id validator to `VariantRecord` and to parts.json.
  - Compute `all_parts_placed` from the packed records, not from names.

**2. A brief's `slot` can turn an internal part external or frame, so it is never packed or checked** (core, reproduced)
- **Where:** `parts.py` `role_for`, lines 64-69.
- **Seen:** a brief with `simera-sense-multiscape200-dual-use` and `slot: "solar"` was certified 6/6 in 3U, with required_parts and required_subsystems (payload) passing, yet the camera was never placed. Without that slot, the same camera makes the Phase 1 infeasible brief fail. An agent sets the brief in `start_run`, so it can do this through MCP.
- **Fix:**
  - In `briefs.check`, reject a slot that is not in `recommend.SLOTS` or whose `categories` do not include the part's category.
  - Have `role_for` use the slot only when it is consistent with the category.

**3. The frame's size is never checked, so mass is understated** (core, from the code; not run)
- **Where:** `parts.py` lines 129-135; `propose_layout`.
- **How:** any `structure` part becomes the frame whatever its `fits` value. For example, `aac-clyde-space-zaphod-3u` (0.394 kg) in a 12U run instead of 1.496 kg passes `max_mass_kg` and puts a 3U frame in a 12U BOM.
- **Fix:** reject, or ignore, a frame whose `fits` does not start with the run's form factor, in propose_layout and in validate_brief.

**4. A proof.md is written for every variant, including failed ones** (core)
- **Where:** `worker.py` lines 146-154.
- **How:** V3's `proof_markdown` always writes "# Proof that layout … fits — ENGINEERING-CONSTRAINED", whose theorem says the layout satisfies "the stated balance and assembly conditions".
- **Seen:** the committed slice evidence `runs/run-20261115-044356-d2ac/variants/v4-s1/proof.md` claims this for a Not certified variant whose CoM is outside the CDS box. V4 does not check insertion order at all. V3 only builds proofs on demand.
- **Why it matters:** this is hard limit 6, and it is a second "certified-looking" mark outside the gate.
- **Fix:**
  - Write certificate.json and proof.md only after `assess()` returns `certified`; otherwise write a failure report.
  - Prepend a V4 header to the proof: gate verdict, IDEALIZED parts, insertion order "Not checked yet", "Conceptual design only, not flight-qualified".

**5. The certify output does not say which parts are IDEALIZED boxes** (core)
- **Where:** `certify.py` lines 227-228.
- **How:** the passing `layout_validated` sentence says "proved every part at least 2.2 mm…", but `CertifyLayoutOut` and the CLI `certify` output never mention that some shapes are IDEALIZED boxes (spec §6).
- **Fix:** name the IDEALIZED parts in the sentence (or add a labels field to `CertifyLayoutOut`), and print it in `t2s4 certify` and `compare`.

**6. The fill metric breaks the ranking** (core; also distorts the benchmark, see 16)
- **Where:** `certify.py` lines 404-410.
- **How:** fill is measured against the bounding box of the placed parts only, so a V1 variant that placed 1 of 3 parts gets "fill 100%" and ranks above a V4 variant with every part placed (6/8 vs 4/8 in the slice transcript).
- **Fix:** divide the placed volume by the usable envelope volume. Optionally sort uncertified variants by `checks_passed` before fill.

**7. propose_layout cannot reproduce a certified packer layout** (core, reproduced)
- **How:** placements store the bare-part representative orientation. The mounting pad side depends on the actual orientation, which is lost.
- **Seen:** re-proposing v4-s3's own poses came back INFEASIBLE, with two "cannot be mounted" violations.
- **Fix (pick one):**
  - Store the decoded orientation, including the pad side, in placements.
  - In the validate path, try every orientation equivalent to the given representative before declaring a part unmounted.

**8. Concurrent calls can be given the same variant id** (core)
- **Where:** `service/core.py` lines 271-272 (`p{n}`); same pattern in `generate_variants`.
- **How:** two concurrent MCP or REST calls can both get `p{n}` and overwrite each other's parts.json and geometry.json. variant.json's `certified` can then come from one job and the stored geometry from the other.
- **Fix:** allocate ids under the run lock with an exclusive `mkdir`.

**9. Non-finite poses are accepted** (contract)
- **Where:** `contract.py:71` (`Vec3`).
- **How:** NaN and inf are accepted. A NaN pose ended as "internal error: TypeError" instead of a clear `invalid_argument`.
- **Fix:** set `allow_inf_nan=False` and bound `position_mm` to about ±envelope.

**10. Run limits have no upper bound** (contract)
- **Where:** `contract.py` lines 370-371, 386 and 540-541.
- **How:** `budget_evals` and `wall_limit_s` are unbounded above. An agent can tie up the pool for hours (hard limit 2; Phase 3c item 6).
- **Fix:** cap them, for example wall ≤ 600 s and evals ≤ 50000.

**11. Feasible briefs are wrongly marked unsupported** (core)
- **Where:** `briefs.py:97`, and the same check in propose_layout.
- **How:** a part with "no published full size" makes the whole brief unsupported even when the part is external (antennas, sun sensors) and is never packed. This is why `deployables-12u-eo-xband-wings` is unsupported.
- **Fix:** apply the check to packed roles only.

**12. The CoM fix hint is misleading** (core, `cli.py` lines 191-195)
- **How:** it prints "move <one part> 5.12 mm", but moving one part by d shifts the CoM by only (m_i/M)·d.
- **Fix:** for CoM failures, render the hint as "shift the centre of mass of the packed parts X mm along ±axis". Also fix the "0 of 0 checks pass" readout for failed variants.

**13. propose_layout drops the brief's slot and subsystem** (core)
- **Where:** `core.py:269`.
- **How:** for example, a radio the brief lists as `payload` falls back to `comms`, so `required_subsystems` can fail wrongly on agent proposals.
- **Fix:** carry over the brief's slot and subsystem for matching catalog ids, validated as in item 2.

**14. Hardening** (core, low)
- A part with no catalog mass would get a density-based mass in the CoM check with no ASSUMED label. The current catalog has no packed part like this, but treat `mass_kg is None` as withheld (NOT ASSESSABLE).
- A worker that outlives the parent's deadline can still write certificate.json into a variant already recorded `timed_out`. Item 4 covers this if certificates are written only in the parent after the gate.

**15. Brief paths can read any file** (surface/core, low)
- **Where:** `briefs._resolve_path`.
- **How:** it accepts absolute paths and any file over REST, MCP and the CLI.
- **Fix:** restrict to `.json` files under the repo or `T2S4_CWD`.

**16. The benchmark reports the wrong variant** (bench, `benchmarks/backends/v4.py:124`)
- **How:** it reports the first `done` row, and because of item 6 that is v1-s1 for `simple-3u-amateur-relay` and `simple-6u-science-chameleon` (4/8) instead of v4 (6/8 and 5/8). Failed checks and constraints_met_share are computed on the worst variant.
- **Fix:** item 6, plus choose by (certified, checks_passed, fill). Then regenerate `benchmarks/results/2026-11-15-v4-rules.{json,md}`.

**17. "(not checked)" is printed for checks that ran and failed** (bench, `benchmarks/runner.py:328`)
- **How:** an inconclusive failure is rendered as "(not checked)" even though `layout_validated` and the others were checked and failed. That misreports the result.
- **Fix:** render it as "(inconclusive: search found none)".

**18. The "4 of 4 correctly rejected" headline is weaker than it reads** (bench)
- **How:** 2 of the 4 infeasible briefs are rejected only through `required_subsystems`. That check fails because the rules proposer adds no parts, not because the brief is infeasible, yet `CONCLUSIVE` (`v4.py:35`) counts it as a "no".
- **Fix:** mark `required_subsystems` and `required_parts` inconclusive for the rules proposer, or footnote the headline.

## Plan-level gaps (Phase 3c and the slice)
- `docs/agent/03-mcp-migration.md` is missing. The spec references it, and it is 3c item 1.
- There is no Claude-Code-driven MCP end-to-end test, only a scripted one. That test is the 3c "done when".
- No tool-design comparison (3c item 7).
- The slice acceptance ("≥1 of 6 certified") is met only on a brief the V4 builder wrote (`v4/fixtures/briefs/v4-demo-3u-small-modules.json`). On the spec's brief, `simple-3u-amateur-relay`, 0 of 6 certify (stated honestly in the README). The progress log should say so.

## Repro scripts (run with cwd `<worktree>/backend` and the main `backend/.venv` python, passing the worktree path as the argument)
- /private/tmp/claude-501/<project>/8bd23559-da1e-494e-8dff-daa5dfb87067/scratchpad/attack1b.py: duplicate ids (item 1).
- /private/tmp/claude-501/<project>/8bd23559-da1e-494e-8dff-daa5dfb87067/scratchpad/attack3.py: slot exploit (item 2).
- /private/tmp/claude-501/<project>/8bd23559-da1e-494e-8dff-daa5dfb87067/scratchpad/attack1.py: NaN and inf poses, and re-proposing a packer layout (items 7 and 9).
