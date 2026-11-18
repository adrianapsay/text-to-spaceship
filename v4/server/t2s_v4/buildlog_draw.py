"""Simplified isometric drawings for the run record (t2s_v4.buildlog): inline SVG made on the server.

Every drawing is a set of axis-aligned boxes in the envelope frame (mm, origin at the envelope centre), projected
with a true isometric projection. The satellite is drawn lying on its side: the envelope's longest axis runs to the
lower right, the shortest points up, so a tall 3U still fills a wide thumbnail. Parts are their recorded world boxes,
not their meshes, and every drawing says so ("simplified drawing").

Design space classes follow CDFAM's three colours, re-tuned for the paper system (DESIGN.md, 2026-11-15): May use
(warm grey, 10% fill, dotted edge), Must keep (blue, 8% fill, solid edge) and Must avoid (vermillion 45-degree
hatch, solid edge). Subsystem colours are the paper hexes; a dark variant uses the dark-section hexes.

Nothing here reads files: buildlog.py hands in boxes, colours and tags. Output is deterministic (fixed rounding).
"""
from __future__ import annotations

import html
import math
from dataclasses import dataclass, field
from itertools import permutations, product
from typing import Iterable, Sequence

C30 = math.cos(math.radians(30))
S30 = 0.5

INK = "#18213d"
PAPER = "#f7efe0"
MAY_USE = "#8c877d"
MUST_KEEP = "#1f519b"
MUST_AVOID = "#c0471a"

# Subsystem: (name on screen, paper hex, dark-section hex)
SUBSYSTEM_COLOURS = {
    "payload": ("Payload", "#c2306f", "#e0458a"),
    "adcs": ("Attitude control", "#1b7f55", "#22a06b"),
    "comms": ("Comms and GNSS", "#0b7f9c", "#0ea5c6"),
    "gnss": ("Comms and GNSS", "#0b7f9c", "#0ea5c6"),
    "obc": ("Computer", "#6d43d9", "#8b5cf6"),
    "power": ("Power", "#a87a00", "#f5b700"),
    "structure": ("Structure", "#64748b", "#94a3b8"),
    "propulsion": ("Propulsion", "#c2560c", "#f97316"),
}
UNASSIGNED = ("Unassigned", "#767b85", "#cbd5e1")


def subsystem_colour(sub: str | None, dark: bool = False) -> tuple[str, str]:
    name, paper, darkhex = SUBSYSTEM_COLOURS.get(sub or "", UNASSIGNED)
    return name, (darkhex if dark else paper)


# ============================================================================================ rotations
def _rotations() -> list[tuple[tuple[int, int, int], ...]]:
    """The 24 proper axis-aligned rotations in t2s.core.rotations.ROTATIONS order (identity first, then by the
    flattened matrix), rebuilt without numpy so drawing never imports V3. A test checks it against V3's table."""
    mats = []
    for perm in permutations(range(3)):
        for signs in product((1, -1), repeat=3):
            m = [[0, 0, 0] for _ in range(3)]
            for row, (col, s) in enumerate(zip(perm, signs)):
                m[row][col] = s
            det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                   + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
            if det == 1:
                mats.append(tuple(tuple(r) for r in m))
    ident = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    mats.sort(key=lambda m: (0 if m == ident else 1, tuple(x for r in m for x in r)))
    return mats


ROTATIONS = _rotations()


def world_box(bbox_min: Sequence[float], bbox_max: Sequence[float], orient: int,
              position: Sequence[float]) -> tuple[list[float], list[float]]:
    """A part's world box: its file-frame box rotated about the origin by ROTATIONS[orient], then translated."""
    r = ROTATIONS[int(orient)]
    pts = []
    for cx in (bbox_min[0], bbox_max[0]):
        for cy in (bbox_min[1], bbox_max[1]):
            for cz in (bbox_min[2], bbox_max[2]):
                pts.append([r[i][0] * cx + r[i][1] * cy + r[i][2] * cz + position[i] for i in range(3)])
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    return lo, hi


