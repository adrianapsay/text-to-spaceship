# CAD as Code (Straub) and build123d

## 1. What it is
David Straub's *CAD as Code: Parametric Modeling and Engineering with Python* is a free, open-source textbook (book CC-BY-4.0, code MIT) from HM Munich. It teaches code-first parametric CAD on OpenCascade. build123d is the Python BREP library (builder and algebra modes, selectors, joints, STEP/STL export) that we used in the earlier `meng-spaceship-prototyping` repo.

Read: the book's GitHub README and table of contents; chapters 8, 9 and 12 (raw Markdown, skimmed by headings and the opening text); the build123d docs landing page (not the sub-pages); Straub's LinkedIn post (reached through the lnkd.in redirect).
Not read: build123d tutorials, cheat sheet and API pages; chapters 1-7, 10 and 11. Anything about them below is marked (unverified).
Correction: the book's code uses CadQuery, not build123d. Straub credits both libraries in the post. The plan and `third-brain-resources.md` assume build123d (that is the T2S choice), so idioms must be translated.

## 2. Ideas T2S should use
1. **Validate parameters before the kernel runs (ch. 8).** Raise a named `ValueError` (for example `wall must be between 0 and r_outer, got 9`) before any geometry call. His example shows the kernel returning a valid but solid "hollow" can, or a bare `Standard_ConstructionError`. For Phase 5 and the 3c tools, a pre-kernel parameter gate gives the agent actionable feedback instead of a crash.
2. **Soft limits: cap, don't crash (ch. 8).** Example: fillet `min(rim_fillet, wall*0.45)`. For generated brackets, cap fillets, hole edge distance and wall thickness to what the material allows, and report the capped value back to the agent.
3. **Test the geometry, not only validity (ch. 8).** `isValid()` can say True on a wrong part. After every generated part, check volume, bounding box and topology counts, plus min wall and watertightness. This is the "invalid generated part is caught" test in Phase 5 and matches "LLM proposes, engine certifies".
4. **One script, three outputs (ch. 9).** One model script produces STEP (with names, colors and metadata), BREP and STL, and CI runs it on every change. T2S maps this to 3c "export STEP/GLB", the BOM and drawings, from the same stored generator script. Store each generated part's script and parameters with the design for reproduction.
5. **Geometric diff (ch. 9).** The book compares two revisions of a model geometrically, and notes what the pipeline does not check after a design change. For T2S, diff a regenerated part against the previous one, and diff V3 against V4 layout geometry in 3f to show the port did not change results.
6. **Named, nested assemblies (ch. 9).** Assemblies carry names, colors and locations, and modules nest in packs. This fits our parts-by-subsystem coloring, the traceability panel and click-a-part details. Constraint solving for placement (ch. 9) is a possible later idea. Our packer already places parts, so do not replace it.
7. **Design-space search against constraints (ch. 12).** Variables, one objective, constraints as a penalty. Nelder-Mead for few smooth variables, differential evolution when rough. Use it for bracket parameter search in Phase 5/6. Use it for the 3d "many variants" view only if the variables are continuous. Packing order barely matters (Daniel's benchmark), so do not tune that.
8. **Types as contracts, tests on every change (ch. 8).** pyright plus pytest on every commit. The MCP tool schemas (strict JSON, units in names such as `wall_mm`) are the same idea at the agent boundary.
9. **Give the Phase 5 builder the book chapters** (ch. 2-4 for first parts and parameters, ch. 8 for checks), and the build123d Cheat Sheet and Topology Selection pages (unverified, linked from the landing page only).
10. **Sandbox and time-limit generated scripts**, as already planned in 3c item 6. The book does not cover LLM-written code (unverified for any security guidance).

## 3. Things to avoid
- Do not paste CadQuery snippets as if they were build123d. Check against the build123d docs first.
- Do not trust `isValid()` alone, and do not catch kernel exceptions after the fact when a pre-check is cheap.
- Do not let generated CAD code run unsandboxed or untimed, or let it decide certification.
- Do not start from freeform surfaces, meshing or simulation chapters (ch. 6, 7, 10, 11) for the overnight run. Our FEA is already CalculiX/NGSolve.
- Do not generate parts that should come from the user's brief or the 843-part catalog.
- Straub's book is a teaching text, not a verified spec for agent loops. Treat patterns as ideas to test (Phase 2 measures them).

## 4. Phases affected
- **Phase 5 (primary):** parameter gate, soft caps, geometry tests, stored script, sandbox.
- **3c:** structured failure feedback modelled on ch. 8 errors, export tools (STEP/BREP/STL), unit-bearing field names.
- **3a:** note "Inspired by: CAD as Code ch. 8/9" for the generator and export decisions.
- **3e (parts 1, 2, 6):** named, colored subsystem assemblies; STEP/BOM outputs.
- **3f:** geometric diff V3 vs V4 layouts.
- **Phase 1/2:** include 2-3 briefs needing a custom part (Phase 5 hook).
- **Phase 6:** the ch. 12 pattern of optimising against a simulation suggests logging parameters with each run.
- **Phases 0, 4, 7:** none beyond this note. Phase 4 could reuse the "one script, three outputs" idea.
