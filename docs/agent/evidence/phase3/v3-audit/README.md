# V3 audit (Phase 3, principle 9)

Target: V3 at http://127.0.0.1:8768, read only, 2026-11-15. Detector: `DO_NOT_TRACK=1 npx impeccable detect` (v4.9.1
fetched by npx, exit 2 = findings), raw output in `detect.txt`. Screenshots by `shoot.mjs` (Playwright, navigation
clicks only). Desktop 1440x900 for Mission, Design, Analysis, Trade-offs, Parts catalog, Summary, Pack and verify,
each in light and dark (`desktop-<scheme>-<screen>.png`). Phone 390x844 only reached Mission and Design
(`phone-<scheme>-<screen>.png`): my script's "Design" and "Pack" clicks hit the top bar, so the sub-nav screens were
not captured on phone. Gap, not a finding. No Builder run, Send to packing or New design was clicked.
Pack and verify showed the optimiser already "Searching" before I opened it.

Limit: this is a screenshot read plus the detector, not the full `/impeccable audit` skill pass (no DOM contrast
measurement, no keyboard walk). Items marked (unverified) need that pass.

## Detector results
| Finding | Verdict | Reason |
|---|---|---|
| radial-spotlight-glow on `viewport-wrap` (periwinkle a0.20, 555x440) | Real, but a deliberate choice | It is the "softbox" in DESIGN.md. Low harm: keeps the model readable on black. V4 may keep one soft light but must not grow it or add more. |
| straggler "go." alone on a line (advisory) | Real, trivial | Fix with `text-wrap: pretty`. |
| Contrast, nested cards, side-tab, Inter | None fired | The app scan found no contrast failure. Contrast still unmeasured by hand (unverified). |

## Findings
**Hierarchy.** Strong. The 5-step "How your satellite gets designed" strip and the 4 headline readouts (mass, energy,
data, checks) answer "where am I". Weak spots: two nav rows plus a design selector and a Beginner/Expert toggle compete
at the top; "See the design" (the one next action) sits mid-page below a recap.
**Density.** Analysis shows about 25 rows per column in three columns, every row with a chevron. Pack and verify
shows about 12 live regions at once (parts list, goals, 3 sliders, legend, 5 metrics, status bar). Too much for a
beginner; fine for the team if layered.
**Color.** Mostly disciplined: green or amber chips always carry a word and icon. Weak spots: the red outline pill
over the 3D view and red part boxes read as an error but the text calls it normal; part-job palette in the legend
(7 hues) plus purple AM stripes plus periwinkle accent adds up.
**Type.** Large display heading and tabular figures work. Small grey body (about 12 to 13 px) on black for
descriptions and chip labels is the likely weak point (unverified). Mixed "Label  value  chip" rows need alignment.
**Status and certification clarity.** Good vocabulary: "meets, unverified", "5 insufficient information", ASSUMED,
VALIDATED, "ENGINEERING-CONSTRAINED, an ASSUMED frame", "not flight-ready" banner. Problems: "Data returned daily
271 %" reads as a bug to a newcomer (explain it); "meets" and "meets, unverified" look alike at a glance; the
concept-level banner is easy to miss on Mission; "BEST VALIDATED" and "Searching..." coexist with "not proven optimal"
across five places, so certified vs not certified is never one glance.
**3D view.** The model is central and the best part. Issues: the quick arrangement on Mission shows red
overlaps without saying which part; Pack view has floating labels ("CDS COM box", "target COM", "used 221.7 /
366.0 mm") overlapping parts; axis gizmo and legend are far from what they describe; no scale bar or units on the view.
**Responsiveness.** No horizontal page scroll at 390 px on either screen (hscroll 0). Sub-nav clips at "Par..."
on phone (scrolls, but no hint). The Mission stepper turns vertical and works. Phone Pack and verify not captured.
**Accessibility.** One console 404 on desktop load (missing resource). Chips keep icon plus word (good).
No light theme exists: `prefers-color-scheme: light` renders the same dark UI, so the light/dark check
passes only trivially; the `color-scheme: light dark` meta is therefore misleading. Keyboard focus and screen reader
names not walked (unverified). "Change: ..." buttons repeat 20 times with distinct labels (good).

## V4 must avoid
- Two stacked nav rows plus a toggle; keep one primary path and one obvious next action.
- 20+ rows per panel with a chevron on each; show answer, one sentence, math on request.
- Floating 3D labels that sit on parts; put callouts in a side list with leader lines or on hover.
- Showing a layout without a single, consistent certified / not certified mark.
- Ambiguous numbers with no sentence (271 %); "meets" vs "meets, unverified" as near-identical chips.
- More glows or gradients than the single softbox; red used for "normal" arrangement overlap.
- Orphan words, tiny grey body text, colon-style copy, and a 404 on first load.
- Claiming a light theme the app does not have.

## V4 must keep
- Model at the centre, 4-5 headline readouts with units, and the ASSUMED / source labels.
- Status chips that always carry icon plus word; check counts like "43 of 53 pass" with "See them".
- The "How your satellite gets designed" 6-step strip and Beginner/Expert toggle.
- Concept-level, not flight-ready wording; "not published" instead of filled values.
- Live recompute (no Run button), tooltips with `?` that explain without replacing the term.
- No horizontal scroll on phone; dark HUD stage as the base look.
