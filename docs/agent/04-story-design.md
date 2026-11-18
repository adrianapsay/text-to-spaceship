# Design direction: the packing story and the run record

Written 2026-11-15 for the two builders of the V4 story work. Read `04-story-brief.md` first; Adrian's words there
outrank this file, and this file outranks the older parts of `DESIGN.md` for these two screens. Screenshot names
below (`arduino-00.png` and so on) are the reference shots in the session scratchpad `ref/` folder; they are not
committed. Colours marked "sampled" were read from those pixels.

The one-line direction: **an Arduino-style lesson on warm paper, with nTop's parameter callouts and CDFAM's honest
working record.** The model is the hero of every step, drawn precisely in an isometric orthographic view, and each
step is a model state with at most four callouts, never a paragraph.

## 1. Resource to UI element

| Resource | Becomes | From | Adrian's note |
|---|---|---|---|
| Arduino learn site | The whole story screen: paper ground, centre isometric model, callout cards on dotted leaders ending in circles, right panel with four tabs, bottom step strip with thumbnails and the current tile outlined, floating toolbar with a hint line, "4/8" counter and recorded date block top right | `arduino-00.png` | "a 3D model you can interact with that explains each step ... walk non-experts through how specific parts were chosen and packed in space." |
| nTop | Boxed parameter values on callouts ("■ ROOM [93.6] MM"), ■ small-caps section labels, ruled lines with end ticks, one dark section (the variants grid, step 6), the variants thumbnail grid with a mono caption | `ntop-00.png` (boxed DEG values), `ntop-03.png` (SPAN [26] FT on dark), `ntop-02.png` (■ A NEW APPROACH, ruled line with ticks, dashed column rules), `ntop-05.png` and `ntop-06.png` (variant grid, "ONE NOTEBOOK · 24000 VARIANTS") | "Don't neglect this. this is cool too." |
| CDFAM ClaudeBot | The run record page: "Status." and "So far." leads, boxed mono tabs (The process, Issue log, Latest layout, Parts), issue log table, milestone timeline with dots on a line, parts table with files, Assembly / part 3D picker, "How the layout is decided" with the three named design-space colours | `cdfam-00.png` (tabs), `cdfam-02.png` (Status, So far), `cdfam-04.png` to `cdfam-06.png` (issue log, token table), `cdfam-07.png` and `cdfam-08.png` (timeline), `cdfam-09.png` (parts table), `cdfam-10.png` (3D picker), `cdfam-11.png` and `cdfam.txt` lines 178 to 211 (grey may use, green must keep, red must avoid) | "THIS IS VERY COOL, FOLLOW THEIR PROCESSES AND BE INSPIRED BY THEM TOO." |
| Gripper build log | The run record's one time axis with numbered stages and an event shape per kind (● brief, ■ pack, ◆ certify, ▲ fix), "Play the story" button that opens the story screen, click anything to see what made it | `gripper-00.png` (stages row, shape legend, Places to start) | "a better template to present a satellite design run from mission prompt to certified layout which is told as a story with each stage showing evidence" |
| Drafter | Step 3 parts panel (BOM rows with a check state and "2 need review", properties as key and value rows with chips), step drawings as sheets with a mono title block ("STEP 4 · PLACING · SHEET 4 OF 8") and drawing-style dimension callouts | `drafter-00.png` (BOM, view cube, properties), `drafter-02.png` (8X Ø5±0.125 THRU callout), `drafter-03.png` (SHEET 1 OF 1 · REV A block) | "autogenerates annotations, tolerances, manufacturing callouts that engineers would produce by hand." |
| Cognitive Design Systems | Step 6 framing: the concept loop as a set of variants compared on engineering numbers (fill, mass, centre of mass, checks), not a single answer | `cds-04.png` (variant list with KPI chips), `cds-00.png` | "exploration of different concepts using generative and manufacturing-driven sim-driven design." |
| Infinitform | Copy tone of the variants caption ("8 layouts, every one checked"). No acid green, no wide display type | `infinitform-01.png`, `infinitform-04.png` | "generative design ... with full design history natively in Fusion, NX, SolidWorks." |
| Impeccable | The before and after evidence pair, and the rules we keep: no cards in cards, no eyebrow pill chips, no side-tab borders, no beige plus serif | `impeccable-01.png`, `impeccable-02.png` | "hard to say what's objectively good as a UI, especially considering your users." |
| Hartmann paper | Step 6 and the run record show the whole family of variants and the failed ones, not just the winner | no screenshot; `docs/agent/resources/hartmann-systems-paper.md` | "build and compare families of systems; use evals to discover things, as well as confirming them" |
| PLE benchmark | Step 7 and the header verdict: two numbers kept apart ("9 of 9 checks", "Certified"), a layout with 8 of 9 is shown as not certified | no screenshot; `docs/agent/resources/ple-benchmark.md` | "our layouts are certified by deterministic checks rather than trusted from the LLM." |

