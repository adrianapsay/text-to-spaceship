# V5: one sentence to a checked design

V5 sits on top of V4 (the pipeline and packers) and V3's Builder (requirements, part picks, checks). It adds:

1. **The team parts library.** 459 of the 852 library parts join the Builder's 70 while the program runs, with their real shapes for packing.
2. **A reader for stated numbers.** Size, resolution, altitude, lifetime, payload power and mass, a box, a mass limit, a clearance.
3. **A fix loop.** A part that fails a fit, voltage or data check, or that the packer leaves out, is swapped for the next-ranked one. Every swap is logged.
4. **Estimates.** Battery cycles, a coarse radiation band, and battery voltage and run time for box designs. Always labelled as estimates.
5. **A page** that shows each saved design: eight stages, every check with its equation and sources, and the placed parts in 3D.

No language model runs inside. Missing data never counts as a pass. The module spec is in `docs/MODULES.md`.

## Run a design

```
cd backend
export T2S_V4_DATA=<a data folder> PYTHONPATH=../v5/server:../v4/server:..:src
python -m t2s_v5.design "A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible." --name relay
python ../v5/tools/build_page_data.py $T2S_V4_DATA ../v5/site/designs
cd ../v5/site && python -m http.server 8932
```

The design is saved in `v5/data/designs/<name>/design.json` (not committed). The page reads `v5/site/designs/`.
A satellite takes 5 to 10 minutes (packing, then the structure check). A plain box takes under a minute.
The structure check needs `ngsolve`; without it that stage reports not checked.

## The test prompts

Run on 2026-11-24. Results are in `docs/TESTS.md` and on the page.

## Limits

- The page shows saved runs. A new sentence is run from the command line.
- Sizes packed: 3U, 6U, 12U and plain boxes. 1U and 2U get the checks but no layout.
- The reader works by fixed patterns. Words outside them are ignored, and the two it knows it cannot use are listed.
- Library shapes are simplified models made from published sizes, not maker CAD.
- The fix loop does not yet repair a failed power budget.

## Tests

```
cd backend && PYTHONPATH=../v5/server:../v4/server:..:src python -m pytest ../v5/tests -q
```
