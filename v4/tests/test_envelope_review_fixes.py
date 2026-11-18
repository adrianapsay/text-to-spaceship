"""Review fixes for custom containers (E1 and the CLI items).

E1: a check that measures nothing for a layout is "does not apply" (`applies: false`), shown as such and left out of
the N-of-M count, never counted as a pass. The container check says which room the variant was packed for and leaves
containment to layout_validated. A CubeSat result keeps its old bytes: `applies` is written only when false.
"""
from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from benchmarks import runner
from benchmarks.backends import base
from benchmarks.brief import Brief
from t2s_v4 import contract as C
from t2s_v4 import service as S
from test_custom_container import box_brief, run_to_end


def by_check(v) -> dict:
    return {c.check: c for c in v.checks}


# ============================================================================================ contract
def test_applies_is_written_only_when_false_so_old_results_keep_their_bytes():
    c = C.CheckResult(check=C.MAX_MASS, passed=True, sentence="Total mass is 1 kg.", measured=1.0, limit=2.0)
    assert "applies" not in c.model_dump_json() and "applies" not in c.model_dump(mode="json")
    old = json.loads(c.model_dump_json())
    assert C.CheckResult.model_validate(old).applies is None        # a file written before the field still loads
    na = C.CheckResult(check=C.ENGINEERING_VIOLATIONS, passed=True, sentence="Nothing to measure.", applies=False)
    assert json.loads(na.model_dump_json())["applies"] is False
    with pytest.raises(ValidationError, match="cannot fail"):
        C.CheckResult(check=C.ENGINEERING_VIOLATIONS, passed=False, sentence="x", applies=False)


def test_counts_leave_out_a_check_that_does_not_apply():
    ok = C.CheckResult(check=C.LAYOUT_VALIDATED, passed=True, sentence="ok")
    na = C.CheckResult(check=C.ENGINEERING_VIOLATIONS, passed=True, sentence="nothing to measure", applies=False)
    assert C.count_checks([ok, na]) == (1, 1)
    out = C.CertifyLayoutOut(certified=True, checks_passed=1, checks_total=1, checks=[ok, na], failures=[])
    assert out.checks_total == 1
    with pytest.raises(ValidationError, match="disagree"):
        C.CertifyLayoutOut(certified=True, checks_passed=2, checks_total=2, checks=[ok, na], failures=[])


def test_benchmark_runner_never_counts_a_check_that_does_not_apply_as_met(small_brief):
    b = Brief.model_validate(box_brief())
    checks = [base.CheckResult(n, True, "ok") for n in runner.required_checks(b) if n != base.ENGINEERING_VIOLATIONS]
    checks.append(base.CheckResult(base.ENGINEERING_VIOLATIONS, True, "nothing to measure", applies=False))
    rec = runner.score(b, base.Outcome(checks=checks), 0.0, type("B", (), {"name": "x", "version": "0", "model": ""})())
    assert rec["certified"] and rec["constraints_met_share"] == 1.0
    ev = next(c for c in rec["checks"] if c["check"] == base.ENGINEERING_VIOLATIONS)
    assert ev["applies"] is False
    assert all("applies" not in c for c in rec["checks"] if c["check"] != base.ENGINEERING_VIOLATIONS)
    checks[0] = base.CheckResult(checks[0].check, False, "fails")
    rec = runner.score(b, base.Outcome(checks=checks), 0.0, type("B", (), {"name": "x", "version": "0", "model": ""})())
    n = len(checks) - 1                     # the share is over the checks that apply
    assert rec["constraints_met_share"] == round((n - 1) / n, 4)


