"""The live view's backend: the activity feed (t2s-activity/1) and the live packing lines (t2s-live-steps/1).

Activity: seq with no gaps across processes, begin and end lines, the browser's own reads not logged, `reason` from
MCP and the CLI into the line, no home path or user name in it, and GET /api/v4/activity with its long-poll.
Live lines: written while a real small pack runs (inline, T2S_V4_WORKERS=0), in the variant's own Placement shape,
the last one equal to the stored final layout; the throttle; and GET .../live with its long-poll and `done`.
"""
from __future__ import annotations

import asyncio
import getpass
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from t2s_v4 import activity as A
from t2s_v4 import cli
from t2s_v4 import contract as C
from t2s_v4 import mcp_server as M
from t2s_v4 import service as S
from t2s_v4.api import app
from t2s_v4.engine import live as L
from t2s_v4.engine.steps import Improvement
from t2s_v4.runs import RunDir

REPO = Path(__file__).resolve().parents[2]
SLICE = "benchmarks/briefs/simple-3u-amateur-relay.json"
BROWSER = {"X-T2S-Client": "browser"}


def lines() -> list[dict]:
    p = A.path()
    if not p.is_file():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


@pytest.fixture
def client(v4_data):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def packed(tmp_path_factory):
    """One finished inline run of the small brief (6 variants, budget 300), started over "mcp" with a reason."""
    from conftest import SMALL_BRIEF
    mp = pytest.MonkeyPatch()
    data = tmp_path_factory.mktemp("live") / "v4data"
    mp.setenv("T2S_V4_DATA", str(data))
    mp.setenv("T2S_V4_WORKERS", "0")
    # the begin line comes after BEGIN_AFTER_S; a warm small run can finish inside 1 s, so wait less here
    mp.setattr(A, "BEGIN_AFTER_S", 0.05)
    out = S.call("start_run", {"brief": dict(SMALL_BRIEF), "budget_evals": 300}, via="mcp",
                 reason="Seeing whether the two boards fit a 3U.")
    assert "error" not in out, out
    yield {"run_id": out["run_id"], "data": data, "mp": mp}
    mp.undo()


# ============================================================================================ activity: the file
APPEND_SCRIPT = """
import sys
from t2s_v4 import activity
for i in range(int(sys.argv[1])):
    activity.append({"via": "cli", "op": "list_catalog", "phase": "end", "run_id": None, "variant_id": None,
                     "reason": None, "args": {"i": i, "who": sys.argv[2]}, "ok": True, "summary": "x", "error": None,
                     "ms": 0})
"""


def test_seq_has_no_gaps_across_processes(v4_data):
    """Four processes append at once (flock around read-last-seq + append): seq is 1..N, every line whole."""
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(REPO / "v4" / "server"), str(REPO),
                                                         str(REPO / "backend" / "src")])}
    per, procs = 40, []
    for w in range(4):
        procs.append(subprocess.Popen([sys.executable, "-c", APPEND_SCRIPT, str(per), f"w{w}"], env=env))
    for i in range(per):             # and this process too
        A.append({"via": "rest", "op": "get_run", "phase": "end", "run_id": None, "variant_id": None, "reason": None,
                  "args": {"i": i}, "ok": True, "summary": "x", "error": None, "ms": 0})
    assert all(p.wait(120) == 0 for p in procs)
    got = lines()
    assert [x["seq"] for x in got] == list(range(1, 5 * per + 1))
    for w in range(4):
        assert sorted(x["args"]["i"] for x in got if x["args"].get("who") == f"w{w}") == list(range(per))
    assert A.last_seq() == 5 * per


def test_a_torn_last_line_does_not_break_the_count(v4_data):
    A.append({"via": "rest", "op": "x", "phase": "end", "args": {}})
    with open(A.path(), "a", encoding="utf-8") as fh:
        fh.write('{"seq": 2, "ts": "half')                     # a writer killed mid-line
    line = A.append({"via": "rest", "op": "y", "phase": "end", "args": {}})
    assert line["seq"] == 2
    assert [x["seq"] for x in A.read(None)["items"]] == [1, 2]


