# AGENTS.md

For coding agents that land in this repository.

## Using T2S for another team's task

If you were asked to use the text-to-spaceship team's tool (pack parts into a CubeSat or into a box such as a UAV
avionics bay, check a layout, bring in STL parts), read [docs/USE-FROM-YOUR-AGENT.md](docs/USE-FROM-YOUR-AGENT.md)
first. In short, run `bash tools/setup-v4.sh` once, add the `t2s-v4` MCP server it prints, then call
`validate_brief`, `start_run`, `get_run` until done, and `compare_variants`. Copy STL parts under
`v4/data/user-parts/<team>/` before naming them in a brief.

Report results honestly. A layout is certified only when the deterministic gate says so; say "N of M checks pass"
otherwise. Every result is concept-level, never flight-qualified, and a custom-container layout is never a CubeSat
certification.

## The team's pipeline, one agent per stage

The team's pipeline (2026-11-16) is prompt → requirements → subsystems → layout → verification → build package.
`.claude/agents/` has one Claude Code agent per stage. Each is allowed only its stage's t2s-v4 tools:

- `t2s-requirements`: validate_brief, check_design
- `t2s-subsystems`: list_catalog, check_design
- `t2s-layout`: the packers and the run
- `t2s-verification`: get_pipeline and the certifier
- `t2s-build`: outputs and the run record

`/t2s-design <mission>` (`.claude/commands/t2s-design.md`) runs them in order as the lead, asks the person before any
trade-off, and loops back when a check fails.

`check_design` checks a brief's parts before packing. `get_pipeline` says where a run stands, stage by stage. The
browser's live view shows the same six stages in a row under its header.

## Working on T2S itself

`CLAUDE.md` holds the project's rules for UI work. V4 lives in `v4/` (`v4/README.md`) and imports V3's engine in
`backend/src/t2s` read-only. Run V4's tests from `backend/` after `. tools/env.sh`:

```sh
PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests -c ../v4/pytest.ini -o addopts="" -m "not slow" -q
```
