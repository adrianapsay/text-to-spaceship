# V4 preface to the proof for v1-s1

V4's one gate (benchmarks.runner.score()) certified this layout: all 8 checks pass. Conceptual design only, not flight-qualified.

6 packed part(s) are IDEALIZED boxes of their catalog size (simplified shape): SkyFox Labs piNAV-NG/FM (Flight Model) (skyfox-labs-pinav-ng-fm), GomSpace NanoCom AX100 (gomspace-nanocom-ax100), Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S) (xiphos-q7), KP Labs Leopard DPU (Data Processing Unit) (kp-labs-leopard-dpu), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh), XCAM (XCAM Scientific) C3D CubeSat Camera (xcam-c3d). The clearances below are proved for those boxes, not for the real parts.

This is a custom container, UAV avionics bay, a plain box 300 x 200 x 120 mm inside, not a CubeSat frame. The CubeSat checks do not apply and were not run. They are V3's Stage 2 frame model (corner rails, 2 mm walls, end plates, harness channel, PC/104 stack), bracket mounting and the CDS centre-of-mass box. The container's walls (2 mm) only set the outer size that is drawn; their strength and mass are not modelled, and the mass limit does not count them. How each part is fixed to the container (brackets, rails, fasteners) is not checked.

This is not a CubeSat certification. It proves the geometry inside a plain box.

Also Not checked yet: loads and vibration, thermal, power, harness routing, fields of view, insertion order.

---
# Proof that layout v1-s1 fits in a custom container

The container is the brief's custom container, UAV avionics bay, a plain box 300 x 200 x 120 mm inside. It is not a CubeSat frame: it has no corner rails, end plates, harness channel, PC/104 stack or brackets, and none of those are checked.

**Theorem.** The parts below lie inside the container, at least 1.2 mm from its inside faces and at least 3 mm from each other.

## Lemma 1 — every part is inside the enclosure

The admissible region for part vertices is the box x ∈ [-148.800, 148.800], y ∈ [-98.800, 98.800], z ∈ [-58.800, 58.800] mm. A box is convex and every part lies in the convex hull of its own vertices, so if all transformed vertices satisfy the bounds the whole part does.

| Part | tightest margin (mm) | axis |
|---|---|---|
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | 0.0020 | y |
| gomspace-nanocom-ax100 (GomSpace NanoCom AX100) | 0.0020 | z |
| xcam-c3d (XCAM (XCAM Scientific) C3D CubeSat Camera) | 0.0020 | y |
| skyfox-labs-pinav-ng-fm (SkyFox Labs piNAV-NG/FM (Flight Model)) | 0.0020 | z |
| kp-labs-leopard-dpu (KP Labs Leopard DPU (Data Processing Unit)) | 0.0020 | z |
| gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | 0.0020 | y |

## Lemma 2 — convex separation

For point sets A, B and a unit vector n: if max over A of n·a ≤ h and min over B of n·b ≥ h + g, then every point of conv(A) is at least g from every point of conv(B). Each part lies in conv(its vertices).

## Lemma 3 — parts with hollows or holes

A part may be cut by planes into cells. Each solid piece (part ∩ cell) lies in the convex hull of the part's surface clipped to the cell, plus any cell corner inside the solid. If every piece pair of two parts is separated by g + 2δ with δ = 0.1 µm (the certified cover inflation), the parts are separated by g.

## Pairwise separation

| Part A | Part B | method | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|---|
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | gomspace-nanocom-ax100 (GomSpace NanoCom AX100) | hull plane | 3.0020 | 3.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | xcam-c3d (XCAM (XCAM Scientific) C3D CubeSat Camera) | hull plane | 3.0020 | 3.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | skyfox-labs-pinav-ng-fm (SkyFox Labs piNAV-NG/FM (Flight Model)) | hull plane | 46.0040 | 3.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | kp-labs-leopard-dpu (KP Labs Leopard DPU (Data Processing Unit)) | hull plane | 51.0020 | 3.000 |
| xiphos-q7 (Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 101.0040 | 3.000 |
| gomspace-nanocom-ax100 (GomSpace NanoCom AX100) | xcam-c3d (XCAM (XCAM Scientific) C3D CubeSat Camera) | hull plane | 16.0020 | 3.000 |
| gomspace-nanocom-ax100 (GomSpace NanoCom AX100) | skyfox-labs-pinav-ng-fm (SkyFox Labs piNAV-NG/FM (Flight Model)) | hull plane | 3.0020 | 3.000 |
| gomspace-nanocom-ax100 (GomSpace NanoCom AX100) | kp-labs-leopard-dpu (KP Labs Leopard DPU (Data Processing Unit)) | hull plane | 9.1020 | 3.000 |
| gomspace-nanocom-ax100 (GomSpace NanoCom AX100) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 114.0040 | 3.000 |
| xcam-c3d (XCAM (XCAM Scientific) C3D CubeSat Camera) | skyfox-labs-pinav-ng-fm (SkyFox Labs piNAV-NG/FM (Flight Model)) | hull plane | 9.9020 | 3.000 |
| xcam-c3d (XCAM (XCAM Scientific) C3D CubeSat Camera) | kp-labs-leopard-dpu (KP Labs Leopard DPU (Data Processing Unit)) | hull plane | 3.0020 | 3.000 |
| xcam-c3d (XCAM (XCAM Scientific) C3D CubeSat Camera) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 3.0020 | 3.000 |
| skyfox-labs-pinav-ng-fm (SkyFox Labs piNAV-NG/FM (Flight Model)) | kp-labs-leopard-dpu (KP Labs Leopard DPU (Data Processing Unit)) | hull plane | 3.0020 | 3.000 |
| skyfox-labs-pinav-ng-fm (SkyFox Labs piNAV-NG/FM (Flight Model)) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 107.9040 | 3.000 |
| kp-labs-leopard-dpu (KP Labs Leopard DPU (Data Processing Unit)) | gomspace-nanopower-bpx-100wh (GomSpace NanoPower BPX 100 Wh) | hull plane | 9.0120 | 3.000 |

> **Arithmetic.** All inequalities are evaluated in float64 from the original float32 STL vertices and the integer-µm poses. Rounding allowance: poses are exact multiples of 1 µm; every certified gap above exceeds the required value by more than the 1e-9 mm comparison tolerance, and cover pieces carry their δ = 0.1 µm inflation explicitly.

---
Independent check: run `python check_certificate.py certificate.json <folder with the STL files>`. It uses only the Python standard library, reloads the original STL files, verifies their SHA-256, re-applies every transform and re-evaluates every inequality above.
