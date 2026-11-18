# 03 MCP migration: V3's 16 tools and what replaces them in V4

V3's MCP server `text-to-spaceship` (`backend/src/t2s/client/mcp_server.py`, started by `backend/run_mcp.py`) stays
as it is. Its 16 tools keep their names and keep working against the V3 app on :8768. V4's server `t2s-v4`
(`v4/server/t2s_v4/mcp_server.py`, started by `v4/t2s4-mcp`) is a second server next to it, not a rename. Nothing in
this document changes V3; it records which V4 operation does each job now and which jobs only V3 can do yet.

Sources: the V3 server and `client/core.py` / `client/research.py` as they are on this branch, the inventory in
`00-orientation.md` section 4, and the V4 service (`v4/server/t2s_v4/service/core.py`, `contract.py`).

## How the two servers differ

| | V3 `text-to-spaceship` | V4 `t2s-v4` |
|---|---|---|
| Needs | the V3 app running at `T2S_URL` (13 of 16 tools); the three research tools read files | nothing running: V4 imports V3's engine in process and packs in its own process pools |
| State | one global "current project" in the app; every layout tool acts on it, so parallel runs are unsafe | every call names a `run_id` (and a `variant_id`); runs are folders under `v4/data/runs/` |
| Long work | `run_layout` blocks for up to about 900 s (300 s search plus part analysis), with no job id, progress or cancel | `start_run` returns a `run_id` at once; `get_run(since_seq, wait_s<=30)` long-polls the event log |
| Input schemas | loose: `answer_question.value` is `Any`, `get_design.detail` and `search_catalog.category` are free strings; unknown fields are ignored | strict: unknown fields are refused, enums are enums, units are in field names (`budget_evals`, `wall_limit_s`, `position_mm`) |
| Errors | `ToolError(str(exc))`: one line of text, either "The app is not running at <url>. Start it with ./start.sh ..." or the API's `detail` string | a tool error whose text and `structuredContent` are `{"error": {"code", "message", "valid_values?"}}` with codes such as `invalid_brief`, `unsupported_brief`, `unknown_part`, `unknown_check`, `not_ready` |
| Check results | Builder checks with a fix sentence (`get_design`); layout `engineering_violations` as text (`get_layout`) | every check with `measured`, `limit`, `unit`, `parts`, `source` and `conclusive`, and each failure with a `hint` (`feedback="structured"`), or one sentence each (`feedback="plain"`) |
| Certified | no tool says it; `/proof` and `/final` are REST only | `certify_layout`, decided by the one gate `benchmarks.runner.score()` |
| Resources and prompts | none; the rules live in the `INSTRUCTIONS` string | 4 resources (brief schema, catalog, check rules, form factors) and the `design_from_brief` prompt |
| Annotations | `readOnlyHint` READ or EDIT | `readOnlyHint`, `idempotentHint`, `destructiveHint=false` on all ten |

## Tool by tool

"Error" is what the tool returns when it cannot do the job. For every app tool in V3 that includes the
"app is not running" message when the app is down; the column lists what else can come back.

### Builder (mission statement to architecture)

