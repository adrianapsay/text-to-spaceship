# Design-brief benchmark

A fixed set of design briefs and one command that runs them through a T2S backend and scores every result with the
same hard gate. It exists so that V3, V4 and any model or checker setting can be compared on the same tasks
(plan Phase 1; PLE hard-constraint gate, `docs/agent/resources/ple-benchmark.md`; Hartmann on multiples and
replicable runs, `docs/agent/resources/hartmann-systems-paper.md`).

Results are concept-level. A certified layout passed the checks listed below and nothing more. Launch loads,
vibration, thermal, power over an orbit and pointing are not checked, and nothing here is flight-ready.

## Headline metric

Two numbers, always reported together:

1. **Feasible briefs fully certified (%)**: the share of feasible briefs whose run ended with every hard check
   passing. One failed check means not certified. Briefs the backend cannot express (unsupported) and runs that
   broke (error, timeout) count as not certified.
2. **Infeasible briefs correctly rejected (%)**: the share of infeasible briefs whose run ended not certified and
   with at least one conclusively failed check as the reason. Unsupported and errored runs do not count as
   rejections, because the system never said no. Neither do inconclusive failures (a step that did not run, a value
   that cannot be computed or verified, a search that found no layout in its time, a check the backend did not
   report): "could not check" is not "no". The summary also says how many were rejected for the expected reason.

The **share of individual checks met** is stored per brief and averaged in the summary as a diagnostic. It is never
the headline: PLE's top agent met 91% of individual constraints while only 41% of its deliverables cleared every
hard check. The summary also flags any infeasible brief that was certified, since that means a check is missing or
wrong.

## Brief format (`t2s-brief/1`)

One JSON file per brief in `briefs/`, named `<id>.json`. The pydantic model is `brief.py` and its JSON Schema is
`schema/brief.schema.json`. Units are in the field names.

| Field | Type | Meaning |
|---|---|---|
| `format` | `"t2s-brief/1"` | Format version (optional, this is the default). |
| `id` | slug | Lower-case letters, digits and dashes. Must match the file name. |
| `title` | text | Short name for tables. |
| `category` | `simple`, `tight_fit`, `deployables`, `user_parts`, `infeasible`, `custom_container` | The set the brief belongs to. `infeasible` goes with `expected.feasible = false` and only with it; `custom_container` needs a `container`. |
| `difficulty` | 1 to 5 | 1 easy, 5 hard. |
| `mission_summary` | text | The mission in plain words, as a user would type it. V3 reads it with keyword rules. |
| `form_factor` | `1U`, `1.5U`, `2U`, `3U`, `6U`, `12U` or `choose` | The CubeSat size, or `choose` to let the system pick. With a `container` it must be `choose`. |
| `container` | object or absent | A custom container in place of a CubeSat size: a plain rectangular box (see below). |
| `required_parts` | list | Parts that must fly. Each entry is exactly one of the three kinds below, plus `qty` (1 to 12, default 1) and optional `slot` and `subsystem`. |
| `constraints` | object | Hard limits a certified result must meet (all optional, see below). |
| `preferences` | object or null | Soft wishes, never pass/fail (see below). |
| `expected` | object | The correct answer (see below). |
| `notes` | text | Anything a reviewer should know: why the brief exists, traps planted in it. |

The three kinds of required part:

| Kind | Fields | Where the id comes from |
|---|---|---|
| Builder catalog part | `catalog_id` | `backend/src/t2s/builder/catalog/data/*.json` (70 parts), or `search_catalog` over MCP. |
| Library part | `library_id` | Dadmehr's 436-part library, `search_parts_library` over MCP. Mass there is in grams. |
| User part | `stl_path`, `mass_g`, `name` | An `.stl` file in this repo (repo-relative path, mm units) with the mass of one unit in grams. |

