"""Certification logic on hand-made certifier reports: checks, failure payloads, hints and the one gate."""
from __future__ import annotations

import copy

import pytest
from t2s_v4 import contract as C
from t2s_v4.engine.certify import assess, check_names, gate

from benchmarks.brief import Brief


def part(pid, role="packed", mass=0.1, sub="obc", cid=None):
    return C.RunPart(part_id=pid, catalog_id=cid or pid, name=f"Part {pid}", vendor="V", category="obc",
                     subsystem=sub, role=role, mass_kg=mass, mass_source="catalog S1", dimensions_mm=[10, 10, 10],
                     bbox_min_mm=[-5, -5, -5], bbox_max_mm=[5, 5, 5], shape="idealized_box",
                     labels=["IDEALIZED", "simplified shape"])


@pytest.fixture
def brief():
    return Brief.model_validate({
        "format": "t2s-brief/1", "id": "t", "title": "t", "category": "simple", "difficulty": 1,
        "mission_summary": "A test brief for certify.", "form_factor": "3U",
        "required_parts": [{"catalog_id": "a"}, {"catalog_id": "b"}],
        "constraints": {"max_mass_kg": 1.0, "com_offset_max_mm": 40.0, "min_clearance_mm": 2.0,
                        "required_subsystems": ["obc", "structure"]},
        "expected": {"feasible": True, "reason": "x"}})


@pytest.fixture
def parts():
    return [part("a"), part("b"), part("frame", role="frame", mass=0.3, sub="structure")]


def box(c, h=5.0):
    return [[c[0] - h, c[1] - h, c[2] - h], [c[0] + h, c[1] + h, c[2] + h]]


def geom(a=(0, 0, -20), b=(0, 0, 20), gap=30.0, level="G0", valid=True):
    return {
        "valid": valid, "violations": [] if valid else ["a – b: distance"],
        "containment": [{"part": "a", "ok": True, "margin_lo_mm": [30] * 3, "margin_hi_mm": [30] * 3},
                        {"part": "b", "ok": True, "margin_lo_mm": [30] * 3, "margin_hi_mm": [30] * 3}],
        "pairs": [{"a": "a", "b": "b", "level": level, "gap_lb_mm": gap, "required_mm": 2.2, "ok": gap >= 2.2,
                   "detail": ""}],
        "statics": [], "static_pairs": [], "levels": {level: 1}, "static_boxes": {},
        "feasible": True, "meta": {"overflow_mm": 0.0, "unmounted": [], "mounts": {}},
        "poses": [["a", 0, list(a)], ["b", 0, list(b)]], "unplaced": [],
        "world": {"a": box(a), "b": box(b)},
        "mass": {"a": {"mass_kg": 0.1, "com_mm": list(a)}, "b": {"mass_kg": 0.1, "com_mm": list(b)}},
        "volume_mm3": {"a": 1000.0, "b": 1000.0}, "overlap_dirs": {},
        "envelope_bounds": {"lo": [-10.0, -10.0, -25.0], "hi": [10.0, 10.0, 25.0]},
    }


def test_all_pass_is_certified_by_the_gate(brief, parts):
    a = assess(brief, parts, geom(), "3U")
    assert [c.check for c in a.checks] == check_names(brief)
    assert {C.ENGINEERING_VIOLATIONS, C.ALL_PARTS_PLACED} <= set(check_names(brief))
    assert len(set(check_names(brief))) == len(check_names(brief))
    assert a.certified and a.checks_passed == a.checks_total == 9 and not a.failures
    assert a.gate["certified"] is True and gate(brief, a.checks)["certified"] is True
    assert a.metrics.mass_kg == pytest.approx(0.5) and a.metrics.com_offset_mm == 0.0
    assert a.metrics.min_clearance_mm == 30.0 and not a.metrics.min_clearance_exact
    # fill is measured against the usable envelope (20 x 20 x 50 mm here), not the placed parts' own box
    assert a.metrics.fill_pct == pytest.approx(100 * 2000 / (20 * 20 * 50), abs=0.1)
    C.CertifyLayoutOut(certified=a.certified, checks_passed=a.checks_passed, checks_total=a.checks_total,
                       checks=a.checks, failures=a.failures)


def test_clearance_failure_has_axis_hint(brief, parts):
    g = geom(a=(0, 0, 0), b=(0, 0, 11.0), gap=1.0, valid=False)
    a = assess(brief, parts, g, "3U")
    assert not a.certified
    lv = [f for f in a.failures if f.check == C.LAYOUT_VALIDATED]
    assert lv[0].parts == ["a", "b"] and lv[0].measured == 1.0 and lv[0].limit == 2.2 and lv[0].level == "G0"
    assert lv[0].hint.axis == "+z" and lv[0].hint.mm == pytest.approx(1.2)
    mc = next(f for f in a.failures if f.check == C.MIN_CLEARANCE)
    assert mc.hint.axis == "+z" and mc.hint.mm == pytest.approx(1.0)


def test_overlap_gives_direction_only(brief, parts):
    g = geom(a=(0, 0, 0), b=(0, 0, 5.0), gap=-1.0, level="OVERLAP", valid=False)
    g["overlap_dirs"] = {"a|b": [0.0, 0.0, 1.0]}
    a = assess(brief, parts, g, "3U")
    f = next(f for f in a.failures if f.check == C.LAYOUT_VALIDATED)
    assert f.level == "OVERLAP" and f.hint.direction == [0.0, 0.0, 1.0] and f.hint.axis is None


