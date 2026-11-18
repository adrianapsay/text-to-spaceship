"""User STL parts in V4 briefs: the t2s-brief/1 user part {stl_path, mass_g, name, qty, slot?, subsystem?} end to end.

validate_brief reads the STL with V3's part loader; plan_parts packs it with its real mesh (shape "cad", source
"user", mass source "user"); build_records gives V3 the user's mass as a fixed mass; required_parts counts it;
propose_layout takes its id; get_variant, the BOM and the build log show it. Jobs run inline (T2S_V4_WORKERS=0).
"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest
from t2s_v4 import briefs
from t2s_v4 import service as S
from t2s_v4.engine.parts import build_records, plan_parts, user_part_ids
from t2s_v4.runs import RunDir

from benchmarks.brief import BRIEFS_DIR, Brief, load_brief

REPO = Path(__file__).resolve().parents[2]
BOARD = "gomspace-nanomind-a3200"
UID = "user-team-obc-board"

USER_BRIEF = {
    "format": "t2s-brief/1", "id": "test-3u-user-board", "title": "A user board and a catalog board in a 3U",
    "category": "user_parts", "difficulty": 1, "mission_summary": "A 3U test mission with our own board and an OBC.",
    "form_factor": "3U",
    "required_parts": [{"stl_path": "data/synthetic/pcb_obc.stl", "mass_g": 45, "name": "Team OBC board",
                        "slot": "obc", "subsystem": "obc"},
                       {"catalog_id": BOARD, "subsystem": "obc"},
                       {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}],
    "constraints": {"max_mass_kg": 3.0, "required_subsystems": ["obc", "structure"]},
    "expected": {"feasible": True, "reason": "Two boards in a 3U."},
}


@pytest.fixture
def user_brief() -> dict:
    return copy.deepcopy(USER_BRIEF)


@pytest.fixture
def user_run(v4_data, user_brief):
    s = S.call("start_run", {"brief": user_brief, "budget_evals": 300, "wall_limit_s": 60})
    assert "error" not in s, s
    g = S.call("get_run", {"run_id": s["run_id"]})
    assert g["status"] == "done"
    return g


# ============================================================================================ validate_brief
def test_user_part_briefs_are_runnable_now():
    for bid in ("user-parts-3u-custom-obc-board", "user-parts-6u-hex-sensor-imager",
                "custom-part-3u-printed-l-brackets", "custom-part-3u-pc104-standoffs",
                "custom-part-3u-payload-adapter-plate"):
        out = S.call("validate_brief", {"brief": f"benchmarks/briefs/{bid}.json"})
        assert out["ok"] and out["unsupported_reason"] is None, (bid, out)


def test_library_parts_stay_unsupported():
    out = S.call("validate_brief", {"brief": "benchmarks/briefs/user-parts-3u-adcs-library-rods-science-module.json"})
    assert out["ok"] and "Library parts" in out["unsupported_reason"] and "User STL" not in out["unsupported_reason"]


@pytest.mark.parametrize("change,path,words", [
    ({"stl_path": "data/synthetic/no_such_part.stl"}, "required_parts.0.stl_path", "no file"),
    ({"stl_path": "data/synthetic/fixtures/fixture_open_mesh.stl"}, "required_parts.0.stl_path", "not a closed solid"),
    ({"slot": "not-a-slot"}, "required_parts.0.slot", "not a Builder slot"),
])
def test_bad_user_parts_are_brief_errors(user_brief, change, path, words):
    user_brief["required_parts"][0].update(change)
    out, *_ = briefs.check(user_brief)
    assert not out.ok
    assert any(e.path == path and words in e.message for e in out.errors), out.errors


def test_repo_escaping_stl_path_is_refused_by_the_schema(user_brief):
    user_brief["required_parts"][0]["stl_path"] = "../outside.stl"
    out, *_ = briefs.check(user_brief)
    assert not out.ok and out.errors[0].path.startswith("required_parts.0")


# ============================================================================================ parts and records
def test_plan_packs_the_user_mesh():
    b = Brief.model_validate(USER_BRIEF)
    assert [uid for uid, _ in user_part_ids(b)] == [UID]
    plan = plan_parts(b, "3U")
    p = next(x for x in plan.parts if x.catalog_id == UID)
    assert (p.part_id, p.role, p.shape, p.source, p.category, p.mass_source) == (UID, "packed", "cad", "user", "user",
                                                                                 "user")
    assert p.mass_kg == pytest.approx(0.045) and p.name == "Team OBC board" and p.subsystem == "obc"
    assert sorted(round(v, 1) for v in p.dimensions_mm) == [1.6, 90.0, 90.0]     # the mesh's own size
    assert "IDEALIZED" not in p.labels and "user part" in p.labels
    assert plan.stl[UID] == (REPO / "data" / "synthetic" / "pcb_obc.stl").read_bytes()
    assert next(c for c in plan.choices if c.catalog_id == UID).source == "user"
    assert "Team OBC board x1 (data/synthetic/pcb_obc.stl, 45 g each)" in plan.reason
    rec = build_records(plan.parts, plan.stl)[UID]
    assert rec.mass_override_kg == pytest.approx(0.045) and rec.mass_source == "USER_MASS"
    assert rec.mass_kg == pytest.approx(0.045) and rec.tags == []


def test_qty_gives_one_unit_each():
    b = load_brief(BRIEFS_DIR / "custom-part-3u-pc104-standoffs.json")
    plan = plan_parts(b, "3U", with_geometry=False)
    uid = user_part_ids(b)[0][0]
    assert [p.part_id for p in plan.parts if p.catalog_id == uid] == [f"{uid}.{n}" for n in range(1, 5)]


# ============================================================================================ a run
def test_run_checks_and_reports_the_user_part(user_run, v4_data):
    rid = user_run["run_id"]
    rows = S.call("compare_variants", {"run_id": rid})["rows"]
    vid = rows[0]["variant_id"]
    v = S.call("get_variant", {"run_id": rid, "variant_id": vid})
    user = [p for p in v["parts"] if p["catalog_id"] == UID]
    assert len(user) == 1 and user[0]["source"] == "user" and user[0]["shape"] == "cad"
    assert UID in {pl["part_id"] for pl in v["variant"]["placements"]} | set(v["variant"]["unplaced"])
    req = next(c for c in v["variant"]["checks"] if c["check"] == "required_parts")
    assert req["passed"] and req["limit"] == 3
    bom = next(r for r in v["variant"]["bom"] if r["part_id"] == UID)
    assert bom["mass_source"] == "user" and bom["mass_kg"] == pytest.approx(0.045) and bom["vendor"] == "user-supplied"
    run = S.call("get_run", {"run_id": rid})
    assert run["status"] == "done"
    ncy = RunDir(rid).read_run().not_checked_yet
    assert any("Team OBC board" in s and "mass the user gives" in s for s in ncy)
    log = S.call("generate_build_log", {"run_id": rid})
    html = Path(log["path"]).read_text(encoding="utf-8")
    assert "User STL mesh" in html and "Team OBC board" in html
    assert "built from 2 catalog units and 1 user unit" in html and "1 user STL part" in html


def test_propose_layout_takes_the_user_part_id(user_run):
    rid = user_run["run_id"]
    # one packed part: give its pose (V3's packer needs two parts to search)
    without = S.call("propose_layout", {"run_id": rid, "parts": [{"part_id": BOARD},
                                                                  {"part_id": "isispace-vhf-uhf-antenna-1u-3u"}],
                                        "poses": [{"part_id": BOARD, "orient": 0, "position_mm": [0, 0, 0]}]})
    c = S.call("certify_layout", {"run_id": rid, "variant_id": without["variant_id"]})
    req = next(x for x in c["checks"] if x["check"] == "required_parts")
    assert not req["passed"] and UID in req["parts"]
    withit = S.call("propose_layout", {"run_id": rid, "parts": [{"part_id": UID}, {"part_id": BOARD},
                                                                 {"part_id": "isispace-vhf-uhf-antenna-1u-3u"}]})
    c = S.call("certify_layout", {"run_id": rid, "variant_id": withit["variant_id"]})
    assert next(x for x in c["checks"] if x["check"] == "required_parts")["passed"]
    extra = S.call("propose_layout", {"run_id": rid, "parts": [{"part_id": UID, "qty": 2}, {"part_id": BOARD}]})
    parts = S.call("get_variant", {"run_id": rid, "variant_id": extra["variant_id"]})["parts"]
    assert [p["source"] for p in parts if p["catalog_id"] == UID] == ["user", "proposed"]
    bad = S.call("propose_layout", {"run_id": rid, "parts": [{"part_id": "user-not-in-the-brief"}]})
    assert bad["error"]["code"] == "unknown_part" and UID in bad["error"]["valid_values"]