## 2. Visual system

**Ground.** Paper in both OS themes; there is no separate dark theme. Dark appears only as a section (the run record
variants band), as nTop alternates. Step 6 moved onto paper on 2026-11-15 after the critic's review: a near-black stage on
one step only broke the story's rhythm and left the 3D controls with nothing to act on.

| Token | Hex | Use | Contrast on paper |
|---|---|---|---|
| `paper` | `#f7efe0` (sampled, Arduino) | page and stage ground | |
| `paper-raised` | `#fbf6ec` | callout cards, panel, toolbar, step tiles | |
| `paper-sunken` | `#efe5d2` | table header band, empty tracks, code block | |
| `paper-edge` | `#d7cbb9` (sampled, Arduino card edge) | 1px card and tile edge | 1.40 (decorative) |
| `rule` | `#c9bfae` (nTop rule `#c8c4bf`, warmed) | ruled lines, ticks, dashed column rules | 1.59 (decorative) |
| `ink` | `#18213d` (sampled, Arduino text) | text, leader lines, end circles, envelope edges, selection outline | 13.88 |
| `ink-2` | `#5b5f6b` | the plain line in callouts, secondary text | 5.58 |
| `ink-3` | `#6e6a62` | mono keys and units | 4.71 |
| `box-fill` | `#fffaf1` | inside boxed values | ink on it 15.26 |
| `focus` | `#3d55c4` (softbox periwinkle, deepened) | focus ring, progress fill, scrub thumb; never on the model | 5.58 |
| `current` | `#3f7f8e` (sampled, Arduino active lesson) | outline of the current step tile and current tab underline | 3.96 |
| `dark` | `#0d0c0b` (sampled, nTop) | dark section ground; text `#f6f2ef` (17.56) and `#a1a1a6` (7.60) | |

**Type.** Bundled with the app so it still runs offline: `@fontsource-variable/archivo@5.3.0` and
`@fontsource/ibm-plex-mono@5.3.0` (pin exact versions in the lockfile; system stacks stay as fallbacks).

| Role | Face | Size / weight / tracking |
|---|---|---|
| Display (run record H1) | Archivo | clamp(36px, 5vw, 60px) / 700 / -0.03em, line 1.0 |
| Step title in panel, section heading | Archivo | 26px / 700 / -0.02em (section heading 32px) |
| Figures in totals strips | Archivo, `tnum` | 28px / 600 / -0.01em |
| Callout title, tab names, step tile names | IBM Plex Mono, uppercase via CSS | 12px / 600 / +0.06em |
| Section label, keys, units, captions | IBM Plex Mono, uppercase via CSS | 11px / 500 / +0.10em |
| Boxed values | IBM Plex Mono | 15px / 500, right aligned |
| Body and the callout's plain line | system text stack (unchanged) | 14px / 400 / 1.5 (callout line 13px / 1.4) |

Write labels in sentence case in the DOM and uppercase them with `text-transform`, so screen readers read words.

