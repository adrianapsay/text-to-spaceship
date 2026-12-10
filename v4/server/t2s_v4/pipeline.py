"""The team's pipeline for one run (get_pipeline): prompt, requirements, subsystems, layout, verification, build.

Agreed at the team meeting of 2026-11-16 (docs/agent/live/PIPELINE-BRIEF.md). Each stage says what it was given, what
passed, what failed, what has no data to decide (not proven) and what nothing checks yet, with the source of every
number. Nothing here certifies anything: the layout gate stays the certifier's, and a design is never called verified
while any stage fails or skips a check.

Where the numbers come from:
- Prompt and requirements: the brief, and V3's Builder intake (its reading of the mission and its documented defaults,
  marked ASSUMED).
- Subsystems and most of verification: V3's Builder analysis (`engine.analyse`, the same code the Builder screen runs)
  on exactly the run's catalog parts. Every Builder slot the run has no part for is set to "removed", so the analysis
  describes what V4 packs, not what the Builder would add.
- Fit and mass: the certifier's checks on the layout. Inertia: computed here from the layout (each part a uniform box,
  the frame a thin shell), with a uniform-box hand check beside it.
A custom container is not a satellite: the orbit, power, link and thermal checks do not apply to it.
"""
from __future__ import annotations

import json
import re
import threading
from collections import Counter

import numpy as np

from . import contract as C
from . import names, paths, verifiers

paths.ensure_import_paths()

from benchmarks.brief import Brief, CatalogPart  # noqa: E402

CUBESAT_U = {"3U": 3, "6U": 6, "12U": 12}
DISCLAIMER = ("A conceptual design from published data and simplified physics, not flight-qualified. The pipeline "
              "reports what each check found; a stage that fails or is not checked yet means the design is not "
              "verified, whatever the layout's certificate says.")
BUILDER = "V3's Builder analysis"

# ------------------------------------------------------------------------------------------ where things go
# Builder check rule -> (stage, group). Subsystems asks whether the chosen parts meet the mission and work together;
# verification asks whether the whole satellite holds up (power, link, heat, mass, orbit).
CHECK_PLACE = {
    "bands": ("subsystems", "payload"), "gsd": ("subsystems", "payload"), "aperture": ("subsystems", "payload"),
    "revisit": ("subsystems", "payload"),
    "adcs_knowledge": ("subsystems", "attitude"), "adcs_pointing": ("subsystems", "attitude"),
    "adcs_momentum": ("subsystems", "attitude"),
    "voltage": ("subsystems", "interfaces"), "data_interface": ("subsystems", "interfaces"),
    "image_path": ("subsystems", "interfaces"), "gnss_limits": ("subsystems", "interfaces"),
    "eps_input": ("subsystems", "interfaces"), "mechanical": ("subsystems", "interfaces"),
    "clearance": ("subsystems", "interfaces"),
    "power": ("verification", "power"), "battery": ("verification", "power"),
    "data": ("verification", "link"),
    "thermal": ("verification", "thermal"),
    "mass": ("verification", "mass_balance"), "volume": ("verification", "mass_balance"),
    "lifetime": ("verification", "orbit"), "disposal": ("verification", "orbit"),
}
# Builder calculation id prefix (or full id) -> (stage, group)
CALC_PLACE = {
    "orbit.lifetime": ("verification", "orbit"), "orbit.disposal": ("verification", "orbit"),
    "orbit.": ("requirements", "orbit"), "imaging.": ("subsystems", "payload"), "adcs.": ("subsystems", "attitude"),
    "power.": ("verification", "power"), "comms.": ("verification", "link"), "budget.data": ("verification", "link"),
    "thermal.": ("verification", "thermal"), "structure.": ("verification", "mass_balance"),
    "budget.mass": ("verification", "mass_balance"), "propulsion.": ("verification", "orbit"),
    "budget.cost": ("build", "buy"),
}
# A Builder check that judges one calculation: the two become one row (the calculation's value and equation, the
# check's title and verdict), so a problem is counted once.
CHECK_CALC = {
    "bands": "imaging.bands", "gsd": "imaging.camera_gsd", "aperture": "imaging.aperture_fit",
    "adcs_knowledge": "adcs.knowledge", "adcs_pointing": "adcs.pointing", "adcs_momentum": "adcs.momentum",
    "power": "power.margin", "battery": "power.battery", "data": "budget.data", "mass": "structure.mass",
    "volume": "structure.volume", "lifetime": "orbit.lifetime", "disposal": "orbit.disposal",
}
DROP_CALCS = {"budget.mass"}          # the same number as structure.mass
GROUP_TITLES = {
    ("requirements", "brief"): "From the brief",
    ("requirements", "mission"): "The mission, as the Builder reads it",
    ("requirements", "orbit"): "Orbit",
    ("subsystems", "parts"): "Chosen parts",
    ("subsystems", "payload"): "Payload against the mission",
    ("subsystems", "attitude"): "Attitude control",
    ("subsystems", "interfaces"): "Parts working together",
    ("layout", "packing"): "Packing",
    ("layout", "not_modelled"): "What the layout does not model",
    ("layout", "limits"): "What limits the layout",
    ("subsystems", "frame_fit"): "Size against the frame",
    ("verification", "fit"): "Fit",
    ("verification", "mass_balance"): "Mass and balance",
    ("verification", "power"): "Power",
    ("verification", "link"): "Link",
    ("verification", "thermal"): "Thermal",
    ("verification", "orbit"): "Orbit and lifetime",
    ("verification", "structure"): "Structure and vibration",
    ("verification", "harness"): "Cables",
    ("verification", "radiation"): "Radiation",
    ("build", "buy"): "What to buy",
    ("build", "make"): "What to make",
    ("build", "assemble"): "How to assemble and run",
}
GROUP_ORDER = {s: [g for (st, g) in GROUP_TITLES if st == s] for s in C.STAGE_KEYS}
CERT_GROUP = {"max_mass_kg": "mass_balance", "com_offset_max_mm": "mass_balance"}   # the rest of the certifier: fit
# The run's own "not checked yet" lines that the pipeline now covers elsewhere (so they are not repeated).
COVERED_ELSEWHERE = {"Launch loads and vibration", "Thermal", "Power over an orbit", "Pointing"}
SUB_LABEL = {"payload": "Payload", "adcs": "Attitude control", "power": "Power", "comms": "Communications",
             "obc": "Computer", "gnss": "Navigation (GNSS)", "propulsion": "Propulsion", "structure": "Structure",
             "thermal": "Thermal", "other": "Other"}

CATEGORY_WORD = {"obc": "computer", "adcs_unit": "attitude control unit", "reaction_wheel": "reaction wheel",
                 "eps": "power board", "solar_panel": "solar panel", "star_tracker": "star tracker",
                 "sun_sensor": "sun sensor", "gnss": "GNSS receiver"}
_RANK = {"fail": 5, "unproven": 4, "not_checked": 3, "pass": 2, "given": 1, "not_applicable": 0}
_BUILDER_STATUS = {"compatible": "pass", "incompatible": "fail", "unknown": "unproven", "assumptions": "pass"}


def _metrics(v: C.VariantRecord | None) -> dict:
    m = getattr(v, "metrics", None)
    if m is None:
        return {}
    return m.model_dump() if hasattr(m, "model_dump") else dict(m)


def worst(statuses) -> str:
    s = [x for x in statuses if x]
    return max(s, key=lambda x: _RANK[x]) if s else "given"


# ------------------------------------------------------------------------------------------ the Builder analysis
_CACHE: dict[tuple, tuple[dict, dict, list[str]] | None] = {}
_LOCK = threading.Lock()


def _parts_key(run: C.RunRecord) -> tuple:
    return tuple(sorted((p.catalog_id or p.part_id) for p in run.parts))


def builder_analysis(run: C.RunRecord) -> tuple[dict, dict, list[str]] | None:
    """(design, analysis, notes) of V3's Builder on exactly this run's catalog parts, or None when the Builder does not
    apply (a custom container, a size the Builder has no frame for). Cached per run and parts."""
    ff = run.form_factor
    if run.envelope.container is not None or ff not in CUBESAT_U:
        return None
    given = given_analysis(run.run_id)
    if given is not None:
        return given
    key = (run.run_id, run.brief_sha256, _parts_key(run))
    with _LOCK:
        if key in _CACHE:
            return _CACHE[key]
    out = _analyse(run, Brief.model_validate(run.brief), ff)
    with _LOCK:
        _CACHE[key] = out
    return out


GIVEN_ANALYSIS_FILE = "given_analysis.json"


def give_analysis(run_id: str, design: dict, analysis: dict) -> None:
    """Store the Builder design and analysis a caller already has for this run (V6 reads the sentence itself, with the
    numbers it states and the parts its fix loop chose). The pipeline then shows that analysis instead of working one
    out again from the brief's mission summary, which would lose those numbers."""
    from .paths import runs_dir
    path = runs_dir() / run_id / GIVEN_ANALYSIS_FILE
    path.write_text(json.dumps({"design": design, "analysis": analysis}, default=str), encoding="utf-8")


def given_analysis(run_id: str) -> tuple[dict, dict, list[str]] | None:
    from .paths import runs_dir
    path = runs_dir() / run_id / GIVEN_ANALYSIS_FILE
    if not path.exists():
        return None
    saved = json.loads(path.read_text(encoding="utf-8"))
    return saved["design"], saved["analysis"], []


