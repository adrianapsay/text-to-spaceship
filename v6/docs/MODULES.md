# V6 modules: what each takes in, puts out, and must pass

> V6 note: this spec was written for V5. The code is the same apart from the changes in `V6-CHANGES.md` and the additions in `../README.md` (launch levels, named parts, `read_sentence`).

Written from the code as it runs on the branch `dadmehr_v5` (2026-11-24). This is the module spec the team asked for on
2026-11-16. Each module names the file that owns it, so a check can be traced to its code.

Two rules hold across every module:

- **Fixed code decides, not a language model.** Every check is a rule or an equation in Python on published data.
- **Missing data is never a pass.** A value a maker does not publish stays empty, and the check that needs it reports
  "no data to decide".

Status words used everywhere: `pass`, `fail`, `unproven` (no data to decide), `not_checked` (nothing checks it yet),
`given` (a value, not a check), `not_applicable`, and for V6's own estimates `estimate` and `estimate_concern`.

## The chain

```
sentence -> 1 prompt reader -> 2 requirements -> 3 parts library -> 4 part selection -> 5 compatibility and budgets
         -> 6 layout -> 7 structure -> 8 estimates -> 9 build package -> 10 page
```

A failed check in 5 or 6 sends the design back to 4 (the fix loop), at most 8 swaps and 3 layout rounds.

## 1. Prompt reader

| | |
|---|---|
| Code | `backend/src/t2s/builder/intake.py` (V3: mission type, region, night, video, fire) and `v6/server/t2s_v6/prompt.py` (V6: stated numbers) |
| Input | One sentence |
| Output | Findings `[{qid, value, why}]`; `size_u`; trade preferences; a box `{inner_mm, name}`; limits `{max_mass_kg, min_clearance_mm}`; `wanted_kinds`; `not_used` |
| Must pass | Nothing. It never blocks. Every finding says which words it came from. |
| Reads, numbers | size ("6U"), ground resolution ("5 m resolution"), altitude ("500 km orbit", "at 600 km"), lifetime ("3 years"), payload power and mass, "runs through eclipse", "as cheap as possible", a box ("300 x 200 x 120 mm") and its name, "under 2 kg", "5 mm between" |
| Reads, words | A table of 35 patterns (`KEYWORDS`) that set the Builder's own fields: mission type, radio service (ships, amateur, ground sensors), science instrument, technology item, image bands (thermal infrared, hyperspectral, near and short-wave infrared), image subject, orbit (sun-synchronous, space station), launch, radio band, propulsion, redundancy |
| Says it cannot | `UNSUPPORTED`: a destination beyond Earth orbit, an orbit above low Earth orbit, crew, a vehicle that is not a satellite or a box. These are shown at the top of the design, in red. A size with no frame (16U) and a value the Builder refuses (a 30 kg payload) are listed as not used. A sentence that sets nothing says so. |
| Not handled | Any wording outside the patterns. A stated pointing accuracy and a delivery time are returned in `not_used` with the reason. There is no language model, so a new way of saying something needs a new pattern. |

## 2. Requirements

| | |
|---|---|
| Code | `backend/src/t2s/builder/questions.py`, `model.py` |
| Input | The findings from module 1 |
| Output | `requirements {key: {value, unit, source, note}}`. `source` is `user`, `statement`, `default` or `derived`. |
| Must pass | Every requirement has a source. A default carries the reason it was assumed. |
| Not handled | Ground stations, launch provider rules, licensing. |

## 3. Parts library

