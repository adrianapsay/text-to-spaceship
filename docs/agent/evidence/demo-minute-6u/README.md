# The one-minute demo, take 2 (6U), 2026-11-16

Same brief and method as take 1 ([../demo-minute/README.md](../demo-minute/README.md)), on the code at f0832cb. The
video is `T2S-demo-1min.mp4` (1920 x 1080, H.264, 57.0 s) with its poster, kept out of git.

## The real run

One `claude -p` run (claude-opus-5-5, 17 turns, 1 min 42 s), only the t2s-v4 tools, its own data folder. The prompt,
exactly, following the agent's own suggestion at the end of take 1:

> Design a 6U CubeSat that images California wildfires. Pack every part, and show me how the parts were packed.

1. Searched the catalog (cameras, then everything), wrote a brief, valid on the first `validate_brief`.
2. Run 1: no certified layout (best tries 4 of 7 checks). The MultiScape100 found no orientation inside the frame
   walls and rails, and the EnduroSat deployable array has no published mass.
3. Run 2: MultiScape50 and four ISISPACE 3U(XL) body-mounted panels instead. **Certified**: 3 of 6 layouts pass every
   check (all three Search tries); the engine ranks the Search layout, try 1 of 3, first (9 parts, fill 38.1%, centre
   of mass 3.93 mm off centre, smallest gap 2.202 mm against 2.2 mm, 4.589 kg against 12 kg).
4. `get_steps` was too large for the agent's context (76,263 characters); it said so and pointed to the live view,
   which is where the video steps through that layout.

## In the video

Scenes (seconds, about): hook 0, prompt 4.1, calls 7.0, packing 11.6, retry 18.1, how it was packed 27.0 (parts 1 to 5
of 9 of the certified layout), result 42.9 (the certified layout turning, "Run finished. 3 of 6 layouts pass every
check."), try it 50.9. Played at 3x with stretches over 5 s with no new call cut to 5 s, said on screen ("The real
run took 1 min 42 s").

The agent's last message keeps its first paragraph and five of its lines (the camera swap, the centre of mass, the
smallest gap, that it could not show the packing order, no thermal imager in the catalog); each stretch left out is an
ellipsis line. Results no longer show fields that name a layout by its internal id.

## Internal names still on screen

- The agent's own call arguments, quoted as made: `variant_id: "v4-s1"` in its `get_steps`, `get_variant` and
  `get_outputs` calls, and run ids.
- The app's code panel shows the API call with `"variant_id": "v4-s1"` (the argument the call needs). Its comment
  said "packer V4, seed 1"; it now names the layout ("the Search layout, try 1 of 3").
- Before the first run starts, the empty frame on the stage is the default 3U frame; it becomes the 6U frame when
  the run starts.

The step sentences use plain wall names ("the near left wall", "a corner rail"); no axis names appear in the lines
chosen from the agent's message (its omitted table and tier lines use -x/+x and z).

`run/session.jsonl` has the home folder in two paths replaced (`~/`, and the session folder name).
