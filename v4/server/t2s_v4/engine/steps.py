"""Real step data (contract t2s-steps/1): what the packer actually did, recorded while it packs a variant.

V3 is imported read-only, so nothing under backend/ changes. V3's bench/variants.run_variant builds its counting
evaluator by the module-level name `Counter`; `recording()` swaps that name, for the length of one run_variant call,
for a subclass whose `_observe` does what V3's does and then, when the best candidate changed, keeps a snapshot of
it (the evaluation count, (CV, g), the decoded poses and the few Stage 2 facts the notes need). The candidate is
already decoded at that point, so recording costs a list copy per improvement and no extra decode. The swap is
reference-counted under a lock and the recorder is thread-local, so concurrent inline runs and pool workers each
record only their own search.

After the search the worker thins the improvements (`thin`: at most MAX_FRAMES, always the first and the last, the
rest evenly spaced) and turns only the kept ones into pose rows with worker.layout_rows, the function that turns
the final best into the variant's geometry. The parent (`build`) turns those rows into contract placements with
certify.placements_from, the function that makes the variant's placements, so the last frame equals the stored
final layout exactly.

Placement order: Stage2Model.decode places the PC/104 stack boards first (stack_layout, fixed pitch from an end
plate), then the box decoder's compiled kernel places the other parts one at a time in key order (argsort of the
order keys), each against the parts already placed. Its pose list keeps that order and the variant's placements
keep the pose list's order, so the placement order is the decoder's real sequence. After the last part, every part
but the stack boards moves together along Z by the centre-of-mass shift (Stage2Model._com_shift), and the brackets
are chosen; the frames show each part where it ended up, and `how` says so with the shift in mm. (V4 builds its
records with no PC/104 tag, as V3's Builder send does, so today no V4 layout has a stack; the stack case is handled
for when one does.) The worker also returns the key order of the final best (`key_order`) so a test can check the
recorded order against the order the evaluator handed the decoder.
"""
from __future__ import annotations

import contextlib
import re
import threading
from dataclasses import dataclass, field

import numpy as np

from .. import paths

paths.ensure_import_paths()

SCHEMA = "t2s-steps/1"
MAX_FRAMES = 60

_TLS = threading.local()
_LOCK = threading.Lock()
_STATE: dict = {"depth": 0, "orig": None, "cls": None}


@dataclass
class Improvement:
    """One improvement of the best candidate, as the search saw it."""
    evals: float                     # box-decode equivalents used when it was found
    cv: float
    g: float
    poses: list                      # [(part_id, orient, t)] in the decoder's order (bare-part representatives)
    pad_orients: dict                # part_id -> the orientation the decoder chose (Stage2Model meta["pad_orients"])
    unplaced: list
    unmounted: list = field(default_factory=list)
    overflow_mm: float = 0.0
    com_shift_mm: float | None = None
    com_mm: list | None = None
    stack_ids: list = field(default_factory=list)
    keys: np.ndarray | None = None   # the candidate's random keys (the evaluator copied them; never changed after)


def _snapshot(used: float, c) -> Improvement:
    meta = c.meta or {}
    return Improvement(evals=float(used), cv=float(c.cv), g=float(c.g), poses=list(c.poses),
                       pad_orients=dict(meta.get("pad_orients") or {}), unplaced=list(c.unplaced),
                       unmounted=list(meta.get("unmounted") or []), overflow_mm=float(meta.get("overflow_mm") or 0.0),
                       com_shift_mm=meta.get("com_shift_mm"), com_mm=(c.raw or {}).get("com"),
                       stack_ids=list(meta.get("stack_ids") or []), keys=c.keys)


def _recording_class(base):
    class RecordingCounter(base):
        """V3's Counter, plus a snapshot of the best candidate each time it improves (when a recorder is active
        on this thread)."""

        def _observe(self, c):
            prev = self.best
            super()._observe(c)
            rec = getattr(_TLS, "rec", None)
            if rec is None:
                return
            live = getattr(_TLS, "live", None)
            if self.best is not prev:
                rec.append(_snapshot(self.used, self.best))
                if live is not None:
                    live.improved(rec[-1])
            elif live is not None and live.pending is not None:
                live.tick()

    RecordingCounter.__qualname__ = RecordingCounter.__name__ = "RecordingCounter"
    return RecordingCounter


