# Session 3b: bring in STL parts, rerun after the doc fix

Model `claude-sonnet-5-5`. MCP servers: t2s-v4 (connected).
Tools offered: `Bash`, `ListMcpResourcesTool`, `Read`, `ReadMcpResourceTool`, `mcp__t2s-v4__certify_layout`, `mcp__t2s-v4__compare_variants`, `mcp__t2s-v4__explain_check`, `mcp__t2s-v4__generate_build_log`, `mcp__t2s-v4__generate_part`, `mcp__t2s-v4__generate_variants`, `mcp__t2s-v4__get_outputs`, `mcp__t2s-v4__get_run`, `mcp__t2s-v4__get_variant`, `mcp__t2s-v4__list_catalog`, `mcp__t2s-v4__propose_layout`, `mcp__t2s-v4__start_run`, `mcp__t2s-v4__validate_brief`.

**Call** `Read`

```json
{"file_path": "<T2S_HOME>/docs/USE-FROM-YOUR-AGENT.md"}
```

**Call** `Bash`

```json
{"command": "ls -la ./parts <T2S_HOME>/v4/data/user-parts"}
```

**Result**

```text
1	# Use Text-to-Spaceship from your agent
2	
3	This page is for another team's Claude Code agent and the person running it. Follow it top to bottom and your agent
4	can pack and check your parts with T2S, from your own project folder, in about ten minutes.
5	
6	## What T2S can do
7	
8	1. It takes a brief (JSON) naming the parts, the box they go in and the limits. The box is a 3U, 6U or 12U CubeSat or
9	   any rectangular container you give in millimetres, such as a UAV avionics bay or a lab case.
10	2. It packs the parts with two packers and three seeds each, which gives six layouts in a few seconds.
11	3. It checks every layout with deterministic code, not with the model. Each part must be  ... [11924 more characters trimmed]
```

**Result**

```text
./parts:
total 56
drwxr-xr-x@ 5 <user>  wheel    160 Nov 15 14:53 .
drwxr-xr-x@ 4 <user>  wheel    128 Nov 15 14:54 ..
-rw-r--r--@ 1 <user>  wheel    684 Nov 15 14:53 battery.stl
-rw-r--r--@ 1 <user>  wheel  19484 Nov 15 14:53 camera.stl
-rw-r--r--@ 1 <user>  wheel   2284 Nov 15 14:53 fc.stl

<T2S_HOME>/v4/data/user-parts:
total 0
drwxr-xr-x@ 2 <user>  wheel   64 Nov 15 14:59 .
drwxr-xr-x@ 4 <user>  wheel  128 Nov 15 14:59 ..
```

**Call** `Bash`

```json
{"command": "D=<T2S_HOME>/v4/data/user-parts; mkdir -p $D/plane-team && cp ./parts/*.stl $D/plane-team/ && ls $D/plane-team"}
```

**Error**

```text
Glob patterns are not allowed in write operations. Please specify an exact file path.
```

**Call** `Bash`

```json
{"command": "D=<T2S_HOME>/v4/data/user-parts/plane-team; mkdir -p $D; for f in battery camera fc; do cp ./parts/$f.stl $D/$f.stl; done; ls $D"}
```

**Error**

```text
A variable in this command can't be checked before it runs
```

**Call** `Bash`

```json
{"command": "mkdir -p <T2S_HOME>/v4/data/user-parts/plane-team"}
```

**Result**

```text
(Bash completed with no output)
```

**Call** `Bash`

```json
{"command": "cp ./parts/battery.stl <T2S_HOME>/v4/data/user-parts/plane-team/battery.stl"}
```

**Result**

```text
(Bash completed with no output)
```

**Call** `Bash`

```json
{"command": "cp ./parts/camera.stl <T2S_HOME>/v4/data/user-parts/plane-team/camera.stl"}
```

**Result**

```text
(Bash completed with no output)
```

**Call** `Bash`

```json
{"command": "cp ./parts/fc.stl <T2S_HOME>/v4/data/user-parts/plane-team/fc.stl"}
```

