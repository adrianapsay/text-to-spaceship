# 03 V4 and V3 parity (Phase 3b fixes, part 2)

Written 2026-11-15 on `t2s/v4-parity`. Paths below are under `backend/src/t2s/` unless they start with `v4/`,
`benchmarks/` or `docs/`. Line numbers are at commit 4a4a1f6 (V3 has not changed since).

## The question

On the 19-brief run, V4's rules proposer certified 0 of 15 feasible briefs. Two causes were suspected:

- (a) V4 packed only the brief's parts, while V3's Builder fills OBC, ADCS, power and radios.
- (b) PC/104-size boards (96 x 90 mm) can't lie flat between V3's Stage 2 corner rails in V4, while V3 was
  said to reach Stage 2 VALIDATED with the same boards.

Cause (a) is real. Cause (b) is not a V3/V4 difference.

## How V3 takes a Builder design to Stage 2

1. **Design.** The API routes call plain Builder functions, and the V3 benchmark adapter
   (`benchmarks/backends/v3.py:174`) drives them over HTTP:
   - `new_design` and `intake.apply_statement` (`api/builder.py:103`)
   - `questions.accept_defaults` (`:166`)
   - sliders and size (`:232`)
   - one selection per brief part (`:196`)
   - `engine.analyse` (`:184`)

   The Builder then picks a part for every slot the brief leaves empty (`recommend.pick`, `recommend.py:188`).
2. **Send** (`builder/send.py:80`). Every internal unit becomes one project STL from `CadStore.geometry`
   (`builder/cad.py:500`). Without imported CAD, `simplified()` (`:476`) uses a box of the catalog size, or a 20 mm
   placeholder cube when no size is published. That call writes into `data/builder/cad`. Each entry gets:
   - the catalog mass as a fixed mass
   - the `send.SUBSYSTEM` subsystem
   - `tags = []` with `tags_user` (`send.py:142`), with the comment "no automatic PC/104-stack tag: modules are free
     parts"
3. **Records.** `build_part` (`service/project.py:104`), then `ProjectStore.apply_entry` (`:252`).
4. **Stage 2 context.** The adapter switches the project to Stage 2 (`benchmarks/backends/v3.py:263`). The
   coordinator then calls `build_context(records, 2, stage2_mode, part_scale, am_allowed, form_factor, am_level,
   com_first)` (`service/coordinator.py:714`). It derives the options from the project sliders
   (`coordinator.py:780-798`). With `DEFAULT_SETTINGS` (`service/project.py:29`), the options come out as:
   - cable 0 gives mode "default"
   - bracket budget 50 gives `am_level` 2 (`mfg/rules.py:118`)
   - balance 25 leaves centre-of-mass-first mode off

   The model is `ctx.stage2_model()` (`service/context.py:92`).
5. **Stage 2 model** (`constraints/stage2_model.py:227`).
   - Only parts tagged "pcb" join the PC/104 stack (`:251`). Stack boards are exempt from the rails (`:450`).
   - Every other part gets a 3 mm mounting pad on its largest planar face (`:283-292`). A bracket must hold it to a
     wall, an end plate or a corner rail within 40 mm (`_bracket_mount`, `:855`). The brackets are reserved boxes
     inside the packing (`mfg` false). This is the same in V4.
   - The decoder reports bare-part representative orientations and keeps the decoded ones in
     `meta["pad_orients"]` (`:575-578`).
6. **Search.** Stage 2 always selects `hybrid_box` (BRKGA islands plus LAHC on the box decoder,
   `optimise/selector.py:80`), which runs until Pause. The Phase 1 baseline ran it for 60 s. That came to about
   35,000 evaluations on `deployables-6u-eo-fold-out-array`.
7. **Verdict.** VALIDATED needs no overflow, no unmounted part, and the centre of mass of the packed parts inside the
   CDS box (`coordinator.py:1158-1197`).

## The PC/104 boards: same in V3 and V4

V3 tags no Builder part "pcb" (`send.py:142`), so V3 gets no PC/104 stack either. A 96 x 90 mm board is a free
part in both:

- **3U:** the room is 93.6 mm across, inside the 1.2 mm wall clearances, with rails in the corners. A board fits only
  on edge (`builder/analysis/structure.py:69` `packing_fit`), so it ends up against a wall and pulls the centre of
  mass off centre.
- **6U and 12U:** the boards lie flat in both.

The earlier "VALIDATED" for `tight-fit-3u-battery-bank-relay` was a Stage 1 layout, as its reviewed notes now say.
V3's 60 s baseline (`benchmarks/results/2026-11-15-v3-baseline-60s.md`) found no Stage 2 VALIDATED layout for any 3U
brief. It found one for every 6U and 12U brief except the thruster relay.

"OPTIMUS-40 cannot be mounted" came from re-proposing a packer layout with representative orientations (review
fix 7), not from packing. V4's packer layouts of the same parts mount it.

I tried tagging the 3U relay's two boards "pcb" in V4. The boards were centred in x and y, but the stack sat at an
end plate (CoM z about -91 mm against the 70 mm box), and the layout was not VALIDATED. So the stack is no quick fix,
and adopting it would change the model for V3 and V4 alike, not restore parity.

## What V4 did differently, and what it reuses now

| Piece | Before this branch | Now (V3 function, called in process) |
|---|---|---|
| Part set | The brief's parts plus the lightest frame | For a required subsystem with no part: V3's Builder picks (`v4/server/t2s_v4/engine/builder_fill.py`, built as the adapter builds the design; `engine.analyse`). The frame is the Builder's pick too. |
| Part records | `apply_entry` re-implemented by hand (same result) | `service.project.PartEntry` plus `ProjectStore.apply_entry` (`engine/parts.py build_records`) |
| Stage 2 options | `bench/variants.make_setup:121`, `Stage2Model(records, "default")`, so `am_level` 1 | `service.context.build_context(...)` and `ctx.stage2_model()` with V3's `DEFAULT_SETTINGS` (`engine/setup.py`). Used for packing and for proposed poses. |
| Proposed poses | Placements stored the representative orientation, so the pad faced the wrong way | Placements store the decoded orientation (`meta["pad_orients"]`) |

