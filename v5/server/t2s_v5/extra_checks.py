"""Checks V4 does not have yet: battery charge cycles, radiation dose, and for a box design the battery against its loads.

These are first estimates. Each one states its method and its assumptions, and its status is one of
    "estimate_ok"       the estimate is inside the stated guide value
    "estimate_concern"  the estimate is outside it
    "no_data"           a published value needed to decide is missing
They never count as a verified pass on the page.
"""

DOD_GUIDE = 0.30
# Yearly total ionising dose in low Earth orbit behind 1 to 2 mm of aluminium. A coarse band, not computed for this orbit.
DOSE_KRAD_PER_YEAR_LOW = 1.0
DOSE_KRAD_PER_YEAR_HIGH = 10.0


def calc_value(analysis, key):
    calc = (analysis.get("calcs") or {}).get(key) or {}
    return calc.get("value")


def battery_cycles(analysis):
    period_min = calc_value(analysis, "orbit.period")
    need_wh = calc_value(analysis, "power.battery_need")
    capacity_wh = calc_value(analysis, "power.battery")
    years = analysis.get("mission_years")
    if not period_min or not years:
        return None
    cycles = round(24.0 * 60.0 / period_min * 365.25 * years)
    out = {"key": "battery_cycles", "title": "Battery charge cycles over the mission", "value": cycles, "unit": "cycles",
           "equation": "cycles = orbits per day x 365.25 x mission years (one eclipse per orbit)",
           "inputs": [{"name": "orbit period", "value": period_min, "unit": "min", "source": "the Builder's orbit"},
                      {"name": "mission", "value": years, "unit": "years", "source": "requirement"}],
           "assumptions": ["one charge and discharge per orbit", "guide: depth of discharge at or below %d %% for a multi-year low Earth orbit mission (ASSUMED rule of thumb, not from the battery's datasheet)" % round(DOD_GUIDE * 100)],
           "checked_by": "V5 estimate, closed-form"}
    if not need_wh or not capacity_wh:
        out["status"] = "no_data"
        out["sentence"] = "About %s charge cycles in %g years. The depth of each discharge cannot be worked out because the eclipse energy or the battery capacity is not published." % (format(cycles, ","), years)
        return out
    depth = need_wh / capacity_wh
    out["inputs"].append({"name": "energy drawn each eclipse", "value": need_wh, "unit": "Wh", "source": "the Builder's power analysis"})
    out["inputs"].append({"name": "battery capacity", "value": capacity_wh, "unit": "Wh", "source": "catalog"})
    out["depth_of_discharge_pct"] = round(depth * 100.0, 1)
    out["status"] = "estimate_ok" if depth <= DOD_GUIDE else "estimate_concern"
    out["sentence"] = "About %s charge cycles in %g years, each using %.0f %% of the battery. The battery's own cycle life is not published, so this is compared with a %d %% guide only." % (format(cycles, ","), years, depth * 100.0, round(DOD_GUIDE * 100))
    return out


