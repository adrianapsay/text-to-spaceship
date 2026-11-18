"""Regression tests for V4 review 2 (docs/agent/evidence/phase3/v4-review-2.md), fixes 1, 2, 3, 9, 10, 11 and 12.

The reviewer's repro scripts (attack3.py, reverify.py) are turned into tests here. Jobs run inline
(T2S_V4_WORKERS=0) and data goes to a temporary folder.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from t2s_v4 import contract as C
from t2s_v4 import paths
from t2s_v4 import service as S
from t2s_v4.engine import builder_fill
from t2s_v4.engine.parts import plan_parts
from t2s_v4.runs import RunDir
from t2s_v4.service import core

from benchmarks.brief import BRIEFS_DIR, load_brief

REPO = Path(__file__).resolve().parents[2]
BOARD = "gomspace-nanomind-a3200"
RADIO = "spacemanic-celeste"
MS200 = "simera-sense-multiscape200-dual-use"
DEMO = REPO / "v4" / "fixtures" / "briefs" / "v4-demo-3u-small-modules.json"

# attack3.py: a 3U brief of two boards under 1.5 kg; its own run certifies.
ATK3 = {"format": "t2s-brief/1", "id": "atk3", "title": "Attack brief", "category": "simple", "difficulty": 1,
        "mission_summary": "A small 3U relay.", "form_factor": "3U",
        "required_parts": [{"catalog_id": BOARD}, {"catalog_id": RADIO}],
        "constraints": {"max_mass_kg": 1.5, "required_subsystems": ["obc"]},
        "expected": {"feasible": True, "reason": "x"}}


@pytest.fixture
def atk3_run(v4_data):
    s = S.call("start_run", {"brief": copy.deepcopy(ATK3), "budget_evals": 300, "wall_limit_s": 60})
    assert "error" not in s, s
    assert S.call("get_run", {"run_id": s["run_id"]})["verdict"] == "certified"
    return s["run_id"]


# ============================================================================================ fix 2: proposed parts
def test_parts_the_brief_never_asked_for_are_labelled_proposed_attack3(atk3_run):
    """attack3: adding the MultiScape200 used to give "no layout of the brief's parts exists" (conclusive)."""
    r = S.call("propose_layout", {"run_id": atk3_run, "parts": [{"part_id": BOARD}, {"part_id": RADIO},
                                                                 {"part_id": MS200}]})
    assert "error" not in r, r
    c = S.call("certify_layout", {"run_id": atk3_run, "variant_id": r["variant_id"]})
    assert not c["certified"]
    for chk in c["checks"]:
        if not chk["passed"]:
            assert "no layout of the brief's parts exists" not in chk["sentence"], chk
            assert "every design for this brief is over the limit" not in chk["sentence"], chk
            assert chk["conclusive"] is not True or chk["check"] == "form_factor", chk
    parts = {p["catalog_id"]: p["source"] for p in
             S.call("get_variant", {"run_id": atk3_run, "variant_id": r["variant_id"]})["parts"]}
    assert parts[MS200] == "proposed" and parts[BOARD] == "brief" and parts[RADIO] == "brief"
    stored = json.loads((RunDir(atk3_run).variant_dir(r["variant_id"]) / "parts.json").read_text())
    assert {p["catalog_id"]: p["source"] for p in stored}[MS200] == "proposed"


def test_units_beyond_the_brief_quantity_are_proposed():
    b = load_brief(BRIEFS_DIR / "simple-3u-amateur-relay.json")
    own = next(p for p in b.required_parts if getattr(p, "catalog_id", None))
    plan = plan_parts(b, "3U", entries=[(own.catalog_id, own.qty + 1, own.slot, own.subsystem)], with_geometry=False,
                      brief_qty={own.catalog_id: own.qty})
    units = [p for p in plan.parts if p.catalog_id == own.catalog_id]
    assert [p.source for p in units] == ["brief"] * own.qty + ["proposed"]
    assert {(c.source, c.qty) for c in plan.choices if c.catalog_id == own.catalog_id} == {("brief", own.qty),
                                                                                         ("proposed", 1)}


def test_fit_proof_still_fires_on_the_brief_own_parts(v4_data):
    """The honest "no" stays: an infeasible brief's own camera still proves no layout exists."""
    b = load_brief(BRIEFS_DIR / "infeasible-3u-multiscape200.json")
    from t2s_v4.engine.certify import fit_proof
    plan = plan_parts(b, "3U", with_geometry=False)
    assert fit_proof(plan.parts, "3U") and "no layout of the brief's parts exists" in fit_proof(plan.parts, "3U")


