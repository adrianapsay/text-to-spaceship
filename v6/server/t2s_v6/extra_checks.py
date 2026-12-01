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
           "checked_by": "V6 estimate, closed-form"}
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
            "checked_by": "V6 estimate; a real analysis needs an orbit dose model such as SPENVIS or OLTARIS"}


SUN_PATH_EFFICIENCY = 0.85
SHADOW_PATH_EFFICIENCY = 0.65
C_RATE_GUIDE = 1.0


def battery_through_orbits(analysis):
    """Battery state of charge minute by minute over four orbits on the worst day, starting full at the start of a shadow."""
    calcs = analysis.get("calcs") or {}
    energy = calcs.get("power.energy_need") or {}
    capacity_wh = calc_value(analysis, "power.battery")
    generation_wh = calc_value(analysis, "power.generation")
    load_w = calc_value(analysis, "power.load_avg")
    shadow_min = energy.get("T_e_min")
    sun_min = energy.get("T_d_min")
    shadow_load_w = ((energy.get("inputs") or {}).get("P_e") or {}).get("value")
    if not capacity_wh or generation_wh is None or load_w is None or not shadow_min or not sun_min:
        return None
    if shadow_load_w is None:
        shadow_load_w = load_w
    array_w = generation_wh / (sun_min / 60.0)
    charge_efficiency = SHADOW_PATH_EFFICIENCY / SUN_PATH_EFFICIENCY
    stored_wh = capacity_wh
    series = []
    lowest = 1.0
    end_of_orbit = []
    for orbit in range(4):
        for minute in range(int(round(shadow_min))):
            stored_wh = max(0.0, stored_wh - shadow_load_w / 60.0)
            series.append(round(stored_wh / capacity_wh * 100.0, 2))
        for minute in range(int(round(sun_min))):
            surplus_w = array_w - load_w / SUN_PATH_EFFICIENCY
            if surplus_w >= 0:
                stored_wh = min(capacity_wh, stored_wh + surplus_w * charge_efficiency / 60.0)
            else:
                stored_wh = max(0.0, stored_wh + surplus_w / 60.0)
            series.append(round(stored_wh / capacity_wh * 100.0, 2))
        end_of_orbit.append(stored_wh / capacity_wh)
    lowest = min(series) / 100.0
    used_wh = shadow_load_w * shadow_min / 60.0
    surplus_w = array_w - load_w / SUN_PATH_EFFICIENCY
    regained_wh = surplus_w * (charge_efficiency if surplus_w >= 0 else 1.0) * sun_min / 60.0
    net_wh = regained_wh - used_wh
    falling = net_wh < 0
    empty = lowest <= 0.0
    orbits_to_flat = capacity_wh / -net_wh if falling else None
    concern = falling or lowest < 1.0 - DOD_GUIDE
    if empty:
        sentence = "The battery runs flat within four orbits on the worst day: the panels do not replace what the loads use."
    elif falling:
        sentence = "The battery loses %.2g Wh every orbit on the worst day, so it would run flat after about %.0f orbits (%.1f days). The panels do not replace what the loads use." % (-net_wh, orbits_to_flat, orbits_to_flat * (shadow_min + sun_min) / 1440.0)
    else:
        sentence = "The battery dips to %.0f %% in shadow and is full again before the next one." % (lowest * 100.0)
        if concern:
            sentence = sentence + " That is deeper than the %d %% guide." % round(DOD_GUIDE * 100)
    return {"key": "battery_soc", "title": "Battery charge through four orbits, worst day", "status": "estimate_concern" if concern else "estimate_ok",
            "value": round(lowest * 100.0, 1), "unit": "% lowest charge", "sentence": sentence, "series": series, "shadow_min": round(shadow_min, 1), "sun_min": round(sun_min, 1),
            "equation": "each minute: in shadow, charge falls by P_shadow; in sun, it rises by (P_array - P_load / 0.85) x 0.76, up to full",
            "inputs": [{"name": "array power in sun, worst day", "value": array_w, "unit": "W", "source": "the Builder's solar energy per orbit / sunlit time"},
                       {"name": "average load", "value": load_w, "unit": "W", "source": "the Builder's power analysis"},
                       {"name": "load in shadow", "value": shadow_load_w, "unit": "W", "source": "the Builder's power analysis"},
                       {"name": "battery capacity", "value": capacity_wh, "unit": "Wh", "source": "catalog"},
                       {"name": "shadow per orbit", "value": shadow_min, "unit": "min", "source": "longest eclipse of the year"}],
            "assumptions": ["path efficiencies 0.85 (array to loads) and 0.65 (array to battery to loads), the Builder's ASSUMED values", "loads at their orbit average; no peaks", "battery starts full; capacity at beginning of life, no ageing or temperature effect",
                            "guide: stay above %d %% charge (ASSUMED rule of thumb)" % round((1.0 - DOD_GUIDE) * 100)],
            "checked_by": "V6 estimate, a one-minute time step energy balance"}


