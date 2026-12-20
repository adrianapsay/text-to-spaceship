# Work log, 2026-12-19 (Dadmehr's flight, about 16:45 to 21:45 PST)

Branch `dadmehr_break`, on top of `dadmehr_v7` (10f5e3d). Nothing here was pushed.
Times are the workspace clock. Every result in this folder has its data file beside it, so figures can be drawn from the files without rerunning.

| Time (PST) | What | Data |
|---|---|---|
| 16:43 | Started the packer run-to-run check: 13 saved CubeSat sentences, end to end without the structure check, under set orders 3 and 11 | `determinism/` |
| 16:45 | Second set of flown CubeSats written and committed BEFORE any of them was run: 12 satellites, 10 with a published mass, all from eoPortal pages read today | `v6/reference/flown_set2.json` |
| 16:46 | Fixed picker run on the second set, once, no code change: mass median 0.72 of flown, 4 of 10 within 30 %, attitude class right on 2 of 8 | `set2/RESULTS.md`, `set2/set2_table.csv`, `set2/flown_score.json` |
| 16:52 | Experiment machinery frozen: 21 shuffled sentences with neutral ids, prompts for the two agent designers, blind-copy tool (0 satellite names left in the copy, and it runs), fixed-picker arm run and scored for all 21 | `v6/experiments/three_designers/` |
| 16:53 | First figure: mass of the T2S design against flown, 19 satellites in three sets | `figures/mass_against_flown.png`, drawn by `figures/make_figures.py` from `three_designers/scores.csv` |
| 16:55 | Related work, first pass: 29 entries in five groups, each with what it did and how T2S differs | `v6/docs/RELATED-WORK.md` |
| 16:58 | Mass by subsystem for all 21: the bus without payload is nearly constant per size (3U median 2.59 kg, 6U median 4.47 kg), so the total follows a default payload | `MASS-BREAKDOWN.md`, `mass_breakdown.csv`, `figures/where_the_mass_goes.png` |
| 17:02 | Nine screenshots of the live page; project site draft built from them and the figures, private preview made | `images/page_*.png`, `v6/project-site/` |
| 17:05 | Demo clip filmed from the real page (18 s: type, cut, turn, vibration, thermal). Added to the project site. Portfolio page draft made | `images/t2s_demo.mp4`, `images/demo_clip_frames.jpg`, `v6/project-site/portfolio/` |
| 17:09 | Run-to-run check: 13 sentences x 2 hash seeds, all identical to each other and to the saved designs | determinism/RESULTS.md, determinism.csv |
| 17:09 | Tests-on-push workflow added (not yet run on GitHub); paper drafts | .github/workflows/tests.yml, v6/docs/paper/ |
| 17:09 | Attitude grid: 5 of 17 match; 11 of 17 flew a star tracker, T2S chose one on 5 | ATTITUDE.md, figures/attitude_grid.png |
| 17:11 | Second source for flown masses (Gunter's Space Page): headline holds (0.72 against 0.74); sources agree within 10 % on only 8 of 18 | second_source/RESULTS.md, masses.csv |
| 17:13 | Mass growth hypothesis: T2S sums part masses with no growth allowance; a flat factor moves the median, not the spread | MASS-GROWTH-HYPOTHESIS.md |
| 17:20 | Third flown set written and sealed (10 satellites, 9 with mass); not run | v6/reference/flown_set3.json, FLOWN-SET3-SEALED.md |
| 17:20 | Blind copy leak found and closed: the project site drafts (figures naming satellites and flown masses) were being copied; also checks set 3 names now | three_designers/blind_copy.py |
| 17:22 | Power against flown: solar median 0.55 (7), load 0.42 (3), battery 1.25 (11) | POWER.md, figures/ratios_by_measure.png |
| 17:22 | V4 fast suite on dadmehr_break: 469 pass, 25 skipped, 1 known failure (same as Dec 10); V6 tests 59 pass | /home/claude/v4suite_break.log |
| 17:37 | Hourly update 1 sent | |
| 18:36 | Full designs for the flown sentences: 18 of 21 finished, 17 certified, 13 with first frequency over 100 Hz; hourly update 2 sent | flown_layouts/flown_layouts.csv |
| 18:50 | All 21 flown sentences designed end to end: 20 certify, 16 over 100 Hz, 18 distinct part lists; contact sheet | flown_layouts/RESULTS.md, flown_layouts.csv, flown_layouts_sheet.png |
| 19:37 | Second full pass of the 21 flown sentences under another hash seed: 11 done, all identical so far; hourly update 3 sent | determinism/full_runs.csv |
| 20:30 | Second full pass finished: 21 of 21 identical in parts, layout and first frequency | determinism/RESULTS.md, full_runs.csv |
| 20:31 | Final V6 test run on the last commit; bundle built; servers stopped | /home/claude/dadmehr_break.bundle |
