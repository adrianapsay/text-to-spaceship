"""Sandboxed build123d runner for V4 generated parts (Phase 5). Runs only in the CAD environment (v4/cad/.venv,
Python 3.13 + build123d), as a subprocess of V4 or by hand:

    v4/cad/.venv/bin/python v4/cad/runner.py --script my_bracket.py --out /tmp/part [--min-wall-mm 1.0] ...
    v4/cad/.venv/bin/python v4/cad/runner.py --request -        (a JSON request on stdin; V4 uses this)

It prints one JSON object on stdout: the measurements, every check with its result, failures in the V4 failure shape
{check, parts, measured, limit, unit, hint, at_mm?} and the exported files with their sha256.

How a script is run
1. AST allowlist (before anything runs): imports only build123d, math and typing (no submodules); no open, exec,
   eval, compile, __import__, getattr and friends; no dunder names or attributes; no os, sys, subprocess, socket,
   pathlib, shutil, importlib, inspect; no build123d import_*/export_* calls (the runner exports, the script does not).
2. A child Python runs the script in a fresh temporary folder (its cwd and TMPDIR), with restricted builtins (the
   import statement can reach only the three allowed modules), under:
   - macOS sandbox-exec with a profile that denies the network, denies process forks, denies writes outside the
     temporary folder and denies reading files under the user's home folder except the CAD environment itself;
     without sandbox-exec (other systems) this layer is missing and the result says so (sandbox: "rlimits-only");
   - rlimits: CPU seconds, file size, no core dumps, address space (not enforced by macOS, so a parent watchdog
     also polls the child's resident memory and kills it past the limit);
   - a wall-clock timeout (default 60 s) that kills the whole process group.
3. The script must assign `result`, a build123d Part, Solid or Compound with solids (or a BuildPart, whose .part is
   taken). The runner measures it, exports STL and STEP, and checks it.

Checks (each failure names the check, measured value, limit and unit, and a hint sentence)
    script_allowed   forbidden constructs (one failure each)
    time_limit       the script finished within the wall-clock limit
    memory_limit     the child stayed under the memory limit
    script_ran       the script ran without an exception and assigned `result`
    single_solid     exactly one solid
    valid_solid      OpenCascade BRepCheck says the shape is valid
    watertight       the exported STL is a closed, consistently oriented 2-manifold (every edge in exactly two
                     triangles, opposite directions) with positive volume
    min_wall_mm      smallest local wall thickness >= limit (inward ray casting, see MIN_WALL_METHOD)
    print_volume     fits the printer's build volume, any axis-aligned orientation (additive materials only)
    envelope         fits the caller's envelope, any axis-aligned orientation (when given)
Concept-level checks only: no strength, stiffness, thermal or printability-overhang analysis.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNNER_VERSION = "t2s-cad-runner/1"
MATERIALS = json.loads((HERE / "materials.json").read_text(encoding="utf-8"))

DEFAULTS = {"timeout_s": 60.0, "memory_mb": 2048, "min_wall_mm": 1.0, "print_volume_mm": [250.0, 210.0, 210.0],
            "envelope_mm": None, "material": "pla", "additive": None, "stl_tolerance_mm": 0.01,
            "part_id": "part", "kind": None}
KINDS = ("bracket", "adapter_plate", "panel_standoff")

ALLOWED_IMPORTS = {"build123d", "math", "typing"}
FORBIDDEN_NAMES = {
    "open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "globals", "locals", "vars", "getattr",
    "setattr", "delattr", "help", "exit", "quit", "memoryview", "object", "type", "super", "classmethod",
    "staticmethod", "property", "os", "sys", "subprocess", "socket", "pathlib", "shutil", "importlib", "inspect",
    "builtins", "io", "ctypes", "pickle", "marshal", "threading", "multiprocessing", "signal", "resource",
    "Mesher", "ExportSVG", "ExportDXF",
}
FORBIDDEN_ATTRS = {
    "os", "sys", "subprocess", "socket", "pathlib", "shutil", "importlib", "inspect", "builtins", "io", "ctypes",
    "pickle", "marshal", "system", "popen", "f_globals", "f_locals", "f_back", "f_builtins", "f_code", "gi_frame",
    "gi_code", "cr_frame", "cr_code", "ag_frame", "tb_frame", "tb_next", "co_code", "func_globals", "mro",
    "format", "format_map", "write", "read", "unlink", "remove", "rmdir",
}
FORBIDDEN_PREFIXES = ("import_", "export_")
SAFE_BUILTINS = (
    "abs", "all", "any", "bool", "dict", "divmod", "enumerate", "filter", "float", "frozenset", "int", "isinstance",
    "len", "list", "map", "max", "min", "pow", "print", "range", "reversed", "round", "set", "slice", "sorted", "str",
    "sum", "tuple", "zip", "True", "False", "None", "Exception", "ValueError", "TypeError", "ZeroDivisionError",
    "ArithmeticError", "AssertionError", "IndexError", "KeyError", "RuntimeError", "NotImplementedError",
)

MIN_WALL_METHOD = ("Inward ray casting on the tessellated BREP (tolerance {tol} mm): {n} sample points spread over "
                   "every face (area-weighted, at least 4 per face, fixed seed), one ray per point along the inward "
                   "normal; the local wall is the distance to the first surface the ray leaves through. An estimate: "
                   "a feature thinner than the limit between sample points can be missed.")


# ============================================================================================ AST allowlist
def check_script(source: str) -> list[dict]:
    """Forbidden constructs as [{line, construct, why}] (empty when the script may run)."""
    try:
        tree = ast.parse(source, filename="script.py")
    except SyntaxError as exc:
        return [{"line": exc.lineno or 0, "construct": "syntax error", "why": f"{exc.msg}"}]
    out: list[dict] = []

    def bad(node, construct, why):
        out.append({"line": getattr(node, "lineno", 0), "construct": construct, "why": why})

    def forbidden_name(name: str) -> bool:
        return (name in FORBIDDEN_NAMES or name.startswith(FORBIDDEN_PREFIXES)
                or (name.startswith("__") and name.endswith("__")))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name not in ALLOWED_IMPORTS:
                    bad(node, f"import {a.name}", "scripts may import only build123d, math and typing")
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ALLOWED_IMPORTS:
                bad(node, f"from {'.' * node.level}{node.module or ''} import ...",
                    "scripts may import only build123d, math and typing")
            for a in node.names:
                if a.name != "*" and forbidden_name(a.name):
                    bad(node, f"import of {a.name}", "file I/O and introspection names are not allowed")
        elif isinstance(node, ast.Name) and forbidden_name(node.id):
            bad(node, node.id, "not allowed in a part script (no I/O, no dynamic code, no introspection)")
        elif isinstance(node, ast.Attribute) and (node.attr in FORBIDDEN_ATTRS or forbidden_name(node.attr)):
            bad(node, f".{node.attr}", "not allowed in a part script (no I/O, no dynamic code, no introspection)")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and forbidden_name(node.name):
            bad(node, node.name, "dunder and I/O names are not allowed")
        elif isinstance(node, (ast.AsyncFunctionDef, ast.Await, ast.AsyncFor, ast.AsyncWith, ast.Global,
                               ast.Nonlocal)):
            bad(node, type(node).__name__, "async code and global/nonlocal are not allowed")
    if not any(isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and any(
            isinstance(t, ast.Name) and t.id == "result"
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target])) for n in ast.walk(tree)) and not any(
            isinstance(n, ast.withitem) and isinstance(n.optional_vars, ast.Name) and n.optional_vars.id == "result"
            for n in ast.walk(tree)):
        bad(tree, "no result", "the script must assign `result` (a build123d Part or Solid)")
    out.sort(key=lambda d: d["line"])
    return out


# ============================================================================================ sandbox
def sandbox_profile(work: Path) -> str:
    """macOS Seatbelt profile: no network, no forks, writes only in `work`, no reads under the home folder except
    the CAD environment (venv, its base Python, this folder) and `work`."""
    home = os.path.realpath(os.path.expanduser("~"))
    allow_read = sorted({os.path.realpath(p) for p in (HERE, sys.prefix, sys.base_prefix, work)})

    def q(p: str) -> str:
        return json.dumps(p)
    reads = " ".join(f"(subpath {q(p)})" for p in allow_read)
    return f"""(version 1)
