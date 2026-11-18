# Gripper build log (the advisor, ME102B cloth-feed gripper)

## 1. What it is
A generated "build log" site (schema `build-log/1`) that replays one Claude Code session in which the advisor, with
mostly short prompts, got a cloth-feed gripper for an SO-101 arm through concept, research, analysis, CAD and a
review page. The whole page is rendered from one `log.json` (about 270 KB): 10 messages, 12 workflows, 45 agents,
84 runs and 190 files. It reads as a 7-stage story with figures, plus a replay, a "what the advisor typed" view and a
"busiest moment" view (the `#complex/story` link is the detailed story mode).

Read: the page HTML (title, description, preloads) and the real `log.json` it loads, fetched with curl
(`/logs/gripper-2026-09-22/log.json`, HTTP 200). WebFetch alone returned only the page title because the page is
a JavaScript app; I did not run the JS or view rendered screenshots, so layout and visual details are not verified.
Everything below about content comes from the JSON. Not opened: the gripper's own repository or PRs #1 and #2.

Facts from the JSON that matter here:
- Stages: concept demo (26 min); scope, plan, approval (7 min); research (51 min, 6 parallel agents then 1 critic
  that listed 32 gaps); analysis (about 2 h 39 min, 3 workflows side by side, each study built by one agent,
  attacked by an independent reviewer, repaired by a fix agent, up to 3 rounds); CAD rebuild and an 11-tab review
  page (4 agents in sequence: build, review, fix); after the session; open items.
- Each stage carries a title, time range, duration, a one-line summary, a "how" line ("6 lanes in parallel, then
  1 critic") and evidence (figures, docs, key sentences with numbers).
- Roles are labelled research / build / review / fix. "Steering" notes show which of the advisor's messages started
  which work ("Approve once, grant everything", "Ask for another try").
- Honest "Open items" stage: firmware never compiled, gripper about 18 g over the arm's limit, tolerance stacks marginal.
- Time is split into total (13,812 min) and work (5,839 min), and the source tool is recorded.

## 2. Ideas T2S should use
1. Run log as the primary event schema (Phase 3 principle 7, Phase 4). Define a versioned `t2s-run/1` JSON with
   meta (counts, minutes, tool), stages, agents, runs, files, links, so one file renders the whole story. Build V4's
   run/event model for this from day one. Today V3 saves events and iterations; wrap them, do not rebuild them.
2. Fixed T2S stages, each with title, duration, one-sentence summary, "how" line and evidence: brief, sizing
   equations, part choices (with vendor sources), packing, certification, mounting hardware/BOM/drawings, open items.
3. Build / attack / repair loop, mirrored by T2S's own principle: LLM proposes, an independent checker attacks,
   a fix step repairs, capped at 3 rounds. Log each round (check, failed by how much, fix) so Phase 2's
   checker-in-the-loop comparison and the 3c structured failure feedback show up in the story.
4. Evidence per step: a figure, a doc, a key number. For T2S that means the layout screenshot, certificate/proof
   result, check table with measured value vs limit, and BOM. Keep numbers like "30 PWM actuators under $50, priced
   on a date" (source plus date) as the pattern for catalog claims.
5. "Open items" stage always shown, never hidden. Maps directly to V4 principle 8 (the "not checked yet" list)
   and the concept-level, not flight hardware label.
6. Parallelism made visible: a per-run timeline of concurrent agents (the JSON has a `concurrency` series and a
   `peak`). Use it for variants (principle 4) and for the orchestration summary in the morning report.
7. Role labels on every agent run (research, build, review, fix; for T2S add propose, certify, benchmark). Log
   model name and cost per run so Phase 2 can report certified rate per dollar.
8. Entry points that suit different readers: "Play the run", "See the prompt", "Show one part and who used it",
   "Busiest moment". Use this for the V4 landing view, which proves the claim with a real run.
9. Separate total elapsed time from work time. Report both for T2S runs (brief to certified layout in N minutes).
10. Share image, canonical URL and one-sentence description per log, so each run is linkable in Slack.
11. Design bar for 3d: calm story page, one claim per stage, small figures with captions and sizes, quiet color.

## 3. Things to avoid
- Do not treat this as an app UI pattern. It is a read-only retrospective page; V4 still needs live, instant
  recomputation (no stale results, no Run button).
- Do not generate the narrative with an LLM unchecked. Every number in a story must come from the saved events;
  the log's own text is generated from the session, so keep ours generated from structured data, not free-written.
- Do not copy its length (190 files, 84 runs) into the default view. Layer it: answer, one sentence, then detail.
- Do not hide failures. The "Try again" / "Continue" steering and the open items are what make it believable.
- Do not copy the advisor's wording, branding or his project's content; use the format idea only.
- Unverified: its visual design, interactions and the replay behaviour (JavaScript not run).

## 4. Phases affected
- Phase 0: confirm what V3 already saves per run (events, iterations) and whether it maps to stages.
- Phase 2: log role, model, cost, rounds per run in this shape.
- Phase 3: principles 6 and 7 (traceable numbers, every run a story), 3a spec (run/event model, "Inspired by:
  gripper build log format"), 3c (structured failure feedback logged per round), 3d (quality bar), 3e item 7
  (open items list), 3f (screenshots).
- Phase 4 (main): the build-log generator and its schema. Phase 6: same event idea for FEA run logging.
- Morning report: reuse the stage and "how" line style.