# ============================================================================================ colour helpers
def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def mix(a: str, b: str, t: float) -> str:
    """a mixed toward b by t (0 = a, 1 = b)."""
    ra, ga, ba = _hex(a)
    rb, gb, bb = _hex(b)
    return "#%02x%02x%02x" % (round(ra + (rb - ra) * t), round(ga + (gb - ga) * t), round(ba + (bb - ba) * t))


def esc(x: object) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def f2(v: float) -> str:
    s = f"{v:.1f}"
    return "0" if s in ("-0.0", "0.0") else s.rstrip("0").rstrip(".")


# ============================================================================================ scene
@dataclass
class Box:
    lo: Sequence[float]
    hi: Sequence[float]
    colour: str = "#767b85"
    label: str = ""
    part_id: str | None = None
    highlight: bool = False        # 2px ink outline (the part just placed, or named by a failed check)
    muted: bool = False            # drawn as a pale ghost (parts not placed yet)


@dataclass
class Tag:
    """An nTop-style tag: square (or hatch / outline) + key + boxed value + unit, with a dotted leader to an anchor."""
    key: str
    value: str = ""
    unit: str = ""
    anchor: Sequence[float] | None = None     # envelope-frame point, mm
    swatch: str = INK                          # colour of the square
    swatch_kind: str = "square"                # square | hatch | outline | ok | fail | maybe


@dataclass
class Scene:
    lo: Sequence[float]                        # envelope lo, mm
    hi: Sequence[float]
    parts: list[Box] = field(default_factory=list)
    may_use: tuple[Sequence[float], Sequence[float]] | None = None
    must_keep: list[tuple[Sequence[float], Sequence[float]]] = field(default_factory=list)
    must_avoid: list[tuple[Sequence[float], Sequence[float]]] = field(default_factory=list)
    com: Sequence[float] | None = None          # centre of mass mark
    gap: tuple[Sequence[float], Sequence[float]] | None = None   # measure line between two points
    frame: bool = True                          # draw the envelope edges
    flip: bool = False                          # view from the other side (see Iso)
    exploded: bool = False                      # parts row beside the frame (no envelope clipping implied)


class Iso:
    """Envelope-frame (x, y, z) mm to drawing units. u = longest envelope axis (to the lower right), v = the next
    (to the lower left), w = the shortest (up). flip turns the view 180 degrees about w (a proper rotation, not a
    mirror), so the far side faces the viewer. k is drawing units per mm."""

    def __init__(self, lo: Sequence[float], hi: Sequence[float], k: float = 1.0, flip: bool = False,
                 upright: bool = True):
        self.k = k
        self.sg = -1.0 if flip else 1.0
        if upright:
            # The packing story's view: the frame stands up (z up), seen from (+x, -y, +z), so u = x, v = -y, w = z.
            self.u, self.v, self.w = 0, 1, 2
            self.su, self.sv = self.sg, -self.sg
        else:
            size = [hi[i] - lo[i] for i in range(3)]
            order = sorted(range(3), key=lambda i: (-size[i], i))
            self.u, self.v, self.w = order[0], order[1], order[2]
            self.su = self.sv = self.sg

    def uvw(self, p: Sequence[float]) -> tuple[float, float, float]:
        return self.su * p[self.u], self.sv * p[self.v], p[self.w]

    def box(self, lo: Sequence[float], hi: Sequence[float]) -> tuple[tuple[float, ...], tuple[float, ...]]:
        a, b = self.uvw(lo), self.uvw(hi)
        return tuple(min(x, y) for x, y in zip(a, b)), tuple(max(x, y) for x, y in zip(a, b))

    def proj(self, u: float, v: float, w: float) -> tuple[float, float]:
        return ((u - v) * C30 * self.k, ((u + v) * S30 - w) * self.k)

    def pt(self, p: Sequence[float]) -> tuple[float, float]:
        return self.proj(*self.uvw(p))

    def corners(self, lo: Sequence[float], hi: Sequence[float]):
        """The box's corners keyed by (iu, iv, iw) in {0, 1}^3 (1 = the high side in u, v, w), in drawing units."""
        blo, bhi = self.box(lo, hi)
        return {(iu, iv, iw): self.proj((blo, bhi)[iu][0], (blo, bhi)[iv][1], (blo, bhi)[iw][2])
                for iu in (0, 1) for iv in (0, 1) for iw in (0, 1)}


