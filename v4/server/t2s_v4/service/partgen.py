"""generate_part (Phase 5): an agent-written build123d script in, a checked part out.

The script never runs in this process. V4 hands it to v4/cad/runner.py in the CAD environment (v4/cad/.venv, Python
3.13 + build123d, because OCP has no wheels for the backend's Python), which checks it against an AST allowlist and
runs it under sandbox-exec, rlimits, a memory watchdog and a wall-clock limit, then measures and checks the part.

The part is stored so it can be rebuilt: v4/data/parts/<part_id>/ holds script.py, part.json (inputs, measurements,
checks, environment), part.stl and part.step. part_id comes from the kind, script, material and limits, so the same
inputs give the same id. A valid part is offered in the brief's user-part form (stl_path, mass_g, name). A part that
fails a check keeps its mesh only as rejected-part.stl / rejected-part.step (files keys rejected_stl, rejected_step),
and briefs.user_errors refuses any STL in the parts folder whose part.json does not say valid.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .. import contract as C
from .. import paths
from ..runs import atomic_write, now
from .errors import ServiceError

CAD_DIR = paths.V4_DIR / "cad"
RUNNER = CAD_DIR / "runner.py"
MATERIALS_FILE = CAD_DIR / "materials.json"
RUNNER_GRACE_S = 120.0      # beyond timeout_s: the runner's own start-up, measuring and exporting


def cad_python() -> Path:
    """The CAD environment's interpreter (T2S_V4_CAD_PYTHON overrides)."""
    if os.environ.get("T2S_V4_CAD_PYTHON"):
        return Path(os.environ["T2S_V4_CAD_PYTHON"])
    sub = ("Scripts", "python.exe") if sys.platform == "win32" else ("bin", "python")
    return CAD_DIR.joinpath(".venv", *sub)


def parts_dir() -> Path:
    return paths.data_dir() / "parts"


def materials() -> dict:
    return json.loads(MATERIALS_FILE.read_text(encoding="utf-8"))["materials"]


def _rel(p: Path) -> str:
    try:
        return p.resolve().relative_to(paths.REPO.resolve()).as_posix()
    except ValueError:
        return str(p.resolve())


def _file(p: Path) -> C.PartFile:
    data = p.read_bytes()
    return C.PartFile(path=_rel(p), sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))