# ============================================================================================ activity: logging calls
def test_fast_call_writes_only_an_end_line_with_a_summary(v4_data, monkeypatch):
    monkeypatch.setattr(A, "BEGIN_AFTER_S", 60.0)       # "fast" whatever the machine's load
    out = S.call("validate_brief", {"brief": SLICE}, via="rest")
    assert out["ok"]
    (x,) = lines()
    C.ActivityLine.model_validate(x)
    assert x["phase"] == "end" and x["ok"] is True and x["via"] == "rest" and x["op"] == "validate_brief"
    assert x["args"] == {"brief": SLICE, "brief_path": SLICE} and x["reason"] is None and x["error"] is None and x["ms"] >= 0
    assert x["summary"].startswith("The brief is valid") and x["ts"].endswith("Z")


def test_slow_call_writes_begin_then_end(v4_data, monkeypatch):
    monkeypatch.setattr(A, "BEGIN_AFTER_S", 0.05)

    def slow():
        time.sleep(0.4)
        return {"ok": True, "errors": [], "packs_in": "3U"}
    A.logged("validate_brief", {"brief": SLICE}, "mcp", "Checking it first.", slow)
    b, e = lines()
    assert (b["seq"], b["phase"], e["seq"], e["phase"]) == (1, "begin", 2, "end")
    assert b["op"] == e["op"] == "validate_brief" and b["reason"] == e["reason"] == "Checking it first."
    assert b["args"] == e["args"] and b["ok"] is None and b["ms"] is None and b["summary"] == "Checking a brief."
    assert e["ok"] is True and e["ms"] >= 400
    for x in (b, e):
        C.ActivityLine.model_validate(x)


def test_errors_are_logged_with_the_message_as_summary(v4_data):
    out = S.call("get_run", {"run_id": "run-nope"}, via="cli")
    assert out["error"]["code"] == "unknown_run"
    (x,) = lines()
    assert x["ok"] is False and x["error"]["code"] == "unknown_run" and x["summary"] == out["error"]["message"]
    assert x["run_id"] == "run-nope"


def test_in_process_calls_without_via_are_not_logged(v4_data):
    S.call("validate_brief", {"brief": SLICE})
    assert lines() == []


def test_run_and_variant_ids_come_from_the_answer(packed):
    rid = packed["run_id"]
    got = [x for x in lines() if x["op"] == "start_run"]
    assert len(got) == 2, [(x["phase"], x["ms"]) for x in got]
    begin, end = got
    assert (begin["phase"], end["phase"]) == ("begin", "end")         # an inline run takes more than a second
    assert end["run_id"] == rid and begin["run_id"] is None
    assert end["summary"] == f"Started run {rid} with 6 layouts packing in a 3U frame."
    assert begin["run_id"] is None       # start_run makes the run id, so its begin line cannot know it yet
    assert end["reason"] == "Seeing whether the two boards fit a 3U."
    assert end["args"]["brief"]["id"] == "test-3u-two-boards"          # a small brief is kept as its object


def test_large_brief_is_cut_to_id_title_and_mission(v4_data):
    from conftest import SMALL_BRIEF
    big = {**SMALL_BRIEF, "notes": "x" * 5000}
    S.call("validate_brief", {"brief": big}, via="rest")
    (x,) = lines()
    assert x["args"]["brief"] == {k: SMALL_BRIEF[k] for k in ("id", "title", "mission_summary", "form_factor")}
    S.call("validate_brief", {"brief": "z" * 3000}, via="rest")          # a long string (not JSON): cut
    assert len(lines()[-1]["args"]["brief"]) == A.MAX_STR


def test_summaries_are_plain_sentences(packed):
    rid = packed["run_id"]
    vid = "v4-s1"
    for op, args in [("certify_layout", {"run_id": rid, "variant_id": vid}), ("compare_variants", {"run_id": rid}),
                     ("get_run", {"run_id": rid}), ("get_variant", {"run_id": rid, "variant_id": vid}),
                     ("get_steps", {"run_id": rid, "variant_id": vid}),
                     ("list_catalog", {"query": "camera"})]:
        S.call(op, args, via="mcp")
        x = lines()[-1]
        assert x["op"] == op and x["ok"] is True and x["summary"].endswith("."), x["summary"]
        assert x["summary"] != f"{op} answered.", x["summary"]
    certify = [x for x in lines() if x["op"] == "certify_layout"][-1]["summary"]
    assert certify.startswith("The Search layout, try ") and "checks" in certify and "seed" not in certify


