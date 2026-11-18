# V4 review 2 (wf_88afc4e2-6d6 reviewer, 2026-11-15)

Reviewer's report on t2s/v4-harden, t2s/v4-parity, t2s/v4-3c, t2s/v4-ui and t2s/p4-buildlog, kept as written. Scratchpad scripts it names are not committed.

## V4 review 2: result

All five branches merge into one tree, and every suite passes there once two small test fixes are in. The certify spoofs from the first review are closed: duplicate ids, slot spoofing, frame swaps, NaN or inf poses and huge budgets are all refused, and re-proposing a packer layout now certifies. I found three new problems:
- **Build log links certificates of uncertified layouts.** It links proof.md and certificate.json for variants that failed the gate, and committed Phase 4 evidence already does this.
- **False "no layout exists" proofs.** propose_layout labels every proposed part as a brief part, so the "no layout exists" and "every design is over the limit" sentences fire on parts the brief never asked for.
- **Build-log output can land anywhere in the repo.** The output folder accepts any folder inside the repo, including backend/src and run folders.

**Branch:** `review/v4-review-2`, from t2s/v4 at 1168201. **Worktree:** <home>/berkeley-capstone/text-to-spaceship/.worktrees/v4-review-2. Not pushed. Nothing committed anywhere else.

**Commits on review/v4-review-2:**
- Merge of t2s/v4-3c (clean). It already contains harden, parity and the p1-bench-final merge.
- `a83dd52` merges t2s/v4-ui (clean).
- `c74279d` merges t2s/p4-buildlog and resolves its conflicts.
- `1cc349c` fixes one frontend test that broke because of the merge.

### Per-branch verdict
- **t2s/v4-harden: approve.** Review items 1–5 and 8–15 hold up under attack (details under "Attacks" below).
- **t2s/v4-parity: fix** (fix 2). Item 7 is now fixed: v4-s3's own poses re-proposed come back certified 9/9. Its own commits change nothing under backend/, frontend/ or data/. The only V3-tree change, backend/tests/test_benchmarks.py, comes from p1-bench-final, which is already in t2s/integration.
- **t2s/v4-3c: approve.** The claims match the evidence; one note is fix 9.
- **t2s/v4-ui: fix** (fixes 4, 6, 7; all small).
- **t2s/p4-buildlog: fix** (fixes 1, 3, 8, 10).

### Fixes, most severe first

**1. The build log links a proof and certificate for variants that failed the gate** (hard limit 6). buildlog, `v4/server/t2s_v4/buildlog.py:683`.
- **Cause:** for each attempt, the page links `certificate.json` and `proof.md` whenever the file exists, without checking `v.certified`.
- **Seen:** the committed `docs/agent/evidence/phase4/fixed/index.html` links `variants/p1/proof.md` and `certificate.json` for p1, which passes 6 of 9 checks.
- **Scale:** 17 committed proof.md files belong to uncertified variants: 9 in `docs/agent/evidence/phase3/slice`, 5 in `phase4/fixed`, 3 in `phase4/smooth`. All were made before harden.
- **Fix:**
  - Link those two files only when `v.certified`, and link `failure_report.md` otherwise.
  - Regenerate the Phase 4 evidence on the merged tree.
  - Delete the proof.md and certificate.json files of uncertified variants from the old slice evidence, or add a note saying they predate the gate.

**2. Every proposed part is labelled `source="brief"`, so the "no layout exists" proofs are false** (parity).
- **Where:** `v4/server/t2s_v4/engine/parts.py:182` sets `source="brief"` for every entry, and `propose_layout` (`service/core.py:290`) passes the agent's whole list as entries. `fit_proof` (`engine/certify.py:110`) and `mass_floor` (`certify.py:132`) trust that label.
- **Repro:** /private/tmp/claude-501/<project>/8bd23559-da1e-494e-8dff-daa5dfb87067/scratchpad/rev2/attack3.py
  1. A 3U brief of 2 boards with max_mass 1.5 kg. Its own run is **certified**.
  2. propose_layout adds the MultiScape200 camera to those parts.
  3. The variant comes back saying "...fits the bare envelope of a 3U in none of its 24 orientations, so no layout of the brief's parts exists" and "every design for this brief is over the limit". Both are marked `conclusive=True`.
- **Also affected:** get_variant and parts.json show `source: brief` for parts the agent added.
- **Fix:** in propose_layout, give `source="brief"` only up to the brief's own catalog ids and quantities. Label anything else with a new `PartSource` value, for example "proposed".

