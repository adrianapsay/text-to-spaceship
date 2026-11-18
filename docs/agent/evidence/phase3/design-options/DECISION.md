# V4 Run screen, design options (plan 3d), decision

Judged 2026-11-15 against spec §1 (Run screen) and §6 (visual direction), plan Phase 3 principles 1-10, `DESIGN.md`,
the V3 audit avoid/keep list (`../v3-audit/README.md`), `resources/ntop.md` and `resources/gripper-build-log.md`.
All three options use the same contract fixture (`v4/fixtures/run-sample`, hand-placed poses), so differences below
are design, not data. Every screenshot listed was read. The judge did not run the apps; console, overflow and
detector facts come from each designer's own files in the folder.

| Option | Branch | Commit | Evidence folder |
|---|---|---|---|
| Stage | `t2s/v4-design-stage` | b77009b | `stage/` |
| Ledger | `t2s/v4-design-ledger` | f74cd8c | `ledger/` |
| Story | `t2s/v4-design-story` | 11a7f2e | `story/` |

## Decision

**Winner is Stage (`t2s/v4-design-stage`), with named grafts from Ledger and Story (listed below).** Stage is the only
option where the verdict bar, the variant rows, the stage chip, the envelope line style and the primary button all
describe the same layout at all times. It also gives the 3D model the most room and keeps "Not checked yet" on screen
without scrolling. Ledger has the best traceability text and a clean detector run. Story has the best phone layout
and the most complete honesty list. Each of those has a structural flaw that a graft cannot fix, while their good
parts graft onto Stage's shell easily.

## Scores (1-5)

| Criterion | Stage | Ledger | Story |
|---|---|---|---|
| Certification status unmistakable | **5** | 3 | 4 |
| Readable at a glance (MechE or EECS) | **4** | 4 | 3 |
| 3D stage clarity | **5** | 3 | 3 |
| Traceability (click to see why) | 4 | **5** | 4 |
| Phone layout | 3 | 3 | **5** |
| Honesty labels | 4 | **5** | 4 |
| Detector findings | 4 | **5** | 4 |
| **Total (35)** | **29** | 28 | 27 |

