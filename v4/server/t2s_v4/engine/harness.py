"""Harness routing (conceptual): one cable for each electrical link between packed parts, routed through the free
space inside the frame, preferring the channel the layout keeps for cables.

The method, so a reader can check it:
- The frame's inside is cut into cubes of GRID_MM. A cube is blocked when its centre is within CLEAR_MM of a part, a
  mount or a corner rail (the layout's certified world boxes, geometry.json). Cubes in the harness channel cost 1 per
  step, other free cubes FREE_COST, so cables gather in the channel and leave it only to reach a part.
- Each link's route is the cheapest path of axis-aligned steps from the free cubes next to one part to those next to
  the other: scikit-image's minimum-cost path (skimage.graph.MCP_Geometric), a Dijkstra search on the grid.
- Connectors are ASSUMED anywhere on a part's faces (makers do not publish connector positions in the catalog), so
  each length is the shortest a real connector could give. A link with no free path is reported, not drawn.
- The bundle at the busiest cube of the channel is the sum of the cables that pass through it.

Pure: geometry and links in, routes out. The netlist (which parts connect, over which interface) is built from the
Builder's catalog in service/harness.py.
"""
from __future__ import annotations

import numpy as np

GRID_MM = 5.0
CLEAR_MM = 1.0
FREE_COST = 2.0
FORMAT = "t2s-harness/2"
POWER_KINDS = ("power", "battery")

# Wire: SAE AS22759/32 (tin-coated copper, XL-ETFE), nominal outside diameter and maximum mass, from the supplier tables
# that agree (Judd Wire, https://static.datasheets.com/doc/26836536-judd-wire-m22759-33-26-9-ds.pdf; RS,
# https://docs.rs-online.com/6cee/0900766b814ddd69.pdf; Sea-Wire, https://www.sea-wire.com/mil-w-22759-32/).
WIRE_SPEC = "SAE AS22759/32"
WIRE = {22: (1.092, 4.17), 24: (0.940, 2.98), 26: (0.813, 2.08), 28: (0.686, 1.35)}   # AWG: (OD mm, g/m)
POWER_AWG, SIGNAL_AWG = 22, 26       # ASSUMED gauges: 22 AWG for power, 26 AWG for data
WIRE_SOURCE = ("SAE AS22759/32 wire, nominal diameters and maximum masses from supplier tables (Judd Wire, RS, "
               "Sea-Wire)")
# Bundle diameter = mean wire diameter x a factor for the number of wires: Glenair, Wire Bundle Diameter Calculator
# (2022, page Intro-22), https://draft.glenair.com/circular-connector-backshells-and-accessories/reference-guide/
# wire-bundle-diameter-calculator.pdf. A count between two rows takes the larger row's factor (the bigger bundle).
GLENAIR = [(1, 1.0), (2, 2.0), (3, 2.2), (4, 2.4), (5, 2.7), (6, 2.9), (7, 3.0), (8, 3.3), (9, 3.8), (10, 4.0),
           (12, 4.3), (14, 4.6), (16, 5.0), (18, 5.3), (20, 5.6), (24, 6.0), (28, 6.5), (32, 6.9), (36, 7.4),
           (40, 7.7), (45, 8.1), (50, 8.5), (55, 8.9), (60, 9.3), (65, 9.7), (70, 10.1), (75, 10.5), (80, 10.9),
           (90, 11.6), (100, 12.2), (125, 13.7), (150, 15.0), (175, 16.1), (200, 17.2), (250, 19.3), (300, 21.0)]
GLENAIR_SOURCE = "Glenair, Wire Bundle Diameter Calculator (2022), bundle factor by wire count"


def bundle_mm(n_power: int, n_signal: int) -> tuple[float, float, float] | None:
    """(bundle diameter, mean wire diameter, factor) for this many power and signal wires, or None for none, or past
    the table."""
    n = n_power + n_signal
    if n <= 0:
        return None
    row = next((f for c, f in GLENAIR if c >= n), None)
    if row is None:
        return None
    d = (n_power * WIRE[POWER_AWG][0] + n_signal * WIRE[SIGNAL_AWG][0]) / n
    return round(d * row, 2), round(d, 3), row


