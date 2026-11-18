# The cleanliness and transparency pass (2026-11-15)

The packing story and the run record, after the pass that sets them beside the reference sites (Arduino, nTop,
CDFAM, the gripper build log). Adrian's words are in `docs/agent/04-story-brief.md`, in the sections "What makes them
easy on the eye" and "Transparency". All shots show the 24.6 % fill demo run, `v4-demo-3u-small-modules`
(run-20261115-180419-57e7: 3 of 6 certified, V4 seed 1 ranked first, tied on fill with 2 others). The run is a
recorded run replayed. It is a conceptual design, not flight-qualified.

| Path | What it shows |
|---|---|
| `pair-*.png` | Seven pairs, each with the reference screenshot on the left and ours on the right. Steps 1, 4 (mid-placing), 5 (mid-search), 6, 7 (V1 seed 1, a layout that fails), the run record's first screen and its issue log. The reference screenshots are third-party pages captured on 2026-11-15; the nTop and CDFAM pages had a cookie or sign-up popup open at the time |
| `shots/` | All eight steps at 1440 x 900 and 390 x 844, step 7 for the failing V1 layout, and steps 4 and 5 at frame 3. `shots.json` gives no sideways scroll and no console errors for all 22. It leaves out only two kinds of warnings, the three.js `THREE.Clock` deprecation and headless Chromium's "GPU stall due to ReadPixels" driver notes from the screenshot read-back |
| `record/` | The run record (`generate_build_log`) at both widths, the first screen, each tab and section, the part picker and keyboard focus. `record.json` shows no sideways scroll, no console messages and no off-site requests |
| `check/` | `e2e/check-clean.mjs`. It covers the first 20 Tab stops at each width (each with a visible focus ring), a callout's longer sentence on focus and on hover, the who-decided sentence on focus, the CLI drawer closed at the start, and no console errors |
| `detector/` | `impeccable@4.9.1 detect` on the running app, story steps 1, 4, 5, 6 and 7 and the record, at 1440 x 900 and 390 x 844 |

## What changed

- **Callouts are bare annotation.** Each has a square bullet (the category swatch or pattern) or a status shape, a
  small-caps title, the boxed value with its unit and at most one short line. It has no card, border or icon tile. The
  longer sentence opens on hover or keyboard focus, and the phone's numbered list shows it in full. A leader runs
  from the title's first line to a ring on the part.
- **Hairlines and space instead of boxes.** The step strip, the variant tiles, the panel fact rows and the header
  status lost their borders. The current step is marked by one teal rule above its tile; the picked variant by a
  rule under its drawing and an underlined name.
- **One focal model.** The camera fits the frame, or the frame and the parts waiting beside it, to the stage between
  the callout columns. The search chart moved into the side panel, and the faint circuit traces are gone (the dot
  grid stays, far fainter than every model line).
- **Thumbnails that differ.** Each strip tile draws what sets its step apart: dimension lines, the design space, the
  parts alone, half placed, the search as a staircase, three variants, the centre of mass in its box, and the finished
  layout with its verdict.
- **Who decided.** Each step label has one or two quiet marks, each a glyph and a word: Rule, Model, You, Catalog or
  Simplified. The sentence that names the rule or source is one hover or focus away. A proposed layout is marked Model,
  never Rule.
- **Failures in plain words, worded from their proof.** "Fails for any layout" appears only when the check carries a
  proof that no layout of these parts can pass, "Fails in this layout" when it does not, and "Fails" when the check
  has no proof data. "Not proven" is gone from the story.
- **Step 5 moves one thing at a time.** It draws no ghost of the final layout and no arrow. The part that moved most
  gets a heavier outline for a moment, then fades back.
- **The run record puts status first.** The heading drops the brief file's note in brackets. Then come the verdict
  mark with its sentence, the totals strip and the tabs, all in the first screen. The run-in "Status." and "So far."
  labels are gone, and the so-far sentence opens The process.

## Detector findings

Fixed:
- `low-contrast`: the current step's "STEP n" label was teal text at 4.0:1. It is ink now, and the teal rule marks the
  step.
- `undersized-ui-text`: the "Ranked first, tied on fill" tag, the who marks and the boxes note were 10.5 px. They are
  11 px now.

Judged false:
- `cream-palette` on every page: the paper ground `#f7efe0` is DESIGN.md's paper token, chosen from the reference
  sites (Arduino and nTop both use warm paper).
- `shape-assembled-illustration` (advisory): these are the isometric drawings of recorded part boxes (the strip
  thumbnails, the variant drawings, and the record's step drawings). They are data graphics drawn from the run's
  numbers, not clip art.