def _poly(pts: Iterable[tuple[float, float]]) -> str:
    return " ".join(f"{f2(x)},{f2(y)}" for x, y in pts)


FACE_TOP = ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))
FACE_U = ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1))
FACE_V = ((0, 1, 0), (1, 1, 0), (1, 1, 1), (0, 1, 1))
SILHOUETTE = ((0, 0, 1), (1, 0, 1), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 1, 1))
HIDDEN_EDGES = (((0, 0, 0), (1, 0, 0)), ((0, 0, 0), (0, 1, 0)), ((0, 0, 0), (0, 0, 1)))
VISIBLE_EDGES = (((0, 0, 1), (1, 0, 1)), ((1, 0, 1), (1, 0, 0)), ((1, 0, 0), (1, 1, 0)), ((1, 1, 0), (0, 1, 0)),
                 ((0, 1, 0), (0, 1, 1)), ((0, 1, 1), (0, 0, 1)), ((1, 1, 1), (0, 1, 1)), ((1, 1, 1), (1, 0, 1)),
                 ((1, 1, 1), (1, 1, 0)))


def _paint_order(iso: Iso, boxes: list[Box]) -> list[Box]:
    """Back to front. For disjoint boxes, A is behind B when A lies below B along any of u, v, w (the viewer looks
    along -(1, 1, 1)); pairs separated both ways cannot overlap on screen. Ties and overlaps fall back to the
    centre sum, so a failed layout with overlapping boxes still draws."""
    n = len(boxes)
    uvw = [iso.box(b.lo, b.hi) for b in boxes]
    key = [sum(lo) + sum(hi) for lo, hi in uvw]
    behind = [set() for _ in range(n)]          # behind[j] = boxes that must be drawn before j
    eps = 1e-6
    for a in range(n):
        for b in range(n):
            if a == b:
                continue
            (alo, ahi), (blo, bhi) = uvw[a], uvw[b]
            a_below = any(ahi[i] <= blo[i] + eps for i in range(3))
            b_below = any(bhi[i] <= alo[i] + eps for i in range(3))
            if a_below and not b_below:
                behind[b].add(a)
    done: list[int] = []
    left = set(range(n))
    while left:
        ready = [i for i in left if not (behind[i] & left)]
        pick = min(ready or left, key=lambda i: (key[i], i))
        done.append(pick)
        left.remove(pick)
    return [boxes[i] for i in done]


# ============================================================================================ rendering
@dataclass
class Drawing:
    svg: str
    width: float
    height: float
    pins: list[tuple[int, float, float, Tag]]    # number, x %, y %, tag (for the phone pin list)


