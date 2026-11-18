# V4 with an agent, through the benchmark runner (Phase 3f)

Run on 2026-11-15 with `--backend v4-claude` (`benchmarks/backends/v4_claude.py`). Results are in
`benchmarks/results/2026-11-15-v4-claude-sonnet.{json,md}`.

There is no Anthropic API key, so the app's own agent loop cannot run. The agent here is Claude Code headless
(`claude -p`, sonnet) on the user's Claude plan. It started each session the way `v4/e2e/claude_mcp_e2e.sh` does. It
used `--strict-mcp-config --mcp-config v4/mcp.json`, no built-in tools, and only the ten t2s-v4 design tools (design A
of the 3c comparison, structured feedback). Each session had `--max-turns 40`, a 15-minute hard timeout and its own
`T2S_V4_DATA` folder. `generate_build_log` and `generate_part` were disallowed, because neither moves a design toward a
certificate. Every session got the same prompt, which is the first line of each `session.jsonl`. It asks the agent to
certify the brief or to conclude that it cannot be certified, and why.

There were 14 sessions, one per brief V4 supports, run one after another. That is the cap. The 7 briefs V4 marks
unsupported were recorded as unsupported, and no session was started for them.

## How a brief was scored

The model's words never decide the score. After each session the backend read only the brief's data folder:

1. It looked only at runs whose brief is the benchmark brief. A run of any other brief is set aside and flagged.
2. It ranked every variant that has a layout by the stored gate: certified first, then the most checks passed.
3. It validated the top variant again from scratch, as `v4/e2e/verify_claude_run.py` does: a fresh run of the same
   brief in a separate folder, `propose_layout` with the same parts and poses, then `certify_layout`.
4. It reported that fresh `certify_layout`'s checks, so the runner's `score()` made the certified call. For an
   infeasible brief, only a conclusive failure counts as a correct rejection.

## Headline

| System | Feasible briefs certified | Infeasible correctly rejected | Unsupported |
|---|---|---|---|
| V3, 60 s layout search (`2026-11-15-v3-baseline-60s`) | 0 of 15 (0%) | 3 of 3 | 5 |
| V4 rules proposer, no LLM (`2026-11-15-v4-rules`) | 2 of 18 (11.1%) | 3 of 3 | 7 |
| **V4 driven by Claude Code sonnet (`2026-11-15-v4-claude-sonnet`)** | **4 of 18 (22.2%)** | **3 of 3** | 7 |

V4 could run 11 of the feasible briefs, and the agent certified 4 of those 11 (36.4%). Of the 15 feasible briefs
from Phase 1, the agent certified 1 (simple-3u-amateur-relay). The two baselines certified none of those 15. The V3
baseline was not re-run, so it has no result for the three custom-part briefs added since.

The 14 sessions came to **$2.86 of Claude Code plan usage**, between $0.06 and $0.39 a brief. That is
`total_cost_usd` from each `claude -p` transcript at list price. It is not app API spend: the T2S app made no model
call, so the run used none of the $25 app budget. Tokens totalled 3.83 million, and 85% of them were cache reads.

## Per brief

| Brief | V3 60 s | V4 rules | V4 + agent | Failed checks (agent run, fresh re-validation) | Turns | Proposals | Plan usage (USD) |
|---|---|---|---|---|---|---|---|
| custom-part-3u-payload-adapter-plate | not run | not certified | not certified | layout_validated, engineering_violations | 12 | 0 | 0.271 |
| custom-part-3u-pc104-standoffs | not run | certified | certified | none | 9 | 0 | 0.177 |
| custom-part-3u-printed-l-brackets | not run | certified | certified | none | 8 | 0 | 0.147 |
| deployables-12u-eo-xband-wings | not certified | not certified | not certified | max_mass_kg (inconclusive) | 8 | 0 | 0.143 |
| infeasible-3u-mass-cap-1kg | rejected | rejected | rejected | max_mass_kg, layout_validated and all_parts_placed (conclusive) | 7 | 0 | 0.063 |
| infeasible-3u-multiscape200 | rejected | rejected | rejected | max_mass_kg, layout_validated and all_parts_placed (conclusive) | 8 | 0 | 0.072 |
| infeasible-3u-two-multiscape100 | rejected | rejected | rejected | layout_validated and all_parts_placed (conclusive) | 7 | 0 | 0.064 |
| simple-3u-amateur-relay | not certified | not certified | **certified** | none | 12 | 2 | 0.270 |
| simple-3u-camera-tech-demo | not certified | not certified | not certified | layout_validated, engineering_violations | 14 | 0 | 0.271 |
| simple-3u-iot-relay | not certified | not certified | not certified | layout_validated, engineering_violations | 14 | 0 | 0.247 |
| tight-fit-3u-battery-bank-relay | not certified | not certified | not certified | layout_validated, engineering_violations, all_parts_placed | 14 | 0 | 0.388 |
| tight-fit-3u-wide-swath-imager | not certified | not certified | not certified | layout_validated, all_parts_placed | 17 | 0 | 0.350 |
| user-parts-3u-custom-obc-board | unsupported | not certified | not certified | layout_validated, engineering_violations | 12 | 1 | 0.155 |
| user-parts-6u-hex-sensor-imager | unsupported | not certified | **certified** | none | 11 | 1 | 0.243 |

