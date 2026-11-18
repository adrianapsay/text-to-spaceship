# V4 preface to the proof for p1

V4's one gate (benchmarks.runner.score()) certified this layout: all 8 checks pass. Conceptual design only, not flight-qualified.

3 packed part(s) are IDEALIZED boxes of their catalog size (simplified shape): AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur) (aac-clyde-space-pulsar-utrx), GomSpace NanoMind A3200 (gomspace-nanomind-a3200), AAC Clyde Space OPTIMUS-40 (aac-clyde-space-optimus-40). The clearances below are proved for those boxes, not for the real parts.

Insertion order is Not checked yet. Where the proof below speaks of assembly conditions, it means mounting and bracket reserves from V3's Stage 2 model, not the order in which parts go in.

Also Not checked yet: launch loads and vibration, thermal, power over an orbit, pointing, harness routing, fields of view.

---
# Proof that layout p1 fits — ENGINEERING-CONSTRAINED (Stage 2)

**Theorem.** The parts below occupy pairwise-disjoint regions inside the enclosure, keep the required clearances to each other and to the frame, and satisfy the stated balance and assembly conditions.

## Lemma 1 — every part is inside the enclosure

The admissible region for part vertices is the box x ∈ [-46.800, 46.800], y ∈ [-46.800, 46.800], z ∈ [-167.050, 167.050] mm. A box is convex and every part lies in the convex hull of its own vertices, so if all transformed vertices satisfy the bounds the whole part does.

| Part | tightest margin (mm) | axis |
|---|---|---|
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | 0.0020 | y |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | 1.8020 | y |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | 0.0020 | y |

## Lemma 2 — convex separation

For point sets A, B and a unit vector n: if max over A of n·a ≤ h and min over B of n·b ≥ h + g, then every point of conv(A) is at least g from every point of conv(B). Each part lies in conv(its vertices).

## Lemma 3 — parts with hollows or holes

A part may be cut by planes into cells. Each solid piece (part ∩ cell) lies in the convex hull of the part's surface clipped to the cell, plus any cell corner inside the solid. If every piece pair of two parts is separated by g + 2δ with δ = 0.1 µm (the certified cover inflation), the parts are separated by g.

## Pairwise separation

| Part A | Part B | method | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|---|
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | hull plane | 2.2020 | 2.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | hull plane | 44.4040 | 2.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | hull plane | 2.2020 | 2.200 |

## Frame and keep-outs

| Part | item | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail+x+y | 27.8250 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail+x-y | 27.8250 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail-x+y | 27.8250 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail-x-y | 27.8250 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | harness0 | 24.3250 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:gomspace-nanomind-a3200 | 2.2020 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:aac-clyde-space-pulsar-utrx | 68.4040 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail+x+y | 79.3980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail+x-y | 16.7980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail-x+y | 79.3980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail-x-y | 1.2020 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | harness0 | 13.2980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:aac-clyde-space-optimus-40 | 26.1745 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:aac-clyde-space-pulsar-utrx | 26.2020 | 1.200 |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | rail+x+y | 33.3250 | 1.200 |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | rail+x-y | 33.3250 | 1.200 |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | rail-x+y | 33.3250 | 1.200 |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | rail-x-y | 33.3250 | 1.200 |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | harness0 | 29.8250 | 1.200 |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | bracket:aac-clyde-space-optimus-40 | 68.3765 | 1.200 |
| aac-clyde-space-pulsar-utrx (AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur)) | bracket:gomspace-nanomind-a3200 | 2.2020 | 1.200 |

## Lemma 5 — every part is fixed to the chassis

The inner wall planes are x = -48.000 and 48.000, y = -48.000 and 48.000 mm; the end plates are at z = -168.250 and 168.250 mm; the corner rails are frame items. Every bracket's reserved box has its target face on one of these planes, or on the face of a corner rail it overlaps, so each bracket is fixed to chassis structure and never to another part. Every part except the PC/104 boards and edge-on boards has a bracket, and a bracket may touch only the parts it holds (its exemptions are exactly those parts).

> **Arithmetic.** All inequalities are evaluated in float64 from the original float32 STL vertices and the integer-µm poses. Rounding allowance: poses are exact multiples of 1 µm; every certified gap above exceeds the required value by more than the 1e-9 mm comparison tolerance, and cover pieces carry their δ = 0.1 µm inflation explicitly.

---
Independent check: run `python check_certificate.py certificate.json <folder with the STL files>`. It uses only the Python standard library, reloads the original STL files, verifies their SHA-256, re-applies every transform and re-evaluates every inequality above.
