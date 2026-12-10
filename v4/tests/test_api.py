"""REST smoke tests (FastAPI TestClient): each /api/v4 route gives what the service operation gives.

Jobs run inline (T2S_V4_WORKERS=0) and data goes to a temporary folder.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from t2s_v4 import service as S
from t2s_v4.api import app

REPO = Path(__file__).resolve().parents[2]
SLICE = "benchmarks/briefs/simple-3u-amateur-relay.json"


@pytest.fixture
def client(v4_data):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def run_id(client, small_brief):
    r = client.post("/api/v4/runs", json={"brief": small_brief, "budget_evals": 300})
    assert r.status_code == 200, r.text
    return r.json()["run_id"]


def test_routes_call_only_the_service():
    """api.py imports the service, the contract and paths; routes reach the engine only through service.call."""
    tree = ast.parse((REPO / "v4" / "server" / "t2s_v4" / "api.py").read_text())
    rel = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.level == 1]
    imported = {n.module for n in rel if n.module} | {a.name for n in rel if not n.module for a in n.names}
    assert imported <= {"contract", "paths", "service", "engine"}
    routes = {r.path for r in app.routes if getattr(r, "path", "").startswith("/api/v4")}
    assert len(routes) == 27      # 11 for the 3b operations + get_variant, build log, POST /api/v4/parts, GET /api/v4/catalog,
    #                               GET .../variants/{variant_id}/steps (get_steps), GET /api/v4/files/... (written files),
    #                               and the live view's GET /api/v4/activity and GET .../variants/{variant_id}/live
    #                               (GET /api/v4/runs, recent runs, shares its path with POST /api/v4/runs), and
    #                               GET /api/v4/packers (list_packers), POST /api/v4/packers/recommend, and
    #                               GET /api/v4/runs/{run_id}/pipeline (get_pipeline), POST /api/v4/briefs/check
    #                               (check_design), and .../structure, .../limits (one path each for POST and GET),
    #                               .../export and .../harness


def test_health(client):
    r = client.get("/api/v4/health")
    assert r.status_code == 200 and sorted(r.json()["operations"]) == sorted(S.FUNCTIONS)
    assert "not flight-qualified" in r.json()["labels"]


def test_validate(client):
    r = client.post("/api/v4/briefs/validate", json={"brief": SLICE})
    assert r.status_code == 200 and r.json() == S.call("validate_brief", {"brief": SLICE})
    r = client.post("/api/v4/briefs/validate", json={"brief": SLICE, "extra": 1})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_argument"


def test_run_routes(client, run_id):
    g = client.get(f"/api/v4/runs/{run_id}")
    assert g.status_code == 200 and g.json()["status"] == "done"
    assert g.json() == S.call("get_run", {"run_id": run_id})
    tail = client.get(f"/api/v4/runs/{run_id}", params={"since_seq": g.json()["last_seq"] - 1, "wait_s": 0}).json()
    assert len(tail["events"]) == 1
    cmp_ = client.get(f"/api/v4/runs/{run_id}/compare")
    assert cmp_.status_code == 200 and cmp_.json() == S.call("compare_variants", {"run_id": run_id})
    vid = cmp_.json()["rows"][0]["variant_id"]
    c = client.post(f"/api/v4/runs/{run_id}/variants/{vid}/certify")
    assert c.status_code == 200 and c.json() == S.call("certify_layout", {"run_id": run_id, "variant_id": vid})
    e = client.get(f"/api/v4/runs/{run_id}/variants/{vid}/checks/max_mass_kg")
    assert e.status_code == 200 and e.json()["unit"] == "kg"
    b = client.get(f"/api/v4/runs/{run_id}/variants/{vid}/outputs/bom")
    assert b.status_code == 200 and b.json()["kind"] == "bom" and b.json()["rows"]
    gen = client.post(f"/api/v4/runs/{run_id}/variants", json={"form_factor": "6U", "seeds": 1, "packers": ["V4"],
                                                              "budget_evals": 200})
    assert gen.status_code == 200 and gen.json()["variant_ids"] == ["v4-s1-6u"]
    parts = [{"part_id": "gomspace-nanomind-a3200"}, {"part_id": "spacemanic-celeste"}]
    poses = [{"part_id": "gomspace-nanomind-a3200", "orient": 0, "position_mm": [0, 0, 0]},
             {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 2]}]
    p = client.post(f"/api/v4/runs/{run_id}/proposals", json={"parts": parts, "poses": poses})
    assert p.status_code == 200 and p.json() == {"variant_id": "p1"}
    via = client.post("/api/v4/call/compare_variants", json={"run_id": run_id})
    assert via.status_code == 200 and via.json() == S.call("compare_variants", {"run_id": run_id})


def test_get_variant_route(client, run_id):
    r = client.get(f"/api/v4/runs/{run_id}/variants/v4-s1")
    assert r.status_code == 200 and r.json() == S.call("get_variant", {"run_id": run_id, "variant_id": "v4-s1"})
    body = r.json()
    assert set(body) == {"run_id", "brief_rev", "stale", "variant", "parts", "envelope", "labels", "hardware"}
    assert body["envelope"]["form_factor"] == "3U" and body["variant"]["placements"]
    r = client.get(f"/api/v4/runs/{run_id}/variants/zz")
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_variant"
    r = client.get("/api/v4/runs/run-nope/variants/v4-s1")
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_run"


def test_error_statuses(client, run_id, small_brief):
    r = client.get("/api/v4/runs/run-nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_run"
    r = client.get(f"/api/v4/runs/{run_id}/variants/v4-s1/checks/nope")
    assert r.status_code == 404 and "layout_validated" in r.json()["error"]["valid_values"]
    r = client.post(f"/api/v4/runs/{run_id}/variants/zz/certify")
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_variant"
    r = client.get(f"/api/v4/runs/{run_id}", params={"wait_s": 99})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_argument"
    r = client.post("/api/v4/runs", json={"brief": dict(small_brief, form_factor="2U")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_brief"
    r = client.post("/api/v4/runs", json={"brief": dict(small_brief, id="Bad Id")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_brief"
    r = client.post(f"/api/v4/runs/{run_id}/variants", json={"form_factor": "6U", "run_id": "other"})
    assert r.status_code == 400
    r = client.post("/api/v4/call/nope", json={})
    assert r.status_code == 400 and "get_run" in r.json()["error"]["valid_values"]
    r = client.get(f"/api/v4/runs/{run_id}/variants/v4-s1/outputs/drawings")
    assert r.status_code == 400


def test_written_files_serve_the_run_record_and_nothing_outside(client, run_id):
    """The run record page and the run files it links to are served read-only, side by side, so its relative links
    work from the app; paths that leave the two folders are refused."""
    out = S.call("generate_build_log", {"run_id": run_id})
    assert "error" not in out, out
    r = client.get(f"/api/v4/files/buildlogs/{run_id}/index.html")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert r.content == Path(out["path"]).read_bytes()
    assert client.head(f"/api/v4/files/buildlogs/{run_id}/index.html").status_code == 200   # the story checks with HEAD
    r = client.get(f"/api/v4/files/runs/{run_id}/events.jsonl")
    assert r.status_code == 200
    for bad in (f"/api/v4/files/runs/{run_id}/nope.json", "/api/v4/files/runs/..%2F..%2Fpyproject.toml",
                "/api/v4/files/buildlogs/%2E%2E/runs", "/api/v4/files/other/x"):
        assert client.get(bad).status_code in (400, 404), bad   # 400 is the app's invalid_argument for an unknown area
