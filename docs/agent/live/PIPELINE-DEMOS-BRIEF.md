# The pipeline demos (2026-11-17)

Written before the work so it survives a context summary or a reboot. Branch `t2s/v4-pipeline`. Nothing is pushed.
Capture and load rules: `docs/agent/live/DEMO-MINUTE-BRIEF.md` in the main checkout (real run, real agent, speed-ups
labelled, run alone first, record after, GPU, never port 8769, 8831+). V3 compute: `V3-COMPUTE-BRIEF.md` here.

## What Adrian asked (verbatim)

"how about three that shows: - the needs of [the team's mechanical engineers] - a 1-minute demo for the general audience - agent
conversation for each part of the pipeline"

"for the first demo, are you able to add commentary via text that's concise and easy to understand that addresses my
team's needs, along with showing what we have? ... remember that users want verifiable actions by knowing the
algorithms/software that it's using."

## One run behind all three

`v4/e2e/pipeline_demo_run.sh` drives `/t2s-design` headless in two parts of one conversation: the mission, after
which the requirements agent's questions come back to Adrian; then Adrian's answers word for word (`--resume`), after
which subsystems, layout (with what limits it), verification (with the structure check) and the build package (with
the Fusion package) run. Mission (suggested, general): "Design a CubeSat that takes pictures of Earth." The parts are
the makers' CAD where V3 has it (14 files fetched with V3's `get_cad`, SHA-256 checked), boxes elsewhere, labelled.

## The team's asks the first demo answers (from the 2026-11-16 meeting; the transcript stays out of git)

- A pipeline with markers: each stage's output is the next stage's input, so the team can see which stage fails and
  verify each one.
- Certainty that the parts are real and their values published.
- See what the packing algorithm sees, and the centre of mass and inertia.
- Verification beyond fit: voltage match, battery rating, solar recharge, battery life against the mission, thermal,
  vibration (modal), FEA and bracket checks; a standard offset held by a screw, or a bracket designed when needed,
  with an open-source generative design and every test run on every bracket.
- Fusion: can the work reach it.
- Verifiable actions: which algorithm and which software each check uses.

## Demo 1: what the team asked for (about 3 min, text commentary)

One caption at a time in a band under the screen, plain sentences, no "Label: explanation", no names on screen.

1. The six stages in a row. "Six stages, one agent each. Every stage hands a checked result to the next, so you can
   see which one fails."
2. Requirements. The agent's questions and the answers. "The agent asks before it assumes. Anything it assumes is
   labelled ASSUMED."
3. Subsystems. Real parts, makers, sources; voltage, power and link. "Every part is a real catalog part with its
   maker's published values. Voltage, battery, solar and link are checked before anything is packed."
4. Layout. The packing step-through, then What limits the layout. "This is what the packer sees, one part at a time,
   with the centre of mass. Re-running the search with each rule relaxed shows what limits the layout."
5. Verification › Fit, How it's checked open. "Every check names its method and its software. The fit is proved with
   open-source FCL and Manifold, and anyone can recheck the proof with plain Python."
6. Verification › Structure and vibration. "The whole satellite is solved with finite elements under NASA's GEVS
   launch levels. A part close to a wall is held by screws; a bracket is designed and solved in CalculiX and NGSolve
   only when one is needed."
7. Build. Buy list and the Fusion package. "What to buy, with sources, and a package that opens in Fusion. Nothing
   has been run in Fusion yet."
8. The honest end. "Still not checked: radiation, the harness and battery cycle life. A conceptual design, not
   flight-qualified."

## Demo 2: one minute, general audience

The one-minute demo's arc (DEMO-MINUTE-BRIEF.md) on the new run: the prompt, the agents' calls, the parts going in,
the result, and one beat on the stages row (six stages, what passes, what nothing checks yet).

## Demo 3: the agents' conversation, stage by stage

The conversation as it happened, one stage at a time: the lead's hand-off, the stage agent's tool calls with their
reasons, its final message, and the person's answers to the requirements questions; beside it the live view at that
moment. Text verbatim; long values cut and marked with an ellipsis, never reworded.

## Status

- Attempt 1 (kept in v4/data/demo-pipeline*-attempt1): part 1 asked three questions, Adrian answered "use the
  defaults"; part 2 packed a 176.5 x 98.3 x 98.3 mm camera into a 6U (96 mm of room) and only the certifier caught it.
  That gap was fixed first (Subsystems › Size against the frame, before packing), then the run was redone.
- Attempt 2 (v4/data/demo-pipeline-capture, run-20261117-164324-9df5): 12.8 min of agent time, $0.41 + $2.79 at API
  prices (Adrian's subscription). Subsystems moved to 12U for the MultiScape100; 6 of 6 layouts certified;
  structure f1 128.9 Hz against 100 Hz, smallest screw margin 4.0; nothing fails, 7 items lack published data;
  Fusion package and run record written. Every stage agent used the new tools.
- [x] Recorded with v4/frontend/e2e/demo-pipeline.mjs from that capture (port 8832, dist-demo, GPU), stills checked
  after each take: ~/Downloads/T2S-pipeline-demo-team.mp4 (2 min 48 s, captions), -1min.mp4 (54 s, 6x), -agents.mp4
  (3 min 29 s, real speed, pauses cut), each with a poster. Rebuild: npx vite build --outDir dist-demo, then
  node e2e/demo-pipeline.mjs --capture ../data/demo-pipeline-capture --out ../data/demo-videos --mode team|minute|agents.
- Fixed on the way: the recorder's relative data path; tiles toggle (click only a closed stage); scroll the stage
  sheet, never the page; Claude Code's subagent-report preamble and ToolSearch plumbing kept off screen; no home
  paths on screen (the Fusion package's source names the data folder); the left-out note counts repeated parts.
- Follow-up seen in the run: the best layout is chosen by fill with ties broken by id, so the kept layout's centre of
  mass is 65 mm off while the Search layouts are 15 to 19 mm off (all inside the CDS box).

## Redo (2026-11-17 evening): the tour

Adrian, after the first three videos: "why arent you drawing this on the actual design????? what the fuck happened to
transparency in showing everything to the user, while maintaining cleanliness?" and "redo the demos. make sure
everything is clean in terms of UI ... we should be able to visualize this kind of stuff ... add some
visuals/transitions if needed", then pointed at ~/Downloads/3-how-it-flies.mp4 (CDFAM's claudebot case study) and
nTop as the visual bar: one full-bleed model, one accent for what the step explains, a few tags on leader lines, one
caption card with a step counter, dots and a segmented progress bar, a title top left and a one-line legend top right.

Built: get_variant returns each layout's hardware (mounts with screws on V3's assumed bolt pattern, the harness
channel); the live view draws it on the model and, with Verification or Build open, turns the parts see-through and
moves its callouts onto the mounts, the harness channel, the battery and radiation. The tour
(?run=<id>&tour&play&pace=team|minute|agents, TourScreen.tsx + tourScene.ts) tells the run in ten steps on the model:
mission, requirements, real parts beside the frame, packing part by part, centre of mass, mounts, launch loads
(arrows), what nothing checks yet, the build package (exploded along each mount's wall normal), where it stands. The
camera eases between fits. The demos are recorded from it with e2e/demo-tour.mjs.
