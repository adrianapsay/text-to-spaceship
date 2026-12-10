"""get_pipeline: the team's six stages for one run (t2s_v4/pipeline.py does the work)."""
from __future__ import annotations

from .. import briefs
from .. import contract as C
from .. import names
from ..engine.parts import plan_parts
from ..pipeline import build_pipeline
from . import core
from .errors import ServiceError


def get_pipeline(inp: C.GetPipelineIn) -> C.GetPipelineOut:
    rd = core._rd(inp.run_id)
    run = rd.read_run()
    rows = core._rows(rd)
    vid = inp.variant_id or run.best_variant_id
    if not inp.variant_id and vid not in rd.variant_ids():     # no best yet, or its record is not on disk
        done = [r for r in rows if r.status == "done"]
        vid = done[0].variant_id if done else None
    v = core._variant(rd, vid) if vid else None
    name = names.name_in_run(run.run_id, vid) if vid else None
    if name and name.startswith("the "):
        name = name[4:]
    from .attribution import read as read_attribution
    from .export import package_path
    fusion = package_path(rd.run_id, v.variant_id) if v is not None else None
    from .harness import read as read_harness
    radiation = _radiation(rd, run)
    out = build_pipeline(run, v, name, rows, structure=_structure(rd, v), attribution=read_attribution(rd),
                         fusion_package=str(fusion) if fusion is not None and fusion.is_file() else None,
                         harness=read_harness(rd, v.variant_id) if v is not None and v.status == "done" else None,
                         radiation=radiation)
    return summary(out) if inp.detail == "summary" else out


_RAD_LOCK = __import__("threading").Lock()


def _radiation(rd, run: C.RunRecord) -> dict | None:
    """The mission's dose curve (engine/radiation.py) for the run's orbit and length, computed once and kept beside
    the run (radiation.json); None where the Builder does not apply (a custom box), {problem} when it cannot run."""
    import json
    from ..engine import radiation as R
    from ..engine.structure import _write
    from ..pipeline import builder_analysis
    ba = builder_analysis(run)
    if not ba:
        return None
    a = ba[1]
    orb, yrs = a.get("orbit") or {}, a.get("mission_years")
    alt, inc = orb.get("alt_km"), orb.get("inc_deg")
    if not (alt and inc and yrs):
        return None
    key = [round(float(alt), 3), round(float(inc), 3), float(yrs)]
    p = rd.root / "radiation.json"
    with _RAD_LOCK:
        try:
            r = json.loads(p.read_text(encoding="utf-8"))
            if r.get("key") == key and r.get("format") == R.FORMAT:
                return r
        except (OSError, ValueError):
            pass
        try:
            r = R.dose(float(alt), float(inc), float(yrs))
        except ImportError as e:
            return {"problem": f"the radiation libraries are not installed, {e.name or 'aep8 or spacepy'}"}
        except Exception as e:  # noqa: BLE001 - shown as not computed, with the reason
            return {"problem": f"the computation stopped, {type(e).__name__}"}
        r["key"] = key
        _write(p, r)
        return r


def _structure(rd, v: C.VariantRecord | None) -> dict | None:
    """check_structure's stored result for this layout (GEVS first, then the other launch presets), or None."""
    if v is None or v.status != "done" or v.form_factor == "custom":
        return None
    from . import structure
    for env in C.LaunchEnvironment.__args__:
        r = structure.read(rd, v.variant_id, env)
        if r is not None:
            return r
    return None


def check_design(inp: C.CheckDesignIn) -> C.GetPipelineOut:
    """The stages for a brief's parts before packing: the parts the run would fly (the brief's, plus the rules
    proposer's Builder fill), the Builder's checks on them, and the layout and its fit checks waiting."""
    vb, b, data, raw = briefs.check(inp.brief)
    if not vb.ok:
        first = vb.errors[0]
        raise ServiceError("invalid_brief", f"The brief has {len(vb.errors)} error(s); the first is at {first.path} "
                                            f"({first.message}). Run validate_brief for the full list.")
    if vb.unsupported_reason:
        raise ServiceError("unsupported_brief", vb.unsupported_reason)
    ff = core.choose_form_factor(b)
    plan = plan_parts(b, ff, builder_fill=True)
    sha = briefs.sha256(data)
    run = C.RunRecord.model_construct(
        run_id=f"brief-{sha[:12]}", brief=raw, brief_sha256=sha, form_factor=ff, envelope=core._envelope(ff, b),
        parts=plan.parts, status="queued", packers=list(core.DEFAULT_PACKERS),
        not_checked_yet=core._not_checked_yet(plan, b))
    out = build_pipeline(run, None, None, [], planned=True)
    out = out.model_copy(update={"run_id": None, "run_status": None})
    return summary(out) if inp.detail == "summary" else out


def _keep(stage: str, i: C.PipelineItem) -> bool:
    """What an agent needs from the summary: everything that fails or lacks data, and in Requirements every value the
    Builder ASSUMED and the orbit it picked (2026-11-17: without them the requirements agent guessed a lifetime)."""
    if i.status in ("fail", "unproven"):
        return True
    return stage == "requirements" and ((i.key.startswith("req:") and bool(i.assumptions)) or i.key == "orbit.choice")


def summary(out: C.GetPipelineOut) -> C.GetPipelineOut:
    """Each stage's line, and inside it only what an agent must act on or say (_keep), without inputs or equations,
    small enough for an agent to read in one go. A group with nothing to act on keeps its title, status and sentence
    (that is where "not checked yet" is said) and drops its items; so does every other given value and pass. A group
    that only passes or gives values, with nothing kept, is left out (the stage's sentence counts it), except What
    limits the layout, whose sentence is its answer."""
    stages = []
    for s in out.stages:
        groups = []
        for g in s.groups:
            items = [i.model_copy(update={"inputs": [], "equation": None, "assumptions": [], "checked_by": None,
                                          "source": i.source if s.key == "requirements" else ""})
                     for i in g.items if _keep(s.key, i)]
            if not items and g.status in ("pass", "given") and g.key != "limits":
                continue
            groups.append(g.model_copy(update={"items": items}))
        stages.append(s.model_copy(update={"groups": groups}))
    mp = out.mass_properties
    if mp is not None:
        mp = mp.model_copy(update={"included": [], "source": ""})       # left_out stays: what the numbers miss
    return out.model_copy(update={"stages": stages, "mass_properties": mp})
