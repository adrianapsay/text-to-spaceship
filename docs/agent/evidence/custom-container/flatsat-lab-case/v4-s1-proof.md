# V4 preface to the proof for v4-s1

V4's one gate (benchmarks.runner.score()) certified this layout: all 7 checks pass. Conceptual design only, not flight-qualified.

10 packed part(s) are IDEALIZED boxes of their catalog size (simplified shape): Blue Canyon Technologies XACT-15 (bct-xact-15), arcsec Sagitta star tracker (arcsec-sagitta), CubeSpace CubeWheel CW0162 (cubespace-cubewheel-cw0162.1), CubeSpace CubeWheel CW0162 (cubespace-cubewheel-cw0162.2), CubeSpace CubeWheel CW0162 (cubespace-cubewheel-cw0162.3), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh), ISISPACE ICEPS2 Compact Electrical Power System (Type A) (isispace-iceps2-type-a), Satlab SRS-4 Full-duplex High-speed S-band Transceiver (satlab-srs-4), Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S) (xiphos-q7), Simera Sense MultiScape50 (simera-sense-multiscape50). The clearances below are proved for those boxes, not for the real parts.

This is a custom container, Flatsat lab case, a plain box 600 x 400 x 300 mm inside, not a CubeSat frame. The CubeSat checks do not apply and were not run. They are V3's Stage 2 frame model (corner rails, 2 mm walls, end plates, harness channel, PC/104 stack), bracket mounting and the CDS centre-of-mass box. The container's walls (10 mm) only set the outer size that is drawn; their strength and mass are not modelled, and the mass limit does not count them. How each part is fixed to the container (brackets, rails, fasteners) is not checked.

This is not a CubeSat certification. It proves the geometry inside a plain box.

Also Not checked yet: loads and vibration, thermal, power, harness routing, fields of view, insertion order.

---
# Proof that layout v4-s1 fits in a custom container

The container is the brief's custom container, Flatsat lab case, a plain box 600 x 400 x 300 mm inside. It is not a CubeSat frame: it has no corner rails, end plates, harness channel, PC/104 stack or brackets, and none of those are checked.

**Theorem.** The parts below lie inside the container, at least 1.2 mm from its inside faces and at least 10 mm from each other.

## Lemma 1 — every part is inside the enclosure

The admissible region for part vertices is the box x ∈ [-298.800, 298.800], y ∈ [-198.800, 198.800], z ∈ [-148.800, 148.800] mm. A box is convex and every part lies in the convex hull of its own vertices, so if all transformed vertices satisfy the bounds the whole part does.

| Part | tightest margin (mm) | axis |
|---|---|---|
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | 0.0020 | x |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | 0.0020 | y |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | 0.0020 | z |
| simera-sense-multiscape50 (Simera Sense MultiScape50) | 0.0020 | y |
| cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | 0.0020 | z |
| cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | 0.0020 | y |
| cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | 0.0020 | z |
| arcsec-sagitta (arcsec Sagitta star tracker) | 0.0020 | z |
| gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | 0.0020 | z |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | 0.0020 | z |

## Lemma 2 — convex separation

For point sets A, B and a unit vector n: if max over A of n·a ≤ h and min over B of n·b ≥ h + g, then every point of conv(A) is at least g from every point of conv(B). Each part lies in conv(its vertices).

## Lemma 3 — parts with hollows or holes

A part may be cut by planes into cells. Each solid piece (part ∩ cell) lies in the convex hull of the part's surface clipped to the cell, plus any cell corner inside the solid. If every piece pair of two parts is separated by g + 2δ with δ = 0.1 µm (the certified cover inflation), the parts are separated by g.

## Pairwise separation

| Part A | Part B | method | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|---|
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | hull plane | 10.0020 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | hull plane | 10.0341 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | simera-sense-multiscape50 (Simera Sense MultiScape50) | hull plane | 116.0040 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | hull plane | 116.0040 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | hull plane | 63.0040 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | hull plane | 150.0060 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | arcsec-sagitta (arcsec Sagitta star tracker) | hull plane | 150.0060 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 210.0080 | 10.000 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 210.0080 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | hull plane | 10.0020 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | simera-sense-multiscape50 (Simera Sense MultiScape50) | hull plane | 63.0020 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | hull plane | 63.0020 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | hull plane | 10.0020 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | hull plane | 97.0040 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | arcsec-sagitta (arcsec Sagitta star tracker) | hull plane | 97.0040 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 157.0060 | 10.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 157.0060 | 10.000 |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | simera-sense-multiscape50 (Simera Sense MultiScape50) | hull plane | 10.0020 | 10.000 |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | hull plane | 10.0020 | 10.000 |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | hull plane | 42.0020 | 10.000 |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | hull plane | 44.0040 | 10.000 |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | arcsec-sagitta (arcsec Sagitta star tracker) | hull plane | 44.0040 | 10.000 |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 104.0060 | 10.000 |
| isispace-iceps2-type-a (ISISPACE ICEPS2 Compact Electrical Power System (Type A)) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 104.0060 | 10.000 |
| simera-sense-multiscape50 (Simera Sense MultiScape50) | cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | hull plane | 10.0020 | 10.000 |
| simera-sense-multiscape50 (Simera Sense MultiScape50) | cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | hull plane | 29.0000 | 10.000 |
| simera-sense-multiscape50 (Simera Sense MultiScape50) | cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | hull plane | 10.0020 | 10.000 |
| simera-sense-multiscape50 (Simera Sense MultiScape50) | arcsec-sagitta (arcsec Sagitta star tracker) | hull plane | 44.0040 | 10.000 |
| simera-sense-multiscape50 (Simera Sense MultiScape50) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 10.0020 | 10.000 |
| simera-sense-multiscape50 (Simera Sense MultiScape50) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 106.0040 | 10.000 |
| cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | hull plane | 84.5020 | 10.000 |
| cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | hull plane | 10.0020 | 10.000 |
| cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | arcsec-sagitta (arcsec Sagitta star tracker) | hull plane | 10.0020 | 10.000 |
| cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 70.0040 | 10.000 |
| cubespace-cubewheel-cw0162.1 (CubeSpace CubeWheel CW0162) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 70.0040 | 10.000 |
| cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | hull plane | 84.5020 | 10.000 |
| cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | arcsec-sagitta (arcsec Sagitta star tracker) | hull plane | 118.5040 | 10.000 |
| cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 123.0040 | 10.000 |
| cubespace-cubewheel-cw0162.2 (CubeSpace CubeWheel CW0162) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 180.5040 | 10.000 |
| cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | arcsec-sagitta (arcsec Sagitta star tracker) | hull plane | 10.0020 | 10.000 |
| cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 14.0020 | 10.000 |
| cubespace-cubewheel-cw0162.3 (CubeSpace CubeWheel CW0162) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 72.0020 | 10.000 |
| arcsec-sagitta (arcsec Sagitta star tracker) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 10.0020 | 10.000 |
| arcsec-sagitta (arcsec Sagitta star tracker) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 10.0020 | 10.000 |
| gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 10.0020 | 10.000 |

> **Arithmetic.** All inequalities are evaluated in float64 from the original float32 STL vertices and the integer-µm poses. Rounding allowance: poses are exact multiples of 1 µm; every certified gap above exceeds the required value by more than the 1e-9 mm comparison tolerance, and cover pieces carry their δ = 0.1 µm inflation explicitly.

---
Independent check: run `python check_certificate.py certificate.json <folder with the STL files>`. It uses only the Python standard library, reloads the original STL files, verifies their SHA-256, re-applies every transform and re-evaluates every inequality above.
