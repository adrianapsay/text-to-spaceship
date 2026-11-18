"""Why each part went where it did: plain facts per placement frame of a steps record (t2s-steps/1, additive).

Adrian, 2026-11-16: "i think a big part of this project is understanding how the parts are packed as well." The steps
record already has the decoder's real order and each part's final pose; this adds, per frame, what the recorded poses
show and nothing else:

* where the decoder put the part (`decoded_min_mm` / `decoded_max_mm`): the final box less the centre-of-mass shift
  that moved every part but the PC/104 stack boards along z after the last part went in (Stage2Model.shifted), so the
  facts below describe the moment the part went in, not the layout after the shift;
* what it touches there (`touches`): the container's walls and end plates, the frame's corner rails and harness channel,
  and the parts placed before it, each on one face of the part, at the clearance the packer keeps (within
  CONTACT_TOL_MM; "touches" means "at the required gap", never in contact);
* whether it is turned from its catalog orientation (orientation index 0 is the catalog's own axes), as a fact only:
  V3 reports the bracket-side orientation for nearly every CubeSat part, so in a sentence it would say nothing;
* its bracket (CubeSat frames only), from the certifier's mount record;
* the used length after it goes in: from the inside face of the bottom end plate (or a custom container's -z wall) to
  the top of the highest part so far, the length the decoder keeps shortest, against the room's inside length.

One plain `sentence` says it. Walls are named as the screens' default isometric view shows them (looking along
(1, -1, 1), z up, as v4/frontend/src/story.ts WALL_WORDS): -y the near left wall, +x the near right wall, +y the far
right wall, -x the far left wall, -z the bottom end plate (a custom container's floor), +z the top end plate (its
ceiling). The axis stays in `touches[].side` and the bracket's own `how`, the detail one click away. The packer does not record the corners it rejected, so nothing here compares this
corner with another one. `explain` is used when the record is written (steps.build) and again when an older record is
read (service.get_steps), so a run recorded before this module existed gets the same facts from its stored poses.

The rule (backend/src/t2s/decoders/box_decoder.py, read-only): each part, in key order, goes to the extreme point
(free corner) with the lowest merit, top_new * 1e3 + bottom z + 1e-3 * (wall or axis distance): the used length
first, then the lowest position. On a CubeSat frame a position where only an end plate holds the part costs as much
as 50 mm of length, and one where no bracket reaches costs more than any position a bracket reaches.
"""
from __future__ import annotations

import re

CONTACT_TOL_MM = 0.05     # a face counts as touching when its gap is within this of the required clearance
MIN_FACE_MM = 0.5         # ... and the two faces overlap by at least this much in both other directions
PART_GAP_MM = 2.2         # V3 Stage 2 clearances (engine.container keeps the same defaults)
WALL_GAP_MM = 1.2

_AX = "xyz"


def short_name(name: str) -> str:
    """'Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)' -> 'Xiphos Q7 processor card'."""
    s = re.sub(r"\s*\([^()]*\)", "", name or "")
    return re.sub(r"\s+", " ", s).strip() or (name or "")


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


WALL_WORDS = {"-y": "near left wall", "+x": "near right wall", "+y": "far right wall", "-x": "far left wall"}


def _face_name(face: str, custom: bool) -> str:
    """The plain name of a container face, as the default view shows it: 'the far left wall', 'the bottom end plate',
    'the floor' (a custom container)."""
    if face == "-z":
        return "the floor" if custom else "the bottom end plate"
    if face == "+z":
        return "the ceiling" if custom else "the top end plate"
    return f"the {WALL_WORDS[face]}"


def _plain_target(label: str, custom: bool) -> str:
    """A V3 mount target label ('+y wall', '-z end plate', 'corner rail +x+y (-x)') in plain words."""
    m = re.match(r"([+-][xyz]) (wall|end plate)$", label.strip())
    if m:
        return _face_name(m.group(1), custom)
    if label.startswith("corner rail"):
        return "a corner rail"
    return label


def plain_axes(text: str, custom: bool = False) -> str:
    """V3's mount lines in the wall words the screens use: 'to the +y wall' -> 'to the far right wall', 'the corner
    rail +x+y (-x)' -> 'a corner rail', 'its mounting side (+x)' -> 'its mounting side (toward the near right wall)'.
    The axis stays in the structured fields."""
    s = re.sub(r"(?:the )?corner rail [+-][xyz][+-][xyz] \([+-][xyz]\)", "a corner rail", text or "")
    s = re.sub(r"the ([+-][xyz]) (?:wall|end plate)", lambda m: _face_name(m.group(1), custom), s)
    s = re.sub(r"mounting side \(([+-][xyz])\)", lambda m: f"mounting side (toward {_face_name(m.group(1), custom)})", s)
    s = re.sub(r"to the a corner rail", "to a corner rail", s)
    return s


