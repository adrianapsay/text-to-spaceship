# V6 test sentences and results

The sentences below were first run on 2026-11-24 by V5, whose code V6 keeps. Five were run again by V6 on 2026-12-01
(marked *rerun*), because V6 no longer adds a thruster that nobody asked for. The other rows keep their November layout
and got the two new estimates added.
Run with `python -m t2s_v6.design "<sentence>"`, default settings, on a 2-core machine.
Every result is on the page (`v6/site`). No design is fully verified: each has checks with no published data to
decide them and items nothing checks yet. "Certified" refers to the layout gate only.

## The eight planned sentences

| # | Sentence | What it tests | Layout | Result |
|---|---|---|---|---|
| 1 | Design a CubeSat that takes pictures of Earth. | Vague, no size | 12U, certified 7 of 7 | Size raised from 6U to 12U: no ranked camera fits the 6U frame model. 4.77 kg. First frequency 120 Hz. **Fails power: −1 % margin.** The catalog has no deployable panel for 12U. |
| 2 | A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible. | Stated size, orbit, cost | 3U, certified 7 of 7 | *Rerun.* 0.86 kg, 529 Hz. No thruster (none asked for), so the mission lasts as long as the orbit: 0.5 years (an estimate, ASSUMED policy). **Nothing fails.** Power margin +45 % without the magnetorquers, which publish no power. With them counted as always on (a worst case, an estimate) the margin is −23 %, flagged on the page. Also checked under the SpaceX and Nanoracks launch levels. |
| 3 | A 6U satellite that spots wildfires with a thermal infrared camera and downlinks alerts within 30 minutes. | Words the reader cannot use | 6U, 6 of 7 | All parts placed. **Not certified: a deployable panel publishes no mass,** and the panels that do give too little power. Camera temperature range fails. "Within 30 minutes" is shown as stated but not used. |
| 4 | A 6U satellite with a high-resolution camera that needs pointing better than 0.01 degrees. | A demand the size cannot meet | 6U, 4 of 7 | **Fails, correctly:** none of the five high-resolution cameras fits the 6U frame model, and the size was stated so it is not raised. What would work: a 12U. |
| 5 | A 3U satellite with a 40 W radar payload that runs through eclipse. | A power demand that cannot be met | 3U, certified 7 of 7 | *Rerun.* The parts fit (2.85 kg, 414 Hz), no thruster. **Fails power: −58 % margin;** the battery runs flat within four orbits. What would work: run the payload about 33 % of each orbit. A bigger size does not help with the catalog's panels. |
| 6 | A 1U satellite carrying a 2 kg payload. | An impossible request | none (1U is not packed) | **Rejected, correctly:** 2.93 kg against the 2 kg limit, 81 % of the volume against 70 %. What would work: a 2U. |
| 7 | Fit a GNSS receiver, a radio, a flight computer and a battery into a 300 × 200 × 120 mm drone avionics bay, under 2 kg. | Not a satellite | box, certified 5 of 5 | 0.48 kg. Two parts need a converter from the 7.4 V battery. 8.7 h on one charge. The closed box settles 2 to 4 °C above the room. |
| 8 | Pack a battery, a camera and two reaction wheels into a 400 × 300 × 200 mm lab transport case with 5 mm between parts. | A stated clearance | box, certified 5 of 5 | 0.56 kg. The 5 mm clearance is proved. Two parts publish no supply voltage. |

## New sentences, run without tuning

These were written after the code, to see what breaks. The reader was then widened (see below) and they were run once.

| Sentence | Layout | Result |
|---|---|---|
| A satellite that provides internet of things connectivity for remote sensors. | 3U, certified 7 of 7 | **Nothing fails.** 0.89 kg, first frequency 448 Hz. |
| Weather monitoring cubesat, 3U, sun-synchronous at 600 km. | 3U, 5 of 7 | *Rerun.* No thruster now. **Still fails:** one part (the power unit) cannot be placed in a 3U with the rest, after three layout rounds with swaps. 2.6 kg, 423 Hz. The camera's temperature range fails in the nominal case. What would work: a 6U. |
| A 6U satellite with a 15 W laser communication payload, 3 kg, pointing 0.005 deg. | 6U, 6 of 7 | *Rerun.* All parts placed, 124 Hz, no thruster. Not certified: a deployable panel publishes no mass. The pointing number is shown as not used. |
| A 12U technology demonstration satellite with electric propulsion and an X-band downlink. | 12U, certified 7 of 7 | *Rerun.* The thruster is kept because the sentence asks for one (swapped once for supply voltage). 4.63 kg, 113 Hz. Power margin +15 %, under the 20 % target. Thruster temperature range fails in the nominal case. |
| I need a 6U CubeSat for hyperspectral imaging of farmland at 10 m resolution, 5 year mission. | 6U, 4 of 7 | **Fails:** the hyperspectral camera does not fit a 6U (every other part is placed), and the radio returns only 19 % of the daily data. 112 Hz. What would work: a 12U. |
| Rover electronics box 250 x 200 x 100 mm with a battery, a radio and a camera. | box, certified 4 of 4 | 0.44 kg. The camera needs a converter from the battery. |
| Put a star tracker, three reaction wheels and a flight computer in a 150 x 150 x 100 mm box under 1.5 kg. | box, certified 5 of 5 | 0.48 kg. Nothing fails. |
| An underwater drone housing 500 x 150 x 150 mm with battery, flight computer and GNSS. | box, certified 4 of 4 | Packed as a dry box. **Flagged in red: use under water is not modelled** (pressure, sealing, cooling). |

