"""get_pipeline: the team's six stages for a run (docs/agent/live/PIPELINE-BRIEF.md).

The committed 6U wildfire run (v4/fixtures/steps-6u-wildfire) is the real case: a certified layout whose design still
fails Builder checks. One small 3U run and one custom-container run are packed inline for the rest.
"""
from __future__ import annotations

import asyncio
import json
import re
import shutil

import numpy as np
import pytest
from fastapi.testclient import TestClient
from mcp import Client
from t2s_v4 import cli
from t2s_v4 import contract as C
from t2s_v4 import mcp_server as M
from t2s_v4 import paths
from t2s_v4 import pipeline as P
from t2s_v4 import service as S
from t2s_v4.api import app

from conftest import SMALL_BRIEF

WILDFIRE = "run-20261116-050414-8cdf"
ORDER = ["prompt", "requirements", "subsystems", "layout", "verification", "build"]


@pytest.fixture
def wildfire(tmp_path, monkeypatch):
    data = tmp_path / "v4data"
    monkeypatch.setenv("T2S_V4_DATA", str(data))
    shutil.copytree(paths.REPO / "v4" / "fixtures" / "steps-6u-wildfire" / WILDFIRE, data / "runs" / WILDFIRE)
    return WILDFIRE


@pytest.fixture(scope="module")
def small_runs(tmp_path_factory):
    """A 3U run of the small brief and the same parts in a custom box, packed inline with a small budget."""
    mp = pytest.MonkeyPatch()
    mp.setenv("T2S_V4_DATA", str(tmp_path_factory.mktemp("pipeline") / "v4data"))
    mp.setenv("T2S_V4_WORKERS", "0")
    cube = S.call("start_run", {"brief": dict(SMALL_BRIEF), "budget_evals": 300})
    assert "error" not in cube, cube
    boxed = dict(SMALL_BRIEF, id="test-box-two-boards", form_factor="choose", category="custom_container",
                 container={"inner_mm": [200, 150, 120], "name": "Test box"})
    box = S.call("start_run", {"brief": boxed, "budget_evals": 300})
    assert "error" not in box, box
    yield {"cube": cube["run_id"], "box": box["run_id"]}
    mp.undo()


def items(out: dict, stage: str | None = None):
    for s in out["stages"]:
        if stage is None or s["key"] == stage:
            for g in s["groups"]:
                yield from g["items"]


# ============================================================================================ honesty
def test_six_stages_in_the_team_s_order_and_a_status_never_better_than_its_items(wildfire):
    out = S.call("get_pipeline", {"run_id": wildfire})
    assert [s["key"] for s in out["stages"]] == ORDER and [s["n"] for s in out["stages"]] == [1, 2, 3, 4, 5, 6]
    rank = P._RANK
    for s in out["stages"]:
        for g in s["groups"]:
            for i in g["items"]:
                assert rank[g["status"]] >= rank[i["status"]] or g["status"] == "given", (g["title"], i["title"])
            # The layout's "what it does not model" are caveats on the packing model, listed beside a packing that
            # passed; every other group counts toward its stage.
            if s["status"] not in ("running", "not_applicable", "given") and (s["key"], g["key"]) != ("layout",
                                                                                                    "not_modelled"):
                assert rank[s["status"]] >= rank[g["status"]] or g["status"] == "given", (s["key"], g["key"])


