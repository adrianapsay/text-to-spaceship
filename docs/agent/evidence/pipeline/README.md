# Pipeline on the live view: evidence (2026-11-17, night)

Screenshots of this branch's own app (nothing from other sites), taken with `v4/frontend/e2e/shoot-pipeline.mjs`
against a second V4 server (port 8771) on a scratch copy of the recorded runs, so Adrian's app on 8769 and its feed
were never touched. "real" is the 6U California wildfire run from the demo; "mock" is the `?mock` replay mid-run.

## Checks on the rendered page

- 12 shots per pass (desktop 1440 x 900 and phone 390 x 844, light and dark OS themes, the run done and the
  Subsystems, Verification and Layout stages opened by a click), on the real run and on the mock mid-run:
  no console errors, no sideways scroll (scrollWidth - clientWidth = 0) in any of them.
- Keyboard: Enter on a tile opens the stage and moves focus to its heading; Esc closes it and puts focus back on the
  tile (`{"opened": "pl-detail-h", "closed": true, "focusBackOn": "verification"}`).
- Paper in both OS themes, as DESIGN.md's paper system says (there is no separate dark theme on these screens).

## Impeccable detector (`impeccable detect`, DO_NOT_TRACK=1)

- **Files** (`src/Pipeline.tsx`, `src/pipeline.css`, `src/LiveScreen.tsx`, `src/liveScene.ts`): no findings.
- **The running page.** The detector was run on `?mock=40&mock_hold`, with no stage open and then with each of
  `&stage=verification|subsystems|layout|requirements|build`. The live feed itself long-polls, so the page never
  goes network-idle and the detector cannot load it.
  - **Fixed:** `undersized-ui-text`. Four mono labels were 10.5px, below the 11px floor and the paper system's own
    11px label. Now 11px; the finding is gone.
  - **Judged false:** `cream-palette` (page background `#f7efe0`). It is the paper ground DESIGN.md's paper system
    sets on purpose, from the reference sites Adrian named as the standard. The same finding was judged false on
    2026-11-16 (`docs/agent/evidence/packers/detect.txt` on `t2s/v4-guidance`).

## Later the same night: links from a finished run, and the app on 8769

- `?run=<id>&stage=<key>` (or `&live`) opens the live view pinned to a finished run. The packing story links there
  under its "Run certified" verdict ("Where the design stands"). Checked on the app on 8769: no console errors, the
  same 12 shots with no sideways scroll, the story header on desktop and at 390 px, and the feed unchanged by the
  browser.
- **Detector on the story page** (`?run=run-20261116-053756-13b9`): one counted finding, `cream-palette`, judged false
  as above.
  - Its advisories come from code this branch does not touch: `shape-assembled-illustration` on the layout
    thumbnails, and `low-contrast` on the scale bar's "50 mm" over the dot grid.
  - They are listed for the team, not fixed here.
