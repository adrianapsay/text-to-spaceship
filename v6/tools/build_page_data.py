"""Turns the saved designs (v6/data/designs/<name>/design.json) into the small files the V6 page reads.
    python v6/tools/build_page_data.py <V4 data folder> <output folder> [one design's name]
With a name, only that design is built and it is listed in <output>/local.json, which is not committed (the page's server does this).
Writes <output>/index.json and <output>/<name>.json. Run from backend/ with the V6 environment (needs numpy, trimesh, t2s).
"""
import os
import base64
import sys
import glob
import json

import numpy
import trimesh

from t2s.core.rotations import ROTATIONS_F

HERE = os.path.dirname(os.path.abspath(__file__))
DESIGNS_FOLDER = os.path.abspath(os.path.join(HERE, "..", "data", "designs"))
V4_DATA = sys.argv[1] if __name__ == "__main__" else None      # imported (add_fusion_to_page.py): only the helpers
OUTPUT = sys.argv[2] if __name__ == "__main__" else None
ONLY = sys.argv[3] if __name__ == "__main__" and len(sys.argv) > 3 else None

# V6 stage -> the V4 pipeline (stage, group) pairs shown in it, in order
STAGES = [
    ("requirements", "Requirements", "What the design has to do, and where each value came from.", [("requirements", "brief"), ("requirements", "mission"), ("requirements", "orbit")]),
    ("parts", "Parts", "The real parts chosen, and whether they suit the mission.", [("subsystems", "payload"), ("subsystems", "attitude"), ("subsystems", "frame_fit")]),
    ("power", "Power and compatibility", "Do the parts work together, and is there enough power and data link?", [("subsystems", "interfaces"), ("verification", "power"), ("verification", "link")]),
    ("layout", "Layout", "Do the parts fit, with clearances, mass and balance inside the limits?", [("layout", "packing"), ("verification", "fit"), ("verification", "mass_balance"), ("layout", "limits"), ("layout", "not_modelled")]),
    ("structure", "Structure and vibration", "Does it survive launch loads, and how is each part held?", [("verification", "structure")]),
    ("thermal", "Thermal", "Do the parts stay inside their temperature ranges?", [("verification", "thermal")]),
    ("environment", "Radiation and lifetime", "Orbit lifetime, disposal and radiation dose.", [("verification", "orbit"), ("verification", "radiation")]),
    ("build", "Cost and build package", "What to buy, what to make and how, and the files.", [("build", "buy"), ("build", "make"), ("build", "assemble")]),
]
RULE_STAGE = {"voltage": "power", "data_interface": "power", "power": "power", "battery": "power", "eps_input": "power", "data": "power", "image_path": "power", "gnss_limits": "power",
              "thermal": "thermal", "mass": "layout", "volume": "layout", "mechanical": "layout", "packing_model": "layout", "clearance": "layout",
              "lifetime": "environment", "disposal": "environment", "bands": "parts", "gsd": "parts", "aperture": "parts", "revisit": "parts",
              "adcs_knowledge": "parts", "adcs_pointing": "parts", "adcs_momentum": "parts"}
BUILDER_STATUS = {"compatible": "pass", "incompatible": "fail", "unknown": "unproven", "assumptions": "pass"}
EXTRA_STATUS = {"estimate_ok": "estimate", "estimate_concern": "estimate_concern", "no_data": "unproven"}
EXTRA_STAGE = {"battery_cycles": "power", "battery_soc": "power", "peak_power": "power", "unpublished_power": "power", "thermal_cases": "thermal", "box_heat": "thermal", "radiation_dose": "environment", "orbit_life_range": "environment", "runtime": "power", "field_of_view": "layout"}
RANK = {"fail": 6, "estimate_concern": 5, "unproven": 4, "not_checked": 3, "estimate": 2, "pass": 1, "given": 0, "not_applicable": 0}


KIND_WORDS = {"gnss": "GNSS receiver", "obc": "flight computer", "eps": "power unit"}
NOTE_MARK = "this is a note, not a failed requirement"


def short_item(item):
    checked = item.get("checked_by")
    how = None
    if isinstance(checked, dict):
        software = ", ".join((s.get("name") or "") + (" " + s["version"] if s.get("version") else "") for s in checked.get("software") or [])
        how = {"method": checked.get("method"), "software": software, "reference": checked.get("reference")}
    elif isinstance(checked, str):
        how = {"method": checked, "software": "", "reference": None}
    inputs = []
    for one in item.get("inputs") or []:
        inputs.append({"name": one.get("name"), "value": one.get("value"), "unit": one.get("unit"), "source": one.get("source")})
    status = item.get("status")
    sentence = item.get("sentence")
    if NOTE_MARK in (sentence or ""):
        # V6 turned a requirement nobody stated into a note. V4 scores that "pass"; the page says it does not apply.
        status = "not_applicable"
        sentence = sentence[:sentence.index(NOTE_MARK) + len(NOTE_MARK)].rstrip() + (" (ASSUMED)." if "(ASSUMED)" in sentence else ".")
    return {"key": item.get("key"), "title": item.get("title"), "status": status, "value": item.get("value"), "unit": item.get("unit"), "limit": item.get("limit"),
            "sentence": sentence, "fix": item.get("fix"), "source": item.get("source"), "equation": item.get("equation"), "inputs": inputs,
            "assumptions": item.get("assumptions") or [], "how": how}


