# v1-s3 is not certified

5 of 9 checks pass, decided by V4's one gate (benchmarks.runner.score()). No certificate or proof was written for this layout.

## Failed checks

- **layout_validated** fails. The layout is REJECTED, not VALIDATED, with 3 problems. The packer could not place Dragonfly Aerospace Gecko.
- **engineering_violations** fails. 2 engineering violations. PC/104 payload adapter plate cannot be mounted (every bracket path is blocked (cheapest: sheet to the +x wall, blocked by harness0)). The centre of mass of the packed parts (frame and external hardware excluded) sits 128.1 mm off centre along z, outside the CDS box of plus or minus 70 mm.
- **all_parts_placed** fails. 2 of 3 packed units are placed. The packer could not place Dragonfly Aerospace Gecko.
- **com_offset_max_mm** fails. The centre of mass of the packed parts (frame and external hardware excluded) is 129.8 mm from the envelope centre, and the brief allows 40 mm.

IDEALIZED boxes of catalog size (simplified shape) stand in for Dragonfly Aerospace Gecko (dragonfly-aerospace-gecko), GomSpace NanoMind A3200 (gomspace-nanomind-a3200).

Conceptual design only, not flight-qualified.