def _analyse(run: C.RunRecord, brief: Brief, ff: str) -> tuple[dict, dict, list[str]]:
    from benchmarks.backends.v3 import V3Backend, plan_slots, slot_categories
    from t2s.builder import catalog as K
    from t2s.builder import engine, questions
    from t2s.builder import recommend as rc
    from t2s.builder.intake import apply_statement
    from t2s.builder.model import new_design

    d = new_design(f"v4 {run.run_id}", "")
    d, _ = apply_statement(d, brief.mission_summary)
    questions.accept_defaults(d, False)
    body = V3Backend._prefs_body(brief)
    prefs = dict(d.get("prefs") or {})
    for k in rc.SLIDERS:
        if k in body:
            prefs[k] = min(1.0, max(0.0, float(body[k])))
    if body.get("lifetime_years") is not None:
        prefs["lifetime_years"] = min(15.0, max(0.1, float(body["lifetime_years"])))
    d["prefs"] = prefs
    d["size_u"] = CUBESAT_U[ff]
    # One entry per catalog part with its count (the run lists one RunPart per physical unit).
    qty = Counter(p.catalog_id for p in run.parts if p.catalog_id)
    brief_slot = {p.catalog_id: p.slot for p in brief.required_parts if isinstance(p, CatalogPart)}
    notes: list[str] = []
    typed = []
    for cid, n in qty.items():
        c = K.by_id(cid)
        if c is None:
            notes.append(f"{cid} is not in the Builder's catalog, so the Builder's checks leave it out.")
            continue
        typed.append((CatalogPart(catalog_id=cid, qty=min(12, n), slot=brief_slot.get(cid)), c["category"]))
    # When two parts compete for one slot (the Builder holds one part per slot), the platform part goes first: a part
    # the catalog calls a payload data processor stays out of the computer slot, so the radios and the power board
    # are checked against the flight computer.
    def payload_side(entry) -> int:
        c = K.by_id(entry[0].catalog_id) or {}
        text = " ".join(str(c.get(k) or "") for k in ("fits", "notes", "description", "product"))
        return 1 if re.search(r"payload (data )?process", text, re.I) else 0
    typed.sort(key=payload_side)
    slots = slot_categories()
    sel: dict[str, dict] = {}
    own_payload = None
    for part, cat in typed:            # one at a time: a part with no free slot must not drop the parts after it
        if cat == "payload":
            # the mission's own instrument as a block (V6's payload_part): the Builder counts it from these answers
            own_payload = K.by_id(part.catalog_id)
            continue
        assigned, why = plan_slots([(part, cat)], {s: c for s, c in slots.items() if s not in sel})
        if assigned:
            p, slot = assigned[0]
            sel[slot] = {"component": p.catalog_id, "qty": p.qty}
            continue
        if cat == "solar_panel" and (sel.get("solar") or {}).get("component"):
            # body panels and deployable panels are two kinds in the one solar slot, as in the Builder's own pick
            sel["solar"].setdefault("more", []).append({"component": part.catalog_id, "qty": part.qty})
            continue
        c = K.by_id(part.catalog_id)
        name = f"{c['manufacturer']} {c['product']}" if c else part.catalog_id
        kind = CATEGORY_WORD.get(cat, cat.replace("_", " "))
        notes.append(f"The Builder holds one part per slot, so its checks leave out {name}, a second {kind} "
                     "(its power draw, supply voltage and temperature range are not counted).")
    payload_answers = {}
    if own_payload is not None and "payload" not in sel:
        x, y, z = K.dims_mm(own_payload)
        payload_answers = {"payload.mass_kg": K.mass_kg(own_payload), "payload.volume_u": x * y * z / 8.1e5,
                           "payload.power_w": K.power_w(own_payload, "typical") or 0.0}
        for qid, value in payload_answers.items():
            questions.answer(d, qid, value, source="statement")
    for slot in slots:                      # what the run does not fly, the Builder must not add
        if slot == "payload" and own_payload is not None and "payload" not in sel:
            continue                        # left open: the Builder then holds the block as its placeholder payload
        sel.setdefault(slot, {"component": None})
    d["selections"] = sel
    user_parts = [p.name for p in run.parts if not p.catalog_id]
    if user_parts:
        notes.append("Your own parts (" + ", ".join(sorted(set(user_parts))) + ") are not catalog parts, so the "
                     "Builder's power, voltage and thermal checks cannot see them.")
    from .service import v6tools
    if v6tools.library_on():
        # With V6 on, its own reading of the sentence (the orbit, the payload's power, where it points, how long the
        # mission lasts): an agent's run and V6's run of one sentence are then checked against the same numbers.
        v6tools._v6_on_path()
        from t2s_v6 import design as v6_design
        said = {k: body[k] for k in (*rc.SLIDERS, "lifetime_years") if body.get(k) is not None}
        v6_d, _, v6_a = v6_design.builder_design(brief.mission_summary, CUBESAT_U[ff], said, overrides=payload_answers,
                                                 flown=sel)
        return v6_d, v6_a, notes
    return d, engine.analyse(d), notes


# ------------------------------------------------------------------------------------------ items
def _num(v):
    if isinstance(v, bool) or v is None:
        return v if v is None else str(v)
    if isinstance(v, (int, float)):
        if not np.isfinite(v):
            return None
        f = float(v)
        return float(int(f)) if f.is_integer() else float(f"{f:.4g}") if abs(f) < 1e4 else round(f, 1)
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return str(v)


def _sentence(s: str | None) -> str:
    """Capital first letter and a full stop, for text that comes from several places."""
    s = (s or "").strip()
    if not s:
        return ""
    s = s[0].upper() + s[1:]
    return s if s.endswith((".", "!", "?", "…")) else s + "."


def _ref_text(refs: list[str], table: dict) -> str:
    out = []
    for r in refs or []:
        t = table.get(r)
        out.append(t["title"].split(";")[0] if t else r)
    return "; ".join(out)


def calc_item(c: dict, refs: dict) -> C.PipelineItem:
    missing = c.get("missing")
    if missing:
        status = "unproven"
    elif "ok" in c and c["ok"] is not None:
        status = "pass" if c["ok"] else "fail"
    else:
        status = "given"
    inputs = []
    for name, i in (c.get("inputs") or {}).items():
        if isinstance(i, dict):
            inputs.append(C.PipelineInput(name=name, value=_num(i.get("value")), unit=i.get("unit"),
                                          source=str(i.get("source") or "")))
    limit = None
    if c.get("target_pct") is not None:
        limit = f"at least {c['target_pct']:g} %"
    src = BUILDER + (f" ({_ref_text(c.get('refs') or [], refs)})" if c.get("refs") else "")
    sentence = c.get("explain") or ""
    for i in (c.get("inputs") or {}).values():          # an input counted as zero for want of data: say so
        isrc = str((i or {}).get("source") or "") if isinstance(i, dict) else ""
        if "no published" in isrc:
            name, _, why = isrc.partition(":")
            what = why.strip().removeprefix("no published").split("(")[0].strip() or "value"
            sentence = (sentence + " " if sentence else "") + (
                f"The Builder counts {name.strip()} as zero because its maker publishes no {what}.")
    if missing:
        sentence = (sentence + " " if sentence else "") + (missing if isinstance(missing, str) else
                                                           "An input is not published, so this is not computed.")
    return C.PipelineItem(key=c["id"], title=c["label"], status=status, value=None if missing else _num(c.get("value")),
                          unit=c.get("unit"), limit=limit, sentence=_sentence(sentence), source=src,
                          equation=c.get("equation") or None, inputs=inputs,
                          assumptions=list(c.get("assumptions") or []),
                          checked_by=_builder_by(_ref_text(c.get("refs") or [], refs) if c.get("refs") else None))


def check_item(ch: dict, n: int) -> C.PipelineItem:
    st = _BUILDER_STATUS.get(ch.get("status"), "unproven")
    assumptions = [ch["detail"]] if ch.get("status") == "assumptions" and ch.get("detail") else []
    detail = ch.get("detail") or ""
    return C.PipelineItem(key=f"builder:{ch['rule']}:{n}", title=ch["title"], status=st, sentence=_sentence(detail),
                          fix=ch.get("fix") or None,
                          source=BUILDER + (f" ({ch['source']})" if ch.get("source") else
                                            ", from the parts' published catalog values"),
                          assumptions=assumptions, checked_by=_builder_by(ch.get("source") or None))


def _builder_by(reference: str | None) -> C.Verifier:
    v = verifiers.verifier("builder")
    return v.model_copy(update={"reference": reference}) if reference else v


def merge_check(item: C.PipelineItem, ch: dict) -> C.PipelineItem:
    """One row for a calculation and the Builder check that judges it: the check's title and verdict (the worse of
    the two), the calculation's value, equation and inputs, both explanations once."""
    c = check_item(ch, 0)
    status = worst([item.status if item.status != "given" else "pass", c.status])
    said = [x for x in (c.sentence, item.sentence) if x]
    if len(said) == 2 and said[0].rstrip(".").lower() in said[1].lower():
        said = said[1:]
    return item.model_copy(update={
        "title": c.title, "status": status, "sentence": " ".join(_sentence(x) for x in said), "fix": c.fix or item.fix,
        "assumptions": item.assumptions + c.assumptions,
        "source": item.source if c.source == BUILDER else f"{item.source}; {c.source}"})


def _place(table: dict, key: str) -> tuple[str, str] | None:
    if key in table:
        return table[key]
    for pre, where in table.items():
        if pre.endswith(".") and key.startswith(pre):
            return where
    return None


# ------------------------------------------------------------------------------------------ mass properties
def _box_inertia(m: float, size_m) -> np.ndarray:
    a, b, c = size_m
    return np.diag([m * (b * b + c * c), m * (a * a + c * c), m * (a * a + b * b)]) / 12.0


def _shift(m: float, d_m: np.ndarray) -> np.ndarray:
    return m * (float(d_m @ d_m) * np.eye(3) - np.outer(d_m, d_m))


def mass_properties(run: C.RunRecord, v: C.VariantRecord) -> C.MassProperties | None:
    """The layout's mass, centre of mass and inertia tensor about it. Packed parts are uniform boxes at their placed
    world boxes (the certifier's own assumption: makers publish no centres of mass); the frame is a thin uniform shell
    over the envelope; external hardware is left out, as the certifier leaves it out of the centre of mass."""
    if not v.placements:
        return None
    by_id = {p.part_id: p for p in run.parts}
    bodies = []            # (mass kg, centre m, size m)
    included, left_out = [], []
    for pl in v.placements:
        p = by_id.get(pl.part_id)
        if p is None or not p.mass_kg:
            left_out.append(f"{p.name if p else pl.part_id} (no mass)")
            continue
        lo, hi = np.array(pl.world_min_mm) / 1000.0, np.array(pl.world_max_mm) / 1000.0
        bodies.append((float(p.mass_kg), (lo + hi) / 2.0, hi - lo))
        included.append(p.name)
    for uid in v.unplaced:
        p = by_id.get(uid)
        left_out.append(f"{p.name if p else uid} (not placed)")
    frame = next((p for p in run.parts if p.role == "frame" and p.mass_kg), None)
    env = run.envelope
    assumptions = ["Each part is a uniform box at its placed size (makers publish no centres of mass or inertia)."]
    if frame is not None and env.container is None:
        lo, hi = np.array(env.lo_mm) / 1000.0, np.array(env.hi_mm) / 1000.0
        size = hi - lo
        areas = [size[1] * size[2], size[0] * size[2], size[0] * size[1]]
        tot = 2 * sum(areas)
        for k in range(3):        # two faces normal to each axis, mass by area, a thin plate each
            for sgn in (-1, 1):
                m = float(frame.mass_kg) * areas[k] / tot
                ctr = (lo + hi) / 2.0
                ctr = ctr.copy()
                ctr[k] = (hi[k] if sgn > 0 else lo[k])
                dims = size.copy()
                dims[k] = 0.0
                bodies.append((m, ctr, dims))
        included.append(f"{frame.name} (as a thin shell)")
        assumptions.append(f"The frame ({frame.mass_kg:.3f} kg) is a thin uniform shell over the envelope, not its "
                           "real rails and panels.")
    for p in run.parts:
        if p.role == "external":
            left_out.append(f"{p.name} (external, not packed)")
    if not bodies:
        return None
    M = sum(b[0] for b in bodies)
    com = sum(b[0] * b[1] for b in bodies) / M
    I = np.zeros((3, 3))
    for m, ctr, size in bodies:
        I += _box_inertia(m, size) + _shift(m, ctr - com)
    w, vecs = np.linalg.eigh(I)
    order = np.argsort(w)
    w, vecs = w[order], vecs[:, order]
    axes = []
    for k in range(3):
        a = vecs[:, k]
        if a[int(np.argmax(np.abs(a)))] < 0:     # a stable sign: the largest component positive
            a = -a
        axes.append([round(float(x), 4) for x in a])
    outer = (np.array(env.hi_mm) - np.array(env.lo_mm)) / 1000.0
    box = np.diag(_box_inertia(M, outer))
    own = [round(float(x) * 1000.0, 2) for x in com]
    m = _metrics(v)
    cert = m.get("com_mm")
    if isinstance(cert, list) and len(cert) == 3:
        # The certifier's centre of mass (the packed parts) is the one every check used; keep it, so the model, the
        # checks and the step-through never show two different points.
        com_mm = [round(float(x), 2) for x in cert]
        assumptions.append(f"The centre of mass is the certifier's, of the packed parts only. The inertia is about "
                           f"the centre of mass of the packed parts and the frame together, at "
                           f"{', '.join(f'{x:+.1f}' for x in own)} mm.")
    else:
        com_mm = own
    box_mm = list(env.com_box_mm) if env.com_box_mm else None
    return C.MassProperties(
        mass_kg=round(M, 4), com_mm=com_mm, com_box_mm=box_mm,
        com_offset_mm=m.get("com_offset_mm"),
        inertia_kgm2=[[round(float(x), 6) for x in row] for row in I],
        principal_kgm2=[round(float(x), 6) for x in w], principal_axes=axes,
        box_check_kgm2=[round(float(x), 6) for x in box], included=included, left_out=left_out,
        assumptions=assumptions,
        source="V4 mass properties from the layout's placed boxes (parallel-axis theorem); the hand check is a "
               "uniform box of the same mass and outer size.")