def extra_item(check):
    item = short_item({"key": check["key"], "title": check["title"], "status": EXTRA_STATUS[check["status"]], "value": check.get("value"), "unit": check.get("unit"),
                       "sentence": check.get("sentence"), "equation": check.get("equation"), "inputs": check.get("inputs"), "assumptions": check.get("assumptions"),
                       "checked_by": check.get("checked_by"), "source": "V6 estimate"})
    if check.get("parts"):
        item["rows"] = check["parts"]
    for extra in ("table", "series", "shadow_min", "sun_min"):
        if check.get(extra) is not None:
            item[extra] = check[extra]
    return item


def fusion_item(design, group):
    """The Fusion 360 check (t2s_v6.fusion) in place of V4's line "package prepared, nothing run in Fusion"."""
    check = design.get("fusion")
    if not check:
        return None
    solids, clear, inter = check["solids"], check.get("clearance") or {}, check["interference"]

    def pct(x):
        return "" if x is None else "%.4f %%" % (100.0 * x)
    rows = [[p["name"], "agrees" if p["ok"] else (p.get("error") or "differs"), pct(p.get("volume_rel")),
             "" if p.get("com_mm") is None else "%.4f mm" % p["com_mm"], pct(p.get("inertia_rel"))] for p in check["parts"]]
    said = "%d of %d parts became solids in Fusion and %d agree with the app (volume, centre of mass, inertia). " % (solids["converted"], solids["total"], solids["agree"])
    said += ("Fusion's interference analysis finds %d overlapping part pairs. " % inter["part_pairs"]) if inter.get("done") else "Fusion's interference analysis did not run. "
    if clear.get("fusion_min_mm") is not None:
        said += "Closest parts in Fusion: %.2f mm (the app: %s). " % (clear["fusion_min_mm"], "n/a" if clear.get("app_min_mm") is None else "%.2f mm" % clear["app_min_mm"])
    if check["problems"]:
        said += "Problems: " + "; ".join(check["problems"][:4]) + "."
    return {"key": "fusion:check", "title": "Checked in Autodesk Fusion 360", "status": "pass" if check["verdict"] == "PASS" else "fail",
            "value": "%d of %d" % (solids["agree"], solids["total"]), "unit": "solids agree", "limit": None, "sentence": said.strip(),
            "fix": None if check["verdict"] == "PASS" else "Open the checked assembly in Fusion (python -m t2s_v6.fusion open %s) and look at the parts named." % design["name"],
            "source": "Fusion 360 %s, run by the app through Fusion's MCP server, %s" % (check.get("fusion_version") or "", check.get("checked_at") or ""),
            "equation": None, "inputs": [], "assumptions": [check["note"]] if check.get("note") else [],
            "how": {"method": "Each placed mesh converted to a faceted solid in Fusion and measured; Fusion's interference analysis and minimum distances; compared with the app's values within the tolerances shown.",
                    "software": "Autodesk Fusion 360 " + (check.get("fusion_version") or ""), "reference": None},
            "group": group, "table": {"head": ["Part", "Fusion", "Volume off", "Centre of mass off", "Inertia off"], "rows": rows}}


def stage_line(items):
    counts = {}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1
    words = (("fail", "fail", "fails"), ("estimate_concern", "estimate outside its guide", "estimates outside their guide"), ("unproven", "has no data", "have no data"),
             ("not_checked", "not checked yet", "not checked yet"), ("pass", "passes", "pass"), ("estimate", "estimate inside its guide", "estimates inside their guide"))
    parts = []
    for status, one, many in words:
        n = counts.get(status, 0)
        if n:
            parts.append("%d %s" % (n, one if n == 1 else many))
    worst = "given"
    for item in items:
        if RANK.get(item["status"], 0) > RANK.get(worst, 0):
            worst = item["status"]
    if worst == "not_checked" and (counts.get("pass") or counts.get("estimate")):
        worst = "pass"
    first = [item for item in items if item["status"] == worst and item.get("sentence")]
    lead = ""
    if worst in ("fail", "estimate_concern", "unproven") and first:
        lead = first[0]["title"] + ": " + first[0]["sentence"]
    if not lead and worst == "estimate" and first:
        lead = first[0]["sentence"]
    return worst, ", ".join(parts), lead


def scene_of(design):
    """The placed parts as meshes in the envelope frame, read from the Fusion package (its parts_world files are the
    packer's own placed meshes), each checked against the packer's box for that part."""
    import io
    import zipfile
    variant = design.get("variant")
    package = design.get("package") or {}
    if not variant or not package.get("path") or not os.path.exists(package["path"]):
        return None
    archive = zipfile.ZipFile(package["path"])
    names = set(archive.namelist())
    parts_by_id = dict((part["part_id"], part) for part in variant["parts"])
    meshes = []
    for placement in variant["variant"].get("placements") or []:
        part = parts_by_id.get(placement["part_id"]) or {}
        member = "parts_world/" + placement["part_id"] + ".stl"
        if member not in names:
            continue
        loaded = trimesh.load(io.BytesIO(archive.read(member)), file_type="stl", force="mesh")
        vertices = numpy.asarray(loaded.vertices)
        mesh = {"v": numpy.round(vertices, 1).ravel().tolist(), "f": numpy.asarray(loaded.faces).ravel().tolist()}
        hull = loaded.convex_hull
        mesh["hv"] = numpy.round(numpy.asarray(hull.vertices), 1).ravel().tolist()
        mesh["hf"] = numpy.asarray(hull.faces).ravel().tolist()
        mesh["box_error_mm"] = round(float(max(numpy.abs(vertices.min(axis=0) - numpy.asarray(placement["world_min_mm"])).max(), numpy.abs(vertices.max(axis=0) - numpy.asarray(placement["world_max_mm"])).max())), 2)
        mesh["id"] = placement["part_id"]
        mesh["name"] = part.get("name")
        mesh["category"] = part.get("category")
        mesh["shape"] = part.get("shape")
        mesh["mass_kg"] = part.get("mass_kg")
        mesh["dims"] = part.get("dimensions_mm")
        meshes.append(mesh)
    envelope = variant["envelope"]
    container = envelope.get("container") or {}
    return {"lo": envelope["lo_mm"], "hi": envelope["hi_mm"], "form_factor": envelope["form_factor"], "container_name": container.get("name"),
            "com_box": envelope.get("com_box_mm"), "meshes": meshes, "unplaced": variant["variant"].get("unplaced") or [],
            "hardware": hardware_of(design),
            "com": ((variant["variant"].get("metrics") or {}).get("com_mm"))}


