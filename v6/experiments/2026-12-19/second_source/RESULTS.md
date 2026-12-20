# A second source for the flown masses

2026-12-19. Every flown mass so far came from one eoPortal page. This checks each against Gunter's Space Page
(space.skyrocket.de), the mass field of each satellite's table. Data and links: `masses.csv`.

How it was read: by a page-reading tool that returns the table's mass value, not by a person looking at the page.
Two values came back with a stray sign in front. Before any of this goes in a paper, open the 21 links and confirm.

## What it shows

| | First source (eoPortal) | Second source (Gunter's) |
|---|---|---|
| Tuned seven: median design mass over flown | 0.98, 6 of 7 within 30 % | 1.00, 6 of 7 |
| Never seen: median | 0.72 (12 satellites), 5 of 12 within 30 % | 0.74 (12 satellites), 7 of 12 |
| Never seen, the 11 with a mass in both | 0.65, 4 of 11 | 0.74, 6 of 11 |

1. **The headline holds.** T2S comes out light on satellites it was not tuned on, by about a quarter, with either
   source.
2. **The sources disagree with each other more than expected.** Of 18 satellites with a mass in both, 8 agree within
   10 %. The largest gaps: HaloSat 12 kg against 6, HARP 6 against 4, GOMX-3 3 against 4, OPS-SAT 5.4 against 7,
   GOMX-4B 8 against 6, MiRaTA 4.5 against 5.5.
3. **So "within 30 % of flown" is a soft measure.** When the two references differ by 25 % or more on 5 of 18, a single
   satellite's ratio means little. The median over a set is the number to report, with both sources shown.

## What to do about it

- For the paper, report both columns and say which source each mass came from.
- For the six with large gaps, find a third source (the mission's own paper or the launch provider's manifest).
- Do not change `flown.json` from this check alone: the first source's value stays until a person confirms the page.

## Third source for the largest gaps (added the same evening)

| Satellite | eoPortal | Gunter's | Third source | Verdict |
|---|---|---|---|---|
| HaloSat | 12 kg | 6 kg | "HaloSat is a 12.0 kg CubeSat", the mission team's instrument paper (NASA NTRS 20200003053) | eoPortal is right |
| HARP | 6 kg | 4 kg | "with a mass of 6 kilograms", Utah State University's end-of-mission release (the bus builder) | eoPortal is right |
| OPS-SAT | 5.4 kg | 7 kg | Wikipedia's infobox says 7 kg launch mass | not settled |

So the second reference was wrong on the two largest gaps, and both errors made T2S look better. With those two put
right, the second-reference medians are 0.97 (tuned seven, 5 of 7 within 30 %) and 0.74 (never seen, 6 of 12).
GOMX-3, GOMX-4B and MiRaTA still need a third source. The first source's values stay in `flown.json`.

Lesson for the paper: prefer the mission team's own paper for mass, and say so in the method.
