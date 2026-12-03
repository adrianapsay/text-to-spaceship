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

No language model runs inside. Missing data never counts as a pass. The module spec is in `docs/MODULES.md`.

## Run a design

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
A satellite takes 5 to 10 minutes (packing, then the structure check). A plain box takes under a minute.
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

- The page shows saved runs. A new sentence is run from the command line.
- Sizes packed: 3U, 6U, 12U and plain boxes. 1U and 2U get the checks but no layout.
- The reader works by fixed patterns (about 50). Words outside them are ignored. What it knows it cannot use is listed on the design.
- A named part is picked by kind, not by detail: "a multispectral camera" gets the best-ranked camera that fits, which may not be multispectral.
- A run started with `t2s4 run` from a `read_sentence` brief has V4 read the mission summary again, so numbers stated in the sentence (a 40 W payload) are lost there. `t2s4 design` keeps them.
- Parts outside the frame (panels, antennas, sun sensors) are drawn at illustrative positions. The packer does not place them.
- Library shapes are simplified models made from published sizes, not maker CAD.
- The fix loop does not yet repair a failed power budget.
- Against nine flown satellites V6's mass is about 0.7 of flown for 3U and 0.3 to 0.45 for 6U, and its power use about a quarter. It is not a sizing tool yet. See `docs/FLOWN.md`.
- The saved test designs were made on 2026-11-24; five were rerun on 2026-12-01 under the new thruster rule (`docs/TESTS.md`).

## Tests

```
cd backend && PYTHONPATH=../v6/server:../v4/server:..:src python -m pytest ../v6/tests -q
```

`tests/test_fusion.py` runs the Fusion check against a stand-in for Fusion's MCP server that measures the package's
STL files itself, so it needs no Fusion.
