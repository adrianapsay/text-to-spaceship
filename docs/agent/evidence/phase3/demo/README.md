# V4 demo video

`v4-demo.webm` (1280 x 800, 36.6 s, 6.5 MB) was re-recorded on 2026-11-15 by `v4/frontend/e2e/demo.mjs` on the
merged tree of `t2s/v4-prove` (t2s/v4 with v4-fix2, v4-agentbench and v4-ui2). It ran against the V4 API on
127.0.0.1:8769 serving the built frontend, with no Vite server. The script reported no console errors.

It drives one real run, `run-20261115-091025-bb48`, and shows each step:

1. The demo brief (`v4/fixtures/briefs/v4-demo-3u-small-modules.json`) is loaded on the Brief screen and validated.
2. Design it starts the run, and the Run screen follows it live until it is done.
3. A V1 variant that fails is opened with its first failure.
4. The certified V4 variant is opened with its first check.
5. The 3D view is exploded and turned with the keyboard.
6. The bill of materials is shown.

The run data lives in a scratch V4 data folder and is not committed. The first recording, from `t2s/v4-ui2` through a
Vite dev server, was `run-20261115-073656-493e`. This file replaces it.

The demo brief is a V4 slice brief, not a Phase 1 benchmark brief or a complete mission. The results are a
conceptual design only, not flight-qualified.

To re-record against the API serving `dist/`:

    cd v4/frontend && npm run build
    # V4 API on 8769 (it serves dist/ itself): cd backend && T2S_V4_DATA=<scratch> PYTHONPATH=../v4/server:..:src uv run --frozen python -m t2s_v4.api
    node e2e/demo.mjs http://127.0.0.1:8769 ../../docs/agent/evidence/phase3/demo

To re-record against a Vite dev server instead:

    T2S_V4_API=http://127.0.0.1:8771 npx vite --port 5183     # with a V4 API on 8771 (T2S_V4_PORT=8771)
    node e2e/demo.mjs http://127.0.0.1:5183 ../../docs/agent/evidence/phase3/demo
