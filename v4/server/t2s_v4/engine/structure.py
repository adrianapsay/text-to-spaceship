"""Structure and vibration of a packed layout: V3's bracket design and whole-satellite check, run on the layout as
V4 packed it (docs/agent/live/V3-COMPUTE-BRIEF.md step 1).

The inputs are rebuilt from the run folder alone: the variant's parts.json and the run's parts/*.stl give the part
records (engine.parts.build_records, as the packer had them), geometry.json gives the poses, and the coordinator's
Stage 2 model (engine.setup.stage2_model) redoes its mount check on those poses (worker.proposed_meta), so every
mount and bracket is the one V3's model picks for this layout. From there V3 does all the work:

1. **Brackets** (gd.design.design_bracket), only where the model chose a metal-AM bracket, a machined cradle or a
   tube clamp (gd.design.DESIGNED_KINDS): a solid inside the reserved box, checked with CalculiX and NGSolve on the
   same mesh under the launch environment (the worse result counts), one bracket at a time. A direct mount (M3
   fasteners and spacer washers against a wall) or a machined spacer block has nothing to design.
2. **Whole satellite** (gd.frame_eval.layout_frame_check): the frame (walls, end plates, rails; 6061-T6), the mounts
   (each designed solid, else its reserved box, labelled an estimate) and the parts as rigid masses, held at the rail
   ends, under the launch environment: natural frequencies (shift-invert Lanczos), the quasi-static load (GSFC mass
   acceleration curve) and random vibration (modal superposition, CQC, 3-sigma von Mises), as margins of safety on
   yield and ultimate for the frame and for the mounts.

Memory: V3 refuses a solve that would leave less than T2S_MEM_RESERVE_MB available (default 2 GB, set for a shared
Windows laptop). macOS counts compressed and inactive memory as unavailable, so the job sets 1 GB in its own process
(MEM_RESERVE_MB below), for the bracket solvers and the whole-satellite check alike, and records it in the result.

The job runs in a spawned process of its own (one at a time, never beside another structure job) and writes its
progress to <variant>/structure-<environment>.json after every step; the service reads that file.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from .. import paths

paths.ensure_import_paths()

FORMAT = "t2s-structure/1"
ENVIRONMENTS = ("gevs", "spacex", "nanoracks")
MEM_RESERVE_MB = 1000.0
THREADS = 4                    # the whole-satellite factorisation; the bracket solvers get BRACKET_THREADS
BRACKET_THREADS = 2


def result_path(variant_dir: Path, environment: str) -> Path:
    return Path(variant_dir) / f"structure-{environment}.json"


def geometry_sha(variant_dir: Path) -> str:
    """The layout the result belongs to: a result for other poses is never shown as current."""
    return hashlib.sha256((Path(variant_dir) / "geometry.json").read_bytes()).hexdigest()[:16]


def _write(path: Path, obj: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=_js), encoding="utf-8")
    os.replace(tmp, path)


def _js(o):
    import numpy as np
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, tuple):
        return list(o)
    return str(o)


def snapshot(run_root: Path, variant_id: str, environment: str) -> tuple[dict, dict]:
    """(V3 layout snapshot for gd.layouts / gd.frame_eval, part names) for one packed layout."""
    import numpy as np
    from t2s.core import formfactor
    from t2s.gd.layouts import build_snapshot

    from .. import contract as C
    from .parts import build_records
    from .setup import stage2_model
    from .worker import proposed_meta
    vdir = Path(run_root) / "variants" / variant_id
    variant = json.loads((vdir / "variant.json").read_text(encoding="utf-8"))
    ff = variant["form_factor"]
    if ff == "custom":
        raise ValueError("a custom container is not a satellite frame: the structure check needs a CubeSat")
    formfactor.set_form_factor(ff)
    parts = [C.RunPart.model_validate(p) for p in json.loads((vdir / "parts.json").read_text(encoding="utf-8"))]
    packed = [p for p in parts if p.role == "packed"]
    stl = {p.part_id: (Path(run_root) / "parts" / f"{p.part_id}.stl").read_bytes() for p in packed}
    recs = build_records(parts, stl)
    g = json.loads((vdir / "geometry.json").read_text(encoding="utf-8"))
    poses = [(r[0], int(r[1]), np.asarray(r[2], float)) for r in g["poses"]]
    model = stage2_model(recs, ff)
    meta = proposed_meta(model, recs, poses, (g.get("meta") or {}).get("stack"))
    masses = {p.part_id: p.mass_kg for p in packed}
    snap = build_snapshot(variant_id, recs, meta, poses, masses, "per_part", environment, None)
    return snap, {p.part_id: p.name for p in packed}


def mounts_summary(brackets: list[dict], names: dict) -> list[dict]:
    """One row per mount: the part, how it is held (V3's words), and whether a solid is designed for it."""
    from t2s.gd.design import DESIGNED_KINDS
    return [{"pid": b["pid"], "part": names.get(b["pid"], b["pid"]), "kind": b["kind"],
             "how": b.get("mount_type") or b["kind"], "gap_mm": float(b.get("gap_mm") or 0.0),
             "fasteners": int(b.get("fasteners") or 0), "designed": b["kind"] in DESIGNED_KINDS}
            for b in brackets]


WALL_MM = 2.0          # the frame wall a direct mount's screws bear on (gd.frame: 2 mm 6061-T6 walls)


def bolt_hand_check(mounts: list[dict], masses: dict, env) -> list[dict]:
    """The screws of every mount that is not a designed bracket, by hand: the part's quasi-static load (the GSFC mass
    acceleration curve at the part's own mass, each axis alone) shared equally by its screws, taken as tension and as
    shear in turn, against V3's M3 A2-70 capacities, bearing and head pull-through on the 2 mm 6061-T6 wall, with the
    launch preset's static factors and the fitting factor 1.15 (gd.bolts.margins). Preload, prying and an uneven
    share are not modelled; a designed bracket's bolts come from its own finite-element reactions instead."""
    import numpy as np
    from t2s.gd import bolts as B
    from t2s.gd import materials as mats
    from t2s.gd.environment import G0
    f = env.factors["static"]
    wall = mats.material("6061-T6")
    rows = []
    for m in mounts:
        n, mass = int(m.get("fasteners") or 0), masses.get(m["pid"])
        if m["designed"] or n <= 0 or not mass:
            continue
        g = float(env.static_g(mass))
        per = float(mass) * g * G0 / 1000.0 / n          # N per screw (G0 is mm/s²)
        cap = B.capacities(wall, np.full(n, WALL_MM))
        ms = B.margins(np.full(n, per), np.full(n, per), cap, f.yield_, f.ult)
        rows.append({"pid": m["pid"], "part": m["part"], "mass_kg": float(mass), "load_g": g, "fasteners": n,
                     "force_per_screw_n": per, "ms": ms["ms"], "governing": ms["check"]})
    return rows


BOLT_SOURCES = ("load: GSFC mass acceleration curve at the part's mass (gd.environment.mac_g)",
                "screws: M3 A2-70 (ECSS-E-HB-32-23A Table D-2, via gd.bolts)",
                "fitting factor 1.15 (ECSS-E-HB-32-23A §5.5.2)")


DESIGN_TIMEOUT_S = 3600.0


def read_mesh(path: Path):
    """A V3 mesh file (<u4 nv, nf>, float32 vertices, uint32 faces) as (v, f)."""
    import numpy as np
    raw = Path(path).read_bytes()
    nv, nf = (int(x) for x in np.frombuffer(raw[:8], "<u4"))
    v = np.frombuffer(raw[8:8 + 12 * nv], "<f4").reshape(-1, 3).astype(float)
    f = np.frombuffer(raw[8 + 12 * nv:8 + 12 * nv + 12 * nf], "<u4").reshape(-1, 3).astype(np.int64)
    return v, f


_DESIGN_CODE = """
import sys
from t2s.core import formfactor
formfactor.set_form_factor(sys.argv[3])
from t2s.gd.design import design_job
design_job(sys.argv[1], sys.argv[2], int(sys.argv[4]), 1)
"""


def design_brackets(snap: dict, brackets: list[dict], env_id: str, lid: str, out_dir: Path, on_progress) -> dict:
    """V3's bracket design job (gd.design.design_job, one bracket at a time) in a fresh Python process that loads V3
    alone, following its progress.json; returns its designs. First with V3's contest winner (the topology
    optimiser); if that process crashes, the brackets it left are designed again with V3's rule-based shape, and
    each says so. On this Mac (2026-11-17) the PyTopo3D SIMP path ended in a segmentation fault, in the V4 engine's
    process and in a V3-only one alike, while the rule-based shape designs cleanly."""
    contest = _contest_results()
    designs, code = _design_run(snap, brackets, env_id, lid, Path(out_dir), on_progress, contest)
    left = [b for b in brackets if b["pid"] not in designs]
    if left and code not in (0, None) and contest is not None:
        more, code2 = _design_run(snap, left, env_id, lid, Path(out_dir), on_progress, None)
        for pid, d in more.items():
            d["fallback"] = ((d.get("fallback") + "; ") if d.get("fallback") else "") + (
                f"the topology optimiser stopped (exit code {code}), so V3's rule-based shape was used")
            designs[pid] = d
        code = code2
    for b in brackets:
        designs.setdefault(b["pid"], {"passed": False, "reason": f"the design process stopped (exit code {code}); "
                                                                 "see design.log"})
    return designs


def _design_run(snap, brackets, env_id, lid, out_dir: Path, on_progress, results_path) -> tuple[dict, int | None]:
    import pickle
    import subprocess
    import sys
    from t2s.core import formfactor
    out_dir.mkdir(parents=True, exist_ok=True)
    pids = [b["pid"] for b in brackets]
    sp = out_dir / "design_snapshot.pkl"
    sp.write_bytes(pickle.dumps({"layout_id": lid, "brackets": brackets,
                                 "records": {p: snap["records"][p] for p in pids},
                                 "poses": {p: snap["poses"][p] for p in pids},
                                 "masses": {p: snap["masses"].get(p) for p in pids},
                                 "results_path": str(results_path) if results_path else None,
                                 "environment": env_id}, protocol=pickle.HIGHEST_PROTOCOL))
    prog = out_dir / "progress.json"
    prog.unlink(missing_ok=True)
    env = dict(os.environ, PYTHONPATH=str(paths.BACKEND_SRC), T2S_MEM_RESERVE_MB=str(MEM_RESERVE_MB))
    with (out_dir / "design.log").open("a", encoding="utf-8") as log:
        log.write(f"--- {time.strftime('%H:%M:%S')} {'contest winner' if results_path else 'rule-based shape'}: "
                  f"{', '.join(pids)}\n")
        log.flush()
        proc = subprocess.Popen([sys.executable, "-c", _DESIGN_CODE, str(sp), str(out_dir), formfactor.current(),
                                 str(BRACKET_THREADS)], env=env, stdout=log, stderr=subprocess.STDOUT,
                                cwd=str(paths.BACKEND_SRC.parent))
        t0, last = time.monotonic(), None
        while True:
            code = proc.poll()
            try:
                p = json.loads(prog.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                p = None
            if p is not None and p != last:
                on_progress(p)
                last = p
            if code is not None:
                break
            if time.monotonic() - t0 > DESIGN_TIMEOUT_S:
                proc.kill()
                proc.wait()
                break
            time.sleep(1.0)
    return {k: v for k, v in ((last or {}).get("designs") or {}).items() if k in pids}, proc.returncode


def _bracket_row(d: dict) -> dict:
    keep = ("generator", "label", "passed", "reason", "mass_kg", "f1_hz", "ms_yield", "ms_ult", "governing",
            "agreement", "solvers", "material_name", "environment_name", "fallback", "flags", "n_nodes", "voxel_mm",
            "ms_bolt", "mesh_file")
    return {k: d.get(k) for k in keep}


def job(spec: dict) -> str:
    """Run in a process of its own. spec: run_root, variant_id, environment. Returns the result file's path."""
    os.environ["T2S_MEM_RESERVE_MB"] = str(MEM_RESERVE_MB)     # read when gd.layouts is first imported, below
    import numpy as np
    from t2s.gd import environment as envs
    from t2s.gd.design import DESIGNED_KINDS
    from t2s.gd.layouts import MemWatch, run_frame_check
    t0 = time.perf_counter()
    root, vid, env_id = Path(spec["run_root"]), spec["variant_id"], spec["environment"]
    vdir = root / "variants" / vid
    out = result_path(vdir, env_id)
    env = envs.get(env_id)
    res = {"format": FORMAT, "run_id": root.name, "variant_id": vid, "environment": env.id,
           "environment_name": env.name, "geometry_sha": geometry_sha(vdir), "status": "running",
           "phase": "Rebuilding the layout's parts, mounts and brackets", "progress": 0.0, "mounts": [],
           "brackets": [], "whole_satellite": None, "error": None, "seconds": 0.0,
           "memory_guard_mb": MEM_RESERVE_MB, "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}

    def save(**kw):
        res.update(kw, seconds=round(time.perf_counter() - t0, 1))
        _write(out, res)
    save()
    try:
        with MemWatch() as mw:
            snap, names = snapshot(root, vid, env.id)
            res["mounts"] = mounts_summary(snap["brackets"], names)
            res["bolts"] = bolt_hand_check(res["mounts"], snap["masses"], env)
            res["bolt_factors"] = {"yield": env.factors["static"].yield_, "ultimate": env.factors["static"].ult,
                                   "source": env.factors["static"].source, "fitting": 1.15,
                                   "sources": list(BOLT_SOURCES)}
            todo = [(k, b) for k, b in enumerate(snap["brackets"]) if b["kind"] in DESIGNED_KINDS]
            steps = len(todo) + 1
            res["brackets"] = [{"pid": b["pid"], "part": names.get(b["pid"], b["pid"]), "kind": b["kind"],
                                "status": "queued"} for _, b in todo]
            save(progress=0.05)
            meshes, materials = {}, {}
            if todo:
                def on_progress(prog: dict) -> None:
                    by_pid = {x["pid"]: x for x in prog.get("brackets") or []}
                    done = 0
                    for row in res["brackets"]:
                        x = by_pid.get(row["pid"]) or {}
                        if x.get("status") == "done":
                            done += 1
                            row.update(_bracket_row((prog.get("designs") or {}).get(row["pid"]) or {}),
                                       status="done", seconds=round(float(x.get("seconds") or 0.0), 1))
                        elif x.get("status") == "running":
                            row["status"] = "running"
                    running = next((r for r in res["brackets"] if r["status"] == "running"), None)
                    save(phase=(f"Designing the bracket for {running['part']} ({done + 1} of {len(todo)})"
                                if running else f"Designed {done} of {len(todo)} brackets"),
                         progress=0.05 + 0.75 * done / steps)
                bdir = vdir / f"structure-{env.id}"
                designs = design_brackets(snap, [b for _, b in todo], env.id, vid, bdir, on_progress)
                for row in res["brackets"]:
                    d = designs.get(row["pid"]) or {"passed": False, "reason": "no result from the design job"}
                    row.update(_bracket_row(d), status="done")
                    if d.get("mesh_file") and (bdir / d["mesh_file"]).is_file():
                        meshes[row["pid"]] = read_mesh(bdir / d["mesh_file"])
                        if d.get("material"):
                            materials[row["pid"]] = d["material"]
                save()
            snap["bracket_meshes"], snap["bracket_materials"] = meshes, materials
            save(phase="Checking the whole satellite: frame, mounts and parts under launch loads",
                 progress=0.05 + 0.75 * len(todo) / steps)
            fc = run_frame_check(snap, None, THREADS)      # its failure is {"error": ...}, never raised
        fc = json.loads(json.dumps(fc, default=_js))
        if fc.get("modes"):
            fc["modes_total"] = len(fc["modes"])
            fc["modes"] = fc["modes"][:12]          # the first twelve; n_modes and highest_mode_hz say how many
        fc.pop("solids", None)
        fc["guidance_source"] = env.f1_source
        res["peak_memory_mb"] = round(mw.peak_mb)
        if "error" in fc:
            save(status="failed", error=fc["error"], whole_satellite=None, phase="Not solved", progress=1.0)
        else:
            save(status="done", whole_satellite=fc, phase="Done", progress=1.0)
    except Exception as exc:  # noqa: BLE001 - recorded, never hidden
        save(status="failed", error=f"{type(exc).__name__}: {exc}"[:400], phase="Failed", progress=1.0)
    return str(out)


def _contest_results() -> Path | None:
    """V3's generator contest results (data/gd_contest/results.json): which topology generator designs metal-AM
    brackets. Without the file V3 uses its rule-based baseline shape."""
    p = paths.REPO / "data" / "gd_contest" / "results.json"
    return p if p.is_file() else None
