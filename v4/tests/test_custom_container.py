"""Custom containers: a brief may give a plain rectangular box (`container`) in place of a CubeSat size.

Covers the brief format and its validation, packing inside the box with V3's packers, which checks run and which do
not apply, the proof that the layout is a generic container and not a CubeSat frame, and every transport (service,
REST, CLI, MCP) plus the benchmark runner and the V3 adapter.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from benchmarks import runner
from benchmarks.backends import base
from benchmarks.backends.v3 import unsupported_reason as v3_unsupported
from benchmarks.brief import BRIEFS_DIR, Brief, load_brief
from t2s_v4 import contract as C
from t2s_v4 import service as S
from t2s_v4.engine import container as CT
from t2s_v4.runs import RunDir

REPO = Path(__file__).resolve().parents[2]
UAV = "benchmarks/briefs/custom-container-uav-avionics-bay.json"
LAB = "benchmarks/briefs/custom-container-flatsat-lab-case.json"
# CubeSat claims a custom-container check must never make (naming a CubeSat rule as "not applied" is fine)
CUBESAT_WORDS = ("ENGINEERING-CONSTRAINED", "CDS box of", "inside the CDS box", "Nothing reaches past the end plate",
                 "every placed part is mounted", "walls, rails and harness channel", "CubeSat certification")

BOX_BRIEF = {
    "format": "t2s-brief/1", "id": "test-custom-two-boards", "title": "Two boards in a small box (V4 test)",
    "category": "custom_container", "difficulty": 1,
    "mission_summary": "Two small catalog boards in a plain test box.", "form_factor": "choose",
    "container": {"inner_mm": [160, 120, 60], "name": "test box"},
    "required_parts": [{"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "spacemanic-celeste"}],
    "constraints": {"max_mass_kg": 1.0, "min_clearance_mm": 2.0},
    "expected": {"feasible": True, "reason": "Two small boards in a roomy box."},
}


def box_brief(**container) -> dict:
    b = json.loads(json.dumps(BOX_BRIEF))
    b["container"].update(container)
    return b


def errors(brief: dict) -> list[tuple[str, str]]:
    out = S.call("validate_brief", {"brief": brief})
    return [(e["path"], e["message"]) for e in out["errors"]]


def run_to_end(brief, **kw) -> tuple[str, RunDir]:
    out = S.call("start_run", {"brief": brief, "budget_evals": kw.pop("budget_evals", 300), **kw})
    assert "error" not in out, out
    rid = out["run_id"]
    g = S.call("get_run", {"run_id": rid, "wait_s": 0})
    assert g["status"] == "done", g
    return rid, RunDir(rid)


# ============================================================================================ brief format
def test_example_briefs_are_valid_custom_container_briefs():
    for path in (UAV, LAB):
        b = load_brief(REPO / path)
        assert b.category == "custom_container" and b.form_factor == "choose" and b.container is not None
        assert path.endswith(f"{b.id}.json")
    assert [p.name for p in BRIEFS_DIR.glob("custom-container-*.json")] != []


@pytest.mark.parametrize("change, where, words", [
    ({"inner_mm": [300, 200]}, "container.inner_mm", "at least 3"),
    ({"inner_mm": [300, 200, 120, 5]}, "container.inner_mm", "at most 3"),
    ({"inner_mm": [9.9, 200, 120]}, "container.inner_mm.0", "greater than or equal to 10"),
    ({"inner_mm": [300, 20_000.1, 120]}, "container.inner_mm.1", "less than or equal to 20000"),
    ({"inner_mm": [300, 200, -1]}, "container.inner_mm.2", "greater than or equal to 10"),
    ({"inner_mm": [300, 200, True]}, "container.inner_mm.2", "valid number"),
    ({"inner_mm": [300, 200, "120"]}, "container.inner_mm.2", "valid number"),
    ({"wall_mm": -0.5}, "container.wall_mm", "greater than or equal to 0"),
    ({"wall_mm": 1000.5}, "container.wall_mm", "less than or equal to 1000"),
    ({"name": "   "}, "container.name", "not blank"),
    ({"com_box_mm": [81, 10, 10]}, "container", "more than half the inside size"),
    ({"com_box_mm": [0, 10, 10]}, "container.com_box_mm.0", "greater than 0"),
    ({"surprise": 1}, "container.surprise", "Extra inputs"),
])
def test_container_validation_errors(v4_data, change, where, words):
    errs = errors(box_brief(**change))
    assert any(p == where and words in m for p, m in errs), errs


@pytest.mark.parametrize("bad", [math.inf, -math.inf, math.nan])
def test_container_sides_must_be_finite(bad):
    with pytest.raises(ValidationError, match="finite"):
        Brief.model_validate(box_brief(inner_mm=[300, 200, bad]))


def test_container_goes_with_form_factor_choose_and_its_category():
    b = box_brief()
    b["form_factor"] = "3U"
    with pytest.raises(ValidationError, match="form_factor to 'choose'"):
        Brief.model_validate(b)
    b = box_brief()
    del b["container"]
    with pytest.raises(ValidationError, match="needs a container"):
        Brief.model_validate(b)
    b = box_brief()                      # any other category may carry a container too
    b["category"] = "simple"
    assert Brief.model_validate(b).container.inner_mm == [160, 120, 60]


def test_bounds_are_inclusive_and_cubesat_briefs_are_unchanged(v4_data, small_brief):
    assert errors(box_brief(inner_mm=[10, 20_000, 10], wall_mm=0)) == []
    assert Brief.model_validate(small_brief).container is None
    assert "container" not in json.loads(Brief.model_validate(small_brief).model_dump_json(exclude_none=True))


def test_a_cubesat_frame_cannot_go_in_a_custom_container(v4_data):
    b = box_brief()
    b["required_parts"].append({"catalog_id": "gomspace-nanostructure-6u"})
    errs = errors(b)
    assert any(p == "required_parts.2.catalog_id" and "CubeSat frame" in m for p, m in errs), errs


def test_validate_says_where_it_packs(v4_data, small_brief):
    out = S.call("validate_brief", {"brief": UAV})
    assert out["ok"] and "custom container, UAV avionics bay, a plain box 300 x 200 x 120 mm inside" in out["packs_in"]
    assert "not a CubeSat frame" in out["packs_in"]
    assert S.call("validate_brief", {"brief": small_brief})["packs_in"] == "a 3U CubeSat"


def test_schema_documents_the_container():
    from benchmarks.brief import schema
    s = schema()
    c = s["$defs"]["Container"]
    assert c["properties"]["inner_mm"]["items"]["minimum"] == 10.0
    assert c["properties"]["inner_mm"]["items"]["maximum"] == 20000.0
    assert "custom_container" in json.dumps(s["properties"]["category"])
    assert "form_factor" in s["required"] and "container" not in s["required"]


# ============================================================================================ packing
def test_container_model_packs_inside_the_box():
    """The box decoder with the brief's bounds: every placed part inside the inner box less the wall clearance."""
    import numpy as np
    from t2s.bench.instances import Instance
    from t2s.bench.variants import run_variant
    from t2s.collision.geom import part_geom_from_record
    from t2s.collision.validate import Validator
    from t2s_v4.engine.parts import build_records, plan_parts
    b = Brief.model_validate(box_brief())
    plan = plan_parts(b, C.CUSTOM)
    recs = build_records(plan.parts, plan.stl)
    model = CT.ContainerModel(recs, CT.job_container(b))
    setup = CT.container_setup(Instance("t", "t", 1, recs), "balanced", model)
    res = run_variant(setup, "V1", 1, 200.0)
    poses = [(p, int(o), np.asarray(t, float)) for p, o, t in res["best"].poses]
    assert len(poses) == 2 and not res["best"].unplaced
    rep = Validator({p: part_geom_from_record(r) for p, r in recs.items()}).validate(poses, model.spec())
    assert rep.valid, rep.violations
    lo, hi = model.inner
    assert list(lo) == [-80, -60, -30] and list(hi) == [80, 60, 30]
    for c in rep.containment:
        assert min(c["margin_lo_mm"] + c["margin_hi_mm"]) >= -1e-9


