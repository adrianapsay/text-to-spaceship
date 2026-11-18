"""Regenerate v4/fixtures/run-sample/ (brief.json, run.json, events.jsonl, variants.json, compare.json).

A hand-built, self-consistent sample run for builders to code against before the engine exists: one 3U brief,
V1 and V4 packers x 3 seeds. Poses are placed by hand (not by the packer), but every number below is computed from
them: world boxes from t2s.core.rotations, box gaps, containment margins, mass and centre of mass from catalog
masses, and the checks and failure payloads from those numbers. All parts are IDEALIZED boxes of catalog dims_mm
(V3's data/builder/cad holds no STL here). It is a fixture, not an engine result.

    . tools/env.sh && cd backend && uv run --frozen python ../v4/fixtures/make_run_sample.py
"""
from __future__ import annotations

import hashlib
import itertools
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path[:0] = [str(REPO / "v4" / "server"), str(REPO / "backend" / "src"), str(REPO)]

import numpy as np
from t2s_v4 import contract as C

from t2s.builder.send import unenforced
from t2s.core.formfactor import FORM_FACTORS
from t2s.core.rotations import ROTATIONS

OUT = HERE / "run-sample"
CATALOG = REPO / "backend" / "src" / "t2s" / "builder" / "catalog" / "data"
RUN_ID = "run-20261115-210410-fixture"
T0 = datetime(2026, 11, 15, 21, 4, 10, tzinfo=timezone(timedelta(hours=-8)))
FF = "3U"
ENV = np.array(FORM_FACTORS[FF]["envelope_mm"])
LO, HI = -ENV / 2, ENV / 2
COM_BOX = np.array(FORM_FACTORS[FF]["com_box_mm"])
C_PP, C_WALL = 2.2, 1.2
BUDGET = 2000

