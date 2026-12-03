"""Fusion 360 cross-check: compare the result of the Fusion script (t2s_v6/fusion_check_t2s/fusion_check_t2s.py) with the app's
own values in the export package's assembly.json.

Fusion measures each part as a faceted solid made from the very mesh the app placed, so volume, centre of mass and
inertia must agree closely; the interference analysis must find no overlap between parts (the app certified the
layout); the minimum part-to-part distance is shown next to the app's minimum clearance.

Fusion works in cm and kg and uses the density of the body's material (whatever it defaulted to), so its mass and
inertia are rescaled to the app's mass of the part before comparing: the check is about geometry, not materials.
"""
from __future__ import annotations

import numpy as np

RESULT_FORMAT = "t2s-fusion-result/1"
VOLUME_REL_TOL = 0.002          # relative volume difference allowed
COM_TOL_MM = 0.05               # centre-of-mass distance allowed (mm)
INERTIA_REL_TOL = 0.01          # principal moments, relative to the largest one
INTERFERENCE_TOL_MM3 = 0.01     # overlap volume below this is facet noise, not interference
CLEARANCE_TOL_MM = 0.05         # Fusion's minimum distance vs the app's minimum clearance


def _f(x):
    return None if x is None else float(x)


def compare(asm: dict, res: dict) -> dict:
    """Comparison table and verdict. asm: the package's assembly.json; res: fusion_result.json."""
    if res.get("format") != RESULT_FORMAT:
        raise ValueError(f"not a Fusion result file (format {res.get('format')!r}, expected {RESULT_FORMAT})")
    lay = asm["layout"]
    if (res.get("layout") or {}).get("id") != lay["id"]:
        raise ValueError(f"the result is for layout {(res.get('layout') or {}).get('id')}, not {lay['id']}")
    if lay.get("hash") and (res.get("layout") or {}).get("hash") not in (None, lay["hash"]):
        raise ValueError("the result was made from another version of this layout (hash differs)")
    bodies = {b["id"]: b for b in res.get("bodies", [])}
    kinds = {p["id"]: "part" for p in asm["parts"]} | {h["id"]: "hardware" for h in asm["hardware"]}

    rows, problems = [], []
    tot_m_app = tot_m_f = 0.0
    com_app = np.zeros(3)
    com_f = np.zeros(3)
    for p in asm["parts"]:
        b = bodies.get(p["id"])
        row = {"id": p["id"], "name": p["name"], "converted": bool(b and b.get("converted")),
               "error": (b or {}).get("error") if b else "missing from the Fusion result"}
        if not row["converted"]:
            row["ok"] = False
            problems.append(f"{p['name']}: not converted to a solid in Fusion ({row['error']})")
            rows.append(row)
            continue
        v_app = _f(p.get("app_volume_mm3"))
        v_f = float(b["volume_cm3"]) * 1000.0
        row["volume_app_mm3"], row["volume_fusion_mm3"] = v_app, v_f
        row["volume_rel"] = abs(v_f - v_app) / v_app if v_app else None
        c_app = np.asarray(p.get("app_com_world_mm") or [np.nan] * 3, float)
        c_f = np.asarray(b["com_cm"], float) * 10.0
        row["com_app_mm"], row["com_fusion_mm"] = c_app.tolist(), c_f.tolist()
        row["com_dist_mm"] = float(np.linalg.norm(c_f - c_app)) if np.all(np.isfinite(c_app)) else None
        m_app = _f(p.get("app_mass_kg"))
        m_f = float(b.get("mass_kg") or 0.0)
        row["mass_app_kg"] = m_app
        row["mass_from_fusion_volume_kg"] = v_f * float(p.get("density_kg_m3") or 0.0) * 1e-9
        # the script gives each solid a material whose density yields the app's mass; Fusion's mass then equals it
        row["mass_fusion_kg"] = m_f
        row["material"] = b.get("material")
        row["material_assumed"] = b.get("material_assumed")
        row["mass_source"] = p.get("mass_source")
        row["inertia_rel"] = None
        I_app = p.get("app_inertia_world_about_com_kgm2")
        if I_app is not None and b.get("principal_kgcm2") and m_app and m_f > 0:
            # Fusion's principal moments (kg cm^2, its density) rescaled to the app's mass, in kg m^2
            pf = np.sort(np.asarray(b["principal_kgcm2"], float) * (m_app / m_f) * 1e-4)
            pa = np.sort(np.linalg.eigvalsh(np.asarray(I_app, float)))
            row["principal_app_kgm2"], row["principal_fusion_kgm2"] = pa.tolist(), pf.tolist()
            row["inertia_rel"] = float(np.max(np.abs(pf - pa)) / max(np.max(pa), 1e-30))
        checks = [row["volume_rel"] is not None and row["volume_rel"] <= VOLUME_REL_TOL,
                  row["com_dist_mm"] is not None and row["com_dist_mm"] <= COM_TOL_MM,
                  row["inertia_rel"] is None or row["inertia_rel"] <= INERTIA_REL_TOL]
        row["ok"] = all(checks)
        if not row["ok"]:
            problems.append(f"{p['name']}: volume {row['volume_rel']:.2%} off, centre of mass "
                            f"{row['com_dist_mm']:.3f} mm off, inertia "
                            + ("n/a" if row["inertia_rel"] is None else f"{row['inertia_rel']:.2%}") + " off")
        if m_app:
            tot_m_app += m_app
            tot_m_f += m_app
            com_app += m_app * c_app
            com_f += m_app * c_f
        rows.append(row)

    assembly = None
    if tot_m_app > 0:
        ca, cf = com_app / tot_m_app, com_f / tot_m_f
        assembly = {"mass_kg": tot_m_app, "com_app_mm": ca.tolist(), "com_fusion_mm": cf.tolist(),
                    "com_dist_mm": float(np.linalg.norm(cf - ca))}

    itf = res.get("interference") or {}
    part_pairs, hw_pairs = [], []
    for q in itf.get("pairs", []) or []:
        vol = None if q.get("volume_cm3") is None else float(q["volume_cm3"]) * 1000.0
        item = {"a": q.get("a"), "b": q.get("b"), "volume_mm3": vol}
        if vol is not None and vol < INTERFERENCE_TOL_MM3:
            continue
        both_parts = kinds.get(q.get("a")) == "part" and kinds.get(q.get("b")) == "part"
        (part_pairs if both_parts else hw_pairs).append(item)
    if not itf.get("done"):
        problems.append(f"interference analysis did not run in Fusion ({itf.get('error')})")
    for q in part_pairs:
        problems.append(f"Fusion finds parts {q['a']} and {q['b']} overlapping"
                        + ("" if q["volume_mm3"] is None else f" ({q['volume_mm3']:.3f} mm³)"))

    md = res.get("min_distance") or {}
    d = [float(x["mm"]) for x in md.get("pairs", []) or []]
    app_clear = _f(((asm.get("app_results") or {}).get("validation") or {}).get("min_clearance_mm"))
    fusion_min = min(d) if d else None
    clearance = {"fusion_min_mm": fusion_min, "app_min_mm": app_clear, "pairs_measured": len(d),
                 "pairs_total": md.get("pairs_total"), "complete": bool(md.get("complete"))}
    if fusion_min is not None and app_clear is not None:
        clearance["diff_mm"] = fusion_min - app_clear
        # the app's minimum also counts walls and hardware, Fusion's only part pairs: Fusion may find more room,
        # never less
        clearance["agrees"] = fusion_min >= app_clear - CLEARANCE_TOL_MM
        if not clearance["agrees"]:
            problems.append(f"Fusion measures two parts {fusion_min:.3f} mm apart, closer than the app's minimum "
                            f"clearance {app_clear:.3f} mm")

    verdict = "PASS" if not problems and itf.get("done") else "FAIL"
    return {"layout_id": lay["id"], "verdict": verdict, "problems": problems,
            "fusion": res.get("fusion"), "seconds": res.get("seconds"), "step_file": res.get("step_file"),
            "f3d_file": res.get("f3d_file"),
            "parts": rows, "assembly": assembly,
            "interference": {"done": bool(itf.get("done")), "part_pairs": part_pairs, "hardware_pairs": hw_pairs,
                             "hardware_unanalysed": list(itf.get("hardware_unanalysed") or [])},
            "clearance": clearance,
            "tolerances": {"volume_rel": VOLUME_REL_TOL, "com_mm": COM_TOL_MM, "inertia_rel": INERTIA_REL_TOL,
                           "interference_mm3": INTERFERENCE_TOL_MM3, "clearance_mm": CLEARANCE_TOL_MM},
            "hardware_converted": sum(1 for h in asm["hardware"] if (bodies.get(h["id"]) or {}).get("converted")),
            "hardware_total": len(asm["hardware"])}
