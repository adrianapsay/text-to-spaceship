# FEA run log

Every CalculiX and NGSolve solve in the app appends one JSON record to a daily file. The records exist so that a
surrogate model (a fast ML stand-in for the solver, used only to screen design variants) can be trained later. No
surrogate is built or called. A surrogate's number would never count as a verified result: the real solver and the
checks in `gd/evaluate.py` stay the certifier.

Code: `backend/src/t2s/fea/runlog.py`. It decorates the two solver entry points, `fea.ccx.run` (which `ccx.solve`
calls) and `fea.ngs.solve_with_fields` (which `ngs.solve` calls). Every caller goes through them: the bracket checks
in `gd/evaluate.py` and `gd/multi_eval.py`, the contest, and the tests.

## Where the records go

| Setting | Default | Effect |
|---|---|---|
| `T2S_FEA_LOG` | on | `0`, `false`, `no` or `off` turns logging off. Nothing is written. |
| `T2S_FEA_LOG_DIR` | `<repo>/fea_runs/` (git-ignored) | Log directory |
| `T2S_FEA_LOG_MESH` | on | `0` stops saving the mesh files. Records still carry the mesh hash. |

- **Records:** `<dir>/fea_runs_YYYY-MM-DD.jsonl`, one file per UTC day. The log is append-only, one record per
  line, and each record goes out as a single `write`, so parallel solves don't interleave lines.
- **Meshes:** `<dir>/meshes/<mesh_sha256>.npz`, saved once per distinct mesh. A CalculiX and an NGSolve solve of
  the same mesh share one file. Each file holds these arrays:
  - `nodes` (n, 3) in mm
  - `tets` (m, 10), in gmsh tet10 order
  - `fixed_faces` (k, 6)
  - `exclude_nodes`, when the problem has them
  - `load_<case>_<i>_faces`, the faces of each surface load
  - `added_mass_<i>_faces`, the faces of each added mass

  The record and its npz together rebuild the `FeaProblem` exactly, with
  `runlog.problem_from_record(record, directory)` (tested). Measured sizes are 135 KB for a 7,532-node
  bracket and 396 KB for a 12,880-node one. The file grows roughly with the node count.
- **Test runs:** the test suite sends its solves to a temporary directory (`tests/conftest.py`), so test runs don't
  end up in the dataset.

The log never changes a solver result and never raises into the caller. Any logging error, such as an unwritable
directory, becomes a `RuntimeWarning`, and the solve's own result or exception passes through unchanged. Tests:
`backend/tests/test_fea_runlog.py`.

## Record schema (version 1)