def test_no_home_path_or_user_name_in_the_feed(v4_data):
    home = os.path.expanduser("~")
    user = getpass.getuser()
    S.call("validate_brief", {"brief": str(REPO / SLICE)}, via="cli")
    S.call("validate_brief", {"brief": f"{home}/secret/{user}/brief.json"}, via="cli",
           reason=f"Trying the brief from {home}/Desktop, key sk-ant-abc123def.")
    text = A.path().read_text(encoding="utf-8")
    assert str(REPO) not in text and home not in text and "sk-ant-abc" not in text
    if len(user) >= 4:
        assert user not in text
    first, second = lines()
    assert first["args"]["brief"] == SLICE                  # relative to the repo root
    assert first["args"]["brief_path"] == SLICE
    assert second["args"]["brief_path"] == f"<home>/secret/{'<user>' if len(user) >= 4 else user}/brief.json"
    assert second["reason"].startswith("Trying the brief from <home>/Desktop")


# ============================================================================================ activity: via and reason
def test_browser_reads_are_not_logged_but_its_writes_are(client):
    assert client.get("/api/v4/catalog", params={"query": "camera"}, headers=BROWSER).status_code == 200
    assert client.get("/api/v4/runs/run-nope", headers=BROWSER).status_code == 404
    assert lines() == []
    assert client.post("/api/v4/briefs/validate", json={"brief": SLICE}, headers=BROWSER).status_code == 200
    assert client.get("/api/v4/catalog", params={"query": "camera"}).status_code == 200
    got = lines()
    assert [(x["via"], x["op"]) for x in got] == [("browser", "validate_brief"), ("rest", "list_catalog")]
    # the feed and the live lines are not operations, so reading them logs nothing
    client.get("/api/v4/activity")
    assert len(lines()) == 2


def test_rest_call_route_takes_a_reason(client):
    r = client.post("/api/v4/call/validate_brief", json={"brief": SLICE, "reason": "Checking it by hand."})
    assert r.status_code == 200 and r.json()["ok"]
    assert lines()[-1]["reason"] == "Checking it by hand."
    r = client.post("/api/v4/call/get_run", json={"run_id": "x", "reason": "Checking on it."})
    assert r.status_code == 404 and r.json()["error"]["code"] == "unknown_run"   # the reason is accepted; the run is not
    assert lines()[-1]["reason"] == "Checking on it."
    r = client.post("/api/v4/call/get_run", json={"run_id": "x", "colour": "blue"})
    assert r.status_code == 400                          # other unknown arguments are still refused


def mcp_call(steps):
    async def main():
        async with Client(M.mcp) as c:
            return await steps(c)
    return asyncio.run(main())


def test_reason_flows_from_mcp_into_the_feed(v4_data):
    async def steps(c):
        return await c.call_tool("validate_brief", {"brief": SLICE, "reason": "First I check the relay brief."})
    r = mcp_call(steps)
    assert not r.is_error and r.structured_content["ok"]
    (x,) = lines()
    assert x["via"] == "mcp" and x["op"] == "validate_brief" and x["reason"] == "First I check the relay brief."
    assert "reason" not in x["args"]


def test_reason_is_on_every_tool():
    """2026-11-16 demo run: list_catalog(category, reason) was refused ("Extra inputs are not permitted"). Agents give a
    reason on every call, so every tool takes the same optional reason, and the feed shows it."""
    tools = {t.name: t for t in mcp_call(lambda c: c.list_tools()).tools}
    assert set(A.REASON_OPS) == set(tools)
    for name, t in tools.items():
        props = t.input_schema["properties"]
        assert "reason" in props, name
        assert "reason" not in t.input_schema.get("required", [])
        assert "shown to the person" in props["reason"]["description"]
        assert props["reason"].get("maxLength") == 1000 or any(x.get("maxLength") == 1000 for x in props["reason"].get("anyOf", [])), name
    assert "give the person that link" in M.INSTRUCTIONS and "Every tool takes an optional `reason`" in M.INSTRUCTIONS