| | |
|---|---|
| Code | `v6/server/t2s_v6/library.py`; data in `v6/library/library.json` and `v6/library/stl/`; copied from the parts branch by `v6/tools/build_library.py` |
| Input | The team library: 852 parts |
| Output | Builder catalog entries added while the program runs (the Builder's own 70 stay). Each entry: size, mass, power, supply voltage, data interfaces, temperature range, performance fields for its kind, price, source. |
| Rules | Units converted (g to kg). An empty library value stays empty. Every value cites the library part's source. Ids get the prefix `lib-`. |
| Left out | Parts no design slot uses (fasteners, bearings, cells, connectors, sensors without a slot); parts whose source is `unverified` (35); generic envelope frames. The page lists the counts. |
| Result | 529 parts in the catalog: 70 from the Builder, 459 from the library |
| CAD | `register_cad(ids)` hands the packer the library STL for a chosen part (origin `reconstructed`). V3's CAD store checks it: closed mesh, size within 10 % of the published size. |

## 4. Part selection and the fix loop

| | |
|---|---|
| Code | `backend/src/t2s/builder/recommend.py`, `engine.py` (V3); `v6/server/t2s_v6/design.py` `fix_loop`, `fix_loop_with_size` (V6) |
| Input | Requirements, the catalog, trade preferences |
| Output | One pick per slot: the part, the quantity, why it ranked first, the alternatives with the reason each lost, flags. The fix log: every swap tried, kept or not, and why. |
| Slots | payload, attitude unit, wheels, magnetorquers, star tracker, sun sensors, GNSS, computer, power system, battery, solar panels, two radios, two antennas, propulsion, structure |
| Ranking | Hard rules first (too big for the size, wrong band, short of the pixel size). Then listed price, mass, power, volume, performance and how much data the maker publishes. An unpublished value scores zero. |
| Solar panels | The Builder sizes panels itself, so they are not swapped. If a chosen panel publishes no mass, V6 rules such panels out and lets the Builder size again; the change is kept only if every panel then has a mass and the power check is no worse. |
| Fix loop | A part is swapped for the next-ranked one when it (a) does not fit the frame model, (b) has an incompatible supply voltage or data link, or (c) was left out by the packer. A swap is kept only if it removes the problem and adds no incompatible check. With no size stated and a part that cannot fit, the next size up is tried. |
| Must pass | Every required slot has a part with published mass, and a published size if it is packed. |
| For a box | Parts are chosen by the kinds the sentence names. A part must publish its mass, size and power and fit the box. |

## 5. Compatibility and budgets

| | |
|---|---|
| Code | `backend/src/t2s/builder/compat.py`, `analysis/*.py` |
| Input | The picks and the requirements |
| Output | A list of checks, each with a rule name, status, sentence, equation, inputs with sources, and a fix where one is known |

| Rule | Passes when | Source of the limit |
|---|---|---|
| `voltage` | each part's supply voltage is one of the power system's outputs (within 5 %) | published datasheets |
| `data_interface` | each part shares a data interface with the computer | published datasheets |
| `eps_input` | solar input is inside the power system's rated input | published datasheets |
| `power` | energy margin on the worst day is at least 20 % | 20 % is ASSUMED |
| `battery` | the battery holds the energy the longest eclipse needs | computed |
| `data` | the radio returns the daily data with a 1.2 margin | 1.2 is ASSUMED |
| `thermal` | each part's nominal temperature is inside its operating range | published ranges; simplified model |
| `mass` | total mass is inside the CubeSat limit for the size | CubeSat Design Specification rev. 14.1 |
| `volume` | the parts use at most 70 % of the usable volume | 70 % is ASSUMED |
| `mechanical`, `packing_model`, `clearance` | each part fits the frame model | V3's frame model (2 mm walls, 8.5 mm rails, 1.2 mm clearance: ASSUMED) |
| `lifetime`, `disposal` | the orbit lasts the mission and decays inside the disposal rule | computed |
| `gsd`, `bands`, `aperture`, `adcs_*` | the payload and attitude hardware meet the mission | published performance |

## 6. Layout

| | |
|---|---|
| Code | V3 packers through `v4/server/t2s_v4/service/core.py`; the gate in `v4/server/t2s_v4/engine/certify.py` and `benchmarks/runner.py` |
| Input | A brief (`t2s-brief/1`): the parts, the size or box, the limits. Part meshes from the CAD store. |
| Output | Variants (2 packers x 3 seeds by default), each with a pose per part, its checks, and for a certified one a proof |
| Must pass (the gate) | `layout_validated` (no collision, gaps proved: 2.2 mm between parts, 1.2 mm to walls), `engineering_violations` (nothing past the end plate, every part mounted, centre of mass inside the CDS box), `all_parts_placed`, `form_factor`, `required_parts`, `required_subsystems`, and the brief's `max_mass_kg`, `com_offset_max_mm`, `min_clearance_mm` when given. A layout is certified only if all pass. |
| Not modelled | Harness routing, fields of view, insertion order, connectors, the real frame's geometry |
| Sizes | 3U, 6U, 12U and plain boxes. 1U and 2U are not packed. |

## 7. Structure and vibration

| | |
|---|---|
| Code | `v4/server/t2s_v4/service/structure.py`, V3's `t2s.gd` |
| Input | A layout and a launch environment (default GEVS, NASA GSFC-STD-7000B) |
| Output | First natural frequency, deflection, margins for the frame and mounts; one mount per part (direct, sheet bracket, tube clamp, printed bracket) with its material and method; bolt margins |
| Must pass | First natural frequency at least 100 Hz (GEVS guidance, adopted as the criterion); positive margins on yield and ultimate; each designed bracket passes in its solver |
| Not done | Sheet-metal brackets are named but not yet designed or analysed. A plain box is not checked. |

## 8. V6 estimates

| | |
|---|---|
| Code | `v6/server/t2s_v6/extra_checks.py` |
| Battery cycles | cycles = orbits per day x 365.25 x years. Depth of discharge = eclipse energy / capacity, compared with a 30 % guide (ASSUMED rule of thumb). |
| Battery through four orbits | A one-minute energy balance on the worst day, starting full at the start of a shadow. Reports the lowest charge and, if the panels do not replace what the loads use, how many orbits until flat. Uses the Builder's array energy, loads, eclipse time and its path efficiencies (0.85 and 0.65, ASSUMED). |
| Everything on at once | Sum of every load's on-power against the battery capacity, as a discharge rate. Guide 1C (ASSUMED; the pack's own limit is not in the catalog). |
| Thermal cold and hot cases | Each part's published range against the Builder's coldest and hottest orbit-average temperature, not only the nominal one. One temperature for the whole satellite. |
| Radiation | dose = years x 1 to 10 krad per year (ASSUMED coarse band, not computed for the orbit). Compared part by part with the tolerance the maker publishes. |
| Box designs | the battery's nominal voltage against each part's supply range; run time on one charge |
| Status | Always `estimate`, `estimate_concern` or `unproven`. Never a verified pass. |