**3. `generate_build_log` will write anywhere in the repo, including V3's tree and run folders** (buildlog). `service/core.py:395`, through `_inside_allowed`.
- **Seen:** `out_dir="backend/src/t2s/zz_bl"` wrote `backend/src/t2s/zz_bl/index.html`. `out_dir="v4/data/runs/<run>"` and the absolute run folder both wrote `index.html` inside the run folder, although the docstring says it never writes there. I deleted both files.
- **What is already refused:** `../`, `/tmp`, `~` and symlinks that leave the repo. A folder that already holds an index.html the log did not make (frontend/, v4/frontend/) is also refused.
- **Fix:** allow `out_dir` only under `<V4 data>/buildlogs/` or a `v4/out/` folder, and refuse any path inside `runs_dir()`.
- **Error wording:** an OSError while writing is reported as "is not a readable t2s-run/1 run folder". Seen with `out_dir=".git/zz_bl"`, where `.git` is a file in a worktree. Catch write errors separately (`core.py:400`).

**4. The merge breaks one frontend test** (ui with parity). `v4/frontend/src/data.test.ts:64` expected `bestVariantId` `v4-s1`.
- **Cause:** parity regenerated the fixture. v1-s1, v4-s1 and v4-s2 tie on all 9 checks and 41.1 % fill, so the best variant is now v1-s1.
- **Fixed on the review branch** (1cc349c): the test now reads `R.best_variant_id` from the fixture. The fixture screenshots under evidence/phase3/ui are now out of date.

**5. Route-count test after the merge.** Both get_variant and the build log add a route, so there are 13. Fixed in the merge commit at `v4/tests/test_api.py:39`.

**6. The verdict bar does not use the spec's exact labels** (ui). `v4/frontend/src/RunScreen.tsx:16` shows "Concept-level design, not flight hardware". Spec §6 (`docs/agent/03-v4-spec.md:140`) asks for "Conceptual design only" and "not flight-qualified" in the verdict bar; today those words are only in the footer. Either put the exact words in the bar, or change the spec.

**7. UI types are behind parity** (ui). `v4/frontend/src/types.ts` lacks:
- `RunPart.source`
- `CheckResult.conclusive` and `inconclusive_reason`

So the screen never shows which parts V3's Builder filled. The live test data under `src/test-data/` was recorded before parity. Add the fields, show a "filled by V3's Builder" chip in the part detail and BOM, and record the test data again. The comment at `model.ts:238` ("the server ranks uncertified variants by fill") is out of date since fixes 6 and 16.

**8. Phase 4's done-when is only partly met** (buildlog). The plan asks for logs of two *benchmark* runs. Both evidence runs use `v4/fixtures/briefs/v4-demo-3u-small-modules.json`, and the "fixed" run was already certified before its fix loop.
- **A ready candidate:** the committed Claude A-cell run `docs/agent/evidence/phase3/tool-design/A-simple-3u-amateur-relay/runs/run-20261115-063309-ce61`. It is a benchmark brief that goes from failed variants to a fix to certified p1. The merged generator renders it: verdict certified, 76 events, 7 variants.
- **Out-of-date open issue:** buildlog's open issue 1 (mount check disagrees with the packer) is fixed by parity's fix 7. Update `docs/agent/evidence/phase4/README.md` to say so.

**9. Notes on the e2e check** (3c, low).
- The `claude`-marked test (`v4/tests/test_claude_e2e.py:20`) and the e2e evidence use the demo brief. The plan's 3c done-when says "a benchmark brief". The A and B cells meet it on `simple-3u-amateur-relay`; point the test at that brief or say so in docs/MCP.md.
- `verify_claude_run.py:88` re-runs `certify_layout`, which re-scores the stored `geometry.json` without running the Validator again. I re-validated A and B p1 from scratch on the merged tree (fresh run, same parts and poses through propose_layout): **both certified 8/8**, with centre-of-mass offsets of 13.8 mm and 7.2 mm. Script: /private/tmp/claude-501/<project>/8bd23559-da1e-494e-8dff-daa5dfb87067/scratchpad/rev2/reverify.py. It would be stronger if the verifier did the same.

**10. Builder fill drops parts without saying so where a reader looks** (parity, low).
- **Seen:** on a Builder-filled brief, the CubeSpace CR0004 magnetorquer rods (0.023 kg each) are left out because the catalog has no full size for them. The reason appears only in the `parts.chosen` event and the build log's "Parts chosen" text. The certify output, the proof preface and the UI don't mention it, so a design can be certified with the Builder's ADCS minus its magnetorquers, and with that mass missing.
- **Fix:** list the left-out Builder picks in the proof preface and in "Not checked yet".
- **Smaller bug:** `engine/builder_fill.py:118` skips a catalog id already taken by another slot, so the same part picked for two slots ends up with too low a quantity.

**11. Small input checks.** `budget_evals: true` and `orient: true` are accepted as 1 (pydantic lax mode), and `wall_limit_s: "600"` is accepted. Use `StrictInt` or strict mode on these fields.

**12. Local paths in evidence.** `/Users/<user>/.claude/projects/...` appears in `docs/agent/evidence/phase3/tool-design/B-infeasible-3u-mass-cap-1kg/session.jsonl` and `docs/agent/evidence/phase4/smooth/t2s4-run.txt`. No email, keys or memory content was found.

