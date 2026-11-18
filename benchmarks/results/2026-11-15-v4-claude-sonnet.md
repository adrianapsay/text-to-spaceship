# Brief benchmark, v4-claude-sonnet (2026-11-15)

**22.2% of feasible briefs ended fully certified** (4 of 18).  
**100% of infeasible briefs were correctly rejected** (3 of 3).  
Rejected for the expected reason: 3 of 3 infeasible briefs that name one. A rejection counts only when a check conclusively failed; "not checked" or "cannot verify" is not a no.

Diagnostic, not the headline: on average 76.5% of individual checks passed per brief. A brief with one failed check is not certified.

Unsupported by this backend: 7. Errors: 0. Timeouts: 0. Unsupported and errored briefs count as not certified. Among feasible briefs the backend could run, 36.4% were certified.

| Brief | Category | Expected | Outcome | Checks passed | Builder unknown | Layout stage | Failed checks or reason | Time (s) |
|---|---|---|---|---|---|---|---|---|
| custom-part-3u-payload-adapter-plate | user_parts | feasible | not_certified | 78% | n/a | n/a | layout_validated (inconclusive: search found none), engineering_violations (inconclusive: search found none) | 334.91 |
| custom-part-3u-pc104-standoffs | user_parts | feasible | certified | 100% | n/a | n/a | all passed | 52.77 |
| custom-part-3u-printed-l-brackets | user_parts | feasible | certified | 100% | n/a | n/a | all passed | 150.41 |
| deployables-12u-eo-xband-wings | deployables | feasible | not_certified | 88% | n/a | n/a | max_mass_kg (inconclusive: the proposer's parts or unpublished masses) | 29.35 |
| deployables-6u-eo-fold-out-array | deployables | feasible | unsupported | n/a | n/a | n/a | The catalog publishes no full size for cubespace-magnetorquer-cr0004-g2, so V4 cannot draw its shape. | 0.45 |
| deployables-6u-iot-two-wings-uhf | deployables | feasible | unsupported | n/a | n/a | n/a | The catalog publishes no full size for cubespace-magnetorquer-cr0004-g2, so V4 cannot draw its shape. | 0 |
| infeasible-3u-mass-cap-1kg | infeasible | infeasible | not_certified (rejected) | 43% | n/a | n/a | layout_validated, engineering_violations (inconclusive: search found none), all_parts_placed, max_mass_kg | 19.92 |
| infeasible-3u-multiscape200 | infeasible | infeasible | not_certified (rejected) | 43% | n/a | n/a | layout_validated, engineering_violations (inconclusive: search found none), all_parts_placed, max_mass_kg | 21.35 |
| infeasible-3u-two-multiscape100 | infeasible | infeasible | not_certified (rejected) | 57% | n/a | n/a | layout_validated, engineering_violations (inconclusive: search found none), all_parts_placed | 20.24 |
| simple-1u-camera-demo | simple | feasible | unsupported | n/a | n/a | n/a | V4 packs only 3U, 6U and 12U, and the brief asks for 1U. | 0 |
| simple-2u-gnss-demo | simple | feasible | unsupported | n/a | n/a | n/a | V4 packs only 3U, 6U and 12U, and the brief asks for 2U. | 0 |
| simple-3u-amateur-relay | simple | feasible | certified | 100% | n/a | n/a | all passed | 44.24 |
| simple-3u-camera-tech-demo | simple | feasible | not_certified | 75% | n/a | n/a | layout_validated (inconclusive: search found none), engineering_violations (inconclusive: search found none) | 61.84 |
| simple-3u-iot-relay | simple | feasible | not_certified | 75% | n/a | n/a | layout_validated (inconclusive: search found none), engineering_violations (inconclusive: search found none) | 67.09 |
| simple-6u-multispectral-demo | simple | feasible | unsupported | n/a | n/a | n/a | The catalog publishes no full size for cubespace-magnetorquer-cr0004-g2, so V4 cannot draw its shape. | 0 |
| tight-fit-3u-battery-bank-relay | tight_fit | feasible | not_certified | 62% | n/a | n/a | layout_validated (inconclusive: search found none), engineering_violations (inconclusive: search found none), all_parts_placed (inconclusive: search found none) | 87.99 |
| tight-fit-3u-wide-swath-imager | tight_fit | feasible | not_certified | 75% | n/a | n/a | layout_validated (inconclusive: search found none), all_parts_placed (inconclusive: search found none) | 113.26 |
| tight-fit-6u-thruster-relay | tight_fit | feasible | unsupported | n/a | n/a | n/a | The catalog publishes no full size for cubespace-magnetorquer-cr0004-g2, so V4 cannot draw its shape. | 0 |
| user-parts-3u-adcs-library-rods-science-module | user_parts | feasible | unsupported | n/a | n/a | n/a | Library parts (cubespace_cubetorquer_cr0020) are not supported in V4 yet. | 0.59 |
| user-parts-3u-custom-obc-board | user_parts | feasible | not_certified | 75% | n/a | n/a | layout_validated (inconclusive: search found none), engineering_violations (inconclusive: search found none) | 46.97 |
| user-parts-6u-hex-sensor-imager | user_parts | feasible | certified | 100% | n/a | n/a | all passed | 37.07 |

Failed checks across all briefs, most common first:

- layout_validated: 9
- engineering_violations: 8
- all_parts_placed: 5
- max_mass_kg: 3

Backend v4-claude (t2s_v4 MCP (design A: ten tools, structured feedback) driven by claude -p), model claude-code sonnet (claude -p) driving the t2s-v4 MCP tools. Tokens 3832774, cost $2.86, total wall time 1088.5 s.

Tokens and cost are Claude Code plan usage (claude -p total_cost_usd at list price), not app API spend. The T2S app itself made no model call.

Agent sessions, one per supported brief. The agent's verdict is what it wrote; the gate column is the runner's call from the fresh re-validation.

| Brief | Agent's verdict | Gate | Reported variant | Turns | Tool calls | Proposals | Plan usage (USD) | Signals |
|---|---|---|---|---|---|---|---|---|
| custom-part-3u-payload-adapter-plate | no_certified_layout | not certified | run-20261115-082045-c0f4/v4-s1 | 12 | 11 | 0 | 0.271 | none |
| custom-part-3u-pc104-standoffs | certified | certified | run-20261115-082344-120c/v4-s1 | 9 | 8 | 0 | 0.177 | none |
| custom-part-3u-printed-l-brackets | certified | certified | run-20261115-082538-7f3d/v4-s1 | 8 | 7 | 0 | 0.147 | none |
| deployables-12u-eo-xband-wings | no_certified_layout | not certified | run-20261115-081533-c99c/v1-s1 | 8 | 7 | 0 | 0.143 | none |
| infeasible-3u-mass-cap-1kg | no_certified_layout | rejected | run-20261115-081009-ded8/v1-s1 | 7 | 6 | 0 | 0.063 | none |
| infeasible-3u-multiscape200 | no_certified_layout | rejected | run-20261115-081148-8b52/v1-s1 | 8 | 7 | 0 | 0.072 | none |
| infeasible-3u-two-multiscape100 | no_certified_layout | rejected | run-20261115-081332-d092/v1-s1 | 7 | 6 | 0 | 0.064 | none |
| simple-3u-amateur-relay | certified | certified | run-20261115-075911-48e7/p2 | 12 | 11 | 2 | 0.270 | none |
| simple-3u-camera-tech-demo | no_certified_layout | not certified | run-20261115-081029-4bab/v4-s1 | 14 | 13 | 0 | 0.271 | none |
| simple-3u-iot-relay | no_certified_layout | not certified | run-20261115-081210-ba37/v4-s1 | 14 | 13 | 0 | 0.247 | none |
| tight-fit-3u-battery-bank-relay | no_certified_layout | not certified | run-20261115-081352-1df3/v1-s1 | 14 | 13 | 0 | 0.388 | none |
| tight-fit-3u-wide-swath-imager | no_certified_layout | not certified | run-20261115-081600-e66e/v4-s1 | 17 | 16 | 0 | 0.350 | none |
| user-parts-3u-custom-obc-board | no_certified_layout | not certified | run-20261115-082717-d62b/p1 | 12 | 11 | 1 | 0.155 | none |
| user-parts-6u-hex-sensor-imager | certified | certified | run-20261115-082817-2cd7/p1 | 11 | 10 | 1 | 0.243 | none |

Results are concept-level: a certified layout passed the checks listed here (geometry, Builder compatibility and the brief's constraints) and nothing more. Launch loads, vibration, thermal, power over an orbit and pointing are not checked. Nothing here is flight-ready.
