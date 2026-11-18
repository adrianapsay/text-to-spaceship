# Text-to-Spaceship: overnight execution plan for Claude Code

Owner: Adrian Apsay (Text-to-Spaceship, Berkeley Co-Design Lab)
Companion file: `docs/third-brain-resources.md` (every resource with its links and notes)

---

## Read this first: scope and approach

Three directions from Adrian override any more cautious reading of this plan:

1. **A complete redo of the app and UI is approved**, as long as it follows from the resources. Build it as **V4** (see Phase 3). Be ambitious.
2. **Go big with subagents.** You are the **conductor**, not the only worker. Run many subagents in parallel: scouts, builders, testers, reviewers, designers and experimenters. Run competing approaches side by side and keep the best. The advisor's weekend-project prompt asks for this explicitly: tens of agents, about 30 experiments, conductor/builder/tester/reviewer roles, a mix of Haiku/Sonnet/Opus, "run a company of agents."
3. **Keep reading the resources, all night.** Don't rely on the summary file alone. Open and read the actual sources, and come back to them at every phase, because they relate directly to this project and should shape it. Every design decision should be traceable to a resource, to the benchmark data, or to a stated reason (see "Resource-driven work").
4. **Keep the CLI/MCP and make it much better.** The agent interface matters as much as the UI. The CLI, the MCP server and the UI all run on one shared API, and failures come back as structured feedback the agent can act on (Phase 3c).

---

## How to work

**This plan runs unattended overnight.** Nobody will answer questions. Work through the phases without stopping for approval, within the hard limits below. When a decision could go either way, pick the more conservative option, write down why in the progress log, and keep going.

