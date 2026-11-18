"""Real step data (t2s-steps/1): recording during the search, thinning, the last frame equal to the final layout,
the unavailable answers, and get_steps the same on the service, REST, the CLI and MCP.

One small run is packed inline (T2S_V4_WORKERS=0) for the whole module; the jobs it sends to the pool are kept so
single variants can be packed again with and without recording.
"""
from __future__ import annotations

import asyncio
import json
import threading

import pytest
from fastapi.testclient import TestClient
from mcp import Client
from t2s_v4 import cli
from t2s_v4 import contract as C
from t2s_v4 import mcp_server as M
from t2s_v4 import service as S
from t2s_v4.api import app
from t2s_v4.engine import certify as E
from t2s_v4.engine import why
from t2s_v4.engine import pool, steps, worker
from t2s_v4.runs import RunDir

from conftest import SMALL_BRIEF


@pytest.fixture(scope="module")
def packed(tmp_path_factory):
    """One finished run of the small brief (6 variants, budget 300) and the pool jobs it made."""
    mp = pytest.MonkeyPatch()
    mp.setenv("T2S_V4_DATA", str(tmp_path_factory.mktemp("steps") / "v4data"))
    mp.setenv("T2S_V4_WORKERS", "0")
    jobs: list[dict] = []
    real = pool.submit

    def keep(job):
        jobs.append(job)
        return real(job)
    mp.setattr(pool, "submit", keep)
    out = S.call("start_run", {"brief": dict(SMALL_BRIEF), "budget_evals": 300})
    assert "error" not in out, out
    mp.setattr(pool, "submit", real)
    yield {"run_id": out["run_id"], "jobs": {j["variant_id"]: j for j in jobs}}
    mp.undo()


def _rows(rid: str) -> list[dict]:
    return S.call("compare_variants", {"run_id": rid})["rows"]


# ============================================================================================ recording
def test_every_packed_variant_has_steps_and_the_last_frame_is_the_final_layout(packed):
    rid = packed["run_id"]
    rows = _rows(rid)
    assert len(rows) == 6
    for r in rows:
        vid = r["variant_id"]
        st = S.call("get_steps", {"run_id": rid, "variant_id": vid})
        v = S.call("get_variant", {"run_id": rid, "variant_id": vid})["variant"]
        assert st["schema"] == "t2s-steps/1" and st["available"] is True and st["reason"] is None
        assert st["packer"] == v["packer"] and st["seed"] == v["seed"] and st["budget_evals"] == v["budget_evals"]
        final = {p["part_id"]: p for p in v["placements"]}
        order = [p["part_id"] for p in v["placements"]]
        se = st["search"]
        assert se["recorded"] >= se["kept"] >= 1 and se["dropped"] == se["recorded"] - se["kept"]
        assert se["improvements"][0]["index"] == 1 and se["improvements"][-1]["index"] == se["recorded"]
        last = se["improvements"][-1]
        assert last["poses"] == final and last["placed"] == order          # exactly the stored placements
        assert round(se["evals_total"]) == v["evals_used"]
        assert all(a["evals"] <= b["evals"] for a, b in zip(se["improvements"], se["improvements"][1:]))
        keys = [(i["score"]["cv"], i["score"]["g"]) for i in se["improvements"]]
        assert all(a > b for a, b in zip(keys, keys[1:])), "each improvement beats the one before"
        pl = st["placement"]
        assert pl["is_decoder_order"] is True and pl["order"] == order
        assert [f["pose"] for f in pl["frames"]] == v["placements"]
        assert all(f["note"] and ":" not in f["note"] for f in pl["frames"])
        assert "order the decoder placed" in pl["how"]
        assert (RunDir(rid).variant_dir(vid) / "steps.json").is_file()


def test_last_frame_says_what_the_certifier_says_of_the_centre_of_mass(packed):
    """Story review item 2: the last recorded frame is the final layout, so its note gives the certifier's own
    centre-of-mass excess and axis (the engineering failure's hint), never the search's sum over the axes."""
    rid = packed["run_id"]
    for r in _rows(rid):
        vid = r["variant_id"]
        st = S.call("get_steps", {"run_id": rid, "variant_id": vid})
        v = S.call("get_variant", {"run_id": rid, "variant_id": vid})["variant"]
        last = st["search"]["improvements"][-1]["note"]
        com = [f for f in v["failures"] if f["check"] == "engineering_violations" and f.get("unit") == "mm"
               and (f.get("hint") or {}).get("axis")]
        if com:
            h = com[0]["hint"]
            assert f"the centre of mass {h['mm']:.1f} mm outside the CDS box along {h['axis'][1:]}" in last, (vid, last)
        else:
            assert "outside the CDS box" not in last, (vid, last)
        assert "search's own estimate, all axes added" not in last