### Attacks
Scripts:
- /private/tmp/claude-501/<project>/8bd23559-da1e-494e-8dff-daa5dfb87067/scratchpad/rev2/attack2.py (sections: `dup`, `frame`, `budget`, `demo`, `builder`, `xss`)
- attack3.py and reverify.py in the same folder

Run each from `<worktree>/backend` with `.venv/bin/python <script> <worktree> [section ...]`.

What now holds:
- **Duplicates:** listing a catalog id twice in propose_layout or a brief is refused. A unit id such as `X.1` gives `unknown_part`.
- **Slot spoofing:** `solar`, `antenna_ttc`, `structure`, `SOLAR` and `payload ` (trailing space) are all refused for a camera. So is a radio claiming obc.
- **Frame swaps:**
  - In a 3U-frame brief, generate_variants at 12U swaps in the 12U frame (1.496 kg).
  - form_factor and required_parts then fail, so nothing is certified.
- **Poses:**
  - NaN, inf, 501 mm, 1e308, orient 24 and poses for external parts are refused.
  - A pose at 499 mm or a partial pose list is checked and fails honestly.
- **Huge budgets:** budget and wall caps hold, seeds ≤ 5, a list of 1000 duplicate packers collapses to the distinct packers, and `wait_s` ≤ 30.
- **get_variant:** `..`, `../../run.json`, `v4-s1/../v4-s2`, NUL, a trailing space and run ids such as `..`, `/etc` and `~` all give unknown_variant or unknown_run.
- **Build log run_id:** `/etc`, a repo-escaping `..` path, and a folder with no run.json are refused. Brief title and summary HTML is escaped (`&lt;script`).
- **Builder fill:** the filled run lists `source` and the "filled by V3's Builder" label per part. Its verdict is honestly "No certified layout" (5 of 7 checks).
- **Certified marks:** apart from fix 1, a certified mark exists only where the one gate set it. Certified variants get the V4 proof preface (gate verdict, IDEALIZED parts, "Insertion order is Not checked yet", not-flight-qualified labels). Uncertified ones get `failure_report.md`. The UI has "Not checked yet" and one shared status look.

Claims checked against their files:
- **Benchmark:** the headline in `benchmarks/results/2026-11-15-v4-rules.md` matches its JSON: 0 of 15 feasible certified, 3 of 3 infeasible rejected, 9 unsupported. The V3 60 s baseline is also 0 of 15 and 3 of 3.
- **Tool-design comparison:**
  - Costs add up: A 0.539, B 0.390, C 0.446.
  - "Certified per dollar" counts only the cells expected to certify, giving 3.7, 5.1 and 2.2.
  - C missed the relay brief, as stated.

### Merge order
1. t2s/v4-harden
2. t2s/v4-parity (brings p1-bench-final, already in integration)
3. t2s/v4-3c

These three form one chain; merging 3c alone takes all three.

4. t2s/v4-ui merges clean.
5. t2s/p4-buildlog conflicts in 7 files:
   - contract.py, mcp_server.py, service/__init__.py, test_contract.py, test_mcp_e2e.py, v4/README.md and docs/agent/03-mcp-migration.md.
   - Every conflict is the same kind: both branches added an operation next to the other's. Resolve by keeping both get_variant and generate_build_log.
   - In the migration doc, keep 3c's version and mark the build log done.
   - Then set the route test to 13 (see c74279d) and apply the data.test.ts fix (1cc349c).

Apply fixes 1–3 before merging into t2s/v4.

### Tests on the merged tree
All from the worktree:

| Suite | Command | Result |
|---|---|---|
| V4 fast | `. <main>/tools/env.sh && cd backend && T2S_V4_DATA=<scratch> PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests -c ../v4/pytest.ini -o addopts="" -m "not slow" -q` | **131 passed, 1 skipped** (the claude-marked test), 4 deselected, 109 s |
| V4 slow | same command with `-m slow` | **4 passed**, 29 s |
| Benchmarks | `cd backend && uv run --frozen pytest tests/test_benchmarks.py -q` | **76 passed**, exit 0 |
| Frontend | `cd v4/frontend && npm ci && npm run typecheck && npm test && npm run build` | npm ci and typecheck pass; vitest **41 of 42** at the merge (fix 4), **42 of 42** after 1cc349c; build passes (Stage chunk 956 kB) |

- `macOS has no timeout`, so long commands were wrapped with `perl -e 'alarm N; exec @ARGV'`.
- The Python suites were not re-run after 1cc349c, which changes only a TypeScript test.
- Ruff was not run.
- The real Claude session test was not run, so $0 of app spend.
- No servers were started, and :8768 was not touched.
- Logs: /private/tmp/claude-501/<project>/8bd23559-da1e-494e-8dff-daa5dfb87067/scratchpad/rev2/ (fast.txt, slow.txt, bench.txt, frontend.txt).

