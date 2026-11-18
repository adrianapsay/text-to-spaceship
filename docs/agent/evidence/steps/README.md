# Real step data (t2s-steps/1): evidence

Recorded 2026-11-15 on branch `t2s/v4-steps`. Paths are relative to the repo root.

## Runs with steps

`v4/t2s4 run` on three briefs (budget 2000, V1 and V4 packers with seeds 1 to 3, process pool), then `verify.py`
on every variant: `runs-verified.json`. In all 18 variants the last recorded improvement's poses equal the stored
placements exactly, `placement.order` equals the placements' order, and `evals_total` matches `evals_used`.

| Brief | Run | Verdict | Improvements recorded per variant (V4 s1-s3, V1 s1-s3) |
|---|---|---|---|
| `v4/fixtures/briefs/v4-demo-3u-small-modules.json` | `run-20261115-140812-51c4` | certified (3 of 6) | 19, 16, 10, 7, 5, 5 |
| `benchmarks/briefs/custom-part-3u-printed-l-brackets.json` | `run-20261115-140903-de3f` | certified (3 of 6) | 15, 11, 18, 6, 6, 6 |
| `benchmarks/briefs/simple-3u-amateur-relay.json` | `run-20261115-140948-1044` | no certified layout | 11, 13, 14, 1, 1, 1 |

At budget 2000 no variant reached the 60-frame cap, so nothing was thinned (`dropped` 0); thinning is tested with
the cap lowered (`v4/tests/test_steps.py`). The same counts came out of an earlier run of the same briefs, as the
search is seeded.

## Overhead

`overhead.json`, from `overhead_wall.py` (wall-clock `pack_s`, 7 alternating repeats) and `overhead2.py` (CPU time of
the whole job, 11 alternating repeats, plus the per-call cost of the recording `_observe`), on the L-bracket brief,
jobs run inline in one process while other work was running on the machine.

| Variant | CPU s without recording (median, min) | CPU s with recording (median, min) | Difference (median, min) |
|---|---|---|---|
| V4 seed 1 (15 improvements) | 3.427, 3.351 | 3.528, 3.355 | +2.9 %, +0.1 % |
| V1 seed 1 (6 improvements) | 0.449, 0.433 | 0.439, 0.431 | -2.0 %, -0.4 % |

The recording `_observe` costs 0.26 µs per evaluation against 0.17 µs for V3's own (about 0.2 ms over 2000
evaluations), and turning the kept improvements into rows after the search took 0.1 to 0.3 ms. The differences in
the table are run-to-run noise; wall-clock medians were noisier still (V4 +14.5 %, V1 -5.7 %, both within the spread
of the repeats). Recording never changed a layout: each pair of repeats gave identical poses.
