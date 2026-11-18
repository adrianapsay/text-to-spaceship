# v1-s2 is not certified

3 of 7 checks pass, decided by V4's one gate (benchmarks.runner.score()). No certificate or proof was written for this layout.

## Failed checks

- **layout_validated** fails. The layout is REJECTED, not VALIDATED, with 3 problems. The packer could not place Simera Sense MultiScape100, AAC Clyde Space STARBUCK-NANO, AAC Clyde Space OPTIMUS-40, AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur). Simera Sense MultiScape100 (176.5 x 98.3 x 98.3 mm) fits the Stage 2 frame room (2 mm walls, 8.5 mm corner rails, 1.2 mm clearances) of a 3U in none of its 24 orientations, so no layout of the brief's parts exists.
- **engineering_violations** fails. 2 engineering violations. Satlab SRS-4 Full-duplex High-speed S-band Transceiver cannot be mounted (no wall, end plate or corner rail within 40 mm in front of its mounting side (+x) — not within reach). The centre of mass of the packed parts (frame and external hardware excluded) sits 123.4 mm off centre along z, outside the CDS box of plus or minus 70 mm.
- **all_parts_placed** fails. 1 of 5 packed units are placed. The packer could not place Simera Sense MultiScape100, AAC Clyde Space STARBUCK-NANO, AAC Clyde Space OPTIMUS-40, AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur). Simera Sense MultiScape100 (176.5 x 98.3 x 98.3 mm) fits the Stage 2 frame room (2 mm walls, 8.5 mm corner rails, 1.2 mm clearances) of a 3U in none of its 24 orientations, so no layout of the brief's parts exists.
- **max_mass_kg** fails. Total mass is 2.744 kg (2.065 kg packed, 0.285 kg external, 0.394 kg frame) against a 1 kg limit. The brief's own parts and the lightest frame already weigh at least 1.654 kg, so every design for this brief is over the limit.

IDEALIZED boxes of catalog size (simplified shape) stand in for Simera Sense MultiScape100 (simera-sense-multiscape100), AAC Clyde Space STARBUCK-NANO (aac-clyde-space-starbuck-nano), AAC Clyde Space OPTIMUS-40 (aac-clyde-space-optimus-40), AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur) (aac-clyde-space-pulsar-utrx), Satlab SRS-4 Full-duplex High-speed S-band Transceiver (satlab-srs-4).

Conceptual design only, not flight-qualified.