# ============================================================================================ E1 in a run
def test_no_com_box_engineering_check_does_not_apply_and_is_not_counted(v4_data, capsys):
    rid, rd = run_to_end(box_brief())
    run = rd.read_run()
    v = rd.read_variant(run.best_variant_id)
    ev = by_check(v)[C.ENGINEERING_VIOLATIONS]
    assert ev.applies is False and ev.measured is None and ev.limit is None
    assert "nothing to measure" in ev.sentence and "No engineering violation" not in ev.sentence
    assert all(c.applies is None for c in v.checks if c.check != C.ENGINEERING_VIOLATIONS)
    assert v.checks_total == len(v.checks) - 1 and v.checks_passed == v.checks_total and v.certified
    raw = json.loads((rd.variant_dir(v.variant_id) / "variant.json").read_text())
    assert [c["check"] for c in raw["checks"] if "applies" in c] == [C.ENGINEERING_VIOLATIONS]
    out = S.call("certify_layout", {"run_id": rid, "variant_id": v.variant_id})
    assert out["checks_total"] == v.checks_total and out["checks_passed"] == out["checks_total"]
    row = next(r for r in S.call("compare_variants", {"run_id": rid})["rows"] if r["variant_id"] == v.variant_id)
    assert row["checks_total"] == v.checks_total
    ex = S.call("explain_check", {"run_id": rid, "variant_id": v.variant_id, "check": C.ENGINEERING_VIOLATIONS})
    assert ex["applies"] is False and "does not apply" in ex["rule"]
    summ = [e.summary for e in rd.events() if e.kind == "check.result" and e.variant_id == v.variant_id
            and e.data["result"]["check"] == C.ENGINEERING_VIOLATIONS]
    assert summ and summ[0].startswith(f"{v.variant_id} engineering_violations does not apply.")
    proof = (rd.variant_dir(v.variant_id) / "proof.md").read_text()
    assert "engineering_violations does not apply to this layout and is not counted" in proof
    from t2s_v4 import cli
    assert cli.main(["certify", rid, v.variant_id]) == 0
    text = capsys.readouterr().out
    assert f"{v.checks_total} of {v.checks_total} checks pass, and 1 more does not apply" in text
    assert "  n/a  engineering_violations." in text


def test_build_log_shows_does_not_apply(v4_data):
    rid, rd = run_to_end(box_brief())
    out = S.call("generate_build_log", {"run_id": rid})
    assert "error" not in out, out
    from pathlib import Path
    html = Path(out["path"]).read_text(encoding="utf-8")
    assert "Does not apply</span>" in html


def test_container_check_does_not_claim_containment(v4_data):
    """A pose past the wall fails layout_validated; the container check passes only for the room the variant was
    packed for and never says the parts are inside it."""
    rid, rd = run_to_end(box_brief(com_box_mm=[10, 10, 30]))
    parts = [{"part_id": "gomspace-nanomind-a3200"}, {"part_id": "spacemanic-celeste"}]
    poses = [{"part_id": "gomspace-nanomind-a3200", "orient": 0, "position_mm": [60, 0, -10]},
             {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 10]}]
    v = rd.read_variant(S.call("propose_layout", {"run_id": rid, "parts": parts, "poses": poses})["variant_id"])
    ck = by_check(v)
    assert not v.certified and not ck[C.LAYOUT_VALIDATED].passed
    c = ck[C.CONTAINER]
    assert c.passed and c.applies is None
    assert "packed in the brief's custom container" not in c.sentence
    assert "packed for the brief's custom container" in c.sentence and "layout_validated" in c.sentence
    # with the brief's centre-of-mass box, engineering_violations measures something and counts
    assert ck[C.ENGINEERING_VIOLATIONS].applies is None and v.checks_total == len(v.checks)


def test_min_clearance_with_one_packed_part_does_not_apply(v4_data):
    b = box_brief()
    b["required_parts"] = b["required_parts"][:1]
    rid, rd = run_to_end(b)
    vs = [rd.read_variant(x) for x in rd.variant_ids()]
    placed = [v for v in vs if v.checks and len(v.placements) == 1]
    assert placed, [v.status for v in vs]
    for v in placed:
        mc = by_check(v)[C.MIN_CLEARANCE]
        assert mc.applies is False and "no gap between parts" in mc.sentence
        assert v.checks_total == len(v.checks) - 2          # min_clearance_mm and engineering_violations


# ============================================================================================ CLI
def test_cli_container_headline_says_this_box_not_a_cubesat():
    from t2s_v4 import cli
    rows = [{"variant_id": "v1-s1", "certified": True, "checks_total": 5}]
    line = cli._verdict_line("certified", "v1-s1", rows, {"inner_mm": [300, 200, 120], "name": "UAV bay"})
    assert line.startswith("Certified for this container only (UAV bay, 300 x 200 x 120 mm inside), not as a CubeSat.")
    assert "checks that apply" in line
    assert cli._verdict_line("certified", "v1-s1", rows) == \
        "Certified. v1-s1 passes all 5 checks (1 of 1 variants certified)."


def test_cli_refuses_a_bad_container_before_saying_it_packs_into_it(capsys, v4_data, tmp_path, small_brief,
                                                                    monkeypatch):
    from t2s_v4 import cli
    monkeypatch.setenv("T2S4_CWD", str(tmp_path))
    p = tmp_path / "b.json"
    p.write_text(json.dumps(small_brief))
    assert cli.main(["run", str(p), "--container", "-5x200x100"]) == 2
    out = capsys.readouterr().out
    assert "Packing into" not in out and "The brief has errors." in out
