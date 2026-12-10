# V6 test sentences and results

The sentences below were first run on 2026-11-24 by V5, whose code V6 keeps. Five were run again by V6 on 2026-12-01
(marked *rerun*), because V6 no longer adds a thruster that nobody asked for. The other rows keep their November layout
and got the two new estimates added.
Run with `python -m t2s_v6.design "<sentence>"`, default settings, on a 2-core machine.
Every result is on the page (`v6/site`). No design is fully verified: each has checks with no published data to
decide them and items nothing checks yet. "Certified" refers to the layout gate only.

## Rerun by V7 on 2026-12-10

Every sentence below was run again on the night of 2026-12-10 with V7's rules: a CubeSat is a stack of slices, bare
daughterboards are swapped, an unsized payload takes a third of the satellite, ties between layouts go to the better
balanced one, a camera for a named size takes at most half of it when no pixel size is given, and among certified layouts one where the instruments can see out is preferred. "V6 clean" is the page
in the repository before that night. The older sections further down describe the V5 and V6 runs and are kept as a
record; where they disagree with this table, this table is the current result.

Of the 11 CubeSat sentences that get a layout, V6 clean certified 6 and V7 certifies 11. The median volume used went
from 16 % to 38 %. "Certified" is the layout gate only: the last two columns count what still fails and what has no
published data to decide it. An estimate outside its guide is counted apart, in brackets: until hour 6 the page listed
each estimate twice and counted the copy as a failed check.

| Sentence | Size | V6 clean: layout, volume used, mass, first frequency | V7 | V7 checks that fail (estimates outside their guide) | V7 checks with no data |
|---|---|---|---|---|---|
| A satellite that provides internet of things connectivity for remote sensors. | 3U | certified, 10 %, 0.9 kg, 448 Hz | certified, 20 %, 1.8 kg, 513 Hz | 0 | 12 |
| Weather monitoring cubesat, 3U, sun-synchronous at 600 km. | 3U | 5 of 7, 32 %, 2.6 kg, 423 Hz | certified, 50 %, 2.5 kg, 642 Hz | 0 (1) | 16 |
| A 6U satellite with a 15 W laser communication payload, 3 kg, pointing 0.005 deg. | 6U | 6 of 7, 6 %, 1.7 kg, 124 Hz | certified, 21 %, 7.2 kg, 62 Hz | 1 | 14 |
| A 12U technology demonstration satellite with electric propulsion and an X-band downlink. | 12U | certified, 19 %, 4.6 kg, 113 Hz | certified, 34 %, 10.0 kg, 72 Hz | 4 (2) | 11 |
| I need a 6U CubeSat for hyperspectral imaging of farmland at 10 m resolution, 5 year mission. | 6U | 4 of 7, 24 %, 4.9 kg, 112 Hz | certified, 56 %, 6.6 kg, 117 Hz | 3 (1) | 20 |
| Rover electronics box 250 x 200 x 100 mm with a battery, a radio and a camera. | Rover electronics box | certified, 5 %, 0.4 kg | certified, 5 %, 0.4 kg | 0 | 0 |
| Put a star tracker, three reaction wheels and a flight computer in a 150 x 150 x 100 mm box under 1.5 kg. | Box | certified, 7 %, 0.5 kg | certified, 13 %, 0.4 kg | 0 | 0 |
| An underwater drone housing 500 x 150 x 150 mm with battery, flight computer and GNSS. | Underwater drone housing | certified, 1 %, 0.3 kg | certified, 1 %, 0.3 kg | 0 | 0 |
| Send a CubeSat to the Moon to take pictures. | 6U | certified, 16 %, 4.8 kg, 120 Hz | certified, 38 %, 5.5 kg, 115 Hz | 1 | 18 |
| Design a CubeSat that takes pictures of Earth. | 6U | certified, 16 %, 4.8 kg, 120 Hz | certified, 38 %, 5.5 kg, 115 Hz | 1 | 18 |
| A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible. | 3U | certified, 8 %, 0.9 kg, 529 Hz | certified, 17 %, 1.7 kg, 476 Hz | 0 | 11 |
| A 6U satellite that spots wildfires with a thermal infrared camera and downlinks alerts within 30 minutes. | 6U | 6 of 7, 22 %, 2.9 kg, 133 Hz | certified, 26 %, 4.8 kg, 107 Hz | 1 (1) | 17 |
| A 6U satellite with a high-resolution camera that needs pointing better than 0.01 degrees. | 6U | 4 of 7, 13 %, 3.8 kg, 128 Hz | certified, 46 %, 5.6 kg, 132 Hz | 1 (1) | 20 |
| A 3U satellite with a 40 W radar payload that runs through eclipse. | 3U | certified, 18 %, 2.9 kg, 414 Hz | certified, 56 %, 4.6 kg, 439 Hz | 2 (4) | 13 |
| A 3U CubeSat with a camera. (added hour 6) | 3U | not run by V6 clean. On the hour 5 code the same request, worded "3u cubesat w/ camera", was not certified: a 2.5 U camera, 124 % of the volume | certified, 61 %, 3.1 kg, 349 Hz | 1 (1) | 17 |
| A 1U satellite carrying a 2 kg payload. | 1U | no layout | no layout | 2 | 6 |
| Fit a GNSS receiver, a radio, a flight computer and a battery into a 300 × 200 × 120 mm drone avionics bay, under 2 kg. | Drone avionics bay | certified, 4 %, 0.5 kg | certified, 4 %, 0.5 kg | 0 | 0 |
| Pack a battery, a camera and two reaction wheels into a 400 × 300 × 200 mm lab transport case with 5 mm between parts. | Lab transport case | certified, 1 %, 0.6 kg | certified, 1 %, 0.5 kg | 0 | 1 |

