"""list_catalog: the Builder catalog parts a brief can name, the same on every transport (service, REST, CLI, MCP)."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient
from t2s_v4 import briefs
from t2s_v4 import contract as C
from t2s_v4 import service as S
from t2s_v4.api import app

from test_mcp_tools import tool


def test_service_lists_the_whole_catalog_with_published_values_only():
    out = C.ListCatalogOut.model_validate(S.call("list_catalog", {}))
    from t2s.builder import catalog as K
    assert out.count == len(out.parts) == len(K.components())
    assert len({r.catalog_id for r in out.parts}) == out.count
    by = {r.catalog_id: r for r in out.parts}
    gecko = by["dragonfly-aerospace-gecko"]
    assert gecko.category == "camera" and gecko.role == "packed" and "payload" in gecko.subsystems
    assert gecko.mass_kg == K.mass_kg(K.by_id("dragonfly-aerospace-gecko")) and gecko.v4_can_pack
    assert by["isispace-vhf-uhf-antenna-1u-3u"].role == "external"
    frame = by["aac-clyde-space-zaphod-3u"]
    assert frame.role == "frame" and frame.frame_for == "3U" and frame.subsystems == ["structure"]
    for r in out.parts:                    # a packed part with no published size cannot be run, and says so
        assert r.v4_can_pack == (r.role != "packed" or r.dims_mm is not None)


def test_picker_jobs_are_ones_validate_brief_accepts(small_brief):
    """Every (part, job) pair the picker offers passes the brief's catalog check."""
    out = S.call("list_catalog", {"category": "radio"})
    assert out["count"] > 0 and {r["category"] for r in out["parts"]} == {"radio"}
    r = out["parts"][0]
    for job in r["subsystems"]:
        b = dict(small_brief, required_parts=[{"catalog_id": r["catalog_id"], "subsystem": job}])
        v, *_ = briefs.check(b)
        assert v.ok, (r["catalog_id"], job, v.errors)


def test_query_filters_and_bad_arguments():
    out = S.call("list_catalog", {"query": "CubeWheel cubespace"})
    assert out["count"] >= 1 and all("cubewheel" in r["catalog_id"] for r in out["parts"])
    assert S.call("list_catalog", {"query": "no-such-part-zzz"})["count"] == 0
    assert S.call("list_catalog", {"category": "x" * 41})["error"]["code"] == "invalid_argument"
    assert S.call("list_catalog", {"bogus": 1})["error"]["code"] == "invalid_argument"


def test_rest_cli_and_mcp_give_the_service_answer(capsys):
    want = S.call("list_catalog", {"category": "camera"})
    with TestClient(app) as c:
        r = c.get("/api/v4/catalog", params={"category": "camera"})
        assert r.status_code == 200 and r.json() == want
        assert c.get("/api/v4/catalog").json()["count"] == S.call("list_catalog", {})["count"]
        assert c.post("/api/v4/call/list_catalog", json={"category": "camera"}).json() == want
    from t2s_v4 import cli
    assert cli.main(["catalog", "--category", "camera", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == want
    assert cli.main(["catalog", "--query", "gecko"]) == 0
    assert "dragonfly-aerospace-gecko" in capsys.readouterr().out
    err, out = tool("list_catalog", {"category": "camera"})
    assert not err and out == want
    err, out = tool("list_catalog", {"category": "camera", "extra": 1})
    assert err
