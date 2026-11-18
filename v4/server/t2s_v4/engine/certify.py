"""Certify: turn the certifier's report into the M checks, the failure payloads and the verdict (spec sections 2, 4).

M = benchmarks.runner.required_checks(brief) + engineering_violations + all_parts_placed. `layout_validated` is the
Stage 2 verdict V3 calls VALIDATED (ENGINEERING-CONSTRAINED): report.valid (the certificate's `certified`) and
engineering_violations empty, whose components are the coordinator's: overflow beyond the end plate, unmounted parts,
Stage2Model.feasible(meta) false, the CoM outside the CDS box (packed parts only, frame excluded, decision U7) and
"NOT ASSESSABLE" when a mass is withheld. Failure payloads are built in code from the report's pairs, statics,
static pairs and containment and from the mass properties; `violations` (free text) is kept, never parsed.

One gate: `gate()` builds benchmarks.runner's Outcome and calls benchmarks.runner.score(); `certified` is whatever
score() says. Nothing here applies a rule of its own to the verdict.

A custom container (form factor "custom", engine/container.py) is a plain box, not a CubeSat. There the checks are:
layout_validated (every part placed, no overlap, the part gap, inside the container less the wall clearance),
container (packed in the brief's container), all_parts_placed, and the brief's own limits (max_mass_kg,
com_offset_max_mm, min_clearance_mm, required parts and subsystems); engineering_violations holds only the brief's
centre-of-mass box when it gives one (container.com_box_mm). The CubeSat rules (Stage 2 frame, mounting, end plate
overflow, the CDS box) do not apply; the run lists them under Not checked yet, and no sentence here calls the layout
a CubeSat certification. The container check says which room the variant was packed for, as form_factor does for a
CubeSat; whether every part is inside it is layout_validated's containment proof.

A check that measures nothing for a layout (engineering_violations in a box whose brief gives no centre-of-mass box,
min_clearance_mm with fewer than two packed parts placed) is marked `applies: false`: shown as not applicable, never
as a pass, and left out of checks_passed / checks_total. It still reaches the gate as passed, so it cannot block.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .. import paths
from .. import contract as C

paths.ensure_import_paths()

from benchmarks.backends import base as B  # noqa: E402
from benchmarks.brief import Brief, CatalogPart  # noqa: E402
from benchmarks.runner import required_checks, score  # noqa: E402

AX = "xyz"
C_PP, C_WALL = 2.2, 1.2
MAX_FAILURES_PER_CHECK = 25
STAGE2_SOURCE = "t2s collision ladder G0-G4 and the Stage 2 model (VALIDATED, ENGINEERING-CONSTRAINED)"
CUSTOM_SOURCE = "t2s collision ladder G0-G4 in the brief's custom container (a plain box; no Stage 2 frame model)"
COM_LABEL = "centre of mass of the packed parts (frame and external hardware excluded)"
CUSTOM_COM_LABEL = "centre of mass of the packed parts (external hardware excluded)"


class _Gate:
    """The backend identity score() records; V4 has no model in the loop for the rules proposer."""
    name = "v4"
    version = "t2s_v4"
    model = "none (rules proposer)"


@dataclass
class Assessment:
    checks: list[C.CheckResult]
    failures: list
    certified: bool
    checks_passed: int
    checks_total: int
    metrics: C.VariantMetrics
    placements: list[C.Placement]
    unplaced: list[str]
    pairs: list[C.PairCheck]
    levels: dict
    violations: list[str]
    gate: dict = field(default_factory=dict)


def check_names(brief: Brief) -> list[str]:
    names = required_checks(brief)      # the Phase 1 runner now lists engineering_violations and all_parts_placed itself
    return names + [n for n in (C.ENGINEERING_VIOLATIONS, C.ALL_PARTS_PLACED) if n not in names]


def gate(brief: Brief, checks: list[C.CheckResult]) -> dict:
    """The one gate: Outcome -> benchmarks.runner.score(). Returns the scored record (its `certified` is final)."""
    outcome = B.Outcome(checks=[B.CheckResult(c.check, c.passed, c.sentence,
                                              c.measured if not isinstance(c.measured, float) else round(c.measured, 6),
                                              c.limit, applies=C.counted(c)) for c in checks],
                        iterations=1, model=_Gate.model)
    return score(brief, outcome, 0.0, _Gate())


# ============================================================================================ helpers
def _r(x, nd=3):
    return None if x is None else round(float(x), nd)


def _sep_axis(amin, amax, bmin, bmax) -> tuple[int, int]:
    """(axis, sign): the axis of largest box separation and the side b is on (+1 / -1)."""
    seps = [max(bmin[k] - amax[k], amin[k] - bmax[k]) for k in range(3)]
    k = max(range(3), key=lambda i: seps[i])
    return k, (1 if bmin[k] - amax[k] >= amin[k] - bmax[k] else -1)


def _push_out(amin, amax, bmin, bmax) -> list[float]:
    """Unit axis direction that separates overlapping box b from box a with the least travel."""
    best, d = math.inf, [0.0, 0.0, 1.0]
    for k in range(3):
        up, down = amax[k] - bmin[k], bmax[k] - amin[k]
        if up < best:
            best, d = up, [1.0 if i == k else 0.0 for i in range(3)]
        if down < best:
            best, d = down, [-1.0 if i == k else 0.0 for i in range(3)]
    return d


def _axis_hint(k: int, sign: int, mm: float) -> C.Hint:
    return C.Hint(axis=f"{'+' if sign > 0 else '-'}{AX[k]}", mm=round(max(mm, 0.0), 3))


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def fit_proof(parts: list[C.RunPart], form_factor: str, volumes: dict | None = None) -> str | None:
    """A sentence proving that no Stage 2 layout can hold the brief's own packed parts, or None. Two sound tests on
    the parts every design for the brief must pack (source "brief" or "user", never "proposed"): one part that fits the Stage 2 room in none of
    its 24 axis-aligned orientations (V3's structure.packing_fit, the frame model the packer uses), or packed volumes
    that add up to more than the room's whole volume (inside the 2 mm walls and their 1.2 mm clearance)."""
    from t2s.builder.analysis.structure import inner, packing_fit
    size = {"3U": 3, "6U": 6, "12U": 12}[form_factor]
    own = [p for p in parts if p.role == "packed" and p.source in C.BRIEF_OWN_SOURCES]
    for p in own:
        fit = packing_fit(tuple(p.dimensions_mm), size)
        if fit in ("too_big", "stage1"):
            dims = " x ".join(f"{v:g}" for v in p.dimensions_mm)
            where = "the bare envelope" if fit == "too_big" else "the Stage 2 frame room (2 mm walls, 8.5 mm corner " \
                                                                  "rails, 1.2 mm clearances)"
            return (f"{p.name} ({dims} mm) fits {where} of a {form_factor} in none of its 24 orientations, so no "
                    "layout of the brief's parts exists.")
    room = [v - 2 * C_WALL for v in inner(size)]
    room_v = room[0] * room[1] * room[2]
    vol = sum(((volumes or {}).get(p.part_id) or math.prod(p.dimensions_mm)) for p in own)
    if vol > room_v:
        return (f"The brief's packed parts take {vol / 1e3:.0f} cm3, more than the {room_v / 1e3:.0f} cm3 of the whole "
                f"{form_factor} Stage 2 room ({' x '.join(f'{v:g}' for v in room)} mm), so no layout of them exists.")
    return None


def mass_floor(parts: list[C.RunPart], form_factor: str) -> float:
    """A lower bound on the mass of any design for the brief: the brief's own parts at their published masses (an
    unpublished one counts as 0) plus its frame, or the lightest catalog frame for the size when it names none."""
    from .parts import default_frame
    own = [p for p in parts if p.source in C.BRIEF_OWN_SOURCES]
    m = sum(p.mass_kg or 0.0 for p in own)
    if not any(p.role == "frame" for p in own):
        from t2s.builder import catalog as K
        fr = default_frame(form_factor)
        m += (K.mass_kg(fr) or 0.0) if fr else 0.0
    return m


# ============================================================================================ assessment
def assess(brief: Brief, parts: list[C.RunPart], geometry: dict, form_factor: str,
           feedback: C.Feedback = "structured") -> Assessment:
    from .container import describe, job_container
    custom = form_factor == C.CUSTOM
    box = job_container(brief) if brief.container is not None else None
    if custom and box is None:
        raise ValueError("a custom-container variant needs a brief with a container")
    if custom:
        com_box = box["com_box_mm"]          # the brief's box, or None: the CDS box never applies here
        com_label, box_name = CUSTOM_COM_LABEL, "the brief's centre-of-mass box"
        c_pp, c_wall = box["part_gap_mm"], box["wall_gap_mm"]
    else:
        from t2s.core.formfactor import FORM_FACTORS
        com_box = [float(v) for v in FORM_FACTORS[form_factor]["com_box_mm"]]
        com_label, box_name = COM_LABEL, "the CDS box"
        c_pp, c_wall = C_PP, C_WALL
    C.check_unique_part_ids(parts)       # a duplicate id would let one placed unit stand for two
    names = {p.part_id: p.name for p in parts}
    packed = [p for p in parts if p.role == "packed"]
    packed_ids = {p.part_id for p in packed}
    poses = geometry.get("poses") or []
    world = geometry.get("world") or {}
    placed_ids = [pid for pid, _, _ in poses]
    unplaced = [p.part_id for p in packed if p.part_id not in world]
    # all_parts_placed counts placed records (each pose of a packed unit, once), never names
    n_placed = len({pid for pid in placed_ids if pid in packed_ids and pid in world})
    idealized = [p.part_id for p in packed if p.shape == "idealized_box"]
    static_boxes = geometry.get("static_boxes") or {}
    meta = geometry.get("meta") or {}

    def nm(pid: str) -> str:
        return names.get(pid, pid)

    # ------------------------------------------------ mass properties (packed parts only for the CoM)
    massd = geometry.get("mass") or {}
    # A part with no published mass would get a density-based mass from the mesh with no ASSUMED label, so its mass
    # properties count as withheld (NOT ASSESSABLE), as they do when the certifier returns none.
    nomass = {p.part_id for p in parts if p.mass_kg is None}
    withheld = [pid for pid in placed_ids if massd.get(pid) is None or pid in nomass]
    com = None
    if placed_ids and not withheld:
        m = sum(massd[p]["mass_kg"] for p in placed_ids)
        if m > 0:
            com = [sum(massd[p]["mass_kg"] * massd[p]["com_mm"][k] for p in placed_ids) / m for k in range(3)]
    com_off = math.sqrt(sum(c * c for c in com)) if com is not None else None

    # ------------------------------------------------ engineering violations
    eng: list[C.Failure] = []
    eng_text: list[str] = []
    overflow = float(meta.get("overflow_mm") or 0.0)
    if overflow > 0:
        top = max(world, key=lambda p: world[p][1][2]) if world else None
        eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=[top] if top else [], measured=_r(overflow),
                             limit=0.0, unit="mm", hint=C.Hint(axis="-z", mm=round(overflow, 3))))
        eng_text.append(f"The layout reaches {overflow:.1f} mm past the usable length (beyond the end plate).")
    mounts = meta.get("mounts") or {}
    for pid in meta.get("unmounted") or []:
        how = (mounts.get(pid) or {}).get("how") or "no bracket reaches the frame"
        eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=[pid], measured=how, limit="mounted",
                             unit="status"))
        from .why import plain_axes
        eng_text.append(f"{nm(pid)} cannot be mounted ({plain_axes(how)}).")
    if poses and not geometry.get("feasible", True) and overflow <= 0 and not meta.get("unmounted"):
        eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=[], measured="infeasible", limit="feasible",
                             unit="status"))
        eng_text.append("The Stage 2 model marks this layout infeasible.")
    if com_box is None:
        pass                                  # a custom container without a brief box: no centre-of-mass box rule
    elif withheld:
        eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=withheld, measured="NOT ASSESSABLE",
                             limit="assessable", unit="status"))
        eng_text.append("COM box NOT ASSESSABLE because mass properties are withheld for "
                        + ", ".join(nm(p) for p in withheld) + ".")
    elif not placed_ids:
        eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=[p.part_id for p in packed],
                             measured="NOT ASSESSABLE", limit="assessable", unit="status"))
        eng_text.append("COM box NOT ASSESSABLE because no packed part is placed.")
    elif com is not None:
        excess = [abs(com[k]) - com_box[k] for k in range(3)]
        k = max(range(3), key=lambda i: excess[i])
        if excess[k] > 1e-9:
            eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=placed_ids, measured=_r(abs(com[k]), 2),
                                 limit=com_box[k], unit="mm",
                                 hint=C.Hint(axis=f"{'-' if com[k] > 0 else '+'}{AX[k]}", mm=round(excess[k], 2))))
            eng_text.append(f"The {com_label} sits {abs(com[k]):.1f} mm off centre along {AX[k]}, outside "
                            f"{box_name} of plus or minus {com_box[k]:g} mm.")

    # ------------------------------------------------ geometry failures (layout_validated)
    geo: list[C.Failure] = []
    for p in geometry.get("pairs") or []:
        if p["ok"]:
            continue
        a, b = p["a"], p["b"]
        hint = None
        if p["level"] == "OVERLAP":
            d = (geometry.get("overlap_dirs") or {}).get(f"{a}|{b}")
            hint = C.Hint(direction=[round(v, 4) for v in d]) if d else None
        elif p["level"] != "INDETERMINATE" and a in world and b in world:
            k, s = _sep_axis(*world[a], *world[b])
            hint = _axis_hint(k, s, p["required_mm"] - p["gap_lb_mm"])
        geo.append(C.Failure(check=C.LAYOUT_VALIDATED, parts=[a, b], measured=_r(p["gap_lb_mm"]),
                             limit=_r(p["required_mm"]), unit="mm", level=p["level"], hint=hint))
    for p in geometry.get("statics") or []:
        if p["ok"]:
            continue
        part, st = p["a"], p["b"]
        hint = None
        sb = static_boxes.get(st)
        if sb and part in world:
            if p["gap_lb_mm"] < 0:
                hint = C.Hint(direction=_push_out(sb["lo"], sb["hi"], *world[part]))
            else:
                k, s = _sep_axis(sb["lo"], sb["hi"], *world[part])
                hint = _axis_hint(k, s, p["required_mm"] - p["gap_lb_mm"])
        lvl = p["level"] if p["level"] in ("G0", "G1", "G2", "G3", "G4", "OVERLAP", "INDETERMINATE") else None
        geo.append(C.Failure(check=C.LAYOUT_VALIDATED, parts=[st, part], measured=_r(p["gap_lb_mm"]),
                             limit=_r(p["required_mm"]), unit="mm", level=lvl, hint=hint))
    for p in geometry.get("static_pairs") or []:
        if not p["ok"]:
            geo.append(C.Failure(check=C.LAYOUT_VALIDATED, parts=[p["a"], p["b"]], measured=_r(p["gap_lb_mm"]),
                                 limit=_r(p["required_mm"]), unit="mm"))
    for c in geometry.get("containment") or []:
        if c["ok"]:
            continue
        lo, hi = c["margin_lo_mm"], c["margin_hi_mm"]
        k_lo = min(range(3), key=lambda i: lo[i])
        k_hi = min(range(3), key=lambda i: hi[i])
        if lo[k_lo] <= hi[k_hi]:
            k, s, m = k_lo, +1, lo[k_lo]
        else:
            k, s, m = k_hi, -1, hi[k_hi]
        geo.append(C.Failure(check=C.LAYOUT_VALIDATED, parts=[c["part"]], measured=_r(m + c_wall), limit=c_wall,
                             unit="mm", hint=_axis_hint(k, s, -m)))
    if unplaced:
        geo.append(C.Failure(check=C.LAYOUT_VALIDATED, parts=unplaced, measured=len(placed_ids), limit=len(packed),
                             unit="parts"))

    checks: list[C.CheckResult] = []
    failures: list[C.Failure] = []

    # layout_validated
    valid = bool(geometry.get("valid")) and bool(poses)
    lv_ok = valid and not eng and not unplaced and n_placed == len(packed)
    lv_fail = geo + [f.model_copy(update={"check": C.LAYOUT_VALIDATED}) for f in eng]
    status = "VALIDATED" if lv_ok else ("INFEASIBLE" if valid and not unplaced else "REJECTED")
    if lv_ok and custom:
        s = (f"The certifier proved every part at least {c_pp:g} mm from every other part and at least {c_wall:g} mm "
             f"from the inside faces of the custom container ({describe(box)}). It is a plain box, so no CubeSat "
             "frame rules apply.")
    elif lv_ok:
        s = ("The certifier proved every part at least 2.2 mm from every other part and at least 1.2 mm from the "
             "walls, rails and harness channel, with no engineering violation.")
    if lv_ok:
        if idealized and len(idealized) == len(packed):
            s += (" Every packed part is an IDEALIZED box of its catalog size (simplified shape), so the gaps are "
                  "proved for the boxes, not the real shapes.")
        elif idealized:
            s += (" " + ", ".join(nm(p) for p in idealized) + (" is an IDEALIZED box" if len(idealized) == 1 else
                                                              " are IDEALIZED boxes")
                  + " of catalog size (simplified shape), so for them the gaps are proved for the box, not the real "
                    "shape.")
    elif not poses:
        s = "The packer placed no part, so there is no layout to validate."
    else:
        # measured keeps V3's status word for tools; the sentence people read says what was found
        s = f"The certifier found {_plural(len(lv_fail), 'problem')} with this layout. " + \
            (_describe(geo[0], nm) if geo else eng_text[0])
    checks.append(C.CheckResult(check=C.LAYOUT_VALIDATED, passed=lv_ok, sentence=s, measured=status,
                                limit="VALIDATED", unit="status",
                                parts=sorted({p for f in lv_fail for p in f.parts if p in names}),
                                source=CUSTOM_SOURCE if custom else STAGE2_SOURCE))
    failures += lv_fail[:MAX_FAILURES_PER_CHECK]

    # form_factor
    if brief.form_factor != "choose":
        ok = form_factor == brief.form_factor
        checks.append(C.CheckResult(check=C.FORM_FACTOR, passed=ok, measured=form_factor, limit=brief.form_factor,
                                    unit="size", source="brief form_factor",
                                    sentence=(f"The layout is packed in the {form_factor} envelope the brief asks for."
                                              if ok else f"The layout is packed in a {form_factor} envelope, but the "
                                              f"brief asks for {brief.form_factor}.")))
        if not ok:
            failures.append(C.Failure(check=C.FORM_FACTOR, measured=form_factor, limit=brief.form_factor,
                                      unit="size"))

    # container: which room this variant was packed for (the brief's plain box, not a CubeSat frame), as form_factor
    # is for a CubeSat. It does not measure containment: layout_validated proves every part inside the box.
    if box is not None:
        want = f"custom {' x '.join(f'{v:g}' for v in box['inner_mm'])} mm"
        ok = custom
        checks.append(C.CheckResult(
            check=C.CONTAINER, passed=ok, measured=want if ok else form_factor, limit=want, unit="container",
            source="brief container",
            sentence=(f"The layout is packed for the brief's custom container, {describe(box)}. It is a generic "
                      "container, not a CubeSat frame, so no CubeSat check applies to it. Whether every part sits "
                      "inside it is the layout_validated check." if ok else
                      f"The layout is packed in a {form_factor} CubeSat envelope, but the brief gives a custom "
                      f"container ({describe(box)}).")))
        if not ok:
            failures.append(C.Failure(check=C.CONTAINER, measured=form_factor, limit=want, unit="container"))

    # required_parts
    from .parts import user_part_ids
    # (id, qty): catalog parts by catalog id, user parts by user_part_ids() (library parts never reach here)
    req = [(p.catalog_id, p.qty) for p in brief.required_parts if isinstance(p, CatalogPart)]
    req += [(uid, up.qty) for uid, up in user_part_ids(brief)]
    if brief.required_parts:
        have = {}
        for p in {p.part_id: p for p in parts}.values():       # distinct units, never a name counted twice
            have[p.catalog_id] = have.get(p.catalog_id, 0) + 1
        missing = [cid for cid, q in req if have.get(cid, 0) < q]
        n_req = sum(q for _, q in req)
        n_have = sum(min(have.get(cid, 0), q) for cid, q in req)
        ok = not missing
        checks.append(C.CheckResult(
            check=C.REQUIRED_PARTS, passed=ok, measured=n_have, limit=n_req, unit="parts",
            parts=missing, source="brief required_parts",
            sentence=((f"All {n_req} required units are in the design, in the asked quantities." if n_req != 1 else
                       "The required unit is in the design.") if ok else
                      f"{n_have} of {n_req} required units are in the design. Missing "
                      + ", ".join(missing) + ".")))
        if not ok:
            failures.append(C.Failure(check=C.REQUIRED_PARTS, parts=missing, measured=n_have, limit=n_req,
                                      unit="parts"))

    # required_subsystems
    subs = list(brief.constraints.required_subsystems)
    if subs:
        present = {p.subsystem for p in parts}
        missing = [s_ for s_ in subs if s_ not in present]
        ok = not missing
        have_txt = ", ".join(s_ for s_ in subs if s_ in present) or "none"
        checks.append(C.CheckResult(
            check=C.REQUIRED_SUBSYSTEMS, passed=ok, measured=have_txt, limit=", ".join(subs), unit="subsystems",
            source="brief constraints.required_subsystems",
            sentence=("Every required subsystem (" + ", ".join(subs) + ") has a part." if ok else
                      "The design has no part for " + ", ".join(missing) + ", which the brief requires.")))
        if not ok:
            failures.append(C.Failure(check=C.REQUIRED_SUBSYSTEMS, measured=have_txt, limit=", ".join(subs),
                                      unit="subsystems"))

    # mass (packed + external + frame, catalog masses)
    def msum(role):
        return sum(p.mass_kg or 0.0 for p in parts if p.role == role)
    m_packed, m_ext, m_frame = msum("packed"), msum("external"), msum("frame")
    m_total = m_packed + m_ext + m_frame
    lim = brief.constraints.max_mass_kg
    if lim is not None:
        nomass = [p.part_id for p in parts if p.mass_kg is None]
        if nomass:
            checks.append(C.CheckResult(
                check=C.MAX_MASS, passed=False, measured=None, limit=lim, unit="kg", parts=nomass,
                source="brief constraints.max_mass_kg; catalog masses",
                sentence="The total mass cannot be computed because the catalog publishes no mass for "
                         + ", ".join(dict.fromkeys(nm(p) for p in nomass)) + "."))
            failures.append(C.Failure(check=C.MAX_MASS, parts=nomass, measured="not published", limit=lim,
                                      unit="kg"))
        else:
            ok = m_total <= lim + 1e-9
            heavy = [p.part_id for p in sorted(parts, key=lambda p: -(p.mass_kg or 0))][:3]
            if custom:
                src = ("brief constraints.max_mass_kg; packed parts + external hardware, catalog masses (the "
                       "container's own mass is not counted)")
                sen = (f"Total mass is {m_total:.3f} kg ({m_packed:.3f} kg packed, {m_ext:.3f} kg external) against a "
                       f"{lim:g} kg limit. The container's own mass is not counted.")
            else:
                src = "brief constraints.max_mass_kg; packed parts + external hardware + frame, catalog masses"
                sen = (f"Total mass is {m_total:.3f} kg ({m_packed:.3f} kg packed, {m_ext:.3f} kg external, "
                       f"{m_frame:.3f} kg frame) against a {lim:g} kg limit.")
            checks.append(C.CheckResult(
                check=C.MAX_MASS, passed=ok, measured=round(m_total, 4), limit=lim, unit="kg",
                parts=[] if ok else heavy, source=src, sentence=sen))
            if not ok:
                failures.append(C.Failure(check=C.MAX_MASS, parts=heavy, measured=round(m_total, 4), limit=lim,
                                          unit="kg"))

    # com_offset_max_mm (packed parts only)
    lim = brief.constraints.com_offset_max_mm
    if lim is not None:
        src = f"brief constraints.com_offset_max_mm; {com_label}"
        if com_off is None:
            why = ("mass properties are withheld for " + ", ".join(nm(p) for p in withheld)) if withheld else \
                "no packed part is placed"
            checks.append(C.CheckResult(check=C.COM_OFFSET, passed=False, measured=None, limit=lim, unit="mm",
                                        source=src, sentence=f"The centre of mass cannot be computed because {why}."))
            failures.append(C.Failure(check=C.COM_OFFSET, parts=withheld, measured="NOT ASSESSABLE", limit=lim,
                                      unit="mm"))
        else:
            ok = com_off <= lim + 1e-9
            checks.append(C.CheckResult(
                check=C.COM_OFFSET, passed=ok, measured=round(com_off, 2), limit=lim, unit="mm",
                parts=[] if ok else placed_ids, source=src,
                sentence=f"The {com_label} is {com_off:.1f} mm from the "
                         f"{'container' if custom else 'envelope'} centre, and the brief allows {lim:g} mm."))
            if not ok:
                k = max(range(3), key=lambda i: abs(com[i]))
                rest = sum(com[i] ** 2 for i in range(3) if i != k)
                need = abs(com[k]) - math.sqrt(max(lim ** 2 - rest, 0.0))
                failures.append(C.Failure(check=C.COM_OFFSET, parts=placed_ids, measured=round(com_off, 2), limit=lim,
                                          unit="mm", hint=C.Hint(axis=f"{'-' if com[k] > 0 else '+'}{AX[k]}",
                                                                 mm=round(max(need, 0.0), 2))))

    # min clearance between packed parts
    pairs = geometry.get("pairs") or []
    worst = min(pairs, key=lambda p: p["gap_lb_mm"]) if pairs else None
    lim = brief.constraints.min_clearance_mm
    if lim is not None:
        src = "brief constraints.min_clearance_mm; certified lower bound unless settled at G4"
        if worst is None:
            msg = ("Only one packed part is placed, so there is no gap between parts to check." if len(poses) == 1
                   else "No packed part is placed, so there is no gap between parts to check.")
            checks.append(C.CheckResult(check=C.MIN_CLEARANCE, passed=True, measured=None, limit=lim, unit="mm",
                                        source=src, sentence=msg, applies=False))
        else:
            g = worst["gap_lb_mm"]
            ok = g >= lim - 1e-9
            exact = worst["level"] == "G4"
            gap_txt = (f"exactly {g:.3f} mm" if exact else f"at least {g:.3f} mm") if g >= 0 else "an overlap"
            checks.append(C.CheckResult(
                check=C.MIN_CLEARANCE, passed=ok, measured=_r(g), limit=lim, unit="mm",
                parts=[worst["a"], worst["b"]], level=worst["level"], source=src,
                sentence=f"The smallest gap between packed parts is {gap_txt}, between {nm(worst['a'])} and "
                         f"{nm(worst['b'])}, and the brief asks for {lim:g} mm."))
            if not ok:
                if worst["level"] == "OVERLAP":
                    d = (geometry.get("overlap_dirs") or {}).get(f"{worst['a']}|{worst['b']}")
                    hint = C.Hint(direction=d) if d else None
                else:
                    k, s_ = _sep_axis(*world[worst["a"]], *world[worst["b"]])
                    hint = _axis_hint(k, s_, lim - g)
                failures.append(C.Failure(check=C.MIN_CLEARANCE, parts=[worst["a"], worst["b"]], measured=_r(g),
                                          limit=lim, unit="mm", level=worst["level"], hint=hint))

    # engineering_violations
    if custom:
        eng_src = ("the brief's centre-of-mass box (container.com_box_mm) on the packed parts; the CubeSat rules "
                   "(end plate overflow, mounting, the CDS box) do not apply to a custom container")
        eng_ok = (f"No engineering violation. The {com_label} is inside the brief's centre-of-mass box of plus or "
                  f"minus {' x '.join(f'{v:g}' for v in com_box)} mm. The CubeSat rules (end plate, mounting, CDS "
                  "box) do not apply to a custom container." if com_box is not None else
                  "A custom container has no CubeSat frame, mounting or CDS centre-of-mass rules, and the brief "
                  "gives no centre-of-mass box, so this check has nothing to measure. Only the geometry and the "
                  "brief's own limits are checked.")
    else:
        eng_src = "Stage 2 model (overflow, mounting, feasibility) and the CDS Rev 14.1 COM box on the packed parts"
        eng_ok = ("No engineering violation. Nothing reaches past the end plate, every placed part is mounted, and "
                  f"the {COM_LABEL} is inside the CDS box.")
    if custom and com_box is None and not eng:      # nothing to measure: not applicable, never a pass
        checks.append(C.CheckResult(check=C.ENGINEERING_VIOLATIONS, passed=True, source=eng_src, sentence=eng_ok,
                                    applies=False))
    else:
        checks.append(C.CheckResult(
            check=C.ENGINEERING_VIOLATIONS, passed=not eng, measured=len(eng), limit=0, unit="violations",
            parts=sorted({p for f in eng for p in f.parts if p in names}), source=eng_src,
            sentence=(eng_ok if not eng else f"{_plural(len(eng), 'engineering violation')}. "
                      + " ".join(eng_text[:3]))))
    failures += eng

    # all_parts_placed (from the placed records, not from part names)
    ok = not unplaced and n_placed == len(packed)
    checks.append(C.CheckResult(
        check=C.ALL_PARTS_PLACED, passed=ok, measured=n_placed, limit=len(packed), unit="parts",
        parts=unplaced, source="packer result",
        sentence=((f"All {len(packed)} packed units are placed." if len(packed) != 1 else "The packed unit is placed.")
                  if ok else
                  f"{n_placed} of {len(packed)} packed units are placed."
                  + (" The packer could not place " + ", ".join(nm(p) for p in unplaced) + "." if unplaced else ""))))
    if not ok:
        failures.append(C.Failure(check=C.ALL_PARTS_PLACED, parts=unplaced, measured=n_placed,
                                  limit=len(packed), unit="parts"))

    # Which failures are a "no" for the brief (they hold for every layout of the brief's own parts) and which are a
    # "not found" (they depend on the layout the search found, or on parts the proposer chose).
    if custom:
        from .container import fit_proof as container_fit_proof
        own = [p for p in parts if p.role == "packed" and p.source in C.BRIEF_OWN_SOURCES]
        proof = container_fit_proof(own, box, geometry.get("volume_mm3") or {})
    else:
        proof = fit_proof(parts, form_factor, geometry.get("volume_mm3") or {})
    lim = brief.constraints.max_mass_kg
    floor = mass_floor(parts, form_factor) if lim is not None else None
    marked = []
    for c in checks:
        if c.passed:
            marked.append(c)
            continue
        if c.check in (C.LAYOUT_VALIDATED, C.ALL_PARTS_PLACED):
            concl = proof is not None
        elif c.check in (C.FORM_FACTOR, C.CONTAINER):
            concl = True
        elif c.check == C.MAX_MASS:
            concl = c.measured is not None and floor is not None and floor > lim + 1e-9
        else:   # engineering_violations, com_offset_max_mm, min_clearance_mm, required_parts, required_subsystems
            concl = False
        upd = {"conclusive": concl}
        if proof and c.check in (C.LAYOUT_VALIDATED, C.ALL_PARTS_PLACED):
            upd["sentence"] = c.sentence + " " + proof
        if c.check == C.MAX_MASS and concl:
            upd["sentence"] = c.sentence + (f" The brief's own parts{'' if custom else ' and the lightest frame'} "
                                            f"already weigh at least {floor:.3f} kg, so every design for this brief "
                                            "is over the limit.")
        marked.append(c.model_copy(update=upd))
    checks = marked

    want = check_names(brief)
    checks.sort(key=lambda c: want.index(c.check))
    rec = gate(brief, checks)
    certified = bool(rec["certified"])

    # metrics
    vol = geometry.get("volume_mm3") or {}
    fill = 0.0
    eb = geometry.get("envelope_bounds") or {}
    if world and eb.get("lo") and eb.get("hi"):
        # the usable envelope: the box every packed part must stay inside (the Stage 2 room), not the placed parts'
        # own bounding box, so a layout that placed one part of three never reads as full
        usable = math.prod(h - lo_ for lo_, h in zip(eb["lo"], eb["hi"]))
        fill = 100.0 * sum(vol.get(p) or 0.0 for p in world) / usable if usable > 0 else 0.0
    metrics = C.VariantMetrics(
        fill_pct=round(min(fill, 100.0), 1), mass_kg=round(m_packed, 4) + round(m_ext, 4) + round(m_frame, 4),
        mass_packed_kg=round(m_packed, 4), mass_external_kg=round(m_ext, 4), mass_frame_kg=round(m_frame, 4),
        mass_limit_kg=brief.constraints.max_mass_kg, com_mm=[round(c, 3) for c in com] if com else None,
        com_offset_mm=_r(com_off, 2), min_clearance_mm=_r(worst["gap_lb_mm"]) if worst else None,
        min_clearance_exact=bool(worst and worst["level"] == "G4"),
        min_clearance_pair=[worst["a"], worst["b"]] if worst else None, overflow_mm=round(overflow, 3))
    placements = placements_from(poses, world)
    pchecks = [C.PairCheck(a=p["a"], b=p["b"], level=p["level"], gap_lb_mm=round(p["gap_lb_mm"], 4),
                           required_mm=p["required_mm"], ok=p["ok"])
               for p in (geometry.get("pairs") or []) + (geometry.get("statics") or [])
               if p["level"] in ("G0", "G1", "G2", "G3", "G4", "OVERLAP", "INDETERMINATE")]
    levels = {k: int(v) for k, v in (geometry.get("levels") or {}).items() if v}
    violations = list(geometry.get("violations") or []) + eng_text

    if feedback == "plain":
        failed = [c for c in checks if not c.passed]
        failures = [C.PlainFailure(check=c.check, sentence=c.sentence) for c in failed]
        checks = [C.CheckResult(check=c.check, passed=c.passed, sentence=c.sentence, applies=c.applies)
                  for c in checks]
    passed, total = C.count_checks(checks)
    return Assessment(checks=checks, failures=failures, certified=certified, checks_passed=passed,
                      checks_total=total, metrics=metrics, placements=placements, unplaced=unplaced,
                      pairs=pchecks, levels=levels, violations=violations, gate=rec)


