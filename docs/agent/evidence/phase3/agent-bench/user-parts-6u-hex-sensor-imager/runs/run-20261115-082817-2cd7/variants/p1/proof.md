# V4 preface to the proof for p1

V4's one gate (benchmarks.runner.score()) certified this layout: all 8 checks pass. Conceptual design only, not flight-qualified.

6 packed part(s) are IDEALIZED boxes of their catalog size (simplified shape): GomSpace NanoMind A3200 (gomspace-nanomind-a3200), AAC Clyde Space STARBUCK-NANO (aac-clyde-space-starbuck-nano), Dragonfly Aerospace Gecko (dragonfly-aerospace-gecko), AAC Clyde Space OPTIMUS-40 (aac-clyde-space-optimus-40), Blue Canyon Technologies XACT-15 (bct-xact-15), Satlab SRS-4 Full-duplex High-speed S-band Transceiver (satlab-srs-4). The clearances below are proved for those boxes, not for the real parts.

Insertion order is Not checked yet. Where the proof below speaks of assembly conditions, it means mounting and bracket reserves from V3's Stage 2 model, not the order in which parts go in.

Also Not checked yet: launch loads and vibration, thermal, power over an orbit, pointing, harness routing, fields of view.

---
# Proof that layout p1 fits — ENGINEERING-CONSTRAINED (Stage 2)

**Theorem.** The parts below occupy pairwise-disjoint regions inside the enclosure, keep the required clearances to each other and to the frame, and satisfy the stated balance and assembly conditions.

## Lemma 1 — every part is inside the enclosure

The admissible region for part vertices is the box x ∈ [-109.950, 109.950], y ∈ [-46.800, 46.800], z ∈ [-179.800, 179.800] mm. A box is convex and every part lies in the convex hull of its own vertices, so if all transformed vertices satisfy the bounds the whole part does.

| Part | tightest margin (mm) | axis |
|---|---|---|
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | 1.8020 | y |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | 1.8020 | y |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | 1.8020 | y |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | 1.8020 | y |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | 1.8020 | y |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | 1.8020 | y |
| user-team-hex-sensor-housing (Team hex sensor housing) | 1.8020 | x |

## Lemma 2 — convex separation

For point sets A, B and a unit vector n: if max over A of n·a ≤ h and min over B of n·b ≥ h + g, then every point of conv(A) is at least g from every point of conv(B). Each part lies in conv(its vertices).

## Lemma 3 — parts with hollows or holes

A part may be cut by planes into cells. Each solid piece (part ∩ cell) lies in the convex hull of the part's surface clipped to the cell, plus any cell corner inside the solid. If every piece pair of two parts is separated by g + 2δ with δ = 0.1 µm (the certified cover inflation), the parts are separated by g.

## Pairwise separation

| Part A | Part B | method | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|---|
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | hull plane | 66.6960 | 2.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | hull plane | 2.2020 | 2.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | hull plane | 27.2020 | 2.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 52.3720 | 2.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | hull plane | 52.3720 | 2.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | user-team-hex-sensor-housing (Team hex sensor housing) | hull plane | 27.2020 | 2.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | hull plane | 8.7960 | 2.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | hull plane | 46.4460 | 2.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 2.2020 | 2.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | hull plane | 56.2960 | 2.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | user-team-hex-sensor-housing (Team hex sensor housing) | hull plane | 7.9071 | 2.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | hull plane | 2.2020 | 2.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 2.2020 | 2.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | hull plane | 2.2020 | 2.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | user-team-hex-sensor-housing (Team hex sensor housing) | hull plane | 2.2020 | 2.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bct-xact-15 (Blue Canyon Technologies XACT-15) | hull plane | 12.6460 | 2.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | hull plane | 2.2020 | 2.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | user-team-hex-sensor-housing (Team hex sensor housing) | hull plane | 4.2440 | 2.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | hull plane | 22.4960 | 2.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | user-team-hex-sensor-housing (Team hex sensor housing) | hull plane | 47.0720 | 2.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | user-team-hex-sensor-housing (Team hex sensor housing) | hull plane | 47.0720 | 2.200 |

## Frame and keep-outs

