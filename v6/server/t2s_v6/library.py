"""Makes Daniel's parts library usable by the Builder and the packer.

The Builder (backend/src/t2s/builder) designs with its own catalog of about 70 parts. This module converts each
library part (v6/library/library.json) into a Builder catalog entry and adds it to the catalog while the program runs.
Nothing under backend/ is changed on disk.

Rules of the conversion:
- A value the library does not hold stays empty (None). It is never guessed, so the Builder's checks report it as unknown.
- Every converted value cites the library part's own source (source "L1").
- Library ids get the prefix "lib-" so they cannot clash with a Builder id.
- Parts whose library source is "unverified" are left out.

install() adds the entries. register_cad(ids) gives the packer the library's STL for those parts (origin "reconstructed":
the team's model made from the maker's published drawings and dimensions).
"""
import os
import re
import json

HERE = os.path.dirname(os.path.abspath(__file__))
LIBRARY_FOLDER = os.path.abspath(os.path.join(HERE, "..", "..", "library"))
PREFIX = "lib-"
SOURCE_KEY = "L1"

# library subcategory -> Builder category
CATEGORY_OF = {
    "imager": "camera", "camera": "camera",
    "integrated_adcs": "adcs_unit", "adcs_module": "adcs_unit",
    "reaction_wheel": "reaction_wheel", "magnetorquer": "magnetorquer", "star_tracker": "star_tracker", "sun_sensor": "sun_sensor",
    "gnss_receiver": "gnss", "obc": "obc", "eps": "eps", "battery": "battery", "battery_pack": "battery",
    "solar_panel": "solar_panel", "solar_array_deployable": "solar_panel",
    "transceiver": "radio", "transmitter": "radio", "transponder": "radio", "sdr": "radio",
    "antenna": "antenna", "frame": "structure",
    "propulsion_module": "propulsion", "cold_gas_module": "propulsion", "cold_warm_gas_module": "propulsion", "electric_thruster": "propulsion", "resistojet": "propulsion",
}
# Builder categories that supply power: their own supply voltage is not a demand on the EPS
POWER_SOURCES = ("eps", "battery", "solar_panel", "structure", "antenna")

_installed = {"done": False, "entries": [], "skipped": {}}


def library_records():
    path = os.path.join(LIBRARY_FOLDER, "library.json")
    return json.load(open(path, encoding="utf-8"))


def builder_id(library_id):
    return PREFIX + library_id.replace("_", "-")


def field(value, unit=None):
    return {"value": value, "unit": unit, "condition": None, "source": SOURCE_KEY if value is not None else None}


def first_number(block, keys):
    for key in keys:
        value = block.get(key)
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, dict):
            for inner in ("nominal", "max", "value", "peak", "min"):
                if isinstance(value.get(inner), (int, float)):
                    return float(value[inner])
    return None


def power_block(electrical):
    power = electrical.get("power_W")
    typical = None
    peak = None
    standby = None
    if isinstance(power, dict):
        typical = power.get("nominal")
        peak = power.get("peak")
        standby = power.get("idle")
        if peak is None:
            peak = power.get("max")
        if typical is None and power.get("min") is not None and power.get("max") is not None:
            typical = power.get("min")
    elif isinstance(power, (int, float)):
        typical = float(power)
    known = typical is not None or peak is not None or standby is not None
    return {"typical": typical, "peak": peak, "standby": standby, "note": electrical.get("quote") or electrical.get("note"), "source": SOURCE_KEY if known else None}


def voltage_text(electrical):
    voltage = electrical.get("voltage_V")
    if isinstance(voltage, (int, float)):
        return "%g V" % voltage
    if not isinstance(voltage, dict):
        return None
    low = voltage.get("min")
    high = voltage.get("max")
    nominal = voltage.get("nominal")
    if low is not None and high is not None and low != high:
        return "%g-%g V" % (low, high)
    if nominal is not None:
        return "%g V" % nominal
    if low is not None:
        return "%g V" % low
    if high is not None:
        return "%g V" % high
    return None