Nothing under `backend/` changed. The only V3 code that runs is pure, plus `send()` in the parity test, which
writes to a temporary folder.

## Parity proof

`v4/tests/test_parity.py` builds the V3 side in process for `deployables-12u-eo-xband-wings`, where V3's
baseline reached Stage 2 VALIDATED:

- the Builder design
- `send()` into a temporary projects root, with a temporary `CadStore`
- the records, from `build_part` and `apply_entry`
- the adapter's Stage 2 switch
- `build_context` with the options the coordinator derives from the project settings

The test builds V4's setup for the same parts and asserts that these match:

- each part's mass, subsystem, allowed orientations, oriented bounds, volume and mounting pad
- the model options: mode, `am_level` 2, centre-of-mass first, `mfg`, reach, harness, CoM shift, fixed parts, inner
  box
- 12 random keys decoded by both models: the same poses, unplaced parts, unmounted parts, overflow, pad orientations,
  bracket kinds and penalty
- V4's fill picks the ADCS unit V3 sends (`bct-xact-15`). V3 also sends a GNSS receiver, which the brief doesn't
  require.

The test passes in 2 s (5 tests, no server). V4 then reached a Stage 2 VALIDATED layout in all 6 variants of this
brief. The brief still fails `max_mass_kg`, as it does in V3, because the EnduroSat 6U panels publish no mass.

## Differences that remain

- **Search.** V4 runs V1 and V4 (BRKGA with local search) at 2000 box-decode equivalents per variant, 3 seeds each.
  V3 runs `hybrid_box` for 60 s. On `simple-3u-amateur-relay`, 10,000 evaluations of V4 or V5 (the hybrid) gave the
  same layout as 2000: CoM x -25.1 mm against the 20 mm box.
- **Parts with no published size.** V3 packs them as 20 mm placeholder cubes, which fails `part_geometry_known`. V4
  refuses a brief that names one (unsupported). V4's fill also leaves out such Builder picks, saying why (the CubeSpace
  CR0004 rods, for example).
- **Fill scope.** V3's Builder fills every slot. V4 fills only the subsystems the brief requires, and only with parts
  that have a published mass and, if packed, a published size.
- **Spec correction.** The spec says V4 loses "bracket and mfg reserves". It loses only the mfg (Manufacturable
  Design) brackets. V2 Stage 2 bracket reserves are modelled in both V3 and V4, because the coordinator also runs
  with `mfg` false. Insertion order and FEA are still not checked.

## Phase 1 benchmark after this branch

**Update (t2s/v4-fix2, 2026-11-15).** Regenerated again after the review 2 fixes, the Phase 5 merge (three
`custom-part-3u-*` briefs, 21 briefs in all) and user STL support. Feasible briefs certified: **2 of 18**
(`custom-part-3u-pc104-standoffs` and `custom-part-3u-printed-l-brackets`, both with their generated parts as user
STL parts); 2 of the 11 feasible briefs V4 could run. Infeasible briefs correctly rejected: 3 of 3, all for an
expected reason. Unsupported: 7 (four CR0004 briefs, 1U, 2U and the library-rods brief). None of the 15 briefs that
were here before certifies; the numbers below are the earlier 18-brief run, kept as written. V3's 60 s baseline was
not re-run, so it has no result for the three new briefs.

`benchmarks/results/2026-11-15-v4-rules.{json,md}` was regenerated with the 18 reviewed briefs (merged from
`t2s/p1-bench-final` at 4a4a1f6). V4 now matches V3's 60 s baseline on both headline numbers:

- **Feasible briefs certified:** 0 of 15, the same as V3. 9 of the 18 briefs are unsupported. Four name the CR0004
  rods, which have no published size. Three name library or user STL parts. Two ask for 1U or 2U.
- **Infeasible briefs correctly rejected:** 3 of 3, all for an expected reason and all through a conclusive check:
  - the mass floor over the limit
  - a camera that fits the 3U Stage 2 room in no orientation

  Before this branch, two of the four rejections came only from `required_subsystems`.

Why each feasible brief that V4 can run was not certified (from the reported variant):

| Brief | Why it is not certified |
|---|---|
| `deployables-12u-eo-xband-wings` | Stage 2 VALIDATED in all 6 variants. `max_mass_kg` cannot be verified: the EnduroSat 6U panels publish no mass (as in V3). |
| `simple-3u-amateur-relay` | Centre of mass of the packed parts is 25.1 mm off centre in x, against the 20 mm CDS box. The OPTIMUS-40 and PULSAR-UTRX stand on edge beside the -x corner rails (x from -38.5 to -11 mm). |
| `simple-3u-camera-tech-demo` | SRS-4 has no wall, end plate or rail within the 40 mm bracket reach of its mounting side. |
| `simple-3u-iot-relay` | OPTIMUS-40 is out of bracket reach. STARBUCK-NANO's bracket paths are blocked by the harness channel. |
| `tight-fit-3u-battery-bank-relay` | 7 of 8 units placed: PULSAR-UTRX is left out. The layout reaches 58.7 mm past the end plate, and parts are unmounted. |
| `tight-fit-3u-wide-swath-imager` | 7 of 9 units placed: the C3D camera and one BPX battery are left out. |

None of these is a "no": each says the search found no layout, which is not proof that none exists.