def hardware_of(design):
    """What holds and connects the parts, from the layout's own certified boxes: the frame's corner rails, the
    stack's rods, each mount's reserved block, and the route of each cable (V4's route_harness)."""
    variant = design.get("variant")
    if not variant or not design.get("run_id"):
        return None
    path = os.path.join(sys.argv[1], "runs", design["run_id"], "variants", variant["variant"]["variant_id"], "geometry.json")
    if not os.path.exists(path):
        return None
    geometry = json.load(open(path, encoding="utf-8"))
    how = (geometry.get("meta") or {}).get("mounts") or {}
    names = dict((part["part_id"], part.get("name")) for part in variant["parts"])
    out = {"rails": [], "rods": [], "mounts": [], "cables": [], "on_stack": 0, "not_routed": 0}
    for name, box in (geometry.get("static_boxes") or {}).items():
        pair = [[round(value, 1) for value in box["lo"]], [round(value, 1) for value in box["hi"]]]
        if box["kind"] == "rail":
            out["rails"].append(pair)
        if box["kind"] == "rod":
            out["rods"].append(pair)
        if box["kind"] == "bracket":
            part_id = name.split(":", 1)[1]
            out["mounts"].append({"part_id": part_id, "part": names.get(part_id), "box": pair, "how": (how.get(part_id) or {}).get("how")})
    stack_how = sorted(set(value.get("how") for value in how.values() if "rods" in (value.get("how") or "")))
    out["rods_how"] = stack_how[0] if stack_how else None
    out["stack"] = [{"part": names.get(part_id) or part_id, "how": "in the stack: " + value["how"]} for part_id, value in how.items() if "rods" in (value.get("how") or "")]
    for route in (design.get("harness") or {}).get("routes") or []:
        if not route.get("routed"):
            out["not_routed"] += 1
        elif not route.get("path_mm"):
            out["on_stack"] += 1
        else:
            out["cables"].append({"kind": route["kind"], "from": route.get("from_name"), "to": route.get("to_name"), "interface": route.get("interface"),
                                  "wires": route.get("wires"), "length_mm": route.get("length_mm"), "path": route["path_mm"]})
    return out


def packed(array):
    return base64.b64encode(numpy.ascontiguousarray(array).tobytes()).decode("ascii")


def fields_of(design_folder):
    """The solved vibration fields (tools/structure_fields.py), packed small for the page: one brick per finite
    element with its stress and how it moves in the first modes, and how each part moves with it."""
    path = os.path.join(design_folder, "fields.npz")
    if not os.path.exists(path):
        return None
    fields = numpy.load(path)
    lo = fields["element_lo"]
    hi = fields["element_hi"]
    box_lo = lo.min(axis=0)
    box_hi = hi.max(axis=0)
    span = box_hi - box_lo
    kept = min(4, fields["element_mode"].shape[2])
    cases = numpy.stack([fields["vm_static"], fields["vm_random_limit"], fields["vm_random_qual"]], axis=1) / fields["allow_yield"][:, None]
    worst_use = float(cases.max())
    mode = fields["element_mode"][:, :, :kept]
    mode_max = numpy.linalg.norm(mode, axis=1).max(axis=0)
    static = fields["element_static"]
    static_max = numpy.linalg.norm(static, axis=1).max(axis=0)
    part_mode = fields["part_mode_motion"][:, :, :kept] / mode_max[None, None, :]
    part_static = fields["part_static_motion"]
    return {
        "elements": int(len(lo)), "box_lo": box_lo.tolist(), "box_hi": box_hi.tolist(),
        "lo": packed(numpy.round((lo - box_lo) / span * 65535).astype("<u2")), "hi": packed(numpy.round((hi - box_lo) / span * 65535).astype("<u2")),
        "group": packed(fields["group"].astype("u1")),
        "use": packed(numpy.round(cases / worst_use * 255).astype("u1")), "use_max": worst_use,
        "use_cases": ["static load", "random vibration, limit level", "random vibration, qualification level"],
        "mode": packed(numpy.round(mode / mode_max[None, None, :] * 127).astype("i1")), "modes_kept": kept,
        "modes_hz": [float(value) for value in fields["modes_hz"][:kept]],
        "static": packed(numpy.round(static / static_max[None, None, :] * 127).astype("i1")), "static_max_mm": static_max.tolist(), "static_g": float(fields["static_g"]),
        "parts": [{"id": str(part_id), "com": fields["part_com"][number].round(2).tolist(), "mode": part_mode[number].T.round(6).tolist(),
                   "static": part_static[number].T.round(6).tolist()} for number, part_id in enumerate(fields["part_ids"])],
    }