def data_interfaces(part):
    names = []
    electrical = part.get("electrical") or {}
    for name in electrical.get("interfaces") or []:
        if isinstance(name, str) and name not in names:
            names.append(name)
    for name in (part.get("interfaces") or {}).get("data_buses") or []:
        if isinstance(name, str) and name not in names:
            names.append(name)
    return names


def size_units_in(text):
    """CubeSat sizes named in a part name, such as '3U', '1.5U' or '2-Unit'."""
    found = re.findall(r"(\d+(?:\.\d+)?)\s*(?:U\b|-?Unit\b)", text or "")
    return [float(x) for x in found]


def performance_of(category, part):
    electrical = part.get("electrical") or {}
    adcs = part.get("adcs") or {}
    rf = part.get("rf") or {}
    payload = part.get("payload") or {}
    compute = part.get("compute") or {}
    propulsion = part.get("propulsion") or {}
    out = {}
    if category == "camera":
        gsd = {"value": None, "unit": "m", "altitude_km": None, "source": None}
        swath = {"value": None, "unit": "km", "altitude_km": None, "source": None}
        for altitude in (500, 650):
            if gsd["value"] is None and isinstance(payload.get("gsd_m_at_%dkm" % altitude), (int, float)):
                gsd = {"value": payload["gsd_m_at_%dkm" % altitude], "unit": "m", "altitude_km": altitude, "source": SOURCE_KEY}
            if swath["value"] is None and isinstance(payload.get("swath_km_at_%dkm" % altitude), (int, float)):
                swath = {"value": payload["swath_km_at_%dkm" % altitude], "unit": "km", "altitude_km": altitude, "source": SOURCE_KEY}
        out["gsd_m"] = gsd
        out["swath_km"] = swath
        band_names = []
        if payload.get("type"):
            band_names.append(str(payload["type"]))
        if payload.get("bands"):
            band_names.append(str(payload["bands"]))
        out["bands"] = field(band_names or None)
        out["aperture_mm"] = field(payload.get("aperture_mm"), "mm")
        out["focal_length_mm"] = field(payload.get("focal_length_mm"), "mm")
        out["f_number"] = field(payload.get("f_number"))
        out["pixel_um"] = field(payload.get("pixel_um"), "um")
        out["bit_depth"] = field(payload.get("bit_depth"))
        out["storage"] = field(payload.get("storage_GB"), "GB")
    if category in ("reaction_wheel", "adcs_unit"):
        momentum = first_number(adcs, ("momentum_mNms", "peak_momentum_mNms"))
        if momentum is None and first_number(adcs, ("momentum_Nms",)) is not None:
            momentum = first_number(adcs, ("momentum_Nms",)) * 1000.0
        torque = first_number(adcs, ("torque_mNm", "max_torque_mNm"))
        if torque is None and first_number(adcs, ("max_torque_Nm",)) is not None:
            torque = first_number(adcs, ("max_torque_Nm",)) * 1000.0
        out["momentum_mNms"] = field(momentum, "mNms")
        out["torque_mNm"] = field(torque, "mNm")
        out["max_speed_rpm"] = field(first_number(adcs, ("max_speed_rpm", "nominal_speed_rpm")), "rpm")
    if category == "adcs_unit":
        out["pointing_accuracy"] = field(first_number(adcs, ("pointing_accuracy_deg",)), "deg")
        knowledge = first_number(adcs, ("determination_accuracy_arcsec",))
        out["pointing_knowledge"] = field(knowledge, "arcsec")
        includes = [str(adcs[key]) for key in ("wheels", "torquers", "star_tracker") if adcs.get(key)]
        out["includes"] = field(includes or None)
    if category == "magnetorquer":
        out["dipole_Am2"] = field(first_number(adcs, ("dipole_Am2",)), "Am2")
        name = part["name"].lower()
        axes = 3 if ("3-axis" in name or "three-axis" in name or "board" in name) else 1
        out["axes"] = {"value": axes, "unit": None, "condition": "read from the part name (ASSUMED)", "source": SOURCE_KEY}
    if category == "star_tracker":
        out["accuracy_cross_boresight_arcsec"] = field(first_number(adcs, ("accuracy_arcsec_cross", "accuracy_arcsec_cross_boresight")), "arcsec")
        out["accuracy_roll_arcsec"] = field(first_number(adcs, ("accuracy_arcsec_roll", "accuracy_arcsec_about_boresight")), "arcsec")
        out["update_rate_hz"] = field(first_number(adcs, ("update_rate_Hz",)), "Hz")
        out["fov_deg"] = field(first_number(adcs, ("fov_deg", "field_of_view_deg")), "deg (full angle)")
    if category == "sun_sensor":
        out["accuracy_deg"] = field(first_number(adcs, ("accuracy_deg",)), "deg")
        out["fov_deg"] = field(first_number(adcs, ("fov_deg", "field_of_view_deg")), "deg (full angle)")
    if category == "gnss":
        out["max_altitude_or_velocity_limits"] = field(None)
    if category == "obc":
        clock = first_number(compute, ("clock_MHz",))
        if clock is None and first_number(compute, ("clock_GHz",)) is not None:
            clock = first_number(compute, ("clock_GHz",)) * 1000.0
        out["clock_mhz"] = field(clock, "MHz")
        out["processor"] = field(compute.get("processor"))
        out["ram"] = field(compute.get("ram_MB"), "MB")
        out["storage"] = field(compute.get("storage_GB"), "GB")
    if category == "eps":
        outputs = electrical.get("outputs")
        outputs_text = "; ".join(str(x) for x in outputs) if isinstance(outputs, list) else outputs
        out["outputs"] = field(outputs_text)
        out["bus_voltages"] = field(voltage_text(electrical), "V")
        out["input_power_max_w"] = field(first_number(electrical, ("max_array_power_W", "input_power_W")), "W")
        out["efficiency_pct"] = field(first_number(electrical, ("efficiency_percent", "efficiency_pct")), "%")
    if category == "battery":
        capacity_wh = first_number(electrical, ("energy_Wh",))
        nominal_voltage = None
        if isinstance(electrical.get("voltage_V"), dict):
            nominal_voltage = electrical["voltage_V"].get("nominal")
        out["capacity_wh"] = field(capacity_wh, "Wh")
        out["capacity_mah"] = field(first_number(electrical, ("capacity_mAh",)), "mAh")
        out["nominal_voltage_v"] = field(nominal_voltage, "V")
        out["cell_config"] = field(electrical.get("configuration") or electrical.get("cells"))
    if category == "solar_panel":
        deployable = part["subcategory"] == "solar_array_deployable"
        out["power_w"] = field(first_number(electrical, ("power_W",)), "W")
        out["deployable"] = field("yes" if deployable else "no")
        out["cell_type"] = field(electrical.get("cell_type") or electrical.get("cells"))
        out["cell_efficiency_pct"] = field(first_number(electrical, ("efficiency_pct", "efficiency_percent")), "%")
    if category in ("radio", "antenna"):
        out["band"] = field(rf.get("band"))
        ranges = []
        for key, label in (("tx_frequency_MHz", "tx"), ("rx_frequency_MHz", "rx"), ("frequency_MHz", "")):
            value = rf.get(key)
            pairs = value if isinstance(value, list) and value and isinstance(value[0], list) else [value]
            for pair in pairs:
                if isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, (int, float)) for x in pair):
                    ranges.append({"label": label, "min": pair[0], "max": pair[1]})
                elif isinstance(pair, (int, float)):
                    ranges.append({"label": label, "min": pair, "max": pair})
        out["frequency_mhz"] = field(ranges or None, "MHz")
    if category == "radio":
        rate = None
        rate_unit = None
        for key, unit in (("data_rate_Mbps", "Mbps"), ("data_rate_kbps", "kbps"), ("data_rate_bps", "bps")):
            if rate is None and first_number(rf, (key,)) is not None:
                rate = first_number(rf, (key,))
                rate_unit = unit
        out["data_rate"] = field(rate, rate_unit)
        if first_number(rf, ("tx_power_W",)) is not None:
            out["rf_output_power"] = field(first_number(rf, ("tx_power_W",)), "W")
        elif first_number(rf, ("tx_power_dBm", "output_power_dBm")) is not None:
            out["rf_output_power"] = field(first_number(rf, ("tx_power_dBm", "output_power_dBm")), "dBm")
        else:
            out["rf_output_power"] = field(None)
        out["rx_sensitivity_dbm"] = field(first_number(rf, ("sensitivity_dBm",)), "dBm")
        out["modulation"] = field(rf.get("modulation"))
    if category == "antenna":
        out["gain_dbi"] = field(first_number(rf, ("gain_dBi",)), "dBi")
        out["type"] = field(rf.get("antenna_type"))
        out["polarization"] = field(rf.get("polarization"))
    if category == "structure":
        sizes = size_units_in(part["name"])
        out["size_u"] = {"value": sizes[0] if sizes else None, "unit": "U", "condition": "read from the part name", "source": SOURCE_KEY if sizes else None}
        out["mass_kg"] = field(part["mass_g"] / 1000.0 if part.get("mass_g") else None, "kg")
        out["material"] = field(part.get("material"))
    if category == "propulsion":
        thrust = first_number(propulsion, ("thrust_mN",))
        if thrust is None and first_number(propulsion, ("thrust_N",)) is not None:
            thrust = first_number(propulsion, ("thrust_N",)) * 1000.0
        out["type"] = field(propulsion.get("type"))
        out["propellant"] = field(propulsion.get("propellant"))
        out["thrust_mN"] = field(thrust, "mN")
        out["isp_s"] = field(first_number(propulsion, ("isp_s",)), "s")
        out["total_impulse_Ns"] = field(first_number(propulsion, ("total_impulse_Ns",)), "Ns")
        out["delta_v"] = field(None)
        out["power_w"] = field(first_number(propulsion, ("power_W",)), "W")
    return out


