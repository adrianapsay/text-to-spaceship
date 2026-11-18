# Recorded steps fixture (t2s-steps/1)

Real answers from the V4 API, recorded on 2026-11-15 from one run of
`benchmarks/briefs/custom-part-3u-printed-l-brackets.json` on the merged story branch (run
`run-20261115-144619-c022`, budget 2000, V1 and V4 packers with seeds 1 to 3, verdict certified, 3 of 6 variants
certified). Nothing here was edited by hand. `src/story.test.tsx` replays it through the story's steps 4 and 5.

| File | What it is |
|---|---|
| `get_run.json` | `get_run` for the run (all 71 events) |
| `compare.json` | `compare_variants` for the run (the six variants, ranked) |
| `get_variant.v4-s1.json`, `get_steps.v4-s1.json` | a certified variant (V4 seed 1, 9 of 9 checks pass, 15 improvements recorded, all kept) |
| `get_variant.v1-s1.json`, `get_steps.v1-s1.json` | a variant that is not certified (V1 seed 1, 6 of 9 checks pass, 6 improvements recorded, all kept) |

How it was made, from the repo root:

```
T2S_V4_DATA=<data folder> v4/t2s4 run benchmarks/briefs/custom-part-3u-printed-l-brackets.json --json
cd backend && T2S_V4_DATA=<data folder> PYTHONPATH=../v4/server:..:src uv run --frozen python \
    ../docs/agent/evidence/steps/fixture.py <run_id> ../v4/frontend/src/test-data/steps v4-s1 v1-s1
```

`fixture.py` calls `service.call` for each answer (the same output REST, the CLI and MCP give) and refuses to write
a file that contains a home path. In each `get_steps` file the last improvement's `poses` equal the variant's
`placements` exactly, and `placement.order` is the order the decoder placed the parts in. Concept-level layouts,
not flight-qualified; the steps are recorded data, not an animation.