def bracket_meshes(design):
    """The designed brackets as meshes with the stress the solver found on them."""
    structure = design.get("structure") or {}
    if not structure.get("run_id"):
        return []
    folder = os.path.join(sys.argv[1], "runs", structure["run_id"], "variants", structure["variant_id"], "structure-" + structure["environment"])
    progress_path = os.path.join(folder, "progress.json")
    if not os.path.exists(progress_path):
        return []
    out = []
    designed = json.load(open(progress_path, encoding="utf-8")).get("designs") or {}
    for part_id, bracket in designed.items():
        mesh_file = bracket.get("mesh_file")
        if not mesh_file or not os.path.exists(os.path.join(folder, mesh_file)):
            continue
        raw = open(os.path.join(folder, mesh_file), "rb").read()
        vertex_count, face_count = numpy.frombuffer(raw[:8], "<u4")
        vertices = numpy.frombuffer(raw[8:8 + 12 * vertex_count], "<f4").reshape(-1, 3)
        faces = numpy.frombuffer(raw[8 + 12 * vertex_count:8 + 12 * vertex_count + 12 * face_count], "<u4").reshape(-1, 3)
        row = {"part_id": part_id, "label": bracket.get("label"), "v": numpy.round(vertices, 2).ravel().tolist(), "f": faces.ravel().tolist(),
               "f1_hz": bracket.get("f1_hz"), "mass_g": (bracket.get("mass_kg") or 0.0) * 1000.0, "sigma_mpa": bracket.get("sigma_mpa")}
        stress_path = os.path.join(folder, mesh_file.replace(".bin", ".fea.npz"))
        if os.path.exists(stress_path):
            stress = numpy.load(stress_path)
            names = [name for name in stress.files if name.startswith("vm_")]
            worst = numpy.max(numpy.stack([stress[name] for name in names]), axis=0)
            if len(worst) == len(vertices):
                row["vm_mpa"] = numpy.round(worst, 3).tolist()
        out.append(row)
    return out


def requirement_value(design, key):
    return ((design.get("requirements") or {}).get(key) or {}).get("value")


def propulsion_holds_orbit(design, by_stage):
    """V3 reports the natural orbit life as a failed check even when it has chosen a thruster for exactly that reason
    (its own failure list leaves it out then). Here the thruster's Δv is set against the Δv needed, and the item says so."""
    calcs = (design.get("analysis") or {}).get("calcs") or {}
    drag = (calcs.get("propulsion.dv_drag") or {}).get("value")
    deorbit = (calcs.get("propulsion.dv_deorbit") or {}).get("value") or 0.0
    have = (calcs.get("propulsion.dv") or {}).get("value")
    for item in by_stage["environment"]:
        if item["title"] != "The orbit lasts the mission" or item["status"] != "fail":
            continue
        if not isinstance(drag, (int, float)) or not isinstance(have, (int, float)):
            continue
        need = drag + deorbit
        if have >= need:
            item["status"] = "estimate"
            item["sentence"] = ("Left alone the orbit decays in %s, before the mission ends. The chosen thruster carries %.0f m/s against the %.0f m/s needed to hold the altitude, so it can keep the orbit. "
                                "An estimate: the propellant's own mass is neglected." % (("%.1f years" % item["value"]) if isinstance(item.get("value"), (int, float)) else "too short a time", have, need))
            item["fix"] = None
        else:
            item["sentence"] = (item.get("sentence") or "") + " The chosen thruster carries %.0f m/s, short of the %.0f m/s needed to hold the altitude." % (have, need)


def launches_of(design):
    """One row per launch level the structure was checked under (the first check, and any repeated with --also-launch)."""
    structures = dict(design.get("structures") or {})
    first = design.get("structure") or {}
    if first.get("environment") and first["environment"] not in structures:
        structures[first["environment"]] = first
    rows = []
    for environment in ("gevs", "spacex", "nanoracks"):
        result = structures.get(environment)
        if not result:
            continue
        whole = result.get("whole_satellite") or {}
        margins = []
        for group in ("frame", "mounts"):
            for key in ("ms_yield", "ms_ult"):
                value = (whole.get(group) or {}).get(key)
                if value is not None:
                    margins.append(value)
        rows.append({"environment": environment, "name": result.get("environment_name"), "status": result.get("status"), "used": environment == first.get("environment"),
                     "f1_hz": whole.get("f1_hz"), "f1_guidance_hz": whole.get("f1_guidance_hz"), "static_g": whole.get("static_g"),
                     "smallest_margin": min(margins) if margins else None, "passed": whole.get("passed"), "problem": result.get("problem")})
    return rows


