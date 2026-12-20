# Same sentence, same satellite: run-to-run check

Run 2026-12-19. 13 saved CubeSat sentences, each designed twice from scratch (reader, picker, layout, no structure
check) under two different Python hash seeds (3 and 11), then compared with each other and with the saved design.

| Compared | Same part list | Same winning layout and placements |
|---|---|---|
| Seed 3 against seed 11 | 13 of 13 | 13 of 13 |
| Seed 3 against the saved design | 13 of 13 | 13 of 13 |

`t6-impossible-1u` has no layout in any run (it is the sentence that should fail), so its layout match is "none in
all three".

Limits: two seeds, one machine, no structure check, CubeSats only. This does not show the packers are deterministic
across machines or thread counts. Data: `determinism.csv`. Script: `/home/claude/det_compare.py` copied here as
`det_compare.py`.

## Second check, with the structure check included

The 21 flown-mission sentences, each designed end to end twice (hash seeds unset and 7), layout and launch-load
check included. Data: `full_runs.csv`. Script: `compare_full_runs.py`.

| Compared | Same |
|---|---|
| Part list | 21 of 21 |
| Winning layout and every placement | 21 of 21 |
| First vibration frequency, to 0.1 Hz | 21 of 21 |
| Number of brackets that pass | 21 of 21 |

Same limits as above: one machine, two seeds.