def test_part_gap_follows_the_brief_clearance():
    b = Brief.model_validate(box_brief())
    assert CT.job_container(b)["part_gap_mm"] == 2.2                 # the Stage 2 default when the brief asks less
    bb = box_brief()
    bb["constraints"]["min_clearance_mm"] = 7.5
    assert CT.job_container(Brief.model_validate(bb))["part_gap_mm"] == 7.5


def test_fit_helpers():
    assert CT.fits_any_orientation([90, 40, 10], [12, 100, 50])     # rotated to fit
    assert not CT.fits_any_orientation([90, 40, 10], [80, 80, 80])
    assert CT.room_mm({"inner_mm": [100, 50, 20], "wall_gap_mm": 1.2}) == pytest.approx([97.6, 47.6, 17.6])


def test_plan_for_a_custom_container_adds_no_frame_and_no_builder_fill():
    from t2s_v4.engine.parts import plan_parts
    bb = box_brief()
    bb["constraints"]["required_subsystems"] = ["obc", "power"]
    plan = plan_parts(Brief.model_validate(bb), C.CUSTOM, builder_fill=True, with_geometry=False)
    assert [p.role for p in plan.parts] == ["packed", "packed"]
    assert {p.source for p in plan.parts} == {"brief"}
    assert "custom container" in plan.reason and "Builder" in plan.reason