def test_the_certified_wildfire_layout_is_not_called_verified(wildfire):
    """The layout passes the certifier, and the design still fails the Builder's checks on its own parts."""
    out = S.call("get_pipeline", {"run_id": wildfire})
    by = {s["key"]: s for s in out["stages"]}
    assert by["layout"]["status"] == "pass"
    assert by["subsystems"]["status"] == "fail" and by["verification"]["status"] == "fail"
    titles = {i["title"] for i in items(out, "subsystems") if i["status"] == "fail"}
    assert {"The camera reaches the pixel size", "The camera covers the bands asked for"} <= titles
    assert "verified" not in out["headline"].lower() and "fail" in out["headline"]
    groups = {g["key"]: g for g in by["verification"]["groups"]}
    assert set(groups) == {"fit", "mass_balance", "power", "link", "thermal", "orbit", "structure", "harness",
                           "radiation"}
    assert groups["structure"]["status"] == "not_checked"
    rad = {i["key"]: i for i in groups["radiation"]["items"]}      # computed from the orbit, with the pipeline
    assert rad["rad.dose"]["unit"] == "krad(Si)" and 3 < rad["rad.dose"]["value"] < 15 and "gap:see" in rad
    assert "structure and vibration" in out["headline"]
    # every "not checked yet" counted in an answer is also named (2026-11-17 run 2: 4 counted, 3 named)
    # (2026-11-19: battery cycles became "unproven", counted with the data the makers do not publish; this run has
    # no cable routes yet, so Cables is what is named)
    assert "cables" in out["headline"] and "single-event effects" in out["headline"]
    assert "cables" in by["verification"]["sentence"]
    power = {i["key"]: i for i in groups["power"]["items"]}
    assert power["power.cycles"]["status"] == "unproven" and "evidence only" in power["power.cycles"]["sentence"]
    assert by["subsystems"]["on_fail"] and by["verification"]["on_fail"]


def test_every_judged_item_names_its_source_and_says_a_sentence(wildfire):
    out = S.call("get_pipeline", {"run_id": wildfire})
    for i in items(out):
        if i["status"] != "given":
            assert i["source"], i["title"]
        if i["sentence"]:
            assert i["sentence"][0].isupper() or i["sentence"][0].isdigit() or i["sentence"][0] in "-+", i
            assert i["sentence"].endswith((".", "!", "?", "…")), i["sentence"]


def test_a_builder_check_and_the_calculation_it_judges_are_one_row(wildfire):
    out = S.call("get_pipeline", {"run_id": wildfire})
    for s in out["stages"]:
        for g in s["groups"]:
            t = [i["title"] for i in g["items"]]
            assert len(t) == len(set(t)) or s["key"] in ("build", "layout"), (g["key"], t)
    power = {i["key"]: i for i in items(out, "verification")}
    margin = power["power.margin"]
    assert margin["title"] == "Power: generation covers the loads" and margin["equation"] and margin["inputs"]


def test_the_builder_sees_the_run_s_parts_and_adds_none(wildfire):
    """Slots the run has no part for are removed, so the Builder's checks describe what V4 packs."""
    rd = S.core._rd(wildfire)
    run = rd.read_run()
    design, a, notes = P.builder_analysis(run)
    flown = {p.catalog_id for p in run.parts if p.catalog_id}
    picked = {it["id"] for p in a["picks"].values() for it in (p.get("items") or [])}
    assert picked <= flown, picked - flown
    # Two computers: the Builder holds one per slot, keeps the flight computer, and says which it left out.
    assert design["selections"]["obc"]["component"] == "aac-clyde-space-kryten-m3"
    assert any("Leopard DPU" in n and "second computer" in n for n in notes)


def test_no_internal_ids_on_screen(wildfire):
    out = S.call("get_pipeline", {"run_id": wildfire})
    text = json.dumps([out["headline"], out["layout_name"]] +
                      [[s["sentence"], s["answer"]] + [[i["title"], i["sentence"]] for g in s["groups"]
                                                      for i in g["items"]] for s in out["stages"]])
    assert not re.search(r"\bv\d+-s\d+\b|\bV\d seed\b|\bseed \d", text), text[:400]
    assert out["layout_name"] == "Search layout, try 1 of 1"


