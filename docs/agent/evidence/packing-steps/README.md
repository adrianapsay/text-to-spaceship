# How the parts are packed, one part at a time (2026-11-16)

Brief: docs/agent/live/PACKING-STEPS-BRIEF.md. Adrian: "i think a big part of this project is understanding how the
parts are packed as well."

On the live view, a finished layout offers one control, "See how it was packed". It turns the stage into Adrian's
sketch: "Part k of n" with arrows (and the arrow keys, Home, End), the used length against the room's length on one
bar (grey for what was used before, ink for what this part added), the parts already in where the packer put them, the
part going in lowered in from above and drawn dark in the ink, a colour no subsystem uses, one callout on it with the plain sentence, and the packing
order along the bottom. After the last part, a 3U layout with a centre-of-mass shift gets one more step that moves
everything together and says so once. Escape or "Back to the live view" returns, with focus on the control. The
panel gives the packer's rule once and the get_steps call with this step's recorded numbers. `&pack=<variant>&part=<n>`
links to one step. The story's placing step shows the same sentence on its model.

| File | What it is |
|---|---|
| `shots/uav-done-*` | Real server, the recorded run named in the brief (run-20261115-180434-4822, UAV avionics bay, custom container): the finished layout with the control |
| `shots/uav-part3-*`, `shots/uav-part6-*` | The same, stepping: part 3 and part 6 of 6 |
| `shots/cubesat-part2-*`, `shots/cubesat-shift-*` | Replayed sample (?mock, run-20261115-180419-57e7, 3U, brackets, 48.6 mm shift): part 2 of 5, and the shift step |
| `shots/story-part3-*` | The story's placing step on the recorded run, part 3, with the same sentence |
| `shots/probe-*` | Keyboard focus on the control and on the next-part button |
| `shots/shots.json` | Per shot, sideways scroll and console errors (all 0 and none), and the keyboard probe |
| `pair-*.png` (local only, not in git) | Beside the reference shots: arduino-00 (counter and bar), arduino-01 (pinned card, panel, strip), ple-01 (member under test, value against limit), ntop-03 (boxed value on the model). They contain third-party screenshots and the repository is public, so `.gitignore` keeps them out; rebuild them with the `pair-refs.mjs` line below after `node docs/agent/references/shoot.mjs --all` has made `docs/agent/references/shots/` |
| `detect.txt` | The Impeccable detector on the running page, and what was fixed or judged false |

Each state is shot at desktop 1440 x 900 and phone 390 x 844 in the light and dark OS themes. The paper screens are
paper in both themes by design (DESIGN.md, "Paper system"), so the dark shots check that nothing changes.

Walls are named as the default view shows them (story.ts WALL_WORDS, engine/why.py): the near left (-y), near right
(+x), far right (+y) and far left (-x) walls, the bottom and top end plates (a custom container's floor and ceiling).
The axis stays only in the detail (each touch's `side`, the bracket's own line). Whether a part is turned stays a fact
in the detail and is not in the sentence: V3 reports a turned, bracket-side pose for nearly every 3U part, so saying
it would tell the reader nothing.

The 2026-11-16 follow-up (plain wall names, the dark highlight, no "turned" in the sentence) re-shot `uav-part3` and
`cubesat-part2` at desktop and phone, light; the other shots are from the run before it and still show the teal
highlight and axis wall names.

Layouts are named by packer kind and try ("Search layout, try 1 of 3", "Builder layout, try 2 of 3"; Adrian,
2026-11-16), with the internal name (packer V4, seed 1) behind "What the name means" and in the code panel.
`uav-part3-desktop-light` and `cubesat-part2-desktop-light` were re-shot with the names; the replayed sample has one
layout per packer, so it reads "try 1 of 1".

Reproduce, from `v4/frontend` after `npm run build`, with the V4 API serving dist/ on a free port and a data folder
holding the recorded run (one fresh CLI call on it, e.g. `v4/t2s4 compare <run>`, so the live view pins it):

```
node e2e/shoot-packing-steps.mjs http://127.0.0.1:<port> ../../docs/agent/evidence/packing-steps/shots
node e2e/pair-refs.mjs ../../docs/agent/references/shots ../../docs/agent/evidence/packing-steps/shots ../../docs/agent/evidence/packing-steps <ref>:<shot>:<name>:<caption>
```

No packing run was made for this work: both runs are recorded ones. Concept-level layouts from published data, not
flight-qualified.
