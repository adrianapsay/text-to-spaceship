"""FEA run log (t2s.fea.runlog): every CalculiX / NGSolve solve appends one valid record; T2S_FEA_LOG=0 writes
nothing; a logging failure never breaks the solve; results are identical with and without logging.

Small cantilever 40 x 10 x 6 mm (h = 3 mm, about 1400 nodes): a tip load and a 68 g self-weight case, 2 modes.
Both solvers run single-threaded, which is bitwise repeatable (ccx.py, ngs.py docstrings).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from t2s.fea import ccx, ngs, runlog
from t2s.fea.mesh import boundary_faces, mesh_box
from t2s.fea.problem import FeaProblem, LoadCase, Material, SurfaceLoad

REPO = Path(__file__).resolve().parents[2]
needs_ccx = pytest.mark.skipif(not ccx.available(), reason="CalculiX not installed (tools/ccx)")
MAT = Material("AlSi10Mg (ASSUMED)", 70000.0, 0.33, 2.68e-9, 170.0, 280.0)
G68 = 68 * 9806.65

SOLVES = {"ccx": lambda p: ccx.run(p, threads=1), "ngs": lambda p: ngs.solve_with_fields(p, threads=1)}


@pytest.fixture(scope="module")
def problem():
    nodes, tets = mesh_box([0, 0, 0], [40, 10, 6], h=3.0)
    faces = boundary_faces(tets)
    p = nodes[faces[:, :3]]
    fixed = faces[np.all(np.abs(p[:, :, 0]) < 1e-9, axis=1)]
    tip = faces[np.all(np.abs(p[:, :, 0] - 40) < 1e-9, axis=1)]
    cases = [LoadCase("tip_100N", [SurfaceLoad(tip, np.array([0.0, 0.0, -100.0]))]),
             LoadCase("self_weight_68g", [], np.array([0.0, 0.0, -G68]))]
    return FeaProblem(nodes, tets, MAT, fixed, cases, n_modes=2, label="runlog test cantilever")


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    d = tmp_path / "fea_runs"
    monkeypatch.setenv(runlog.ENV_DIR, str(d))
    monkeypatch.delenv(runlog.ENV_ENABLE, raising=False)
    monkeypatch.delenv(runlog.ENV_MESH, raising=False)
    return d


def _lines(d: Path) -> list[str]:
    return [ln for f in sorted(d.glob("fea_runs_*.jsonl")) for ln in f.read_text().splitlines() if ln.strip()]


def _check_record(rec: dict, problem, result, key: str):
    assert rec["schema_version"] == runlog.SCHEMA_VERSION
    assert len(rec["run_id"]) == 32 and rec["status"] == "ok" and rec["error"] is None
    assert rec["started_at"].endswith("+00:00") and rec["finished_at"] >= rec["started_at"]
    assert rec["solver"]["key"] == key and rec["solver"]["label"] == result.solver
    assert rec["solver"]["version"] and rec["solver"]["settings"]["threads"] == 1
    assert rec["wall_seconds"] > 0
    inp = rec["inputs"]
    g = inp["geometry"]
    assert g["mesh_sha256"] == runlog._mesh_sha256(problem.nodes, problem.tets)
    assert g["bbox_min_mm"] == [0.0, 0.0, 0.0] and g["bbox_max_mm"] == [40.0, 10.0, 6.0]
    assert g["volume_mm3"] == pytest.approx(2400.0) and g["label"] == problem.label
    mesh = np.load(runlog.log_dir() / g["mesh_file"])            # the saved mesh reproduces the problem's arrays
    assert np.array_equal(mesh["nodes"], problem.nodes) and np.array_equal(mesh["tets"], problem.tets)
    assert np.array_equal(mesh["fixed_faces"], problem.fixed_faces)
    assert np.array_equal(mesh["load_0_0_faces"], problem.load_cases[0].surface_loads[0].faces)
    assert inp["mesh"]["n_nodes"] == len(problem.nodes) and inp["mesh"]["n_elements"] == len(problem.tets)
    assert 0 < inp["mesh"]["edge_min_mm"] <= inp["mesh"]["edge_mean_mm"] <= inp["mesh"]["edge_max_mm"]
    assert inp["material"] == {"name": MAT.name, "E_mpa": 70000.0, "nu": 0.33, "rho_t_mm3": 2.68e-9,
                               "yield_mpa": 170.0, "ultimate_mpa": 280.0}
    bc = inp["boundary_conditions"]
    assert bc["n_fixed_faces"] == len(problem.fixed_faces) and bc["fixed_area_mm2"] == pytest.approx(60.0)
    assert [c["name"] for c in inp["load_cases"]] == ["tip_100N", "self_weight_68g"]
    sl = inp["load_cases"][0]["surface_loads"][0]
    assert sl["total_force_n"] == [0.0, 0.0, -100.0] and sl["area_mm2"] == pytest.approx(60.0)
    assert inp["load_cases"][1]["body_accel_mm_s2"] == pytest.approx([0.0, 0.0, -G68])
    out = rec["outputs"]
    s = out["summary"]
    worst = result.worst()
    assert s["max_vm_filtered_mpa"] == worst.max_vm_filtered_mpa and s["governing_case"] == worst.name
    assert s["max_vm_mpa"] == max(c.max_vm_mpa for c in result.cases)
    assert s["max_disp_mm"] == max(c.max_disp_mm for c in result.cases)
    assert s["safety_factor_yield"] == pytest.approx(170.0 / worst.max_vm_filtered_mpa)
    assert s["safety_factor_ultimate"] == pytest.approx(280.0 / worst.max_vm_filtered_mpa)
    assert s["f1_hz"] == result.frequencies_hz[0] and out["frequencies_hz"] == result.frequencies_hz
    assert [c["max_vm_mpa"] for c in out["cases"]] == [c.max_vm_mpa for c in result.cases]
    assert out["mass_t"] == result.mass_t and out["solver_seconds"] == result.seconds
    assert str(REPO) not in json.dumps(rec)           # paths inside the repo are written as <repo>/...


@needs_ccx
def test_ccx_solve_writes_one_valid_record(problem, log_dir):
    result = ccx.solve(problem, threads=1)            # solve() goes through run(): logged once, not twice
    lines = _lines(log_dir)
    assert len(lines) == 1
    rec = json.loads(lines[0])
    _check_record(rec, problem, result, "ccx")
    assert rec["solver"]["name"] == "CalculiX" and rec["solver"]["version"] == "2.23"
    assert rec["solver"]["settings"]["solver"] == "SPOOLES"


def test_ngs_solve_writes_one_valid_record(problem, log_dir):
    result, _ = ngs.solve_with_fields(problem, threads=1)
    lines = _lines(log_dir)
    assert len(lines) == 1
    rec = json.loads(lines[0])
    _check_record(rec, problem, result, "ngs")
    assert rec["solver"]["name"] == "NGSolve"


@pytest.mark.parametrize("key", ["ccx", "ngs"])
def test_opt_out_writes_nothing(problem, log_dir, monkeypatch, key):
    if key == "ccx" and not ccx.available():
        pytest.skip("CalculiX not installed")
    monkeypatch.setenv(runlog.ENV_ENABLE, "0")
    SOLVES[key](problem)
    assert not log_dir.exists()


@pytest.mark.parametrize("key", ["ccx", "ngs"])
def test_unwritable_log_dir_does_not_break_the_solve(problem, tmp_path, monkeypatch, key):
    if key == "ccx" and not ccx.available():
        pytest.skip("CalculiX not installed")
    blocker = tmp_path / "not_a_dir"
    blocker.write_text("a file where the log directory should be")
    monkeypatch.setenv(runlog.ENV_DIR, str(blocker / "fea_runs"))
    monkeypatch.delenv(runlog.ENV_ENABLE, raising=False)
    with pytest.warns(RuntimeWarning, match="FEA run log not written"):
        res, _ = SOLVES[key](problem)
    assert len(res.cases) == 2 and res.cases[0].max_vm_mpa > 0


@pytest.mark.parametrize("key", ["ccx", "ngs"])
def test_results_identical_with_and_without_logging(problem, log_dir, monkeypatch, key):
    if key == "ccx" and not ccx.available():
        pytest.skip("CalculiX not installed")
    monkeypatch.setenv(runlog.ENV_ENABLE, "0")
    off, f_off = SOLVES[key](problem)
    monkeypatch.setenv(runlog.ENV_ENABLE, "1")
    on, f_on = SOLVES[key](problem)
    assert len(_lines(log_dir)) == 1
    assert (on.solver, on.mass_t, on.n_nodes, on.n_elements, on.frequencies_hz) == \
           (off.solver, off.mass_t, off.n_nodes, off.n_elements, off.frequencies_hz)
    for a, b in zip(on.cases, off.cases, strict=True):
        assert (a.name, a.max_disp_mm, a.max_vm_mpa, a.max_vm_filtered_mpa) == \
               (b.name, b.max_disp_mm, b.max_vm_mpa, b.max_vm_filtered_mpa)
        assert np.array_equal(a.reaction_n, b.reaction_n) and np.array_equal(a.support_forces_n, b.support_forces_n)
    for u, v in zip(f_on.displacement, f_off.displacement, strict=True):
        assert np.array_equal(u, v)
    for u, v in zip(f_on.stress, f_off.stress, strict=True):
        assert np.array_equal(u, v)


def test_failed_solve_is_logged_and_the_error_passes_through(problem, log_dir):
    bad = FeaProblem(problem.nodes, problem.tets, MAT, np.zeros((0, 6), np.int64), problem.load_cases, n_modes=0,
                     label="unsupported")
    with pytest.raises(ValueError, match="at least one fixed face"):
        ccx.run(bad, threads=1)                       # raises before CalculiX is called (works without it)
    (line,) = _lines(log_dir)
    rec = json.loads(line)
    assert rec["status"] == "error" and rec["outputs"] is None
    assert rec["error"]["type"] == "ValueError" and "at least one fixed face" in rec["error"]["message"]
    assert rec["solver"]["label"] == ccx.SOLVER and rec["inputs"]["boundary_conditions"]["n_fixed_faces"] == 0


def test_context_is_recorded(problem, log_dir, monkeypatch):
    monkeypatch.setenv(runlog.ENV_MESH, "0")
    with runlog.context(design="bracket_a", h_fea=3.0), runlog.context(generator="test"):
        ngs.solve_with_fields(problem, threads=1)
    ngs.solve_with_fields(problem, threads=1)
    first, second = (json.loads(ln) for ln in _lines(log_dir))
    assert first["context"] == {"design": "bracket_a", "h_fea": 3.0, "generator": "test"}
    assert second["context"] == {}
    assert first["inputs"]["geometry"]["mesh_file"] is None and not (log_dir / "meshes").exists()


def test_export_script_writes_one_row_per_run(problem, log_dir, tmp_path):
    ngs.solve_with_fields(problem, threads=1)
    with log_dir.joinpath("fea_runs_2000-01-01.jsonl").open("w") as fh:
        fh.write("{not json\n")                       # malformed lines are skipped, not fatal
    out = tmp_path / "runs.csv"
    proc = subprocess.run([sys.executable, str(REPO / "tools" / "export_fea_runs.py"), "--dir", str(log_dir),
                           "--out", str(out), "--format", "csv"], capture_output=True, text=True, check=True)
    assert "1 run(s)" in proc.stdout and "1 malformed" in proc.stdout
    import csv
    rows = list(csv.DictReader(out.open()))
    assert len(rows) == 1
    row = rows[0]
    assert row["solver.key"] == "ngs" and row["status"] == "ok"
    assert float(row["inputs.geometry.bbox_size_mm.x"]) == 40.0
    assert float(row["outputs.summary.max_vm_filtered_mpa"]) > 0
    assert len(json.loads(row["outputs.frequencies_hz"])) == 2


def test_record_and_mesh_file_rebuild_the_problem(problem, log_dir, monkeypatch):
    res, fields = ngs.solve_with_fields(problem, threads=1)
    (line,) = _lines(log_dir)
    rebuilt = runlog.problem_from_record(json.loads(line))
    assert runlog._mesh_sha256(rebuilt.nodes, rebuilt.tets) == runlog._mesh_sha256(problem.nodes, problem.tets)
    monkeypatch.setenv(runlog.ENV_ENABLE, "0")
    res2, fields2 = ngs.solve_with_fields(rebuilt, threads=1)
    assert res2.frequencies_hz == res.frequencies_hz
    assert [c.max_vm_mpa for c in res2.cases] == [c.max_vm_mpa for c in res.cases]
    assert all(np.array_equal(u, v) for u, v in zip(fields2.displacement, fields.displacement, strict=True))
