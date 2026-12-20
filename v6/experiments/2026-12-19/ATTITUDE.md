# Attitude control: what flew against what T2S chose

Fixed picker, all 21 sentences, 17 with a class stated by the source. Figure: `figures/attitude_grid.png`. Data:
`../three_designers/scores.json`.

- 5 of 17 match (3 of 7 on the tuned set, 2 of 10 on the never-seen ones).
- 11 of the 17 that flew carried wheels and a star tracker. T2S chose a star tracker on 5, and on only 3 of those 11.
- The commonest miss (7 of 17): the satellite flew a star tracker and T2S chose wheels without one.
- The one passive satellite (CSSWE, a magnet and hysteresis rods) got wheels: T2S has no passive class to choose.

Reading: the picker adds a star tracker only when the sentence asks for fine pointing. Real 3U and 6U science and
demonstration satellites carry one far more often than their one-line mission statement would suggest, usually because
the integrated attitude unit they bought includes it.

This is a hypothesis, not a fix. All 21 satellites are now seen, so a changed rule has to be tested on a new set.
It is listed in `v6/docs/V7-OPEN.md` terms as: "should a 3U or larger with wheels get a star tracker by default?"
