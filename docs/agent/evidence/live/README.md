# Live view evidence (2026-11-15)

The browser no longer has a text box. People design from their own agent (the t2s-v4 MCP server) or the `t2s4` CLI,
and the live view (`v4/frontend/src/LiveScreen.tsx`) is the window onto that conversation: the model builds while the
packer works, the agent's calls and reasons show as they happen, and the raw call sits one panel away as code.

These screenshots use the replayed sample (`?mock`, `v4/frontend/src/liveMock.ts`), so they need no V4 server: the
run, its two variants and every live packing line come from a recorded fixture (`v4/frontend/src/test-data/steps-full`,
run `run-20261115-180419-57e7`, a 3U imager from five small catalog modules, 24.6 % fill, certified), the packing
lines being its recorded search improvements replayed on a clock. The agent's calls and reasons in the sample are written for it, and the page says
so in its honesty line ("a replayed sample, not a live run").

| File | What it is |
|---|---|
| `shots/live-waiting-*` | No activity yet: the empty 3U frame, "Waiting for your agent.", how to connect (MCP and CLI) |
| `shots/live-mid-*` | Mid-pack (`?mock=22&mock_hold`): layout 2 of 2 packing, the packer's best layout so far, the moved part outlined |
| `shots/live-done-*` | Done (`?mock=40&mock_hold`): the run finished, the best layout, the offer to replay the run step by step |
| `shots.json` | Per shot, sideways scroll in px and console errors (all 0 and none) |
| `pair-*.png` | Each screenshot beside the reference page it echoes (Arduino learn site, nTop, the gripper build log, CDFAM) |
| `detect.txt` | `npx impeccable@4.9.1 detect` on the running page, three states |

Each state is shot at desktop 1440 x 900 and phone 390 x 844, in the light and dark OS themes. The paper screens are
paper in both themes by design (DESIGN.md, "Paper system"), so the dark shots check that a dark OS preference
changes nothing; they are expected to match the light ones.

Reproduce, from `v4/frontend` with a dev server on a free port:

```
T2S_V4_VITE_PORT=8791 npx vite &
node e2e/shoot-live-view.mjs http://127.0.0.1:8791 ../../docs/agent/evidence/live/shots
node e2e/probe-live-view.mjs http://127.0.0.1:8791     # the clock running: status line and moved part advance, focus, console
```

Concept-level layouts from published data, not flight-qualified.