What still fails in V7, by cause:

- **Structure, 6U laser (62 Hz) and 12U technology demo (72 Hz), guide 100 Hz.** The app's own frame model has 2 mm
  walls and no cross members; a heavy stack tied to the long walls bends them. The stack's ribs are assumed, not
  designed.
- **Thermal.** At the orbit-average temperature (about 0 °C, estimate) the Caiman and Mantis imagers are
  below their published 10 to 30 °C and the Comet-1000 thruster is below its 5 °C. No heater is modelled. The radar
  3U runs hot instead (44 to 57 °C, 2 parts out of range).
- **Power.** The 3U with a 40 W radar through eclipse cannot be powered (-58 %), as the sentence intends. The 12U
  technology demo has +14 % energy margin against a 20 % target.
- **Data.** The 6U hyperspectral brings down 18 % of its daily data.
- **Radiation.** The Satlab SRX-8 X-band transmitter (10 krad) is under the estimated dose on the hyperspectral
  mission (20.1 krad) and under NASA's margin of 2 on the technology demo. The MultiScape100 camera (15 krad) is just
  under the margin of 2 (15.4 krad) on the two Earth imagers.
- **1U.** "A 1U satellite carrying a 2 kg payload" is rejected, as intended. A 1U or 2U that is feasible still gets no
  layout: the packer has 3U, 6U and 12U frames.

Two readings changed and are worth a look. "Design a CubeSat that takes pictures of Earth" and "Send a CubeSat to the
Moon to take pictures" now come out as a 6U (before: 12U), because the cameras that only fit a 12U as plain boxes fit
a 6U column as frame-width units. Both get the same Earth-orbit design; the Moon page says at the top that nothing beyond Earth orbit is designed.

### Twelve new sentences, run once (2026-12-10)

Written after the code, to see what breaks. Run without the structure check. None crashed.