def convert(part):
    """One library record as a Builder catalog entry, or (None, reason) when it is left out."""
    category = CATEGORY_OF.get(part["subcategory"])
    if category is None:
        return None, "no Builder slot takes a " + part["subcategory"]
    source = part.get("source") or {}
    if source.get("type") == "unverified":
        return None, "the library marks its source unverified"
    dims = part.get("dimensions_mm") or {}
    electrical = part.get("electrical") or {}
    cost = part.get("cost") or {}
    thermal_range = ((part.get("thermal") or {}).get("operating_temperature_C")) or {}
    listed = cost.get("value") is not None and cost.get("basis") in ("list_price", "distributor")
    fits = None
    sizes = size_units_in(part["name"])
    if category == "solar_panel" and sizes:
        fits = "%gU" % sizes[0]
    if category == "structure":
        if part["id"].startswith(("cds_frame", "pocketqube")):
            return None, "a generic envelope, not a purchasable structure"
        if sizes:
            fits = "%gU structure" % sizes[0]
    document = source.get("document") or {}
    entry = {
        "id": builder_id(part["id"]),
        "category": category,
        "manufacturer": part.get("vendor") or "",
        "product": part.get("model") or part["name"],
        "description": part["name"],
        "fits": fits,
        "dimensions_mm": {"x": dims.get("x"), "y": dims.get("y"), "z": dims.get("z"), "note": part.get("dimensions_note"), "source": SOURCE_KEY},
        "mass_kg": {"value": part["mass_g"] / 1000.0 if part.get("mass_g") else None, "note": part.get("mass_note"), "source": SOURCE_KEY},
        "power_w": power_block(electrical),
        "supply_voltage_v": {"value": None if category in POWER_SOURCES else voltage_text(electrical), "source": SOURCE_KEY},
        "interfaces": {"data": data_interfaces(part), "electrical": None, "mechanical": (part.get("interfaces") or {}).get("mechanical"), "source": SOURCE_KEY},
        "operating_temp_c": {"min": thermal_range.get("min"), "max": thermal_range.get("max"), "source": SOURCE_KEY},
        "performance": performance_of(category, part),
        "price": {"value": cost.get("value") if listed else None, "currency": cost.get("currency") if listed else None, "kind": "listed" if listed else "quote", "note": part.get("cost_note") or "", "source": SOURCE_KEY},
        "availability": {"text": part.get("status"), "source": SOURCE_KEY},
        "cad": {"available": "reconstructed", "formats": ["stl"], "note": "the team library's envelope model, made from the maker's published dimensions"},
        "datasheet_url": source.get("url"),
        "sources": {SOURCE_KEY: {"url": source.get("url"), "title": document.get("title") or part["name"], "accessed": source.get("accessed"), "kind": source.get("type")}},
        "notes": source.get("notes"),
        "_library": {"id": part["id"], "source_type": source.get("type"), "has_photo": part.get("has_photo"), "has_datasheet_page": part.get("has_datasheet_page"), "subcategory": part["subcategory"], "flight_heritage": part.get("flight_heritage"),
                     "radiation_krad": (part.get("environment") or {}).get("radiation_krad") or (part.get("environment") or {}).get("radiation_TID_krad")},
    }
    return entry, ""