The totals are close, so the two status and stage criteria decided it. Those are the ones spec §6 and the V3 audit
call out by name ("Showing a layout without a single, consistent certified / not certified mark"; "Model at the
centre"). Stage leads on both.

## Per criterion, with the screenshot that shows it

**Certification status.**
- Stage (5). With an uncertified variant selected (`stage/desktop-not-certified.png`), the bar mark turns to amber
  dashed "Not certified | 7 of 9 checks pass". The sentence says "V4 seed 3 fails 2 of 9 checks". The button becomes
  "See what failed", the envelope is dashed amber, the stage chip reads "7 of 9" and the rail row is dashed. The run
  total stays in the sentence ("6 layouts in 3 min 33 s, 3 certified"), and nothing on screen contradicts anything else.
- Ledger (3). The bar mark is run level and stays green "Certified" with "Variant v4-s1 passes all 9 checks" while
  v1-s2 is selected. At the same time the button beside it reads "See what failed", and the stage chip and spec strip
  say not certified (`ledger/desktop-1440x900-not-certified-check.png`, `App.tsx:103,116`). A green Certified seal next
  to a failing layout is exactly what the V3 audit and nTop note say to avoid.
- Story (4). There is a large, clear run mark, and the stage chip is per variant. But the check rows show only an
  amber triangle or a green seal, with no "Pass"/"Fails" word (`story/desktop-failed-check.png`). Spec §6 says status
  is always pill plus icon plus word. The bar also stays run level, like Ledger's, but its button does not change, so
  there is no contradiction, only less information.

**Readable at a glance.**
- Stage (4). It has 5 readouts with units and a sentence under each, and check rows with a Pass/Fails pill, a plain
  name and a value. It loses one point for leaked machine text in the failure detail ("2 problem(s)",
  "cubespace-cubewheel-cw0162.3"). All three options share that problem.
- Ledger (4). Its sentence-first checks ("The centre of mass of the packed parts is 6.3 mm from the envelope centre;
  the brief allows 40 mm") are the best explanatory copy of the three. But the page is dense: a 6-column table, 9
  long check rows and a 5-cell strip all show at once, which goes against "few numbers on screen".
- Story (3). Its plain check names are good ("Parts keep their minimum gap"). But the "X of Y" value format misreads
  for minimum limits: "2.4 of 2.2 mm" and "1.6 of 2 mm" look like fractions. The answer also scrolls away. The
  verdict, the variants and the checks are steps 0, 3 and 4 of one long column (`story/desktop-full.png`).

**3D stage clarity.**
- Stage (5). The model fills about 65% of the width and nearly the full height (`stage/desktop-certified.png`). It has
  an exact mm scale bar, a legend, an axis gizmo, no floating labels, arrow-key and +/- camera control, and a visible
  focus ring (`stage/desktop-keyboard-focus.png`). A check click dims the other parts and lights the culprit
  (`stage/desktop-not-certified.png`).
- Ledger (3). The stage is half width, and the envelope top is clipped in every desktop shot
  (`ledger/desktop-1440x900-certified.png`). The axis gizmo shows stray grey dots. The CoM dot and the
  check-highlight dimming are good.
- Story (3). The canvas is short, about 280-500 px high, so the 3U stack renders small (`story/desktop-verdict.png`).
  The Angled/Front/Side/Top buttons are a real plus. There is no arrow-key orbit, which is short of spec §6
  "keyboard camera parity".

**Traceability.**
- Ledger (5). Every check row carries "measured, limit, N parts". The Why panel shows mass, mass source, size, job,
  IDEALIZED, "Placed at x/y/z from the envelope centre" and the source link (`ledger/desktop-1440x900-part-selected.png`).
  BOM rows light their parts in 3D.
- Stage (4). A check opens in place with measured, limit, a "Moving X by 4.6 mm along -y would fix it" hint, parts
  involved, source and rule name. Proof level appears when the failure has one (`App.tsx:188`). A part shows
  subsystem, mass, mass source, size, vendor, role, IDEALIZED and the datasheet (`stage/desktop-part.png`). It has no
  placement coordinates and no "checks that name this part".
- Story (4). Its detail panel shows the proof level explicitly ("G0, a certified lower bound") and has part chips.
  Each story step has an "Evidence, N events" disclosure, the only direct use of the `t2s-run/1` event log
  (principle 7, gripper item 4). Its hint copy, "Move the last part named 0.4 mm along +z", is unclear.

**Phone (390 px, all 0 px horizontal scroll).**
- Story (5). The stage is sticky at the top, and the check detail opens inline under the row, so the highlight and
  the explanation are on screen together (`story/phone-check.png`).
- Stage (3). One column with the verdict and BOM button first. But after selecting a check the stage is far above,
  out of sight (`stage/phone-not-certified.png`). The legend overlaps the model's lower edge, and the stacked BOM is
  very long (`stage/phone-certified-full.png`).
- Ledger (3). The variant cards break units onto their own line ("77.7 / %", "≥ 2.4 / mm") in
  `ledger/phone-390x844-full.png`. The phone BOM drops mass and source and keeps only Part, Role and Qty.

**Honesty labels.**
- Ledger (5). "Conceptual design only" and "not flight-qualified" are in the bar, "Sample data, hand-placed poses" is
  in the top bar, and VALIDATED, ENGINEERING-CONSTRAINED is in the verdict sub-line. "Not checked yet" is a checklist
  with "7 limits of this model". The clearance reads "at least 2.4 mm, a proven lower bound, not an exact gap".
- Stage (4). It has the bar chips, an IDEALIZED chip on the stage, "at least 2.4 mm a certified lower bound" and
  "Not checked yet" pinned at the bottom of the right drawer. VALIDATED, ENGINEERING-CONSTRAINED appears only inside
  the failure source text, not as a visible label.
- Story (4). It has the most complete list (it includes the `send.unenforced()` lines: frame model, external
  antenna, fields of view, CoM assumption). But on desktop that list is at the bottom of a long page, so it is not
  "always visible", which spec §1 requires.

**Detector** (`<option>/detect.txt`).
- Ledger had 0 findings.
- Stage and Story each had 1 finding, `radial-spotlight-glow`, on the one DESIGN.md softbox. Both designers judged it
  deliberate, which matches the V3 audit ("V4 may keep one soft light but must not grow it").
- Ledger's stage uses the same kind of radial-gradient softbox (`styles.css:132`, on `.stage-canvas`) and was not
  flagged, so the gap between Ledger and the other two is the detector's threshold, not a design difference.
- None of the three had contrast, nested-card, side-tab or font findings. None measured contrast by hand.

## Why the others lost

- **Ledger** has the best words and the strongest audit trail. It lost because its headline mark can show a green
  "Certified" seal beside a failing layout and a "See what failed" button. That breaks principle 2 and spec §6 at
  the most-read spot on the page. Its stage is also secondary to a table, which is the opposite of "model at the
  centre". Fixing both means rebuilding its layout, while its good parts (check copy, Why panel, BOM-lights-parts)
  move to Stage cheaply.
- **Story** has the best phone layout and the closest fit to the gripper build log. It lost because a story column
  pushes the answer, the variants and "Not checked yet" below the fold on desktop. The gripper note itself warns
  against using the build-log page as an app UI pattern ("It is a read-only retrospective page"). Its check rows also
  lack status words, and its "2.4 of 2.2 mm" format misreads. The story belongs in Phase 4's build log, and its
  evidence disclosure can live in Stage's drawer.

## Grafts onto Stage (do these in 3e, one per branch where they touch different files)

From **Ledger**
1. The sentence-first check rows: one sentence, then a quiet "measured, limit, N parts" line. These replace Stage's
   label-plus-number rows in the Checks tab.
2. The Why-panel fields for a part: "Placed at x, y, z mm from the envelope centre" and the checks that name the part.
   Also the BOM row click that lights its parts in 3D.
3. The CoM dot on the stage, with a legend entry.
4. The "Sample data, hand-placed poses" chip whenever the run is a fixture, and VALIDATED, ENGINEERING-CONSTRAINED as a
   visible label in the verdict sub-line (spec §6 "stay visible").
5. Column sort (fill, mass, CoM offset, clearance, checks) as an optional table view of the rail, closer to nTop's
   result table. Keep the thumbnail rail as the default.

From **Story**
6. The phone pattern: a sticky stage at the top and check or part detail inline under the tapped row.
7. The proof-level line, always shown when a level exists ("G0, a certified lower bound"), with the tooltip.
8. An "Evidence, N events" disclosure in the check and part detail, read from the run's events (principle 7).
9. The full "Not checked yet" list, including the `send.unenforced()` lines, behind Stage's existing "7 more limits"
   disclosure.
10. The Angled, Front, Side and Top view buttons beside the existing arrow-key control. Also the one-line "why it
    fails" under each failing variant in the rail ("Fails the certifier's gap check and minimum gap").

Fixes Stage still needs (from this review and the designer's own gaps)
- Replace machine strings in failure text with part names. "2 problem(s)" and "cubespace-cubewheel-cw0162.3" should
  read "2 problems" and "CubeSpace CubeWheel CW0162 (3)", in all three options' shared copy.
- On phone, stop the legend from overlapping the model. Raise the contrast and size of the axis gizmo labels.
- Rename the primary button "Get the BOM and files" once file export exists (spec §1). Until then "Get the BOM" is
  the honest label.
- Draw the failing pair as a callout in the side list with a leader line. Use red only for OVERLAP-level pairs
  (spec §6). Today the lit part keeps its subsystem colour, which is fine but does not say which pair.
- Show sizing equations once the API provides them (spec §1 item 4). The fixture has none.

## Shared caveats
- All judgments come from fixture screenshots. Real engine output (different part counts, 6U and 12U, OVERLAP pairs,
  the "No certified layout" and "Not checked yet" marks) was not shown by any option.
- No option measured contrast by hand or ran the full `/impeccable critique`. The phase 3f audit on the merged V4
  must do both.
- Story's designer did not read their own focus screenshot. The judge read `story/desktop-focus.png`, and the focus
  ring is visible on the parts row.
- Stage's `shoot.mjs` lives at `v4/frontend/shoot.mjs` on its branch, not in the evidence folder.