def test_a_reason_on_a_read_only_tool_is_accepted_and_shown(v4_data):
    r = mcp_call(lambda c: c.call_tool("list_catalog", {"category": "camera",
                                                        "reason": "Find an imager suited to wildfire detection."}))
    assert not r.is_error, r
    (x,) = lines()
    assert x["op"] == "list_catalog" and x["via"] == "mcp" and x["reason"] == "Find an imager suited to wildfire detection."
    assert "reason" not in x["args"]
    assert M.WATCH_URL.endswith("/") and "?run=" not in M.WATCH_URL


def test_cli_marks_its_calls_and_passes_reason(v4_data, capsys):
    assert cli.main(["validate", SLICE, "--reason", "Checking the relay brief from the terminal."]) == 0
    assert cli.main(["catalog", "--query", "camera", "--reason", "Looking for a camera."]) == 0
    v, c = lines()
    assert v["via"] == c["via"] == "cli"
    assert v["reason"] == "Checking the relay brief from the terminal." and c["reason"] == "Looking for a camera."


# ============================================================================================ activity: the endpoint
def _append(op="list_catalog"):
    return A.append({"via": "cli", "op": op, "phase": "end", "run_id": None, "variant_id": None, "reason": None,
                     "args": {}, "ok": True, "summary": "x", "error": None, "ms": 1})


def test_activity_endpoint_last_items_and_since(client):
    assert client.get("/api/v4/activity").json() == {"items": [], "last_seq": 0}
    for _ in range(5):
        _append()
    r = client.get("/api/v4/activity", params={"limit": 3}).json()
    assert [x["seq"] for x in r["items"]] == [3, 4, 5] and r["last_seq"] == 5
    r = client.get("/api/v4/activity", params={"since_seq": 1, "limit": 2}).json()
    assert [x["seq"] for x in r["items"]] == [2, 3] and r["last_seq"] == 3        # page forward from last_seq
    r = client.get("/api/v4/activity", params={"since_seq": 5}).json()
    assert r == {"items": [], "last_seq": 5}
    assert client.get("/api/v4/activity", params={"wait_s": 31}).status_code == 400


def test_activity_endpoint_long_polls(client):
    _append()
    t0 = time.monotonic()
    r = client.get("/api/v4/activity", params={"since_seq": 1, "wait_s": 0.6}).json()
    assert r == {"items": [], "last_seq": 1} and time.monotonic() - t0 >= 0.55
    threading.Timer(0.5, _append, args=("start_run",)).start()
    t0 = time.monotonic()
    r = client.get("/api/v4/activity", params={"since_seq": 1, "wait_s": 10}).json()
    took = time.monotonic() - t0
    assert [x["op"] for x in r["items"]] == ["start_run"] and r["last_seq"] == 2
    assert 0.4 <= took < 5


# ============================================================================================ live lines: a real pack
def _live(rid: str, vid: str) -> list[dict]:
    p = RunDir(rid).variant_dir(vid) / "steps.live.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]


def test_live_lines_of_a_real_pack_end_on_the_final_layout(packed):
    rid = packed["run_id"]
    rd = RunDir(rid)
    for vid in ("v1-s1", "v1-s2", "v1-s3", "v4-s1", "v4-s2", "v4-s3"):       # the run's own six
        v = rd.read_variant(vid)
        got = _live(rid, vid)
        assert got, vid
        for x in got:
            C.LiveLine.model_validate(x)
            assert ":" not in x["note"] and x["note"].endswith(".")
        assert [x["k"] for x in got] == list(range(1, len(got) + 1))
        assert all(a["evals"] <= b["evals"] for a, b in zip(got, got[1:]))
        assert all(x["evals_budget"] == 300 and x["placed"] == len(x["placements"]) for x in got)
        assert got[0]["moved"] == [p["part_id"] for p in got[0]["placements"]]       # all, on the first line
        last = got[-1]
        assert last["placements"] == [p.model_dump(mode="json") for p in v.placements], vid
        assert last["unplaced"] == v.unplaced and last["total"] == last["placed"] + len(last["unplaced"])
        # the story's last improvement is the same layout
        st = S.call("get_steps", {"run_id": rid, "variant_id": vid})
        assert st["search"]["improvements"][-1]["poses"] == {p["part_id"]: p for p in last["placements"]}


