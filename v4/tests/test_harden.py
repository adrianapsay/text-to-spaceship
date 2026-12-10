"""Regression tests for the Phase 3b review fixes (docs/agent/evidence/phase3/v4-review.md, items 1-5, 8-15) and the
get_variant operation. The review's repro scripts (attack1.py, attack1b.py, attack3.py) are turned into tests here:
each attack that once came back certified, or as an internal error, must now be refused or fail honestly.

Jobs run inline (T2S_V4_WORKERS=0) and data goes to a temporary folder.
"""
from __future__ import annotations

import copy
import json
import math
import threading
from pathlib import Path

import pytest
from pydantic import ValidationError
from t2s_v4 import briefs
from t2s_v4 import contract as C
from t2s_v4 import service as S
from t2s_v4.engine import worker
from t2s_v4.engine.certify import assess
from t2s_v4.engine.parts import build_records, plan_parts, role_for
from t2s_v4.runs import RunDir

REPO = Path(__file__).resolve().parents[2]
BOARD = "gomspace-nanomind-a3200"
CAMERA = "simera-sense-multiscape200-dual-use"

# The reviewer's attack brief: two OBC boards are required in a 3U.
ATTACK = {
    "format": "t2s-brief/1", "id": "atk-3u-two-obc", "title": "Attack brief", "category": "simple", "difficulty": 1,
    "mission_summary": "Two OBC boards are required in a 3U.", "form_factor": "3U",
    "required_parts": [{"catalog_id": BOARD, "qty": 2}, {"catalog_id": "spacemanic-celeste"}],
    "constraints": {"max_mass_kg": 4.0, "required_subsystems": ["obc"]},
    "expected": {"feasible": True, "reason": "x"},
}


@pytest.fixture
def attack_run(v4_data):
    out = S.call("start_run", {"brief": copy.deepcopy(ATTACK), "budget_evals": 300, "wall_limit_s": 60})
    assert "error" not in out, out
    return out["run_id"]


def _errors(brief) -> list[tuple[str, str]]:
    out, *_ = briefs.check(brief)
    return [(e.path, e.message) for e in out.errors]


# ============================================================================================ 1. duplicate part ids
def test_propose_duplicate_parts_is_refused_attack1b(attack_run):
    """attack1b: [{X,1},{X,1},...] without poses used to certify 7/7 with only one X placed."""
    parts = [{"part_id": BOARD, "qty": 1}, {"part_id": BOARD, "qty": 1}, {"part_id": "spacemanic-celeste", "qty": 1}]
    out = S.call("propose_layout", {"run_id": attack_run, "parts": parts})
    assert out["error"]["code"] == "invalid_argument" and BOARD in out["error"]["message"]
    assert not [v for v in RunDir(attack_run).variant_ids() if v.startswith("p")]   # nothing was launched


def test_propose_duplicate_parts_with_poses_is_refused_attack1(attack_run):
    rd = RunDir(attack_run)
    best = S.call("compare_variants", {"run_id": attack_run})["rows"][0]["variant_id"]
    pl = {p.part_id: p for p in rd.read_variant(best).placements}
    one = next(pid for pid in pl if pid.startswith(BOARD))
    poses = [{"part_id": BOARD, "orient": pl[one].orient, "position_mm": pl[one].position_mm}]
    parts = [{"part_id": BOARD, "qty": 1}, {"part_id": BOARD, "qty": 1}, {"part_id": "spacemanic-celeste", "qty": 1}]
    out = S.call("propose_layout", {"run_id": attack_run, "parts": parts, "poses": poses})
    assert out["error"]["code"] == "invalid_argument"


def test_brief_listing_a_part_twice_is_invalid_attack1c(v4_data):
    """attack1c: the same catalog id twice passed validate_brief and start_run then failed with an internal error."""
    b = dict(copy.deepcopy(ATTACK), id="atk-3u-dup-brief",
             required_parts=[{"catalog_id": BOARD}, {"catalog_id": BOARD}, {"catalog_id": "spacemanic-celeste"}])
    errs = _errors(b)
    assert errs and errs[0][0] == "required_parts.1.catalog_id" and "qty" in errs[0][1]
    out = S.call("start_run", {"brief": b, "budget_evals": 200})
    assert out["error"]["code"] == "invalid_brief"


