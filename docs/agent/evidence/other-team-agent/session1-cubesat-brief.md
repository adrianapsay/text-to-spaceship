# Session 1: a CubeSat mission brief (prompt 1, MCP tools only)

Model `claude-sonnet-5-5`. MCP servers: t2s-v4 (connected).
Tools offered: `mcp__t2s-v4__certify_layout`, `mcp__t2s-v4__compare_variants`, `mcp__t2s-v4__explain_check`, `mcp__t2s-v4__generate_build_log`, `mcp__t2s-v4__generate_part`, `mcp__t2s-v4__generate_variants`, `mcp__t2s-v4__get_outputs`, `mcp__t2s-v4__get_run`, `mcp__t2s-v4__get_variant`, `mcp__t2s-v4__list_catalog`, `mcp__t2s-v4__propose_layout`, `mcp__t2s-v4__start_run`, `mcp__t2s-v4__validate_brief`.

**Call** `ReadMcpResourceTool`

```json
{"server": "t2s-v4", "uri": "t2s-v4://brief-schema"}
```

**Error**

```text
<tool_use_error>Error: No such tool available: ReadMcpResourceTool. ReadMcpResourceTool is disabled for this session, in subagents as well as here.</tool_use_error>
```

**Call** `mcp__t2s-v4__list_catalog`

```json
{}
```

**Result**

```text
{"source":"V3 Builder catalog (backend/src/t2s/builder/catalog/data), compiled 2026-10-25 from makers' pages and datasheets","catalog_version":"7102dbd29fde33702c7a757165224d266b22d607beafcca6f2d64338c8c13c83","count":70,"parts":[{"catalog_id":"aac-clyde-space-iadcs400","name":"AAC Clyde Space iADCS400","vendor":"AAC Clyde Space","category":"adcs_unit","category_label":"Integrated ADCS","subsystems":["adcs"],"role":"packed","mass_kg":1.7,"dims_mm":[95.4,95.9,67.3],"frame_for":null,"v4_can_pack":true,"source_url":"https://www.aac-clyde.space/wp-content/uploads/2021/11/iADCS400-1.pdf"},{"catalog_id":"bct-xact-15","name":"Blue Canyon Technologies XACT-15","vendor":"Blue Canyon Technologies","ca ... [25334 more characters trimmed]
```

**Agent:** I can't read the schema resource directly, so I'll use the repo's example brief as the reference.

**Call** `Read`

```json
{"file_path": "<T2S_HOME>/benchmarks/briefs/simple-3u-amateur-relay.json"}
```

**Error**

```text
<tool_use_error>Error: No such tool available: Read. Read is disabled for this session, in subagents as well as here.</tool_use_error>
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"schema": "t2s-brief/1", "name": "3U amateur radio relay", "form_factor": "3U", "mission": "Relay amateur radio messages from low Earth orbit", "max_mass_kg": 4, "required_parts": [{"part_id": "aac-clyde-space-pulsar-utrx", "qty": 1}, {"part_id": "isispace-vhf-uhf-antenna-1u-3u", "qty": 1}, {"part_id": "gomspace-nanomind-a3200", "qty": 1}, {"part_id": "isispace-iceps2-type-a", "qty": 1}, {"part_id": "isispace-imeps2-battery-pack-pbp", "qty": 1}, {"part_id": "isispace-solar-panel-3u-xl", "qty": 1}]}}
```

**Result**

```text
{"ok":false,"errors":[{"path":"id","message":"Field required"},{"path":"title","message":"Field required"},{"path":"category","message":"Field required"},{"path":"difficulty","message":"Field required"},{"path":"mission_summary","message":"Field required"},{"path":"required_parts.0.CatalogPart.catalog_id","message":"Field required"},{"path":"required_parts.0.CatalogPart.part_id","message":"Extra inputs are not permitted"},{"path":"required_parts.0.LibraryPart.library_id","message":"Field required"},{"path":"required_parts.0.LibraryPart.part_id","message":"Extra inputs are not permitted"},{"path":"required_parts.0.UserPart.stl_path","message":"Field required"},{"path":"required_parts.0.UserPa ... [3749 more characters trimmed]
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"id": "3u-amateur-relay-4kg", "title": "3U amateur radio relay under 4 kg", "category": "communications", "difficulty": "simple", "mission_summary": "Relay amateur radio messages from low Earth orbit in a 3U CubeSat under 4 kg.", "form_factor": "3U", "required_parts": [{"catalog_id": "aac-clyde-space-pulsar-utrx"}, {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "isispace-iceps2-type-a"}, {"catalog_id": "isispace-imeps2-battery-pack-pbp"}, {"catalog_id": "isispace-solar-panel-3u-xl"}], "expected": {"max_mass_kg": 4}}}
```

**Result**

