# Before and after: V3 screens against V4 screens

**Before (V3).** The `v3-*.png` files are copies of the dark-theme shots in `../v3-audit/`. They were taken from V3 on
127.0.0.1:8768 earlier on 2026-11-15, and V3 was not run again for this page. The V3 light-theme shots stay in
`../v3-audit/`. V3 renders the same dark UI in both themes, and V4 has only a dark theme.

**After (V4).** The `v4-*.png` files were taken on 2026-11-15 from the V4 API on 127.0.0.1:8769, serving the built
frontend of `t2s/v4-prove`, by `v4/frontend/e2e/shoot-ui2.mjs`. The run is a live run of the V4 demo brief,
`run-20261115-090452-89e5`. The too-close (p1) and overlap (p2) layouts were made through the API with propose_layout.
Desktop is 1440 x 900 and phone is 390 x 844 (2x). Every shot has 0 px sideways scroll and no console errors
(`../audit-v4/shoot-report.json`).

The two apps never show the same design. The V3 shots come from whatever V3 project was open (a 6U design with
imported STLs on Pack and verify). The V4 shots are the 3U demo brief. Compare layout, hierarchy and status, not the
numbers.

## Side by side

Each `pair-*.png` puts V3 on the left and V4 on the right, scaled to the same height.

| Pair | V3 screen | V4 screen | What changed |
|---|---|---|---|
| `pair-mission-vs-brief.png` | Design the mission | Brief | A V3 mission is written in words and filled out by the Builder. In V4 the brief is a form with live validation. The same brief is shown as JSON |
| `pair-parts-vs-picker.png` | Parts catalog (70 rows, all columns) | Brief's part picker and limits, with errors | V4 shows 10 parts until you search. Each error sits next to its field and in a list under the one action |
| `pair-design-vs-run.png` | Design (Builder picks and checks) | Run, just after the brief | V4 drops the second nav row. The verdict, a one-line reason and the next action sit in the bar |
| `pair-analysis-vs-checks.png` | Analysis (about 25 rows per column) | Run, a proposed layout with a pair too close | V4 shows each check as pass or fail with a sentence, the measured value against the limit, and a fix |
| `pair-tradeoffs-vs-explorer.png` | Trade-offs | Variants explorer (mass against fill) | A V4 mark's shape and word say certified or not. Hover or focus shows the variant's numbers |
| `pair-pack-vs-stage.png` | Pack and verify | Run, a certified layout | V4 has one verdict instead of BEST VALIDATED plus Searching. There are no floating labels on the parts, and the legend has a scale bar |
| `pair-summary-vs-bom.png` | Summary | Bill of materials | V4 gives each BOM row its mass source and datasheet link, plus a "Filled by V3's Builder" chip |
| `pair-phone-mission-vs-brief.png` | Mission, phone | Brief, phone | Both fit 390 px without sideways scroll |
| `pair-phone-design-vs-run.png` | Design, phone | Run, phone | On V4 the verdict, the honesty line and the one action come first, then the model |

## Every screen

| V3 (before) | V4 (after), desktop | V4 (after), phone |
|---|---|---|
| `v3-desktop-mission.png`, `v3-phone-mission.png` | `v4-desktop-brief-empty.png`, `v4-desktop-brief-demo.png`, `v4-desktop-brief-demo-full.png` | `v4-phone-brief-empty.png`, `v4-phone-brief-demo.png`, `v4-phone-brief-demo-full.png` |
| `v3-desktop-parts.png` | `v4-desktop-brief-errors.png`, `v4-desktop-brief-json.png` | `v4-phone-brief-errors.png`, `v4-phone-brief-json.png` |
| `v3-desktop-design.png`, `v3-phone-design.png` | `v4-desktop-run-following.png` (the run in progress), `v4-desktop-run-from-brief.png` | (desktop only) |
| `v3-desktop-analysis.png` | `v4-desktop-stage-too-close.png`, `v4-desktop-stage-overlap.png` | `v4-phone-stage-too-close.png`, `v4-phone-stage-overlap.png` |
| `v3-desktop-tradeoffs.png` | `v4-desktop-explorer-chart.png`, `v4-desktop-explorer-tooltip.png`, `v4-desktop-explorer-opened.png` | `v4-phone-explorer-chart.png`, `v4-phone-explorer-tooltip.png`, `v4-phone-explorer-opened.png` |
| `v3-desktop-pack.png` | `v4-desktop-stage-certified.png`, `v4-desktop-stage-click-part.png`, `v4-desktop-stage-exploded.png`, `v4-desktop-stage-isolate-com-box.png` | `v4-phone-stage-certified.png`, `v4-phone-stage-click-part.png`, `v4-phone-stage-exploded.png`, `v4-phone-stage-isolate-com-box.png` |
| `v3-desktop-summary.png` | `v4-desktop-stage-bom.png` | `v4-phone-stage-bom.png` |

## Gaps

- The V3 audit captured only Mission and Design on phone, so the other V3 phone screens have no "before" shot.
- V4 has no separate Analysis, Trade-offs or Summary screen. These jobs live on the Run screen (checks drawer,
  explorer, BOM), so those rows pair a V3 screen with a V4 state.
- V4's run-following state is shot on desktop only, because it lasts only a few seconds.

All designs shown are conceptual and not flight-qualified.
