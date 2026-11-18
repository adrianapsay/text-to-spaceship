"""V3's compute in V4 (docs/agent/live/V3-COMPUTE-BRIEF.md): the structure check, constraint attribution, the Fusion
export package, how each check is computed (`checked_by`), and the fit proof's stand-alone checker on a CubeSat
certificate."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import zipfile

import pytest
from t2s_v4 import contract as C
from t2s_v4 import paths, verifiers
from t2s_v4 import service as S
from t2s_v4.service.attribution import largest_sentence, to_out

from conftest import SMALL_BRIEF

REPO = paths.REPO


@pytest.fixture(scope="module")
def cube(tmp_path_factory):
    """A 3U run of the small brief, packed inline with a small budget."""
    mp = pytest.MonkeyPatch()
    mp.setenv("T2S_V4_DATA", str(tmp_path_factory.mktemp("v3compute") / "v4data"))
    mp.setenv("T2S_V4_WORKERS", "0")
    out = S.call("start_run", {"brief": dict(SMALL_BRIEF), "budget_evals": 300})
    assert "error" not in out, out
    yield out["run_id"]
    mp.undo()


def _rd(run_id):
    from t2s_v4.runs import RunDir
    return RunDir(run_id)


def test_the_stand_alone_checker_passes_a_cubesat_certificate(cube):
    """Every mount is in the certificate (2026-11-17: without them every_part_held failed)."""
    rd = _rd(cube)
    vd = rd.variant_dir(rd.read_run().best_variant_id)
    cert = json.loads((vd / "certificate.json").read_text())
    assert cert["brackets"], "the certificate lists no mounts"
    p = subprocess.run([sys.executable, "-I", str(REPO / "tools" / "check_certificate.py"), str(vd / "certificate.json"),
                        str(rd.root)], capture_output=True, text=True, timeout=300)
    assert p.returncode == 0 and "OVERALL: PASS" in p.stdout, p.stdout[-2000:] + p.stderr[-2000:]


def test_structure_check_runs_and_feeds_the_pipeline(cube):
    out = S.call("check_structure", {"run_id": cube, "wait_s": 280})
    assert "error" not in out, out
    assert out["status"] == "done", out
    ws = out["whole_satellite"]
    assert ws["f1_hz"] > 0 and ws["f1_guidance_hz"] == 100.0 and ws["frame"]["ms_yield"] is not None
    assert out["mounts"] and all(m["how"] for m in out["mounts"])
    assert out["bolts"] and all(b["force_per_screw_n"] > 0 for b in out["bolts"])
    names = {s["name"] for v in out["checked_by"] for s in v["software"]}
    assert "SciPy" in names
    # stored: a second call returns at once with the same answer
    again = S.call("check_structure", {"run_id": cube})
    assert again["status"] == "done" and again["whole_satellite"]["f1_hz"] == ws["f1_hz"]
    pipe = S.call("get_pipeline", {"run_id": cube})
    ver = next(s for s in pipe["stages"] if s["key"] == "verification")
    st = next(g for g in ver["groups"] if g["key"] == "structure")
    keys = {i["key"]: i for i in st["items"]}
    assert {"struct:f1", "struct:frame", "struct:mounts", "struct:bolts"} <= set(keys)
    assert keys["struct:f1"]["checked_by"]["software"] and keys["struct:f1"]["limit"].startswith("at least 100 Hz")
    assert "gap:vibration" not in keys


def test_structure_refuses_a_layout_that_is_not_there(cube):
    out = S.call("check_structure", {"run_id": cube, "variant_id": "nope"})
    assert out["error"]["code"] == "unknown_variant"


def test_fusion_package_holds_the_meshes_the_proof_and_says_it_is_prepared_only(cube, tmp_path):
    out = S.call("export_package", {"run_id": cube})
    assert "error" not in out, out
    assert out["status"].startswith("Prepared only") and out["parts"] > 0 and out["mounts"] > 0
    z = zipfile.ZipFile(io.BytesIO(open(out["path"], "rb").read()))
    names = set(z.namelist())
    assert {"assembly.json", "fusion_import_t2s.py", "README.md", "certificate.json", "check_certificate.py"} <= names
    asm = json.loads(z.read("assembly.json"))
    assert asm["format"] == "t2s-fusion-package/1" and len(asm["parts"]) == out["parts"]
    assert all(len(p["canonical_to_world_4x4_mm"]) == 4 for p in asm["parts"])
    z.extractall(tmp_path)
    p = subprocess.run([sys.executable, "-I", "check_certificate.py", "certificate.json", "."], cwd=tmp_path,
                       capture_output=True, text=True, timeout=300)
    assert "OVERALL: PASS" in p.stdout, p.stdout[-2000:]
    assert out["checked_by"]["software"][0]["open_source"] is False      # Fusion is proprietary: said plainly


def test_attribution_names_the_costliest_rule_only_above_the_noise():
    raw = {"status": "DONE", "progress": 1.0, "seed": 1, "generations": 40, "population": 40,
           "baseline_spread": {"length_used_mm": 4.0},
           "rows": [{"relaxed": "none", "feasible": True, "length_used_mm": 300.0, "cv": 0.0},
                    {"relaxed": "clearances", "feasible": True, "length_used_mm": 280.0, "cv": 0.0,
                     "delta_length_used_mm": -20.0},
                    {"relaxed": "harness", "feasible": True, "length_used_mm": 298.0, "cv": 0.0,
                     "delta_length_used_mm": -2.0}]}
    out = to_out(raw, "r")
    assert out.status == "done" and out.noise_mm == 4.0
    assert out.largest.startswith("Relaxing the clearances saves the most length") and "20.0 mm" in out.largest
    rows = [r.model_copy(update={"delta_length_mm": -3.0}) if r.family == "clearances" else r for r in out.rows]
    assert largest_sentence(rows, 4.0).startswith("No rule stands out")


def test_every_verifier_names_open_or_closed_software_with_a_licence():
    for key in verifiers.METHODS:
        v = verifiers.verifier(key)
        assert v.method and v.software, key
        for s in v.software:
            assert s.licence and isinstance(s.open_source, bool), (key, s.name)
    fit = verifiers.verifier("fit")
    assert {"FCL (python-fcl)", "Manifold (manifold3d)"} <= {s.name for s in fit.software}
    assert all(s.open_source for s in fit.software)


def test_new_operations_are_in_the_contract():
    for op in ("check_structure", "attribute_constraints", "export_package"):
        assert op in C.OPERATIONS and op in S.FUNCTIONS


def test_a_part_too_big_for_the_frame_fails_before_packing():
    """2026-11-17: a 176.5 x 98.3 x 98.3 mm camera passed every check before packing in a 6U (96 mm inside), and only
    the certifier caught it after packing. Subsystems › Size against the frame now fails it and names the 12U."""
    from types import SimpleNamespace as N

    from t2s_v4.pipeline import frame_fit_items
    cam = N(role="packed", catalog_id="simera-sense-multiscape100", part_id="simera-sense-multiscape100",
            name="Simera Sense MultiScape100", dimensions_mm=[176.5, 98.3, 98.3])
    board = N(role="packed", catalog_id="obc", part_id="obc", name="A board", dimensions_mm=[95.0, 90.0, 20.0])
    six = frame_fit_items(N(form_factor="6U", parts=[cam, board]))
    assert [i.status for i in six] == ["fail"] and "12U" in six[0].fix and six[0].checked_by is not None
    twelve = frame_fit_items(N(form_factor="12U", parts=[cam, board]))
    assert [i.status for i in twelve] == ["pass"] and twelve[0].value == 2
    assert frame_fit_items(N(form_factor="custom", parts=[cam])) == []