def peak_power(analysis):
    """Everything switched on at once, in shadow: what the battery must deliver, as a rate."""
    calcs = analysis.get("calcs") or {}
    items = (calcs.get("power.load_avg") or {}).get("items") or []
    capacity_wh = calc_value(analysis, "power.battery")
    if not items:
        return None
    all_on_w = sum(item.get("w_on") or 0.0 for item in items)
    average_w = calc_value(analysis, "power.load_avg") or 0.0
    table = {"head": ["Load", "When on", "Share of time"], "rows": [[item["name"], "%.3g W" % (item.get("w_on") or 0.0), "%.0f %%" % ((item.get("duty") or 0.0) * 100.0)] for item in sorted(items, key=lambda item: -(item.get("w_on") or 0.0))]}
    out = {"key": "peak_power", "title": "Everything on at once, on the battery alone", "value": round(all_on_w, 2), "unit": "W", "table": table,
           "equation": "rate = sum of every load when on / battery capacity",
           "inputs": [{"name": "all loads on", "value": all_on_w, "unit": "W", "source": "sum of the published on-power of each part"},
                      {"name": "average load", "value": average_w, "unit": "W", "source": "the Builder's power analysis"}],
           "assumptions": ["parts with no published power are left out", "guide: a discharge rate at or below %gC (ASSUMED typical continuous limit for lithium-ion packs; the pack's own limit is not in the catalog)" % C_RATE_GUIDE],
           "checked_by": "V6 estimate, closed-form"}
    if not capacity_wh:
        out["status"] = "no_data"
        out["sentence"] = "With every load on at once the satellite draws %.3g W, against %.3g W on average. The battery capacity is not published, so the rate cannot be worked out." % (all_on_w, average_w)
        return out
    rate = all_on_w / capacity_wh
    out["inputs"].append({"name": "battery capacity", "value": capacity_wh, "unit": "Wh", "source": "catalog"})
    out["status"] = "estimate_ok" if rate <= C_RATE_GUIDE else "estimate_concern"
    out["sentence"] = "With every load on at once the satellite draws %.3g W, against %.3g W on average. From the battery alone that is a rate of %.2gC (the battery would last %.2g hours)." % (all_on_w, average_w, rate, 1.0 / rate if rate > 0 else 0.0)
    return out


