# Portfolio pictures for Text to Spaceship

28 JPG files, numbered in a suggested reading order. Pick 6 to 10 for the page. Captions are ready to paste.
Built by `make_graphics.py` and `assemble.py` in this folder from the repository's own data and the page itself.
Page pictures were taken of `v6/site` at 1600 x 900, twice the pixel density, on 2026-12-20.

## Suggested short set (8)

01 hero, 14 how it works, 04 the page, 05 vibration, 17 the 21 layouts, 18 the headline result, 20 why, 25 what is next.

## All pictures

| File | What it is | Caption |
|---|---|---|
| t2s_01_lineup | Hero. Five designs side by side | Five satellites, each designed from one sentence: two 3U, two 6U and a 12U. |
| t2s_02_front_page | The front page | The whole interface to start with: one box, one sentence. |
| t2s_03_page_6u_imager | Page for "Design a CubeSat that takes pictures of Earth." | Eight tiles along the bottom, one per check. Green passes, red fails, hollow means an estimate or no data. |
| t2s_04_page_12u | Page for a 12U with electric propulsion | A 12U technology demonstrator: 28 parts, and four checks that fail, shown as plainly as the ones that pass. |
| t2s_05_vibration | Vibration view, 6U laser communication satellite | The first vibration mode at 62 Hz. Under the 100 Hz guide, so the structure check fails. |
| t2s_06_stress | Stress view, same design | Stress in the frame under random vibration at qualification level, as a share of yield. |
| t2s_07_thermal_drawer | Thermal drawer open | Each stage opens as a drawer. Here: every part's working range against the hot and cold cases, and what would fix the one that fails. |
| t2s_08_requirements_drawer | Requirements drawer open | What the tool read from the sentence, and every value it assumed, labelled ASSUMED. |
| t2s_09_says_no_1u | "A 1U satellite carrying a 2 kg payload." | It says no when the answer is no. A 2 kg payload does not go in a 1U. |
| t2s_10_says_no_moon | "Send a CubeSat to the Moon to take pictures." | Out of scope, and the banner says so before showing anything. |
| t2s_11_render_3u | Close view, 3U | A 3U as a stack of boards and units on four rods, the way CubeSats are built. |
| t2s_12_render_12u | Close view, 12U | The 12U: payload in blue, propulsion in green, the board stack between them, reaction wheels below. |
| t2s_13_render_6u | Close view, 6U | A 6U hyperspectral imager with its two deployable solar panels. |
| t2s_14_pipeline | Diagram of the five steps | Read, pick, budget, pack, shake. A failed check sends the design back to pick another part. |
| t2s_15_versions | Version timeline | Seven versions in three months. Filled circles are the ones I led. |
| t2s_16_stack_change | Before and after the stack-on-rods change | Modelling the satellite the way it is really built took certified layouts from 6 of 11 test missions to 12 of 12. |
| t2s_17_layouts_21_flown | Contact sheet of 21 layouts | One sentence each for 21 CubeSats that flew. 20 layouts pass every layout check. |
| t2s_18_tuned_held_out | The headline result | Design mass against the real satellite: 0.98 on the seven I tuned on, 0.72 on twelve the tool had never seen. |
| t2s_19_mass_against_flown | Mass ratio per satellite | Every satellite, by set. The tuned ones sit on the line. The held-out ones do not. |
| t2s_20_where_the_mass_goes | Mass by subsystem | Why: the bus weighs the same whatever the mission. The black marks are the real satellites. |
| t2s_21_attitude_grid | Attitude control, flown against chosen | 11 of 17 flew a star tracker. The tool chose one on 5. |
| t2s_22_ratios_by_measure | Every scored ratio | Solar power and load come out near half of what flew, on the few satellites whose sources state them. |
| t2s_23_frequency_mass | First frequency against mass | Every 3U is stiff. Heavy 6U designs fall under 100 Hz, which points at the frame model, not the missions. |
| t2s_24_references_disagree | Two references for flown mass | Two public sources agree within 10 % on only 8 of 18 satellites. The answer key needs checking too. |
| t2s_25_experiment | The three-designer experiment | Next: the same 21 sentences for a rule-based picker, an AI agent with the checks, and an AI agent without. |
| t2s_26_flown_sentence_50hz | Page for the RainCube sentence | A real mission's sentence. The layout passes, the structure check does not: 50 Hz. |
| t2s_27_flown_sentence_not_certified | Page for the Dove sentence | The one flown-mission sentence with no certified layout. The picker chose a telescope bigger than the frame, and the page says so. |
| t2s_28_four_flown_layouts | Four flown-sentence layouts in a row | Four of the 21, close up. |

## Before publishing

- 16 uses "6 of 11" and "16 %" for V6. Those are from the V7 notes of 2026-12-10. Check them against `v6/docs/TESTS.md`.
- 24: the second reference was wrong on its two largest gaps (HaloSat, HARP). The caption's count is still right.
- 26 and 27 are 1440 pixels wide, the others 2000 or more.
- Names of real satellites appear in 17, 19, 20, 24, 26 and 27. Keep these pictures out of the blind copy for the experiment.
