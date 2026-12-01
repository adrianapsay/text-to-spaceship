# V6 against satellites that flew

Nine CubeSats with public data: seven used to find and fix faults, and two added afterwards as a check on those fixes (the held-out pair).

For each, a plain sentence a person asking for that mission could write is given to V6,
and V6's design is compared with what flew. Nothing is packed: this scores the reader, the part picker and the budgets.
Data and sources: `v6/reference/flown.json`. Run: `python v6/tools/score_flown.py v6/docs`, then `python v6/tools/flown_report.py`.

A ratio is V6 divided by flown. 1.00 is a match. A value the source does not state is not scored.

## Summary, before and after the fixes of 2026-12-01

| Measure | Before | After |
|---|---|---|
| Thruster: same as flown (none of the seven had one) | 0 of 7 | 7 of 7 |
| Orbit inclination within 5 degrees | 0 of 7 | 7 of 7 |
| Attitude control of the same class | 2 of 7 | 3 of 7 |
| Solar panels deployable or not, same as flown | 6 of 7 | 6 of 7 |
| V6 says it fails, although it flew | 7 of 7 | 5 of 7 |
| Mass: median ratio | 0.77 (7 scored) | 0.69 (7 scored) |
| Battery: median ratio | 1.43 (5 scored) | 1.43 (5 scored) |
| Solar power: median ratio | 0.91 (4 scored) | 0.46 (4 scored) |
| Average power use: median ratio | 0.16 (2 scored) | 0.28 (2 scored) |

## Each satellite, after the fixes

