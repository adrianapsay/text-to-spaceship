"""TEXT-TO-SPACESHIP: independent check of one layout in Autodesk Fusion 360 (Fusion script, run inside Fusion 360).

How to run: unzip the Fusion export package, then in Fusion 360 open UTILITIES > ADD-INS > Scripts and Add-Ins, click
"+" (or the green plus next to My Scripts), choose the folder `fusion_check_t2s` of the unzipped package and click Run.

What it does, in a new direct-modelling (no timeline) design:
  1. imports every placed part and hardware item of `../assembly.json` (STL, millimetres, world coordinates), one
     component each, named "<id> <name>";
  2. converts each mesh to a solid with the faceted method (every triangle becomes a planar face, so the solid is the
     mesh itself: volumes and centres of mass are those of the mesh, not of an approximation);
  3. measures each solid: volume, area, mass, density, centre of mass, principal moments about the centre of mass and
     moments about the world axes (Fusion units: cm, kg);
  4. runs Fusion's interference analysis over all components (coincident faces not counted);
  5. measures the minimum distance between every pair of parts (time-limited, see MIN_DISTANCE_BUDGET_S);
  6. stores the app's data as attributes (group "t2s" per component and on the root) and, when the package has them,
     the app's modal and thermal results (groups "t2s_modal" and "t2s_thermal"), then exports the assembly as .f3d
     and STEP next to the package;
  7. writes `../fusion_result.json` and, when the package names an app address, sends it there; V6 reads the
     file itself (python -m t2s_v6.fusion check / ingest).
The app compares the result with its own values (volumes, centres of mass, inertia, interference, clearance).

Nothing here changes the package's files other than writing fusion_result.json and the STEP file.
"""
import json
import os
import time
import traceback
import urllib.request

import adsk.core
import adsk.fusion

RESULT_FORMAT = "t2s-fusion-result/1"
MIN_DISTANCE_BUDGET_S = 180.0      # stop measuring part-to-part distances after this long (result says so)
SEND_TIMEOUT_S = 15.0
# Run from the Scripts and Add-Ins dialog: the package is the folder above this file and the outcome is shown in a
# message box. Run by other means (for example the Fusion MCP server's script tool, which passes the source as text):
# set PACKAGE_DIR to the unzipped package and INTERACTIVE to False (no dialogs; the outcome is printed).
PACKAGE_DIR = None
INTERACTIVE = True
# The app running this script through the Fusion MCP server reads fusion_result.json itself (SEND_TO_APP = False) and
# closes the check document afterwards (CLOSE_DOCUMENT = True; the .f3d and STEP files are already written).
SEND_TO_APP = True
CLOSE_DOCUMENT = False


def _component_id(entity, by_name):
    """The package id of the part or hardware item an interference / measure entity belongs to."""
    try:
        occ = adsk.fusion.Occurrence.cast(entity)
        if occ:
            return by_name.get(occ.component.name)
        body = adsk.fusion.BRepBody.cast(entity)
        if body:
            return by_name.get(body.parentComponent.name)
    except Exception:  # noqa: BLE001
        pass
    return None


ATTR_GROUP = "t2s"
# app material text (lower case) -> (Fusion library, material); the first match wins
MATERIAL_MAP = [
    ("alsi10mg", "Fusion Additive Material Library", "Aluminum AlSi10Mg"),
    ("ti-6al-4v", "Fusion Additive Material Library", "Titanium 6Al-4V"),
    ("ti6al4v", "Fusion Additive Material Library", "Titanium 6Al-4V"),
    ("17-4", "Fusion Additive Material Library", "Stainless Steel 17-4 PH"),
    ("6061", "Fusion Material Library", "Aluminum 6061"),
    ("7075", "Fusion Material Library", "Aluminum 7075"),
    ("stainless", "Fusion Additive Material Library", "Stainless Steel AISI 304"),
    ("steel", "Fusion Material Library", "Steel"),
    ("alumin", "Fusion Material Library", "Aluminum 6061"),
]
PCB_BASE = ("Fusion Material Library", "FR4")
DEFAULT_BASE = ("Fusion Material Library", "Aluminum 6061")   # the app's default part density is 2700 kg/m3
FALLBACK_BASE = ("Fusion Material Library", "Aluminum")


def _library_material(app, lib_name, mat_name):
    lib = app.materialLibraries.itemByName(lib_name)
    return lib.materials.itemByName(mat_name) if lib else None


