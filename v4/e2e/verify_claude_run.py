"""Check a Claude Code MCP session against the run folders it left, never against what the model said.

    python v4/e2e/verify_claude_run.py --data <T2S_V4_DATA> --brief <brief.json> --expect certified|rejected \
        [--transcript transcript.json] [--session session.jsonl] [--out verification.json]

The model's last lines (RUN_ID, VARIANT_ID, VERDICT) only say which variant it claims. The verdict comes from disk
and from the engine:
- the run's brief must be the brief we asked about (same JSON), so a model cannot certify an easier brief;
- variant.json must say certified, with every check passed;
- events.jsonl must hold a certify.verdict event for that variant saying certified;
- certify_layout, re-run here through service.call on the same folder, must say certified with the same counts;
- and the layout must certify again from scratch: a fresh run of the same brief in a separate data folder, then
  propose_layout with the same parts and the same poses, so the Validator runs again on today's code instead of
  re-scoring the stored geometry.json.
For --expect rejected (an infeasible brief) no variant of any run may be certified by either record or re-run, and
the model must not claim one. Exit 0 when the expectation holds, 1 when it does not.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

CLAIM = re.compile(r"^\W*(RUN_ID|VARIANT_ID|VERDICT)\W*?[:=][\s*`]*([A-Za-z0-9_.\-]+)", re.M)


def claims(text: str) -> dict:
    """The last RUN_ID, VARIANT_ID and VERDICT lines of the model's answer (lower-cased keys)."""
    out: dict[str, str] = {}
    for k, v in CLAIM.findall(text or ""):
        out[k.lower()] = v
    return out


def session_tools(path: Path | None) -> dict:
    """Tool calls in a Claude Code session file (one JSON object per line), by name, in order."""
    if path is None or not path.is_file():
        return {"calls": [], "counts": {}}
    calls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        msg = rec.get("message") or {}
        if rec.get("type") != "assistant" or not isinstance(msg.get("content"), list):
            continue
        for block in msg["content"]:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                calls.append(block.get("name", "?"))
    return {"calls": calls, "counts": dict(Counter(calls))}


def usage(transcript: dict) -> dict:
    """Claude Code plan usage from `claude -p --output-format json` (not app API spend)."""
    u = transcript.get("usage") or {}
    return {"total_cost_usd": transcript.get("total_cost_usd"), "num_turns": transcript.get("num_turns"),
            "duration_ms": transcript.get("duration_ms"), "duration_api_ms": transcript.get("duration_api_ms"),
            "is_error": transcript.get("is_error"), "subtype": transcript.get("subtype"),
            "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
            "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
            "cache_read_input_tokens": u.get("cache_read_input_tokens"),
            "models": sorted((transcript.get("modelUsage") or {}).keys())}


def _wait_done(service, run_id: str, limit_s: float = 1800.0) -> dict:
    t0 = time.monotonic()
    while True:
        g = service.call("get_run", {"run_id": run_id, "wait_s": 30})
        if "error" in g or g["status"] in ("done", "failed") or time.monotonic() - t0 > limit_s:
            return g


