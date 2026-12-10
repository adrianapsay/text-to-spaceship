"""route_harness: which packed parts connect, over what, and the route each cable takes (engine/harness.py).

The netlist comes from the Builder's catalog, the same values its interface checks read (t2s.builder.compat):
- power: the power board feeds every powered part, one supply and one return per rail the part needs (its published
  supply voltages); the battery connects to the power board;
- data: every part with a data interface connects to the flight computer over the simplest interface both list;
- image: a camera with a fast image interface the computer also lists gets its own cable for the image data.
Conductor counts follow each interface's definition (I2C is two signals and a ground) and are ASSUMED: makers' pin-outs
are not in the catalog. Parts outside the frame (solar panels, antennas) are listed as not routed: the layout does not
place them.
"""
from __future__ import annotations

import json
import time

from .. import contract as C
from .. import verifiers
from ..engine import harness as H
from ..engine import structure as S
from . import core
from .errors import ServiceError

FILE = "harness.json"

# conductors per data link, from each interface's definition; one ground per cable (ASSUMED)
WIRES = {
    "I2C": (3, "SDA, SCL and ground (I2C is a two-wire bus)"),
    "CAN": (3, "CAN-H, CAN-L and ground"),
    "RS-485": (3, "one differential pair and ground"),
    "UART": (3, "transmit, receive and ground"),
    "RS-422": (5, "two differential pairs (one each way) and ground"),
    "SPI": (5, "clock, data in, data out, chip select and ground"),
    "USB": (4, "power, D+, D− and ground"),
    "SpaceWire": (8, "four differential pairs (data and strobe, each way)"),
    "Ethernet": (8, "four twisted pairs"),
    "LVDS": (7, "three differential pairs (clock and two data lanes, ASSUMED) and ground"),
}
PREFER = ["I2C", "CAN", "RS-485", "UART", "RS-422", "SPI", "USB", "SpaceWire", "Ethernet", "LVDS"]
NO_DATA = {"structure", "solar_panel", "antenna", "magnetorquer"}


def _path(rd, vid: str):
    return rd.variant_dir(vid) / FILE


def read(rd, vid: str) -> dict | None:
    """The stored routes for this layout, if they belong to the layout as it is now."""
    p = _path(rd, vid)
    if not p.is_file():
        return None
    try:
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("geometry_sha") != S.geometry_sha(rd.variant_dir(vid)) or r.get("format") != H.FORMAT:
            return None
    except (OSError, json.JSONDecodeError):
        return None
    return r


