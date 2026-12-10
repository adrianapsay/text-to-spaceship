"""The 3b operations (spec sections 2 and 7) as plain functions: pydantic model in, pydantic model out.

REST, the CLI and MCP only translate arguments; misuse raises ServiceError. A run's variants are packed in the
form-factor pools (engine.pool) by a background thread of this process, which writes events as results land, so
`start_run` returns at once and `get_run` long-polls the run's events.
"""
from __future__ import annotations

import hashlib
import math
import os
import subprocess
import threading
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, wait
from dataclasses import dataclass, field
from pathlib import Path

from .. import contract as C
from .. import briefs, paths
from ..engine import certify as E
from ..engine import container as CT
from ..engine import pool
from ..engine import steps as S
from ..engine import why as W
from ..engine.parts import (USER_CATEGORY, PartsPlan, build_records, catalog_version, frame_fits, frame_size,
                            plan_parts, role_for, user_part_ids)
from ..runs import RunDir, new_run_id, now
from .errors import ServiceError

paths.ensure_import_paths()

from benchmarks.brief import Brief, CatalogPart  # noqa: E402

DEFAULT_SEEDS = (1, 2, 3)
DEFAULT_PACKERS = ("V1", "V4")      # why this pair: t2s_v4.packers.DEFAULT_REASON (not a recorded decision)
PACKED = set(C.PACKERS)             # every packer V4 runs; steps and live lines are recorded for each
SYSTEM = C.Actor(role="system", who="t2s_v4 service")
RULES = C.Actor(role="proposer", who="rules")
# The deterministic proposer: the brief's catalog parts, plus V3's Builder picks for required subsystems the brief
# names no part for (engine.builder_fill). "LLM proposes, deterministic code certifies": this one has no LLM at all.
PROPOSER_NAME = "rules (brief catalog parts, V3 Builder fill; deterministic)"
CERTIFIER = C.Actor(role="certifier", who="certify_layout")
LIVE_FILE = "steps.live.jsonl"   # the best layout so far while a variant packs (engine.live, t2s-live-steps/1)
PARENT_GRACE_S = 90.0
START_POLL_S = 0.25          # how often the parent looks for variants that have left the pool's queue        # beyond wall_limit_s, how long the parent waits before calling a variant timed out
BOX_NOTE = ("No imported CAD for {names}, so each is a box of its catalog dimensions (IDEALIZED, simplified shape).")

RULE_TEXT = {
    C.LAYOUT_VALIDATED: "The certifier must prove every packed part at least 2.2 mm from every other part and at least "
                        "1.2 mm from the walls, rails, harness channel and bracket reserves, with no engineering "
                        "violation (Stage 2, VALIDATED, ENGINEERING-CONSTRAINED).",
    C.FORM_FACTOR: "The layout must be packed in the CubeSat size the brief asks for.",
    C.REQUIRED_PARTS: "Every part the brief requires must be in the design, in the asked quantity.",
    C.REQUIRED_SUBSYSTEMS: "Every subsystem the brief requires must have at least one part.",
    C.MAX_MASS: "Packed parts, external hardware and the frame, at catalog masses, must not exceed the brief's mass "
                "limit.",
    C.COM_OFFSET: "The centre of mass of the packed parts (frame and external hardware excluded) must lie within the "
                  "brief's distance of the envelope centre.",
    C.MIN_CLEARANCE: "The smallest certified gap between packed parts must be at least the brief's clearance.",
    C.ENGINEERING_VIOLATIONS: "Nothing may reach past the end plate, every part must be mounted, and the centre of "
                              "mass of the packed parts must sit inside the CDS Rev 14.1 box.",
    C.ALL_PARTS_PLACED: "The packer must place every packed part.",
    C.CONTAINER: "The layout must be packed for the brief's custom container, a plain rectangular box that is not a "
                 "CubeSat frame. Whether every part sits inside it is the layout check.",
}
# A custom container (form factor "custom") has no CubeSat frame, so these rules read differently there.
CUSTOM_RULE_TEXT = {
    C.LAYOUT_VALIDATED: "The certifier must prove every packed part at least 2.2 mm (or the brief's larger "
                        "min_clearance_mm) from every other part and at least 1.2 mm from the container's inside "
                        "faces. No CubeSat frame rules apply (no rails, end plates, harness channel or brackets).",
    C.MAX_MASS: "Packed parts and external hardware, at catalog masses, must not exceed the brief's mass limit. The "
                "container's own mass is not counted.",
    C.COM_OFFSET: "The centre of mass of the packed parts (external hardware excluded) must lie within the brief's "
                  "distance of the container centre.",
    C.ENGINEERING_VIOLATIONS: "When the brief gives a centre-of-mass box (container.com_box_mm), the centre of mass "
                              "of the packed parts must sit inside it. When it gives none, this check does not apply "
                              "and is not counted. The CubeSat rules this check holds for a CubeSat (end plate "
                              "overflow, mounting, the CDS box) do not apply.",
}


def rule_text(check: str, form_factor: str) -> str | None:
    if form_factor == C.CUSTOM and check in CUSTOM_RULE_TEXT:
        return CUSTOM_RULE_TEXT[check]
    return RULE_TEXT.get(check)


# ============================================================================================ in-process run state
@dataclass
class _Job:
    job_id: str
    run_id: str
    variant_ids: list[str]
    done: threading.Event = field(default_factory=threading.Event)
    landed: list[str] = field(default_factory=list)


_JOBS: dict[str, _Job] = {}
_ACTIVE: dict[str, int] = {}          # run_id -> jobs still running in this process
_STATE = threading.Lock()
_RECORDS: dict[str, tuple[dict, dict]] = {}   # instance key -> (records, files)


def _rd(run_id: str) -> RunDir:
    try:
        rd = RunDir(run_id)
    except ValueError:
        rd = None
    if rd is None or not rd.exists():
        raise ServiceError("unknown_run", f"There is no run {run_id!r}.", _known_runs())
    return rd


def _known_runs(n: int = 20) -> list[str]:
    d = paths.runs_dir()
    if not d.is_dir():
        return []
    return sorted((p.name for p in d.iterdir() if (p / "run.json").is_file()), reverse=True)[:n]


def _brief(run: C.RunRecord) -> Brief:
    return Brief.model_validate(run.brief)


def _variant(rd: RunDir, variant_id: str) -> C.VariantRecord:
    try:
        return rd.read_variant(variant_id)
    except (ValueError, FileNotFoundError):
        raise ServiceError("unknown_variant", f"Run {rd.run_id} has no variant {variant_id!r}.",
                           rd.variant_ids()) from None


