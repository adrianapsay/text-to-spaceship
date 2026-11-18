# Packer guidance, evidence (2026-11-16)

Brief: `docs/agent/live/PACKER-GUIDANCE-BRIEF.md` (main checkout). Code: `v4/server/t2s_v4/guidance.py`
(`recommend_packers`), tests `v4/tests/test_guidance.py`.

## End to end over MCP stdio (no packing)

`v4/t2s4-mcp` spawned as `v4/mcp.json` does, with a scratch data folder; `validate_brief` and `recommend_packers` only.
No run folder was written.

| Brief | Answer | MCP text |
|---|---|---|
| `simple-3u-amateur-relay` (3 packed parts) | The Builder and the Search, no question | 3,298 characters |
| `tight-fit-3u-wide-swath-imager` (9 parts) | One question, quick or thorough (about 2.5 times as long) | 5,375 |
| `custom-container-uav-avionics-bay` | One question, "Our benchmarks don't cover a custom box like this. Should I try more packers?" | 4,729 |

## One real agent (headless Claude Code, t2s-v4 tools only)

`claude -p` with `--strict-mcp-config`, no built-in tools, and only `validate_brief`, `recommend_packers` and
`list_packers` allowed, asked to recommend packers for the wide-swath imager and explain, without starting a run. It
made two calls (validate_brief, then recommend_packers, each with a reason), started nothing, put the tool's one
question to the user with both options, quoted the evidence with its sources (the tie between the Search and the
Relay, the 5 of 42 against 0 of 42 certified layouts, the gains of a longer search), said the default pair has no
recorded reason and that a rank is never a verdict, and noticed on its own that 9 parts sits between the 8-part and
12-part results. It named packers with their ids in parentheses and quoted A12 and Holm p; the server instructions
now say to use the plain `says` and `plan.names` with people and the numbers only when asked.

## The screens

`v4/frontend/e2e/shoot-guidance.mjs` against the V4 API on a scratch copy of run 57e7 (`shots/`, light; dark was
also taken and matches, as the paper system is light in both OS themes). `shots/report.json` has, per shot, the text
found, sideways scroll (none at 1440 and 390 wide), console errors (none) and the keyboard focus ring (2 px solid
focus colour on both new disclosures, reached with Tab).

- `live-choice-*`: the live view at the agent's start_run, "Which packers, and what they do" opened under its reason.
- `trail-numbers-*`: "How we got here", the packers link, the inferred reason in plain words and "The numbers behind
  this" opened.

Detector (`DO_NOT_TRACK=1 npx impeccable@4.9.2 detect`) on the live view and the explorer: one finding each,
`cream-palette`, judged false here because the paper background is the design system's deliberate choice (DESIGN.md),
as in the earlier packer pass. The new muted text measures 5.0:1 (ink-3 on the raised surface) and 5.25:1 (ink-2 on
the inferred box's wash), above 4.5:1.