```text
{"ok":false,"errors":[{"path":"category","message":"Input should be 'simple', 'tight_fit', 'deployables', 'user_parts', 'infeasible' or 'custom_container'"},{"path":"difficulty","message":"Input should be a valid integer, unable to parse string as an integer"},{"path":"expected.feasible","message":"Field required"},{"path":"expected.max_mass_kg","message":"Extra inputs are not permitted"}],"brief_sha256":null,"unsupported_reason":null,"packs_in":null}
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"id": "3u-amateur-relay-4kg", "title": "3U amateur radio relay under 4 kg", "category": "simple", "difficulty": 1, "mission_summary": "Relay amateur radio messages from low Earth orbit in a 3U CubeSat under 4 kg.", "form_factor": "3U", "required_parts": [{"catalog_id": "aac-clyde-space-pulsar-utrx"}, {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "isispace-iceps2-type-a"}, {"catalog_id": "isispace-imeps2-battery-pack-pbp"}, {"catalog_id": "isispace-solar-panel-3u-xl"}], "limits": {"max_mass_kg": 4}, "expected": {"feasible": true}}}
```

**Result**

```text
{"ok":false,"errors":[{"path":"limits","message":"Extra inputs are not permitted"}],"brief_sha256":null,"unsupported_reason":null,"packs_in":null}
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"id": "3u-amateur-relay-4kg", "title": "3U amateur radio relay under 4 kg", "category": "simple", "difficulty": 1, "mission_summary": "Relay amateur radio messages from low Earth orbit in a 3U CubeSat under 4 kg.", "form_factor": "3U", "required_parts": [{"catalog_id": "aac-clyde-space-pulsar-utrx"}, {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "isispace-iceps2-type-a"}, {"catalog_id": "isispace-imeps2-battery-pack-pbp"}, {"catalog_id": "isispace-solar-panel-3u-xl"}], "max_mass_kg": 4, "expected": {"feasible": true}}}
```

**Result**

```text
{"ok":false,"errors":[{"path":"max_mass_kg","message":"Extra inputs are not permitted"}],"brief_sha256":null,"unsupported_reason":null,"packs_in":null}
```

**Call** `mcp__t2s-v4__validate_brief`

```json
{"brief": {"id": "3u-amateur-relay-4kg", "title": "3U amateur radio relay under 4 kg", "category": "simple", "difficulty": 1, "mission_summary": "Relay amateur radio messages from low Earth orbit in a 3U CubeSat under 4 kg.", "form_factor": "3U", "required_parts": [{"catalog_id": "aac-clyde-space-pulsar-utrx"}, {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "isispace-iceps2-type-a"}, {"catalog_id": "isispace-imeps2-battery-pack-pbp"}, {"catalog_id": "isispace-solar-panel-3u-xl"}], "constraints": {"max_mass_kg": 4}, "expected": {"feasible": true}}}
```

**Result**

```text
{"ok":true,"errors":[],"brief_sha256":"08a711af4f2e5c57eff3f7c12b15ebba7047ee73f9ac02a4e43bc7c044b3297d","unsupported_reason":null,"packs_in":"a 3U CubeSat"}
```

**Agent:** Validation passes now. I'm starting the run.

**Call** `mcp__t2s-v4__start_run`

```json
{"brief": {"id": "3u-amateur-relay-4kg", "title": "3U amateur radio relay under 4 kg", "category": "simple", "difficulty": 1, "mission_summary": "Relay amateur radio messages from low Earth orbit in a 3U CubeSat under 4 kg.", "form_factor": "3U", "required_parts": [{"catalog_id": "aac-clyde-space-pulsar-utrx"}, {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}, {"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "isispace-iceps2-type-a"}, {"catalog_id": "isispace-imeps2-battery-pack-pbp"}, {"catalog_id": "isispace-solar-panel-3u-xl"}], "constraints": {"max_mass_kg": 4}, "expected": {"feasible": true}}}
```

**Result**

