# V4 audit (Phase 3f)

The target was the V4 API on 127.0.0.1:8769 serving the built frontend (`v4/frontend/dist`) of `t2s/v4-prove`, on
2026-11-15. That tree is t2s/v4 merged with v4-fix2, v4-agentbench and v4-ui2. The runs were real runs of the demo
brief, made from the Brief screen on that server (`run-20261115-090452-89e5`, plus proposed layouts p1 and p2 made with
propose_layout). The fixture run is at `/?sample`. Dark theme only: V4 declares `color-scheme: dark` and the spec puts a
light theme out of scope.

| File | What it holds |
|---|---|
| `detect.txt` | `DO_NOT_TRACK=1 npx impeccable@4.9.1 detect --viewport <WxH> <url>` on 6 pages at 1440x900 and 390x844 |
| `detect-files.txt` | The file scan of `v4/frontend/src` (regex rules only) |
| `focus-contrast.json` | `v4/frontend/e2e/audit-v4.mjs` on the same 6 pages at both widths: a keyboard focus walk (up to 40 Tab stops), the measured contrast of every visible text element, sideways scroll, console messages and failed requests |
| `shoot-report.json` | `v4/frontend/e2e/shoot-ui2.mjs`: sideways scroll and console errors for each of the 32 screenshots in `../before-after/` |

Pages checked:

- `/`, the Brief screen
- `/?sample`, the fixture run
- `/?run=<live>`, a certified layout
- `&variant=v1-s1`, a packer layout that fails
- `&variant=p1`, a proposed layout with a pair too close
- `&chart`, the variants explorer

## Results

| Check | Result |
|---|---|
| Detector, Brief screen and explorer | No findings at either width |
| Detector, Run screen (4 pages x 2 widths) | `radial-spotlight-glow` on the stage, 8 times. Judged false, see below |
| File scan | No findings. It skips the page rules, so the page runs above are the real check |
| Sideways scroll | 0 px on all 12 audited page loads and all 32 screenshots, desktop and phone |
| Console | No errors. Two warnings, judged false, see below. No failed requests apart from the Brief screen's intended 400 answers from `/briefs/validate` while a brief has errors |
| Keyboard focus | Brief screen has 35 Tab stops (the catalog picker shows 10 parts until searched or "Show all"). On the Run screen, every one of the first 40 stops has a visible focus mark and an accessible name. The order is: nav, the one primary action, Chart, variants, view and layer buttons, the 3D stage (arrow keys turn it), legend, Checks and Parts tabs, each check, then the BOM |
| Measured contrast, dark theme | No failures among 85 to 225 text elements per page. Lowest is 6.28:1, the 12 px grey fill line on the selected rail row (`#a1a1a6` on `rgb(27,31,56)`). Grey body and labels measure 7.5 to 7.9:1, white text 14.7 to 18.6:1, and the green Pass chip 9.5:1. All need 4.5:1 |

The contrast method takes each text element's computed colour against the first opaque background up its ancestors,
alpha-composited. The script does not sample background images or the WebGL canvas. Text over the 3D stage is
measured against the stage panel's own colour, which is close to the dark backdrop but not the softbox's brightest
spot.

## Fixed (small copy and CSS only)

- **Check detail source line.** It read "Source, ... Rule name layout_validated.", a label-then-value line, and the
  rule id looked like two words. It now reads "It comes from .... The rule's id is `layout_validated`.", with the id in
  monospace (`.rule-id`, `RunScreen.tsx`, `theme.css`).
- **Screenshot script (evidence, not UI).** Run with every section at once (its default), `e2e/shoot-ui2.mjs` never
  made the too-close and overlap layouts, because the Brief section had already set the run id. The two "failure"
  shots silently showed the certified layout. The script now makes the proposals whenever they are missing, stops if
  propose_layout returns no id, and also takes a BOM shot. The committed `ui2/` shots are not affected: they were
  taken one section at a time.

## Judged false, and why

- **`radial-spotlight-glow` on the stage.** This is DESIGN.md's softbox behind the model, kept on purpose. The V3
  audit and the ui and ui2 passes judged it the same way. V4 has this one light and nothing else glowing.
- **Console warning "THREE.Clock: This module has been deprecated".** It comes from @react-three/fiber 9.8.1 on three
  0.186, not from V4 code. It is harmless, and silencing it means a library upgrade, which is not a small fix.
- **Console warning "GPU stall due to ReadPixels".** It comes from headless Chromium's software WebGL (SwiftShader)
  while Playwright captures the canvas. A real browser doesn't hit that path.
- **Two chart marks with "no focus ring" in the first script run.** The marks draw their focus ring on an SVG circle
  (`.pt:focus-visible .hit`), not as a CSS outline, and the script only read outlines. A screenshot of each focused
  mark showed the ring. The script now reads the circle too, and the final run reports no unringed stops.

## Seen, not fixed (not small, or out of scope)

- A live run's title reads "Brief <id>" because GET /runs/{id} carries no brief title (open since ui2).
- The Brief screen's error list reads "Title. Required." and "Mass limit. Must be greater than 0.": the field name,
  then the server's message. Natural sentences would need each server message rewritten.
- At 900 px tall, the last visible check in the right panel is cut off at the "Not checked yet" block. The panel
  scrolls, but nothing on screen says it does.
- The keyboard path has no skip link. Reaching the BOM from the top takes about 40 Tab stops.

## Against the V3 audit (`../v3-audit/README.md`)

The V3 audit was a screenshot read plus the detector, with contrast and keyboard left unverified. This pass measured
both.

| V3 audit said V4 must avoid | V4 now |
|---|---|
| Two stacked nav rows plus a toggle | One row with two steps, Brief and Run, and one primary action ("Design it", "Get the BOM" or "See what failed") |
| 20+ rows per panel, each with a chevron | 8 or 9 checks, each with an answer sentence and detail on click. The catalog shows 10 parts until searched |
| Floating 3D labels sitting on parts | The legend sits beside the model. The only label on the stage is the failing pair's measured gap ("Gap 1 mm, needs 2.2 mm"), and it is hidden in the exploded view |
| No single certified mark | One verdict per layout, always with an icon. The bar says "Certified" or "Not certified, 7 of 9 checks pass", and the stage chip and rail row repeat it ("Certified" or "7 of 9") |
| Ambiguous numbers like "271 %" | Each readout has a unit and a sentence, for example "1.202 kg of 3 kg, with frame and external hardware" |
| More than one glow; red for normal overlap | One softbox. Red only for a real overlap, amber for too close |
| Orphans, tiny grey text, a 404 on load | `text-wrap: pretty` and `balance`. Grey text measures 7.5:1 or better. No failed requests on load |
| Claiming a light theme it lacks | V4 declares dark only |

| V3 audit said V4 must keep | V4 now |
|---|---|
| Model at the centre, readouts with units, source labels | Kept: IDEALIZED chip, mass source per BOM row, "Filled by V3's Builder" chip |
| Status chips with icon plus word | Kept |
| The 6-step strip and the Beginner/Expert toggle | **Not kept.** V4 has two steps and no toggle. Advanced detail sits behind a click instead |
| Concept-level wording | Kept: "Conceptual design only, not flight-qualified" in the bar at every width |
| Live recompute, no Run button | The brief is validated 350 ms after each edit. Packing starts on "Design it", because a run takes seconds to minutes and writes a run record |
| No sideways scroll on phone | Kept: 0 px everywhere measured |

This is the detector, a measured focus and contrast pass, and a screenshot read. It is not a full `/impeccable audit`
skill run, and it did not use a screen reader.