def converted():
    """(entries, skipped): every library part as a Builder entry, and {reason: count} for the ones left out."""
    entries = []
    skipped = {}
    for part in library_records():
        entry, reason = convert(part)
        if entry is None:
            skipped[reason] = skipped.get(reason, 0) + 1
        else:
            entries.append(entry)
    return entries, skipped


def install():
    """Add the library to the Builder catalog of this process. Safe to call more than once."""
    if _installed["done"]:
        return _installed["entries"]
    from t2s.builder import catalog
    entries, skipped = converted()
    added = catalog.add_entries(entries, "library.json")
    catalog.add_entries(saved_payload_parts(), "payload-parts.json")
    from t2s.builder.analysis import structure
    structure.UNIT_FORMAT_PACKS = True          # register_cad gives the packer the notched outline of such parts
    from t2s_v4.engine import parts as v4_parts
    v4_parts.STACK_BOARD = stack_board
    v4_parts.PREPARE_CAD = register_cad
    from t2s.constraints import stage2_model
    stage2_model.STACK_OFFSET_MAX = STACK_ANYWHERE_MM
    from t2s.builder import recommend
    recommend.PLACEHOLDER_FOR_MISSING = True    # an AIS receiver the catalog lacks is packed as a labelled block
    from t2s.gd import frame_eval
    frame_eval.STACK_ON_RIBS = True             # the structure check ties each slice to the walls beside it
    stage2_model.STACK_OF_SLICES = True         # the stack in a column of a 6U or 12U; rods to the nearer end plate
    _installed["done"] = True
    _installed["entries"] = added
    _installed["skipped"] = skipped
    return added


