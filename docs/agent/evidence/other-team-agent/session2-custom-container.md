# Session 2: parts in a 300 x 200 x 120 mm bay (prompt 2, MCP tools only)

Model `claude-sonnet-5-5`. MCP servers: t2s-v4 (connected).
Tools offered: `mcp__t2s-v4__certify_layout`, `mcp__t2s-v4__compare_variants`, `mcp__t2s-v4__explain_check`, `mcp__t2s-v4__generate_build_log`, `mcp__t2s-v4__generate_part`, `mcp__t2s-v4__generate_variants`, `mcp__t2s-v4__get_outputs`, `mcp__t2s-v4__get_run`, `mcp__t2s-v4__get_variant`, `mcp__t2s-v4__list_catalog`, `mcp__t2s-v4__propose_layout`, `mcp__t2s-v4__start_run`, `mcp__t2s-v4__validate_brief`.

**Call** `mcp__t2s-v4__list_catalog`

```json
{}
```

**Call** `mcp__t2s-v4__read_resource_placeholder`

```json
{}
```

**Error**

```text
<tool_use_error>Error: No such tool available: mcp__t2s-v4__read_resource_placeholder</tool_use_error>
```

**Result**

```text
{"source":"V3 Builder catalog (backend/src/t2s/builder/catalog/data), compiled 2026-10-25 from makers' pages and datasheets","catalog_version":"7102dbd29fde33702c7a757165224d266b22d607beafcca6f2d64338c8c13c83","count":70,"parts":[{"catalog_id":"aac-clyde-space-iadcs400","name":"AAC Clyde Space iADCS400","vendor":"AAC Clyde Space","category":"adcs_unit","category_label":"Integrated ADCS","subsystems":["adcs"],"role":"packed","mass_kg":1.7,"dims_mm":[95.4,95.9,67.3],"frame_for":null,"v4_can_pack":true,"source_url":"https://www.aac-clyde.space/wp-content/uploads/2021/11/iADCS400-1.pdf"},{"catalog_id":"bct-xact-15","name":"Blue Canyon Technologies XACT-15","vendor":"Blue Canyon Technologies","ca ... [25334 more characters trimmed]
```

**Call** `bash_placeholder`

```json
{}
```

**Error**

```text
<tool_use_error>Error: No such tool available: bash_placeholder</tool_use_error>
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": "benchmarks/briefs/custom-container-uav-avionics-bay.json"}
```

**Result**

```text
{"ok":true,"errors":[],"brief_sha256":"d303211858cd7ba296d6e5ec6c18be79563ded61be91b4c24078c04ba2ec773e","unsupported_reason":null,"packs_in":"the brief's custom container, UAV avionics bay, a plain box 300 x 200 x 120 mm inside, not a CubeSat frame"}
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"schema": "t2s-brief/1", "name": "UAV avionics bay", "form_factor": "choose", "container": {"inner_mm": [300, 200, 120], "name": "UAV avionics bay", "com_box_mm": [30, 30, 120]}, "required_parts": [{"catalog_id": "spacemanic-celeste"}, {"catalog_id": "gomspace-nanocom-ax100"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "gomspace-nanopower-bpx-100wh"}, {"catalog_id": "xcam-c3d"}], "constraints": {"min_part_gap_mm": 3}}}
```

**Result**

```text
{"ok":false,"errors":[{"path":"id","message":"Field required"},{"path":"title","message":"Field required"},{"path":"category","message":"Field required"},{"path":"difficulty","message":"Field required"},{"path":"mission_summary","message":"Field required"},{"path":"container","message":"Value error, com_box_mm[2] is 120 mm, more than half the inside size (60 mm)"},{"path":"constraints.min_part_gap_mm","message":"Extra inputs are not permitted"},{"path":"expected","message":"Field required"},{"path":"schema","message":"Extra inputs are not permitted"},{"path":"name","message":"Extra inputs are not permitted"}],"brief_sha256":null,"unsupported_reason":null,"packs_in":null}
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"schema_version": "t2s-brief/1", "id": "uav-avionics-bay-5part", "title": "UAV avionics bay, five stand-in parts", "category": "custom-container", "difficulty": "simple", "mission_summary": "GNSS receiver, telemetry radio, flight computer, 100 Wh battery and small camera in a 300 x 200 x 120 mm avionics bay.", "form_factor": "choose", "container": {"inner_mm": [300, 200, 120], "name": "UAV avionics bay", "com_box_mm": [30, 30, 60]}, "required_parts": [{"catalog_id": "spacemanic-celeste"}, {"catalog_id": "gomspace-nanocom-ax100"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "gomspace-nanopower-bpx-100wh"}, {"catalog_id": "xcam-c3d"}], "expected": {}}}
```

