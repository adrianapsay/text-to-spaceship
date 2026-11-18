"""Brief checks and the brief-to-parts bridge (rules proposer)."""
from __future__ import annotations

import json
from pathlib import Path

from t2s_v4 import briefs
from t2s_v4.engine.parts import build_records, default_frame, plan_parts

REPO = Path(__file__).resolve().parents[2]
RELAY = REPO / "benchmarks" / "briefs" / "simple-3u-amateur-relay.json"


def test_validate_file_hashes_its_bytes():
    out, b, data, raw = briefs.check(str(RELAY))
    assert out.ok and out.unsupported_reason is None
    assert out.brief_sha256 == briefs.sha256(RELAY.read_bytes())
    assert b.id == "simple-3u-amateur-relay" and raw == json.loads(RELAY.read_text())


def test_validate_errors_and_unsupported(small_brief):
    out, *_ = briefs.check({"format": "t2s-brief/1", "id": "Bad Id"})
    assert not out.ok and out.errors and out.brief_sha256 is None
    out, *_ = briefs.check("{not json")
    assert not out.ok and out.errors[0].path == "brief"
    out, *_ = briefs.check("no/such/brief.json")
    assert not out.ok and "No brief file" in out.errors[0].message
    small_brief["required_parts"] = [{"catalog_id": "no-such-part"}]
    out, *_ = briefs.check(small_brief)
    assert not out.ok and out.errors[0].path == "required_parts.0.catalog_id"
    small_brief["required_parts"] = [{"catalog_id": "gomspace-nanomind-a3200"}]
    small_brief["form_factor"] = "1U"
    out, *_ = briefs.check(small_brief)
    assert out.ok and "3U, 6U and 12U" in out.unsupported_reason
    small_brief["form_factor"] = "3U"
    small_brief["required_parts"] = [{"library_id": "lib-x", "qty": 1}]
    out, *_ = briefs.check(small_brief)
    assert out.ok and "Library parts" in out.unsupported_reason


def test_rules_proposer_roles_and_frame():
    b = briefs.load(str(RELAY))[0]
    plan = plan_parts(b, "3U")
    roles = {p.catalog_id: p.role for p in plan.parts}
    assert roles["isispace-vhf-uhf-antenna-1u-3u"] == "external"
    assert roles["aac-clyde-space-zaphod-3u"] == "frame"       # added: the brief names no structure
    assert plan.added_frame == "aac-clyde-space-zaphod-3u" == default_frame("3U")["id"]
    assert {p.part_id for p in plan.packed} == {"aac-clyde-space-pulsar-utrx", "gomspace-nanomind-a3200",
                                                "aac-clyde-space-optimus-40"}
    assert set(plan.stl) == {p.part_id for p in plan.packed}
    for p in plan.packed:
        assert p.shape == "idealized_box" and "IDEALIZED" in p.labels and "simplified shape" in p.labels
    pulsar = next(p for p in plan.parts if p.catalog_id == "aac-clyde-space-pulsar-utrx")
    assert sorted(pulsar.dimensions_mm) == sorted([96.0, 90.0, 16.35])
    assert "frame is not packed" in plan.reason and "zaphod-3u" in plan.reason


def test_instance_ids_and_records(small_brief):
    small_brief["required_parts"] = [{"catalog_id": "cubespace-cubewheel-cw0162", "qty": 3}]
    b = briefs.load(small_brief)[0]
    plan = plan_parts(b, "3U")
    ids = [p.part_id for p in plan.packed]
    assert ids == [f"cubespace-cubewheel-cw0162.{n}" for n in (1, 2, 3)]
    recs = build_records(plan.parts, plan.stl)
    assert set(recs) == set(ids)
    r = recs[ids[0]]
    assert r.mass_override_kg == 0.144 and r.tags == [] and r.subsystem == "adcs"
    assert abs(r.mass_kg - 0.144) < 1e-12
    p0 = plan.packed[0]
    assert [round(v, 4) for v in r.v.min(0)] == [round(v, 4) for v in p0.bbox_min_mm]


def test_never_instantiates_v3_stores(monkeypatch, small_brief):
    """The bridge must not create BuilderStore or ProjectStore (they write V3's data/)."""
    import t2s.builder.store as bs
    import t2s.service.project as pj

    def boom(*a, **k):
        raise AssertionError("a V3 store was instantiated")
    monkeypatch.setattr(bs.BuilderStore, "__init__", boom)
    monkeypatch.setattr(pj.ProjectStore, "__init__", boom)
    b = briefs.load(small_brief)[0]
    plan = plan_parts(b, "3U")
    build_records(plan.parts, plan.stl)