def skipped():
    return dict(_installed["skipped"])


def payload_parts_file():
    from t2s_v6 import design
    return os.path.join(os.path.dirname(design.DESIGNS_FOLDER), "payload-parts.json")


def saved_payload_parts():
    """The users' own payloads that earlier designs packed as blocks (see payload_part), so a later run can find them."""
    path = payload_parts_file()
    if not os.path.exists(path):
        return []
    return json.load(open(path, encoding="utf-8"))


def payload_part(item):
    """A payload with no catalog part, as a catalog part: a block of its mass, power and volume, so the layout packs
    it and the page draws it. Its shape is ASSUMED. Returns the catalog entry (the same block gives the same id)."""
    from t2s.builder import catalog
    x, y, z = [float(value) for value in item["dims_mm"]]
    mass_kg = float(item["mass_kg"])
    power_w = float((item.get("power_w") or {}).get("typical") or 0.0)
    entry_id = "payload-block-%dx%dx%d-%dg-%dmw" % (round(x), round(y), round(z), round(mass_kg * 1000), round(power_w * 1000))
    found = catalog.by_id(entry_id)
    if found is not None:
        return found
    entry = {
        "id": entry_id, "category": "payload", "manufacturer": "Your", "product": "payload (placeholder block)",
        "description": "Your own instrument as a block of its mass, power and volume. Replace it with the instrument's real data and CAD.",
        "fits": "a %g x %g x %g mm block (ASSUMED shape)" % (x, y, z),
        "dimensions_mm": {"x": x, "y": y, "z": z, "note": "ASSUMED block of the payload's volume", "source": "ASSUMED"},
        "mass_kg": {"value": mass_kg, "note": "from the sentence or the default (ASSUMED)", "source": "ASSUMED"},
        "power_w": {"typical": power_w, "peak": None, "standby": None, "note": "from the sentence or the default (ASSUMED)", "source": "ASSUMED"},
        "price": {"kind": "quote"}, "sources": [],
    }
    catalog.add_entries([entry], "payload-parts.json")
    saved = saved_payload_parts()
    if entry_id not in [row["id"] for row in saved]:
        saved.append(entry)
        os.makedirs(os.path.dirname(payload_parts_file()), exist_ok=True)
        json.dump(saved, open(payload_parts_file(), "w", encoding="utf-8"), indent=1)
    return catalog.by_id(entry_id)