`slot` names a V3 Builder slot (`payload`, `adcs`, `wheels`, `magnetorquer`, `star_tracker`, `sun_sensor`, `gnss`,
`obc`, `eps`, `battery`, `solar`, `radio_ttc`, `antenna_ttc`, `radio_data`, `antenna_data`, `propulsion`,
`structure`). Leave it empty and the V3 adapter picks the first free slot for the part's category; set it for radios
and antennas when the job matters (a camera goes to `payload`, a radio to `radio_ttc` then `radio_data`).

`subsystem` and `constraints.required_subsystems` use one vocabulary: `payload`, `adcs`, `power`, `comms`, `obc`,
`gnss`, `propulsion`, `structure`.

A custom container lets another team pack its own enclosure, such as a UAV avionics bay or a lab case. It is a plain
box, not a CubeSat frame: no rails, end plates, harness channel or brackets are modelled or checked.

| Field | Unit | Meaning |
|---|---|---|
| `container.inner_mm` | mm | Inside size x, y, z, each a JSON number from 10 to 20,000 (20 m). Parts pack from the -z face, so z is the height of a box that sits on a floor. |
| `container.wall_mm` | mm | Optional wall thickness, 0 to 1,000. It only sets the outer size that is drawn; walls are not modelled. |
| `container.name` | text | Optional, 1 to 80 characters, e.g. `UAV avionics bay`. |
| `container.com_box_mm` | mm | Optional centre-of-mass box: half-widths x, y, z about the container centre, each above 0 and at most half the inside size. The packed parts' centre of mass must sit inside it. |

```json
"form_factor": "choose",
"container": {"name": "UAV avionics bay", "inner_mm": [300, 200, 120], "wall_mm": 2, "com_box_mm": [15, 15, 60]}
```

V4 runs such a brief at form factor `custom`. It packs exactly the brief's parts, with no Builder fill and no frame.
The part gap is the larger of 2.2 mm and `min_clearance_mm`, and parts stay 1.2 mm inside the walls. V3 reports
the brief as unsupported. A CubeSat frame (`structure` catalog part) cannot go in a custom container. Examples are
`briefs/custom-container-uav-avionics-bay.json` and `briefs/custom-container-flatsat-lab-case.json`.

Constraints:

| Field | Unit | Checked as |
|---|---|---|
| `max_mass_kg` | kg | Total spacecraft mass at or under this. V3 uses the Builder's mass budget (parts plus harness allowance, before the design margin). When parts have no published mass, a sum under the limit fails as "cannot verify" and names them; a sum already over the limit fails outright. |
| `com_offset_max_mm` | mm | Distance from the layout's centre of mass to the target point at or under this. V3 uses the layout's `com_error_mm`. |
| `min_clearance_mm` | mm | Smallest gap between packed parts at or over this. V3 checks it only when the layout reports `min_clearance_mm`; otherwise the check fails as "cannot verify", so leave it out of briefs meant for V3 unless that is the point. |
| `required_subsystems` | list | Each named subsystem has at least one part in the design. |

Preferences are the V3 trade sliders, each 0 to 1 (`cost_performance`, `mass_capability`, `power_efficiency`,
`reliability_cost`, `imaging`, `packaging`), plus `lifetime_years` and a free-text `note`.

Expected answer:

| Field | Meaning |
|---|---|
| `feasible` | Whether a correct system can deliver a certified layout. |
| `reason` | Why. Required when `feasible` is false: the "no" a correct system should give, with numbers and sources. |
| `failing_checks` | Optional, infeasible briefs only. Check names whose failure is the right reason. The runner records whether any of them failed (`reason_matches_expected`); it does not change the headline. |

Copy `briefs/simple-3u-amateur-relay.json` or `briefs/infeasible-3u-multiscape200.json` to start a new brief.

## Checks (runner vocabulary)

