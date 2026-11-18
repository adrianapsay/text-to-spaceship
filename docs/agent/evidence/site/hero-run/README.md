# The front page's hero run

Every number in the front page's hero, its "How it works" pictures and its variant band comes from one V4 run:
`run-20261115-180419-57e7`, brief `v4-demo-3u-small-modules` (the file is `v4/fixtures/briefs/`), made on
2026-11-15 with a budget of 2,000 evaluations per search. The run folder itself lives under `v4/data/`, which git
ignores, so the files that back the page are copied here unchanged by `v4/site/tools/export_evidence.py`, plus
`summary.json`, which lists the quoted figures from those files.

The brief is a demonstration. Its notes say it leaves out power on purpose, because every power board in the
catalog is a 96 x 90 mm PC/104 board that V3's frame model cannot mount flat in a 3U. Conceptual design only, not
flight-qualified.

## Where each number on the page comes from

| On the page | Value | File and field |
|---|---|---|
| Total mass | 1.20 kg | `variants/v4-s1/variant.json` `metrics.mass_kg` 1.2015, which includes the frame (`mass_frame_kg` 0.394) and the external antenna (`mass_external_kg` 0.09) |
| Certified, 9 of 9 checks | 9 of 9 | `variants/v4-s1/variant.json` `checks_passed`, `checks_total`, `certified` |
| Centre of mass off centre | 15.1 mm (v4-s1), 14.1 (v4-s2), 14.3 (v4-s3), 59.4 (V1) | each `variant.json` `metrics.com_offset_mm`, the packed parts only, as the certifier measures it |
| Smallest gap | 2.20 mm | `variants/v4-s1/variant.json` `metrics.min_clearance_mm` 2.202, the brief asks for 2.0 |
| 6 variants, 3 certified | | `run.json` `verdict` and each `variant.json` `certified` |
| v4-s1 leads | | `run.json` `best_variant_id`. The three V4 layouts tie on fill (24.6 %), and a tie goes by variant id |
| About 2,000 candidate layouts per search | 2,000 (V4), 2,016 (V1) | each `variant.json` `evals_used`. One evaluation decodes one candidate part order into a layout of boxes and scores it |
| V1 fails 4 checks, 5 of 9 pass | | `variants/v1-s*/variant.json` `checks`: `all_parts_placed` and `layout_validated` (the Gecko camera could not be placed), `com_offset_max_mm` (59.4 mm, limit 40) and `engineering_violations` (35.9 mm off centre along y, so 15.9 mm outside the CDS box of plus or minus 20 mm) |
| All three V1 seeds end on the same layout | | the three `variants/v1-s*/variant.json` have the same placements. Their searches differ (7, 5 and 5 improvements in `steps.json`) |
| Brief limits | 3U, 3.00 kg, 40 mm, 2.0 mm | `brief.json` `form_factor` and `constraints` |

The pictures are rendered from this run by `v4/site/tools/render.mjs` after `export_scene.py`, which places each part
as the certifier does and stops if any part misses its recorded box by more than 0.01 mm. They are simplified: the
frame is drawn as rails and end rings, and each catalog part as a box of its published size.
