"""FEA run log: one JSON record per CalculiX / NGSolve solve, appended to a daily JSONL file.

Why: a surrogate model (a fast ML stand-in for the solver, used only to screen variants) can only be trained later if
every real solve leaves a record of what went in and what came out. Nothing here trains or calls a surrogate.

What is logged: inputs (mesh hash, bounding box, volume, material, load cases, fixed faces, added masses, mesh size
statistics, solver settings), outputs (per load case peak von Mises and displacement, reactions, frequencies, mass,
a yield / ultimate safety factor derived from the material allowables), solver name and version, runtimes, success
or failure with the error text, a run id and UTC timestamps. The schema is in docs/fea-run-log.md.

Where: `$T2S_FEA_LOG_DIR` (default `<repo>/fea_runs/`, git-ignored), one file per UTC day,
`fea_runs_YYYY-MM-DD.jsonl`. Unless `T2S_FEA_LOG_MESH=0`, the mesh, fixed faces and load faces are also saved once
per distinct mesh as `meshes/<mesh_sha256>.npz`, so a record plus its npz reproduce the problem exactly.

Opt out with `T2S_FEA_LOG=0`. The log never changes a solver result and never raises into the solver's caller: any
logging error is caught and reported as a RuntimeWarning, and the solve's own result or exception passes through
untouched.

Callers may attach context (design name, generator, the mesh size asked for, the source STL path...) to every record
written inside a block:

    with runlog.context(design="bracket_3", h_fea=1.5, geometry_path="cache/bracket_3.stl"):
        evaluate(...)

Units as in problem.py: mm, N, MPa, tonne/mm³, s, Hz.
"""
from __future__ import annotations

import contextlib
import contextvars
import dataclasses
import functools
import hashlib
import inspect
import json
import math
import os
import platform
import sys
import time
import uuid
import warnings
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

SCHEMA_VERSION = 1
ENV_ENABLE = "T2S_FEA_LOG"
ENV_DIR = "T2S_FEA_LOG_DIR"
ENV_MESH = "T2S_FEA_LOG_MESH"
ROOT = Path(__file__).resolve().parents[4]
DEFAULT_DIR = ROOT / "fea_runs"
FILE_PREFIX = "fea_runs_"
MAX_TEXT = 4000            # characters kept of an error message
MAX_NOTES = 20             # solver notes kept per record

_OFF = {"0", "false", "no", "off"}
_context: contextvars.ContextVar[dict | None] = contextvars.ContextVar("t2s_fea_run_context", default=None)


# ---------------------------------------------------------------------------------------------------- configuration
def enabled() -> bool:
    return os.environ.get(ENV_ENABLE, "1").strip().lower() not in _OFF


def save_meshes() -> bool:
    return os.environ.get(ENV_MESH, "1").strip().lower() not in _OFF


def log_dir() -> Path:
    return Path(os.environ.get(ENV_DIR) or DEFAULT_DIR).expanduser()


def log_file(day: datetime | None = None) -> Path:
    day = day or datetime.now(UTC)
    return log_dir() / f"{FILE_PREFIX}{day.strftime('%Y-%m-%d')}.jsonl"


@contextlib.contextmanager
def context(**fields):
    """Add `fields` to the `context` object of every record written inside the block (nested blocks merge)."""
    token = _context.set({**(_context.get() or {}), **fields})
    try:
        yield
    finally:
        _context.reset(token)


# ---------------------------------------------------------------------------------------------------- helpers
def _rel(text: str) -> str:
    """Paths inside the repo as <repo>/..., the home directory as ~ (records carry no user-specific paths)."""
    text = str(text).replace(str(ROOT), "<repo>")
    home = str(Path.home())
    return text.replace(home, "~") if home and home != "/" else text


def _clean(x):
    """JSON-ready copy: numpy scalars and arrays to Python, non-finite floats to None, paths made relative."""
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, np.ndarray):
        return _clean(x.tolist())
    if isinstance(x, (bool, np.bool_)):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        x = float(x)
        return x if math.isfinite(x) else None
    if x is None:
        return None
    if isinstance(x, Path):
        return _rel(str(x))
    if isinstance(x, str):
        return _rel(x)
    return _rel(repr(x))


def _vec(a) -> list[float] | None:
    return None if a is None else [float(v) for v in np.asarray(a, float).ravel()]


