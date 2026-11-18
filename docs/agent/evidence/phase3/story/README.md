# Packing story evidence (2026-11-15, after the critic's fixes)

Everything here was made on `t2s/v4-story` after the fixes for the critic's ranked list, against the V4 API serving the
built frontend. Conceptual design only, not flight-qualified.

## What the story shows

One run, told in eight steps on paper, each a model state with at most four callouts on dotted leaders, a tabbed panel
(the answer, one sentence, then numbers and sources on request) and a strip of the eight steps with a drawing of each.

1. **The brief.** The mission in its author's words and the four limits as boxed values on the frame: size, mass limit,
   "centre of mass within 40 mm of the centre" (the brief's distance rule) and the required subsystems.
2. **The design space.** Grey is the room parts may use (93.6 mm across in 3U), hatched red is what they must avoid
   (the rails), blue is the CDS Rev 14.1 centre-of-mass box, boxed as ±20 / ±20 / ±70 mm and called a second, stricter
   rule.
3. **The parts.** Every packed part on the bench beside the frame, grouped by job. User STL parts (the two printed
   L-brackets) are drawn from the run's own STL; catalog parts with no CAD are simplified boxes, and the legend says so.
4. **Placing.** "How the winning layout is built, one part at a time." Parts go in in the recorded decoder order, each
   with one plain line ("First of 4. It goes against the near left wall, halfway up the frame, where a bracket can hold
   it.") and its mass boxed. The packer's own recorded account sits behind "How the packer placed them".
5. **The search.** The recorded improvements replayed on the model, with the final layout drawn as a faint ghost, so
   the frames read as steps toward the layout step 4 built. The part that moved most is traced from its old pose with an
   arrow. Scores read "Rule violation total" or "Lower is better", changes as absolute decimals, and the chart has
   values on its score axis.
6. **The variants.** Every packer's layout as a drawing on paper (nTop grid), each with its verdict in words, the
   centre-of-mass offset (the differentiator when the fills tie) and its recorded improvement. All tiles and the
   picked variant, drawn large on the stage, replay their recorded searches on one evaluation clock. Picking a tile
   changes the stage and the panel, and the rest of the story then tells that variant.
7. **The checks.** Each check on the model. A failure is named as what it is: on the relay run, "Centre of mass box,
   5.1 mm outside the ±20 mm box", with the mark and a measure line in the inconclusive tone, while the passing brief
   rule reads "Centre of mass distance, within the brief's 40 mm". The sentence says "This layout fails the CDS
   centre-of-mass box by 5.1 mm along x. The search found no layout that passes, which does not prove none exists."
8. **The result.** The verdict on the model (a failing run names its failure in one line), the BOM boxed, the run
   record one click away, and one "Not checked yet" list.

Click any part on the model to open the Parts tab on its row with a callout saying what it is, its job, why it is
there, its mass and how it is drawn. The toolbar turns the model left and right (keyboard reachable), resets, zooms,
plays, steps and scrubs. ←/→ change steps. The detailed Run screen ("Explore the detailed run screen") is now on the
same paper tokens and shows the brief's title.

## How to run it

```sh
. tools/env.sh && cd backend
T2S_V4_PORT=8786 T2S_V4_DATA=<an ignored folder under v4/data> PYTHONPATH=../v4/server:..:src uv run --frozen python -m t2s_v4.api
# in v4/frontend: npm ci && npm run build   (the API serves dist/ at /)
# open http://127.0.0.1:8786/?run=<run_id>            the story (add &step=N&frame=K for a step and recorded frame)
#      http://127.0.0.1:8786/?run=<run_id>&explore    the detailed Run screen
```

The scripts that made this folder are in `v4/frontend/e2e/` and honour `PW_CHROMIUM` (a Chromium binary):
`shoot-story.mjs`, `shoot-record.mjs` (now opens each record tab), `pair-refs.mjs`, `demo-story.mjs` (needs
Playwright's ffmpeg; `PLAYWRIGHT_BROWSERS_PATH=tools/ms-playwright` has it) and `probe-story.mjs` (clicks, turn
buttons, Tab walk, reduced motion, a colon scan of the rendered copy).

## Runs

The three runs packed on the merged tree (budget 2000, V1 and V4 packers, seeds 1 to 3), copied into an ignored data
folder for this pass.

| Run | Brief | Verdict |
|---|---|---|
| `run-20261115-144619-c022` | `benchmarks/briefs/custom-part-3u-printed-l-brackets.json` | certified, 3 of 6 |
| `run-20261115-144650-280d` | `v4/fixtures/briefs/v4-demo-3u-small-modules.json` | certified, 3 of 6 |
| `run-20261115-144654-8eae` | `benchmarks/briefs/simple-3u-amateur-relay.json` | no certified layout |

## Files

| Files | What |
|---|---|
| `story-{desktop,phone}-1..8-*.png`, `brief-*.png` | All eight steps of the L-bracket run at 1440 x 900 and 390 x 844 (phone full page), and the Brief screen |
| `midframe-{desktop,phone}-4/5-*.png` | The same run deep-linked to `&frame=8`: part 4 of 4, and improvement 8 of 15 with the ghost of the final layout |
| `nocert-{desktop,phone}-4..8-*.png` | The relay run, which has no certified layout. Step 7 names the failing CDS centre-of-mass box; step 8 names it in one line |
| `demo-desktop-1..8-*.png` | All eight steps of the V4 demo run |
| `demo.webm`, `demo-poster.png`, `demo.json` | 63.4 s, 1440 x 900, the advisor's one-minute format (2026-11-15 cleanliness pass): the brief in its author's words on step 1; the same run from the terminal, typed out from the recorded output of `v4/t2s4 run` and `v4/t2s4 steps` (shortened, the dropped lines marked …); the 24.6 % fill run playing from the design space through placing (5 parts), the search (19 recorded improvements, at 2x), the six variants, the checks; then the certified result (9 of 9 checks, 1.202 kg, 24.6 % fill) with the CLI drawer open. Made by `v4/frontend/e2e/demo-minute.mjs`; `demo.json` lists every step and frame it passed and the console errors (none). It replaces the older 74 s `story-demo.webm` of the L-bracket run |
| `pair-*.png` | Story and record shots beside the reference sites (Arduino, nTop, Drafter, gripper log, CDFAM); each names its source screenshot |
| `record/`, `record-nocert/` | The run record of the L-bracket and relay runs at both widths: `*-top.png` (status first), `*-tab-<tab>.png` (each tab), section shots, the part picker, the keyboard focus, and `report.json` |
| `explore/` | The detailed Run screen of the relay run on paper, both widths, with the brief's title (`report.txt`) |
| `probe/` | `report.json` from `probe-story.mjs`, with a part picked on the model, the turned view and step 6 under reduced motion |
| `detector/*.txt` | Impeccable 4.9.1 on the running app: all eight steps, the relay run's step 7, the Run screen, the run record and the Brief screen, at 1440 x 900 and 390 x 844 |
| `shots.log` | Per-shot JSON from `shoot-story.mjs`: sideways scroll and console messages |
| `tests.txt` | Every suite, with exact counts |

## Checks on these shots

- Sideways scroll is 0 px on all 40 story shots, both widths, and on the record and Run screen at 390 and 1440.
- Console: no errors anywhere. The one warning on 3D steps is `THREE.Clock` deprecated, raised inside
  @react-three/fiber's own store, not in our code (judged not fixable here, see below). The record page no longer logs
  any 404.
- Keyboard: every Tab stop has a 2 px ring; the order is brand, Explore, turn left, turn right, reset, zoom out, zoom
  in, previous, play, next, speed, (scrub when a step has frames), the tabs, the panel, the CLI drawer, the eight steps.
- The probe found no "Label: text" colon construction in the rendered Overview, Numbers or Sources tabs of any step.
- Light theme only: the story, the record and now the Run screen are paper in both OS themes, as DESIGN.md sets.

## Detector findings: fixed, and judged false

Fixed in this pass:
- `undersized-ui-text` (10.5 px) on the strip's "Step N" labels and the "Best certified" badge: now 11 px.
- `low-contrast` on the Run screen (1.5:1 and 1.8:1): dark glass chips and the selected filter's muted count left over
  from the dark theme. Now on paper tokens.

Judged false, with the reason:
- `cream-palette` (every page): the paper colour is Adrian's direction, sampled from the Arduino site and set in
  DESIGN.md.
- `repeating-stripes-gradient` (step 2): the hatching is the CDFAM "must avoid" colour on the rails and carries meaning.
- `shape-assembled-illustration` (advisory; 2 on story steps, 31 on the record): these are drawings of the recorded part
  boxes and the frame, the subject of the page, not decoration.

## What is recorded data and what is drawn

- Recorded: the placement order and each pose (steps 4), every recorded improvement with its score and poses (step 5
  and the step 6 replays), the variant results and checks (steps 6 to 8), the STL meshes (the run's own `parts/*.stl`),
  the event log behind the record. Labels name the recorded frame ("part 2 of 4", "improvement 8 of 15").
- Drawn for the eye: the travel of a part between the bench and its pose and between recorded frames, the fading trace
  of the part that moved, the ghost of the final layout, the step 6 clock's log scale, the camera turn on step 8.
- Simplified: catalog parts with no CAD are boxes of their catalog size (IDEALIZED), and the story says so in the
  legend, the Parts tab and the pick callout. Record drawings are simplified boxes, labelled so.

## The critic's list, item by item

| # | Item | Status |
|---|---|---|
| 1 | False green on a failing CDS centre-of-mass box (steps 7, 8) | Fixed. Failing checks become callouts (grouped when one cause fails two checks), the mark and a measure line take the inconclusive tone, the passing rule is "Centre of mass distance", the sentence names the failure, step 8 names it in one line. The same issue is fixed on the Run screen tile and the record's latest-layout tag |
| 2 | Steps 4 and 5 read as undoing | Fixed. New step 4 answer and the packer's `how` in the panel; step 5 frame 1 says where it is going, the final layout is a ghost |
| 3 | L-brackets drawn as cubes | Fixed in the story (STLLoader, recorded orientation, matte job colour; boxes kept and labelled for IDEALIZED parts). Not done in the record's SVG drawings |
| 4 | Search replay opaque | Fixed. Mover anchored (x-ray) with an old-pose outline and arrow, plain score labels, absolute deltas (also in the server's recorded notes from now on), score values on the chart axis |
| 5 | Two COM rules share 40 | Fixed (step 1 "Centre of mass within, 40 mm of the centre"; step 2 ±20 / ±20 / ±70 mm and the stricter-rule sentence) |
| 6 | Variants claim and explanation | Fixed. "Best certified" without "highest fill" when fills tie, the offset shown, verdicts in words, packers named, one Check button, the picked variant replayed large, the panel follows the pick, the 2,016 vs 2,000 difference explained |
| 7 | Step 6 dark with dead controls | Fixed. On paper with a real model, so the controls work |
| 8 | Explore opens the old dark screen | Fixed. Brief title, paper tokens, renamed link, once per page |
| 9 | Phone separates model and explanation | Fixed. Model, toolbar, answer, callouts, panel, strip last; repeated facts dropped; pins numbered left to right |
| 10 | Numbers repeated three or four times | Fixed for the cases named (step 4 facts, step 7 "9 of 9" callout, step 8 "Not checked yet") |
| 11 | Step 4 coordinate jargon | Fixed (plain wall and height, mass boxed, coordinates in Numbers) |
| 12 | Model not clickable | Fixed (Parts tab row plus a callout on the part) |
| 13 | Record structure | Fixed. Status and totals first, four real tabs synced to the hash, upright drawings, cv, g, BRKGA and code names out of the prose |
| 14 | Record 404s | Fixed (repo STL link dropped, the run's own copy kept; data favicon) |
| 15 | Strip labels and thumbnails | Fixed. Small-caps step number over a one-line name; 64 px drawings of each step's own state |
| 16 | Colon constructions and code names | Fixed. Code names on their own mono line in Sources; "VALIDATED, limit VALIDATED" reads "Validated"; the record's event summaries read as two sentences |
| 17 | Reduced motion hides the replay | Fixed. The replay steps through without tweening and its button stays |
| 18 | Gap label on the parts | Fixed. The value is on the callout, so no label sits over the parts; the brief-distance callout no longer shares the mark's point when the box fails |
| 19 | THREE.Clock warning | Not fixed. It comes from @react-three/fiber 9.8.1's own store; fixing it means patching or upgrading that dependency |
| 20 | No keyboard rotation | Fixed (turn left and right buttons, aria-labelled) |
