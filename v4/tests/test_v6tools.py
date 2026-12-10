"""V6's checks and design flow as V4 tools (service/v6tools.py): one tool per discipline, what_would_work, and
start_design / get_design, on the committed 6U wildfire run and on stand-ins for V6's design process."""
from __future__ import annotations

import asyncio
import json
import shutil
import sys
import textwrap
import time

import pytest
from mcp import Client
from t2s_v4 import cli
from t2s_v4 import contract as C
from t2s_v4 import mcp_server as M
from t2s_v4 import paths
from t2s_v4 import pipeline as P
from t2s_v4 import service as S
from t2s_v4.service import v6tools

from conftest import SMALL_BRIEF

WILDFIRE = "run-20261116-050414-8cdf"
GROUP = {"check_power": "power", "check_battery": "power", "check_thermal": "thermal",
         "check_orbit_life": "orbit", "check_radiation": "radiation"}


@pytest.fixture(scope="module")
def wildfire(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    data = tmp_path_factory.mktemp("v6tools") / "v4data"
    mp.setenv("T2S_V4_DATA", str(data))
    shutil.copytree(paths.REPO / "v4" / "fixtures" / "steps-6u-wildfire" / WILDFIRE, data / "runs" / WILDFIRE)
    yield WILDFIRE
    mp.undo()


def _verification(run_id: str) -> dict:
    out = S.call("get_pipeline", {"run_id": run_id})
    stage = next(s for s in out["stages"] if s["key"] == "verification")
    return {g["key"]: g for g in stage["groups"]}


def test_each_discipline_tool_gives_its_verification_group(wildfire):
    groups = _verification(wildfire)
    battery = set(P.V6_BATTERY_KEYS)
    seen_power = set()
    for op, group in GROUP.items():
        out = S.call(op, {"run_id": wildfire})
        assert "error" not in out, (op, out)
        keys = [i["key"] for i in out["items"]]
        want = [i["key"] for i in groups[group]["items"]]
        if op == "check_battery":
            assert set(keys) <= battery and keys
        elif op == "check_power":
            assert not set(keys) & battery
        if group == "power":
            seen_power |= set(keys)
        else:
            assert keys == want, op                      # the same items, in the pipeline's order
        assert out["discipline"] == C.DISCIPLINE_OPS[op] and out["variant_id"]
        assert out["status"] == P.worst(i["status"] for i in out["items"])
        assert "never count toward certification" in out["note"]
    assert seen_power == {i["key"] for i in groups["power"]["items"]}     # power and battery split the group


def test_v6_estimates_sit_in_the_pipeline_labelled_as_estimates(wildfire):
    groups = _verification(wildfire)
    v6 = {g: [i for i in groups[g]["items"] if i["key"].startswith("v6.")] for g in ("power", "thermal", "orbit")}
    assert {i["key"] for i in v6["orbit"]} == {"v6.orbit_life_range"}
    assert {i["key"] for i in v6["thermal"]} == {"v6.thermal_cases"}
    assert "v6.battery_soc" in {i["key"] for i in v6["power"]}
    for i in (x for xs in v6.values() for x in xs):
        assert i["title"].endswith("(estimate)") and i["source"].startswith("V6 estimate")
        assert i["checked_by"]["method"].startswith("V6's first estimates") and i["sentence"]
        assert i["status"] in ("pass", "fail", "unproven")
    # V6's coarse radiation band and its battery-cycle count are not shown twice: V4's own checks answer those
    keys = {i["key"] for g in groups.values() for i in g["items"]}
    assert "v6.radiation" not in keys and "v6.battery_cycles" not in keys
    assert "power.cycles" in keys and "rad.dose" in keys


def test_an_estimate_that_stops_is_not_checked_never_a_pass(monkeypatch):
    ec = P._v6_extra_checks()

    def broken(_a):
        raise KeyError("calcs")
    monkeypatch.setattr(ec, "thermal_cases", broken)
    [item] = P.v6_items({"calcs": {}}, "thermal")
    assert item.status == "not_checked" and "KeyError" in item.sentence


def test_a_custom_box_has_no_orbit_disciplines(tmp_path, monkeypatch):
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path / "v4data"))
    monkeypatch.setenv("T2S_V4_WORKERS", "0")
    boxed = dict(SMALL_BRIEF, id="test-box-v6tools", form_factor="choose", category="custom_container",
                 container={"inner_mm": [200, 150, 120], "name": "Test box"})
    run = S.call("start_run", {"brief": boxed, "budget_evals": 200})
    assert "error" not in run, run
    S.wait_job(run["job_id"], timeout=300)
    for op in list(GROUP) + ["what_would_work"]:
        out = S.call(op, {"run_id": run["run_id"]})
        assert out["error"]["code"] == "not_applicable", (op, out)
    # the same code from V4's own check, which used to come back as an internal error
    vid = S.call("compare_variants", {"run_id": run["run_id"]})["rows"][0]["variant_id"]
    out = S.call("check_structure", {"run_id": run["run_id"], "variant_id": vid})
    assert out["error"]["code"] == "not_applicable", out


