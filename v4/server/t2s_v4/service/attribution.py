"""attribute_constraints: V3's constraint attribution on a run's parts (engine/attribution.py), in the shared
background process (service/compute.py)."""
from __future__ import annotations

import json
import time

from .. import contract as C
from .. import verifiers
from ..engine import attribution as A
from . import compute, core
from .errors import ServiceError


def read(rd) -> dict | None:
    p = rd.root / A.FILE
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _start(rd, vid: str) -> None:
    key = ("attribution", rd.run_id)
    if compute.busy(key):
        return
    tmp = rd.root / (A.FILE + ".tmp")
    tmp.write_text(json.dumps({"format": A.FORMAT, "status": "RUNNING", "progress": 0.0, "rows": [],
                               "variant_id": vid, "queued": True}), encoding="utf-8")
    tmp.replace(rd.root / A.FILE)
    compute.submit(key, A.job, {"run_root": str(rd.root), "variant_id": vid})


def attribute_constraints(inp: C.AttributeConstraintsIn) -> C.AttributeConstraintsOut:
    rd = core._rd(inp.run_id)
    run = rd.read_run()
    if run.form_factor == "custom":
        raise ServiceError("not_applicable", "A custom container has no frame rules to relax.")
    vid = run.best_variant_id
    if not vid or vid not in rd.variant_ids():
        done = [v for v in rd.variant_ids() if core._variant(rd, v).status == "done"]
        if not done:
            raise ServiceError("not_ready", f"Run {rd.run_id} has no packed layout yet; wait for it (get_run).")
        vid = done[0]
    r = read(rd)
    stale = r is not None and r.get("status") == "RUNNING" and not compute.busy(("attribution", rd.run_id))
    if inp.rerun or r is None or stale:
        _start(rd, vid)
    deadline = time.monotonic() + float(inp.wait_s)
    while True:
        r = read(rd) or {}
        if r.get("status") != "RUNNING" or time.monotonic() >= deadline:
            break
        time.sleep(1.0)
    return to_out(r, rd.run_id)


def to_out(r: dict, run_id: str) -> C.AttributeConstraintsOut:
    st = {"RUNNING": "running", "DONE": "done"}.get(r.get("status") or "RUNNING", "failed")
    rows = []
    for x in r.get("rows") or []:
        fam = x.get("relaxed") or "none"
        title, rule = A.FAMILY_WORDS.get(fam, ("All rules", "the baseline: every Stage 2 rule"))
        rows.append(C.ConstraintRow(
            family=fam, title=title if fam != "none" else "All rules", rule=rule, feasible=bool(x.get("feasible")),
            length_used_mm=x.get("length_used_mm"), delta_length_mm=x.get("delta_length_used_mm"),
            violation=x.get("cv"), delta_violation=x.get("delta_cv"), com_error_mm=x.get("com_error_mm"),
            unplaced=int(x.get("unplaced") or 0), seconds=x.get("seconds")))
    noise = (r.get("baseline_spread") or {}).get("length_used_mm")
    return C.AttributeConstraintsOut(
        run_id=run_id, status=st, progress=float(r.get("progress") or 0.0), rows=rows, noise_mm=noise,
        largest=largest_sentence(rows, noise) if st == "done" else None, seed=r.get("seed"),
        generations=r.get("generations"), population=r.get("population"), note=r.get("note") or "",
        problem=r.get("error"), seconds=r.get("seconds"), checked_by=verifiers.verifier("attribution"))


def largest_sentence(rows: list[C.ConstraintRow], noise: float | None) -> str:
    """The rule whose relaxation saves the most length, if that saving is larger than the two baselines differ."""
    base = next((x for x in rows if x.family == "none"), None)
    rel = [x for x in rows if x.family != "none" and x.delta_length_mm is not None]
    if base is None or not rel:
        return "No rule could be measured."
    top = min(rel, key=lambda x: x.delta_length_mm)
    n = float(noise or 0.0)
    if -top.delta_length_mm <= n:
        return (f"No rule stands out: relaxing any one changes the used length by less than the {n:.1f} mm the "
                "search varies between two seeds.")
    return (f"Relaxing the {_lower(top.title)} saves the most length, {-top.delta_length_mm:.1f} mm, against "
            f"{n:.1f} mm between two seeds of the same search.")


def _lower(t: str) -> str:
    return t if t[:2].isupper() or t.startswith("PC/") else t[0].lower() + t[1:]