def radiation(analysis):
    from t2s.builder import catalog
    years = analysis.get("mission_years")
    if not years:
        return None
    low = DOSE_KRAD_PER_YEAR_LOW * years
    high = DOSE_KRAD_PER_YEAR_HIGH * years
    parts = []
    for slot, pick in (analysis.get("picks") or {}).items():
        for item in pick.get("items") or []:
            entry = catalog.by_id(item["id"])
            if entry is None or entry["category"] in ("structure",):
                continue
            tolerance = (entry.get("_library") or {}).get("radiation_krad")
            name = (entry.get("manufacturer") or "") + " " + (entry.get("product") or "")
            if not isinstance(tolerance, (int, float)):
                parts.append({"name": name, "tolerance_krad": None, "status": "no_data"})
            elif tolerance >= high:
                parts.append({"name": name, "tolerance_krad": tolerance, "status": "estimate_ok"})
            elif tolerance < low:
                parts.append({"name": name, "tolerance_krad": tolerance, "status": "estimate_concern"})
            else:
                parts.append({"name": name, "tolerance_krad": tolerance, "status": "no_data", "note": "inside the dose band: a dose computed for this orbit and shielding is needed"})
    known = [part for part in parts if part["tolerance_krad"] is not None]
    concerns = [part for part in parts if part["status"] == "estimate_concern"]
    status = "estimate_concern" if concerns else ("estimate_ok" if parts and all(part["status"] == "estimate_ok" for part in parts) else "no_data")
    sentence = "Estimated total dose %g to %g krad over %g years. %d of %d parts publish a radiation tolerance" % (low, high, years, len(known), len(parts))
    if concerns:
        sentence = sentence + "; %d are below the low end of the band" % len(concerns)
    sentence = sentence + ". Single-event effects are not assessed."
    return {"key": "radiation_dose", "title": "Radiation: total dose against each part's published tolerance", "status": status, "value": [low, high], "unit": "krad",
            "equation": "dose = years x (1 to 10 krad per year)", "sentence": sentence, "parts": parts,
            "inputs": [{"name": "mission", "value": years, "unit": "years", "source": "requirement"}],
            "assumptions": ["1 to 10 krad(Si) per year behind 1 to 2 mm of aluminium in low Earth orbit (ASSUMED coarse band; not computed for this orbit, inclination or shielding)", "tolerances are the makers' published total-dose figures in the library"],
            "checked_by": "V5 estimate; a real analysis needs an orbit dose model such as SPENVIS or OLTARIS"}


def run(analysis):
    results = []
    for check in (battery_cycles(analysis), radiation(analysis)):
        if check is not None:
            results.append(check)
    return results


def run_container(rows):
    """For a box design: is the battery's voltage inside each part's supply range, and how long it runs the parts."""
    from t2s.builder import catalog
    from t2s.builder.catalog import parse
    from t2s.builder.compat import volt_values
    results = []
    batteries = [row for row in rows if row.get("category") == "battery"]
    loads = [row for row in rows if row.get("category") not in ("battery", None)]
    if not batteries:
        return results
    battery = catalog.by_id(batteries[0]["id"])
    battery_voltage = parse._largest(catalog.perf(battery, "nominal_voltage_v"))
    capacity_wh = parse._largest(catalog.perf(battery, "capacity_wh"))
    for row in loads:
        title = row["name"].strip() + ": runs from the battery's voltage"
        singles, ranges = volt_values(row.get("supply_voltage"))
        if battery_voltage is None or (not singles and not ranges):
            missing = "the battery's nominal voltage" if battery_voltage is None else "this part's supply voltage"
            results.append({"key": "supply:" + row["id"], "title": title, "status": "no_data", "sentence": missing.capitalize() + " is not published.", "checked_by": "V5 rule on published data"})
            continue
        direct = any(abs(v - battery_voltage) <= 0.05 * v for v in singles) or any(lo <= battery_voltage <= hi for lo, hi in ranges)
        needs = ", ".join(["%g V" % v for v in singles] + ["%g-%g V" % r for r in ranges])
        results.append({"key": "supply:" + row["id"], "title": title, "status": "estimate_ok" if direct else "estimate_concern", "value": battery_voltage, "unit": "V",
                        "sentence": "Needs %s; the battery gives %g V nominal. %s" % (needs, battery_voltage, "It can run directly." if direct else "A converter is needed between them."),
                        "equation": "battery nominal voltage inside the part's supply range", "assumptions": ["nominal voltage only; the battery's voltage falls as it discharges"], "checked_by": "V5 rule on published data"})
    powers = [(row["power_w"].get("typical") or row["power_w"].get("peak")) for row in loads]
    known = [p * row["qty"] for p, row in zip(powers, loads) if p is not None]
    if capacity_wh and known:
        hours = capacity_wh / sum(known)
        unknown = len(powers) - len(known)
        sentence = "%.1f h on one charge at %.2f W." % (hours, sum(known))
        if unknown:
            sentence = sentence + " %d part(s) publish no power draw and are not counted, so the real time is shorter." % unknown
        results.append({"key": "runtime", "title": "Run time on one battery charge", "status": "no_data" if unknown else "estimate_ok", "value": round(hours, 1), "unit": "h",
                        "sentence": sentence, "equation": "hours = battery energy / sum of typical power", "assumptions": ["every part on all the time", "no converter losses"], "checked_by": "V5 estimate, closed-form"})
    return results