@pytest.mark.parametrize("vid", ["v4-s1", "v1-s1"])
def test_recording_does_not_change_the_search(packed, vid):
    """The same job packed without recording gives the same layout, and with recording the same steps."""
    job = packed["jobs"][vid]
    on = worker.run_job(dict(job))
    off = worker.run_job(dict(job, record_steps=False))
    assert on["status"] == off["status"] == "done" and "steps" not in off
    assert on["geometry"]["poses"] == off["geometry"]["poses"] and on["evals_used"] == off["evals_used"]
    last = on["steps"]["improvements"][-1]
    assert last["poses"] == on["geometry"]["poses"] and last["world"] == on["geometry"]["world"]
    # the recorded order is the decoder's: the PC/104 stack boards first, then the other parts in key order
    stack = on["steps"]["stack_ids"]
    placed = [p for p, _, _ in on["geometry"]["poses"]]
    assert placed == stack + [p for p in on["steps"]["key_order"] if p in placed and p not in stack]
    stored = json.loads((RunDir(packed["run_id"]).variant_dir(vid) / "steps.json").read_text())
    assert stored["search"]["recorded"] == on["steps"]["recorded"]


def test_thinning_keeps_first_and_last_and_counts_the_dropped(packed, monkeypatch):
    job = packed["jobs"]["v4-s1"]
    full = worker.run_job(dict(job))["steps"]
    assert full["recorded"] > 3
    monkeypatch.setattr(steps, "MAX_FRAMES", 3)
    out = worker.run_job(dict(job))
    thin = out["steps"]
    assert thin["recorded"] == full["recorded"] and len(thin["improvements"]) == 3
    assert [i["index"] for i in thin["improvements"]][0] == 1
    assert thin["improvements"][-1]["index"] == full["recorded"]
    assert thin["improvements"][-1]["poses"] == out["geometry"]["poses"]
    placements = E.placements_from(out["geometry"]["poses"], out["geometry"]["world"])
    doc = steps.build("V4", 1, 300, thin, placements, out["geometry"], {})
    se = C.StepSearch.model_validate(doc["search"])
    assert se.kept == 3 and se.dropped == full["recorded"] - 3
    assert f"so {se.dropped} are left out" in se.how


def test_thin():
    assert steps.thin(0) == [] and steps.thin(5) == [0, 1, 2, 3, 4] and steps.thin(60) == list(range(60))
    for n in (61, 100, 1234):
        k = steps.thin(n)
        assert len(k) == 60 and k[0] == 0 and k[-1] == n - 1 and k == sorted(set(k))
    assert steps.thin(10, 2) == [0, 9]


def test_recording_swaps_v3s_counter_only_while_active():
    from t2s.bench import variants as V
    orig = V.Counter
    with steps.recording() as rec:
        assert V.Counter is not orig and issubclass(V.Counter, orig) and rec == []
        with steps.recording(False) as none:
            assert none is None
    assert V.Counter is orig
    seen = []

    def other():
        with steps.recording() as r:
            seen.append(V.Counter is not orig)
            seen.append(r is not None)
    t = threading.Thread(target=other)
    with steps.recording():
        t.start()
        t.join()
        assert V.Counter is not orig
    assert V.Counter is orig and seen == [True, True]


# ============================================================================================ unavailable answers
def test_proposal_with_poses_has_no_steps(packed):
    rid = packed["run_id"]
    v = S.call("get_variant", {"run_id": rid, "variant_id": "v4-s1"})
    parts = [{"part_id": p["part_id"], "qty": 1} for p in v["parts"] if p["role"] != "frame"]
    poses = [{k: p[k] for k in ("part_id", "orient", "position_mm")} for p in v["variant"]["placements"]]
    out = S.call("propose_layout", {"run_id": rid, "parts": parts, "poses": poses})
    assert "error" not in out, out
    st = S.call("get_steps", {"run_id": rid, "variant_id": out["variant_id"]})
    assert st["available"] is False and "proposed with its own poses" in st["reason"]
    assert st["packer"] is None and st["seed"] is None
    assert st["placement"]["frames"] == [] and st["search"]["improvements"] == [] and st["search"]["recorded"] == 0
    sm = S.call("get_steps", {"run_id": rid, "variant_id": out["variant_id"], "detail": "summary"})
    assert sm["available"] is False and sm["reason"] == st["reason"] and sm["steps"] == []
    assert sm["layout"].startswith("Your agent's layout")
    pg = S.call("get_steps", {"run_id": rid, "variant_id": out["variant_id"], "detail": "frames"})
    assert pg["frames"] == [] and pg["page"]["total"] == 0
    assert not (RunDir(rid).variant_dir(out["variant_id"]) / "steps.json").exists()


