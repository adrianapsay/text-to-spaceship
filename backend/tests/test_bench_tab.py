"""The Benchmarks tab's run reader: settings, finished runs while the run is still going, stopped and failed runs."""
import json

from t2s.bench.tab import ALGORITHMS, MODES, algorithms_for, read_run, write_config


def _line(variant, seed, feasible=True, L=150.0, g=0.2):
    return json.dumps({"instance": "I3", "preset": "balanced", "variant": variant, "seed": seed, "budget": 1500,
                       "used": 1500.0, "seconds": 3.0, "first_valid": 300.0, "raw": {"L": L, "D": 40.0, "T": 1e-3},
                       "cv": 0.0 if feasible else 2.5, "g_internal": g, "unplaced": 0, "feasible": feasible,
                       "valid": feasible, "violations": 0, "front": [],
                       "trace": [[100.0, 1.0, 9.0, 300.0], [200.0, 0.0, g + 0.1, L + 10], [300.0, 0.0, g, L]]})


def test_stage2_runs_only_the_box_algorithms():
    assert [a["id"] for a in algorithms_for(1)] == [a["id"] for a in ALGORITHMS]
    assert {a["id"] for a in algorithms_for(2)} == {"V1", "V5"}


def test_read_run_while_running_and_after(tmp_path):
    cfg = {"source": "dataset", "mode": "quick", "instance": "I3", "stage": 1, "label": "8 of the test parts"}
    write_config(tmp_path, cfg, 8, 1, None)
    (tmp_path / "progress.json").write_text(json.dumps({"status": "RUNNING", "progress": 0.2}))
    (tmp_path / "results.jsonl").write_text(_line("V5", 1000) + "\n" + _line("V1", 1000, feasible=False) + "\n{\"partial")
    d = read_run(tmp_path, alive=True)
    assert d["status"] == "RUNNING" and d["jobs"] == 5 * MODES["quick"]["seeds"]
    assert len(d["runs"]) == 2                                   # the half-written line is skipped
    v5 = next(r for r in d["runs"] if r["algorithm"] == "V5")
    assert v5["L"] == 150.0 and abs(v5["first_valid_s"] - 0.6) < 1e-9     # 300 of 1500 units of a 3 s run
    assert v5["trace"] == [[100.0, None, None], [200.0, 160.0, 0.30000000000000004], [300.0, 150.0, 0.2]]
    v1 = next(r for r in d["runs"] if r["algorithm"] == "V1")
    assert v1["L"] is None and v1["feasible"] is False           # an invalid layout never shows a length
    assert read_run(tmp_path, alive=False)["status"] == "STOPPED"  # the process ended without finishing
    (tmp_path / "progress.json").write_text(json.dumps({"status": "DONE", "progress": 1.0}))
    assert read_run(tmp_path, alive=False)["status"] == "DONE"


def test_heat_path_measures_part_centres_to_the_nearest_side_panel():
    from types import SimpleNamespace

    import numpy as np

    from t2s.bench.runner import _heat_path
    from t2s.core import formfactor
    from t2s.core.rotations import ROTATIONS_F
    formfactor.set_form_factor("3U")                         # side panels at x, y = ±50 mm
    assert np.allclose(ROTATIONS_F[0], np.eye(3))
    inst = SimpleNamespace(records={"a": SimpleNamespace(com_can_mm=np.zeros(3)),
                                    "b": SimpleNamespace(com_can_mm=np.array([0.0, 5.0, 0.0]))})
    h = _heat_path(inst, [("a", 0, (40.0, 0.0, 10.0)), ("b", 0, (0.0, 0.0, -100.0))])
    assert h == {"mean_mm": 27.5, "max_mm": 45.0}            # a: 10 mm to +x; b's centre at y = 5: 45 mm to +y