def render(scene: Scene, *, width: float, desc: str, tags: Sequence[Tag] = (), dark: bool = False,
           cls: str = "dwg", tag_room: float = 0.0, pad: float = 10.0, shadow: bool = False,
           max_h: float | None = None) -> Drawing:
    """One SVG. width is the drawing's natural width in px (it scales with its container). With tags, tag_room px
    are kept free on each side for the tag columns."""
    iso0 = Iso(scene.lo, scene.hi, 1.0, scene.flip)
    pts: list[tuple[float, float]] = []
    allboxes = [(scene.lo, scene.hi)] + [(b.lo, b.hi) for b in scene.parts]
    for lo, hi in allboxes:
        pts += list(iso0.corners(lo, hi).values())
    minx, maxx = min(p[0] for p in pts), max(p[0] for p in pts)
    miny, maxy = min(p[1] for p in pts), max(p[1] for p in pts)
    inner_w = max(1.0, width - 2 * pad - 2 * tag_room)
    if shadow:
        pad_b = 0.1
    else:
        pad_b = 0.0
    k = inner_w / max(1e-6, (maxx - minx))
    # An upright frame is tall: cap the height (1.3 x the width unless told), and centre the narrower drawing.
    cap_h = (max_h if max_h is not None else 1.3 * width) - 2 * pad - (44 if tags else 0)
    k = min(k, max(1e-6, cap_h) / max(1e-6, (maxy - miny) * (1 + (0.1 if shadow else 0.0))))
    iso = Iso(scene.lo, scene.hi, k, scene.flip)
    ox = pad + tag_room + (inner_w - (maxx - minx) * k) / 2 - minx * k
    oy = pad - miny * k + (22 if tags else 0)
    draw_h = (maxy - miny) * k
    height = draw_h * (1 + pad_b) + 2 * pad + (44 if tags else 0)

    def P(p: Sequence[float]) -> tuple[float, float]:
        x, y = iso.pt(p)
        return x + ox, y + oy

    def C(lo, hi):
        return {kk: (x + ox, y + oy) for kk, (x, y) in iso.corners(lo, hi).items()}

    ink = "#f6f2ef" if dark else INK
    ground = "#0d0c0b" if dark else PAPER
    out: list[str] = []
    env_c = C(scene.lo, scene.hi)
    nsv = ' vector-effect="non-scaling-stroke"'
    # 0. a soft contact shadow under the envelope (the bottom face, dropped a little and blurred)
    if shadow:
        drop = 0.09 * draw_h
        bottom = [(env_c[kk][0], env_c[kk][1] + drop) for kk in ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0))]
        out.append(f'<polygon points="{_poly(bottom)}" fill="#5a4a35" fill-opacity="0.12" filter="url(#t2s-soft)"/>')
    # 1. envelope hidden edges (dashed), behind everything
    if scene.frame:
        for a, b in HIDDEN_EDGES:
            out.append(f'<line class="env-h" x1="{f2(env_c[a][0])}" y1="{f2(env_c[a][1])}" x2="{f2(env_c[b][0])}" '
                       f'y2="{f2(env_c[b][1])}" stroke="{ink}" stroke-opacity="0.32" stroke-width="1" '
                       f'stroke-dasharray="3 3"{nsv}/>')
    # 2. design space: may use (one translucent silhouette, dotted edge)
    if scene.may_use:
        lo, hi = scene.may_use
        c = C(lo, hi)
        out.append(f'<polygon points="{_poly(c[x] for x in SILHOUETTE)}" fill="{MAY_USE}" fill-opacity="0.13" '
                   f'stroke="{MAY_USE}" stroke-width="1" stroke-dasharray="1.5 2.5"{nsv}/>')
        for a, b in VISIBLE_EDGES[6:]:
            out.append(f'<line x1="{f2(c[a][0])}" y1="{f2(c[a][1])}" x2="{f2(c[b][0])}" y2="{f2(c[b][1])}" '
                       f'stroke="{MAY_USE}" stroke-width="1" stroke-dasharray="1.5 2.5"{nsv}/>')
    # 3. boxes back to front: must-avoid regions (hatched) and parts share one painter's order
    items: list[Box] = [Box(lo, hi, colour="avoid") for lo, hi in scene.must_avoid] + list(scene.parts)
    for b in _paint_order(iso, items):
        c = C(b.lo, b.hi)
        if b.colour == "avoid":
            out.append(f'<polygon points="{_poly(c[x] for x in SILHOUETTE)}" fill="url(#t2s-hatch)" '
                       f'stroke="{MUST_AVOID}" stroke-width="1.5" stroke-linejoin="round"{nsv}/>')
            for a, bb in VISIBLE_EDGES[6:]:
                out.append(f'<line x1="{f2(c[a][0])}" y1="{f2(c[a][1])}" x2="{f2(c[bb][0])}" y2="{f2(c[bb][1])}" '
                           f'stroke="{MUST_AVOID}" stroke-width="1"{nsv}/>')
            continue
        base = b.colour
        if b.muted:
            top, fu, fv, edge, op = (mix(ground, ink, 0.06), mix(ground, ink, 0.1), mix(ground, ink, 0.08),
                                     mix(ground, ink, 0.3), "1")
        else:
            top = mix(base, "#ffffff" if not dark else "#ffffff", 0.32 if not dark else 0.18)
            fv = mix(base, "#ffffff", 0.08)
            fu = mix(base, "#000000", 0.16)
            edge = mix(base, ink if not dark else "#000000", 0.45)
            op = "1"
        g = [f'<g class="part" data-part="{esc(b.part_id or "")}"><title>{esc(b.label)}</title>']
        g.append(f'<polygon points="{_poly(c[x] for x in FACE_TOP)}" fill="{top}" fill-opacity="{op}"/>')
        g.append(f'<polygon points="{_poly(c[x] for x in FACE_V)}" fill="{fv}" fill-opacity="{op}"/>')
        g.append(f'<polygon points="{_poly(c[x] for x in FACE_U)}" fill="{fu}" fill-opacity="{op}"/>')
        g.append(f'<polygon points="{_poly(c[x] for x in SILHOUETTE)}" fill="none" stroke="{edge}" '
                 f'stroke-width="1" stroke-linejoin="round"{nsv}/>')
        for a, bb in VISIBLE_EDGES[6:]:
            g.append(f'<line x1="{f2(c[a][0])}" y1="{f2(c[a][1])}" x2="{f2(c[bb][0])}" y2="{f2(c[bb][1])}" '
                     f'stroke="{edge}" stroke-width="1"{nsv}/>')
        if b.highlight:
            g.append(f'<polygon points="{_poly(c[x] for x in SILHOUETTE)}" fill="none" stroke="{ink}" '
                     f'stroke-width="2" stroke-linejoin="round"{nsv}/>')
        g.append("</g>")
        out.append("".join(g))
    # 4. must keep (centre-of-mass box): translucent blue with a solid edge, drawn over the parts like a
    #    glass box so it never hides one
    for lo, hi in scene.must_keep:
        c = C(lo, hi)
        out.append(f'<polygon points="{_poly(c[x] for x in SILHOUETTE)}" fill="{MUST_KEEP}" fill-opacity="0.09" '
                   f'stroke="{MUST_KEEP}" stroke-width="1.5" stroke-linejoin="round"{nsv}/>')
        for a, b in VISIBLE_EDGES[6:]:
            out.append(f'<line x1="{f2(c[a][0])}" y1="{f2(c[a][1])}" x2="{f2(c[b][0])}" y2="{f2(c[b][1])}" '
                       f'stroke="{MUST_KEEP}" stroke-width="1"{nsv}/>')
        for a, b in HIDDEN_EDGES:
            out.append(f'<line x1="{f2(c[a][0])}" y1="{f2(c[a][1])}" x2="{f2(c[b][0])}" y2="{f2(c[b][1])}" '
                       f'stroke="{MUST_KEEP}" stroke-opacity="0.5" stroke-width="1" stroke-dasharray="2 3"{nsv}/>')
    # 5. envelope visible edges on top (thin, as the frame in front of the parts)
    if scene.frame:
        for a, b in VISIBLE_EDGES:
            out.append(f'<line class="env" x1="{f2(env_c[a][0])}" y1="{f2(env_c[a][1])}" x2="{f2(env_c[b][0])}" '
                       f'y2="{f2(env_c[b][1])}" stroke="{ink}" stroke-opacity="0.55" stroke-width="1.25"{nsv}/>')
    # 6. measure line and centre of mass
    if scene.gap:
        (ax, ay), (bx, by) = P(scene.gap[0]), P(scene.gap[1])
        out.append(f'<line x1="{f2(ax)}" y1="{f2(ay)}" x2="{f2(bx)}" y2="{f2(by)}" stroke="{ink}" stroke-width="1"{nsv}/>')
        for x, y in ((ax, ay), (bx, by)):
            out.append(f'<line x1="{f2(x - 4)}" y1="{f2(y + 4)}" x2="{f2(x + 4)}" y2="{f2(y - 4)}" stroke="{ink}" '
                       f'stroke-width="1.25"{nsv}/>')
    if scene.com is not None:
        x, y = P(scene.com)
        r = 6
        out.append(f'<g class="com"><circle cx="{f2(x)}" cy="{f2(y)}" r="{r}" fill="{ground}" stroke="{ink}" '
                   f'stroke-width="1.25"{nsv}/><path d="M{f2(x)} {f2(y)}V{f2(y - r)}A{r} {r} 0 0 1 {f2(x + r)} {f2(y)}Z'
                   f'M{f2(x)} {f2(y)}V{f2(y + r)}A{r} {r} 0 0 1 {f2(x - r)} {f2(y)}Z" fill="{ink}"/></g>')
    # 7. tags in four slots (top left, top right, bottom left, bottom right) with dotted one-elbow leaders
    pins: list[tuple[int, float, float, Tag]] = []
    if tags:
        slots = [("l", pad, pad + 4), ("r", width - pad, pad + 4), ("l", pad, height - pad - 22),
                 ("r", width - pad, height - pad - 22)]
        for i, (t, (side, sx, sy)) in enumerate(zip(tags, slots)):
            out.append(_tag_svg(t, side, sx, sy, P(t.anchor) if t.anchor is not None else None, ink, ground))
            if t.anchor is not None:
                ax, ay = P(t.anchor)
                pins.append((i + 1, 100 * ax / width, 100 * ay / height, t))
            else:
                pins.append((i + 1, -1, -1, t))
    body = "".join(out)
    svg = (f'<svg class="{esc(cls)}" viewBox="0 0 {f2(width)} {f2(height)}" width="{f2(width)}" '
           f'height="{f2(height)}" role="img" aria-label="{esc(desc)}" preserveAspectRatio="xMidYMid meet">'
           f'{body}</svg>')
    return Drawing(svg=svg, width=width, height=height, pins=pins)


