"""The 3b slice for real: t2s4 run through the process pool (slow; run with -m slow)."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
T2S4 = REPO / "v4" / "t2s4"


def run_cli(brief: str, data: Path) -> tuple[int, dict]:
    env = dict(os.environ, T2S_V4_DATA=str(data))
    env.pop("T2S_V4_WORKERS", None)
    p = subprocess.run([str(T2S4), "run", brief, "--json"], cwd=REPO, env=env, capture_output=True, text=True,
                       timeout=900)
    assert p.returncode == 0, p.stderr[-2000:]
    return p.returncode, json.loads(p.stdout)


def check_story(out: dict) -> list[dict]:
    from t2s_v4 import contract as C
    from t2s_v4.engine.certify import gate
    from benchmarks.brief import Brief
    rd = Path(out["run_dir"])
    run = C.RunRecord.model_validate_json((rd / "run.json").read_text())
    events = [C.Event.model_validate_json(x) for x in (rd / "events.jsonl").read_text().splitlines() if x.strip()]
    assert [e.seq for e in events] == list(range(1, len(events) + 1))
    brief = Brief.model_validate(run.brief)
    variants = []
    for row in out["compare_variants"]["rows"]:
        v = C.VariantRecord.model_validate_json((rd / "variants" / row["variant_id"] / "variant.json").read_text())
        if v.checks:
            assert gate(brief, v.checks)["certified"] == v.certified
        variants.append(v)
    return variants


@pytest.mark.slow
def test_slice_simple_relay(tmp_path):
    rc, out = run_cli("benchmarks/briefs/simple-3u-amateur-relay.json", tmp_path)
    assert out["variants"] == 6 and out["wall_s"] < 600 and Path(out["events_path"]).is_file()
    variants = check_story(out)
    assert out["get_run"]["verdict"] in ("certified", "no_certified_layout")
    assert all(v.status in ("done", "timed_out", "failed") for v in variants)


@pytest.mark.slow
def test_slice_infeasible_brief(tmp_path):
    rc, out = run_cli("benchmarks/briefs/infeasible-3u-multiscape200.json", tmp_path)
    assert out["get_run"]["verdict"] == "no_certified_layout" and out["certified_count"] == 0
    assert "total mass" in out["verdict_reason"] and "max_mass_kg" not in out["verdict_reason"]
    variants = check_story(out)
    payloads = [f for v in variants for f in v.failures]
    assert any(f.check == "max_mass_kg" and f.measured > 6 and f.unit == "kg" for f in payloads)
    assert any(f.check == "all_parts_placed" for f in payloads)


@pytest.mark.slow
def test_slice_demo_brief_certifies(tmp_path):
    rc, out = run_cli("v4/fixtures/briefs/v4-demo-3u-small-modules.json", tmp_path)
    assert out["get_run"]["verdict"] == "certified" and out["certified_count"] >= 1 and out["wall_s"] < 600
    variants = check_story(out)
    best = out["get_run"]["best_variant_id"]
    assert out["compare_variants"]["rows"][0]["variant_id"] == best
    assert (Path(out["run_dir"]) / "variants" / best / "bom.json").is_file()
    assert (Path(out["run_dir"]) / "variants" / best / "certificate.json").is_file()
    assert all(v.certified == (v.verdict == "certified") for v in variants)