# ------------------------------------------------------------------------------------------ the stages
def _group(stage: str, key: str, items: list[C.PipelineItem], sentence: str = "",
           status: str | None = None) -> C.PipelineGroup:
    st = status or worst(i.status for i in items)
    return C.PipelineGroup(key=key, title=GROUP_TITLES[(stage, key)], status=st, sentence=sentence, items=items)


def _counts(items) -> Counter:
    return Counter(i.status for i in items)


def _answer(items: list[C.PipelineItem]) -> str:
    c = _counts(items)
    checked = c["pass"] + c["fail"] + c["unproven"]
    parts = []
    if c["fail"]:
        parts.append(f"{c['fail']} of {checked} fail")
    elif checked:
        parts.append(f"{c['pass']} of {checked} pass")
    if c["unproven"]:
        parts.append(f"{c['unproven']} without data")
    if c["not_checked"]:
        parts.append(f"{c['not_checked']} not checked yet")
    return ", ".join(parts) if parts else "Given"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def build_pipeline(run: C.RunRecord, v: C.VariantRecord | None, layout_name: str | None,
                   rows: list[C.CompareRow] | None = None, planned: bool = False,
                   structure: dict | None = None, attribution: dict | None = None,
                   fusion_package: str | None = None, harness: dict | None = None,
                   radiation: dict | None = None) -> C.GetPipelineOut:
    """The six stages for one run and one of its layouts. `rows`: the run's ranked layouts (compare_variants).
    `planned`: a brief's parts before anything is packed (check_design); the layout and its fit checks wait."""
    brief = Brief.model_validate(run.brief)
    ba = builder_analysis(run)
    design, a, notes = ba if ba else (None, None, [])
    refs = (a or {}).get("refs") or {}
    by_stage: dict[tuple[str, str], list[C.PipelineItem]] = {}

    def add(stage: str, group: str, item: C.PipelineItem) -> None:
        by_stage.setdefault((stage, group), []).append(item)

    if a:
        calcs = a.get("calcs") or {}
        twins: dict[str, dict] = {}
        rest = []
        for ch in a.get("checks") or []:
            cid = CHECK_CALC.get(ch["rule"])
            if cid in calcs and cid not in twins:
                twins[cid] = ch
            else:
                rest.append(ch)
        for cid, c in calcs.items():
            where = _place(CALC_PLACE, cid)
            if where and cid not in DROP_CALCS:
                item = calc_item(dict(c, id=cid), refs)
                if cid in twins:
                    item = merge_check(item, twins[cid])
                add(*where, item)
        for n, ch in enumerate(rest):
            add(*(CHECK_PLACE.get(ch["rule"]) or ("subsystems", "interfaces")), check_item(ch, n))
        for n, m in enumerate(a.get("missing_hardware") or []):
            add("subsystems", "interfaces", C.PipelineItem(
                key=f"builder:missing:{n}", title="Hardware the catalog does not have", status="unproven",
                sentence=f"The design needs {m}.", source=BUILDER))
        for n, f in enumerate(a.get("flags") or []):
            add("subsystems", "interfaces", C.PipelineItem(
                key=f"builder:flag:{n}", title="Data the makers do not publish", status="unproven",
                sentence=f[0].upper() + f[1:] + ("" if f.endswith(".") else "."), source=BUILDER))

    stages = [
        _prompt(run, brief),
        _requirements(run, brief, design, a, by_stage),
        _subsystems(run, brief, a, notes, by_stage),
        _layout(run, v, layout_name, rows or [], planned, attribution),
        _verification(run, v, a, by_stage, structure, harness, radiation),
        _build(run, v, a, by_stage, structure, fusion_package, harness),
    ]
    if harness:     # the packer still does not route cables, but Verification does: no "not modelled" line for it
        for g in stages[3].groups:
            if g.key == "not_modelled":
                g.items = [i for i in g.items if not i.title.lower().startswith("harness routing")]
                for i in g.items:       # the Builder's note, said for what is still true once cables are routed
                    if i.sentence.startswith("Connectors, harness routing, PC/104 stack connectors and rods"):
                        i.title = "Connectors, thermal paths and access"
                        i.sentence = ("Connector positions and pin-outs, thermal paths between parts and access for "
                                      "integration are not modelled. Cables are routed between assumed connectors, "
                                      "and stack boards are taken to share the stack connector.")
    mp = mass_properties(run, v) if v is not None and v.placements else None
    if mp is not None:
        ver = stages[4]
        for g in ver.groups:
            if g.key == "mass_balance":
                g.items[0:0] = _mass_items(mp)
                g.status = worst(i.status for i in g.items)
        _restatus(ver)
    return C.GetPipelineOut(run_id=run.run_id, variant_id=v.variant_id if v else None, layout_name=layout_name,
                            run_status=run.status, headline=_headline(stages, run, planned), stages=stages,
                            mass_properties=mp, disclaimer=DISCLAIMER)


def _restatus(stage: C.PipelineStage) -> None:
    items = [i for g in stage.groups for i in g.items]
    if stage.status not in ("running", "not_applicable"):
        stage.status = worst(g.status for g in stage.groups) if stage.groups else stage.status
    stage.answer = _answer(items) if items else stage.answer


def _prompt(run: C.RunRecord, brief: Brief) -> C.PipelineStage:
    return C.PipelineStage(key="prompt", n=1, title="Prompt", status="given", answer=brief.title,
                           sentence=brief.mission_summary)


def _requirements(run, brief: Brief, design, a, by_stage) -> C.PipelineStage:
    cons = brief.constraints
    items: list[C.PipelineItem] = []
    if run.envelope.container is not None:
        items.append(C.PipelineItem(key="brief:container", title="The box to pack into", status="given",
                                    value=" × ".join(f"{x:g}" for x in run.envelope.container.inner_mm), unit="mm",
                                    sentence=f"{run.envelope.container.name or 'The brief’s container'}, inside size.",
                                    source="the brief"))
    else:
        items.append(C.PipelineItem(key="brief:size", title="CubeSat size", status="given", value=run.form_factor,
                                    sentence=("The size the brief asked for." if brief.form_factor != "choose" else
                                              "The brief let the system choose the size."),
                                    source="the brief; envelope from " + run.envelope.source))
    if cons.max_mass_kg is not None:
        items.append(C.PipelineItem(key="brief:max_mass_kg", title="Mass limit", status="given",
                                    value=cons.max_mass_kg, unit="kg", source="the brief"))
    if cons.com_offset_max_mm is not None:
        items.append(C.PipelineItem(key="brief:com_offset_max_mm", title="Centre of mass, furthest from centre",
                                    status="given", value=cons.com_offset_max_mm, unit="mm", source="the brief"))
    if cons.min_clearance_mm is not None:
        items.append(C.PipelineItem(key="brief:min_clearance_mm", title="Gap between parts, at least",
                                    status="given", value=cons.min_clearance_mm, unit="mm", source="the brief"))
    if cons.required_subsystems:
        items.append(C.PipelineItem(key="brief:required_subsystems", title="Subsystems it must have", status="given",
                                    value=", ".join(SUB_LABEL.get(s, s).lower() for s in cons.required_subsystems),
                                    source="the brief"))
    groups = [_group("requirements", "brief", items, "What the brief sets, word for word.", "given")]
    if design is not None:
        mission = _mission_items(design)
        n_assumed = sum(1 for i in mission if i.assumptions)
        groups.append(_group("requirements", "mission", mission,
                             (f"{_plural(n_assumed, 'answer')} {'is' if n_assumed == 1 else 'are'} the Builder's "
                              "documented default, marked ASSUMED; the rest come from the mission's own words."),
                             "given"))
    if a:
        o = a.get("orbit") or {}
        orbit_items = [C.PipelineItem(
            key="orbit.choice", title="Orbit", status="given",
            value=(f"{o.get('alt_km'):g} km, {o.get('inc_deg'):.1f}°" if o.get("alt_km") is not None else None),
            sentence=o.get("why") or "", source=BUILDER)] + by_stage.get(("requirements", "orbit"), [])
        groups.append(_group("requirements", "orbit", orbit_items,
                             ("Sun-synchronous, so every pass sees the same local time." if o.get("sso") else ""),
                             "given"))
    n = sum(len(g.items) for g in groups)
    assumed = sum(1 for g in groups for i in g.items if i.assumptions)
    return C.PipelineStage(key="requirements", n=2, title="Requirements", status="given",
                           answer=f"{n} set" + (f", {assumed} ASSUMED" if assumed else ""),
                           sentence=("Limits from the brief" + (", the mission read by the Builder and the orbit it "
                                                                 "picked." if a else ".")),
                           groups=groups)


def _mission_items(design: dict) -> list[C.PipelineItem]:
    from t2s.builder import questions as Q
    by_key = {q.key: q for q in Q.QUESTIONS}
    out = []
    for key, r in (design.get("requirements") or {}).items():
        q = by_key.get(key)
        val = r.get("value")
        if q is None or val is None or val == "recommend":
            continue
        assumed = r.get("source") == "default"
        out.append(C.PipelineItem(
            key=f"req:{key}", title=q.prompt.rstrip("?"), status="given", value=Q.display(q, val),
            sentence=_sentence(r.get("note") or ("From the mission's own words." if r.get("source") == "statement"
                                                 else "")),
            source=("the Builder's default (ASSUMED)" if assumed else
                    "the mission's words, read by the Builder" if r.get("source") == "statement" else "an answer"),
            assumptions=[r.get("note") or "The Builder's default."] if assumed else []))
    return out


_SIZES = {"3U": 3, "6U": 6, "12U": 12}


def _mm(v) -> str:
    return " × ".join(f"{x:g}" for x in v)


def frame_fit_items(run: C.RunRecord) -> list[C.PipelineItem]:
    """Subsystems › Fits the frame, before any packing: each part's published box against the room inside the frame
    in all six orientations (V3 builder.analysis.structure.packing_fit, the same rule the size chooser uses). A part
    that fits only the bare rail envelope, or nothing, fails here, so the parts are changed before packing time is
    spent (2026-11-17: a 98.3 mm camera passed the checks before packing and only the certifier caught it)."""
    size = _SIZES.get(run.form_factor)
    if size is None:
        return []
    from t2s.builder.analysis.structure import C_WALL, inner, packing_fit
    room = [round(x - 2 * C_WALL, 1) for x in inner(size)]
    by = verifiers.verifier("frame_fit")
    items, seen, n = [], set(), 0
    for p in run.parts:
        if p.role != "packed":
            continue
        n += 1
        key = p.catalog_id or p.part_id
        if key in seen:
            continue
        seen.add(key)
        fit = packing_fit(tuple(p.dimensions_mm), size)
        if fit in (None, "stage2"):
            continue
        bigger = next((ff for ff, s in _SIZES.items() if s > size and packing_fit(tuple(p.dimensions_mm), s) == "stage2"),
                      None)
        items.append(C.PipelineItem(
            key=f"fit:{key}", title=f"{p.name} fits the {run.form_factor} frame", status="fail",
            value=f"{_mm(p.dimensions_mm)} mm", limit=f"inside {_mm(room)} mm, clear of the corner rails",
            sentence=(f"It is larger than the room inside the {run.form_factor} frame in every orientation"
                      + (", though it would fit the bare rail envelope" if fit == "stage1" else "")
                      + ". The frame takes 2 mm walls, 8.5 mm corner rails and 1.2 mm clearances, so no packer can "
                      "place it."),
            fix=(f"A {bigger} frame fits it, or a smaller part." if bigger else "A smaller part."),
            source="V3's frame model (builder.analysis.structure.packing_fit)", checked_by=by))
    if not items and n:
        items.append(C.PipelineItem(
            key="fit:all", title=f"Every part fits the {run.form_factor} frame", status="pass", value=n, unit="parts",
            limit=f"each inside {_mm(room)} mm, clear of the corner rails",
            sentence=("Each part fits the room inside the frame in at least one orientation. Packing still has to fit "
                      "them together."),
            source="V3's frame model (builder.analysis.structure.packing_fit)", checked_by=by))
    return items


