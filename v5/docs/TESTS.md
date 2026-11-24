# V5 test prompts and results

Run on 2026-11-24 with `python -m t2s_v5.design "<sentence>"`, default settings, on a 2-core machine.
Every result below is on the page (`v5/site`). No design is fully verified: each has checks with no published data
to decide them and items nothing checks yet. "Certified" refers to the layout gate only.

| # | Sentence | What it tests | Layout | Result |
|---|---|---|---|---|
| 1 | Design a CubeSat that takes pictures of Earth. | Vague prompt, no size | 12U, certified 7 of 7 | Size raised from 6U to 12U because no ranked camera fits the 6U frame model. 4.77 kg. First frequency 120 Hz. **Fails power: −1 % margin.** The catalog has no deployable panel for 12U. |
| 2 | A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible. | Stated size, orbit and cost | 3U, certified 7 of 7 | 1.89 kg. 200 Hz. Thruster swapped (supply voltage, then packing). **Fails lifetime: the orbit decays in about 1.2 years, under the assumed 2-year mission.** |
| 3 | A 6U satellite that spots wildfires with a thermal infrared camera and downlinks alerts within 30 minutes. | Words the reader cannot use | 6U, 6 of 7 | All parts placed. **Not certified: a deployable panel publishes no mass,** and the panels that do publish one give too little power. Camera temperature range fails. "Within 30 minutes" is shown as stated but not used. |
| 4 | A 6U satellite with a high-resolution camera that needs pointing better than 0.01 degrees. | A demand the size cannot meet | 6U, 4 of 7 | **Fails, correctly:** none of the five high-resolution cameras fits the 6U frame model, and the size was stated so it is not raised. The pointing number is shown as stated but not used. |
| 5 | A 3U satellite with a 40 W radar payload that runs through eclipse. | A power demand that cannot be met | 3U, certified 7 of 7 | The parts fit (3.44 kg, 263 Hz). **Fails power: −57 % margin.** Battery estimate outside its guide (78 % depth of discharge per orbit). |
| 6 | A 1U satellite carrying a 2 kg payload. | An impossible request | none (1U is not packed) | **Rejected, correctly:** 2.93 kg against the 2 kg limit, 81 % of the volume against 70 %. |
| 7 | Fit a GNSS receiver, a radio, a flight computer and a battery into a 300 × 200 × 120 mm drone avionics bay, under 2 kg. | Not a satellite | box, certified 5 of 5 | 0.48 kg. Two parts need a converter from the 7.4 V battery (estimate). 8.7 h on one charge (estimate). |
| 8 | Pack a battery, a camera and two reaction wheels into a 400 × 300 × 200 mm lab transport case with 5 mm between parts. | A stated clearance | box, certified 5 of 5 | 0.56 kg. The 5 mm clearance is proved. Two parts publish no supply voltage. |

Run time: 6 to 10 minutes for a satellite (most of it the structure check), 15 seconds for a box.

## What the tests show

- **It says no.** Tests 4, 5 and 6 ask for something that cannot work, and each fails on the right check with the number.
- **It fixes what it can.** Tests 1, 2 and 5 changed a part or the size, and the log says why.
- **It does not guess.** Test 3 stops at a missing mass instead of assuming one.
- **It is not only CubeSats.** Tests 7 and 8 pack a box. A box gets the layout checks and the estimates only: no orbit, thermal or structure check.

## What they also show is missing

- The power failures in 1 and 5 are reported, not repaired. The fix loop does not change panels, duty cycle or size for power.
- Test 2 fails on a default (a 2-year mission was assumed). Nothing asks the person which to change.
- The reader ignores most words. In test 3 V3's intake reads "wildfires" and "camera"; "thermal infrared" and "within 30 minutes" are not used.
- 13 to 17 checks per satellite have no published data to decide them.