## 8b. Vibration fields

| | |
|---|---|
| Code | `v6/tools/structure_fields.py`; a hook `FIELD_SINK` at the end of `backend/src/t2s/gd/frame_eval.py::frame_check` (the one V6 change inside V3; it has no effect unless set) |
| Why | The structure check stores its summary numbers only. The page needs the shapes behind them. |
| Input | A saved design with a finished structure check |
| Does | Builds the same layout snapshot and bracket shapes, runs the same solver, and keeps: every finite element's box, its stress in the three load cases, its motion in the first six modes and under the static load, and each part's rigid motion |
| Must pass | The first natural frequency must match the saved check within 0.5 Hz, or nothing is written. On the first five satellites it matched to 0.1 Hz. |
| Output | `v6/data/designs/<name>/fields.npz`, packed by `build_page_data.py` into `<name>.fields.json` (about 1 MB for a 3U, 2.6 MB for a 12U) |

## 9. Build package

| | |
|---|---|
| Code | `v4/server/t2s_v4/service/export.py`, `buildlog.py` |
| Output | Parts list with prices where listed; the placed meshes and transforms as a package for Autodesk Fusion; the run record |
| Not done | Drawings, harness, assembly order. |

## 9b. Fusion 360 check

| | |
|---|---|
| Code | `v6/server/t2s_v6/fusion.py` (flow), `fusion_mcp.py` (client for Fusion's MCP server), `fusion_compare.py` (comparison), `fusion_check_t2s/` (the script that runs inside Fusion) |
| Input | A saved design with a packed layout; Fusion 360 running with Preferences > General > API > Fusion MCP Server on (`http://127.0.0.1:27182/mcp`, or `T2S_FUSION_MCP_URL`) |
| Output | `v6/data/designs/<name>/fusion/`: the package, Fusion's `fusion_result.json`, the comparison `fusion_check.json`, `t2s_assembly_<id>.f3d` (components, materials with the app's masses, the app's data as attributes), a STEP file and three pictures. A summary in `design.json` under `fusion`; the page shows it in the Build stage. |
| Pass | Every part becomes a closed faceted solid in Fusion; its volume within 0.2 %, centre of mass within 0.05 mm and principal moments within 1 % of the app's (V4's own part records); Fusion's interference analysis finds no overlapping part pair; Fusion's closest part pair is no closer than the app's minimum clearance (less 0.05 mm). |
| How | V4's package, plus each part's volume, centre of mass and inertia in the world frame, the structure and thermal results, and the script. The script is run through the MCP tool `fusion_mcp_execute` with no dialogs. The same script runs by hand from Fusion's Scripts and Add-Ins dialog; `python -m t2s_v6.fusion ingest` then compares its result. |
| Not done | Fusion's own modal and thermal solvers: its Simulation API cannot set up or read those studies from a script. The app's results are stored in the Fusion assembly instead. Mounts that are reserved boxes are converted and checked for contact, not compared. |

## 10. Page

| | |
|---|---|
| Code | `v6/tools/build_page_data.py`, `v6/site/index.html` |
| Input | `v6/data/designs/<name>/design.json` |
| Output | One file per design for the page: the stages and checks, the placed meshes with a convex hull each, the designed bracket meshes, and the numbers behind each chart. The placed meshes come from the Fusion package and are checked against the packer's own boxes (0.0 mm difference on every part so far). |
| The page | The 3D model is the main view. Layout: cutaway frame, detailed shapes, hulls or boxes, explode, cut plane, show or hide a system, colour by system, mass, power or temperature room. Vibration: the solved model moving in modes 1 to 4. Stress: each element's stress as a share of yield in three load cases. Each stage opens into charts and then into its checks. |
| Illustrative | Solar panels, antennas and sun sensors sit outside the frame and are not placed by the packer. The page draws them at their real size in a plausible position and says so when one is selected. |

## What nothing checks yet

Radiation beyond the coarse band, single-event effects, cable routing, connector access, fields of view, insertion
order, thermal over an orbit, drawings, cost beyond listed prices, test and launch costs.