| V3 tool | What it does, inputs and outputs | Name and description | On error | V4 replacement |
|---|---|---|---|---|
| `app_status` | No inputs. Returns the current project, its size and envelope, part count, and whether the layout search runs (time and recommended minimum). | Clear. | App down only. | None as such: V4 has no global project. `get_run(run_id)` gives one run's status. Kept in V3. |
| `list_designs` | No inputs. Returns saved Builder designs (id, name, last change). | Clear. | App down only. | Kept in V3, no V4 equivalent yet. V4 has no `list_runs` tool; runs are folders under `v4/data/runs/`. |
| `start_design` | `statement` (plain words), `name?`. Returns what the app understood, the next question (options, unit, range, default with why) and the open questions. | Good, with an example. "design" here means the Builder architecture, not the layout, which the name does not say. | API `detail` text (for example an empty statement). | Kept in V3, no V4 equivalent yet. V4 starts from a written `t2s-brief/1` brief; the planned `draft_brief` (spec) would turn V3's questionnaire into a brief. |
| `answer_question` | `design_id`, `qid`, `value: Any`, `unknown: bool`. Returns the next question. | Clear text, weak schema: `value` has no type, and valid `qid`s are only in the previous result. | API `detail` (unknown qid, value out of range). | Kept in V3, no V4 equivalent yet (`draft_brief`). |
| `accept_defaults` | `design_id`. Answers every open question with its default and returns all requirements with their origin. | Clear; it says each default is ASSUMED. | API `detail` (unknown design). | Kept in V3, no V4 equivalent yet. |
| `get_requirements` | `design_id`. Returns requirements so far, next question, completeness. | Clear. | API `detail`. | Kept in V3, no V4 equivalent yet. A brief's fields play this role in V4 (`validate_brief`). |
| `get_design` | `design_id`, `detail?` in `checks`, `calcs`, `trade` or `slot:<id>`. Returns size and why, orbit, picks with reasons, checks with fixes. | Rich. `detail` is a free string with a small grammar (`slot:<id>`) instead of an enum plus a `slot` field. | Client-side text: "unknown detail ...: use checks, calcs, trade or slot:<id>" or "no slot ...; slots are ...". | Partly. V4's `start_run` runs V3's Builder in process to fill subsystems the brief names no part for, and the `parts.chosen` event gives each part's `source` (brief, builder, default) and `reason`. The Builder's sizing checks, calculations and size trade are not exposed by V4. Kept in V3. |
| `search_catalog` | `category?` (free string), `text?` (all words must match). Returns compact rows: mass, size, power, price, CAD availability. | Clear. Category ids are not listed in the schema. Rows give `mass_kg` where the library tools give `mass_g`. | API `detail`. | Partly: resource `t2s-v4://catalog` lists every part (id, category, name, `mass_kg`, `dims_mm`, CAD availability, `v4_can_pack`) in one read, with no filter. No V4 search tool yet (gap below). |
| `get_component` | `component_id`. Returns every published value with its source, and what the maker does not publish. | Clear. "component" here, "part" in `choose_part`'s name. | API `detail` (unknown id). | Resource `t2s-v4://catalog/{catalog_id}` (the catalog entry in full). |
| `choose_part` | `design_id`, `slot`, `component_id` (or none to empty the slot), `qty`. Returns the design again. | Clear; name says part, argument says component. | API `detail` (unknown slot or part). | `propose_layout(run_id, parts[{part_id, qty}])`: a whole part set as a new variant, packed and certified. V4 has no slots; the brief's slot and subsystem carry over for its own parts. |
| `send_to_layout` | `design_id`. Sends the parts to the optimiser as a new project and switches the app (the browser reloads). Returns parts sent, parts not packed, warnings. | The side effect (it replaces what the app shows) is in the text but the tool is marked EDIT, not destructive. | API `detail`: refused, with the reason, when a part cannot fit. | `start_run(brief)`. A brief V4 cannot run comes back as `unsupported_brief` with the reason, an invalid one as `invalid_brief` with the first error path; parts that do not fit are `note` events, and the fit proof becomes a `conclusive` failed check. |

### Layout

