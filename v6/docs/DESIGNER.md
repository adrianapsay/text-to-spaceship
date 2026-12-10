# The designer's method

Who this is for: an agent (Claude with the t2s tools) or a person who designs the satellite. The designer chooses.
The tools check. The certifier and the checks decide what passes, never the designer.

This is the method real design teams use, cut down to what the tools here can check. Each rule names where it comes
from. Rules marked ASSUMED are ours.

## The loop

1. **Read the mission.** `t2s4 sentence "<sentence>" --brief-out first.json`
   This prints what was read from the sentence, what was assumed, and a first part list. The first list is the
   app's own pick: the lightest parts that meet each need. Treat it as a draft.
2. **Go through the seats** (table below). For each seat ask its question, look at the catalog
   (`t2s4 catalog --category radio`), and change the part list in the brief file if you have a reason.
   Write the reason down. One change at a time.
3. **Pack and check.** `t2s4 run my.json`, then `t2s4 power <run>`, `battery`, `thermal`, `orbit-life`,
   `radiation`, `harness`. A change stays only if its own check improves and no other check gets worse.
4. **Finish.** `t2s4 design "<sentence>" --parts my.json --name <name>` runs the structure check, writes the
   build package and saves the design for the page.
5. **Report.** Say what is certified, what fails, what has no data, and what is not checked. No data is not a pass.

Stop after three rounds without progress and report what blocks it. A requirement that no part in the catalog
meets is an answer, not a failure of the method.

## The seats

Concurrent design studios (JPL Team X, ESA's CDF, Goddard's MDL) seat one specialist per subsystem and iterate
on a shared model. The seats below are the ones the tools can check today.

| Seat | The question | Tool | Rule of thumb |
|---|---|---|---|
| Systems | Is every number in the sentence used? What was assumed? | `sentence` | Fix the assumptions that drive size first: orbit, payload power, pointing. |
| Payload | Are its mass, power and volume the mission's? | `sentence`, brief | A block of the right mass, power and volume until real data exists. |
| Attitude | What pointing does the payload need? | `catalog --category adcs_unit` | Arcminute pointing or better: one integrated unit (wheels, torquers, star tracker, computer). Coarse pointing: torquers and sun sensors. |
| Communications | How much data per day, and which band carries it? | `power`, pipeline data check | One radio for commands and telemetry. A second, faster radio only when the data volume needs it. |
| Computer | Does it share a data interface with every part? | pipeline interface checks | A PC/104 board that goes in the card stack. |
| Power | Do the panels cover the average load with margin, and the battery the eclipse? | `power`, `battery` | 20 % energy margin (ASSUMED). Battery depth of discharge under 20 % for long life (ASSUMED). |
| Thermal | Does every part stay inside its temperature range? | `thermal` | The battery has the narrowest range: check it first. |
| Orbit | Does the orbit last the mission and decay within five years after? | `orbit-life`, `radiation` | Below 450 km a CubeSat re-enters within a few years without propulsion. |
| Configuration | Does everything fit, clear, and mount? | `run`, `certify`, `harness` | Boards in the stack. Heavy units near the centre. The payload at the end it looks out of. |
| Structure | Does it survive launch? | `structure` (inside `design`) | Check under the launcher's own levels when the launcher is known. |
| Mass | Is the total under the limit with margin? | pipeline mass budget | Carry a margin that shrinks as the design matures. |

## Rules and where they come from

- **Use the card stack.** Most CubeSat electronics are PC/104 boards (about 90 x 96 mm) that stack on four rods
  and share one connector. A stack needs no cables between its boards. The app puts every thin frame-width board
  in the stack by itself. Source: maker datasheets (ISISPACE, GomSpace, AAC Clyde Space boards in the catalog all
  give this size); GomSpace states its NanoDock "is the size of a standard PC104 board (9.0 cm x 9.6 cm)". The
  PC/104 Consortium gives the 0.600 inch (15.24 mm) stacking height and the four corner mounting holes.
- **Slices, not loose boxes.** A unit as wide as the frame (a battery pack, an attitude unit) sits in the same
  stack as a slice. ISISPACE's 3U structure "allows up to three 1-Unit stacks of PCBs, or other modules, to be
  mounted inside the chassis", and its secondary structure "includes the Stack Rods". The order of your part list
  is the order of the stack. The app balances the stack along the frame; you choose what sits at which end.
- **A bare daughterboard needs a carrier.** GomSpace's AX100 radio (65 x 40 x 6.5 mm) "integrates in a CubeSat
  using the NanoDock". The catalog holds no carrier board, so the app swaps such a board for one that mounts by
  itself. If you want the daughterboard, add the carrier's mass and one stack slot by hand and say so.
