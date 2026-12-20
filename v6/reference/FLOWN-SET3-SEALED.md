# Third set of flown CubeSats: sealed, not run

Written 2026-12-19. Ten CubeSats that reached orbit, none used before. 9 have a published mass, 8 have a stated
attitude class. All values are from the eoPortal page named in each record, read on 2026-12-19 by a page-reading
tool; unstated values are null. Confirm each quote by eye before publishing.

**Nobody has run T2S on these sentences.** That is the point. The first 21 are all seen now. This set exists so that
the next change to the mass model, the attitude rule or the reader can be scored once on satellites the change was
not fitted to.

Rules:

1. Do not run any of these until a change is finished and committed.
2. Run all ten once: `python v6/tools/score_flown.py <out.json> v6/reference/flown_set3.json` (from `backend`, with
   the usual environment).
3. Report every number, including the bad ones. After that, these are seen too.

How they were chosen: every 3U or 6U CubeSat in low Earth orbit whose eoPortal page loaded today and stated a size,
out of 21 pages tried. Not chosen for being easy or hard. Ten pages came back empty, and SOAR was left out
because its page states neither mass nor orbit.

Known weak points: four are student satellites, three use magnets only for attitude control (the earlier sets had
none), and BeaverCube's mass is a pre-launch estimate.
