# PC/104 adapter plate (kind: adapter_plate): carries a small payload with a 4-hole square pattern on the PC/104 stack
# rods. CAD-as-code idioms (Straub): named parameters in mm, a parameter gate before the kernel, the whole outline
# with corner radii, holes and cut-outs as one 2D sketch, one extrude, and edge chamfers last.
# The PC/104 board size is 90.17 x 95.89 mm; the hole inset is an assumption: check it against your stack's drawing.
from build123d import *

# ---------------------------------------------------------------- parameters (mm)
board_x = 90.17           # PC/104 board width
board_y = 95.89           # PC/104 board length
thickness = 2.5
corner_r = 4.0            # outline corner radius
stack_hole_d = 3.4        # M3 clearance for the stack rods
stack_inset = 5.08        # hole centre to the board edges (0.2 in) - assumption
payload_pitch = 30.0      # payload mounting square (centre to centre)
payload_hole_d = 2.7      # M2.5 clearance
aperture_d = 22.0         # central opening (lens or harness pass-through)
pocket = 14.0             # side length of the four lightening pockets
pocket_r = 3.0            # pocket corner radius
edge_chamfer = 0.4
min_wall = 1.0

# ---------------------------------------------------------------- parameter gate
if stack_inset - stack_hole_d / 2 < min_wall:
    raise ValueError("stack holes too close to the edge")
if payload_pitch / 2 - payload_hole_d / 2 - aperture_d / 2 < min_wall / 2:
    raise ValueError("payload holes cut into the aperture")
pocket_c = (board_x / 2 + payload_pitch / 2) / 2      # pockets halfway between payload square and edge
if pocket_c - pocket / 2 < payload_pitch / 2 + payload_hole_d / 2 + min_wall:
    raise ValueError("pockets run into the payload holes; make them smaller")
if pocket_c + pocket / 2 > board_x / 2 - min_wall:
    raise ValueError("pockets run into the plate edge")
chamfer_len = min(edge_chamfer, 0.25 * thickness)    # soft cap

# ---------------------------------------------------------------- one 2D sketch, one extrude
with BuildPart() as plate:
    with BuildSketch():
        RectangleRounded(board_x, board_y, corner_r)
        with GridLocations(board_x - 2 * stack_inset, board_y - 2 * stack_inset, 2, 2):
            Circle(stack_hole_d / 2, mode=Mode.SUBTRACT)
        with GridLocations(payload_pitch, payload_pitch, 2, 2):
            Circle(payload_hole_d / 2, mode=Mode.SUBTRACT)
        Circle(aperture_d / 2, mode=Mode.SUBTRACT)
        with Locations((pocket_c, 0), (-pocket_c, 0), (0, pocket_c), (0, -pocket_c)):
            RectangleRounded(pocket, pocket, pocket_r, mode=Mode.SUBTRACT)
    extrude(amount=thickness)
    # ------------------------------------------------------------ finishing last: outer edges only
    top = plate.faces().sort_by(Axis.Z)[-1]
    chamfer(top.outer_wire().edges(), length=chamfer_len)

result = plate.part
