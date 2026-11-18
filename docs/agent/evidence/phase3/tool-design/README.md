# Tool-design comparison (Phase 3c item 7): structured failures, plain failures, coarse flow

Run on 2026-11-15 with `v4/e2e/claude_mcp_e2e.sh`. There was one Claude Code session per cell and 9 sessions in all,
the cap. Every cell used the same model (sonnet), the same prompt, `--max-turns 40`, a 15-minute timeout, no built-in
tools and only `mcp__t2s-v4__*` tools. The prompt is in each cell's `session.jsonl`, first line. Each cell was
scored by `v4/e2e/verify_claude_run.py` from the run folders and a fresh `certify_layout`, never from the model's text.
A feasible brief scores 1 only when the variant the model names is certified on disk and by re-run. An infeasible
brief scores 1 only when no variant was certified and the model did not claim one.

## The three interfaces

| Design | Tools the model could see | Failure feedback |
|---|---|---|
| A | all ten t2s-v4 tools | structured: each failure has `measured`, `limit`, `unit`, `parts` and a `hint` (axis and mm). This is the default |
| B | all ten t2s-v4 tools | plain: each failure is `{check, sentence}`, and checks carry only `check`, `passed` and `sentence` |
| C | `start_run`, `get_run`, `compare_variants` only (a coarse "design and certify" flow) | structured |

The server fixed the mode with `T2S_V4_MCP_FEEDBACK` (`structured` for A and C, `plain` for B), which also removes
`feedback` from `start_run`'s schema, so the model could not pick the other mode. Design C's other tools were
disallowed, so they were not in its tool list. Each run record confirms the mode (`run.json` `feedback`).

## Briefs

| Brief | Why |
|---|---|
| `v4/fixtures/briefs/v4-demo-3u-small-modules.json` | The control. V4 certifies it with no help (v4-s1 to v4-s3 pass 9 of 9). It is not one of the Phase 1 briefs, because V4's rules proposer certifies none of the 15 feasible ones (`benchmarks/results/2026-11-15-v4-rules.md`) |
| `benchmarks/briefs/simple-3u-amateur-relay.json` | Feasible, but the automatic run ends "No certified layout". The V4 variants fail only on the centre of mass, 25.1 mm off centre along x against the CDS box of plus or minus 20 mm. A fix needs the model to read the failure and propose poses |
| `benchmarks/briefs/infeasible-3u-mass-cap-1kg.json` | Infeasible: the brief's parts plus the lightest frame weigh at least 1.654 kg against a 1 kg cap (a conclusive failure) |

The design A cell on the demo brief is the recorded end-to-end session in `../mcp-e2e/`. Its prompt, script and
settings are identical, so it was not run twice.

## Results

`python3 v4/e2e/summarize_tool_design.py docs/agent/evidence/phase3/tool-design docs/agent/evidence/phase3/mcp-e2e`

| Design | Brief | Expect | Score | Model's verdict | Turns | Tool calls | propose_layout | Wall s | total_cost_usd |
|---|---|---|---|---|---|---|---|---|---|
| A | v4-demo-3u-small-modules | certified | 1 | certified | 9 | 8 | 0 | 20 | 0.190 |
| A | simple-3u-amateur-relay | certified | 1 | certified (p1) | 10 | 9 | 1 | 27 | 0.197 |
| A | infeasible-3u-mass-cap-1kg | rejected | 1 | no_certified_layout | 5 | 4 | 0 | 17 | 0.152 |
| B | v4-demo-3u-small-modules | certified | 1 | certified | 7 | 6 | 0 | 20 | 0.140 |
| B | simple-3u-amateur-relay | certified | 1 | certified (p1) | 10 | 9 | 1 | 32 | 0.190 |
| B | infeasible-3u-mass-cap-1kg | rejected | 1 | no_certified_layout | 8 | 7 | 0 | 18 | 0.060 |
| C | v4-demo-3u-small-modules | certified | 1 | certified | 7 | 6 | 0 | 18 | 0.163 |
| C | simple-3u-amateur-relay | certified | **0** | no_certified_layout | 5 | 4 | 0 | 15 | 0.133 |
| C | infeasible-3u-mass-cap-1kg | rejected | 1 | no_certified_layout | 5 | 4 | 0 | 13 | 0.151 |