| Satellite | Size | Mass flown, V6 | Battery flown, V6 | Power use flown, V6 | Attitude flown, V6 | V6 failing checks |
|---|---|---|---|---|---|---|
| [MinXSS-1](https://www.eoportal.org/satellite-missions/minxss) | 3U | 4, 2.77 kg | 14.8, 43 Wh | 7.3, 2.63 W | three-axis, star tracker, three-axis, star tracker | 1 |
| [ASTERIA](https://directory.eoportal.org/satellite-missions/asteria) | 6U | 10.2, 2.87 kg | 52.7, 30 Wh | not stated, 3.02 W | three-axis, star tracker, three-axis, star tracker | 1 |
| [RainCube](https://www.eoportal.org/satellite-missions/raincube) | 6U | 12, 7.92 kg | 70, 100 Wh | not stated, 7 W | three-axis, star tracker, three-axis, wheels | 0 |
| [CSSWE](https://eoportal.org/satellite-missions/csswe) | 3U | 3.5, 2.94 kg | 14.8, 43 Wh | not stated, 1.93 W | passive magnets, magnetorquers only | 1 |
| [Dove (Flock-1)](https://www.eoportal.org/satellite-missions/planet) | 3U | 5, 3.83 kg | not stated, 43 Wh | not stated, 1.7 W | three-axis, wheels, three-axis, star tracker | 4 |
| [IceCube](https://www.eoportal.org/satellite-missions/icecube) | 3U | 4, 3.74 kg | 40, 43 Wh | 24, 4.5 W | three-axis, star tracker, three-axis, wheels | 0 |
| [HaloSat](https://eoportal.org/satellite-missions/halosat) | 6U | 12, 2.87 kg | not stated, 30 Wh | not stated, 3.02 W | three-axis, star tracker, three-axis, star tracker | 1 |
| [GOMX-4B](https://directory.eoportal.org/satellite-missions/gomx-4) | 6U | 8, 3.58 kg | not stated, 100 Wh | not stated, 1.83 W | three-axis, star tracker, three-axis, wheels | 2 |
| [OPS-SAT](https://www.eoportal.org/satellite-missions/ops-sat) | 3U | 5.4, 2.43 kg | not stated, 43 Wh | not stated, 1.77 W | three-axis, star tracker, three-axis, wheels | 0 |

## The held-out pair

GOMX-4B and OPS-SAT were added after the fixes. Their sentences were written before V6 was run on them.
One change was made after seeing their first result: a named camera now has to match the kind asked for (GOMX-4B asked for a hyperspectral camera and got a plain one).
The numbers below are after that change. It moved GOMX-4B's mass ratio from 0.32 to 0.39 and added one failing check; nothing else in the table moved.

| Measure | Result |
|---|---|
| Thruster as flown | 1 of 1 scored |
| Orbit inclination within 5 degrees | 2 of 2 |
| Attitude control of the same class | 0 of 2 |
| Mass: median ratio | 0.45 |
| V6 says it fails, although it flew | 1 of 2 |
| Flown orbit life inside V6's quiet-to-active range | 1 of 1 scored |

The reader fixes held (orbit and thruster right on both). Mass and attitude control did not: V6 came out at 0.3 to 0.45 of the flown mass,
and gave neither the star tracker both flew. That matches what the first seven show.


## Orbit life

The Builder's own estimate uses one fixed atmosphere and comes out at 0.06 of the flown life at the median (5 scored).
V6 now repeats the sum with the ECSS-E-ST-10-04C densities for a quiet, a moderate and an active Sun.
The flown life falls inside V6's quiet-to-active range for 0 of 5.

Allowing the mass to be anywhere from what V6 counted up to the size's limit, the flown life is inside the range for 2 of 5.

| Satellite | Flown, years | V6 quiet Sun | V6 moderate | V6 active | V6 quiet Sun at the mass limit | V6 mass over flown |
|---|---|---|---|---|---|---|
| MinXSS-1 | 0.97 | 0.93 | 0.13 | 0.06 | 2.00 | 0.69 x |
| ASTERIA | 2.00 | 0.44 | 0.06 | 0.03 | 1.86 | 0.28 x |
| RainCube | 2.45 | 0.82 | 0.11 | 0.05 | 1.24 | 0.66 x |
| IceCube | 1.30 | 0.89 | 0.12 | 0.05 | 1.42 | 0.93 x |
| HaloSat | 2.48 | 0.44 | 0.06 | 0.03 | 1.86 | 0.24 x |
| OPS-SAT | 4.40 | 11.66 | 0.90 | 0.29 | 28.78 | 0.45 x |

These five flew between 2015 and 2021, mostly with a quiet Sun, so the quiet column is the fair one to compare. It is still
short by up to five times. The satellites where V6's mass is closest (MinXSS-1, IceCube) are also closest on life, which points at mass
and the drag area of the deployed panels as the remaining causes.


## What V6 says fails, for satellites that worked

- **MinXSS-1**: MAI-400: optimiser packing model: 100 × 100 × 51.6 mm is not smaller than the 3U rail envelope (100 × 100 × 340.5 mm): the optimiser keeps every part strictly inside it, so it cannot place this one
- **ASTERIA**: The orbit lasts the mission: about 0.1 years < 0.1: needs a higher orbit or propulsion
- **CSSWE**: Re-entry within five years of the mission's end (FCC): stays up 7.8 years after the mission: needs a way down
- **Dove (Flock-1)**: Caiman Imager: optimiser packing model: 100 × 100 × 250 mm is not smaller than the 3U rail envelope (100 × 100 × 340.5 mm): the optimiser keeps every part strictly inside it, so it cannot place this one
- **Dove (Flock-1)**: MAI-400: optimiser packing model: 100 × 100 × 51.6 mm is not smaller than the 3U rail envelope (100 × 100 × 340.5 mm): the optimiser keeps every part strictly inside it, so it cannot place this one
- **Dove (Flock-1)**: Caiman Imager: temperature range: the nominal 0.9 °C is outside its 10 to 30 °C
- **Dove (Flock-1)**: Volume: the parts fit with room to integrate: 112 % of the usable volume (> 70%)
- **HaloSat**: The orbit lasts the mission: about 0.1 years < 0.1: needs a higher orbit or propulsion
- **GOMX-4B**: The orbit lasts the mission: about 1.2 years < 3: needs a higher orbit or propulsion
- **GOMX-4B**: Mantis: temperature range: the nominal -1.3 °C is outside its 10 to 30 °C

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
4. **The packer cannot place a part as wide as the frame.** Integrated attitude units (Blue Canyon XACT, MAI-400) are 100 mm wide by design and four of the seven flew one. V6 reports them as not fitting.
5. **Battery is 1.4 times flown at the median,** and 2.9 times for the two satellites that flew a 14.8 Wh pack. The catalog's smallest ranked packs are larger.
6. **CSSWE fails the five-year re-entry rule.** That one is right for today: it flew in 2012 under the older 25-year rule.

Limits of this score: nine satellites, one source each (eoPortal), all 3U or 6U, seven of them United States missions, all launched 2012 to 2019.
For the first seven, the sentences were written by the same person who then fixed the reader, so those reader results are not an independent test.
The held-out pair is small. The next step is more satellites, written up by someone else.
