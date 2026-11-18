# V4 preface to the proof for v4-s1

V4's one gate (benchmarks.runner.score()) certified this layout: all 9 checks pass. Conceptual design only, not flight-qualified.

2 packed part(s) are IDEALIZED boxes of their catalog size (simplified shape): GomSpace NanoMind A3200 (gomspace-nanomind-a3200), Spacemanic Celeste (spacemanic-celeste). The clearances below are proved for those boxes, not for the real parts.

Insertion order is Not checked yet. Where the proof below speaks of assembly conditions, it means mounting and bracket reserves from V3's Stage 2 model, not the order in which parts go in.

Also Not checked yet: launch loads and vibration, thermal, power over an orbit, pointing, harness routing, fields of view.

---
# Proof that layout v4-s1 fits — ENGINEERING-CONSTRAINED (Stage 2)

**Theorem.** The parts below occupy pairwise-disjoint regions inside the enclosure, keep the required clearances to each other and to the frame, and satisfy the stated balance and assembly conditions.

## Lemma 1 — every part is inside the enclosure

The admissible region for part vertices is the box x ∈ [-46.800, 46.800], y ∈ [-46.800, 46.800], z ∈ [-167.050, 167.050] mm. A box is convex and every part lies in the convex hull of its own vertices, so if all transformed vertices satisfy the bounds the whole part does.

| Part | tightest margin (mm) | axis |
|---|---|---|
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | 1.8020 | y |
| spacemanic-celeste (Spacemanic Celeste) | 1.8020 | x |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | 1.8020 | y |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | 1.8020 | y |

## Lemma 2 — convex separation

For point sets A, B and a unit vector n: if max over A of n·a ≤ h and min over B of n·b ≥ h + g, then every point of conv(A) is at least g from every point of conv(B). Each part lies in conv(its vertices).

## Lemma 3 — parts with hollows or holes

A part may be cut by planes into cells. Each solid piece (part ∩ cell) lies in the convex hull of the part's surface clipped to the cell, plus any cell corner inside the solid. If every piece pair of two parts is separated by g + 2δ with δ = 0.1 µm (the certified cover inflation), the parts are separated by g.

## Pairwise separation

| Part A | Part B | method | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|---|
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | spacemanic-celeste (Spacemanic Celeste) | piece planes | 2.2012 | 2.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | hull plane | 52.8960 | 2.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | hull plane | 2.2020 | 2.200 |
| spacemanic-celeste (Spacemanic Celeste) | gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | hull plane | 7.4440 | 2.200 |
| spacemanic-celeste (Spacemanic Celeste) | user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | hull plane | 29.4020 | 2.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | hull plane | 52.8960 | 2.200 |

## Frame and keep-outs

| Part | item | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | rail+x+y | 56.4980 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | rail+x-y | 51.7980 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | rail-x+y | 56.4980 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | rail-x-y | 1.2020 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | harness0 | 48.2980 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | bracket:spacemanic-celeste | 4.7000 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | bracket:gomspace-nanomind-a3200 | 59.9960 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.2 (Printed L-bracket 40 x 30 x 30 mm) | bracket:user-printed-l-bracket-40-x-30-x-30-mm.1 | 2.2020 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | rail+x+y | 78.9980 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | rail+x-y | 78.9980 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | rail-x+y | 11.0460 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | rail-x-y | 4.9540 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | harness0 | 75.4980 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | bracket:user-printed-l-bracket-40-x-30-x-30-mm.2 | 8.4520 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | bracket:gomspace-nanomind-a3200 | 14.5440 | 1.200 |
| spacemanic-celeste (Spacemanic Celeste) | bracket:user-printed-l-bracket-40-x-30-x-30-mm.1 | 29.4020 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail+x+y | 16.7980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail+x-y | 79.3980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail-x+y | 1.2020 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail-x-y | 79.3980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | harness0 | 13.2980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:user-printed-l-bracket-40-x-30-x-30-mm.2 | 82.8960 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:spacemanic-celeste | 7.4440 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:user-printed-l-bracket-40-x-30-x-30-mm.1 | 82.8960 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | rail+x+y | 56.4980 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | rail+x-y | 19.5960 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | rail-x+y | 56.4980 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | rail-x-y | 33.4040 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | harness0 | 16.0960 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | bracket:user-printed-l-bracket-40-x-30-x-30-mm.2 | 2.2020 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | bracket:spacemanic-celeste | 36.9020 | 1.200 |
| user-printed-l-bracket-40-x-30-x-30-mm.1 (Printed L-bracket 40 x 30 x 30 mm) | bracket:gomspace-nanomind-a3200 | 59.9960 | 1.200 |

## Lemma 5 — every part is fixed to the chassis

The inner wall planes are x = -48.000 and 48.000, y = -48.000 and 48.000 mm; the end plates are at z = -168.250 and 168.250 mm; the corner rails are frame items. Every bracket's reserved box has its target face on one of these planes, or on the face of a corner rail it overlaps, so each bracket is fixed to chassis structure and never to another part. Every part except the PC/104 boards and edge-on boards has a bracket, and a bracket may touch only the parts it holds (its exemptions are exactly those parts).

> **Arithmetic.** All inequalities are evaluated in float64 from the original float32 STL vertices and the integer-µm poses. Rounding allowance: poses are exact multiples of 1 µm; every certified gap above exceeds the required value by more than the 1e-9 mm comparison tolerance, and cover pieces carry their δ = 0.1 µm inflation explicitly.

---
Independent check: run `python check_certificate.py certificate.json <folder with the STL files>`. It uses only the Python standard library, reloads the original STL files, verifies their SHA-256, re-applies every transform and re-evaluates every inequality above.