BRIEF = {
    "format": "t2s-brief/1",
    "id": "fixture-3u-earth-imager",
    "title": "3U Earth imager with three reaction wheels (V4 fixture)",
    "category": "simple",
    "difficulty": 2,
    "mission_summary": "A 3U CubeSat that takes 5 m class colour images of farmland from a sun-synchronous orbit "
                       "and downlinks them over UHF.",
    "form_factor": "3U",
    "required_parts": [
        {"catalog_id": "dragonfly-aerospace-gecko", "qty": 1, "slot": "payload", "subsystem": "payload"},
        {"catalog_id": "cubespace-cubewheel-cw0162", "qty": 3, "subsystem": "adcs"},
        {"catalog_id": "aac-clyde-space-optimus-40", "qty": 1, "subsystem": "power"},
        {"catalog_id": "aac-clyde-space-starbuck-nano", "qty": 1, "subsystem": "power"},
        {"catalog_id": "aac-clyde-space-pulsar-utrx", "qty": 1, "slot": "radio_ttc", "subsystem": "comms"},
        {"catalog_id": "gomspace-nanomind-a3200", "qty": 1, "subsystem": "obc"},
        {"catalog_id": "spacemanic-celeste", "qty": 1, "subsystem": "gnss"},
        {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u", "qty": 1, "subsystem": "comms"},
        {"catalog_id": "aac-clyde-space-zaphod-3u", "qty": 1, "subsystem": "structure"},
    ],
    "constraints": {"max_mass_kg": 3.0, "com_offset_max_mm": 40.0, "min_clearance_mm": 2.0,
                    "required_subsystems": ["payload", "adcs", "power", "comms", "obc", "structure"]},
    "preferences": {"cost_performance": 0.4, "note": "Student team; keep it simple."},
    "expected": {"feasible": True, "reason": "Nine small catalog parts in a 3U at about 2 kg."},
    "notes": "V4 contract fixture (v4/fixtures/run-sample). The antenna is external hardware and the frame is not "
             "packed.",
}
ROLE = {"isispace-vhf-uhf-antenna-1u-3u": "external", "aac-clyde-space-zaphod-3u": "frame"}


# ============================================================================================ parts
def catalog() -> dict[str, dict]:
    out = {}
    for f in sorted(CATALOG.glob("*.json")):
        for c in json.loads(f.read_text(encoding="utf-8")):
            out[c["id"]] = c
    return out


def catalog_version() -> str:
    h = hashlib.sha256()
    for f in sorted(CATALOG.glob("*.json")):
        h.update(f.name.encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def run_parts(cat: dict) -> list[C.RunPart]:
    parts = []
    for rp in BRIEF["required_parts"]:
        c = cat[rp["catalog_id"]]
        d = c["dimensions_mm"]
        dims = [float(d["x"]), float(d["y"]), float(d["z"])]
        m = c["mass_kg"]
        src = m.get("source")
        url = c.get("datasheet_url") or (c["sources"].get(src or "S1") or {}).get("url")
        for n in range(1, rp["qty"] + 1):
            parts.append(C.RunPart(
                part_id=C.instance_id(c["id"], n, rp["qty"]), catalog_id=c["id"],
                name=f"{c['manufacturer']} {c['product']}", vendor=c["manufacturer"], category=c["category"],
                subsystem=rp.get("subsystem"), role=ROLE.get(c["id"], "packed"), mass_kg=m.get("value"),
                mass_source=f"catalog {src}" if src else "catalog", source_url=url, dimensions_mm=dims,
                bbox_min_mm=[-v / 2 for v in dims], bbox_max_mm=[v / 2 for v in dims], shape="idealized_box",
                labels=["IDEALIZED", "simplified shape"]))
    return parts


# ============================================================================================ geometry
def orient_for(dims, want, k: int = 0) -> int:
    """The k-th rotation index whose rotated box has extents `want` (k varies the index among equivalent ones)."""
    hits = [i for i, r in enumerate(ROTATIONS) if np.allclose(np.abs(r) @ np.asarray(dims), want)]
    return hits[k % len(hits)]


def world_box(dims, orient: int, pos) -> tuple[np.ndarray, np.ndarray]:
    half = (np.abs(ROTATIONS[orient]) @ np.asarray(dims, float)) / 2
    p = np.asarray(pos, float)
    return p - half, p + half


def box_gap(amin, amax, bmin, bmax) -> tuple[float, int, int]:
    """(gap mm, axis, sign of b relative to a); gap < 0 means the boxes overlap."""
    seps = np.maximum(bmin - amax, amin - bmax)
    ax = int(np.argmax(seps))
    sign = 1 if bmin[ax] - amax[ax] >= amin[ax] - bmax[ax] else -1
    return float(seps[ax]), ax, sign


def r3(v) -> list[float]:
    return [round(float(x), 3) for x in v]


AX = "xyz"


# ============================================================================================ layouts
def stack(items, z0: float):
    """items: (part_id, want_dims, x, y, gap_before_mm, k); same-layer items use gap None (share the previous z0)."""
    out, z, layer_top = [], z0, z0
    for pid, want, x, y, gap, k in items:
        if gap is not None:
            z = layer_top + gap
        out.append((pid, want, k, [x, y, z + want[2] / 2]))
        layer_top = max(layer_top, z + want[2]) if gap is None else z + want[2]
    return out


def layouts(dims: dict[str, list[float]]) -> dict[str, dict]:
    cam, w = "dragonfly-aerospace-gecko", "cubespace-cubewheel-cw0162"
    bat, eps, rad = "aac-clyde-space-optimus-40", "aac-clyde-space-starbuck-nano", "aac-clyde-space-pulsar-utrx"
    obc, gnss = "gomspace-nanomind-a3200", "spacemanic-celeste"
    board = lambda pid: tuple(dims[pid])
    side = (24.0, 46.0, 46.0)
    flat = (46.0, 46.0, 24.0)
    wx = HI[0] - C_WALL - 12.0                       # wheel column hugging +x
    cx = LO[0] + C_WALL + 32.5                       # camera hugging -x

    def compact(z0, k, wheel3_y=-24.9):              # V4 style: wheels beside the camera, small boards side by side
        a = stack([(cam, board(cam), cx, 0.0, 0.0, k)], z0)
        a += [(f"{w}.1", side, k, [wx, -24.9, z0 + 23.0]), (f"{w}.2", side, k + 1, [wx, 24.9, z0 + 23.0]),
              (f"{w}.3", side, k, [wx, wheel3_y, z0 + 46.0 + 2.6 + 23.0])]
        top = z0 + 105.0
        a += stack([(bat, board(bat), 0.0, 0.0, 2.6, k), (eps, board(eps), 0.0, 0.0, 2.4, k),
                    (rad, board(rad), 0.0, 0.0, 2.5, k), (obc, board(obc), 0.0, -22.0, 2.4, k),
                    (gnss, board(gnss), 0.0, 23.0, None, k)], top)
        return a

    def column(z0, k):                               # wheels in one column beside the camera, boards above
        a = stack([(cam, board(cam), cx, 0.0, 0.0, k)], z0)
        a += [(f"{w}.{i + 1}", side, k + i, [wx, 0.0, z0 + 23.0 + i * 48.4]) for i in range(3)]
        top = z0 + 3 * 46.0 + 2 * 2.4
        a += stack([(bat, board(bat), 0.0, 0.0, 2.5, k), (eps, board(eps), 0.0, 0.0, 2.4, k),
                    (rad, board(rad), 0.0, 0.0, 2.5, k), (obc, board(obc), 0.0, 0.0, 2.4, k),
                    (gnss, board(gnss), 0.0, 0.0, 2.6, k)], top)
        return a

    def grid(z0, k, eps_gap=2.4):                    # V1 style: camera, a flat 2x2 wheel layer, then the stack
        a = stack([(cam, board(cam), 0.0, 0.0, 0.0, k)], z0)
        wz = z0 + 105.0 + 2.5 + 12.0
        a += [(f"{w}.1", flat, k, [-24.5, -24.5, wz]), (f"{w}.2", flat, k, [24.5, -24.5, wz]),
              (f"{w}.3", flat, k + 1, [-24.5, 24.5, wz])]
        top = z0 + 105.0 + 2.5 + 24.0
        a += stack([(bat, board(bat), 0.0, 0.0, 2.5, k), (eps, board(eps), 0.0, 0.0, eps_gap, k),
                    (rad, board(rad), 0.0, 0.0, 2.5, k), (obc, board(obc), 0.0, 0.0, 2.4, k),
                    (gnss, board(gnss), 0.0, 0.0, 2.6, k)], top)
        return a

    return {
        # variant_id: (packer, seed, poses builder, CoM z target or explicit z0, wall seconds)
        "v4-s1": dict(packer="V4", seed=1, build=lambda z0: compact(z0, 0), com_z=-3.0, pack_s=41.7),
        "v4-s2": dict(packer="V4", seed=2, build=lambda z0: column(z0, 1), com_z=4.0, pack_s=44.2),
        "v4-s3": dict(packer="V4", seed=3, build=lambda z0: compact(z0, 2, wheel3_y=HI[1] + 3.4 - 23.0),
                      com_z=-1.0, pack_s=46.9),
        "v1-s1": dict(packer="V1", seed=1, build=lambda z0: grid(z0, 0), com_z=2.0, pack_s=23.5),
        "v1-s2": dict(packer="V1", seed=2, build=lambda z0: grid(z0, 1, eps_gap=1.6), com_z=-6.0, pack_s=22.8),
        "v1-s3": dict(packer="V1", seed=3, build=lambda z0: column(z0, 2), com_z=-52.0, pack_s=24.1),
    }


# ============================================================================================ certify (fixture)
def certify(vid: str, spec: dict, parts: dict[str, C.RunPart], structured: bool = True) -> C.VariantRecord:
    packed = [p for p in parts.values() if p.role == "packed"]
    mass = {p.part_id: p.mass_kg for p in packed}

    def poses_at(z0):
        return [(pid, orient_for(parts[pid].dimensions_mm, want, k), pos) for pid, want, k, pos in spec["build"](z0)]

    # choose z0 so the packed CoM lands at the target z (the CoM moves 1:1 with a rigid shift)
    p0 = poses_at(0.0)
    com0 = sum(mass[pid] * np.asarray(pos) for pid, _, pos in p0) / sum(mass.values())
    z0 = round(spec["com_z"] - float(com0[2]), 2)
    poses = [(pid, o, r3(pos)) for pid, o, pos in poses_at(z0)]
    boxes = {pid: world_box(parts[pid].dimensions_mm, o, pos) for pid, o, pos in poses}
    placements = [C.Placement(part_id=pid, orient=o, position_mm=pos, world_min_mm=r3(boxes[pid][0]),
                              world_max_mm=r3(boxes[pid][1])) for pid, o, pos in poses]

    # pairs (boxes: the G0 axis gap settles every pair)
    pairs = []
    for a, b in itertools.combinations([pid for pid, _, _ in poses], 2):
        g, ax, sign = box_gap(*boxes[a], *boxes[b])
        lvl = "G0" if g >= 0 else "OVERLAP"
        pairs.append((C.PairCheck(a=a, b=b, level=lvl, gap_lb_mm=round(g, 3) if g >= 0 else -1.0,
                                  required_mm=C_PP, ok=g >= C_PP), ax, sign))
    worst, wax, wsign = min(pairs, key=lambda t: t[0].gap_lb_mm)

    # containment: margin from each part to the envelope (needs C_WALL)
    margins = {pid: min(float(np.min(bmin - LO)), float(np.min(HI - bmax))) for pid, (bmin, bmax) in boxes.items()}
    overflow = max(0.0, -min(margins.values()))
    bad_wall = [pid for pid, m in margins.items() if m < C_WALL - 1e-9]

    m_packed = sum(mass.values())
    m_ext = sum(p.mass_kg for p in parts.values() if p.role == "external")
    m_frame = sum(p.mass_kg for p in parts.values() if p.role == "frame")
    com = sum(mass[pid] * (boxes[pid][0] + boxes[pid][1]) / 2 for pid in boxes) / m_packed
    off = float(np.linalg.norm(com))
    vol = sum(float(np.prod(parts[pid].dimensions_mm)) for pid in boxes)
    # fill against the usable envelope (this fixture's containment box: the envelope less C_WALL on every side)
    fill = 100.0 * vol / float(np.prod(ENV - 2 * C_WALL))
    cons = BRIEF["constraints"]
    metrics = C.VariantMetrics(
        fill_pct=round(fill, 1), mass_kg=round(m_packed + m_ext + m_frame, 4), mass_packed_kg=round(m_packed, 4),
        mass_external_kg=round(m_ext, 4), mass_frame_kg=round(m_frame, 4), mass_limit_kg=cons["max_mass_kg"],
        com_mm=r3(com), com_offset_mm=round(off, 2), min_clearance_mm=worst.gap_lb_mm, min_clearance_exact=False,
        min_clearance_pair=[worst.a, worst.b], overflow_mm=round(overflow, 3))
    # keep mass_kg exactly the sum after rounding
    metrics.mass_kg = round(metrics.mass_packed_kg + metrics.mass_external_kg + metrics.mass_frame_kg, 4)

    checks: list[C.CheckResult] = []
    failures: list[C.Failure] = []
    violations: list[str] = []
    eng: list[C.Failure] = []
    if overflow > 0:
        pid = min(margins, key=margins.get)
        bmin, bmax = boxes[pid]
        ax = int(np.argmax(np.maximum(bmax - HI, LO - bmin)))
        sign = "-" if bmax[ax] > HI[ax] else "+"
        eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=[pid], measured=round(overflow, 3), limit=0.0,
                             unit="mm", hint=C.Hint(axis=f"{sign}{AX[ax]}", mm=round(overflow, 3))))
        violations.append(f"overflow: {pid} reaches {overflow:.3f} mm outside the envelope ({AX[ax]})")
    if np.any(np.abs(com) > COM_BOX):
        eng.append(C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=[p.part_id for p in packed],
                             measured=r3(com)[2], limit=float(COM_BOX[2]), unit="mm"))
        violations.append("COM outside the CDS box")

    # layout_validated: pairs, containment and the engineering list (spec section 4)
    lv_fail: list[C.Failure] = []
    for pc, ax, sign in pairs:
        if not pc.ok:
            violations.append(f"pair {pc.a} / {pc.b}: {pc.gap_lb_mm:.3f} mm < required {pc.required_mm:.3f} mm "
                              f"({pc.level})")
            lv_fail.append(C.Failure(check=C.LAYOUT_VALIDATED, parts=[pc.a, pc.b], measured=pc.gap_lb_mm,
                                     limit=pc.required_mm, unit="mm", level=pc.level,
                                     hint=C.Hint(axis=f"{'+' if sign > 0 else '-'}{AX[ax]}",
                                                 mm=round(pc.required_mm - pc.gap_lb_mm, 3))))
    for pid in bad_wall:
        bmin, bmax = boxes[pid]
        ax = int(np.argmin(np.minimum(bmin - LO, HI - bmax)))
        sign = "-" if HI[ax] - bmax[ax] < bmin[ax] - LO[ax] else "+"
        violations.append(f"containment: {pid} is {margins[pid]:.3f} mm from the envelope (needs {C_WALL} mm)")
        lv_fail.append(C.Failure(check=C.LAYOUT_VALIDATED, parts=[pid], measured=round(margins[pid], 3),
                                 limit=C_WALL, unit="mm", hint=C.Hint(axis=f"{sign}{AX[ax]}",
                                                                      mm=round(C_WALL - margins[pid], 3))))
    lv_ok = not lv_fail and not eng
    lv_parts = sorted({p for f in lv_fail + eng for p in f.parts})
    checks.append(C.CheckResult(
        check=C.LAYOUT_VALIDATED, passed=lv_ok, measured=worst.gap_lb_mm if not bad_wall else min(margins.values()),
        limit=C_PP if not bad_wall else C_WALL, unit="mm", parts=lv_parts if not lv_ok else [],
        level=worst.level if not bad_wall else None,
        source="t2s collision ladder G0-G4 and the Stage 2 model (VALIDATED, ENGINEERING-CONSTRAINED)",
        sentence=("The certifier proved every pair at least 2.2 mm apart and every part at least 1.2 mm inside the "
                  "walls, with no engineering violation (VALIDATED, ENGINEERING-CONSTRAINED)." if lv_ok else
                  f"The layout is not VALIDATED: {len(lv_fail) + len(eng)} problem(s), the worst "
                  + (f"{lv_fail[0].parts[0]} sitting {lv_fail[0].measured} mm from a wall where 1.2 mm is needed."
                     if bad_wall else f"a gap of at least {worst.gap_lb_mm} mm between {worst.a} and {worst.b} "
                     f"where 2.2 mm is needed."))))
    failures += lv_fail
    if eng and not lv_fail:
        failures.append(eng[0].model_copy(update={"check": C.LAYOUT_VALIDATED}))

    checks.append(C.CheckResult(check=C.FORM_FACTOR, passed=True, measured="3U", limit="3U", unit="size",
                                source="brief form_factor",
                                sentence="The layout is packed in the 3U envelope the brief asks for."))
    n_req = sum(rp["qty"] for rp in BRIEF["required_parts"])
    checks.append(C.CheckResult(check=C.REQUIRED_PARTS, passed=True, measured=n_req, limit=n_req, unit="parts",
                                source="brief required_parts",
                                sentence=f"All {n_req} required units are in the design, in the asked quantities."))
    subs = cons["required_subsystems"]
    checks.append(C.CheckResult(check=C.REQUIRED_SUBSYSTEMS, passed=True, measured=len(subs), limit=len(subs),
                                unit="subsystems", source="brief constraints.required_subsystems",
                                sentence="Every required subsystem (" + ", ".join(subs) + ") has a part."))
    mk = metrics.mass_kg
    checks.append(C.CheckResult(
        check=C.MAX_MASS, passed=mk <= cons["max_mass_kg"], measured=mk, limit=cons["max_mass_kg"], unit="kg",
        source="brief constraints.max_mass_kg; packed parts + external hardware + frame, catalog masses",
        sentence=f"Total mass is {mk:.3f} kg ({metrics.mass_packed_kg:.3f} kg packed, {m_ext:.3f} kg external, "
                 f"{m_frame:.3f} kg frame) against a {cons['max_mass_kg']:.1f} kg limit."))
    com_ok = off <= cons["com_offset_max_mm"]
    checks.append(C.CheckResult(
        check=C.COM_OFFSET, passed=com_ok, measured=round(off, 2), limit=cons["com_offset_max_mm"], unit="mm",
        parts=[] if com_ok else [p.part_id for p in packed],
        source="brief constraints.com_offset_max_mm; centre of mass of the packed parts (frame and external "
               "hardware excluded)",
        sentence=f"The centre of mass of the packed parts is {off:.1f} mm from the envelope centre; the brief "
                 f"allows {cons['com_offset_max_mm']:.0f} mm."))
    if not com_ok:
        ax = int(np.argmax(np.abs(com)))
        rest = float(np.sum(np.delete(com, ax) ** 2))
        need = abs(float(com[ax])) - float(np.sqrt(max(cons["com_offset_max_mm"] ** 2 - rest, 0.0)))
        failures.append(C.Failure(check=C.COM_OFFSET, parts=[p.part_id for p in packed], measured=round(off, 2),
                                  limit=cons["com_offset_max_mm"], unit="mm",
                                  hint=C.Hint(axis=f"{'+' if com[ax] < 0 else '-'}{AX[ax]}", mm=round(need, 2))))
    mc_ok = worst.gap_lb_mm >= cons["min_clearance_mm"]
    checks.append(C.CheckResult(
        check=C.MIN_CLEARANCE, passed=mc_ok, measured=worst.gap_lb_mm, limit=cons["min_clearance_mm"], unit="mm",
        parts=[worst.a, worst.b], level=worst.level, source="brief constraints.min_clearance_mm",
        sentence=f"The smallest gap is at least {worst.gap_lb_mm} mm, between {worst.a} and {worst.b}; the brief "
                 f"asks for {cons['min_clearance_mm']:.1f} mm."))
    if not mc_ok:
        failures.append(C.Failure(check=C.MIN_CLEARANCE, parts=[worst.a, worst.b], measured=worst.gap_lb_mm,
                                  limit=cons["min_clearance_mm"], unit="mm", level=worst.level,
                                  hint=C.Hint(axis=f"{'+' if wsign > 0 else '-'}{AX[wax]}",
                                              mm=round(cons["min_clearance_mm"] - worst.gap_lb_mm, 3))))
    checks.append(C.CheckResult(
        check=C.ENGINEERING_VIOLATIONS, passed=not eng, measured=len(eng), limit=0, unit="violations",
        parts=sorted({p for f in eng for p in f.parts}), source="Stage 2 model, CDS Rev 14.1 COM box (packed parts)",
        sentence="No engineering violation: nothing outside the envelope, every part mounted, CoM inside the CDS "
                 "box." if not eng else f"{len(eng)} engineering violation(s): {violations[0]}."))
    failures += eng
    n_packed = len(packed)
    checks.append(C.CheckResult(check=C.ALL_PARTS_PLACED, passed=len(boxes) == n_packed, measured=len(boxes),
                                limit=n_packed, unit="parts", source="packer result",
                                sentence=f"All {n_packed} packed units are placed."))

    if not structured:
        failures = [C.PlainFailure(check=f.check, sentence=next(c.sentence for c in checks if c.check == f.check))
                    for f in failures]
    passed = sum(c.passed for c in checks)
    certified = passed == len(checks) and not failures
    bom = bom_rows(parts)
    return C.VariantRecord(
        variant_id=vid, run_id=RUN_ID, brief_rev=1, packer=spec["packer"], seed=spec["seed"], form_factor=FF,
        status="done", verdict=C.variant_verdict("done", certified), certified=certified, checks_passed=passed,
        checks_total=len(checks), checks=checks, failures=failures, metrics=metrics, placements=placements,
        unplaced=[], pairs=[p for p, _, _ in pairs], levels={"G0": sum(p.level == "G0" for p, _, _ in pairs),
                                                              "OVERLAP": sum(p.level == "OVERLAP" for p, _, _ in pairs)},
        violations=violations, budget_evals=BUDGET, evals_used=BUDGET, setup_s=3.1 if spec["seed"] == 1 else 0.0,
        pack_s=spec["pack_s"], certify_s=0.42, bom=bom)