def _faces_area_centroid(nodes: np.ndarray, faces) -> tuple[float, list[float] | None]:
    """Area (mm²) and area centroid (mm) of straight 6-node triangles, from their corners."""
    faces = np.asarray(faces, np.int64).reshape(-1, 6)
    if len(faces) == 0:
        return 0.0, None
    p = nodes[faces[:, :3]]
    a = 0.5 * np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1)
    tot = float(a.sum())
    c = (p.mean(axis=1) * a[:, None]).sum(axis=0) / tot if tot > 0 else p.mean(axis=(0, 1))
    return tot, _vec(c)


def _mesh_sha256(nodes: np.ndarray, tets: np.ndarray) -> str:
    h = hashlib.sha256(b"t2s-fea-tet10-v1")
    for a, dt in ((nodes, "<f8"), (tets, "<i8")):
        a = np.ascontiguousarray(a, dtype=dt)
        h.update(repr(a.shape).encode())
        h.update(a.tobytes())
    return h.hexdigest()


def _edge_stats(nodes: np.ndarray, tets: np.ndarray) -> dict:
    """Corner-to-corner edge lengths of the tets (the effective mesh size; the solver is not told the target h)."""
    if len(tets) == 0:
        return {}
    c = tets[:, :4]
    e = np.concatenate([np.linalg.norm(nodes[c[:, i]] - nodes[c[:, j]], axis=1)
                        for i, j in ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))])
    return {"edge_min_mm": float(e.min()), "edge_mean_mm": float(e.mean()), "edge_max_mm": float(e.max())}


# ---------------------------------------------------------------------------------------------------- record parts
def _inputs(problem, mesh_sha: str) -> dict:
    nodes = np.asarray(problem.nodes, float)
    tets = np.asarray(problem.tets, np.int64)
    lo, hi = (nodes.min(axis=0), nodes.max(axis=0)) if len(nodes) else (np.zeros(3), np.zeros(3))
    fixed_faces = np.asarray(problem.fixed_faces, np.int64).reshape(-1, 6)
    fixed_area, fixed_c = _faces_area_centroid(nodes, fixed_faces)
    fixed_nodes = np.unique(fixed_faces.ravel())
    loads = []
    for case in problem.load_cases:
        sls = []
        for sl in case.surface_loads:
            area, c = _faces_area_centroid(nodes, sl.faces)
            sls.append({"n_faces": int(np.asarray(sl.faces).reshape(-1, 6).shape[0]), "area_mm2": area,
                        "centroid_mm": c, "total_force_n": _vec(sl.total_force_n),
                        "moment_nmm": _vec(getattr(sl, "moment_nmm", None))})
        loads.append({"name": case.name, "body_accel_mm_s2": _vec(case.body_accel_mm_s2), "surface_loads": sls})
    added = []
    for faces, mass in getattr(problem, "added_masses", None) or []:
        area, c = _faces_area_centroid(nodes, faces)
        added.append({"n_faces": int(np.asarray(faces).reshape(-1, 6).shape[0]), "mass_t": float(mass),
                      "area_mm2": area, "centroid_mm": c})
    excl = problem.exclude_nodes
    return {
        "geometry": {
            "label": problem.label or "",
            "mesh_sha256": mesh_sha,
            "mesh_file": None,
            "bbox_min_mm": _vec(lo), "bbox_max_mm": _vec(hi), "bbox_size_mm": _vec(hi - lo),
            "volume_mm3": float(problem.volume_mm3()) if len(tets) else 0.0,
        },
        "mesh": {"element": "tet10 (quadratic tetrahedron, straight edges, gmsh node order)",
                 "n_nodes": len(nodes), "n_elements": len(tets), **_edge_stats(nodes, tets)},
        "material": dataclasses.asdict(problem.material),
        "boundary_conditions": {
            "type": "fixed: every node of the fixed faces held in x, y and z",
            "n_fixed_faces": len(fixed_faces), "n_fixed_nodes": len(fixed_nodes),
            "fixed_area_mm2": fixed_area, "fixed_centroid_mm": fixed_c,
            "n_exclude_nodes": 0 if excl is None else len(excl),
        },
        "added_masses": added,
        "load_cases": loads,
        "n_modes": int(problem.n_modes),
    }


