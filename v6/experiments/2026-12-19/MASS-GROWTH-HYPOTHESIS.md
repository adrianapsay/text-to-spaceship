# Why the designs come out light: a hypothesis to test on new satellites

2026-12-19. Not a fix. Nothing in the code changed.

## What T2S's mass is

A sum of the catalog masses of the chosen parts, plus a small amount the total adds beyond the listed parts (0.11 to
0.56 kg across the 21 designs). There is no growth allowance on it.

## What a flown mass is

The weight of the finished satellite: parts, harness, fasteners, brackets, thermal hardware, coatings, and everything
that grew between the first part list and the launch.

## What practice says

Spacecraft mass budgets separate the current best estimate from a mass growth allowance that depends on design
maturity, and often add a system margin on top. The standard for this is ANSI/AIAA S-120A-2015 (Mass Properties
Control for Space Systems). I did not read the standard itself today. A student CubeSat project's budget that cites it
lists 25 to 35 % at the conceptual stage, and a mission study using European practice adds 5 to 20 % per item plus a
20 % system margin. Check the standard's own table before quoting a number.

Sources: NASA NESC mass growth study (ntrs.nasa.gov/api/citations/20205003211), which recommends requiring S-120A;
the UniSat 3U mass budget (root3315.github.io/unisat/budgets/mass_budget.html); a mission study with per-item and
system margins (arxiv.org/abs/1502.01846).

## What the numbers do with a flat factor (for illustration only)

| Factor on T2S mass | Never seen: median, within 30 % | Tuned seven: median, within 30 % |
|---|---|---|
| 1.00 (today) | 0.72, 4 of 12 | 0.98, 6 of 7 |
| 1.25 | 0.90, 4 of 12 | 1.22, 5 of 7 |
| 1.30 | 0.93, 5 of 12 | 1.27, 4 of 7 |
| 1.39 | 1.00, 7 of 12 | 1.36, 3 of 7 |

Reading:

1. A factor moves the median and barely moves the count within 30 %. The spread is the larger problem, and a
   factor cannot fix spread. That points back at the constant bus and the placeholder payloads.
2. The tuned seven would be 22 to 36 % heavy with the factor. So the tuning of Dec 9 had already absorbed the missing
   growth for those seven, through payload defaults. That is what fitting to a small set looks like.
3. Any factor chosen from this table is fitted to satellites already seen. It would have to be fixed first and then
   scored on a third set.

## A note on the count

"Within 30 %" in the scorer rounds each ratio to two places first. GOMX-3 is 1.303, so it counts as within and the
never-seen count is 5 of 12 in the scorer and 4 of 12 unrounded. The scorer is frozen for the experiment, so the
reported number stays 5 of 12 with this note beside it.

## The better design, if the team agrees (a V7 decision, not made here)

Show two masses: "parts" (what T2S sums today) and "expected at launch" (parts plus harness plus a stated growth
allowance), each labelled, with the allowance one click away and its source cited. Simple, standard, and honest.
