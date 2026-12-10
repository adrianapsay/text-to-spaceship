# V6: one sentence to a checked design

V6 is V5 merged into V4. V5 sat on top of V4 and changed it while the program ran. V6 does the same work through
options that V4 and V3's Builder now have themselves, so V4's command line, its MCP server and its stage agents can
all use it.

What it does, from V5:

1. **The team parts library.** 459 of the 852 library parts join the Builder's 70, with their shapes for packing.
2. **A reader for stated numbers.** Size, resolution, altitude, lifetime, payload power and mass, a box, a mass limit, a clearance.
3. **A fix loop.** A part that fails a fit, voltage or data check, or that the packer leaves out, is swapped for the next-ranked one. Every swap is logged.
4. **Estimates.** Battery cycles and charge through four orbits, everything on at once, thermal cold and hot cases, a coarse radiation band. Always labelled as estimates.
5. **A page built around the 3D model.**

What is new in V6:

- **A CubeSat is a stack of slices (V7, 2026-12-10).** Every part as wide as the frame and no longer than it is wide sits in the stack on four rods: thin boards at the 15.24 mm PC/104 pitch, thicker units (a battery pack, an attitude unit, the payload block) as slices. The search places the stack along the frame to balance it, and in a 6U or 12U may stand it in a column. Two stack boards connect through the stack connector, with no cable. ASSUMED: every such part has the stack's four mounting holes; rods are rigid and held at one end plate.
- **The designer can be an agent or a person (V7).** `t2s4 design "<sentence>" --parts my.json` runs the whole flow on a part list you chose and swaps none. `docs/DESIGNER.md` is the method, with sources. An agent's own run (`t2s4 run`) is checked against the same numbers as V6's own.
- **Bare daughterboards are swapped (V7).** A radio, computer or GNSS board under 12 mm thick and smaller than the frame needs a carrier board the catalog does not hold, so the fix loop takes the next-ranked part that mounts by itself.
- **The picture shows what holds and connects the parts (V7).** Corner rails, stack rods, mount blocks and cable routes, from the layout's own boxes. Hover one for what it is.
- **An unsized payload takes a third of the satellite (V7).** With a stated size and no payload size, the payload is a third of the volume at 1.33 kg per U (ASSUMED, said in the requirements), instead of half a unit and 0.5 kg in any size.
- **Standard boards and units can be placed (V7, 2026-12-10).** A part as wide as the frame (a PC/104 board, a 10 x 10 cm attitude unit) could never be placed, so the fix loop swapped it for a small module and the frame came out nearly empty. Such a part now gets an outline trimmed to the frame's inner section with the corners notched for the rails (ASSUMED outline, replaced by the maker's CAD when imported). Thin boards (up to 16.5 mm) join the frame model's PC/104 card stack: flat, on the long axis, 15.24 mm apart, on four rods. For the MinXSS sentence the layout went from 5 of 7 checks with the attitude unit left out, to certified with every part placed.

- **The payload is packed (V7, 2026-12-10).** A payload with no catalog part (a spectrometer, a radar) used to count in the mass budget but was never sent to the layout, so the satellite was packed and drawn without its instrument. It is now packed as a block of its mass, power and volume and listed in the parts table. The block's shape is ASSUMED. Blocks made this way are remembered in `v6/data/payload-parts.json` (not committed).