def test_plan_parts_merges_duplicate_entries():
    b = briefs.load(copy.deepcopy(ATTACK))[0]
    plan = plan_parts(b, "3U", entries=[(BOARD, 1, None, None), (BOARD, 1, None, None),
                                        ("spacemanic-celeste", 1, None, None)])
    assert [p.part_id for p in plan.packed] == [f"{BOARD}.1", f"{BOARD}.2", "spacemanic-celeste"]
    assert [c.qty for c in plan.choices if c.catalog_id == BOARD] == [2]


def test_part_ids_must_be_unique_everywhere():
    b = briefs.load(copy.deepcopy(ATTACK))[0]
    plan = plan_parts(b, "3U", with_geometry=False)
    dup = plan.parts + [plan.parts[0]]
    with pytest.raises(ValueError, match="unique"):
        C.check_unique_part_ids(dup)
    with pytest.raises(ValueError, match="unique"):
        assess(b, dup, {"poses": [], "world": {}}, "3U")
    base = dict(variant_id="v", run_id="r", brief_rev=1, packer="V4", seed=1, form_factor="3U", status="done",
                verdict="not_certified", certified=False, budget_evals=1)
    with pytest.raises(ValidationError):
        C.VariantRecord(**base, unplaced=["a", "a"])
    row = dict(part_id="x", name="x", qty=1, vendor="v", role="packed", mass_source="catalog")
    with pytest.raises(ValidationError):
        C.VariantRecord(**base, bom=[C.BomRow(**row), C.BomRow(**row)])


def test_all_parts_placed_counts_placed_records(attack_run):
    """all_parts_placed measured = placed packed units, never more than the placements."""
    rd = RunDir(attack_run)
    for vid in rd.variant_ids():
        v = rd.read_variant(vid)
        if v.status != "done":
            continue
        c = next(c for c in v.checks if c.check == C.ALL_PARTS_PLACED)
        assert c.measured == len(v.placements) and c.limit == 3
        assert c.passed == (len(v.placements) == 3)


# ============================================================================================ 2. slot vs category
def test_slot_cannot_unpack_a_camera_attack3(v4_data):
    """attack3: a camera with slot "solar" became external, was never packed, and the brief certified 6/6."""
    b = dict(copy.deepcopy(ATTACK), id="atk-3u-slot",
             required_parts=[{"catalog_id": BOARD, "qty": 2}, {"catalog_id": CAMERA, "slot": "solar"}],
             constraints={"required_subsystems": ["obc", "payload"]})
    errs = _errors(b)
    assert [p for p, _ in errs] == ["required_parts.1.slot"] and "payload" in errs[0][1]
    assert S.call("start_run", {"brief": b, "budget_evals": 200})["error"]["code"] == "invalid_brief"
    assert role_for("camera", "solar") == "packed"            # role_for ignores a slot that does not fit
    assert role_for("radio", "payload") == "packed" and role_for("antenna", "antenna_ttc") == "external"


def test_unknown_slot_and_wrong_subsystem_are_invalid(small_brief):
    small_brief["required_parts"] = [{"catalog_id": BOARD, "slot": "warp_drive"}]
    assert [p for p, _ in _errors(small_brief)] == ["required_parts.0.slot"]
    small_brief["required_parts"] = [{"catalog_id": "aac-clyde-space-optimus-40", "subsystem": "payload"}]
    assert [p for p, _ in _errors(small_brief)] == ["required_parts.0.subsystem"]    # a battery is not a payload
    small_brief["required_parts"] = [{"catalog_id": "aac-clyde-space-pulsar-utrx", "slot": "payload",
                                      "subsystem": "payload"}]
    assert _errors(small_brief) == []                         # a radio can be the payload


