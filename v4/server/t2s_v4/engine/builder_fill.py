"""Fill what a brief leaves out the way V3 does: V3's Builder engine, called in process (docs/agent/03-v4-parity.md).

Many Phase 1 briefs were written for V3, whose Builder fills every slot the brief does not name (OBC, ADCS, power,
radios, the frame). The rules proposer keeps the brief's own catalog parts and, only for a subsystem the brief
requires (`constraints.required_subsystems`) but names no part for, adds what V3's Builder recommends for that
subsystem's slots. It also takes the Builder's frame when the brief names none. This is the deterministic proposer:
keyword rules, documented defaults and catalog ranking, no LLM. Deterministic code still certifies every layout.

The design is built exactly as the V3 benchmark adapter builds it over HTTP (benchmarks/backends/v3.py), with the same
pure Builder functions the API routes call (api/builder.py: create_design, defaults, prefs, selection, analysis):
  new_design -> intake.apply_statement(mission_summary) -> questions.accept_defaults -> prefs (size and sliders)
  -> selections from benchmarks.backends.v3.plan_slots -> engine.analyse.
Nothing is stored: no BuilderStore, no ProjectStore, no send() (which writes data/projects).

A filled part must have a published mass, and a published full size when it is packed, so that V4 can account for
it; a pick without one is left out and the reason says so. When that leaves a subsystem with no part, it stays
missing and required_subsystems fails (as a "not found", never as proof the brief is infeasible).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import paths

paths.ensure_import_paths()

from benchmarks.brief import Brief, CatalogPart  # noqa: E402

SIZE_U = {"3U": 3, "6U": 6, "12U": 12}


@dataclass
class Fill:
    catalog_id: str
    qty: int
    slot: str
    subsystem: str
    reason: str


@dataclass
class FillResult:
    added: list[Fill] = field(default_factory=list)      # parts for subsystems the brief requires but names none for
    frame: Fill | None = None                            # the Builder's frame, when the brief names none
    left_out: list[str] = field(default_factory=list)    # plain sentences: Builder picks V4 could not take
    missing: list[str] = field(default_factory=list)     # required subsystems still without a part
    size_u: float | None = None                          # the size the Builder designed for


def builder_design(brief: Brief, form_factor: str) -> tuple[dict, dict]:
    """(design, analysis): V3's Builder design for this brief at this size, built in memory as the V3 adapter does."""
    from benchmarks.backends.v3 import V3Backend, plan_slots, slot_categories
    from t2s.builder import catalog as K
    from t2s.builder import engine, questions
    from t2s.builder import recommend as rc
    from t2s.builder.intake import apply_statement
    from t2s.builder.model import new_design

    d = new_design(f"v4 {brief.id}", "")
    d, _ = apply_statement(d, brief.mission_summary)
    questions.accept_defaults(d, False)
    body = V3Backend._prefs_body(brief)            # the sliders and lifetime the adapter PATCHes to /prefs
    prefs = dict(d.get("prefs") or {})
    for k in rc.SLIDERS:                           # as api/builder.py prefs(): clamped to 0..1
        if k in body:
            prefs[k] = min(1.0, max(0.0, float(body[k])))
    if body.get("lifetime_years") is not None:
        prefs["lifetime_years"] = min(15.0, max(0.1, float(body["lifetime_years"])))
    d["prefs"] = prefs
    d["size_u"] = SIZE_U[form_factor]
    typed = [(p, K.by_id(p.catalog_id)["category"]) for p in brief.required_parts
             if isinstance(p, CatalogPart) and K.by_id(p.catalog_id)]
    assigned, _ = plan_slots(typed, slot_categories())   # the parts that found a slot (all of them, usually)
    for p, slot in assigned:
        d.setdefault("selections", {})[slot] = {"component": p.catalog_id, "qty": p.qty}
    return d, engine.analyse(d)


def _usable(c: dict, place: str) -> str | None:
    """Why V4 cannot take this Builder pick, or None when it can."""
    from t2s.builder import catalog as K
    if K.mass_kg(c) is None:
        return "the catalog publishes no mass for it"
    if place == "internal" and K.dims_mm(c) is None:
        return "the catalog publishes no full size for it, so V4 cannot pack its shape"
    return None


def fill(brief: Brief, form_factor: str, present: set[str], have_ids: set[str], need_frame: bool) -> FillResult:
    """What V3's Builder adds for each required subsystem in neither `present` nor covered by a frame, and the
    Builder's frame when `need_frame`. `have_ids`: catalog ids already in the design (never added twice)."""
    from t2s.builder import catalog as K
    from t2s.builder.recommend import SLOT

    from .parts import SUBSYSTEM_SLOTS, frame_fits
    want = [s for s in brief.constraints.required_subsystems if s not in present and s != "structure"]
    out = FillResult()
    if not want and not need_frame:
        return out
    _, a = builder_design(brief, form_factor)
    out.size_u = a.get("size_u")
    picks = a.get("picks") or {}
    taken = set(have_ids)
    filled: dict[str, Fill] = {}      # catalog id -> the Fill that already took it (for another slot)
    for sub in want:
        got = []
        for slot in SUBSYSTEM_SLOTS[sub]:
            p = picks.get(slot)
            if not p or not p.get("items"):
                continue
            place = p.get("place") or SLOT[slot].place
            for it in p["items"]:
                c = K.by_id(it["id"])
                label = SLOT[slot].label.lower()
                if c is None:          # the user's own payload block (a placeholder, not a catalog part)
                    out.left_out.append(f"V3's Builder would fly a placeholder block in the {label} slot for "
                                        f"{sub}; it is not a catalog part, so V4 leaves it out.")
                    continue
                if c["id"] in filled:  # the Builder picked the same part for a second slot: fly both units
                    filled[c["id"]].qty += int(it["qty"])
                    continue
                if c["id"] in taken:   # the brief already names it
                    continue
                why_not = _usable(c, place)
                name = f"{c['manufacturer']} {c['product']}"
                if why_not:
                    out.left_out.append(f"V3's Builder also recommends {name} for the {label} slot; V4 leaves it "
                                        f"out because {why_not}.")
                    continue
                got.append(Fill(catalog_id=c["id"], qty=int(it["qty"]), slot=slot, subsystem=sub,
                                reason=(f"The brief requires {sub} and names no part for it, so the rules proposer "
                                        f"takes V3's Builder pick for the {label} slot.")))
                filled[c["id"]] = got[-1]
                taken.add(c["id"])
        if got:
            out.added += got
        else:
            out.missing.append(sub)
    if need_frame:
        p = picks.get("structure") or {}
        for it in p.get("items") or []:
            c = K.by_id(it["id"])
            if c is not None and frame_fits(c, form_factor) and K.mass_kg(c) is not None:
                out.frame = Fill(catalog_id=c["id"], qty=1, slot="structure", subsystem="structure",
                                 reason=(f"The brief names no {form_factor} frame, so the rules proposer takes V3's "
                                         "Builder pick for the structure slot (not packed)."))
                break
    return out