def placements_from(poses: list, world: dict) -> list[C.Placement]:
    """The worker's pose rows [part_id, orient, position] and world boxes as contract placements, in pose order.
    Variant placements and every recorded step (engine.steps) go through this one function, so a step frame and the
    final layout use the same frame of reference, units (mm) and rounding."""
    return [C.Placement(part_id=pid, orient=int(o), position_mm=[round(v, 4) for v in t],
                        world_min_mm=[round(v, 4) for v in world[pid][0]],
                        world_max_mm=[round(v, 4) for v in world[pid][1]]) for pid, o, t in poses]


def _describe(f: C.Failure, nm) -> str:
    """One plain sentence for the first problem."""
    if f.unit == "parts" and f.check == C.LAYOUT_VALIDATED:
        return f"The packer could not place {', '.join(nm(p) for p in f.parts)}."
    if f.level == "OVERLAP":
        return f"{nm(f.parts[0])} and {nm(f.parts[-1])} overlap."
    if f.unit == "mm" and len(f.parts) == 2 and isinstance(f.measured, (int, float)):
        return (f"{nm(f.parts[0])} and {nm(f.parts[1])} are at least {f.measured:g} mm apart where {f.limit:g} mm "
                "is needed.")
    if f.unit == "mm" and len(f.parts) == 1 and isinstance(f.measured, (int, float)) and f.hint and f.hint.axis:
        return f"{nm(f.parts[0])} sits {f.measured:g} mm from a wall where {f.limit:g} mm is needed."
    return f"{', '.join(nm(p) for p in f.parts)} fails {f.check}."