@contextlib.contextmanager
def recording(enabled: bool = True, live=None):
    """Record every improvement of the best candidate in run_variant calls made on this thread. Yields the list the
    improvements are appended to (None when disabled). `live` (an engine.live.LiveWriter) also gets each improvement,
    and a tick on every evaluation while one waits, to write the live lines of t2s-live-steps/1."""
    if not enabled:
        yield None
        return
    from t2s.bench import variants as V
    with _LOCK:
        if _STATE["depth"] == 0:
            _STATE["orig"] = V.Counter
            if _STATE["cls"] is None or _STATE["cls"].__bases__[0] is not V.Counter:
                _STATE["cls"] = _recording_class(V.Counter)
            V.Counter = _STATE["cls"]
        _STATE["depth"] += 1
    rec: list[Improvement] = []
    prev, prev_live = getattr(_TLS, "rec", None), getattr(_TLS, "live", None)
    _TLS.rec, _TLS.live = rec, live
    try:
        yield rec
    finally:
        _TLS.rec, _TLS.live = prev, prev_live
        with _LOCK:
            _STATE["depth"] -= 1
            if _STATE["depth"] == 0:
                V.Counter = _STATE["orig"]


def thin(n: int, cap: int | None = None) -> list[int]:
    """Indices (0-based) of the frames kept out of n: all when n <= cap (default MAX_FRAMES), else cap of them, the
    first and the last always and the rest evenly spaced."""
    cap = MAX_FRAMES if cap is None else cap
    if n <= cap:
        return list(range(n))
    if cap <= 1:
        return [n - 1]
    return sorted({int(round(x)) for x in np.linspace(0, n - 1, cap)})


def certifier_com(recs: dict, poses) -> list[float] | None:
    """The centre of mass of the placed parts as the certifier computes it (certify.assess from
    worker.validate_layout's mass properties): each part's catalog mass at its mesh centre of mass, rotated and moved
    to its pose. None when a placed part has no mass properties, where the certifier says NOT ASSESSABLE."""
    from t2s.core.rotations import ROTATIONS_F
    from t2s.objectives.metrics import part_phys
    if not poses:
        return None
    m, acc = 0.0, np.zeros(3)
    for pid, o, t in poses:
        ph = part_phys(recs[pid])
        if ph is None:
            return None
        m += float(ph.mass_kg)
        acc += float(ph.mass_kg) * (ROTATIONS_F[int(o)] @ ph.com_can_mm + np.asarray(t, float))
    return (acc / m).tolist() if m > 0 else None


def com_excess(com: list[float] | None, com_box) -> tuple[float, str] | None:
    """How far the centre of mass is outside its box along the axis where it is furthest out, and that axis, as the
    certifier's engineering check reports it (one axis, never a sum). None when it is inside, or there is no box."""
    if com is None or com_box is None:
        return None
    ex = [abs(com[k]) - float(com_box[k]) for k in range(3)]
    k = max(range(3), key=lambda i: ex[i])
    return (round(ex[k], 2), "xyz"[k]) if ex[k] > 1e-9 else None     # rounded as the certifier's hint is


def worker_payload(recs: dict, rec: list[Improvement], evals_total: float, com_box=None) -> dict:
    """What the worker sends back: the kept improvements as pose rows and world boxes (worker.layout_rows), with
    how many were recorded and the seconds this conversion took (record_s). Plain JSON. `com_box` is the
    centre-of-mass box half-widths the certifier uses for this variant (the CDS box of its size, or a custom
    container's own box, or None when it has none); each kept improvement's centre of mass is measured the
    certifier's way (certifier_com, com_excess), not with the search's own mass estimates, so the last frame says
    what the certifier says of the final layout."""
    import time

    from .worker import layout_rows
    t0 = time.perf_counter()
    keep = thin(len(rec))
    out = []
    for i in keep:
        imp = rec[i]
        rows, world = layout_rows(recs, imp.poses, imp.pad_orients)
        ce = com_excess(certifier_com(recs, imp.poses), com_box)
        out.append({"index": i + 1, "evals": imp.evals, "cv": imp.cv, "g": imp.g if np.isfinite(imp.g) else None,
                    "poses": rows, "world": world, "unplaced": imp.unplaced, "unmounted": imp.unmounted,
                    "overflow_mm": imp.overflow_mm, "com_out_mm": ce[0] if ce else None,
                    "com_out_axis": ce[1] if ce else None, "com_measure": "certifier",
                    "com_shift_mm": imp.com_shift_mm})
    last = rec[-1] if rec else None
    ids = list(recs)
    # The order the evaluator hands the decoder (brkga.Evaluator.evaluate: argsort of the first n keys), as a check
    # on the recorded placement order.
    key_order = [ids[i] for i in np.argsort(last.keys[:len(ids)], kind="stable")] if last is not None else []
    return {"recorded": len(rec), "evals_total": float(evals_total), "improvements": out,
            "stack_ids": list(last.stack_ids) if last else [], "key_order": key_order,
            "record_s": round(time.perf_counter() - t0, 4)}


