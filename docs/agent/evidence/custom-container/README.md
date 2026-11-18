# Custom container runs (2026-11-15)

Evidence for custom container sizes: a brief may give a plain rectangular box (`container`) in place of a CubeSat
size, so other teams can pack their own enclosure. A teammate asked for it at the 2026-11-12 check-in, and the advisor
wants the plane team to arrange the inside of their plane with T2S.

Both example briefs ran end to end through `v4/t2s4 run` (the process pool), then through the benchmark runner's V4
backend. Each run folder below keeps its `run.json`, `events.jsonl`, the best variant's record, proof, certificate
and BOM, and the part meshes the certificate names. Paths are relative to the repo root (`<repo>`).

| Brief | Container | Variants certified | Best | Checks | Smallest gap | Wall time |
|---|---|---|---|---|---|---|
| [UAV avionics bay](../../../../benchmarks/briefs/custom-container-uav-avionics-bay.json) | 300 x 200 x 120 mm, centre-of-mass box 15 x 15 x 60 mm | 6 of 6 | v1-s1 | 8 of 8 | at least 3.002 mm (3 mm asked) | 2.5 s |
| [Flatsat lab case](../../../../benchmarks/briefs/custom-container-flatsat-lab-case.json) | 600 x 400 x 300 mm, centre-of-mass box 40 x 40 x 150 mm | 3 of 6 | v4-s1 | 7 of 7 | at least 10.002 mm (10 mm asked) | 2.4 s |

In the lab case the three V1 variants fail only the brief's centre-of-mass box: V1's constructive pass leaves the
centre of mass 114.8 mm off centre along x, while V4's search treats the box as a hard term and centres it
(`flatsat-lab-case/v1-s1-failure_report.md`). The benchmark runner certified both briefs (2 of 2,
`benchmark/2026-11-15-v4-rules-custom-container.md`). V3 reports both as unsupported, since it packs only CubeSat
frames.

The stand-alone checker passes both certificates from the meshes alone:

    python3 tools/check_certificate.py docs/agent/evidence/custom-container/uav-avionics-bay/v1-s1-certificate.json docs/agent/evidence/custom-container/uav-avionics-bay
    python3 tools/check_certificate.py docs/agent/evidence/custom-container/flatsat-lab-case/v4-s1-certificate.json docs/agent/evidence/custom-container/flatsat-lab-case

## What these runs prove, and what they do not

They prove the geometry inside a plain box. Every part is placed. No two parts overlap, and each pair keeps the
part gap (the larger of 2.2 mm and the brief's `min_clearance_mm`). Every part stays at least 1.2 mm inside the walls.
The brief's mass limit holds, and so does its centre-of-mass box. The `container` check records that the layout sits
in the brief's container, a generic box with no CubeSat frame.

The CubeSat checks do not apply and were not run. Those are V3's Stage 2 frame model (corner rails, 2 mm walls, end
plates, harness channel, PC/104 stack), bracket mounting and the CDS centre-of-mass box. The container's walls,
their mass and how each part is fixed are not modelled. Loads and vibration, thermal, power, harness routing,
fields of view and insertion order are Not checked yet. Each run lists these in `not_checked_yet`, the proof's
preface and the failure report. None of this is a CubeSat certification.

Every part here is an IDEALIZED box of its catalog size (simplified shape), because this checkout has no imported
CAD for them. The parts are real Builder catalog parts (space hardware), used as stand-ins. A team would normally
bring its own parts as user STL parts with their masses. Conceptual design only, not flight-qualified.
