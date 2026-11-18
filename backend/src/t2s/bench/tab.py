"""The Benchmarks tab: race the optimiser's packing algorithms on one set of parts and watch the results arrive.

A run is one instance (the open project's packable parts, or one of the fixed test instances I1–I5) × the five
algorithms the optimiser can choose (optimise.selector) × seeds, at a fixed evaluation budget, in the "balanced"
preset. Quick: 3 seeds at budget 1 500 (about a minute for 19 parts on 4 workers). Thorough: 10 seeds at budget 5 000,
with the paired tests of the protocol (runner.summarise).

Runs are written under data/runs/bench_tab/<UTC time>/ — never under data/runs/benchmarks, whose newest
benchmarks.json is the algorithm selector's evidence: a 3-seed run on one project must not change the selector.
Each run's best layout is re-validated on the true meshes (runner._job), and results stream to results.jsonl, which
read_run() turns into what the tab draws while the run is still going.

The budget is counted in box-decode equivalents (bench.variants): one box layout tried costs 1, a height-map layout
its measured time ratio (about 2.4), so the effort axis is "layouts tried" in box-layout equivalents.
"""
from __future__ import annotations

import json
import pickle
from datetime import UTC, datetime
from pathlib import Path

from ..core.fileio import atomic_write_text

# the selector's five (optimise.selector.ALGORITHMS), as benchmark variants, with plain names for the tab
ALGORITHMS = [
    {"id": "V5", "selector": "hybrid_box", "label": "Hybrid search",
     "about": "Genetic islands with local search, sharing their best layouts, on the parts' bounding boxes."},
    {"id": "V7", "selector": "hybrid_heightmap", "label": "Hybrid, true shapes",
     "about": "The same hybrid on a height map of each part's real surface. Tighter fits, slower per layout."},
    {"id": "V5m", "selector": "portfolio", "label": "Portfolio",
     "about": "Box and height-map islands searching side by side and trading layouts."},
    {"id": "V9", "selector": "nsga2_box", "label": "NSGA-II",
     "about": "A multi-objective genetic algorithm (pymoo) that keeps a spread of trade-offs."},
    {"id": "V1", "selector": "box_constructive", "label": "Constructive best-fit",
     "about": "Places the parts one at a time in the best free spot, then retries in random orders."},
]
STAGE2_IDS = {"V1", "V5"}                    # the height-map decoders and NSGA-II run in Stage 1 only (bench.runner)
MODES = {"quick": {"budget": 1500.0, "seeds": 3}, "thorough": {"budget": 5000.0, "seeds": 10}}
PRESET = "balanced"
DATASET = {
    "I1": "All 19 test parts",
    "I2": "All 19 test parts, Stage 2",
    "I3": "8 of the test parts",
    "I4": "12 of the test parts",
    "I5": "12 boxes cut from one block (known best answer)",
}


def algorithms_for(stage: int) -> list[dict]:
    return [a for a in ALGORITHMS if stage == 1 or a["id"] in STAGE2_IDS]


def bench_tab_main(out_dir: str, cfg: dict) -> None:
    """The background process of one run (spawned by the coordinator)."""
    from ..core import formfactor
    from .instances import Instance, dataset_instances
    from .runner import run_benchmarks
    out = Path(out_dir)
    prog = out / "progress.json"
    try:
        ff = cfg.get("form_factor") or "3U"
        formfactor.set_form_factor(ff)
        if cfg["source"] == "project":
            recs = pickle.loads(Path(cfg["records"]).read_bytes())
            inst = Instance("P", cfg["label"], int(cfg["stage"]), recs)
        else:
            from ..parts.build import build_part
            repo = Path(__file__).resolve().parents[4]
            man = json.loads((repo / "data" / "synthetic" / "manifest.json").read_text(encoding="utf-8"))
            recs = {p["name"]: build_part((repo / "data" / "synthetic" / p["file"]).read_bytes(), p["name"],
                                          p["name"], file=p["file"]) for p in man["parts"] if p["role"] == "packable"}
            inst = next(i for i in dataset_instances(recs) if i.id == cfg["instance"])
        algos = [a["id"] for a in algorithms_for(inst.stage)]
        # the parts' total mass is the same for every algorithm (they all pack the same parts): recorded once
        masses = [r.mass_kg for r in inst.records.values()]
        run = json.loads((out / "run.json").read_text(encoding="utf-8"))
        run["mass_kg"] = float(sum(m for m in masses if m is not None))
        run["mass_missing"] = sum(1 for m in masses if m is None)
        atomic_write_text(out / "run.json", json.dumps(run, indent=1))
        mode = MODES[cfg["mode"]]

        def progress(frac, r):
            atomic_write_text(prog, json.dumps({"status": "RUNNING", "progress": frac}))

        atomic_write_text(prog, json.dumps({"status": "RUNNING", "progress": 0.0}))
        run_benchmarks([inst], out, budget=mode["budget"], seeds=mode["seeds"], workers=int(cfg.get("workers", 4)),
                       presets=(PRESET,), stage2_presets=(PRESET,), variants=algos, progress=progress,
                       form_factor=ff)
        atomic_write_text(prog, json.dumps({"status": "DONE", "progress": 1.0}))
    except Exception as exc:
        atomic_write_text(prog, json.dumps({"status": "FAILED", "progress": None, "error": repr(exc)}))
        raise