def thermal_cases(analysis):
    """Each part's published range against the coldest and hottest orbit-average case, not only the nominal one."""
    from t2s.builder import catalog
    cold = calc_value(analysis, "thermal.cold")
    hot = calc_value(analysis, "thermal.hot")
    if cold is None or hot is None:
        return None
    rows = []
    outside = 0
    known = 0
    seen = set()
    for slot, pick in (analysis.get("picks") or {}).items():
        for item in pick.get("items") or []:
            entry = catalog.by_id(item["id"])
            if entry is None or entry["id"] in seen:
                continue
            seen.add(entry["id"])
            name = ((entry.get("manufacturer") or "") + " " + (entry.get("product") or "")).strip()
            low, high = catalog.temp_range(entry) or (None, None)
            if low is None or high is None:
                rows.append([name, "not published", "no data"])
                continue
            known = known + 1
            problems = []
            if cold < low:
                problems.append("%.1f °C too cold in the cold case" % (low - cold))
            if hot > high:
                problems.append("%.1f °C too hot in the hot case" % (hot - high))
            if problems:
                outside = outside + 1
            rows.append([name, "%g to %g °C" % (low, high), "; ".join(problems) or "inside in both cases"])
    status = "estimate_concern" if outside else ("estimate_ok" if known else "no_data")
    sentence = "Cold case %.0f °C, hot case %.0f °C. %d of the %d parts with a published range fall outside it in one of the cases; %d parts publish no range." % (cold, hot, outside, known, len(rows) - known)
    return {"key": "thermal_cases", "title": "Each part in the coldest and hottest case", "status": status, "value": [round(cold, 1), round(hot, 1)], "unit": "°C", "sentence": sentence,
            "table": {"head": ["Part", "Works from", "Result"], "rows": rows}, "equation": "part minimum <= cold case and hot case <= part maximum",
            "inputs": [{"name": "cold case", "value": cold, "unit": "°C", "source": "the Builder's thermal analysis, smallest Earth heat, longest eclipse, base load"},
                       {"name": "hot case", "value": hot, "unit": "°C", "source": "the Builder's thermal analysis, largest Earth heat, shortest eclipse, average load"}],
            "assumptions": ["the whole satellite is one temperature (a single-node model): no part is hotter or colder than the rest", "orbit averages, not the swing within an orbit", "published operating ranges; charging limits of batteries are usually narrower and are not in the catalog"],
            "checked_by": "V6 estimate on the Builder's single-node temperatures"}


POWERED_KINDS = ("adcs_unit", "reaction_wheel", "magnetorquer", "star_tracker", "obc", "gnss", "sun_sensor")
MARGIN_TARGET_PCT = 20.0


def median_of(values):
    values = sorted(values)
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / 2.0