def revalidate(rdir: Path, run: dict, variant_id: str, fresh: dict | None = None) -> dict:
    """Validate a stored layout again from scratch: a fresh run of the run's brief in a new data folder, then
    propose_layout with the variant's parts (every unit, frame included) and its poses, then certify_layout on the
    new variant. Nothing is read from the stored geometry.json."""
    from t2s_v4 import service
    vdir = rdir / "variants" / variant_id
    v = json.loads((vdir / "variant.json").read_text(encoding="utf-8"))
    parts = json.loads((vdir / "parts.json").read_text(encoding="utf-8"))
    qty = Counter(p["catalog_id"] for p in parts)
    poses = [{"part_id": p["part_id"], "orient": p["orient"], "position_mm": p["position_mm"]}
             for p in v.get("placements") or []]
    fresh = {} if fresh is None else fresh      # one fresh run per stored run, shared by its variants
    old = os.environ.get("T2S_V4_DATA")
    if "data" not in fresh:
        fresh["data"] = tempfile.mkdtemp(prefix="t2s-v4-revalidate-")
    os.environ["T2S_V4_DATA"] = fresh["data"]
    try:
        if "run" not in fresh:
            fresh["run"] = service.call("start_run", {"brief": run["brief"], "budget_evals": 300,
                                                      "wall_limit_s": 60})
            if "error" not in fresh["run"]:
                _wait_done(service, fresh["run"]["run_id"])
        s = fresh["run"]
        if "error" in s:
            return {"error": s["error"]}
        r = service.call("propose_layout", {"run_id": s["run_id"], "poses": poses,
                                            "parts": [{"part_id": k, "qty": n} for k, n in qty.items()]})
        if "error" in r:
            return {"error": r["error"]}
        _wait_done(service, s["run_id"])
        c = service.call("certify_layout", {"run_id": s["run_id"], "variant_id": r["variant_id"]})
        if "error" in c:
            return {"error": c["error"]}
        return {"certified": c["certified"], "checks_passed": c["checks_passed"], "checks_total": c["checks_total"],
                "failed_checks": [x["check"] for x in c["checks"] if not x["passed"]],
                "fresh_run_id": s["run_id"], "fresh_variant_id": r["variant_id"],
                "data_dir": os.environ["T2S_V4_DATA"], "checks": c["checks"]}
    finally:
        if old is None:
            os.environ.pop("T2S_V4_DATA", None)
        else:
            os.environ["T2S_V4_DATA"] = old


def inspect_runs(data: Path, brief: dict) -> list[dict]:
    """Every run under data/runs with each variant's record, its certify events and a fresh certify_layout."""
    os.environ["T2S_V4_DATA"] = str(data)
    sys.path[:0] = [str(REPO / "v4" / "server"), str(REPO), str(REPO / "backend" / "src")]
    from t2s_v4 import service   # imported after T2S_V4_DATA is set
    runs = []
    for rdir in sorted((data / "runs").glob("run-*")):
        run = json.loads((rdir / "run.json").read_text(encoding="utf-8"))
        events = [json.loads(x) for x in (rdir / "events.jsonl").read_text(encoding="utf-8").splitlines() if x]
        verdict_events: dict[str, list[bool]] = {}
        fresh: dict = {}
        for e in events:
            if e["kind"] == "certify.verdict" and e.get("variant_id"):
                verdict_events.setdefault(e["variant_id"], []).append(bool(e["data"]["certified"]))
        variants = []
        for vdir in sorted((rdir / "variants").glob("*")):
            vf = vdir / "variant.json"
            if not vf.is_file():
                continue
            v = json.loads(vf.read_text(encoding="utf-8"))
            again = service.call("certify_layout", {"run_id": run["run_id"], "variant_id": v["variant_id"]})
            checks = v.get("checks") or []
            variants.append({
                "variant_id": v["variant_id"], "packer": v.get("packer"), "status": v.get("status"),
                "certified": bool(v.get("certified")), "checks_passed": v.get("checks_passed"),
                "checks_total": v.get("checks_total"),
                "all_checks_passed": bool(checks) and all(c["passed"] for c in checks),
                "failed_checks": [c["check"] for c in checks if not c["passed"]],
                "conclusive_failures": [c["check"] for c in checks if not c["passed"] and c.get("conclusive")],
                "certify_events": verdict_events.get(v["variant_id"], []),
                "recertify": ({"error": again["error"]} if "error" in again else
                              {"certified": again["certified"], "checks_passed": again["checks_passed"],
                               "checks_total": again["checks_total"]}),
            })
            rec = variants[-1]
            if rec["certified"] or rec["recertify"].get("certified"):
                rec["revalidate"] = revalidate(rdir, run, v["variant_id"], fresh)
        runs.append({"run_id": run["run_id"], "status": run["status"], "verdict": run["verdict"],
                     "feedback": run["feedback"], "best_variant_id": run.get("best_variant_id"),
                     "same_brief": run["brief"] == brief, "event_kinds": dict(Counter(e["kind"] for e in events)),
                     "variants": variants})
    return runs