def write_config(out: Path, cfg: dict, parts: int, stage: int, known_optimum_mm: float | None) -> None:
    mode = MODES[cfg["mode"]]
    run = {**{k: v for k, v in cfg.items() if k != "records"}, "parts": parts, "stage": stage, "preset": PRESET,
           "budget": mode["budget"], "seeds": mode["seeds"], "known_optimum_mm": known_optimum_mm,
           "algorithms": algorithms_for(stage),
           "started": datetime.now(UTC).isoformat(timespec="seconds")}
    atomic_write_text(out / "run.json", json.dumps(run, indent=1))


def _f(x):
    return None if x is None else float(x)


def read_run(folder: Path, alive: bool) -> dict:
    """What the tab draws: the run's settings, every finished run (its final values and its trace), and, once the
    run is done, the paired tests. Works while the run is still going (results.jsonl grows line by line)."""
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    prog = {}
    try:
        prog = json.loads((folder / "progress.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        pass
    runs, errors = [], []
    res = folder / "results.jsonl"
    if res.exists():
        for line in res.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue                                      # a line still being written
            if "error" in r:
                errors.append({"algorithm": r.get("variant"), "seed": r.get("seed"), "error": r["error"]})
                continue
            used = r.get("used") or 0.0
            secs = r.get("seconds") or 0.0
            fv = r.get("first_valid")
            raw = r.get("raw") or {}
            runs.append({
                "algorithm": r["variant"], "seed": r["seed"],
                "L": _f(raw.get("L")) if r.get("feasible") else None, "D": _f(raw.get("D")) if r.get("feasible") else None,
                # inertia of the best layout about its centre of mass (kg·m²): the largest principal moment, the
                # trace, and the products of inertia (how far the principal axes tilt from the CubeSat's axes)
                "I_max": _f(raw.get("lambda_max")) if r.get("feasible") else None,
                "I_trace": _f(raw.get("T")) if r.get("feasible") else None,
                "I_products": _f(raw.get("P")) if r.get("feasible") else None,
                # thermal proxy (geometry only): mean and worst distance from a part's centre to the nearest side panel
                "heat_mean_mm": _f((r.get("heat_path") or {}).get("mean_mm")) if r.get("feasible") else None,
                "heat_max_mm": _f((r.get("heat_path") or {}).get("max_mm")) if r.get("feasible") else None,
                "feasible": bool(r.get("feasible")), "valid": r.get("valid"), "seconds": secs, "effort": used,
                "first_valid_effort": _f(fv), "first_valid_s": (fv / used * secs) if fv is not None and used else None,
                # (effort, used length L of the best layout, its score g) every 100 units of effort, while the
                # best layout is valid; a run with two decoders (the portfolio) has one entry per decoder per mark
                "trace": [[t[0], _f(t[3]), _f(t[2])] if t[1] <= 0 else [t[0], None, None]
                          for t in r.get("trace", [])],
            })
    status = prog.get("status", "RUNNING")
    if status == "RUNNING" and not alive:
        status = "STOPPED"
    tests = []
    summary = folder / "benchmarks.json"
    if summary.exists():
        try:
            tests = json.loads(summary.read_text(encoding="utf-8")).get("tests", [])
        except (OSError, json.JSONDecodeError):
            pass
    total = len(run["algorithms"]) * run["seeds"]
    return {"id": folder.name, "status": status, "progress": prog.get("progress"), "error": prog.get("error"),
            "config": run, "runs": runs, "jobs": total, "errors": errors, "tests": tests}