def charts_of(design):
    """The numbers the page draws as charts, taken from the Builder's calculation records and the structure check."""
    analysis = design.get("analysis") or {}
    calcs = analysis.get("calcs") or {}
    charts = {}

    def value_of(key):
        return (calcs.get(key) or {}).get("value")
    if calcs.get("power.load_avg"):
        energy = calcs.get("power.energy_need") or {}
        charts["power"] = {
            "loads": [{"name": item["name"], "w_on": item.get("w_on"), "duty": item.get("duty"), "w_avg": item.get("w_avg")} for item in calcs["power.load_avg"].get("items") or []],
            "left_out": [text for text in calcs["power.load_avg"].get("assumptions") or [] if "no published power" in text],
            "load_avg_w": value_of("power.load_avg"), "need_wh": value_of("power.energy_need"), "generation_wh": value_of("power.generation"),
            "panel_w": (calcs.get("power.generation") or {}).get("panel_w"), "margin_pct": value_of("power.margin"), "margin_target_pct": 20.0,
            "battery_wh": value_of("power.battery"), "battery_need_wh": value_of("power.battery_need"),
            "orbit_min": value_of("orbit.period"), "eclipse_min": energy.get("T_e_min"), "sun_min": energy.get("T_d_min"),
        }
    if calcs.get("budget.mass"):
        mass = calcs["budget.mass"]
        charts["mass"] = {"rows": [{"slot": row["slot"], "name": row["name"], "qty": row["qty"], "kg": row["kg"], "place": row.get("place")} for row in mass.get("rows") or []],
                          "total_kg": mass.get("value"), "harness_kg": ((mass.get("inputs") or {}).get("harness") or {}).get("value"),
                          "limit_kg": ((mass.get("inputs") or {}).get("limit") or {}).get("value"), "margin_pct": ((mass.get("inputs") or {}).get("margin") or {}).get("value")}
    if calcs.get("thermal.nominal"):
        charts["thermal"] = {"nominal_c": value_of("thermal.nominal"), "hot_c": value_of("thermal.hot"), "cold_c": value_of("thermal.cold"),
                             "parts": [{"name": row["name"].strip(), "id": row["id"], "range_c": row.get("temp_range_c")} for row in design.get("parts") or []]}
    if calcs.get("orbit.lifetime"):
        orbit = analysis.get("orbit") or {}
        charts["orbit"] = {"lifetime_years": value_of("orbit.lifetime"), "mission_years": analysis.get("mission_years"), "altitude_km": orbit.get("alt_km"),
                           "inclination_deg": orbit.get("inc_deg"), "sun_synchronous": orbit.get("sso"), "period_min": value_of("orbit.period"), "eclipse_min": value_of("orbit.eclipse")}
    if design["kind"] == "container":
        rows = [part for part in design.get("parts") or [] if not part.get("missing")]
        limits = (design.get("found_in_statement") or {}).get("limits") or {}
        masses = [part for part in rows if part.get("mass_kg") is not None]
        if masses:
            charts["mass"] = {"rows": [{"slot": part["category"], "name": part["name"].strip(), "qty": part["qty"], "kg": part["mass_kg"] * part["qty"]} for part in masses],
                              "total_kg": sum(part["mass_kg"] * part["qty"] for part in masses), "limit_kg": limits.get("max_mass_kg"), "by_part": True}
        loads = [part for part in rows if part["category"] != "battery" and (part["power_w"].get("typical") or part["power_w"].get("peak")) is not None]
        if loads:
            charts["box_power"] = [{"name": part["name"].strip(), "w": (part["power_w"].get("typical") or part["power_w"].get("peak")) * part["qty"]} for part in loads]
    pairs = {"parts": [], "power": [], "environment": []}

    def pair(stage, title, sub, rows):
        rows = [row for row in rows if row is not None]
        if len(rows) >= 2:
            pairs[stage].append({"title": title, "sub": sub, "rows": rows})

    def row(name, key, scale=1.0, unit=None, need=False):
        calc = calcs.get(key)
        if calc is None:
            return None
        value = calc.get("value")
        if not isinstance(value, (int, float)):
            return {"name": name, "value": None, "text": "none chosen, or not published", "need": need}
        shown = value * scale
        return {"name": name, "value": shown, "text": "%.3g %s" % (shown, unit or calc.get("unit") or ""), "need": need}
    pixel_asked = ((design.get("answers") or {}).get("imaging.gsd_m") or {}).get("source") == "statement"
    pair("parts", "Sharpness: pixel size on the ground", "Smaller is sharper. The camera must be at or below what was asked." if pixel_asked else "Smaller is sharper. You gave no pixel size, so the app's own choice is shown for scale.",
         [({"name": "Asked for" if pixel_asked else "The app's choice", "value": float(requirement_value(design, "imaging.gsd_m")), "text": "%g m" % float(requirement_value(design, "imaging.gsd_m")), "need": True} if requirement_value(design, "imaging.gsd_m") else None),
          row("This camera, at this altitude", "imaging.camera_gsd")])
    pair("parts", "Pointing accuracy", "Smaller is better. The attitude hardware must be at or below what the image needs.",
         [row("The image needs", "imaging.pointing_req", need=True), row("Attitude hardware gives", "adcs.pointing")])
    pair("parts", "Momentum the wheels store", "The wheels must hold at least what the disturbances build up.",
         [row("Needed", "adcs.momentum_need", need=True), row("Selected wheels", "adcs.momentum")])
    pair("parts", "Torque: disturbance against the magnetorquers", "The magnetorquers must out-push the worst disturbance to unload the wheels.",
         [row("Worst disturbance", "adcs.disturbance", need=True), row("Magnetorquers give", "adcs.dumping")])
    pair("power", "Data per day: made against sent down", "The radio must return at least what the payload makes.",
         [row("Payload makes", "imaging.daily_volume", 8000.0, "Mbit", need=True), row("Payload radio returns", "comms.radio_data", 1.0, "Mbit"), row("Command radio returns", "comms.radio_ttc", 1.0, "Mbit")])
    drag = (calcs.get("propulsion.dv_drag") or {}).get("value")
    deorbit = (calcs.get("propulsion.dv_deorbit") or {}).get("value")
    have = (calcs.get("propulsion.dv") or {}).get("value")
    thruster = bool((((design.get("analysis") or {}).get("picks") or {}).get("propulsion") or {}).get("items"))
    if isinstance(drag, (int, float)) and thruster:          # a design with no thruster has nothing to compare
        pair("environment", "Velocity change (Δv): needed against carried", "The thruster must carry at least the Δv to hold the altitude and to come down in time.",
             [{"name": "To hold the altitude", "value": drag, "text": "%.3g m/s" % drag, "need": True}, {"name": "To come down in time", "value": deorbit or 0.0, "text": "%.3g m/s" % (deorbit or 0.0), "need": True},
              ({"name": "Thruster carries", "value": have, "text": "%.3g m/s" % have, "need": False} if isinstance(have, (int, float)) else {"name": "Thruster carries", "value": None, "text": "not published", "need": False})])
    charts["pairs"] = pairs
    whole = (design.get("structure") or {}).get("whole_satellite")
    if whole:
        from t2s.gd import environment
        spectrum = environment.get((design.get("structure") or {}).get("environment")).summary()
        charts["vibration"] = {
            "modes": whole.get("modes") or [], "f1_hz": whole.get("f1_hz"), "guide_hz": whole.get("f1_guidance_hz"),
            "spectrum_limit": spectrum["random_limit"]["points"], "spectrum_qual": spectrum["random_qual"]["points"],
            "grms_limit": spectrum["random_limit"]["grms"], "grms_qual": spectrum["random_qual"]["grms"],
            "margins": [{"name": "Frame, yield", "ms": (whole.get("frame") or {}).get("ms_yield"), "case": (whole.get("frame") or {}).get("governing")},
                        {"name": "Frame, ultimate", "ms": (whole.get("frame") or {}).get("ms_ult"), "case": (whole.get("frame") or {}).get("governing")},
                        {"name": "Mounts, yield", "ms": (whole.get("mounts") or {}).get("ms_yield"), "case": (whole.get("mounts") or {}).get("governing")},
                        {"name": "Mounts, ultimate", "ms": (whole.get("mounts") or {}).get("ms_ult"), "case": (whole.get("mounts") or {}).get("governing")}],
            "bolts": [{"part": bolt["part"], "ms": bolt.get("ms"), "load_g": bolt.get("load_g"), "governing": bolt.get("governing")} for bolt in (design.get("structure") or {}).get("bolts") or []],
            "max_deflection_mm": whole.get("max_deflection_mm"), "static_g": whole.get("static_g"),
        }
    return charts