def _outputs(result, material) -> dict:
    cases = [{"name": c.name, "max_disp_mm": c.max_disp_mm, "max_vm_mpa": c.max_vm_mpa,
              "max_vm_filtered_mpa": c.max_vm_filtered_mpa, "reaction_n": _vec(c.reaction_n),
              "applied_n": _vec(c.applied_n)} for c in result.cases]
    summary: dict = {"max_vm_mpa": None, "max_vm_filtered_mpa": None, "max_disp_mm": None, "governing_case": None,
                     "f1_hz": float(result.frequencies_hz[0]) if result.frequencies_hz else None,
                     "safety_factor_yield": None, "safety_factor_ultimate": None}
    if result.cases:
        gov = max(result.cases, key=lambda c: c.max_vm_filtered_mpa)
        summary.update(max_vm_mpa=max(c.max_vm_mpa for c in result.cases),
                       max_vm_filtered_mpa=gov.max_vm_filtered_mpa,
                       max_disp_mm=max(c.max_disp_mm for c in result.cases), governing_case=gov.name)
        peak = float(gov.max_vm_filtered_mpa)
        for key, allow in (("safety_factor_yield", material.yield_mpa), ("safety_factor_ultimate",
                                                                         material.ultimate_mpa)):
            if allow is not None and peak > 0:
                summary[key] = float(allow) / peak
    return {"summary": summary, "cases": cases, "frequencies_hz": list(result.frequencies_hz),
            "mass_t": result.mass_t, "n_nodes": result.n_nodes, "n_elements": result.n_elements,
            "solver_seconds": result.seconds, "notes": list(result.notes)[:MAX_NOTES]}


def _settings(fn, problem, args, kwargs) -> dict:
    try:
        bound = inspect.signature(fn).bind(problem, *args, **kwargs)
        bound.apply_defaults()
        items = list(bound.arguments.items())[1:]
    except TypeError:
        items = list(kwargs.items())
    out = {}
    for k, v in items:
        if callable(v):
            out[k] = "<callable>"
        elif v is None or isinstance(v, (bool, int, float, str, Path, np.integer, np.floating)):
            out[k] = v
        else:
            out[k] = repr(v)[:200]
    return out


def _save_mesh(problem, mesh_sha: str) -> str:
    """Write meshes/<sha>.npz once (atomic rename); returns its path relative to the log directory."""
    rel = f"meshes/{mesh_sha}.npz"
    path = log_dir() / rel
    if path.is_file():
        return rel
    path.parent.mkdir(parents=True, exist_ok=True)
    arrays = {"nodes": np.asarray(problem.nodes, float), "tets": np.asarray(problem.tets, np.int64),
              "fixed_faces": np.asarray(problem.fixed_faces, np.int64).reshape(-1, 6)}
    if problem.exclude_nodes is not None:
        arrays["exclude_nodes"] = np.asarray(problem.exclude_nodes, np.int64)
    for k, case in enumerate(problem.load_cases):
        for j, sl in enumerate(case.surface_loads):
            arrays[f"load_{k}_{j}_faces"] = np.asarray(sl.faces, np.int64).reshape(-1, 6)
    for j, (faces, _) in enumerate(getattr(problem, "added_masses", None) or []):
        arrays[f"added_mass_{j}_faces"] = np.asarray(faces, np.int64).reshape(-1, 6)
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    with open(tmp, "wb") as fh:
        np.savez_compressed(fh, **arrays)
    os.replace(tmp, path)
    return rel


