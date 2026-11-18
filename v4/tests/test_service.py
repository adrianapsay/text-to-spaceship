"""The nine operations end to end on a tiny brief (jobs inline, data in a temporary folder)."""
from __future__ import annotations

import json

import pytest
from t2s_v4 import contract as C
from t2s_v4 import service as S
from t2s_v4.runs import RunDir


@pytest.fixture
def run(v4_data, small_brief):
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 300})
    assert "error" not in out, out
    return out


def test_start_run_writes_the_story(run, v4_data):
    rd = RunDir(run["run_id"])
    rec = rd.read_run()
    assert rec.status == "done" and rec.form_factor == "3U" and rec.budget_evals == 300
    assert rec.brief_sha256 == __import__("hashlib").sha256((rd.root / "brief.json").read_bytes()).hexdigest()
    assert all(lbl in rec.labels for lbl in C.HONESTY_LABELS)
    assert any("Simplified shapes" in s for s in rec.not_checked_yet)
    events = rd.events()
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    kinds = [e.kind for e in events]
    assert kinds[:2] == ["brief.validated", "parts.chosen"]
    assert kinds.count("variant.packed") == 6 and kinds.count("certify.verdict") == 6
    assert kinds.count("check.result") == 6 * 9
    for e in events:
        assert e.summary == C.event_summary(e.kind, e.data, e.variant_id)
    assert sorted(rd.variant_ids()) == ["v1-s1", "v1-s2", "v1-s3", "v4-s1", "v4-s2", "v4-s3"]
    assert str(rd.root).startswith(str(v4_data))


def test_compare_ranks_certified_first(run):
    out = S.call("compare_variants", {"run_id": run["run_id"]})
    rows = [C.CompareRow.model_validate(r) for r in out["rows"]]
    assert rows == sorted(rows, key=C.rank_key)
    seen_uncert = False
    for r in rows:
        assert not (r.certified and seen_uncert)
        seen_uncert |= not r.certified
    g = S.call("get_run", {"run_id": run["run_id"]})
    if any(r.certified for r in rows):
        assert g["verdict"] == "certified" and g["best_variant_id"] == rows[0].variant_id
    else:
        assert g["verdict"] == "no_certified_layout"


def test_certify_layout_matches_record_and_gate(run):
    from benchmarks.backends.base import CheckResult, Outcome
    from benchmarks.brief import Brief
    from benchmarks.runner import score
    rd = RunDir(run["run_id"])
    brief = Brief.model_validate(rd.read_run().brief)
    for vid in rd.variant_ids():
        v = rd.read_variant(vid)
        out = S.call("certify_layout", {"run_id": run["run_id"], "variant_id": vid})
        assert out["certified"] == v.certified and out["checks_passed"] == v.checks_passed
        rec = score(brief, Outcome(checks=[CheckResult(c["check"], c["passed"]) for c in out["checks"]]), 0,
                    type("B", (), {"name": "t", "version": "t", "model": "t"})())
        assert rec["certified"] == out["certified"]


def test_explain_bom_and_get_run_since(run):
    rid = run["run_id"]
    best = S.call("get_run", {"run_id": rid})["best_variant_id"] or "v4-s1"
    ex = S.call("explain_check", {"run_id": rid, "variant_id": best, "check": "layout_validated"})
    assert ex["rule"] and ex["sentence"] and ex["source"]
    bad = S.call("explain_check", {"run_id": rid, "variant_id": best, "check": "nope"})
    assert bad["error"]["code"] == "unknown_check" and "layout_validated" in bad["error"]["valid_values"]
    bom = S.call("get_outputs", {"run_id": rid, "variant_id": best, "kind": "bom"})
    ids = {r["part_id"] for r in bom["rows"]}
    assert {"gomspace-nanomind-a3200", "isispace-vhf-uhf-antenna-1u-3u", "aac-clyde-space-zaphod-3u"} <= ids
    g = S.call("get_run", {"run_id": rid, "since_seq": 5})
    assert g["events"][0]["seq"] == 6 and g["last_seq"] == g["events"][-1]["seq"]


def test_errors_are_payloads(v4_data, small_brief):
    assert S.call("get_run", {"run_id": "run-nope"})["error"]["code"] == "unknown_run"
    assert S.call("nope", {})["error"]["code"] == "invalid_argument"
    assert S.call("get_run", {"run_id": "x", "wait_s": 99})["error"]["code"] == "invalid_argument"
    bad = dict(small_brief, id="Bad Id")
    assert S.call("start_run", {"brief": bad})["error"]["code"] == "invalid_brief"
    one = dict(small_brief, form_factor="2U")
    assert S.call("start_run", {"brief": one})["error"]["code"] == "unsupported_brief"


def test_unknown_variant_and_propose(run):
    rid = run["run_id"]
    e = S.call("certify_layout", {"run_id": rid, "variant_id": "zz"})
    assert e["error"]["code"] == "unknown_variant" and "v4-s1" in e["error"]["valid_values"]
    e = S.call("propose_layout", {"run_id": rid, "parts": [{"part_id": "no-such"}]})
    assert e["error"]["code"] == "unknown_part"
    parts = [{"part_id": "gomspace-nanomind-a3200"}, {"part_id": "spacemanic-celeste"}]
    e = S.call("propose_layout", {"run_id": rid, "parts": parts,
                                  "poses": [{"part_id": "wrong", "orient": 0, "position_mm": [0, 0, 0]}]})
    assert e["error"]["code"] == "unknown_part"
    out = S.call("propose_layout", {"run_id": rid, "parts": parts, "poses": [
        {"part_id": "gomspace-nanomind-a3200", "orient": 0, "position_mm": [0, 0, 0]},
        {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 2]}]})
    assert out == {"variant_id": "p1"}
    c = S.call("certify_layout", {"run_id": rid, "variant_id": "p1"})
    assert c["certified"] is False
    assert any(f.get("level") == "OVERLAP" and f.get("hint", {}).get("direction") for f in c["failures"])
    v = RunDir(rid).read_variant("p1")
    assert v.packer == "proposed" and v.seed is None


def test_generate_variants_other_size(run):
    rid = run["run_id"]
    out = S.call("generate_variants", {"run_id": rid, "form_factor": "6U", "seeds": 1, "packers": ["V4"],
                                       "budget_evals": 200})
    assert "error" not in out, out
    rd = RunDir(rid)
    v = rd.read_variant("v4-s1-6u")
    assert v.form_factor == "6U" and v.status == "done"
    ff = next(c for c in v.checks if c.check == "form_factor")
    assert not ff.passed and not v.certified        # the brief asks for 3U
    parts = json.loads((rd.variant_dir("v4-s1-6u") / "parts.json").read_text())
    assert any(p["catalog_id"].endswith("6u") and p["role"] == "frame" for p in parts)


def test_plain_feedback_run(v4_data, small_brief):
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 200, "feedback": "plain"})
    rd = RunDir(out["run_id"])
    for vid in rd.variant_ids():
        v = rd.read_variant(vid)
        assert all(isinstance(f, C.PlainFailure) for f in v.failures)
