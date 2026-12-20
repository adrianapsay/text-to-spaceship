# Work log, 2026-12-19 (Dadmehr's flight, about 16:45 to 21:45 PST)

Branch `dadmehr_break`, on top of `dadmehr_v7` (10f5e3d). Nothing here was pushed.
Every result in this folder has its data file beside it, so figures can be drawn from the files without rerunning.

| Time (PST) | What | Data |
|---|---|---|
| 16:50 | Started the packer run-to-run check: 13 saved CubeSat sentences, end to end without the structure check, under set orders 3 and 11 | `determinism/` |
| 17:20 | Second set of flown CubeSats written and committed BEFORE any of them was run: 12 satellites, 10 with a published mass, all from eoPortal pages read today | `v6/reference/flown_set2.json` |
| 17:35 | Fixed picker run on the second set, once, no code change: mass median 0.72 of flown, 4 of 10 within 30 %, attitude class right on 2 of 8 | `set2/RESULTS.md`, `set2/set2_table.csv`, `set2/flown_score.json` |
