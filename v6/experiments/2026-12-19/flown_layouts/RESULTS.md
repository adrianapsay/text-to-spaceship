# The 21 flown-mission sentences, designed end to end

Run 2026-12-19 on `dadmehr_break`, fixed picker, each sentence once: reader, parts, budgets, layout (6 tries each),
and the launch-load structure check. 97 minutes for all 21 on two cores, median 4.3 minutes each.
Data: `flown_layouts.csv`. Picture: `flown_layouts_sheet.png`. Scripts: `collect.py`, `contact_sheet.py`.

All 21 were already seen by the part picker today, so nothing here is a held-out result. It answers a different
question: given a real mission's sentence, does T2S produce a layout that passes its own checks?

| | 3U (13) | 6U (8) | All (21) |
|---|---|---|---|
| Layout passes all 7 layout checks | 12 | 8 | 20 |
| First vibration frequency over 100 Hz | 13 | 3 | 16 |
| First frequency, lowest to highest | 349 to 642 Hz | 50 to 117 Hz | |
| Volume used, median (range) | 39 % (30 to 61) | 35 % (17 to 65) | |
| Designed brackets that pass | | | 48 of 48 |
| No check fails at all | | | 11 |

What it shows:

1. **The layout step holds up on real mission sentences.** 20 of 21 certify.
2. **The one that does not is the picker's doing.** For the Dove sentence the picker chose an imager larger than a 3U
   ("The brief's packed parts take 3284 cm3, more than the 2927 cm3 of the whole 3U"). The page reports it plainly.
   The real satellite is nearly all telescope, in a custom structure.
3. **6U frames are soft.** 5 of 8 come out under 100 Hz, as low as 50 Hz. Every 3U is above 349 Hz. This is V7-OPEN
   section 5, now on real mission sentences. Flown 6U satellites passed vibration testing, so the frame model or the
   way the stack is tied to it is the suspect, not the missions.
4. **Different missions, the same satellite.** The 21 sentences gave 18 distinct part lists. Three pairs are
   identical part for part: HaloSat and ASTERIA, HARP and PICASSO, TROPICS and RAVAN. Each pair got the same
   placeholder payload. This is the constant bus of `../MASS-BREAKDOWN.md`, visible in the pictures.
5. **10 of 21 fail at least one check, though the real satellites flew.** A failing check on a mission that flew is
   either a wrong part choice or a check that is too strict. Each is listed in the designs' own pages.

Not checked here: whether any layout resembles the real satellite's layout. No source gives the real layouts in a
form that can be scored.

## A closer look at the soft 6U frames

| Sentence from | Design mass | First frequency |
|---|---|---|
| Dellingr | 4.6 kg | 111 Hz |
| CICERO-6 | 5.3 kg | 91 Hz |
| GOMX-4B | 6.0 kg | 117 Hz |
| HaloSat, ASTERIA | 6.8 kg | 99 Hz |
| TEMPEST-D | 6.8 kg | 104 Hz |
| CubeRRT | 8.2 kg | 72 Hz |
| RainCube | 11.1 kg | 50 Hz |

The heavier the 6U, the lower the frequency. For the RainCube sentence the first mode is sideways (the frame's y
axis) and carries 77 % of the mass, so it is the whole contents swinging together, not a loose panel. The model
holds the satellite at the ends of its four rails only. Some dispensers clamp a 6U along its length (tab-type
dispensers do), and a real 6U structure may tie the stack to the walls at more points. I did not check either
against a source tonight.

So two things to check before believing "fails": the boundary condition used for 6U, and how many points tie the
stack to the frame. Neither was changed here. This is evidence for V7-OPEN section 5.
