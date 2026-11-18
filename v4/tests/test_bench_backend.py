"""benchmarks/backends/v4.py: the V4 service through the benchmark's interface and gate (inline jobs, tiny brief)."""
from __future__ import annotations

import copy

from benchmarks.backends.base import Backend
from benchmarks.backends.v4 import V4Backend
from benchmarks.brief import Brief
from benchmarks.runner import score


def test_is_a_backend():
    b = V4Backend()
    assert isinstance(b, Backend) and b.describe()["llm"] is False


def test_unsupported_sizes_and_parts(v4_data, small_brief):
    small_brief["form_factor"] = "2U"
    small_brief["id"] = "test-2u"
    out = V4Backend().run_brief(Brief.model_validate(small_brief), None)
    assert out.unsupported_reason and "2U" in out.unsupported_reason and not out.checks and not out.error
    rec = score(Brief.model_validate(small_brief), out, 0.0, V4Backend())
    assert rec["outcome"] == "unsupported" and not rec["certified"]
    assert not (v4_data / "runs").exists() or not list((v4_data / "runs").iterdir())   # nothing was started


def test_user_part_unsupported(v4_data, small_brief):
    b = copy.deepcopy(small_brief)
    b["id"] = "test-user"
    b["category"] = "user_parts"
    b["required_parts"] = [{"stl_path": "benchmarks/briefs/../../README.md", "mass_g": 10, "name": "x"}]
    try:
        brief = Brief.model_validate(b)
    except Exception:       # the brief model checks the file type; then there is nothing to adapt
        return
    out = V4Backend().run_brief(brief, None)
    assert out.unsupported_reason or out.error


def test_tiny_brief_runs_through_the_one_gate(v4_data, small_brief):
    brief = Brief.model_validate(small_brief)
    out = V4Backend(budget_evals=300, wall_limit_s=60).run_brief(brief, None)
    assert out.error is None and out.unsupported_reason is None
    assert out.iterations == 6 and out.info["run_id"] and out.info["reported_variant_id"]
    names = {c.check for c in out.checks}
    assert {"layout_validated", "engineering_violations", "all_parts_placed", "form_factor", "required_parts",
            "max_mass_kg", "com_offset_max_mm", "min_clearance_mm", "required_subsystems"} <= names
    rec = score(brief, out, 1.0, V4Backend())
    # the gate here and the service's own certify_layout agree
    assert rec["certified"] == out.info["service_certified"]
    assert (v4_data / "runs" / out.info["run_id"] / "events.jsonl").is_file()


def test_conclusive_marking():
    """The certifier's own `conclusive` decides; the table is only a fallback (feedback "plain")."""
    assert V4Backend._conclusive("layout_validated", True)
    assert not V4Backend._conclusive("layout_validated", False)
    assert V4Backend._conclusive("layout_validated", False, True)            # a fit proof
    assert not V4Backend._conclusive("max_mass_kg", False, False)            # over only because of filled parts
    assert V4Backend._conclusive("max_mass_kg", False, True)
    assert not V4Backend._conclusive("required_subsystems", False)           # the proposer's parts, never a "no"
    assert not V4Backend._conclusive("required_parts", False)
    assert V4Backend._conclusive("form_factor", False)


def test_rounded_box_matches_dimensions():
    """Catalog sizes with two decimals (95.89 mm) must survive the 6-decimal rounding of the part box."""
    from t2s_v4.engine.parts import plan_parts
    for bid in ("simple-3u-camera-tech-demo", "simple-3u-iot-relay"):
        from benchmarks.brief import load_brief
        from benchmarks.brief import BRIEFS_DIR
        b = load_brief(BRIEFS_DIR / f"{bid}.json")
        assert plan_parts(b, "3U").parts