def netlist(run: C.RunRecord, placed: set[str]) -> tuple[list[dict], list[str], list[str]]:
    """(links, not_routed, assumptions) for the run's packed parts."""
    from t2s.builder import catalog as K
    from t2s.builder.compat import ifaces, supply_text, volt_values

    parts = [p for p in run.parts if p.part_id in placed]
    by_cat: dict[str, list[C.RunPart]] = {}
    for p in parts:
        by_cat.setdefault(p.category, []).append(p)
    eps = (by_cat.get("eps") or [None])[0]
    obc = (by_cat.get("obc") or [None])[0]
    cat = {p.part_id: (K.by_id(p.catalog_id) if p.catalog_id else None) for p in parts}
    obc_if = ifaces(cat[obc.part_id]) if obc and cat.get(obc.part_id) else set()
    links, not_routed, assumed = [], [], set()
    for p in run.parts:
        if p.part_id not in placed and p.role == "external" and p.category in ("solar_panel", "antenna"):
            not_routed.append(f"{p.name}: outside the frame, where the layout does not place it")
    if eps is None:
        not_routed.append("No power board is packed, so no power cables are routed.")
    if obc is None:
        not_routed.append("No flight computer is packed, so no data cables are routed.")
    seen_ext = set()
    not_routed = [x for x in not_routed if not (x in seen_ext or seen_ext.add(x))]
    for p in parts:
        c = cat.get(p.part_id)
        if p.category in ("structure",):
            continue
        # power
        if eps is not None and p is not eps:
            if p.category == "battery":
                links.append({"id": f"battery:{p.part_id}", "from": p.part_id, "to": eps.part_id, "kind": "battery",
                              "interface": "battery bus", "wires": 2, "wires_why": "one pair, positive and return"})
                assumed.add("The battery connects to the power board with one pair (ASSUMED).")
            else:
                singles, ranges = volt_values(supply_text(c)) if c else ([], [])
                rails = len(singles) + len(ranges)
                label = ", ".join([f"{v:g} V" for v in singles] + [f"{a:g}–{b:g} V" for a, b in ranges])
                links.append({"id": f"power:{p.part_id}", "from": eps.part_id, "to": p.part_id, "kind": "power",
                              "interface": label or "supply not published", "wires": 2 * max(1, rails),
                              "wires_why": (f"a supply and a return for each of {rails} rails" if rails > 1 else
                                            "a supply and a return" if rails else
                                            "a supply and a return (its supply voltage is not published)")})
        # data
        if obc is not None and p is not obc and p.category not in NO_DATA and c is not None:
            common = ifaces(c) & obc_if
            pick = next((k for k in PREFER if k in common and k != "LVDS"), None) or \
                next((k for k in PREFER if k in common), None)
            if pick:
                n, why = WIRES[pick]
                links.append({"id": f"data:{p.part_id}", "from": p.part_id, "to": obc.part_id, "kind": "data",
                              "interface": pick, "wires": n, "wires_why": why})
            else:
                not_routed.append(f"{p.name}: no data interface it shares with the flight computer is published")
            fast = ifaces(c, "data") & obc_if
            if p.category == "camera" and fast:
                k = next(x for x in PREFER if x in fast)
                n, why = WIRES[k]
                links.append({"id": f"image:{p.part_id}", "from": p.part_id, "to": obc.part_id, "kind": "image",
                              "interface": k, "wires": n, "wires_why": why})
    assumed |= {"Conductor counts follow each interface's definition; makers' pin-outs are not in the catalog "
                "(ASSUMED).",
                "Connectors may sit on any face of a part not against its mounting wall, so each length is the "
                "shortest a real connector could give (ASSUMED).",
                f"Routes keep {H.CLEAR_MM:g} mm from every part, mount and corner rail, on a {H.GRID_MM:g} mm grid; "
                "tie-down points are not designed."}
    return links, not_routed, sorted(assumed)


BUS_ASSUMED = ("Two boards of the card stack connect through the stack connector they share (the PC/104 bus), with no "
               "cable (ASSUMED: makers' bus pin-outs are not in the catalog, so a pin clash is not checked).")


STACK = "__card_stack__"
STACK_ASSUMED = ("A cable from a board of the card stack leaves from the outside of the stack, at the point nearest the "
                 "other part (ASSUMED: makers' connector positions are not in the catalog).")


def stack_ids(run: C.RunRecord) -> set[str]:
    """The part ids that sit in the card stack (V6's rule; none when V6 is not installed)."""
    from ..engine import parts as P
    P.v6_rules()
    if P.STACK_BOARD is None:
        return set()
    return {p.part_id for p in run.parts if p.role == "packed" and p.catalog_id and P.STACK_BOARD(p.catalog_id)}


def stack_links(run: C.RunRecord, links: list[dict]) -> tuple[list[dict], list[dict]]:
    """(routes on the stack connector, links that still need a cable): a link between two boards of the card stack
    is carried by the connector that joins every board of the stack, so it gets no cable."""
    in_stack = stack_ids(run)
    on_bus, cables = [], []
    for link in links:
        if link["from"] in in_stack and link["to"] in in_stack:
            on_bus.append({**link, "routed": True, "length_mm": 0.0, "in_channel_mm": 0.0, "path_mm": [],
                           "interface": f"{link.get('interface', '')} on the stack connector",
                           "wires_why": "carried by the stack connector the two boards share, no cable"})
        else:
            cables.append(link)
    return on_bus, cables


