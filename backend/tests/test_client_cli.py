"""The t2s command (t2s.client.cli) against the real app: readable text by default, the same JSON as MCP with --json."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from t2s.api.app import create_app
from t2s.client.cli import main
from t2s.client.core import T2S
from t2s.service.coordinator import Coordinator
from t2s.service.project import ProjectStore

WILDFIRES = "A 3U CubeSat that images California wildfires from a sun-synchronous orbit"


@pytest.fixture()
def api(tmp_path):
    store = ProjectStore("start", root=tmp_path / "projects")
    coord = Coordinator(store, workers=False, auto_start=False)
    coord.use_cpsat = False
    coord.auto_ladder = False
    app = create_app(coord, builder_root=tmp_path / "builder")
    with TestClient(app) as client:
        yield T2S(client=client)


def run(api, capsys, *argv) -> tuple[int, str, str]:
    code = main(list(argv), api=api)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_new_design_reads_the_statement_and_asks_the_next_question(api, capsys):
    code, out, _ = run(api, capsys, "design", "new", WILDFIRES)
    assert code == 0
    assert "understood mission.type = earth_observation" in out
    assert "Next question (mission.fidelity)" in out and "t2s design answer" in out


def test_defaults_then_show_lists_parts_and_problems(api, capsys):
    code, out, _ = run(api, capsys, "--json", "design", "new", WILDFIRES)
    did = json.loads(out)["design_id"]
    code, out, _ = run(api, capsys, "design", "defaults", did)
    assert code == 0
    code, out, _ = run(api, capsys, "design", "show", did)
    assert code == 0
    assert out.startswith(f"{did}  3U") and "\nParts\n" in out and "\nProblems\n" in out
    assert "not flight-ready" in out


def test_choose_none_and_json_matches_the_mcp_summary(api, capsys):
    _, out, _ = run(api, capsys, "--json", "design", "new", WILDFIRES, "--defaults")
    did = json.loads(out)["design_id"]
    code, out, _ = run(api, capsys, "--json", "design", "choose", did, "propulsion", "none")
    assert code == 0 and "propulsion" in json.loads(out)["empty_slots"]
    assert json.loads(out) == api.design(did)


def test_catalog_answer_and_refusal(api, capsys):
    code, out, _ = run(api, capsys, "catalog", "--category", "adcs_unit")
    assert code == 0 and "bct-xact-15" in out
    _, out, _ = run(api, capsys, "--json", "design", "new", WILDFIRES)
    did = json.loads(out)["design_id"]
    code, out, _ = run(api, capsys, "design", "answer", did, "mission.fidelity", "conceptual")
    assert code == 0 and "Next question" in out
    code, _, err = run(api, capsys, "design", "answer", did, "no.such.question", "1")
    assert code == 1 and err.startswith("t2s: ")


def test_app_down_exits_1_with_how_to_start_it(capsys):
    code, _, err = run(T2S(url="http://127.0.0.1:9"), capsys, "status")
    assert code == 1 and "start.sh" in err
