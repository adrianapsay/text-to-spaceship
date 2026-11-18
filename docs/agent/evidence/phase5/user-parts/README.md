# User STL parts in V4 briefs: the six user-part briefs (2026-11-15)

V4 now runs t2s-brief/1 user parts (`{stl_path, mass_g, name, qty, slot?, subsystem?}`) end to end; see the "User
STL parts in briefs" section of `v4/README.md`. Each brief below was run once on branch `t2s/v4-fix2` with

    v4/t2s4 run benchmarks/briefs/<id>.json --json

(default budget 2000 box-decode equivalents per variant, V1 and V4 packers x seeds 1 to 3, rules proposer with V3's
Builder fill, no LLM, $0). `<id>.run.json` is the command's output with local paths replaced by `<T2S_V4_DATA>` and
`<worktree>`; `variants-summary.txt` lists each variant's failed checks; `exit-codes.txt` the exit codes.

| Brief | Generated or user part | Result | Why |
|---|---|---|---|
| custom-part-3u-printed-l-brackets | 2 printed L-brackets (generate_part) | **Certified**, 3 of 6 variants (v4-s1 to v4-s3, 9 of 9 checks) | The V1 variants put the packed parts' centre of mass 39.9 mm off centre along y, outside the CDS box. |
| custom-part-3u-pc104-standoffs | 4 PC/104 standoffs (generate_part) | **Certified**, 2 of 6 variants (v4-s1 and v4-s3, 9 of 9) | v4-s2 and the V1 variants miss the CDS centre-of-mass box (22.9 mm and 35.4 mm off centre). |
| custom-part-3u-payload-adapter-plate | PC/104 adapter plate (generate_part) | Not certified, best 7 of 9 | The plate itself packs, but no variant can mount the Dragonfly Gecko camera: every bracket path is blocked (cheapest a sheet bracket to the +x wall, blocked by the harness channel). The V1 variants also cannot place the camera. A search result, not a proof that no layout exists. |
| user-parts-3u-custom-obc-board | Team-built OBC board, 90 x 90 x 1.6 mm | Not certified, 4 of 8 | The known 3U limit, not the user part: the three AAC Clyde Space boards are IDEALIZED boxes of their 96 x 90 mm catalog size, and neither packer places them in V3's Stage 2 3U room (the V4 packer places nothing, V1 only the user board, which then has no wall within 40 mm to mount to). |
| user-parts-6u-hex-sensor-imager | Team hex sensor housing | Not certified, best 7 of 8 | Every V4 variant places and validates all parts, but the packed parts' centre of mass is 61.7 to 64.4 mm from the envelope centre and the brief allows 50 mm. The V1 variants cannot place the XACT-15, EPS and battery. |
| user-parts-3u-adcs-library-rods-science-module | ellipsoid module plus library rods | Unsupported (exit 3) | Library parts (`library_id`) are still not supported in V4. The user part alone would be accepted. |

So two of the three Phase 5 custom-part briefs now certify with their generated parts, which meets the Phase 5
"done when" for those two; the adapter-plate brief does not certify (camera mounting), and none of the three
original user-part briefs certifies.

What a certified layout here means: every hard check of V4's one gate passed for these parts (Stage 2 VALIDATED,
ENGINEERING-CONSTRAINED, required parts, subsystems, mass, centre of mass, clearance). The user parts are checked
with their own STL mesh and the mass the brief gives; V4 does not check that mass, the material, or the part's
strength. Conceptual design only, not flight-qualified.