- **One pipeline.** No runtime patches. See `docs/V6-CHANGES.md` for each file changed outside `v6/`.
- **`t2s4 sentence "<sentence>"`** and the MCP tool **`read_sentence`**: requirements, real parts and a brief in seconds, nothing packed.
- **`t2s4 design "<sentence>"`**: the whole flow (parts, layout, structure check, build package).
- **Launch levels.** The sentence can name the launch (SpaceX rideshare, ISS deployer). The structure check then uses V4's levels for it. With no launch named it uses GEVS and says that is assumed. A saved design can be checked under the other levels with `--also-launch`.
- **Named parts are kept.** "A technology demonstration that flies a camera" now gets a camera. Before, the mission type alone decided.
- **One score for the team's briefs.** `tools/score_briefs.py` runs the sentence of each of the 23 benchmark briefs through the reader and compares with the parts the brief's writer chose. Results in `docs/TESTS.md`.
- **Scored against satellites that flew.** `reference/flown.json` holds nine flown CubeSats with sources. `tools/score_flown.py` gives each mission to V6 as one sentence and compares the design with what flew. Results and what is still wrong: `docs/FLOWN.md`. Read that before trusting a mass, a power figure or an orbit life from V6.
- **No thruster unless asked.** With no mission length and no request for a thruster, none is added and the mission is taken to last as long as the orbit. All seven first reference satellites flew without one; V6 had given every one a thruster.
- **More is read.** "Deployed from the ISS", a stated inclination, payload power and mass on the instrument ("a 2.5 W spectrometer"), a duty cycle, arcsecond pointing.
- **Two new estimates.** Orbit life for a quiet, a moderate and an active Sun (ECSS-E-ST-10-04C densities), at the counted mass and at the size's mass limit. The power budget in the worst case, with parts that publish no power added back.
- **Checked in Autodesk Fusion 360.** `python -m t2s_v6.fusion check <design>` (or `t2s_v6.design ... --fusion`) runs a script in the running Fusion through Fusion's own MCP server, with no clicks: each part becomes a solid, Fusion measures it, runs its interference analysis and measures distances, and saves an `.f3d`. The app compares Fusion's numbers with its own and the page shows the result in the Build stage. See below.
- **A quieter page.** The model, the sentence, one verdict, and a rail of eight stages with one number each. A stage opens as a drawer. View options sit behind one button.
- **A search bar for a front page (V6 clean).** The page opens on one centered input with one grey example under it. A sentence that matches a saved design opens it (capitals and punctuation ignored). Any other sentence is run by the engine when the page is served by `v6/serve.py`, with live progress. The test sentences and the comparison with flown satellites are for the team only: they live at `#tests` and nothing on the front page links there.
- **Hover for detail (V6 clean).** Every part in the model, stage tile, check row, legend chip and control has a tooltip; the verdict lists what fails. Hovering a stage, a legend chip or a part row highlights the parts it refers to. On a phone a tap shows the same tooltip. The line of counts and the "read from your words" chips moved into the verdict's and the sentence's tooltips.

No language model runs inside. Missing data never counts as a pass. The module spec is in `docs/MODULES.md`.

## Run the page with the engine behind it

```
bash tools/setup-v4.sh --no-ui          # once: Python and the packages, inside this folder (about 1 GB)
cd backend
uv run --frozen python ../v6/serve.py   # then open http://127.0.0.1:8932
```

Type any sentence in the search bar. A sentence that is already saved opens at once. A new one is run by the engine:
the page shows each step as it happens and opens the design when it is done (a satellite 2 to 13 minutes on two cores, a box under
a minute). One sentence runs at a time. New designs are kept in `v6/data/designs/` and listed in
`v6/site/designs/local.json`; neither is committed. The server has no login, so keep it on `127.0.0.1`.

The same page published as a static site (the claude.ai artifact) has no engine: it opens saved designs and says so
for anything else.

## Run a design from the command line

```
cd backend
export T2S_V4_DATA=<a data folder> PYTHONPATH=../v6/server:../v4/server:..:src
python -m t2s_v4.cli sentence "A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible."
python -m t2s_v6.design "A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible." --name relay
python -m t2s_v6.design relay --also-launch spacex,nanoracks     # optional: the same layout under other launch levels
python ../v6/tools/structure_fields.py $T2S_V4_DATA relay        # optional: the vibration shapes for the page (3 to 8 minutes)
python ../v6/tools/build_page_data.py $T2S_V4_DATA ../v6/site/designs
python ../v6/tools/score_flown.py ../v6/docs && python ../v6/tools/flown_report.py   # the comparison with flown satellites
cd ../v6/site && python -m http.server 8932
```

