# Resource: Arduino learning site

## 1. What it is
"Learn Arduino" (Explore, Understand, Build) is a free beginner site where lessons run on an interactive 3D Arduino board. Lessons sit in categories with a progress counter (Basics shows "0/16"), and each lesson has four tabs (Overview, Pinout, Example, Specifications) plus a "Try it yourself" area with a Serial Monitor and a separate Simulator page. Navigation is drag/WASD to pan, Q/E to rotate, scroll to zoom.

**Read:** https://learn-arduino-red.vercel.app/#knob via WebFetch (text only; the page is a JS app, so the 3D scene, lesson titles and code editor were not visible).
**Could not verify:** how the 3D highlighting works, what the individual lessons contain, how the simulator runs code. The "wire LEDs, buttons, sensors, motors, servos" description comes from `docs/third-brain-resources.md` (Slack preview) (unverified). The site's own text does not contradict it.

## 2. Specific ideas T2S should use
1. **Four-tab "explain" panel per part or subsystem** (Overview, Pinout-like Interfaces, Example, Specifications). In the Builder/V4 this becomes: what it does, its mounting/electrical interfaces, a worked sizing example, datasheet specs with source. Ties to V4 principles 6 and 10 and to V3's traceable equations.
2. **Click a part or a check, see why, with the 3D model reacting.** Selecting a battery highlights it and shows the sizing equation that picked it. Selecting a failed check highlights the offending parts and labels the gap or overlap (matches Phase 3e item 1 and 2).
3. **Shared 3D camera controls with a visible hint** (drag, scroll, rotate keys, WASD). Show a one-line control hint in the layout viewer. Keep Q/E and WASD as keyboard parity for accessibility.
4. **Progress counter pattern for "checks passed" and "not checked yet."** A small "7/9 checks" readout fits the honest-status list (principle 8) and works as the one status number on screen.
5. **Serial-Monitor-like run log beside the model.** A compact, always-visible event stream with a Running/Stopped status indicator, fed by the Phase 3 run/event model (principle 7) and reusable for Phase 4 build logs. The same events come out of the CLI/MCP.
6. **Components page and Simulator as separate top-level destinations.** Map to the Parts catalog (Daniel's 843-part set) and the packing run, with one nav item each rather than many tabs (matches CLAUDE.md "few tabs").
7. **Dark, minimal chrome with tooltips on icon-only nav.** Consistent with the user's dark-HUD direction; tooltips must still sit beside real terms (GSD, energy margin), not replace them.
8. **Guided order for non-specialists** (lessons ordered simple to complex). Use it for the brief-writing flow: the mission questions as short ordered steps for an EECS user who does not know MechE terms, and vice versa.

## 3. Things to avoid
- Treating it as engineering capability. It is a presentation pattern only (low priority per the resources file).
- A tutorial feel or a lesson for every feature. T2S users are engineers; layer detail (answer, one sentence, math on request).
- Hiding 3D controls behind unlabeled gestures, or making the scene the only way to read a result. Every highlight needs a text/icon equivalent and a keyboard path.
- Heavy 3D loading on first paint. The site shows a loading state on startup; V4 should show the certified numbers first and the model second.
- Copying its visuals or branding (credited to its author).
- Cards inside cards and tab sprawl: four tabs per part is the limit, not per screen.

## 4. Plan phases affected
- **Phase 3a** (spec): add an "explain" panel, click-to-highlight and run-log region to the screens, with "Inspired by: Arduino learning site" notes.
- **Phase 3b** (vertical slice): minimal click-a-check, highlight-in-3D.
- **Phase 3c**: an `explain_check` tool whose output carries part IDs the UI can highlight.
- **Phase 3d** (design multiples): at least one direction built around the part-explain panel.
- **Phase 3e**: items 1 (3D view) and 2 (traceability panel) mainly; 7 (honest status) lightly.
- **Phase 3f**: impeccable audit must check keyboard and focus on the 3D controls.
- **Phase 4**: reuse the event stream shape for build logs.
- Phases 0, 1, 2, 5, 6, 7: not affected.
