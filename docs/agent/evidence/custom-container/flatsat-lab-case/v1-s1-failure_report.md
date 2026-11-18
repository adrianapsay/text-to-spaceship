# v1-s1 is not certified

5 of 7 checks pass, decided by V4's one gate (benchmarks.runner.score()). No certificate or proof was written for this layout.

## Failed checks

- **layout_validated** fails. The layout is INFEASIBLE, not VALIDATED, with 1 problem. The centre of mass of the packed parts (external hardware excluded) sits 114.8 mm off centre along x, outside the brief's centre-of-mass box of plus or minus 40 mm.
- **engineering_violations** fails. 1 engineering violation. The centre of mass of the packed parts (external hardware excluded) sits 114.8 mm off centre along x, outside the brief's centre-of-mass box of plus or minus 40 mm.

IDEALIZED boxes of catalog size (simplified shape) stand in for Blue Canyon Technologies XACT-15 (bct-xact-15), arcsec Sagitta star tracker (arcsec-sagitta), CubeSpace CubeWheel CW0162 (cubespace-cubewheel-cw0162.1), CubeSpace CubeWheel CW0162 (cubespace-cubewheel-cw0162.2), CubeSpace CubeWheel CW0162 (cubespace-cubewheel-cw0162.3), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh), ISISPACE ICEPS2 Compact Electrical Power System (Type A) (isispace-iceps2-type-a), Satlab SRS-4 Full-duplex High-speed S-band Transceiver (satlab-srs-4), Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S) (xiphos-q7), Simera Sense MultiScape50 (simera-sense-multiscape50).

This is a custom container, Flatsat lab case, a plain box 600 x 400 x 300 mm inside, not a CubeSat frame. The CubeSat checks do not apply and were not run. They are V3's Stage 2 frame model (corner rails, 2 mm walls, end plates, harness channel, PC/104 stack), bracket mounting and the CDS centre-of-mass box. The container's walls (10 mm) only set the outer size that is drawn; their strength and mass are not modelled, and the mass limit does not count them. How each part is fixed to the container (brackets, rails, fasteners) is not checked.

Conceptual design only, not flight-qualified.