Sentences the reader refuses or flags, checked without a layout:

| Sentence | What it says |
|---|---|
| Send a CubeSat to the Moon to take pictures. | Not supported: a destination beyond Earth orbit, shown in red. It still shows the Earth-orbit design it would make (run end to end, on the page), marked as such. |
| Design a 16U satellite with a 30 kg payload. | 16U has no frame; a 30 kg payload is outside the Builder's range. Both listed as not used. |
| Make a spaceship. | No word set a requirement; every value is a default. |
| Build me a small satellite to track ships at sea. | Read as an AIS mission. Fails: the catalog has no AIS receiver payload. |

Run time: 6 to 12 minutes for a satellite (packing, then the structure check), 5 to 15 seconds for a box. The vibration
shapes for the page take another 3 to 8 minutes per satellite.

## The team's 23 benchmark briefs, sentence only (V6)

Run on 2026-12-01 with `python v6/tools/score_briefs.py v6/docs`. Each brief in `benchmarks/briefs` has a mission sentence and a
parts list its writer chose by hand. This gives V6 only the sentence and compares what it picks. Nothing is packed.

| Measure | Result |
|---|---|
| Briefs scored | 21 of 23 (2 are box briefs: the box is given as numbers, not in the sentence) |
| Same size as the brief | 21 of 21 (every sentence states its size, so this only shows the reader finds it) |
| Kinds of part the writer chose that V6 also chose | 96 of 98 |
| Same exact part | 10 of 106 |
| Agrees with the writer on whether it can work | 18 of 21 |

Before named parts were kept, the kinds matched 86 of 98: five sentences named a camera and got none, because the mission
type was a technology demonstration. That gap was found by this score.

The exact-part number is low for a plain reason: the writers chose from the Builder's 70 parts and V6 chooses from 529.
It says the two pick differently. It does not say which pick is better.

| Brief | Writer says it works | V6 failing checks | Kinds V6 left out | Same parts |
|---|---|---|---|---|
| custom-part-3u-payload-adapter-plate | yes | 4 | none | 0 of 3 |
| custom-part-3u-pc104-standoffs | yes | 0 | none | 1 of 3 |
| custom-part-3u-printed-l-brackets | yes | 0 | none | 1 of 3 |
| deployables-12u-eo-xband-wings | yes | 2 | none | 3 of 11 |
| deployables-6u-eo-fold-out-array | yes | 0 | none | 0 of 6 |
| deployables-6u-iot-two-wings-uhf | yes | 0 | none | 0 of 7 |
| infeasible-3u-mass-cap-1kg | no | 4 | none | 0 of 1 |
| infeasible-3u-multiscape200 | no | 1 | camera | 0 of 1 |
| infeasible-3u-two-multiscape100 | no | 2 | none | 0 of 1 |
| simple-1u-camera-demo | yes | 4 | none | 0 of 6 |
| simple-2u-gnss-demo | yes | 0 | none | 1 of 8 |
| simple-3u-amateur-relay | yes | 0 | none | 0 of 4 |
| simple-3u-camera-tech-demo | yes | 0 | none | 0 of 5 |
| simple-3u-iot-relay | yes | 0 | none | 1 of 7 |
| simple-6u-multispectral-demo | yes | 0 | adcs unit | 0 of 9 |
| tight-fit-3u-battery-bank-relay | yes | 0 | none | 0 of 4 |
| tight-fit-3u-wide-swath-imager | yes | 0 | none | 1 of 3 |
| tight-fit-6u-thruster-relay | yes | 0 | none | 0 of 7 |
| user-parts-3u-adcs-library-rods-science-module | yes | 0 | none | 2 of 7 |
| user-parts-3u-custom-obc-board | yes | 0 | none | 0 of 4 |
| user-parts-6u-hex-sensor-imager | yes | 0 | none | 0 of 6 |

Where V6 and the writer disagree on whether it works:

- `custom-part-3u-payload-adapter-plate`: the writer says it works, V6 has 4 failing checks.
- `deployables-12u-eo-xband-wings`: the writer says it works, V6 has 2 failing checks.
- `simple-1u-camera-demo`: the writer says it works, V6 has 4 failing checks.

These three have not been looked into yet.

## What the tests show

- **It says no.** Tests 4, 5, 6 and the weather and hyperspectral sentences ask for something that cannot work, and each fails on the right check with the number.
- **It says what would work.** For a power or size failure it reruns the analysis and reports the change that fixes it, without applying it.
- **It fixes what it can.** Tests 1, 2 and 5 changed a part or the size, and the log says why.
- **It does not guess.** Tests 3 and the laser satellite stop at a missing mass instead of assuming one.
- **It is not only CubeSats.** Five boxes pack and get layout, voltage, run time and heat estimates. No orbit or structure check applies to a box.

## What they also show is missing

- **The reader is patterns, not understanding.** It went from about 12 to about 50 patterns after the new sentences. A new way of saying something still needs a new pattern.
- **One missing mass blocks two 6U designs.** Both 6U deployable panels in the catalog publish no mass. Asking the maker, or a marked estimate, would unblock them.
- **Power failures are reported and explained, not repaired.** The fix loop does not change panels, duty cycle or size for power.
- **The catalog has holes:** no AIS receiver, no deployable panel for 12U, no body panel for 1U and 2U.
- **10 to 17 checks per satellite have no published data to decide them.**
- **Thermal is one temperature for the whole satellite.** Several cameras fail their 10 to 30 °C range at about 0 °C; a heater or a real thermal model would be the next step.