def test_variant_packed_before_recording_and_failed_pack(packed):
    rid = packed["run_id"]
    rd = RunDir(rid)
    path = rd.variant_dir("v1-s3") / "steps.json"
    saved = path.read_text()
    try:
        path.unlink()
        st = S.call("get_steps", {"run_id": rid, "variant_id": "v1-s3"})
        assert st["available"] is False and "before V4 recorded" in st["reason"] and st["packer"] == "V1"
    finally:
        path.write_text(saved)
    v = rd.read_variant("v1-s2")
    try:
        rd.write_variant(v.model_copy(update={"status": "failed", "verdict": C.variant_verdict("failed", False),
                                              "certified": False, "checks": [], "failures": [], "checks_passed": 0,
                                              "checks_total": 0}))
        st = S.call("get_steps", {"run_id": rid, "variant_id": "v1-s2"})
        assert st["available"] is False and "pack failed" in st["reason"]
    finally:
        rd.write_variant(v)
    assert S.call("get_steps", {"run_id": rid, "variant_id": "nope"})["error"]["code"] == "unknown_variant"
    assert S.call("get_steps", {"run_id": "run-nope", "variant_id": "v1-s1"})["error"]["code"] == "unknown_run"


# ============================================================================================ the contract
def test_contract_refuses_silent_drops_and_wrong_shapes(packed):
    st = S.call("get_steps", {"run_id": packed["run_id"], "variant_id": "v4-s1"})
    C.GetStepsOut.model_validate(st)
    assert C.GetStepsOut.model_validate(st).model_dump(mode="json") == st
    bad = json.loads(json.dumps(st))
    bad["search"]["dropped"] += 1
    with pytest.raises(ValueError):
        C.GetStepsOut.model_validate(bad)
    bad = json.loads(json.dumps(st))
    bad["placement"]["frames"] = bad["placement"]["frames"][::-1] if len(bad["placement"]["frames"]) > 1 else []
    with pytest.raises(ValueError):
        C.GetStepsOut.model_validate(bad)
    bad = json.loads(json.dumps(st))
    bad["available"] = False
    with pytest.raises(ValueError):
        C.GetStepsOut.model_validate(bad)
    schema = C.GetStepsOut.model_json_schema()
    assert "schema" in schema["properties"] and "schema_" not in schema["properties"]
    assert set(st) == {"run_id", "variant_id", "schema", "available", "reason", "packer", "seed", "budget_evals",
                       "placement", "search"}