def bom_rows(parts: dict[str, C.RunPart]) -> list[C.BomRow]:
    rows: dict[str, C.BomRow] = {}
    for p in parts.values():
        r = rows.get(p.catalog_id)
        qty = (r.qty if r else 0) + 1
        rows[p.catalog_id] = C.BomRow(
            part_id=p.catalog_id, name=p.name, qty=qty, mass_kg=p.mass_kg,
            line_mass_kg=None if p.mass_kg is None else round(p.mass_kg * qty, 6), vendor=p.vendor,
            source_url=p.source_url, role=p.role, mass_source=p.mass_source)
    return list(rows.values())


# ============================================================================================ events
class Log:
    def __init__(self):
        self.events: list[C.Event] = []
        self.t = T0

    def add(self, kind, stage, actor, data, variant_id=None, wall_s=0.0, evidence=()):
        data = data.model_dump(mode="json", exclude_none=True) if hasattr(data, "model_dump") else data
        self.t += timedelta(seconds=max(wall_s, 0.05))
        self.events.append(C.Event(
            seq=len(self.events) + 1, ts=self.t, run_id=RUN_ID, brief_rev=1, stage=stage, kind=kind, actor=actor,
            variant_id=variant_id, summary=C.event_summary(kind, data, variant_id), data=data,
            evidence=list(evidence), wall_s=round(wall_s, 3)))