def stl_path(entry_id):
    for entry in _installed["entries"]:
        if entry["id"] == entry_id:
            return os.path.join(LIBRARY_FOLDER, "stl", entry["_library"]["id"] + ".stl")
    return os.path.join(LIBRARY_FOLDER, "stl", "missing.stl")


UNIT_OUTLINE_NAME = "unit-format-outline.stl"
OUTSIDE_CATEGORIES = ("structure", "solar_panel", "antenna")      # the frame and what sits outside it keep their shape
STACK_SLOT_MM = 16.5        # a board up to this thick takes one slot of the PC/104 stack (pitch 15.24 mm)
STACK_BOARD_MM = 13.0       # its thickness in the stack: the pitch less the 2.2 mm kept between parts (ASSUMED: the
                            # stack connector reaches into the next board's slot)


STACK_ANYWHERE_MM = 400.0   # the frame model keeps a card stack within 40 mm of an end plate. A stack of slices is most
                            # of the satellite, so the search may put it anywhere along the frame (its rods then run
                            # the length, as the threaded rods of a real CubeSat stack do) and balance it.


def stack_board(catalog_id):
    """True for a part that goes in the stack: as wide as the frame both ways and no longer along the frame than it
    is wide. A thin one is a PC/104 board in one slot; a thicker one (a battery pack, an attitude unit) is a slice
    that takes as many slots as it is thick. ASSUMED: every such part has the stack's four mounting holes. Some units
    (Blue Canyon's XACT) bolt to the frame instead; the maker's drawing decides."""
    from t2s.builder import catalog
    from t2s.builder.analysis import structure
    entry = catalog.by_id(catalog_id)
    dims = catalog.dims_mm(entry) if entry else None
    if not dims or entry["category"] in OUTSIDE_CATEGORIES or not structure.unit_format(dims):
        return False
    first, second, along = structure.section_axes(dims)
    return dims[along] <= min(dims[first], dims[second])


DAUGHTERBOARD_CATEGORIES = ("radio", "obc", "gnss")
DAUGHTERBOARD_MM = 12.0     # ASSUMED: an electronics part no thicker than this is a bare board with no housing of its own


def daughterboard(entry):
    """True for a bare electronics board smaller than the frame (GomSpace's NanoCom AX100, 65 x 40 x 6.5 mm, is one):
    its maker mounts it on a carrier board the size of a PC/104 card, so alone it has nothing to bolt to. A boxed unit
    (thicker than DAUGHTERBOARD_MM) has its own housing and mounting holes, and is not one."""
    from t2s.builder import catalog
    from t2s.builder.analysis import structure
    dims = catalog.dims_mm(entry)
    if not dims or entry["category"] not in DAUGHTERBOARD_CATEGORIES:
        return False
    return min(dims) <= DAUGHTERBOARD_MM and not structure.unit_format(dims)


