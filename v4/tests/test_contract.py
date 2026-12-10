"""The V4 contract models, and the run-sample fixture loaded through them."""
from __future__ import annotations

import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError
from t2s_v4 import contract as C

REPO = Path(__file__).resolve().parents[2]
FIX = REPO / "v4" / "fixtures" / "run-sample"
CATALOG = REPO / "backend" / "src" / "t2s" / "builder" / "catalog" / "data"


# ============================================================================================ fixture loading
@pytest.fixture(scope="module")
def run() -> C.RunRecord:
    return C.RunRecord.model_validate_json((FIX / "run.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def events() -> list[C.Event]:
    lines = (FIX / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [C.Event.model_validate_json(line) for line in lines if line.strip()]


@pytest.fixture(scope="module")
def variants() -> list[C.VariantRecord]:
    return [C.VariantRecord.model_validate(v) for v in json.loads((FIX / "variants.json").read_text("utf-8"))]


@pytest.fixture(scope="module")
def compare() -> C.CompareVariantsOut:
    return C.CompareVariantsOut.model_validate_json((FIX / "compare.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def catalog() -> dict[str, dict]:
    out = {}
    for f in sorted(CATALOG.glob("*.json")):
        for c in json.loads(f.read_text(encoding="utf-8")):
            out[c["id"]] = c
    return out


def test_run_record(run, catalog):
    from benchmarks.brief import Brief
    raw = (FIX / "brief.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == run.brief_sha256
    assert json.loads(raw) == run.brief
    brief = Brief.model_validate(run.brief)
    assert brief.form_factor == run.form_factor == "3U"
    assert run.envelope.envelope_mm == [100.0, 100.0, 340.5]
    assert run.envelope.lo_mm == [-50.0, -50.0, -170.25] and run.envelope.hi_mm == [50.0, 50.0, 170.25]
    assert run.verdict == "certified" and run.best_variant_id
    for label in C.HONESTY_LABELS:
        assert label in run.labels
    assert all(item in run.not_checked_yet for item in C.NOT_CHECKED_YET_BASE)
    # every part is a real catalog part with its catalog dims and mass
    want = {(rp.catalog_id, rp.qty) for rp in brief.required_parts}
    have = {}
    for p in run.parts:
        c = catalog[p.catalog_id]
        d = c["dimensions_mm"]
        assert p.dimensions_mm == [d["x"], d["y"], d["z"]]
        assert p.mass_kg == c["mass_kg"]["value"]
        have[p.catalog_id] = have.get(p.catalog_id, 0) + 1
    assert set(have.items()) == want
    assert {p.role for p in run.parts} == {"packed", "external", "frame"}


def test_events(run, events, variants):
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    assert all(e.run_id == run.run_id and e.brief_rev == run.brief_rev for e in events)
    assert all(a.ts <= b.ts for a, b in itertools.pairwise(events))
    for e in events:
        assert e.summary == C.event_summary(e.kind, e.data, e.variant_id)
        e.typed_data()
    kinds = {e.kind for e in events}
    assert {"brief.validated", "parts.chosen", "variant.packed", "check.result", "certify.verdict",
            "output.made", "note"} <= kinds
    by_id = {v.variant_id: v for v in variants}
    verdicts = [e for e in events if e.kind == "certify.verdict"]
    assert {e.variant_id for e in verdicts} == set(by_id)
    for e in verdicts:
        d = e.typed_data()
        v = by_id[e.variant_id]
        assert (d.certified, d.checks_passed, d.checks_total) == (v.certified, v.checks_passed, v.checks_total)


def test_variants(run, variants):
    assert sorted((v.packer, v.seed) for v in variants) == [(p, s) for p in ("V1", "V4") for s in (1, 2, 3)]
    assert any(v.certified for v in variants) and any(not v.certified for v in variants)
    packed = {p.part_id: p for p in run.parts if p.role == "packed"}
    lo, hi = np.array(run.envelope.lo_mm), np.array(run.envelope.hi_mm)
    from t2s.core.rotations import ROTATIONS
    for v in variants:
        assert v.run_id == run.run_id and v.form_factor == run.form_factor
        assert {pl.part_id for pl in v.placements} | set(v.unplaced) == set(packed)
        for pl in v.placements:
            part = packed[pl.part_id]
            r = ROTATIONS[pl.orient]
            corners = np.array([[x, y, z] for x in (part.bbox_min_mm[0], part.bbox_max_mm[0])
                                for y in (part.bbox_min_mm[1], part.bbox_max_mm[1])
                                for z in (part.bbox_min_mm[2], part.bbox_max_mm[2])]) @ r.T + pl.position_mm
            assert np.allclose(corners.min(0), pl.world_min_mm, atol=1e-3)
            assert np.allclose(corners.max(0), pl.world_max_mm, atol=1e-3)
            if v.certified:
                assert np.all(np.array(pl.world_min_mm) >= lo) and np.all(np.array(pl.world_max_mm) <= hi)
        # M = required_checks(brief) + engineering_violations + all_parts_placed, every failed check explained
        failed = {c.check for c in v.checks if not c.passed}
        assert failed == {f.check for f in v.failures}
        assert all(isinstance(f, C.Failure) for f in v.failures)
        if v.certified:
            assert v.metrics.min_clearance_mm >= run.envelope.part_clearance_mm
        # BOM: one row per catalog part, masses add up to the variant's total
        assert {b.part_id for b in v.bom} == {p.catalog_id for p in run.parts}
        assert sum(b.line_mass_kg for b in v.bom) == pytest.approx(v.metrics.mass_kg, abs=1e-6)
    shapes = {(f.check, f.unit) for v in variants for f in v.failures}
    assert ("layout_validated", "mm") in shapes and ("com_offset_max_mm", "mm") in shapes


def test_one_gate_parity(run, variants):
    """certified in the fixture is what benchmarks.runner.score() says for the same checks (spec section 4)."""
    from benchmarks.backends.base import CheckResult, Outcome
    from benchmarks.brief import Brief
    from benchmarks.runner import required_checks, score

    class _Backend:
        name, version, model = "v4-fixture", "0", ""

    brief = Brief.model_validate(run.brief)
    m = required_checks(brief)
    m += [n for n in (C.ENGINEERING_VIOLATIONS, C.ALL_PARTS_PLACED) if n not in m]
    for v in variants:
        assert sorted(c.check for c in v.checks) == sorted(m)   # the runner now lists the order itself
        out = Outcome(checks=[CheckResult(c.check, c.passed, c.sentence, c.measured, c.limit) for c in v.checks])
        assert score(brief, out, 1.0, _Backend())["certified"] is v.certified


def test_compare(run, variants, compare):
    assert compare.run_id == run.run_id
    assert [r.variant_id for r in compare.rows] == [r.variant_id for r in sorted(compare.rows, key=C.rank_key)]
    assert compare.rows[0].variant_id == run.best_variant_id
    by_id = {v.variant_id: v for v in variants}
    for r in compare.rows:
        v = by_id[r.variant_id]
        assert (r.certified, r.checks_passed, r.fill_pct, r.verdict) == (v.certified, v.checks_passed,
                                                                          v.metrics.fill_pct, v.verdict)


# ============================================================================================ model rules
def test_check_names_match_benchmark():
    from benchmarks.backends import base
    for name in ("LAYOUT_VALIDATED", "FORM_FACTOR", "REQUIRED_PARTS", "REQUIRED_SUBSYSTEMS", "MAX_MASS",
                 "COM_OFFSET", "MIN_CLEARANCE", "ENGINEERING_VIOLATIONS", "ALL_PARTS_PLACED"):
        assert getattr(C, name) == getattr(base, name)


def test_operations_registry_and_schemas():
    assert set(C.OPERATIONS) == {"validate_brief", "start_run", "generate_variants", "propose_layout",
                                 "certify_layout", "compare_variants", "explain_check", "get_run", "get_outputs",
                                 "get_variant", "generate_build_log", "generate_part", "list_catalog",
                                 "get_steps", "list_packers", "recommend_packers", "get_pipeline", "check_design",
                                 "check_structure", "attribute_constraints", "export_package", "read_sentence",
                                 "route_harness", "check_power", "check_battery", "check_thermal",
                                 "check_orbit_life", "check_radiation", "what_would_work", "start_design",
                                 "get_design"}
    for model_in, model_out in C.OPERATIONS.values():
        model_in.model_json_schema()
        model_out.model_json_schema()
    for model in (C.RunRecord, C.Event, C.VariantRecord, C.ErrorPayload):
        model.model_json_schema()


def test_get_variant_out_on_the_sample_run(run, variants):
    """The sample run's variants fit GetVariantOut (what the Run screen reads to draw a layout)."""
    for v in variants:
        g = C.GetVariantOut(run_id=run.run_id, brief_rev=run.brief_rev, variant=v, parts=run.parts,
                            envelope=run.envelope)
        assert g.stale is False and all(lbl in g.labels for lbl in C.HONESTY_LABELS)
    v = variants[0]
    with pytest.raises(ValidationError):           # stale must match the revisions
        C.GetVariantOut(run_id=run.run_id, brief_rev=v.brief_rev + 1, variant=v, parts=run.parts,
                        envelope=run.envelope)
    with pytest.raises(ValidationError):           # parts must be unique
        C.GetVariantOut(run_id=run.run_id, brief_rev=1, variant=v, parts=run.parts + run.parts[:1],
                        envelope=run.envelope)


def test_defaults():
    s = C.StartRunIn(brief="benchmarks/briefs/simple-3u-amateur-relay.json")
    assert (s.budget_evals, s.wall_limit_s, s.feedback) == (2000, 120.0, "structured")
    g = C.GenerateVariantsIn(run_id="r", form_factor="3U")
    assert g.packers == ["V1", "V4"] and g.seeds == 3
    with pytest.raises(ValidationError):
        C.GenerateVariantsIn(run_id="r", form_factor="3U", seeds=6)
    with pytest.raises(ValidationError):
        C.GetRunIn(run_id="r", wait_s=31)
    with pytest.raises(ValidationError):
        C.Pose(part_id="p", orient=24, position_mm=[0, 0, 0])
    with pytest.raises(ValidationError):
        C.StartRunIn(brief={}, budget_seconds=60)          # extra fields are refused


def test_failure_payload_shapes():
    spec_example = {"check": "layout_validated", "parts": ["battery", "rw_x"], "measured": 0.8, "limit": 1.2,
                    "unit": "mm", "level": "G2", "hint": {"axis": "+z", "mm": 0.4}}
    f = C.Failure.model_validate(spec_example)
    assert f.model_dump(exclude_none=True) == spec_example
    C.Failure(check="layout_validated", parts=["a", "b"], measured=-1.0, limit=2.2, unit="mm", level="OVERLAP",
              hint=C.Hint(direction=[0.0, 0.0, 1.0]))
    with pytest.raises(ValidationError):
        C.Hint(axis="+z")                                   # axis without mm
    with pytest.raises(ValidationError):
        C.Hint(axis="+z", mm=1.0, direction=[0, 0, 1])      # both kinds
    plain = C.CertifyLayoutOut(certified=False, checks_passed=0, checks_total=1,
                               checks=[C.CheckResult(check="max_mass_kg", passed=False, sentence="Too heavy.")],
                               failures=[{"check": "max_mass_kg", "sentence": "Too heavy."}])
    assert isinstance(plain.failures[0], C.PlainFailure)
    err = C.ErrorPayload.model_validate({"error": {"code": "unknown_check", "message": "No check named foo.",
                                                   "valid_values": list(C.CHECK_NAMES)}})
    assert err.error.code == "unknown_check"


def test_gate_contradictions_refused():
    ok = C.CheckResult(check="form_factor", passed=True, sentence="3U.")
    bad = C.CheckResult(check="max_mass_kg", passed=False, sentence="Too heavy.")
    with pytest.raises(ValidationError):   # certified with a failed check
        C.CertifyLayoutOut(certified=True, checks_passed=1, checks_total=2, checks=[ok, bad], failures=[])
    with pytest.raises(ValidationError):   # counts disagree with checks[]
        C.CertifyLayoutOut(certified=False, checks_passed=2, checks_total=2, checks=[ok, bad], failures=[])
    with pytest.raises(ValidationError):   # failure for a check that passed
        C.CertifyLayoutOut(certified=False, checks_passed=1, checks_total=2, checks=[ok, bad],
                           failures=[{"check": "form_factor", "sentence": "x"}])
    row = dict(checks_total=9, packer="V1", seed=1, status="done")
    with pytest.raises(ValidationError):   # an uncertified variant above a certified one
        C.CompareVariantsOut(run_id="r", brief_rev=1, rows=[
            C.CompareRow(variant_id="a", certified=False, checks_passed=8, verdict="not_certified", fill_pct=90, **row),
            C.CompareRow(variant_id="b", certified=True, checks_passed=9, verdict="certified", fill_pct=50, **row)])


def test_verdicts_and_ids():
    assert C.variant_verdict("done", True) == "certified"
    assert C.variant_verdict("done", False) == "not_certified"
    assert C.variant_verdict("timed_out", False) == "no_certified_layout"
    assert C.variant_verdict("packing", False) == "not_checked_yet"
    assert C.instance_id("bct-xact-15", 1, 1) == "bct-xact-15"
    assert C.instance_id("cubespace-cubewheel-cw0162", 2, 3) == "cubespace-cubewheel-cw0162.2"
    with pytest.raises(ValueError):
        C.instance_id("x", 4, 3)
    for kind, stage in C.KIND_STAGE.items():
        assert stage is None or stage in C.Stage.__args__
        assert kind in C.EVENT_DATA