def test_what_would_work_answers_from_the_run_and_changes_nothing(wildfire):
    before = S.call("get_pipeline", {"run_id": wildfire})
    out = S.call("what_would_work", {"run_id": wildfire})
    assert "error" not in out, out
    assert out["statement"].startswith("A 6U CubeSat") and out["energy_margin_pct"] is not None
    assert out["options"] and all(o["about"] in ("power", "layout") and o["title"] and o["text"]
                                  for o in out["options"])
    assert "Nothing in the run changed" in out["note"]
    assert S.call("get_pipeline", {"run_id": wildfire})["headline"] == before["headline"]


def test_mcp_has_each_tool_with_a_reason_and_the_cli_prints_one(wildfire, capsys):
    async def names():
        async with Client(M.mcp) as c:
            return {t.name: t for t in (await c.list_tools()).tools}
    tools = asyncio.run(names())
    for op in list(GROUP) + ["what_would_work", "start_design", "get_design"]:
        assert op in tools and "reason" in tools[op].input_schema["properties"], op
    assert tools["start_design"].annotations.read_only_hint is False
    assert cli.main(["power", wildfire]) == 0
    text = capsys.readouterr().out
    assert text.startswith("Power") and "estimate" in text


# ------------------------------------------------------------------------------- start_design and get_design
FAKE = textwrap.dedent('''
    import json, os, sys, time
    sentence, name = sys.argv[1], sys.argv[sys.argv.index("--name") + 1]
    print("[step] Reading the sentence", flush=True)
    if "fail" in sentence:
        print("Traceback: something broke", flush=True)
        sys.exit(3)
    if "slow" in sentence:
        time.sleep(4)
    print("[step] Packing 9 parts into the frame", flush=True)
    folder = os.path.join(os.environ["T2S_V6_DESIGNS"], name)
    os.makedirs(folder, exist_ok=True)
    json.dump({"name": name, "kind": "cubesat", "statement": sentence, "seconds": 1.5,
               "analysis": {"size_u": 3}, "run_id": "run-x", "run": {"best_variant_id": "v4-s1"},
               "compare": {"rows": [{"variant_id": "v4-s1", "certified": True}], "summary": "1 of 6 certified."},
               "launch": {"environment": "spacex"}, "structure": {"status": "done"},
               "parts": [{}, {}, {}], "fix_log": [{"kept": True}, {"kept": False}]},
              open(os.path.join(folder, "design.json"), "w"))
''')


@pytest.fixture
def fake_v6(tmp_path, monkeypatch):
    """start_design runs `python -m t2s_v6.design`; a stand-in module of that name, first on the path, records the same
    steps and a small design.json in seconds."""
    pkg = tmp_path / "fake" / "t2s_v6"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "design.py").write_text(FAKE)
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path / "v4data"))
    monkeypatch.setattr(v6tools, "_pythonpath_first", [str(tmp_path / "fake")])
    return tmp_path


def _wait(design_id: str) -> dict:
    out = S.call("get_design", {"design_id": design_id, "wait_s": 20})
    assert "error" not in out, out
    return out


def test_start_design_runs_in_the_background_and_get_design_reads_its_result(fake_v6):
    out = S.call("start_design", {"sentence": "A 3U   amateur radio relay", "launch": "spacex"})
    assert "error" not in out, out
    assert out["status"] in ("running", "done") and out["sentence"] == "A 3U amateur radio relay"
    done = _wait(out["design_id"])
    assert done["status"] == "done", done
    assert done["steps"] == ["Reading the sentence", "Packing 9 parts into the frame"]
    assert (done["size"], done["run_id"], done["variant_id"], done["certified"]) == ("3U", "run-x", "v4-s1", True)
    assert (done["launch"], done["structure"], done["parts"], done["swaps_kept"]) == ("spacex", "done", 3, 1)
    assert "get_pipeline" in done["next"]
    cmd = json.loads((v6tools.designs_dir() / out["design_id"] / "job.json").read_text())["command"]
    assert cmd[-2:] == ["--launch", "spacex"]


def test_a_design_that_stops_says_why(fake_v6):
    out = S.call("start_design", {"sentence": "this one will fail"})
    done = _wait(out["design_id"])
    assert done["status"] == "failed" and "exit code 3" in done["problem"] and "something broke" in done["problem"]


def test_one_design_at_a_time(fake_v6):
    first = S.call("start_design", {"sentence": "a slow one"})
    second = S.call("start_design", {"sentence": "another sentence"})
    assert second["error"]["code"] == "busy" and first["design_id"] in second["error"]["message"]
    assert _wait(first["design_id"])["status"] == "done"
    assert "error" not in S.call("start_design", {"sentence": "another sentence"})


def test_get_design_refuses_ids_it_did_not_make(fake_v6):
    for bad in ("../../etc", "design-nope", "run-20261116-050414-8cdf"):
        assert S.call("get_design", {"design_id": bad})["error"]["code"] == "invalid_argument"
