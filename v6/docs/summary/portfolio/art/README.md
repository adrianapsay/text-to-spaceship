# Stylised pictures of T2S designs

19 JPG files for the portfolio page. These are made to look good, not to report results.

What is real and what is not:

- **The geometry is real.** Every part, rail and rod is drawn from a saved design's own layout data
  (`v6/site/designs/<name>.json`, key `scene`), in its real position and size.
- **The wiring pictures (01, 02, 03, 18) are illustrative.** The glowing cables are drawn by a small rule: each part
  is wired to a power or computer part along one wall. They are not the cables the tool routed. Say so if asked.
- **The cables in the x-ray pictures (04 to 07, 19) are the routed ones.**
- Colours are by subsystem: blue payload, orange power, teal comms, yellow attitude, pink computer, green propulsion.

| File | Look | Design |
|---|---|---|
| 01, 02, 03 | Dark parts, glowing wiring (illustrative) | 12U technology demo; 3U radar |
| 04, 05, 06 | X-ray: glass parts, routed cables | 12U; 3U radar; 6U Earth imager |
| 07 | X-ray, ten saved designs | all saved CubeSat designs |
| 08, 09 | Neon outline | 12U; five sizes in a row |
| 10 | Neon outline, 21 designs | the 21 flown-mission sentences |
| 11, 12, 13 | Studio colour on black | 12U; 3U radar; 6U hyperspectral |
| 14 | Exploded stack | 3U weather |
| 15 | White model | 12U |
| 16, 17 | Blueprint | 12U; 3U, 6U and 12U |
| 18, 19 | Posters with type | 12U |

To redraw: serve a folder holding `art.html`, a `designs` folder and a `three` folder (three.js 0.128), then
`node shoot.js '[{"name":"x","q":"style=xray&design=n4-techdemo&az=-50"}]'`. Styles: studio, harness, cables, xray,
wire, blueprint, exploded, clay. Picture 10 names no satellites, but it is drawn from the flown-mission designs.