**Result**

```text
{"ok":false,"errors":[{"path":"category","message":"Input should be 'simple', 'tight_fit', 'deployables', 'user_parts', 'infeasible' or 'custom_container'"},{"path":"difficulty","message":"Input should be a valid integer, unable to parse string as an integer"},{"path":"expected.feasible","message":"Field required"},{"path":"schema_version","message":"Extra inputs are not permitted"}],"brief_sha256":null,"unsupported_reason":null,"packs_in":null}
```

**Agent:** Still fixing the brief schema: I'm correcting the category, difficulty and expected fields. Then I'll run the pack.

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"id": "uav-avionics-bay-5part", "title": "UAV avionics bay, five stand-in parts", "category": "custom_container", "difficulty": 1, "mission_summary": "GNSS receiver, telemetry radio, flight computer, 100 Wh battery and small camera in a 300 x 200 x 120 mm avionics bay.", "form_factor": "choose", "container": {"inner_mm": [300, 200, 120], "name": "UAV avionics bay", "com_box_mm": [30, 30, 60]}, "required_parts": [{"catalog_id": "spacemanic-celeste"}, {"catalog_id": "gomspace-nanocom-ax100"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "gomspace-nanopower-bpx-100wh"}, {"catalog_id": "xcam-c3d"}], "expected": {"feasible": true}}}
```

**Result**

```text
{"ok":true,"errors":[],"brief_sha256":"b9375fc2d5270ea9aea5cacf0ec3307e990ded456ea75050e3a81e7e61858e27","unsupported_reason":null,"packs_in":"the brief's custom container, UAV avionics bay, a plain box 300 x 200 x 120 mm inside, not a CubeSat frame"}
```

**Call** `mcp__t2s-v4__start_run`

```json
{"brief": {"id": "uav-avionics-bay-5part", "title": "UAV avionics bay, five stand-in parts", "category": "custom_container", "difficulty": 1, "mission_summary": "GNSS receiver, telemetry radio, flight computer, 100 Wh battery and small camera in a 300 x 200 x 120 mm avionics bay.", "form_factor": "choose", "container": {"inner_mm": [300, 200, 120], "name": "UAV avionics bay", "com_box_mm": [30, 30, 60]}, "required_parts": [{"catalog_id": "spacemanic-celeste"}, {"catalog_id": "gomspace-nanocom-ax100"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "gomspace-nanopower-bpx-100wh"}, {"catalog_id": "xcam-c3d"}], "expected": {"feasible": true}}}
```

**Result**

```text
{"run_id":"run-20261115-145621-9d9f","brief_rev":1,"job_id":"job-run-20261115-145621-9d9f-1"}
```

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-145621-9d9f", "wait_s": 30}
```

**Result**