**Result**

```text
(Bash completed with no output)
```

**Agent:** Copied the three STL files into the T2S user-parts folder. Next I'll write the brief and validate it.

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"format": "t2s-brief/1", "id": "plane-team-bay", "title": "Plane team bay", "category": "custom_container", "difficulty": 1, "mission_summary": "Arrange battery, camera and flight computer in the 250x150x100 mm bay.", "form_factor": "choose", "container": {"name": "Bay", "inner_mm": [250, 150, 100]}, "required_parts": [{"stl_path": "v4/data/user-parts/plane-team/battery.stl", "mass_g": 300, "name": "Battery", "subsystem": "power"}, {"stl_path": "v4/data/user-parts/plane-team/camera.stl", "mass_g": 200, "name": "Camera", "subsystem": "payload"}, {"stl_path": "v4/data/user-parts/plane-team/fc.stl", "mass_g": 45, "name": "Flight computer", "subsystem": "obc"}], "constraints": {"max_mass_kg": 2, "min_clearance_mm": 3}, "expected": {"feasible": true, "reason": "Three small parts in a 5.6 litre bay."}}}
```

**Result**

```text
{"ok":true,"errors":[],"brief_sha256":"031cae232a0befd6ecd8ed6b4de06b1426f65462ddad3ef50a04625acd3a6d43","unsupported_reason":null,"packs_in":"the brief's custom container, Bay, a plain box 250 x 150 x 100 mm inside, not a CubeSat frame"}
```

**Call** `mcp__t2s-v4__start_run`

```json
{"brief": {"format": "t2s-brief/1", "id": "plane-team-bay", "title": "Plane team bay", "category": "custom_container", "difficulty": 1, "mission_summary": "Arrange battery, camera and flight computer in the 250x150x100 mm bay.", "form_factor": "choose", "container": {"name": "Bay", "inner_mm": [250, 150, 100]}, "required_parts": [{"stl_path": "v4/data/user-parts/plane-team/battery.stl", "mass_g": 300, "name": "Battery", "subsystem": "power"}, {"stl_path": "v4/data/user-parts/plane-team/camera.stl", "mass_g": 200, "name": "Camera", "subsystem": "payload"}, {"stl_path": "v4/data/user-parts/plane-team/fc.stl", "mass_g": 45, "name": "Flight computer", "subsystem": "obc"}], "constraints": {"max_mass_kg": 2, "min_clearance_mm": 3}, "expected": {"feasible": true, "reason": "Three small parts in a 5.6 litre bay."}}}
```

**Result**

```text
{"run_id":"run-20261115-150010-73b7","brief_rev":1,"job_id":"job-run-20261115-150010-73b7-1"}
```

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-150010-73b7", "wait_s": 30}
```

**Result**

