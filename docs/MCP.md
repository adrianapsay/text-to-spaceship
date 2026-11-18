# T2S V4 over MCP

`t2s-v4` is V4's MCP server. It runs on stdio and is built with the official `mcp` Python SDK, the same one V3's
`text-to-spaceship` server uses. Each tool is one V4 service operation (`t2s_v4.service`), so a tool gives the same
answer as the CLI (`v4/t2s4 <command> --json`) and the REST API (`/api/v4/...`, port 8769).

The server needs no running app and no API key. It imports V3's engine read-only, packs in its own process pools and
writes only under `v4/data/` (or `T2S_V4_DATA`). Every result is a conceptual design from published catalog data,
not flight-qualified. "Certified" means every hard check passed. One deterministic gate
(`benchmarks.runner.score()`) decides it, and nothing else can mark a layout certified.

V3's server (`text-to-spaceship`, which drives the V3 app on :8768) is a separate server and works as before.

Another team setting T2S up for its own agent should start with [USE-FROM-YOUR-AGENT.md](USE-FROM-YOUR-AGENT.md): one
setup command, the server from any folder, a brief example and three prompts to copy.

## Setup

From the repo root, after `bash setup.sh` (macOS) has put `uv` in `tools/`. Use absolute paths when the client does
not start in the repo root.

### Claude Code

```sh
claude mcp add t2s-v4 -- bash v4/t2s4-mcp                  # adds it to your local Claude Code config
claude mcp add --scope project t2s-v4 -- bash v4/t2s4-mcp  # or write it to the repo's .mcp.json
claude -p --mcp-config v4/mcp.json "..."                   # or use the bundled config for one session
claude mcp list                                            # t2s-v4 should show as connected
```

The repo's `.mcp.json` already lists `t2s-v4` next to V3's `text-to-spaceship`, so a Claude Code session opened in
the repo offers both (it asks once before it starts a project server). `v4/mcp.json` holds only `t2s-v4`:

```json
{ "mcpServers": { "t2s-v4": { "command": "bash", "args": ["v4/t2s4-mcp"] } } }
```

To let a non-interactive session use the tools without prompts, and nothing else, allow them by name and turn the
built-in tools off. This is what `v4/e2e/claude_mcp_e2e.sh` does. `--tools ""` also turns off Claude Code's resource
tools, so such a session cannot read `t2s-v4://brief-schema`; add `--tools "ListMcpResourcesTool,ReadMcpResourceTool"`
(and allow both) when the model has to write its own brief:

```sh
claude -p --strict-mcp-config --mcp-config v4/mcp.json --tools "" \
  --allowedTools "mcp__t2s-v4__validate_brief,mcp__t2s-v4__start_run,mcp__t2s-v4__get_run,mcp__t2s-v4__compare_variants,mcp__t2s-v4__certify_layout" \
  --model sonnet --max-turns 40 --output-format json < prompt.txt
```

### Claude Desktop

Claude Desktop starts servers from its config file (macOS:
`~/Library/Application Support/Claude/claude_desktop_config.json`; Windows: `%APPDATA%\Claude\claude_desktop_config.json`).
It does not start in the repo, so give absolute paths:

```json
{
  "mcpServers": {
    "t2s-v4": {
      "command": "bash",
      "args": ["/absolute/path/to/text-to-spaceship/v4/t2s4-mcp"],
      "env": { "T2S_V4_DATA": "/absolute/path/to/text-to-spaceship/v4/data" }
    }
  }
}
```

Restart Claude Desktop after editing the file; the tools appear under the t2s-v4 connector. A brief given as a path is
read relative to the repo root, so `benchmarks/briefs/simple-3u-amateur-relay.json` works from Desktop too. Windows
needs a bash (Git Bash or WSL) for `t2s4-mcp`; this setup is untested there.

### How it starts

`v4/t2s4-mcp` sources `tools/env.sh` (unless `T2S_TOOLS` is already set) and runs
`uv run --frozen --directory backend python -m t2s_v4.mcp_server`. It needs no new Python packages.

Environment variables:

| Variable | Default | Effect |
|---|---|---|
| `T2S_V4_DATA` | `v4/data` | Where runs are written |
| `T2S_V4_WORKERS` | CPUs - 1, at most 6 | Pool size per form factor. `0` runs jobs inline, so `start_run` then waits for the whole run |
| `T2S_V4_MCP_TIME_SCALE` | 1 | Multiplies every tool's time limit |
| `T2S_V4_MCP_FEEDBACK` | unset | `structured` or `plain` fixes the failure feedback of every `start_run` and removes the `feedback` parameter from its schema (used by the tool-design comparison) |

A run keeps going in the server process between tool calls. If the server stops, a run that has not finished stays
`running` in its `run.json`.

## Tools

Tool names are verb_noun. Field names carry units (`_mm`, `_s`, `_evals`). The input schemas are strict, so a
misspelled field is refused, not ignored. Misuse comes back as a tool error whose text is the service's JSON payload
`{"error": {"code", "message", "valid_values?"}}`.

| Tool | Kind | Time limit | When to use |
|---|---|---|---|
| `validate_brief(brief)` | read-only | 30 s | First, on any brief. Gives errors with paths, the sha256, and `unsupported_reason` (library parts, 1U to 2U, catalog parts with no published size), which is not a failure. User STL parts are checked here: the file must be inside the repo and load as a closed mesh. `packs_in` says where a run packs the brief: a CubeSat size, or its custom container |
| `start_run(brief, budget_evals=2000, wall_limit_s=120, feedback="structured", packers?)` | write | 120 s | Design from a valid brief. The deterministic rules proposer takes the brief's catalog parts and, for a required subsystem the brief names no part for, V3's Builder picks (the `parts.chosen` event gives each part's `source` and `reason`). Starts the Builder (V1) and Search (V4) packers (or the `packers` you give by id: V1, V2, V3, V4, V5, V6, V9) with seeds 1 to 3 at the brief's size in the background and returns `run_id`. A brief with a `container` packs exactly its own parts into that plain box instead (form factor `custom`, no Builder fill, no frame) |
| `get_run(run_id, since_seq?, wait_s=0..30)` | read-only | 15 s + `wait_s` | Follow a run. Long-polls `events.jsonl` and returns status, verdict, `best_variant_id` and new events |
| `compare_variants(run_id)` | read-only | 30 s | Rank variants: certified first, then most checks passed, then fill (placed volume over the usable envelope). Rows include checks passed, mass, CoM offset and smallest clearance |
| `certify_layout(run_id, variant_id)` | read-only | 120 s | The verdict on one finished variant: every check, plus failures with measured, limit, unit, parts and hint |
| `explain_check(run_id, variant_id, check)` | read-only | 30 s | Before fixing a failed check: its rule, measured value against the limit, source, parts and hint |
| `get_variant(run_id, variant_id)` | read-only | 30 s | See one variant's geometry before proposing poses: its record (placements with world boxes, pairs, levels, checks, failures, metrics), each part's size, box and role, and the envelope of its form factor |
| `get_steps(run_id, variant_id, detail="summary", start?, count?)` | read-only | 30 s | To explain to the user how a packed variant's parts were packed. The default `detail: "summary"` is small enough for an agent to read at once (about 5,000 characters for 9 parts, where the whole record is 80,000 to 130,000): the layout's name, `view_url`, where the order comes from, the packer's `rule` said once, `steps` (the placement order, each with its `name`, its plain `sentence` on what it rests on and beside, the used length after it and its bracket, and `length_mm`), the centre-of-mass `shift` sentence, the search in brief (evaluations, improvements recorded and kept, first and last score and note) and `more`, how to get the rest. `detail: "frames"` pages the whole placement frames (pose, touches, bracket; at most 5 a page) and `detail: "improvements"` the search's improvements (every part's pose; at most 2 a page), `count` from `start` (1-based), with `page: {start, end, total, next_start}`. The whole record below is REST's (the browser's) and the CLI's (`t2s4 steps <run> <variant> --detail full`); the CLI's default is the summary too. The whole record (contract `t2s-steps/1`): the order the decoder really placed the parts in (`is_decoder_order` true), one frame per part with the same pose shape as `get_variant`, and each improvement of the best layout recorded during the search (evaluations, score `cv` and `g`, every part's pose), at most 60, the first and the last always and the rest evenly spaced, with `recorded`, `kept` and `dropped`. `available` is false with a plain `reason` for a layout proposed with its own poses, a variant packed before steps were recorded, and a pack that failed or timed out. Recorded data, written as `variants/<id>/steps.json` when the variant lands |
| `get_outputs(run_id, variant_id, kind="bom")` | write (once) | 30 s | The bill of materials of the chosen variant. Writes `variants/<id>/bom.json` and an `output.made` event |
| `generate_variants(run_id, form_factor, seeds=3, packers=["V1","V4"], budget_evals=2000)` | write | 120 s | More seeds, another packer (V1, V2, V3, V4, V5, V6 or V9; say why in `reason`) or another size. The run record's `packers` then lists every packer the run used. Ids look like `v4-s4` or `v4-s1-6u`. A custom-container run takes `form_factor: "custom"`, and only it does |
| `propose_layout(run_id, parts[{part_id, qty}], poses?[{part_id, orient, position_mm}])` | write | 120 s | Your own part set (catalog ids and the brief's user part ids `user-<name slug>`; the V4 packer places it) or your own poses (checked only). Parts or units the brief does not ask for are labelled `source` "proposed" and never count in a "no layout exists" proof. Returns `p1`, `p2` ... |
| `list_catalog(category?, query?)` | read-only | 30 s | To find catalog ids for a brief's `required_parts`: each Builder catalog part's category, the jobs (subsystems) it can do, role (packed, external, frame), `mass_kg`, `dims_mm`, the size a frame is made for, and whether V4 can pack it. Published values only. The Brief screen's picker reads it over REST (`GET /api/v4/catalog`) |
| `recommend_packers(brief? \| run_id?, goal?, asked_already?)` | read-only | 30 s | Before start_run when the user has not named packers, and after a run with no certified layout. Answers `plan` (the call to make: packers, seeds, budget, time guard, layouts and a time estimate with its source), `reason` (one plain sentence to give as the call's reason), `features` (where it packs, packed parts, the user's own shapes, what the benchmarks did not cover), `evidence` (each item with its source, file and numbers with their spread), `caveats`, `default_reason` (the default pair has no recorded reason) and `ask`: null, or one goal-level question with options, each with what it changes, its plan and its reason. It asks only when the answer changes the result (a custom box, the user's own shapes or more parts than the benchmark covered; more than 8 packed parts, quick or thorough; a failed run that more packing might help), never when `goal` is given or `asked_already` is true. A failure no layout can fix answers no plan and no question. About 3,000 to 5,000 characters. CLI `t2s4 packers recommend <brief> \| --run ID [--goal ...]`, REST `POST /api/v4/packers/recommend` |
| `get_pipeline(run_id, variant_id?, detail="summary")` | read-only | 60 s | After a run, to say where the design stands. The team's six stages (prompt, requirements, subsystems, layout, verification, build package), each with a status (`given`, `pass`, `fail`, `unproven` when a maker publishes no data to decide, `not_checked` when nothing checks it yet, `not_applicable` for a custom box), its short `answer`, one plain `sentence` and `on_fail` (where a failure sends the design back). Verification has toolboxes: fit and mass (the certifier), power, link, thermal, orbit and lifetime (V3's Builder analysis on exactly the run's catalog parts), structure and vibration and radiation (not checked yet), and `mass_properties` (the certifier's centre of mass, the inertia tensor about it and its principal moments, with a uniform-box hand check). The tool answers the summary: every stage line and only the items that fail or lack data, and in Requirements the values the Builder ASSUMED and the orbit (about 10,000 to 15,000 characters). The whole record, with each item's equation and inputs with sources, is REST's (`GET /api/v4/runs/{run_id}/pipeline`) and the CLI's (`t2s4 pipeline <run> --detail full`). Contract `t2s-pipeline/1` |
| `check_design(brief, detail="summary")` | read-only | 60 s | Before start_run, in the team's order: the same six stages as get_pipeline for a brief's parts (the brief's own, plus the rules proposer's Builder fill), with nothing packed. Requirements, subsystems, power, link, thermal and orbit are checked now; the layout says "Not packed yet" and fit and the layout's mass properties wait for a run (`not_checked`). `run_id` and `run_status` are null. Nothing is written. CLI `t2s4 pipeline --brief <file>`, REST `POST /api/v4/briefs/check` |
| `list_packers(run_id?, packer?)` | read-only | 30 s | Before choosing packers, or to explain how a layout was found. The tool answers in brief, small enough to read at once (about 6,000 characters, where the whole catalog is about 23,000): per packer its plain name (Builder, Breeder, Climber, Search, Relay, Parallel, Trade-off; the Mixed relay, Drop relay and Solver cannot run here), id, algorithm, one sentence on what it does, whether it runs here or why not, its packer-benchmark mean rank with the spread and whether it was ever run inside a CubeSat frame, and with `run_id` how it did in that run; then the default pair and its reason (no recorded decision exists, so the reason is marked as inferred from the evidence), the sources with their files, which packers are not told apart, and `more`. `packer` (an id, e.g. `V9`) adds `full`: that packer's whole entry, with what it is good and bad at and its evidence from each source (the packer benchmark `docs/benchmarks/full-b5000-benchmarks.json`, the brief benchmark `benchmarks/results/2026-11-15-v4-rules.json`, Dadmehr's nesting benchmark as context only, and the run). The whole catalog is REST's (`GET /api/v4/packers?run_id=`, what the browser reads) and the CLI's (`t2s4 packers [--run ID] [--json]`) |
| `generate_build_log(run_id, out_dir?)` | write (same page each time) | 60 s | When a run is done and someone wants its story. Writes one static `index.html`, a working record of the run (status and so-far totals, a timeline of numbered stages by actor, the design space drawn, every variant as a drawing, step drawings when `steps.json` exists, an issue log of failures and fixes, the latest layout with its checks, the parts with file links and the BOM, open items) to `<V4 data>/buildlogs/<run_id>/` and returns its path and sha256. `run_id` may also be a run folder path such as `v4/fixtures/run-sample`. `out_dir` must be under `<V4 data>/buildlogs/` or `v4/out/`, never inside a run folder. Links a certificate and proof only for certified variants |
| `generate_part(kind, script, material="pla", ...)` | write | 60 s + `timeout_s` | A custom bracket, adapter plate or standoff (Phase 5): runs your build123d script sandboxed in `v4/cad/` and checks the part (one valid watertight solid, minimum wall, print volume, envelope). A valid part comes back with a brief user part (`stl_path`, `mass_g`, `name`) you can put in a brief's `required_parts` |

The tools that change something (`validate_brief`, `start_run`, `generate_variants`, `propose_layout`,
`certify_layout`, `generate_build_log`, `generate_part`) also take an optional `reason`: one short sentence, in the
agent's own words, on why it makes the call. It is shown to the person watching and never changes a result. The CLI
takes the same as `--reason "..."`.

`budget_evals` counts box-decode equivalents, not seconds, up to 50000. `wall_limit_s` is a hard guard per variant,
up to 600 s: a variant that hits it is recorded `timed_out` and is never certified. A pose is `orient` (0 to 23, an
index into `t2s.core.rotations.ROTATIONS`) plus `position_mm`, the translation applied after the part is rotated about its file
origin. Coordinates are millimetres from the envelope centre, finite and within plus or minus 10,000 mm (half the largest
custom container). A placement's
`orient` is the orientation the packer decoded (it also fixes which side faces the part's bracket), so a variant's
placements passed back to `propose_layout` as poses reproduce its layout and mounting. A failed check carries
`conclusive`: true only when it fails for every layout of the brief's own parts (a proof), false when it depends on
the layout found or on the parts chosen. A brief given as
a path must be a `.json` file inside the repository (or the folder `t2s4` runs from).

A failure payload under `feedback="structured"` looks like this:

```json
{"check": "layout_validated", "parts": ["battery", "rw_x"], "measured": 0.8, "limit": 1.2, "unit": "mm",
 "level": "G2", "hint": {"axis": "+z", "mm": 0.4}}
```

Under `feedback="plain"` a failure carries only `{check, sentence}`.

## Resources and prompt

| URI | What it holds |
|---|---|
| `t2s-v4://brief-schema` | JSON Schema of a `t2s-brief/1` brief |
| `t2s-v4://catalog` | Every Builder catalog part: id, category, name, mass, size, CAD availability, and whether V4 can pack it |
| `t2s-v4://catalog/{catalog_id}` | One catalog entry in full, with the source of each value |
| `t2s-v4://checks` | The checks, what each requires, the failure payload, and what certified means |
| `t2s-v4://form-factors` | 3U, 6U and 12U envelopes, coordinate ranges, CoM boxes and clearances (CDS Rev 14.1), and how a custom container is given and checked |
| `t2s-v4://packers` | The same as `list_packers()`: every packer in brief, the sources, and the (inferred) reason for the default |

### Custom containers (for other teams)

Any rectangular box can stand in for the CubeSat. Give the brief `"form_factor": "choose"` and
`"container": {"inner_mm": [x, y, z], "wall_mm"?: n, "name"?: "...", "com_box_mm"?: [hx, hy, hz]}`, with sides from
10 mm to 20 m. Parts pack from the -z face. The same tools then pack and certify inside a plain box with no CubeSat
frame. The checks are the geometry (every part placed, no overlap, the part gap, 1.2 mm inside the walls), `container`,
the brief's own limits, and the centre-of-mass box when the brief gives one. The CubeSat checks (Stage 2 frame,
bracket mounting, the CDS box) do not apply and are listed in `not_checked_yet`. Report such a layout as certified
for that container, never as a CubeSat certification. Examples:
`benchmarks/briefs/custom-container-uav-avionics-bay.json` (a UAV avionics bay) and
`benchmarks/briefs/custom-container-flatsat-lab-case.json` (a lab case).

For example, another team's agent might be asked "Arrange the avionics bay of our plane, 300 by 200 by 120 mm, with
these parts." It calls `validate_brief` with a brief that carries the container and checks `packs_in`, then
`start_run`, `get_run` until done and `compare_variants`, as for a CubeSat.

The prompt `design_from_brief(brief)` walks a model through the usual order. It validates, starts a run and polls
it, then reports the verdict honestly. If the run is certified it fetches the BOM. If not, it explains the failed
checks and makes at most three fix attempts.

## Examples

A scripted session with the client SDK, no LLM. This is what `v4/tests/test_mcp_e2e.py` does:

```python
from mcp import Client
from mcp.client.stdio import StdioServerParameters

params = StdioServerParameters(command="bash", args=["v4/t2s4-mcp"], cwd="/path/to/text-to-spaceship")
async with Client(params, read_timeout_seconds=90) as c:
    brief = "benchmarks/briefs/simple-3u-amateur-relay.json"
    assert (await c.call_tool("validate_brief", {"brief": brief})).structured_content["ok"]
    run_id = (await c.call_tool("start_run", {"brief": brief})).structured_content["run_id"]
    seq = 0
    while True:
        g = (await c.call_tool("get_run", {"run_id": run_id, "since_seq": seq, "wait_s": 30})).structured_content
        seq = g["last_seq"]
        if g["status"] == "done":
            break
    rows = (await c.call_tool("compare_variants", {"run_id": run_id})).structured_content["rows"]
```

What a model would call, and what comes back, in short:

```text
validate_brief {"brief": "v4/fixtures/briefs/v4-demo-3u-small-modules.json"}
  -> ok true, brief_sha256 ..., unsupported_reason null
start_run {"brief": "v4/fixtures/briefs/v4-demo-3u-small-modules.json"}
  -> run_id run-20261115-..., job_id job-...-1
get_run {"run_id": "run-...", "since_seq": 0, "wait_s": 30}     (repeat with since_seq = last_seq)
  -> status done, verdict certified, best_variant_id v4-s3
compare_variants {"run_id": "run-..."}
  -> v4-s3, v4-s2, v4-s1 certified, 9 of 9 checks pass; v1-s1, v1-s2, v1-s3 not certified, 5 of 9
get_outputs {"run_id": "run-...", "variant_id": "v4-s3"}
  -> BOM rows (catalog id, qty, kg, vendor, source URL, role)
```

The slice brief `simple-3u-amateur-relay` ends "No certified layout" (see `v4/README.md`, Known limits). That is an
answer, not an error. `certify_layout` on its best variant lists the failures (`layout_validated`,
`engineering_violations`, `com_offset_max_mm`), and `explain_check` gives each one's measured value, limit and hint.

### Watching a session live

Every tool call (and every `t2s4` command, and every REST call) appends one line to `<V4 data>/activity.jsonl`
(contract `t2s-activity/1`): `seq` (1, 2, 3 ... with no gaps, across processes), `ts`, `via` (`mcp`, `cli`, `rest`
or `browser`), `op`, `phase`, `run_id`, `variant_id`, `reason`, shortened `args`, `ok`, a one-sentence `summary`,
`error` and `ms`. A brief given as a file also gets `args.brief_path`, relative to the repo root. A call still running
after about a second writes a `begin` line first (start_run's has `run_id` null: the id is made inside the call). Paths in it are relative to
the repo root, and it holds no home folder or user name. While a variant packs, the pool worker appends the best
layout so far to `variants/<id>/steps.live.jsonl` (contract `t2s-live-steps/1`, at most about 5 lines a second, the
final best always): `k`, `evals`, `evals_budget`, `placed`, `total`, `placements` (the variant's own placement shape),
`unplaced`, `moved` and a plain `note`. The last line is the stored final layout. A variant waits as `queued` until a
worker takes it; then the run gets a `variant.started` event (packer, seed, budget), so a `get_run` long-poll wakes
when packing starts as well as when it ends. Writing the lines costs well under
1% of the search (measured 0.01% to 0.07% of pack time). The V4 app's live screen (`/` with no query) follows both;
the server's instructions ask the agent to give the person that link at the start of a session and to fill `reason`.

The same operations over REST:

```sh
cd backend && PYTHONPATH=../v4/server uv run --frozen python -m t2s_v4.api          # http://127.0.0.1:8769
curl -s -X POST localhost:8769/api/v4/briefs/validate -H 'content-type: application/json' \
     -d '{"brief": "benchmarks/briefs/simple-3u-amateur-relay.json"}'
curl -s -X POST localhost:8769/api/v4/runs -H 'content-type: application/json' \
     -d '{"brief": "benchmarks/briefs/simple-3u-amateur-relay.json"}'
curl -s 'localhost:8769/api/v4/runs/<run_id>?since_seq=0&wait_s=30'
curl -s localhost:8769/api/v4/runs/<run_id>/compare
```

Routes: `POST /api/v4/briefs/validate`, `POST /api/v4/runs`, `GET /api/v4/runs/{run_id}`,
`GET /api/v4/runs/{run_id}/compare`, `POST /api/v4/runs/{run_id}/variants`, `POST /api/v4/runs/{run_id}/proposals`,
`GET /api/v4/runs/{run_id}/variants/{variant_id}` (get_variant),
`GET /api/v4/runs/{run_id}/variants/{variant_id}/steps` (get_steps),
`POST /api/v4/runs/{run_id}/variants/{variant_id}/certify`,
`GET /api/v4/runs/{run_id}/variants/{variant_id}/checks/{check}`,
`GET /api/v4/runs/{run_id}/variants/{variant_id}/outputs/{kind}`, `GET /api/v4/catalog?category=&query=` (list_catalog), `GET /api/v4/packers?run_id=` (list_packers), `GET /api/v4/runs/{run_id}/pipeline?variant_id=&detail=` (get_pipeline), `POST /api/v4/briefs/check` (check_design), `POST /api/v4/call/{operation}` (any operation,
body = its input, plus an optional `reason`), `GET /api/v4/activity?since_seq=&wait_s=&limit=200` (the activity feed:
`{items, last_seq}`, long-polls up to 30 s), `GET /api/v4/runs/{run_id}/variants/{variant_id}/live?since_k=&wait_s=`
(live packing lines: `{items, done}`, long-polls up to 30 s; a queued variant answers `{"items": [], "done": false}`),
`GET /api/v4/runs?limit=20` (recent runs, newest first: `{runs: [{run_id, title, status, started_at, form_factor}]}`), `GET /api/v4/files/{buildlogs|runs}/{path}` (a file V4 wrote, read-only: the run record page and the
run files it links to, so the app can open the record) and `GET /api/v4/health`. A request with the header `X-T2S-Client: browser` is logged as `browser`, and the browser's
read-only calls are not logged at all, so its own polling never floods the feed. Errors use the same payload, with status 400 (invalid), 404 (unknown run,
variant or check), 409 (not ready), 422 (unsupported brief) or 500 (internal). OpenAPI docs are at `/docs`.

## Claude Code end to end

`v4/e2e/claude_mcp_e2e.sh` asks Claude Code (sonnet, `--max-turns 40`, 15-minute timeout) to certify a brief with
only the t2s-v4 tools and to end with `RUN_ID`, `VARIANT_ID` and `VERDICT` lines. `v4/e2e/verify_claude_run.py` then
decides pass or fail without trusting that text. The run's brief must be the brief asked about, and the claimed
variant must be certified in `variant.json` with every check passed. `events.jsonl` must hold its `certify.verdict`,
and `certify_layout`, re-run through `service.call` on the same folder, must agree. That re-run only re-scores the
stored `geometry.json`, so the verifier also validates each certified layout again from scratch: a fresh run of the
same brief in a separate data folder, then `propose_layout` with the same parts and poses, so V3's Validator runs again
on today's code. For an infeasible brief (`--expect rejected`) no variant may be certified and the model must not
claim one.

The recorded session and the `claude`-marked test use the V4 demo brief
(`v4/fixtures/briefs/v4-demo-3u-small-modules.json`), not a benchmark brief. The plan's "certifies a benchmark brief"
is met by the tool-design cells A and B, which certified the benchmark brief `simple-3u-amateur-relay` with only MCP
tools (`docs/agent/evidence/phase3/tool-design/`). Pass `--brief benchmarks/briefs/simple-3u-amateur-relay.json` to
run the script on it.

```sh
. tools/env.sh                                    # from a worktree: the main checkout's tools/env.sh
v4/e2e/claude_mcp_e2e.sh                          # the demo brief, design A, into docs/agent/evidence/phase3/mcp-e2e
v4/e2e/claude_mcp_e2e.sh --brief benchmarks/briefs/infeasible-3u-mass-cap-1kg.json --expect rejected --design B --out /tmp/x
T2S_V4_CLAUDE_E2E=1 PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests/test_claude_e2e.py -m claude   # from backend/
```

`--design` picks the interface: A is all ten tools of the time with structured failures, B is all ten with plain-text failures,
and C is only `start_run`, `get_run` and `compare_variants`. The result of the recorded session is in
`docs/agent/evidence/phase3/mcp-e2e/`. The comparison of the three designs is in
`docs/agent/evidence/phase3/tool-design/README.md`. Its `total_cost_usd` and token counts are Claude Code plan usage,
not app API spend.

In that comparison, designs A and B both certified `simple-3u-amateur-relay`. The automatic run ends "No certified
layout" on that brief, with the centre of mass 25.1 mm off along x. Each model took a V4 variant's placements from
`get_variant`, moved boards along +x and passed them back as poses to `propose_layout`, and `certify_layout`
certified the new variant. Design C has no tool to change a layout, so it could only report the failure. A and B
tied (one session per cell), so structured feedback stays the default and `feedback="plain"` stays as an ablation
option.

## Tests

```sh
. tools/env.sh && cd backend
PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests/test_mcp_tools.py ../v4/tests/test_api.py ../v4/tests/test_mcp_e2e.py ../v4/tests/test_claude_e2e.py
PYTHONPATH=../v4/server:..:src uv run --frozen python -m pytest ../v4/tests -m slow     # adds the demo brief end to end
```

`test_claude_e2e.py` always runs its verifier tests. Its real Claude Code session is marked `claude` and skipped
unless `T2S_V4_CLAUDE_E2E=1`.
