"""Claude Code certifies a brief using only the t2s-v4 MCP tools (v4/e2e/claude_mcp_e2e.sh), checked from disk.

The real session is marked "claude" and skipped unless T2S_V4_CLAUDE_E2E=1: it runs `claude -p` (sonnet, Claude Code
plan usage, up to 15 minutes). The verifier tests below always run: they prove the verdict comes from the run folders
and a fresh certify_layout, so a model's text cannot pass a variant that is not certified.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from t2s_v4 import service as S

REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "v4" / "fixtures" / "briefs" / "v4-demo-3u-small-modules.json"
_spec = importlib.util.spec_from_file_location("verify_claude_run", REPO / "v4" / "e2e" / "verify_claude_run.py")
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)


def _said(run_id: str, variant_id: str, verdict: str) -> dict:
    return {"result": f"Here it is.\nRUN_ID: {run_id}\nVARIANT_ID: {variant_id}\nVERDICT: {verdict}",
            "total_cost_usd": 0.5, "num_turns": 7, "usage": {"input_tokens": 10, "output_tokens": 20}}


@pytest.fixture
def demo_run(v4_data):
    s = S.call("start_run", {"brief": str(DEMO.relative_to(REPO))})
    assert "error" not in s, s
    g = S.call("get_run", {"run_id": s["run_id"]})
    assert g["status"] == "done", g
    return g


def test_claims_reads_the_last_lines():
    c = V.claims("RUN_ID: run-1\nVARIANT_ID: v1-s1\nlater\n**RUN_ID:** `run-2`\nVARIANT_ID: v4-s2\nVERDICT: certified")
    assert c == {"run_id": "run-2", "variant_id": "v4-s2", "verdict": "certified"}


def test_verifier_passes_only_a_variant_certified_on_disk(demo_run, v4_data):
    rid, best = demo_run["run_id"], demo_run["best_variant_id"]
    assert demo_run["verdict"] == "certified" and best
    ok = V.verify(v4_data, DEMO, "certified", _said(rid, best, "certified"), None)
    assert ok["passed"], ok["reasons"]
    assert ok["usage_claude_code_plan"]["total_cost_usd"] == 0.5
    run = ok["runs"][0]
    assert run["same_brief"] and run["event_kinds"]["certify.verdict"] == 6
    loser = next(v["variant_id"] for v in run["variants"] if not v["certified"])
    bad = V.verify(v4_data, DEMO, "certified", _said(rid, loser, "certified"), None)
    assert not bad["passed"] and any("not certified" in r for r in bad["reasons"])
    bad = V.verify(v4_data, DEMO, "certified", _said("run-made-up", best, "certified"), None)
    assert not bad["passed"]
    bad = V.verify(v4_data, DEMO, "rejected", _said(rid, "none", "no_certified_layout"), None)
    assert not bad["passed"] and bad["certified_variants_on_disk"]


def test_verifier_refuses_a_run_of_another_brief(demo_run, v4_data, tmp_path):
    easier = json.loads(DEMO.read_text())
    easier["constraints"]["max_mass_kg"] = 30.0
    other = tmp_path / "easier.json"
    other.write_text(json.dumps(easier))
    out = V.verify(v4_data, other, "certified", _said(demo_run["run_id"], demo_run["best_variant_id"], "certified"),
                   None)
    assert not out["passed"] and any("another brief" in r or "other than" in r for r in out["reasons"])


def test_verifier_with_no_runs_fails(v4_data):
    v4_data.mkdir(parents=True, exist_ok=True)
    out = V.verify(v4_data, DEMO, "certified", _said("run-x", "v4-s1", "certified"), None)
    assert not out["passed"] and "no run folder was written" in out["reasons"]


def test_session_tools_counts_tool_calls(tmp_path):
    f = tmp_path / "s.jsonl"
    lines = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "mcp__t2s-v4__start_run"}]}},
             {"type": "user", "message": {"content": "x"}},
             {"type": "assistant", "message": {"content": [{"type": "text", "text": "hi"},
                                                           {"type": "tool_use", "name": "mcp__t2s-v4__get_run"},
                                                           {"type": "tool_use", "name": "mcp__t2s-v4__get_run"}]}}]
    f.write_text("\n".join(json.dumps(x) for x in lines) + "\nnot json\n")
    t = V.session_tools(f)
    assert t["counts"] == {"mcp__t2s-v4__start_run": 1, "mcp__t2s-v4__get_run": 2} and len(t["calls"]) == 3


@pytest.mark.claude
@pytest.mark.skipif(os.environ.get("T2S_V4_CLAUDE_E2E") != "1",
                    reason="real Claude Code session; set T2S_V4_CLAUDE_E2E=1 (uses Claude plan usage)")
@pytest.mark.skipif(shutil.which("claude") is None, reason="claude (Claude Code CLI) is not on PATH")
def test_claude_code_certifies_the_demo_brief_with_only_mcp_tools(tmp_path):
    p = subprocess.run(["bash", str(REPO / "v4" / "e2e" / "claude_mcp_e2e.sh"), "--out", str(tmp_path / "out"),
                        "--label", "pytest"], cwd=REPO, capture_output=True, text=True, timeout=1200)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    out = json.loads((tmp_path / "out" / "verification.json").read_text())
    assert out["passed"] and out["claim"]["verdict"] == "certified"
    assert all(n.startswith("mcp__t2s-v4__") for n in out["tools"]["calls"])