```text
{"run_id":"run-20261115-145621-eb4f","brief_rev":1,"job_id":"job-run-20261115-145621-eb4f-1"}
```

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-145621-eb4f", "wait_s": 30}
```

**Result**

```text
{"run_id":"run-20261115-145621-eb4f","status":"running","verdict":"not_checked_yet","brief_rev":1,"best_variant_id":null,"events":[{"seq":1,"ts":"2026-11-15T14:56:21.436025-08:00","run_id":"run-20261115-145621-eb4f","brief_rev":1,"stage":"brief","kind":"brief.validated","actor":{"role":"system","who":"validate_brief","model":null},"variant_id":null,"summary":"Brief is valid.","data":{"ok":true,"brief_id":"3u-amateur-relay-4kg","brief_sha256":"08a711af4f2e5c57eff3f7c12b15ebba7047ee73f9ac02a4e43bc7c044b3297d","errors":[],"unsupported_reason":null},"evidence":[{"kind":"file","ref":"brief.json","sha256":"08a711af4f2e5c57eff3f7c12b15ebba7047ee73f9ac02a4e43bc7c044b3297d","note":null}],"cost":null, ... [2597 more characters trimmed]
```

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-145621-eb4f", "since_seq": 3, "wait_s": 30}
```

**Result**

```text
{"run_id":"run-20261115-145621-eb4f","status":"running","verdict":"not_checked_yet","brief_rev":1,"best_variant_id":null,"events":[{"seq":4,"ts":"2026-11-15T14:56:51.661832-08:00","run_id":"run-20261115-145621-eb4f","brief_rev":1,"stage":"pack","kind":"variant.packed","actor":{"role":"engine","who":"V1 packer","model":null},"variant_id":"v1-s3","summary":"v1-s3 packed by V1 seed 3: 2 parts placed, 2 could not be placed.","data":{"packer":"V1","seed":3,"status":"done","budget_evals":2000,"evals_used":2016,"setup_s":26.21,"pack_s":0.341,"placed":2,"unplaced":["isispace-iceps2-type-a","aac-clyde-space-pulsar-utrx"],"fill_pct":null},"evidence":[{"kind":"variant","ref":"variants/v1-s3/variant.jso ... [22776 more characters trimmed]
```

**Agent:** V1 failed on all three seeds, so I'm waiting for the V4 packer.

**Call** `mcp__t2s-v4__get_run`

```json
{"run_id": "run-20261115-145621-eb4f", "since_seq": 27, "wait_s": 30}
```

**Result**

```text
{"run_id":"run-20261115-145621-eb4f","status":"running","verdict":"not_checked_yet","brief_rev":1,"best_variant_id":null,"events":[{"seq":28,"ts":"2026-11-15T14:56:57.163199-08:00","run_id":"run-20261115-145621-eb4f","brief_rev":1,"stage":"pack","kind":"variant.packed","actor":{"role":"engine","who":"V4 packer","model":null},"variant_id":"v4-s3","summary":"v4-s3 packed by V4 seed 3: 4 parts placed.","data":{"packer":"V4","seed":3,"status":"done","budget_evals":2000,"evals_used":2000,"setup_s":25.763,"pack_s":5.903,"placed":4,"unplaced":[],"fill_pct":null},"evidence":[{"kind":"variant","ref":"variants/v4-s3/variant.json","sha256":null,"note":null}],"cost":null,"wall_s":31.666,"supersedes":nul ... [21340 more characters trimmed]
```

**Call** `mcp__t2s-v4__compare_variants`

```json
{"run_id": "run-20261115-145621-eb4f"}
```

**Result**

```text
{"run_id":"run-20261115-145621-eb4f","brief_rev":1,"rows":[{"variant_id":"v4-s1","certified":false,"checks_passed":4,"checks_total":6,"fill_pct":19.6,"mass_kg":1.194,"com_offset_mm":64.73,"min_clearance_mm":2.202,"min_clearance_exact":false,"packer":"V4","seed":1,"status":"done","verdict":"not_certified","idealized_parts":["aac-clyde-space-pulsar-utrx","gomspace-nanomind-a3200","isispace-iceps2-type-a","isispace-imeps2-battery-pack-pbp"]},{"variant_id":"v4-s2","certified":false,"checks_passed":4,"checks_total":6,"fill_pct":19.6,"mass_kg":1.194,"com_offset_mm":69.18,"min_clearance_mm":2.202,"min_clearance_exact":false,"packer":"V4","seed":2,"status":"done","verdict":"not_certified","idealized ... [1661 more characters trimmed]
```

**Agent:** **Verdict: not certified.** No variant in this run passed every check, so there is no bill of materials. I didn't call `get_outputs`, because the tool only gives a BOM when a layout is certified.

**Best layout: `v4-s1`, with 4 of 6 checks passing.** `v4-s2` and `v4-s3` also pass 4 of 6. I didn't open the geometry of any variant, so I can't tell you how the parts sit inside the frame.

**The brief**
- A 3U CubeSat, `constraints.max_mass_kg` = 4, `expected.feasible` = true.
- Required parts:
  - AAC Clyde Space PULSAR-UTRX radio (UHF/VHF, amateur variant)
  - ISISPACE VHF/UHF antenna for 1U–3U
  - GomSpace NanoMind A3200 on-board computer
  - ISISPACE ICEPS2 power system
  - ISISPACE IMEPS2 battery pack
  - ISISPACE 3U(XL) solar panel
- The engine added the AAC Clyde Space ZAPHOD 3U frame because the brief names none.
- I couldn't open the schema resource, so I found the field names by trial and error. `validate_brief` accepted the brief on the fourth try.

**Results**

| Variant | Checks passed | Main failures |
|---|---|---|
| `v4-s1` | 4 of 6 | `layout_validated` and `engineering_violations`. The ICEPS2 and the PULSAR-UTRX can't be mounted. |
| `v4-s2` | 4 of 6 | The IMEPS2 and the ICEPS2 can't be mounted. |
| `v4-s3` | 4 of 6 | The ICEPS2 and the PULSAR-UTRX can't be mounted. |
| `v1-s1`, `v1-s2`, `v1-s3` | 3 of 6 each | The packer placed only 2 of 4 packed parts. The centre of mass was off by 83 mm (the limit is ±70 mm). |

- **Placement:** all three V4 variants placed all 4 packed parts and passed `all_parts_placed`.
- **Mounting:** each one failed because the mounting brackets are blocked by a neighbouring part or the harness.
- **Checks that pass:** `form_factor`, `required_parts` and `max_mass_kg` pass on every variant.
- **Mass:** the total is 1.194 kg against the 4 kg limit, so mass is not a problem.
- **Centre of mass:** the V4 variants have it 65–69 mm off centre, which is just inside the ±70 mm limit. The report doesn't list a centre-of-mass failure for them.

The parts are IDEALIZED (simplified shape) boxes of catalog dimensions, because there is no imported CAD. This is a concept-level result, not flight-qualified.

**What I'd try next:**
1. Run `generate_variants` with more seeds or a bigger budget. The failures vary by seed, so a mountable ordering may exist.
2. Use `explain_check` on `engineering_violations` and place parts by hand with `propose_layout`, so the ICEPS2 and IMEPS2 face a wall.
3. Swap parts. The AAC Clyde Space STARBUCK-NANO and the OPTIMUS-40 are thinner and may be easier to mount.

Tell me which to run.

## Result

success, 14 turns, 92.3 s, total_cost_usd 0.2978 (Claude Code plan usage, not API spend).

**Verdict: not certified.** No variant in this run passed every check, so there is no bill of materials. I didn't call `get_outputs`, because the tool only gives a BOM when a layout is certified.

**Best layout: `v4-s1`, with 4 of 6 checks passing.** `v4-s2` and `v4-s3` also pass 4 of 6. I didn't open the geometry of any variant, so I can't tell you how the parts sit inside the frame.

**The brief**
- A 3U CubeSat, `constraints.max_mass_kg` = 4, `expected.feasible` = true.
- Required parts:
  - AAC Clyde Space PULSAR-UTRX radio (UHF/VHF, amateur variant)
  - ISISPACE VHF/UHF antenna for 1U–3U
  - GomSpace NanoMind A3200 on-board computer
  - ISISPACE ICEPS2 power system
  - ISISPACE IMEPS2 battery pack
  - ISISPACE 3U(XL) solar panel
- The engine added the AAC Clyde Space ZAPHOD 3U frame because the brief names none.
- I couldn't open the schema resource, so I found the field names by trial and error. `validate_brief` accepted the brief on the fourth try.

**Results**

| Variant | Checks passed | Main failures |
|---|---|---|
| `v4-s1` | 4 of 6 | `layout_validated` and `engineering_violations`. The ICEPS2 and the PULSAR-UTRX can't be mounted. |
| `v4-s2` | 4 of 6 | The IMEPS2 and the ICEPS2 can't be mounted. |
| `v4-s3` | 4 of 6 | The ICEPS2 and the PULSAR-UTRX can't be mounted. |
| `v1-s1`, `v1-s2`, `v1-s3` | 3 of 6 each | The packer placed only 2 of 4 packed parts. The centre of mass was off by 83 mm (the limit is ±70 mm). |

- **Placement:** all three V4 variants placed all 4 packed parts and passed `all_parts_placed`.
- **Mounting:** each one failed because the mounting brackets are blocked by a neighbouring part or the harness.
- **Checks that pass:** `form_factor`, `required_parts` and `max_mass_kg` pass on every variant.
- **Mass:** the total is 1.194 kg against the 4 kg limit, so mass is not a problem.
- **Centre of mass:** the V4 variants have it 65–69 mm off centre, which is just inside the ±70 mm limit. The report doesn't list a centre-of-mass failure for them.

The parts are IDEALIZED (simplified shape) boxes of catalog dimensions, because there is no imported CAD. This is a concept-level result, not flight-qualified.

**What I'd try next:**
1. Run `generate_variants` with more seeds or a bigger budget. The failures vary by seed, so a mountable ordering may exist.
2. Use `explain_check` on `engineering_violations` and place parts by hand with `propose_layout`, so the ICEPS2 and IMEPS2 face a wall.
3. Swap parts. The AAC Clyde Space STARBUCK-NANO and the OPTIMUS-40 are thinner and may be easier to mount.

Tell me which to run.