def chosen_row(design):
    """The compare row of the layout the design shows: the run's first-ranked one unless V6 chose another (one where
    the instruments can see out)."""
    rows = (design.get("compare") or {}).get("rows") or []
    shown = ((design.get("variant") or {}).get("variant") or {}).get("variant_id")
    return next((row for row in rows if row["variant_id"] == shown), rows[0] if rows else None)


def made_rows(design):
    """What is made and how: one row per mount from the structure check."""
    structure = design.get("structure") or {}
    brackets = dict((b["part_id"], b) for b in structure.get("brackets") or [])
    rows = []
    for mount in structure.get("mounts") or []:
        bracket = brackets.get(mount["part_id"]) or {}
        rows.append({"part": mount["part"], "how": mount["how"], "kind": mount["kind"], "fasteners": mount.get("fasteners"), "designed": bool(bracket),
                     "label": bracket.get("label"), "mass_g": bracket.get("mass_g"), "passed": bracket.get("passed"), "f1_hz": bracket.get("f1_hz"),
                     "ms_yield": bracket.get("ms_yield"), "reason": bracket.get("reason")})
    for held in (hardware_of(design) or {}).get("stack") or []:
        rows.append({"part": held["part"], "how": held["how"], "kind": "stack", "designed": False})
    return rows


def tidy_fix_log(log):
    """Only the last kept swap of a slot stands; an earlier kept one was undone by a later layout round, so it is shown as tried."""
    last_kept = {}
    for number, entry in enumerate(log):
        if entry.get("kept"):
            last_kept[entry["slot"]] = number
    out = []
    seen = set()
    for number, entry in enumerate(log):
        entry = dict(entry)
        fingerprint = json.dumps([entry.get("slot"), entry.get("replaced"), entry.get("with"), entry.get("tried"), entry.get("why")])
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        if entry.get("kept") and last_kept[entry["slot"]] != number:
            entry["kept"] = False
            entry["tried"] = entry.get("with")
            entry["why"] = "it was chosen first, but the packer could not place it with the other parts"
            entry.pop("replaced", None)
        out.append(entry)
    return out


def box_findings(found):
    """What was read from the sentence of a box design, in the same shape as a satellite's findings."""
    rows = []
    box = found.get("container")
    if box:
        rows.append({"qid": "the box", "value": "%s, %g x %g x %g mm inside" % ((box.get("name") or "Box",) + tuple(box["inner_mm"])), "why": "the three sizes in mm and the words beside them"})
    limits = found.get("limits") or {}
    if limits.get("max_mass_kg") is not None:
        rows.append({"qid": "mass limit", "value": "%g kg" % limits["max_mass_kg"], "why": "you said under %g kg" % limits["max_mass_kg"]})
    if limits.get("min_clearance_mm") is not None:
        rows.append({"qid": "gap between parts", "value": "%g mm" % limits["min_clearance_mm"], "why": "you said %g mm between parts" % limits["min_clearance_mm"]})
    for wanted in found.get("wanted_kinds") or []:
        rows.append({"qid": "a part to fit", "value": "%d x %s" % (wanted["qty"], KIND_WORDS.get(wanted["kind"], wanted["kind"].replace("_", " "))), "why": "you named it"})
    return rows


def suggestions_of(design):
    if design["kind"] != "cubesat":
        return []
    from t2s_v6 import design as designer
    from t2s_v6 import library
    library.install()
    return designer.what_would_work(design)


