# Second set of flown CubeSats: the fixed picker, run once

Run on 2026-12-19 at commit f9573b2 (V7 code, unchanged since 10f5e3d). The twelve sentences were written and
committed before any of them was run, and nothing in the code was changed after seeing these results.
Data: `flown_score.json` (everything), `set2_table.csv` (one row per satellite). Sources: `v6/reference/flown_set2.json`.

No layout is packed here. This scores the reader, the part picker and the budgets against what flew.

## The numbers

| Measure | Tuned seven | First held-out pair | This set |
|---|---|---|---|
| Satellites with a published mass | 7 | 2 | 10 |
| Mass, median of T2S / flown | 0.98 | 0.79 and 0.49 | 0.72 |
| Mass within 30 % of flown | 6 of 7 | 1 of 2 | 4 of 10 |
| Mass ratio, lowest to highest | 0.60 to 1.26 | 0.49 to 0.79 | 0.49 to 1.44 |
| Attitude hardware in the same class | 3 of 7 | 0 of 2 | 2 of 8 |
| Battery, median ratio | 1.43 (5 scored) | none scored | 1.19 (6 scored) |
| Size the same | | | 12 of 12 (every sentence names it) |
| Fails a check though it flew and worked | 2 of 7 | | 2 of 12 |

All twelve never-seen satellites with a mass together (the pair and this set): median 0.72, and 5 of 12 within 30 %.

## Each satellite

| Satellite | Size | Flown kg | T2S kg | Ratio | Attitude flown | Attitude T2S | Note |
|---|---|---|---|---|---|---|---|
| TEMPEST-D | 6U | 6.0 | 7.11 | 1.18 | not stated | wheels | |
| CubeRRT | 6U | 6.0 | 8.62 | 1.44 | not stated | wheels | T2S added a thruster to hold a 400 km orbit for the year asked. The real one had none and flew 2.4 years. |
| RAVAN | 3U | under 5 | 3.92 | not scored | star tracker | wheels | |
| HARP | 3U | 6.0 | 2.96 | 0.49 | not stated | wheels | No kind of mission read from "imaging polarimeter": placeholder payload. |
| MiRaTA | 3U | 4.5 | 2.35 | 0.52 | wheels | magnetic only | No kind of mission read from "sounds the atmosphere". |
| CICERO-6 | 6U | 10.0 | 5.59 | 0.56 | star tracker | wheels | |
| Phoenix | 3U | 3.9 | 3.22 | 0.83 | wheels | star tracker | The only one that got a catalog camera. |
| TROPICS | 3U | 6.0 | 3.92 | 0.65 | not stated | wheels | |
| GOMX-3 | 3U | 3.0 | 3.91 | 1.30 | wheels | wheels | |
| PICASSO | 3U | 3.8 | 2.96 | 0.78 | star tracker | wheels | "Hyperspectral imager" was not read as an imaging mission. Average load 0.43 of the flown budget. |
| Lemur-2 | 3U | 4.6 | 2.37 | 0.51 | star tracker | magnetic only | |
| Dellingr | 6U | not stated | 4.82 | not scored | wheels | wheels | Battery 1.25 of flown. |

## What this says

- The mass match on the tuned seven (0.98) does not carry over. On satellites the code has never seen it is 0.72,
  and the spread is wide in both directions.
- Eleven of the twelve got a placeholder payload block. The catalog has no radiometer, polarimeter, occultation
  receiver or mass spectrometer, so the payload's mass is the app's default share, not a real instrument.
- Attitude control is the weakest measure: 2 of 8. T2S did not give a star tracker to any of the four that flew one,
  and gave magnetic-only control to two that flew wheels or a star tracker.
- The reader missed the kind of mission on three of twelve sentences. Each got the red warning added on 2026-12-10.

## What must not happen next

These twelve are now seen. If a rule is changed because of this table, the set stops being held out, and the
next honest number needs new satellites. Any change made from here is to be recorded in the log with this table as
the "before".

## Limits

- Mass figures are what one eoPortal page says, often rounded ("about 6 kg"). Two pages disagree with themselves
  (TEMPEST-D, Lemur-2) and the notes in the reference file say so.
- HARP's 6 kg and TROPICS's 6 kg are high for a 3U and may be loose figures. They are used as the page gives them.
- Only CubeSats that reached orbit. Phoenix lost contact early; the rest worked or the page does not say.