def test_live_lines_are_written_while_the_search_runs(packed, monkeypatch, tmp_path):
    """Pack one variant again and read the live file from inside the search: each line is on disk as soon as it is
    written, before the search ends."""
    from t2s_v4.engine import worker
    rid = packed["run_id"]
    seen = []
    real = L.LiveWriter._write

    def spy(self, imp):
        real(self, imp)
        seen.append(len(self.path.read_text(encoding="utf-8").splitlines()))
    monkeypatch.setattr(L.LiveWriter, "_write", spy)
    rd = RunDir(rid)
    job = {**_job(rd, "v4-s2"), "live_path": str(tmp_path / "steps.live.jsonl")}
    out = worker.run_job(job)
    assert out["status"] == "done" and out["live"]["lines"] == len(seen) >= 1
    assert seen == list(range(1, len(seen) + 1))           # each line on disk as soon as it is written
    assert out["live"]["improvements"] == out["steps"]["recorded"]
    assert out["live"]["write_s"] < max(0.5, 0.25 * out["pack_s"])
    final = [json.loads(x) for x in (tmp_path / "steps.live.jsonl").read_text().splitlines()][-1]
    assert final["placements"] == [p.model_dump(mode="json") for p in rd.read_variant("v4-s2").placements]


def _job(rd: RunDir, vid: str) -> dict:
    """The pool job of a variant of the packed run, rebuilt the way service.core._launch builds it."""
    from t2s_v4.service import core
    run = rd.read_run()
    plan = core.plan_parts(core._brief(run), run.form_factor, builder_fill=True)
    key, recs, files = core._records(rd, run.form_factor, plan)
    v = rd.read_variant(vid)
    return dict(kind="pack", form_factor=run.form_factor, key=key, variant_id=vid, records=recs, files=files,
                container=None, out_dir=str(rd.variant_dir(vid)), packer=v.packer, seed=v.seed, budget_evals=300,
                wall_limit_s=120.0, poses=None, live_path=str(rd.variant_dir(vid) / "steps.live.jsonl"))


def test_proposal_with_poses_writes_no_live_file(packed):
    rid = packed["run_id"]
    v = S.call("get_variant", {"run_id": rid, "variant_id": "v4-s1"})["variant"]
    parts = [{"part_id": p, "qty": 1} for p in ("gomspace-nanomind-a3200", "spacemanic-celeste",
                                                "isispace-vhf-uhf-antenna-1u-3u")]
    out = S.call("propose_layout", {"run_id": rid, "parts": parts,
                                    "poses": [{k: p[k] for k in ("part_id", "orient", "position_mm")}
                                              for p in v["placements"]]})
    assert "error" not in out, out
    vid = out["variant_id"]
    assert not (RunDir(rid).variant_dir(vid) / "steps.live.jsonl").exists()
    with TestClient(app) as c:
        assert c.get(f"/api/v4/runs/{rid}/variants/{vid}/live").json() == {"items": [], "done": True}


# ============================================================================================ live lines: throttle
def _imp(evals, cv=0.0, g=1.0, unplaced=()):
    return Improvement(evals=evals, cv=cv, g=g, poses=[], pad_orients={}, unplaced=list(unplaced))


