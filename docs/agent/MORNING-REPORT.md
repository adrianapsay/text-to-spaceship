# Morning report: overnight run of the T2S execution plan

Run of `docs/agent/T2S-EXECUTION-PLAN.md`, 2026-11-15, about 03:35 to about 10:45 (America/Los_Angeles). The full log is
`docs/agent/PROGRESS.md`, and what the run couldn't do is in `docs/agent/LIMITATIONS.md`. Everything is on local
branches: nothing was pushed, and nothing was committed to main, v3, v3-macos, ui-experiments or Daniel's branches.
All results are concept-level and not flight-qualified.

**Read first:** `docs/agent/03-v4-vs-v3.md` (on `t2s/v4`), then watch `docs/agent/evidence/phase3/demo/v4-demo.webm`.

## 1. What got done

| Phase | Status | Branch, commits | Main output |
|---|---|---|---|
| 0 Orientation | Done | `t2s/adrian-wip-snapshot` `f0f6679`..`381a8bd` | `00-orientation.md`, 11 resource notes in `docs/agent/resources/` |
| 1 Brief benchmark | Done (V3 baseline); model runs blocked | `t2s/p1-bench-final` `4a4a1f6`, merged in `t2s/integration` `85ea846` | `benchmarks/` (format `t2s-brief/1`, runner, 21 briefs, 79 tests), V3 baseline results |
| 2 Model comparison | **Blocked**: no API key | none | none |
| 3 V4 | Done, merged in `t2s/v4` (last code and docs commit `cc379c7`; review-3 fixes `373a6d6`..`7b8bed9`) | `t2s/v4-*` branches, reviews in `review/v4-review{,-2,-3}` | V4 server (one service layer, REST/CLI/MCP), Stage Run screen, Brief screen, 3D view, variants explorer, agent benchmark, V4-vs-V3 write-up |
| 4 Build log | Done | in `t2s/v4` | `generate_build_log` op; evidence on two benchmark briefs in `docs/agent/evidence/phase4/` |
| 5 Part generation | Partly done | `t2s/p5-cad`, merged in `t2s/v4` | Sandboxed build123d runner (`v4/cad`), `generate_part` op; 2 of 3 custom-part briefs certify |
| 6 FEA run log | Done | `t2s/p6-fea-log`, merged in `t2s/integration` `e88d8f1` | Every CalculiX/NGSolve solve logs one JSON record; `docs/fea-run-log.md` |
| 7 PLE fit (optional) | Done, read-only | `t2s/integration` `939814c` | `docs/agent/07-ple-fit.md`: weak fit, spike first |

