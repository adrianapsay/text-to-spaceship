"""Phase 3b fixes, part 2: the Builder fill and review fixes 6, 7, 16, 17 and 18 (docs/agent/evidence/phase3/v4-review.md)."""
from __future__ import annotations

import copy

import pytest

from benchmarks.backends.base import CheckResult, Outcome
from benchmarks.brief import BRIEFS_DIR, Brief, load_brief
from benchmarks.runner import score, summary_markdown
from t2s_v4 import contract as C
from t2s_v4 import service as S
from t2s_v4.engine.certify import fit_proof, mass_floor
from t2s_v4.engine.parts import plan_parts


def _brief(bid: str) -> Brief:
    return load_brief(BRIEFS_DIR / f"{bid}.json")


# ============================================================================================ Builder fill
def test_fill_adds_only_missing_required_subsystems():
    b = _brief("tight-fit-3u-battery-bank-relay")        # requires obc, names no OBC
    plan = plan_parts(b, "3U", with_geometry=False, builder_fill=True)
    by = {c.catalog_id: c for c in plan.choices}
    assert by["gomspace-nanomind-a3200"].source == "builder" and by["gomspace-nanomind-a3200"].subsystem == "obc"
    assert "requires obc and names no part for it" in by["gomspace-nanomind-a3200"].reason
    assert by["aac-clyde-space-zaphod-3u"].source == "builder" and by["aac-clyde-space-zaphod-3u"].role == "frame"
    assert all(by[p.catalog_id].source == "brief" for p in b.required_parts)
    # nothing for subsystems the brief already covers (comms, power) or does not require (adcs, gnss)
    assert {c.catalog_id for c in plan.choices if c.source == "builder"} == {"gomspace-nanomind-a3200",
                                                                             "aac-clyde-space-zaphod-3u"}
    assert "V3's Builder picks for obc" in plan.reason
    assert all("filled by V3's Builder" in p.labels for p in plan.parts if p.source == "builder")


def test_fill_leaves_out_a_pick_without_a_published_size():
    b = _brief("tight-fit-3u-wide-swath-imager")         # requires adcs and obc, names neither
    plan = plan_parts(b, "3U", with_geometry=False, builder_fill=True)
    filled = {c.catalog_id: c for c in plan.choices if c.source == "builder"}
    assert "cubespace-magnetorquer-cr0004-g2" not in filled
    assert any("CR0004" in s and "no full size" in s for s in plan.left_out)
    assert filled["rocket-lab-rw-0-01"].subsystem == "adcs" and filled["rocket-lab-rw-0-01"].qty == 3
    assert "gomspace-nanomind-a3200" in filled
    assert not plan.missing and "no full size" in plan.reason
    assert {"payload", "adcs", "power", "comms", "obc", "structure"} <= {p.subsystem for p in plan.parts}


def test_no_fill_without_the_flag_and_for_proposals():
    b = _brief("tight-fit-3u-battery-bank-relay")
    plan = plan_parts(b, "3U", with_geometry=False)
    assert {c.source for c in plan.choices} == {"brief", "default"}
    assert "obc" not in {p.subsystem for p in plan.parts}


def test_parts_chosen_event_says_where_each_part_came_from(v4_data, small_brief):
    b = copy.deepcopy(small_brief)
    b["constraints"]["required_subsystems"] = ["obc", "power", "structure"]
    run = S.call("start_run", {"brief": b, "budget_evals": 300, "wall_limit_s": 60})
    ev = [e for e in S.call("get_run", {"run_id": run["run_id"]})["events"] if e["kind"] == "parts.chosen"][0]
    parts = ev["data"]["parts"]
    assert {p["source"] for p in parts if p["catalog_id"] in {"gomspace-nanomind-a3200", "spacemanic-celeste"}} \
        == {"brief"}
    builder = [p for p in parts if p["source"] == "builder"]
    assert any(p["subsystem"] == "power" for p in builder) and all(p["reason"] for p in builder)
    assert "V3's Builder" in ev["data"]["reason"]
    rec = S.call("get_variant", {"run_id": run["run_id"], "variant_id": "v4-s1"})
    assert {p["source"] for p in rec["parts"]} >= {"brief", "builder"}