### Hard limits (never cross these)
1. **Run budget:** total paid model/API spend *by the T2S app itself* (the LLM calls the app's agent loop makes in benchmark runs and in Phase 2) must stay under **$BUDGET_USD = 25** *(Adrian: edit this before starting)*. Track it in the progress log. If the next run would exceed it, shrink the run or skip it and log why. Claude Code subagents run on the Claude plan, not this budget. If you hit a usage or rate limit, wait and retry rather than quitting.
2. **Time:** no single command runs longer than 45 minutes. Run long jobs in the background with a timeout and log their output to a file.
3. **Git:**
   - Never commit to `main` or the shared team branches (`v3`, `v3-macos`, `dadmehr_*`).
   - Never push, force-push, rebase shared history, or delete branches you didn't create.
   - Work on local branches named `t2s/<slug>`. Give each subagent its own **git worktree** and branch.
   - Commit after every completed task, so the night can be reviewed and reverted step by step.
4. **Nothing outside the repo:** no Slack, GitHub pushes, emails, deployments, or installs outside the project environment. Don't delete files you didn't create. Don't modify Daniel's branches or data in place; copy what you need.
5. **Secrets:** read API keys only from the existing `.env`/environment. Never print, log or commit them.
6. **Honest claims:** T2S designs are concept-level, not flight-qualified. Never present unchecked properties (launch loads, vibration, thermal, power over orbit, pointing) as verified, in code, UI or docs.
7. **V3 stays working.** It is the fallback and the baseline V4 is measured against. Don't delete or break it.

### Working rules
- **Progress log:** keep `docs/agent/PROGRESS.md` current, with timestamped entries for:
  - each task or subagent dispatched and finished
  - decisions and the resource or data behind them
  - spend so far
  - blocked items
- **Blocked? Skip, don't stall.** Log it under "Blocked" with what's needed, then move on. No more than 3 attempts at the same failure.
- **Don't break what exists.** Existing tests keep passing, new code gets tests, and the app must still start before a task counts as done. If tests can't be kept green, revert that commit and log it.
- **Verify, don't claim.** "Done" means you ran it and saw the result. Save evidence (test output, screenshots, results files) under `docs/agent/evidence/<phase>/`.
- **Priority if time runs short:** Phase 0 → 1 → 3 (V4) → 2 → 4 → 6 → 5. Phase 7 is read-and-report only.

---

## Subagent orchestration

You (the main session) are the **conductor**: plan, split work, dispatch, review, merge, log. Write little code yourself. Push work out to subagents and keep your own context for coordination.

### Roles and models
| Role | Model | Job |
|---|---|---|
| **Scout** | Haiku | Read one part of the codebase or one resource; return a tight summary with file paths |
| **Researcher** | Sonnet | Read a resource in depth (paper, book chapter, site, repo) and extract concrete, project-specific ideas |
| **Builder** | Sonnet (Opus for the hardest pieces) | Implement one well-scoped task in its own worktree/branch, with tests |
| **Tester** | Haiku/Sonnet | Run tests, benchmarks and the app; capture screenshots and results; report failures precisely |
| **Reviewer** | Opus | Review a builder's diff it didn't write: correctness, honesty of claims, consistency with the spec and resources. Approve or send back with specific fixes |
| **Designer** | Sonnet/Opus | Produce one UI direction as working code + screenshots (see Phase 3) |
| **Experimenter** | Haiku/Sonnet | Run one cell of an experiment grid and write results to a file |

### Rules for dispatching
- **Parallel by default.** Run independent tasks at the same time. Aim for **8–10 subagents at once** when there's enough independent work.
- **Every brief is self-contained.** Include the goal, the files and branch to work in, the **relevant resources with their links** (so it reads them too), acceptance criteria, how to test, and what to return: a short summary + evidence paths + open issues.
- **Multiples on purpose.** For important choices (UI direction, agent-loop design, packer defaults), dispatch 2–5 competing attempts, compare them on evidence, keep the winner, and record why the others lost. *(Hartmann, "think about multiples")*
- **Build → test → review → merge.** No builder's branch is merged into `t2s/v4` (or another integration branch) until a tester has run it and a reviewer that didn't write it has approved it.
- **Keep integration green.** Merge one branch at a time. Re-run tests after each merge.
- **Log every dispatch:** role, model, branch, task, outcome.

---

## Resource-driven work

The resources aren't background reading; they're design input. Keep using them all night.

- **Phase 0: resource sweep.** Dispatch one researcher per resource below. Each reads the *actual source*, not just the summary, and writes `docs/agent/resources/<slug>.md` covering:
  - what it is, in 3 sentences
  - **specific ideas T2S should use** (concrete features, patterns, metrics, workflows)
  - things to avoid
  - which phases of this plan it affects
- **Every phase:** before planning, re-read the relevant `docs/agent/resources/*.md` notes and, where useful, the source itself. Include the relevant links in every subagent brief.
- **Traceability:** in the V4 spec, in design decisions, and in commit messages for significant changes, note what inspired them (e.g. `Inspired by: Hartmann §2.1 "think about multiples"`, `PLE hard-constraint gate`, `gripper build log format`).
- **Mid-run check:** after Phase 3b and again before the morning report, have a reviewer audit the work against the resources. What did we use well, what did we ignore that we should use, and what did we contradict? Act on the cheap fixes and log the rest.
- **Can't open a source?** Log it, use `docs/third-brain-resources.md` and other public sources, and mark findings as unverified.

### Resources (full notes in `docs/third-brain-resources.md`)
| Resource | Links | Most relevant to |
|---|---|---|
| Arduino learning site | https://learn-arduino-red.vercel.app/#knob | Interactive 3D explanations in the UI |
| PLE benchmark | https://ple-bench.com/ · https://www.mercor.com/blog/introducing-physical-engineering-s-last-exam-ple-with-google-cloud-ai-research/ | Hard-constraint metric, benchmark design, Phase 7 |
| Example companies | https://www.drafterinc.com/ · https://www.cognitive-design-systems.com/ · https://infinitform.com/ | Positioning, drawings/BOM quality, bracket design |
| The Systems Paper is Dead (Hartmann) | https://arxiv.org/abs/2608.25219 · https://arxiv.org/html/2608.25219 | Multiples, experiment design, what counts as a contribution |
| Weekend Claude project prompt | Slack: (private Slack link, not published) (summary in the resources file) | This orchestration approach |
| Impeccable | https://impeccable.style/ · https://github.com/pbakaus/impeccable | UI audit and polish |
| Superpowers | https://github.com/obra/superpowers | Planning, debugging, worktrees, verification |
| CAD as Code | https://github.com/DavidMStraub/cad-as-code-book · https://build123d.readthedocs.io/ | Phase 5 part generation |
| AI surrogate models | (LinkedIn link, not published) (may not open) | Phase 6 data logging |
| Gripper build log | https://build-log-eight.vercel.app/log/gripper-2026-09-22/#complex/story | Run stories, Phase 4 |
| nTop (display reference) | https://www.ntop.com/ | V4 landing view, variants, overall display bar |

---

## Context (verify in Phase 0; this may be out of date)

- **V3** = CubeSat Builder: mission questions → subsystem sizing with traceable equations → real components with sources → CAD → compatibility checks → V2's packing optimiser. Port 8768. Python backend (`backend/src/t2s`), React frontend (`frontend`), docs in `docs/` (`docs/V3.md`, `docs/V2.md`).
- **V2**: packing optimiser for 3U/6U/12U with several search algorithms, certified layouts with an independently checkable proof, mass properties, brackets (simple and metal AM), Mounting Hardware tab, exploded view, FEA with CalculiX + NGSolve, a BESO generative-design bracket contest.
- **Daniel's branches**:
  - `dadmehr_nesting_benchmarking`: 17 packers, ~46,700 packings. Finding: part order barely matters; largest-first is as good as anything.
  - `dadmehr_real_parts_database`: 843 parts from 162 vendors, 523 fully verified, each with a packing envelope and a display model.
- **CLI/MCP prototype**: Claude calls T2S tools from the terminal. **Keep it and improve it** (Phase 3c). It's a core part of the product, not a side tool.
- **Next product goal**: a design brief with the user's own parts and requirements → packed, checked layout + mounting hardware + BOM + drawings.
- **Earlier repo** `meng-spaceship-prototyping`: build123d CAD service; LLM outputs an AssemblySpec (JSON); deterministic checks (interference, mounting, envelope, mass, center of mass, required subsystems).

**Core principle (keep it):** the LLM proposes; deterministic code checks and certifies. The LLM never has the final say on geometry or validity.

---

## Phase 0: Orient + resource sweep (no app code changes)

Run in parallel:
- **Repo state (conductor):**
  - Find the current branch and any uncommitted/unpushed work. **Never stash, reset or discard uncommitted changes.** If any exist, commit them as-is on `t2s/adrian-wip-snapshot`, and create all other branches from it.
  - Run the app and the tests.
- **Code scouts (Haiku, about 5):** one each for backend engine (packing, certifier, checks, mass properties), brackets + FEA, Builder (sizing, parts, CAD), frontend + 3D viewer, CLI/MCP + run/event storage. Plus one each for Daniel's two branches.
- **Resource researchers (Sonnet, one per resource):** see "Resource-driven work."

Deliverables:
- `docs/agent/00-orientation.md`: architecture, how to run and test, what to reuse in V4, gaps, and where this plan's assumptions are wrong
- `docs/agent/resources/*.md`

Done when: both are committed and the app and tests have been run. Then go on, adjusting later phases to what you found.

---

## Phase 1: Design-brief benchmark

**Why:** a fixed test set is needed to compare anything, including V4 vs. V3. *(PLE; Hartmann)*

Tasks:
- Define a **brief format** (JSON/YAML + schema). It should hold mission summary, form factor (3U/6U/12U or "choose"), required parts (catalog IDs or user-supplied STL/STEP with mass), constraints (mass, CoM, clearances, required subsystems) and optional preferences.
- Write **15–20 briefs** in `benchmarks/briefs/`, spread from easy to hard. Parallelize: one subagent per category, one reviewer to check the set. Include:
  - simple 1U/3U with catalog parts
  - tight-fit 3U near the volume limit
  - 6U/12U with deployables
  - briefs with user-supplied parts
  - 2–3 **deliberately infeasible** ones, where the correct output is a clear "no" with the reason
- **Runner:** one command runs every brief and records, per brief: certified (all hard checks pass) yes/no, failed checks, iterations, wall time, model, token cost. It must work against V3 now and V4 later (same brief format, swappable backend).
- **Headline metric:** % of feasible briefs ending in a fully certified layout, plus % of infeasible briefs correctly rejected. Report "share of individual constraints met" separately, never as the headline. *(PLE's 91% vs. 41.3% gap)*

Deliverables: `benchmarks/briefs/*`, the runner, `benchmarks/results/<date>-<config>.json`, a Markdown summary. Run it on V3 as the baseline.

---

## Phase 2: Model × checker comparison

**Why:** the contribution is the comparison, not the app. *(Hartmann)* Another lab team found that with a checker in the loop, Haiku, Sonnet and Opus all reached 100% verified success, with Haiku at ~1/30th of Opus's cost. Test whether that holds for T2S.

- Grid: {Haiku, Sonnet, Opus} × {checker feedback in the loop, single shot without it} × 3 repeats. Optional third axis: the top 2–3 packers from Daniel's bench (copy, don't modify his branch).
- Run grid cells as parallel **experimenter** subagents.
- First do a 1-brief dry run to measure cost per brief, then size the grid to the remaining budget. Cut repeats first, then models. Never cut the checker on/off comparison.
- Run against V4 if it's working by then; otherwise V3. Say which.
- Analyze: certified rate, iterations to certify, cost and time per brief, typical failure modes per model.

Deliverables: results files and `docs/agent/02-model-comparison.md` with tables, 2–3 charts and a one-paragraph conclusion.

---

## Phase 3: V4 rebuild (app + UI)

**A complete redo of the app and UI is approved** (see "Scope and approach"). Build it as **V4 alongside V3**:
- integration branch `t2s/v4`
- new top-level folder (e.g. `v4/`)
- port **8769** (V1 8765, V2 8766, V3 8768, V4 8769 can all run side by side)

### Keep vs. rewrite
- **Reuse the verified engine** behind a clean Python API: packing algorithms, layout certifier/proof, mass properties, check rules, bracket generation, FEA runners, parts catalog (consider Daniel's 843-part catalog as the source). Rewriting tested engine code overnight throws away value. Only rewrite a piece if Phase 0 shows it's broken or can't be wrapped, and log why.
- **Rewrite freely:** app shell, API layer, frontend, run/event model, agent loop.

### V4 design principles (each traces to a resource)
1. **Brief-first.** Main flow: design brief → agent proposes → engine certifies → results. V3's mission questions become a way to *write* a brief. *(Next product goal; PLE)*
2. **LLM proposes, engine certifies.** Nothing is "certified" without passing every hard check, and the UI shows certified vs. not-certified differently everywhere. *(PLE)*
3. **Agent-native.** Every UI action is also a CLI command and an MCP tool on the same API. The benchmark and model comparison use the same entry point as the UI. *(CLI/MCP prototype; CAD as Code)*
4. **Many variants, not one answer.** Each run produces a set of candidate layouts (packers, seeds, form factors), and the default view compares them. *(Hartmann "multiples"; nTop)*
5. **One clear claim, shown on screen:** "Mission brief → certified CubeSat layout in minutes." The landing view proves it with a real run. *(nTop)*
6. **Every number traceable** to a source (datasheet/vendor), an equation, or a check result with its limit. *(V3 traceable equations; gripper build log)*
7. **Every run is a story.** Structured event log per run, so Phase 4 can generate a build log from any run. *(gripper build log)*
8. **Honest status:** a "concept-level, not flight hardware" label and an always-visible "not checked yet" list. *(Hartmann's hardware caveat; project honesty rule)*
9. **Designed, not defaulted.** Run impeccable `/audit` on V3 first and record what to avoid, then again on V4 before calling it done. Users are spacecraft engineers handed a brief: geometry, checks and numbers must be easy to read before anything is decorative. Colorblind-safe palettes; scale bars and units on every color map. *(impeccable; nTop)*
10. **Explain, interactively.** Where it helps, let users click through *why*: which sizing equation picked a part, which check failed and by how much, highlighted on the 3D model. *(Arduino site)*

### 3a. Spec (short, before code)
`docs/agent/03-v4-spec.md`, max ~2 pages:
- screens and flows
- API/CLI/MCP surface
- run/event data model
- which V3 modules get wrapped and how
- visual direction
- "Inspired by" notes per decision

Have a reviewer check it against the resource notes, then commit.

### 3b. Vertical slice first
Get **one brief working end to end in V4**: brief in → agent proposes → engine certifies → 3D view + check panel + BOM. Commit, screenshot, and run the benchmark on it. If the night ends here, this is still a usable result. Then run the mid-run resource check.

### 3c. CLI/MCP upgrade (the agent interface)
The existing CLI/MCP prototype (Claude calls T2S tools from the terminal) is **kept and improved, not replaced**. It's how Claude Code, the benchmark and Phase 2 drive T2S, so it gets the same care as the UI. Inventory it in Phase 0 first.

Tasks:
1. **Audit the current tools.**
   - For each one: what it does, inputs/outputs, how clear its name and description are, and what it returns on error.
   - Note gaps against the V4 flow.
   - Keep existing command names working where possible, or map old → new in `docs/agent/03-mcp-migration.md`.
2. **Cover the whole flow with one shared API** (the CLI, MCP server and UI all call the same backend functions):
   - validate a brief
   - search the parts catalog
   - propose a layout
   - certify a layout
   - generate variants
   - compare variants
   - explain a check result (rule, measured value, limit, which parts)
   - get mounting hardware / BOM / drawings
   - generate a build log (Phase 4)
   - generate a custom part (Phase 5)
   - export STEP/GLB
3. **Make the tools easy for an agent to use well:**
   - clear verb-noun names and one-line descriptions saying when to use each
   - strict JSON Schemas with units in field names or descriptions (`mass_g`, `clearance_mm`)
   - small, structured results with IDs that can be passed to the next tool, not giant dumps
4. **Return failures the agent can act on.** A failed certification returns which checks failed, by how much, which parts are involved and a hint (e.g. `{"check":"interference","parts":["battery","rw_x"],"overlap_mm3":42.0,"hint":"move rw_x +6 mm in Z or swap to compact battery"}`). This is the checker-in-the-loop feedback Phase 2 measures. *(PLE's hard-constraint gate; APE team's verifier finding)*
5. **MCP resources and prompts:** expose the catalog, the brief schema and the check rules as readable MCP resources, plus a prompt template like "design from brief," so Claude has the rules in context without extra calls.
6. **Safety and limits:** time limits on long operations, sandboxing for generated CAD code (Phase 5), and read-only vs. write tools clearly marked.
7. **Multiples on the interface itself:** run 2–3 tool designs (e.g. a few coarse tools vs. many fine-grained ones; plain error text vs. structured feedback) on a subset of the Phase 1 briefs with the same model. Keep whichever gets the highest certified rate per dollar, and log the comparison. *(Hartmann)*
8. **Tests and docs:**
   - unit tests per tool
   - one end-to-end test where Claude Code certifies a benchmark brief using only MCP tools
   - `docs/MCP.md` covering setup for Claude Code / Claude Desktop (`claude mcp add ...`), the tool list, and examples

Done when: the end-to-end MCP test passes, the benchmark runner goes through the same API, and the tool-design comparison is written up.

### 3d. Design multiples
Dispatch **3–5 designer subagents** in parallel, each building a distinct visual direction for the main results screen (3D view, variants explorer, check/traceability panel) on its own branch, as working code with screenshots. Use nTop and the gripper build log as the quality bar. Have a reviewer compare them against the principles and resources, pick one (or combine the best parts), and record the reasoning with all screenshots in `docs/agent/evidence/phase3/design-options/`.

### 3e. Widen (parallel builders, one feature per branch)
1. **3D view:**
   - parts colored by subsystem, with a legend
   - envelope, rails and CoM overlays
   - smooth exploded view
   - failing parts in red with the gap/overlap labeled
   - click a part → details
2. **Traceability panel:**
   - each part: source, mass, the sizing equation it satisfies
   - each check: rule, measured value, limit, pass/fail
3. **Variants explorer:** thumbnail grid and/or scatter plot (fill vs. mass vs. CoM margin); click to open a layout.
4. **Analysis overlays:** FEA stress color maps on brackets (existing CalculiX/NGSolve results); optional clearance heatmap.
5. **Brief editor:** write or upload a brief; the V3 mission-question flow as a guided way to write one.
6. **Outputs:** mounting hardware, BOM and drawings, reusing V2/V3 generation.
7. **Honest status** label and the "not checked yet" list.
8. **Demo video:** a Playwright script that drives one run (brief → parts → packing → checks turn green → exploded view → BOM/drawings) and records a 30–60 s video. The script is committed so the video can be re-recorded.

### 3f. Prove it
- Run the Phase 1 benchmark on V4 vs. V3: V4 must match or beat V3's certified rate.
- Run impeccable `/audit` on V4 and fix what's cheap.
- Take before/after screenshots of every screen.

Done when the vertical slice, the CLI/MCP upgrade, and as many 3e items as time allows are merged into `t2s/v4`, each with screenshots, and the V4 vs. V3 benchmark comparison is written up.

---

## Phase 4: Build-log generator

**Why:** the gripper build log format (https://build-log-eight.vercel.app/log/gripper-2026-09-22/#complex/story) is what the advisor holds up as good presentation.

- From a saved run's event log, generate a static page that tells the run as a story: brief → sizing equations → part choices with sources → packing attempts (including failures and fixes) → certificate → BOM/drawings. Each step shows its evidence.
- Same visual style as V4.
- Command: `t2s buildlog <run-id>` → `out/<run-id>/index.html` (or equivalent).

Done when: logs exist for 2 benchmark runs (one smooth, one with failures that got fixed).

---

## Phase 5: CAD-as-code part generation (narrow scope)

**Why:** some briefs need a custom bracket/adapter/panel. Off-the-shelf parts keep coming from the brief or catalog. Reference: Straub's *CAD as Code* book (https://github.com/DavidMStraub/cad-as-code-book) and the build123d docs. Have the builder read the relevant chapters first.

- A CLI + MCP tool that lets the agent write a **build123d** script for {bracket, adapter plate, panel/standoff}, sandboxed with a time limit.
- Generated parts go through the **same checks** as everything else, plus validity (watertight solid, minimum wall thickness, fits the print volume if AM). The agent repeats until the part passes or stops with a reason.
- Store the generated script with the design so it can be reproduced. Add 2–3 benchmark briefs that need a custom part.

Done when: those briefs certify using generated parts, and a test shows an invalid generated part is caught.

---

## Phase 6: FEA run logging (prep for surrogate models later)

**Why:** an AI surrogate could later screen variants quickly, but only if training data exists. Don't build the surrogate now.

- Every CalculiX/NGSolve run saves its inputs (geometry ref, material, loads, boundary conditions, mesh settings), outputs (max stress, displacement, safety factor), solver and runtime to a structured store (Parquet/SQLite/JSONL).
- Add an export script and a schema README.

---

## Phase 7 (optional): External benchmark with PLE

Read PLE's public tasks (https://ple-bench.com/) and identify any mechanical/packing/layout tasks the T2S agent and tools could attempt. Report fit and effort. **Don't run them.**

---

## Workflow setup (Adrian installs these before starting; if missing, continue without them)

- Superpowers: `/plugin marketplace add obra/superpowers-marketplace`, then `/plugin install superpowers@superpowers-marketplace`. Use its planning, systematic-debugging, verification-before-completion, git-worktrees and subagent-driven-development skills.
- Impeccable: `/plugin marketplace add pbakaus/impeccable`. Use `/audit` and `/polish` in Phase 3.

---

## Phase summary (add to PROGRESS.md at the end of every phase)

1. What changed (branches, commits)
2. Evidence (tests, screenshots, results files)
3. Results and what they mean, in 3–5 sentences
4. Which resources shaped the work, and how
5. Problems, open questions, contradictions with this plan
6. Next step

## Morning report

Before stopping, write `docs/agent/MORNING-REPORT.md`:
1. What got done, per phase, with branches and commits
2. Key results: V4 vs. V3 benchmark, model comparison, screenshots to look at first, demo video path
3. How the resources were used, and which ones still deserve more attention
4. Subagent stats: how many dispatched, by role and model
5. Spend and time used
6. Blocked items and what Adrian needs to decide or provide
7. Recommended next steps