# ============================================================================================ fix 3: build-log out_dir
def test_build_log_out_dir_only_under_buildlogs_or_v4_out(atk3_run, v4_data):
    rd = RunDir(atk3_run)
    for bad in ["backend/src/t2s/zz_bl", f"{v4_data}/runs/{atk3_run}", str(rd.root), str(rd.root / "sub"),
                ".git/zz_bl", "v4/server/zz_bl", "docs/agent/evidence/zz_bl"]:
        out = S.call("generate_build_log", {"run_id": atk3_run, "out_dir": bad})
        assert out["error"]["code"] == "invalid_argument", (bad, out)
        assert "never inside a run folder" in out["error"]["message"] or "outside" in out["error"]["message"]
    assert not (REPO / "backend" / "src" / "t2s" / "zz_bl").exists()
    assert not (rd.root / "index.html").exists()
    ok = S.call("generate_build_log", {"run_id": atk3_run, "out_dir": str(v4_data / "buildlogs" / "mine")})
    assert "error" not in ok and Path(ok["path"]).parent == (v4_data / "buildlogs" / "mine").resolve()
    assert core.buildlog_roots()[1] == (REPO / "v4" / "out").resolve()


def test_build_log_write_error_is_not_called_an_unreadable_run(atk3_run, v4_data):
    blocker = v4_data / "buildlogs" / "blocker"
    blocker.parent.mkdir(parents=True, exist_ok=True)
    blocker.write_text("a file, not a folder")
    out = S.call("generate_build_log", {"run_id": atk3_run, "out_dir": str(blocker / "sub")})
    assert out["error"]["code"] == "invalid_argument"
    assert "could not be written" in out["error"]["message"]
    assert "not a readable" not in out["error"]["message"]


# ============================================================================================ fix 1: build-log links
def test_build_log_links_proof_only_for_certified_variants(v4_data, small_brief):
    rid = S.call("start_run", {"brief": small_brief, "budget_evals": 300})["run_id"]
    parts = [{"part_id": BOARD}, {"part_id": RADIO}, {"part_id": "isispace-vhf-uhf-antenna-1u-3u"}]
    bad = [{"part_id": BOARD, "orient": 0, "position_mm": [0, 0, 0]},
           {"part_id": RADIO, "orient": 0, "position_mm": [0, 0, 2]}]
    assert S.call("propose_layout", {"run_id": rid, "parts": parts, "poses": bad}) == {"variant_id": "p1"}
    rd = RunDir(rid)
    assert not rd.read_variant("p1").certified
    assert (rd.variant_dir("p1") / "failure_report.md").is_file()
    assert not (rd.variant_dir("p1") / "proof.md").exists()
    # an older run folder (made before the gate) can still hold a proof for a variant that failed it
    (rd.variant_dir("p1") / "proof.md").write_text("# old proof\n")
    (rd.variant_dir("p1") / "certificate.json").write_text("{}\n")
    out = S.call("generate_build_log", {"run_id": rid})
    html = Path(out["path"]).read_text(encoding="utf-8")
    assert "variants/p1/proof.md" not in html and "variants/p1/certificate.json" not in html
    assert "variants/p1/failure_report.md" in html
    best = S.call("get_run", {"run_id": rid})["best_variant_id"]
    assert best and f"variants/{best}/proof.md" in html and f"variants/{best}/certificate.json" in html


