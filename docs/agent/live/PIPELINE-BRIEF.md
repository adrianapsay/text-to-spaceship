# Pipeline brief (night of 2026-11-17)

Written before the work so it survives a context summary or a reboot. Branch `t2s/v4-pipeline` from `t2s/v4-guidance`
(worktree `.worktrees/v4-pipeline`). Nothing is pushed. Progress goes in `docs/agent/MORNING-REPORT-2026-11-17.md`
in the main checkout.

## Why

The team meeting on 2026-11-16 (transcript, diagram and notes in `docs/agent/references/meetings/2026-11-16/`,
untracked because the repo is public) agreed on one pipeline:

1. Prompt (the mission, in words) → 2. Requirements (orbit, payload, budgets) → 3. Subsystems (power, comms, ADCS,
thermal; from the parts catalog) → 4. Layout (place and pack every part) → 5. Verification (fit, mass, power, heat;
toolboxes nesting, power, link, thermal, mass and balance). A failed check loops back. A pass goes to 6. The build
package (what to buy, what to make, how to assemble and run).

The demo was judged too narrow because it showed packing only. The mechanical engineers could not tell that an
algorithm searched, compared or accounted for centre of mass and inertia, and the screen looked "toyish". They
asked for power (voltage match, battery rating, solar recharge, battery life against the
mission), thermal, vibration (modal), FEA and bracket checks. Adrian agreed and asked for a way to add this depth
while keeping the clean screen.

## What to build tonight (Adrian approved steps 1 to 5 on 2026-11-17 at about 02:00)

1. **The pipeline is the live view's backbone.** Six stages in one row, each with a status (shape, word and colour)
   and one plain sentence. One stage opens at a time in a side sheet: the answer first, one sentence, then each
   check with its value, limit and source, and the equation and inputs on request. Layout keeps today's step-through.