def harness_mass_g(routes: list[dict]) -> float:
    """Copper and insulation of every routed wire, at the gauges above (connectors, ties and shields not counted)."""
    g = 0.0
    for r in routes:
        if r.get("routed") and r.get("length_mm"):
            awg = POWER_AWG if r.get("kind") in POWER_KINDS else SIGNAL_AWG
            g += r["length_mm"] / 1000 * int(r.get("wires") or 0) * WIRE[awg][1]
    return round(g, 1)


def _boxes(geometry: dict) -> tuple[dict[str, tuple[np.ndarray, np.ndarray]], list[tuple[np.ndarray, np.ndarray]],
                                     list[tuple[np.ndarray, np.ndarray]]]:
    """(parts by id, obstacles that are not parts, harness channels) as (lo, hi) arrays in mm."""
    parts = {pid: (np.asarray(b[0], float), np.asarray(b[1], float)) for pid, b in (geometry.get("world") or {}).items()}
    other, channel = [], []
    for b in (geometry.get("static_boxes") or {}).values():
        lo, hi = np.asarray(b["lo"], float), np.asarray(b["hi"], float)
        (channel if b.get("kind") == "harness" else other).append((lo, hi))
    return parts, other, channel


def _dist(c: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    """Distance from each point of c (..., 3) to the box [lo, hi] (0 inside)."""
    d = np.maximum(np.maximum(lo - c, 0.0), c - hi)
    return np.sqrt((d * d).sum(-1))


def _inside(c: np.ndarray, lo: np.ndarray, hi: np.ndarray) -> np.ndarray:
    return np.all((c >= lo) & (c <= hi), axis=-1)


def _leg(a: np.ndarray, b: np.ndarray, order) -> np.ndarray:
    """The cubes of an axis-by-axis path from a to b (a excluded, b included), moving along the axes in `order`."""
    cur, out = a.copy(), []
    for ax in order:
        d = int(b[ax] - cur[ax])
        if not d:
            continue
        for _ in range(abs(d)):
            cur[ax] += 1 if d > 0 else -1
            out.append(cur.copy())
    return np.asarray(out, int).reshape(-1, 3)


def _straighten(path: np.ndarray, cost: np.ndarray) -> np.ndarray:
    """Fewer corners for the same cost: from each cube, jump to the farthest later cube of the path that an
    axis-by-axis leg (at most three straight runs) reaches through free cubes at no more cost than the path took.
    Equal-cost staircases (any order of y and z steps costs the same) become straight runs."""
    from itertools import permutations

    c = cost[tuple(path.T)]
    cum = np.concatenate([[0.0], np.cumsum(c[1:])])
    out, i, n = [path[0]], 0, len(path)
    while i < n - 1:
        for j in range(n - 1, i, -1):
            if j == i + 1:
                best = path[j:j + 1]
                break
            best = None
            for order in permutations(range(3)):
                cells = _leg(path[i], path[j], order)
                cc = cost[tuple(cells.T)]
                if np.isfinite(cc).all() and cc.sum() <= cum[j] - cum[i] + 1e-9:
                    best = cells
                    break
            if best is not None:
                break
        out.extend(best)
        i = j
    return np.asarray(out, int)


def route(geometry: dict, links: list[dict], grid_mm: float = GRID_MM, clear_mm: float = CLEAR_MM,
          free_cost: float = FREE_COST) -> dict:
    """links: [{"id", "from", "to", "kind", "interface", "wires"}] between part ids of geometry["world"].
    Returns {"routes": [...], "channel_wires_max", "grid_mm", "clear_mm", "free_cost", "format"}; a route has
    path_mm (corner points), length_mm, in_channel_mm, routed and, when it is not routed, problem."""
    from skimage.graph import MCP_Geometric

    inner = geometry.get("inner_mm") or {}
    lo0, hi0 = np.asarray(inner["lo"], float), np.asarray(inner["hi"], float)
    n = np.maximum(1, np.floor((hi0 - lo0) / grid_mm).astype(int))
    axes = [lo0[k] + (np.arange(n[k]) + 0.5) * (hi0[k] - lo0[k]) / n[k] for k in range(3)]
    step = (hi0 - lo0) / n
    C = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1)            # (nx, ny, nz, 3) cube centres
    parts, other, channels = _boxes(geometry)
    blocked = np.zeros(C.shape[:3], bool)
    for lo, hi in list(parts.values()) + other:
        blocked |= _dist(C, lo, hi) < clear_mm
    in_channel = np.zeros(C.shape[:3], bool)
    for lo, hi in channels:
        in_channel |= _inside(C, lo, hi)
    cost = np.where(in_channel, 1.0, free_cost)
    cost[blocked] = np.inf

    def near(pid: str) -> tuple[np.ndarray, np.ndarray]:
        lo, hi = parts[pid]
        d = _dist(C, lo, hi)
        m = (~blocked) & (d <= clear_mm + float(step.max()) * 1.01)
        return np.argwhere(m), d[m]

    routes, through = [], np.zeros(C.shape[:3], float)
    through_p = np.zeros(C.shape[:3], float)
    for ln in links:
        r = {k: ln[k] for k in ("id", "from", "to", "kind", "interface", "wires") if k in ln}
        if ln["from"] not in parts or ln["to"] not in parts:
            routes.append({**r, "routed": False, "problem": "one end is not a packed part", "path_mm": [],
                           "length_mm": None, "in_channel_mm": None})
            continue
        s, ds = near(ln["from"])
        e, de = near(ln["to"])
        if not len(s) or not len(e):
            who = ln["from"] if not len(s) else ln["to"]
            routes.append({**r, "routed": False, "problem": f"no free space next to {who} for a connector",
                           "path_mm": [], "length_mm": None, "in_channel_mm": None})
            continue
        mcp = MCP_Geometric(cost, fully_connected=False)
        cum, _ = mcp.find_costs([tuple(x) for x in s], [tuple(x) for x in e], find_all_ends=True)
        reach = cum[tuple(e.T)]
        if not np.isfinite(reach).any():
            routes.append({**r, "routed": False, "problem": "no free path between the two parts", "path_mm": [],
                           "length_mm": None, "in_channel_mm": None})
            continue
        j = int(np.argmin(reach))
        path = _straighten(np.asarray(mcp.traceback(tuple(e[j]))), cost)  # start -> end, cube indices
        pts = C[tuple(path.T)]
        seg = np.abs(np.diff(pts, axis=0)).sum(1)
        ch = in_channel[tuple(path.T)]
        through[tuple(path.T)] += float(ln.get("wires") or 0)
        if ln.get("kind") in POWER_KINDS:
            through_p[tuple(path.T)] += float(ln.get("wires") or 0)
        keep = [0] + [i for i in range(1, len(pts) - 1)
                      if not np.allclose(pts[i] - pts[i - 1], pts[i + 1] - pts[i])] + [len(pts) - 1]
        keep = sorted(set(keep))
        # each end starts on the part's surface: the point of its box nearest the first (last) free cube
        a = np.clip(pts[0], *parts[ln["from"]]); b = np.clip(pts[-1], *parts[ln["to"]])
        corners = [a] + [pts[i] for i in keep] + [b]
        stub = float(np.linalg.norm(pts[0] - a) + np.linalg.norm(pts[-1] - b))
        routes.append({**r, "routed": True, "problem": None,
                       "path_mm": [[round(float(x), 2) for x in q] for q in corners],
                       "length_mm": round(float(seg.sum()) + stub, 1),
                       "in_channel_mm": round(float(seg[ch[1:] & ch[:-1]].sum()), 1)})
    busiest, busiest_p = 0.0, 0.0
    if in_channel.any():
        k = np.argmax(np.where(in_channel, through, -1.0))
        busiest, busiest_p = float(through.flat[k]), float(through_p.flat[k])
    return {"format": FORMAT, "grid_mm": grid_mm, "clear_mm": clear_mm, "free_cost": free_cost,
            "channel_mm": [[float(x) for x in lo] + [float(x) for x in hi] for lo, hi in channels],
            "channel_thickness_mm": round(min(float((hi - lo).min()) for lo, hi in channels), 2) if channels else None,
            "channel_wires_max": int(round(busiest)), "channel_power_wires": int(round(busiest_p)), "routes": routes}