def _subsystems(run, brief, a, notes, by_stage) -> C.PipelineStage:
    parts: dict[str, list[C.RunPart]] = {}
    for p in run.parts:
        parts.setdefault(p.subsystem or "other", []).append(p)
    pitems = []
    for sub, ps in parts.items():
        names_ = Counter(p.name for p in ps)
        value = ", ".join(f"{n} ×{k}" if k > 1 else n for n, k in names_.items())
        srcs = sorted({p.source for p in ps})
        how = ("from the brief" if srcs == ["brief"] else "added by the rules proposer (the Builder's pick)"
               if "fill" in "".join(srcs) or "builder" in "".join(srcs) else "from " + ", ".join(srcs))
        pitems.append(C.PipelineItem(key=f"parts:{sub}", title=SUB_LABEL.get(sub, sub.capitalize()), status="given",
                                     value=value, sentence=f"Chosen {how}.",
                                     source="; ".join(sorted({p.source_url for p in ps if p.source_url})) or
                                     "the catalog"))
    groups = [_group("subsystems", "parts", pitems, "The parts the design flies, by the job they do.", "given")]
    fit = frame_fit_items(run)
    if fit:
        bad = [i for i in fit if i.status == "fail"]
        groups.append(_group("subsystems", "frame_fit", fit,
                             (f"{_plural(len(bad), 'part')} cannot fit the {run.form_factor} frame in any orientation."
                              if bad else f"Every part fits the {run.form_factor} frame on its own.")))
    if a is None:
        st = "not_applicable"
        groups += [C.PipelineGroup(key="interfaces", title=GROUP_TITLES[("subsystems", "interfaces")],
                                   status="not_applicable", items=[],
                                   sentence=("The Builder's checks are for satellites in orbit; this design packs a "
                                             "custom box, so they do not apply."))]
        return C.PipelineStage(key="subsystems", n=3, title="Subsystems", status=st,
                               answer=f"{len(run.parts)} parts", groups=groups,
                               sentence="The parts the brief names. Orbit, power and voltage checks do not apply to a "
                                        "custom box.")
    for g in ("payload", "attitude", "interfaces"):
        items = by_stage.get(("subsystems", g), [])
        if g == "interfaces":
            items = items + [C.PipelineItem(key=f"note:{n}", title="What the Builder could not see",
                                            status="unproven", sentence=t, source=BUILDER)
                             for n, t in enumerate(notes)]
        if items:
            items.sort(key=lambda i: -_RANK[i.status])
            groups.append(_group("subsystems", g, items, _group_sentence(items)))
    st = C.PipelineStage(key="subsystems", n=3, title="Subsystems", status="given", answer="", sentence="",
                         groups=groups,
                         on_fail="Choose other parts (list_catalog finds them), then run again with the changed brief.")
    checked = [i for g in groups[1:] for i in g.items]
    st.status = worst(i.status for i in checked) if checked else "given"
    st.answer = _answer(checked) if checked else f"{len(run.parts)} parts"
    fails = [i for i in checked if i.status == "fail"]
    where = [g.title.lower() for g in groups[1:] if g.status == "fail"]
    n_unp = sum(1 for i in checked if i.status == "unproven")
    st.sentence = (("The chosen parts meet the mission and work together, as far as the published data shows."
                    if not n_unp else
                    f"No check fails, but {n_unp} cannot be decided because the makers do not publish the data.")
                   if not fails else
                   f"{_plural(len(fails), 'check')} {'fails' if len(fails) == 1 else 'fail'} in {_join(where, 'and')}.")
    return st


def _first_lower(s: str) -> str:
    if len(s) > 1 and s[0].isupper() and not s[1].isupper():
        return s[0].lower() + s[1:]
    return s


def _group_sentence(items: list[C.PipelineItem]) -> str:
    c = _counts(items)
    bits = []
    if c["fail"]:
        bits.append(f"{_plural(c['fail'], 'check')} {'fails' if c['fail'] == 1 else 'fail'}")
    if c["unproven"]:
        bits.append(f"{c['unproven']} {'has' if c['unproven'] == 1 else 'have'} no published data to decide")
    if c["pass"]:
        bits.append(f"{c['pass']} {'passes' if c['pass'] == 1 else 'pass'}")
    if c["not_checked"]:
        bits.append(f"{c['not_checked']} not checked yet")
    if not bits:
        return ""
    s = ", ".join(bits)
    return s[0].upper() + s[1:] + "."


def _layout(run, v, layout_name, rows: list[C.CompareRow], planned: bool = False,
            attribution: dict | None = None) -> C.PipelineStage:
    if planned:
        return C.PipelineStage(key="layout", n=4, title="Layout", status="not_checked", answer="Not packed yet",
                               sentence="start_run packs these parts; the layout and its fit checks follow.")
    if run.status in ("queued", "running") and (v is None or v.status in ("queued", "running")):
        return C.PipelineStage(key="layout", n=4, title="Layout", status="running", answer="Best so far on the model",
                               sentence="The packers are placing the parts; the live view shows the best layout "
                                        "so far.")
    if v is None:
        return C.PipelineStage(key="layout", n=4, title="Layout", status="fail", answer="No layout",
                               sentence="No packer produced a layout for this run.",
                               on_fail="Run again with a longer search (recommend_packers says which packers).")
    total = len(v.placements) + len(v.unplaced)
    m = _metrics(v)
    items = [
        C.PipelineItem(key="layout:placed", title="Parts placed", status="pass" if not v.unplaced else "fail",
                       value=f"{len(v.placements)} of {total}",
                       sentence=("Every packed part has a place." if not v.unplaced else
                                 f"{_plural(len(v.unplaced), 'part')} did not fit."), source="the packer"),
    ]
    if m.get("fill_pct") is not None:
        items.append(C.PipelineItem(key="layout:fill", title="Inner volume used", status="given",
                                    value=m["fill_pct"], unit="%", source="the certifier's metrics"))
    n_cert = sum(1 for r in rows if r.certified)
    items.append(C.PipelineItem(
        key="layout:compared", title="Layouts compared", status="given", value=f"{n_cert} of {len(rows)} certified",
        sentence=(f"The packers ({names.kinds_said(run.packers)}) each tried several layouts; this one ranked first."
                  if rows else ""), source="the run's variants"))
    if v.evals_used:
        items.append(C.PipelineItem(key="layout:evals", title="Layouts the search tried", status="given",
                                    value=int(v.evals_used), unit="evaluations",
                                    source="the packer's own count (box-decode equivalents)"))
    from .service.core import RENAMED_GAPS
    gaps = [RENAMED_GAPS.get(g, g) for g in (run.not_checked_yet or []) if g not in COVERED_ELSEWHERE]
    gap_items = [C.PipelineItem(key=f"gap:{n}", title=_gap_title(g), status="not_checked",
                                sentence=g if g.endswith(".") else g + " are not modelled.",
                                source="the run record")
                 for n, g in enumerate(gaps)]
    groups = [_group("layout", "packing", items, "")]
    if run.form_factor != "custom" and v.status == "done":
        li, ls = limit_items(attribution)
        groups.append(_group("layout", "limits", li, ls, "given"))     # an explanation, never a check
    if gap_items:
        groups.append(_group("layout", "not_modelled", gap_items, "Simplifications the packer and certifier make. "
                             "Each one is a reason the layout is a concept, not a build drawing.", "not_checked"))
    st = "pass" if not v.unplaced and v.status == "done" else "fail"
    name = names.the(layout_name, capital=True) if layout_name else "This layout"
    if "," in name:                    # "The Search layout, try 1 of 3, places ..."
        name += ","
    sentence = (f"{name} places all {total} packed parts" + (f", {m['fill_pct']:g} % of the inner volume" if
                                                             m.get("fill_pct") is not None else "") + "."
                if not v.unplaced else f"{name} leaves {_plural(len(v.unplaced), 'part')} out.")
    return C.PipelineStage(key="layout", n=4, title="Layout", status=st, answer=f"{len(v.placements)} of {total} placed",
                           sentence=sentence, groups=groups,
                           on_fail="Search longer or with other packers (recommend_packers), or a bigger size.")


def limit_items(r: dict | None) -> tuple[list[C.PipelineItem], str]:
    """Layout › What limits the layout, from attribute_constraints' stored result (service/attribution.py)."""
    from .service.attribution import to_out
    by = verifiers.verifier("attribution")
    if r is None:
        return [C.PipelineItem(key="limits:pending", title="Which rule costs the most", status="not_checked",
                               sentence=("Not measured yet. attribute_constraints re-runs the search with each family "
                                         "of rules relaxed in turn (a few minutes) and says which costs the most "
                                         "length."), source="not measured yet", checked_by=by)], "Not measured yet."
    out = to_out(r, "")
    if out.status == "running":
        return [C.PipelineItem(key="limits:running", title="Which rule costs the most", status="not_checked",
                               sentence=f"Measuring now ({round(100 * out.progress)} %).",
                               source="V3's constraint attribution", checked_by=by)], "Measuring now."
    if out.status != "done":
        return [C.PipelineItem(key="limits:failed", title="Which rule costs the most", status="not_checked",
                               sentence=f"Not finished: {out.problem or 'no result'}.",
                               source="V3's constraint attribution", checked_by=by)], "The measurement did not finish."
    noise = float(out.noise_mm or 0.0)
    src = (f"V3's constraint attribution: same seed ({out.seed}), {out.generations} generations of "
           f"{out.population} each per row")
    items = []
    for x in out.rows:
        if x.family == "none" or x.delta_length_mm is None:
            continue
        d = x.delta_length_mm
        said = (f"Relaxing it saves {-d:.1f} mm of length" if d < 0 else
                f"Relaxing it changes the used length by {d:+.1f} mm")
        said += " (within the noise)." if abs(d) <= noise else "."
        if not x.feasible:
            said += " Violations remain even then."
        items.append(C.PipelineItem(key=f"limits:{x.family}", title=x.title, status="given", value=round(d, 1),
                                    unit="mm", sentence=f"{x.rule[0].upper()}{x.rule[1:]}. {said}", source=src,
                                    checked_by=by))
    items.sort(key=lambda i: i.value if isinstance(i.value, (int, float)) else 0.0)
    base = next((x for x in out.rows if x.family == "none"), None)
    if base is not None and base.length_used_mm is not None:
        items.append(C.PipelineItem(
            key="limits:baseline", title="Length used with every rule", status="given",
            value=round(base.length_used_mm, 1), unit="mm",
            sentence=f"Two seeds of the same search differ by {noise:.1f} mm; smaller differences are noise.",
            source=src, assumptions=["Search results under relaxed rules are never certified or shown as layouts."],
            checked_by=by))
    return items, out.largest or ""


def _gap_title(g: str) -> str:
    short = g.split(":")[0].split(".")[0].strip()
    if len(short) <= 40:
        return short
    first = short.split(" ")
    return " ".join(first[:6]) + "…"