def page_data(design):
    if design["kind"] == "cubesat" and design.get("analysis"):
        # the estimates are closed-form on the saved analysis, so they are always worked out with the current code
        from t2s_v6 import library, extra_checks
        library.install()
        design["extra_checks"] = extra_checks.run(design["analysis"])
    if design["kind"] == "container" and design.get("parts"):
        from t2s_v6 import library, extra_checks
        library.install()
        box = ((design.get("found_in_statement") or {}).get("container") or {}).get("inner_mm")
        design["extra_checks"] = extra_checks.run_container([row for row in design["parts"] if not row.get("missing")], box)
    kept_swaps = dict((entry["slot"], entry) for entry in tidy_fix_log(design.get("fix_log") or []) if entry.get("kept"))
    for part in design.get("parts") or []:
        # V3 words every fixed selection as "Chosen by you."; here the fix loop made it, so say that and why
        if (part.get("why") or "").strip() == "Chosen by you.":
            swap = kept_swaps.get(part.get("slot"))
            part["why"] = ("Swapped in by the app: " + swap["why"] + ".") if swap else "Kept by the app's fix loop."
    pipeline = design.get("pipeline")
    by_stage = dict((key, []) for key, _, _, _ in STAGES)
    group_titles = {}
    if pipeline:
        for stage in pipeline["stages"]:
            for group in stage["groups"]:
                for key, _, _, pairs in STAGES:
                    if (stage["key"], group["key"]) in pairs:
                        for item in group["items"]:
                            short = short_item(item)
                            short["group"] = group["title"]
                            if "packing_model" in short["key"]:
                                by_stage["parts"].append(short)
                                continue
                            by_stage[key].append(short)
    elif design.get("analysis"):
        for number, check in enumerate(design["analysis"].get("checks") or []):
            key = RULE_STAGE.get(check["rule"], "parts")
            by_stage[key].append({"key": "builder:%d" % number, "title": check["title"], "status": BUILDER_STATUS.get(check["status"], "unproven"), "value": None, "unit": None,
                                  "limit": None, "sentence": check["detail"], "fix": check.get("fix"), "source": "V3's Builder analysis", "equation": None, "inputs": [],
                                  "assumptions": [], "how": {"method": "V3's Builder analysis, closed-form equations on published data.", "software": "", "reference": None}, "group": "Builder checks"})
        for key, requirement in (design.get("requirements") or {}).items():
            by_stage["requirements"].append({"key": "req:" + key, "title": key, "status": "given", "value": requirement.get("value"), "unit": requirement.get("unit"), "limit": None,
                                             "sentence": requirement.get("note") or "", "fix": None, "source": requirement.get("source"), "equation": None, "inputs": [],
                                             "assumptions": [requirement["note"]] if requirement.get("source") == "default" and requirement.get("note") else [], "how": None, "group": "Requirements"})
        by_stage["layout"].append({"key": "layout:not_run", "title": "Layout", "status": "not_checked", "value": None, "unit": None, "limit": None,
                                   "sentence": (design.get("layout") or {}).get("why") or "The layout was not run.", "fix": None, "source": "V6", "equation": None, "inputs": [],
                                   "assumptions": [], "how": None, "group": "Packing"})
    for check in design.get("extra_checks") or []:
        key = EXTRA_STAGE.get(check["key"], "power")
        item = extra_item(check)
        item["group"] = "V6 estimates"
        # the V4 pipeline lists these two as "not checked yet"; the estimate replaces that line
        replaced = {"battery_cycles": "power.cycles", "radiation_dose": "gap:radiation"}.get(check["key"])
        # V4's pipeline carries the same estimate under "v6.<key>", scored pass or fail. An estimate is shown once, as
        # an estimate: V6's own line, with its table.
        same = "v6." + check["key"]
        for stage_key in by_stage:
            by_stage[stage_key] = [old for old in by_stage[stage_key] if old["key"] not in (replaced, same)]
        by_stage[key].append(item)
    package_line = [old for old in by_stage["build"] if old["key"] == "assemble:fusion"]
    checked = fusion_item(design, package_line[0].get("group") if package_line else "Assemble")
    if checked:
        by_stage["build"] = [old for old in by_stage["build"] if old["key"] != "assemble:fusion"] + [checked]
    propulsion_holds_orbit(design, by_stage)
    found = design.get("found_in_statement") or {}
    for unused in found.get("not_used") or []:
        by_stage["requirements"].append({"key": "unused:" + unused["what"], "title": "Stated but not used: " + unused["what"], "status": "not_checked", "value": None, "unit": None,
                                         "limit": None, "sentence": unused["why"], "fix": None, "source": "the prompt", "equation": None, "inputs": [], "assumptions": [], "how": None,
                                         "group": "From the prompt"})
    stages = []
    totals = {}
    for key, title, question, _ in STAGES:
        items = by_stage[key]
        status, counts, lead = stage_line(items)
        if key == "parts" and design.get("parts"):
            missing = [row for row in design["parts"] if row.get("missing")]
            counts = "%d parts chosen" % sum(row.get("qty", 0) for row in design["parts"] if not row.get("missing")) + ("; " + counts if counts else "")
            if missing and RANK[status] < RANK["fail"]:
                status = "fail"
                lead = "No part found for: " + ", ".join(row["slot_label"] for row in missing)
        unused = [item for item in items if item["key"].startswith("unused:")]
        if key == "requirements" and unused:
            lead = unused[0]["title"] + ". " + unused[0]["sentence"]
        if key == "requirements" and items:
            assumed = len([item for item in items if item["assumptions"]])
            counts = "%d values set, %d of them assumed" % (len([item for item in items if item["status"] == "given"]), assumed)
        best_row = chosen_row(design)
        if key == "layout" and best_row and status == "pass":
            lead = ("Certified: all %d layout checks pass. " % best_row["checks_total"] if best_row["certified"] else "") + "%.2f kg, %.0f %% of the volume used." % (best_row["mass_kg"] or 0.0, best_row["fill_pct"] or 0.0)
        whole = (design.get("structure") or {}).get("whole_satellite")
        if key == "structure" and whole and status == "pass":
            mount_count = len((design.get("structure") or {}).get("mounts") or [])
            on_ribs = any("ribs hold a stack" in text for text in whole.get("assumed") or [])
            lead = "First natural frequency %.0f Hz against a %.0f Hz guide. " % (whole["f1_hz"], whole["f1_guidance_hz"])
            lead += ("%d mounts checked." % mount_count) if mount_count else "Every part sits in the stack."
            if on_ribs:
                lead += " The stack is taken as held to the walls by ribs that are not designed yet (ASSUMED)."
        if key == "build":
            cost = [item for item in items if item["key"] == "budget.cost"]
            if cost and RANK[status] <= RANK["pass"]:
                lead = cost[0]["sentence"]
        if not items and key != "parts":
            status = "not_applicable"
            counts = "does not apply to this design" if design["kind"] == "container" else "nothing to show"
        for item in items:
            totals[item["status"]] = totals.get(item["status"], 0) + 1
        stages.append({"key": key, "title": title, "question": question, "status": status, "counts": counts, "lead": lead, "items": items})
    rows = (design.get("compare") or {}).get("rows") or []
    shown = ((design.get("variant") or {}).get("variant") or {}).get("variant_id")
    best = next((row for row in rows if row.get("variant_id") == shown), rows[0] if rows else None)
    summary = {"fail": totals.get("fail", 0), "concern": totals.get("estimate_concern", 0), "unproven": totals.get("unproven", 0), "not_checked": totals.get("not_checked", 0),
               "pass": totals.get("pass", 0), "estimate": totals.get("estimate", 0), "layout_certified": bool(best and best["certified"]),
               "layout_checks": "%d of %d" % (best["checks_passed"], best["checks_total"]) if best else None}
    analysis = design.get("analysis") or {}
    structure = design.get("structure") or {}
    package = design.get("package") or {}
    return {
        "name": design["name"], "statement": design["statement"], "kind": design["kind"], "made_at": design["made_at"], "seconds": design.get("seconds"),
        "size": ("%gU" % analysis["size_u"]) if analysis.get("size_u") else ((design.get("found_in_statement") or {}).get("container") or {}).get("name"),
        "size_why": analysis.get("size_why"), "orbit_why": (analysis.get("orbit") or {}).get("why"), "mission_years": analysis.get("mission_years"),
        "summary": summary, "stages": stages, "parts": design.get("parts") or [], "fix_log": tidy_fix_log(design.get("fix_log") or []),
        "found": (found.get("found") or []) + box_findings(found), "library": design.get("library"), "best": best, "variants": rows,
        "mass_properties": (pipeline or {}).get("mass_properties"), "scene": scene_of(design), "made": made_rows(design),
        "whole_satellite": structure.get("whole_satellite"), "structure_status": structure.get("status"), "structure_problem": structure.get("problem"),
        "structure_environment": structure.get("environment_name"), "bolts": structure.get("bolts") or [],
        "launch": design.get("launch"), "launches": launches_of(design),
        "package": {"files": len(package.get("files") or []), "bytes": package.get("bytes")} if package.get("files") else None,
        "fusion": {key: value for key, value in (design.get("fusion") or {}).items() if key != "folder"} or None,
        "layout_note": (design.get("layout") or {}).get("why"), "layout_rounds": design.get("layout_rounds") or [],
        "disclaimer": (pipeline or {}).get("disclaimer") or analysis.get("disclaimer"),
        "charts": charts_of(design), "brackets": bracket_meshes(design),
        "suggestions": suggestions_of(design),
        "warnings": [unused for unused in found.get("not_used") or [] if unused.get("serious")],
    }