| Part | item | certified gap ≥ (mm) | required (mm) |
|---|---|---|---|
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail+x+y | 168.0980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail+x-y | 168.0980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail-x+y | 1.2020 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | rail-x-y | 79.3980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | harness0 | 164.5980 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:aac-clyde-space-starbuck-nano | 82.8960 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:dragonfly-aerospace-gecko | 2.2020 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:aac-clyde-space-optimus-40 | 27.2020 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:bct-xact-15 | 82.8960 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:satlab-srs-4 | 52.3720 | 1.200 |
| gomspace-nanomind-a3200 (GomSpace NanoMind A3200) | bracket:user-team-hex-sensor-housing | 27.2020 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | rail+x+y | 117.9280 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | rail+x-y | 117.9280 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | rail-x+y | 70.2980 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | rail-x-y | 1.2020 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | harness0 | 114.4280 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | bracket:gomspace-nanomind-a3200 | 73.7960 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | bracket:dragonfly-aerospace-gecko | 73.7960 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | bracket:aac-clyde-space-optimus-40 | 73.7960 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | bracket:bct-xact-15 | 2.2020 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | bracket:satlab-srs-4 | 73.7960 | 1.200 |
| aac-clyde-space-starbuck-nano (AAC Clyde Space STARBUCK-NANO) | bracket:user-team-hex-sensor-housing | 4.7000 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | rail+x+y | 60.8960 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | rail+x-y | 60.8960 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | rail-x+y | 43.4040 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | rail-x-y | 43.4040 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | harness0 | 57.3960 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | bracket:gomspace-nanomind-a3200 | 2.2020 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | bracket:aac-clyde-space-starbuck-nano | 24.9960 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | bracket:aac-clyde-space-optimus-40 | 2.2020 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | bracket:bct-xact-15 | 24.9960 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | bracket:satlab-srs-4 | 2.2020 | 1.200 |
| dragonfly-aerospace-gecko (Dragonfly Aerospace Gecko) | bracket:user-team-hex-sensor-housing | 46.9020 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail+x+y | 117.9280 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail+x-y | 117.9280 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail-x+y | 1.2020 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | rail-x-y | 59.1480 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | harness0 | 114.4280 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:gomspace-nanomind-a3200 | 27.2020 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:aac-clyde-space-starbuck-nano | 62.6460 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:dragonfly-aerospace-gecko | 2.2020 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:bct-xact-15 | 62.6460 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:satlab-srs-4 | 2.2020 | 1.200 |
| aac-clyde-space-optimus-40 (AAC Clyde Space OPTIMUS-40) | bracket:user-team-hex-sensor-housing | 4.7000 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | rail+x+y | 36.4980 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | rail+x-y | 15.7260 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | rail-x+y | 93.5740 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | rail-x-y | 93.5740 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | harness0 | 12.2260 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | bracket:gomspace-nanomind-a3200 | 52.3720 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | bracket:aac-clyde-space-starbuck-nano | 2.2020 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | bracket:dragonfly-aerospace-gecko | 39.9960 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | bracket:aac-clyde-space-optimus-40 | 39.9960 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | bracket:satlab-srs-4 | 39.9960 | 1.200 |
| bct-xact-15 (Blue Canyon Technologies XACT-15) | bracket:user-team-hex-sensor-housing | 97.0720 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | rail+x+y | 28.5260 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | rail+x-y | 68.9980 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | rail-x+y | 93.5740 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | rail-x-y | 93.5740 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | harness0 | 25.0260 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | bracket:gomspace-nanomind-a3200 | 52.3720 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | bracket:aac-clyde-space-starbuck-nano | 72.4960 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | bracket:dragonfly-aerospace-gecko | 2.2020 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | bracket:aac-clyde-space-optimus-40 | 2.2020 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | bracket:bct-xact-15 | 72.4960 | 1.200 |
| satlab-srs-4 (Satlab SRS-4 Full-duplex High-speed S-band Transceiver) | bracket:user-team-hex-sensor-housing | 97.0720 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | rail+x+y | 162.7980 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | rail+x-y | 162.7980 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | rail-x+y | 28.0960 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | rail-x-y | 14.9040 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | harness0 | 159.2980 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | bracket:gomspace-nanomind-a3200 | 31.5940 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | bracket:aac-clyde-space-starbuck-nano | 18.4020 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | bracket:dragonfly-aerospace-gecko | 31.5940 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | bracket:aac-clyde-space-optimus-40 | 31.5940 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | bracket:bct-xact-15 | 47.0720 | 1.200 |
| user-team-hex-sensor-housing (Team hex sensor housing) | bracket:satlab-srs-4 | 47.0720 | 1.200 |

## Lemma 5 — every part is fixed to the chassis

The inner wall planes are x = -111.150 and 111.150, y = -48.000 and 48.000 mm; the end plates are at z = -181.000 and 181.000 mm; the corner rails are frame items. Every bracket's reserved box has its target face on one of these planes, or on the face of a corner rail it overlaps, so each bracket is fixed to chassis structure and never to another part. Every part except the PC/104 boards and edge-on boards has a bracket, and a bracket may touch only the parts it holds (its exemptions are exactly those parts).

> **Arithmetic.** All inequalities are evaluated in float64 from the original float32 STL vertices and the integer-µm poses. Rounding allowance: poses are exact multiples of 1 µm; every certified gap above exceeds the required value by more than the 1e-9 mm comparison tolerance, and cover pieces carry their δ = 0.1 µm inflation explicitly.

---
Independent check: run `python check_certificate.py certificate.json <folder with the STL files>`. It uses only the Python standard library, reloads the original STL files, verifies their SHA-256, re-applies every transform and re-evaluates every inequality above.