def _verification(run, v, a, by_stage, structure: dict | None = None, harness: dict | None = None,
                  radiation: dict | None = None) -> C.PipelineStage:
    packed = v is not None and v.status not in ("queued", "running")
    fit, mass = [], []
    for n, ch in enumerate(v.checks if packed else []):
        item = C.PipelineItem(
            key=f"check:{ch.check}", title=_check_title(ch.check), status="pass" if ch.passed else "fail",
            value=_num(ch.measured) if not isinstance(ch.measured, str) else ch.measured, unit=ch.unit
            if ch.unit != "status" else None,
            limit=(None if ch.limit is None or ch.unit == "status" else f"{ch.limit} {ch.unit or ''}".strip()),
            sentence=names.plain_text(ch.sentence, run.run_id), source="the certifier (" + ch.source + ")"
            if ch.source else "the certifier",
            checked_by=verifiers.verifier("mass" if CERT_GROUP.get(ch.check) == "mass_balance" else "fit"))
        (mass if CERT_GROUP.get(ch.check) == "mass_balance" else fit).append(item)
    wait = "Checked on the packed layout, which is not there yet."
    groups = [_group("verification", "fit", fit, _group_sentence(fit)) if packed else
              C.PipelineGroup(key="fit", title=GROUP_TITLES[("verification", "fit")], status="not_checked",
                              sentence=wait, items=[])]
    mb = mass + by_stage.get(("verification", "mass_balance"), [])
    if packed:
        groups.append(_group("verification", "mass_balance", mb, _group_sentence(mb)))
    else:       # the Builder's mass budget stands; the layout's mass, centre of mass and inertia wait
        groups.append(_group("verification", "mass_balance", mb, (_group_sentence(mb) + " " if mb else "") +
                             "The layout's centre of mass and inertia are checked once it is packed.",
                             "not_checked" if not mb else None))
    if a is None:
        for g in ("power", "link", "thermal", "orbit"):
            groups.append(C.PipelineGroup(key=g, title=GROUP_TITLES[("verification", g)], status="not_applicable",
                                          items=[], sentence="Applies to satellites in orbit, not to a custom box."))
    else:
        power = by_stage.get(("verification", "power"), []) + _battery_items(a) + v6_items(a, "power")
        for g, items in (("power", power), ("link", by_stage.get(("verification", "link"), [])),
                         ("thermal", by_stage.get(("verification", "thermal"), []) + v6_items(a, "thermal")),
                         ("orbit", by_stage.get(("verification", "orbit"), []) + v6_items(a, "orbit"))):
            items = [i for i in items if i is not None]
            items.sort(key=lambda i: -_RANK[i.status] if i.status != "given" else 0)
            sent = _group_sentence(items)
            if g == "thermal":
                sent += " Orbit-average temperatures only; heat paths between parts are not modelled."
            groups.append(_group("verification", g, items, sent.strip()))
    if a is None:
        groups.append(C.PipelineGroup(key="structure", title=GROUP_TITLES[("verification", "structure")],
                                      status="not_applicable", items=[],
                                      sentence="Applies to a satellite's frame, not to a custom box."))
    else:
        st_items, st_sentence = structure_items(structure, packed)
        groups.append(_group("verification", "structure", st_items, st_sentence))
    if a is not None and packed:
        h_items, h_sentence = harness_items(harness, run)
        checked = [i.status for i in h_items if i.status != "not_checked"]
        groups.append(_group("verification", "harness", h_items, h_sentence, worst(checked) if checked else None))
    if a is not None:
        r_items, r_sentence = radiation_items(radiation, run, v if packed else None)
        checked = [i.status for i in r_items if i.status != "not_checked"]
        groups.append(_group("verification", "radiation", r_items, r_sentence,
                             worst(checked) if checked else "not_checked"))
    st = C.PipelineStage(key="verification", n=5, title="Verification", status="given", answer="", sentence="",
                         groups=groups,
                         on_fail=("A failed check sends the design back: to Subsystems for other parts, or to "
                                  "Layout for another packing, whichever the check names."))
    _restatus(st)
    items = [i for g in groups for i in g.items]
    c = _counts(items)
    open_tb = [g.title.lower() for g in groups if g.status == "not_checked"]
    open_tb += [_first_lower(i.title) for g in groups if g.status != "not_checked" for i in g.items
                if i.status == "not_checked"]
    st.sentence = (
        (f"{_plural(c['fail'], 'check')} {'fails' if c['fail'] == 1 else 'fail'}" if c["fail"] else
         "No check fails") +
        (f", {c['unproven']} {'lacks' if c['unproven'] == 1 else 'lack'} published data" if c["unproven"] else "") +
        (f", and nothing checks {_join(open_tb)} yet." if open_tb else "."))
    return st


STRUCTURE_SOURCE = "V3's whole-satellite check (gd.frame_eval)"
# V3's assumption strings (gd.frame_eval), said as plain sentences
_WS_ASSUMED = {
    "satellite held at the ends of its four rails (rail-end squares of both end plates clamped)":
        "The satellite is held at the ends of its four rails (the rail-end squares of both end plates are clamped).",
    "frame: walls and end plates 2 mm and corner rails, 6061-T6":
        "The frame is 2 mm walls and end plates with corner rails, in 6061-T6 aluminium.",
    "brackets / piece bonded to the walls, end plates and rails where they meet them":
        "The mounts are bonded to the walls, end plates and rails where they touch them.",
    "quasi-static level: the mass-acceleration curve at the satellite's total mass":
        "The quasi-static load is the GSFC mass acceleration curve at the satellite's total mass.",
    "parts are rigid masses tied RBE3-like to their contact voxels; masses lumped":
        "Each part is a rigid mass tied to the grid where it touches its mount (RBE3-like); masses are lumped "
        "at the nodes.",
}
_AXES = "xyz"


def _ms(x: float) -> str:
    return f"{x:.2f}"


_MOUNT_WORDS = {"direct": ("bolts directly to a wall", "bolt directly to a wall"),
                "machined": ("sits on a machined spacer block", "sit on machined spacer blocks"),
                "sheet": ("hangs on a sheet-metal Z-bracket", "hang on sheet-metal Z-brackets"),
                "metal_am": ("hangs on a metal-printed bracket", "hang on metal-printed brackets"),
                "cradle": ("sits in a machined cradle", "sit in machined cradles"),
                "clamp": ("is held by a tube clamp", "are held by tube clamps")}


def mount_sentence(mounts: list[dict]) -> str:
    """How the parts are held, e.g. 'All 8 parts bolt directly to a wall' or '6 parts bolt directly to a wall and 2
    sit on machined spacer blocks'."""
    c = Counter(m["kind"] for m in mounts)
    if not c:
        return "Every part sits in the card stack, held by its four rods and spacer tubes"
    if len(c) == 1 and "direct" in c:
        return (f"All {c['direct']} parts bolt directly to a wall within 3 mm (M3 screws and spacer washers)"
                if c["direct"] > 1 else "The part bolts directly to a wall within 3 mm (M3 screws and spacer washers)")
    bits = []
    for k, n in c.most_common():
        one, many = _MOUNT_WORDS.get(k, (f"is held by a {k} mount", f"are held by {k} mounts"))
        bits.append(f"{n} {'part' if n == 1 else 'parts'} {one if n == 1 else many}")
    return _join(bits, "and")


def structure_items(r: dict | None, packed: bool) -> tuple[list[C.PipelineItem], str]:
    """Verification › Structure and vibration from check_structure's stored result (service/structure.py), or what
    would check it when it has not run on this layout."""
    ws_by = verifiers.verifier("whole_satellite")
    if not packed:
        return [C.PipelineItem(key="gap:structure", title="Launch loads and vibration", status="not_checked",
                               sentence="Checked on the packed layout, which is not there yet.",
                               source="not checked yet", checked_by=ws_by)], "Waits for the packed layout."
    if r is None:
        return [
            C.PipelineItem(key="gap:vibration", title="Natural frequencies and launch stress", status="not_checked",
                           sentence=("Not run on this layout yet. check_structure runs V3's finite-element check of "
                                     "the whole satellite (frame, mounts and parts) in about a minute."),
                           source="not run yet", checked_by=ws_by),
            C.PipelineItem(key="gap:brackets", title="Mounts, brackets and screws", status="not_checked",
                           sentence=("The same check says how each part is held and checks its screws; it designs "
                                     "a bracket (CalculiX and NGSolve) only where a part sits away from a wall."), source="not run yet", checked_by=verifiers.verifier("bracket")),
        ], "Not run on this layout yet."
    if r.get("status") == "running":
        pct = round(100 * float(r.get("progress") or 0.0))
        return [C.PipelineItem(key="struct:running", title="Natural frequencies and launch stress",
                               status="not_checked", sentence=f"Running now: {_first_lower(r.get('phase') or 'starting')}"
                                                              f" ({pct} %).", source=STRUCTURE_SOURCE,
                               checked_by=ws_by)], "Running now."
    ws = r.get("whole_satellite")
    env = r.get("environment_name") or "the launch levels"
    src = f"{STRUCTURE_SOURCE}, {env}"
    if r.get("status") != "done" or not ws:
        return [C.PipelineItem(key="struct:failed", title="Natural frequencies and launch stress",
                               status="not_checked", sentence=f"Not finished: {r.get('error') or 'no result'}.",
                               source=src, checked_by=ws_by)], "The check did not finish."
    items: list[C.PipelineItem] = []
    assumed = [_WS_ASSUMED.get(a, a[0].upper() + a[1:] if a else a) for a in ws.get("assumed") or []]
    est = list(ws.get("estimated") or [])
    if est:
        assumed.append(f"{len(est)} mounts are modelled as solid blocks filling their reserved space, bonded to the "
                       "wall. That is stiffer than screws and washers, so the real first frequency may be lower.")
    f1, guide = ws.get("f1_hz"), float(ws.get("f1_guidance_hz") or 0.0)
    modes = ws.get("modes") or []
    axis = _AXES[int(np.argmax(modes[0]["eff_mass_frac"]))] if modes else None
    inputs = [C.PipelineInput(name="Total mass", value=_num(ws.get("total_mass_kg")), unit="kg",
                              source="frame, mounts and parts"),
              C.PipelineInput(name="Frame mass", value=_num(ws.get("frame_mass_kg")), unit="kg",
                              source="2 mm walls, end plates and rails, 6061-T6"),
              C.PipelineInput(name="Modes", value=ws.get("n_modes"), unit=None,
                              source=f"computed, up to {ws.get('highest_mode_hz', 0):.0f} Hz"),
              C.PipelineInput(name="Static load", value=_num(ws.get("static_g")), unit="g",
                              source="GSFC mass acceleration curve at the satellite's mass")]
    if f1 is not None:
        ok = f1 >= guide
        items.append(C.PipelineItem(
            key="struct:f1", title="First natural frequency", status="pass" if ok else "fail", value=round(f1, 1),
            unit="Hz", limit=f"at least {guide:g} Hz (GEVS guidance for CubeSats, used as the pass line)",
            sentence=(f"Held at its rail ends, the satellite first resonates at {f1:.0f} Hz"
                      + (f", mostly along {axis}" if axis else "") +
                      f"; launch guidance asks for at least {guide:g} Hz so it stays clear of the rocket's "
                      "low-frequency loads."
                      + (" The stack is taken as held to the walls beside it by ribs that are not designed yet "
                         "(ASSUMED); hung from one end plate alone it would resonate lower."
                         if any("ribs hold a stack" in a for a in ws.get("assumed") or []) else "")),
            fix=None if ok else "Stiffer mounts, or the heavy parts nearer the rails (Layout).",
            source=src,
            inputs=inputs, assumptions=assumed, checked_by=ws_by))
    g = ws.get("groups") or {}
    for key, title, what in (("frame", "Frame stress under launch loads", "The walls, end plates and rails"),
                             ("brackets", "Mount stress under launch loads", "The mounts")):
        m = g.get(key)
        if not m:
            continue
        ok = m["ms_yield"] >= 0 and m["ms_ult"] >= 0
        items.append(C.PipelineItem(
            key=f"struct:{'frame' if key == 'frame' else 'mounts'}", title=title, status="pass" if ok else "fail",
            value=round(m["ms_yield"], 2), unit=None, limit="margin of safety at least 0",
            sentence=(f"{what} keep a margin of safety of {_ms(m['ms_yield'])} on yield and {_ms(m['ms_ult'])} on "
                      f"ultimate; the {m.get('governing')} load case governs."
                      + (" The mounts are an estimate: solid blocks in their reserved space." if key == "brackets"
                         and est else "")),
            fix=None if ok else "Thicker walls or mounts, or lighter parts on them.",
            source=src, assumptions=assumed if key == "brackets" else [], checked_by=ws_by))
    bolts = r.get("bolts") or []
    if bolts:
        w = min(bolts, key=lambda b: b["ms"])
        bf = r.get("bolt_factors") or {}
        ok = all(b["ms"] >= 0 for b in bolts)
        items.append(C.PipelineItem(
            key="struct:bolts", title="Screws holding the parts", status="pass" if ok else "fail",
            value=round(w["ms"], 2), unit=None, limit="margin of safety at least 0",
            sentence=(f"By hand: the most loaded screws hold {w['part']}, {w['force_per_screw_n']:.0f} N each "
                      f"({w['mass_kg']:.2f} kg at {w['load_g']:.0f} g over {w['fasteners']} screws); the smallest "
                      f"margin is {_ms(w['ms'])}, on {w['governing']}."),
            fix=None if ok else "More or larger screws for that part, or a bracket.",
            equation="F = m · a(m) · g₀ / n;  MS = capacity / (1.15 · FS · F) − 1",
            inputs=[C.PipelineInput(name="m", value=_num(w["mass_kg"]), unit="kg", source="the part's catalog mass"),
                    C.PipelineInput(name="a(m)", value=_num(w["load_g"]), unit="g",
                                    source="GSFC mass acceleration curve at the part's mass"),
                    C.PipelineInput(name="n", value=w["fasteners"], unit=None, source="V3's Stage 2 mount (M3)"),
                    C.PipelineInput(name="FS", value=f"{bf.get('yield', '')} / {bf.get('ultimate', '')}", unit=None,
                                    source=str(bf.get("source") or "the launch preset's static factors"))],
            assumptions=["Each axis's load alone, shared equally by the screws, taken as tension and as shear in "
                         "turn; preload, prying and an uneven share are not modelled.",
                         "The screws bear on the 2 mm 6061-T6 wall (bearing and head pull-through)."],
            source="V4 hand calculation with V3's bolt capacities (gd.bolts)", checked_by=verifiers.verifier("bolts")))
    designed = r.get("brackets") or []
    if designed:
        for b in designed:
            done = b.get("status") == "done"
            st = ("pass" if b.get("passed") else "fail") if done else "not_checked"
            bits = []
            if b.get("ms_yield") is not None:
                bits.append(f"margin {_ms(b['ms_yield'])} on yield")
            if b.get("f1_hz") is not None:
                bits.append(f"first frequency {b['f1_hz']:.0f} Hz")
            items.append(C.PipelineItem(
                key=f"struct:bracket:{b['pid']}", title=f"Bracket for {b.get('part', b['pid'])}", status=st,
                value=round(1000 * b["mass_kg"], 1) if b.get("mass_kg") else None,
                unit="g" if b.get("mass_kg") else None,
                sentence=_sentence((b.get("label") or "") + (": " + ", ".join(bits) if bits else "")
                                   + (f". {b['reason']}" if b.get("reason") and not b.get("passed") else "")
                                   + (f". Note: {b['fallback']}" if b.get("fallback") else "")),
                source="V3's bracket design (gd.design), CalculiX and NGSolve", checked_by=verifiers.verifier("bracket")))
    else:
        mounts = r.get("mounts") or []
        items.append(C.PipelineItem(
            key="struct:brackets", title="Brackets to design", status="given", value="none",
            sentence=(f"{mount_sentence(mounts)}: standard mounts that V3's rules size, so no bracket needs "
                      "designing for this layout. V3 designs one only where metal printing is allowed."
                      if mounts else "No part needs a bracket."),
            source="V3's Stage 2 mount check"))
    fails = [i for i in items if i.status == "fail"]
    if fails:
        sent = f"{_plural(len(fails), 'check')} {'fails' if len(fails) == 1 else 'fail'} under {env}."
    elif f1 is not None:
        sent = (f"First natural frequency {f1:.0f} Hz against at least {guide:g} Hz, and the frame, mounts and screws "
                f"keep positive margins under {env}.")
    else:
        sent = _group_sentence(items)
    return items, sent