def plain_note(note: str, custom: bool) -> str:
    """A frame's coordinate line with its bracket target in plain words ('fixed to the +y wall' -> 'fixed to the far
    right wall'), so the same wall has one name on every surface."""
    m = re.search(r"fixed to the (.+)\.$", note)
    plain = _plain_target(m.group(1), custom) if m else None
    if not m or plain == m.group(1):        # already plain (a note this has rewritten), or not a V3 label
        return note
    return note[:m.start(1) - len("the ")] + plain + "."


def bracket_fact(mount: dict | None, custom: bool) -> dict | None:
    """The certifier's mount record of one part ({ok, how}) as plain facts: what holds it, to what, and how far."""
    if not mount or custom:
        return None
    how = str(mount.get("how") or "")
    if how.startswith("mounting not checked"):
        return None
    plain = plain_axes(how, custom)
    if not mount.get("ok"):
        return {"ok": False, "to": None, "type": None, "gap_mm": None, "how": plain, "target": None}
    m = re.match(r"^(.*) to the (.+?) \((\d+(?:\.\d+)?) mm\)$", how)
    if not m:
        return {"ok": True, "to": None, "type": None, "gap_mm": None, "how": plain, "target": None}
    return {"ok": True, "to": _plain_target(m.group(2), custom), "type": m.group(1), "gap_mm": float(m.group(3)),
            "how": plain, "target": m.group(2)}


def _gap(a_min, a_max, b_min, b_max):
    """(axis, face of A, gap) when the boxes are apart along exactly one axis and overlap by MIN_FACE_MM in the other
    two, else None. face is the side of A that faces B ('-x' when B is on A's low x side)."""
    sep = []
    for k in range(3):
        if a_min[k] >= b_max[k] - 1e-9:
            sep.append((k, "-", a_min[k] - b_max[k]))
        elif b_min[k] >= a_max[k] - 1e-9:
            sep.append((k, "+", b_min[k] - a_max[k]))
        elif min(a_max[k], b_max[k]) - max(a_min[k], b_min[k]) < MIN_FACE_MM:
            return None
    if len(sep) != 1:
        return None
    k, s, g = sep[0]
    return f"{s}{_AX[k]}", g


def touches(box: tuple, inner: tuple, statics: list, placed: list, part_gap: float, wall_gap: float,
            custom: bool) -> list[dict]:
    """What a part's box touches at the clearances the packer keeps: container faces, frame statics (corner rails,
    the harness channel) and earlier parts. Each item says which face of the part touches it."""
    mn, mx = box
    lo, hi = inner
    out = []
    for k in range(3):
        if mn[k] - lo[k] <= wall_gap + CONTACT_TOL_MM:
            f = f"-{_AX[k]}"
            out.append({"what": "end_plate" if k == 2 and not custom else "wall", "id": None,
                        "name": _face_name(f, custom), "side": f})
        if hi[k] - mx[k] <= wall_gap + CONTACT_TOL_MM:
            f = f"+{_AX[k]}"
            out.append({"what": "end_plate" if k == 2 and not custom else "wall", "id": None,
                        "name": _face_name(f, custom), "side": f})
    for sid, kind, smin, smax in statics:
        g = _gap(mn, mx, smin, smax)
        if g and g[1] <= wall_gap + CONTACT_TOL_MM:
            out.append({"what": kind, "id": sid, "name": "a corner rail" if kind == "rail" else "the harness channel",
                        "side": g[0]})
    for pid, name, pmin, pmax in placed:
        g = _gap(mn, mx, pmin, pmax)
        if g and g[1] <= part_gap + CONTACT_TOL_MM:
            out.append({"what": "part", "id": pid, "name": f"the {name}", "side": g[0]})
    return out


def _touch_clause(items: list[dict]) -> str:
    """'Rests on the bottom end plate, against the far left wall and a corner rail, beside the GomSpace NanoCom
    AX100.'"""
    below = [t["name"] for t in items if t["side"] == "-z"]
    side_static = [t for t in items if t["side"][1] in "xy" and t["what"] != "part"]
    side_parts = [t["name"] for t in items if t["side"][1] in "xy" and t["what"] == "part"]
    above = [t["name"] for t in items if t["side"] == "+z"]
    rails = sum(1 for t in side_static if t["what"] == "rail")
    statics = [t["name"] for t in side_static if t["what"] != "rail"]
    if rails:
        statics.append("a corner rail" if rails == 1 else f"{'two' if rails == 2 else rails} corner rails")
    # 'the far left wall and the near left wall' reads as 'the far left and near left walls'
    walls = [s for s in statics if re.fullmatch(r"the (near|far) (left|right) wall", s)]
    if len(walls) == 2:
        statics = [f"the {walls[0][4:-5]} and {walls[1][4:-5]} walls"] + [s for s in statics if s not in walls]
    rest = []
    if statics:
        rest.append("against " + _join(statics))
    if side_parts:
        rest.append("beside " + _join(side_parts))
    if above:
        rest.append("under " + _join(above))
    if below:
        head = "rests on " + _join(below)
    elif rest:
        head = "sits " + rest.pop(0)
    else:
        return ""
    body = head + ("" if not rest else ", " + ", ".join(rest))
    return body[0].upper() + body[1:] + "."