def test_overflow_and_unmounted_are_engineering_violations(brief, parts):
    g = geom()
    g["meta"] = {"overflow_mm": 3.5, "unmounted": ["b"], "mounts": {"b": {"ok": False, "how": "no bracket fits"}}}
    g["feasible"] = False
    a = assess(brief, parts, g, "3U")
    ev = [f for f in a.failures if f.check == C.ENGINEERING_VIOLATIONS]
    assert ev[0].measured == 3.5 and ev[0].hint.axis == "-z" and ev[0].parts == ["b"]
    assert ev[1].parts == ["b"] and ev[1].measured == "no bracket fits"
    lv = next(c for c in a.checks if c.check == C.LAYOUT_VALIDATED)
    assert not lv.passed and lv.measured == "INFEASIBLE"        # geometry valid, engineering not: V3's INFEASIBLE
    assert not a.certified


def test_com_outside_cds_box(brief, parts):
    g = geom(a=(30, 0, -20), b=(30, 0, 20))
    a = assess(brief, parts, g, "3U")
    ev = next(f for f in a.failures if f.check == C.ENGINEERING_VIOLATIONS)
    assert ev.measured == 30.0 and ev.limit == 20.0 and ev.hint.axis == "-x" and ev.hint.mm == pytest.approx(10.0)
    com = next(c for c in a.checks if c.check == C.COM_OFFSET)
    assert com.passed and com.measured == 30.0      # inside the brief's 40 mm, outside the CDS box
    assert not a.certified


def test_withheld_mass_not_assessable(brief, parts):
    g = geom()
    g["mass"]["b"] = None
    a = assess(brief, parts, g, "3U")
    ev = next(f for f in a.failures if f.check == C.ENGINEERING_VIOLATIONS)
    assert ev.measured == "NOT ASSESSABLE" and ev.parts == ["b"]
    assert not next(c for c in a.checks if c.check == C.COM_OFFSET).passed


def test_mass_limit_and_missing_subsystem(brief, parts):
    heavy = copy.deepcopy(parts)
    heavy[0] = part("a", mass=0.9)
    heavy = [p for p in heavy if p.role != "frame"] + [part("frame", role="frame", mass=0.3, sub="obc")]
    a = assess(brief, heavy, geom(), "3U")
    m = next(f for f in a.failures if f.check == C.MAX_MASS)
    assert m.measured == pytest.approx(1.3) and m.limit == 1.0 and m.unit == "kg"
    s = next(f for f in a.failures if f.check == C.REQUIRED_SUBSYSTEMS)
    assert s.limit == "obc, structure" and s.measured == "obc"


def test_unplaced_part_fails_two_checks(brief, parts):
    g = geom()
    g["poses"] = g["poses"][:1]
    g["world"].pop("b")
    g["mass"].pop("b")
    g["pairs"] = []
    a = assess(brief, parts, g, "3U")
    failed = {c.check for c in a.checks if not c.passed}
    assert {C.LAYOUT_VALIDATED, C.ALL_PARTS_PLACED} <= failed and a.unplaced == ["b"]
    ap = next(f for f in a.failures if f.check == C.ALL_PARTS_PLACED)
    assert ap.parts == ["b"] and ap.measured == 1 and ap.limit == 2


def test_nothing_placed_cannot_pass_engineering(brief, parts):
    g = geom()
    for k in ("poses", "pairs", "containment"):
        g[k] = []
    g["world"], g["mass"], g["valid"] = {}, {}, False
    a = assess(brief, parts, g, "3U")
    ev = next(c for c in a.checks if c.check == C.ENGINEERING_VIOLATIONS)
    assert not ev.passed and "NOT ASSESSABLE" in ev.sentence


def test_containment_and_static_failures(brief, parts):
    g = geom(valid=False)
    g["containment"][1] = {"part": "b", "ok": False, "margin_lo_mm": [30, 30, 30], "margin_hi_mm": [-0.5, 30, 30]}
    g["statics"] = [{"a": "a", "b": "rail+x+y", "level": "G2", "gap_lb_mm": 0.7, "required_mm": 1.2, "ok": False,
                     "detail": ""}]
    g["static_boxes"] = {"rail+x+y": {"kind": "rail", "lo": [6, -5, -100], "hi": [10, 5, 100]}}
    a = assess(brief, parts, g, "3U")
    lv = [f for f in a.failures if f.check == C.LAYOUT_VALIDATED]
    st = next(f for f in lv if f.parts == ["rail+x+y", "a"])
    assert st.hint.axis == "-x" and st.hint.mm == pytest.approx(0.5)
    ct = next(f for f in lv if f.parts == ["b"])
    assert ct.measured == pytest.approx(0.7) and ct.limit == 1.2 and ct.hint.axis == "-x"


def test_plain_feedback(brief, parts):
    g = geom(a=(0, 0, 0), b=(0, 0, 11.0), gap=1.0, valid=False)
    a = assess(brief, parts, g, "3U", feedback="plain")
    assert a.failures and all(isinstance(f, C.PlainFailure) for f in a.failures)
    assert all(c.measured is None and c.limit is None for c in a.checks)
    assert {f.check for f in a.failures} == {c.check for c in a.checks if not c.passed}
    assert not a.certified


def test_missing_check_counts_as_failed_in_the_gate(brief, parts):
    a = assess(brief, parts, geom(), "3U")
    rec = gate(brief, [c for c in a.checks if c.check != C.COM_OFFSET])
    assert rec["certified"] is False
    assert any(f["check"] == C.COM_OFFSET for f in rec["failed_checks"])
