# 2026-12-19: T2S against satellites that flew

One evening's work on branch `dadmehr_break`. Start with this page, then `LOG.md` for the order things happened in.
Every number has its data file here. Every figure is redrawn by `figures/make_figures.py` or
`flown_layouts/contact_sheet.py` from those files.

## The findings, each with its file

| Finding | File |
|---|---|
| On 12 never-seen flown CubeSats, design mass is a median 0.72 of flown (0.98 on the tuned 7) | `set2/RESULTS.md` |
| The bus weighs nearly the same in every design of one size; 17 of 21 payloads are placeholders | `MASS-BREAKDOWN.md` |
| No growth allowance is added; a flat factor fixes the median, not the spread | `MASS-GROWTH-HYPOTHESIS.md` |
| Attitude class matches on 5 of 17; star trackers are under-picked | `ATTITUDE.md` |
| Solar power and load come out at about half of flown (few satellites state them) | `POWER.md` |
| Two references for flown mass agree within 10 % on 8 of 18; a third source backs the one used | `second_source/RESULTS.md` |
| The reader lost payload mass or mission type on 4 of 12 new sentences | `READER-GAPS.md` |
| 20 of 21 real-mission sentences get a certified layout; 5 of eight 6U are under 100 Hz | `flown_layouts/RESULTS.md` |
| 21 sentences gave 18 distinct part lists | `flown_layouts/RESULTS.md` |
| The same sentence gives the same satellite on every run | `determinism/RESULTS.md` |

## Figures and pictures

| What | File |
|---|---|
| Design mass over flown mass, three sets | `figures/mass_against_flown.png` |
| Mass by subsystem with the flown mark | `figures/where_the_mass_goes.png` |
| Attitude class: flown against chosen | `figures/attitude_grid.png` |
| Every scored ratio by measure | `figures/ratios_by_measure.png` |
| 21 layouts on one sheet | `flown_layouts/flown_layouts_sheet.png` |
| The page: nine saved designs, three flown-sentence designs | `images/` |
| 18-second film of the page | `images/t2s_demo.mp4` |

## Elsewhere in the repository, made the same evening

| What | Where |
|---|---|
| Second flown set (12), and a third (10) that is sealed and not run | `v6/reference/flown_set2.json`, `flown_set3.json`, `FLOWN-SET3-SEALED.md` |
| The three-designer experiment, frozen, with the fixed picker's arm run | `v6/experiments/three_designers/` |
| Related work, 29 entries | `v6/docs/RELATED-WORK.md` |
| Paper drafts: abstract, outline, method | `v6/docs/paper/` |
| New open decisions for the team | `v6/docs/V7-OPEN.md` section 10 |
| Project site and portfolio page drafts | `v6/project-site/` |
| Tests on push (not yet run on GitHub) | `.github/workflows/tests.yml` |

## What was not done

- The agent arms of the experiment (they need sessions that have not seen the flown data).
- Any change to the picker, the reader, the mass model or the frame model. Everything above is measurement.
- The third set was not run.
- No source page was confirmed by eye. Values were read by a page-reading tool.
