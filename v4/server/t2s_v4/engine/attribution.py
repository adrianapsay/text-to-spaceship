"""What limits a run's layouts: V3's constraint attribution (constraints.attribution), run on the run's parts.

V3 re-runs its Stage 2 search once with all rules (the baseline) and once with each family of rules relaxed in turn
(clearances, walls and corner rails, the PC/104 stack, the harness channel, the mounting layer, the CDS
centre-of-mass box), every time with the same seed, the same warm start and the same number of generations, then
repeats the baseline with a second seed. A difference smaller than the two baselines' is noise. The results are
search results under relaxed rules: never certified, never shown as layouts.

The records are the run's own (the best layout's parts.json and the run's parts/*.stl, as the packer had them); the
model is V3's Stage2Model in the coordinator's Stage 2 mode, as V3's attribution builds it. The job runs in a process
of its own and V3 rewrites attribution.json in the run folder after every row.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from .. import paths

paths.ensure_import_paths()

FORMAT = "t2s-attribution/1"
FILE = "attribution.json"
GENERATIONS = 40          # V3's defaults (constraints.attribution.run_attribution)
POPULATION = 40

# V3's family -> (plain title, what the rule is)
FAMILY_WORDS = {
    "clearances": ("Clearances", "2.2 mm between parts and 1.2 mm to the walls, rails and harness channel"),
    "frame": ("Walls and corner rails", "the frame's 2 mm walls and 8.5 mm corner rails take room"),
    "pcb_stack": ("PC/104 stack", "circuit boards stack on four rods at fixed spacing"),
    "harness": ("Harness channel", "a corridor kept free for the cables"),
    "mounting": ("Mounting layer", "3 mm between each part and its wall for mounts, and the bracket reach check"),
    "com_box": ("Centre-of-mass box", "the CubeSat standard's box around the centre"),
}


def records_for(run_root: Path, variant_id: str) -> tuple[dict, str]:
    from t2s.core import formfactor

    from .. import contract as C
    from .parts import build_records
    vdir = Path(run_root) / "variants" / variant_id
    ff = json.loads((vdir / "variant.json").read_text(encoding="utf-8"))["form_factor"]
    if ff == "custom":
        raise ValueError("a custom container has no Stage 2 frame rules to relax")
    formfactor.set_form_factor(ff)
    parts = [C.RunPart.model_validate(p) for p in json.loads((vdir / "parts.json").read_text(encoding="utf-8"))]
    stl = {p.part_id: (Path(run_root) / "parts" / f"{p.part_id}.stl").read_bytes()
           for p in parts if p.role == "packed"}
    return build_records(parts, stl), ff


def job(spec: dict) -> str:
    """spec: run_root, variant_id (whose parts to use). Writes and returns the run's attribution.json."""
    from t2s.constraints.attribution import run_attribution

    from .setup import model_options, project_settings
    root = Path(spec["run_root"])
    out = root / FILE
    t0 = time.perf_counter()
    try:
        recs, ff = records_for(root, spec["variant_id"])
        settings = project_settings()
        mode = model_options(settings)["stage2_mode"]
        run_attribution(recs, mode, settings["sliders"], out, generations=GENERATIONS, pop=POPULATION)
        r = json.loads(out.read_text(encoding="utf-8"))
        r.update(format=FORMAT, variant_id=spec["variant_id"], form_factor=ff,
                 seconds=round(time.perf_counter() - t0, 1))
    except Exception as exc:  # noqa: BLE001 - recorded, never hidden
        r = {"format": FORMAT, "status": "FAILED", "variant_id": spec["variant_id"],
             "error": f"{type(exc).__name__}: {exc}"[:400], "seconds": round(time.perf_counter() - t0, 1)}
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(r, indent=1, default=float), encoding="utf-8")
    tmp.replace(out)
    return str(out)
