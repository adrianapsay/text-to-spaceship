"""Copy the run files that back the front page's numbers into the repository, plus one summary (stdlib only).

    python3 v4/site/tools/export_evidence.py <run folder> docs/agent/evidence/site/<name>

Run folders live under v4/data/, which git ignores, so without this copy nobody could check the page's numbers from
the repository. It copies run.json, brief.json and, for each variant, variant.json, certificate.json (certified
layouts only) and steps.json, then writes summary.json: the figures the page quotes, taken from those files. It
never edits a run file. The part meshes and the event log stay in the run folder.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

KEEP_RUN = ("run.json", "brief.json")
KEEP_VARIANT = ("variant.json", "certificate.json", "steps.json")


def main(run_dir: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name in KEEP_RUN:
        shutil.copy2(run_dir / name, out / name)
    run = json.loads((run_dir / "run.json").read_text())
    variants = {}
    for vdir in sorted((run_dir / "variants").iterdir()):
        dest = out / "variants" / vdir.name
        dest.mkdir(parents=True, exist_ok=True)
        for name in KEEP_VARIANT:
            if (vdir / name).exists():
                shutil.copy2(vdir / name, dest / name)
        v = json.loads((vdir / "variant.json").read_text())
        m = v["metrics"]
        steps = json.loads((vdir / "steps.json").read_text()) if (vdir / "steps.json").exists() else {}
        search = steps.get("search") or {}
        imps = search.get("improvements")
        variants[v["variant_id"]] = {
            "packer": v["packer"], "seed": v["seed"], "certified": v["certified"],
            "checks_passed": v["checks_passed"], "checks_total": v["checks_total"],
            "checks_not_applicable": [c["check"] for c in v["checks"] if c.get("applies") is False],
            "failed": [{"check": c["check"], "sentence": c.get("sentence")} for c in v["checks"] if not c["passed"]],
            "mass_kg": m.get("mass_kg"), "mass_frame_kg": m.get("mass_frame_kg"),
            "mass_external_kg": m.get("mass_external_kg"), "com_offset_mm": m.get("com_offset_mm"),
            "com_mm": m.get("com_mm"), "min_clearance_mm": m.get("min_clearance_mm"), "fill_pct": m.get("fill_pct"),
            "evals_used": v.get("evals_used"),
            "search_improvements": len(imps) if isinstance(imps, list) else imps,
            "placements": [p["part_id"] for p in v["placements"]],
        }
    summary = {
        "format": "t2s-site-evidence/1",
        "run_id": run["run_id"], "brief_id": run["brief"]["id"], "verdict": run["verdict"],
        "best_variant_id": run["best_variant_id"], "form_factor": run["form_factor"],
        "container": run["envelope"].get("container"), "budget_evals": run.get("budget_evals"),
        "engine_commit": run.get("engine_commit"), "created_at": run.get("created_at"),
        "variants": variants,
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(f"wrote {out} ({len(variants)} variants)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