# ============================================================================================ a full run
@pytest.fixture
def uav_run(v4_data):
    return run_to_end(UAV)


def test_uav_bay_run_certifies_inside_the_container(uav_run):
    rid, rd = uav_run
    run = rd.read_run()
    assert run.form_factor == "custom" and run.verdict == "certified"
    env = run.envelope
    assert env.form_factor == "custom" and env.envelope_mm == [300, 200, 120]
    assert env.lo_mm == [-150, -100, -60] and env.com_box_mm == [15, 15, 60]
    assert env.container.name == "UAV avionics bay" and env.container.outer_mm == [304, 204, 124]
    assert env.container.cubesat is False and env.part_clearance_mm == 3.0
    assert not [p for p in run.parts if p.role == "frame"]
    best = rd.read_variant(run.best_variant_id)
    names = [c.check for c in best.checks]
    assert C.CONTAINER in names and C.FORM_FACTOR not in names
    assert best.checks_passed == best.checks_total == len(names)
    for pl in best.placements:                       # inside the box less the 1.2 mm wall clearance
        assert all(lo >= -v / 2 + 1.2 - 1e-6 for lo, v in zip(pl.world_min_mm, env.envelope_mm))
        assert all(hi <= v / 2 - 1.2 + 1e-6 for hi, v in zip(pl.world_max_mm, env.envelope_mm))
    assert best.metrics.min_clearance_mm >= 3.0


def test_check_applicability_and_sentences(uav_run):
    rid, rd = uav_run
    run = rd.read_run()
    best = rd.read_variant(run.best_variant_id)
    by = {c.check: c for c in best.checks}
    assert "custom container" in by[C.LAYOUT_VALIDATED].sentence
    assert "no Stage 2 frame model" in by[C.LAYOUT_VALIDATED].source
    assert "not a CubeSat frame" in by[C.CONTAINER].sentence and by[C.CONTAINER].source == "brief container"
    assert "brief's centre-of-mass box" in by[C.ENGINEERING_VIOLATIONS].sentence
    assert "container's own mass is not counted" in by[C.MAX_MASS].sentence
    for c in best.checks:
        assert not any(w in c.sentence for w in CUBESAT_WORDS), (c.check, c.sentence)
    ex = S.call("explain_check", {"run_id": rid, "variant_id": best.variant_id, "check": C.ENGINEERING_VIOLATIONS})
    assert "do not apply" in ex["rule"] and "container.com_box_mm" in ex["rule"]
    ex = S.call("explain_check", {"run_id": rid, "variant_id": best.variant_id, "check": C.CONTAINER})
    assert "not a CubeSat frame" in ex["rule"]


def test_not_checked_yet_names_what_does_not_apply(uav_run):
    _, rd = uav_run
    ncy = " ".join(rd.read_run().not_checked_yet)
    assert "not a CubeSat frame" in ncy and "The CubeSat checks do not apply and were not run" in ncy
    assert "Stage 2 frame model" in ncy and "CDS centre-of-mass box" in ncy
    assert "walls (2 mm) only set the outer size" in ncy and "fixed to the container" in ncy
    assert "Power over an orbit" not in ncy and "Launch loads" not in ncy


