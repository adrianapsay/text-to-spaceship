# Recorded run fixture for the packer explorer and "How we got here"

Real answers from the V4 service for run `run-20261115-180419-57e7` (the certified 3U run of
`v4/fixtures/briefs/v4-demo-3u-small-modules.json`, the same run as `../steps-full/`), recorded on 2026-11-16 from a copy
of its folder in a scratch data folder; the owner's data folder was only read.

On that copy one layout was added with `generate_variants` (packers `["V9"]`, seeds 1, budget 2,000), so the run has the
Builder and Search layouts (three tries each, as the run first made them) and one Trade-off layout, `v9-s1`, which
the certifier certified (9 of 9 checks, 2,000 evaluations, 3.7 s of packing, 12 recorded improvements). Nothing here
was edited by hand.

| File | What it is |
|---|---|
| `get_run.json` | `get_run` for the run |
| `compare.json` | `compare_variants` for the run (the seven layouts, ranked) |
| `list_packers.json` | `list_packers` with the run (detail full, what the browser reads) |
| `variants.json` | `get_variant` for every layout, in ranked order |
| `steps.json` | `get_steps` (detail full) for `v1-s1`, `v4-s1` and `v9-s1`, by variant id |

Made from `backend/` with `docs/agent/evidence/packers/fixture.py` (it refuses to write a file that contains a home
path):

```
T2S_V4_DATA=<copy of the data folder> PYTHONPATH=../v4/server:..:src python ../docs/agent/evidence/packers/fixture.py \
    run-20261115-180419-57e7 ../v4/frontend/src/test-data/packers v1-s1 v4-s1 v9-s1
```

On 2026-11-16 (packer guidance) `list_packers.json` had its run-independent text refreshed from the service, by script,
when the default pair's reason was rewritten in plain words with the numbers one click away: `default_reason` and the
four packer-benchmark sentences that said "IQR". Everything from the run itself is as recorded.

Concept-level layouts, not flight-qualified.