**Callout** (Arduino card plus nTop boxed value). Card on `paper-raised`, 1px `paper-edge`, radius 4px, padding
12px 14px, width 208 to 248px. Row 1: a 20px line icon (1.5px stroke, `ink`) and the mono title. Row 2: one plain
sentence in `ink-2`, at most two lines. Optional row 3, the value: an 8px square (■) in the category colour, the mono
key, the boxed value (1px `ink` border, radius 2px, padding 2px 8px, min width 48px, `box-fill`) and the unit in mono
`ink-3`, for example `■ ROOM [ 93.6 ] MM`. A bare tag (no card, row 3 alone) sits right on the geometry, as on
`ntop-03.png`. **Leader:** 1px `ink` at 70%, dotted (`stroke-dasharray: 2 3`), routed in at most one elbow,
starting at the card's nearest edge midpoint and ending in a 7px circle (1.5px `ink` ring, `paper` fill) on the exact
projected 3D anchor, recomputed every frame. Cards sit in four fixed slots (top left, top right, bottom left,
bottom right of the stage) so leaders never cross; the anchor moves, the card does not. At most four per step. Under
600px wide, cards become numbered pins (18px `ink` circle, mono number in paper) with the cards listed below the stage.

**Section label.** An 8px ■ in `ink` (or the category colour), 8px gap, mono 11px label, placed 24px under a
ruled line, once per section. Never a pill, never stacked above a headline as an eyebrow.

**Ruled line.** 1px `rule` across the content width with a 1px by 9px vertical tick at each end (nTop `|———|`).
The dashed variant (1px, dash 3 3) divides columns or table rows. Rules only between sections; everything else is
separated by space and surface.

**Subsystem colours, re-tuned for paper** (same hue families as `DESIGN.md`; the dark section keeps the old hexes).
Each always sits beside its name in `ink`; subsystem names are never set in colour.

| Subsystem | Paper hex | On paper | Dark section hex |
|---|---|---|---|
| Payload | `#c2306f` | 4.66 | `#e0458a` |
| Attitude control | `#1b7f55` | 4.36 | `#22a06b` |
| Comms and GNSS | `#0b7f9c` | 4.06 | `#0ea5c6` |
| Computer | `#6d43d9` | 5.32 | `#8b5cf6` |
| Power | `#a87a00` | 3.37 | `#f5b700` |
| Structure | `#64748b` | 4.16 | `#94a3b8` |
| Propulsion | `#c2560c` | 3.97 | `#f97316` |
| Unassigned | `#767b85` | 3.72 | `#cbd5e1` |

On the model, parts take these as base colour with a 1px edge in the same hue mixed 45% toward `ink`.

**Design-space colours** (CDFAM's three classes; blue and vermillion replace green and red so red-green colour-blind
readers can tell them apart; each also has its own pattern and name).

| Name on screen | Hex | Drawn as | Means |
|---|---|---|---|
| May use | `#8c877d` | 10% fill, 1px dotted edge | the usable volume inside the frame |
| Must keep | `#1f519b` (nTop blue) | 8% fill, 1.5px solid edge | the centre-of-mass box, any part the brief pins |
| Must avoid | `#c0471a` | 45° hatch, 6px pitch, 1.5px lines, 1.5px solid edge | rails, keep-outs, harness channel, end-plate lip |

**Status** (shape, word and colour, always all three).

| State | Shape | Word on screen | Paper hex (wash) | Dark hex |
|---|---|---|---|---|
| Certified / Pass | filled circle with a tick | "Certified", "Pass" | `#1e7a46` (`#e3efe4`) | `#5ee39a` |
| Not certified / proven failure | filled triangle with a cross | "Not certified", "Fails" | `#b42318` (`#f8e1dc`) | `#ff7b72` |
| Inconclusive | hollow diamond with a question mark | "Not proven" | `#8a5a00` (`#f6e8c8`) | `#f6c46b` |
| Not checked yet | dashed hollow circle | "Not checked yet" | `ink-3` | `#a1a1a6` |