- **Margins shrink with maturity.** Mass is tracked as a current best estimate plus a growth allowance per item,
  larger for new designs and smaller for measured hardware (ANSI/AIAA S-120A-2015). The app carries 5 % for
  harness and fasteners and a 20 % design margin at concept level (both ASSUMED).
- **Place by function.** From the University of Hawaii's EPET 302 course: put thermally sensitive parts where
  they can be regulated, insulate the battery, secure harness in the empty spaces. Ours (ASSUMED): keep what must
  look out (an aperture, an antenna, a sun sensor) on an outside face. Fields of view are not checked yet.
- **Compare with something that flew.** MinXSS (3U, 3.5 kg, 8.3 W average, 66 % of its volume used) is the
  reference for a science 3U. A design at half its mass is missing parts or uses parts no team would pick.
  `v6/docs/FLOWN.md` has seven flown satellites.
- **One seat does not overrule a check.** If a check fails, change the design or report the failure. Do not
  reword it.

- **The deployer has its own list.** At least one deployment switch, a remove-before-flight pin, three inhibits
  between the battery and the loads, 30 minutes before anything deploys and 45 before it transmits (CubeSat Design
  Specification Rev 14.1). An ISS deployer asks for three deployment switches. The app lists these as not designed
  yet. Check whether your power board includes the inhibits.

- **A cable length here is a minimum.** The routes are the shortest path through free space. A CAD route does not
  show how a harness bends or where it can be tied down, a connector that is mated before its fasteners go in needs
  extra length, and so does a short cable tied to a nearby surface (Rawson, Georgia Tech, sections II.D and III.D).
  University programmes measure harness lengths in place on a first assembly (University Nanosat Program workshop).
  Treat every length as the number to cut longer than.

- **A first frequency under 100 Hz on a 6U or 12U is a flag, not a verdict.** The app's frame is 2 mm walls with no
  cross members, so a heavy stack bends the long walls. For scale, a validated model of a fully loaded 12U chassis
  with minimised walls came out above 70 Hz (Miller, AFIT, 2016). The number your launch asks for is in its user
  guide; the app uses 100 Hz as a general guide.

## What the tools cannot check yet

Say these in every report: fields of view and sun or Earth keep-out; connector positions and pin-outs; power
modes (safe, detumble, peak); link budget beyond data volume per day; heat paths between parts; the order parts
go in; test and assembly access; cable bend radius and tie-down points; tool access to each fastener and connector
after its neighbours are in (Rawson lists these as the usual integration surprises). `Not checked yet` on the page lists them per design.

## Sources

- NASA CubeSat Launch Initiative, CubeSat 101: https://www.nasa.gov/wp-content/uploads/2017/03/nasa_csli_cubesat_101_508.pdf
- Mason et al., MinXSS, Table 1: https://arxiv.org/pdf/1508.05354
- University of Hawaii EPET 302, general arrangement and design drivers: https://pressbooks-dev.oer.hawaii.edu/epet302/chapter/4-4-general-arrangement-and-design-drivers/
- ANSI/AIAA S-120A-2015, Mass Properties Control for Space Systems (standard, not open): https://webstore.ansi.org/standards/aiaa/ansiaiaa120a2015
- PC/104 Consortium, PCI/104-Express (stacking height, mounting holes): https://pc104.org/?p=29
- ISISPACE 3-Unit CubeSat structure (stacks, stack rods): https://www.isispace.nl/?p=2271
- CubeSat Design Specification Rev 14.1: https://www.nasa.gov/wp-content/uploads/2018/01/cubesatdesignspecificationrev14_12022-02-09.pdf
- University of Hawaii EPET 302, power system requirements (inhibits, timers): https://pressbooks-dev.oer.hawaii.edu/epet302/chapter/5-3-typical-requirements-and-design-considerations/
- GomSpace NanoCom AX100 flyer: https://gomspace.com/UserFiles/Subsystems/flyer/gomspace_nanocom_ax100_flyer.pdf
- GomSpace NanoMind A3200 page (NanoDock size): https://gomspace.com/shop/subsystems/computers/nanomind-a3200.aspx
- Rawson, Best Practices and Considerations for Planning and Conducting Integration of University CubeSats, Georgia Tech SSDL: https://ssdl1.gatech.edu/sites/default/files/ssdl-files/papers/mastersProjects/8900_Rawson_AE8900_Report.pdf
- University Nanosat Program, GSE, AI&T and environmental test workshop: https://universitynanosat.org/downloads/resources/mission-concept-program-workshops/11%20UNP%20GSE%20AI&T%20Env%20Test%20Workshop%20Presentation.pdf
- Miller, Vibrational Analysis of a 12U Chassis, AFIT thesis, 2016: https://scholar.afit.edu/etd/441
