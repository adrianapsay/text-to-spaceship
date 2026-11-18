# The front page's custom-container run

The "Your own box" section of the front page shows `run-20261115-180434-4822`, brief
`custom-container-uav-avionics-bay` (`benchmarks/briefs/`), made on 2026-11-15. The brief describes the avionics bay
of a small survey UAV: a plain box 300 x 200 x 120 mm inside, a 3 mm gap between parts and a centre-of-mass box of
plus or minus 15 x 15 x 60 mm. The files here are copied unchanged from the run folder (which git ignores) by
`v4/site/tools/export_evidence.py`, and `summary.json` lists the figures the page quotes.

A layout that passes is certified for that plain box only. It is never a CubeSat certification: the CubeSat rules
(rails, end plate, CDS box) do not apply, and each check's sentence in `variant.json` says so. Conceptual design
only, not flight-qualified.

| On the page | Value | File and field |
|---|---|---|
| Inside size | 300 x 200 x 120 mm | `run.json` `envelope.container.inner_mm` |
| Certified for this box, 8 of 8 | 8 of 8 | `variants/v1-s1/variant.json` `checks_passed`, `checks_total` (v1-s1 is `run.json` `best_variant_id`) |
| All 6 variants certified for the box | | each `variant.json` `certified` |
| Every gap at least 3 mm | 3.002 mm smallest | each `variant.json` `metrics.min_clearance_mm` |

No check in this run is marked `applies: false`, because the brief gives a centre-of-mass box.