def _make_brackets(r: dict | None) -> C.PipelineItem:
    if not r or r.get("status") != "done":
        return C.PipelineItem(key="make:brackets", title="Brackets", status="not_checked",
                              sentence=("Not settled yet: check_structure says how each part is held and designs any "
                                        "bracket a part needs."), source="not checked yet")
    designed = r.get("brackets") or []
    if not designed:
        return C.PipelineItem(key="make:brackets", title="Brackets", status="given", value="none",
                              sentence=(f"{mount_sentence(r.get('mounts') or [])}, so there is no bracket to design; "
                                        "the mounts are standard parts."), source="V3's Stage 2 mount check")
    ok = all(b.get("passed") for b in designed)
    return C.PipelineItem(key="make:brackets", title="Brackets", status="pass" if ok else "fail",
                          value=len(designed), unit="designed",
                          sentence=(f"{_plural(len(designed), 'bracket')} designed and checked with CalculiX and "
                                    "NGSolve; their meshes are kept with the layout."),
                          source="V3's bracket design (gd.design)", checked_by=verifiers.verifier("bracket"))


RADIATION_SOURCE = ("AE8 MAX and AP8 MIN (aep8), ESP solar protons (ECSS-E-ST-10-04C), SHIELDOSE-2 (SpacePy), "
                    "full centre-of-sphere dose in silicon")


def radiation_items(r: dict | None, run: C.RunRecord, v: C.VariantRecord | None) -> tuple[list[C.PipelineItem], str]:
    """Verification › Radiation: the mission's dose behind the frame's walls, each packed part's published rating
    against twice that dose, the parts without one, and single-event effects (not checked)."""
    from .engine import radiation as R
    see = C.PipelineItem(key="gap:see", title="Single-event effects", status="not_checked",
                         sentence="Upsets and latch-up from single particles are not checked; only the total dose is.",
                         source="not checked yet")
    if not r or r.get("problem"):
        return [C.PipelineItem(key="gap:radiation", title="Radiation dose", status="not_checked",
                               sentence=f"The dose over the mission is not computed ({r['problem']})." if r and
                               r.get("problem") else "The dose over the mission is not computed yet.",
                               source="not checked yet"), see], "Nothing checks radiation yet."
    by = verifiers.verifier("radiation")
    row = next((x for x in r["rows"] if abs(x["mm"] - R.WALL_MM) < 1e-6), r["rows"][1])
    krad = row["total_rad"] / 1000
    need = R.MARGIN * krad
    yrs = r["years"]
    items = [C.PipelineItem(
        key="rad.dose", title="Dose over the mission", status="given", value=round(krad, 1), unit="krad(Si)",
        equation="D = trapped electrons + trapped protons + solar protons, behind the wall thickness",
        inputs=[C.PipelineInput(name="trapped electrons", value=round(row["electrons_rad"] / 1000, 2), unit="krad",
                                source="AE8 MAX"),
                C.PipelineInput(name="trapped protons", value=round(row["trapped_protons_rad"] / 1000, 2), unit="krad",
                                source="AP8 MIN"),
                C.PipelineInput(name="solar protons", value=round(row["solar_protons_rad"] / 1000, 2), unit="krad",
                                source=f"ESP at {round(100 * r['confidence'])} % confidence"),
                C.PipelineInput(name="orbit", value=f"{r['alt_km']:g} km, {r['inc_deg']:.1f}°", unit=None,
                                source="Requirements › Orbit"),
                C.PipelineInput(name="mission", value=yrs, unit="years", source="requirements"),
                C.PipelineInput(name="aluminium", value=R.WALL_MM, unit="mm", source="the frame's walls")]
               + [C.PipelineInput(name=f"behind {x['mm']:g} mm", value=round(x["total_rad"] / 1000, 2), unit="krad",
                                  source="the same curve") for x in r["rows"] if x is not row],
        sentence=(f"About {krad:.1f} krad(Si) over {yrs:g} years behind the {R.WALL_MM:g} mm walls; "
                  f"{row['electrons_rad'] / 1000:.1f} of it from trapped electrons, {row['trapped_protons_rad'] / 1000:.1f} "
                  f"from trapped protons and {row['solar_protons_rad'] / 1000:.1f} from solar protons."),
        source=RADIATION_SOURCE,
        assumptions=[f"Behind {R.WALL_MM:g} mm of aluminium in every direction, as at the centre of a sphere; the "
                     "other parts and the frame add shielding, so this is conservative.",
                     f"Every mission year counted as solar-active (the solar maximum NASA and NOAA announced in October "
                     f"2024), solar protons at {round(100 * r['confidence'])} % confidence (ASSUMED, conservative).",
                     "The models' own uncertainty is a factor of 2 or more (ECSS-E-ST-10-04C)."],
        checked_by=by)]
    placed = {p.part_id for p in v.placements} if v is not None else set()
    seen, unrated = set(), []
    for p in run.parts:
        if p.role != "packed" or (placed and p.part_id not in placed) or p.catalog_id in seen:
            continue
        seen.add(p.catalog_id)
        rate = R.RATINGS.get(p.catalog_id or "")
        if rate is None:
            unrated.append(re.sub(r"\s*\(.*\)$", "", p.name))
            continue
        k, src = rate
        ok = k >= need
        items.append(C.PipelineItem(
            key=f"rad.part:{p.catalog_id}", title=f"{p.name}: radiation rating", status="pass" if ok else "fail",
            value=k, unit="krad", limit=f"at least {need:.1f} krad (twice the dose)",
            sentence=(f"Rated {k:g} krad, at least twice the {krad:.1f} krad expected." if ok else
                      f"Rated {k:g} krad, above the {krad:.1f} expected but under the {need:.1f} that NASA's margin "
                      "of 2 asks." if k >= krad else f"Rated {k:g} krad, below the {krad:.1f} krad expected."),
            fix=None if ok else "More shielding around it, or a part rated higher.",
            source=f"the maker's stated value, test basis not given: {src}", checked_by=by))
    if unrated:
        items.append(C.PipelineItem(
            key="rad.unrated", title="Parts with no published rating", status="unproven",
            sentence=f"None published for {_join(unrated, 'and')}.", source="the makers' pages"))
    items.append(see)
    return items, (f"The total dose behind the walls, against each part's published rating with NASA's design margin "
                   f"of {R.MARGIN:g}.")


HARNESS_SOURCE = "route_harness (scikit-image minimum-cost path on the layout's free space)"


def _routes(h: dict) -> list[dict]:
    return [r for r in h.get("routes") or [] if r.get("routed")]


