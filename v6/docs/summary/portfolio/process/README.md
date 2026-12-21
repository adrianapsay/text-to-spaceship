# Process pictures

Eight pictures, light and dark, of how a sentence becomes a checked design.

- `pipeline`: sentence, requirements, pick parts, check, pack in 3D, result, with the loop back from a failed check
  to the parts and the catalogue feeding the picks.
- `loop`: the same as a ring: pick, check, swap, with the catalogue in the middle.
- `real_swaps`: every swap the tool made on the 12U technology demonstrator, in order: 47 tried, 2 kept. With and
  without words.

What the pictures must not be read as saying: the loop does **not** run until every check passes. It swaps a part when
a check rules it out and a compatible one exists, then stops. The 12U ends with 4 failing checks, and the result says
so. That is why the last box reads "Result, and what fails". Most of the 45 rejected swaps share one reason: a bare
daughterboard with no carrier board in the catalogue.

Numbers: `v6/site/designs/n4-techdemo.json` (fix log, checks, layouts) and `v6/library/library.json` (852 shapes).