def test_same_answer_on_rest_cli_and_mcp(packed, capsys):
    """REST (the browser) keeps the whole record; the CLI and MCP answer the summary by default and the whole
    record (CLI) or its pages (MCP) on request, the same as the service."""
    rid = packed["run_id"]
    want = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s2"})
    summary = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s2", "detail": "summary"})
    assert set(want) == {"run_id", "variant_id", "schema", "available", "reason", "packer", "seed", "budget_evals",
                         "placement", "search"}                       # the service's default is the whole record
    with TestClient(app) as c:
        r = c.get(f"/api/v4/runs/{rid}/variants/v4-s2/steps")
        assert r.status_code == 200 and r.json() == want
        assert c.get(f"/api/v4/runs/{rid}/variants/nope/steps").status_code == 404
    assert cli.main(["steps", rid, "v4-s2", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == summary
    assert cli.main(["steps", rid, "v4-s2", "--detail", "full", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == want
    assert cli.main(["steps", rid, "v4-s2"]) == 0
    text = capsys.readouterr().out
    assert "Recorded data" in text and "Improvement 1 of" in text and "not flight-qualified" in text
    assert want["placement"]["rule"] in text and "--detail frames" in text
    assert all(f["why"]["sentence"] in text for f in want["placement"]["frames"])
    assert cli.main(["steps", rid, "v4-s2", "--detail", "full"]) == 0
    assert "Recorded data" in capsys.readouterr().out
    assert cli.main(["steps", rid, "v4-s2", "--detail", "frames", "--start", "2", "--count", "1"]) == 0
    text = capsys.readouterr().out
    assert want["placement"]["frames"][1]["note"] in text and want["placement"]["frames"][0]["note"] not in text

    async def go(args):
        async with Client(M.mcp) as c:
            res = await c.call_tool("get_steps", {"run_id": rid, "variant_id": "v4-s2", **args})
            return res.is_error, res.structured_content
    err, sc = asyncio.run(go({}))
    assert not err and sc == summary
    err, sc = asyncio.run(go({"detail": "frames", "start": 1, "count": 2}))
    assert not err and sc["frames"] == want["placement"]["frames"][:2]
    err, _ = asyncio.run(go({"detail": "full"}))        # the whole record is REST's and the CLI's, not a tool's
    assert err


# ============================================================================================ the agent's answer
def test_summary_tells_the_order_in_plain_sentences(packed):
    """2026-11-16: get_steps over MCP once answered 76,263 characters and Claude Code could not return it, so the agent
    could not say how the parts were packed. The summary keeps the order, each part's name and sentence, the rule,
    the shift and the search in brief, and nothing else."""
    rid = packed["run_id"]
    for r in _rows(rid):
        vid = r["variant_id"]
        full = S.call("get_steps", {"run_id": rid, "variant_id": vid})
        sm = S.call("get_steps", {"run_id": rid, "variant_id": vid, "detail": "summary"})
        C.GetStepsViewOut.model_validate(sm)
        assert C.GetStepsViewOut.model_validate(sm).model_dump(mode="json") == sm
        assert sm["schema"] == "t2s-steps/1" and sm["detail"] == "summary" and sm["available"] == full["available"]
        if not full["available"]:
            assert sm["steps"] == [] and sm["reason"] == full["reason"]
            continue
        pl, se = full["placement"], full["search"]
        names = {p["part_id"]: p["name"] for p in S.call("get_variant", {"run_id": rid, "variant_id": vid})["parts"]}
        assert [s["part_id"] for s in sm["steps"]] == pl["order"]
        assert [s["step"] for s in sm["steps"]] == list(range(1, len(pl["order"]) + 1))
        assert [s["sentence"] for s in sm["steps"]] == [f["why"]["sentence"] for f in pl["frames"]]
        assert [s["length_mm"] for s in sm["steps"]] == [f["why"]["length_mm"] for f in pl["frames"]]
        assert all(s["name"] == names[s["part_id"]] for s in sm["steps"])
        assert sm["rule"] == pl["rule"] and sm["how"] == pl["how"]
        assert sm["shift"] == (pl["shift"]["sentence"] if pl["shift"] else None)
        assert sm["is_decoder_order"] is pl["is_decoder_order"]
        assert sm["search"]["first"] == se["improvements"][0]["score"]
        assert sm["search"]["last"] == se["improvements"][-1]["score"]
        assert sm["search"]["last_note"] == se["improvements"][-1]["note"]
        assert sm["search"]["recorded"] == se["recorded"] and f"{se['recorded']} improvement" in sm["search"]["sentence"]
        assert sm["layout"].startswith(("Search layout", "Builder layout")) and sm["view_url"].endswith(rid)
        assert sm["frames"] == [] and sm["improvements"] == [] and sm["page"] is None
        assert 'detail "frames"' in sm["more"] and 'detail "improvements"' in sm["more"]
        assert ":" not in sm["search"]["sentence"] and "V4" not in sm["search"]["sentence"]
        assert len(json.dumps(sm)) < len(json.dumps(full))


def test_pages_cover_the_whole_record_and_stay_bounded(packed):
    rid = packed["run_id"]
    full = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s1"})
    for detail, want in (("frames", full["placement"]["frames"]), ("improvements", full["search"]["improvements"])):
        got, start = [], 1
        while start is not None:
            pg = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s1", "detail": detail, "start": start,
                                      "count": 2})
            C.GetStepsViewOut.model_validate(pg)
            assert pg["steps"] == [] and len(pg[detail]) <= 2 and pg["page"]["start"] == start
            assert pg["page"]["total"] == len(want)
            got += pg[detail]
            start = pg["page"]["next_start"]
            if start:
                assert f"start {start}" in pg["more"]
        assert got == want
        cap = C.STEPS_PAGE_MAX if detail == "frames" else C.STEPS_IMPROVEMENTS_PAGE_MAX
        for count in (None, 5):                    # the default page, and a larger count held to the page's size
            pg = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s1", "detail": detail,
                                      **({"count": count} if count else {})})
            assert len(pg[detail]) == min(cap, len(want)) and pg["page"]["end"] == len(pg[detail])
    err = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s1", "detail": "frames", "start": 99})["error"]
    assert err["code"] == "invalid_argument" and "past the last" in err["message"]
    for bad in ({"detail": "summary", "start": 2}, {"count": 2}, {"detail": "frames", "count": 6},
                {"detail": "frames", "start": 0}, {"detail": "everything"}):
        out = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s1", **bad})
        assert out["error"]["code"] == "invalid_argument", bad


