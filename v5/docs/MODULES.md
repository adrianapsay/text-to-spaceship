# V5 modules: what each takes in, puts out, and must pass

Written from the code as it runs on the branch `dadmehr_v5` (2026-11-24). This is the module spec the team asked for on
2026-11-16. Each module names the file that owns it, so a check can be traced to its code.

Two rules hold across every module:

- **Fixed code decides, not a language model.** Every check is a rule or an equation in Python on published data.
- **Missing data is never a pass.** A value a maker does not publish stays empty, and the check that needs it reports
  "no data to decide".

Status words used everywhere: `pass`, `fail`, `unproven` (no data to decide), `not_checked` (nothing checks it yet),
`given` (a value, not a check), `not_applicable`, and for V5's own estimates `estimate` and `estimate_concern`.

## The chain

```
sentence -> 1 prompt reader -> 2 requirements -> 3 parts library -> 4 part selection -> 5 compatibility and budgets
         -> 6 layout -> 7 structure -> 8 estimates -> 9 build package -> 10 page
```

A failed check in 5 or 6 sends the design back to 4 (the fix loop), at most 8 swaps and 3 layout rounds.

## 1. Prompt reader

| | |
|---|---|
| Code | `backend/src/t2s/builder/intake.py` (V3: mission type, region, night, video, fire) and `v5/server/t2s_v5/prompt.py` (V5: stated numbers) |
| Input | One sentence |
| Output | Findings `[{qid, value, why}]`; `size_u`; trade preferences; a box `{inner_mm, name}`; limits `{max_mass_kg, min_clearance_mm}`; `wanted_kinds`; `not_used` |
| Must pass | Nothing. It never blocks. Every finding says which words it came from. |
| Reads | size ("6U"), ground resolution ("5 m resolution"), altitude ("500 km orbit"), lifetime ("3 years"), payload power and mass, "runs through eclipse", "as cheap as possible", a box ("300 x 200 x 120 mm"), "under 2 kg", "5 mm between" |
| Not handled | Anything outside those patterns. A stated pointing accuracy and a delivery time are returned in `not_used` with the reason, and shown on the page. |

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
| Code | `v5/server/t2s_v5/library.py`; data in `v5/library/library.json` and `v5/library/stl/`; copied from the parts branch by `v5/tools/build_library.py` |
| Input | The team library: 852 parts |
| Output | Builder catalog entries added while the program runs (the Builder's own 70 stay). Each entry: size, mass, power, supply voltage, data interfaces, temperature range, performance fields for its kind, price, source. |
| Rules | Units converted (g to kg). An empty library value stays empty. Every value cites the library part's source. Ids get the prefix `lib-`. |
| Left out | Parts no design slot uses (fasteners, bearings, cells, connectors, sensors without a slot); parts whose source is `unverified` (35); generic envelope frames. The page lists the counts. |
| Result | 529 parts in the catalog: 70 from the Builder, 459 from the library |
| CAD | `register_cad(ids)` hands the packer the library STL for a chosen part (origin `reconstructed`). V3's CAD store checks it: closed mesh, size within 10 % of the published size. |

## 4. Part selection and the fix loop

| | |
|---|---|
| Code | `backend/src/t2s/builder/recommend.py`, `engine.py` (V3); `v5/server/t2s_v5/design.py` `fix_loop`, `fix_loop_with_size` (V5) |
| Input | Requirements, the catalog, trade preferences |
| Output | One pick per slot: the part, the quantity, why it ranked first, the alternatives with the reason each lost, flags. The fix log: every swap tried, kept or not, and why. |
| Slots | payload, attitude unit, wheels, magnetorquers, star tracker, sun sensors, GNSS, computer, power system, battery, solar panels, two radios, two antennas, propulsion, structure |
| Ranking | Hard rules first (too big for the size, wrong band, short of the pixel size). Then listed price, mass, power, volume, performance and how much data the maker publishes. An unpublished value scores zero. |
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

## 8. V5 estimates

| | |
|---|---|
| Code | `v5/server/t2s_v5/extra_checks.py` |
| Battery cycles | cycles = orbits per day x 365.25 x years. Depth of discharge = eclipse energy / capacity, compared with a 30 % guide (ASSUMED rule of thumb). |
| Radiation | dose = years x 1 to 10 krad per year (ASSUMED coarse band, not computed for the orbit). Compared part by part with the tolerance the maker publishes. |
| Box designs | the battery's nominal voltage against each part's supply range; run time on one charge |
| Status | Always `estimate`, `estimate_concern` or `unproven`. Never a verified pass. |

## 9. Build package

| | |
|---|---|
| Code | `v4/server/t2s_v4/service/export.py`, `buildlog.py` |
| Output | Parts list with prices where listed; the placed meshes and transforms as a package for Autodesk Fusion; the run record |
| Not done | Drawings, harness, assembly order. Nothing is run in Fusion from here. |

## 10. Page

| | |
|---|---|
| Code | `v5/tools/build_page_data.py`, `v5/site/index.html` |
| Input | `v5/data/designs/<name>/design.json` |
| Output | One file per design for the page. The placed meshes come from the Fusion package and are checked against the packer's own boxes (0.0 mm difference on every part in the eight test runs). |

## What nothing checks yet

Radiation beyond the coarse band, single-event effects, cable routing, connector access, fields of view, insertion
order, thermal over an orbit, drawings, cost beyond listed prices, test and launch costs.
