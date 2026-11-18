# v1-s1 is not certified

5 of 8 checks pass, decided by V4's one gate (benchmarks.runner.score()). No certificate or proof was written for this layout.

## Failed checks

- **layout_validated** fails. The layout is REJECTED, not VALIDATED, with 9 problems. Rocket Lab (formerly Sinclair Interplanetary) RW-0.01 (10 mNms reaction wheel) sits -31.51 mm from a wall where 1.2 mm is needed.
- **engineering_violations** fails. 5 engineering violations. The layout reaches 127.1 mm past the usable length (beyond the end plate). Satlab SRX-8 X-band Transmitter cannot be mounted (no wall, end plate or corner rail within 40 mm in front of its mounting side (+x) — not within reach). GomSpace NanoPower BPX 100 Wh cannot be mounted (every bracket path is blocked (cheapest: sheet to the +x wall, blocked by harness0)).
- **all_parts_placed** fails. 8 of 9 packed units are placed. The packer could not place XCAM (XCAM Scientific) C3D CubeSat Camera.

IDEALIZED boxes of catalog size (simplified shape) stand in for XCAM (XCAM Scientific) C3D CubeSat Camera (xcam-c3d), Satlab SRX-8 X-band Transmitter (satlab-srx-8), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh.1), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh.2), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh.3), Rocket Lab (formerly Sinclair Interplanetary) RW-0.01 (10 mNms reaction wheel) (rocket-lab-rw-0-01.1), Rocket Lab (formerly Sinclair Interplanetary) RW-0.01 (10 mNms reaction wheel) (rocket-lab-rw-0-01.2), Rocket Lab (formerly Sinclair Interplanetary) RW-0.01 (10 mNms reaction wheel) (rocket-lab-rw-0-01.3), GomSpace NanoMind A3200 (gomspace-nanomind-a3200).

V3's Builder recommends parts this design leaves out. V3's Builder also recommends CubeSpace Magnetorquer rod CR0004-G2 (CubeTorquer) for the magnetorquers slot; V4 leaves it out because the catalog publishes no full size for it, so V4 cannot pack its shape. Its mass and volume are not in this design, so the mass and centre-of-mass checks do not count it.

Conceptual design only, not flight-qualified.