def test_committed_evidence_has_no_proof_for_an_uncertified_variant():
    """Hard limit 6 in the committed evidence: no certificate.json or proof.md next to a variant.json that says not
    certified (the slice runs had 18 such files, made before the gate; see slice/runs/README.md)."""
    files = subprocess.run(["git", "ls-files", "docs/agent/evidence"], cwd=REPO, capture_output=True, text=True,
                           check=True).stdout.split()
    bad = []
    for f in files:
        if f.endswith(("/proof.md", "/certificate.json")):
            v = REPO / Path(f).parent / "variant.json"
            if v.is_file() and not json.loads(v.read_text(encoding="utf-8")).get("certified"):
                bad.append(f)
    assert not bad, bad


# ============================================================================================ fix 10: Builder fill
def test_left_out_builder_picks_are_in_not_checked_yet_and_the_proof():
    b = load_brief(BRIEFS_DIR / "tight-fit-3u-wide-swath-imager.json")
    plan = plan_parts(b, "3U", with_geometry=False, builder_fill=True)
    assert any("CR0004" in s for s in plan.left_out)
    ncy = core._not_checked_yet(plan)
    hit = [s for s in ncy if "CR0004" in s]
    assert hit and "not in this design" in hit[0]
    a = SimpleNamespace(checks_total=9, checks_passed=9, checks=[])
    head = core._proof_header("v4-s1", a, plan.parts, core._left_out_sentences(plan))
    assert "CR0004" in head and "leaves out" in head
    rep = core._failure_report("v4-s1", SimpleNamespace(checks_total=9, checks_passed=5, checks=[]), plan.parts,
                               core._left_out_sentences(plan))
    assert "CR0004" in rep


def test_same_builder_pick_for_two_slots_flies_both_units(monkeypatch):
    b = load_brief(BRIEFS_DIR / "simple-3u-amateur-relay.json").model_copy(deep=True)
    b.required_parts = [p for p in b.required_parts if getattr(p, "subsystem", None) != "comms"]
    b.constraints.required_subsystems = ["comms"]
    ax100 = "gomspace-nanocom-ax100"
    picks = {"radio_ttc": {"items": [{"id": ax100, "qty": 1}], "place": "internal"},
             "radio_data": {"items": [{"id": ax100, "qty": 1}], "place": "internal"}}
    monkeypatch.setattr(builder_fill, "builder_design", lambda brief, ff: ({}, {"picks": picks, "size_u": 3}))
    out = builder_fill.fill(b, "3U", present=set(), have_ids=set(), need_frame=False)
    assert [(f.catalog_id, f.qty) for f in out.added] == [(ax100, 2)]


# ============================================================================================ fix 11: strict numbers
@pytest.mark.parametrize("args", [{"budget_evals": True}, {"budget_evals": "300"}, {"wall_limit_s": "600"},
                                  {"wall_limit_s": True}, {"budget_evals": 300.0}])
def test_run_limits_take_numbers_only(v4_data, small_brief, args):
    out = S.call("start_run", {"brief": small_brief, **args})
    assert out["error"]["code"] == "invalid_argument", out


def test_pose_and_quantity_take_numbers_only():
    for bad in [{"part_id": "x", "orient": True, "position_mm": [0, 0, 0]},
                {"part_id": "x", "orient": "3", "position_mm": [0, 0, 0]},
                {"part_id": "x", "orient": 0, "position_mm": ["1", 0, 0]},
                {"part_id": "x", "orient": 0, "position_mm": [True, 0, 0]}]:
        with pytest.raises(ValidationError):
            C.Pose.model_validate(bad)
    C.Pose.model_validate({"part_id": "x", "orient": 3, "position_mm": [1, 0.5, -2]})
    with pytest.raises(ValidationError):
        C.PartQty.model_validate({"part_id": "x", "qty": True})
    with pytest.raises(ValidationError):
        C.GenerateVariantsIn.model_validate({"run_id": "r", "form_factor": "3U", "seeds": True})
    with pytest.raises(ValidationError):
        C.GetRunIn.model_validate({"run_id": "r", "wait_s": "5"})
    assert C.StartRunIn.model_validate_json('{"brief": "x", "budget_evals": 300, "wall_limit_s": 60}').wall_limit_s == 60


