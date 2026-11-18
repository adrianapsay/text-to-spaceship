# Proposal: a colour-blind safer subsystem palette for V4

Status: **proposed, not adopted.** Adrian decides. Until then V4 uses DESIGN.md's subsystem colours.

## Why this is a proposal

The ui2 builder (commit 6f387ae on t2s/v4-ui2) switched V4's subsystem colours from DESIGN.md's tokens to an
Okabe-Ito set without sign-off. CLAUDE.md says DESIGN.md wins over the builder's own taste, so review 3 reverted the
colours to DESIGN.md (t2s/v4-fix3). The second cues ui2 added stay, because they help with either palette:

- every subsystem colour sits beside the subsystem's name (legend, parts list, BOM, part panel);
- parts on the stage have dark edges, so neighbours of similar colour stay apart;
- a legend entry isolates its subsystem's parts, with the unit count.

## The two palettes

Same hue families, one colour per subsystem. Structure (slate `#94a3b8`) and unassigned (mist `#cbd5e1`) are the same
in both and are not in the test below.

| Subsystem | DESIGN.md (in use) | Proposed (Okabe-Ito) |
|---|---|---|
| Payload | payload-magenta `#e0458a` | `#cc79a7` |
| Attitude control | attitude-green `#22a06b` | `#009e73` |
| Comms and GNSS | comms-cyan `#0ea5c6` | `#56b4e9` |
| Computer | computer-violet `#8b5cf6` | `#7b68ee` |
| Power | power-gold `#f5b700` | `#f0e442` |
| Propulsion | propulsion-orange `#f97316` | `#e69f00` |

## What the colour test says

The dataviz skill's `validate_palette.js`, the six packed-subsystem colours, all pairs, dark mode, on the stage black
`#050506`. Re-run for this note on 2026-11-15:

```
node validate_palette.js "<six hexes>" --mode dark --surface "#050506" --pairs all
```

| Check | DESIGN.md | Proposed |
|---|---|---|
| Colour-blind separation, worst pair (deuteranopia) | ΔE 3.2, attitude green against payload magenta: FAIL | ΔE 7.6, `#009e73` against `#cc79a7`: WARN (legal only with second cues) |
| Worst pair, tritanopia | ΔE 5.6 | ΔE 8.5 |
| Normal-vision separation, worst pair | ΔE 13.2, comms cyan against attitude green: FAIL (floor 15) | ΔE 17.0, `#e69f00` against `#f0e442`: PASS |
| Contrast against the stage black | all at least 3:1: PASS | all at least 3:1: PASS |
| Chroma floor | PASS | PASS |
| Lightness band | FAIL (gold, orange) | FAIL (four of six) |

So the proposed set moves the worst colour-blind pair from ΔE 3.2 to 7.6 and the worst normal-vision pair from 13.2 to
17.0. It still needs the second cues (7.6 is in the 6 to 8 band), and neither set passes the lightness-band check.

## If Adrian adopts it

1. Change the eight subsystem tokens in DESIGN.md (and their names if the hues move far enough to need it).
2. Change `SUBSYSTEMS` in `v4/frontend/src/model.ts` and the colour test in `model.test.ts`.
3. Retake the ui2 screenshots (`node v4/frontend/e2e/shoot-ui2.mjs <base-url> docs/agent/evidence/phase3/ui2`).

## Screenshots in this folder

Review 3 retook 26 of them with DESIGN.md's colours, with the committed script `v4/frontend/e2e/shoot-ui2.mjs`
against a fresh build of t2s/v4-fix3 (report: `shoot-fix3.json`, no console errors, no sideways scroll at either
width). Not retaken: `desktop-brief-empty.png`, `phone-brief-empty.png`, `desktop-brief-json.png` and
`phone-brief-json.png` show no subsystem colour. The four focus shots (`desktop-brief-focus-design-it.png`,
`desktop-brief-focus-toggle.png`, `desktop-explorer-focus-mark.png`, `desktop-stage-focus-legend.png`) were taken by
hand on t2s/v4-ui2, the script does not make them, and they still show the proposed palette.