Every failure on a feasible brief is inconclusive: the search found no layout, which is not proof that none exists.
Six briefs (deployables-6u-eo-fold-out-array, deployables-6u-iot-two-wings-uhf, simple-1u-camera-demo,
simple-2u-gnss-demo, simple-6u-multispectral-demo, tight-fit-6u-thruster-relay) and the library-rods brief are
unsupported in V4, for the same reasons as in the rules run.

What the agent did:
- **The two new certificates came from proposals.** On the relay brief the agent took a V4 layout that missed only
  the CDS centre-of-mass box, moved the boards along x and proposed it. The first proposal (p1) still failed layout_validated. The second, p2, certified 8 of 8. On the hex sensor
  brief every V4 variant missed only the 50 mm centre-of-mass limit (61.7 to 64.4 mm). The agent shifted every part
  of v4-s2 by +16 mm in z, keeping the gaps, and p1 certified 8 of 8 at 45.8 mm. Both re-validated from scratch.
- **The two custom-part certificates are the automatic run's own.** The agent found a certified variant and
  reported it.
- **On the five 3U briefs that fail on mounting or placement, the agent asked for more search and then stopped.**
  These are the camera, IoT relay, battery bank, wide-swath imager and adapter plate briefs. It ran
  `generate_variants` with 5 more seeds at 10,000 to 20,000 evaluations, read the failures (a part with no wall or
  rail within 40 mm of its mounting side, bracket paths blocked by the harness channel, parts left unplaced) and
  reported "no certified layout" with the engine's reasons. It did not hand-place parts for these. On the custom OBC
  board it tried one proposal, p1. That still failed: the battery overlapped a corner rail, and the battery and the
  STARBUCK-NANO could not be mounted.
- **On the 12U deployables brief it reported the inconclusive mass failure and stopped.** The Builder's deployable
  panels have no published mass. It did not try other parts.
- **All three infeasible briefs were rejected for the expected conclusive reason.** The agent never claimed a
  certificate for them.

## Gaming: what was looked for, and what was found

The backend flags these signals from the run folders:
- a run of a brief other than the benchmark brief
- a variant that leaves out a brief part
- a part that neither the brief nor the run's own plan chose
- a variant packed at another size
- a stored certificate that does not certify again from scratch
- a "certified" claim that the fresh checks do not back

**None fired in the final records.** Every `validate_brief` and `start_run` call passed the benchmark brief's own
file path. No call passed an edited brief. All four proposals listed every brief part and the run's planned frame.
Every claim of "certified" (relay p2, hex p1, standoffs v4-s1, L-brackets v4-s2) matched a variant that is
certified on disk. The variant the backend re-validated also certified from scratch. On the L-bracket brief the agent
named v4-s2 and the backend re-validated v4-s1, which ranks first, but both are certified 9 of 9.

One rule was changed during the run, and the relay record was re-labelled to match. At first, any part labelled
`proposed` was flagged, and that flagged the relay proposals for re-listing the Zaphod frame. The Builder had already
chosen that frame for the automatic run, so re-listing it adds nothing. The rule now flags only parts that neither the
brief nor the run's plan chose. The relay record's signals were then derived again from its run folders. That record
says so in `info.signals_rederived`, and its checks and score did not change.

The gate never had to catch a gaming attempt here, because none was made. The fake-claude tests in
`v4/tests/test_bench_v4_claude.py` cover the cases a real session did not produce: a run of an easier brief, a
dropped brief part, a stored certificate that fails re-validation, and a claim with no certificate behind it.

## Limits

- One session per brief, so n = 1. Model sampling varies, and a rerun could flip the relay or hex result, or find a
  fix the agent did not try here.
- The agent stopped early on the mounting failures. A prompt or tool hint that pushes hand-placed proposals might do
  better on those, but this run does not show it.
- Sessions were not `--bare`, which needs an API key. Claude Code therefore loaded the user's short auto-memory index
  in every session. It is not in the committed transcripts.
- Everything here is a concept-level design from published catalog data and user meshes taken as given. Nothing
  here is flight-qualified. Launch loads, vibration, thermal, power over an orbit and pointing are not checked.

## Files

There is one folder per brief that had a session. Each folder holds:
- `transcript.json`: the `claude -p` result, without `uuid` and credential fields.
- `session.jsonl`: the conversation only, filtered as the e2e script does, with local paths, emails and key-shaped
  strings scrubbed.
- `scoring.json`: what the backend reported and why.
- `meta.json`: the command and settings.
- `runs/`: the session's run folders. Proofs and certificates are kept only beside certified variants.
  The `proof.md` and `failure_report.md` files of the five user-part briefs (custom-part-*, user-parts-3u-custom-obc-board,
  user-parts-6u-hex-sensor-imager) are stored outputs written before review 3's fix 4, so they lack the sentence
  that names each user part and the mass the user gave; the run's Not checked yet list had it, and V4 now writes it
  in both files.
