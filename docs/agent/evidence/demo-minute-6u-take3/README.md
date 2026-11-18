# The one-minute demo, take 3 (6U, the agent explains the packing), 2026-11-16

Same brief and method as take 1 ([../demo-minute/README.md](../demo-minute/README.md)), on the code at 29a93e2, where
`get_steps` answers agents with a short summary. The video is `T2S-demo-1min.mp4` (1920 x 1080, H.264, 62.4 s) with
its poster, kept out of git.

## The real run

One `claude -p` run (claude-opus-5-5, 20 turns, 1 min 18 s), only the t2s-v4 tools, its own data folder. The prompt,
exactly:

> Design a 6U CubeSat that images California wildfires. Pack every part, and show me how the parts were packed.

1. Searched the catalog for a camera; the brief was valid on the second `validate_brief`.
2. Run 1 (only the MultiScape100 named): no certified layout. The camera's 98.3 mm side does not fit the 6U's narrow
   axis, and the brief named no bus parts.
3. It looked up a part for each subsystem, named a full bus and the MultiScape50. Run 2 **certified**: 3 of 6 layouts
   pass every check (all three Search tries); the Search layout, try 1 of 3 ranks first (7 parts, 4.237 kg against
   12 kg, centre of mass 5.3 mm off centre, smallest gap 2.202 mm against 2.2 mm).
4. `get_steps` returned the summary, and the agent walked through the order in its own words: seven numbered steps,
   then the 49.1 mm centre-of-mass shift. Its order matches the step-through.

## In the video

Scenes (seconds, about): hook 0, prompt 4.1, calls 7.0, packing 12.2, retry 19.6, how it was packed 26.8 (all seven
parts and the centre-of-mass shift, 2.3 s each), result 48.2 (the certified layout turning, "Run finished. 3 of 6
layouts pass every check."), try it 56.2. Played at 3x with stretches over 5 s with no new call cut to 5 s, said on
screen ("The real run took 1 min 18 s").

The terminal keeps, from the agent's last message, its first paragraph, the heading "How the parts were packed", its
seven steps and its paragraph on the shift; each stretch left out is an ellipsis line. Left out of that section: its
one-paragraph statement of the packer's rule (it starts "The V4 packer"); the app's panel states the same rule.

## Internal names still on screen

- Quoted as the agent made them: `variant_id: "v4-s1"` in its `get_steps` and `get_outputs` calls, and its reason
  "Rank the six variants and see why V1 did not certify."
- The app's code panel: `"variant_id": "v4-s1"` (the call's argument) and, on the centre-of-mass step, the raw
  `"axis": "z"` of the shift record.
- Before the first run starts, the empty frame on the stage is the default 3U frame.

`run/session.jsonl` has home-folder paths replaced (`~/`, and the session folder name).