def test_the_recorded_6u_run_that_overflowed_now_fits(tmp_path, monkeypatch):
    """The 6U California wildfire run whose get_steps overflowed Claude Code (v4/fixtures/steps-6u-wildfire: its
    largest variant alone, its record minified). The summary and every page fit well under 15,000 characters over MCP, both as
    the text and as structured content; the whole record over REST is unchanged."""
    import shutil

    from t2s_v4 import paths
    data = tmp_path / "v4data"
    monkeypatch.setenv("T2S_V4_DATA", str(data))
    rid = "run-20261116-050414-8cdf"
    shutil.copytree(paths.REPO / "v4" / "fixtures" / "steps-6u-wildfire" / rid, data / "runs" / rid)
    full = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s2"})
    assert full["available"] and len(full["placement"]["frames"]) == 9 and full["search"]["kept"] > 20
    assert len(json.dumps(full)) > 60_000                       # what overflowed
    with TestClient(app) as c:
        assert c.get(f"/api/v4/runs/{rid}/variants/v4-s2/steps").json() == full

    async def go(args):
        async with Client(M.mcp) as c:
            res = await c.call_tool("get_steps", {"run_id": rid, "variant_id": "v4-s2", **args})
            assert not res.is_error, res.content
            return res.content[0].text, res.structured_content
    text, sc = asyncio.run(go({}))
    assert len(text) < 15_000 and len(json.dumps(sc)) < 15_000, len(text)
    assert [s["sentence"] for s in sc["steps"]] == [f["why"]["sentence"] for f in full["placement"]["frames"]]
    assert sc["layout"].startswith("Search layout") and all(s["name"] != s["part_id"] for s in sc["steps"])
    for detail in ("frames", "improvements"):
        start = 1
        while start:
            text, sc = asyncio.run(go({"detail": detail, "start": start}))
            assert len(text) < 15_000 and len(json.dumps(sc)) < 15_000, (detail, start, len(text))
            start = sc["page"]["next_start"]


def test_improvement_note_gives_an_absolute_score_change():
    """A score change reads as a plain decimal ("drops by 0.0000056"), never a percentage or an exponent."""
    from t2s_v4.engine import steps as S
    prev = {"index": 7, "evals": 121.0, "cv": 0.0, "g": 0.3295191373870147, "unplaced": [], "unmounted": [], "overflow_mm": 0.0}
    imp = {**prev, "index": 8, "evals": 1076.0, "g": 0.32951857544812213}
    note = S._improvement_note(imp, 15, prev)
    assert "drops by 0.00000056 to 0.329519" in note and "%" not in note and "e-" not in note
    assert S._plain(0.024) == "0.024" and S._plain(0.0000056) == "0.0000056"