def harness_items(h: dict | None, run: C.RunRecord) -> tuple[list[C.PipelineItem], str]:
    """Verification › Cables: every link has a route, how long the cables are, the busiest point of the channel, and
    what is not routed. Without a result, one line saying the routes are not computed yet."""
    by = verifiers.verifier("harness")
    if not h:
        return [C.PipelineItem(key="harness:none", title="Cable routes", status="not_checked",
                               sentence="Not computed yet (route_harness).",
                               source="not checked yet")], "The cable routes are not computed yet."
    names_by = {p.part_id: p.name for p in run.parts}
    allr = h.get("routes") or []
    ok = _routes(h)
    bad = [r for r in allr if not r.get("routed")]
    assumed = list(h.get("assumptions") or [])
    items = [C.PipelineItem(
        key="harness:routed", title="Every cable has a route", status="pass" if not bad else "fail",
        value=f"{len(ok)} of {len(allr)}", unit="cables",
        sentence=(f"Each of the {len(allr)} power and data cables has a path through the free space, "
                  f"{h.get('clear_mm', 1):g} mm clear of every part, mount and rail." if not bad else
                  f"{len(bad)} of {len(allr)} cables have no path: " +
                  "; ".join(f"{names_by.get(r['from'], r['from'])} to {names_by.get(r['to'], r['to'])} "
                            f"({r.get('problem')})" for r in bad[:3]) + "."),
        source=HARNESS_SOURCE, assumptions=assumed, checked_by=by)]
    if ok:
        total = sum(r["length_mm"] for r in ok)
        wire = sum(r["length_mm"] * r["wires"] for r in ok)
        longest = max(ok, key=lambda r: r["length_mm"])
        items.append(C.PipelineItem(
            key="harness:length", title="Cable length", status="given", value=round(total / 1000, 2), unit="m",
            equation="L = sum of each cable's route; wire = sum of route × conductors",
            inputs=[C.PipelineInput(name=f"{names_by.get(r['from'], r['from'])} to {names_by.get(r['to'], r['to'])} "
                                         f"({r.get('interface') or r['kind']})",
                                    value=r["length_mm"], unit="mm", source=f"{r['wires']} conductors")
                    for r in sorted(ok, key=lambda r: -r["length_mm"])[:8]],
            sentence=(f"{len(ok)} cables, {total / 1000:.2f} m in all and {wire / 1000:.1f} m of wire. The longest "
                      f"runs {longest['length_mm']:.0f} mm, from the {names_by.get(longest['from'], '')} to the "
                      f"{names_by.get(longest['to'], '')}, {longest.get('in_channel_mm') or 0:.0f} mm of it in the "
                      "harness channel."),
            source=HARNESS_SOURCE, assumptions=assumed, checked_by=by))
        from .engine import harness as H
        thick = h.get("channel_thickness_mm")
        n = int(h.get("channel_wires_max") or 0)
        npow = int(h.get("channel_power_wires") or 0)
        b = H.bundle_mm(npow, n - npow)
        if thick and b:
            dia, mean_d, factor = b
            items.append(C.PipelineItem(
                key="harness:bundle", title="The bundle fits the channel", status="pass" if dia <= thick else "fail",
                value=dia, unit="mm", limit=f"at most {thick:g} mm (the channel)",
                equation="D = mean wire diameter × bundle factor for the wire count",
                inputs=[C.PipelineInput(name="wires at the busiest point", value=n, unit=None,
                                        source=f"{npow} power ({H.POWER_AWG} AWG), {n - npow} data ({H.SIGNAL_AWG} AWG)"),
                        C.PipelineInput(name="mean wire diameter", value=mean_d, unit="mm", source=H.WIRE_SOURCE),
                        C.PipelineInput(name="bundle factor", value=factor, unit=None, source=H.GLENAIR_SOURCE)],
                sentence=(f"{n} wires pass the busiest point of the channel, a bundle about {dia:.1f} mm across "
                          f"in the {thick:g} mm channel." + ("" if dia <= thick else
                                                             " It does not fit: the channel needs widening.")),
                source=f"{H.WIRE_SOURCE}; {H.GLENAIR_SOURCE}",
                assumptions=[f"{H.POWER_AWG} AWG for power and {H.SIGNAL_AWG} AWG for data, {H.WIRE_SPEC} wire "
                             "(ASSUMED)", "No overall braid or jacket (Glenair adds 0.025 in and twice the jacket)."],
                checked_by=by))
            items.append(C.PipelineItem(
                key="harness:mass", title="Harness wire mass", status="given", value=H.harness_mass_g(ok), unit="g",
                equation="m = sum of route length × wires × mass per metre",
                sentence=("The wires alone, at the maximum mass the wire tables allow; connectors, ties and shields "
                          "are not counted, nor is this mass in the mass budget yet."),
                source=H.WIRE_SOURCE, assumptions=[f"{H.POWER_AWG} AWG for power and {H.SIGNAL_AWG} AWG for data "
                                                   "(ASSUMED)"], checked_by=by))
    outside = [line.split(":")[0] for line in h.get("not_routed") or [] if "outside the frame" in line]
    other = [line for line in h.get("not_routed") or [] if "outside the frame" not in line]
    if outside:
        items.append(C.PipelineItem(
            key="harness:outside", title="Cables to the parts outside the frame", status="not_checked",
            sentence=(f"{_join(outside, 'and')} sit outside the frame, where the layout does not place them, so "
                      "their cables are not routed."), source=HARNESS_SOURCE))
    for k, line in enumerate(other):
        items.append(C.PipelineItem(key=f"harness:out:{k}", title="Not routed", status="not_checked",
                                    sentence=line if line.endswith(".") else line + ".", source=HARNESS_SOURCE))
    sent = (f"{len(ok)} of {len(allr)} cables routed through the frame; connectors and pin-outs are ASSUMED from "
            "each interface's definition.")
    return items, sent


def _make_harness(h: dict | None) -> C.PipelineItem:
    if not h or not _routes(h):
        return C.PipelineItem(key="make:harness", title="Harness", status="not_checked",
                              sentence="Not designed yet: the cable routes are not computed (route_harness).",
                              source="not designed yet")
    ok = _routes(h)
    total = sum(r["length_mm"] for r in ok) / 1000
    return C.PipelineItem(key="make:harness", title="Harness", status="given", value=len(ok), unit="cables",
                          sentence=(f"{len(ok)} cables routed, {total:.2f} m in all. Connector types, pin-outs and "
                                    "tie-down points are not designed yet."),
                          source=HARNESS_SOURCE, checked_by=verifiers.verifier("harness"))


def _join(xs: list[str], word: str = "or") -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + f" {word} " + xs[-1]


# Battery cycling evidence (docs/agent/live/OPEN-CHECKS-RESEARCH.md, section 2): the maker publishes no cycle life for
# its batteries, so the check compares depth of discharge with the cell maker's stated design maximum and shows other
# cells' published low-Earth-orbit cycling as labelled analogues. No curve is fitted.
DOD_DESIGN_MAX = 0.20
DOD_SOURCE = ("Clyde Space's target design maximum for its lithium-polymer cells (Anderson et al., ESPC 2017, "
              "https://www.e3s-conferences.org/articles/e3sconf/pdf/2017/04/e3sconf_espc2017_07003.pdf)")
CYCLE_ANALOGUES = [
    ("Saft VES16 cells", 20, 27000, "real-time orbit cycling at 20 °C, end of life not reached (Prevot et al., ESPC "
     "2017, https://www.e3s-conferences.org/articles/e3sconf/pdf/2017/04/e3sconf_espc2017_06005.pdf)"),
    ("an Aerospace Corporation 7 Ah lithium-ion battery", 20, 124000, "real-time orbit cycling over 23 years, still "
     "cycling (Zimmerman, Space Power Workshop 2024, https://spw.aerospace.org/files/2024/07/"
     "4_ES1_A.-Zimmerman_Presentation.pdf)")]


def _inp(c: dict, name: str):
    v = ((c or {}).get("inputs") or {}).get(name) or {}
    return v.get("value") if isinstance(v, dict) else None


def _battery_items(a: dict) -> list[C.PipelineItem]:
    """Depth of discharge per eclipse against the cell maker's design maximum, and the charge cycles the mission needs
    against published cycling of other cells (the battery's own cycle life is not published)."""
    calcs = a.get("calcs") or {}
    per = (calcs.get("orbit.period") or {}).get("value")
    yrs = a.get("mission_years")
    out: list[C.PipelineItem] = []
    need = calcs.get("power.energy_need") or {}
    cap = (calcs.get("power.battery") or {}).get("value")
    pe, te, xe = _inp(need, "P_e"), _inp(need, "T_e"), _inp(need, "X_e")
    missing = []
    for t in (calcs.get("power.load_avg") or {}).get("assumptions") or []:
        m = re.search(r"no published power for: (.+?) \(left out\)", str(t))
        if m:
            missing += [x.strip() for x in m.group(1).split(",")]
    if all(isinstance(x, (int, float)) for x in (pe, te, xe, cap)) and cap > 0:
        drawn = pe * te / 60 / xe
        dod = drawn / cap
        room = DOD_DESIGN_MAX * cap * xe / (te / 60) - pe
        status = "fail" if dod > DOD_DESIGN_MAX else ("unproven" if missing else "pass")
        out.append(C.PipelineItem(
            key="power.dod", title="Battery depth of discharge", status=status, value=round(100 * dod, 1),
            unit="%", limit=f"at most {100 * DOD_DESIGN_MAX:g} %",
            equation="DoD = P_e × T_e / X_e / capacity",
            inputs=[C.PipelineInput(name="P_e", value=round(pe, 3), unit="W", source="eclipse load"),
                    C.PipelineInput(name="T_e", value=round(te, 2), unit="min", source="longest eclipse"),
                    C.PipelineInput(name="X_e", value=xe, unit=None, source="power path efficiency in eclipse"),
                    C.PipelineInput(name="capacity", value=cap, unit="Wh", source="the battery's datasheet")],
            sentence=(f"Each eclipse draws {drawn:.2f} Wh, {100 * dod:.1f} % of the {cap:g} Wh battery, under the "
                      f"{100 * DOD_DESIGN_MAX:g} % design maximum."
                      + (f" {_join(missing, 'and')} {'is' if len(missing) == 1 else 'are'} not counted (unpublished); "
                         f"{room:.1f} W more would still fit." if missing else "")),
            source=DOD_SOURCE,
            assumptions=["Divided by the whole eclipse power path's efficiency, which also counts charging losses "
                         "(conservative).", "The 20 % maximum was stated for Clyde Space's lithium-polymer cells; no "
                         "source links them to this battery (ASSUMED to apply)."]))
    if isinstance(per, (int, float)) and yrs:
        n = yrs * 365.25 * 24 * 60 / per
        ev = "; ".join(f"{who} reached {cyc:,} cycles at {d} % depth, {how}" for who, d, cyc, how in CYCLE_ANALOGUES)
        out.append(C.PipelineItem(
            key="power.cycles", title="Battery charge cycles", status="unproven",
            value=round(n, -2), unit="cycles", equation="N = mission years × minutes per year / orbital period",
            inputs=[C.PipelineInput(name="mission", value=yrs, unit="years", source="requirements"),
                    C.PipelineInput(name="T", value=round(per, 2), unit="min", source="orbit.period")],
            sentence=(f"About {round(n, -2):,.0f}, one per orbit. The maker publishes no cycle life; other lithium "
                      "cells did " + " and ".join(f"{cyc:,}" for _, _, cyc, _ in CYCLE_ANALOGUES)
                      + f" at {CYCLE_ANALOGUES[0][1]} % depth (evidence only)."),
            source="V4 count from the Builder's orbit; analogue cycling: " + ev,
            assumptions=["None of these cells is the battery's own cell; they show what lithium cells have done in "
                         "orbit cycling, not what this battery will do."]))
    return out


# V6's closed-form estimates (v6/server/t2s_v6/extra_checks.py, Dadmehr's), in the Verification group each belongs to.
# V6's battery-cycle and radiation-band estimates are left out: _battery_items above and the radiation group (AE8/AP8,
# SHIELDOSE-2) answer the same questions with sources.
V6_ESTIMATES = {"power": ("peak_power", "unpublished_power", "battery_through_orbits"),
                "thermal": ("thermal_cases",), "orbit": ("orbit_life_range",)}
