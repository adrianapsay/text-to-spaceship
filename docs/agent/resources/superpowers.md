# Superpowers (obra/superpowers)

## 1. What it is
Superpowers is an MIT-licensed development methodology for coding agents, made of composable "skills" plus startup instructions that make the agent use them automatically. The flow is brainstorm (questions, play back intent, written spec) -> git worktree -> plan of 2-5 minute tasks with exact paths, code and verification -> execute with a fresh subagent per task and review after each -> TDD (red/green/refactor) -> code review by severity -> finish (merge/PR/discard). Skills include test-driven-development, systematic-debugging, verification-before-completion, brainstorming, writing-plans, executing-plans, dispatching-parallel-agents, subagent-driven-development, requesting/receiving-code-review, using-git-worktrees, finishing-a-development-branch, writing-skills.

Sources read: the GitHub README at https://github.com/obra/superpowers (via web fetch, summarised by the fetch tool), plus docs/third-brain-resources.md section 7.
Could not open: the individual SKILL.md files in the repo (not fetched), so skill internals below are from the README only, not the skill text.

## 2. Ideas T2S should use
- **Evidence before claims (verification-before-completion).** Make "certified" mean a deterministic check ran and its output is attached. In V4, every "pass" in the UI/CLI/MCP carries rule, measured value, limit and the run id. Matches the LLM-proposes, engine-certifies principle (Phase 3 principle 2).
- **Plans as 2-5 minute tasks with exact files and a verify step.** Use this format for the 3a spec's task list and for every builder subagent brief: file paths, the test command, the expected output. Fits the conductor/builder/tester/reviewer roles and keeps parallel builders from drifting.
- **Fresh subagent per task plus a review after each (subagent-driven-development).** Use for 3e: one feature per branch, one builder, then a reviewer that checks the diff against the 3a spec and the resource notes before merge into t2s/v4.
- **Git worktree per parallel builder.** Each 3d design option and 3e feature gets its own worktree off t2s/v4 with a clean test baseline verified first (backend pytest, frontend build). Avoids branch collisions between 5 designers; also fits Phase 1/2 experiments (packers, models).
- **TDD for the shared API (3c).** Write the failing test first for each CLI/MCP tool, including the structured failure payload (check, parts, overlap_mm3, hint). The 3c end-to-end "Claude certifies a brief using only MCP tools" test is the top-level red test; write it first.
- **Systematic debugging for cross-stack faults.** Use its root-cause-first rule when V3 engine wrapping breaks across backend t2s, frontend, CAD and FEA: reproduce, isolate the layer, then fix. Log the cause in PROGRESS.md.
- **Review by severity, critical blocks.** Reuse as the reviewer rubric for the mid-run resource audit: critical (contradicts a hard limit or fakes a certificate), important, minor. Only critical items stop a merge.
- **Brainstorm gate for the brief editor (3e.5).** The agent asks clarifying questions and plays back the brief before proposing, which is what V3's mission questions become in V4.
- **diagnosing-superpowers idea for Phase 4.** It packages a scrubbed transcript bundle for a bug report. Same shape as the Phase 4 build-log generator: structured run events in, shareable story out (strip secrets and local paths).

## 3. Things to avoid
- Do not treat it as mandatory in this repo: CLAUDE.md says use Impeccable for UI work, and Superpowers' own frontend/brainstorm guidance could clash. Adopt method, not its UI opinions.
- Do not install the plugin overnight without Adrian (plan says continue without missing tools). Borrow the patterns; the project-level skills already present (dispatching-parallel-agents, test-driven-development, systematic-debugging, verification-before-completion) cover the core.
- Its "delete code written before tests" rule is too strict for a one-night V4 and for reusing the verified V3 engine; apply TDD to new API and tool code only.
- "Autonomous for a couple of hours" is a README claim, not a tested number; do not plan around it.
- Brainstorming's visual companion sends a version-only telemetry ping (disable with SUPERPOWERS_DISABLE_TELEMETRY or DISABLE_TELEMETRY) if the plugin is installed.
- Too many process gates slow a 12-hour run: skip full review loops for trivial edits.

## 4. Plan phases affected
- Phase 0: worktree and clean-baseline check before any experiments.
- Phase 1-2: worktrees per experiment; verification-before-completion for reported rates.
- Phase 3a: task-list format; 3b: vertical slice as the first red test; 3c: TDD plus severity review; 3d: one worktree per designer; 3e: subagent-per-task with review; 3f: evidence-before-claims for V4 vs V3.
- Phase 4: diagnosing-superpowers idea (scrubbed run bundle).
- Phases 5-7: TDD and verification for generated-CAD and logging code.