def test_throttle_writes_the_first_at_once_and_the_final_always(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(L.time, "monotonic", lambda: clock[0])
    w = L.LiveWriter(tmp_path / "steps.live.jsonl", {}, 1000, interval_s=0.2)
    w.improved(_imp(1, cv=1.0, unplaced=["a"]))          # written at once
    clock[0] += 0.05
    w.improved(_imp(2, cv=0.5))                          # waits
    w.improved(_imp(3, cv=0.0, g=2.0))                   # replaces the waiting one
    w.tick()
    assert w.k == 1
    clock[0] += 0.2
    w.tick()                                             # interval passed: the waiting one goes out
    assert w.k == 2
    clock[0] += 0.01
    w.improved(_imp(4, g=1.5))                           # the final best, still inside the interval
    w.close(final=True)
    got = [json.loads(x) for x in (tmp_path / "steps.live.jsonl").read_text().splitlines()]
    assert [x["evals"] for x in got] == [1, 3, 4] and [x["k"] for x in got] == [1, 2, 3]
    assert "left out" in got[0]["note"] and "drops by 0.5 to 1.5" in got[2]["note"]
    assert w.seen == 4


def test_a_failing_live_write_never_breaks_the_search(tmp_path):
    w = L.LiveWriter(tmp_path / "steps.live.jsonl", {}, 1000)
    bad = Improvement(evals=1, cv=0.0, g=1.0, poses=[("no-such-part", 0, [0, 0, 0])], pad_orients={}, unplaced=[])
    w.improved(bad)                                      # layout_rows cannot find the part: no line, no exception
    assert w.k == 0 and w.broken and "KeyError" in w.broken
    w.improved(_imp(2))
    w.close(final=True)
    assert w.k == 0 and (tmp_path / "steps.live.jsonl").read_text() == ""


# ============================================================================================ live lines: the endpoint
def test_live_endpoint_done_variant(packed):
    rid = packed["run_id"]
    with TestClient(app) as c:
        r = c.get(f"/api/v4/runs/{rid}/variants/v1-s1/live").json()
        C.LiveOut.model_validate(r)
        assert r["done"] is True and r["items"] == _live(rid, "v1-s1")
        k = r["items"][-1]["k"]
        t0 = time.monotonic()
        r = c.get(f"/api/v4/runs/{rid}/variants/v1-s1/live", params={"since_k": k, "wait_s": 5}).json()
        assert r == {"items": [], "done": True} and time.monotonic() - t0 < 2     # done: no waiting
        assert c.get(f"/api/v4/runs/{rid}/variants/nope/live").json()["error"]["code"] == "unknown_variant"
        assert c.get(f"/api/v4/runs/{rid}/variants/nope/live").status_code == 404
        assert c.get("/api/v4/runs/run-nope/variants/v1-s1/live").status_code == 404
        assert c.get(f"/api/v4/runs/{rid}/variants/v1-s1/live", params={"wait_s": 31}).status_code == 400


def test_live_endpoint_long_polls_while_packing(packed):
    """A variant still packing: the request waits for the next line, and done turns true with the final record."""
    rid = packed["run_id"]
    rd = RunDir(rid)
    src = rd.read_variant("v4-s1")
    vid = "v4-s9"
    rd.write_variant(C.VariantRecord(variant_id=vid, run_id=rid, brief_rev=1, packer="V4", seed=9, form_factor="3U",
                                     status="packing", verdict=C.variant_verdict("packing", False), certified=False,
                                     budget_evals=300))
    path = rd.variant_dir(vid) / "steps.live.jsonl"
    first, *rest = _live(rid, "v4-s1") * 2
    path.write_text(json.dumps(first) + "\n", encoding="utf-8")

    def more():
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({**rest[0], "k": 2}) + "\n")
            fh.write('{"k": 3, "half')                    # a line still being written is not served
    with TestClient(app) as c:
        url = f"/api/v4/runs/{rid}/variants/{vid}/live"
        r = c.get(url).json()
        assert [x["k"] for x in r["items"]] == [1] and r["done"] is False
        t0 = time.monotonic()
        r = c.get(url, params={"since_k": 1, "wait_s": 0.6}).json()
        assert r == {"items": [], "done": False} and time.monotonic() - t0 >= 0.55
        threading.Timer(0.5, more).start()
        t0 = time.monotonic()
        r = c.get(url, params={"since_k": 1, "wait_s": 10}).json()
        assert [x["k"] for x in r["items"]] == [2] and r["done"] is False and 0.4 <= time.monotonic() - t0 < 5
        rd.write_variant(src.model_copy(update={"variant_id": vid}))      # its final record lands
        assert c.get(url, params={"since_k": 2, "wait_s": 10}).json() == {"items": [], "done": True}