def test_proof_says_generic_container_never_cubesat(uav_run):
    _, rd = uav_run
    run = rd.read_run()
    vd = rd.variant_dir(run.best_variant_id)
    proof = (vd / "proof.md").read_text()
    assert "fits in a custom container" in proof and "It is not a CubeSat frame" in proof
    assert "This is not a CubeSat certification" in proof
    assert "IDEALIZED (Stage 1)" not in proof and "ENGINEERING-CONSTRAINED" not in proof
    assert "at least 3 mm from each other" in proof
    cert = json.loads((vd / "certificate.json").read_text())
    assert cert["frame"] is None and cert["stage"] == 1
    assert cert["extra"]["container"]["cubesat_rules"] == "not applied"
    assert cert["extra"]["container"]["inner_mm"] == [300, 200, 120]
    assert cert["enclosure_vertex_bounds_mm"] == {"lo": [-148.8, -98.8, -58.8], "hi": [148.8, 98.8, 58.8]}


def test_independent_checker_passes_the_custom_certificate(uav_run):
    _, rd = uav_run
    vd = rd.variant_dir(rd.read_run().best_variant_id)
    p = subprocess.run([sys.executable, str(REPO / "tools" / "check_certificate.py"), str(vd / "certificate.json"),
                        str(rd.root)], capture_output=True, text=True, timeout=300)
    assert p.returncode == 0 and "OVERALL: PASS" in p.stdout, p.stdout[-2000:] + p.stderr[-2000:]


def test_build_log_tells_a_container_story_not_a_cubesat_one(uav_run):
    rid, _ = uav_run
    out = S.call("generate_build_log", {"run_id": rid})
    page = Path(out["path"]).read_text()
    assert "in the custom container UAV avionics bay (300 x 200 x 120 mm inside), a plain box, not a CubeSat" in page
    assert "it is not a CubeSat certification" in page and "Custom container" in page
    assert "custom CubeSat" not in page and "packed in custom." not in page
    # story review merge: the status line and the latest layout never read as a CubeSat certification
    assert "a plain box, so this is not a CubeSat certification" in page
    assert "CubeSat certified" not in page and "certified CubeSat" not in page
    assert "outside the CDS box" not in page and "box is the CDS box" not in page
    assert "Container inside" in page and "rk\">Size<" not in page


def test_get_variant_carries_the_custom_envelope(uav_run):
    rid, rd = uav_run
    out = S.call("get_variant", {"run_id": rid, "variant_id": rd.read_run().best_variant_id})
    assert out["envelope"]["form_factor"] == "custom" and out["envelope"]["container"]["inner_mm"] == [300, 200, 120]


def test_generate_variants_keeps_custom_and_cubesat_apart(uav_run, small_brief):
    rid, rd = uav_run
    out = S.call("generate_variants", {"run_id": rid, "form_factor": "6U", "seeds": 1})
    assert out["error"]["code"] == "invalid_argument" and out["error"]["valid_values"] == ["custom"]
    out = S.call("generate_variants", {"run_id": rid, "form_factor": "custom", "seeds": 1, "packers": ["V1"],
                                       "budget_evals": 100})
    assert "error" not in out and out["variant_ids"] == ["v1-s1-r2"]
    v = rd.read_variant("v1-s1-r2")
    assert v.form_factor == "custom" and v.status == "done"
    assert next(c for c in v.checks if c.check == C.CONTAINER).passed
    rid2, _ = run_to_end(small_brief, budget_evals=100)
    out = S.call("generate_variants", {"run_id": rid2, "form_factor": "custom", "seeds": 1})
    assert out["error"]["code"] == "invalid_argument" and "needs a brief with a container" in out["error"]["message"]


