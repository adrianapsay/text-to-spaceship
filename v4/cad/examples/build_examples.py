"""Rebuild the example parts through generate_part (the same path an agent uses) and copy each STL, plus a summary
without local paths, to v4/cad/examples/out/. The custom-part-* benchmark briefs use these STLs.

    . tools/env.sh && cd backend && PYTHONPATH=../v4/server:..:src uv run --frozen python ../v4/cad/examples/build_examples.py
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (REPO / "v4" / "server", REPO, REPO / "backend" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# example -> (kind, material, envelope_mm, name)
EXAMPLES = {
    "pc104_standoff": ("panel_standoff", "al6061", [8.0, 8.0, 16.0], "PC/104 hex standoff, 15.24 mm"),
    "l_bracket": ("bracket", "alsi10mg", [50.0, 40.0, 40.0], "Printed L-bracket 40 x 30 x 30 mm"),
    "adapter_plate": ("adapter_plate", "al6061", [96.0, 96.0, 5.0], "PC/104 payload adapter plate"),
}


def args_for(name: str) -> dict:
    kind, material, env, title = EXAMPLES[name]
    return {"kind": kind, "script": (HERE / f"{name}.py").read_text(encoding="utf-8"), "material": material,
            "envelope_mm": env, "name": title}


def summary(out: dict) -> dict:
    keep = ("part_id", "kind", "valid", "checks_passed", "checks_total", "script_sha256", "material", "density_g_cm3",
            "additive", "volume_mm3", "mass_g", "bbox_mm", "min_wall_mm", "sandbox")
    return {**{k: out[k] for k in keep}, "stl_sha256": out["files"]["stl"]["sha256"]}


def main() -> int:
    from t2s_v4 import service
    dest = HERE / "out"
    dest.mkdir(exist_ok=True)
    table = {}
    for name in EXAMPLES:
        out = service.call("generate_part", args_for(name))
        if "error" in out or not out["valid"]:
            print(f"{name}: not valid: {json.dumps(out.get('failures') or out.get('error'))}")
            return 1
        shutil.copyfile(REPO / out["files"]["stl"]["path"], dest / f"{name}.stl")
        table[name] = summary(out)
        print(f"{name}: valid, {out['mass_g']} g, {out['bbox_mm']} mm, min wall {out['min_wall_mm']} mm")
    (dest / "examples.json").write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
