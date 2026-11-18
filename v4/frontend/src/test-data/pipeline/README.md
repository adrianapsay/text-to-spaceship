`wildfire-6u.json` is `get_pipeline` on the committed 6U wildfire run (`v4/fixtures/steps-6u-wildfire`), written by
the service on 2026-11-17. The live view's mock (`?mock`) and the pipeline tests read it. Regenerate it with the
service when the pipeline's wording changes.

`mock-3u.json` is `get_pipeline` on the run the live view's `?mock` replays (`run-20261115-180419-57e7`, the 3U small
modules demo), read from a copy of that run's records on 2026-11-17, so the mock shows that run's real pipeline.