def main() -> None:
    cat = catalog()
    plist = run_parts(cat)
    parts = {p.part_id: p for p in plist}
    dims = {p.catalog_id: p.dimensions_mm for p in plist}
    brief_text = json.dumps(BRIEF, indent=2) + "\n"
    sha = hashlib.sha256(brief_text.encode()).hexdigest()

    variants = [certify(vid, spec, parts) for vid, spec in layouts(dims).items()]
    rows = sorted((C.CompareRow(variant_id=v.variant_id, certified=v.certified, checks_passed=v.checks_passed,
                                checks_total=v.checks_total, fill_pct=v.metrics.fill_pct, mass_kg=v.metrics.mass_kg,
                                com_offset_mm=v.metrics.com_offset_mm, min_clearance_mm=v.metrics.min_clearance_mm,
                                min_clearance_exact=v.metrics.min_clearance_exact, packer=v.packer, seed=v.seed,
                                status=v.status, verdict=v.verdict) for v in variants), key=C.rank_key)
    compare = C.CompareVariantsOut(run_id=RUN_ID, brief_rev=1, rows=rows)
    best = rows[0].variant_id if rows[0].certified else None

    sys_actor = C.Actor(role="system", who="validate_brief")
    rules = C.Actor(role="proposer", who="rules")
    cert = C.Actor(role="certifier", who="certify_layout")
    log = Log()
    log.add("brief.validated", "brief", sys_actor, C.BriefValidatedData(ok=True, brief_id=BRIEF["id"],
                                                                        brief_sha256=sha), wall_s=0.08,
            evidence=[C.Evidence(kind="file", ref="run.json", note="brief embedded in the run record")])
    log.add("parts.chosen", "parts", rules, C.PartsChosenData(
        parts=[C.PartChoice(catalog_id=rp["catalog_id"], qty=rp["qty"], role=ROLE.get(rp["catalog_id"], "packed"),
                            subsystem=rp.get("subsystem"), shape="idealized_box") for rp in BRIEF["required_parts"]],
        reason="The rules proposer takes the brief's catalog parts as given; the antenna is external and the frame "
               "is not packed."), wall_s=0.02)
    log.add("note", "parts", C.Actor(role="system", who="engine adapter"), C.NoteData(
        text="No imported CAD for these parts, so every packed part is a box of its catalog dimensions (IDEALIZED, "
             "simplified shape)."))
    order = sorted(variants, key=lambda v: (v.packer, v.seed))
    for v in order:
        log.add("variant.packed", "pack", C.Actor(role="engine", who=f"{v.packer} packer"), C.VariantPackedData(
            packer=v.packer, seed=v.seed, status="done", budget_evals=v.budget_evals, evals_used=v.evals_used,
            setup_s=v.setup_s, pack_s=v.pack_s, placed=len(v.placements), fill_pct=v.metrics.fill_pct),
            variant_id=v.variant_id, wall_s=(v.setup_s or 0) + v.pack_s,
            evidence=[C.Evidence(kind="variant", ref=f"variants/{v.variant_id}/variant.json")])
        for c in v.checks:
            f = next((f for f in v.failures if f.check == c.check), None)
            log.add("check.result", "certify", cert, C.CheckResultData(result=c, failure=f), variant_id=v.variant_id,
                    wall_s=0.04, evidence=[C.Evidence(kind="check", ref=c.check)])
        log.add("certify.verdict", "certify", cert, C.CertifyVerdictData(
            certified=v.certified, verdict=v.verdict, checks_passed=v.checks_passed, checks_total=v.checks_total,
            failed_checks=[c.check for c in v.checks if not c.passed]), variant_id=v.variant_id, wall_s=0.05,
            evidence=[C.Evidence(kind="file", ref=f"variants/{v.variant_id}/certificate.json")])
    bv = next(v for v in variants if v.variant_id == best)
    log.add("output.made", "output", C.Actor(role="system", who="get_outputs"),
            C.OutputMadeData(kind="bom", path=f"variants/{best}/bom.json", rows=len(bv.bom)), variant_id=best,
            wall_s=0.01)

    sent = [{"name": p.name, "category": p.category, "origin": "bbox", "mass_kg": p.mass_kg}
            for p in plist if p.role == "packed"]
    ext = [{"name": p.name, "mass_kg": p.mass_kg} for p in plist if p.role == "external"]
    frame = [{"name": p.name, "mass_kg": p.mass_kg} for p in plist if p.role == "frame"]
    run = C.RunRecord(
        run_id=RUN_ID, created_at=T0, finished_at=log.t, brief=BRIEF, brief_sha256=sha, brief_rev=1,
        engine_commit="0251f93c60207327f1a8964cb4707def26c1e15d", catalog_version=catalog_version(),
        proposer=C.Proposer(kind="rules", name="rules (brief catalog parts)"), model=None, seeds=[1, 2, 3],
        packers=["V1", "V4"], form_factor=FF, budget_evals=BUDGET, wall_limit_s=120.0, feedback="structured",
        status="done", verdict="certified" if best else "no_certified_layout", best_variant_id=best,
        verdict_reason=None if best else "No variant passed every check.",
        envelope=C.Envelope(form_factor=FF, envelope_mm=r3(ENV), lo_mm=r3(LO), hi_mm=r3(HI), com_box_mm=r3(COM_BOX),
                            wall_clearance_mm=C_WALL, part_clearance_mm=C_PP),
        parts=plist,
        not_checked_yet=list(C.NOT_CHECKED_YET_BASE) + unenforced({}, sent, ext, frame),
        wall_s=round((log.t - T0).total_seconds(), 2))

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "brief.json").write_text(brief_text, encoding="utf-8")   # brief_sha256 is over these bytes
    (OUT / "run.json").write_text(run.model_dump_json(indent=1) + "\n", encoding="utf-8")
    (OUT / "events.jsonl").write_text("".join(e.model_dump_json() + "\n" for e in log.events), encoding="utf-8")
    (OUT / "variants.json").write_text(json.dumps([v.model_dump(mode="json") for v in variants], indent=1) + "\n",
                                       encoding="utf-8")
    (OUT / "compare.json").write_text(compare.model_dump_json(indent=1) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r.variant_id}: {r.verdict:14s} {r.checks_passed}/{r.checks_total} fill {r.fill_pct}% "
              f"com {r.com_offset_mm} mm min gap {r.min_clearance_mm} mm")
    print(f"{len(log.events)} events; best {best}")


if __name__ == "__main__":
    main()
