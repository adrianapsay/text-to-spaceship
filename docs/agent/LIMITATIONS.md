# Limitations

What the run can't do yet, and what it needs. Updated as the run finds more.

| Limitation | Affects | What's needed |
|---|---|---|
| No LLM API key (no `.env`, no `ANTHROPIC_API_KEY` in the environment) | Phase 1 model runs, Phase 2 model comparison, any agent loop that calls a model | An API key in `.env`, and a real budget in place of the plan's placeholder $25 |
| The app has no built-in LLM agent loop. V3 reads briefs with keyword rules; Claude drives it from outside over MCP | Phase 1 per-brief "iterations, model, token cost"; Phase 2 | A harness that gives a model the T2S tools and loops until certified (needs the key above) |
| build123d needs its own environment (OpenCASCADE wheels) | Phase 5 | Resolved: in-repo env `v4/cad` (Python 3.13, build123d 0.13.0) run as a sandboxed subprocess, and V4 briefs now take user STL parts (on `t2s/v4`). Still open: wall thickness is a sampled estimate; no strength, overhang or thermal checks on generated parts |
| Slack and LinkedIn links need a login and can't be opened | Resources 5, 8, 9 | Nothing. The summaries in `docs/third-brain-resources.md` are used and marked unverified |
| Plan figures differ from the repo. Nesting bench: 19 packers (18 summarised at k=10/20, 17 at k=30), 120,018 trial rows, not 17 / ~46,700. Parts library: 436 parts, 95 vendor strings, no "verified" field, not 843 / 162 / 523 | Context for every phase | Use the repo's figures (`00-orientation.md` §6) |
| V3 can send only 3U, 6U and 12U designs to the packer | Phase 1 "simple 1U" briefs can't run end to end on V3 | Mark them as expected V3 failures, or extend the envelope list in V4 |
| The 436-part library and the 70-part Builder catalog have different schemas and units (g vs kg) | Briefs with library parts; V4 catalog | An adapter from library parts to Builder/packer parts |
| The Builder adds CR0004 magnetorquer rods with no published full size, and the deployable panels have no published mass | V3 (and any V4 run that uses Builder-filled parts) cannot certify most briefs: the benchmark marks those checks inconclusive | Published sizes and masses for those parts, or a team decision to tolerate small placeholder parts |
| No 3U brief reaches Stage 2 in V3: 96 x 90 mm PC/104 boards stand on edge in the frame model's 93.6 mm room | 3U certified rate for V3 and V4 | Real board CAD (corner notches) or a PC/104 stack mounting model |
| V4 can't use the 436-part library in briefs (only the Builder catalog and user STL parts) | 1 benchmark brief is unsupported in V4 | The library-to-Builder adapter above |
| User STL parts are taken as given: V4 trusts the mesh and the mass the brief states. Capped at 20 MB and 500,000 triangles | Briefs with user parts | Nothing for concept work; say so in reviews (proofs and the build log already do) |
| The agent benchmark ran one Claude Code session per brief (n = 1), on the Claude plan | How far to trust 4 of 18 | Repeat runs per brief, and the API key for other models (Phase 2) |
| V4 has a dark theme only; light theme is out of scope in the spec | UI | A decision on whether V4 needs light theme |
