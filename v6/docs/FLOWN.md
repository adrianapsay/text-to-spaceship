# V6 against satellites that flew

Nine CubeSats with public data: seven used to find and fix faults, and two added afterwards as a check on those fixes (the held-out pair).

For each, a plain sentence a person asking for that mission could write is given to V6,
and V6's design is compared with what flew. Nothing is packed: this scores the reader, the part picker and the budgets.
Data and sources: `v6/reference/flown.json`. Run: `python v6/tools/score_flown.py v6/docs`, then `python v6/tools/flown_report.py`.

A ratio is V6 divided by flown. 1.00 is a match. A value the source does not state is not scored.

## Read this first (2026-12-10)

The mass ratio of the seven is now near 1. Do not read that as the picker being right. Three things moved it on 2026-12-10:
a payload nobody sized now takes a third of the satellite at 1.33 kg per U (a default chosen after looking at this table);
the 6U deployable panel's mass is now counted (the maker gives a range and the heavier end is used);
and standard boards and units replaced the lightest small modules. The held-out pair, which carry catalog cameras and state no payload size,
moved less: see their own section below. The held-out numbers are the honest ones for a new mission.

Until the last hour of 2026-12-10 the part ranking could break a tie differently from one run to the next (`v6/docs/V7-OPEN.md`, item 1).
An earlier run of the held-out pair that day read 0.58 and 0.48. The numbers below are the same on every run.

## Summary, before the fixes of 2026-12-01 and now

| Measure | Before | After |
|---|---|---|
| Thruster: same as flown (none of the seven had one) | 0 of 7 | 7 of 7 |
| Orbit inclination within 5 degrees | 0 of 7 | 7 of 7 |
| Attitude control of the same class | 2 of 7 | 3 of 7 |
| Solar panels deployable or not, same as flown | 6 of 7 | 6 of 7 |
| V6 says it fails, although it flew | 7 of 7 | 2 of 7 |
| Mass: median ratio | 0.77 (7 scored) | 0.98 (7 scored) |
| Battery: median ratio | 1.43 (5 scored) | 1.43 (5 scored) |
| Solar power: median ratio | 0.91 (4 scored) | 0.47 (4 scored) |
| Average power use: median ratio | 0.16 (2 scored) | 0.32 (2 scored) |

## Each satellite, after the fixes