# ============================================================================================ fix 9: re-validation
def _verifier():
    spec = importlib.util.spec_from_file_location("verify_claude_run", REPO / "v4" / "e2e" / "verify_claude_run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _said(run_id: str, variant_id: str) -> dict:
    return {"result": f"RUN_ID: {run_id}\nVARIANT_ID: {variant_id}\nVERDICT: certified"}


def test_verifier_validates_again_from_scratch(v4_data):
    """reverify.py: the stored geometry.json is not trusted; the variant's parts and poses go through a fresh run's
    propose_layout. Moving a stored placement (geometry.json untouched) passes certify_layout's re-score, but not
    the validation from scratch."""
    V = _verifier()
    s = S.call("start_run", {"brief": str(DEMO.relative_to(REPO))})
    g = S.call("get_run", {"run_id": s["run_id"]})
    best = g["best_variant_id"]
    assert g["verdict"] == "certified" and best
    ok = V.verify(v4_data, DEMO, "certified", _said(s["run_id"], best), None)
    assert ok["passed"], ok["reasons"]
    v = next(x for x in ok["runs"][0]["variants"] if x["variant_id"] == best)
    assert v["revalidate"]["certified"] is True and v["revalidate"]["fresh_run_id"] != s["run_id"]
    # tamper: put the second placed unit on top of the first, keep every certified record
    vf = RunDir(s["run_id"]).variant_dir(best) / "variant.json"
    rec = json.loads(vf.read_text())
    rec["placements"][1]["position_mm"] = list(rec["placements"][0]["position_mm"])
    rec["placements"][1]["orient"] = rec["placements"][0]["orient"]
    vf.write_text(json.dumps(rec))
    bad = V.verify(v4_data, DEMO, "certified", _said(s["run_id"], best), None)
    tampered = next(x for x in bad["runs"][0]["variants"] if x["variant_id"] == best)
    assert tampered["recertify"]["certified"] is True          # the re-score alone would have passed it
    assert tampered["revalidate"]["certified"] is False
    assert not bad["passed"] and any("from scratch" in r for r in bad["reasons"])
    assert str(paths.data_dir()) == str(Path(v4_data).resolve())   # the verifier put T2S_V4_DATA back


# ============================================================================================ fix 12: local paths
def test_committed_evidence_has_no_local_claude_paths():
    """No home folder (/Users/<name>/, /home/<name>/) and no Claude Code project folder name (-Users-<name>-...,
    which spells the user name) in committed docs, benchmarks or v4 files. Review 3 widened this from
    /Users/<name>/.claude, which missed <home>/.claude/projects/-Users-<name>-... and plain /Users/<name>/ paths."""
    files = subprocess.run(["git", "ls-files", "docs", "v4", "benchmarks"], cwd=REPO,
                           capture_output=True, text=True, check=True).stdout.split()
    pats = [re.compile(rb"\.claude/projects/-(?:Users|home)-"),
            re.compile(rb"/claude-\d+/-(?:Users|home)-"),
            re.compile(rb"(?<![A-Za-z0-9<])/(?:Users|home)/[A-Za-z0-9._-]+/")]
    me = Path(__file__).resolve().relative_to(REPO.resolve()).as_posix()
    skip = {me, "v4/tests/test_review3_fixes.py", "benchmarks/backends/v4_claude.py"}   # the patterns themselves
    bad = [f for f in files if f not in skip and (REPO / f).is_file()
           and any(p.search((REPO / f).read_bytes()) for p in pats)]
    assert not bad, bad
