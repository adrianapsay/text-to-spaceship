# Phase 4 evidence: run records

Run records made by `t2s4 buildlog` (`generate_build_log`, `v4/server/t2s_v4/buildlog.py` and
`v4/server/t2s_v4/buildlog_draw.py`). Redone on 2026-11-15 on branch `t2s/v4-record` after Adrian reviewed the
overnight V4: the page is now a working record in the manner of CDFAM's ClaudeBot case study, with the gripper build
log's one time axis, drawn in the paper system of `DESIGN.md` (branch `t2s/v4-story`). The brief and design
direction are `docs/agent/04-story-brief.md` and `docs/agent/04-story-design.md`.

Open each `index.html` in a browser. It is one self-contained file: inline CSS and SVG, the display face (Archivo,
OFL) embedded as a `data:` URI, a few lines of inline JS, and no network requests.

| Folder | Run | Brief | What it shows |
|---|---|---|---|
| `smooth/` | `run-20261115-073146-991e` (its files are in `smooth/run/`) | `custom-part-3u-printed-l-brackets` | The default six variants. The three V4 variants are certified (9 of 9 checks) with the two printed L-brackets packed as user STL parts; the three V1 variants pass 6 of 9 (the centre of mass is outside the CDS box). The issue log has 3 rows: the simplified boxes (a known limit), and the V1 failures, which stay open for V1 because V4 packs the same parts and passes. |
| `fixed/` | `run-20261115-063309-ce61` (the committed Phase 3 A-cell run in `docs/agent/evidence/phase3/tool-design/A-simple-3u-amateur-relay/runs/`) | `simple-3u-amateur-relay` | All six packer variants fail; p1, proposed through `propose_layout`, is certified (8 of 8). The issue log row for the V4 failure says it is fixed by p1, which answers the certifier's feedback on v4-s2, and how each part moved (12 mm along +x, against the certifier's hint of 5.12 mm). The run files do not record who called `propose_layout` or which model, and the page says so. |
| `fixture/` | `run-20261115-210410-fixture` | the contract fixture (`v4/fixtures/run-sample`, hand-placed poses) | The generator also reads the fixture layout (`variants.json`, no `geometry.json`: the design space falls back to the outer envelope and says so). |

## What is on each page

- **Header.** Boxed tabs (The process, Issue log, Latest layout, Parts), the recorded date and run id, the brief's
  title, "Concept-level design, not flight hardware.", the brief in its author's words, its limits as boxed values,
  then **Status.** and **So far.** (layouts, certified, evaluations, wall time from the brief to the last verdict,
  setup, packing and certifying time, and model and tokens when an agent drove the run), and a totals strip.
- **The process.** A timeline: numbered stages on one time axis with a lane per actor (system, proposer, packer,
  certifier, and agent when one acted) and a shape per kind of event (● brief, ■ pack or output, ◆ certified or
  verdict, ▲ fix or failure); long stretches with no events are squeezed and marked as quiet. Then a card per stage
  with its drawing. Then "How the layout is decided": the design space drawn May use (grey, dotted), Must keep (blue,
  the CDS centre-of-mass box) and Must avoid (vermillion hatch, the corner rails and the harness channel), with
  boxed dimensions. Then a dark band with every variant as a drawing, ranked, with its status shape and word. Then
  step drawings from `variants/<id>/steps.json` (contract `t2s-steps/1`), or a plain sentence saying the run has none.
- **Issue log.** When, what happened, whose (V1 or V4 packer, proposer, Builder catalog, brief, agent), what it cost
  and where it stands (Fixed, Open, Inconclusive or Known limit, with shape and word), the certifier's hints and the
  failure payloads as recorded.
- **Latest layout.** The best layout drawn with tags for the smallest gap, the centre of mass, the mass and the
  check count, a part picker (Assembly, then one button per part), the checks table and its files.