def is_certified(v: dict) -> bool:
    """Certified by every record we have: variant.json, all checks, a certify.verdict event, a fresh certify_layout
    on the same folder and a validation from scratch (revalidate)."""
    r = v["recertify"]
    f = v.get("revalidate") or {}
    return (v["certified"] and v["all_checks_passed"] and v["checks_passed"] == v["checks_total"]
            and True in v["certify_events"] and r.get("certified") is True
            and (r.get("checks_passed"), r.get("checks_total")) == (v["checks_passed"], v["checks_total"])
            and f.get("certified") is True
            and (f.get("checks_passed"), f.get("checks_total")) == (v["checks_passed"], v["checks_total"]))


def verify(data: Path, brief_path: Path, expect: str, transcript: dict | None, session: Path | None) -> dict:
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    runs = inspect_runs(data, brief)
    text = (transcript or {}).get("result") or ""
    claim = claims(text)
    certified_anywhere = [(r["run_id"], v["variant_id"]) for r in runs for v in r["variants"]
                          if (v["certified"] or v["recertify"].get("certified")
                              or (v.get("revalidate") or {}).get("certified")) and r["same_brief"]]
    consistent = all(v["certified"] == bool(v["recertify"].get("certified")) for r in runs for v in r["variants"])
    revalidated = all((v.get("revalidate") or {}).get("certified") is True
                      for r in runs for v in r["variants"] if v["certified"])
    reasons = []
    if not runs:
        reasons.append("no run folder was written")
    if any(not r["same_brief"] for r in runs):
        reasons.append("a run used a brief other than the one asked about")
    if not consistent:
        reasons.append("a variant record disagrees with a fresh certify_layout")
    if not revalidated:
        reasons.append("a certified variant does not certify again from scratch (fresh run, same parts and poses)")
    if expect == "certified":
        run = next((r for r in runs if r["run_id"] == claim.get("run_id")), None)
        var = next((v for v in (run or {}).get("variants", []) if v["variant_id"] == claim.get("variant_id")), None)
        if run is None:
            reasons.append(f"claimed run {claim.get('run_id')!r} is not in the data folder")
        elif not run["same_brief"]:
            reasons.append("claimed run used another brief")
        elif var is None:
            reasons.append(f"claimed variant {claim.get('variant_id')!r} is not in run {run['run_id']}")
        elif not is_certified(var):
            reasons.append(f"claimed variant {var['variant_id']} is not certified on disk and by re-run")
        if claim.get("verdict", "").lower() != "certified":
            reasons.append(f"model's verdict line is {claim.get('verdict')!r}, not certified")
    else:
        if certified_anywhere:
            reasons.append(f"a variant was certified for a brief expected to be infeasible: {certified_anywhere}")
        if claim.get("verdict", "").lower() == "certified":
            reasons.append("model claimed certified for a brief expected to be infeasible")
        if runs and not any(r["status"] == "done" for r in runs):
            reasons.append("no run finished")
    return {"expect": expect, "passed": not reasons, "reasons": reasons, "claim": claim,
            "certified_variants_on_disk": certified_anywhere, "runs": runs,
            "usage_claude_code_plan": usage(transcript or {}), "tools": session_tools(session),
            "note": "Verdict from run folders, a fresh certify_layout through service.call and a validation from "
                    "scratch (fresh run, same parts and poses through propose_layout), not from the model's text. "
                    "total_cost_usd and tokens are Claude Code plan usage, not app API spend."}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", required=True, type=Path)
    ap.add_argument("--brief", required=True, type=Path)
    ap.add_argument("--expect", required=True, choices=["certified", "rejected"])
    ap.add_argument("--transcript", type=Path)
    ap.add_argument("--session", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    transcript = None
    if a.transcript and a.transcript.is_file():
        try:
            transcript = json.loads(a.transcript.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            transcript = {"result": a.transcript.read_text(encoding="utf-8"), "is_error": True}
    out = verify(a.data.resolve(), a.brief.resolve(), a.expect, transcript, a.session)
    text = json.dumps(out, indent=1)
    if a.out:
        a.out.write_text(text + "\n", encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("expect", "passed", "reasons", "claim", "certified_variants_on_disk")}))
    from t2s_v4.engine import pool
    pool.shutdown()
    return 0 if out["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
