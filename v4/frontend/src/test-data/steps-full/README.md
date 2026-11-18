# Recorded run fixture for the live view (t2s-steps/1)

Real answers from the V4 service for run `run-20261115-180419-57e7` (`v4/fixtures/briefs/v4-demo-3u-small-modules.json`,
"3U imager built from small catalog modules": a camera, a reaction wheel, a flight computer, a GNSS receiver and a UHF
radio, budget 2000, V1 and V4 packers with seeds 1 to 3, verdict certified, 3 of 6 variants certified, 24.6 % fill).
Nothing here was edited by hand. On 2026-11-16 the two `get_steps` files were passed through `engine.why.agree`, the step `get_steps` now applies on read, so `placement.how`, the shift sentence and the notes all say the steps show where the packer first put each part. The live view's replayed sample (`src/liveMock.ts`) serves the run, `v4-s1`
(certified, 19 improvements) and `v1-s1` (not certified, 5 of 9 checks, one part left out, 7 improvements), and turns
each recorded improvement into one live packing line.

| File | What it is |
|---|---|
| `get_run.json` | `get_run` for the run (all 71 events) |
| `compare.json` | `compare_variants` for the run (the six variants, ranked) |
| `get_variant.<v>.json`, `get_steps.<v>.json` | `get_variant` and `get_steps` for `v4-s1` and `v1-s1` |

Made from a copy of the run folder (the source was only read), from `backend/`:

```
T2S_V4_DATA=<copy of the data folder> PYTHONPATH=../v4/server:..:src python ../docs/agent/evidence/steps/fixture.py \
    run-20261115-180419-57e7 ../v4/frontend/src/test-data/steps-full v4-s1 v1-s1
```

`fixture.py` calls `service.call` for each answer and refuses to write a file that contains a home path.

`get_steps.*.json` were made again on 2026-11-16 the same way, after the placement facts were added (each frame's `why`,
`placement.rule` and `placement.shift`, engine/why.py); every other field came out identical to the first recording.
`test-data/steps` keeps the older shape without them, so the screens' fallback for such records stays tested.
Concept-level layouts, not flight-qualified.