# ============================================================================================ the stored document
PACKER_HOW = {   # named as people read them (names.py); the internal name stays in parentheses, the detail
    "V1": "The Builder packer (internally V1) builds one layout per part order (largest smallest side first, then "
          "random orders), trying every allowed orientation of each part, and keeps the best.",
    "V4": "The Search packer (internally V4, a BRKGA) breeds better part orders and orientations and polishes the best "
          "few with small moves (local search).",
}
#: the same sentences as records before 2026-11-16 stored them; plain_packers swaps them on read
_OLD_PACKER_HOW = {
    "V1": "The V1 packer builds one layout per part order (largest smallest side first, then random orders), trying "
          "every allowed orientation of each part, and keeps the best.",
    "V4": "The V4 packer evolves a population of part orders and orientations (BRKGA) and polishes the best few "
          "with small moves (local search).",
}


def packer_how(packer: str) -> str:
    """The sentence on what a packer does: the two defaults' own words, else the packer catalog's (t2s_v4.packers)."""
    if packer in PACKER_HOW:
        return PACKER_HOW[packer]
    from ..packers import how
    return how(packer)


def plain_packers(doc: dict) -> dict:
    """A steps document stored before the packers had plain names gets today's wording in search.how."""
    se = doc.get("search") or {}
    how = se.get("how") or ""
    new = how
    for k, old in _OLD_PACKER_HOW.items():
        new = new.replace(old, PACKER_HOW[k])
    return doc if new == how else {**doc, "search": {**se, "how": new}}


def _num(x: float) -> str:
    return f"{x:,.0f}" if abs(x) >= 100 else f"{x:g}"


def _plain(d: float) -> str:
    """An absolute change as a plain decimal, never a percentage or an exponent: 0.0000056."""
    a = abs(d)
    if a <= 0:
        return "0"
    import math
    places = min(12, max(4, 1 - math.floor(math.log10(a))))
    return f"{a:.{places}f}".rstrip("0").rstrip(".")


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _ordinal(k: int) -> str:
    return {1: "First", 2: "Second", 3: "Third", 4: "Fourth", 5: "Fifth", 6: "Sixth", 7: "Seventh", 8: "Eighth",
            9: "Ninth", 10: "Tenth"}.get(k, f"Number {k}")


def _improvement_note(imp: dict, recorded: int, prev: dict | None = None) -> str:
    """One short line on what this improvement is; `prev` is the kept improvement before it."""
    head = f"Improvement {imp['index']} of {recorded}, after {_num(imp['evals'])} evaluations."
    if imp["index"] == 1:
        head = f"Improvement 1 of {recorded}, the first layout the search tried."
    problems = []
    if imp["unplaced"]:
        problems.append(f"{_plural(len(imp['unplaced']), 'part')} left out")
    if imp["unmounted"]:
        problems.append(f"{_plural(len(imp['unmounted']), 'part')} no bracket can hold")
    if imp["overflow_mm"] > 0:
        problems.append(f"{imp['overflow_mm']:.1f} mm past the end plate")
    if imp.get("com_out_mm"):
        box = imp.get("com_box_name") or "the CDS box"
        if imp.get("com_measure") == "certifier":
            problems.append(f"the centre of mass {imp['com_out_mm']:.1f} mm outside {box} along {imp['com_out_axis']}")
        else:   # a payload from before the certifier's measure: the search's own sum over the axes, said so
            problems.append(f"the centre of mass {imp['com_out_mm']:.1f} mm outside {box} by the search's own "
                            "estimate, all axes added")
    if problems:
        body = " It still has " + ", ".join(problems[:-1]) + (" and " if len(problems) > 1 else "") + problems[-1] + "."
    elif imp["cv"] > 0:
        body = (f" The search's own estimate still counts a rule broken (a violation of {imp['cv']:.3g}), though the "
                "certifier's measure finds nothing outside its limits." if imp.get("com_measure") == "certifier" else
                f" Its constraint violation is {imp['cv']:.3g}.")
    else:
        g = imp.get("g")
        pg = prev.get("g") if prev is not None and prev["cv"] == 0 else None
        # a custom container has no brackets, and its centre-of-mass box is the brief's (or there is none)
        custom = bool(imp.get("custom"))
        placed = "placed" if custom else "placed and held"
        inside = ("" if imp.get("no_com_box") else
                  f" the centre of mass is inside {imp.get('com_box_name') or 'the CDS box'}")
        if g is None:
            body = f" Every part is {placed}" + (f", and{inside}." if inside else ".")
        elif pg is None:
            body = (f" Every part is {placed}" + (f" and{inside}" if inside else "") + ", the first such layout "
                    f"shown. Its search score is {g:.6g} (lower is better).")
        else:
            body = f" The search score drops by {_plain(pg - g)} to {g:.6g} (lower is better)."
    return head + body