CHAR_KEY = 8.6      # px per uppercase character, Archivo 600 at 11px with +0.08em tracking (measured, rounded up)
CHAR_VAL = 8.4      # px per character, monospace at 14px (0.6 em advance)


def _swatch(kind: str, colour: str, x: float, y: float, ink: str) -> str:
    if kind == "hatch":
        return (f'<rect x="{f2(x)}" y="{f2(y)}" width="9" height="9" fill="url(#t2s-hatch)" stroke="{MUST_AVOID}" '
                f'stroke-width="1"/>')
    if kind == "outline":
        return (f'<rect x="{f2(x + .5)}" y="{f2(y + .5)}" width="8" height="8" fill="{MUST_KEEP}" fill-opacity=".12" '
                f'stroke="{MUST_KEEP}" stroke-width="1.5"/>')
    if kind in ("ok", "fail", "maybe"):
        return status_shape(kind, x + 4.5, y + 4.5, 5.5)
    return f'<rect x="{f2(x)}" y="{f2(y)}" width="9" height="9" fill="{colour}"/>'


def status_shape(kind: str, cx: float, cy: float, r: float) -> str:
    """Status shapes from the paper system: filled circle with a tick (pass), filled triangle with a cross
    (fails), hollow diamond with a question mark (not proven), dashed hollow circle (not checked yet)."""
    if kind == "ok":
        return (f'<circle cx="{f2(cx)}" cy="{f2(cy)}" r="{f2(r)}" fill="#1e7a46"/><path d="M{f2(cx - r * .45)} '
                f'{f2(cy + r * .02)}l{f2(r * .32)} {f2(r * .32)}l{f2(r * .6)} {f2(-r * .62)}" fill="none" stroke="#fff" '
                f'stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/>')
    if kind == "fail":
        h = r * 1.9
        return (f'<path d="M{f2(cx)} {f2(cy - h * .55)}L{f2(cx + h * .58)} {f2(cy + h * .45)}H{f2(cx - h * .58)}Z" '
                f'fill="#b42318"/><path d="M{f2(cx - r * .3)} {f2(cy - r * .05)}l{f2(r * .6)} {f2(r * .6)}M{f2(cx + r * .3)} '
                f'{f2(cy - r * .05)}l{f2(-r * .6)} {f2(r * .6)}" stroke="#fff" stroke-width="1.3" stroke-linecap="round"/>')
    if kind == "maybe":
        return (f'<path d="M{f2(cx)} {f2(cy - r)}L{f2(cx + r)} {f2(cy)}L{f2(cx)} {f2(cy + r)}L{f2(cx - r)} {f2(cy)}Z" '
                f'fill="none" stroke="#8a5a00" stroke-width="1.5"/>')
    return (f'<circle cx="{f2(cx)}" cy="{f2(cy)}" r="{f2(r - .75)}" fill="none" stroke="#6e6a62" stroke-width="1.5" '
            f'stroke-dasharray="2 2"/>')