V6_BATTERY_KEYS = ("power.dod", "power.cycles", "v6.battery_soc")
_V6_STATUS = {"estimate_ok": "pass", "estimate_concern": "fail", "no_data": "unproven"}


def _v6_extra_checks():
    import sys
    v6_server = str(paths.REPO / "v6" / "server")
    if v6_server not in sys.path:
        sys.path.insert(0, v6_server)
    try:
        from t2s_v6 import extra_checks
    except ImportError:
        return None
    return extra_checks


def _v6_value(x):
    if isinstance(x, (list, tuple)):
        return " to ".join(f"{_num(v):g}" if isinstance(v, (int, float)) else str(v) for v in x)
    return _num(x) if isinstance(x, (int, float)) else x


def _v6_item(r: dict, fn: str) -> C.PipelineItem:
    return C.PipelineItem(
        key="v6." + r["key"], title=r["title"] + " (estimate)", status=_V6_STATUS.get(r.get("status"), "unproven"),
        value=_v6_value(r.get("value")), unit=r.get("unit") or None, sentence=r.get("sentence") or "",
        equation=r.get("equation"),
        inputs=[C.PipelineInput(name=str(i.get("name")), value=_v6_value(i.get("value")), unit=i.get("unit") or None,
                                source=i.get("source") or "") for i in r.get("inputs") or []],
        assumptions=[str(x) for x in r.get("assumptions") or []],
        source=f"V6 estimate (t2s_v6.extra_checks.{fn}); a first estimate, never part of certification",
        checked_by=verifiers.verifier("v6_estimate"))


def v6_items(a: dict | None, group: str) -> list[C.PipelineItem]:
    """V6's estimates for one Verification group (power, thermal, orbit) on the Builder analysis `a`. An estimate that
    stops is shown as not checked, with the reason; it never shows as a pass."""
    if not a or group not in V6_ESTIMATES:
        return []
    ec = _v6_extra_checks()
    if ec is None:
        return []
    picked = [i.get("id", "") for p in (a.get("picks") or {}).values() for i in (p.get("items") or [])]
    if any(str(x).startswith("lib-") for x in picked):     # a V6 design's library parts: add the library once
        from t2s_v6 import library
        library.install()
    out = []
    for fn in V6_ESTIMATES[group]:
        try:
            r = getattr(ec, fn)(a)
        except Exception as e:  # noqa: BLE001 - shown as not checked, with the reason
            out.append(C.PipelineItem(key=f"v6.{fn}", title=fn.replace("_", " ").capitalize() + " (estimate)",
                                      status="not_checked", sentence=f"V6's estimate stopped ({type(e).__name__}).",
                                      source=f"V6 estimate (t2s_v6.extra_checks.{fn})"))
            continue
        if r:
            out.append(_v6_item(r, fn))
    return out


def _check_title(check: str) -> str:
    return {
        "layout_validated": "Gaps between parts proved",
        "engineering_violations": "No engineering violation",
        "all_parts_placed": "Every part placed",
        "form_factor": "Fits the CubeSat envelope",
        "container": "Fits the box",
        "required_parts": "Every required part flies",
        "required_subsystems": "Every required subsystem flies",
        "max_mass_kg": "Mass within the brief's limit",
        "com_offset_max_mm": "Centre of mass within the brief's limit",
        "min_clearance_mm": "Gap between parts",
    }.get(check, check.replace("_", " ").capitalize())


def _mass_items(mp: C.MassProperties) -> list[C.PipelineItem]:
    items = []
    if mp.com_box_mm:
        inside = all(abs(c) <= b + 1e-9 for c, b in zip(mp.com_mm, mp.com_box_mm))
        items.append(C.PipelineItem(
            key="mass:com_box", title="Centre of mass inside the CDS box", status="pass" if inside else "fail",
            value=", ".join(f"{x:+.1f}" for x in mp.com_mm), unit="mm",
            limit="within ±" + ", ±".join(f"{b:g}" for b in mp.com_box_mm) + " mm",
            sentence=("The centre of mass sits inside the box the CubeSat standard allows around the centre." if inside
                      else "The centre of mass sits outside the box the CubeSat standard allows."),
            source="V4 mass properties; box from CDS Rev 14.1", checked_by=verifiers.verifier("mass")))
    p = mp.principal_kgm2
    diag = [mp.inertia_kgm2[k][k] for k in range(3)]
    box = mp.box_check_kgm2 or []
    hand = ""
    if len(box) == 3:
        f = ", ".join(f"{x:.4f}" for x in box)
        g = ", ".join(f"{x:.4f}" for x in diag)
        why = (" The layout's are smaller because its mass sits nearer the centre than a uniform box's."
               if all(d < b for d, b in zip(diag, box)) else "")
        hand = (f" As a hand check, a uniform box of the same mass and outer size gives {f} kg·m² about x, y and z, "
                f"against the layout's {g}.{why}")
    items.append(C.PipelineItem(
        key="mass:inertia", title="Principal moments of inertia", status="given",
        value=", ".join(f"{x:.4f}" for x in p), unit="kg·m²",
        sentence=("The satellite turns most easily about its first principal axis and least easily about its third; "
                  "the attitude control sizes its wheels and torquers from these." + hand),
        equation="I = Σ [ I_box,i + m_i (|d_i|² E − d_i d_iᵀ) ], then its eigenvalues",
        inputs=[C.PipelineInput(name="M", value=mp.mass_kg, unit="kg", source="included parts and frame")],
        assumptions=mp.assumptions, source=mp.source, checked_by=verifiers.verifier("mass")))
    return items


def _build(run, v, a, by_stage, structure: dict | None = None, fusion_package: str | None = None,
           harness: dict | None = None) -> C.PipelineStage:
    buy = []
    if v is not None and v.bom:
        for row in v.bom:
            buy.append(C.PipelineItem(key=f"bom:{row.part_id}", title=row.name, status="given", value=row.qty,
                                      unit="units", sentence=f"From {row.vendor}." if row.vendor else "",
                                      source=row.source_url or row.mass_source or "the catalog"))
    else:       # nothing packed yet: the parts the run flies, one row per catalog part
        seen: dict[str, list[C.RunPart]] = {}
        for p in run.parts:
            seen.setdefault(p.catalog_id or p.part_id, []).append(p)
        for key, ps in seen.items():
            p = ps[0]
            buy.append(C.PipelineItem(key=f"bom:{key}", title=p.name, status="given", value=len(ps), unit="units",
                                      sentence=f"From {p.vendor}." if getattr(p, "vendor", None) else "",
                                      source=p.source_url or p.mass_source or "the catalog"))
    buy += by_stage.get(("build", "buy"), [])
    make = [
        _make_brackets(structure),
        _make_harness(harness),
    ]
    assemble = [
        C.PipelineItem(key="assemble:record", title="Run record", status="given",
                       sentence="The run's record (generate_build_log) holds the brief, the layouts, the checks and "
                                "their evidence.", source="generate_build_log"),
        C.PipelineItem(key="assemble:fusion", title="Package for Autodesk Fusion",
                       status="given" if fusion_package else "not_checked",
                       value=fusion_package.rsplit("/", 1)[-1] if fusion_package else None,
                       sentence=("The placed meshes, their transforms, the app's results and the fit proof with its "
                                 "checker, with a draft script that loads them into Fusion. Nothing has been run in "
                                 "Fusion yet." if fusion_package else
                                 "Not written yet. export_package writes the placed meshes, the fit proof and a "
                                 "draft import script for Autodesk Fusion."),
                       source=_data_rel(fusion_package) if fusion_package else "not written yet",
                       checked_by=verifiers.verifier("fusion")),
        C.PipelineItem(key="assemble:order", title="Insertion order and tests", status="not_checked",
                       sentence="Not planned yet: the order the parts go in, the tests and the operations.",
                       source="not planned yet"),
    ]
    if run.form_factor != "custom":
        assemble.append(C.PipelineItem(
            key="assemble:deployer", title="Deployer and safety items", status="not_checked",
            sentence=("Not in the design yet. The CubeSat Design Specification asks every CubeSat for at least one "
                      "deployment switch, a remove-before-flight pin and three independent inhibits between the "
                      "battery and its loads; an ISS deployer asks for three deployment switches. The satellite must "
                      "also wait 30 minutes after release before it deploys anything and 45 minutes before it "
                      "transmits. No slot holds these parts, so they are not in the part list, the mass or the "
                      "layout. Some frames include deployment switches and some power boards the inhibits: check yours."),
            source="CubeSat Design Specification Rev 14.1 (Cal Poly); NanoRacks CubeSat Deployer interface document"))
    groups = [_group("build", "buy", buy, "The parts with their makers and sources." if buy else "No layout yet.",
                     "given"),
              _group("build", "make", make, (
                  ("Brackets are settled and the cables are routed; their connectors are not designed yet."
                   if make[1].status != "not_checked" else "Brackets are settled; the harness is not designed yet.")
                  if make[0].status != "not_checked" else "Nothing to make is designed yet."),
                  "given" if all(i.status != "not_checked" for i in make) else "not_checked"),
              _group("build", "assemble", assemble, "Only the record is written.", "not_checked")]
    return C.PipelineStage(key="build", n=6, title="Build package", status="not_checked",
                           answer=(("Buy list and Fusion package" if fusion_package else "Buy list only")
                                   if buy else "Not started"),
                           sentence=(("The buy list is ready, the brackets are settled and the cables are routed. "
                                      "How to assemble is not planned yet." if make[0].status != "not_checked" and
                                      make[1].status != "not_checked" else
                                      "The buy list is ready and the brackets are settled. The harness and how to "
                                      "assemble are not designed yet." if make[0].status != "not_checked" else
                                      "The buy list is ready. What to make and how to assemble are not designed yet.")
                                     if buy else "Waits for a layout."),
                           groups=groups)


def _data_rel(p: str) -> str:
    """A file in the V4 data folder, named from that folder (never a home path on screen)."""
    from pathlib import Path
    try:
        return "the data folder's " + str(Path(p).resolve().relative_to(paths.data_dir().resolve()))
    except ValueError:
        return Path(p).name


def _headline(stages: list[C.PipelineStage], run: C.RunRecord, planned: bool = False) -> str:
    by = {s.key: s for s in stages}
    lay, ver, sub = by["layout"], by["verification"], by["subsystems"]
    whole = "the whole design" if run.envelope.container is not None else "the whole satellite"
    if lay.status == "running" or planned:
        fails = sum(1 for s in (sub, ver) for g in s.groups for i in g.items if i.status == "fail")
        lead = ("Not packed yet" if planned else "The parts are being packed") + "; the fit checks follow on the layout."
        return lead + (f" Already, {_plural(fails, 'check')} on the parts and {whole} "
                       f"{'fails' if fails == 1 else 'fail'}." if fails else
                       " No check on the parts fails so far." if sub.status != "not_applicable" else "")
    fails = sum(1 for s in (sub, ver) for g in s.groups for i in g.items if i.status == "fail")
    unproven = sum(1 for s in (sub, ver) for g in s.groups for i in g.items if i.status == "unproven")
    open_ = [g.title.lower() for g in ver.groups if g.status == "not_checked"]
    open_ += [_first_lower(i.title) for g in ver.groups if g.status != "not_checked" for i in g.items
              if i.status == "not_checked"]
    first = "The layout fits" if lay.status == "pass" else "The layout does not fit every part"
    out = (f"{first}, but {_plural(fails, 'check')} on the parts and {whole} "
           f"{'fails' if fails == 1 else 'fail'}." if fails else
           f"{first}, and no check on the parts or {whole} fails.")
    if unproven:
        out += f" {unproven} more {'lacks' if unproven == 1 else 'lack'} the published data to decide."
    if open_:
        out += f" Nothing checks {_join(open_)} yet."
    return out