def test_every_committed_brief_still_validates():
    files = sorted((REPO / "benchmarks" / "briefs").glob("*.json")) + sorted((REPO / "v4" / "fixtures").rglob(
        "brief*.json")) + sorted((REPO / "v4" / "fixtures" / "briefs").glob("*.json"))
    for f in files:
        out, *_ = briefs.check(str(f))
        assert out.ok, (f.name, out.errors)


# ============================================================================================ 3. frame size
def test_frame_for_another_size(v4_data, small_brief):
    b12 = dict(small_brief, form_factor="12U", required_parts=small_brief["required_parts"] + [
        {"catalog_id": "aac-clyde-space-zaphod-3u"}])
    errs = _errors(b12)
    assert [p for p, _ in errs] == ["required_parts.3.catalog_id"] and "3U" in errs[0][1]
    plan = plan_parts(briefs.load(b12)[0], "12U", with_geometry=False)
    frames = [p.catalog_id for p in plan.parts if p.role == "frame"]
    assert frames and "zaphod-3u" not in frames[0] and "12u" in frames[0]
    assert "aac-clyde-space-zaphod-3u" in plan.reason
    run = S.call("start_run", {"brief": small_brief, "budget_evals": 200})
    out = S.call("propose_layout", {"run_id": run["run_id"], "parts": [{"part_id": BOARD},
                                                                       {"part_id": "aac-clyde-space-zaphod-6u"}]})
    assert out["error"]["code"] == "invalid_argument" and "aac-clyde-space-zaphod-3u" in out["error"]["valid_values"]


# ============================================================================================ 4, 5, 8. certificates
@pytest.fixture
def small_run(v4_data, small_brief):
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 300})
    assert "error" not in out, out
    return out["run_id"]


def test_certificate_and_proof_only_for_certified_variants(small_run):
    rd = RunDir(small_run)
    parts = [{"part_id": BOARD}, {"part_id": "spacemanic-celeste"}]
    p = S.call("propose_layout", {"run_id": small_run, "parts": parts, "poses": [
        {"part_id": BOARD, "orient": 0, "position_mm": [0, 0, 0]},
        {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 2]}]})   # overlapping: not certified
    n_cert = 0
    for vid in rd.variant_ids():
        v, d = rd.read_variant(vid), rd.variant_dir(vid)
        geometry = json.loads((d / "geometry.json").read_text())
        assert "certificate_json" not in geometry and "proof_md" not in geometry
        assert (d / "certificate.json").is_file() == v.certified == (d / "proof.md").is_file()
        assert (d / "failure_report.md").is_file() == (not v.certified)
        if v.certified:
            n_cert += 1
            proof = (d / "proof.md").read_text()
            assert proof.startswith(f"# V4 preface to the proof for {vid}")
            assert "Insertion order is Not checked yet" in proof and "not flight-qualified" in proof
            assert "IDEALIZED" in proof and f"all {v.checks_total} checks pass" in proof
            assert geometry["certificate"] == "certificate.json"
        else:
            report = (d / "failure_report.md").read_text()
            assert f"{v.checks_passed} of {v.checks_total} checks pass" in report and "Proof" not in report
    assert n_cert >= 1                     # the same brief and budget certify v4-s1 in test_engine_worker
    assert not rd.read_variant(p["variant_id"]).certified
    for e in rd.events():
        if e.kind == "certify.verdict":
            refs = {x.ref.rsplit("/", 1)[-1] for x in e.evidence}
            assert ("certificate.json" in refs) == e.data["certified"] == ("failure_report.md" not in refs)


