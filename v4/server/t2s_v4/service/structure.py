"""check_structure: V3's bracket design and whole-satellite check on a packed layout (engine/structure.py).

One long check runs at a time, in the spawned process of service/compute.py (a structure check peaks at about 2 GB
on a 6U layout), so it never competes with another for memory; a second request waits its turn. The result is kept beside
the layout (structure-<environment>.json) with the layout's geometry hash: a result for other poses is never
returned as current.
"""
from __future__ import annotations

import json
import time

from .. import contract as C
from .. import names, verifiers
from ..engine import structure as S
from . import compute, core
from .errors import ServiceError

def _variant_id(rd, run: C.RunRecord, given: str | None) -> str:
    if given:
        core._variant(rd, given)
        return given
    vid = run.best_variant_id
    if not vid or vid not in rd.variant_ids():
        raise ServiceError("not_ready", f"Run {rd.run_id} has no packed layout yet; wait for it (get_run) or name "
                                        "a variant.")
    return vid


def read(rd, vid: str, env: str) -> dict | None:
    """The stored result for this layout and environment, if it belongs to the layout as it is now."""
    p = S.result_path(rd.variant_dir(vid), env)
    if not p.is_file():
        return None
    try:
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("geometry_sha") != S.geometry_sha(rd.variant_dir(vid)):
            return None
    except (OSError, json.JSONDecodeError):
        return None
    return r


def _start(rd, vid: str, env: str) -> None:
    key = ("structure", rd.run_id, vid, env)
    if compute.busy(key):
        return
    pending = {"format": S.FORMAT, "run_id": rd.run_id, "variant_id": vid, "environment": env,
               "geometry_sha": S.geometry_sha(rd.variant_dir(vid)), "status": "running", "progress": 0.0,
               "phase": "Waiting for the other long check to finish", "seconds": 0.0,
               "memory_guard_mb": S.MEM_RESERVE_MB}
    S._write(S.result_path(rd.variant_dir(vid), env), pending)
    compute.submit(key, S.job, {"run_root": str(rd.root), "variant_id": vid, "environment": env})


def check_structure(inp: C.CheckStructureIn) -> C.CheckStructureOut:
    rd = core._rd(inp.run_id)
    run = rd.read_run()
    vid = _variant_id(rd, run, inp.variant_id)
    v = core._variant(rd, vid)
    if v.status not in ("done",):
        raise ServiceError("not_ready", f"Layout {vid} is {v.status}; the structure check needs a packed layout.")
    if run.form_factor == "custom" or v.form_factor == "custom":
        raise ServiceError("not_applicable", "A custom container is not a satellite frame: the structure check "
                                             "applies to CubeSats.")
    r = read(rd, vid, inp.environment)
    stale_running = (r is not None and r.get("status") == "running"
                     and not compute.busy(("structure", rd.run_id, vid, inp.environment)))
    if inp.rerun or r is None or stale_running:
        _start(rd, vid, inp.environment)
    deadline = time.monotonic() + float(inp.wait_s)
    while True:
        r = read(rd, vid, inp.environment) or {}
        if r.get("status") != "running" or time.monotonic() >= deadline:
            break
        time.sleep(0.5)
    return to_out(r, rd.run_id, vid, inp.environment)


def to_out(r: dict, run_id: str, vid: str, env: str) -> C.CheckStructureOut:
    from t2s.gd import environment as envs
    ws = r.get("whole_satellite")
    whole = None
    if ws:
        g = ws.get("groups") or {}

        def margins(k):
            x = g.get(k)
            return None if not x else C.StructureMargins(ms_yield=x["ms_yield"], ms_ult=x["ms_ult"],
                                                         governing=str(x.get("governing")), mass_kg=x["mass_kg"])
        whole = C.WholeSatellite(
            f1_hz=ws.get("f1_hz"), f1_guidance_hz=ws["f1_guidance_hz"], guidance_source=ws.get("guidance_source", ""),
            passed=bool(ws.get("passed")), frame=margins("frame"), mounts=margins("brackets"),
            max_deflection_mm=ws.get("max_deflection_mm"), max_deflection_axis=ws.get("max_deflection_axis"),
            static_g=ws.get("static_g"), total_mass_kg=ws.get("total_mass_kg"), frame_mass_kg=ws.get("frame_mass_kg"),
            n_modes=ws.get("n_modes"), highest_mode_hz=ws.get("highest_mode_hz"),
            modes=[C.StructureMode(f_hz=m["f_hz"], eff_mass_frac=m["eff_mass_frac"]) for m in ws.get("modes") or []],
            estimated=list(ws.get("estimated") or []), assumed=list(ws.get("assumed") or []),
            notes=list(ws.get("notes") or []))
    brackets = [C.StructureBracket(
        part_id=b["pid"], part=b.get("part", b["pid"]), kind=b["kind"], status=b.get("status", "queued"),
        passed=b.get("passed"), reason=b.get("reason") or None, label=b.get("label"),
        mass_g=(1000.0 * b["mass_kg"]) if b.get("mass_kg") is not None else None, f1_hz=b.get("f1_hz"),
        ms_yield=b.get("ms_yield"), ms_ult=b.get("ms_ult"), governing=b.get("governing"),
        agreement=b.get("agreement"), solvers=b.get("solvers"), seconds=b.get("seconds"),
        fallback=b.get("fallback"))
        for b in r.get("brackets") or []]
    mounts = [C.StructureMount(part_id=m["pid"], part=m["part"], kind=m["kind"], how=m["how"], gap_mm=m["gap_mm"],
                               fasteners=m["fasteners"], designed=m["designed"]) for m in r.get("mounts") or []]
    bolts = [C.StructureBolt(part_id=b["pid"], part=b["part"], mass_kg=b["mass_kg"], load_g=b["load_g"],
                             fasteners=b["fasteners"], force_per_screw_n=b["force_per_screw_n"], ms=b["ms"],
                             governing=b["governing"]) for b in r.get("bolts") or []]
    by = [verifiers.verifier("whole_satellite")]
    if bolts:
        by.append(verifiers.verifier("bolts"))
    if brackets:
        by.append(verifiers.verifier("bracket"))
    status = r.get("status") or "running"
    return C.CheckStructureOut(
        run_id=run_id, variant_id=vid, layout_name=_name(run_id, vid), environment=env,
        environment_name=r.get("environment_name") or envs.get(env).name, status=status,
        phase=r.get("phase") or "Starting", progress=float(r.get("progress") or 0.0),
        seconds=float(r.get("seconds") or 0.0), mounts=mounts, brackets=brackets, whole_satellite=whole, bolts=bolts,
        problem=r.get("error"), memory_guard_mb=r.get("memory_guard_mb"), peak_memory_mb=r.get("peak_memory_mb"),
        checked_by=by)


def _name(run_id: str, vid: str) -> str:
    n = names.name_in_run(run_id, vid)
    return n[4:] if n.startswith("the ") else n