# ============================================================================================ fix 6
def test_rank_puts_checks_before_fill():
    def row(vid, passed, fill):
        return C.CompareRow(variant_id=vid, certified=False, checks_passed=passed, checks_total=8, fill_pct=fill,
                            packer="V4", status="done", verdict="not_certified")
    rows = sorted([row("v1-s1", 4, 100.0), row("v4-s1", 6, 20.0), row("v4-s2", 6, 30.0)], key=C.rank_key)
    assert [r.variant_id for r in rows] == ["v4-s2", "v4-s1", "v1-s1"]


def test_fill_is_against_the_usable_envelope(small_run_parity):
    rid = small_run_parity
    v = S.call("get_variant", {"run_id": rid, "variant_id": "v4-s1"})
    var, env = v["variant"], v["envelope"]
    vol = sum(p["dimensions_mm"][0] * p["dimensions_mm"][1] * p["dimensions_mm"][2] for p in v["parts"]
              if p["role"] == "packed" and p["part_id"] in {pl["part_id"] for pl in var["placements"]})
    room = 1.0
    for k in range(3):              # inside the 2 mm walls and their 1.2 mm clearance
        room *= env["envelope_mm"][k] - 2 * 2.0 - 2 * 1.2
    assert var["metrics"]["fill_pct"] == pytest.approx(100 * vol / room, abs=0.1)


# ============================================================================================ fix 7
@pytest.fixture
def small_run_parity(v4_data, small_brief):
    return S.call("start_run", {"brief": small_brief, "budget_evals": 300, "wall_limit_s": 60})["run_id"]


def test_proposing_a_packer_layout_reproduces_it(small_run_parity):
    rid = small_run_parity
    for vid in ("v4-s1", "v1-s1"):
        v = S.call("get_variant", {"run_id": rid, "variant_id": vid})
        var = v["variant"]
        if var["status"] != "done" or not var["placements"]:
            continue
        qty: dict[str, int] = {}
        for p in v["parts"]:
            if p["role"] == "packed":
                qty[p["catalog_id"]] = qty.get(p["catalog_id"], 0) + 1
        poses = [{k: pl[k] for k in ("part_id", "orient", "position_mm")} for pl in var["placements"]]
        out = S.call("propose_layout", {"run_id": rid, "parts": [{"part_id": c, "qty": q} for c, q in qty.items()],
                                        "poses": poses})
        w = S.call("get_variant", {"run_id": rid, "variant_id": out["variant_id"]})["variant"]
        packed_checks = {c["check"]: c["passed"] for c in var["checks"]}
        again = {c["check"]: c["passed"] for c in w["checks"]}
        for name in (C.LAYOUT_VALIDATED, C.ENGINEERING_VIOLATIONS, C.ALL_PARTS_PLACED):
            assert again[name] == packed_checks[name], (vid, name, w["violations"])
        assert not [x for x in w["violations"] if "cannot be mounted" in x] or \
            [x for x in var["violations"] if "cannot be mounted" in x]


def test_placements_differ_from_bare_part_representatives(small_run_parity):
    """The stored orientation is the decoded one: for boxes, several orientations give the same shape, and the
    packer's choice among them (which side faces the bracket) is kept, not collapsed to the representative."""
    from t2s.parts.build import orient_equivalence
    from t2s_v4 import paths
    from t2s_v4.engine.parts import build_records
    rid = small_run_parity
    differs = 0
    for vid in ("v4-s1", "v4-s2", "v4-s3", "v1-s1"):
        v = S.call("get_variant", {"run_id": rid, "variant_id": vid})
        if v["variant"]["status"] != "done":
            continue
        plan = plan_parts(Brief.model_validate_json((paths.runs_dir() / rid / "brief.json").read_text()), "3U")
        recs = build_records(plan.parts, plan.stl)
        for pl in v["variant"]["placements"]:
            rep = orient_equivalence(recs[pl["part_id"]].v)[pl["orient"]]
            differs += rep != pl["orient"]
    assert differs > 0