def unpublished_power(analysis):
    """The Builder leaves a part with no published power out of the power budget, which makes the budget look better
    than it is (an attitude unit can be the largest load on the bus). This adds each such part back at the median
    published power of the catalog's parts of the same kind, always on, and works the margin out again."""
    from t2s.builder import catalog
    calcs = analysis.get("calcs") or {}
    load = calcs.get("power.load_avg") or {}
    left_out_text = " ".join(text for text in load.get("assumptions") or [] if text.startswith("no published power for"))
    if not left_out_text:
        return None
    rows = []
    added_w = 0.0
    still_unknown = []
    for pick in (analysis.get("picks") or {}).values():
        for item in pick.get("items") or []:
            entry = catalog.by_id(item["id"])
            if entry is None or entry["category"] not in POWERED_KINDS or item["name"] not in left_out_text:
                continue
            published = [catalog.power_w(other, "typical") for other in catalog.by_category(entry["category"])]
            published = [value for value in published if value is not None]
            if len(published) < 3:
                still_unknown.append(item["name"])
                continue
            each_w = median_of(published)
            own_peak = catalog.power_w(entry, "peak")
            if own_peak is not None and own_peak < each_w:
                each_w = own_peak
            added_w += each_w * int(item["qty"])
            rows.append([item["name"], "%d" % int(item["qty"]), "%.3g W" % each_w, "median of %d %s parts" % (len(published), catalog.CATEGORIES[entry["category"]].lower())])
    if not rows:
        return None
    period_h = (calc_value(analysis, "orbit.period") or 0.0) / 60.0
    need_wh = calc_value(analysis, "power.energy_need")
    generation_wh = calc_value(analysis, "power.generation")
    average_w = calc_value(analysis, "power.load_avg") or 0.0
    out = {"key": "unpublished_power", "title": "Power budget with the parts that publish no power added back", "value": round(average_w + added_w, 2), "unit": "W",
           "table": {"head": ["Part", "Count", "Taken as, each", "From"], "rows": rows},
           "equation": "margin = generation / (need + added load x orbit period) - 1",
           "inputs": [{"name": "average load, published parts only", "value": average_w, "unit": "W", "source": "the Builder's power analysis"},
                      {"name": "added for parts with no published power", "value": added_w, "unit": "W", "source": "catalog medians, always on (ASSUMED)"}],
           "assumptions": ["each added part is on all the time", "a part's own published peak is used when it is below the median"] +
                          (["still left out, too few published parts of the kind: " + ", ".join(still_unknown)] if still_unknown else []),
           "checked_by": "V6 estimate, closed-form"}
    if not need_wh or generation_wh is None or not period_h:
        out["status"] = "no_data"
        out["sentence"] = "Adding the parts that publish no power raises the average load from %.3g W to %.3g W. The margin cannot be worked out again without the energy figures." % (average_w, average_w + added_w)
        return out
    margin_pct = (generation_wh / (need_wh + added_w * period_h) - 1.0) * 100.0
    out["margin_pct"] = round(margin_pct, 1)
    out["status"] = "estimate_ok" if margin_pct >= MARGIN_TARGET_PCT else "estimate_concern"
    out["sentence"] = ("The power budget leaves out %d part kind(s) that publish no power. Added back at the catalog median, the average load is %.3g W instead of %.3g W, and the energy margin is %+.0f %% against a %g %% target."
                       % (len(rows), average_w + added_w, average_w, margin_pct, MARGIN_TARGET_PCT))
    return out


def run(analysis):
    results = []
    for check in (battery_cycles(analysis), battery_through_orbits(analysis), peak_power(analysis), unpublished_power(analysis), thermal_cases(analysis), radiation(analysis)):
        if check is not None:
            results.append(check)
    return results


AMBIENT_C = 25.0
STILL_AIR_LOW = 5.0
STILL_AIR_HIGH = 10.0


