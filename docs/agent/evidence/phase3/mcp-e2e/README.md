# Claude Code certifies a brief with only MCP tools (Phase 3c)

Recorded once on 2026-11-15 with `v4/e2e/claude_mcp_e2e.sh` (design A, the demo brief). It passed.

Claude Code ran non-interactively (`claude -p`, model sonnet, `--max-turns 40`, `--output-format json`, 15-minute
hard timeout). It had `--strict-mcp-config --mcp-config v4/mcp.json`, no built-in tools (`--tools ""`) and only the
ten `mcp__t2s-v4__*` tools allowed. Runs went to a `T2S_V4_DATA` folder inside the worktree
(`v4/data/claude-e2e/e2e-A-demo-20261115-063135`, gitignored); `runs/` here is a copy.

The brief is `v4/fixtures/briefs/v4-demo-3u-small-modules.json`. None of the 15 feasible Phase 1 benchmark briefs
certifies with V4's rules proposer (`benchmarks/results/2026-11-15-v4-rules.md`), so the e2e test uses the brief
that V4 certifies every time: at the default budget, v4-s1, v4-s2 and v4-s3 pass 9 of 9 checks.

## What the model did

Eight tool calls: `validate_brief`, `start_run`, `get_run` five times (long-poll), `compare_variants`. It answered
in 9 turns and ended with:

```text
RUN_ID: run-20261115-063140-3159
VARIANT_ID: v4-s1
VERDICT: certified
```

## Independent check (`verification.json`)

`v4/e2e/verify_claude_run.py` decided the result from the run folder, not from that text:

| Check | Result |
|---|---|
| The run's brief is the demo brief (same JSON) | yes |
| `variants/v4-s1/variant.json` | certified true, 9 of 9 checks passed |
| `events.jsonl` | a `certify.verdict` event for v4-s1 with certified true (6 verdict events, 54 check results in all) |
| `certify_layout`, re-run through `service.call` on the folder | certified true, 9 of 9, the same as the record for all six variants |
| Run status | done, verdict certified, run feedback structured |

The three V1 variants pass 5 of 9 (the Gecko camera is not placed, so `layout_validated`, `engineering_violations`,
`all_parts_placed` and `com_offset_max_mm` fail), and the model reported them that way.

## Claude Code plan usage

These numbers are Claude Code plan usage from `transcript.json`, not app API spend (the T2S app itself made no model
calls).

| total_cost_usd | turns | input tokens | output tokens | cache write tokens | cache read tokens | claude duration | wall time |
|---|---|---|---|---|---|---|---|
| 0.190 | 9 | 18 | 1,480 | 40,095 | 148,105 | 15.2 s | 20 s |

## Files

- `transcript.json`: claude's JSON result (with `credential_expires_at` and the result `uuid` removed).
- `session.jsonl`: the conversation only (prompt, tool calls, tool results, text), filtered from Claude Code's session
  file. The raw file also holds the system prompt, account ids and the user's memory, so it is not committed.
- `verification.json`: the independent check, every variant's record against a fresh `certify_layout`.
- `meta.json`: design, allowed and disallowed tools, exit code, wall time and the command.
- `runs/run-20261115-063140-3159/`: the run folder (brief, run record, events, part STLs, variants).

## Rerun

```sh
. tools/env.sh            # from a worktree: the main checkout's tools/env.sh
v4/e2e/claude_mcp_e2e.sh  # or, from backend/: T2S_V4_CLAUDE_E2E=1 ... pytest ../v4/tests/test_claude_e2e.py -m claude
```

Caveat: the child session was not run with `--bare`, which needs an API key. So Claude Code loaded the user's
project auto-memory index (two short notes on UI copy and direction) as it does in any session. The session file
shows no `CLAUDE.md` loaded. The comparison in `../tool-design/` used the same
setup for every cell. The design is concept-level, from published catalog data, and is not flight-qualified.