# ============================================================================================ why each part went there
def test_every_frame_says_why_from_the_recorded_poses(packed):
    """Packing steps brief (2026-11-16): each frame carries plain facts computed from the poses (what it touches,
    turned or not, its bracket, the used length against the room's length) and one sentence, on every surface."""
    rid = packed["run_id"]
    for r in _rows(rid):
        vid = r["variant_id"]
        st = S.call("get_steps", {"run_id": rid, "variant_id": vid})
        if not st["available"]:      # a layout another test proposed with its own poses: nothing was placed
            assert st["placement"].get("rule") is None and st["placement"]["frames"] == []
            continue
        geo = RunDir(rid).read_json(f"variants/{vid}/geometry.json")
        shift = float((geo.get("meta") or {}).get("com_shift_mm") or 0.0)
        pl = st["placement"]
        assert pl["rule"] and "free corner that keeps the used length shortest" in pl["rule"]
        assert (pl["shift"] is None) == (shift == 0.0)
        if shift:
            assert pl["shift"]["mm"] == round(shift, 3) and f"{abs(shift):.1f} mm" in pl["shift"]["sentence"]
        lengths = []
        for k, f in enumerate(pl["frames"]):
            w = f["why"]
            assert w["sentence"] and ":" not in w["sentence"]
            assert not any(x in w["sentence"] for x in ("shorter than", "better than", "next corner"))
            # where the decoder put it: the final box less the shift (no PC/104 stack in V4 layouts today)
            assert w["decoded_min_mm"][2] == pytest.approx(f["pose"]["world_min_mm"][2] - shift, abs=1e-3)
            assert w["decoded_min_mm"][:2] == pytest.approx(f["pose"]["world_min_mm"][:2], abs=1e-3)
            assert w["turned"] == (f["pose"]["orient"] != 0)
            assert w["limit_mm"] == pytest.approx(geo["inner_mm"]["hi"][2] - geo["inner_mm"]["lo"][2])
            assert (w["length_before_mm"] is None) == (k == 0)
            if k:
                assert w["length_before_mm"] == pytest.approx(lengths[-1])
            lengths.append(w["length_mm"])
            assert all(t["id"] in pl["order"][:k] for t in w["touches"] if t["what"] == "part"), "only earlier parts"
            m = (geo["meta"].get("mounts") or {}).get(f["part_id"])
            if m and m["ok"]:
                assert w["bracket"]["ok"] and w["bracket"]["how"] == why.plain_axes(m["how"]) and w["bracket"]["target"] in m["how"] and w["bracket"]["to"] in w["sentence"]
        assert lengths == sorted(lengths)
        tops = [f["why"]["decoded_max_mm"][2] for f in pl["frames"]]
        assert lengths[-1] == pytest.approx(max(tops) - geo["inner_mm"]["lo"][2], abs=1e-3)
        C.GetStepsOut.model_validate(st)


def test_a_record_from_before_the_facts_gets_the_same_facts_when_read(packed, capsys):
    """A steps.json written before engine.why (the recorded runs of 2026-11-15) gets the facts from its own stored
    poses on read, the same as a new record has them; the stored file is not rewritten."""
    rid = packed["run_id"]
    rd = RunDir(rid)
    path = rd.variant_dir("v4-s1") / "steps.json"
    saved = path.read_text()
    want = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s1"})
    try:
        old = json.loads(saved)
        for f in old["placement"]["frames"]:
            f.pop("why", None)
        old["placement"].pop("rule", None)
        old["placement"].pop("shift", None)
        path.write_text(json.dumps(old))
        got = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s1"})
        assert got == want
        assert "why" not in json.loads(path.read_text())["placement"]["frames"][0]
        assert cli.main(["steps", rid, "v4-s1"]) == 0
        text = capsys.readouterr().out
        assert want["placement"]["frames"][0]["why"]["sentence"] in text and want["placement"]["rule"] in text
    finally:
        path.write_text(saved)


# ============================================================================================ one account of the shift
def assert_one_account(st: dict) -> None:
    """placement.how, the shift sentence, the frame notes and the why sentences tell one story: the steps show each
    part where the packer first put it, and the centre-of-mass shift moves the parts together once, at the end."""
    if not st["available"]:
        return
    pl = st["placement"]
    how, sh = pl["how"], pl["shift"]
    assert "finally sits" not in how and "where the decoder put it" not in how
    for f in pl["frames"]:
        w = f["why"]
        z = f"from z {w['decoded_min_mm'][2]:.1f} to {w['decoded_max_mm'][2]:.1f} mm"
        assert z in f["note"], (f["note"], z)         # the note gives where the packer first put it, as the facts do
    if sh:
        way = "top" if sh["mm"] > 0 else "bottom"
        said = f"moved {abs(sh['mm']):.1f} mm together toward the {way} end plate, once,"
        assert "Each step shows the part where the packer first put it." in how and said in how
        assert said in sh["sentence"] and "The steps show each part where the packer first put it." in sh["sentence"]
        assert how.count(" mm together toward ") == 1 and "No centre-of-mass shift" not in how
        moved = set(sh["moved"])
        for f in pl["frames"]:                         # the shift is the gap between the facts and the final pose
            dz = sh["mm"] if f["part_id"] in moved else 0.0
            assert f["pose"]["world_min_mm"][2] - f["why"]["decoded_min_mm"][2] == pytest.approx(dz, abs=2e-3)
    else:
        assert "No centre-of-mass shift followed" in how and " mm together toward " not in how
        for f in pl["frames"]:
            assert f["why"]["decoded_min_mm"] == pytest.approx(f["pose"]["world_min_mm"], abs=1e-3)


