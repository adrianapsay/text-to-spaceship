"""The API client behind the MCP server and the CLI (t2s.client): its calls and short summaries, against the real app."""
from __future__ import annotations

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from t2s.api.app import create_app
from t2s.client import mcp_server
from t2s.client.core import T2S, T2SError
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


def test_statement_questions_and_defaults(api):
    d = api.start_design(WILDFIRES)
    assert {f["qid"] for f in d["understood"]} >= {"mission.type", "target.region"}
    q = d["next_question"]
    assert q["qid"] in d["still_open"] and q["prompt"] and "default_why" in q
    nxt = api.answer(d["design_id"], q["qid"], q["default"])
    assert q["qid"] not in nxt["still_open"]
    done = api.accept_defaults(d["design_id"])
    assert done["completeness"]["complete"]
    sources = {r["source"] for r in done["requirements"]}
    assert "statement" in sources


def test_design_summary_is_short_and_keeps_the_reasons(api):
    did = api.start_design(WILDFIRES)["design_id"]
    api.accept_defaults(did)
    s = api.design(did)
    assert len(json.dumps(s)) < 12_000                      # the raw analysis is ~90 KB
    assert s["size"] and s["size_why"] and s["overall"]
    assert all(p["why"] for p in s["picks"])
    assert all(c["status"] in ("incompatible", "unknown") for c in s["problems"])
    one = s["picks"][0]["slot"]
    assert api.design(did, f"slot:{one}")["alternatives"] is not None
    assert api.design(did, "calcs")["calcs"][0]["unit"] is not None
    with pytest.raises(T2SError, match="unknown detail"):
        api.design(did, "everything")


def test_catalog_search_and_choose_part(api):
    did = api.start_design(WILDFIRES)["design_id"]
    api.accept_defaults(did)
    hits = api.catalog(text="clyde 3U structure")
    assert hits["count"] >= 1 and all("Clyde" in c["name"] for c in hits["components"])
    assert "aac-clyde-space-zaphod-3u" in {c["id"] for c in hits["components"]}
    radios = api.catalog(category="radio")["components"]
    assert radios and all(c["category"] == "radio" for c in radios)
    s = api.choose_part(did, "propulsion", None)            # an empty slot stays empty; the design comes back
    assert "propulsion" in s["empty_slots"]


def test_send_refusal_reads_as_the_apps_reason(api):
    """The default wildfire design picks an ADCS unit too long for a 3U: the app refuses with the reason."""
    did = api.start_design(WILDFIRES)["design_id"]
    api.accept_defaults(did)
    try:
        out = api.send(did)
    except T2SError as exc:
        assert "cannot place" in str(exc)
    else:
        assert out["project"].startswith("builder-") and out["parts_sent"]


def test_status_and_empty_layout(api):
    st = api.status()
    assert st["search"] in ("IDLE", "SEARCHING", "PAUSED") and st["progress"]["status"]
    assert api.layout()["best"] is None


def test_app_down_says_how_to_start_it():
    with pytest.raises(T2SError, match="start.sh"):
        T2S(url="http://127.0.0.1:9").status()


def test_mcp_tools_are_listed_and_errors_reach_claude(monkeypatch):
    names = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    assert {"start_design", "get_design", "choose_part", "send_to_layout", "run_layout", "get_layout"} <= names
    monkeypatch.setattr(mcp_server, "api", T2S(url="http://127.0.0.1:9"))
    with pytest.raises(Exception, match="start.sh"):
        asyncio.run(mcp_server.mcp.call_tool("app_status", {}))


def test_a_cut_design_name_never_ends_on_a_dangling_word():
    from t2s.api.builder import short_name
    assert short_name("i want to make a satellite that can track storms or atmospheric temperatures", 52) == \
        "i want to make a satellite that can track storms…"
    assert short_name("A short one.") == "A short one"


def test_parts_the_search_cannot_use_are_named_with_the_reason():
    from t2s.client.core import _left_out
    parts = [{"name": "wheel (1)", "status": "VALID"}, {"name": "rod", "status": "REPAIRED"},
             {"name": "wheel (2)", "status": "WITHHELD", "status_detail": "analysis failed"},
             {"name": "bracket", "status": "NEEDS_UNITS", "status_detail": "confirm the units"}]
    assert _left_out(parts) == [{"name": "wheel (2)", "status": "WITHHELD", "reason": "analysis failed"},
                                {"name": "bracket", "status": "NEEDS_UNITS", "reason": "confirm the units"}]
