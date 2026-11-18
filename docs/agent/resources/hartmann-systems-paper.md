# Hartmann, "The Systems Paper is Dead. Long Live the Systems Paper." (arXiv 2608.25219)

## 1. What it is
A UIST 2026 vision essay by Bjorn Hartmann (UC Berkeley EECS). It has no experiments or numbers. It argues that once coding agents make a working prototype a matter of days, "we built it and it works" is no longer a contribution. It proposes three directions: build multiples, ask more of evaluation, and develop methods for software that keeps evolving during a study.

Sources read: https://arxiv.org/html/2608.25219 (full text, via WebFetch summary). Not separately opened: the abs page https://arxiv.org/abs/2608.25219 (same paper). Nothing here relies on the resources file alone, except the the advisor/T2S mapping, which is from docs/third-brain-resources.md section 4.

## 2. Specific ideas T2S should use
1. **Multiples as the default product behaviour (section 2.1).** The paper asks for families of related systems compared empirically, "instead of defending the one configuration we happened to implement". In T2S: every brief yields a set of candidate layouts (packers x seeds x form factors 3U/6U/12U), and the default V4 view compares them (fill, mass, CoM margin). Plan principle 4 and 3e item 3.
2. **Multiples across the research itself.** The nesting bench (17 packers, ~46,700 packings) and V1/V2/V3 are already a family. Phase 1/2 should vary model x checker feedback x part set, and report tradeoffs (certified rate per dollar), not polish one pipeline.
3. **Multiples of the agent interface.** Plan 3c item 7: compare 2-3 CLI/MCP designs (coarse vs. fine tools; plain vs. structured errors) on the same briefs and model. This is the paper's "sensitivity analysis across design families", already done for prompts and models.
4. **Evaluation is the bottleneck, so automate it.** The paper warns evaluation effort becomes the limit unless it can be automated. T2S has this: deterministic checks and the independent layout certifier. Keep one entry point (shared API) so benchmark runs cost nothing extra, and log cost and time per run.
5. **Discovery-oriented evaluation (section 2.2, "hourglass").** Do not only report pass rates. For each failed brief, categorise why (interference, mass, CoM, missing subsystem, bad catalog pick) and write up what the failures teach. Phase 1/2 reports need a "what surprised us" section, plus the existing finding that part order barely matters.
6. **Contribution framing.** If a paper or the final report is written, the contribution is the comparisons and the certification method (LLM proposes, engine certifies), not the app. State this in the morning report and V4 spec.
7. **Meta-property evaluation.** The paper asks how to evaluate the generator rather than each output. For T2S: report distributions (certified rate, check-failure mix, repeat-run variance on the same brief), not single showcase runs. Store run events so Phase 4 build logs and Phase 6 FEA logs can be aggregated.
8. **Replicability of generated artifacts.** The paper names it as an open problem. T2S: record model, prompt version, seed, catalog version and engine commit in every run record, so any layout can be regenerated or at least audited.
9. **Hardware caveat as an honesty label.** The paper says hardware stays hard to build. Support plan principle 8: label every output concept-level, not flight hardware, with a visible "not checked yet" list.

## 3. Things to avoid
- Treating one polished pipeline or one demo run as the result. Always show the spread across variants.
- Intensive-margin work (the paper's "exhausting everyone"): more tabs, more features, same layout of process. Prefer new kinds of capability (variants, certification, run stories).
- Comparing only against weak baselines. If we compare, keep strong ones (largest-first packer, V3 certified rate).
- Citing the paper for numbers or methods. It has none; it is an argument, so do not invent metrics "from Hartmann".
- Live-regenerating the interface during a user study: the paper itself lists consent, analysis and replicability as unsolved. Out of scope for the overnight run.
- Over-reading the paper's software focus: it says nothing specific about CAD, packing or spacecraft.

## 4. Plan phases affected
- Phase 0: record this note; inventory what already counts as a "multiple" (bench, V1-V3).
- Phase 1: report distributions and failure categories, not just a headline rate (ideas 5, 7).
- Phase 2: model x checker comparison is itself a multiples study (idea 2).
- Phase 3 spec (3a): "Inspired by: Hartmann section 2.1" on variants-first design; honest status label (idea 9).
- 3b: vertical slice outputs a variant set, not one layout.
- 3c: interface multiples (item 7, idea 3); run-record metadata (idea 8).
- 3d: design multiples across visual directions already follow this idea.
- 3e: variants explorer (item 3) is the main UI expression.
- 3f: V4 vs V3 comparison with failure analysis.
- Phase 4: run event logs feed aggregate analysis. Phase 6: log metadata for replicability.
- Phase 7 and the morning report: contribution framing (idea 6).
- Not affected: Phase 5 (CAD as code).
