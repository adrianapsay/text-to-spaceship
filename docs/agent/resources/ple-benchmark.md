# PLE benchmark (Physical-Engineering's Last Exam)

## 1. What it is
PLE is a benchmark from Mercor and Google Cloud AI Research with 85 long-horizon engineering tasks (30 mechanical, 27 electrical, 18 civil, 10 structural). Each task runs in an offline container holding a project folder (about 61 files, with outdated revisions planted as traps), and the agent has up to 6 hours. Scoring is 0 to 1 per task, using automated checks, an LLM judge against an expert rubric, or both. Cost-efficiency points count only after every hard safety and feasibility check passes.

Sources read (2026-11-15):
- https://ple-bench.com/ (opened)
- Mercor blog post (opened)
- https://github.com/google-research/ple README (opened, Apache 2.0)
- Not opened: the arXiv paper 2610.30537, `eval/README.md`, `docs/rules.md`, the Hugging Face dataset (gated), the Kaggle rules. Anything about them below is marked (unverified).

Facts checked against the sources:
- Top score is Opus 5.5 in Claude Code at 0.483 on the hidden set, at about 27M tokens and 63 min per task.
- The top agent met 91% of individual constraints but only 41% of deliverables cleared every hard check.
- Model choice moves scores up to about 50 points. Harness choice moves a median of about 3 points.
- 29 public dev tasks and 56 hidden test tasks. A Kaggle competition runs Nov 9 2026 to Jan 5 2027.
- The blog says 44 tasks came from licensed engineers and 41 from a Google Creator/Solver loop.
- The sources do not reconcile 85 vs 56 tasks, and the dates differ.

## 2. Ideas T2S should use
1. **Two-number reporting.** Report "constraints satisfied (%)" and "fully certified (yes/no)" separately, as PLE does with 91% vs 41%.
   - Where: the Phase 1/2 benchmark tables, the V4 variants explorer, and the `get_design` result.
   - A layout with 9 of 10 checks passing is shown as NOT certified. The UI never rounds it up.
2. **Hard-gate-then-optimise.** Fill, mass or CoM margin only count among layouts that pass every hard check. Rank certified variants first, then by fill. This fits the packing optimiser and "LLM proposes, engine certifies".
3. **Verifier feedback format.** Failed checks return rule, measured value, limit, parts and a hint (the Phase 3c structured error). PLE agents get rubric-style signals too. Phase 2 should measure certified rate with structured vs plain-text feedback.
4. **Trap inputs in our own briefs.** PLE plants outdated revisions and conflicting requirements, and the blog says finding the real problem is much of the difficulty. Add 3 to 5 Phase 1 briefs with a stale part datasheet, a mass budget that conflicts with the form factor, or a part missing its dimensions. Score whether the agent flags the problem rather than silently picking one.
5. **Model matters more than harness.** Phase 2 should spend its budget on a model sweep with one fixed MCP tool set. Tool-design multiples (3c item 7) stay small. This matches PLE's roughly 50-point model spread vs 3-point harness spread.
6. **Reliability over single runs.** PLE runs each model/harness pair 3 times. Run each Phase 1/2 brief at least 3 times per model and report the pass rate with the spread.
7. **Task = project folder + prompt + rubric.** Mirror this for Phase 1 briefs: one folder per brief (brief, parts list, rubric/expected checks JSON) so one runner scores everything.
8. **Per-run cost.** Log tokens, minutes and dollars per run, as PLE does. Phase 2 reports certified rate per dollar.
9. **Phase 7 fit check.** Public tasks are in the repo and dataset (gated by a Hugging Face token). Start with the mechanical ones, especially the "clash-free 3D equipment hall", which is close to packing and interference. The harness is a WebSocket server in a container with task-local MCP servers (documents, spreadsheets, email, CAD). Our MCP tools could be wrapped as an adapter. Report fit and effort only, per the plan.

## 3. Things to avoid
- Do not claim a PLE score or compare our numbers to the leaderboard. Our briefs are not PLE tasks.
- Do not run PLE tasks overnight (the plan says report only). That would need a gated token, Harbor and Docker.
- Do not mimic its 6-hour budgets or 27M-token runs. Our runs should be minutes.
- Do not use an LLM judge for validity. PLE does for open-ended rubrics, but T2S validity stays deterministic.
- Do not present a rubric-style partial score as "valid". Partial credit is for diagnostics only.
- Do not cite the 85 vs 56 task counts or the leaderboard dates without noting the source inconsistency.
- Do not rely on prize or rules details (unverified).

## 4. Phases affected
- **Phase 0:** this note. The Phase 7 fit check can start by reading the repo layout.
- **Phase 1:** two-number metric, project-folder format, trap briefs, 3 runs per cell, cost logging.
- **Phase 2:** model sweep first, structured feedback ablation, certified rate per dollar.
- **Phase 3 overall:** principle 2 (certified vs not-certified shown differently everywhere).
- **3a:** cite "PLE hard-constraint gate" in the spec.
- **3b/3f:** V4 vs V3 comparison uses the two-number report.
- **3c:** structured failure results and an `explain_check` tool.
- **3d/3e:** variants explorer ranks certified first, with a partial-pass badge.
- **Phase 7:** the main use (fit and effort report only).
- **Phases 4 to 6:** minor. Phase 4 build logs should state certified vs not certified per run.
