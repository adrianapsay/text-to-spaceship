# Use Text-to-Spaceship from your agent

This page is for another team's Claude Code agent and the person running it. Follow it top to bottom and your agent
can pack and check your parts with T2S, from your own project folder, in about ten minutes.

## What T2S can do

1. It takes a brief (JSON) naming the parts, the box they go in and the limits. The box is a 3U, 6U or 12U CubeSat or
   any rectangular container you give in millimetres, such as a UAV avionics bay or a lab case.
2. It packs the parts with two packers and three seeds each, which gives six layouts in a few seconds.
3. It checks every layout with deterministic code, not with the model. Each part must be placed, nothing may overlap,
   parts must keep their gap and stay inside the walls, and the mass and centre-of-mass limits must hold.
4. The parts are your own STL meshes with the mass you give, or real CubeSat hardware from its catalog of published
   parts.
5. It returns the layouts ranked, each failed check with its measured value, limit and a hint, a bill of materials,
   a proof file and a one-page build log. Every result is a concept-level design, never flight-qualified.

## Set it up (one command)

You need macOS (tested on Apple silicon) or Linux (untested), git, and about 2.5 GB of disk. On a Mac with Apple
silicon the script fetches its own `uv`; elsewhere install [uv](https://docs.astral.sh/uv/) first. npm is optional and
only builds the Run screen.

```sh
git clone <T2S repository URL> text-to-spaceship   # placeholder: ask the T2S team for the URL
cd text-to-spaceship
git checkout t2s/v4                 # the V4 branch, custom containers included
bash tools/setup-v4.sh              # add --with-cad for generate_part (custom brackets), --no-ui to skip the UI
```

Everything stays inside the `text-to-spaceship` folder: uv, Python 3.14.8, the packages from the frozen lockfile,
caches and the runs. Nothing is installed system-wide. Running the script again keeps what is in place and takes
seconds. It ends by checking that V4 loads a sample brief.

## Give your agent the tools

The MCP server is `t2s-v4`. It runs on stdio, needs no running app and no API key, and writes only under
`v4/data/` in the clone. From inside the clone, add it for every project on your machine:

```sh
claude mcp add --scope user t2s-v4 -- bash "$PWD/v4/t2s4-mcp"
claude mcp list                     # t2s-v4 should show as connected
```

To share it through your own repository's `.mcp.json` without writing your local path into it, set `T2S_HOME` to the
clone's folder in your shell and use this entry. Claude Code expands `${T2S_HOME}` when it starts the server.

```json
{
  "mcpServers": {
    "t2s-v4": { "command": "bash", "args": ["${T2S_HOME}/v4/t2s4-mcp"] }
  }
}
```

Inside the clone itself, `v4/mcp.json` already holds that server with a relative path. For a headless session that
may use only these tools, without permission prompts, keep the two resource tools on so the agent can read the brief
format:

```sh
claude -p "<your prompt>" --mcp-config v4/mcp.json --strict-mcp-config \
  --tools "ListMcpResourcesTool,ReadMcpResourceTool" \
  --allowedTools "mcp__t2s-v4,ListMcpResourcesTool,ReadMcpResourceTool" \
  --model sonnet --max-turns 40 --output-format json
```

## The tools

| Tool | What it does |
|---|---|
| `validate_brief` | Checks a brief (a JSON object or a path inside the clone) and says where it will pack (`packs_in`). Call it first |
| `start_run` | Starts packing in the background and returns a `run_id` |
| `get_run` | Follows a run. Call it with `since_seq` and `wait_s` up to 30 until `status` is `done` |
| `compare_variants` | Ranks the layouts with certified first, then by checks passed, then by fill |
| `certify_layout` | Every check of one layout, and each failure with measured value, limit, unit, parts and hint |
| `explain_check` | One check's rule, measured value, limit and source, and which way to fix it |
| `get_variant` | One layout's geometry (where each part sits, its size and role, the box) |
| `generate_variants` | More seeds, another packer or another CubeSat size for the same run |
| `propose_layout` | Your own part set or your own part positions, checked by the same gate |
| `get_outputs` | The bill of materials of a layout |
| `list_catalog` | Searches the catalog of published CubeSat parts for ids to put in a brief |
| `generate_build_log` | Writes the run's story as one static HTML page and returns its path |
| `generate_part` | Builds a bracket, plate or standoff from a build123d script (needs `--with-cad`) |
| `get_steps` | The recorded steps of one packed layout: the order the parts went in and each better layout the search found |
| `recommend_packers` | Which packers to run for a brief (or after a run with no certified layout) and why, in plain words, with the evidence and its sources; at most one question for the user, only when the answer changes the result |
| `get_pipeline` | Where the design stands, stage by stage (prompt, requirements, subsystems, layout, verification, build package): what passes, what fails and why, what has no published data and what nothing checks yet, each with its source |
| `check_design` | The same stages for a brief before anything is packed: whether the chosen parts meet the mission and work together, and the power, link, thermal and orbit checks, so a part is changed before packing time is spent |
| `check_structure` | After packing: V3's finite-element checks of the layout (first natural frequency against the launch guidance, the frame's, mounts' and screws' margins under launch loads, any bracket it needs); starts the check or returns its result |
| `route_harness` | After packing: a cable for each power and data link (from the parts' published voltages and interfaces), routed through the frame's free space and harness channel, with the bundle at its busiest point; about a second |
| `attribute_constraints` | Which layout rule costs the most length: the search re-run with each family of rules relaxed, against the noise between two seeds; a few minutes |
| `export_package` | The build package for Autodesk Fusion as one ZIP (placed meshes, transforms, results, the fit proof and a draft import script); prepared only, nothing is run in Fusion |
| `list_packers` | The packers in brief (plain name, what each does, its benchmark rank with the spread) and why the Builder and the Search run by default; `packer` gives one in full |
| `read_sentence` | Reads a mission sentence with fixed code, picks real parts from the catalog with the team's parts library added, swaps parts a check rules out, and returns a brief for `start_run` with what it read and what fails (V6) |
| `start_design` | V6's whole flow for a mission sentence in the background (parts, packing, structure check, build package); 5 to 10 minutes for a satellite, one at a time |
| `get_design` | Follows a `start_design` run: its steps so far, then its `run_id`, size, verdict and structure check. Call it with `wait_s` up to 30 until `status` is `done` |
| `check_power` | The energy budget and margin on a run, every load on at once, and the budget with unpublished power added back |
| `check_battery` | Depth of discharge per eclipse, the charge cycles the mission needs, and the charge through four orbits on the worst day |
| `check_thermal` | The orbit-average balance and the cold and hot cases against each part's operating range |
| `check_orbit_life` | Orbit lifetime against the mission, for a quiet, moderate and active Sun |
| `check_radiation` | The mission's total dose behind the frame's walls and each part's rating against twice it |
| `what_would_work` | When the energy margin is short or parts were left out, the changes that would work (a bigger size, the payload on less of each orbit); nothing changes |

The resources `t2s-v4://brief-schema`, `t2s-v4://catalog`, `t2s-v4://checks`, `t2s-v4://form-factors` and
`t2s-v4://packers` hold the brief format, the parts, the check rules, the sizes and the packers. [docs/MCP.md](MCP.md) has every argument.

## Watch a run in the browser

`start_run` and `get_run` also return `view_url`, and `v4/t2s4 run` prints "Watch it at <url>". It opens the run's
packing story in the V4 app, which follows the run as it packs: the parts chosen, each part going in, the search's
better layouts and each check. The address is `${T2S_V4_UI_URL:-http://127.0.0.1:8769}/?run=<run_id>`.

The link works only while the V4 app is running on the same data folder as the MCP server or the CLI that started
the run. Neither starts the app for you. To start it from the clone (after `bash tools/setup-v4.sh`, which builds the
screen when npm is present):

```sh
. tools/env.sh && cd backend && PYTHONPATH=../v4/server:..:src uv run --frozen python -m t2s_v4.api   # port 8769
```

If you run the app on another port or machine, set `T2S_V4_UI_URL` (for example `http://127.0.0.1:8770`) for the MCP
server and the CLI, so the link they give points there. If you set `T2S_V4_DATA` for one, set the same folder for the
other, or the page will not find the run.

## Design along the team's pipeline

Inside this repository, Claude Code also has one agent per stage of the team's pipeline (prompt, requirements,
subsystems, layout, verification, build package), each allowed only its stage's tools. Run them in order with:

```
/t2s-design A 6U CubeSat that images California wildfires
```

The lead asks you before any trade-off (a coarser pixel size, fewer bands, more mass). It goes back to the parts or
the packing when a check fails, and ends with each stage's status.

The checks are also two tools:

- `check_design(brief)` gives the stages before packing.
- `get_pipeline(run_id)` gives them for a run.

The live view shows the same six stages in a row under its header; click one to see its checks and their sources.

A layout the certifier passes can still fail the design's other checks. A design is not verified while any stage
fails or is not checked yet, and it is never flight-ready.

## Be the designer (V7)

The app's own part picker takes the lightest parts that meet each need. Your agent can choose instead and let the
tools check it. The method, with the source of each rule, is `v6/docs/DESIGNER.md`; the MCP prompt
`design_as_the_designer` carries it.

1. `read_sentence` gives what was read from the sentence, what was assumed, and a first part list as a brief.
2. Change the brief's `required_parts` (one change at a time, with a reason). Boards and units as wide as the frame go
   in the stack, in the order you list them.
3. `start_run` with your brief, then `check_power`, `check_battery`, `check_thermal`, `check_orbit_life`,
   `check_radiation` and `route_harness`. With `T2S_V6_LIBRARY=1` these read the sentence as V6 does, so your run and
   V6's own are checked against the same numbers.