- **Parts.** What each part does, why it is here, mass and its source, size and shape label, the maker's datasheet
  link, and file links (the run folder's STL for each packed unit); then the BOM.
- **Not checked yet**, every event (the event links open this table), and the source files with sha256.

Every drawing is labelled a simplified drawing: parts are their recorded world boxes, projected isometrically with
the satellite lying on its side. None of the committed runs carries a `steps.json` yet (recording is being added on
another branch); the step drawings are tested with hand-made files in `v4/tests/test_buildlog.py`.

## How they were made

    bash docs/agent/evidence/phase4/scripts/make-records.sh 8783

`make-records.sh` runs `v4/t2s4 buildlog <run folder> --out v4/out/evidence/phase4/<name> --json` for each run,
copies `index.html` here and writes the command's JSON answer as `buildlog.json` (local paths replaced by
`<worktree>`). A record may only be written under `<V4 data>/buildlogs/` or `v4/out/`; `v4/out/evidence/phase4/<name>`
sits at the same folder depth as this folder, so the pages' relative file links still resolve after the copy. The
script then serves the repo on 127.0.0.1 (port 8783), runs `v4/frontend/e2e/shoot-record.mjs` on each page and the
detector at 1440 x 900 and 390 x 844, and stops the server.

## Checks (`<name>/checks.json`, `<name>/screenshots/`)

Screenshots at 1440 x 900 and 390 x 844: the first screen, the full page, one shot per section (timeline, how the
layout is decided, variants, step drawings, issue log, latest layout, parts), the part picker after a click and
keyboard focus. On all three pages, at both widths:

- 0 px of sideways scroll (the time axis scrolls inside its own row on a phone);
- no request leaves the page's origin, and the embedded font loads;
- an event link opens the event table, and the part picker isolates one part;
- the third Tab lands on the "Issue log" tab with a 2 px focus ring in `#3d55c4`;
- one console message at 1440 x 900 only: a 404 that none of the page's own requests explains (they are all
  same-origin and succeed). It is most likely Chromium's automatic `/favicon.ico` request to the test server; the
  page cannot declare an icon without a `<link>` element, which the static-page rule keeps out.

## Detector (`detector/record-<name>-<size>.txt`)

`DO_NOT_TRACK=1 npx impeccable@4.9.1 detect <served page> --viewport <size>`. Every page now gives one finding,
`cream-palette`, plus advisory notes.

Fixed after the first runs:
- `undersized-ui-text`: the shape labels ("IDEALIZED, simplified shape", "User STL mesh") were 10 px; now 11 px.
- `line-length`: notes, captions, the lede and the issue log cells now stop at a measure of 54ch to 62ch.
- `kicker-above-heading`: the "Not checked yet" label sat over its heading; the heading now carries the words.
- `oversized-h1`: long brief titles (over 44 characters) get a smaller heading.
- `repeating-stripes-gradient` (advisory): the Must avoid legend swatch was a CSS gradient; it is now the same SVG
  hatch as the drawing.
- `straggler` (advisory): captions now use `text-wrap: pretty`.

Judged false, with the reason:
- `cream-palette`: the warm paper ground (`#f7efe0`, sampled from the Arduino learn site) is Adrian's direction for
  these screens, recorded in `DESIGN.md` on `t2s/v4-story`. It is a deliberate palette, not a default.
- `shape-assembled-illustration` (advisory, 13 to 16 per page): every SVG is a data drawing, the recorded boxes of
  the parts at their recorded positions, drawn to scale and labelled as simplified. They are not decoration.

## Family resemblance pairs: removed

The `pair-*.png` images that stood here showed an older record (it still named `benchmarks.runner.score()` and drew
a layout lying on its side), so they were removed on 2026-11-15 after the story review rather than shown as current.
The pages in `smooth/`, `fixed/` and `fixture/` are also that older record; `v4/t2s4 buildlog <run>` writes the
current one. The current side-by-side pairs with the reference sites are in `docs/agent/evidence/phase3/story/`.

Concept-level designs, not flight hardware. The runs' "Not checked yet" lists are on each page.