def _out(run_id: str, vid: str, r: dict, names_by: dict[str, str]) -> C.RouteHarnessOut:
    routes = [C.HarnessRoute(id=x["id"], from_part=x["from"], to_part=x["to"], from_name=names_by.get(x["from"], ""),
                             to_name=names_by.get(x["to"], ""), kind=x["kind"], interface=x.get("interface", ""),
                             wires=x["wires"], wires_why=x.get("wires_why", ""), routed=x["routed"],
                             length_mm=x.get("length_mm"), in_channel_mm=x.get("in_channel_mm"),
                             path_mm=x.get("path_mm") or [], problem=x.get("problem"))
              for x in r.get("routes") or []]
    ok = [x for x in routes if x.routed]
    return C.RouteHarnessOut(
        run_id=run_id, variant_id=vid, routes=routes, routed=len(ok),
        total_length_m=round(sum(x.length_mm or 0 for x in ok) / 1000, 3) if ok else None,
        wire_length_m=round(sum((x.length_mm or 0) * x.wires for x in ok) / 1000, 3) if ok else None,
        channel_wires_max=int(r.get("channel_wires_max") or 0), channel_thickness_mm=r.get("channel_thickness_mm"),
        not_routed=r.get("not_routed") or [], assumptions=r.get("assumptions") or [],
        method=("Minimum-cost path on a grid of the frame's free space (scikit-image MCP_Geometric), preferring the "
                "harness channel, then straightened at no extra cost."),
        seconds=r.get("seconds"), checked_by=verifiers.verifier("harness"))


def route_harness(inp: C.RouteHarnessIn) -> C.RouteHarnessOut:
    rd = core._rd(inp.run_id)
    run = rd.read_run()
    vid = inp.variant_id or run.best_variant_id
    if not vid or vid not in rd.variant_ids():
        raise ServiceError("not_ready", f"Run {rd.run_id} has no packed layout yet; wait for it (get_run) or name a "
                                        "variant.")
    v = core._variant(rd, vid)
    if v.status != "done":
        raise ServiceError("not_ready", f"Layout {vid} is not packed and checked yet (status {v.status}).")
    names_by = {p.part_id: p.name for p in run.parts}
    old = read(rd, vid)
    if old is not None:
        return _out(rd.run_id, vid, old, names_by)
    try:
        g = rd.read_json(f"variants/{vid}/geometry.json")
    except (OSError, ValueError) as e:
        raise ServiceError("not_ready", f"Layout {vid} has no geometry to route through ({e}).") from e
    t0 = time.time()
    links, not_routed, assumed = netlist(run, set((g.get("world") or {}).keys()))
    on_bus, links = stack_links(run, links)
    # A cable between a stack board and a part outside the stack leaves from the stack's outside (boards sit 2.2 mm
    # apart, with no room between them for a connector), so the router sees the stack as one block.
    block = (g.get("static_boxes") or {}).get("stack_reserve")
    in_stack = stack_ids(run)
    routed_from = links
    if block and in_stack:
        g = {**g, "world": {**(g.get("world") or {}), STACK: [block["lo"], block["hi"]]}}
        routed_from = [{**ln, "from": STACK if ln["from"] in in_stack else ln["from"],
                        "to": STACK if ln["to"] in in_stack else ln["to"]} for ln in links]
        if any(a != b for a, b in zip(routed_from, links)):
            assumed = sorted(set(assumed) | {STACK_ASSUMED})
    r = H.route(g, routed_from)
    for x, ln in zip(r["routes"], links):
        x["wires_why"] = ln.get("wires_why", "")
        x["from"], x["to"] = ln["from"], ln["to"]
        if x.get("problem"):
            x["problem"] = x["problem"].replace(STACK, "the card stack")
    r["routes"] = r["routes"] + on_bus
    if on_bus:
        assumed = sorted(set(assumed) | {BUS_ASSUMED})
    r.update({"run_id": rd.run_id, "variant_id": vid, "geometry_sha": S.geometry_sha(rd.variant_dir(vid)),
              "not_routed": not_routed, "assumptions": assumed, "seconds": round(time.time() - t0, 2)})
    S._write(_path(rd, vid), r)
    return _out(rd.run_id, vid, r, names_by)
