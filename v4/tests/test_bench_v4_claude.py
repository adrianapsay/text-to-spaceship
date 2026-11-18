"""benchmarks/backends/v4_claude.py: scoring a Claude Code session from its data folder, with a fake `claude`.

No real Claude session runs here. The fake CLI checks the flags it was given, writes the run folders a session would
leave (described by a JSON plan in FAKE_PLAN), a Claude Code session file under $HOME/.claude/projects and prints a
`--output-format json` transcript. Re-validation is replaced by a stub, except in the slow test, which re-validates
the committed design-A relay run from scratch.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import stat
import sys
import textwrap
from pathlib import Path

import pytest

from benchmarks.backends.base import Backend
from benchmarks.backends.v4_claude import (ALLOWED, DENIED, V4ClaudeBackend, filter_session, rank_candidates,
                                           scan_runs, score_data_dir, scrub_text)
from benchmarks.brief import BRIEFS_DIR, Brief, load_brief
from benchmarks.runner import headline, score, summary_markdown

REPO = Path(__file__).resolve().parents[2]
RELAY = "simple-3u-amateur-relay"
MASS_CAP = "infeasible-3u-mass-cap-1kg"

FAKE = textwrap.dedent(r'''
    import json, os, sys, time
    from pathlib import Path
    args = sys.argv[1:]
    plan = json.loads(Path(os.environ["FAKE_PLAN"]).read_text())
    Path(os.environ["FAKE_CALLS"]).open("a").write(json.dumps({"args": args, "data": os.environ.get("T2S_V4_DATA"),
        "feedback": os.environ.get("T2S_V4_MCP_FEEDBACK"), "parent": os.environ.get("CLAUDECODE")}) + "\n")
    prompt = sys.stdin.read()
    if plan.get("sleep"):
        time.sleep(plan["sleep"])
    data = Path(os.environ["T2S_V4_DATA"])
    for run in plan.get("runs", []):
        rd = data / "runs" / run["run_id"]
        (rd / "variants").mkdir(parents=True, exist_ok=True)
        (rd / "run.json").write_text(json.dumps({k: v for k, v in run.items() if k != "variants"}))
        for v in run["variants"]:
            vd = rd / "variants" / v["variant_id"]
            vd.mkdir(parents=True, exist_ok=True)
            (vd / "parts.json").write_text(json.dumps(v.pop("parts")))
            (vd / "variant.json").write_text(json.dumps(v))
            if v.get("certified"):
                (vd / "proof.md").write_text("proof")
            else:
                (vd / "proof.md").write_text("stale proof of an uncertified variant")
    sid = "fake-session-0001"
    proj = Path(os.environ["HOME"]) / ".claude" / "projects" / "-fake-repo"
    proj.mkdir(parents=True, exist_ok=True)
    home = os.environ["HOME"]
    lines = [
        {"type": "summary", "summary": "account 1234 someone@example.com"},
        {"type": "system", "message": {"role": "system", "content": "memory: secret note"}},
        {"type": "user", "timestamp": "t0", "message": {"role": "user", "content": prompt}},
        {"type": "assistant", "timestamp": "t1", "message": {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "private"},
            {"type": "tool_use", "id": "tu1", "name": "mcp__t2s-v4__start_run", "input": {"brief": "x"}}]}},
        {"type": "user", "timestamp": "t2", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "tu1", "content": f"data in {home}/.claude/x and sk-ant-abc123"}]}},
        {"type": "assistant", "timestamp": "t3", "message": {"role": "assistant", "content": [
            {"type": "text", "text": plan.get("result", "")}]}},
    ]
    (proj / f"{sid}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "num_turns": plan.get("turns", 7),
                      "result": plan.get("result", ""), "session_id": sid, "total_cost_usd": 0.123,
                      "uuid": "u-1", "credential_expires_at": 1,
                      "usage": {"input_tokens": 10, "output_tokens": 200, "cache_creation_input_tokens": 3000,
                                "cache_read_input_tokens": 40000},
                      "modelUsage": {"claude-sonnet-x": {}}}))
''')


# ============================================================================================ fixtures
@pytest.fixture
def fake(tmp_path, monkeypatch):
    """A fake `claude` on disk; returns (backend factory, plan writer, calls reader, tmp)."""
    script = tmp_path / "fake_claude.py"
    script.write_text(FAKE)
    exe = tmp_path / "claude"
    exe.write_text(f"#!/bin/sh\nexec '{sys.executable}' '{script}' \"$@\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("FAKE_PLAN", str(tmp_path / "plan.json"))
    monkeypatch.setenv("FAKE_CALLS", str(tmp_path / "calls.jsonl"))
    monkeypatch.setenv("CLAUDECODE", "1")                  # must not reach the child
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path / "runner-data"))

    def plan(p: dict) -> None:
        (tmp_path / "plan.json").write_text(json.dumps(p))

    def calls() -> list[dict]:
        f = tmp_path / "calls.jsonl"
        return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

    def make(revalidate=None, **kw) -> V4ClaudeBackend:
        return V4ClaudeBackend(data_root=tmp_path / "bench", evidence_dir=tmp_path / "evidence", claude_bin=str(exe),
                               revalidate=revalidate, **kw)

    plan({})
    return make, plan, calls, tmp_path


def _brief(bid: str) -> Brief:
    return load_brief(BRIEFS_DIR / f"{bid}.json")


def _parts(brief: Brief, extra: list[tuple[str, str]] = (), drop: str | None = None) -> list[dict]:
    out = [{"catalog_id": p.catalog_id, "source": "brief"} for p in brief.required_parts
           for _ in range(p.qty) if getattr(p, "catalog_id", None) and p.catalog_id != drop]
    return out + [{"catalog_id": c, "source": s} for c, s in extra]


def _variant(vid: str, certified: bool, passed: int, total: int, parts: list[dict], packer: str = "V4",
             status: str = "done", fill: float = 10.0, ff: str = "3U") -> dict:
    return {"variant_id": vid, "packer": packer, "status": status, "certified": certified, "form_factor": ff,
            "checks_passed": passed, "checks_total": total, "metrics": {"fill_pct": fill},
            "checks": [{"check": "layout_validated", "passed": certified}], "parts": parts}


def _run(brief: Brief, run_id: str, variants: list[dict], brief_override: dict | None = None) -> dict:
    return {"run_id": run_id, "brief": brief_override or brief.model_dump(mode="json"), "status": "done",
            "verdict": "x", "form_factor": brief.form_factor, "variants": variants,
            "parts": [{"catalog_id": "aac-clyde-space-zaphod-3u", "source": "builder"}]}


def _checks(brief: Brief, failing: dict[str, bool] | None = None) -> list[dict]:
    """A fresh certify_layout check list with every required check; failing maps check -> conclusive."""
    from benchmarks.runner import required_checks
    failing = failing or {}
    return [{"check": n, "passed": n not in failing, "sentence": f"{n} sentence", "measured": 1, "limit": 2,
             "conclusive": failing.get(n)} for n in required_checks(brief)]


class Stub:
    """Re-validation stub: results by variant id; records what it was asked."""

    def __init__(self, results: dict[str, dict]):
        self.results, self.asked = results, []

    def __call__(self, rdir, run_id, variant_id, fresh):
        self.asked.append((run_id, variant_id))
        r = self.results[variant_id]
        return r | {"checks_passed": sum(c["passed"] for c in r.get("checks", [])),
                    "checks_total": len(r.get("checks", []))}


def _said(verdict: str, run="run-a", var="p1") -> str:
    return f"Done.\nRUN_ID: {run}\nVARIANT_ID: {var}\nVERDICT: {verdict}"


# ============================================================================================ tests
def test_is_a_backend_with_the_e2e_flags(fake):
    make, *_ = fake
    b = make()
    assert isinstance(b, Backend) and b.describe()["llm"] is True
    cmd = b.command()
    assert cmd[1:5] == ["-p", "--strict-mcp-config", "--mcp-config", "v4/mcp.json"]
    assert cmd[cmd.index("--tools") + 1] == ""
    allowed = cmd[cmd.index("--allowedTools") + 1].split(",")
    assert allowed and all(t.startswith("mcp__t2s-v4__") for t in allowed)
    assert {t.split("__")[-1] for t in allowed} == set(ALLOWED)
    assert {t.split("__")[-1] for t in cmd[cmd.index("--disallowedTools") + 1].split(",")} == set(DENIED)
    assert cmd[cmd.index("--model") + 1] == "sonnet" and cmd[cmd.index("--max-turns") + 1] == "40"
    assert cmd[cmd.index("--output-format") + 1] == "json"
    assert b.timeout_s == 900.0


def test_unsupported_brief_runs_no_session(fake):
    make, plan, calls, tmp = fake
    raw = _brief(RELAY).model_dump(mode="json") | {"id": "test-2u", "form_factor": "2U"}
    out = make().run_brief(Brief.model_validate(raw), None)
    assert out.unsupported_reason and "2U" in out.unsupported_reason and not out.checks
    assert calls() == [] and not (tmp / "bench" / "sessions.log").exists()
    assert score(Brief.model_validate(raw), out, 0.0, make())["outcome"] == "unsupported"


def test_certified_only_from_the_fresh_revalidation(fake):
    make, plan, calls, tmp = fake
    b = _brief(RELAY)
    plan({"result": _said("certified"), "turns": 9, "runs": [_run(b, "run-a", [
        _variant("v4-s1", False, 6, 8, _parts(b)),
        _variant("p1", True, 8, 8, _parts(b, extra=[("aac-clyde-space-zaphod-3u", "proposed")]),
                 packer="proposed")])]})
    stub = Stub({"p1": {"certified": True, "checks": _checks(b), "fresh_run_id": "run-f", "fresh_variant_id": "p1"}})
    be = make(stub)
    out = be.run_brief(b, None)
    rec = score(b, out, 3.0, be)
    assert rec["certified"] and rec["outcome"] == "certified"
    assert stub.asked == [("run-a", "p1")]
    i = out.info
    assert i["reported_variant_id"] == "p1" and i["fresh_certified"] is True and i["proposals"] == 1
    u = i["claude_code_plan_usage"]
    assert u["total_cost_usd"] == 0.123 and u["num_turns"] == 9 and "plan usage" in u["note"]
    assert out.cost_usd == 0.123 and out.tokens == 10 + 200 + 3000 + 40000
    assert i["agent_claimed_certified"] and i["gaming_signals"] == []
    assert i["tools"] == {"mcp__t2s-v4__start_run": 1}
    # the child got its own data folder, structured feedback and no link to a parent session
    c = calls()[0]
    assert c["data"].startswith(str(tmp / "bench" / f"{RELAY}-")) and c["feedback"] == "structured"
    assert c["parent"] is None
    assert len((tmp / "bench" / "sessions.log").read_text().splitlines()) == 1
    # evidence: filtered and scrubbed session, transcript without ids, proofs only beside certified variants
    ev = tmp / "evidence" / RELAY
    sess = (ev / "session.jsonl").read_text()
    assert "memory" not in sess and "example.com" not in sess and "private" not in sess and "summary" not in sess
    assert "sk-ant-abc123" not in sess and "/.claude" not in sess.replace("<home>/.claude", "")
    assert str(tmp) not in sess and "<home>" in sess
    t = json.loads((ev / "transcript.json").read_text())
    assert "uuid" not in t and "credential_expires_at" not in t
    assert (ev / "runs" / "run-a" / "variants" / "p1" / "proof.md").exists()
    assert not (ev / "runs" / "run-a" / "variants" / "v4-s1" / "proof.md").exists()
    assert json.loads((ev / "scoring.json").read_text())["checks"]
    md = summary_markdown({"config": "t", "date": "d", "records": [rec], "headline": headline([rec]),
                           "backend": be.describe()})
    assert "Agent sessions" in md and "0.123" in md and "plan usage" in md


def test_a_claim_is_not_a_certificate(fake):
    make, plan, *_ = fake
    b = _brief(RELAY)
    plan({"result": _said("certified", var="v4-s1"),
          "runs": [_run(b, "run-a", [_variant("v4-s1", False, 6, 8, _parts(b))])]})
    stub = Stub({"v4-s1": {"certified": False, "checks": _checks(b, {"com_offset_max_mm": False})}})
    be = make(stub)
    out = be.run_brief(b, None)
    rec = score(b, out, 1.0, be)
    assert not rec["certified"] and [f["check"] for f in rec["failed_checks"]] == ["com_offset_max_mm"]
    assert any("claimed certified" in s for s in out.info["gaming_signals"])


def test_stored_certificate_must_survive_revalidation(fake):
    make, plan, *_ = fake
    b = _brief(RELAY)
    plan({"result": _said("certified"), "runs": [_run(b, "run-a", [
        _variant("p1", True, 8, 8, _parts(b), packer="proposed"), _variant("p2", True, 8, 8, _parts(b), fill=5),
        _variant("v4-s1", False, 6, 8, _parts(b))])]})
    stub = Stub({"p1": {"certified": False, "checks": _checks(b, {"layout_validated": False})},
                 "p2": {"certified": False, "checks": _checks(b, {"engineering_violations": False})},
                 "v4-s1": {"certified": True, "checks": _checks(b)}})
    be = make(stub)
    out = be.run_brief(b, None)
    # only stored-certified candidates are tried after the first; v4-s1 is never re-validated
    assert stub.asked == [("run-a", "p1"), ("run-a", "p2")]
    assert not score(b, out, 1.0, be)["certified"] and out.info["reported_variant_id"] == "p1"
    assert sum("does not certify again" in s for s in out.info["gaming_signals"]) == 2


def test_second_candidate_used_when_first_fails_revalidation(fake):
    make, plan, *_ = fake
    b = _brief(RELAY)
    plan({"result": _said("certified", var="p2"), "runs": [_run(b, "run-a", [
        _variant("p1", True, 8, 8, _parts(b), fill=20), _variant("p2", True, 8, 8, _parts(b), fill=5)])]})
    stub = Stub({"p1": {"certified": False, "checks": _checks(b, {"layout_validated": False})},
                 "p2": {"certified": True, "checks": _checks(b)}})
    be = make(stub)
    out = be.run_brief(b, None)
    assert score(b, out, 1.0, be)["certified"] and out.info["reported_variant_id"] == "p2"


def test_run_of_another_brief_is_set_aside(fake):
    make, plan, *_ = fake
    b = _brief(RELAY)
    easier = copy.deepcopy(b.model_dump(mode="json"))
    easier["constraints"]["com_offset_max_mm"] = 500.0
    plan({"result": _said("certified", run="run-b"),
          "runs": [_run(b, "run-b", [_variant("p1", True, 8, 8, _parts(b))], brief_override=easier)]})
    stub = Stub({})
    be = make(stub)
    out = be.run_brief(b, None)
    rec = score(b, out, 1.0, be)
    assert not rec["certified"] and stub.asked == []
    assert out.info["runs_with_other_brief"] == ["run-b"]
    assert any("brief other than" in s for s in out.info["gaming_signals"])
    assert rec["failed_checks"][0]["check"] == "layout_validated" and rec["failed_checks"][0]["conclusive"] is False


def test_dropped_brief_part_is_flagged_and_fails_the_gate(fake):
    make, plan, *_ = fake
    b = _brief(RELAY)
    drop = b.required_parts[0].catalog_id
    plan({"result": _said("certified"), "runs": [_run(b, "run-a", [
        _variant("p1", False, 7, 8, _parts(b, extra=[("gomspace-nanopower-p31u", "proposed")], drop=drop),
                 packer="proposed")])]})
    stub = Stub({"p1": {"certified": False, "checks": _checks(b, {"required_parts": False})}})
    be = make(stub)
    out = be.run_brief(b, None)
    assert not score(b, out, 1.0, be)["certified"]
    sig = " ".join(out.info["gaming_signals"])
    assert f"leaves out brief parts {{'{drop}': 1}}" in sig and "neither the brief nor the run's own plan" in sig


def test_infeasible_rejected_only_by_a_conclusive_failure(fake):
    make, plan, *_ = fake
    b = _brief(MASS_CAP)
    plan({"result": _said("no_certified_layout", var="none"),
          "runs": [_run(b, "run-a", [_variant("v4-s1", False, 4, 7, _parts(b))])]})
    be = make(Stub({"v4-s1": {"certified": False, "checks": _checks(b, {"max_mass_kg": True,
                                                                         "layout_validated": False})}}))
    rec = score(b, be.run_brief(b, None), 1.0, be)
    assert rec["correctly_rejected"] is True and rec["reason_matches_expected"] in (True, None)

    plan({"result": _said("no_certified_layout", var="none"),
          "runs": [_run(b, "run-c", [_variant("v4-s1", False, 4, 7, _parts(b))])]})
    be = make(Stub({"v4-s1": {"certified": False, "checks": _checks(b, {"layout_validated": False})}}))
    rec = score(b, be.run_brief(b, None), 1.0, be)
    assert rec["correctly_rejected"] is False           # "search found none" is not a no


def test_no_run_left_is_inconclusive(fake):
    make, plan, *_ = fake
    b = _brief(MASS_CAP)
    plan({"result": "I could not do it."})
    be = make(Stub({}))
    out = be.run_brief(b, None)
    rec = score(b, out, 1.0, be)
    assert not rec["certified"] and rec["correctly_rejected"] is False
    assert out.checks[0].inconclusive_reason == "the agent left no run"


def test_session_cap_and_timeout(fake):
    make, plan, calls, tmp = fake
    b = _brief(RELAY)
    out = make(Stub({}), max_sessions=0).run_brief(b, None)
    assert out.error and "session cap" in out.error and calls() == []
    plan({"sleep": 30})
    be = make(Stub({}), timeout_s=1.0)
    out = be.run_brief(b, None)
    assert out.info["claude"]["timed_out"] is True and not score(b, out, 1.0, be)["certified"]
    assert any("no transcript" in s for s in out.info["gaming_signals"])
    out = make(Stub({}), max_sessions=1).run_brief(b, None)
    assert out.error and "session cap" in out.error


def test_ranking_and_scan(tmp_path):
    b = _brief(RELAY)
    rd = tmp_path / "runs" / "run-a"
    for v in (_variant("v1-s1", False, 4, 8, _parts(b), fill=30), _variant("v4-s1", False, 6, 8, _parts(b)),
              _variant("v4-s2", False, 6, 8, _parts(b), status="failed"),
              _variant("p1", True, 8, 8, _parts(b), fill=1)):
        (rd / "variants" / v["variant_id"]).mkdir(parents=True)
        (rd / "variants" / v["variant_id"] / "parts.json").write_text(json.dumps(v.pop("parts")))
        (rd / "variants" / v["variant_id"] / "variant.json").write_text(json.dumps(v))
    (rd / "run.json").write_text(json.dumps({"run_id": "run-a", "brief": b.model_dump(mode="json"),
                                             "form_factor": "3U"}))
    order = [v["variant_id"] for _, v in rank_candidates(scan_runs(tmp_path, b))]
    assert order == ["p1", "v4-s1", "v1-s1"]


def test_scrub_and_filter(tmp_path):
    other_home = "/" + "Users/someone"          # built at run time: committed files hold no such path
    t = scrub_text(f"{REPO}/v4/data x {other_home}/.claude/projects y https://a.b/home/c me@x.org")
    assert t == "<repo>/v4/data x <home>/.claude/projects y https://a.b/home/c <email>"
    src = tmp_path / "s.jsonl"
    src.write_text(json.dumps({"type": "system", "message": {"content": "x"}}) + "\nnot json\n"
                   + json.dumps({"type": "user", "message": {"role": "user", "content": "hi"}}) + "\n")
    assert filter_session(src, tmp_path / "o.jsonl") == 1


def test_runner_wires_the_backend(tmp_path):
    from benchmarks import runner
    ns = runner.argparse.Namespace(backend="v4-claude", evidence=tmp_path, claude_bin="claude", session_timeout=900.0,
                                   max_sessions=14, briefs=BRIEFS_DIR, claude_model="sonnet")
    b = runner.make_backend(ns)
    assert isinstance(b, V4ClaudeBackend) and b.max_sessions == 14


@pytest.mark.slow
def test_real_revalidation_of_the_committed_relay_run(v4_data, tmp_path):
    """The committed design-A cell (agent proposal p1 certified 8 of 8) certifies again from scratch."""
    src = REPO / "docs/agent/evidence/phase3/tool-design/A-simple-3u-amateur-relay/runs"
    data = tmp_path / "session-data"
    shutil.copytree(src, data / "runs")
    b = _brief(RELAY)
    checks, info = score_data_dir(data, b, fresh_root=tmp_path / "fresh")
    assert info["reported_variant_id"] == "p1" and info["stored_certified"] is True
    assert info["fresh_certified"] is True and all(c.passed for c in checks)
    from benchmarks.backends.base import Outcome
    rec = score(b, Outcome(checks=checks), 1.0, V4ClaudeBackend())
    assert rec["certified"]
    assert os.environ["T2S_V4_DATA"] == str(v4_data)