def test_certify_output_names_idealized_parts(small_run, capsys):
    from t2s_v4 import cli
    rd = RunDir(small_run)
    want = [p.part_id for p in rd.read_run().parts if p.role == "packed" and p.shape == "idealized_box"]
    assert want                              # the small brief's boards have no imported CAD
    for vid in rd.variant_ids():
        out = S.call("certify_layout", {"run_id": small_run, "variant_id": vid})
        assert out["idealized_parts"] == want
        lv = next(c for c in out["checks"] if c["check"] == "layout_validated")
        if lv["passed"]:
            assert "IDEALIZED" in lv["sentence"] and "simplified shape" in lv["sentence"]
    rows = S.call("compare_variants", {"run_id": small_run})["rows"]
    assert all(r["idealized_parts"] == want for r in rows)
    assert cli.main(["certify", small_run, rows[0]["variant_id"]]) == 0
    assert "IDEALIZED boxes" in capsys.readouterr().out
    assert cli.main(["compare", small_run]) == 0
    assert "IDEALIZED boxes" in capsys.readouterr().out


def test_variant_ids_are_claimed_once(small_run):
    from t2s_v4.service import core
    rd = RunDir(small_run)
    rd.variant_dir("p1").mkdir(parents=True)          # another process got p1 first (folder, no variant.json yet)
    got: list[str] = []

    def claim():
        got.append(core._claim_variant_id(rd, (f"p{n}" for n in core._count(1))))
    threads = [threading.Thread(target=claim) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(set(got)) == 8 and "p1" not in got
    parts = [{"part_id": BOARD}, {"part_id": "spacemanic-celeste"}]
    out = S.call("propose_layout", {"run_id": small_run, "parts": parts,
                                    "poses": [{"part_id": BOARD, "orient": 0, "position_mm": [0, 0, -100]},
                                              {"part_id": "spacemanic-celeste", "orient": 0,
                                               "position_mm": [0, 0, 60]}]})
    assert out["variant_id"] not in got and out["variant_id"] != "p1"


# ============================================================================================ 9, 10. arguments
def test_non_finite_and_far_poses_are_invalid_arguments(small_run):
    """attack1: a NaN pose ended as 'internal error: TypeError'; now it is refused before anything runs."""
    parts = [{"part_id": BOARD}, {"part_id": "spacemanic-celeste"}]
    for bad in (float("nan"), float("inf"), -float("inf"), 1e6):
        poses = [{"part_id": BOARD, "orient": 0, "position_mm": [bad, 0, 0]},
                 {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 60]}]
        out = S.call("propose_layout", {"run_id": small_run, "parts": parts, "poses": poses})
        assert out["error"]["code"] == "invalid_argument", (bad, out)
        assert "position_mm" in out["error"]["message"]
    with pytest.raises(ValidationError):
        C.Pose(part_id="x", orient=0, position_mm=[0, 0, math.nan])
    assert C.Pose(part_id="x", orient=0, position_mm=[0, 0, -C.POSITION_LIMIT_MM]).position_mm[2] == -10_000
    with pytest.raises(ValidationError):          # half the largest custom container side (20 m), then refused
        C.Pose(part_id="x", orient=0, position_mm=[0, 0, -C.POSITION_LIMIT_MM - 1])


def test_run_limits_have_upper_bounds(v4_data, small_brief):
    assert S.call("start_run", {"brief": small_brief, "budget_evals": 50_001})["error"]["code"] == "invalid_argument"
    assert S.call("start_run", {"brief": small_brief, "wall_limit_s": 601})["error"]["code"] == "invalid_argument"
    out = S.call("generate_variants", {"run_id": "run-x", "form_factor": "6U", "budget_evals": 10 ** 9})
    assert out["error"]["code"] == "invalid_argument"
    with pytest.raises(ValidationError):
        C.StartRunIn(brief={}, wall_limit_s=3600)


# ============================================================================================ 11. unpublished sizes
def test_external_part_without_size_is_supported(v4_data, small_brief):
    small_brief["required_parts"] = small_brief["required_parts"] + [{"catalog_id": "endurosat-uhf-antenna-2u"}]
    out, *_ = briefs.check(small_brief)
    assert out.ok and out.unsupported_reason is None
    small_brief["required_parts"].append({"catalog_id": "endurosat-uhf-transceiver-ii"})   # packed, no size
    out, *_ = briefs.check(small_brief)
    assert "endurosat-uhf-transceiver-ii" in out.unsupported_reason
    assert "endurosat-uhf-antenna-2u" not in out.unsupported_reason