def box_heat(rows, inner_mm):
    """A closed box in still air: how much warmer than the room it settles, from its power and its outer surface."""
    from t2s.builder import catalog
    if not inner_mm:
        return None
    loads = [row for row in rows if row.get("category") not in ("battery", None) and not row.get("missing")]
    powers = [(row["power_w"].get("typical") or row["power_w"].get("peak")) for row in loads]
    known = [power * row["qty"] for power, row in zip(powers, loads) if power is not None]
    if not known:
        return None
    total_w = sum(known)
    x, y, z = [side / 1000.0 for side in inner_mm]
    area_m2 = 2.0 * (x * y + y * z + x * z)
    rise_low = total_w / (STILL_AIR_HIGH * area_m2)
    rise_high = total_w / (STILL_AIR_LOW * area_m2)
    hottest = AMBIENT_C + rise_high
    limits = []
    for row in rows:
        entry = catalog.by_id(row["id"]) if row.get("id") else None
        low, high = (catalog.temp_range(entry) or (None, None)) if entry else (None, None)
        if high is not None:
            limits.append((high, row["name"].strip()))
    table = {"head": ["Part", "Power"], "rows": [[row["name"].strip(), ("%.3g W" % (power * row["qty"])) if power is not None else "not published"] for power, row in zip(powers, loads)]}
    out = {"key": "box_heat", "title": "Heat: how warm the closed box gets in still air", "value": [round(AMBIENT_C + rise_low, 1), round(hottest, 1)], "unit": "°C", "table": table,
           "equation": "temperature rise = power / (h x outer surface), h = 5 to 10 W/m²K",
           "inputs": [{"name": "power turned to heat", "value": total_w, "unit": "W", "source": "sum of the parts' published typical power"},
                      {"name": "outer surface", "value": area_m2, "unit": "m²", "source": "the box's six faces"},
                      {"name": "room temperature", "value": AMBIENT_C, "unit": "°C", "source": "ASSUMED"}],
           "assumptions": ["a sealed box in still room air, all faces free: natural convection and radiation together 5 to 10 W/m²K (ASSUMED textbook range)", "every part on all the time; all electrical power becomes heat",
                           "the air inside is one temperature; a part's own hot spots are warmer", "not valid under water, in vacuum or in moving air"],
           "checked_by": "V6 estimate, closed-form"}
    if len(known) < len(loads):
        out["assumptions"].append("%d part(s) publish no power and are left out, so the real figure is higher" % (len(loads) - len(known)))
    if not limits:
        out["status"] = "no_data"
        out["sentence"] = "The box settles %.1f to %.1f °C above the room (%.0f to %.0f °C in a %.0f °C room) at %.3g W. No part publishes a top temperature to compare with." % (rise_low, rise_high, AMBIENT_C + rise_low, hottest, AMBIENT_C, total_w)
        return out
    lowest_limit, limit_name = min(limits)
    out["status"] = "estimate_ok" if hottest <= lowest_limit else "estimate_concern"
    out["sentence"] = "The box settles %.1f to %.1f °C above the room (%.0f to %.0f °C in a %.0f °C room) at %.3g W. The part with the lowest top temperature is %s, at %g °C." % (rise_low, rise_high, AMBIENT_C + rise_low, hottest, AMBIENT_C, total_w, limit_name, lowest_limit)
    return out


def run_container(rows, inner_mm=None):
    """For a box design: is the battery's voltage inside each part's supply range, and how long it runs the parts."""
    from t2s.builder import catalog
    from t2s.builder.catalog import parse
    from t2s.builder.compat import volt_values
    results = []
    heat = box_heat(rows, inner_mm)
    if heat is not None:
        results.append(heat)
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
            results.append({"key": "supply:" + row["id"], "title": title, "status": "no_data", "sentence": missing.capitalize() + " is not published.", "checked_by": "V6 rule on published data"})
            continue
        direct = any(abs(v - battery_voltage) <= 0.05 * v for v in singles) or any(lo <= battery_voltage <= hi for lo, hi in ranges)
        needs = ", ".join(["%g V" % v for v in singles] + ["%g-%g V" % r for r in ranges])
        results.append({"key": "supply:" + row["id"], "title": title, "status": "estimate_ok" if direct else "estimate_concern", "value": battery_voltage, "unit": "V",
                        "sentence": "Needs %s; the battery gives %g V nominal. %s" % (needs, battery_voltage, "It can run directly." if direct else "A converter is needed between them."),
                        "equation": "battery nominal voltage inside the part's supply range", "assumptions": ["nominal voltage only; the battery's voltage falls as it discharges"], "checked_by": "V6 rule on published data"})
    powers = [(row["power_w"].get("typical") or row["power_w"].get("peak")) for row in loads]
    known = [p * row["qty"] for p, row in zip(powers, loads) if p is not None]
    if capacity_wh and known:
        hours = capacity_wh / sum(known)
        unknown = len(powers) - len(known)
        sentence = "%.1f h on one charge at %.2f W." % (hours, sum(known))
        if unknown:
            sentence = sentence + " %d part(s) publish no power draw and are not counted, so the real time is shorter." % unknown
        results.append({"key": "runtime", "title": "Run time on one battery charge", "status": "no_data" if unknown else "estimate_ok", "value": round(hours, 1), "unit": "h",
                        "sentence": sentence, "equation": "hours = battery energy / sum of typical power", "assumptions": ["every part on all the time", "no converter losses"], "checked_by": "V6 estimate, closed-form"})
    return results
