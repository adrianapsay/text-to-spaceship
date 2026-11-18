"""The pool worker on tiny real instances (V3 engine imported read-only, run in this process)."""
from __future__ import annotations

import pytest
from t2s_v4 import briefs
from t2s_v4.engine import worker
from t2s_v4.engine.certify import assess
from t2s_v4.engine.parts import build_records, plan_parts


@pytest.fixture(scope="module")
def tiny(request):
    from conftest import SMALL_BRIEF
    b = briefs.load(dict(SMALL_BRIEF))[0]
    plan = plan_parts(b, "3U")
    recs = build_records(plan.parts, plan.stl)
    files = {pid: (f"parts/{pid}.stl", r.sha256) for pid, r in recs.items()}
    return b, plan, recs, files


def job(tiny, **kw):
    b, plan, recs, files = tiny
    j = dict(kind="pack", form_factor="3U", key="test:tiny", variant_id="v4-s1", records=recs, files=files,
             out_dir=None, packer="V4", seed=1, budget_evals=300, wall_limit_s=60.0, poses=None)
    j.update(kw)
    return j


def test_pack_v4_then_certify(tiny, tmp_path):
    b, plan, *_ = tiny
    res = worker.run_job(job(tiny, out_dir=str(tmp_path / "v")))
    assert res["status"] == "done", res.get("error")
    assert res["evals_used"] >= 300 and res["setup_s"] is not None and res["pack_s"] is not None
    g = res["geometry"]
    # The worker writes nothing: the parent writes certificate.json and proof.md only after the gate certifies.
    assert g["certificate"] is None and not (tmp_path / "v").exists()
    assert g["certificate_json"]["layout_id"] == "v4-s1"
    assert g["proof_md"].startswith("# Proof that layout v4-s1 fits")
    assert {p for p, _, _ in g["poses"]} == {p.part_id for p in plan.packed}
    a = assess(b, plan.parts, g, "3U")
    assert a.certified == a.gate["certified"]
    assert a.certified, [c.sentence for c in a.checks if not c.passed]


def test_pack_v1_counts_its_budget(tiny):
    res = worker.run_job(job(tiny, packer="V1", seed=2))
    assert res["status"] == "done" and res["evals_used"] >= 300


def test_wall_limit_records_timed_out(tiny):
    res = worker.run_job(job(tiny, key="test:tiny-wall", budget_evals=10 ** 9, wall_limit_s=0.5))
    assert res["status"] == "timed_out" and "wall-time limit" in res["error"]
    assert res["geometry"] is None


def test_proposed_overlap_gets_direction(tiny):
    b, plan, *_ = tiny
    a3200, celeste = (p.part_id for p in plan.packed)
    poses = [(a3200, 0, [0.0, 0.0, 0.0]), (celeste, 0, [0.0, 0.0, 2.0])]
    res = worker.run_job(job(tiny, kind="validate", variant_id="p1", poses=poses))
    assert res["status"] == "done", res.get("error")
    g = res["geometry"]
    assert not g["valid"]
    pair = g["pairs"][0]
    assert pair["level"] == "OVERLAP" and pair["gap_lb_mm"] == -1.0
    a = assess(b, plan.parts, g, "3U")
    f = next(f for f in a.failures if f.level == "OVERLAP")
    assert f.hint.direction is not None and f.hint.axis is None
    assert not a.certified


def test_proposed_outside_envelope(tiny):
    b, plan, *_ = tiny
    a3200, celeste = (p.part_id for p in plan.packed)
    poses = [(a3200, 0, [0.0, 0.0, 168.0]), (celeste, 0, [0.0, 0.0, -100.0])]
    res = worker.run_job(job(tiny, kind="validate", variant_id="p2", poses=poses))
    g = res["geometry"]
    assert g["meta"]["overflow_mm"] > 0
    a = assess(b, plan.parts, g, "3U")
    ev = next(f for f in a.failures if f.check == "engineering_violations" and f.hint and f.hint.axis == "-z")
    assert ev.measured == pytest.approx(g["meta"]["overflow_mm"], abs=1e-3)
    assert any(f.check == "layout_validated" and f.parts == [a3200] for f in a.failures)