Units follow `fea/problem.py`: mm, N, MPa, tonne/mm³, s, Hz. Field names carry their unit. Vectors are `[x, y, z]`
in the mesh frame. Paths inside the repo are written as `<repo>/...` and the home directory as `~`.

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | int | 1. Raised when a field changes meaning or goes away. |
| `run_id` | str | Random 32-hex id (uuid4) |
| `started_at`, `finished_at` | str | ISO 8601 UTC, millisecond precision |
| `status` | str | `ok` or `error` |
| `error` | obj/null | `{type, message}` when the solve raised; the message is cut to 4000 characters |
| `solver.key` | str | `ccx` or `ngs` |
| `solver.name`, `solver.version`, `solver.label` | str | `CalculiX`, `2.23`, `CalculiX 2.23` (or `NGSolve`, `6.2.2608`) |
| `solver.settings` | obj | Arguments of the entry point. CalculiX: `threads`, `workdir`, static `solver` (SPOOLES or ITERATIVE CHOLESKY). NGSolve: `threads`, `keep_fields`, `on_case` (`<callable>` or null). |
| `wall_seconds` | float | Wall time of the entry point call, measured by the logger |
| `inputs.geometry.label` | str | `FeaProblem.label` |
| `inputs.geometry.mesh_sha256` | str | SHA-256 of the tet10 mesh (`nodes` as float64 and `tets` as int64, little-endian, with their shapes). This is the geometry key. |
| `inputs.geometry.mesh_file` | str/null | `meshes/<sha>.npz`, relative to the log directory. Null when mesh saving is off. `mesh_file_error` appears if saving failed. |
| `inputs.geometry.bbox_min_mm`, `bbox_max_mm`, `bbox_size_mm` | [3] | Axis-aligned bounding box of the mesh |
| `inputs.geometry.volume_mm3` | float | Mesh volume |
| `inputs.mesh.element` | str | Element type: tet10, quadratic, straight edges |
| `inputs.mesh.n_nodes`, `n_elements` | int | Mesh size |
| `inputs.mesh.edge_min_mm`, `edge_mean_mm`, `edge_max_mm` | float | Corner-to-corner tet edge lengths. This is the effective mesh size, because the solver is not told the target `h`. Callers may add `h_fea` through the context. |
| `inputs.material` | obj | `name`, `E_mpa`, `nu`, `rho_t_mm3`, `yield_mpa`, `ultimate_mpa` (the last two may be null) |
| `inputs.boundary_conditions` | obj | `type` (every node of the fixed faces held in x, y and z), `n_fixed_faces`, `n_fixed_nodes`, `fixed_area_mm2`, `fixed_centroid_mm`, `n_exclude_nodes` (nodes left out of the filtered peak stress) |
| `inputs.added_masses[]` | list | Non-structural masses: `n_faces`, `mass_t`, `area_mm2`, `centroid_mm` |
| `inputs.load_cases[]` | list | `name`, `body_accel_mm_s2` ([3] or null), `surface_loads[]` with `n_faces`, `area_mm2`, `centroid_mm`, `total_force_n` [3] and `moment_nmm` ([3] or null, about the faces' area centroid) |
| `inputs.n_modes` | int | Natural frequencies requested |
| `outputs` | obj/null | Null when the solve failed |
| `outputs.summary.max_vm_mpa` | float | Highest nodal von Mises over all cases. It may be a singular peak. |
| `outputs.summary.max_vm_filtered_mpa` | float | Highest nodal von Mises over the nodes not in `exclude_nodes` |
| `outputs.summary.governing_case` | str | The case with the highest filtered stress |
| `outputs.summary.max_disp_mm` | float | Largest displacement magnitude over all cases |
| `outputs.summary.f1_hz` | float/null | First natural frequency (fixed boundary) |
| `outputs.summary.safety_factor_yield`, `safety_factor_ultimate` | float/null | Material allowable divided by `max_vm_filtered_mpa`, for the loads exactly as applied. No design or test factors, which makes it **not** the app's margin of safety (see below). Null when the allowable is missing. |
| `outputs.cases[]` | list | Per load case: `name`, `max_disp_mm`, `max_vm_mpa`, `max_vm_filtered_mpa`, `reaction_n` (support force on the part), `applied_n` |
| `outputs.frequencies_hz` | list | Lowest natural frequencies |
| `outputs.mass_t`, `n_nodes`, `n_elements` | | As the solver reports them |
| `outputs.solver_seconds` | float | Run time the solver reports (`FeaResult.seconds`) |
| `outputs.notes` | list | First 20 solver notes |
| `context` | obj | Fields a caller attached with `runlog.context(...)`, e.g. design name, generator, `h_fea`, source STL path. Empty when nothing was attached. |
| `environment` | obj | `python`, `numpy`, `platform`, `machine` |

**Safety factor vs. the app's margins.** `gd/evaluate.py` scores brackets on factored GEVS loads, voxel-averaged
stress, random vibration, modes and bolts. The logged `safety_factor_*` is only the raw allowable/peak ratio for one
solve, which makes it a convenient training target. It is not a pass/fail verdict, and nothing in this log has been
checked against launch loads.

**Summary vs. per-case results.** The summary covers every load case the solver was given. `gd/evaluate.py` adds
three `torque x/y/z` cases after the three `68 g` cases. They are trial shapes for its Ritz modes, and their size is
arbitrary, so a torque case could set the summary peak. Use `outputs.cases[]`, matched by name, when you need the
physical load cases only. In the sample runs, a `68 g` case governed.

**Stable fields.** These keep their meaning within a schema version. A new field may appear without a version bump,
so readers should ignore keys they don't know.

## Export

```sh
. tools/env.sh && cd backend && uv run --frozen python ../tools/export_fea_runs.py [--dir D] [--out F] [--ok-only]
```

The script writes one flat row per run. Columns are the dotted field paths above, for example
`outputs.summary.max_vm_filtered_mpa`:

- 3-vectors in mm, N, N·mm or mm/s² become `.x`, `.y` and `.z` columns.
- Other lists (load cases, per-case results, frequencies, notes) are kept as JSON strings.

The output is Parquet when pandas plus pyarrow or fastparquet are installed. Otherwise it is CSV, which is the case
in the backend environment today: pandas is there, but no Parquet engine. The script installs nothing. Malformed lines
are skipped and counted.

## For whoever trains a surrogate later

- **Not built yet:** a held-out error metric (MAE, max error and R² in the output's units, on a held-out geometry
  family). Report it before any surrogate screens a design (`docs/agent/resources/ai-surrogate-models.md`).

- **Split by geometry family, not by row.** Use `mesh_sha256`, or a design name from `context`, for held-out sets.
  The same mesh is solved by both solvers, and often again on retry, so a random row split leaks near-duplicates.
- **Use the solver agreement.** CalculiX and NGSolve records of the same `mesh_sha256` should agree to about 1 %. A
  larger gap marks a bad record.
- **What isn't logged yet:**
  - BESO's internal CalculiX iterations (`gd/entrants/beso_ccx.py` calls ccx itself, not through `fea.ccx.run`)
  - the voxel-averaged stresses and margins computed in `gd/evaluate.py` after the solve