def _append(record: dict) -> Path:
    path = log_file(datetime.fromisoformat(record["started_at"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (json.dumps(record, allow_nan=False, separators=(",", ":")) + "\n").encode("utf-8")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    try:
        os.write(fd, line)            # one write per record: concurrent writers do not interleave lines
    finally:
        os.close(fd)
    return path


def _versions() -> dict:
    return {"python": platform.python_version(), "numpy": np.__version__, "platform": sys.platform,
            "machine": platform.machine()}


def build_record(solver_key: str, solver_label: str, problem, settings: dict, result, error: BaseException | None,
                 started: datetime, wall_seconds: float) -> dict:
    name, _, version = solver_label.partition(" ")
    mesh_sha = _mesh_sha256(np.asarray(problem.nodes, float), np.asarray(problem.tets, np.int64))
    inputs = _inputs(problem, mesh_sha)
    rec = {
        "schema_version": SCHEMA_VERSION,
        "run_id": uuid.uuid4().hex,
        "started_at": started.isoformat(timespec="milliseconds"),
        "finished_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "status": "ok" if error is None else "error",
        "error": None if error is None else {"type": type(error).__name__, "message": str(error)[:MAX_TEXT]},
        "solver": {"key": solver_key, "name": name, "version": version, "label": solver_label,
                   "settings": settings},
        "wall_seconds": wall_seconds,
        "inputs": inputs,
        "outputs": None if result is None else _outputs(result, problem.material),
        "context": dict(_context.get() or {}),
        "environment": _versions(),
    }
    return rec


# ---------------------------------------------------------------------------------------------------- the wrapper
def _write(solver_key, label_fn, fn, problem, args, kwargs, result, error, started, wall):
    """Never raises: any failure becomes a RuntimeWarning."""
    try:
        try:
            label = (getattr(result, "solver", None) if result is not None else None) or label_fn()
        except Exception:  # noqa: BLE001
            label = solver_key
        rec = build_record(solver_key, label, problem, _settings(fn, problem, args, kwargs), result, error,
                           started, wall)
        if save_meshes():
            try:
                rec["inputs"]["geometry"]["mesh_file"] = _save_mesh(problem, rec["inputs"]["geometry"]["mesh_sha256"])
            except Exception as exc:  # noqa: BLE001 - the record is still useful without the mesh file
                rec["inputs"]["geometry"]["mesh_file_error"] = repr(exc)[:300]
        _append(_clean(rec))
    except Exception as exc:  # noqa: BLE001
        with contextlib.suppress(Exception):      # even with warnings turned into errors, never raise
            warnings.warn(f"FEA run log not written ({solver_key}): {exc!r}", RuntimeWarning, stacklevel=3)


def logged(solver_key: str, label_fn):
    """Decorate a solver entry point `fn(problem, ...)` whose return value is a FeaResult or (FeaResult, fields).
    `label_fn()` gives the solver label ("CalculiX 2.23") when the solve failed before producing a result."""
    def deco(fn):
        @functools.wraps(fn)
        def wrapper(problem, *args, **kwargs):
            if not enabled():
                return fn(problem, *args, **kwargs)
            started = datetime.now(UTC)
            t0 = time.perf_counter()
            try:
                out = fn(problem, *args, **kwargs)
            except Exception as exc:
                _write(solver_key, label_fn, fn, problem, args, kwargs, None, exc, started,
                       time.perf_counter() - t0)
                raise
            wall = time.perf_counter() - t0
            result = out[0] if isinstance(out, tuple) else out
            _write(solver_key, label_fn, fn, problem, args, kwargs, result, None, started, wall)
            return out
        return wrapper
    return deco


def read_records(directory: str | Path | None = None) -> list[dict]:
    """Every record in the daily files of `directory` (default: the log directory), oldest file first; malformed
    lines are skipped."""
    out = []
    for path in sorted(Path(directory or log_dir()).glob(f"{FILE_PREFIX}*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                with contextlib.suppress(json.JSONDecodeError):
                    out.append(json.loads(line))
    return out


def problem_from_record(record: dict, directory: str | Path | None = None):
    """Rebuild the FeaProblem a record was solved for, from the record and its saved mesh file (needs
    `inputs.geometry.mesh_file`, i.e. a run logged with mesh saving on)."""
    from .problem import FeaProblem, LoadCase, Material, SurfaceLoad
    inp = record["inputs"]
    rel = inp["geometry"].get("mesh_file")
    if not rel:
        raise ValueError(f"record {record.get('run_id')} has no saved mesh file")
    with np.load(Path(directory or log_dir()) / rel) as z:
        arrays = {k: z[k] for k in z.files}

    def vec(v):
        return None if v is None else np.asarray(v, float)
    cases = [LoadCase(lc["name"],
                      [SurfaceLoad(arrays[f"load_{k}_{j}_faces"], vec(sl["total_force_n"]), vec(sl["moment_nmm"]))
                       for j, sl in enumerate(lc["surface_loads"])],
                      vec(lc["body_accel_mm_s2"]))
             for k, lc in enumerate(inp["load_cases"])]
    added = [(arrays[f"added_mass_{j}_faces"], am["mass_t"]) for j, am in enumerate(inp["added_masses"])]
    return FeaProblem(arrays["nodes"], arrays["tets"], Material(**inp["material"]), arrays["fixed_faces"], cases,
                      n_modes=inp["n_modes"], exclude_nodes=arrays.get("exclude_nodes"),
                      label=inp["geometry"]["label"], added_masses=added)