def _engine_commit() -> str:
    try:
        sha = subprocess.run(["git", "log", "-1", "--format=%H", "--", "backend/src/t2s"], cwd=paths.REPO,
                             capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "backend/src/t2s"], cwd=paths.REPO,
                               capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        return (sha or "unknown") + ("-dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _envelope(ff: str, brief: Brief | None = None) -> C.Envelope:
    if ff == C.CUSTOM:
        if brief is None or brief.container is None:
            raise ServiceError("invalid_argument", "A custom envelope needs the brief's container.")
        c = CT.job_container(brief)
        inner = c["inner_mm"]
        wall = c["wall_mm"]
        outer = [v + 2 * (wall or 0.0) for v in inner]
        return C.Envelope(form_factor=ff, envelope_mm=inner, lo_mm=[-v / 2 for v in inner],
                          hi_mm=[v / 2 for v in inner], com_box_mm=c["com_box_mm"],
                          wall_clearance_mm=c["wall_gap_mm"], part_clearance_mm=c["part_gap_mm"],
                          source="the brief's container (a plain rectangular box, not a CubeSat frame)",
                          container=C.Container(name=c["name"], inner_mm=inner, wall_mm=wall, outer_mm=outer))
    from t2s.core.formfactor import FORM_FACTORS
    env = [float(v) for v in FORM_FACTORS[ff]["envelope_mm"]]
    return C.Envelope(form_factor=ff, envelope_mm=env, lo_mm=[-v / 2 for v in env], hi_mm=[v / 2 for v in env],
                      com_box_mm=[float(v) for v in FORM_FACTORS[ff]["com_box_mm"]])


def choose_form_factor(b: Brief) -> str:
    """The brief's size; 'custom' for a brief with a container; or for 'choose' the smallest packed size every part
    fits in (Stage 2 room), else 12U."""
    if b.container is not None:
        return C.CUSTOM
    if b.form_factor != "choose":
        return b.form_factor
    from t2s.builder import catalog as K
    from t2s.builder.analysis.structure import packing_fit
    frames = [frame_size(K.by_id(p.catalog_id)) for p in b.required_parts
              if isinstance(p, CatalogPart) and (K.by_id(p.catalog_id) or {}).get("category") == "structure"]
    if frames and frames[0]:
        return frames[0]          # the brief names its frame, so the size is the frame's
    plan = plan_parts(b, "3U", with_geometry=False)
    for ff, size in (("3U", 3), ("6U", 6), ("12U", 12)):
        if all(packing_fit(tuple(p.dimensions_mm), size) == "stage2" for p in plan.packed):
            return ff
    return "12U"


def custom_not_checked(b: Brief) -> list[str]:
    """What a custom container leaves out: the CubeSat checks that do not apply (with the proof that this is a plain
    box), the walls and their mass, how parts are fixed, and the centre-of-mass box when the brief gives none."""
    c = CT.job_container(b)
    out = [f"This is a custom container, {CT.describe(c)}, not a CubeSat frame. The CubeSat checks do not apply and "
           "were not run. They are V3's Stage 2 frame model (corner rails, 2 mm walls, end plates, harness channel, "
           "PC/104 stack), bracket mounting and the CDS centre-of-mass box."]
    if c["wall_mm"] is not None:
        out.append(f"The container's walls ({c['wall_mm']:g} mm) only set the outer size that is drawn; their "
                   "strength and mass are not modelled, and the mass limit does not count them.")
    else:
        out.append("The container's walls and their mass are not modelled; parts are checked against its inside "
                   "faces only, and the mass limit does not count the container.")
    out.append("How each part is fixed to the container (brackets, rails, fasteners) is not checked.")
    if c["com_box_mm"] is None:
        out.append("No centre-of-mass box is checked, because the brief gives none (container.com_box_mm).")
    return out


BRACKET_GAP = ("Brackets and mounts are reserved boxes while packing and certifying; Verification's structure "
               "check sizes and checks them.")
# what older run records said, shown with today's wording
RENAMED_GAPS = {"Brackets are reserved boxes from V3's Stage 2 model; they are not designed or strength-checked.":
                BRACKET_GAP}

def _open_cad_sentence(names: list[str]) -> str:
    return ("Boxes of the catalog size stand in for " + ", ".join(names) + ", whose makers' CAD is imported but is not "
            "a closed solid, so the part's mass properties cannot be computed from it.")


def _not_checked_yet(plan: PartsPlan, b: Brief | None = None) -> list[str]:
    from t2s.builder.send import unenforced
    if b is not None and b.container is not None:
        out = list(C.CUSTOM_NOT_CHECKED_YET_BASE) + custom_not_checked(b)
        ext = [p for p in plan.parts if p.role == "external"]
        if ext:
            kg = sum(p.mass_kg or 0.0 for p in ext)
            out.append("External hardware (" + ", ".join(sorted({p.name for p in ext}))
                       + f", {kg:.3f} kg) is not packed. It counts in the mass limit but not in the centre of mass.")
        out.append("Each part's centre of mass is taken at the centre of its geometry (uniform density), because the "
                   "makers do not publish centres of mass.")
        from ..engine.parts import CAD_OPEN
        boxes = sorted({p.name for p in plan.packed if p.shape == "idealized_box"
                        and (p.catalog_id or p.part_id) not in CAD_OPEN})
        open_ = sorted({p.name for p in plan.packed if p.shape == "idealized_box"
                        and (p.catalog_id or p.part_id) in CAD_OPEN})
        if boxes:
            out.append("Simplified shapes stand in for " + ", ".join(boxes) + ", which have no imported CAD.")
        if open_:
            out.append(_open_cad_sentence(open_))
        user = _user_part_sentence(plan.parts)
        if user:
            out.append(user)
        return out
    sent = [{"name": p.name, "category": p.category, "origin": "bbox" if p.shape == "idealized_box" else "manufacturer",
             "mass_kg": p.mass_kg} for p in plan.parts if p.role == "packed"]
    ext = [{"name": p.name, "mass_kg": p.mass_kg} for p in plan.parts if p.role == "external"]
    frame = [{"name": p.name, "mass_kg": p.mass_kg} for p in plan.parts if p.role == "frame"]
    out = list(C.NOT_CHECKED_YET_BASE) + unenforced({}, sent, ext, frame)
    out.append(BRACKET_GAP)
    from ..engine.parts import CAD_OPEN
    open_ = sorted({p.name for p in plan.packed if p.shape == "idealized_box" and (p.catalog_id or p.part_id) in CAD_OPEN})
    if open_:
        out.append(_open_cad_sentence(open_))
    user = _user_part_sentence(plan.parts)
    if user:
        out.append(user)
    out += _left_out_sentences(plan)
    return out


def _user_part_sentence(parts: list[C.RunPart]) -> str | None:
    """What a design with user STL parts does not check: the mass each user part was given, its material, and where
    it looks or connects. Said in Not checked yet, the proof header and the failure report alike."""
    by: dict[str, float | None] = {}
    for p in parts:
        if p.category == USER_CATEGORY:
            by.setdefault(p.name, p.mass_kg)
    if not by:
        return None
    each = ", ".join(f"{n}, {m * 1000:g} g each" if m is not None else n for n, m in sorted(by.items()))
    return (f"User parts ({each}) are checked with the user's STL mesh and the mass the user gives; V4 does not "
            "check that mass, the material or where the part looks or connects.")


def _left_out_sentences(plan: PartsPlan) -> list[str]:
    """Builder picks the rules proposer could not take, each said once, with what that leaves out of the checks."""
    return [s.rstrip() + " Its mass and volume are not in this design, so the mass and centre-of-mass checks do not "
            "count it." for s in dict.fromkeys(plan.left_out)]


def _fit_notes(plan: PartsPlan, ff: str, container: dict | None = None) -> list[str]:
    """Plain sentences for packed parts that cannot fit the size at all, or only without V3's Stage 2 frame room
    (for a custom container: parts that fit its room in no orientation)."""
    if ff == C.CUSTOM:
        if container is None:
            return []
        room = CT.room_mm(container)
        out, seen = [], set()
        for p in plan.packed:
            if p.catalog_id in seen:
                continue
            seen.add(p.catalog_id)
            if not CT.fits_any_orientation(p.dimensions_mm, room):
                out.append(f"{p.name} ({CT.dims_text(p.dimensions_mm)} mm) is larger than the custom container's room "
                           f"({CT.dims_text(room)} mm inside the wall clearance) in every orientation, so no packer "
                           "can place it.")
        return out
    from t2s.builder.analysis.structure import packing_fit
    size = {"3U": 3, "6U": 6, "12U": 12}[ff]
    out = []
    seen = set()
    for p in plan.packed:
        if p.catalog_id in seen:
            continue
        seen.add(p.catalog_id)
        fit = packing_fit(tuple(p.dimensions_mm), size)
        dims = " x ".join(f"{v:g}" for v in p.dimensions_mm)
        if fit == "too_big":
            out.append(f"{p.name} ({dims} mm) is larger than the {ff} envelope in every orientation, so no packer "
                       "can place it.")
        elif fit == "stage1":
            out.append(f"{p.name} ({dims} mm) fits the bare {ff} rail envelope but not the Stage 2 frame room "
                       "(2 mm walls, 8.5 mm corner rails, 1.2 mm clearances), so the packer cannot place it.")
    return out


def _sig(plan: PartsPlan) -> str:
    h = hashlib.sha256()
    for p in plan.packed:
        h.update(f"{p.part_id}|{p.mass_kg}|".encode() + hashlib.sha256(plan.stl[p.part_id]).digest())
    return h.hexdigest()[:16]


def _records(rd: RunDir, ff: str, plan: PartsPlan) -> tuple[str, dict, dict]:
    """(instance key, part records, certificate file map); writes each packed part's STL into the run folder."""
    key = f"{rd.run_id}:{ff}:{_sig(plan)}"
    with _STATE:
        hit = _RECORDS.get(key)
    if hit is None:
        recs = build_records(plan.parts, plan.stl)
        files = {}
        for pid, r in recs.items():
            p = rd.root / "parts" / f"{pid}.stl"
            if not p.is_file():
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(plan.stl[pid])
            files[pid] = (f"parts/{pid}.stl", r.sha256)
        hit = (recs, files)
        with _STATE:
            _RECORDS[key] = hit
    return key, hit[0], hit[1]


# ============================================================================================ operations
def validate_brief(inp: C.ValidateBriefIn) -> C.ValidateBriefOut:
    out, _, _, _ = briefs.check(inp.brief)
    return out


DEFAULT_UI_URL = "http://127.0.0.1:8769"


def view_url(run_id: str) -> str:
    """The V4 app's story screen for a run: ${T2S_V4_UI_URL:-http://127.0.0.1:8769}/?run=<run_id>. It opens the run only
    while the app is running on the same data folder; the field descriptions and the agent guide say so."""
    from urllib.parse import quote
    base = (os.environ.get("T2S_V4_UI_URL") or DEFAULT_UI_URL).strip().rstrip("/")
    return f"{base}/?run={quote(run_id, safe='')}"


def start_run(inp: C.StartRunIn) -> C.StartRunOut:
    vb, b, data, raw = briefs.check(inp.brief)
    if not vb.ok:
        first = vb.errors[0]
        raise ServiceError("invalid_brief", f"The brief has {len(vb.errors)} error(s); the first is at {first.path} "
                                            f"({first.message}). Run validate_brief for the full list.")
    if vb.unsupported_reason:
        raise ServiceError("unsupported_brief", vb.unsupported_reason)
    t0 = time.perf_counter()
    packers = list(dict.fromkeys(inp.packers or DEFAULT_PACKERS))
    ff = choose_form_factor(b)
    plan = plan_parts(b, ff, builder_fill=True)
    run_id = new_run_id()
    rd = RunDir(run_id)
    rd.root.mkdir(parents=True, exist_ok=False)
    (rd.root / "brief.json").write_bytes(data)
    run = C.RunRecord(
        run_id=run_id, created_at=now(), brief=raw, brief_sha256=briefs.sha256(data), brief_rev=1,
        engine_commit=_engine_commit(), catalog_version=catalog_version(),
        proposer=C.Proposer(kind="rules", name=PROPOSER_NAME), model=None, seeds=list(DEFAULT_SEEDS),
        packers=packers, form_factor=ff, budget_evals=inp.budget_evals, wall_limit_s=inp.wall_limit_s,
        feedback=inp.feedback, status="running", verdict="not_checked_yet", envelope=_envelope(ff, b),
        parts=plan.parts, not_checked_yet=_not_checked_yet(plan, b))
    rd.write_run(run)
    rd.append("brief.validated", C.Actor(role="system", who="validate_brief"),
              C.BriefValidatedData(ok=True, brief_id=b.id, brief_sha256=run.brief_sha256),
              wall_s=time.perf_counter() - t0,
              evidence=[C.Evidence(kind="file", ref="brief.json", sha256=run.brief_sha256)])
    rd.append("parts.chosen", RULES, C.PartsChosenData(parts=plan.choices, reason=plan.reason))
    boxes = sorted({p.name for p in plan.packed if p.shape == "idealized_box"})
    if boxes:
        rd.append("note", C.Actor(role="system", who="engine adapter"),
                  C.NoteData(text=BOX_NOTE.format(names=", ".join(boxes))), stage="parts")
    if ff == C.CUSTOM:
        rd.append("note", C.Actor(role="system", who="engine adapter"),
                  C.NoteData(text=f"The parts go in the brief's custom container, {CT.describe(CT.job_container(b))}. "
                                  "It is not a CubeSat frame, so V4 packs and checks without V3's Stage 2 frame model, "
                                  "and the CubeSat checks are listed under Not checked yet."), stage="parts")
    for text in _fit_notes(plan, ff, CT.job_container(b)):
        rd.append("note", C.Actor(role="system", who="engine adapter"), C.NoteData(text=text), stage="parts")
    specs = [dict(variant_id=f"{pk.lower()}-s{s}", packer=pk, seed=s) for pk in packers for s in DEFAULT_SEEDS]
    job = _launch(rd, run, ff, plan, specs, inp.budget_evals, inp.wall_limit_s, "pack")
    return C.StartRunOut(run_id=run_id, brief_rev=1, job_id=job.job_id, view_url=view_url(run_id))


def generate_variants(inp: C.GenerateVariantsIn) -> C.GenerateVariantsOut:
    rd = _rd(inp.run_id)
    run = rd.read_run()
    b = _brief(run)
    if (inp.form_factor == C.CUSTOM) != (run.form_factor == C.CUSTOM):
        if run.form_factor == C.CUSTOM:
            raise ServiceError("invalid_argument", f"Run {run.run_id} packs into the brief's custom container; "
                                                   "generate_variants takes form_factor 'custom' for it.", [C.CUSTOM])
        raise ServiceError("invalid_argument", f"Run {run.run_id} is a CubeSat run; form_factor 'custom' needs a brief "
                                               "with a container (start a new run with one).", ["3U", "6U", "12U"])
    if b.form_factor != "choose" and inp.form_factor != b.form_factor:
        pass   # allowed: the form_factor check then fails for these variants, which is the honest answer
    plan = plan_parts(b, inp.form_factor, builder_fill=True)
    specs = []
    for pk in dict.fromkeys(inp.packers):
        for s in range(1, inp.seeds + 1):
            base = f"{pk.lower()}-s{s}" + ("" if inp.form_factor == run.form_factor else f"-{inp.form_factor.lower()}")
            vid = _claim_variant_id(rd, (base if k == 1 else f"{base}-r{k}" for k in _count(1)))
            specs.append(dict(variant_id=vid, packer=pk, seed=s))
    used = list(dict.fromkeys([*run.packers, *inp.packers]))
    if used != list(run.packers):            # the run record lists every packer the run has used
        run = rd.update_run(packers=used)
    job = _launch(rd, run, inp.form_factor, plan, specs, inp.budget_evals, run.wall_limit_s, "pack")
    return C.GenerateVariantsOut(job_id=job.job_id, variant_ids=list(job.landed))


def propose_layout(inp: C.ProposeLayoutIn) -> C.ProposeLayoutOut:
    from t2s.builder import catalog as K
    rd = _rd(inp.run_id)
    run = rd.read_run()
    b = _brief(run)
    dup = C.duplicate_ids([pq.part_id for pq in inp.parts])
    if dup:
        raise ServiceError("invalid_argument", f"{', '.join(dup)} is listed more than once in parts; list each "
                                               "catalog part once and set its qty.")
    # The brief's slot and subsystem carry over for its own catalog ids (a radio the brief flies as payload stays
    # payload); role_for and plan_parts ignore either one when it does not fit the part's category.
    from_brief = {p.catalog_id: (p.slot, p.subsystem) for p in b.required_parts if isinstance(p, CatalogPart)}
    user_by_id = dict(user_part_ids(b))
    entries, users = [], []
    for pq in inp.parts:
        if pq.part_id in user_by_id:          # the brief's own user part, by the id start_run gave it
            users.append((pq.part_id, user_by_id[pq.part_id], pq.qty))
            continue
        c = K.by_id(pq.part_id)
        if c is None:
            raise ServiceError("unknown_part", f"{pq.part_id} is not in the Builder catalog or the brief's user parts; "
                                               "parts takes catalog ids and the brief's user part ids.",
                               list(user_by_id) or None)
        slot, sub = from_brief.get(pq.part_id, (None, None))
        if c["category"] == "structure" and run.form_factor == C.CUSTOM:
            raise ServiceError("invalid_argument", f"{pq.part_id} is a CubeSat frame, and run {run.run_id} packs into "
                                                   "the brief's custom container; leave the frame out.")
        if c["category"] == "structure":
            if not frame_fits(c, run.form_factor):
                frames = sorted(x["id"] for x in K.by_category("structure") if frame_fits(x, run.form_factor))
                raise ServiceError("invalid_argument", f"{pq.part_id} is a frame for "
                                   f"{frame_size(c) or c.get('fits') or 'another size'}, not for this run's "
                                   f"{run.form_factor}.", frames)
        elif K.dims_mm(c) is None and role_for(c["category"], slot) == "packed":
            raise ServiceError("invalid_argument", f"The catalog publishes no full size for {pq.part_id}, so V4 "
                                                   "cannot draw its shape.")
        entries.append((pq.part_id, pq.qty, slot, sub))
    brief_qty = {p.catalog_id: p.qty for p in b.required_parts if isinstance(p, CatalogPart)}
    brief_qty.update({uid: up.qty for uid, up in user_by_id.items()})
    plan = plan_parts(b, run.form_factor, entries=entries, brief_qty=brief_qty, users=users)
    if inp.poses is not None:
        ids = [p.part_id for p in plan.packed]
        seen = set()
        for p in inp.poses:
            if p.part_id not in ids:
                raise ServiceError("unknown_part", f"Pose for {p.part_id!r}, which is not a packed unit of these "
                                                   "parts.", ids)
            if p.part_id in seen:
                raise ServiceError("invalid_argument", f"{p.part_id} has two poses; give one pose per unit.", ids)
            seen.add(p.part_id)
    vid = _claim_variant_id(rd, (f"p{n}" for n in _count(1)))
    if inp.poses is None:
        spec = dict(variant_id=vid, packer="V4", seed=1)
        _launch(rd, run, run.form_factor, plan, [spec], run.budget_evals, run.wall_limit_s, "pack")
        return C.ProposeLayoutOut(variant_id=vid)
    spec = dict(variant_id=vid, packer="proposed", seed=None,
                poses=[(p.part_id, p.orient, list(p.position_mm)) for p in inp.poses])
    _launch(rd, run, run.form_factor, plan, [spec], run.budget_evals, run.wall_limit_s, "validate")
    return C.ProposeLayoutOut(variant_id=vid)


def certify_layout(inp: C.CertifyLayoutIn) -> C.CertifyLayoutOut:
    rd = _rd(inp.run_id)
    v = _variant(rd, inp.variant_id)
    if v.status in ("queued", "packing", "certifying"):
        raise ServiceError("not_ready", f"{v.variant_id} is still {v.status}; call get_run and try again when its "
                                        "certify.verdict event has landed.")
    if v.status in ("timed_out", "failed"):
        raise ServiceError("not_ready", f"{v.variant_id} {v.status.replace('_', ' ')} before it had a layout, so "
                                        "there is nothing to certify (No certified layout).")
    run = rd.read_run()
    parts = _variant_parts(rd, v.variant_id, run)
    a = E.assess(_brief(run), parts, rd.read_json(f"variants/{v.variant_id}/geometry.json"), v.form_factor,
                 run.feedback)
    return C.CertifyLayoutOut(certified=a.certified, checks_passed=a.checks_passed, checks_total=a.checks_total,
                              checks=a.checks, failures=a.failures, idealized_parts=_idealized(parts))


def compare_variants(inp: C.CompareVariantsIn) -> C.CompareVariantsOut:
    rd = _rd(inp.run_id)
    run = rd.read_run()
    return C.CompareVariantsOut(run_id=run.run_id, brief_rev=run.brief_rev, rows=_rows(rd))


def explain_check(inp: C.ExplainCheckIn) -> C.ExplainCheckOut:
    rd = _rd(inp.run_id)
    v = _variant(rd, inp.variant_id)
    if not v.checks:
        raise ServiceError("not_ready", f"{v.variant_id} has no checks yet (status {v.status}).")
    names = [c.check for c in v.checks]
    if inp.check not in names:
        raise ServiceError("unknown_check", f"{v.variant_id} has no check {inp.check!r}.", names)
    c = next(c for c in v.checks if c.check == inp.check)
    f = next((f for f in v.failures if isinstance(f, C.Failure) and f.check == inp.check), None)
    return C.ExplainCheckOut(check=c.check, passed=c.passed, applies=c.applies,
                             rule=rule_text(c.check, v.form_factor) or c.sentence,
                             sentence=c.sentence, measured=c.measured, limit=c.limit, unit=c.unit,
                             parts=(f.parts if f else c.parts), source=c.source or "V4 certifier",
                             hint=f.hint if f else None)


def get_run(inp: C.GetRunIn) -> C.GetRunOut:
    rd = _rd(inp.run_id)
    deadline = time.monotonic() + inp.wait_s
    since = inp.since_seq or 0
    while True:
        run = rd.read_run()
        last = rd.last_seq()
        if inp.wait_s <= 0 or last > since or run.status in ("done", "failed") or time.monotonic() >= deadline:
            break
        time.sleep(0.2)
    events = rd.events(inp.since_seq)
    # stored summaries stay as written; what the caller reads names layouts as the screens do ('V4 seed 1' -> 'the
    # Search layout, try 1 of 3')
    from ..names import plain_text, run_peers
    if any(" seed " in e.summary or (e.variant_id and e.summary.startswith(e.variant_id + " ")) for e in events):
        peers = run_peers(rd.run_id)
        events = [e.model_copy(update={"summary": plain_text(e.summary, peers=peers)}) for e in events]
    return C.GetRunOut(run_id=run.run_id, status=run.status, verdict=run.verdict, brief_rev=run.brief_rev,
                       best_variant_id=run.best_variant_id, events=events,
                       last_seq=events[-1].seq if events else last, view_url=view_url(run.run_id))


def get_variant(inp: C.GetVariantIn) -> C.GetVariantOut:
    """Read-only: the variant's record with its parts and envelope, so a screen or a proposer can see geometry."""
    rd = _rd(inp.run_id)
    run = rd.read_run()
    v = _variant(rd, inp.variant_id)
    return C.GetVariantOut(run_id=run.run_id, brief_rev=run.brief_rev, stale=v.brief_rev < run.brief_rev, variant=v,
                           parts=_variant_parts(rd, v.variant_id, run), envelope=_envelope(v.form_factor, _brief(run)),
                           labels=list(run.labels), hardware=hardware_of(rd, v))


def hardware_of(rd: RunDir, v: C.VariantRecord) -> list[C.Hardware]:
    """The layout's mounts and harness channel from its geometry.json (static boxes of kind bracket and harness, and
    V3's mount sentence). Screws: the fastener count the structure check recorded, else 4, on V3's assumed bolt
    pattern (gd.bolts.pattern_2d) across the mount's wall face."""
    if v.status != "done":
        return []
    try:
        g = rd.read_json(f"variants/{v.variant_id}/geometry.json")
    except (OSError, ValueError):
        return []
    import numpy as np
    from t2s.gd.bolts import pattern_2d
    statics = g.get("static_boxes") or {}
    mounts = (g.get("meta") or {}).get("mounts") or {}
    fasteners: dict[str, int] = {}
    for env in C.LaunchEnvironment.__args__:
        try:
            s = rd.read_json(f"variants/{v.variant_id}/structure-{env}.json")
        except (OSError, ValueError):
            continue
        fasteners = {m["pid"]: int(m.get("fasteners") or 0) for m in s.get("mounts") or []}
        break
    out = []
    for name, b in (statics.items() if isinstance(statics, dict) else []):
        lo, hi = np.asarray(b["lo"], float), np.asarray(b["hi"], float)
        if b.get("kind") == "harness":
            out.append(C.Hardware(id=name, kind="harness", min_mm=lo.tolist(), max_mm=hi.tolist(),
                                  how="kept free for the cables"))
        elif b.get("kind") == "bracket" and name.startswith("bracket:"):
            pid = name.split(":", 1)[1]
            axis = int(np.argmin(hi - lo))
            u, w = [k for k in range(3) if k != axis]
            n = fasteners.get(pid) or 4
            pts = pattern_2d(np.array([lo[u], lo[w]]), np.array([hi[u], hi[w]]), n)
            mid = 0.5 * (lo[axis] + hi[axis])
            screws = []
            for p in pts:
                q = [0.0, 0.0, 0.0]
                q[u], q[w], q[axis] = float(p[0]), float(p[1]), float(mid)
                screws.append(q)
            out.append(C.Hardware(id=name, kind="mount", part_id=pid, min_mm=lo.tolist(), max_mm=hi.tolist(),
                                  how=str((mounts.get(pid) or {}).get("how") or ""), screws_mm=screws,
                                  normal_axis=axis))
    from .harness import read as read_harness
    h = read_harness(rd, v.variant_id)
    for r in (h or {}).get("routes") or []:
        if not r.get("routed") or len(r.get("path_mm") or []) < 2:
            continue
        pts = np.asarray(r["path_mm"], float)
        out.append(C.Hardware(id=f"cable:{r['id']}", kind="cable", part_id=r["from"], to_part_id=r["to"],
                              min_mm=pts.min(0).tolist(), max_mm=pts.max(0).tolist(), path_mm=pts.tolist(),
                              how=f"{r.get('kind')}: {r.get('interface') or ''}, {r.get('wires')} conductors"))
    return out


STEPS_REASON = {
    "proposed": "This layout was proposed with its own poses and only checked, so no packer searched for it and "
                "there are no steps to replay.",
    "queued": "This variant is waiting for a packer, so it has no steps yet.",
    "packing": "This variant is still being packed, so its steps are not recorded yet.",
    "certifying": "This variant is being checked; its steps appear when the check is done.",
    "failed": "The pack failed before it produced a layout, so there are no steps to replay.",
    "timed_out": "The pack hit its wall-time limit before it produced a layout, so there are no steps to replay.",
    "missing": "This variant was packed before V4 recorded the packer's steps, so there are none to replay.",
}


def get_steps(inp: C.GetStepsIn) -> C.GetStepsOut | C.GetStepsViewOut:
    """Read-only: the recorded placement order and search improvements of one variant (t2s-steps/1): the whole
    record (detail full, the default), or for an agent the summary or a page of it (GetStepsViewOut)."""
    rd = _rd(inp.run_id)
    v = _variant(rd, inp.variant_id)
    packer = v.packer if v.packer in PACKED else None
    rel = f"variants/{v.variant_id}/steps.json"
    if v.packer == "proposed":
        doc = S.unavailable(STEPS_REASON["proposed"])
    elif v.status != "done":
        doc = S.unavailable(STEPS_REASON.get(v.status, STEPS_REASON["failed"]), packer, v.seed, v.budget_evals)
    elif not (rd.root / rel).is_file():
        doc = S.unavailable(STEPS_REASON["missing"], packer, v.seed, v.budget_evals)
    else:
        doc = S.plain_packers(S.reconcile(rd.read_json(rel), v))
        # a record written before the placement facts (engine.why) gets them from its own stored poses
        geo = f"variants/{v.variant_id}/geometry.json"
        if any("why" not in f for f in doc.get("placement", {}).get("frames") or []) and (rd.root / geo).is_file():
            doc = W.explain(doc, rd.read_json(geo), {p.part_id: p.name for p in _variant_parts(rd, v.variant_id)})
        doc = W.agree(doc)      # one account of the shift in how, the shift sentence and the notes, for older records too
    fields = set(C.GetStepsOut.model_fields) | {"schema"}
    full = C.GetStepsOut.model_validate({"run_id": rd.run_id, "variant_id": v.variant_id,
                                         **{k: val for k, val in doc.items() if k in fields}})
    if inp.detail == "full":
        return full
    return _steps_view(rd, v, full, inp)


def _steps_view(rd: RunDir, v: C.VariantRecord, full: C.GetStepsOut, inp: C.GetStepsIn) -> C.GetStepsViewOut:
    """get_steps for an agent (detail summary, frames or improvements): the same record, cut to what reads in one
    go. The summary keeps the order with each part's display name and why sentence; a page keeps `count` of the
    record's own frames or improvements. Nothing is recomputed; every sentence is the record's."""
    from .. import names as N
    pl, se = full.placement, full.search
    what = N.KINDS[v.packer][1] + " " if v.packer in N.KINDS else ""
    layout = N.layout_name(v.packer, v.seed, v.variant_id, N.run_peers(rd.run_id))
    first, last = (se.improvements[0], se.improvements[-1]) if se.improvements else (None, None)
    if not full.available:
        sentence = "Nothing was searched for this layout, so there is no search to sum up."
    else:
        sentence = (f"{what}It spent {se.evals_total:,.0f} evaluations (box-decode equivalents) and found "
                    f"{se.recorded} improvement{'' if se.recorded == 1 else 's'}, each a layout better than every one "
                    "tried before it. The last is this layout.")
    search = C.StepsSearchSummary(evals_total=se.evals_total, recorded=se.recorded, kept=se.kept,
                                  first=first.score if first else None, last=last.score if last else None,
                                  first_note=first.note if first else None, last_note=last.note if last else None,
                                  sentence=sentence)
    nf, ni = len(pl.frames), len(se.improvements)
    limit = next((f.why.limit_mm for f in pl.frames if f.why), None)
    base = {"run_id": full.run_id, "variant_id": full.variant_id, "available": full.available, "reason": full.reason,
            "packer": full.packer, "seed": full.seed, "budget_evals": full.budget_evals, "layout": layout,
            "view_url": view_url(rd.run_id), "is_decoder_order": pl.is_decoder_order, "how": pl.how or None,
            "rule": pl.rule, "limit_mm": limit, "shift": pl.shift.sentence if pl.shift else None, "search": search}
    call = f'get_steps with run_id "{full.run_id}", variant_id "{full.variant_id}" and'
    if not full.available:
        return C.GetStepsViewOut(detail=inp.detail, page=None if inp.detail == "summary" else
                                 C.StepsPage(start=1, end=0, total=0), more="There are no recorded steps to page "
                                 "through.", **base)
    if inp.detail == "summary":
        names = {p.part_id: p.name for p in _variant_parts(rd, v.variant_id)}
        lines = [C.StepLine(step=k, part_id=f.part_id, name=names.get(f.part_id, f.part_id),
                            sentence=f.why.sentence if f.why else f.note,
                            length_mm=f.why.length_mm if f.why else None) for k, f in enumerate(pl.frames, 1)]
        more = (f"This is the summary. For one part's pose, what it touches and its bracket, call {call} detail "
                f"\"frames\" with start set to its step ({nf} in all, up to {C.STEPS_PAGE_MAX} a page). For every "
                f"part's pose in the better layouts the search found, detail \"improvements\" ({ni} kept, "
                f"{C.STEPS_IMPROVEMENTS_PAGE_MAX} a page). The user can step through the same record at view_url "
                "while the V4 app runs on this data folder.")
        return C.GetStepsViewOut(detail="summary", steps=lines, more=more, **base)
    items = pl.frames if inp.detail == "frames" else se.improvements
    cap = C.STEPS_PAGE_MAX if inp.detail == "frames" else C.STEPS_IMPROVEMENTS_PAGE_MAX
    total, start, count = len(items), inp.start or 1, min(inp.count or cap, cap)
    if start > max(total, 1):
        raise ServiceError("invalid_argument", f"start {start} is past the last of the {total} "
                                               f"{'frames' if inp.detail == 'frames' else 'kept improvements'}.")
    got = items[start - 1:start - 1 + count]
    end = start - 1 + len(got)
    nxt = end + 1 if end < total else None
    label = "Frames" if inp.detail == "frames" else "Improvements"
    more = (f"{label} {start} to {end} of {total}. "
            + (f"For the next page, call {call} detail \"{inp.detail}\" and start {nxt}. " if nxt else "")
            + "The summary (detail \"summary\") gives the whole order in plain sentences.")
    page = C.StepsPage(start=start, end=end, total=total, next_start=nxt)
    if inp.detail == "frames":
        return C.GetStepsViewOut(detail="frames", frames=list(got), page=page, more=more, **base)
    return C.GetStepsViewOut(detail="improvements", improvements=list(got), page=page, more=more, **base)


def get_outputs(inp: C.GetOutputsIn) -> C.GetOutputsOut:
    rd = _rd(inp.run_id)
    v = _variant(rd, inp.variant_id)
    rows = v.bom or _bom(_variant_parts(rd, v.variant_id))
    rel = f"variants/{v.variant_id}/bom.json"
    if not (rd.root / rel).is_file():
        rd.write_json(rel, [r.model_dump(mode="json") for r in rows])
        rd.append("output.made", C.Actor(role="system", who="get_outputs"),
                  C.OutputMadeData(kind="bom", path=rel, rows=len(rows)), variant_id=v.variant_id)
    return C.GetOutputsOut(run_id=rd.run_id, variant_id=v.variant_id, kind=inp.kind, rows=rows)


def generate_build_log(inp: C.GenerateBuildLogIn) -> C.GenerateBuildLogOut:
    """Phase 4: write one static index.html that tells the run as a story (t2s_v4.buildlog). Writes nothing into
    the run folder, so the log never changes the run it reports on."""
    from .. import buildlog
    root = _run_folder(inp.run_id)
    run_name = root.name
    out = _buildlog_out(inp.out_dir) if inp.out_dir else paths.data_dir() / "buildlogs" / run_name
    try:
        buildlog.load_run(root)
    except (ValueError, OSError) as exc:
        raise ServiceError("invalid_argument", f"{root} is not a readable t2s-run/1 run folder "
                                               f"({type(exc).__name__}: {str(exc).splitlines()[0][:200]}).") from None
    try:
        res = buildlog.write_build_log(root, out)
    except FileExistsError as exc:
        raise ServiceError("invalid_argument", str(exc)) from None
    except OSError as exc:
        raise ServiceError("invalid_argument", f"The build log could not be written to {out} "
                                               f"({type(exc).__name__}: {str(exc).splitlines()[0][:200]}); choose "
                                               "another out_dir.") from None
    return C.GenerateBuildLogOut.model_validate(res)


def buildlog_roots() -> list[Path]:
    """The only folders a build log may be written under: <V4 data>/buildlogs/ and the repo's v4/out/."""
    return [(paths.data_dir() / "buildlogs").resolve(), (paths.REPO / "v4" / "out").resolve()]


def _buildlog_out(text: str) -> Path:
    """out_dir for generate_build_log: resolved like any caller path, then only under buildlog_roots() and never
    inside a run folder, so a log can neither change the run it reports on nor land in V3's tree or the V4 code."""
    p = _inside_allowed(text, "out_dir")
    roots = buildlog_roots()
    runs = paths.runs_dir().resolve()
    if p == runs or runs in p.parents or not any(p == r or r in p.parents for r in roots):
        raise ServiceError("invalid_argument", f"out_dir {text!r} is not allowed. A build log goes in a folder under "
                                               + " or ".join(str(r) for r in roots) + ", and never inside a run "
                                               "folder.")
    return p


def _allowed_roots() -> list[Path]:
    return [paths.REPO.resolve(), paths.data_dir().resolve()]


def _inside_allowed(text: str, what: str) -> Path:
    """A path the caller named, resolved against T2S4_CWD (the CLI's folder) or the repo root, which must stay inside
    the repo or the V4 data folder: MCP and REST callers cannot read or write elsewhere."""
    p = Path(text).expanduser()
    if not p.is_absolute():
        base = Path(os.environ["T2S4_CWD"]) if os.environ.get("T2S4_CWD") else paths.REPO
        p = base / p
    p = p.resolve()
    if not any(p == r or r in p.parents for r in _allowed_roots()):
        raise ServiceError("invalid_argument", f"{what} {text!r} is outside the repo and the V4 data folder "
                                               f"({paths.data_dir()}); choose a folder inside one of them.")
    return p


def _run_folder(run: str) -> Path:
    """A run id under the runs folder, or the path of a run folder (it holds run.json)."""
    if "/" not in run and "\\" not in run and not run.startswith("."):
        return _rd(run).root
    p = _inside_allowed(run, "run_id")
    if not (p / "run.json").is_file():
        raise ServiceError("unknown_run", f"{run!r} is not a run folder (it has no run.json).", _known_runs())
    return p


# ============================================================================================ helpers
def _count(start: int):
    n = start
    while True:
        yield n
        n += 1


def _claim_variant_id(rd: RunDir, candidates) -> str:
    """The first free id from `candidates`, claimed with an exclusive mkdir under the run lock, so two concurrent
    calls (threads or processes) can never be given the same variant folder."""
    vdir = rd.root / "variants"
    with rd.lock:
        vdir.mkdir(parents=True, exist_ok=True)
        for vid in candidates:
            try:
                rd.variant_dir(vid).mkdir()
            except FileExistsError:
                continue
            return vid
    raise ServiceError("internal", "no free variant id")   # unreachable: candidates are endless


def _variant_parts(rd: RunDir, vid: str, run: C.RunRecord | None = None) -> list[C.RunPart]:
    p = rd.variant_dir(vid) / "parts.json"
    if p.is_file():
        parts = [C.RunPart.model_validate(x) for x in rd.read_json(f"variants/{vid}/parts.json")]
        return C.check_unique_part_ids(parts)
    return (run or rd.read_run()).parts


def _idealized(parts: list[C.RunPart]) -> list[str]:
    return [p.part_id for p in parts if p.role == "packed" and p.shape == "idealized_box"]


def _bom(parts: list[C.RunPart]) -> list[C.BomRow]:
    rows: dict[str, C.BomRow] = {}
    for p in parts:
        r = rows.get(p.catalog_id)
        qty = (r.qty if r else 0) + 1
        rows[p.catalog_id] = C.BomRow(part_id=p.catalog_id, name=p.name, qty=qty, mass_kg=p.mass_kg,
                                      line_mass_kg=None if p.mass_kg is None else round(p.mass_kg * qty, 6),
                                      vendor=p.vendor, source_url=p.source_url, role=p.role,
                                      mass_source=p.mass_source)
    return list(rows.values())


def _row(v: C.VariantRecord, parts: list[C.RunPart] | None = None) -> C.CompareRow:
    m = v.metrics
    return C.CompareRow(variant_id=v.variant_id, certified=v.certified, checks_passed=v.checks_passed,
                        checks_total=v.checks_total, fill_pct=m.fill_pct if m else None,
                        mass_kg=m.mass_kg if m else None, com_offset_mm=m.com_offset_mm if m else None,
                        min_clearance_mm=m.min_clearance_mm if m else None,
                        min_clearance_exact=m.min_clearance_exact if m else False, packer=v.packer, seed=v.seed,
                        status=v.status, verdict=v.verdict, idealized_parts=_idealized(parts or []))


def _rows(rd: RunDir) -> list[C.CompareRow]:
    run = rd.read_run()
    return sorted((_row(rd.read_variant(vid), _variant_parts(rd, vid, run)) for vid in rd.variant_ids()),
                  key=C.rank_key)


def _blank(rd: RunDir, run: C.RunRecord, spec: dict, ff: str, status: str, budget: int) -> C.VariantRecord:
    return C.VariantRecord(variant_id=spec["variant_id"], run_id=rd.run_id, brief_rev=run.brief_rev,
                           packer=spec["packer"], seed=spec["seed"], form_factor=ff, status=status,
                           verdict=C.variant_verdict(status, False), certified=False, budget_evals=budget)


def _launch(rd: RunDir, run: C.RunRecord, ff: str, plan: PartsPlan, specs: list[dict], budget: int,
            wall_limit_s: float, kind: str) -> _Job:
    key, recs, files = _records(rd, ff, plan)
    with _STATE:
        job = _Job(job_id=f"job-{rd.run_id}-{len([j for j in _JOBS.values() if j.run_id == rd.run_id]) + 1}",
                   run_id=rd.run_id, variant_ids=[s["variant_id"] for s in specs])
        _JOBS[job.job_id] = job
        _ACTIVE[rd.run_id] = _ACTIVE.get(rd.run_id, 0) + 1
    for s in specs:
        rd.write_variant(_blank(rd, run, s, ff, "queued", budget))
        rd.write_json(f"variants/{s['variant_id']}/parts.json", [p.model_dump(mode="json") for p in plan.parts])
    if run.status != "running":
        rd.update_run(status="running", finished_at=None)
    container = CT.job_container(_brief(run)) if ff == C.CUSTOM else None
    jobs = [dict(kind=kind, form_factor=ff, key=key, variant_id=s["variant_id"], records=recs, files=files,
                 container=container,
                 out_dir=str(rd.variant_dir(s["variant_id"])), packer=s.get("packer"), seed=s.get("seed"),
                 budget_evals=budget, wall_limit_s=wall_limit_s, poses=s.get("poses"),
                 live_path=str(rd.variant_dir(s["variant_id"]) / LIVE_FILE)
                 if kind == "pack" and s.get("packer") in PACKED else None) for s in specs]
    th = threading.Thread(target=_run_job, args=(rd, job, jobs, specs, ff, plan, budget, wall_limit_s),
                          name=job.job_id, daemon=True)
    th.start()
    if pool.workers() == 0:          # inline mode runs in the thread; wait so callers see a finished job
        th.join()
    return job


def _run_job(rd: RunDir, job: _Job, jobs: list[dict], specs: list[dict], ff: str, plan: PartsPlan, budget: int,
             wall_limit_s: float) -> None:
    run = rd.read_run()
    inline = pool.workers() == 0
    started: set[str] = set()

    def start(s: dict) -> None:
        """The variant left the queue: status packing and a variant.started event (get_run long-polls wake)."""
        if s["variant_id"] in started:
            return
        started.add(s["variant_id"])
        rd.write_variant(_blank(rd, run, s, ff, "packing", budget))
        rd.append("variant.started", C.Actor(role="engine", who=f"{s['packer']} packer" if s["packer"] != "proposed"
                                             else "propose_layout"),
                  C.VariantStartedData(packer=s["packer"], seed=s["seed"], budget_evals=budget),
                  variant_id=s["variant_id"])

    def has_started(f, j: dict) -> bool:
        # a pack touches its live file first thing in the worker; a proposed layout has none, so the pool's own
        # running flag stands in (it can be set a moment before a worker takes the job)
        lp = j.get("live_path")
        return Path(lp).exists() if lp else f.running()
    try:
        futs, job_of = {}, {}
        for j, s in zip(jobs, specs):
            if inline:                 # the job runs inside submit(): it starts now
                start(s)
            f = pool.submit(j)
            futs[f], job_of[f] = s, j
        per_round = max(1, pool.workers())
        rounds = math.ceil(len(jobs) / per_round)
        deadline = time.monotonic() + rounds * (wall_limit_s + PARENT_GRACE_S)
        pending = set(futs)
        while pending:
            done, pending = wait(pending, timeout=max(0.0, min(START_POLL_S, deadline - time.monotonic())),
                                 return_when=FIRST_COMPLETED)
            for f in list(pending) + list(done):
                if futs[f]["variant_id"] not in started and (f in done or has_started(f, job_of[f])):
                    start(futs[f])
            if not done and time.monotonic() < deadline:
                continue
            if not done:
                for f in pending:
                    f.cancel()
                    _land(rd, run, futs[f], ff, plan, budget,
                          {"status": "timed_out", "error": "no answer from the pool worker within the wall-time "
                                                           f"limit plus {PARENT_GRACE_S:g} s"})
                    job.landed.append(futs[f]["variant_id"])
                break
            for f in done:
                s = futs[f]
                try:
                    res = f.result()
                except Exception as exc:  # noqa: BLE001 - a dead worker: recorded on the variant
                    res = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
                _land(rd, run, s, ff, plan, budget, res)
                job.landed.append(s["variant_id"])
    except Exception as exc:  # noqa: BLE001 - the job broke; say so in the run's story
        rd.append("note", SYSTEM, C.NoteData(text=f"The variant job {job.job_id} stopped early because of an "
                                                  f"internal error ({type(exc).__name__}: {exc})."), stage="pack")
        for s in specs:
            if s["variant_id"] not in job.landed:
                v = _blank(rd, run, s, ff, "failed", budget)
                rd.write_variant(v.model_copy(update={"violations": [f"internal error: {type(exc).__name__}"]}))
    finally:
        job.done.set()
        with _STATE:
            _ACTIVE[rd.run_id] = _ACTIVE.get(rd.run_id, 1) - 1
            last = _ACTIVE[rd.run_id] <= 0
        if last:
            _finish(rd)


def _land(rd: RunDir, run: C.RunRecord, spec: dict, ff: str, plan: PartsPlan, budget: int, res: dict) -> None:
    """One variant's result: variant.packed, then (when there is a layout) every check and the verdict."""
    vid = spec["variant_id"]
    status = res.get("status", "failed")
    engine = C.Actor(role="engine", who=f"{spec['packer']} packer" if spec["packer"] != "proposed" else "propose_layout")
    geometry = res.get("geometry")
    placed = len((geometry or {}).get("poses") or [])
    rd.append("variant.packed", engine, C.VariantPackedData(
        packer=spec["packer"], seed=spec["seed"], status=status if status != "done" else "done", budget_evals=budget,
        evals_used=res.get("evals_used"), setup_s=res.get("setup_s"), pack_s=res.get("pack_s"), placed=placed,
        unplaced=list((geometry or {}).get("unplaced") or [])),
        variant_id=vid, wall_s=(res.get("setup_s") or 0) + (res.get("pack_s") or 0),
        evidence=[C.Evidence(kind="variant", ref=f"variants/{vid}/variant.json")])
    if status != "done" or geometry is None:
        v = _blank(rd, run, spec, ff, status if status in ("timed_out", "failed") else "failed", budget)
        v = v.model_copy(update={"evals_used": res.get("evals_used"), "setup_s": res.get("setup_s"),
                                 "pack_s": res.get("pack_s"), "violations": [res["error"]] if res.get("error") else [],
                                 "bom": _bom(plan.parts)})
        rd.write_variant(C.VariantRecord.model_validate(v.model_dump()))
        what = "hit its wall-time limit" if status == "timed_out" else "failed"
        if "high <= 0" in (res.get("error") or "") and len(plan.packed) == 1:
            res = {**res, "error": res["error"] + "; V3's BRKGA local search needs at least two packed parts"}
        rd.append("note", SYSTEM, C.NoteData(text=f"{vid} {what} and has no layout to certify"
                                                  + (f" ({res['error']})." if res.get("error") else ".")),
                  variant_id=vid, stage="pack")
        return
    rd.write_variant(_blank(rd, run, spec, ff, "certifying", budget))
    cert, proof = geometry.pop("certificate_json", None), geometry.pop("proof_md", None)
    geometry["certificate"] = None
    rd.write_json(f"variants/{vid}/geometry.json", geometry)
    t0 = time.perf_counter()
    a = E.assess(_brief(run), plan.parts, geometry, ff, run.feedback)
    certify_s = time.perf_counter() - t0 + float(geometry.get("validate_s") or 0.0)
    if res.get("steps") is not None and spec["packer"] in PACKED:
        rd.write_json(f"variants/{vid}/steps.json", S.build(
            spec["packer"], spec["seed"], budget, res["steps"], a.placements, geometry,
            {p.part_id: p.name for p in plan.parts}))
    # Hard limit 6: a certificate and a proof exist only for a layout the one gate certified. Anything else gets a
    # failure report, never a certified-looking document.
    if a.certified and cert is not None and proof is not None:
        rd.write_json(f"variants/{vid}/certificate.json", cert)
        (rd.variant_dir(vid) / "proof.md").write_text(_proof_header(vid, a, plan.parts, _left_out_sentences(plan),
                                                                    _brief(run) if ff == C.CUSTOM else None)
                                                      + proof, encoding="utf-8")
        geometry["certificate"] = "certificate.json"
        rd.write_json(f"variants/{vid}/geometry.json", geometry)
        report_ev = [C.Evidence(kind="file", ref=f"variants/{vid}/certificate.json"),
                     C.Evidence(kind="file", ref=f"variants/{vid}/proof.md")]
    else:
        (rd.variant_dir(vid) / "failure_report.md").write_text(
            _failure_report(vid, a, plan.parts, _left_out_sentences(plan),
                            _brief(run) if ff == C.CUSTOM else None), encoding="utf-8")
        report_ev = [C.Evidence(kind="file", ref=f"variants/{vid}/failure_report.md")]
    v = C.VariantRecord(
        variant_id=vid, run_id=rd.run_id, brief_rev=run.brief_rev, packer=spec["packer"], seed=spec["seed"],
        form_factor=ff, status="done", verdict=C.variant_verdict("done", a.certified), certified=a.certified,
        checks_passed=a.checks_passed, checks_total=a.checks_total, checks=a.checks, failures=a.failures,
        metrics=a.metrics, placements=a.placements, unplaced=a.unplaced, pairs=a.pairs, levels=a.levels,
        violations=a.violations, budget_evals=budget, evals_used=res.get("evals_used"), setup_s=res.get("setup_s"),
        pack_s=res.get("pack_s"), certify_s=round(certify_s, 3), bom=_bom(plan.parts))
    rd.write_variant(v)
    for c in a.checks:
        f = next((f for f in a.failures if f.check == c.check), None)
        rd.append("check.result", CERTIFIER, C.CheckResultData(result=c, failure=f), variant_id=vid,
                  evidence=[C.Evidence(kind="check", ref=c.check)])
    rd.append("certify.verdict", CERTIFIER, C.CertifyVerdictData(
        certified=a.certified, verdict=v.verdict, checks_passed=a.checks_passed, checks_total=a.checks_total,
        failed_checks=[c.check for c in a.checks if not c.passed]), variant_id=vid, wall_s=certify_s,
        evidence=report_ev + [C.Evidence(kind="file", ref=f"variants/{vid}/geometry.json")])


def _names(parts: list[C.RunPart], ids: list[str]) -> str:
    by = {p.part_id: p.name for p in parts}
    return ", ".join(f"{by.get(i, i)} ({i})" for i in ids)


def _na_sentence(a: E.Assessment) -> str | None:
    """The checks that do not apply to this layout (measured nothing, so not counted), or None when every check
    applies."""
    na = [c.check for c in a.checks if not C.counted(c)]
    if not na:
        return None
    return (", ".join(na) + (" does" if len(na) == 1 else " do") + " not apply to this layout and "
            + ("is" if len(na) == 1 else "are") + " not counted.")


def _proof_header(vid: str, a: E.Assessment, parts: list[C.RunPart], left_out: list[str] | None = None,
                  custom: Brief | None = None) -> str:
    """V4's preface to V3's proof text: the gate's verdict, which shapes are IDEALIZED, what is not checked."""
    boxes = _idealized(parts)
    lines = [f"# V4 preface to the proof for {vid}", "",
             (f"V4's one gate (benchmarks.runner.score()) certified this layout: all {a.checks_total} checks pass. "
              f"{C.HONESTY_LABELS[0]}, {C.HONESTY_LABELS[1]}."), ""]
    if _na_sentence(a):
        lines += [_na_sentence(a), ""]
    if boxes:
        lines += [(f"{len(boxes)} packed part(s) are IDEALIZED boxes of their catalog size (simplified shape): "
                   f"{_names(parts, boxes)}. The clearances below are proved for those boxes, not for the real "
                   "parts."), ""]
    user = _user_part_sentence(parts)
    if user:
        lines += [user, ""]
    if left_out:
        lines += ["V3's Builder recommends parts this design leaves out. " + " ".join(left_out), ""]
    if custom is not None:
        rest = ", ".join(x.lower() for x in C.CUSTOM_NOT_CHECKED_YET_BASE)
        lines += [" ".join(custom_not_checked(custom)), "",
                  "This is not a CubeSat certification. It proves the geometry inside a plain box.", "",
                  f"Also Not checked yet: {rest}.", "", "---", ""]
        return "\n".join(lines)
    rest = ", ".join(x.lower() for x in C.NOT_CHECKED_YET_BASE if x != "Insertion order")
    lines += [("Insertion order is Not checked yet. Where the proof below speaks of assembly conditions, it means "
               "mounting and bracket reserves from V3's Stage 2 model, not the order in which parts go in."), "",
              f"Also Not checked yet: {rest}.", "", "---", ""]
    return "\n".join(lines)


def _failure_report(vid: str, a: E.Assessment, parts: list[C.RunPart], left_out: list[str] | None = None,
                    custom: Brief | None = None) -> str:
    """What a variant that did not pass the gate gets instead of a certificate and a proof."""
    lines = [f"# {vid} is not certified", "",
             (f"{a.checks_passed} of {a.checks_total} checks pass, decided by V4's one gate "
              "(benchmarks.runner.score()). No certificate or proof was written for this layout."
              + (" " + _na_sentence(a) if _na_sentence(a) else "")), "",
             "## Failed checks", ""]
    lines += [f"- **{c.check}** fails. {c.sentence}" for c in a.checks if not c.passed]
    boxes = _idealized(parts)
    if boxes:
        lines += ["", f"IDEALIZED boxes of catalog size (simplified shape) stand in for {_names(parts, boxes)}."]
    user = _user_part_sentence(parts)
    if user:
        lines += ["", user]
    if left_out:
        lines += ["", "V3's Builder recommends parts this design leaves out. " + " ".join(left_out)]
    if custom is not None:
        lines += ["", " ".join(custom_not_checked(custom))]
    lines += ["", f"{C.HONESTY_LABELS[0]}, {C.HONESTY_LABELS[1]}.", ""]
    return "\n".join(lines)


def _lower1(s: str) -> str:
    return s[:1].lower() + s[1:]


def _finish(rd: RunDir) -> None:
    """All of the run's jobs in this process are done: rank, set the run verdict, write the best variant's BOM."""
    run = rd.read_run()
    variants = [rd.read_variant(vid) for vid in rd.variant_ids()]
    rows = sorted((_row(v) for v in variants), key=C.rank_key)   # ranking needs no parts
    best = rows[0].variant_id if rows and rows[0].certified else None
    n_cert = sum(r.certified for r in rows)
    reason = None
    if best:
        verdict = "certified"
    else:
        verdict = "no_certified_layout"
        fails = Counter(c.check for v in variants for c in v.checks if not c.passed)
        other = Counter(v.status for v in variants if v.status != "done")
        # the checks by the names people read (contract.CHECK_LABEL), never their ids
        bits = [f"{_lower1(C.check_label(name))} ({n} of {len(variants)})" for name, n in fails.most_common(3)]
        reason = f"None of the {len(variants)} variants passed every check."
        if bits:
            reason += (" The checks that failed most often were "
                       + (", ".join(bits[:-1]) + " and " + bits[-1] if len(bits) > 1 else bits[0]) + ".")
        if other:
            reason += " " + ", ".join(f"{n} {s.replace('_', ' ')}" for s, n in other.items()) + " without a layout."
        done = [v for v in variants if v.status == "done"]
        indep = (C.FORM_FACTOR, C.CONTAINER, C.REQUIRED_PARTS, C.REQUIRED_SUBSYSTEMS, C.MAX_MASS)
        always = [n for n in indep if done and all(any(c.check == n and not c.passed for c in v.checks) for v in done)]
        notes = _fit_notes(PartsPlan(parts=run.parts, choices=[], reason=""), run.form_factor,
                           CT.job_container(_brief(run)))
        if notes:
            reason += " " + " ".join(notes)
        if always:
            names = [_lower1(C.check_label(n)) for n in always]
            reason += (" The " + (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0])
                       + (" check fails" if len(always) == 1 else " checks fail")
                       + " in every variant whatever the layout, so no layout of these parts can be certified.")
        elif not notes:
            reason += " The search found no certified layout, which is not a proof that none exists."
    wall = (now() - run.created_at).total_seconds()
    run = rd.update_run(status="done", verdict=verdict, verdict_reason=reason, best_variant_id=best,
                        finished_at=now().isoformat(), wall_s=round(wall, 2))
    # rank_key orders a tie (same verdict, checks passed and fill) by balance, then variant id: say so, never "the best"
    tied = sum(1 for r in rows[1:] if C.rank_key(r)[:C.RANK_TIE] == C.rank_key(rows[0])[:C.RANK_TIE]) if best else 0
    from ..names import name_in_run
    first = (f"{name_in_run(rd.run_id, best)} ranks first" + (f", tied on fill with {tied} other{'s' if tied != 1 else ''} (a tie goes to "
                                      "the better balanced layout)" if tied else ""))
    text = (f"Run finished in {wall:.1f} s with {n_cert} of {len(rows)} variants certified; {first}."
            if best else f"Run finished in {wall:.1f} s. No certified layout. {reason}")
    rd.append("note", SYSTEM, C.NoteData(text=text), stage="certify")
    if best:
        get_outputs(C.GetOutputsIn(run_id=rd.run_id, variant_id=best))


def job_status(job_id: str) -> dict:
    j = _JOBS.get(job_id)
    if j is None:
        raise ServiceError("invalid_argument", f"No job {job_id!r} in this process.", list(_JOBS))
    return {"job_id": j.job_id, "run_id": j.run_id, "variant_ids": j.variant_ids, "landed": list(j.landed),
            "done": j.done.is_set()}


def wait_job(job_id: str, timeout: float | None = None) -> bool:
    j = _JOBS.get(job_id)
    return True if j is None else j.done.wait(timeout)