def part_key(inp: C.GeneratePartIn) -> str:
    payload = inp.model_dump(mode="json", exclude={"run_id", "name"})
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def generate_part(inp: C.GeneratePartIn) -> C.GeneratePartOut:
    from ..hosted import hosted
    if hosted():
        raise ServiceError("not_applicable", "generate_part is off on the hosted server: it runs a caller's Python "
                                             "script. Run it on your own computer (bash tools/setup-v4.sh --with-cad).")
    mats = materials()
    if inp.material not in mats:
        raise ServiceError("invalid_argument", f"There is no material {inp.material!r}.", sorted(mats))
    rd = None
    if inp.run_id is not None:
        from .core import _rd
        rd = _rd(inp.run_id)
    py = cad_python()
    if not py.is_file():
        raise ServiceError("internal", f"The CAD environment is missing ({_rel(py)}). Build it once with "
                                       "`. tools/env.sh && cd v4/cad && uv sync --frozen`.")
    part_id = f"{inp.kind}-{part_key(inp)[:12]}"
    out_dir = parts_dir() / part_id
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in ("part.stl", "part.step", "part.json", "rejected-part.stl", "rejected-part.step"):
        (out_dir / stale).unlink(missing_ok=True)
    req = {"script": inp.script, "out_dir": str(out_dir), "part_id": part_id, "kind": inp.kind,
           "material": inp.material, "timeout_s": inp.timeout_s, "memory_mb": inp.memory_mb,
           "min_wall_mm": inp.min_wall_mm, "envelope_mm": inp.envelope_mm, "print_volume_mm": inp.print_volume_mm,
           "additive": inp.additive}
    t0 = time.monotonic()
    try:
        proc = subprocess.run([str(py), "-I", "-B", str(RUNNER), "--request", "-"], input=json.dumps(req),
                              capture_output=True, text=True, timeout=inp.timeout_s + RUNNER_GRACE_S,
                              cwd=str(CAD_DIR))
    except subprocess.TimeoutExpired as exc:
        raise ServiceError("internal", f"The CAD runner did not answer within {inp.timeout_s + RUNNER_GRACE_S:g} s."
                           ) from exc
    try:
        res = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ServiceError("internal", f"The CAD runner failed (exit {proc.returncode}): "
                                       f"{(proc.stderr or proc.stdout)[-300:].strip()}") from exc
    if "error" in res:
        raise ServiceError("invalid_argument", res["error"])
    wall = round(time.monotonic() - t0, 3)

    m = res.get("measurements") or {}
    checks = [C.CheckResult(**c) for c in res["checks"]]
    failures = [C.PartFailure(**f) for f in res["failures"]]
    valid = bool(res["valid"]) and not failures and all(c.passed for c in checks)
    if not valid:       # the runner already renames them; never leave an invalid mesh under a valid part's name
        for k in ("stl", "step"):
            if (out_dir / f"part.{k}").is_file():
                (out_dir / f"part.{k}").replace(out_dir / f"rejected-part.{k}")
    name =inp.name or f"Generated {inp.kind.replace('_', ' ')} {part_id.rsplit('-', 1)[-1]}"
    record = {"format": "t2s-generated-part/1", "part_id": part_id, "name": name, "created": now().isoformat(),
              "inputs": inp.model_dump(mode="json", exclude={"script"}), "runner_wall_s": wall,
              "cad_env": {"python": res.get("python"), "runner": res.get("runner"), "sandbox": res.get("sandbox"),
                          "build123d": _build123d_version()},
              **{k: v for k, v in res.items() if k not in ("python", "runner", "sandbox")}}
    atomic_write(out_dir / "part.json", json.dumps(record, indent=1) + "\n")
    files = {"script": _file(out_dir / "script.py"), "json": _file(out_dir / "part.json")}
    for k in ("stl", "step"):
        if valid and (out_dir / f"part.{k}").is_file():
            files[k] = _file(out_dir / f"part.{k}")
        elif not valid and (out_dir / f"rejected-part.{k}").is_file():
            files[f"rejected_{k}"] = _file(out_dir / f"rejected-part.{k}")
    user_part = None
    if valid and "stl" in files and not Path(files["stl"].path).is_absolute() and m.get("mass_g"):
        user_part = C.UserPartRef(stl_path=files["stl"].path, mass_g=m["mass_g"], name=name)
    out = C.GeneratePartOut(
        part_id=part_id, kind=inp.kind, valid=valid, checks_passed=sum(c.passed for c in checks),
        checks_total=len(checks), checks=checks, failures=failures, files=files, script_sha256=res["script_sha256"],
        material=inp.material, density_g_cm3=res["density_g_cm3"], additive=res["additive"],
        volume_mm3=m.get("volume_mm3"), mass_g=m.get("mass_g"), bbox_mm=(m.get("bbox_mm") or {}).get("size"),
        min_wall_mm=(m.get("min_wall") or {}).get("min_wall_mm"), sandbox=res["sandbox"], user_part=user_part)
    if rd is not None:
        run = rd.read_run()
        verdict = "passes every check" if valid else (
            f"fails {', '.join(sorted({f.check for f in failures}))}")
        rd.append("note", C.Actor(role="engine", who="generate_part"),
                  C.NoteData(text=f"Generated {inp.kind.replace('_', ' ')} {part_id} {verdict} "
                                  f"({out.checks_passed} of {out.checks_total} checks)."),
                  stage="parts", brief_rev=run.brief_rev, wall_s=wall,
                  evidence=[C.Evidence(kind="file", ref=f.path, sha256=f.sha256, note=f"generated part {k}")
                            for k, f in files.items()])
    return out


_B123D: list[str | None] = []


def _build123d_version() -> str | None:
    """build123d's version from the CAD environment's lock file (no import needed)."""
    if not _B123D:
        v = None
        lock = CAD_DIR / "uv.lock"
        if lock.is_file():
            lines = lock.read_text(encoding="utf-8").splitlines()
            for i, line in enumerate(lines):
                if line.strip() == 'name = "build123d"' and i + 1 < len(lines):
                    v = lines[i + 1].split("=", 1)[1].strip().strip('"')
                    break
        _B123D.append(v)
    return _B123D[0]