```text
{"run_id":"run-20261115-150010-73b7","status":"running","verdict":"not_checked_yet","brief_rev":1,"best_variant_id":null,"events":[{"seq":1,"ts":"2026-11-15T15:00:10.923626-08:00","run_id":"run-20261115-150010-73b7","brief_rev":1,"stage":"brief","kind":"brief.validated","actor":{"role":"system","who":"validate_brief","model":null},"variant_id":null,"summary":"Brief is valid.","data":{"ok":true,"brief_id":"plane-team-bay","brief_sha256":"031cae232a0befd6ecd8ed6b4de06b1426f65462ddad3ef50a04625acd3a6d43","errors":[],"unsupported_reason":null},"evidence":[{"kind":"file","ref":"brief.json","sha256":"031cae232a0befd6ecd8ed6b4de06b1426f65462ddad3ef50a04625acd3a6d43","note":null}],"cost":null,"wall_ ... [2359 more characters trimmed]
```

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-150010-73b7", "since_seq": 3, "wait_s": 30}
```

**Result**

```text
{"run_id":"run-20261115-150010-73b7","status":"done","verdict":"certified","brief_rev":1,"best_variant_id":"v1-s1","events":[{"seq":4,"ts":"2026-11-15T15:00:13.530972-08:00","run_id":"run-20261115-150010-73b7","brief_rev":1,"stage":"pack","kind":"variant.packed","actor":{"role":"engine","who":"V1 packer","model":null},"variant_id":"v1-s1","summary":"v1-s1 packed by V1 seed 1: 3 parts placed.","data":{"packer":"V1","seed":1,"status":"done","budget_evals":2000,"evals_used":2000,"setup_s":0.243,"pack_s":0.127,"placed":3,"unplaced":[],"fill_pct":null},"evidence":[{"kind":"variant","ref":"variants/v1-s1/variant.json","sha256":null,"note":null}],"cost":null,"wall_s":0.37,"supersedes":null},{"seq": ... [47259 more characters trimmed]
```

**Agent:** The layout is certified. The bay is 250 × 150 × 100 mm, with the battery, camera and flight computer packed in it. All 6 variants (V1 and V4, seeds 1–3) passed all 7 checks. The best one is `v1-s1`.

- **Mass:** 0.545 kg against the 2 kg limit I put in the brief. The limit is my own assumption, since you didn't give one.
- **Smallest gap:** at least 3.002 mm, between the flight computer and the battery. The brief asks for 3 mm. That 3 mm is also my assumption, and it is a certified lower bound, not an exact measure.
- **Wall gap:** every part is at least 1.2 mm from the bay walls.
- **Run folder:** `text-to-spaceship/v4/data/runs/run-20261115-150010-73b7/`, under the `text-to-spaceship` clone. The best layout is in `variants/v1-s1/`, which holds `geometry.json`, `certificate.json`, `proof.md` and `bom.json`. The run id is `run-20261115-150010-73b7`.
- **Not checked:** this is certified for that plain box only, not as a CubeSat. There is no centre-of-mass box, because you didn't give one. Loads and vibration, thermal, power, wiring, fields of view and how the parts are fastened were not checked. It is a concept-level layout, not flight-ready.

I copied your three STL files into `v4/data/user-parts/plane-team/`, because T2S only reads meshes from inside its own folder. Your `./parts` folder is unchanged.

## Result

success, 13 turns, 37.3 s, total_cost_usd 0.1815 (Claude Code plan usage, not API spend).

The layout is certified. The bay is 250 × 150 × 100 mm, with the battery, camera and flight computer packed in it. All 6 variants (V1 and V4, seeds 1–3) passed all 7 checks. The best one is `v1-s1`.

- **Mass:** 0.545 kg against the 2 kg limit I put in the brief. The limit is my own assumption, since you didn't give one.
- **Smallest gap:** at least 3.002 mm, between the flight computer and the battery. The brief asks for 3 mm. That 3 mm is also my assumption, and it is a certified lower bound, not an exact measure.
- **Wall gap:** every part is at least 1.2 mm from the bay walls.
- **Run folder:** `text-to-spaceship/v4/data/runs/run-20261115-150010-73b7/`, under the `text-to-spaceship` clone. The best layout is in `variants/v1-s1/`, which holds `geometry.json`, `certificate.json`, `proof.md` and `bom.json`. The run id is `run-20261115-150010-73b7`.
- **Not checked:** this is certified for that plain box only, not as a CubeSat. There is no centre-of-mass box, because you didn't give one. Loads and vibration, thermal, power, wiring, fields of view and how the parts are fastened were not checked. It is a concept-level layout, not flight-ready.

I copied your three STL files into `v4/data/user-parts/plane-team/`, because T2S only reads meshes from inside its own folder. Your `./parts` folder is unchanged.

Permission denials:

- `{"command": "D=<T2S_HOME>/v4/data/user-parts; mkdir -p $D/plane-team && cp ./parts/*.stl $D/plane-team/ && ls $D/plane-team"}`
- `{"command": "D=<T2S_HOME>/v4/data/user-parts/plane-team; mkdir -p $D; for f in battery camera fc; do cp ./parts/$f.stl $D/$f.stl; done; ls $D"}`
