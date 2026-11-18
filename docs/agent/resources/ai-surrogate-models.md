# AI surrogate models

## 1. What it is
A surrogate model is an ML model trained on inputs and outputs of an expensive simulation (CFD, FEA) so it can predict results in milliseconds. It is used to screen many design variants quickly, with the real solver kept for finalists and for checking the surrogate. The advisor's post says CFD models were trained with AI and the idea probably carries over to other analyses (unverified, from the resources file). Classmates' notes say Claude configured it over MCP and picked models on held-out data (unverified).

**Sources read vs. not opened**
- Not opened: LinkedIn post (LinkedIn link, not published). Plain curl returned HTTP 200 after a redirect to a linkedin.com post URL whose slug names "namwoo-kang", "aslanx" and "narnialabs". I did not read the post body (login wall, and I did not push further), so I cannot confirm what it says or that it is the advisor's post.
- Read: `docs/third-brain-resources.md` section 9, the plan's Phase 3 and Phase 6, and the Context section.
- Everything below about surrogates in general is public knowledge, not from the post (unverified for this source).

## 2. Ideas T2S should use
1. **Log every solver run now (Phase 6).** V2's CalculiX/NGSolve and BESO runs should write one structured record each: geometry ref and hash, material, loads, boundary conditions, mesh settings, outputs (max stress, displacement, safety factor), solver, runtime. Use JSONL or SQLite with a schema README and an export script. No data, no surrogate later.
2. **Do not build the surrogate in this run.** The plan agrees. Deliver the dataset and a stub interface only.
3. **Screen, then certify.** If a surrogate ever exists, it only ranks variants (brackets, layouts). Any "certified" result still comes from the real solver or checker. This matches the core rule: the LLM proposes, deterministic code certifies. A surrogate is a fast proposer, never a certifier.
4. **Uncertainty gate with solver fallback.** Report a prediction plus an uncertainty or distance-to-training-data. Below a confidence threshold, call the real FEA automatically, and say which path produced each number on screen.
5. **Held-out validation as a visible metric.** Keep a held-out split from day one (split by geometry family, not random rows, to avoid leakage). Show error (MAE, max error, R2) in units on the results panel and in the build log. The agent picks models by held-out error only.
6. **Same API for agent and UI.** Expose `fea_runs list/export` in the CLI and MCP (Phase 3c), so an agent can pull the training set and later call `predict`. Failures should come back structured, for example `{status: "low_confidence", fallback: "fea"}`.
7. **Variants screening (Phase 3d).** The "many candidates" view could show cheap surrogate scores for hundreds of variants and mark FEA-verified ones differently. Do this only after the dataset exists.
8. **Dataset reuse across the benchmark.** Daniel's ~46,700 packings are labeled data too. A learned "will this part set pack" predictor is a conceivable future surrogate, but part order barely matters per his finding, so low value. Note it, do not build it.

## 3. Things to avoid
- Training or tuning a surrogate overnight on a tiny FEA set. Brackets from a handful of runs would overfit and give false confidence.
- Showing a surrogate number as if it were solver output, or marking a design certified from a prediction.
- Random train/test splits that leak near-identical geometries.
- Logging without a schema version, units, or solver version. Unusable later.
- Citing the LinkedIn post's claims as fact. They are unverified here.
- Using surrogates for packing. The exact packer and certifier already run fast and have a proof.

## 4. Phases affected
- **Phase 6 (primary):** FEA/BESO run logging, schema, export script.
- **Phase 3c:** CLI/MCP commands for run export, later predict, with structured low-confidence errors.
- **Phase 3a/3d (minor):** spec notes the future screened-variants view and the "predicted vs. verified" status label (Honest status, principle 8).
- **Phase 4 (minor):** build log can include a "solver vs. surrogate" line per step.
- **Phase 0:** this note. Phases 1, 2, 3b, 3e, 3f, 5, 7 are not affected.