4. `start_design` with the sentence and `parts` set to your list runs the structure check, writes the build package
   and saves the design for V6's page. From the shell: `t2s4 design "<sentence>" --parts my.json`.

## Write a brief

The agent writes the brief as JSON and can pass it straight to `validate_brief`; no file is needed. This one packs a
catalog part and one of your STL parts into a 300 x 200 x 120 mm bay:

```json
{
  "format": "t2s-brief/1", "id": "plane-bay", "title": "Our avionics bay", "category": "custom_container",
  "difficulty": 1, "mission_summary": "Arrange the avionics bay of our survey plane.", "form_factor": "choose",
  "container": {"name": "Avionics bay", "inner_mm": [300, 200, 120], "com_box_mm": [15, 15, 60]},
  "required_parts": [
    {"catalog_id": "xiphos-q7", "subsystem": "obc"},
    {"stl_path": "v4/data/user-parts/plane-team/battery.stl", "mass_g": 300, "name": "Battery", "subsystem": "power"}
  ],
  "constraints": {"max_mass_kg": 2.0, "min_clearance_mm": 3.0},
  "expected": {"feasible": true, "reason": "Two small parts in a 7 litre bay."}
}
```

Put the person's limits in the brief, or the defaults apply. The gap between parts is
`constraints.min_clearance_mm` (2.2 mm when left out), the mass limit is `constraints.max_mass_kg`, and a centre-of-mass
limit is `container.com_box_mm`, half-widths per axis from the box centre. `expected` is the author's own guess and
does not change the result. For a CubeSat, leave out `container`, set `"form_factor"` to `"3U"`, `"6U"` or `"12U"` and
`"category"` to `"simple"`. The resource `t2s-v4://brief-schema` has every field.

## Your own STL parts

T2S reads meshes only from inside its own folder. Copy your files into `v4/data/user-parts/<your team>/` in the clone
(the folder is git-ignored), then name each one in the brief by that path, in millimetres, with its mass in grams.

```json
{"stl_path": "v4/data/user-parts/plane-team/battery.stl", "mass_g": 300, "name": "Battery", "qty": 1, "subsystem": "power"}
```

Each mesh must be a closed solid in millimetres. `validate_brief` refuses one that is open or lies outside the clone,
and says which.

When your agent works from your own project folder, Claude Code asks before it writes into another folder. Approve
the copy when asked, or start `claude` with `--add-dir "$T2S_HOME/v4/data/user-parts"` so the agent may copy there.
The setup script makes that folder.

## Three prompts to copy

A CubeSat mission, written as a brief by the agent:

```text
Use the t2s-v4 tools. Design a 3U CubeSat that relays amateur radio messages from low Earth orbit and stays under
4 kg. Read t2s-v4://brief-schema, find real parts with list_catalog, write the brief, validate it and run it. Tell me
the verdict, the best layout, how many checks pass, and the bill of materials if it is certified.
```

Parts in your own box (a custom container):

```text
Use the t2s-v4 tools. Pack these parts into a 300 x 200 x 120 mm avionics bay (x runs fore and aft, z up), with at
least 3 mm between parts and the centre of mass within 15 mm of the bay centre fore-aft and side to side: a GNSS
receiver, a telemetry radio, a flight computer, a battery of about 100 Wh and a small camera. Use T2S catalog parts as
stand-ins. Tell me whether a layout is certified for this bay, its smallest gap and what was not checked.
```

Your own STL parts:

```text
Read the text-to-spaceship instructions at $T2S_HOME/docs/USE-FROM-YOUR-AGENT.md. Bring in my STL parts from
./parts (battery.stl is 300 g, camera.stl 200 g, fc.stl 45 g, all in millimetres) and arrange them in our
250 x 150 x 100 mm bay with the t2s-v4 tools. Tell me whether the layout is certified and where its run folder is.
```

This last one runs from your own project folder and needs the agent to read this page and copy files into the
clone, so set `T2S_HOME` to the clone's folder first, add its user-parts folder and allow those tools too. Headless,
with the `.mcp.json` entry above:

```sh
export T2S_HOME=/path/to/text-to-spaceship
claude -p "<the prompt>" --mcp-config .mcp.json --strict-mcp-config --add-dir "$T2S_HOME/v4/data/user-parts" \
  --tools "Read,Bash,ListMcpResourcesTool,ReadMcpResourceTool" \
  --allowedTools "mcp__t2s-v4,Read,Bash(mkdir:*),Bash(cp:*),ListMcpResourcesTool,ReadMcpResourceTool" \
  --model sonnet --max-turns 40 --output-format json
```

## What the results mean

- **Certified** means every hard check passed for that layout, decided by one deterministic gate. The model proposes
  and the engine checks, so a model cannot mark a layout certified. In a custom container it means certified for
  that box only, never a CubeSat certification.
- **Does not apply** (`applies: false` on a check) means the check had nothing to measure for that layout, for
  example `engineering_violations` in a box whose brief gives no `com_box_mm`. It is not a pass and is not counted
  in N of M. Report it as not applicable.
- **Not certified, N of M checks pass** means a layout was found and some checks fail. `certify_layout` says which. A
  failure with `conclusive: true` holds for every layout of these parts (for example the parts weigh more than the
  limit). One with `conclusive: false` is inconclusive: this search did not find a passing layout, which does not mean
  none exists. Try `generate_variants` or `propose_layout`.
- **No certified layout** is an answer, not an error. Report it with its reason.
- **`unsupported_reason`** from `validate_brief` means V4 cannot run that brief yet (for example a 1U or 2U CubeSat).
  It is not a failure.
- **Concept-level.** Loads and vibration, thermal, power, wiring, fields of view and how parts are fastened are not
  checked. Each result lists these under "Not checked yet".

Each run is in `v4/data/runs/<run_id>/` in the clone. A layout's folder holds `geometry.json`, `certificate.json`,
`proof.md` and, after `get_outputs`, `bom.json`. Set `T2S_V4_DATA` to put runs somewhere else.

## Troubleshooting

- **`t2s-v4` does not connect.** Run `bash v4/t2s4 validate benchmarks/briefs/custom-container-uav-avionics-bay.json`
  in the clone. If it asks you to run setup, run `bash tools/setup-v4.sh` again. If you added the server from another
  folder, check that its path points at `v4/t2s4-mcp` in the clone.
- **The agent keeps asking for permission.** Allow the server's tools with `--allowedTools "mcp__t2s-v4"`.
- **The agent cannot read `t2s-v4://brief-schema`.** `--tools ""` turns off the resource tools too. Use the headless
  command above, which keeps them, or give the agent the brief example from this page.
- **The copy into the clone is blocked.** Claude Code keeps an agent to its working folders. Start it with
  `--add-dir "$T2S_HOME/v4/data/user-parts"`, or approve the copy when it asks.
- **"resolves outside the repository"** means an STL file is not inside the clone. Copy it under `v4/data/user-parts/`;
  a symbolic link to a file outside does not count.
- **"a brief with a container sets form_factor to 'choose', not '3U'"** (or another size) means a brief with a
  `container` needs `"form_factor": "choose"`, because the container, not a CubeSat size, sets the room. The
  category can stay `"simple"`; `"custom_container"` is only required the other way round, since that category needs
  a container. CubeSat frame parts are refused in such a brief.
- **A tool "did not answer within 120 s".** The run keeps going in the background. Call `get_run` to follow it.
- **The centre of mass fails in a box.** Parts pack from the floor (the -z face), so the centre of mass sits low.
  Give `com_box_mm` (half-widths per axis) instead of `com_offset_max_mm`, which counts height too.
- **A brief with only one packed part fails** with the V4 packer. This is a known limit; the V1 layouts still run.
- **Windows** needs a bash (Git Bash or WSL) for `v4/t2s4-mcp`. It is untested there.