# ============================================================================================ mass properties
def test_mass_properties_agree_with_the_certifier_and_physics(wildfire):
    out = S.call("get_pipeline", {"run_id": wildfire})
    mp = out["mass_properties"]
    v = S.core._variant(S.core._rd(wildfire), out["variant_id"])
    assert mp["com_mm"] == pytest.approx(v.metrics.com_mm, abs=0.01)    # the point every check used
    I = np.array(mp["inertia_kgm2"])
    assert np.allclose(I, I.T)
    w = mp["principal_kgm2"]
    assert w == sorted(w) and all(x > 0 for x in w)
    assert sum(w) == pytest.approx(float(np.trace(I)), rel=1e-4)
    assert w[0] + w[1] >= w[2] - 1e-9                                  # the triangle inequality of a real body
    axes = np.array(mp["principal_axes"])
    assert np.allclose(axes @ axes.T, np.eye(3), atol=1e-3)
    mb = {i["key"]: i for i in items(out, "verification")}
    assert mb["mass:com_box"]["status"] == "pass" and "kg·m²" == mb["mass:inertia"]["unit"]
    assert any("external" in x for x in mp["left_out"])                # the panels, as the certifier leaves them


def test_parallel_axis_by_hand():
    """Two 1 kg points 0.1 m either side of the centre on x: Iyy = Izz = 2 x 1 x 0.1² = 0.02 kg·m², Ixx = 0."""
    I = sum(P._box_inertia(1.0, (0.0, 0.0, 0.0)) + P._shift(1.0, np.array([d, 0.0, 0.0])) for d in (-0.1, 0.1))
    assert np.allclose(I, np.diag([0.0, 0.02, 0.02]))
    box = P._box_inertia(12.0, (1.0, 2.0, 3.0))                       # m(b²+c²)/12 and so on
    assert np.allclose(np.diag(box), [13.0, 10.0, 5.0])


# ============================================================================================ other runs
def test_a_custom_box_is_not_judged_as_a_satellite(small_runs):
    out = S.call("get_pipeline", {"run_id": small_runs["box"]})
    by = {s["key"]: s for s in out["stages"]}
    assert by["subsystems"]["status"] == "not_applicable"
    ver = {g["key"]: g for g in by["verification"]["groups"]}
    assert all(ver[k]["status"] == "not_applicable" for k in ("power", "link", "thermal", "orbit"))
    assert "radiation" not in ver and ver["structure"]["status"] == "not_applicable"    # no satellite frame
    assert "whole design" in out["headline"] and "satellite" not in out["headline"]
    assert any(i["key"] == "brief:container" for i in items(out, "requirements"))


def test_a_cubesat_run_gets_the_builder_s_checks(small_runs):
    out = S.call("get_pipeline", {"run_id": small_runs["cube"]})
    by = {s["key"]: s for s in out["stages"]}
    assert by["layout"]["status"] in ("pass", "fail") and by["requirements"]["groups"]
    keys = {i["key"] for i in items(out, "verification")}
    assert "mass:inertia" in keys
    groups = {g["key"]: g for g in by["verification"]["groups"]}
    assert {"power", "link", "thermal", "orbit"} <= set(groups)       # judged, not "does not apply"
    assert all(groups[k]["status"] != "not_applicable" for k in ("power", "link", "thermal", "orbit"))
    v = out["variant_id"]
    other = next(r["variant_id"] for r in S.call("compare_variants", {"run_id": small_runs["cube"]})["rows"]
                 if r["variant_id"] != v)
    assert S.call("get_pipeline", {"run_id": small_runs["cube"], "variant_id": other})["variant_id"] == other


def test_unknown_run_and_variant_are_errors_with_the_valid_values(wildfire):
    e = S.call("get_pipeline", {"run_id": "run-nope"})["error"]
    assert e["code"] == "unknown_run"
    e = S.call("get_pipeline", {"run_id": wildfire, "variant_id": "v9-s9"})["error"]
    assert e["code"] == "unknown_variant" and "v4-s2" in e["valid_values"]


