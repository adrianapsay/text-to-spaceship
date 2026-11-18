# V4 preface to the proof for v1-s1

V4's one gate (benchmarks.runner.score()) certified this layout: all 7 checks pass. Conceptual design only, not flight-qualified.

User parts (Battery, 300 g each, Camera, 200 g each, Flight computer, 45 g each) are checked with the user's STL mesh and the mass the user gives; V4 does not check that mass, the material or where the part looks or connects.

This is a custom container, Bay, a plain box 250 x 150 x 100 mm inside, not a CubeSat frame. The CubeSat checks do not apply and were not run. They are V3's Stage 2 frame model (corner rails, 2 mm walls, end plates, harness channel, PC/104 stack), bracket mounting and the CDS centre-of-mass box. The container's walls and their mass are not modelled; parts are checked against its inside faces only, and the mass limit does not count the container. How each part is fixed to the container (brackets, rails, fasteners) is not checked. No centre-of-mass box is checked, because the brief gives none (container.com_box_mm).

This is not a CubeSat certification. It proves the geometry inside a plain box.

Also Not checked yet: loads and vibration, thermal, power, harness routing, fields of view, insertion order.

---
# Proof that layout v1-s1 fits in a custom container

The container is the brief's custom container, Bay, a plain box 250 x 150 x 100 mm inside. It is not a CubeSat frame: it has no corner rails, end plates, harness channel, PC/104 stack or brackets, and none of those are checked.

**Theorem.** The parts below lie inside the container, at least 1.2 mm from its inside faces and at least 3 mm from each other.

## Lemma 1 — every part is inside the enclosure

The admissible region for part vertices is the box x ∈ [-123.800, 123.800], y ∈ [-73.800, 73.800], z ∈ [-48.800, 48.800] mm. A box is convex and every part lies in the convex hull of its own vertices, so if all transformed vertices satisfy the bounds the whole part does.

| Part | tightest margin (mm) | axis |
|---|---|---|
| user-camera (Camera) | 0.0020 | x |
| user-flight-computer (Flight computer) | 0.0020 | z |
| user-battery (Battery) | 0.0020 | y |

## Lemma 2 — convex separation

For point sets A, B and a unit vector n: if max over A of n·a ≤ h and min over B of n·b ≥ h + g, then every point of conv(A) is at least g from every point of conv(B). Each part lies in conv(its vertices).

## Lemma 3 — parts with hollows or holes

A part may be cut by planes into cells. Each solid piece (part ∩ cell) lies in the convex hull of the part's surface clipped to the cell, plus any cell corner inside the solid. If every piece pair of two parts is separated by g + 2δ with δ = 0.1 µm (the certified cover inflation), the parts are separated by g.

## Pairwise separation

| Part A | Part B | method | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|---|
| user-camera (Camera) | user-flight-computer (Flight computer) | piece planes | 3.8347 | 3.000 |
| user-camera (Camera) | user-battery (Battery) | hull plane | 43.0020 | 3.000 |
| user-flight-computer (Flight computer) | user-battery (Battery) | hull plane | 3.0020 | 3.000 |

> **Arithmetic.** All inequalities are evaluated in float64 from the original float32 STL vertices and the integer-µm poses. Rounding allowance: poses are exact multiples of 1 µm; every certified gap above exceeds the required value by more than the 1e-9 mm comparison tolerance, and cover pieces carry their δ = 0.1 µm inflation explicitly.

---
Independent check: run `python check_certificate.py certificate.json <folder with the STL files>`. It uses only the Python standard library, reloads the original STL files, verifies their SHA-256, re-applies every transform and re-evaluates every inequality above.