# ============================================================================================ fix 16
def test_benchmark_reports_the_best_variant():
    from benchmarks.backends.v4 import V4Backend
    rows = [dict(variant_id="v1-s1", status="done", certified=False, checks_passed=4, fill_pct=100.0),
            dict(variant_id="v4-s1", status="done", certified=False, checks_passed=6, fill_pct=20.0),
            dict(variant_id="v4-s2", status="timed_out", certified=False, checks_passed=0, fill_pct=None),
            dict(variant_id="v4-s3", status="done", certified=False, checks_passed=6, fill_pct=25.0)]
    assert V4Backend.best_row(rows)["variant_id"] == "v4-s3"
    rows.append(dict(variant_id="v1-s2", status="done", certified=True, checks_passed=8, fill_pct=10.0))
    assert V4Backend.best_row(rows)["variant_id"] == "v1-s2"
    assert V4Backend.best_row([rows[2]]) is None


# ============================================================================================ fix 17
def test_inconclusive_failures_say_why_in_the_summary():
    from benchmarks.backends.v4 import V4Backend
    b = _brief("simple-3u-amateur-relay")
    out = Outcome(checks=[CheckResult("layout_validated", False, "REJECTED", conclusive=False,
                                      inconclusive_reason="search found none"),
                          CheckResult("form_factor", True, "ok")], iterations=1)
    rec = score(b, out, 1.0, V4Backend())
    lv = next(f for f in rec["failed_checks"] if f["check"] == "layout_validated")
    assert lv["conclusive"] is False and lv["inconclusive_reason"] == "search found none"
    doc = {"config": "t", "date": "d", "records": [rec], "headline": __import__("benchmarks.runner").runner.headline(
        [rec]), "backend": {"name": "v4", "version": "x", "model": "none"}}
    md = summary_markdown(doc)
    assert "layout_validated (inconclusive: search found none)" in md
    assert "(not checked)" not in md
    # a required check the backend never reported says so
    assert "(inconclusive: not checked by the backend)" in md


# ============================================================================================ fix 18
def test_fit_proof_and_mass_floor_make_infeasible_briefs_a_conclusive_no():
    two = plan_parts(_brief("infeasible-3u-two-multiscape100"), "3U", with_geometry=False, builder_fill=True)
    assert "in none of its 24 orientations" in fit_proof(two.parts, "3U")
    cap = _brief("infeasible-3u-mass-cap-1kg")
    plan = plan_parts(cap, "3U", with_geometry=False, builder_fill=True)
    assert mass_floor(plan.parts, "3U") > cap.constraints.max_mass_kg      # the camera alone is 1.26 kg
    ok = plan_parts(_brief("simple-3u-amateur-relay"), "3U", with_geometry=False, builder_fill=True)
    assert fit_proof(ok.parts, "3U") is None
    assert mass_floor(ok.parts, "3U") < 4.0
    # filled parts never count toward a proof: only the brief's own parts must be packed by every design
    big = [p.model_copy(update={"source": "builder"}) for p in two.parts]
    assert fit_proof(big, "3U") is None


def test_volume_proof():
    p = C.RunPart(part_id="x", catalog_id="x", name="Block", vendor="v", category="payload", role="packed",
                  mass_kg=1.0, mass_source="test", dimensions_mm=[75.0, 75.0, 300.0], bbox_min_mm=[-37.5, -37.5, -150],
                  bbox_max_mm=[37.5, 37.5, 150], shape="idealized_box", labels=["IDEALIZED"])
    q = p.model_copy(update={"part_id": "y"})
    assert fit_proof([p], "3U") is None          # 1.69 L stands in the 93.6 x 93.6 x 334.1 mm room (2.93 L)
    assert "cm3" in fit_proof([p, q], "3U")      # 3.38 L cannot


def test_subsystems_and_parts_failures_are_never_a_no(v4_data, small_brief):
    from t2s_v4.engine.certify import assess
    b = Brief.model_validate({**small_brief, "constraints": {**small_brief["constraints"],
                                                             "required_subsystems": ["obc", "propulsion"]}})
    plan = plan_parts(b, "3U", with_geometry=False)
    a = assess(b, plan.parts, {"poses": [], "world": {}, "unplaced": [], "meta": {}}, "3U")
    by = {c.check: c for c in a.checks}
    assert by[C.REQUIRED_SUBSYSTEMS].passed is False and by[C.REQUIRED_SUBSYSTEMS].conclusive is False
    assert by[C.LAYOUT_VALIDATED].conclusive is False            # nothing placed is a "not found"
    assert by[C.FORM_FACTOR].passed and by[C.FORM_FACTOR].conclusive is None