# ============================================================================================ the interfaces
def test_summary_is_small_and_keeps_only_what_needs_work(wildfire):
    out = S.call("get_pipeline", {"run_id": wildfire, "detail": "summary"})
    # about 4,500 tokens (16,000 until 2026-11-19, when Cables, the battery's depth of discharge and Radiation were added:
    # each kept item carries about 300 bytes of fields besides its sentence)
    assert len(json.dumps(out)) < 18_000
    for s in out["stages"]:
        for g in s["groups"]:
            for i in g["items"]:
                assert not i["inputs"] and i["equation"] is None
                assert i["status"] in ("fail", "unproven") or s["key"] == "requirements", (s["key"], i["title"])
    # the requirements agent reads the ASSUMED values and the orbit, with where each comes from
    req = list(items(out, "requirements"))
    assert any(i["key"] == "orbit.choice" and i["value"] for i in req)
    assumed = [i for i in req if i["key"].startswith("req:")]
    assert assumed and all(i["value"] and "ASSUMED" in i["source"] for i in assumed)
    assert any("lifetime" in i["key"] for i in assumed)
    # what the mass properties leave out stays in the summary (2026-11-17 run 2: an agent saw it blank)
    assert any("external" in x for x in out["mass_properties"]["left_out"])
    full = S.call("get_pipeline", {"run_id": wildfire})
    assert [s["status"] for s in out["stages"]] == [s["status"] for s in full["stages"]]
    assert out["headline"] == full["headline"]