(allow default)
(deny network*)
(deny process-fork)
(deny file-write*)
(allow file-write* (subpath {q(os.path.realpath(work))}) (literal "/dev/null") (literal "/dev/stdout")
       (literal "/dev/stderr") (literal "/dev/dtracehelper") (regex #"^/dev/fd/"))
(deny file-read-data (subpath {q(home)}))
(allow file-read-data {reads})
"""


def sandbox_method() -> str:
    return "sandbox-exec" if sys.platform == "darwin" and shutil.which("sandbox-exec") else "rlimits-only"


def _rlimits(cpu_s: int, memory_mb: int, file_mb: int = 512):
    def apply():
        os.setsid()
        for lim, val in ((resource.RLIMIT_CPU, cpu_s), (resource.RLIMIT_CORE, 0),
                         (resource.RLIMIT_FSIZE, file_mb * 1024 * 1024),
                         (resource.RLIMIT_AS, memory_mb * 1024 * 1024)):
            try:
                resource.setrlimit(lim, (val, val))
            except (ValueError, OSError):
                pass   # macOS refuses some (RLIMIT_AS); the RSS watchdog covers memory
    return apply


def _rss_mb(pid: int) -> float:
    """Resident memory of the child, MB (ps; 0 when gone). The sandbox denies forks, so it is one process."""
    try:
        out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True,
                             timeout=5).stdout
    except (OSError, subprocess.TimeoutExpired):
        return 0.0
    return sum(int(x) for x in out.split() if x.isdigit()) / 1024.0


# ============================================================================================ parent
def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _fail(check, part_id, measured, limit, unit, hint, at_mm=None) -> dict:
    d = {"check": check, "parts": [part_id], "measured": measured, "limit": limit, "unit": unit, "hint": hint}
    if at_mm is not None:
        d["at_mm"] = at_mm
    return d


def _fits(dims: list[float], box: list[float]) -> tuple[bool, float, float, float]:
    """Axis-aligned fit allowing 90-degree turns: sorted dims against sorted box. (fits, worst overflow mm, that
    dim, that limit)."""
    d, b = sorted(dims, reverse=True), sorted(box, reverse=True)
    over = [(x - y, x, y) for x, y in zip(d, b)]
    worst = max(over)
    return worst[0] <= 1e-6, round(worst[0], 3), round(worst[1], 3), round(worst[2], 3)


def evaluate(req: dict, m: dict | None, run_info: dict, violations: list[dict]) -> tuple[list[dict], list[dict]]:
    """(checks, failures) from the measurements. Every check appears, passed or not (skipped ones say why)."""
    pid = req["part_id"]
    checks: list[dict] = []
    fails: list[dict] = []

    def add(check, passed, sentence, measured=None, limit=None, unit=None, source=None, failure=None):
        checks.append({"check": check, "passed": passed, "sentence": sentence, "measured": measured, "limit": limit,
                       "unit": unit, "parts": [pid], "source": source})
        if not passed and failure is not None:
            fails.append(failure)

    nv = len(violations)
    add("script_allowed", nv == 0,
        "The script uses only allowed constructs." if nv == 0 else f"The script has {nv} forbidden construct(s).",
        nv, 0, "constructs", "runner AST allowlist")
    for v in violations[:10]:
        fails.append(_fail("script_allowed", pid, v["construct"], "build123d, math, typing only", "construct",
                           f"Line {v['line']}: remove {v['construct']} ({v['why']})."))
    if nv:
        return checks, fails

    to = req["timeout_s"]
    wall = run_info.get("wall_s")
    timed_out = run_info.get("timed_out", False)
    add("time_limit", not timed_out,
        f"The script finished in {wall:.1f} s, within {to:g} s." if not timed_out else
        f"The script did not finish within {to:g} s and was stopped.", wall, to, "s", "caller limit",
        _fail("time_limit", pid, wall, to, "s", "Simplify the script (fewer booleans, no loops over thousands of "
              "features) or raise timeout_s."))
    mem_killed = run_info.get("memory_killed", False)
    peak = run_info.get("peak_rss_mb")
    add("memory_limit", not mem_killed,
        f"Peak memory about {peak:.0f} MB, under {req['memory_mb']} MB." if not mem_killed else
        f"The script went past {req['memory_mb']} MB and was stopped.", round(peak or 0, 1), req["memory_mb"], "MB",
        "caller limit", _fail("memory_limit", pid, round(peak or 0, 1), req["memory_mb"], "MB",
                              "Use fewer, simpler features; very fine patterns or huge arrays use memory."))
    if timed_out or mem_killed:
        return checks, fails
    if m is None or m.get("status") != "ok":
        err = (m or {}).get("error") or run_info.get("error") or "the runner child produced no result"
        add("script_ran", False, f"The script did not produce a part ({err}).", err, "result assigned", "status",
            "runner", _fail("script_ran", pid, err, "result assigned", "status",
                            (m or {}).get("hint") or "Fix the error at the line shown; the script must assign "
                            "`result` to a build123d Part or Solid."))
        return checks, fails
    add("script_ran", True, "The script ran and assigned a part to result.", "ok", "result assigned", "status",
        "runner")

    n = m["n_solids"]
    add("single_solid", n == 1, f"The part is {n} solid(s); it must be exactly one.", n, 1, "solids", "runner",
        _fail("single_solid", pid, n, 1, "solids",
              "Fuse the pieces so they overlap by a real volume (touching at a face, edge or point leaves separate "
              "solids), or remove stray bodies." if n > 1 else "The result has no solid: extrude or revolve the "
              "sketch into a solid."))
    add("valid_solid", bool(m["is_valid"]),
        "OpenCascade BRepCheck finds the shape valid." if m["is_valid"] else "OpenCascade BRepCheck finds the shape "
        "invalid.", bool(m["is_valid"]), True, "bool", "OpenCascade BRepCheck_Analyzer",
        _fail("valid_solid", pid, bool(m["is_valid"]), True, "bool",
              "Rebuild with closed sketches and booleans between solids; avoid zero-thickness or self-intersecting "
              "geometry."))
    w = m["mesh"]
    bad_edges = w["boundary_edges"] + w["nonmanifold_edges"] + w["misoriented_edges"]
    tight = bad_edges == 0 and w["signed_volume_mm3"] > 0
    add("watertight", tight,
        f"The STL is closed and manifold ({w['triangles']} triangles)." if tight else
        f"The STL has {w['boundary_edges']} open, {w['nonmanifold_edges']} non-manifold and "
        f"{w['misoriented_edges']} misoriented edges.", bad_edges, 0, "edges", "runner mesh check of part.stl",
        _fail("watertight", pid, bad_edges, 0, "edges",
              "Make the shape one closed solid: close every sketch, and fuse bodies that only touch at an edge or a "
              "point so they overlap."))
    mw = m["min_wall"]
    lim = req["min_wall_mm"]
    if mw["min_wall_mm"] is None:
        add("min_wall_mm", False, "The wall thickness could not be measured (no ray hit).", None, lim, "mm",
            "runner ray casting", _fail("min_wall_mm", pid, None, lim, "mm",
                                        "Make the part a closed solid so its walls can be measured."))
    else:
        ok = mw["min_wall_mm"] >= lim
        add("min_wall_mm", ok, f"The thinnest wall found is {mw['min_wall_mm']:.2f} mm (limit {lim:g} mm).",
            mw["min_wall_mm"], lim, "mm", "runner ray casting (estimate)",
            _fail("min_wall_mm", pid, mw["min_wall_mm"], lim, "mm",
                  f"Thicken the wall near ({', '.join(f'{c:.1f}' for c in mw['at_mm'])}) mm to at least {lim:g} mm, "
                  "or move the hole or pocket that thins it.", at_mm=mw["at_mm"]))
    dims = m["bbox_mm"]["size"]
    if req["additive"]:
        pv = req["print_volume_mm"]
        ok, over, d, b = _fits(dims, pv)
        add("print_volume", ok, f"The part ({' x '.join(f'{x:.1f}' for x in dims)} mm) "
            + ("fits" if ok else "does not fit") + f" the {' x '.join(f'{x:g}' for x in pv)} mm print volume.",
            d, b, "mm", "caller print volume (any axis-aligned orientation)",
            _fail("print_volume", pid, d, b, "mm", f"Shorten the part by at least {over:.1f} mm along its "
                  "longest side, or split it into pieces that each fit."))
    else:
        add("print_volume", True, "Not an additive material, so the print volume does not apply.", None, None, None,
            "material")
    env = req.get("envelope_mm")
    if env:
        ok, over, d, b = _fits(dims, env)
        add("envelope", ok, f"The part ({' x '.join(f'{x:.1f}' for x in dims)} mm) "
            + ("fits" if ok else "does not fit") + f" the requested {' x '.join(f'{x:g}' for x in env)} mm envelope.",
            d, b, "mm", "caller envelope (any axis-aligned orientation)",
            _fail("envelope", pid, d, b, "mm", f"Reduce the size by at least {over:.1f} mm on the side that "
                  "overflows (the parameters that set it)."))
    return checks, fails


def normalize(req: dict) -> dict:
    r = {**DEFAULTS, **{k: v for k, v in req.items() if v is not None}}
    mat = MATERIALS["materials"].get(r["material"])
    if mat is None:
        raise ValueError(f"unknown material {r['material']!r}; one of {sorted(MATERIALS['materials'])}")
    if r["additive"] is None:
        r["additive"] = mat["additive"]
    r["density_g_cm3"] = mat["density_g_cm3"]
    r["material_name"] = mat["name"]
    return r


def run(req: dict) -> dict:
    """Check, run in the sandbox, measure, export, evaluate. req: script (text), out_dir, and DEFAULTS' keys."""
    req = normalize(req)
    source = req["script"]
    out_dir = Path(req["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in ("part.stl", "part.step", f"{REJECTED_PREFIX}part.stl", f"{REJECTED_PREFIX}part.step"):
        (out_dir / stale).unlink(missing_ok=True)       # never leave an earlier run's mesh beside this run's result
    (out_dir / "script.py").write_text(source, encoding="utf-8")
    base = {"runner": RUNNER_VERSION, "python": sys.version.split()[0], "sandbox": sandbox_method(),
            "part_id": req["part_id"], "kind": req["kind"], "material": req["material"],
            "material_name": req["material_name"], "density_g_cm3": req["density_g_cm3"],
            "density_source": MATERIALS["source"], "additive": req["additive"],
            "script_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest(),
            "limits": {k: req[k] for k in ("timeout_s", "memory_mb", "min_wall_mm", "print_volume_mm",
                                           "envelope_mm", "stl_tolerance_mm")}}
    violations = check_script(source)
    if violations:
        checks, fails = evaluate(req, None, {}, violations)
        return {**base, "valid": False, "measurements": None, "checks": checks, "failures": fails, "files": {},
                "run": {"ran": False}}

    work = Path(tempfile.mkdtemp(prefix="t2s-cad-"))
    try:
        (work / "script.py").write_text(source, encoding="utf-8")
        (work / "request.json").write_text(json.dumps({k: req[k] for k in (
            "stl_tolerance_mm", "density_g_cm3")}), encoding="utf-8")
        cmd = [sys.executable, "-I", "-B", str(Path(__file__).resolve()), "--child", str(work)]
        if base["sandbox"] == "sandbox-exec":
            cmd = ["sandbox-exec", "-p", sandbox_profile(work), *cmd]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(work), "TMPDIR": str(work), "PYTHONDONTWRITEBYTECODE": "1",
               "LANG": "C.UTF-8", "OMP_NUM_THREADS": "1"}
        info = run_child(cmd, work, env, req["timeout_s"], req["memory_mb"])
        m = None
        rp = work / "result.json"
        if rp.is_file() and not info["timed_out"] and not info["memory_killed"]:
            m = json.loads(rp.read_text(encoding="utf-8"))
        elif not info["timed_out"] and not info["memory_killed"]:
            info["error"] = f"the child exited with status {info['returncode']} and no result" + (
                f": {info['stderr_tail']}" if info.get("stderr_tail") else "")
        files = {}
        if m and m.get("status") == "ok":
            for name in ("part.stl", "part.step"):
                if (work / name).is_file():
                    shutil.copyfile(work / name, out_dir / name)
                    files[name.split(".")[1]] = {"path": str(out_dir / name), "sha256": _sha256(out_dir / name),
                                                 "bytes": (out_dir / name).stat().st_size}
            m["mass_g"] = round(m["volume_mm3"] * req["density_g_cm3"] / 1000.0, 3)
            m["min_wall"]["method"] = MIN_WALL_METHOD.format(tol=m["min_wall"]["tolerance_mm"],
                                                             n=m["min_wall"]["samples"])
        checks, fails = evaluate(req, m, info, [])
        valid = not fails and all(c["passed"] for c in checks)
        if not valid:
            files = reject_files(out_dir, files)
        meas = None
        if m and m.get("status") == "ok":
            meas = {k: m[k] for k in ("volume_mm3", "mass_g", "bbox_mm", "n_solids", "is_valid", "is_manifold_brep",
                                      "mesh", "min_wall", "area_mm2", "timings_s")}
            meas["watertight"] = next(c["passed"] for c in checks if c["check"] == "watertight")
        return {**base, "valid": valid, "measurements": meas,
                "checks": checks, "failures": fails, "files": files,
                "run": {"ran": True, **{k: v for k, v in info.items() if k != "stderr_tail"},
                        "stdout": (m or {}).get("stdout", "")[-2000:]}}
    finally:
        shutil.rmtree(work, ignore_errors=True)


REJECTED_PREFIX = "rejected-"


def reject_files(out_dir: Path, files: dict) -> dict:
    """A part that fails a check keeps its mesh for inspection only, as rejected-part.stl / rejected-part.step under
    the keys rejected_stl / rejected_step, so nothing offers it under the name a valid part's files have."""
    out = {}
    for k, f in files.items():
        src = Path(f["path"])
        dst = out_dir / f"{REJECTED_PREFIX}{src.name}"
        src.replace(dst)
        out[f"rejected_{k}"] = {**f, "path": str(dst)}
    return out


def run_child(cmd: list[str], work: Path, env: dict, timeout_s: float, memory_mb: int) -> dict:
    t0 = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            preexec_fn=_rlimits(int(timeout_s) + 5, memory_mb * 2))
    state = {"peak": 0.0, "mem_killed": False}

    def watch():
        while proc.poll() is None:
            rss = _rss_mb(proc.pid)
            state["peak"] = max(state["peak"], rss)
            if rss > memory_mb:
                state["mem_killed"] = True
                _kill(proc)
                return
            time.sleep(0.25)
    t = threading.Thread(target=watch, daemon=True)
    t.start()
    timed_out = False
    try:
        _, err = proc.communicate(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill(proc)
        _, err = proc.communicate()
    t.join(timeout=2)
    wall = round(time.monotonic() - t0, 3)
    rc = proc.returncode
    if rc is not None and rc < 0 and -rc == signal.SIGXCPU:
        timed_out = True
    return {"wall_s": wall, "timed_out": timed_out, "memory_killed": state["mem_killed"],
            "peak_rss_mb": round(state["peak"], 1), "returncode": rc,
            "stderr_tail": (err or b"").decode("utf-8", "replace")[-800:]}


def _kill(proc) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        proc.kill()


# ============================================================================================ child
def _read_stl(path: Path):
    import numpy as np
    data = path.read_bytes()
    n = int.from_bytes(data[80:84], "little")
    rec = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    return np.frombuffer(data, dtype=rec, count=n, offset=84)["v"].astype(np.float64)


def mesh_check(tri) -> dict:
    """Closed, consistently oriented 2-manifold? tri: (n, 3, 3) mm. Vertices merged on a 1e-4 mm grid."""
    import numpy as np
    q = np.round(tri.reshape(-1, 3) / 1e-4).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    f = f[keep]
    d = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    und = np.sort(d, axis=1)
    _, ucount = np.unique(und, axis=0, return_counts=True)
    _, dcount = np.unique(d, axis=0, return_counts=True)
    t = tri[keep]
    vol = float(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6.0)
    return {"triangles": int(len(tri)), "degenerate_triangles": int((~keep).sum()),
            "boundary_edges": int((ucount == 1).sum()), "nonmanifold_edges": int((ucount > 2).sum()),
            "misoriented_edges": int((dcount > 1).sum()), "signed_volume_mm3": round(vol, 3)}


def min_wall(shape, tol: float = 0.05, n_target: int = 2000, seed: int = 0) -> dict:
    """Local wall thickness by inward ray casting (see MIN_WALL_METHOD). Returns the minimum and where."""
    import numpy as np
    rng = np.random.default_rng(seed)
    verts, tris, face_of = [], [], []
    off = 0
    faces = shape.faces()
    for i, f in enumerate(faces):
        try:
            v, t = f.tessellate(tol, 0.2)
        except (AttributeError, ValueError, RuntimeError):   # a face OCC cannot mesh (degenerate geometry)
            continue
        if not t:
            continue
        verts.append(np.array([(p.X, p.Y, p.Z) for p in v], dtype=np.float64))
        tris.append(np.array(t, dtype=np.int64) + off)
        face_of.append(np.full(len(t), i))
        off += len(v)
    if not tris:
        return {"min_wall_mm": None, "at_mm": None, "samples": 0, "rays_missed": 0, "tolerance_mm": tol}
    V = np.concatenate(verts)
    T = np.concatenate(tris)
    F = np.concatenate(face_of)
    A, B, C = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    cr = np.cross(B - A, C - A)
    area = np.linalg.norm(cr, axis=1) / 2
    good = area > 1e-12
    A, B, C, cr, area, F = A[good], B[good], C[good], cr[good], area[good], F[good]
    N = cr / (2 * area[:, None])
    # orient: if the mesh's signed volume is negative, every normal points inward
    if np.einsum("ij,ij->i", A, np.cross(B, C)).sum() < 0:
        N = -N
    total = area.sum()
    picks = []
    for fi in np.unique(F):
        idx = np.nonzero(F == fi)[0]
        fa = area[idx]
        k = int(min(60, max(4, round(n_target * fa.sum() / total))))
        picks.append(rng.choice(idx, size=k, replace=True, p=fa / fa.sum()))
    picks = np.concatenate(picks)
    r1, r2 = rng.random(len(picks)), rng.random(len(picks))
    s = np.sqrt(r1)
    P = (1 - s)[:, None] * A[picks] + (s * (1 - r2))[:, None] * B[picks] + (s * r2)[:, None] * C[picks]
    D = -N[picks]
    O = P + D * 1e-6
    E1, E2 = B - A, C - A
    best = np.full(len(P), np.inf)
    eps_t = max(1e-3, tol * 0.5)
    for s0 in range(0, len(P), 32):
        o, d = O[s0:s0 + 32], D[s0:s0 + 32]
        p = np.cross(d[:, None, :], E2[None, :, :])
        det = np.einsum("ijk,jk->ij", p, E1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        tv = o[:, None, :] - A[None, :, :]
        u = np.einsum("ijk,ijk->ij", tv, p) * inv
        qv = np.cross(tv, E1[None, :, :])
        v = np.einsum("ijk,ik->ij", qv, d) * inv
        t = np.einsum("ijk,jk->ij", qv, E2) * inv
        exits = np.einsum("ik,jk->ij", d, N) > 0        # the ray leaves the material through this triangle
        hit = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > eps_t) & exits
        tt = np.where(hit, t, np.inf)
        best[s0:s0 + 32] = tt.min(axis=1)
    finite = np.isfinite(best)
    if not finite.any():
        return {"min_wall_mm": None, "at_mm": None, "samples": int(len(P)), "rays_missed": int(len(P)),
                "tolerance_mm": tol}
    j = int(np.argmin(np.where(finite, best, np.inf)))
    return {"min_wall_mm": round(float(best[j]), 3), "at_mm": [round(float(x), 2) for x in P[j]],
            "p05_wall_mm": round(float(np.percentile(best[finite], 5)), 3), "samples": int(len(P)),
            "rays_missed": int((~finite).sum()), "tolerance_mm": tol}


def child_main(work: Path) -> int:
    import io
    import traceback
    req = json.loads((work / "request.json").read_text(encoding="utf-8"))
    source = (work / "script.py").read_text(encoding="utf-8")
    out_path = work / "result.json"

    def write(obj):
        out_path.write_text(json.dumps(obj), encoding="utf-8")

    if check_script(source):      # the parent checked already; never run a script that fails the allowlist
        write({"status": "error", "error": "forbidden construct"})
        return 0
    timings = {}
    t0 = time.monotonic()
    import builtins

    import build123d as bd
    timings["import_s"] = round(time.monotonic() - t0, 3)
    real_import = builtins.__import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level or name not in ALLOWED_IMPORTS:
            raise ImportError(f"import of {name} is not allowed")
        return real_import(name, globals, locals, fromlist, level)
    safe = {k: getattr(builtins, k) for k in SAFE_BUILTINS if hasattr(builtins, k)}
    safe["__import__"] = guarded_import
    safe["__build_class__"] = builtins.__build_class__
    ns = {"__builtins__": safe, "__name__": "t2s_part"}
    buf = io.StringIO()
    old = sys.stdout
    t1 = time.monotonic()
    try:
        sys.stdout = buf
        exec(compile(source, "script.py", "exec"), ns)   # noqa: S102 - allowlisted, sandboxed, time-limited
    except BaseException as exc:  # noqa: BLE001 - report every failure of the script to the caller
        sys.stdout = old
        tb = traceback.extract_tb(exc.__traceback__)
        line = next((f.lineno for f in reversed(tb) if f.filename == "script.py"), None)
        msg = f"{type(exc).__name__}: {exc}"[:400]
        write({"status": "error", "error": msg + (f" (script.py line {line})" if line else ""),
               "hint": f"Fix script.py line {line}." if line else None, "stdout": buf.getvalue()[-2000:]})
        return 0
    finally:
        sys.stdout = old
    timings["script_s"] = round(time.monotonic() - t1, 3)
    res = ns.get("result")
    if isinstance(res, bd.BuildPart):
        res = res.part
    if not isinstance(res, bd.Shape) or isinstance(res, (bd.Face, bd.Edge, bd.Wire, bd.Vertex)):
        write({"status": "error", "error": f"result is {type(res).__name__}, not a build123d Part or Solid",
               "hint": "Assign result = <your Part> (for a BuildPart context, result = builder.part).",
               "stdout": buf.getvalue()[-2000:]})
        return 0
    try:
        return _measure(res, req, work, timings, buf.getvalue()[-2000:], write)
    except Exception as exc:  # noqa: BLE001 - degenerate geometry can break the kernel's own measuring
        write({"status": "error", "error": f"the part could not be measured or exported ({type(exc).__name__}: "
                                           f"{str(exc)[:200]})",
               "hint": "The shape is degenerate (zero-size feature, zero radius or self-intersection); check the "
                       "parameters of the last features.", "stdout": buf.getvalue()[-2000:]})
        return 0


def _measure(res, req: dict, work: Path, timings: dict, stdout: str, write) -> int:
    import build123d as bd
    t2 = time.monotonic()
    bb = res.bounding_box()
    solids = res.solids()
    stl, step = work / "part.stl", work / "part.step"
    bd.export_stl(res, str(stl), tolerance=req["stl_tolerance_mm"], angular_tolerance=0.1)
    bd.export_step(res, str(step), timestamp="2000-01-01T00:00:00")
    timings["export_s"] = round(time.monotonic() - t2, 3)
    t3 = time.monotonic()
    mesh = mesh_check(_read_stl(stl)) if stl.is_file() else {"triangles": 0, "degenerate_triangles": 0,
                                                              "boundary_edges": 0, "nonmanifold_edges": 0,
                                                              "misoriented_edges": 0, "signed_volume_mm3": 0.0}
    mw = min_wall(res) if solids else {"min_wall_mm": None, "at_mm": None, "samples": 0, "rays_missed": 0,
                                       "tolerance_mm": 0.05}
    timings["checks_s"] = round(time.monotonic() - t3, 3)
    write({"status": "ok", "volume_mm3": round(float(res.volume), 4), "area_mm2": round(float(res.area), 3),
           "bbox_mm": {"min": [round(v, 4) for v in (bb.min.X, bb.min.Y, bb.min.Z)],
                       "max": [round(v, 4) for v in (bb.max.X, bb.max.Y, bb.max.Z)],
                       "size": [round(v, 4) for v in (bb.size.X, bb.size.Y, bb.size.Z)]},
           "n_solids": len(solids), "is_valid": bool(res.is_valid), "is_manifold_brep": bool(res.is_manifold),
           "mesh": mesh, "min_wall": mw, "timings_s": timings, "stdout": stdout})
    return 0


# ============================================================================================ entry
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run a build123d part script sandboxed and check the part.")
    ap.add_argument("--child", help=argparse.SUPPRESS)
    ap.add_argument("--request", help="JSON request file, or - for stdin (keys: script, out_dir, limits...)")
    ap.add_argument("--script", help="part script (.py)")
    ap.add_argument("--out", help="output folder for script.py, part.stl, part.step")
    ap.add_argument("--timeout-s", type=float)
    ap.add_argument("--memory-mb", type=int)
    ap.add_argument("--min-wall-mm", type=float)
    ap.add_argument("--material")
    ap.add_argument("--print-volume-mm", type=float, nargs=3)
    ap.add_argument("--envelope-mm", type=float, nargs=3)
    ap.add_argument("--part-id")
    ap.add_argument("--kind", choices=KINDS)
    a = ap.parse_args(argv)
    if a.child:
        return child_main(Path(a.child))
    if a.request:
        req = json.loads(sys.stdin.read() if a.request == "-" else Path(a.request).read_text(encoding="utf-8"))
    else:
        if not (a.script and a.out):
            ap.error("--script and --out (or --request) are required")
        req = {"script": Path(a.script).read_text(encoding="utf-8"), "out_dir": a.out, "timeout_s": a.timeout_s,
               "memory_mb": a.memory_mb, "min_wall_mm": a.min_wall_mm, "material": a.material,
               "print_volume_mm": a.print_volume_mm, "envelope_mm": a.envelope_mm, "part_id": a.part_id,
               "kind": a.kind}
    try:
        out = run(req)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
        return 2
    print(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