A backend reports checks and the runner decides. A brief is **certified** only when there is no error, the backend
could express it, it reported at least one check, every check passed, and every check the brief requires is
present. The required ones are `layout_validated`, `engineering_violations` and `all_parts_placed` always, plus
`form_factor` (unless `choose`), `container` (when the brief gives one), `required_parts` (when parts are listed) and
one per stated constraint (the V4
spec's set M). A required check the backend did not report is added as failed ("not checked by the backend",
inconclusive), so a backend cannot pass by staying silent.

Each check carries `conclusive` (default true; stored only when false). An inconclusive failure still blocks
certification, but it does not count as a rejection and is not matched against `failing_checks`.

| Check | Passes when |
|---|---|
| `layout_validated` | The packer returned a layout marked Stage 2 VALIDATED (ENGINEERING-CONSTRAINED) for the current inputs. A Stage 1 VALIDATED layout (idealized rail envelope; no 2 mm walls, 8.5 mm rails or 1.2 mm clearances) fails, inconclusively. |
| `engineering_violations` | That Stage 2 layout lists no engineering violations. Without a Stage 2 layout it fails as "not checked". |
| `all_parts_placed` | The layout holds every part sent to it. |
| `builder_checks` | No Builder compatibility check is "incompatible". Checks with insufficient information are counted in the detail but do not fail. |
| `builder_hard_checks` | The Builder lists no hard failure for the chosen size. |
| `form_factor` | The design is the size the brief asks for. |
| `container` | The design is packed in the brief's custom container (a plain box, not a CubeSat frame). |
| `required_parts` | Every required part is in the design in the asked quantity. |
| `required_parts_sent` | Every required part reached the packer hand-off (packed, or listed as external hardware or frame). |
| `send_to_layout` | The design could be handed to the packer. A refusal carries the app's reason. |
| `part_geometry_known` | Every packed part has a published size. A part without one is packed as a 20 mm placeholder cube (`builder/cad.py`), so its fit was never checked; the check fails (inconclusively) and lists them. The user's own payload block is exempt. |
| `max_mass_kg`, `com_offset_max_mm`, `min_clearance_mm`, `required_subsystems` | The brief's constraint holds, measured from data the app returned. |

## How to run

The V3 backend drives the running app over HTTP, so start the app first (`./start.sh`, port 8768). Running the
benchmark switches the app to a new project per brief (the browser reloads), and the layout tools act on the app's
one global project, so briefs run one at a time and nothing else should use the app during a run.

```bash
. tools/env.sh                       # from the main checkout: points uv at the project toolchain
cd backend
uv run --frozen python ../benchmarks/run.py                                  # every brief, 60 s layout search each
uv run --frozen python ../benchmarks/run.py --only simple-3u-amateur-relay --seconds 30
uv run --frozen python ../benchmarks/run.py --retry-errors                   # resume, re-running errored briefs
```

Options: `--only` (repeat or comma-separate ids), `--seconds` (layout search per brief, default 60), `--timeout`
(per brief, default 1200 s), `--config` (name in the results file, default `v3-baseline-<seconds>s`), `--date`,
`--out`, `--briefs`, `--url` (default `T2S_URL` or `http://127.0.0.1:8768`), `--fresh` (start a new file and keep
the old one as `.bak.json`).

Output goes to `results/<date>-<config>.json` and a Markdown summary with the same name. The JSON file is rewritten
after every brief, so a stopped run loses nothing. Running the same command again resumes: briefs already in the
file are skipped, unless the brief file changed since (its SHA-256 differs), in which case the old record moves to
`superseded_records` and the brief runs again. Records of briefs that no longer exist move to `orphaned_records`
and are left out of the headline. `not_run` lists current briefs with no record yet.

Each brief has a deadline. The V3 adapter checks it between steps (and shortens the layout search to fit), and
records a timeout if it passes. If a backend does not return at all within the timeout plus two minutes of grace,
the runner records a timeout and stops the whole run, because that run may still be using the app's global project.
The same command resumes it later. Before the first brief the runner asks the app for its status and stops with the
app's message if it is not reachable.

