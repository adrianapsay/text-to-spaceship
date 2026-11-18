"""'Watch it here' for agents: start_run and get_run carry an additive view_url to the V4 app's page for the run, on
the service, REST, MCP and the CLI, and the docs say it works only while the app runs on the same data folder."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from t2s_v4 import cli, contract as C, mcp_server
from t2s_v4 import service as S
from t2s_v4.service import core

REPO = Path(__file__).resolve().parents[2]


def test_view_url_default_and_override(monkeypatch):
    monkeypatch.delenv("T2S_V4_UI_URL", raising=False)
    assert core.view_url("run-20261115-000000-abcd") == "http://127.0.0.1:8769/?run=run-20261115-000000-abcd"
    monkeypatch.setenv("T2S_V4_UI_URL", "http://127.0.0.1:5801/")
    assert core.view_url("run-x") == "http://127.0.0.1:5801/?run=run-x"


def test_view_url_is_additive_and_optional():
    # outputs written before the field still validate, and the old keys are unchanged
    assert C.StartRunOut.model_validate({"run_id": "r", "brief_rev": 1, "job_id": "j"}).view_url is None
    assert set(C.StartRunOut.model_fields) == {"run_id", "brief_rev", "job_id", "view_url"}
    assert {"run_id", "status", "verdict", "brief_rev", "best_variant_id", "events", "last_seq"} < set(C.GetRunOut.model_fields)
    assert "same data folder" in C.StartRunOut.model_fields["view_url"].description


@pytest.fixture
def started(v4_data, small_brief, monkeypatch):
    monkeypatch.setenv("T2S_V4_UI_URL", "http://127.0.0.1:5801")
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 50})
    assert "error" not in out, out
    return out


def test_start_run_and_get_run_return_it(started):
    rid = started["run_id"]
    assert started["view_url"] == f"http://127.0.0.1:5801/?run={rid}"
    g = S.call("get_run", {"run_id": rid, "wait_s": 0})
    assert g["view_url"] == started["view_url"]


def test_rest_returns_it(started):
    from fastapi.testclient import TestClient
    from t2s_v4.api import app
    with TestClient(app) as client:
        body = client.get(f"/api/v4/runs/{started['run_id']}", params={"wait_s": 0}).json()
    assert body["view_url"] == started["view_url"]


def test_mcp_instructions_and_guide_say_when_the_link_works():
    assert "view_url" in mcp_server.INSTRUCTIONS and "same data folder" in mcp_server.INSTRUCTIONS
    guide = (REPO / "docs" / "USE-FROM-YOUR-AGENT.md").read_text(encoding="utf-8")
    assert "## Watch a run in the browser" in guide and "works only while the V4 app is running" in guide
    assert "T2S_V4_UI_URL" in guide


def test_cli_run_prints_watch_it_at(v4_data, capsys, monkeypatch):
    monkeypatch.setenv("T2S_V4_UI_URL", "http://127.0.0.1:5801")
    rc = cli.main(["run", str(REPO / "benchmarks" / "briefs" / "simple-3u-amateur-relay.json"), "--budget", "50"])
    out = capsys.readouterr().out
    assert rc == 0
    line = next(x for x in out.splitlines() if x.startswith("Watch it at "))
    assert line.startswith("Watch it at http://127.0.0.1:5801/?run=run-")