def test_how_shift_and_notes_never_contradict_the_steps(packed):
    rid = packed["run_id"]
    shifted = 0
    for r in _rows(rid):
        st = S.call("get_steps", {"run_id": rid, "variant_id": r["variant_id"]})
        assert_one_account(st)
        shifted += bool(st["available"] and st["placement"]["shift"])
        stored = json.loads((RunDir(rid).variant_dir(r["variant_id"]) / "steps.json").read_text()) \
            if st["available"] else None
        if stored:                                     # new records are written this way, not only read this way
            assert why.agree(stored) == stored
    assert shifted, "the small run has at least one layout the centre-of-mass shift moved"


def test_an_older_record_is_told_the_same_way_when_read(tmp_path, monkeypatch):
    """The recorded 6U run said "each frame shows the part where it finally sits" in placement.how and gave the notes
    the final z, while its why sentences, its shift sentence and the browser gave where the packer first put each
    part. Read back, all of them agree; the stored file is not rewritten."""
    import shutil

    from t2s_v4 import paths
    data = tmp_path / "v4data"
    monkeypatch.setenv("T2S_V4_DATA", str(data))
    rid = "run-20261116-050414-8cdf"
    shutil.copytree(paths.REPO / "v4" / "fixtures" / "steps-6u-wildfire" / rid, data / "runs" / rid)
    path = data / "runs" / rid / "variants" / "v4-s2" / "steps.json"
    before = path.read_text()
    assert "finally sits" in json.loads(before)["placement"]["how"]
    st = S.call("get_steps", {"run_id": rid, "variant_id": "v4-s2"})
    assert st["placement"]["shift"] and abs(st["placement"]["shift"]["mm"]) > 1
    assert_one_account(st)
    assert path.read_text() == before
    assert why.agree(st) == st                          # idempotent


def test_agree_on_a_record_without_a_shift_and_with_the_stack():
    """No shift: the frames show where the parts sit. PC/104 stack boards: they do not move, and every text says so."""
    def frame(pid, z0, z1, dz):
        return {"part_id": pid, "note": f"First of 2. {pid} goes in from z {z0:.1f} to {z1:.1f} mm.",
                "pose": {"world_min_mm": [0, 0, z0], "world_max_mm": [1, 1, z1]},
                "why": {"sentence": "Rests on the bottom end plate.", "decoded_min_mm": [0, 0, z0 - dz],
                        "decoded_max_mm": [1, 1, z1 - dz]}}
    old_none = "This is the order. No centre-of-mass shift followed, so each frame shows the part where the decoder put it."
    doc = {"placement": {"how": old_none, "frames": [frame("a", -10.0, 0.0, 0.0)], "shift": None}}
    out = why.agree(doc)
    assert out["placement"]["how"] == "This is the order. " + why.HOW_NO_SHIFT
    old = ("This is the order. Afterwards every part except the stack boards moved 12.5 mm along +Z to bring the centre "
           "of mass toward the middle, so each frame shows the part where it finally sits. 1 part could not be placed.")
    doc = {"placement": {"how": old, "frames": [frame("pcb", -150.0, -148.0, 0.0), frame("cam", -100.0, -50.0, 12.5)],
                         "shift": {"mm": 12.5, "axis": "z", "moved": ["cam"], "sentence": "old"}}}
    out = why.agree(doc)
    pl = out["placement"]
    assert pl["how"].endswith("toward the middle, and that is the final layout. 1 part could not be placed.")
    assert "every part but the PC/104 stack boards moved 12.5 mm together toward the top end plate, once," in pl["how"]
    assert pl["shift"]["sentence"] == why.shift_sentence(12.5, True)
    assert "from z -112.5 to -62.5 mm" in pl["frames"][1]["note"] and "from z -150.0 to -148.0" in pl["frames"][0]["note"]
    assert why.agree(out) == out