def main():
    os.makedirs(OUTPUT, exist_ok=True)
    index = []
    index_path = os.path.join(OUTPUT, "local.json" if ONLY else "index.json")
    if ONLY and os.path.exists(index_path):
        index = [row for row in json.load(open(index_path, encoding="utf-8")) if row["name"] != ONLY]
    for path in sorted(glob.glob(os.path.join(DESIGNS_FOLDER, "*", "design.json"))):
        design = json.load(open(path, encoding="utf-8"))
        if ONLY and design["name"] != ONLY:
            continue
        if not ONLY and design["name"][0] not in "tn":
            continue
        data = page_data(design)
        fields = fields_of(os.path.dirname(path))
        data["has_fields"] = fields is not None
        if fields is not None:
            json.dump(fields, open(os.path.join(OUTPUT, design["name"] + ".fields.json"), "w", encoding="utf-8"), separators=(",", ":"))
        json.dump(data, open(os.path.join(OUTPUT, design["name"] + ".json"), "w", encoding="utf-8"), separators=(",", ":"), default=str)
        worst_box = max([mesh["box_error_mm"] for mesh in (data["scene"] or {}).get("meshes", [])] or [0.0])
        thumb = None
        if data["scene"]:
            placements = ((design.get("variant") or {}).get("variant") or {}).get("placements") or []
            category_of = dict((mesh["id"], mesh["category"]) for mesh in data["scene"]["meshes"])
            thumb = {"lo": data["scene"]["lo"], "hi": data["scene"]["hi"],
                     "boxes": [[round(value, 1) for value in placement["world_min_mm"] + placement["world_max_mm"]] + [category_of.get(placement["part_id"])] for placement in placements if placement["part_id"] in category_of]}
        index.append({"name": data["name"], "statement": data["statement"], "kind": data["kind"], "size": data["size"], "summary": data["summary"], "thumb": thumb})
        print(data["name"], os.path.getsize(os.path.join(OUTPUT, design["name"] + ".json")), "bytes;", data["summary"], "; mesh box error", worst_box, "mm")
    json.dump(index, open(index_path, "w", encoding="utf-8"), indent=1)


if __name__ == "__main__":
    main()