Branches to know: **`t2s/v4`** has everything (V4 plus all phases); `t2s/integration` has Phases 0, 1, 6, 7, the spec
and this report. V3 is unchanged except for Phase 6's logging decorator, and its test suite passes (517 passed, 27 skipped, 0 failed on the final V4 tree).
On the final `t2s/v4` tree: the V4 suite (fast and slow) passed 222, skipped 1 (the opt-in real Claude session test);
the benchmark tests passed 79; the frontend typecheck, the vitest run (78) and the build pass (vitest and build from the review-3 fixer's run on the same code).

## 2. Key results

**Benchmark** (21 briefs; "certified" means Stage 2 VALIDATED and every check passed; rejections count only when a check
conclusively failed):

| Who drives the app | Feasible certified | Infeasible rejected for the expected reason | Unsupported |
|---|---|---|---|
| V3, rules, 60 s | 0 of 15 | 3 of 3 | 5 |
| V4, rules | 2 of 18 | 3 of 3 | 7 |
| V4, Claude Code (sonnet) over MCP | **4 of 18** | 3 of 3 | 7 |

- On the 9 briefs all three ran, V4 rules matches V3 and does not beat it. V4's two extra certificates come from user
  STL parts, which V3 can't take.
- The agent certified 2 briefs neither rules run could: the 3U amateur relay and the 6U hex-sensor imager. It did it by
  moving parts with `propose_layout` after reading the structured check feedback. Each certificate was re-validated
  from scratch. One session per brief (n = 1), so treat it as a signal, not a rate.
- Nearly every miss is *inconclusive*, not a proven failure: CR0004 rods with no published size, deployable panels with
  no published mass, and 96 x 90 mm PC/104 boards that only fit on edge in a 3U frame model.
- **Model comparison:** not run (Phase 2 blocked, no API key). The only model in the loop is Claude Code sonnet, on the
  Claude plan.
- **Tool design (3c):** 9 sessions. Structured failure feedback 3/3, plain 3/3, coarse tools 2/3. Kept structured.

**Screenshots to look at first** (`docs/agent/evidence/phase3/before-after/`, on `t2s/v4`):
`pair-design-vs-run.png`, `pair-analysis-vs-checks.png`, `pair-pack-vs-stage.png`, `pair-mission-vs-brief.png`.
The audit (`docs/agent/evidence/phase3/audit-v4/README.md`): 0 px sideways scroll on all 12 page loads, no console
errors, contrast lowest 6.28:1, detector clean except one finding judged false. Dark theme only (the spec puts light
out of scope).

**Demo video:** `docs/agent/evidence/phase3/demo/v4-demo.webm` (36.6 s: brief, run, checks, exploded view, BOM).

**Try it:** `v4/README.md` on `t2s/v4` (CLI `v4/t2s4`, MCP config `v4/mcp.json`, API on :8769).

## 3. Resources

The mid-run check (logged in PROGRESS at 09:45) found nothing contradicted.
- **Shaped the work most:** PLE (strict certified headline, share of checks only as a diagnostic), Hartmann (run
  records with versions and hashes, multiples via variant sets), gripper build log (Phase 4 story page), Impeccable
  (detector at two widths, before/after, design judge of 3 directions), Superpowers (slice as first red test, worktree
  per builder, review after each wave), CAD as Code (Phase 5 runner), AI surrogate note (Phase 6: log now, no surrogate
  as certifier).
- **Deserve more attention:** drawings (Drafter; deferred in the spec), the Arduino site's guided brief flow and term
  tooltips, Hartmann's failure taxonomy, a held-out error metric before any surrogate, and cad-as-code's bracket
  parameter search.
- **Traceability is thin in commits:** the spec has ≥ 14 "Inspired by" lines, but only 3 of ~98 commits do.
- The plan asked for a resource check after Phase 3b too; it was skipped, so the one before this report is the only one.
- Slack and LinkedIn sources could not be opened; their summaries were used and marked unverified.

## 4. Subagents

64 subagents in 7 workflows plus 8 single agents. The 23 `claude -p` sessions (Claude Code sonnet driving V4
through MCP, 9 in 3c and 14 in the agent benchmark) aren't subagents: they are the app under test.

| Workflow / agent | Phase | Agents | Roles and models | Tokens |
|---|---|---|---|---|
| `wf_f8796aed` | 0 | 19 | 7 code scouts (Haiku; 3 failed their output schema), 11 resource researchers (Sonnet), 1 synthesizer (Opus) | 1.28M |
| `wf_71a21d1e` | 0 | 4 | 3 scouts re-run on Sonnet, 1 orientation update | 0.29M |
| `wf_ce265a7f` | 1 | 8 | runner builder (Opus), 5 brief writers (Sonnet), reviewer (Opus), fixer (Opus) | 1.07M |
| `wf_c91067e7` | 3a | 4 | V3 audit (Sonnet), spec writer, reviewer, fixer (Opus) | 0.40M |
| `wf_343725fa` | 3b, 3d | 9 | contract, core, MCP+REST, judge, reviewer (Opus); 3 UI designers and benchmark backend (Sonnet) | 1.57M |
| `wf_88afc4e2` | 3, 4 | 7 | harden, parity, 3c, UI, build log, reviewer (all Opus) | 1.85M |
| `wf_a1efd7a8` | 3, 4, 5 | 5 | fix2, ui2, agent bench, prove, review 3 (all Opus) | 1.42M |
| Single agents | 5, 6, 7, fixes, check | 8 | Phase 5 CAD, Phase 6 FEA log, review-3 fixer and others (Opus); Phase 7 PLE fit and resource check (Sonnet) | 1.24M |

By model, roughly: Opus about 31, Sonnet about 26, Haiku 7. Haiku couldn't fill the larger output schemas, so Haiku was
used only for simple scouting after that.

## 5. Spend and time

- **T2S app LLM spend: $0.00 of $25.** No API key, so the app made no paid model calls.
- **Claude plan usage by `claude -p` sessions** (the app under test, not subagents): about $1.38 (3c, 9 sessions) +
  $2.86 (agent benchmark, 14 sessions, 3.83M tokens, 84.8% cache reads) = **about $4.24**.
- **Subagent tokens:** about 9.1M across 64 subagents (Claude plan, not app spend): workflows 7.9M, single agents 1.2M.
- **Time:** about 7 h 10 min wall clock (03:35 to 10:45). Longest wave: 2 h 40 min (wave 4). caffeinate (`-ims`, 8 h) ends about 11:38; the display may sleep, the system doesn't.
- V3's own server on :8768 was paused at 05:36 (a 4-worker search had run 90 min at load ~50); it is still up.

## 6. Blocked, and what Adrian needs to decide or provide

1. **An API key** in `.env` and a real budget, to unblock Phase 2 (model comparison) and Phase 1's model runs.
2. **Placeholder parts:** tolerate small placeholder parts (CR0004 rods, panel masses) as inconclusive-but-OK, or find
   published sizes and masses? This decides most of the benchmark.
3. **Real PC/104 board CAD** (corner notches) or a stack-mounting model, so 3U briefs can reach Stage 2.
4. **Subsystem colours:** V4 uses DESIGN.md's colours. The UI agent proposes a colour-blind-safe palette
   (`docs/agent/evidence/phase3/ui2/colour-proposal.md`). Approve it, or keep DESIGN.md.
5. **Merging:** whether and how `t2s/v4` goes to a shared branch. The run made no commits to shared branches.
6. Several run-created branches can be deleted once `t2s/v4` is accepted (`t2s/v4-*`, `t2s/p1-*`, `review/*`).
   Their worktrees are in `.worktrees/` (gitignored).

## 7. Recommended next steps

1. Decide items 2 to 4 above. Placeholder parts and 3U board mounting decide most of the benchmark.
2. Look at `t2s/v4`: run `v4/t2s4 run <brief>` or the UI (`v4/README.md`), and read `docs/agent/03-v4-vs-v3.md`.
3. With an API key: Phase 2 model comparison through `benchmarks/run.py`, plus repeat agent runs per brief (n ≥ 3) to
   turn 4 of 18 into a rate with a spread.
4. V4 gaps that most move results: library parts in briefs (adapter), PC/104 stack mounting, published CR0004 size.
5. From the resource check: drawings output (Drafter), a guided brief flow with term tooltips (Arduino site), a bracket
   parameter search for generated parts (CAD as Code), and an "Inspired by" line on significant commits.
6. Small UI items: a live run's title still shows the brief id; no skip link; the checks panel at 900 px doesn't show
   it scrolls.
7. Phase 7, if wanted: a small spike to get PLE dataset access and read `data-hall-mep-routing` before committing.