def test_proposed_poses_are_checked_against_the_container(v4_data):
    """propose_layout poses in a 160 x 120 x 60 mm box with a 10 mm centre-of-mass box: centred poses certify, a
    pose past the wall fails containment, and poses pushed to one side fail only the brief's centre-of-mass box."""
    rid, rd = run_to_end(box_brief(com_box_mm=[10, 10, 30]))
    parts = [{"part_id": "gomspace-nanomind-a3200"}, {"part_id": "spacemanic-celeste"}]

    def propose(xa, xb):           # both boards flat (orient 0: 65 x 40 x 7 mm), 20 mm apart in z
        poses = [{"part_id": "gomspace-nanomind-a3200", "orient": 0, "position_mm": [xa, 0, -10]},
                 {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [xb, 0, 10]}]
        return rd.read_variant(S.call("propose_layout", {"run_id": rid, "parts": parts, "poses": poses})["variant_id"])

    def check(v, name):
        return next(c for c in v.checks if c.check == name)
    v = propose(0, 0)
    assert v.certified and check(v, C.ENGINEERING_VIOLATIONS).passed
    v = propose(60, 0)                       # 32.5 mm half length: reaches x = 92.5, past the 78.8 mm limit
    assert not v.certified and not check(v, C.LAYOUT_VALIDATED).passed
    f = next(f for f in v.failures if f.check == C.LAYOUT_VALIDATED and f.unit == "mm")
    assert f.parts == ["gomspace-nanomind-a3200"] and f.limit == 1.2 and f.hint.axis == "-x"
    v = propose(45.3, 44.3)                  # inside (78.8 - 1 mm), but the centre of mass is about 45 mm along x
    ev = check(v, C.ENGINEERING_VIOLATIONS)
    assert not v.certified and not ev.passed and check(v, C.CONTAINER).passed
    assert "outside the brief's centre-of-mass box of plus or minus 10 mm" in ev.sentence
    assert not any(c.check == C.ALL_PARTS_PLACED and not c.passed for c in v.checks)


def test_no_com_box_means_no_com_box_rule(v4_data):
    rid, rd = run_to_end(box_brief())
    run = rd.read_run()
    assert run.envelope.com_box_mm is None and run.verdict == "certified"
    ev = next(c for c in rd.read_variant(run.best_variant_id).checks if c.check == C.ENGINEERING_VIOLATIONS)
    assert ev.passed and "brief gives no centre-of-mass box" in ev.sentence
    assert any("No centre-of-mass box is checked" in x for x in run.not_checked_yet)


def test_a_part_too_big_for_the_box_is_a_conclusive_no(v4_data):
    b = box_brief(inner_mm=[60, 60, 60])
    b["required_parts"].append({"catalog_id": "gomspace-nanopower-bpx-100wh"})    # 93 x 86 x 41 mm
    rid, rd = run_to_end(b)
    run = rd.read_run()
    assert run.verdict == "no_certified_layout"
    assert "larger than the custom container's room" in run.verdict_reason
    v = rd.read_variant(rd.variant_ids()[0])
    placed = next(c for c in v.checks if c.check == C.ALL_PARTS_PLACED)
    assert not placed.passed and "in none of its 24 orientations" in placed.sentence
    rec = v.model_dump()
    assert rec["checks"]


def test_envelope_contract_keeps_custom_and_cubesat_apart():
    box = C.Container(inner_mm=[1, 2, 3], outer_mm=[1, 2, 3])
    base_env = dict(envelope_mm=[1, 2, 3], lo_mm=[0, 0, 0], hi_mm=[1, 1, 1])
    with pytest.raises(ValidationError, match="custom envelope carries its container"):
        C.Envelope(form_factor="custom", com_box_mm=None, **base_env)
    with pytest.raises(ValidationError, match="custom envelope carries its container"):
        C.Envelope(form_factor="3U", com_box_mm=[1, 1, 1], container=box, **base_env)
    with pytest.raises(ValidationError, match="CDS centre-of-mass box"):
        C.Envelope(form_factor="3U", com_box_mm=None, **base_env)
    assert C.Envelope(form_factor="custom", com_box_mm=None, container=box, **base_env).container.cubesat is False


# ============================================================================================ benchmark runner
def test_runner_requires_the_container_check_and_v3_says_unsupported():
    b = load_brief(REPO / UAV)
    names = runner.required_checks(b)
    assert base.CONTAINER in names and base.FORM_FACTOR not in names
    assert C.CONTAINER == base.CONTAINER
    assert "custom container" in v3_unsupported(b)
    rec = runner.score(b, base.Outcome(checks=[]), 0.0, type("B", (), {"name": "x", "version": "0", "model": ""})())
    assert rec["container_inner_mm"] == [300, 200, 120] and not rec["certified"]