def test_same_answer_on_rest_cli_and_mcp(wildfire, capsys):
    full = S.call("get_pipeline", {"run_id": wildfire})
    summary = S.call("get_pipeline", {"run_id": wildfire, "detail": "summary"})
    with TestClient(app) as c:
        r = c.get(f"/api/v4/runs/{wildfire}/pipeline")
        assert r.status_code == 200 and r.json() == full
        assert c.get("/api/v4/runs/run-nope/pipeline").status_code == 404
    assert cli.main(["pipeline", wildfire, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == summary
    assert cli.main(["pipeline", wildfire]) == 0
    text = capsys.readouterr().out
    assert full["headline"] in text and "not flight-qualified" in text and "Structure and vibration" in text

    async def go(args):
        async with Client(M.mcp) as c:
            tools = {t.name: t for t in (await c.list_tools()).tools}
            assert tools["get_pipeline"].annotations.read_only_hint
            res = await c.call_tool("get_pipeline", {"run_id": wildfire, **args})
            return res.is_error, res.structured_content
    err, sc = asyncio.run(go({}))
    assert not err and sc == summary
    err, _ = asyncio.run(go({"detail": "full"}))       # the full record is REST's and the CLI's
    assert err


def test_contract_round_trip(wildfire):
    out = S.call("get_pipeline", {"run_id": wildfire})
    assert C.GetPipelineOut.model_validate(out).model_dump(mode="json") == out


def test_the_browser_s_own_reads_stay_out_of_the_feed(wildfire):
    """The live view reads the pipeline for its row; that read is not a call anyone made in the conversation."""
    from t2s_v4 import activity
    before = activity.read()["items"]
    with TestClient(app) as c:
        assert c.get(f"/api/v4/runs/{wildfire}/pipeline", headers={"X-T2S-Client": "browser"}).status_code == 200
        assert activity.read()["items"] == before
        assert c.get(f"/api/v4/runs/{wildfire}/pipeline").status_code == 200        # a script: logged
    after = activity.read()["items"]
    assert len(after) == len(before) + 1 and after[-1]["op"] == "get_pipeline" and after[-1]["via"] == "rest"


# ============================================================================================ before packing
def test_check_design_runs_the_parts_checks_before_any_packing(wildfire, capsys):
    """The team's order: subsystem, power, link, thermal and orbit checks on a brief's parts before start_run; the
    layout and its fit checks wait, and nothing is written."""
    from t2s_v4 import paths as PA
    brief = S.core._rd(wildfire).read_run().brief
    runs_before = sorted(p.name for p in PA.runs_dir().iterdir())
    out = S.call("check_design", {"brief": brief})
    assert out["run_id"] is None and out["run_status"] is None and out["variant_id"] is None
    by = {s["key"]: s for s in out["stages"]}
    assert by["layout"]["status"] == "not_checked" and by["layout"]["answer"] == "Not packed yet"
    assert by["subsystems"]["status"] == "fail"
    assert {"The camera reaches the pixel size", "The camera covers the bands asked for"} <= {
        i["title"] for i in items(out, "subsystems") if i["status"] == "fail"}
    ver = {g["key"]: g for g in by["verification"]["groups"]}
    assert ver["fit"]["status"] == "not_checked" and not ver["fit"]["items"]
    assert ver["power"]["items"] and ver["power"]["status"] == "fail"
    assert out["mass_properties"] is None
    assert out["headline"].startswith("Not packed yet") and "fail" in out["headline"]
    assert sorted(p.name for p in PA.runs_dir().iterdir()) == runs_before            # nothing written
    # the same answer before packing as the run's own, stage by stage, for the stages that do not need a layout
    run = S.call("get_pipeline", {"run_id": wildfire})
    rs = {s["key"]: s for s in run["stages"]}
    for k in ("prompt", "requirements", "subsystems"):
        assert by[k]["status"] == rs[k]["status"] and by[k]["answer"] == rs[k]["answer"], k
    with TestClient(app) as c:
        r = c.post("/api/v4/briefs/check", json={"brief": brief})
        assert r.status_code == 200 and r.json() == out
        assert c.post("/api/v4/briefs/check", json={"brief": {"id": "x"}}).status_code == 400
    assert cli.main(["pipeline", "--brief", "benchmarks/briefs/simple-3u-amateur-relay.json"]) == 0   # inside the repo
    assert "Not packed yet" in capsys.readouterr().out


def test_while_packing_the_builder_s_checks_already_show(wildfire):
    """A run still packing: the layout is packing, fit waits, power and the rest already answer."""
    rd = S.core._rd(wildfire)
    run = rd.read_run().model_copy(update={"status": "running"})
    out = P.build_pipeline(run, None, None, []).model_dump(mode="json")
    by = {s["key"]: s for s in out["stages"]}
    assert by["layout"]["status"] == "running"
    ver = {g["key"]: g for g in by["verification"]["groups"]}
    assert ver["fit"]["status"] == "not_checked" and ver["power"]["items"]
    assert out["headline"].startswith("The parts are being packed")


# ============================================================================================ the stage agents
AGENTS = ["t2s-requirements", "t2s-subsystems", "t2s-layout", "t2s-verification", "t2s-build"]


def _front(path):
    text = path.read_text(encoding="utf-8")
    head = text.split("---", 2)[1]
    meta = {}
    for line in head.strip().splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    return meta, text


def test_one_agent_per_stage_with_only_real_tools_of_its_stage():
    """.claude/agents: each stage's agent names only t2s-v4 tools that exist (plus reading MCP resources), the stages
    are covered once each, in order, and the lead's command hands work to every one of them."""
    from t2s_v4 import paths as PA
    real = {f"mcp__t2s-v4__{n}" for n in S.FUNCTIONS} | {"ReadMcpResourceTool", "ListMcpResourcesTool"}
    used: dict[str, set[str]] = {}
    for n, name in enumerate(AGENTS, start=2):
        meta, text = _front(PA.REPO / ".claude" / "agents" / f"{name}.md")
        assert meta["name"] == name
        assert meta["description"].startswith(f"Stage {n} of the Text-to-Spaceship pipeline"), name
        tools = {t.strip() for t in meta["tools"].split(",")}
        assert tools <= real, (name, tools - real)
        used[name] = tools
        assert "verified" in text, name           # every stage carries the honesty rule
    # each design tool belongs to the stage that does that job
    assert "mcp__t2s-v4__start_run" in used["t2s-layout"] and all(
        "mcp__t2s-v4__start_run" not in used[a] for a in AGENTS if a != "t2s-layout")
    assert "mcp__t2s-v4__get_pipeline" in used["t2s-verification"]
    assert "mcp__t2s-v4__list_catalog" in used["t2s-subsystems"]
    assert not any("generate_part" in t for ts in used.values() for t in ts)
    lead = (PA.REPO / ".claude" / "commands" / "t2s-design.md").read_text(encoding="utf-8")
    pos = [lead.index(f"`{a}`") for a in AGENTS]
    assert pos == sorted(pos)
    assert "$ARGUMENTS" in lead and "flight-ready" in lead