def _mm(x: float) -> str:
    return f"{x:.1f}"


def _second(length: float, before: float | None, limit: float, bracket: dict | None, stack: bool) -> str:
    # the room's length is said once, with the first part; the facts carry it on every frame
    if before is None:
        s = f"It sets the used length at {_mm(length)} of {_mm(limit)} mm"
    elif length > before + 0.05:
        s = f"It raises the used length from {_mm(before)} to {_mm(length)} mm"
    else:
        s = f"It fits within the used length, which stays {_mm(length)} mm"
    if stack:
        s += ", and PC/104 rods hold it with the stack"
    elif bracket and bracket["ok"] and bracket["to"]:
        s += f", and its bracket reaches {bracket['to']}"
    elif bracket and not bracket["ok"]:
        s += ", though no bracket can reach it there"
    return s + "."


def rule_sentence(custom: bool, part_gap: float, wall_gap: float) -> str:
    where = "the floor" if custom else "the bottom end plate"
    s = (f"The packer puts each part, in this order, at the free corner that keeps the used length shortest (how far "
         f"the parts reach up from {where}), and among those the lowest.")
    if not custom:
        s += " A spot no bracket can reach counts as worse than any spot one can."
    s += (f" Touching means at the clearance it keeps, {part_gap:g} mm between parts and {wall_gap:g} mm from a wall "
          "or rail.")
    return s


def _gaps(geometry: dict) -> tuple[float, float]:
    c = geometry.get("container") or {}
    if c:
        return float(c.get("part_gap_mm") or PART_GAP_MM), float(c.get("wall_gap_mm") or WALL_GAP_MM)
    part = wall = None
    for p in geometry.get("pairs") or []:
        req = p.get("required_mm")
        if req is None:
            continue
        static = str(p.get("b") or "") in (geometry.get("static_boxes") or {})
        if static and wall is None:
            wall = float(req)
        elif not static and part is None:
            part = float(req)
    return part or PART_GAP_MM, wall or WALL_GAP_MM


def explain(doc: dict, geometry: dict | None, names: dict, stack_ids: list | None = None) -> dict:
    """The steps document with `why` on every placement frame and `rule` and `shift` on the placement (all three
    additive; a t2s-steps/1 reader without them still reads the rest). Returned unchanged when there are no frames,
    no geometry, or the frames already carry `why`."""
    pl = doc.get("placement") or {}
    frames = pl.get("frames") or []
    if not frames or not geometry or all("why" in f for f in frames):
        return doc
    inner_d = geometry.get("inner_mm") or {}
    if not isinstance(inner_d, dict) or "lo" not in inner_d:
        return doc
    lo = [float(v) for v in inner_d["lo"]]
    hi = [float(v) for v in inner_d["hi"]]
    custom = bool(geometry.get("container"))
    part_gap, wall_gap = _gaps(geometry)
    meta = geometry.get("meta") or {}
    shift = float(meta.get("com_shift_mm") or 0.0)
    stack = set(stack_ids or []) | {f["part_id"] for f in frames if "PC/104 stack" in str(f.get("note") or "")}
    statics = [(sid, b["kind"], [float(v) for v in b["lo"]], [float(v) for v in b["hi"]])
               for sid, b in (geometry.get("static_boxes") or {}).items() if b.get("kind") in ("rail", "harness")]
    mounts = meta.get("mounts") or {}
    limit = hi[2] - lo[2]
    placed: list = []
    top = None
    out = []
    for f in frames:
        pid = f["part_id"]
        pose = f["pose"]
        dz = 0.0 if pid in stack else shift
        mn = [float(pose["world_min_mm"][0]), float(pose["world_min_mm"][1]), float(pose["world_min_mm"][2]) - dz]
        mx = [float(pose["world_max_mm"][0]), float(pose["world_max_mm"][1]), float(pose["world_max_mm"][2]) - dz]
        tl = touches((mn, mx), (lo, hi), statics, placed, part_gap, wall_gap, custom)
        before = None if top is None else top - lo[2]
        top = mx[2] if top is None else max(top, mx[2])
        length = top - lo[2]
        turned = int(pose.get("orient") or 0) != 0
        br = bracket_fact(mounts.get(pid), custom)
        first = _touch_clause(tl)
        second = _second(length, before, limit, br, pid in stack)
        why = {"sentence": (first + " " + second).strip(), "touches": tl, "turned": turned, "bracket": br,
               "length_mm": round(length, 3), "length_before_mm": None if before is None else round(before, 3),
               "limit_mm": round(limit, 3), "decoded_min_mm": [round(v, 4) for v in mn],
               "decoded_max_mm": [round(v, 4) for v in mx]}
        out.append({**f, "note": plain_note(str(f.get("note") or ""), custom), "why": why})
        placed.append((pid, short_name(names.get(pid, pid)), mn, mx))
    moved = [f["part_id"] for f in frames if f["part_id"] not in stack]
    shift_doc = None
    if shift:
        shift_doc = {"mm": round(shift, 3), "axis": "z", "moved": moved,
                     "sentence": shift_sentence(shift, bool(stack))}
    return agree({**doc, "placement": {**pl, "frames": out, "rule": rule_sentence(custom, part_gap, wall_gap),
                                       "shift": shift_doc}})