**3D drawing.** Orthographic, Z up, true isometric view direction (1, -1, 1) normalised (elevation 35.26°,
azimuth -45°); the frame fills about 62% of the stage height, centred 40px left of the stage centre. Drag still
orbits; "Reset view" returns to the isometric view. Light is quiet and flat so colours read: hemisphere light
(sky `#fffaf0`, ground `#d9ccb6`, 1.0), key directional from (-300, -200, 500) at 1.4 in `#fff6e8`, fill from
(300, 300, 100) at 0.35; `MeshStandardMaterial` roughness 0.85, metalness 0. Contact shadow under the frame with
drei `ContactShadows`: opacity 0.28, blur 2.4, colour `#5a4a35`, scale 1.6 times the footprint. No glow on paper.
**Line weights:** envelope edges 1.25px `ink` at 55%; rails 1px `ink` edges with the must-avoid hatch; part edges
1px; measure lines 1px `ink` with 45° slash terminators and a boxed value; leaders 1px dotted; selection 2px `ink`
outline. The centre of mass is the standard quartered circle (10px, `ink` and `paper` quadrants).

## 3. The packing story screen

### Desktop, 1440 by 900

```
+------------------------------------------------------------------------------------------------------------+
| TEXT-TO-SPACESHIP            3U imager built from small catalog modules     +-------------------------+    |
| BRIEF · PACK · CERTIFY       Conceptual design only, not flight-qualified   | ● Certified   STEP 4/8  |    |
|                                                         Explore the run ->  | [====------]  NOV 15,   |    |
|                                                                             | recorded data 09:56:03  |    |
+-----------------------------------------------------------------------------+-------------------------+----+
|                                                                       |  OVERVIEW  PARTS  NUMBERS  SOURCES |
|   +----------------------+                  +----------------------+  |  ----------                        |
|   | [i] NANOMIND A3200   |                  | [i] FILL SO FAR      |  |  Part 3 of 5 placed                |
|   | Placed third, beside |                  | ■ FILL [ 12.4 ] %    |  |  The packer put the computer      |
|   | the wheel.           |                  +----------o-----------+  |  next to the reaction wheel, the   |
|   +-----------o----------+                             :              |  third move it recorded.           |
|               :            .------------.              :              |                                    |
|               :...........o|  isometric |              :              |  [icon] Mass placed  0.668 kg      |
|                            |  3U frame,  |o.............              |  [icon] Order        recorded      |
|                            |  parts going|                            |  [icon] Gap so far   2.4 mm        |
|                            |  in one by  |                            |                                    |
|   ■ May use  ▨ Must avoid  |  one        |    +--------------------+  |  ■ SAME DATA FROM THE CLI      [+] |
|   □ Must keep              '------------'     | [i] NEXT           |  |                                    |
|   ■ Payload ■ Computer ... ~~contact shadow~~ | CubeWheel goes in  |  |                                    |
|   |---- 50 mm ----|                           | fourth.            |  |                                    |
|                                               +--------------------+  |                                    |
|          Drag to turn · scroll to zoom · ← → steps · space plays     |                                    |
|        ( ⟲ | − + | ◀  ▶‖  ▶ | 1× | ===o======  part 3 of 5 )          |                                    |
+-----------------------------------------------------------------------+------------------------------------+
| ■ THE STORY OF THIS RUN                                                                                    |
| [img 1. THE BRIEF >] [img 2. DESIGN SPACE >] [img 3. THE PARTS >] [#4. PLACING >] [img 5. THE SEARCH >]    |
| [img 6. VARIANTS >] [img 7. THE CHECKS >] [img 8. THE RESULT >]   (one row of 8 at 1440, 160 x 72 each)    |
+------------------------------------------------------------------------------------------------------------+
```

Sizes: top bar 72px; stage 1032 by 640; right panel 392px wide on `paper-raised`, tabs 44px; step strip 128px
(section label plus one row of eight 160 by 72 tiles, each a 56px isometric thumbnail of that step's model state,
the mono step name and a chevron; done tiles carry a small ink tick, the current tile a 1.5px `current` outline).
The playback toolbar floats 16px above the strip, centred in the stage, on `paper-raised` with the float shadow.

**Tabs:** Overview (the answer, one plain sentence, three icon rows of facts, as Arduino's Overview), Parts (this
step's parts, Drafter rows: thumbnail, name, quantity, why it is here, mass, size, check state; the selected part's
properties beneath), Numbers (measured against limit for each value shown, with the equation or rule), Sources
(where each value came from, and which recorded frame is on screen). "Same data from the CLI" is collapsed at the
panel foot and shows the `t2s4` or MCP call that returns this step.

