"""Scripted MCP end to end (no LLM): spawn the stdio server "t2s-v4" exactly as v4/mcp.json does, with the official
mcp client SDK; validate the slice brief, start a run, poll get_run until done, and check that the verdict is the
one `t2s4 run --json` reaches on the same brief with the same budget. Both go through the process pool.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
from pathlib import Path

import pytest
from mcp import Client
from mcp.client.stdio import StdioServerParameters

REPO = Path(__file__).resolve().parents[2]
SLICE = "benchmarks/briefs/simple-3u-amateur-relay.json"
DEMO = "v4/fixtures/briefs/v4-demo-3u-small-modules.json"
WORKERS = "3"


def _env(data: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "T2S_V4_WORKERS"}
    env.update(T2S_V4_DATA=str(data), T2S_V4_WORKERS=WORKERS)
    return env


def server_params(data: Path) -> StdioServerParameters:
    cfg = json.loads((REPO / "v4" / "mcp.json").read_text())["mcpServers"]["t2s-v4"]
    return StdioServerParameters(command=cfg["command"], args=cfg["args"], env=_env(data), cwd=str(REPO))


def mcp_run(brief: str, budget: int, data: Path) -> dict:
    async def main():
        async with Client(server_params(data), read_timeout_seconds=90) as c:
            names = {t.name for t in (await c.list_tools()).tools}
            v = await c.call_tool("validate_brief", {"brief": brief})
            assert not v.is_error and v.structured_content["ok"], v
            s = await c.call_tool("start_run", {"brief": brief, "budget_evals": budget})
            assert not s.is_error, s.content
            rid = s.structured_content["run_id"]
            seq, kinds, polls, t0 = 0, [], 0, time.monotonic()
            while True:
                g = await c.call_tool("get_run", {"run_id": rid, "since_seq": seq, "wait_s": 30})
                assert not g.is_error, g.content
                out = g.structured_content
                assert [e["seq"] for e in out["events"]] == list(range(seq + 1, seq + 1 + len(out["events"])))
                kinds += [e["kind"] for e in out["events"]]
                seq, polls = out["last_seq"], polls + 1
                if out["status"] in ("done", "failed"):
                    break
                assert time.monotonic() - t0 < 900, "run did not finish within 15 minutes"
            cmp_ = (await c.call_tool("compare_variants", {"run_id": rid})).structured_content
            best = out["best_variant_id"] or cmp_["rows"][0]["variant_id"]
            cert = (await c.call_tool("certify_layout", {"run_id": rid, "variant_id": best})).structured_content
            return {"names": names, "run_id": rid, "verdict": out["verdict"], "best": out["best_variant_id"],
                    "rows": cmp_["rows"], "kinds": kinds, "polls": polls, "certify": cert}
    return asyncio.run(main())


def cli_run(brief: str, budget: int, data: Path) -> dict:
    p = subprocess.run([str(REPO / "v4" / "t2s4"), "run", brief, "--budget", str(budget), "--json"], cwd=REPO,
                       env=_env(data), capture_output=True, text=True, timeout=900)
    assert p.returncode == 0, p.stderr[-2000:]
    return json.loads(p.stdout)


def check_same_verdict(brief: str, budget: int, tmp_path: Path) -> tuple[dict, dict]:
    m = mcp_run(brief, budget, tmp_path / "mcp")
    cli = cli_run(brief, budget, tmp_path / "cli")
    assert m["names"] == {"validate_brief", "start_run", "generate_variants", "propose_layout", "certify_layout",
                          "compare_variants", "explain_check", "get_run", "get_outputs", "get_variant",
                          "generate_build_log", "generate_part", "list_catalog", "get_steps", "list_packers",
                          "recommend_packers", "get_pipeline", "check_design", "check_structure",
                          "attribute_constraints", "export_package", "route_harness", "read_sentence",
                          "check_power", "check_battery", "check_thermal", "check_orbit_life", "check_radiation",
                          "what_would_work", "start_design", "get_design"}
    assert m["kinds"][:2] == ["brief.validated", "parts.chosen"] and m["kinds"].count("variant.packed") == 6
    assert (tmp_path / "mcp" / "runs" / m["run_id"] / "events.jsonl").is_file()
    assert m["verdict"] == cli["get_run"]["verdict"]
    assert sum(r["certified"] for r in m["rows"]) == cli["certified_count"]
    assert m["certify"]["certified"] == (m["verdict"] == "certified")
    # Budgets are evaluations and seeds are fixed, so each variant lands the same way through both transports.
    row = lambda r: (r["variant_id"], r["certified"], r["checks_passed"], r["checks_total"])  # noqa: E731
    assert sorted(map(row, m["rows"])) == sorted(map(row, cli["compare_variants"]["rows"]))
    return m, cli


def test_mcp_slice_brief_matches_cli(tmp_path):
    m, cli = check_same_verdict(SLICE, 300, tmp_path)
    assert m["verdict"] in ("certified", "no_certified_layout")


@pytest.mark.slow
def test_mcp_demo_brief_certifies_like_cli(tmp_path):
    m, cli = check_same_verdict(DEMO, 2000, tmp_path)
    assert m["verdict"] == "certified" and m["best"] is not None
    assert m["best"] == cli["get_run"]["best_variant_id"]
