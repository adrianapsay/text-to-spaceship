# Phase 7: PLE fit report (read-only)

Date 2026-11-15. Nothing in the repo was modified and no PLE task was run. I did not see any task prompt, input files, grader code or `dev_set.yaml`; everything about tasks comes from the public summaries listed at the end. Items marked (inferred) are my reading, not source text.

## What PLE is
85 long-horizon engineering tasks (structural 10, civil 18, electrical 27, mechanical 30). 29 are public dev tasks (mechanical 7), 56 are hidden. Each task runs in a Harbor container with no internet and a 6-hour limit. Grading is `checks` (12 dev tasks), `rubric` (LLM judge, 14) or `checks-judge` (3). Scores run 0 to 1.

## Candidates
No public task is a packing or assembly task, and none involves a spacecraft or CubeSat. Only two are layout-like. Task ids come from the GitHub eval README; descriptions come from ple-bench.com/tasks.

| Task id | Asks for | Deliverable and grading | T2S pieces that apply | Missing | Effort |
|---|---|---|---|---|---|
| `data-hall-mep-routing` ("MEP coordination, hall A") | Rebuild a data hall from seven drawing sheets and produce a clash-free IFC4 model routing cable tray, busway and chilled-water piping | IFC4 model; `checks` (programmatic, grader hidden) | Clearance/interference idea behind the certifier; the LLM-proposes, code-certifies pattern; CAD-as-code (build123d) could emit solids (inferred) | Reading drawing sheets (PDF/DWG-like inputs, unverified); 3D pipe/tray/busway routing (a path planner, not a packer); IFC4 writing (build123d does not export IFC, inferred); the hidden grader's rules; the PLE harness adapter | L. Routing is a different problem from our deterministic box packers. IFC export and drawing ingestion are new. |
| `data-hall-mep-routing-offset` ("MEP coordination, hall B") | Same, with the structural grid offset from floor tiles, a cross-aisle to clear and 104 sprinkler heads | Deliverable not stated; `checks` | Same as hall A | Same as hall A, plus sprinkler clearance zones | L, and best tried only after hall A |
| `data-hall-device-takeoff` | Complete an electrical device takeoff from a data hall's drawings and price the BOM | Priced bill of materials; `checks` | BOM and catalog-lookup habits (search_catalog); none of the geometry tools | Drawing reading; pricing data; this is a counting task | M. No layout content, so it exercises the agent, not T2S's tools. |
| `data-center-site-model` (civil) | Generate an IFC site model for a two-phase data-center campus meeting its approval document | IFC model; `checks` | Constraint-then-certify gate, in spirit | Site/GIS geometry, IFC writer | L. Civil, not mechanical. Only worth it if IFC export gets built for hall A anyway. |

The other mechanical tasks (fire-test validation memo, fire-solve disposition, LES mesh note, cooling-tower life-cycle cost, PCW flush procedure) are memos, procedures or cost studies. T2S FEA (CalculiX/NGSolve) does not cover fire or CFD simulation. I do not see a fit and have not analysed them further.

## Terms and running locally
- Code repo is Apache 2.0 (repo README).
- The dev tasks are on a gated Hugging Face dataset under CC BY 4.0. Access needs a request and agreement to terms that I could not read (login-gated). The card says misuse may cause revocation and exclusion from the leaderboard. Check those terms before using task files in a capstone report or redistributing anything.
- The container can run locally, per the eval README: Docker, uv, Harbor 0.20.0, a Hugging Face read token, and Docker Desktop on macOS at 6+ CPUs and 16.25 GB memory plus about 10 GB disk. Rubric tasks with world environments use roughly 17 GB images.
- Cost and access gotchas: the harness expects a Google Cloud model proxy (GCP project billed, `VERTEXAI_PROJECT`). Commercial models are allowed for local runs only. The default judge is `claude-opus-5-5`. `checks` tasks need no judge.
- A Kaggle competition (Nov 9 2026 to Jan 5 2027) uses the hidden set. Entries must be a WebSocket harness using Google-sponsored models. Our MCP/CLI agent would need a wrapper (inferred from the README; I did not read `docs/`).

## Not verified
- Prompts, input files, expected deliverable layout and grader rules for every task.
- Whether any hidden task is a packing task. The task in the brief called "clash-free 3D equipment hall" appears, from its description, to be the MEP coordination pair above (a data hall); that mapping is inferred.
- Full dataset gating terms.
- The ple-benchmark.md note says 85 vs 56 task counts and some dates are inconsistent across sources; the top score also differs between the site (0.483, hidden set) and the arXiv abstract (50.6% mean).
- The arXiv page (https://arxiv.org/abs/2610.30537) is CC BY 4.0 and lists no code link; I read only the abstract page, not the paper body.

## Recommendation
Honest fit is weak. T2S packs rigid boxes into a CubeSat envelope; PLE's layout tasks route services through a building.

1. `data-hall-mep-routing`, only as a feasibility spike. It is the only task where clash detection is the core. First step is getting dataset access and reading the task folder and grader (S), then decide on the L build. The reusable part is the certifier pattern, not the packers.
2. `data-hall-device-takeoff`. Cheapest end-to-end run (M) and `checks`-graded, so it tests the harness adapter and the catalog/BOM habits. It says little about layout.
3. Skip the rest. Do not run `data-hall-mep-routing-offset` until hall A works. Memo and rubric tasks need an LLM judge and do not use T2S tools.

Do not report any PLE score as comparable to the leaderboard unless run through the official runner.

## URLs used
- https://ple-bench.com/ and https://ple-bench.com/tasks
- https://github.com/google-research/ple
- https://raw.githubusercontent.com/google-research/ple/main/eval/README.md
- https://huggingface.co/datasets/google/physical-engineerings-last-exam
- https://arxiv.org/abs/2610.30537
- Repo: docs/agent/T2S-EXECUTION-PLAN.md (Phase 7), docs/agent/resources/ple-benchmark.md, benchmarks/README.md (head). I did not read docs/agent/03-v4-spec.md; T2S capabilities are taken from the brief and the execution plan.
