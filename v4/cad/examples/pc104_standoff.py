# PC/104 stack standoff (kind: panel_standoff). CAD-as-code idioms (Straub, ch. 2-4 and 8): every dimension is a
# named parameter in mm, the parameters are checked before the kernel runs, the 2D sketch comes before the 3D
# extrude, and edge finishing (chamfers) comes last, capped to what the wall allows.
from build123d import *

# ---------------------------------------------------------------- parameters (mm)
stack_height = 15.24      # PC/104 board-to-board pitch (0.6 in)
across_flats = 6.0        # hex size across the flats
hole_d = 3.2              # M3 clearance hole (through)
end_chamfer = 0.3         # chamfer on the outer and hole edges at both ends
min_wall = 1.0            # the wall the part must keep (the runner checks it independently)

# ---------------------------------------------------------------- parameter gate (before any geometry)
wall = (across_flats - hole_d) / 2
if wall < min_wall:
    raise ValueError(f"wall between hole and flats must be >= {min_wall} mm, got {wall:.2f} mm "
                     f"(across_flats {across_flats}, hole_d {hole_d})")
if stack_height <= 4 * end_chamfer:
    raise ValueError(f"stack_height {stack_height} mm is too short for {end_chamfer} mm chamfers")
chamfer_len = min(end_chamfer, 0.3 * wall)       # soft cap: never eat more than 30 % of the wall

# ---------------------------------------------------------------- 2D sketch, then 3D
with BuildPart() as standoff:
    with BuildSketch():
        RegularPolygon(radius=across_flats / 2, side_count=6, major_radius=False)
        Circle(hole_d / 2, mode=Mode.SUBTRACT)
    extrude(amount=stack_height)
    # ------------------------------------------------------------ finishing last
    ends = standoff.edges().filter_by(Axis.Z, reverse=True).group_by(Axis.Z)
    chamfer(ends[0] + ends[-1], length=chamfer_len)

result = standoff.part
