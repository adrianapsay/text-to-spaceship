"""Table of the tool-design comparison cells from their verification.json and meta.json (no model calls).

    python3 v4/e2e/summarize_tool_design.py docs/agent/evidence/phase3/tool-design [extra cell dirs ...]

Prints one markdown row per cell and per-design totals as JSON. A cell scores 1 when verify_claude_run.py passed it:
certified on disk and by re-run for a feasible brief, or no certified variant and no certified claim for an infeasible
one. total_cost_usd is Claude Code plan usage, not app API spend.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def cells(paths: list[Path]) -> list[dict]:
    out = []
    for root in paths:
        dirs = [root] if (root / "verification.json").is_file() else sorted(p for p in root.iterdir() if p.is_dir())
        for d in dirs:
            vf, mf = d / "verification.json", d / "meta.json"
            if not vf.is_file() or not mf.is_file():
                continue
            v, m = json.loads(vf.read_text()), json.loads(mf.read_text())
            u = v["usage_claude_code_plan"]
            calls = v["tools"]["calls"]
            out.append({"dir": str(d), "design": m["design"], "brief": Path(m["brief"]).stem, "expect": m["expect"],
                        "passed": v["passed"], "claim": v["claim"].get("verdict"), "turns": u["num_turns"],
                        "tool_calls": len(calls), "proposals": calls.count("mcp__t2s-v4__propose_layout"),
                        "wall_s": m["wall_s"], "cost_usd": u["total_cost_usd"], "out_tokens": u["output_tokens"],
                        "subtype": u["subtype"], "reasons": v["reasons"],
                        "certified_on_disk": v["certified_variants_on_disk"]})
    return out


def main() -> int:
    rows = cells([Path(p) for p in sys.argv[1:]])
    print("| Design | Brief | Expect | Score | Model's verdict | Turns | Tool calls | propose_layout | Wall s | "
          "total_cost_usd |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(rows, key=lambda r: (r["design"], r["brief"])):
        print(f"| {r['design']} | {r['brief']} | {r['expect']} | {int(r['passed'])} | {r['claim']} | {r['turns']} | "
              f"{r['tool_calls']} | {r['proposals']} | {r['wall_s']} | {r['cost_usd']:.3f} |")
    totals = {}
    for r in rows:
        t = totals.setdefault(r["design"], {"cells": 0, "score": 0, "cost_usd": 0.0, "wall_s": 0, "turns": 0,
                                            "feasible_certified": 0, "feasible": 0})
        t["cells"] += 1
        t["score"] += int(r["passed"])
        t["cost_usd"] += r["cost_usd"] or 0.0
        t["wall_s"] += r["wall_s"]
        t["turns"] += r["turns"] or 0
        if r["expect"] == "certified":
            t["feasible"] += 1
            t["feasible_certified"] += int(r["passed"])
    for t in totals.values():
        t["cost_usd"] = round(t["cost_usd"], 4)
        t["certified_per_usd"] = round(t["feasible_certified"] / t["cost_usd"], 2) if t["cost_usd"] else None
        t["score_per_usd"] = round(t["score"] / t["cost_usd"], 2) if t["cost_usd"] else None
    print(json.dumps(totals, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