| V3 tool | What it does, inputs and outputs | Name and description | On error | V4 replacement |
|---|---|---|---|---|
| `run_layout` | `max_seconds?`. Runs the search on the current project, pauses it, returns the best layout. Blocks up to 300 s of search plus up to 600 s of part analysis, polling every 2 s. | The description says it takes that long. A 15-minute blocking call outlasts many clients' tool timeouts, and there is no progress or cancel. | API `detail`, or an httpx timeout as text. | `start_run` (returns at once) plus `get_run(since_seq, wait_s)` to follow it; `generate_variants` for more seeds, another packer or another size. Each run is bounded by `budget_evals` and `wall_limit_s` per variant, and each tool call by its own time limit. |
| `get_layout` | `layout_id?` (the best validated by default). Returns status, algorithm, metrics, score and engineering violations as text. | Clear, but it acts on the global current project. | API `detail` (no layout yet). | `compare_variants(run_id)` (ranked rows), `certify_layout(run_id, variant_id)` (the verdict and each check), `get_variant(run_id, variant_id)` (placements and geometry), `explain_check` (one check's rule, measured, limit, source, parts and hint). |

### Research (Dadmehr's data, no app needed)

| V3 tool | What it does, inputs and outputs | Name and description | On error | V4 replacement |
|---|---|---|---|---|
| `query_nesting_benchmark` | `category?`, `k?`, `algorithm?`, `top=5`, `order_study`. Leaderboard, per-group top algorithms with 99% CIs, an algorithm's card, or the order study. | Accurate but overloaded: four modes in one tool, chosen by which arguments are set. | Text such as "No category ... Categories: ...", or a pointer to the branch and worktree when the bench folder is missing. | Kept in V3, no V4 equivalent yet. It reads files only, so it works whether or not the app runs. |
| `search_parts_library` | `text?`, `category?`, `max_mass_g?`, `fits_within_mm[3]?`, `source_type?`, `limit=25`. Matching library parts, or counts per category with no filter. | Clear; units in names. | Text: unknown category, "fits_within_mm takes three numbers ...", or the missing-folder pointer. | Kept in V3, no V4 equivalent yet. V4 cannot pack library parts: a brief naming one is `unsupported_reason` "library parts". |
| `get_library_part` | `part_id`. One library part in full, with sources and its STEP/STL folder. | Clear. | "No part ... in the parts library. Find ids with search_parts_library." | Kept in V3, no V4 equivalent yet. |

### Summary of the map

| V3 tool | V4 |
|---|---|
| `app_status` | none (no global project); `get_run` per run |
| `list_designs` | kept in V3, no V4 equivalent yet |
| `start_design`, `answer_question`, `accept_defaults`, `get_requirements` | kept in V3, no V4 equivalent yet (planned `draft_brief`) |
| `get_design` | partly: the `parts.chosen` event of `start_run` (Builder picks with reasons); checks, calcs and trade kept in V3 |
| `search_catalog` | partly: resource `t2s-v4://catalog` (no filter) |
| `get_component` | resource `t2s-v4://catalog/{catalog_id}` |
| `choose_part` | `propose_layout` (part set per variant) |
| `send_to_layout` | `start_run` |
| `run_layout` | `start_run` + `get_run`; `generate_variants` |
| `get_layout` | `compare_variants`, `certify_layout`, `get_variant`, `explain_check` |
| `query_nesting_benchmark`, `search_parts_library`, `get_library_part` | kept in V3, no V4 equivalent yet |

V4 adds what V3 had no tool for: `validate_brief`, `certify_layout`, `explain_check`, `compare_variants`,
`get_variant`, `get_outputs` (BOM), `get_steps` (the recorded placement order and search improvements of one
variant, read-only, also `GET .../variants/{variant_id}/steps` and `t2s4 steps`), structured failures with hints, and
the resources and prompt.

## What V4 still lacks against plan 3c item 2

Item 2 lists the operations one shared API should cover. Status on this branch (`t2s/v4-3c`):

| Operation | V4 now | Status |
|---|---|---|
| validate a brief | `validate_brief` | done |
| search the parts catalog | resources `t2s-v4://catalog` and `.../{catalog_id}`; `list_catalog(category?, query?)` (read-only, also `GET /api/v4/catalog` and `t2s4 catalog`, added for the Brief screen's picker) | **partial**: `list_catalog` filters by category and words only; the planned `search_parts(text, subsystem, max_mass_kg, fits_within_mm)` is not built. Library parts are neither searchable nor packable in V4 |
| propose a layout | `propose_layout` (parts, optional poses) | done |
| certify a layout | `certify_layout` (the one gate) | done |
| generate variants | `start_run` (6), `generate_variants` | done |
| compare variants | `compare_variants` | done |
| explain a check result | `explain_check` | done |
| mounting hardware / BOM / drawings | `get_outputs(kind="bom")` | **partial**: BOM only. Stage 2 bracket reserves are modelled in packing and certification, but no tool lists the brackets or fasteners; no drawings |
| generate a build log | `generate_build_log` (`run_id`, `out_dir?`; writes one static `index.html`) | done (Phase 4) |
| generate a custom part | `generate_part` (`kind`, `script`, `material`, limits; sandboxed build123d) | done (Phase 5, merged in t2s/v4-fix2) |
| export STEP/GLB | none | **gap**: a run folder holds `parts/*.stl` and `variants/<id>/geometry.json`, but no tool exports a layout as STEP, GLB or an STL bundle (V3 serves an STL zip over REST only) |

Other gaps found in this audit:
- No `list_runs`: an agent that loses a `run_id` cannot find it again through MCP.
- No brief drafting: a user without a written brief still needs V3's questionnaire (`start_design` and friends).
- A run is driven by the server process that started it. If the MCP server stops, the run stays `running`.
- `feedback` is chosen per run by the caller. For interface experiments the server can fix it with
  `T2S_V4_MCP_FEEDBACK=structured|plain`, which also removes the parameter from `start_run`'s schema
  (see `docs/agent/evidence/phase3/tool-design/`).

## Conventions kept from the stub

One service function per operation, exposed as MCP tool = CLI command (`v4/t2s4`) = REST route (`/api/v4/...`).
Tools carry `readOnlyHint`. Long work returns a run polled with `get_run(wait_s)`. The planned operations that are
not built yet (`draft_brief`, `search_parts`, `export_layout`) keep the
inputs and outputs sketched in the spec's stub; they move here into the table above as they land.