# ============================================================================================ through the process pool
@pytest.mark.slow
def test_live_lines_appear_before_the_variant_is_done_through_the_pool(tmp_path, monkeypatch):
    """A real run through the process pool: polling the live endpoint while it packs sees lines before done, the
    final line equals the stored layout, and the activity feed has the MCP-style begin and end of start_run."""
    from t2s_v4.engine import pool
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path / "v4data"))
    monkeypatch.setenv("T2S_V4_WORKERS", "2")
    try:
        out = S.call("start_run", {"brief": SLICE, "budget_evals": 3000}, via="mcp", reason="A real pool run.")
        assert "error" not in out, out
        rid = out["run_id"]
        early = {}
        with TestClient(app) as c:
            t0 = time.monotonic()
            while time.monotonic() - t0 < 600:
                g = c.get(f"/api/v4/runs/{rid}", headers=BROWSER).json()
                for vid in RunDir(rid).variant_ids():
                    r = c.get(f"/api/v4/runs/{rid}/variants/{vid}/live", headers=BROWSER).json()
                    if r["items"] and not r["done"]:
                        early.setdefault(vid, r["items"][0]["k"])
                if g["status"] == "done":
                    break
                time.sleep(0.1)
            assert g["status"] == "done"
            assert early, "no live line was seen before its variant was done"
            for vid in RunDir(rid).variant_ids():
                v = RunDir(rid).read_variant(vid)
                if v.status == "done":
                    r = c.get(f"/api/v4/runs/{rid}/variants/{vid}/live").json()
                    assert r["done"] and r["items"][-1]["placements"] == [p.model_dump(mode="json")
                                                                           for p in v.placements]
        ops = [(x["op"], x["phase"], x["via"]) for x in lines()]
        assert ops[0] == ("start_run", "end", "mcp") or ops[:2] == [("start_run", "begin", "mcp"),
                                                                    ("start_run", "end", "mcp")]
        assert not any(op == "get_run" for op, _, _ in ops)       # the browser's own polling is not in the feed
    finally:
        pool.shutdown(kill=True)


# ============================================================================================ coordinator additions
def test_brief_path_only_for_a_brief_given_as_a_path(v4_data, small_brief):
    S.call("validate_brief", {"brief": SLICE}, via="mcp")
    S.call("validate_brief", {"brief": small_brief}, via="mcp")
    S.call("validate_brief", {"brief": json.dumps(small_brief)}, via="mcp")
    a, b, c = lines()
    assert a["args"]["brief_path"] == SLICE
    assert "brief_path" not in b["args"] and "brief_path" not in c["args"]


def test_summaries_never_use_a_colon_construction(packed):
    rid = packed["run_id"]
    for vid in RunDir(rid).variant_ids():
        S.call("certify_layout", {"run_id": rid, "variant_id": vid}, via="mcp")
        S.call("explain_check", {"run_id": rid, "variant_id": vid, "check": "layout_validated"}, via="mcp")
    S.call("get_run", {"run_id": "run-nope"}, via="mcp")
    S.call("validate_brief", {"brief": {"format": "t2s-brief/1"}}, via="mcp")
    got = [x["summary"] for x in lines()]
    assert got and not [t for t in got if ": " in t or t.rstrip().endswith(":")], got
    assert A.no_colon("Layout v1: the frame. At 12:30, see http://x") == "Layout v1, the frame. At 12:30, see http://x"