| Sentence | Result |
|---|---|
| A 1U amateur radio beacon for a 400 km orbit. | Parts and budgets, **no layout** (1U is not packed). |
| A 2U CubeSat that tests a new star tracker in a 550 km sun-synchronous orbit. | Parts and budgets, **no layout** (2U is not packed). |
| A 6U satellite that tracks ships by receiving their AIS signals, 3 year mission. | Certified. **Was designed with no payload** (the catalog has no AIS receiver). Fixed afterwards: a labelled placeholder block. |
| A 3U CubeSat carrying a 0.4 kg magnetometer that needs 1 W, in a polar orbit at 500 km. | Certified, 54 % used, nothing fails. |
| A 12U radar imaging satellite with a 60 W payload of 8 kg that images 10 % of each orbit. | Certified, but **read as an optical imager**: a catalog camera, the 60 W and 8 kg lost. Fixed afterwards: a radar, or a payload whose mass or power is stated, is the user's own. |
| One satellite of an internet of things constellation: 3U, store and forward messages, 5 year life at 600 km. | Certified, 42 % used, nothing fails. |
| A 6U biology experiment that keeps a 4 kg, 10 W sample chamber at room temperature for 6 months. | Certified, nothing fails. "Room temperature" is not used: no heater or thermal control is designed. |
| A 12U satellite with a camera that inspects a piece of space debris from 100 m, with a thruster to approach it. | Certified. **Short of power (-14 %)**: the picker has no deployable panel for a 12U. Proximity operations are not modelled. |
| A 3U CubeSat that measures the atmosphere with GNSS radio occultation, 2 W payload, 500 km. | Certified, 55 % used. The named GNSS receiver was a bare daughterboard. Fixed afterwards. |
| A cheap 1U student satellite that takes a photo of Earth and sends it down on UHF. | Parts need 177 % of a 1U's volume; no layout. The reader asks for a 10 m pixel by default, which no student 1U needs. |
| A 6U technology demonstration of a 12 W quantum key distribution payload, 5 kg, pointing 0.01 deg, 500 km sun-synchronous. | Certified, nothing fails. The exact 0.01 degrees is flagged as not checked (one fine-pointing class). |
| I want a satellite that monitors methane leaks. | Certified 6U with an ordinary multispectral camera. **"Methane" is not read** and nothing says so. |

### Ten more sentences, run once (2026-12-10, hour 5)

A second sweep on the fixed code, again without the structure check. None crashed; 8 of 10 came out certified. The
two that did not were the plainest sentence of all.

| Sentence | Result |
|---|---|
| A 3U CubeSat that receives ADS-B from aircraft over the oceans. | Certified, 30 % used, nothing fails. Placeholder block for the receiver. |
| 6U synthetic aperture radar demonstrator, 30 W instrument weighing 4 kg, 520 km. | Certified, 34 % used, 8.3 kg. Read as the user's own instrument. |
| Our university club wants to build a 3U CubeSat with a camera and an S-band downlink, launched on a SpaceX rideshare. | **Not certified**: a 2.5 U camera in a 3U, 124 % of the volume. Fixed afterwards, see below. |
| A 3U CubeSat deployed from the ISS that measures radiation with a particle detector for 1 year. | Certified, 66 % used. A thruster is added to hold the orbit for the year. |
| A 6U satellite that images city lights at night at 30 m resolution. | Certified. The camera is below its temperature range. |
| 12U ocean colour imager, 5 m resolution, X-band, 5 years at 600 km sun-synchronous. | Certified. +1 % power margin (no 12U deployable panel in the catalog); the X-band transmitter is under the radiation dose. |
| A 6U CubeSat with a thruster that raises its orbit from 400 km to 550 km. | Certified, but **read as a communications mission with a UHF radio as its payload**: the word "raises" holds "ais". Fixed afterwards. |
| 3u cubesat w/ camera | **Not certified**, same as the university sentence. Fixed afterwards. |
| We need a small satellite for a high school: it should take a picture of our town once a day, talk to our amateur radio station on UHF, last 2 years, and cost as little as possible. | Certified, but **no camera**: picture words and radio words tied, so no mission type was read. Fixed afterwards. |
| A 200 x 200 x 150 mm payload box holding a camera, a flight computer and a radio, under 3 kg. | Certified box, nothing fails. |

What was changed after this sweep:

- **A camera for a size you name may take at most half of it, when you give no pixel size** (ASSUMED). A stated
  pixel size lifts the limit: the first version of this rule did not, and the flown comparison caught it (a Dove is
  a 3U that is nearly all telescope, and its mass ratio fell from 0.82 to 0.64 until the rule was narrowed). The sharpest catalog cameras are 2 U long,
  and the picker put one in a 3U because it ranks by sharpness. "3u cubesat w/ camera" now gets a 0.6 U camera with
  18 m pixels, 61 % used, certified. With no size named the size still follows the camera.
- **With a size named and no pixel size, the app's 10 m default is a note, not a failed requirement.**
- **Mission words match at the start of a word.** This is in V3's intake, so it changes V3 and V4 too.
- **Pictures beat radio words** when both are in the sentence; a satellite that is only a thruster, or that "tests
  a" part, is a technology demonstration.

Still open from this sweep: the high school sentence names no size, so the 10 m default picks a 6U with a 1.7 U
camera, which is not what a high school asking for the lowest cost means.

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
