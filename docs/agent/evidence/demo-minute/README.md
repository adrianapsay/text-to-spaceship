# The one-minute demo, 2026-11-16

Brief: [../../live/DEMO-MINUTE-BRIEF.md](../../live/DEMO-MINUTE-BRIEF.md). The video is `T2S-demo-1min.mp4` (1920 x 1080,
H.264, 59.7 s) with `T2S-demo-1min-poster.png`, kept out of git (it was handed over in the owner's Downloads folder).
Rebuild it from this folder with the steps in `v4/README.md`, "The one-minute demo".

## The real run

One run of Claude Code, headless (`claude -p`, model claude-opus-5-5, 35 turns, 6 min 35 s), with only the t2s-v4 MCP
tools allowed and its own data folder (`v4/e2e/demo_minute_run.sh`). The prompt, exactly:

> Design a 3U CubeSat that images California wildfires. Pack every part, and show me how the parts were packed.

What the agent did, in order (every call and reason is in `run/session.jsonl`):

1. Searched the catalog for a camera, then drafted a brief and fixed it over four `validate_brief` calls.
2. Run 1 (Simera MultiScape100 imager and an XACT-15 ADCS): no certified layout; both parts are too wide for the room
   inside the 3U frame model.
3. Run 2 (MultiScape50 and iADCS400): the same.
4. Run 3 (Dragonfly Gecko imager, three CubeWheels and a magnetorquer board, 11 packed parts): the packers placed at
   most 7 of 11. It asked for three more Search layouts at 5x the budget (10,000 evaluations); still 7 of 11.
5. It placed all 11 parts itself (`propose_layout`, layout p1). The certifier passed 5 of 7 checks: eight parts fail
   the mounting rule (no bracket path within 40 mm).
6. It read the packing order of the best engine layout (`get_steps`, Search layout, try 2 of 3), wrote the run record
   and answered: no certified 3U layout; real 3U buses stack PC/104 boards on the rails, which the engine does not
   model yet; first option, move to 6U.

The verdict for all three runs is "No certified layout". The video shows that verdict and the agent's own reasons.

## What is in this folder

- `run/session.jsonl`: the conversation (prompt, tool calls with their reasons, results, the agent's words), copied
  from the Claude Code session with the system prompt and account details left out, and the one absolute path in a
  result made relative to the repository.
- `run/timeline/`: every change to the run's data folder with its time (`v4/e2e/capture_timeline.py`): the activity
  feed, the run folders, the live packing lines, the parts, the run record. The video replays these into a fresh
  folder that the real V4 API serves.
- `run/meta.json`: prompt, start and end, exit code.
- `stills/at-NN.Ns.jpg`: eleven frames of the final mp4, looked at before handing it over.

## How the video was made

`v4/frontend/e2e/demo-live-minute.mjs` starts the V4 API on port 8831 with an empty data folder, opens one page
(Chromium, WebGL on Metal, checked: "ANGLE Metal Renderer: Apple M1 Pro"), and writes the recorded changes back at
their recorded times. The browser side is the real live view from `v4/frontend/dist`; the terminal beside it is drawn
from `run/session.jsonl`. Scenes and their start in the video (seconds, about): hook 0, prompt 4.4, calls 7.2, packing 11.1,
retry 15.8, longer search 21.2, the agent's own layout 27.0, how it was packed 32.6, result 45.8, try it 53.9.

- **Speed.** The run plays at 6x. Six stretches with no call and no change in the data folder (19 s to 89 s, mostly
  the agent thinking) are cut to 5 s each; the terminal says how long each really was ("1 min 29 s with no new calls,
  cut short here"), and the caption says "Sped up 6x, with long pauses cut short. The real run took 6 min 35 s."
- **Shortened, not reworded.** Tool arguments longer than 44 characters and the brief objects are cut with an
  ellipsis; results show a few of their own fields with an ellipsis. The agent's last message keeps its first
  paragraph, its packing order (first three steps), its reason ("Real 3U buses ..."), its first option ("Move to
  6U") and its closing question; every stretch left out is one ellipsis line. Markdown bold is drawn as bold.
- **Hidden.** The live view's "Drag to turn" hint (it says nothing in a video and covered the legend at this width).
- **Fixed in the app because the run showed it.** The live view stopped following a run once it first finished, so
  after the agent asked for more layouts and proposed its own it kept showing "0 of 6 layouts" and the old model.
  It now follows the run again after `generate_variants` or `propose_layout` (`runChanges` in `LiveScreen.tsx`, with a
  test); the header then reads "0 of 10 layouts" and the model shows the agent's layout.

## Open points

- The proposed layout shows as "p1" on the strip and in the callout, an internal id; the more-layouts round
  (`v4-s2-r2`) is named "Search layout, try 2 of 3" like `v4-s2`. Both are naming in the app, left as they are.
- The run did not certify. A follow-up the agent itself offered (move to 6U) would likely give a certified ending;
  that would be a second run, not done here.