# ============================================================================================ 12. CLI readouts
def test_cli_com_hint_and_failed_readout():
    from t2s_v4.cli import _checks_text, _hint_text, _rows_text
    com = {"check": "com_offset_max_mm", "parts": ["a", "b"], "hint": {"axis": "-z", "mm": 5.12}}
    assert _hint_text(com).startswith("To fix it, shift the centre of mass of the packed parts 5.12 mm along -z")
    eng = {"check": "engineering_violations", "parts": ["a", "b", "c"], "hint": {"axis": "+x", "mm": 1.0}}
    assert "centre of mass of the packed parts" in _hint_text(eng)
    over = {"check": "engineering_violations", "parts": ["top"], "hint": {"axis": "-z", "mm": 2.0}}
    assert _hint_text(over) == "To fix it, move top 2.0 mm along -z."
    pair = {"check": "layout_validated", "parts": ["a", "b"], "hint": {"axis": "+y", "mm": 0.4}}
    assert _hint_text(pair) == "To fix it, move b 0.4 mm along +y."
    assert "0 of 0" not in _checks_text(0, 0, "timed_out") and "timed out" in _checks_text(0, 0, "timed_out")
    row = {"variant_id": "v1-s1", "certified": False, "status": "failed", "checks_passed": 0, "checks_total": 0}
    assert "0 of 0" not in _rows_text([row])[0]


# ============================================================================================ 13. slot carry-over
def test_propose_keeps_the_briefs_subsystem(v4_data, small_brief):
    radio = "aac-clyde-space-pulsar-utrx"
    small_brief["required_parts"] = small_brief["required_parts"] + [
        {"catalog_id": radio, "slot": "payload", "subsystem": "payload"}]
    small_brief["constraints"]["required_subsystems"] = ["obc", "payload"]
    rid = S.call("start_run", {"brief": small_brief, "budget_evals": 200})["run_id"]
    out = S.call("propose_layout", {"run_id": rid, "parts": [{"part_id": BOARD}, {"part_id": radio}], "poses": [
        {"part_id": BOARD, "orient": 0, "position_mm": [0, 0, -100]},
        {"part_id": radio, "orient": 0, "position_mm": [0, 0, 60]}]})
    rd = RunDir(rid)
    parts = {p["catalog_id"]: p for p in rd.read_json(f"variants/{out['variant_id']}/parts.json")}
    assert parts[radio]["subsystem"] == "payload" and parts[radio]["role"] == "packed"
    v = rd.read_variant(out["variant_id"])
    rs = next(c for c in v.checks if c.check == "required_subsystems")
    assert rs.passed, rs.sentence


# ============================================================================================ 14. mass withheld
def test_part_without_mass_is_not_assessable():
    from conftest import SMALL_BRIEF
    b = briefs.load(dict(SMALL_BRIEF))[0]
    plan = plan_parts(b, "3U")
    recs = build_records(plan.parts, plan.stl)
    files = {pid: (f"parts/{pid}.stl", r.sha256) for pid, r in recs.items()}
    a3200, celeste = (p.part_id for p in plan.packed)
    res = worker.run_job(dict(kind="validate", form_factor="3U", key="test:nomass", variant_id="p1", records=recs,
                              files=files, out_dir=None, poses=[(a3200, 0, [0.0, 0.0, -100.0]),
                                                                (celeste, 0, [0.0, 0.0, 60.0])]))
    assert res["status"] == "done", res.get("error")
    parts = [p.model_copy(update={"mass_kg": None}) if p.part_id == celeste else p for p in plan.parts]
    a = assess(b, parts, res["geometry"], "3U")
    na = [f for f in a.failures if f.check == "engineering_violations" and f.measured == "NOT ASSESSABLE"]
    assert na and na[0].parts == [celeste]
    assert a.metrics.com_mm is None and not a.certified
    com = next(c for c in a.checks if c.check == "com_offset_max_mm")
    assert not com.passed and com.measured is None