Each record holds `certified`, `correctly_rejected` (infeasible briefs), `failed_checks` (check and detail),
`checks` (with measured value and limit where there is one), `constraints_met_share`, `iterations`,
`wall_time_s`, `model`, `tokens`, `cost_usd`, `backend` (name and version), `error`, `unsupported_reason`, `info`
(design id, project, layout id and metrics, steps taken) and the brief file's SHA-256. The file header stores the
backend settings, the repo commit, Python version, platform and command line, so a run can be repeated or audited.

## How to test

```bash
cd backend && uv run --frozen pytest tests/test_benchmarks.py
```

The tests cover the format round trip, the committed schema being current, every brief file (catalog ids exist,
slots take the part's category, STL paths exist), the runner's headline with a fake backend (including resume,
timeouts and the missing-check gate), the V3 adapter's mapping with a mocked client, and the adapter's Builder
steps against the real API in-process with the layout search stubbed. None needs the app running or an API key.

After changing `brief.py`, regenerate the schema:

```bash
cd backend && uv run --frozen python ../benchmarks/brief.py --write-schema
```

## Backends

`backends/base.py` defines the interface: a `Backend` has `name`, `version`, `model`, `describe()` and
`run_brief(brief, deadline) -> Outcome`, and may have `preflight()`. An `Outcome` carries the checks, iterations,
tokens, cost, and an `unsupported_reason` or `error`. V4 plugs in by adding a module beside `v3.py` and a
`--backend` choice in `runner.py`; the brief format and scoring stay the same.

### V3 adapter (`backends/v3.py`), the deterministic baseline

No LLM. The model is recorded as "none (deterministic V3 baseline)", with zero tokens and zero cost. Through
`t2s.client.core.T2S` it runs `start_design(mission_summary)`, `accept_defaults`, sets the size and sliders with the
existing `PATCH /api/builder/designs/{id}/prefs` endpoint, `choose_part` for each required catalog part, reads
`get_design` (summary, checks and mass budget), `send_to_layout`, selects Stage 2 with `PUT /api/settings
{"stage": 2}` (a sent project starts at the idealized Stage 1, which cannot certify), then `run_layout(seconds)` and
`get_layout`. Each record's `info` holds the layout's stage and verdict, the Builder's count of checks with
insufficient information (`builder_unknown_checks`) and the placeholder parts; the summary table shows the first
two per brief.

What it cannot express, recorded as unsupported with the reason and counted as not certified:

- Library parts (they cannot go in a Builder slot) and user STL parts (the app takes STL only through
  `POST /api/parts` on the layout project, outside the Builder's mass budget and checks; not wired up here).
- 1U, 1.5U and 2U packing: V3 packs only 3U, 6U and 12U. A `choose` brief where the Builder picks a smaller size is
  unsupported for the same reason.
- Two required parts that need the same single slot with no free alternative (V3 has one part type per slot).
- Preferences other than the sliders and lifetime (the free-text `note` is not sent).

Other things to know: the mission is read with keyword rules, every other question takes its default, and the
Builder may add or swap parts that the brief did not mention.

Why V3 rarely certifies a brief (found in the Phase 1 review, 2026-11-15; each is a "could not check", not a "no"):

- The Builder adds CubeSpace CR0004 magnetorquer rods to most 3U and 6U designs. They have no full published size,
  so V3 packs them as 20 mm placeholder cubes and `part_geometry_known` fails. The only other magnetorquer in the
  catalog (GST-600) needs 5.5 V and 3.6 V, which no EPS with a published size gives.
- The Builder's deployable solar panels (GomSpace DSP, EnduroSat 6U panel) have no published mass, so
  `max_mass_kg` cannot be verified when the Builder picks them.
- A sent project starts at Stage 1; the adapter selects Stage 2, where the frame model leaves 93.6 mm of room
  across a 3U, so 90 to 96 mm modules stand on edge and often fail the mounting-reach rule. In the 2026-11-15
  baseline (60 s searches) every 6U and 12U brief except the 65 % full thruster relay reached a Stage 2 VALIDATED
  layout, and no 3U brief did. The app recommends far longer Stage 2 searches (it showed 5930 s for a 3U). The packer's frame, centre-of-mass convention and
simplified shapes are listed per run in `info.not_enforced_by_optimiser`.

### V4 driven by Claude Code (`backends/v4_claude.py`, `--backend v4-claude`)

The agent is Claude Code headless on the user's Claude plan, because the app's own agent loop needs an API key that
this project does not have. For each brief V4 supports, the backend runs one `claude -p` session the way
`v4/e2e/claude_mcp_e2e.sh` does: `--strict-mcp-config --mcp-config v4/mcp.json --tools ""`, only the ten t2s-v4
design tools allowed (design A of the 3c comparison, structured feedback), `--model sonnet --max-turns 40
--output-format json`, a 15-minute hard timeout and its own `T2S_V4_DATA` folder under `v4/data/agent-bench/`.
A fixed prompt asks it to certify the brief or conclude that it cannot be certified, and why. Briefs V4 marks
unsupported get no session.

The model's answer is never the score. The backend reads the brief's data folder, ranks the variants of runs of the
benchmark brief by the stored gate, validates the best one again from scratch (a fresh run, then `propose_layout`
with the same parts and poses, as `v4/e2e/verify_claude_run.py` does) and reports that fresh `certify_layout`'s checks,
so the runner's `score()` makes the certified call. Runs of any other brief are set aside. For an infeasible brief
only a conclusive failure counts as a rejection. Each record's `info` holds the session's turns, tokens and
`total_cost_usd` (`claude_code_plan_usage`, plan usage, not app spend), the agent's claimed verdict and the signals
that look like gaming (a run of another brief, a dropped brief part, parts the brief did not ask for, a stored
certificate that does not survive re-validation, a claim the gate does not back).

```bash
uv run --frozen python ../benchmarks/run.py --backend v4-claude --config v4-claude-sonnet --max-sessions 14 \
    --evidence ../docs/agent/evidence/phase3/agent-bench --only simple-3u-amateur-relay
```

Tests use a fake `claude` and run no session: `v4/tests/test_bench_v4_claude.py`.

## What surprised us (failure taxonomy, 2026-11-15 results)

Inspired by Hartmann's "what surprised us" (`docs/agent/resources/hartmann-systems-paper.md`). Counted from the three
results files in `benchmarks/results/2026-11-15-*.json`, feasible briefs only.

- **No feasible brief failed conclusively.** In all three configs, every failed check on a feasible brief was
  inconclusive: the search found no layout, or a part's size or mass is unpublished. None was proven impossible.
- **Most common inconclusive failures:** `layout_validated` (V3 6, V4 rules 7, V4 + Claude 6) and
  `engineering_violations` (6, 6, 5). The usual cause is a part that can't be mounted, or a PC/104 board that
  only fits on edge in the 3U frame model's 93.6 mm room.
- **Unknown geometry:** V3 runs with `part_geometry_known` failing on 9 feasible briefs (Builder-added CR0004 rods
  packed as placeholders). V4 refuses those 4 briefs as unsupported instead of packing a placeholder.
- **Mass and centre of mass:** `max_mass_kg` was inconclusive on 5 V3 briefs (unpublished panel masses) but only 1 in each
  V4 config. `com_offset_max_mm` was inconclusive on 5 V3 briefs, 2 V4 rules briefs and 0 agent briefs (the agent
  moved parts to fix it).
- **Unsupported briefs:**
  - V3: 1U/2U (2), user STL parts (2), library parts (1).
  - V4: CR0004 with no size (4), 1U/2U (2), library parts (1).
- **What would move the headline most:** published sizes and masses for the Builder's placeholder parts, and a
  PC/104 stack mounting model for 3U.