def unit_format_mesh(dims):
    """STL bytes for a part as wide as the frame (a PC/104 board, a 10 x 10 cm unit): its box, trimmed to the room the
    frame model leaves between the walls, with the four corners notched where the rails run. The outline is ASSUMED:
    real boards have notched corners of their own, and the maker's CAD replaces this when it is imported."""
    import numpy
    import trimesh
    from t2s.builder.analysis import structure
    first, second, thin = structure.section_axes(dims)
    wide = [first, second]
    half_room = (100.0 - 2 * structure.WALL - 2 * structure.C_WALL) / 2.0 - 0.05
    rail_free = 50.0 - structure.RAIL - structure.C_WALL - 0.05
    half_a = min(dims[wide[0]] / 2.0, half_room)
    half_b = min(dims[wide[1]] / 2.0, half_room)
    notch_a = min(half_a, rail_free)
    notch_b = min(half_b, rail_free)
    outline = [(notch_a, -half_b), (notch_a, -notch_b), (half_a, -notch_b), (half_a, notch_b), (notch_a, notch_b), (notch_a, half_b),
               (-notch_a, half_b), (-notch_a, notch_b), (-half_a, notch_b), (-half_a, -notch_b), (-notch_a, -notch_b), (-notch_a, -half_b)]
    half_thin = (min(dims[thin], STACK_BOARD_MM) if dims[thin] <= STACK_SLOT_MM else dims[thin]) / 2.0
    count = len(outline)
    vertices = []
    for side in (-half_thin, half_thin):
        for a, b in outline:
            point = [0.0, 0.0, 0.0]
            point[wide[0]] = a
            point[wide[1]] = b
            point[thin] = side
            vertices.append(point)
    bottom_centre = [0.0, 0.0, 0.0]
    bottom_centre[thin] = -half_thin
    top_centre = [0.0, 0.0, 0.0]
    top_centre[thin] = half_thin
    vertices.append(bottom_centre)
    vertices.append(top_centre)
    faces = []
    for index in range(count):
        following = (index + 1) % count
        faces.append([2 * count, following, index])
        faces.append([2 * count + 1, count + index, count + following])
        faces.append([index, following, count + following])
        faces.append([index, count + following, count + index])
    mesh = trimesh.Trimesh(vertices=numpy.array(vertices), faces=numpy.array(faces), process=True)
    mesh.fix_normals()
    return mesh.export(file_type="stl")


def register_cad(entry_ids):
    """Give the packer the shape of these parts: the library STL, or for a part as wide as the frame the notched
    outline (unit_format_mesh). Returns {entry id: "registered" | "kept" | "frame-width outline" | reason it failed}."""
    from t2s.builder import catalog
    from t2s.builder.analysis import structure
    from t2s.builder.cad import CAD_DIR, CadError, CadStore
    install()
    store = CadStore(CAD_DIR)
    by_id = dict((entry["id"], entry) for entry in _installed["entries"])
    result = {}
    for entry_id in entry_ids:
        catalog_entry = catalog.by_id(entry_id)
        dims = catalog.dims_mm(catalog_entry) if catalog_entry else None
        stored = store.entry(entry_id)
        packed_inside = catalog_entry is not None and catalog_entry["category"] not in OUTSIDE_CATEGORIES
        if dims and packed_inside and structure.unit_format(dims) and not (stored and stored.get("origin") == "manufacturer"):
            if stored and stored.get("source_name") == UNIT_OUTLINE_NAME:
                result[entry_id] = "frame-width outline"
                continue
            try:
                store.import_file(entry_id, UNIT_OUTLINE_NAME, unit_format_mesh(dims), origin="reconstructed")
                result[entry_id] = "frame-width outline"
            except (CadError, KeyError, ValueError) as error:
                result[entry_id] = "not accepted: " + str(error)
            continue
        if entry_id not in by_id:
            continue
        if store.entry(entry_id):
            result[entry_id] = "kept"
            continue
        path = stl_path(entry_id)
        if not os.path.exists(path):
            result[entry_id] = "no STL in the library"
            continue
        try:
            store.import_file(entry_id, "part.stl", open(path, "rb").read(), origin="reconstructed", source_url=by_id[entry_id].get("datasheet_url"))
            result[entry_id] = "registered"
        except (CadError, KeyError, ValueError) as error:
            result[entry_id] = "not accepted: " + str(error)
    return result
