# v1-s3 is not certified

5 of 8 checks pass, decided by V4's one gate (benchmarks.runner.score()). No certificate or proof was written for this layout.

## Failed checks

- **layout_validated** fails. The layout is REJECTED, not VALIDATED, with 10 problems. GomSpace NanoPower BPX 100 Wh sits -15.308 mm from a wall where 1.2 mm is needed.
- **engineering_violations** fails. 7 engineering violations. The layout reaches 58.7 mm past the usable length (beyond the end plate). Satlab SRS-4 Full-duplex High-speed S-band Transceiver cannot be mounted (no wall, end plate or corner rail within 40 mm in front of its mounting side (+x) — not within reach). GomSpace NanoPower BPX 100 Wh cannot be mounted (every bracket path is blocked (cheapest: sheet to the +x wall, blocked by harness0)).
- **all_parts_placed** fails. 7 of 8 packed units are placed. The packer could not place AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur).

IDEALIZED boxes of catalog size (simplified shape) stand in for Satlab SRX-8 X-band Transmitter (satlab-srx-8), Satlab SRS-4 Full-duplex High-speed S-band Transceiver (satlab-srs-4), AAC Clyde Space PULSAR-UTRX (UTRX-C commercial / UTRX-A amateur) (aac-clyde-space-pulsar-utrx), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh.1), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh.2), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh.3), GomSpace NanoPower BPX 100 Wh (gomspace-nanopower-bpx-100wh.4), GomSpace NanoMind A3200 (gomspace-nanomind-a3200).

Conceptual design only, not flight-qualified.