def _frame_note(k: int, n: int, pid: str, name: str, pl, stack: list[str], mounts: dict, shift: float = 0.0) -> str:
    """Where the packer first put the part: its final box less the centre-of-mass shift (the stack boards do not
    shift), as the why facts and the browser's steps give it."""
    dz = 0.0 if pid in stack else shift
    lo, hi = pl.world_min_mm[2] - dz, pl.world_max_mm[2] - dz
    where = f"from z {lo:.1f} to {hi:.1f} mm"
    if pid in stack:
        return (f"{_ordinal(k)} of {n}. {name} goes in with the PC/104 stack (board {stack.index(pid) + 1} of "
                f"{len(stack)}), {where}.")
    m = mounts.get(pid) or {}
    how = m.get("how") or ""
    held = ""
    if m and not m.get("ok"):
        held = ", but no bracket can hold it there"
    elif " to the " in how:
        held = f", fixed to the {how.split(' to the ', 1)[1].rsplit(' (', 1)[0]}"
    return f"{_ordinal(k)} of {n}. {name} goes in {where}{held}."


def build(packer: str, seed: int, budget_evals: float, payload: dict, placements: list, geometry: dict,
          names: dict) -> dict:
    """The steps document stored as variants/<vid>/steps.json: GetStepsOut without run_id and variant_id, plus
    record_s (seconds spent turning the recorded improvements into rows, for the overhead report)."""
    from . import certify as E
    meta = geometry.get("meta") or {}
    stack = [p for p in payload.get("stack_ids") or [] if p in {pl.part_id for pl in placements}]
    mounts = meta.get("mounts") or {}
    order = [pl.part_id for pl in placements]
    n = len(order)
    shift = float(meta.get("com_shift_mm") or 0.0)
    frames = [{"part_id": pl.part_id, "pose": pl.model_dump(mode="json"),
               "note": _frame_note(k, n, pl.part_id, names.get(pl.part_id, pl.part_id), pl, stack, mounts, shift)}
              for k, pl in enumerate(placements, 1)]
    how = ("This is the order the decoder placed the parts in. "
           + (f"The {_plural(len(stack), 'PC/104 stack board')} went in first, at fixed spacing from an end plate. "
              if stack else "")
           + ("Each other part" if stack else "Each part")
           + (" went in one at a time, at the free corner point that keeps the used length shortest, against the "
              "parts already placed. " if geometry.get("container") else
              " went in one at a time, at the free corner point that keeps the used length shortest where a bracket "
              "can reach it, against the parts already placed. "))
    from .why import how_shift
    how += how_shift(shift, bool(stack)) + " "         # the steps show where the packer first put each part
    unplaced = geometry.get("unplaced") or []
    if unplaced:
        how += f"{_plural(len(unplaced), 'part')} could not be placed and {'is' if len(unplaced) == 1 else 'are'} " \
               "not in the order."
    recorded = int(payload.get("recorded") or 0)
    custom = bool(geometry.get("container"))
    box_name = "the brief's centre-of-mass box" if custom else "the CDS box"
    imps, prev = [], None
    for imp in payload.get("improvements") or []:
        imp = {**imp, "com_box_name": box_name, "custom": custom,
               "no_com_box": custom and not (geometry.get("container") or {}).get("com_box_mm")}
        pls = E.placements_from(imp["poses"], imp["world"])
        imps.append({"index": imp["index"], "evals": imp["evals"], "score": {"cv": imp["cv"], "g": imp["g"]},
                     "placed": [p.part_id for p in pls], "poses": {p.part_id: p.model_dump(mode="json") for p in pls},
                     "note": _improvement_note(imp, recorded, prev)})
        prev = imp
    kept = len(imps)
    dropped = recorded - kept
    rules = ("parts left out and the centre of mass outside the brief's box, as the search estimates them" if custom
             else "parts left out, parts no bracket can hold, length past the end plate, centre of mass outside the "
                  "CDS box, as the search estimates them")
    search_how = (packer_how(packer) + " An improvement is a layout better than every layout the search had "
                  f"tried before it, first by fewer violations ({rules}), then by a lower weighted score. Each "
                  "frame's note measures the centre of mass the certifier's way. "
                  f"The search spent {_num(float(payload.get('evals_total') or 0))} evaluations (box-decode "
                  f"equivalents) and found {_plural(recorded, 'improvement')}. ")
    search_how += ("None was recorded." if recorded == 0 else "It is kept." if recorded == 1 else
                   f"All {kept} are kept." if dropped == 0 else
                   f"{kept} are kept, the first and the last always and the rest evenly spaced, so {dropped} are "
                   "left out.")
    from .why import explain
    return explain({"schema": SCHEMA, "available": True, "reason": None, "packer": packer, "seed": seed,
            "budget_evals": budget_evals,
            "placement": {"order": order, "is_decoder_order": True, "how": how.strip(), "frames": frames},
            "search": {"evals_total": float(payload.get("evals_total") or 0), "improvements": imps,
                       "recorded": recorded, "kept": kept, "dropped": dropped, "how": search_how},
            "record_s": payload.get("record_s")}, geometry, names, stack)