def _tag_svg(t: Tag, side: str, x: float, y: float, anchor: tuple[float, float] | None, ink: str,
             ground: str) -> str:
    key = t.key.upper()
    kw = len(key) * CHAR_KEY
    vw = max(44.0, len(t.value) * CHAR_VAL + 16) if t.value else 0.0
    uw = len(t.unit) * CHAR_KEY if t.unit else 0.0
    total = 9 + 8 + kw + (8 + vw if t.value else 0) + (6 + uw if t.unit else 0)
    x0 = x if side == "l" else x - total
    parts = [f'<g class="tag">']
    parts.append(_swatch(t.swatch_kind, t.swatch, x0, y + 6.5, ink))
    tx = x0 + 17
    parts.append(f'<text class="tg-k" x="{f2(tx)}" y="{f2(y + 15)}">{esc(key)}</text>')
    tx += kw + 8
    if t.value:
        parts.append(f'<rect class="tg-b" x="{f2(tx)}" y="{f2(y)}" width="{f2(vw)}" height="22" rx="2" '
                     f'fill="#fffaf1" stroke="{INK}" stroke-width="1"/>')
        parts.append(f'<text class="tg-v" x="{f2(tx + vw - 8)}" y="{f2(y + 15.5)}" text-anchor="end">{esc(t.value)}'
                     f'</text>')
        tx += vw + 6
    if t.unit:
        parts.append(f'<text class="tg-u" x="{f2(tx)}" y="{f2(y + 15)}">{esc(t.unit.upper())}</text>')
    if anchor is not None:
        sx = x0 + total / 2
        sy = y + 22 if y < anchor[1] else y
        ax, ay = anchor
        # one elbow: down (or up) from the tag, then across to the anchor
        parts.append(f'<path class="leader" d="M{f2(sx)} {f2(sy + (4 if sy > y else -4))}V{f2(ay)}H{f2(ax)}" '
                     f'fill="none" stroke="{ink}" stroke-opacity=".7" stroke-width="1" stroke-dasharray="2 3"/>')
        parts.append(f'<circle cx="{f2(ax)}" cy="{f2(ay)}" r="3.5" fill="{ground}" stroke="{ink}" stroke-width="1.5"/>')
    parts.append("</g>")
    return "".join(parts)


DEFS = (
    '<svg class="defs" width="0" height="0" aria-hidden="true" focusable="false" style="position:absolute">'
    '<defs><pattern id="t2s-hatch" width="6" height="6" patternUnits="userSpaceOnUse" '
    'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="6" stroke="#c0471a" stroke-width="1" '
    'stroke-opacity="0.75"/></pattern>'
    '<pattern id="t2s-quiet" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
    '<rect width="8" height="8" fill="#efe5d2"/><line x1="0" y1="0" x2="0" y2="8" stroke="#c9bfae" '
    'stroke-width="1"/></pattern>'
    '<filter id="t2s-soft" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="6"/>'
    '</filter></defs></svg>'
)
