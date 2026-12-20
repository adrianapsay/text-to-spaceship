# Draft outline for an ASME IDETC-CIE 2027 paper

Status: draft of 2026-12-19. The conference is 1 to 4 August 2027 in Philadelphia. A deadline tracker lists 22 February
2027 for paper submission: confirm on ASME's call for papers, and pick the track (Computers and Information in
Engineering, or Design Automation) with the advisor. The advising lab has published at IDETC on designers working with
generative AI in 2024 and 2025, so this is its home venue.

## The claim, in one sentence

When a language-model agent designs a system with a fixed set of engineering checks to call, how does its design
compare with a rule-based picker using the same checks, and with an agent using none, when all three are scored against
systems that were actually built and flown?

## Why a design-research audience would care

- Most evaluations of generative design tools score geometry or ask a simulator. Almost none score against fielded
  hardware. (Related work, groups A and B in `v6/docs/RELATED-WORK.md`.)
- It separates two things that are usually mixed: what the model contributes and what the tools contribute.
- It gives a reusable protocol: customer-level sentences, a blind copy of the tool, held-out sets frozen before
  running, every run reported.

## Sections

1. **Introduction.** The evaluation gap for generated designs. The CubeSat as a test case: standard sizes, public
   catalogs, hundreds flown, published masses.
2. **Related work.** Language models for design; AI for space mission design; automated satellite design and layout;
   people designing with AI.
3. **The tool.** Reader, picker with fix loop, budgets, stack-of-slices layout, structure check, labels. The tool
   interface for agents. One figure of the page.
4. **Method.** The 21 satellites and their sources. How sentences were written. The three designers. Blindness
   (`blind_copy.py`, fresh sessions, no web). Measures. What was frozen and when.
5. **Results.** (a) Fixed picker against flown: done. (b) Agent with tools and agent alone: to be run. (c) Mass by
   subsystem: done. (d) Run-to-run spread for the agents.
6. **Discussion.** Tuned set against held-out set as a caution for the field. Where the checks changed the agent's
   design and where they did not. What a designer should trust.
7. **Limits.** Small sample, one domain, one model family, single-source flown values, survivors only.
8. **Conclusion and release.**

## Figures that exist today

| Figure | File |
|---|---|
| Design mass over flown mass, three sets | `v6/experiments/2026-12-19/figures/mass_against_flown.png` |
| Mass by subsystem with the flown mark | `v6/experiments/2026-12-19/figures/where_the_mass_goes.png` |
| The page for one design | `v6/experiments/2026-12-19/images/page_n4.png` and others |
| Demo film | `v6/experiments/2026-12-19/images/t2s_demo.mp4` |

## Figures still to make

- The same dot plot with three marks per satellite (A, B, C) once the agents are run.
- Attitude class: flown against chosen, as a small grid.
- What the agent changed from the draft part list, by subsystem, and which changes its checks rejected.

## The schedule this needs

| By | What |
|---|---|
| Dec 28 | Advisor says yes or no to a paper, and who leads |
| Jan 11 | Agents B and C run, scored, second scorer confirms |
| Jan 25 | Sections 3 to 5 drafted with final figures |
| Feb 8 | Full draft to advisor and team |
| Feb 22 | Submit, if the tracker's date is right |

If the experiment slips past Jan 18, send the Small Satellite Conference abstract instead (2 February) with the
fixed-picker result alone, and aim the full paper at a journal or the next conference.