2. **The Builder's existing checks, reused.** V3's Builder already computes power (energy margin on the worst day,
   battery capacity needed), voltage compatibility, link budget, thermal (orbit-average hot and cold against the
   parts' range), ADCS, orbit lifetime and the payload (GSD, bands). V4 runs the same `engine.analyse` on exactly
   the run's catalog parts. Every slot the run has no part for is set to "removed", so the analysis describes what
   V4 packs, not what the Builder would add. Custom-container runs are not satellites: stages 2 and 3 and the orbit
   checks say they do not apply.
3. **Honest gaps.** Whatever nothing checks shows as "Not checked yet", with what would check it: launch loads and
   vibration (modal), structural FEA of brackets (V3 has bracket FEA, not wired into V4), brackets designed rather
   than reserved, battery cycle life against the mission, radiation, harness, fields of view, insertion order.
4. **One agent per stage.** Claude Code agent files in `.claude/agents/` (committed on the branch, so every
   teammate's Claude Code gets the same agents): requirements, subsystems, layout, verification, each allowed only
   its stage's tools, plus a short pipeline guide for the lead session. The MCP server gains `get_pipeline`.
   Checked with at most 3 real headless runs (Adrian allowed `claude -p` in `.claude/settings.local.json`).
5. **Centre of mass and inertia on the model.** The quartered centre-of-mass symbol and the allowed centre-of-mass
   box on the stage. Mass and balance computes the inertia tensor of the certified layout (each part a uniform box,
   the frame a thin shell, assumptions stated) and its principal moments.

## Rules

- **Never call a layout "verified" when the design fails or skips checks.** The layout gate keeps its word
  "certified" for the layout; the pipeline's overall line says which stages pass, fail or are not checked.
- Status vocabulary (DESIGN.md paper system): Pass (filled circle, tick, `#1e7a46`), Fails (filled triangle, cross,
  `#b42318`), Not proven (hollow diamond, question mark, `#8a5a00`) for a check whose data is missing, Not checked yet
  (dashed hollow circle, ink-3). Always the word as well as the shape and colour.
- Plain sentences, no "Label: explanation" colons in UI copy, no internal ids on screen (layout names by
  `layoutName`), real terms and units kept (energy margin, GSD, sun-synchronous orbit, principal moments of inertia).
- Every number names its source (the Builder's calc id and refs, the certifier, the catalog). The Builder counts a
  solar panel with no published power as 0 W; say so beside the number rather than hide it.
- No new tabs. The six stages are the structure; depth is one click into a stage.
- Same checks for both themes, desktop and phone (no sideways scroll), keyboard focus, console clean, and the
  Impeccable detector on the running page.
- One heavy job at a time (the Mac froze under load on 2026-11-16). Done by 09:30 (Adrian, 02:55), without rushing:
  every heavy check finishes before 08:20. Adrian has an interview at about 08:30,
  assumed on this Mac: from 08:20 to 09:30 run nothing heavy (no test suites, builds, packer runs or headless
  agent runs), only quiet edits.

## Order, and what gets cut if time runs out

Backend (`get_pipeline`, mass properties, Builder checks) → UI (pipeline row and stage sheet) → centre of mass on the
model → stage agents → checks, app restart on 8769, report. Heavy checks and the real agent runs go before 08:20 or
after 09:30.

## Acceptance

- `get_pipeline` on the 6U wildfire demo run returns six stages. The layout passes its checks, and the Builder's
  failures show in Subsystems and Verification (for that run: the camera does not cover SWIR, its pixel size is
  coarser than 30 m, the panel publishes no power, and attitude knowledge is 30″ against 22.9″ needed; the
  exact list follows from the run's own parts once Builder picks the run lacks are removed).
- The live view shows the six stages for a finished run, opens each stage, and draws the centre of mass.
- V4 pytest and vitest pass, typecheck and build are clean, the detector findings are fixed or judged false with a
  reason.

## UI shape (Impeccable `shape`, 2026-11-17 about 02:40; Adrian asleep and told me to go ahead, so these are my calls)

- **Mode and world:** Operate, inside the committed paper system (DESIGN.md "Paper system"): the step-strip tile, the
  status shapes with their words, mono small-caps labels, the raised panel. Nothing new in the visual language.
- **The row:** six stage tiles in one row under the live view's header, numbered (the order carries meaning: the
  team's pipeline). Each tile has the number, the stage name, the status shape and word, and the stage's short answer
  ("2 of 38 fail"). The open stage is marked as the current tile is (teal top rule), and announced with aria-pressed.
  Under 1024px the six tiles become a 3 by 2 grid; under 600px, 2 by 3. No sideways scroll.
- **The detail is not a modal.** Choosing a stage shows it in the right-hand panel, as "See how it was packed" already
  does, so the model stays in view. Esc or "Back to the live view" returns. Order inside: stage label and number, the
  status and answer, the one sentence, where a failure sends the design back, then the groups. Groups that fail, lack
  data or are not checked open by default; groups that pass or are given stay closed with their one sentence showing.
  Each item shows its title, value and unit; its sentence shows when it fails, lacks data or is not checked; the
  equation, inputs with sources, assumptions and source open on request. Layout's detail carries the "See how it was
  packed" button. Previous and next stage at the foot.
- **The whole-pipeline sentence** (the headline) shows in the panel when the run is done, above the call, so the
  answer comes first; the row carries the per-stage status.
- **Centre of mass on the model:** the finished layout draws the certifier's centre of mass with its dashed line from
  the centre, and the CDS box as "Must keep" (blue at 8 % with a solid edge), as the story's check step does; the
  third callout gives the offset.
- **Mock (`?mock`):** the row reads `test-data/pipeline/mock-3u.json`, the real pipeline of the run the mock replays.

## Status (written as the night goes)

- 02:33 backend done (`get_pipeline`, 14 tests). 02:49 the live view's row, stage detail and centre of mass done
  (vitest 239). 02:55 `check_design` (the stages before packing) and the five stage agents with `/t2s-design`.
- Calls made beyond the brief, each recorded in the morning report:
  - `check_design` was added because the subsystems agent could not check parts without packing first, which would
    put layout before subsystems.
  - A running run shows the Builder's checks.
  - `&stage=<key>` links.
  - The browser's own pipeline reads are kept out of the feed.
- Real-agent checks: up to 3 `claude -p` runs of `/t2s-design`, logs under `docs/agent/evidence/pipeline/`.