| Satellite | Size | Mass flown, V6 | Battery flown, V6 | Power use flown, V6 | Attitude flown, V6 | V6 failing checks |
|---|---|---|---|---|---|---|
| [MinXSS-1](https://www.eoportal.org/satellite-missions/minxss) | 3U | 4, 4.02 kg | 14.8, 43 Wh | 7.3, 3.09 W | three-axis, star tracker, three-axis, star tracker | 0 |
| [ASTERIA](https://directory.eoportal.org/satellite-missions/asteria) | 6U | 10.2, 7.15 kg | 52.7, 30 Wh | not stated, 3.14 W | three-axis, star tracker, three-axis, star tracker | 0 |
| [RainCube](https://www.eoportal.org/satellite-missions/raincube) | 6U | 12, 11.7 kg | 70, 100 Wh | not stated, 7.83 W | three-axis, star tracker, three-axis, wheels | 0 |
| [CSSWE](https://eoportal.org/satellite-missions/csswe) | 3U | 3.5, 4.4 kg | 14.8, 43 Wh | not stated, 2.86 W | passive magnets, three-axis, wheels | 1 |
| [Dove (Flock-1)](https://www.eoportal.org/satellite-missions/planet) | 3U | 5, 4.09 kg | not stated, 43 Wh | not stated, 2.29 W | three-axis, wheels, three-axis, star tracker | 2 |
| [IceCube](https://www.eoportal.org/satellite-missions/icecube) | 3U | 4, 4.23 kg | 40, 43 Wh | 24, 5.33 W | three-axis, star tracker, three-axis, wheels | 0 |
| [HaloSat](https://eoportal.org/satellite-missions/halosat) | 6U | 12, 7.15 kg | not stated, 30 Wh | not stated, 3.14 W | three-axis, star tracker, three-axis, star tracker | 0 |
| [GOMX-4B](https://directory.eoportal.org/satellite-missions/gomx-4) | 6U | 8, 6.35 kg | not stated, 100 Wh | not stated, 2.3 W | three-axis, star tracker, three-axis, wheels | 3 |
| [OPS-SAT](https://www.eoportal.org/satellite-missions/ops-sat) | 3U | 5.4, 2.67 kg | not stated, 43 Wh | not stated, 2.53 W | three-axis, star tracker, three-axis, wheels | 0 |

## The held-out pair

GOMX-4B and OPS-SAT were added after the fixes. Their sentences were written before V6 was run on them.
One change was made after seeing their first result: a named camera now has to match the kind asked for (GOMX-4B asked for a hyperspectral camera and got a plain one).
The numbers below are after that change. It moved GOMX-4B's mass ratio from 0.32 to 0.39 and added one failing check; nothing else in the table moved.

| Measure | Result |
|---|---|
| Thruster as flown | 1 of 1 scored |
| Orbit inclination within 5 degrees | 2 of 2 |
| Attitude control of the same class | 0 of 2 |
| Mass: median ratio | 0.64 |
| V6 says it fails, although it flew | 1 of 2 |
| Flown orbit life inside V6's quiet-to-active range | 1 of 1 scored |

The reader fixes held (orbit and thruster right on both). Mass and attitude control did not: V6 came out at 0.79 and 0.49 of the flown mass,
and gave neither the star tracker both flew.


## Orbit life

The Builder's own estimate uses one fixed atmosphere and comes out at 0.10 of the flown life at the median (5 scored).
V6 now repeats the sum with the ECSS-E-ST-10-04C densities for a quiet, a moderate and an active Sun.
The flown life falls inside V6's quiet-to-active range for 1 of 5.

Allowing the mass to be anywhere from what V6 counted up to the size's limit, the flown life is inside the range for 2 of 5.

| Satellite | Flown, years | V6 quiet Sun | V6 moderate | V6 active | V6 quiet Sun at the mass limit | V6 mass over flown |
|---|---|---|---|---|---|---|
| MinXSS-1 | 0.97 | 1.34 | 0.18 | 0.08 | 2.00 | 1.00 x |
| ASTERIA | 2.00 | 1.11 | 0.15 | 0.07 | 1.86 | 0.70 x |
| RainCube | 2.45 | 1.21 | 0.17 | 0.07 | 1.24 | 0.98 x |
| IceCube | 1.30 | 1.00 | 0.14 | 0.06 | 1.42 | 1.06 x |
| HaloSat | 2.48 | 1.11 | 0.15 | 0.07 | 1.86 | 0.60 x |
| OPS-SAT | 4.40 | 12.81 | 0.99 | 0.32 | 28.78 | 0.49 x |

These five flew between 2015 and 2021, mostly with a quiet Sun, so the quiet column is the fair one to compare. It is still
short by up to five times. The satellites where V6's mass is closest (MinXSS-1, IceCube) are also closest on life, which points at mass
and the drag area of the deployed panels as the remaining causes.


## What V6 says fails, for satellites that worked

- **CSSWE**: Re-entry within five years of the mission's end (FCC): stays up 8.4 years after the mission: needs a way down
- **Dove (Flock-1)**: Caiman Imager: temperature range: the nominal 1.8 °C is outside its 10 to 30 °C
- **Dove (Flock-1)**: Volume: the parts fit with room to integrate: 124 % of the usable volume (> 70%)
- **GOMX-4B**: The orbit lasts the mission: about 1.0 years < 3: needs a higher orbit or propulsion
- **GOMX-4B**: Mantis: temperature range: the nominal -0.9 °C is outside its 10 to 30 °C
- **GOMX-4B**: Comet-1000: temperature range: the nominal -0.9 °C is outside its 5 to 60 °C

## What this shows

Fixed on 2026-12-01, found by this score:

- V6 gave all seven a thruster. None had one. It no longer adds a thruster unless the sentence asks for one or gives a mission length the orbit cannot meet.
- V6 put all seven in a sun-synchronous orbit. 'Deployed from the ISS' and a stated inclination are now read.
- Payload power and mass were read only next to the word 'payload'. 'A 2.5 W spectrometer' and 'a 1.25 kg particle detector' are now read.
- Arcsecond pointing was ignored. It now selects star-tracker class attitude control.
- A part with no published power was left out of the power budget without a visible flag. A new estimate adds it back at the catalog median.
- A crash in the fix loop when a slot had no ranked alternative.
- Orbit life is now also worked out for a quiet, a moderate and an active Sun, from the ECSS density table.

Still wrong, in order of size:

1. **Power use is about a quarter of what flew.** V6 adds up published typical power of the parts it picks. Flown satellites report 7 to 24 W on average. Heaters, transmit time, payloads that stay on and bus overhead are not in V6's sum. Solar panels are sized from that sum, so they come out at about half. Before the fixes the solar ratio looked better (0.91) only because the thruster nobody asked for added load.
2. **Mass is about 0.7 of flown for 3U and 0.25 to 0.3 for the 6U telescopes.** An unstated payload is a 0.5 kg placeholder. Harness, fasteners and bus structure beyond the frame are light in V6.
3. **Orbit life is shorter than flown.** The Builder's fixed-atmosphere estimate is 0.1 to 0.2 years at 400 km against 1 to 2.5 flown. With quiet-Sun densities V6 gets 0.4 to 0.9 years: closer, not there. See the orbit life table above.
4. **Fixed on 2026-12-10: a part as wide as the frame can now be placed.** Integrated attitude units and PC/104 boards get a notched outline that clears the rails, and thin boards join the card stack. An orbit estimated to last under 0.1 years, with no mission length asked for, is now a note and not a failure. Together these took 'fails although it flew' from 5 of 7 to 2 of 7.
5. **Battery is 1.4 times flown at the median,** and 2.9 times for the two satellites that flew a 14.8 Wh pack. The catalog's smallest ranked packs are larger.
6. **CSSWE fails the five-year re-entry rule.** That one is right for today: it flew in 2012 under the older 25-year rule.

Limits of this score: nine satellites, one source each (eoPortal), all 3U or 6U, seven of them United States missions, all launched 2012 to 2019.
For the first seven, the sentences were written by the same person who then fixed the reader, so those reader results are not an independent test.
The held-out pair is small. The next step is more satellites, written up by someone else.
