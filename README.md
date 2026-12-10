# V4 + V6, merged

This branch puts Dadmehr's V6 (`dadmehr_v6_clean`) and Adrian's V4 work since 2026-11-17 into one program. It sits
directly on top of `dadmehr_v6_clean`, so everything in V6 is still here and works as before. Only one line inside
`v6/` changed (see [What changed inside v6/](#what-changed-inside-v6)).

In short:

- **V6's checks are now tools.** Before, V6's estimates (worst-case power, battery through four orbits, hot and cold
  cases, orbit life across the solar cycle) ran only inside `t2s4 design`. Now each one is its own tool. Claude,
  the stage agents or a person at the terminal can call it on any finished run.
- **V6's whole flow is a tool too.** `start_design("<sentence>")` runs `t2s_v6.design` in the background, and
  `get_design` reads the result.
- **V4 brings cable routing, a radiation dose model and battery depth of discharge.** Where V4 and V6 answered the
  same question, one answer was kept (see [Duplicates](#where-v4-and-v6-overlapped)).
- **The MCP server can run on the web** with sign-in, ready for a claude.ai connector. It has not been deployed.

The earlier README, for the V1 to V3 app and its Windows and Mac setup, is now [README-V3.md](README-V3.md).

## The pipeline

Every design goes through five stages. Each box lists the tools for that stage and where the code came from. A failed
check sends the design back to an earlier stage.

```mermaid
flowchart TD
    IN(["A sentence or a brief<br/><i>A 3U amateur radio relay for a 500 km orbit</i>"])

    subgraph S1["1 · Requirements"]
        R1["read_sentence<br/><b>V6</b> reads size, orbit, lifetime, power, launch"]:::v6
        R2["validate_brief · check_design<br/><b>V4</b>"]:::v4
    end

    subgraph S2["2 · Subsystems"]
        P1["Builder picks real parts from the catalog<br/><b>V3/V4</b>, plus V6's 459 library parts if switched on"]:::v4
        P2["Fix loop swaps a failing part for the next-ranked one<br/><b>V6</b>, inside start_design"]:::v6
        P3["what_would_work<br/><b>V6</b> options for a power shortfall or a crowded size"]:::v6
    end

    subgraph S3["3 · Layout"]
        L1["start_run → get_run<br/><b>V4</b> V1 and V4 packers × 3 seeds"]:::v4
        L2["certify_layout · compare_variants<br/><b>V4</b> exact-mesh collision proof"]:::v4
    end

    subgraph S4["4 · Verification"]
        V1["check_power · check_battery · check_thermal · check_orbit_life<br/><b>V4 + V6</b> V4's budget beside V6's estimate"]:::both
        V2["check_radiation<br/><b>V4</b> total dose against each part's rating"]:::v4
        V3["check_structure<br/><b>V4</b> finite elements, launch levels from <b>V6</b>'s reader"]:::v4
        V4["route_harness<br/><b>V4</b> a cable for every power and data link"]:::v4
    end

    subgraph S5["5 · Build package"]
        B1["get_outputs · export_package<br/><b>V4</b> what to buy, make and assemble"]:::v4
    end

    IN --> S1 --> S2 --> S3 --> S4 --> S5
    S4 -. "a part fails a check" .-> S2
    S3 -. "parts do not fit" .-> S2

    SD[["start_design + get_design<br/><b>V6</b>'s whole flow in one call"]]:::v6
    SD -. "runs stages 1 to 5" .-> S5

    classDef v4 fill:#e8eef7,stroke:#4a6a9a,color:#1a2a40
    classDef v6 fill:#e9f4ec,stroke:#4a8a5a,color:#173a22
    classDef both fill:#f4efe4,stroke:#9a7a3a,color:#3a2a10
```

Blue boxes came from V4, green from V6, and tan ones join both. The label in each box says the same thing in words.

### Who calls the tools

```mermaid
flowchart LR
    U["A person in Claude Code<br/>or claude.ai"] -- MCP --> M["t2s-v4 MCP server<br/>31 tools"]
    A["Five stage agents<br/>.claude/agents/t2s-*.md"] -- MCP --> M
    T["Terminal<br/>t2s4 CLI"] --> E
    M --> E["Engine in Python<br/>V3 Builder, V4, V6"]
    E --> D[("Data folder<br/>runs and designs")]
    W["Web page<br/>live view, read-only"] -- REST --> E
```

Each new tool exists three ways, as an MCP tool, a `t2s4` command and a REST call, and all three return the same thing.
No language model runs inside any tool. Missing data never counts as a pass.

## What V6 added, now as tools

| Tool | CLI | What it returns | V6 code it calls |
|---|---|---|---|
| `read_sentence` | `t2s4 sentence` | What was read from the words, what was not used, the launch levels | `t2s_v6.prompt.read` (already a tool in V6) |
| `check_power` | `t2s4 power <run>` | Energy margin, with V6's worst case (every load on, unpublished power added back) | `extra_checks.peak_power`, `unpublished_power` |
| `check_battery` | `t2s4 battery <run>` | Depth of discharge, cycles, charge through four orbits on the worst day | `extra_checks.battery_*` and V4's depth of discharge |
| `check_thermal` | `t2s4 thermal <run>` | Orbit-average balance, V6's cold and hot cases against each part's range | `extra_checks.thermal_cases`, `box_heat` |
| `check_orbit_life` | `t2s4 orbit-life <run>` | Lifetime against the mission, for a quiet, moderate and active Sun (ECSS densities) | `extra_checks.orbit_life_range` |
| `check_radiation` | `t2s4 radiation <run>` | Mission dose (AE8/AP8, ESP, SHIELDOSE-2) and each part's rating against twice it | V4's `engine/radiation.py` |
| `what_would_work` | `t2s4 what-would-work <run>` | Options such as a bigger size or the payload on for less of each orbit; nothing changes | `design.what_would_work` |
| `start_design`, `get_design` | `t2s4 start-design`, `t2s4 design-status` | V6's whole flow in the background, then its verdict and structure check | `design.design()` |

V6's numbers appear in the Verification stage marked "(estimate)" with the source "V6 estimate". They never count
toward certification. The wrapper code is `v4/server/t2s_v4/service/v6tools.py`, and every check's method and
reference is listed in [`docs/VERIFIERS.md`](docs/VERIFIERS.md).

### Why it helps, from a real run

The sentence was "A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible." It took 142 s and gave
a certified layout. The Builder's power budget showed a +45 % energy margin, but marked it unproven because three
NCTR-M002 magnetorquers publish no power. V6's worst case adds them back as always on and gets −23 % against the
20 % target, so `check_power` fails. Both numbers are shown side by side with their inputs, which is the point of
keeping both.

A 300 × 200 × 120 mm drone avionics bay (4 parts, under 2 kg) took 9 s and was certified.

## What V4 added since 2026-11-17

- **Cables** (`route_harness`, `engine/harness.py`). A cable for each power and data link, routed through the
  frame's free space and harness channel in about a second. Conductor counts and connector positions are ASSUMED.
- **Radiation** (`engine/radiation.py`). Total ionizing dose for the orbit and mission length, compared with each
  part's published rating.
- **Battery depth of discharge**, with cycle-life evidence from flown and lab-cycled cells.
- **The demo tour** in the V4 page, and the stage agents updated to call the new tools.
- **Hosted mode** (`hosted.py`, `deploy/`). `python -m t2s_v4.mcp_server --http` serves the tools at `/mcp` and checks
  a sign-in token on every call when `T2S_MCP_ISSUER` is set. Without `--http`, nothing changes.

## Where V4 and V6 overlapped

| Question | Kept | Left out of the pipeline, and why |
|---|---|---|
| Radiation | V4's dose per part, with sources | V6's band (1 to 10 krad a year) is coarser and answers the same question |
| Battery cycles | V4's depth of discharge and cycle evidence | V6's cycle count, for the same reason |
| Power, thermal, orbit life | Both, side by side | They answer different cases (V4 the average, V6 the worst case) |

V6's code for the two left-out estimates is untouched. It just isn't shown in the pipeline.

## What changed inside v6/

One line in `v6/server/t2s_v6/design.py`. The environment variable `T2S_V6_DESIGNS` can move the saved designs
folder, so `start_design` keeps them beside V4's data. When it is not set, designs go to `v6/data/designs/` as before.

## Tests

| Suite | Result |
|---|---|
| V4 (fast tests) | 470 passed, 25 skipped (2026-12-09) |
| V6 | 26 passed (2026-12-09) |

New test files are `test_v6tools.py`, `test_harness.py`, `test_radiation.py` and `test_hosted.py`.

## Run it

```
bash tools/setup-v4.sh --no-ui     # once, about 1 GB of packages inside the folder
cd backend
export PYTHONPATH=../v6/server:../v4/server:..:src

uv run --frozen python -m t2s_v4.cli start-design "A 3U amateur radio relay satellite for a 500 km orbit"
uv run --frozen python -m t2s_v4.cli design-status <design_id>
uv run --frozen python -m t2s_v4.cli power <run_id>          # or battery, thermal, orbit-life, radiation

uv run --frozen python -m pytest ../v4/tests -c ../v4/pytest.ini -o addopts="" -m "not slow" -q
uv run --frozen python -m pytest ../v6/tests -q
```

To use it from Claude Code, add `v4/mcp.json` as an MCP server. V6's own page (`v6/serve.py`) and commands work as
described in `v6/README.md`.

## Open questions for Dadmehr

1. **Should V6's parts library always be on?** It is off by default (`T2S_V6_LIBRARY=1` turns it on). When on, it
   changes V4's own answers. For example, the Builder picks `lib-adcole-mai-400` for attitude control instead of
   `bct-xact-15`, and seven V4 tests fail. Either the library becomes part of T2S and those tests are updated, or
   V6's estimates stop relying on it.
2. **Should `what_would_work` also react to V6's worst-case power?** Right now it only looks at the Builder's
   budget. So on the 3U relay above it offered nothing, even though `check_power` fails.
3. **Is it fine to leave V6's radiation band and cycle count out of the pipeline?** (See the overlap table.)

## Limitations

### Compute

- **Heavy install.** The engine needs about 1 GB of Python packages (NGSolve, trimesh, SciPy, Numba, FCL).
- **Slow runs.** A satellite design takes 2 to 10 minutes. Most of that is packing, then the finite-element
  structure check. Each extra launch level adds about 4 minutes, and vibration shapes for the 3D view take another
  3 to 8. A plain box takes under a minute.
- **Memory.** One structure check on a 6U peaks around 2 GB. A machine with 8 GB can run one structure check beside
  one packing run, not more.
- **One design at a time.** `start_design` refuses a second sentence while one is running. Structure checks run one
  at a time and the rest wait their turn.
- **Results are concept-level.** They come from published catalog data and closed-form estimates. Library shapes are
  boxes made from published sizes, not maker CAD. V6's mass and power still come out low against flown satellites
  (see `v6/docs/FLOWN.md`). Nothing here is flight-qualified.

### Deployment

- **Nothing is deployed.** The Dockerfile, Fly config and Vercel config in `deploy/` are drafts. The Docker image has
  never been built.
- **The engine can't go on Vercel.** Vercel functions cap at 500 MB and 800 s and have no disk. The engine is about
  1 GB, runs for minutes and writes runs to disk. So the plan is a container with a disk (Fly.io or Railway) and only
  the web page on Vercel. That means an always-on machine (2 CPUs, 8 GB) billed every month whether used or not.
- **claude.ai stops waiting after 300 s per tool call.** Every long tool starts the work and returns at once, and
  the caller polls with `get_run` or `get_design`. Hosted, a single wait is capped at 120 s.
- **No separation between users yet.** Once hosted, every signed-in person can see every run. That is fine for the
  team, not for the public. Fixing it means a data folder per person.
- **The REST API has no sign-in.** Hosted, it only answers reads, but anyone with the address can read runs.
- **`generate_part` is off when hosted.** It runs a user's Python script, and its sandbox is only safe on one's own
  computer.
- **CalculiX version.** Debian's package is 2.21. The Mac and Windows setups use 2.23, so the bracket check's last
  digits may differ. Compare one bracket run before trusting the server.
- **Sign-in needs a provider and a plan.** It needs an OAuth provider that claude.ai can register with (WorkOS AuthKit
  or Clerk). Custom connectors need a Claude plan that allows them, and on Team or Enterprise an owner adds the
  connector once.
- **Fusion can't run on a server.** `fusion_v6` needs Autodesk Fusion on a desktop, so it is not in this merge and
  stays on its own branch.

### Conflicts to expect

- **Shared files.** If V6 keeps changing on `dadmehr_v6_clean`, these files will conflict, because both sides edit
  them: `v4/server/t2s_v4/mcp_server.py`, `pipeline.py`, `contract.py`, `service/__init__.py`, `v4/tests/test_contract.py`
  and `v4/tests/test_mcp_tools.py`. Both sides mostly add things there, so the fix is usually to keep both.
- **Tool lists in tests.** `test_contract.py`, `test_mcp_tools.py` and `test_mcp_e2e.py` pin the exact list of
  tools. A new tool on either side fails those tests until it is added to every list.
- **The library switch changes answers.** Turning `T2S_V6_LIBRARY` on changes V4's part picks and breaks seven V4
  tests (open question 1).
- **Answers can change within one server process.** V6's library loads the first time any V6 tool runs. After that,
  a V6 estimate on a V4 run can differ from the same estimate before. For example, "Power budget, worst case"
  appears only once the library is loaded. Restarting the server resets it.
- **Changes to V6's estimates land in two places.** V4's pipeline reads `extra_checks` directly. Renaming a function
  or changing what it returns there breaks `service/v6tools.py` and its tests, not just V6's page.
- **Two data folders.** V4 writes runs to `T2S_V4_DATA`, and V6 writes designs to `v6/data/designs/` unless
  `T2S_V6_DESIGNS` is set. A design made from V6's page and one made through `start_design` can end up in different
  places.
- **`fusion_v6` is one commit ahead** of what was merged, and it will drift further from this branch the longer it
  stays apart.
- **This branch is one squashed commit.** Merge it into V6 or rebase V6 onto it. Don't try to line up its history
  commit by commit with other local V4 branches.