_LEGACY_COM = re.compile(r"the centre of mass (\d+(?:\.\d+)?) mm outside the CDS box(?! along)(?!, by)(?! by)")


def reconcile(doc: dict, variant) -> dict:
    """A steps document written before the notes measured the centre of mass the certifier's way (they gave the
    search's own excess, added over the axes, so the last frame disagreed with the certifier's check of the same
    layout). The last frame is the stored final layout, so its note takes the certifier's own number and axis from the
    variant's engineering failure; the other frames say plainly that theirs is the search's own estimate. A document
    written since is returned unchanged."""
    se = doc.get("search") or {}
    imps = se.get("improvements") or []
    if not any(_LEGACY_COM.search(str(i.get("note") or "")) for i in imps):
        return doc
    hint = None
    for f in getattr(variant, "failures", None) or []:
        h = getattr(f, "hint", None)
        if getattr(f, "check", None) == "engineering_violations" and getattr(f, "unit", None) == "mm" and h is not None \
                and h.axis and h.mm is not None and getattr(f, "measured", None) not in (None, 0.0):
            hint = h
            break
    out = []
    for k, imp in enumerate(imps):
        note = str(imp.get("note") or "")
        if k == len(imps) - 1:
            if hint is not None:
                note = _LEGACY_COM.sub(f"the centre of mass {hint.mm:.1f} mm outside the CDS box along {hint.axis[1:]}",
                                       note)
            else:   # the certifier finds it inside the box: the last frame cannot say otherwise
                note = re.sub(r"(?:, | and )?the centre of mass \d+(?:\.\d+)? mm outside the CDS box(?! along)", "",
                              note).replace("It still has .", "").replace("It still has  and ", "It still has ")
                note = re.sub(r" It still has \.?$", "", note.strip())
        else:
            note = _LEGACY_COM.sub(r"the centre of mass \1 mm outside the CDS box by the search's own estimate, all axes "
                                   "added", note)
        out.append({**imp, "note": note})
    return {**doc, "search": {**se, "improvements": out}}


def unavailable(reason: str, packer: str | None = None, seed: int | None = None,
                budget_evals: float | None = None) -> dict:
    """A steps answer with nothing to replay, and why."""
    return {"schema": SCHEMA, "available": False, "reason": reason, "packer": packer, "seed": seed,
            "budget_evals": budget_evals,
            "placement": {"order": [], "is_decoder_order": False, "how": reason, "frames": []},
            "search": {"evals_total": 0, "improvements": [], "recorded": 0, "kept": 0, "dropped": 0, "how": reason}}