def test_recent_runs_newest_first(client, small_brief):
    assert client.get("/api/v4/runs").json() == {"runs": []}
    ids = []
    for _ in range(2):
        r = client.post("/api/v4/runs", json={"brief": small_brief, "budget_evals": 50})
        ids.append(r.json()["run_id"])
        time.sleep(1.1)                     # run ids and created_at have one-second resolution
    out = client.get("/api/v4/runs", params={"limit": 5}).json()
    C.RunsOut.model_validate(out)
    assert [r["run_id"] for r in out["runs"]] == ids[::-1]
    top = out["runs"][0]
    assert top["title"] == small_brief["title"] and top["form_factor"] == "3U" and top["status"] == "done"
    assert top["started_at"][:4].isdigit() and "T" in top["started_at"]
    assert [r["run_id"] for r in client.get("/api/v4/runs", params={"limit": 1}).json()["runs"]] == ids[-1:]
    n = len(lines())
    client.get("/api/v4/runs", headers=BROWSER)
    assert len(lines()) == n                   # not an operation: never logged
    assert client.get("/api/v4/runs", params={"limit": 0}).status_code == 400


def test_variant_started_event_wakes_get_run_and_queued_live_is_empty(packed, monkeypatch, tmp_path):
    """Through a pool (stood in for by futures this test completes): a submitted variant stays queued, GET .../live
    answers 200 with no lines and done false, and when the worker starts (its live file appears) a variant.started
    event lands and wakes a get_run long-poll, before variant.packed."""
    from concurrent.futures import Future
    from t2s_v4.engine import pool
    rid = packed["run_id"]
    futs: dict[str, tuple[Future, dict]] = {}

    def fake_submit(job):
        f = Future()
        futs[job["variant_id"]] = (f, job)
        return f
    monkeypatch.setenv("T2S_V4_WORKERS", "2")
    monkeypatch.setattr(pool, "submit", fake_submit)
    out = S.call("generate_variants", {"run_id": rid, "form_factor": "3U", "seeds": 1, "packers": ["V4"],
                                       "budget_evals": 50})
    assert "error" not in out, out
    t0 = time.monotonic()
    while not futs and time.monotonic() - t0 < 5:
        time.sleep(0.02)
    (vid, (fut, job)), = futs.items()
    rd = RunDir(rid)
    time.sleep(0.6)
    assert rd.read_variant(vid).status == "queued"
    with TestClient(app) as c:
        r = c.get(f"/api/v4/runs/{rid}/variants/{vid}/live")
        assert r.status_code == 200 and r.json() == {"items": [], "done": False}
    last = rd.last_seq()
    got = {}
    th = threading.Thread(target=lambda: got.update(S.call("get_run", {"run_id": rid, "since_seq": last,
                                                                       "wait_s": 10})))
    th.start()
    time.sleep(0.3)
    t1 = time.monotonic()
    Path(job["live_path"]).touch()                         # what the worker does first thing
    th.join(10)
    assert time.monotonic() - t1 < 3
    (ev,) = [e for e in got["events"] if e["kind"] == "variant.started"]
    assert ev["variant_id"] == vid and ev["stage"] == "pack" and ev["data"] == {"packer": "V4", "seed": 1,
                                                                               "budget_evals": 50}
    # stored as written; get_run gives what people and agents read, named as the screens name it
    assert ev["summary"].startswith("The Search layout, try ") and ev["summary"].endswith(" started packing.")
    assert "seed" not in ev["summary"] and vid not in ev["summary"]
    assert rd.read_variant(vid).status == "packing"
    fut.set_result({"variant_id": vid, "status": "failed", "error": "stopped by the test"})
    t0 = time.monotonic()
    while rd.read_variant(vid).status != "failed" and time.monotonic() - t0 < 10:
        time.sleep(0.05)
    kinds = [e.kind for e in rd.events() if e.variant_id == vid]
    assert kinds.index("variant.started") < kinds.index("variant.packed") and kinds.count("variant.started") == 1


def test_inline_runs_have_one_variant_started_before_each_variant_packed(packed):
    events = RunDir(packed["run_id"]).events()
    for vid in ("v1-s1", "v1-s2", "v1-s3", "v4-s1", "v4-s2", "v4-s3"):
        kinds = [e.kind for e in events if e.variant_id == vid]
        assert kinds.count("variant.started") == 1 and kinds.index("variant.started") < kinds.index("variant.packed")
