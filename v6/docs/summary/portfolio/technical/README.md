# Technical pictures

50 JPG files, `t2s_tech_01` to `t2s_tech_50`: heat, vibration, fit, cabling, budgets and margins.

| Files | What | Real or drawn for clarity |
|---|---|---|
| 01 to 04 | Heat: each part coloured by how much temperature margin it has | Real margins from each part's published range and the design's hot and cold cases |
| 05 to 07 | Vibration: the design with ghost copies along its first mode's main direction | Direction and frequency are real. The size of the motion is drawn far larger than life |
| 08 to 10 | Fit: blue shells around each part | Shells are 5 mm, larger than the real 1.2 to 2.2 mm clearances, so they can be seen |
| 11 to 13 | Cabling: the routed cables, each named with its length | Real routes, lengths and ends |
| 14, 15 | Fit: the layout going in, six steps | Real positions; the order is bottom of the stack first, not the tool's own insertion order |
| 16 to 18 | Three views (front, side, top) of 12U, 6U, 3U | Real |
| 19 to 41 | Charts: power, mass, thermal, random vibration, fastener margins, interface matrix (three designs), harness lengths, two bracket stress maps, balance, layouts compared, three "show the working" cards | Real, from each design's saved data |
| 42 to 50 | Finite element results as the page draws them: modes, static loads, frame stress, balance | Real results, screenshots of the page |

`make_technical.py` draws the charts. The renders come from `../art/art.html` (styles `thermal`, `shake`, `shells`,
option `cablelabels=1`, `upto=N`).
