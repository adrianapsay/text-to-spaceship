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