def _base_material(app, it):
    """The library material an item's Fusion material is copied from, and whether that choice is an assumption."""
    text = (it.get("material") or "").lower()
    if it["kind"] == "part":
        pcb = "pcb" in (it.get("name") or "").lower()
        choice, assumed = (PCB_BASE if pcb else DEFAULT_BASE), True
    else:
        hit = next(((lib, mat) for key, lib, mat in MATERIAL_MAP if key in text), None)
        choice, assumed = (hit or DEFAULT_BASE), (hit is None or "assumed" in text)
    m = _library_material(app, *choice) or _library_material(app, *FALLBACK_BASE)
    return m, assumed


def _assign_material(app, design, bodies, it, volume_cm3):
    """A material of the design for this item's bodies: a copy of the library base with the density that gives the
    app's mass of the item (so Fusion's mass, centre of mass and inertia are the app's, not a default material's)."""
    base, assumed = _base_material(app, it)
    if base is None:
        return {"material": None, "material_error": "no base material found in the libraries"}
    info = {"material_base": base.name, "material_assumed": assumed}
    m_app = it.get("app_mass_kg")
    if not m_app or not volume_cm3:
        for body in bodies:
            body.material = base
        info["material"] = base.name
        return info
    rho = float(m_app) / (float(volume_cm3) * 1e-6)                    # kg/m3
    base_rho = base.materialProperties.itemById("structural_Density")
    base_rho = base_rho.value if base_rho else None
    if base_rho and abs(rho - base_rho) > 0.2 * base_rho:
        # e.g. a direct mount: its mesh is a simple stand-in for fasteners whose whole mass it carries
        info["density_note"] = ("effective density %.0f kg/m3 (app mass / mesh volume), not the %.0f kg/m3 of %s: "
                                "right for mass properties, not for stress or modal analysis" % (rho, base_rho,
                                                                                                 base.name))
    mat = design.materials.addByCopy(base, "T2S %s %s" % (it["id"], it["name"]))
    for pid in ("structural_Density", "thermal_Density"):
        p = mat.materialProperties.itemById(pid)
        if p:
            p.value = rho
    for body in bodies:
        body.material = mat
    info.update(material=mat.name, density_kg_m3=rho)
    return info


def _attributes(entity, values, group=ATTR_GROUP):
    """App data on a Fusion entity (group "t2s", or the analyses' groups): kept in the .f3d, readable by any Fusion
    API script. voltage_v is left empty for the team to fill in; power_w is the part's entered power, if any."""
    for k, v in values.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v)
        entity.attributes.add(group, k, "" if v is None else str(v))


def _analyses_attributes(root, rows, analyses):
    """The app's modal and thermal results on the Fusion assembly: groups t2s_modal and t2s_thermal on the root
    component, and each part's temperatures (group t2s_thermal) on its component. Returns what was written."""
    written = {}
    md = analyses.get("modal")
    if md:
        _attributes(root, {k: md.get(k) for k in ("engine", "verdict", "bracket_layout", "environment", "f1_hz",
                                                  "f1_guidance_hz", "n_modes", "eff_mass_captured", "worst_margin",
                                                  "modes", "reason", "error")}, "t2s_modal")
        written["modal"] = True
    th = analyses.get("thermal")
    if th:
        cases = th.get("cases") or {}
        _attributes(root, {"engine": th.get("engine"), "verdict": th.get("verdict"), "failing": th.get("failing"),
                           "structure_hot_c": (cases.get("hot") or {}).get("structure_c"),
                           "structure_cold_c": (cases.get("cold") or {}).get("structure_c"),
                           "assumed": th.get("assumed"), "error": th.get("error")}, "t2s_thermal")
        by_id = {p["id"]: p for p in th.get("parts") or []}
        n = 0
        for it, occ, _ in rows:
            p = by_id.get(it["id"])
            if p is None:
                continue
            _attributes(occ.component, {"power_w": p.get("power_w"), "power_entered": p.get("power_entered"),
                                        "mounting": p.get("mounting"), "conductance_w_k": p.get("g_w_k"),
                                        "hot_c": p.get("hot_c"), "cold_c": p.get("cold_c"),
                                        "range_c": p.get("range_c"), "range_source": p.get("range_source"),
                                        "ok": p.get("ok")}, "t2s_thermal")
            n += 1
        written["thermal_parts"] = n
    return written