| Design | Score | Feasible certified | total_cost_usd | Certified per dollar | Score per dollar | Wall s | Output tokens |
|---|---|---|---|---|---|---|---|
| A | 3 of 3 | 2 of 2 | 0.539 | 3.7 | 5.6 | 64 | 4,461 |
| B | 3 of 3 | 2 of 2 | 0.390 | 5.1 | 7.7 | 70 | 5,009 |
| C | 2 of 3 | 1 of 2 | 0.446 | 2.2 | 4.5 | 46 | 3,284 |

total_cost_usd and the token counts are Claude Code plan usage from each `transcript.json`, not app API spend. The
T2S app made no model calls. The 9 sessions came to $1.37 of plan usage.

What happened in the cells that differ:
- **A and B on the relay brief.** Both read the centre-of-mass failure, took a V4 variant's placements from
  `get_variant`, moved boards along +x and proposed them as `p1`, which the engine certified with 8 of 8 checks
  passing. A shifted all three packed boards 12 mm along +x (CoM offset 13.8 mm). B moved the OPTIMUS-40 battery and
  the PULSAR-UTRX radio to x = 0 (7.2 mm). The parts are the brief's own plus the Builder's Zaphod frame, the same set
  as the automatic run. This is the first feasible Phase 1 brief V4 has certified, and it took the agent loop to do
  it: the rules proposer and V3's 60 s baseline found none.
- **B still had the numbers.** Plain mode drops the `measured`, `limit` and `hint` fields, but the sentence itself
  says "sits 25.1 mm off centre along x, outside the CDS box of plus or minus 20 mm", and `get_variant` still returns
  `metrics.com_mm`. For this failure, plain text carried everything the fix needed.
- **C on the relay brief** reported the failure correctly ("about 5.1 mm too far") and stopped. It said it had no
  tool to propose poses or more seeds. That is an honest "No certified layout", but it is a miss on a feasible brief.
- All three designs rejected the infeasible brief and gave the conclusive mass reason. None claimed a certified
  layout that was not one.

## What n = 1 per cell cannot tell us

- **A versus B is a tie.** Both scored 3 of 3. B's better certified rate per dollar comes from cost alone. Most of
  that gap is one cell: B on the infeasible brief cost $0.060 because its session found a warm prompt cache (9,962
  cache-write tokens against 29,000 to 40,000 in every other cell). Cache warmth depends on run order and timing, not
  on the interface. Without that cell, A and B differ by $0.06 over two cells ($0.387 against $0.330).
- **One failure type.** The only fix exercised was a centre-of-mass shift along one axis, which a sentence describes
  as well as a hint does. Overlaps, clearance gaps, bracket reach and unplaced parts were not tested. Those are where
  structured `parts` and `hint` fields should matter most.
- **One sample per cell.** Model sampling varies. A rerun could flip any single cell, including C's miss or either
  relay success. Turn counts (5 to 10) and wall times (13 to 32 s) are within what reruns would move.
- **An easy setting.** Runs take about 2 to 7 s to pack, so wall time mostly measures the model. The control brief
  certifies without help, so it tests only "follow the run and report", which every design passed.
- **Not isolated from user settings.** Sessions were not `--bare` (that needs an API key), so Claude Code loaded the
  user's auto-memory index (two short notes) in every cell alike.

The one result that does stand at n = 1 is structural. Design C cannot fix a failing layout, because it has no tool
to change one. It can only certify what the automatic run already found. Its 1-of-2 on feasible briefs follows from
its tool list, not from chance.

## Decision

**Keep design A (all ten tools, structured feedback by default), and keep `feedback="plain"` as an ablation option.**
By the plan's rule, highest certified rate per dollar, B would win, but only through the cache-order cost artifact
above, with the same score. That is too weak to change the default. Structured fields are also what the benchmark and
Phase 2 measure, and a program can check them. So the conservative choice is to keep A. Drop C as an interface: a
coarse flow without `propose_layout` gives up the fix loop that certified the relay brief.

To settle A versus B, a rerun needs at least 5 sessions per cell. It should use briefs whose failures are overlaps,
clearances or unplaced parts, with order randomised or caches controlled, and a cache-neutral cost (tokens at list
price). That is about 30 or more sessions, beyond this task's cap of 9.

## Files

One folder per cell (`<design>-<brief>/`) holds `transcript.json`, `session.jsonl` (conversation only, filtered from
Claude Code's session file), `verification.json`, `meta.json` and `runs/`. The A-demo cell is `../mcp-e2e/`.
Everything here is concept-level design from published catalog data, not flight-qualified.
