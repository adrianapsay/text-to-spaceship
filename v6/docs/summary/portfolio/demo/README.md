# Worked examples for the project page

Two prompts, each shown through views that look nothing like each other, so a visitor can tell them apart at a glance.

| Folder | Prompt |
|---|---|
| `12u_technology_demo` | "A 12U technology demonstration satellite with electric propulsion and an X-band downlink." |
| `6u_hyperspectral` | "I need a 6U CubeSat for hyperspectral imaging of farmland at 10 m resolution, 5 year mission." |

Each folder: `00_prompt`, then the views, then `12_result`. Every picture has its title and caption on it.
`10_vibration` also comes as an `.mp4` and a `.gif` that loop.

| View | Look | Real, or drawn for effect |
|---|---|---|
| The design | Colour on cream | Real layout |
| Parts | Pulled apart, each part named | Real parts and names; the spacing is for show |
| Everything it chose | Flat lay from above | Real parts at one scale |
| Fit | White lines on blueprint blue, with the envelope's size | Real |
| Cutaway (12U) | A slice through the frame | Real layout, cut by a plane |
| See-through | Glass parts on black | Real; the 12U shows its routed cables |
| Cables (12U) | Only the wiring, glowing, each cable named | Real routes and lengths |
| Wiring, stylised (6U) | Dark parts, dense glowing harness | **Illustrative.** The 6U has 2 routed cables; its boards plug together |
| Heat | Infrared palette on black | Brightness is real: how close each part is to its temperature limit. It is not a temperature map |
| Power | Parts glow by the power they draw | Real figures where the maker publishes them |
| Balance | Ghost parts, red centre of mass, blue allowed box | Real |
| Vibration | The frame bending, with ghosts | Direction and frequency are real. The size of the motion is far larger than life, and the bend shape is a simple curve, not the solved mode shape |
| In orbit | Lit from one side on black with stars | For show |

Numbers on the result cards come from `v6/site/designs/n4-techdemo.json` and `n5-hyperspectral.json`.
The 12U fails the vibration guide (74 Hz); the 6U passes it (117 Hz). Showing one of each is deliberate.

`earlier_version` holds the first attempt, where the views looked too alike.
Renderer: `../art/art.html` (styles `exploded`, `knoll`, `blueprint`, `cables`, `thermal` with `ir=1`, `powermap`,
`balance`, `bend`, `sunlit`, `xray`, `harness`; option `cut=1`).

## No-text versions (Dec 20, from Dadmehr's notes)

`6u_hyperspectral/no_text/` and `12u_technology_demo/no_text/` hold every view with no title and no caption, for a
page that carries its own words. The prompt cards keep only the quoted sentence.

Changed in these versions:
- **Parts, detailed** (`02_parts_detailed`, and `_named` with the part names): boards with chips, headers and
  standoffs, battery cells, a lens on the camera, a nozzle on the thruster. **The detail is drawn on for effect.** The
  library holds no finer model of any of these parts than its size envelope; each part's outer size and place are real.
  Renderer option `detail=1`.
- **Fit**: the dimension labels now sit off their own lines.
- **Heat**: three scales to compare (`heat_three_scales_compared.jpg`): the infrared one, blue to red
  (`irscale=blue`), and neutral to red (`irscale=neutral`). Solar panels and parts with no published range are a quiet
  grey in the two new ones. Red means at or past the limit.
- **Cables, 12U**: no labels. More angles are in `../cables/`.

## Rule from Dec 20: no text smaller than a title

The `no_text` folders now also hold the named-parts view with large names only, the fit view with large dimensions,
and a four-number result card. The earlier pictures with small titles and captions are in `with_small_captions`.
The older sets (posters, technical, experimental, UI adverts, result plots) still carry small text and have not been redone.
