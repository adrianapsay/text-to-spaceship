# L-bracket (kind: bracket), e.g. to hold a small payload board square to a CubeSat panel. CAD-as-code idioms
# (Straub): named parameters in mm, a parameter gate before the kernel, the L profile as a 2D sketch extruded to
# width, holes as their own features, and the inner-bend fillet last, capped to the thickness.
from build123d import *

# ---------------------------------------------------------------- parameters (mm)
leg_a = 40.0              # horizontal leg length (outside)
leg_b = 30.0              # vertical leg length (outside)
width = 30.0              # bracket width
thickness = 3.0           # sheet thickness of both legs
hole_d = 3.4              # M3 clearance
hole_edge = 7.0           # hole centre to the free end of a leg
hole_pitch = 16.0         # spacing of the two holes across the width
bend_fillet = 3.0         # inside bend radius (stiffens the corner)
min_wall = 1.0

# ---------------------------------------------------------------- parameter gate
if thickness < min_wall:
    raise ValueError(f"thickness must be >= {min_wall} mm, got {thickness}")
if hole_edge - hole_d / 2 < min_wall or (width - hole_pitch - hole_d) / 2 < min_wall:
    raise ValueError("holes are too close to an edge for the minimum wall")
if hole_edge + hole_d / 2 + bend_fillet > min(leg_a, leg_b) - thickness:
    raise ValueError("holes run into the bend; lengthen the legs or move the holes")
fillet_r = min(bend_fillet, 1.5 * thickness)          # soft cap

# ---------------------------------------------------------------- 2D profile (XZ plane), extruded to width
with BuildPart() as bracket:
    with BuildSketch(Plane.XZ):
        with BuildLine():
            Polyline((0, 0), (leg_a, 0), (leg_a, thickness), (thickness, thickness), (thickness, leg_b),
                     (0, leg_b), close=True)
        make_face()
    extrude(amount=width / 2, both=True)
    # holes in the horizontal leg (through Z) and the vertical leg (through X)
    with Locations(Plane.XY.offset(thickness)):
        with Locations(*[(leg_a - hole_edge, y) for y in (-hole_pitch / 2, hole_pitch / 2)]):
            Hole(hole_d / 2, depth=thickness)
    with Locations(Plane.YZ.offset(thickness)):
        with Locations(*[(y, leg_b - hole_edge) for y in (-hole_pitch / 2, hole_pitch / 2)]):
            Hole(hole_d / 2, depth=thickness)
    # ------------------------------------------------------------ finishing last: the inside bend
    inner = bracket.edges().filter_by(Axis.Y).filter_by_position(Axis.X, thickness - 0.01, thickness + 0.01) \
        .filter_by_position(Axis.Z, thickness - 0.01, thickness + 0.01)
    fillet(inner, radius=fillet_r)

result = bracket.part
