# Posters and interface pictures

Made to be read from across a room: one idea each, large type, few words.
`make_posters.py` draws the 20 posters from the repository's data. `make_ui_ads.py` frames page screenshots under a headline.

| Poster | Says | Where the number comes from |
|---|---|---|
| 01 goal | One sentence in, a checked satellite out | |
| 02 five steps | Read, pick, budget, pack, shake | the pipeline in `v6/README.md` |
| 03 catalog wall | 852 parts in the library, 529 in the picker's catalog | `v6/library/library.json`; 70 Builder parts plus 459 library parts |
| 04 catalog kinds | Parts by kind | `library.json`, field `category` |
| 05 makers | Top makers; 624 of 852 from a datasheet | `library.json`, fields `vendor`, `source.type` |
| 06 same scale | Footprints of 719 parts at one scale | `library.json`, field `dimensions_mm`; fasteners left out |
| 07 labels | Five labels; 95 results on one 12U design | `v6/site/designs/n4-techdemo.json`, `summary` |
| 08 toolkit | 18 tools an agent can call | `docs/MCP.md` |
| 09 packers | Seven searches, one proof | `v4/server/t2s_v4/names.py` |
| 10 layers | V6 on V4 on V3 on V1 and V2 | `README.md` |
| 11 fix loop | 47 swaps tried, 2 kept, on one 12U | `n4-techdemo.json`, `fix_log` |
| 12 reader | What is read from a sentence | `n4-techdemo.json`, `found` |
| 13 mass blocks | Where 10 kg goes | `n4-techdemo.json`, `charts.mass` |
| 14 orbit | 95 minute lap, 35 in shadow | `n4-techdemo.json`, `charts.orbit` |
| 15 vibration | Launch spectrum and the design's modes; first mode 74 Hz | `n4-techdemo.json`, `charts.vibration` |
| 16 says no | A 1U cannot carry a 2 kg payload | saved design `t6-impossible-1u` |
| 17 result | 0.98 tuned, 0.72 never seen | `v6/experiments/2026-12-19/set2/RESULTS.md` |
| 18 experiment | Three designers | `v6/experiments/three_designers/` |
| 19 numbers | 7 versions, 529 parts, 21 flown, 528 tests, 20 of 21 layouts, 4 minutes | tests: 59 V6 plus 469 V4; time: median 4.3 minutes over the 21 flown-mission designs |
| 20 stack on rods | Side view of a real 3U design, to scale | `v6/site/designs/n2-weather.json`, `scene` |

`../ui/screenshots` holds 23 plain page pictures (every drawer, hover states, the exploded view, three phone views).
`../ui/ads` holds nine of them framed under a headline.

Check before publishing: poster 19's "4 min" is with the structure check on two cores; poster 11's example swap is
the first entry of the log, worded from its reason.