# ============================================================================================ 15. brief paths
def test_brief_paths_stay_inside_the_repo(v4_data, tmp_path, monkeypatch, small_brief):
    monkeypatch.delenv("T2S4_CWD", raising=False)
    for bad in ("/etc/passwd", "/etc/hosts", "../../../../../../etc/hosts", "README.md", "v4/README.md"):
        out = S.call("validate_brief", {"brief": bad})
        assert out["ok"] is False and "inside the repository" in out["errors"][0]["message"], bad
    outside = tmp_path / "outside" / "b.json"
    outside.parent.mkdir()
    outside.write_text(json.dumps(small_brief))
    assert S.call("validate_brief", {"brief": str(outside)})["ok"] is False
    assert S.call("validate_brief", {"brief": "benchmarks/briefs/simple-3u-amateur-relay.json"})["ok"] is True
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    (allowed / "mine.json").write_text(json.dumps(small_brief))
    (allowed / "link.json").symlink_to(outside)
    monkeypatch.setenv("T2S4_CWD", str(allowed))
    assert S.call("validate_brief", {"brief": "mine.json"})["ok"] is True
    assert S.call("validate_brief", {"brief": str(allowed / "mine.json")})["ok"] is True
    assert S.call("validate_brief", {"brief": "link.json"})["ok"] is False      # a link that leaves the folder


# ============================================================================================ get_variant
def test_get_variant_shape(small_run):
    rd = RunDir(small_run)
    out = S.call("get_variant", {"run_id": small_run, "variant_id": "v4-s1"})
    assert set(out) == {"run_id", "brief_rev", "stale", "variant", "parts", "envelope", "labels", "hardware"}
    g = C.GetVariantOut.model_validate(out)
    assert g.variant == rd.read_variant("v4-s1") and g.stale is False and g.brief_rev == 1
    assert g.envelope.envelope_mm == [100.0, 100.0, 340.5] and g.envelope.lo_mm == [-50.0, -50.0, -170.25]
    assert [p.part_id for p in g.parts] == [p["part_id"] for p in rd.read_json("variants/v4-s1/parts.json")]
    by = {p.part_id: p for p in g.parts}
    for pl in g.variant.placements:
        p = by[pl.part_id]
        assert p.role == "packed"
        size = sorted(round(b - a, 3) for a, b in zip(pl.world_min_mm, pl.world_max_mm))
        assert size == sorted(round(d, 3) for d in p.dimensions_mm)     # the world box is the rotated part box
    assert all(lbl in g.labels for lbl in C.HONESTY_LABELS)
    assert g.variant.pairs and g.variant.levels and g.variant.checks and g.variant.metrics
    # read-only: no new file, no new event
    before = (rd.last_seq(), sorted(p.name for p in rd.variant_dir("v4-s1").iterdir()))
    S.call("get_variant", {"run_id": small_run, "variant_id": "v4-s1"})
    assert before == (rd.last_seq(), sorted(p.name for p in rd.variant_dir("v4-s1").iterdir()))
    e = S.call("get_variant", {"run_id": small_run, "variant_id": "nope"})
    assert e["error"]["code"] == "unknown_variant"
    assert S.call("get_variant", {"run_id": "run-nope", "variant_id": "v4-s1"})["error"]["code"] == "unknown_run"


def test_get_variant_other_size_uses_its_envelope_and_frame(small_run):
    S.call("generate_variants", {"run_id": small_run, "form_factor": "6U", "seeds": 1, "packers": ["V4"],
                                 "budget_evals": 200})
    g = C.GetVariantOut.model_validate(S.call("get_variant", {"run_id": small_run, "variant_id": "v4-s1-6u"}))
    assert g.envelope.form_factor == "6U" == g.variant.form_factor
    assert any(p.role == "frame" and p.catalog_id.endswith("6u") for p in g.parts)