```text
{"run_id":"run-20261115-145621-9d9f","status":"running","verdict":"not_checked_yet","brief_rev":1,"best_variant_id":null,"events":[{"seq":1,"ts":"2026-11-15T14:56:21.435893-08:00","run_id":"run-20261115-145621-9d9f","brief_rev":1,"stage":"brief","kind":"brief.validated","actor":{"role":"system","who":"validate_brief","model":null},"variant_id":null,"summary":"Brief is valid.","data":{"ok":true,"brief_id":"uav-avionics-bay-5part","brief_sha256":"b9375fc2d5270ea9aea5cacf0ec3307e990ded456ea75050e3a81e7e61858e27","errors":[],"unsupported_reason":null},"evidence":[{"kind":"file","ref":"brief.json","sha256":"b9375fc2d5270ea9aea5cacf0ec3307e990ded456ea75050e3a81e7e61858e27","note":null}],"cost":nul ... [2854 more characters trimmed]
```

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-145621-9d9f", "since_seq": 4, "wait_s": 30}
```

**Result**

```text
{"run_id":"run-20261115-145621-9d9f","status":"running","verdict":"not_checked_yet","brief_rev":1,"best_variant_id":null,"events":[{"seq":5,"ts":"2026-11-15T14:56:50.932718-08:00","run_id":"run-20261115-145621-9d9f","brief_rev":1,"stage":"pack","kind":"variant.packed","actor":{"role":"engine","who":"V1 packer","model":null},"variant_id":"v1-s1","summary":"v1-s1 packed by V1 seed 1: 5 parts placed.","data":{"packer":"V1","seed":1,"status":"done","budget_evals":2000,"evals_used":2004,"setup_s":25.698,"pack_s":0.168,"placed":5,"unplaced":[],"fill_pct":null},"evidence":[{"kind":"variant","ref":"variants/v1-s1/variant.json","sha256":null,"note":null}],"cost":null,"wall_s":25.866,"supersedes":null ... [12167 more characters trimmed]
```

**Call** `mcp__t2s-v4__explain_check`

```json
{"run_id": "run-20261115-145621-9d9f", "variant_id": "v1-s1", "check": "layout_validated"}
```

**Call** `mcp__t2s-v4__get_variant`

```json
{"run_id": "run-20261115-145621-9d9f", "variant_id": "v1-s1"}
```

**Result**

```text
{"check":"layout_validated","passed":true,"rule":"The certifier must prove every packed part at least 2.2 mm (or the brief's larger min_clearance_mm) from every other part and at least 1.2 mm from the container's inside faces. No CubeSat frame rules apply (no rails, end plates, harness channel or brackets).","sentence":"The certifier proved every part at least 2.2 mm from every other part and at least 1.2 mm from the inside faces of the custom container (UAV avionics bay, a plain box 300 x 200 x 120 mm inside), VALIDATED for a plain box with no CubeSat frame rules. Every packed part is an IDEALIZED box of its catalog size (simplified shape), so the gaps are proved for the boxes, not the real ... [200 more characters trimmed]
```

**Result**

```text
{"run_id":"run-20261115-145621-9d9f","brief_rev":1,"stale":false,"variant":{"variant_id":"v1-s1","run_id":"run-20261115-145621-9d9f","brief_rev":1,"packer":"V1","seed":1,"form_factor":"custom","status":"done","verdict":"certified","certified":true,"checks_passed":5,"checks_total":5,"checks":[{"check":"layout_validated","passed":true,"sentence":"The certifier proved every part at least 2.2 mm from every other part and at least 1.2 mm from the inside faces of the custom container (UAV avionics bay, a plain box 300 x 200 x 120 mm inside), VALIDATED for a plain box with no CubeSat frame rules. Every packed part is an IDEALIZED box of its catalog size (simplified shape), so the gaps are proved fo ... [8420 more characters trimmed]
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"id": "uav-avionics-bay-5part", "title": "UAV avionics bay, five stand-in parts", "category": "custom_container", "difficulty": 1, "mission_summary": "GNSS receiver, telemetry radio, flight computer, 100 Wh battery and small camera in a 300 x 200 x 120 mm avionics bay.", "form_factor": "choose", "container": {"inner_mm": [300, 200, 120], "name": "UAV avionics bay", "com_box_mm": [15, 15, 60]}, "constraints": {"min_clearance_mm": 3}, "required_parts": [{"catalog_id": "spacemanic-celeste"}, {"catalog_id": "gomspace-nanocom-ax100"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "gomspace-nanopower-bpx-100wh"}, {"catalog_id": "xcam-c3d"}], "expected": {"feasible": true}}}
```

**Result**

```text
{"ok":true,"errors":[],"brief_sha256":"d9a2cfa51d7bf1a146ce4fef14d6dddb44f1160506a951638f548c690b468bd5","unsupported_reason":null,"packs_in":"the brief's custom container, UAV avionics bay, a plain box 300 x 200 x 120 mm inside, not a CubeSat frame"}
```

**Agent:** The first run passed, but it didn't use your limits. It checked a 2.2 mm gap and a ±30 mm centre-of-mass box. I'm rerunning with a 3 mm gap and a ±15 mm box.

**Call** `mcp__t2s-v4__start_run`

```json
{"brief": {"id": "uav-avionics-bay-5part", "title": "UAV avionics bay, five stand-in parts", "category": "custom_container", "difficulty": 1, "mission_summary": "GNSS receiver, telemetry radio, flight computer, 100 Wh battery and small camera in a 300 x 200 x 120 mm avionics bay.", "form_factor": "choose", "container": {"inner_mm": [300, 200, 120], "name": "UAV avionics bay", "com_box_mm": [15, 15, 60]}, "constraints": {"min_clearance_mm": 3}, "required_parts": [{"catalog_id": "spacemanic-celeste"}, {"catalog_id": "gomspace-nanocom-ax100"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "gomspace-nanopower-bpx-100wh"}, {"catalog_id": "xcam-c3d"}], "expected": {"feasible": true}}}
```

**Result**

```text
{"run_id":"run-20261115-145703-9d25","brief_rev":1,"job_id":"job-run-20261115-145703-9d25-1"}
```

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-145703-9d25", "wait_s": 30, "since_seq": 4}
```

**Result**

```text
{"run_id":"run-20261115-145703-9d25","status":"done","verdict":"certified","brief_rev":1,"best_variant_id":"v4-s1","events":[{"seq":5,"ts":"2026-11-15T14:57:04.017307-08:00","run_id":"run-20261115-145703-9d25","brief_rev":1,"stage":"pack","kind":"variant.packed","actor":{"role":"engine","who":"V1 packer","model":null},"variant_id":"v1-s3","summary":"v1-s3 packed by V1 seed 3: 5 parts placed.","data":{"packer":"V1","seed":3,"status":"done","budget_evals":2000,"evals_used":2004,"setup_s":0.08,"pack_s":0.131,"placed":5,"unplaced":[],"fill_pct":null},"evidence":[{"kind":"variant","ref":"variants/v1-s3/variant.json","sha256":null,"note":null}],"cost":null,"wall_s":0.211,"supersedes":null},{"seq": ... [45126 more characters trimmed]
```

**Agent:** Let me get the best variant's exact CoM and clearance numbers.

**Call** `mcp__t2s-v4__compare_variants`

```json
{"run_id": "run-20261115-145703-9d25"}
```

**Result**

```text
{"run_id":"run-20261115-145703-9d25","brief_rev":1,"rows":[{"variant_id":"v4-s1","certified":true,"checks_passed":6,"checks_total":6,"fill_pct":8.9,"mass_kg":0.6585,"com_offset_mm":43.82,"min_clearance_mm":3.002,"min_clearance_exact":false,"packer":"V4","seed":1,"status":"done","verdict":"certified","idealized_parts":["spacemanic-celeste","gomspace-nanocom-ax100","gomspace-nanomind-a3200","gomspace-nanopower-bpx-100wh","xcam-c3d"]},{"variant_id":"v4-s2","certified":true,"checks_passed":6,"checks_total":6,"fill_pct":8.9,"mass_kg":0.6585,"com_offset_mm":42.82,"min_clearance_mm":3.002,"min_clearance_exact":false,"packer":"V4","seed":2,"status":"done","verdict":"certified","idealized_parts":["sp ... [1637 more characters trimmed]
```

**Agent:** **Yes, one layout is certified for this bay: `v4-s1` in run `run-20261115-145703-9d25`.** All 6 of 6 checks pass. V4 seeds 2 and 3 also certify. The three V1 variants do not certify (4 of 6 checks pass each), because their centre of mass is 21.6 mm off in x.

**My first run was wrong.** It certified 5 of 5, but I hadn't set your limits. It used the engine's default 2.2 mm gap and a ±30 mm centre-of-mass box, and the centre of mass sat 50 mm off. I discarded it and reran with a 3 mm minimum gap and a ±15 mm box in x and y.

**Parts (catalog stand-ins):**
- GNSS receiver: Spacemanic Celeste
- Telemetry radio: GomSpace NanoCom AX100
- Flight computer: GomSpace NanoMind A3200
- Battery: GomSpace NanoPower BPX 100 Wh
- Camera: XCAM C3D

Total mass is 0.6585 kg.

**Smallest gap: 3.002 mm** in `v4-s1`, between the NanoMind A3200 and the NanoCom AX100. This is a certified lower bound, not an exact value (`min_clearance_exact: false`). The checks proved every part at least 3 mm from every other part and at least 1.2 mm from the bay walls.

**Centre of mass:** it is inside the ±15 mm box in x and y, so the check passes. I didn't pull the exact x and y offsets. The 43.8 mm that `compare_variants` reports is the full 3D offset. The parts pack from the floor (the −z face), so the centre of mass sits low in z.

**Assumptions I made:**
- I set the z limit of the centre-of-mass box to ±60 mm, which is the whole bay height. You didn't give a z limit, so z is effectively unconstrained.
- The 100 Wh battery is the 0.5 kg BPX pack.

**What was not checked:**
- **Shapes:** every part is an IDEALIZED box of its catalog dimensions ("simplified shape"). No real CAD was used, so the gaps are proven for the boxes, not the real parts.
- **CubeSat checks:** the frame, mounting and CDS box checks don't apply to a custom container. This is not a CubeSat certification.
- **Not modelled:** connectors, cables, harness routing and mounting hardware.
- **Not modelled:** thermal, vibration and shock, antenna and GNSS sky view, camera field of view, and EMI between the radio and the GNSS receiver.
- **Not modelled:** flight dynamics and the aircraft's overall centre of mass. Only the bay's own parts count toward the centre of mass.

This is a concept-level layout from published catalog data. It is not flight-qualified.

## Result

success, 17 turns, 99.9 s, total_cost_usd 0.3533 (Claude Code plan usage, not API spend).

**Yes, one layout is certified for this bay: `v4-s1` in run `run-20261115-145703-9d25`.** All 6 of 6 checks pass. V4 seeds 2 and 3 also certify. The three V1 variants do not certify (4 of 6 checks pass each), because their centre of mass is 21.6 mm off in x.

**My first run was wrong.** It certified 5 of 5, but I hadn't set your limits. It used the engine's default 2.2 mm gap and a ±30 mm centre-of-mass box, and the centre of mass sat 50 mm off. I discarded it and reran with a 3 mm minimum gap and a ±15 mm box in x and y.

**Parts (catalog stand-ins):**
- GNSS receiver: Spacemanic Celeste
- Telemetry radio: GomSpace NanoCom AX100
- Flight computer: GomSpace NanoMind A3200
- Battery: GomSpace NanoPower BPX 100 Wh
- Camera: XCAM C3D

Total mass is 0.6585 kg.

**Smallest gap: 3.002 mm** in `v4-s1`, between the NanoMind A3200 and the NanoCom AX100. This is a certified lower bound, not an exact value (`min_clearance_exact: false`). The checks proved every part at least 3 mm from every other part and at least 1.2 mm from the bay walls.

**Centre of mass:** it is inside the ±15 mm box in x and y, so the check passes. I didn't pull the exact x and y offsets. The 43.8 mm that `compare_variants` reports is the full 3D offset. The parts pack from the floor (the −z face), so the centre of mass sits low in z.

**Assumptions I made:**
- I set the z limit of the centre-of-mass box to ±60 mm, which is the whole bay height. You didn't give a z limit, so z is effectively unconstrained.
- The 100 Wh battery is the 0.5 kg BPX pack.

**What was not checked:**
- **Shapes:** every part is an IDEALIZED box of its catalog dimensions ("simplified shape"). No real CAD was used, so the gaps are proven for the boxes, not the real parts.
- **CubeSat checks:** the frame, mounting and CDS box checks don't apply to a custom container. This is not a CubeSat certification.
- **Not modelled:** connectors, cables, harness routing and mounting hardware.
- **Not modelled:** thermal, vibration and shock, antenna and GNSS sky view, camera field of view, and EMI between the radio and the GNSS receiver.
- **Not modelled:** flight dynamics and the aircraft's overall centre of mass. Only the bay's own parts count toward the centre of mass.

This is a concept-level layout from published catalog data. It is not flight-qualified.
