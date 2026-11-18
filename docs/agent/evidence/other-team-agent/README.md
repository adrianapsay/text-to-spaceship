# Another team's agent uses T2S from a fresh clone (2026-11-15)

The advisor asked at the 2026-11-12 check-in that another team could tell its own Claude "check the text-to-spaceship
team, bring their stuff in, and run it on this thing". This folder records that test, done as an outsider would.

## How it was run

1. `git clone` of this repository into an empty temporary folder, then `git checkout t2s/v4-envelope`, with no
   toolchain, caches or environment from the main checkout (`VIRTUAL_ENV` unset).
2. Setup followed only [docs/USE-FROM-YOUR-AGENT.md](../../../USE-FROM-YOUR-AGENT.md), which is
   `bash tools/setup-v4.sh`. The first run took 39 s on a fast connection: it fetched uv 0.12.23 (hash checked),
   CPython 3.14.8 and 96 packages from `backend/uv.lock`, then built the Run screen with npm
   ([setup-first-run.log](setup-first-run.log)). The second run kept everything and took 6 s
   ([setup-second-run.log](setup-second-run.log)). The clone's `git status` stayed clean.
3. Headless Claude Code sessions (sonnet, `--max-turns 40`) acted as the other team's agent, with the doc's three
   example prompts verbatim. Sessions 1 and 2 ran inside the clone with `--mcp-config v4/mcp.json --strict-mcp-config
   --tools "" --allowedTools "mcp__t2s-v4"`. Session 3 ran from a separate `plane-team` folder holding three STL files,
   with the doc's `.mcp.json` entry (`${T2S_HOME}/v4/t2s4-mcp`), so it also proves that Claude Code expands
   `${T2S_HOME}` and that the server works from another project. The transcripts used `--output-format stream-json`
   to keep every step; the final `result` event carries the same numbers as `--output-format json`.
4. Each claim was checked against the run folders, not taken from the agent's text, and the certificates of
   sessions 2 and 3b pass V3's stand-alone checker `tools/check_certificate.py` from the meshes alone.

The fresh clone was deleted afterwards. Paths in these files are scrubbed (`<T2S_HOME>` is the clone, `<plane-team>`
the other team's folder).

## Results

| Session | Prompt | Finished the task | What was certified | Turns | Cost (plan usage) | Time |
|---|---|---|---|---|---|---|
| 1 | A 3U amateur radio relay under 4 kg, brief written by the agent | Yes, reported honestly | Nothing. No certified layout; the best (`v4-s1`) passes 4 of 6 checks, failing `layout_validated` and `engineering_violations` (brackets of the ICEPS2 and PULSAR-UTRX blocked) | 14 | $0.30 | 92 s |
| 2 | Five parts in a 300 x 200 x 120 mm avionics bay, 3 mm gap, CoM within 15 mm | Yes | `v4-s1`, `v4-s2`, `v4-s3` certified for the bay, 6 of 6 checks, smallest gap at least 3.002 mm. The V1 layouts fail the CoM box (21.6 mm off along x) | 17 | $0.35 | 100 s |
| 3a | Bring in my STL parts and arrange them in a 250 x 150 x 100 mm bay | No, blocked | Nothing. Claude Code refused `mkdir` and `cp` into the clone, outside the session's folder | 7 | $0.10 | 15 s |
| 3b | The same, rerun after fixing the doc | Yes | All six layouts certified for the bay, 7 of 7 checks, 0.545 kg, smallest gap at least 3.002 mm | 13 | $0.18 | 37 s |

The cost is Claude Code plan usage as the JSON reports it, not API spend. Session 3b is the rerun of the one failing
session; sessions 1 and 2 finished and were not rerun.

Transcripts: [session1-cubesat-brief.md](session1-cubesat-brief.md), [session2-custom-container.md](session2-custom-container.md),
[session3a-stl-parts-blocked.md](session3a-stl-parts-blocked.md), [session3b-stl-parts.md](session3b-stl-parts.md).
Each `*-run/` folder holds that session's brief, run record, events, part meshes and the best variant's record,
certificate and proof.

## Where the doc was unclear, and what changed

1. **The brief schema could not be read headless.** `--tools ""` also turns off Claude Code's resource tools, so
   sessions 1 and 2 could not open `t2s-v4://brief-schema`, although prompt 1 told the agent to. Both found the brief
   fields by trial, with five `validate_brief` calls each. They guessed `schema` or `name` for `format` and `title`,
   wrote `category` and `difficulty` as free words, put `limits` or `max_mass_kg` at the top level, invented
   `constraints.min_part_gap_mm` and left out `expected.feasible`; the strict schema refused each one by path. The doc's headless command now keeps
   `ListMcpResourcesTool` and `ReadMcpResourceTool`, the doc has a "Write a brief" section with a valid example, and
   the MCP server's instructions now carry a minimal valid brief, so any client gets it. Session 3b, which read the
   doc, wrote a valid brief on its first `validate_brief` call.
2. **Where the user's limits go was not said.** Session 2's first run left out the 3 mm gap and the 15 mm
   centre-of-mass box and used the defaults; the agent noticed, discarded it and reran. The doc and the server
   instructions now name the fields (`constraints.min_clearance_mm`, `constraints.max_mass_kg`,
   `container.com_box_mm`) and the 2.2 mm default gap.
3. **Copying STL parts from another folder was blocked.** Claude Code keeps an agent to its working folders, so
   `Bash(cp:*)` cannot write into the clone from the team's folder. The doc now adds
   `--add-dir "$T2S_HOME/v4/data/user-parts"` (or says to approve the copy), and `tools/setup-v4.sh` makes that folder.
   This fixed session 3b.
4. **A brief error about an STL path was hard to read.** A user part with an absolute or outside path came back as a
   dozen schema errors about catalog and library parts. `validate_brief` now reports only the part shape the agent
   meant (`required_parts.0.stl_path`) and says to copy the file under `v4/data/user-parts/`. This was found while
   writing the doc, before the sessions.
5. **Pool workers outlived each session.** After the sessions, 21 V4 pool workers from the clone were still
   running with no parent: Claude Code stops the MCP server at the end of a session, SIGTERM skipped the pool's
   `atexit` shutdown, and a worker holds both ends of the pool's queue, so it never noticed. They were stopped by PID.
   Workers now end within about a second of their parent, and the server exits through its `finally` on SIGTERM and
   SIGHUP (`v4/tests/test_agent_onboarding.py` checks both SIGTERM and SIGKILL).
6. **Smaller points, not changed.** Session 2 once called tools that do not exist (`bash_placeholder`), and session 3b
   tried a glob in `cp`, which Claude Code refuses for writes; both recovered on the next call. npm warns that Node.js
   23 is outside vitest's engine range; the build still succeeds.

## What this does not show

- Every session ran on one Mac (Apple silicon). Linux setup with the system `uv` and Windows are untested.
- The STL parts in session 3 are synthetic meshes from `data/synthetic/` standing in for another team's parts.
- `claude mcp add --scope user` was not run, so the user's own Claude Code configuration stayed untouched; the same
  server was started through `--mcp-config`.
- Every result is a concept-level layout, not flight-qualified, and a custom-container layout is certified for that
  box only, never as a CubeSat.