# ============================================================================================ transports
def test_rest_validates_and_runs_a_container_brief(v4_data):
    from fastapi.testclient import TestClient
    from t2s_v4.api import app
    with TestClient(app) as c:
        r = c.post("/api/v4/briefs/validate", json={"brief": box_brief()})
        assert r.status_code == 200 and r.json()["ok"] and "test box" in r.json()["packs_in"]
        r = c.post("/api/v4/briefs/validate", json={"brief": box_brief(inner_mm=[1, 2, 3])})
        assert r.status_code == 200 and not r.json()["ok"]
        r = c.post("/api/v4/runs", json={"brief": box_brief(), "budget_evals": 200})
        assert r.status_code == 200, r.text
        rid = r.json()["run_id"]
        run = c.get(f"/api/v4/runs/{rid}").json()
        assert run["status"] == "done"


def test_cli_run_with_container_flag(capsys, v4_data, tmp_path, small_brief, monkeypatch):
    from t2s_v4 import cli
    monkeypatch.setenv("T2S4_CWD", str(tmp_path))
    p = tmp_path / "b.json"
    p.write_text(json.dumps(small_brief))
    rc = cli.main(["run", str(p), "--container", "200x150x80", "--container-name", "bench box",
                   "--container-wall-mm", "3", "--budget", "200", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["get_run"]["status"] == "done"
    run = json.loads((Path(out["run_dir"]) / "run.json").read_text())
    assert run["form_factor"] == "custom" and run["brief"]["container"]["inner_mm"] == [200, 150, 80]
    assert run["envelope"]["container"]["name"] == "bench box" and run["envelope"]["container"]["wall_mm"] == 3
    assert not any(p_["role"] == "frame" for p_ in run["parts"])
    vid = out["compare_variants"]["rows"][0]["variant_id"]
    assert cli.main(["variant", out["get_run"]["run_id"], vid]) == 0
    assert "custom container bench box, a plain box 200 x 150 x 80 mm inside (not a CubeSat frame)" in \
        capsys.readouterr().out


def test_cli_container_flag_errors(capsys, v4_data, tmp_path, small_brief, monkeypatch):
    from t2s_v4 import cli
    assert cli.parse_container("600x400x300") == [600, 400, 300]
    assert cli.parse_container("600 X 400 × 300") == [600, 400, 300]
    assert cli.parse_container("600,400,300") == [600, 400, 300]
    for bad in ("600x400", "axbxc", "600x400xinf"):
        with pytest.raises(ValueError, match="three inside sizes"):
            cli.parse_container(bad)
    monkeypatch.setenv("T2S4_CWD", str(tmp_path))
    p = tmp_path / "b.json"
    p.write_text(json.dumps(small_brief))
    assert cli.main(["run", str(p), "--container", "600x400"]) == 2
    assert "three inside sizes" in capsys.readouterr().err
    assert cli.main(["run", str(p), "--container", "5x400x300"]) == 2      # the brief's own range check
    assert "greater than or equal to 10" in capsys.readouterr().out
    assert cli.main(["run", str(p), "--container-name", "x"]) == 2
    assert "go with --container" in capsys.readouterr().err
    assert cli.main(["validate", str(REPO / UAV)]) == 0
    assert "custom container, UAV avionics bay" in capsys.readouterr().out


def test_mcp_tools_and_resources_mention_custom_containers(v4_data):
    from test_mcp_tools import mcp_call, tool
    from t2s_v4 import mcp_server as M
    tools = {t.name: t for t in mcp_call(lambda c: c.list_tools()).tools}
    ff = tools["generate_variants"].input_schema["properties"]["form_factor"]
    assert "custom" in json.dumps(ff)
    assert "container" in tools["start_run"].description
    assert "container" in json.dumps(tools["start_run"].input_schema["properties"]["brief"])
    assert "Custom container" in M.INSTRUCTIONS and "Never call such a layout a CubeSat certification" in M.INSTRUCTIONS
    ff_res = json.loads(M.form_factors())
    assert ff_res["custom"]["inner_mm_range"] == [10.0, 20000.0] and ff_res["custom"]["cubesat_frame"] is False
    rules = M.check_rules()
    assert C.CONTAINER in [c["check"] for c in rules["checks"]]
    assert "CDS centre-of-mass box" in rules["custom_container"]["not_applicable"]
    err, out = tool("validate_brief", {"brief": UAV})
    assert not err and out["ok"] and "custom container" in out["packs_in"]
