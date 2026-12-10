"""The t2s-v4 MCP server in process (mcp client SDK, no LLM): one test per tool, plus schemas, resources, prompt.

Jobs run inline (T2S_V4_WORKERS=0) and data goes to a temporary folder, so start_run returns a finished run.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest
from mcp import Client
from t2s_v4 import contract as C
from t2s_v4 import mcp_server as M
from t2s_v4.activity import REASON_OPS
from t2s_v4 import service as S
from t2s_v4.runs import RunDir

REPO = Path(__file__).resolve().parents[2]
SLICE = "benchmarks/briefs/simple-3u-amateur-relay.json"
READ_ONLY = {"validate_brief", "certify_layout", "compare_variants", "explain_check", "get_run", "get_variant",
             "list_catalog", "get_steps", "list_packers", "recommend_packers", "get_pipeline", "check_design", "read_sentence",
             "check_power", "check_battery", "check_thermal", "check_orbit_life", "check_radiation", "what_would_work",
             "get_design"}


def mcp_call(steps):
    """Run `steps(client)` (an async function) against the in-process server and return its result."""
    async def main():
        async with Client(M.mcp) as c:
            return await steps(c)
    return asyncio.run(main())


def tool(name: str, args: dict) -> tuple[bool, dict]:
    async def steps(c):
        r = await c.call_tool(name, args)
        sc = r.structured_content
        if sc is None and r.content:
            try:
                sc = json.loads(r.content[0].text)
            except json.JSONDecodeError:
                sc = {"text": r.content[0].text}
        return r.is_error, sc
    return mcp_call(steps)


@pytest.fixture
def run(v4_data, small_brief):
    err, out = tool("start_run", {"brief": small_brief, "budget_evals": 300})
    assert not err, out
    return out


# ============================================================================================ the tool list
def test_tools_are_the_operations_with_strict_schemas():
    tools = mcp_call(lambda c: c.list_tools())
    tools = {t.name: t for t in tools.tools}
    assert set(tools) == set(S.FUNCTIONS) == set(C.OPERATIONS)
    for name, t in tools.items():
        in_model, out_model = C.OPERATIONS[name]
        # the optional `reason` (activity feed only, never the operation's input) on the tools that change something
        extra = {"reason"} if name in REASON_OPS else set()
        assert set(t.input_schema["properties"]) == set(in_model.model_fields) | extra, name
        assert t.input_schema.get("additionalProperties") is False, name
        assert t.output_schema is not None, name
        assert t.description.startswith("Use "), name
        assert len(t.description) < 300, name
        assert t.annotations.read_only_hint is (name in READ_ONLY), name
        assert t.annotations.destructive_hint is False and t.annotations.open_world_hint is False
        assert name in M.TIME_LIMIT_S
    sr = tools["start_run"].input_schema["properties"]
    assert sr["budget_evals"]["default"] == 2000 and sr["wall_limit_s"]["default"] == 120
    gr = tools["get_run"].input_schema["properties"]["wait_s"]
    assert gr["maximum"] == 30 and gr["minimum"] == 0
    pose = tools["propose_layout"].input_schema["$defs"]["PoseArg"]
    assert pose["additionalProperties"] is False and "position_mm" in pose["properties"]


def test_unknown_argument_is_refused(v4_data):
    err, out = tool("validate_brief", {"brief": SLICE, "bogus": 1})
    assert err and "Extra inputs are not permitted" in out["text"]
    err, out = tool("get_run", {"run_id": "x", "wait_s": 99})
    assert err


# ============================================================================================ one test per tool
def test_validate_brief(v4_data):
    err, out = tool("validate_brief", {"brief": SLICE})
    assert not err and out["ok"] and out["unsupported_reason"] is None
    assert out["brief_sha256"] == hashlib.sha256((REPO / SLICE).read_bytes()).hexdigest()
    assert out == S.call("validate_brief", {"brief": SLICE})
    err, out = tool("validate_brief", {"brief": {"format": "t2s-brief/1", "id": "Bad Id"}})
    assert not err and out["ok"] is False and out["errors"]


def test_validate_brief_unsupported(v4_data, small_brief):
    err, out = tool("validate_brief", {"brief": dict(small_brief, form_factor="1U")})
    assert not err and out["ok"] and "3U, 6U and 12U" in out["unsupported_reason"]


def test_start_run(run, v4_data):
    assert set(run) == {"run_id", "brief_rev", "job_id", "view_url"} and run["brief_rev"] == 1   # view_url: additive
    rd = RunDir(run["run_id"])
    assert str(rd.root).startswith(str(v4_data)) and rd.read_run().budget_evals == 300


def test_start_run_errors(v4_data, small_brief):
    err, out = tool("start_run", {"brief": dict(small_brief, id="Bad Id")})
    assert err and out["error"]["code"] == "invalid_brief"
    err, out = tool("start_run", {"brief": dict(small_brief, form_factor="2U")})
    assert err and out["error"]["code"] == "unsupported_brief"


def test_fixed_feedback_hides_the_parameter_and_wins(v4_data, small_brief):
    """T2S_V4_MCP_FEEDBACK (fix_feedback) is the interface switch of the tool-design comparison."""
    def schema():
        tools = mcp_call(lambda c: c.list_tools())
        return next(t for t in tools.tools if t.name == "start_run").input_schema
    assert "feedback" in schema()["properties"]
    try:
        M.fix_feedback("plain")
        assert "feedback" not in schema()["properties"]
        err, out = tool("start_run", {"brief": small_brief, "budget_evals": 300})
        assert not err, out
        assert RunDir(out["run_id"]).read_run().feedback == "plain"
        M.fix_feedback("structured")   # even an explicit argument loses to the fixed mode
        err, out = tool("start_run", {"brief": small_brief, "budget_evals": 300, "feedback": "plain"})
        assert not err and RunDir(out["run_id"]).read_run().feedback == "structured"
        with pytest.raises(ValueError):
            M.fix_feedback("loud")
    finally:
        M.fix_feedback(None)
    assert "feedback" in schema()["properties"] and M.FIXED_FEEDBACK is None


def test_get_run(run):
    err, out = tool("get_run", {"run_id": run["run_id"]})
    assert not err and out["status"] == "done" and out["verdict"] in ("certified", "no_certified_layout")
    assert out == S.call("get_run", {"run_id": run["run_id"]})
    err, tail = tool("get_run", {"run_id": run["run_id"], "since_seq": out["last_seq"] - 2, "wait_s": 0})
    assert [e["seq"] for e in tail["events"]] == [out["last_seq"] - 1, out["last_seq"]]
    err, out = tool("get_run", {"run_id": "run-nope"})
    assert err and out["error"]["code"] == "unknown_run"


def test_compare_variants(run):
    err, out = tool("compare_variants", {"run_id": run["run_id"]})
    assert not err and len(out["rows"]) == 6
    rows = [C.CompareRow.model_validate(r) for r in out["rows"]]
    assert rows == sorted(rows, key=C.rank_key)
    assert out == S.call("compare_variants", {"run_id": run["run_id"]})


def test_certify_layout(run):
    rd = RunDir(run["run_id"])
    for vid in rd.variant_ids():
        err, out = tool("certify_layout", {"run_id": run["run_id"], "variant_id": vid})
        assert not err
        v = rd.read_variant(vid)
        assert out["certified"] == v.certified and out["checks_total"] == v.checks_total
        assert out["certified"] == (out["checks_passed"] == out["checks_total"])
    err, out = tool("certify_layout", {"run_id": run["run_id"], "variant_id": "zz"})
    assert err and out["error"]["code"] == "unknown_variant" and "v4-s1" in out["error"]["valid_values"]


def test_explain_check(run):
    err, out = tool("explain_check", {"run_id": run["run_id"], "variant_id": "v4-s1", "check": "max_mass_kg"})
    assert not err and out["unit"] == "kg" and out["rule"] and out["source"]
    err, out = tool("explain_check", {"run_id": run["run_id"], "variant_id": "v4-s1", "check": "nope"})
    assert err and out["error"]["code"] == "unknown_check" and "layout_validated" in out["error"]["valid_values"]


def test_get_outputs(run):
    err, out = tool("get_outputs", {"run_id": run["run_id"], "variant_id": "v4-s1"})
    assert not err and out["kind"] == "bom"
    assert "gomspace-nanomind-a3200" in {r["part_id"] for r in out["rows"]}
    assert (RunDir(run["run_id"]).variant_dir("v4-s1") / "bom.json").is_file()
    err, out = tool("get_outputs", {"run_id": run["run_id"], "variant_id": "v4-s1", "kind": "drawings"})
    assert err


def test_get_variant(run):
    err, out = tool("get_variant", {"run_id": run["run_id"], "variant_id": "v4-s1"})
    assert not err and out == S.call("get_variant", {"run_id": run["run_id"], "variant_id": "v4-s1"})
    g = C.GetVariantOut.model_validate(out)
    assert g.variant.variant_id == "v4-s1" and g.envelope.form_factor == "3U" and g.stale is False
    packed = {p.part_id for p in g.parts if p.role == "packed"}
    assert {p.part_id for p in g.variant.placements} <= packed
    assert {p.role for p in g.parts} == {"packed", "external", "frame"}
    err, out = tool("get_variant", {"run_id": run["run_id"], "variant_id": "zz"})
    assert err and out["error"]["code"] == "unknown_variant" and "v4-s1" in out["error"]["valid_values"]
    err, out = tool("get_variant", {"run_id": run["run_id"], "variant_id": "v4-s1", "extra": 1})
    assert err


def test_run_limits_are_bounded_in_schemas(v4_data):
    tools = {t.name: t for t in mcp_call(lambda c: c.list_tools()).tools}
    sr = tools["start_run"].input_schema["properties"]
    assert sr["budget_evals"]["maximum"] == C.MAX_BUDGET_EVALS and sr["wall_limit_s"]["maximum"] == C.MAX_WALL_LIMIT_S
    assert tools["generate_variants"].input_schema["properties"]["budget_evals"]["maximum"] == C.MAX_BUDGET_EVALS
    err, _ = tool("start_run", {"brief": SLICE, "wall_limit_s": 3600})
    assert err


def test_generate_variants(run):
    err, out = tool("generate_variants", {"run_id": run["run_id"], "form_factor": "6U", "seeds": 1,
                                          "packers": ["V4"], "budget_evals": 200})
    assert not err and out["job_id"] and out["variant_ids"] == ["v4-s1-6u"]
    err, out = tool("generate_variants", {"run_id": run["run_id"], "form_factor": "2U"})
    assert err


def test_propose_layout(run):
    parts = [{"part_id": "gomspace-nanomind-a3200"}, {"part_id": "spacemanic-celeste"}]
    poses = [{"part_id": "gomspace-nanomind-a3200", "orient": 0, "position_mm": [0, 0, 0]},
             {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 2]}]
    err, out = tool("propose_layout", {"run_id": run["run_id"], "parts": parts, "poses": poses})
    assert not err and out == {"variant_id": "p1"}
    err, cert = tool("certify_layout", {"run_id": run["run_id"], "variant_id": "p1"})
    assert not err and cert["certified"] is False
    assert any(f.get("level") == "OVERLAP" for f in cert["failures"])
    err, out = tool("propose_layout", {"run_id": run["run_id"], "parts": [{"part_id": "no-such"}]})
    assert err and out["error"]["code"] == "unknown_part"
    err, out = tool("propose_layout", {"run_id": run["run_id"], "parts": parts,
                                       "poses": [{"part_id": "x", "orient": 0, "position_mm": [0, 0], "z": 1}]})
    assert err


def test_time_limit(monkeypatch, v4_data):
    import time

    def slow(name, args, **kw):
        time.sleep(2)
        return {}
    monkeypatch.setitem(M.TIME_LIMIT_S, "compare_variants", 0.2)
    monkeypatch.setattr(M.service, "call", slow)
    err, out = tool("compare_variants", {"run_id": "run-x"})
    assert err and "did not answer within 0.2 s" in out["text"]


# ============================================================================================ resources and prompt
def test_resources():
    async def steps(c):
        uris = sorted(str(r.uri) for r in (await c.list_resources()).resources)
        tmpl = [t.uri_template for t in (await c.list_resource_templates()).resource_templates]
        texts = {u: (await c.read_resource(u)).contents[0].text for u in uris}
        part = (await c.read_resource("t2s-v4://catalog/gomspace-nanomind-a3200")).contents[0].text
        return uris, tmpl, texts, part
    uris, tmpl, texts, part = mcp_call(steps)
    assert uris == ["t2s-v4://brief-schema", "t2s-v4://catalog", "t2s-v4://checks", "t2s-v4://form-factors",
                    "t2s-v4://packers"]
    assert tmpl == ["t2s-v4://catalog/{catalog_id}"]
    assert "CatalogPart" in json.loads(texts["t2s-v4://brief-schema"])["$defs"]
    cat = json.loads(texts["t2s-v4://catalog"])["parts"]
    assert any(r["catalog_id"] == "gomspace-nanomind-a3200" and r["v4_can_pack"] for r in cat)
    checks = json.loads(texts["t2s-v4://checks"])
    assert [c["check"] for c in checks["checks"]] == list(C.CHECK_NAMES)
    assert "benchmarks.runner.score()" in checks["certified"]
    ffs = json.loads(texts["t2s-v4://form-factors"])["form_factors"]
    assert [f["form_factor"] for f in ffs] == ["3U", "6U", "12U"]
    assert ffs[0]["hi_mm"] == [50.0, 50.0, 170.25]
    assert json.loads(part)["id"] == "gomspace-nanomind-a3200"


def test_prompt():
    async def steps(c):
        ps = (await c.list_prompts()).prompts
        got = await c.get_prompt("design_from_brief", {"brief": SLICE})
        return ps, got
    ps, got = mcp_call(steps)
    assert [p.name for p in ps] == ["design_from_brief", "design_as_the_designer"]
    text = got.messages[0].content.text
    assert SLICE in text and "validate_brief" in text and "not flight-qualified" in text
    assert "flight-ready" not in M.INSTRUCTIONS.replace("never call one flight-ready", "")