**Header block** (Arduino's BASICS box): verdict shape and word, "Step 4/8" with a thin progress bar in `focus`, and
"recorded data" with the run's recorded date and time in mono. Live runs show "live" instead and the counter grows
as events arrive. **Explore the run** is a text link in the top bar and opens the existing Run screen.

### Phone, 390 by 844

```
+--------------------------------------+
| T2S        ● Certified        4/8    |
| 3U imager built from small catalog   |
| modules                    Explore ->|
+--------------------------------------+
|                                      |
|         (1)                          |
|          o  .--------.               |
|             | iso 3U |  o (2)        |
|             | frame  |               |
|      (3) o  '--------'               |
|          ~~ shadow ~~                |
|  ■ May use ▨ Must avoid □ Must keep  |
+--------------------------------------+
| ( ◀ | ▶‖ | ▶ | 1× | ==o=== 3 of 5 )  |
+--------------------------------------+
| <[1][2][3][#4][5][6][7][8]>  scrolls |
|  inside its own row, snaps per tile  |
+--------------------------------------+
| OVERVIEW  PARTS  NUMBERS  SOURCES    |
| Part 3 of 5 placed                   |
| The packer put the computer next to  |
| the reaction wheel.                  |
| (1) NANOMIND A3200  placed third     |
| (2) ■ FILL [ 12.4 ] %                |
| (3) NEXT  CubeWheel goes in fourth   |
+--------------------------------------+
```

Stage 390 by 360 with 16px gutters; callouts become numbered pins listed in the panel; the step strip scrolls
inside its own row (the page never scrolls sideways); the hint line is dropped for "Drag to turn" under the stage.

## 4. The eight steps

Each step: what the 3D shows, callouts (at most four), the panel's answer and one sentence, the motion and the
reduced-motion version. Numbers are the demo run's (`v4-demo-3u-small-modules`); builders read real values from
`t2s-steps/1` and the run.

1. **The brief.** 3D: the empty 3U envelope as edges only, with three measure lines (100 × 100 × 340.5 mm).
   Callouts (bare nTop tags): `■ SIZE [3U]`, `■ MASS LIMIT [3.00] KG`, `■ CENTRE OF MASS LIMIT [x] MM`,
   `■ REQUIRED SUBSYSTEMS [5]`. Answer: the mission in the user's words, in quotes. Sentence: "The brief sets four
   limits that every layout has to meet." Motion: edges draw in over 600ms, tags fade in 80ms apart. Reduced:
   all shown at once.
2. **The design space.** 3D: frame and rails solid; usable volume in May use; rails and keep-outs in Must avoid
   hatch; the centre-of-mass box in Must keep. Legend on the stage names all three. Callouts: `■ ROOM [93.6] MM`,
   `■ USABLE HEIGHT [x] MM`, `▨ RAILS [8.5] MM SQUARE`, `□ COM BOX [x × y × z] MM`. Answer: "Parts may use 93.6 by
   93.6 by x mm." Sentence: "Grey is the room the parts may use, hatched is what they must avoid, and blue is the
   box the centre of mass must stay inside." Motion: volume, then hatch, then box, 300ms each. Reduced: static.
3. **The parts.** 3D: camera pulls back to fit; the parts stand in a row on the ground to the right of the frame,
   grouped by subsystem, each group under a ■ label in its colour. Callouts: one per group with the mass and why it
   is here ("From your brief", "Added by V3's Builder", "Your STL", "Added by the proposer"), up to four, heaviest
   first. Parts tab opens by default here. Answer: "7 parts, 1.202 kg." Sentence: "Each part is here because the
   brief, V3's Builder, your STL or the proposer asked for it." Motion: parts slide out of the frame to their
   places, 500ms. Reduced: static.
4. **Placing the parts.** 3D: parts move from the row into the frame one at a time in the recorded order; placed
   parts stay. Callouts: the part being placed (name and position), `■ FILL [x] %`, `■ MASS PLACED [x] KG`, and
   "next" naming the following part. Scrub label "part 3 of 5". Answer: "Part 3 of 5 placed." Sentence: "Parts go
   in in the order the packer recorded." If the order was not recoverable the sentence reads "This is a display
   order; the packer did not record its sequence", and the Sources tab says the same. Motion: each part travels
   400ms (ease-out) and the stage holds 600ms. Reduced: each part appears in place, no travel.
5. **The search.** 3D: the best layout at the current recorded improvement; tweening between frames is allowed
   (300ms) but the label always names the recorded frame. A 360 by 120 chart sits bottom left on the stage: score
   over evaluations as a step line, a dot per improvement, the current one ringed. Callouts:
   `■ IMPROVEMENT [4 OF 11]`, `■ EVALUATION [1,240]`, `■ SCORE [x]`, and the part that moved most ("CubeWheel moved
   18 mm"). Answer: "11 better layouts found in x evaluations." Sentence: "Each frame is a better layout the search
   recorded; x smaller ones were dropped to keep the replay short." Reduced: frames swap with no tween.
6. **The variants** (on paper, revised 2026-11-15). The nTop grid sits on the stage's left: every variant as an
   isometric drawing in the paper subsystem hexes, with its verdict as shape and word, its name, its centre-of-mass
   offset (or "6 of 9 checks pass") and its recorded improvement. The picked variant is drawn large on the stage.
   All tiles and the large model replay their recorded searches on one evaluation clock; picking a tile restarts it,
   changes the panel and makes the rest of the story tell that variant. Tag on the first certified tile: "Best
   certified", plus ", highest fill" only when the fills differ. Answer: "3 of 6 variants are certified." The one
   action is "Check this layout". Reduced motion: the replay steps through its frames without tweening.
7. **The checks.** 3D: back on paper with the chosen variant. Overlays: a dimension line across the smallest gap,
   the quartered centre-of-mass mark inside the Must keep box with its offset line, any overlap as Must avoid hatch
   in the error colour, any unproven region with a dashed edge. Callouts: `■ SMALLEST GAP [2.2] MM`,
   `■ CENTRE OF MASS [15.1] MM OFF CENTRE`, `■ MASS [1.202] OF 3.00 KG`, `● 9 OF 9 CHECKS`. Panel lists every check
   with shape and word (Pass, Fails, Not proven), measured and limit. Answer: "All 9 checks pass." Sentence: "The
   certifier measured every gap on the exact boxes, so nothing here is taken on trust." Motion: measure lines draw
   one after another, 400ms each. Reduced: all at once.
8. **The result.** 3D: the certified layout, one slow 20° turn over 2.4s, then still. Callouts: "Certified, 9 of 9
   checks" and a dashed-circle "Not checked yet" card whose line reads "Thermal, vibration and power over an orbit
   are not checked yet." Panel: the verdict, the BOM summary (count, mass), the proof
   reference, "Not checked yet", the primary "Get the BOM" and a link "Open the run record". Reduced: no turn.

Keyboard: ← and → change step, space plays and pauses, Home and End jump, the strip tiles are buttons in tab order,
and the scrub is a native range input. A live run plays the steps as events arrive and greys tiles not reached yet.

## 5. The run record page

```
+------------------------------------------------------------------------------------------------------------+
| TEXT-TO-SPACESHIP                                         Play the story ->   Explore the run ->           |
|------------------------------------------------------------------------------------------------------------|
| RUN RECORD · RECORDED NOV 15, 2026 09:56 · RUN-20261115-095603-ADDC                                        |
| 3U imager built from small catalog modules                                       (Archivo 60px)            |
| Status. Certified. V4 seed 1 passes all 9 checks in 3U.                                                    |
| So far. 8 layouts, 3 certified, x evaluations, 8 s. Driven by an agent, x tokens, model x.                 |
| |------------------------------------------------------------------------------------------------------|  |
| | ● Certified | 8 variants | 3 certified | x evaluations | 8 s | x tokens |   (totals strip)            |  |
| [ THE PROCESS ] [ ISSUE LOG ] [ LATEST LAYOUT ] [ PARTS ]          (CDFAM boxed mono tabs)                 |
|------------------------------------------------------------------------------------------------------------|
| ■ TIMELINE                                                                                                 |
| o-----------------o-----------------o-----------------o-----------------o-----------------o--------------  |
| [drawing]         [drawing]         [drawing]         [drawing]         [drawing]         [drawing]         |
| 09:56:03          09:56:04          09:56:05          09:56:09          09:56:10          09:56:11          |
| ● Brief read      ■ Parts chosen    ■ Packed seed 1   ◆ Certified      ▲ p1 fails gap    ◆ Result          |
|------------------------------------------------------------------------------------------------------------|
| ■ HOW THE LAYOUT IS DECIDED                                                                                |
| The packer is given a volume it may use,      |   [isometric design-space drawing]                         |
| what it must keep and what it must avoid...   |   ■ May use  □ Must keep  ▨ Must avoid                     |
| The same inputs give the same layout.         |                                                            |
|------------------------------------------------------------------------------------------------------------|
| ■ ISSUE LOG                                                                                                |
| WHEN     | WHAT HAPPENED                          | WHOSE      | WHAT IT COST AND WHERE IT STANDS              |
| 09:56:10 | Proposed layout p1 left 0.9 mm between | proposer   | ▲ Fails. Not certified, kept for comparison.  |
|          | the wheel and the computer.            |            |                                               |
|------------------------------------------------------------------------------------------------------------|
| ■ PARTS                                                                                                    |
| PART | WHAT IT DOES | WHY IT IS HERE | MASS kg | SIZE mm | SOURCE | FILE (STL, or "no file")              |
|------------------------------------------------------------------------------------------------------------|
| ■ STEP DRAWINGS  (simplified isometric drawings, labelled as such)                                         |
| [sheet 1] [sheet 2] [sheet 3] [sheet 4]   each with a mono title block                                     |
| [sheet 5] [sheet 6] [sheet 7] [sheet 8]   "STEP 4 · PLACING · SHEET 4 OF 8"                                |
|------------------------------------------------------------------------------------------------------------|
| ■ NOT CHECKED YET     Thermal, vibration and power over an orbit are not checked yet. Concept-level only.  |
+------------------------------------------------------------------------------------------------------------+
```

The process tab holds the timeline, "How the layout is decided" and the step drawings. Latest layout holds the 3D
picker on paper (Assembly, then one button per part, as `cdfam-10.png`). The variants band inside The process is
the one dark section on this page (nTop grid of every variant, failed ones included). Timeline event shapes follow
the gripper legend: ● brief, ■ pack, ◆ certify, ▲ fix or failure; one time axis, numbered stages. A token table
(day or run, main work, model, output, input) appears only when an agent drove the run. Tables: mono uppercase
header row on `paper-sunken`, 1px `rule` under the header, dashed rules between rows, numbers right aligned.
Phone: tabs wrap to two rows, the timeline becomes vertical (dot and line on the left), tables become stacked
rows with the mono key before each value.

## 6. What not to do

- No dark viewer that shows only the final layout. Paper is the ground; dark is one section, not the screen.
- No step that is a paragraph. Every step changes the model; text is one answer and one sentence.
- No colour without a word or shape: subsystems carry their name, status carries shape and word, design-space
  classes carry pattern and name.
- No cards inside cards. The panel is one surface; callouts sit on the stage, never inside the panel.
- No invented animation presented as the engine's work. Frames are recorded; tweens are labelled with the recorded
  frame; an unrecoverable order says it is a display order.
- No more than four callouts on a step, and no leader lines crossing.
- No eyebrow pill chips, no side-tab borders, no beige plus serif, no purple gradients, no glow on paper.
- No "Label: explanation" colon sentences in copy; keep units and real terms (centre of mass, CDS box, keep-out).
- No sideways page scroll at 390px; only the step strip scrolls inside itself.
- No claim beyond concept level: "Conceptual design only, not flight-qualified" stays in the top bar.
