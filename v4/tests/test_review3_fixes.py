"""Regression tests for V4 review 3 (t2s/v4-prove 94ed902).

1. A part generate_part rejects is never stored under the name a brief can use, and a brief cannot name an STL in the
   generated-parts folder unless its part.json says the part passed every check (review 3's atk_gen.py).
4. The proof header and failure report name user parts and the mass the user gave.
6. A user part's mass_g must be finite and at most 100 kg.
7. User STL files are capped in size and triangle count, and validate_brief checks each distinct STL once.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
import uuid
from pathlib import Path

import pytest
from t2s_v4 import briefs
from t2s_v4 import service as S

from benchmarks.brief import Brief

REPO = Path(__file__).resolve().parents[2]
CAD = REPO / "v4" / "cad"
EXAMPLES = CAD / "examples"
CAD_PY = CAD / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
BRACKET_STL = EXAMPLES / "out" / "l_bracket.stl"

USER_BRIEF = {
    "format": "t2s-brief/1", "id": "test-review3", "title": "A user part and a catalog board in a 3U",
    "category": "user_parts", "difficulty": 1, "mission_summary": "A 3U test mission with our own part and an OBC.",
    "form_factor": "3U",
    "required_parts": [{"stl_path": "v4/cad/examples/out/l_bracket.stl", "mass_g": 15.964, "name": "Bracket",
                        "subsystem": "structure"},
                       {"catalog_id": "gomspace-nanomind-a3200", "subsystem": "obc"},
                       {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}],
    "constraints": {"max_mass_kg": 3.0, "required_subsystems": ["obc", "structure"]},
    "expected": {"feasible": True, "reason": "A bracket and a board in a 3U."},
}


def brief_with(stl_path: str | None = None, **change) -> dict:
    b = copy.deepcopy(USER_BRIEF)
    if stl_path is not None:
        b["required_parts"][0]["stl_path"] = stl_path
    b["required_parts"][0].update(change)
    return b


@pytest.fixture
def repo_data(monkeypatch):
    """A V4 data folder inside the repo, so generated parts get repo-relative paths a brief can name."""
    d = REPO / "v4" / "data" / f"test-review3-{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("T2S_V4_DATA", str(d))
    monkeypatch.setenv("T2S_V4_WORKERS", "0")
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _rel(p: Path) -> str:
    return p.resolve().relative_to(REPO.resolve()).as_posix()


def _fake_part(data_dir: Path, valid: bool, stl_name: str = "part.stl", record_sha: str | None = None) -> Path:
    """A generated-parts folder as generate_part leaves it, without needing the CAD environment."""
    d = data_dir / "parts" / "bracket-0123456789ab"
    d.mkdir(parents=True, exist_ok=True)
    stl = d / stl_name
    shutil.copyfile(BRACKET_STL, stl)
    sha = record_sha or hashlib.sha256(stl.read_bytes()).hexdigest()
    key = "stl" if valid else "rejected_stl"
    rec = {"format": "t2s-generated-part/1", "part_id": d.name, "valid": valid,
           "failures": [] if valid else [{"check": "min_wall_mm"}],
           "files": {key: {"path": str(stl), "sha256": sha, "bytes": stl.stat().st_size}}}
    (d / "part.json").write_text(json.dumps(rec))
    return stl


# ============================================================================================ 1. rejected parts
def test_brief_cannot_name_an_stl_of_a_rejected_generated_part(repo_data):
    stl = _fake_part(repo_data, valid=False)        # the pre-fix layout: a rejected part left as part.stl
    out, *_ = briefs.check(brief_with(_rel(stl)))
    assert not out.ok
    e = out.errors[0]
    assert e.path == "required_parts.0.stl_path" and "rejected" in e.message and "min_wall_mm" in e.message
    # the same bytes elsewhere in the repo are fine: the refusal is about the record, not the mesh
    assert briefs.check(brief_with())[0].ok


def test_brief_needs_a_readable_record_and_the_recorded_file(repo_data):
    stl = _fake_part(repo_data, valid=True)
    assert briefs.check(brief_with(_rel(stl)))[0].ok                   # a valid part's own part.stl is accepted
    (stl.parent / "part.json").unlink()
    out, *_ = briefs.check(brief_with(_rel(stl)))
    assert not out.ok and "part.json" in out.errors[0].message
    stl2 = _fake_part(repo_data, valid=True, record_sha="0" * 64)      # the file was changed after the checks
    out, *_ = briefs.check(brief_with(_rel(stl2)))
    assert not out.ok and "not the part.stl its part.json records" in out.errors[0].message
    stl3 = _fake_part(repo_data, valid=True, stl_name="copy.stl")      # another file in a valid part's folder
    out, *_ = briefs.check(brief_with(_rel(stl3)))
    assert not out.ok and "not the part.stl" in out.errors[0].message


def test_start_run_refuses_a_rejected_part(repo_data):
    stl = _fake_part(repo_data, valid=False)
    s = S.call("start_run", {"brief": brief_with(_rel(stl)), "budget_evals": 100})
    assert "error" in s and s["error"]["code"] == "invalid_brief", s


@pytest.mark.skipif(not CAD_PY.is_file(), reason="CAD environment v4/cad/.venv is not built")
def test_generated_part_that_fails_its_checks_cannot_be_used_in_a_brief(repo_data):
    """Review 3 atk_gen.py: a 0.5 mm L-bracket fails min_wall_mm. Before the fix its part.stl was returned in
    files.stl, validate_brief accepted it and a run certified it."""
    src = ((EXAMPLES / "l_bracket.py").read_text().replace("thickness = 3.0 ", "thickness = 0.5 ")
           .replace("min_wall = 1.0", "min_wall = 0.1").replace("hole_d = 3.4", "hole_d = 0.1"))
    assert src != (EXAMPLES / "l_bracket.py").read_text()
    g = S.call("generate_part", {"kind": "bracket", "script": src, "material": "alsi10mg"})
    assert not g["valid"] and "min_wall_mm" in {f["check"] for f in g["failures"]}
    assert g["user_part"] is None and "stl" not in g["files"] and "step" not in g["files"]
    d = repo_data / "parts" / g["part_id"]
    assert not (d / "part.stl").exists() and not (d / "part.step").exists()
    rejected = g["files"]["rejected_stl"]["path"]
    assert rejected.endswith("rejected-part.stl") and (REPO / rejected).is_file()
    for path in (rejected, _rel(d / "part.stl").replace("part.stl", "rejected-part.stl")):
        v = S.call("validate_brief", {"brief": brief_with(path, mass_g=g["mass_g"])})
        assert not v["ok"] and "rejected" in v["errors"][0]["message"], v
    s = S.call("start_run", {"brief": brief_with(rejected, mass_g=g["mass_g"]), "budget_evals": 100})
    assert s.get("error", {}).get("code") == "invalid_brief", s
    # generating the valid part in the same folder name space still works and is accepted
    ok = S.call("generate_part", {"kind": "bracket", "script": (EXAMPLES / "l_bracket.py").read_text(),
                                  "material": "alsi10mg"})
    assert ok["valid"] and ok["user_part"] is not None
    assert S.call("validate_brief", {"brief": brief_with(**ok["user_part"])})["ok"]


# ============================================================================================ 6. mass_g
@pytest.mark.parametrize("mass", [float("inf"), float("-inf"), float("nan"), 1e308, 100_000.1, 0, -1])
def test_user_part_mass_must_be_finite_and_sane(mass):
    out, *_ = briefs.check(brief_with(mass_g=mass))
    assert not out.ok and [e.path for e in out.errors] == ["required_parts.0.mass_g"], out.errors


def test_user_part_mass_bound_keeps_every_committed_brief_valid():
    from benchmarks.brief import BRIEFS_DIR
    assert briefs.check(brief_with(mass_g=100_000))[0].ok
    for p in BRIEFS_DIR.glob("*.json"):
        Brief.model_validate_json(p.read_text())


# ============================================================================================ 7. STL caps, cache
def test_user_stl_size_cap(monkeypatch):
    size = BRACKET_STL.stat().st_size
    monkeypatch.setattr(briefs, "MAX_USER_STL_BYTES", size - 1)
    out, *_ = briefs.check(brief_with())
    assert not out.ok and "MB" in out.errors[0].message and "Simplify" in out.errors[0].message
    monkeypatch.setattr(briefs, "MAX_USER_STL_BYTES", size)
    assert briefs.check(brief_with())[0].ok


def test_user_stl_triangle_cap(monkeypatch):
    data = BRACKET_STL.read_bytes()
    n = briefs._triangle_count(data)
    assert n is not None and n > 100
    monkeypatch.setattr(briefs, "MAX_USER_STL_TRIANGLES", n - 1)
    out, *_ = briefs.check(brief_with())
    assert not out.ok and f"{n:,} triangles" in out.errors[0].message
    assert briefs._triangle_count(b"solid x\n facet normal 0 0 1\n facet normal 0 0 1\nendsolid x\n") == 2


def test_committed_stls_are_under_the_caps():
    import subprocess
    files = subprocess.run(["git", "ls-files", "*.stl", "*.STL"], cwd=REPO, capture_output=True, text=True,
                           check=True).stdout.split()
    assert files
    for f in files:
        data = (REPO / f).read_bytes()
        assert len(data) <= briefs.MAX_USER_STL_BYTES, f
        assert (briefs._triangle_count(data) or 0) <= briefs.MAX_USER_STL_TRIANGLES, f


def test_validate_brief_builds_each_stl_once(monkeypatch):
    import t2s.parts.build as B
    calls = []
    real = B.build_part

    def counting(*a, **kw):
        calls.append(1)
        return real(*a, **kw)
    briefs._MESH_CHECKS.clear()
    monkeypatch.setattr(B, "build_part", counting)
    for _ in range(3):
        assert briefs.check(brief_with())[0].ok
    assert len(calls) == 1


# ============================================================================================ 2. scrub_text
def test_scrub_text_removes_claude_project_folder_names(monkeypatch):
    from benchmarks.backends import v4_claude as VC
    monkeypatch.setattr(VC, "_local_user", lambda: "jdoe42")
    raw = ("Output saved to <home>/.claude/projects/-Users-jdoe42-src-text-to-spaceship--worktrees-x/abc/tool.txt "
           "and /private/tmp/claude-501/-Users-jdoe42-src-t2s/scratch/a.py; /Users/jdoe42/src/x; "
           "\"-home-jdoe42-proj\"; user jdoe42 wrote it; jdoe421 is someone else")
    out = VC.scrub_text(raw, repo=Path("/nowhere"))
    assert "jdoe42-" not in out and "/Users/jdoe42" not in out and "-Users-" not in out and "-home-" not in out
    assert ".claude/projects/<project>/abc/tool.txt" in out and "/claude-501/<project>/scratch/a.py" in out
    assert "user <user> wrote it" in out and "jdoe421" in out


# ============================================================================================ 4. user parts in proofs
def test_proof_header_and_failure_report_name_user_parts_and_their_given_mass():
    from types import SimpleNamespace

    from t2s_v4.engine.parts import plan_parts
    from t2s_v4.service import core

    from benchmarks.brief import BRIEFS_DIR, load_brief
    plan = plan_parts(load_brief(BRIEFS_DIR / "custom-part-3u-printed-l-brackets.json"), "3U", with_geometry=False)
    want = "User parts (Printed L-bracket 40 x 30 x 30 mm, 15.964 g each) are checked with the user's STL mesh"
    assert any(want in s for s in core._not_checked_yet(plan))
    head = core._proof_header("v4-s1", SimpleNamespace(checks_total=9, checks_passed=9, checks=[]), plan.parts)
    rep = core._failure_report("v4-s1", SimpleNamespace(checks_total=9, checks_passed=5, checks=[]), plan.parts)
    for text in (head, rep):
        assert want in text and "V4 does not check that mass" in text
    # a brief without user parts says nothing about them
    plain = plan_parts(load_brief(BRIEFS_DIR / "simple-3u-iot-relay.json"), "3U", with_geometry=False)
    assert "User parts" not in core._proof_header("v4-s1", SimpleNamespace(checks_total=9, checks_passed=9,
                                                                         checks=[]), plain.parts)