The design is saved in `v6/data/designs/<name>/design.json` (not committed). The page reads `v6/site/designs/`.
A satellite takes 2 to 13 minutes on two cores (packing, then the structure check). A plain box takes under a minute.
Each extra launch level takes about 4 minutes. The structure check needs `ngsolve`.

## Check a design in Fusion 360

In Fusion 360 turn on Preferences > General > API > **Fusion MCP Server** (the address it shows is the default
`http://127.0.0.1:27182/mcp`; another one goes in `T2S_FUSION_MCP_URL`). Then, with the same environment as above:

```
python -m t2s_v6.fusion status          # Fusion's version, or why it cannot be reached
python -m t2s_v6.fusion check relay     # 1 to 5 minutes for a 3U; prints PASS or FAIL and what differs
python -m t2s_v6.fusion open relay      # opens the checked assembly in Fusion
python ../v6/tools/build_page_data.py $T2S_V4_DATA ../v6/site/designs   # the page shows the check
```

Without the MCP server: `python -m t2s_v6.fusion package relay`, run `fusion_check_t2s/` from Fusion's Scripts and
Add-Ins dialog, then `python -m t2s_v6.fusion ingest relay <the fusion_result.json it wrote>`.

What Fusion checks is the geometry the app hands on: every part a closed solid with the app's volume, centre of mass
and inertia, no two parts overlapping, parts no closer than the app's minimum clearance. Fusion's modal and thermal
solvers are not run (its API cannot set those studies up from a script); the app's results are stored in the `.f3d`
as attributes. Files stay in `v6/data/designs/<name>/fusion/`; nothing is uploaded. The app runs on Windows for this,
as Fusion's MCP server only listens on its own computer.

The page's designs and their Fusion results: [docs/FUSION-CHECKS.md](docs/FUSION-CHECKS.md). To add the checks to the
published page data without rebuilding it, run `python ../v6/tools/add_fusion_to_page.py` from `backend/`; it adds a
check only when the checked layout is the one the page shows.

## Limits

- A new sentence runs only when the page is opened from `v6/serve.py`. The static copy opens saved designs only.
- A design run from the search bar has no vibration shapes in the 3D view until `tools/structure_fields.py` is run for it (3 to 8 minutes). Its structure check and numbers are there.
- Sizes packed: 3U, 6U, 12U and plain boxes. 1U and 2U get the checks but no layout.
- The reader works by fixed patterns (about 60). Words outside them are ignored. What it knows it cannot use is listed on the design, and a sentence with no kind of mission read gets a red warning. See `docs/V7-OPEN.md` for what is left to decide.
- A named part is picked by kind, not by detail: "a multispectral camera" gets the best-ranked camera that fits, which may not be multispectral.
- A run started with `t2s4 run` from a `read_sentence` brief has V4 read the mission summary again, so numbers stated in the sentence (a 40 W payload) are lost there. `t2s4 design` keeps them.
- Parts outside the frame (panels, antennas, sun sensors) are drawn at illustrative positions. The packer does not place them.
- Library shapes are simplified models made from published sizes, not maker CAD.
- The fix loop does not yet repair a failed power budget.
- Against seven flown satellites the mass now comes out at a median 0.98 of flown, but the rules were tuned on those seven. On the two held out it is 0.79 and 0.49, and power use is still about a third of flown. It is not a sizing tool yet. See `docs/FLOWN.md`.
- A first frequency under 100 Hz on a 6U or 12U with a heavy stack is the app's frame model (2 mm walls, no cross members), not a designed structure. The stack's ribs are assumed.
- Cable lengths are the shortest route through free space. Bend radius, tie-down points and tool access are not checked.
- With a size named and no pixel size, a camera may take at most half of the satellite (ASSUMED), and the app's own pixel size is a note, not a requirement. A pixel size you state lifts the limit.
- The saved test designs were all rerun on 2026-12-10 (`docs/TESTS.md`).

## Tests

```
cd backend && PYTHONPATH=../v6/server:../v4/server:..:src python -m pytest ../v6/tests -q
```

`tests/test_fusion.py` runs the Fusion check against a stand-in for Fusion's MCP server that measures the package's
STL files itself, so it needs no Fusion.