# ============================================================================================ one account of the shift
# The steps (the why sentences, the notes, the browser's step-through) show each part where the packer first put it;
# the centre-of-mass shift then moves the parts together, once, after the last part. placement.how, the shift
# sentence and every frame's note say exactly that, from the same numbers, so they cannot contradict each other.
def shift_clause(shift: float, stack: bool) -> str:
    return (f"every part{' but the PC/104 stack boards' if stack else ''} moved {abs(shift):.1f} mm together toward "
            f"the {'top' if shift > 0 else 'bottom'} end plate, once, to bring the centre of mass toward the middle")


def shift_sentence(shift: float, stack: bool) -> str:
    """placement.shift.sentence."""
    return (f"After the last part went in, {shift_clause(shift, stack)}. The steps show each part where the packer "
            "first put it.")


def how_shift(shift: float | None, stack: bool) -> str:
    """The sentence of placement.how on the shift (or on there being none)."""
    if not shift:
        return HOW_NO_SHIFT
    return (f"Each step shows the part where the packer first put it. After the last part went in, "
            f"{shift_clause(shift, stack)}, and that is the final layout.")


HOW_NO_SHIFT = ("No centre-of-mass shift followed, so each step shows the part where the packer put it, which is where "
                "it sits in the final layout.")
# Earlier wordings of that sentence (records written before 2026-11-16 said the frames showed the final positions,
# while their facts and the browser showed where the packer first put each part), and today's, so agree() is idempotent.
_HOW_SHIFT_RE = re.compile(
    r"Afterwards every part(?: except the stack boards)? moved \d+(?:\.\d+)? mm along [+-]Z to bring the centre of "
    r"mass toward the middle, so each frame shows the part where it finally sits\."
    r"|No centre-of-mass shift followed, so each frame shows the part where the decoder put it\."
    r"|Each step shows the part where the packer first put it\. After the last part went in, [^;]*?, and that is the "
    r"final layout\."
    r"|" + re.escape(HOW_NO_SHIFT))
_NOTE_Z = re.compile(r"from z (-?\d+(?:\.\d+)?) to (-?\d+(?:\.\d+)?) mm")


def agree(doc: dict) -> dict:
    """placement.how, placement.shift.sentence and each frame's note told the same way as the why sentences: the
    steps show each part where the packer first put it, and the shift moves them together once, at the end. For a
    record with the facts (`why` on every frame), new or read back; others are returned unchanged."""
    pl = doc.get("placement") or {}
    frames = pl.get("frames") or []
    if not frames or not all(isinstance(f.get("why"), dict) for f in frames):
        return doc
    sh = pl.get("shift")
    mm = float(sh["mm"]) if sh else 0.0
    stack = bool(sh) and bool({f["part_id"] for f in frames} - set(sh.get("moved") or []))
    how = _HOW_SHIFT_RE.sub(lambda _: how_shift(mm, stack), str(pl.get("how") or ""), count=1)
    out = []
    for f in frames:
        lo, hi = f["why"]["decoded_min_mm"][2], f["why"]["decoded_max_mm"][2]
        out.append({**f, "note": _NOTE_Z.sub(f"from z {lo:.1f} to {hi:.1f} mm", str(f.get("note") or ""), count=1)})
    new_pl = {**pl, "how": how, "frames": out}
    if sh:
        new_pl["shift"] = {**sh, "sentence": shift_sentence(mm, stack)}
    return {**doc, "placement": new_pl}
