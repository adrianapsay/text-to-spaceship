# v1-s1 is not certified

4 of 8 checks pass, decided by V4's one gate (benchmarks.runner.score()). No certificate or proof was written for this layout.

## Failed checks

- **layout_validated** fails. The layout is REJECTED, not VALIDATED, with 3 problems. The packer could not place XCAM (XCAM Scientific) C3D CubeSat Camera, AAC Clyde Space STARBUCK-NANO.
- **engineering_violations** fails. 2 engineering violations. Satlab SRS-4 Full-duplex High-speed S-band Transceiver cannot be mounted (no wall, end plate or corner rail within 40 mm in front of its mounting side (+x) — not within reach). The centre of mass of the packed parts (frame and external hardware excluded) sits 86.9 mm off centre along z, outside the CDS box of plus or minus 70 mm.
- **all_parts_placed** fails. 2 of 4 packed units are placed. The packer could not place XCAM (XCAM Scientific) C3D CubeSat Camera, AAC Clyde Space STARBUCK-NANO.
- **com_offset_max_mm** fails. The centre of mass of the packed parts (frame and external hardware excluded) is 91.9 mm from the envelope centre, and the brief allows 40 mm.

IDEALIZED boxes of catalog size (simplified shape) stand in for XCAM (XCAM Scientific) C3D CubeSat Camera (xcam-c3d), GomSpace NanoMind A3200 (gomspace-nanomind-a3200), AAC Clyde Space STARBUCK-NANO (aac-clyde-space-starbuck-nano), Satlab SRS-4 Full-duplex High-speed S-band Transceiver (satlab-srs-4).

V3's Builder recommends parts this design leaves out. V3's Builder also recommends CubeSpace Magnetorquer rod CR0004-G2 (CubeTorquer) for the magnetorquers slot; V4 leaves it out because the catalog publishes no full size for it, so V4 cannot pack its shape. Its mass and volume are not in this design, so the mass and centre-of-mass checks do not count it.

Conceptual design only, not flight-qualified.
