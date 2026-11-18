# The front page (`v4/site`)

One static page that shows what Text-to-Spaceship does at a glance: the "one link" to send people, and the page the
QR code opens. It is plain HTML, CSS and a little vanilla JavaScript. It loads nothing from the network: the fonts,
pictures and QR code are files in `assets/`.

Conceptual design only, not flight-qualified. Every number on the page comes from a real run or from the
2026-11-15 benchmark results in `benchmarks/results/`, and each section ends with one quiet line that names its
source and links to it. The two runs the page shows are copied, with a table of which field gives which number, in
`docs/agent/evidence/site/hero-run/` and `docs/agent/evidence/site/container-run/`.

## Before you share this

Three things on the page are placeholders on purpose, because where the page and the repository are hosted is the
team's decision. Replace all three before the link or the QR code goes to anyone:

1. **The QR code's link.** `PAGE_URL` in `tools/qr.mjs` is `https://example.invalid/t2s` (`.invalid` never
   resolves, so a scan lands nowhere). Run `node qr.mjs https://the-real-link` from `tools/`; it rewrites
   `assets/qr.svg` and the link printed under the code. See "Set the QR code's link" below.
2. **The repository link in the clone line.** The first quickstart line reads `git clone <repository URL>`. Search
   `index.html` for "Repository link goes here". The agent guide `docs/USE-FROM-YOUR-AGENT.md` has the same
   placeholder and the `git checkout t2s/v4` line, which goes once V4 is merged.
3. **The "Read the README" link** in the status section points at `../../README.md`, which works only when the page
   is served from the repository. Point it at the public repository (the second "Repository link goes here" comment).

Also check that the demo video exists: `window.T2S_SITE.demoVideo` points at
`docs/agent/evidence/phase3/story/demo.webm` (see "Swap the video").

## Open it

From disk, open `v4/site/index.html` in a browser. Everything works except the copy button, which falls back to a
selection copy because a page opened from disk is not a secure context.

Served, from the repository root, so the page's relative links (the demo video, the README, the docs) resolve:

```sh
python3 -m http.server 8791                      # then open http://127.0.0.1:8791/v4/site/
# or: node v4/site/tools/serve-cli.mjs 8791
```

The V4 API does not mount the page. The page links to files outside `v4/site/` (the video under `docs/`,
`README.md`, `docs/USE-FROM-YOUR-AGENT.md`, `docs/MCP.md`, the benchmark results), and those would break under an
API mount at `/site/`. Hosting the repository folder as it is, as above, keeps every link working.

## Swap the video

The video source is one constant at the top of `index.html`:

```js
window.T2S_SITE = {
  demoVideo: '../../docs/agent/evidence/phase3/story/demo.webm',
  demoPoster: 'assets/demo-poster.webp',
};
```

Point `demoVideo` at the new demo (a path relative to `v4/site/`, or a full link; `.webm` or `.mp4`). The poster is
the frame of `docs/agent/evidence/phase3/story/demo.webm` at 50 s (step 7, the checks). To make a new poster from a
frame of the demo, from `v4/site/tools`:

```sh
npm ci
PW_CHROMIUM=<chromium binary> node poster.mjs docs/agent/evidence/phase3/story/demo.webm <seconds>
```

## Set the QR code's link

The link the QR code opens is one constant, `PAGE_URL` in `tools/qr.mjs`. It is the placeholder
`https://example.invalid/t2s` until the page has a public address (`.invalid` never resolves, so a scan of the
placeholder cannot land anywhere). Once it has one:

```sh
cd v4/site/tools && npm ci
node qr.mjs https://the-real-link       # or edit PAGE_URL and run: node qr.mjs
```

This rewrites `assets/qr.svg` and the link printed under it in `index.html`. The repository link on the page (the
clone line and "Read the README") is also a placeholder, marked with a "Repository link goes here" comment in
`index.html`.

## Remake the pictures

The pictures are rendered from two real runs with three.js in headless Chromium, so they show the recorded layouts
and nothing invented. The hero, the four steps and the variant band come from `run-20261115-180419-57e7` (brief
`v4/fixtures/briefs/v4-demo-3u-small-modules.json`); the "Your own box" picture from `run-20261115-180434-4822`
(brief `benchmarks/briefs/custom-container-uav-avionics-bay.json`). The CubeSat frame is drawn as its four corner
rails plus simplified end rings, a custom container as a floor plate and its outline, and parts without imported
CAD as boxes of their catalog size; the captions say so.

```sh
. tools/env.sh
T2S_V4_DATA=$PWD/v4/data/site v4/t2s4 run v4/fixtures/briefs/v4-demo-3u-small-modules.json
T2S_V4_DATA=$PWD/v4/data/site v4/t2s4 run benchmarks/briefs/custom-container-uav-avionics-bay.json
python3 v4/site/tools/export_scene.py v4/data/site/runs/<hero run_id> v4/site/tools/scene/scene.json
python3 v4/site/tools/export_scene.py v4/data/site/runs/<container run_id> v4/site/tools/scene/uav.json
cd v4/site/tools && npm ci
PW_CHROMIUM=<chromium binary> node render.mjs
```

`export_scene.py` places each part's STL as the certifier does and stops if any part misses the run's recorded box
by more than 0.01 mm. `render.mjs` writes `assets/renders/<name>.webp`, a `<name>.svg` with the dotted leaders that
end on the exact projected points, and `figures.css` with the tag positions. The part ids the tags point at are
named at the top of `render.mjs`. The tag text and numbers are in `index.html`; if you render a different run,
update them from that run's files, then copy its evidence into the repository so the numbers can be checked:

```sh
python3 v4/site/tools/export_evidence.py v4/data/site/runs/<run_id> docs/agent/evidence/site/hero-run
```

It copies `run.json`, `brief.json` and each variant's `variant.json`, `certificate.json` and `steps.json`, and writes
`summary.json` with the figures the page quotes. Update the table in that folder's `README.md` too.

## Check it

```sh
cd v4/site/tools
PW_CHROMIUM=<chromium binary> node shoot.mjs <out dir> [folder of reference screenshots]
```

It serves the repository on 127.0.0.1:8791 (`T2S_SITE_PORT` moves it, for render.mjs and poster.mjs too), takes
full-page and first-screen shots at 1440 x 900 and 390 x 844, first-screen shots at the other common widths,
one shot per section, side-by-side pairs with the reference sites when given their screenshots, and writes
`checks.json` (console errors, sideways scroll, focus order, contrast). The last run is in
`docs/agent/evidence/site/`.

## Files

- `index.html`, `site.css`, `site.js`: the page.
- `assets/renders/`: generated pictures, leaders and tag positions. `assets/fonts/`: Archivo and IBM Plex Mono
  (SIL Open Font License, licence files beside them). `assets/qr.svg`, `assets/demo-poster.webp`.
- `tools/`: build-time only (pinned in `tools/package.json`): `export_scene.py`, `render.html` and `render.mjs`,
  `export_evidence.py`, `qr.mjs`, `fonts.mjs`, `poster.mjs`, `shoot.mjs`, `serve.mjs` and `serve-cli.mjs`.
  `tools/scene/scene.json` and `tools/scene/uav.json` are the two exported runs the pictures are drawn from
  (generated by `export_scene.py`, not committed).