def _item_attributes(it, lid, info):
    common = {"id": it["id"], "name": it["name"], "kind": it["kind"], "layout_id": lid,
              "app_mass_kg": it.get("app_mass_kg"), "material": info.get("material"),
              "material_base": info.get("material_base"), "material_assumed": info.get("material_assumed"),
              "density_kg_m3": info.get("density_kg_m3"), "density_note": info.get("density_note"),
              "voltage_v": "", "power_w": it.get("power_w")}
    if it["kind"] == "part":
        common.update(source_file=it.get("source_file"), source_sha256=it.get("source_sha256"),
                      source_units=it.get("source_units"), mass_source=it.get("mass_source"),
                      app_density_kg_m3=it.get("density_kg_m3"), orientation_index=it.get("orientation_index"))
    else:
        common.update(process=it.get("process"), for_part=it.get("for_part"), app_material=it.get("material"),
                      metal_am=it.get("metal_am"))
    return common


def _interference(design, occs, by_name):
    """Overlapping pairs among the given occurrences (coincident faces not counted), or None when Fusion returns
    no result for them."""
    coll = adsk.core.ObjectCollection.create()
    for occ in occs:
        coll.add(occ)
    inp = design.createInterferenceInput(coll)
    inp.areCoincidentFacesIncluded = False
    res = design.analyzeInterference(inp)
    if res is None:
        return None
    pairs = []
    for r in res:
        vol = None
        try:
            vol = r.interferenceBody.volume
        except Exception:  # noqa: BLE001
            pass
        pairs.append({"a": _component_id(r.entityOne, by_name), "b": _component_id(r.entityTwo, by_name),
                      "volume_cm3": vol})
    return pairs


def _props(comp):
    """Mass properties of all the solid bodies of an item's component together."""
    p = comp.getPhysicalProperties(adsk.fusion.CalculationAccuracy.HighCalculationAccuracy)
    com = p.centerOfMass
    ok_p, i1, i2, i3 = p.getPrincipalMomentsOfInertia()
    ok_x, xx, yy, zz, xy, yz, xz = p.getXYZMomentsOfInertia()
    return {"volume_cm3": p.volume, "area_cm2": p.area, "mass_kg": p.mass, "density_kg_cm3": p.density,
            "com_cm": [com.x, com.y, com.z],
            "principal_kgcm2": [i1, i2, i3] if ok_p else None,
            "xyz_kgcm2": [xx, yy, zz, xy, yz, xz] if ok_x else None}


def _convert(comp, mesh):
    """Faceted mesh-to-solid conversion; returns the new solid bodies. A mesh of several separate shells (e.g. a
    battery's cells and its frame) becomes one body per shell, and all of them are the item."""
    before = comp.bRepBodies.count
    inp = comp.features.meshConvertFeatures.createInput([mesh])
    inp.meshConvertMethodType = adsk.fusion.MeshConvertMethodTypes.FacetedMeshConvertMethodType
    comp.features.meshConvertFeatures.add(inp)
    if comp.bRepBodies.count <= before:
        raise RuntimeError("the conversion made no solid body")
    bodies = [comp.bRepBodies.item(k) for k in range(before, comp.bRepBodies.count)]
    if not all(b.isSolid for b in bodies):
        raise RuntimeError("a converted body is not a closed solid (the mesh may have holes)")
    # in a direct-modelling design the conversion consumes the mesh body; in a parametric one it stays: hide it then
    if mesh.isValid:
        mesh.isLightBulbOn = False
    return bodies


VIEWS = [("iso", "IsoTopRightViewOrientation"), ("front", "FrontViewOrientation"), ("top", "TopViewOrientation")]
IMAGE_SIZE = (1200, 900)


def _save_views(app, pkg, lid):
    """Pictures of the Fusion assembly as Fusion shows it (local PNG files next to the package): isometric, front
    and top, each fitted to the view. Returns [{"view", "file"}] or [{"view", "error"}]."""
    out = []
    vp = app.activeViewport
    for name, orient in VIEWS:
        try:
            cam = vp.camera
            cam.viewOrientation = getattr(adsk.core.ViewOrientations, orient)
            cam.isFitView = True
            vp.camera = cam
            vp.refresh()
            adsk.doEvents()
            fn = "fusion_view_%s_%s.png" % (lid, name)
            if not vp.saveAsImageFile(os.path.join(pkg, fn), IMAGE_SIZE[0], IMAGE_SIZE[1]):
                raise RuntimeError("Fusion did not save the image")
            out.append({"view": name, "file": fn})
        except Exception as exc:  # noqa: BLE001
            out.append({"view": name, "error": str(exc)})
    return out


def _send(url, result):
    data = json.dumps(result).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=SEND_TIMEOUT_S) as r:
        return r.status


def run(context):
    ui = None
    progress = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        pkg = PACKAGE_DIR or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(pkg, "assembly.json"), encoding="utf-8") as fh:
            asm = json.load(fh)
        lid = asm["layout"]["id"]
        t0 = time.time()
        result = {"format": RESULT_FORMAT, "layout": {"id": lid, "hash": asm["layout"].get("hash")},
                  "fusion": {"version": app.version, "design_type": "direct", "convert_method": "faceted"},
                  "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "bodies": [],
                  "interference": {"done": False}, "min_distance": {"done": False}, "step_file": None}

        doc = app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        doc.name = "T2S " + lid
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.DirectDesignType
        root = design.rootComponent

        items = [dict(it, kind="part") for it in asm["parts"]] + [dict(it, kind="hardware") for it in asm["hardware"]]
        progress = ui.createProgressDialog() if INTERACTIVE else _NoProgress()
        progress.isCancelButtonShown = True
        progress.show("TEXT-TO-SPACESHIP check of " + lid, "%v of %m: importing and converting", 0, len(items))

        by_name, rows = {}, []
        for k, it in enumerate(items):
            if progress.wasCancelled:
                raise RuntimeError("cancelled by the user")
            progress.progressValue = k
            adsk.doEvents()
            row = {"id": it["id"], "name": it["name"], "kind": it["kind"], "converted": False, "error": None}
            t1 = time.time()
            try:
                occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
                comp = occ.component
                comp.name = "%s %s" % (it["id"], it["name"])
                by_name[comp.name] = it["id"]
                meshes = comp.meshBodies.add(os.path.join(pkg, it["file_world"]),
                                             adsk.fusion.MeshUnits.MillimeterMeshUnit)
                mesh = meshes.item(0)
                row["triangles"] = mesh.mesh.triangleCount
                bodies = _convert(comp, mesh)
                row["solids"] = len(bodies)
                vol = comp.getPhysicalProperties(adsk.fusion.CalculationAccuracy.HighCalculationAccuracy).volume
                try:
                    row.update(_assign_material(app, design, bodies, it, vol))
                except Exception as exc:  # noqa: BLE001 - the geometry check still runs with the default material
                    row["material_error"] = str(exc)
                row.update(_props(comp))
                row["converted"] = True
                try:
                    _attributes(comp, _item_attributes(it, lid, row))
                except Exception as exc:  # noqa: BLE001
                    row["attributes_error"] = str(exc)
                rows.append((it, occ, bodies))
            except Exception as exc:  # noqa: BLE001 - reported per body, the others go on
                row["error"] = str(exc) or type(exc).__name__
            row["seconds"] = round(time.time() - t1, 2)
            result["bodies"].append(row)

        # interference: the parts among themselves (the verdict), then each hardware item against the parts on its own
        # (Fusion returns no result at all for some items, e.g. the PC/104 rods; those are listed, not guessed)
        progress.message = "interference analysis"
        progress.progressValue = len(items)
        adsk.doEvents()
        part_occs = [occ for it, occ, _ in rows if it["kind"] == "part"]
        try:
            pairs = _interference(design, part_occs, by_name)
            if pairs is None:
                raise RuntimeError("Fusion returned no interference result for the parts")
            unanalysed = []
            for it, occ, _ in rows:
                if it["kind"] != "hardware":
                    continue
                adsk.doEvents()
                got = _interference(design, part_occs + [occ], by_name)
                if got is None:
                    unanalysed.append(it["id"])
                else:
                    pairs += [q for q in got if it["id"] in (q["a"], q["b"])]
            result["interference"] = {"done": True, "pairs": pairs, "hardware_unanalysed": unanalysed}
        except Exception as exc:  # noqa: BLE001
            result["interference"] = {"done": False, "error": str(exc)}

        # minimum distance between every pair of parts (hardware is mounted on its part, so it touches by design)
        parts = [(it, occ, body) for it, occ, body in rows if it["kind"] == "part"]
        todo = [(a, b) for i, a in enumerate(parts) for b in parts[i + 1:]]
        progress.hide()
        progress.show("TEXT-TO-SPACESHIP check of " + lid, "%v of %m part pairs: minimum distance", 0, max(1, len(todo)))
        dist, t2 = [], time.time()
        try:
            mm = app.measureManager
            for k, (a, b) in enumerate(todo):
                if progress.wasCancelled or time.time() - t2 > MIN_DISTANCE_BUDGET_S:
                    break
                progress.progressValue = k
                adsk.doEvents()
                d_cm = min(mm.measureMinimumDistance(x.createForAssemblyContext(a[1]),
                                                     y.createForAssemblyContext(b[1])).value
                           for x in a[2] for y in b[2])
                dist.append({"a": a[0]["id"], "b": b[0]["id"], "mm": d_cm * 10.0})
            result["min_distance"] = {"done": True, "complete": len(dist) == len(todo), "pairs_total": len(todo),
                                      "pairs": dist}
        except Exception as exc:  # noqa: BLE001
            result["min_distance"] = {"done": False, "error": str(exc), "pairs": dist}

        # the layout's own data on the root component, then the assembly as a Fusion archive (.f3d: components,
        # materials, attributes) and as STEP, next to the package (local files; nothing is uploaded)
        try:
            _attributes(root, {"format": "t2s-fusion-assembly/1", "layout_id": lid,
                               "layout_hash": asm["layout"].get("hash"), "stage": asm["layout"].get("stage"),
                               "mode": asm["layout"].get("mode"), "app_version": asm.get("app_version"),
                               "package_generated": asm.get("generated"),
                               "app_mass_kg": (asm.get("app_results") or {}).get("mass_kg")})
        except Exception as exc:  # noqa: BLE001
            result["attributes_error"] = str(exc)
        if asm.get("analyses"):
            try:
                result["analyses_written"] = _analyses_attributes(root, rows, asm["analyses"])
            except Exception as exc:  # noqa: BLE001
                result["analyses_written"] = {"error": str(exc)}
        em = design.exportManager
        try:
            f3d = "t2s_assembly_%s.f3d" % lid
            em.execute(em.createFusionArchiveExportOptions(os.path.join(pkg, f3d), root))
            result["f3d_file"] = f3d
        except Exception as exc:  # noqa: BLE001
            result["f3d_error"] = str(exc)
        try:
            step = "fusion_assembly_%s.step" % lid
            em.execute(em.createSTEPExportOptions(os.path.join(pkg, step), root))
            result["step_file"] = step
        except Exception as exc:  # noqa: BLE001
            result["step_error"] = str(exc)

        result["images"] = _save_views(app, pkg, lid)
        result["seconds"] = round(time.time() - t0, 1)
        out = os.path.join(pkg, "fusion_result.json")
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=1)
        progress.hide()
        progress = None

        sent = ("compare it with the app: python -m t2s_v6.fusion ingest %s %s" % (asm.get("design") or lid, out))
        url = asm.get("app_url") if SEND_TO_APP else None
        if not SEND_TO_APP:
            sent = "read by the app"
        if CLOSE_DOCUMENT:
            try:
                doc.close(False)
            except Exception as exc:  # noqa: BLE001
                result["close_error"] = str(exc)
        if url:
            try:
                status = _send("%s/api/cad/result/%s" % (url.rstrip("/"), lid), result)
                sent = "sent to the app (HTTP %d): see its CAD Validation tab" % status
            except Exception as exc:  # noqa: BLE001
                sent = ("not sent (%s): open the app's CAD Validation tab and upload fusion_result.json" % exc)
        ok = sum(1 for b in result["bodies"] if b["converted"])
        n_int = len(result["interference"].get("pairs", [])) if result["interference"].get("done") else "n/a"
        _tell(ui, "Layout %s checked in %.0f s.\n\nSolids: %d of %d converted\nInterference pairs: %s\n\n"
                  "Result: %s\n%s" % (lid, result["seconds"], ok, len(items), n_int, out, sent))
    except Exception:  # noqa: BLE001
        if progress is not None:
            progress.hide()
        _tell(ui, "TEXT-TO-SPACESHIP check failed:\n" + traceback.format_exc())


class _NoProgress:
    """Stands in for the progress dialog when the script runs without dialogs (INTERACTIVE = False)."""
    wasCancelled = False
    isCancelButtonShown = False
    progressValue = 0
    message = ""

    def show(self, *args):
        return True

    def hide(self):
        return True


def _tell(ui, text):
    if INTERACTIVE and ui:
        ui.messageBox(text)
    else:
        print(text)
