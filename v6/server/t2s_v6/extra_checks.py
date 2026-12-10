"""Checks V4 does not have yet: battery charge cycles, radiation dose, and for a box design the battery against its loads.

These are first estimates. Each one states its method and its assumptions, and its status is one of
    "estimate_ok"       the estimate is inside the stated guide value
    "estimate_concern"  the estimate is outside it
    "no_data"           a published value needed to decide is missing
They never count as a verified pass on the page.
"""
import math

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
    blind = len(rows) - known
    sentence = "Min temp: %.0f °C. Max temp: %.0f °C. %d of %d parts %s. %d %s no published range." % (
        cold, hot, outside, known, "does not pass" if outside == 1 else "do not pass", blind, "part has" if blind == 1 else "parts have")
    return {"key": "thermal_cases", "title": "Parts in the cold and hot case", "status": status, "value": [round(cold, 1), round(hot, 1)], "unit": "°C", "sentence": sentence,
            "table": {"head": ["Part", "Works from", "Result"], "rows": rows}, "equation": "part minimum <= cold case and hot case <= part maximum",
            "inputs": [{"name": "cold case", "value": cold, "unit": "°C", "source": "the Builder's thermal analysis, smallest Earth heat, longest eclipse, base load"},
                       {"name": "hot case", "value": hot, "unit": "°C", "source": "the Builder's thermal analysis, largest Earth heat, shortest eclipse, average load"}],
            "assumptions": ["the whole satellite is one temperature (a single-node model): no part is hotter or colder than the rest", "orbit averages, not the swing within an orbit", "published operating ranges; charging limits of batteries are usually narrower and are not in the catalog"],
            "checked_by": "V6 estimate on the Builder's single-node temperatures"}


# Total atmospheric density, kg/m3, by altitude (km) for low, moderate and high (long term) solar activity.
# ECSS-E-ST-10-04C (15 November 2008), Annex G, Table G-4 (JB-2006 model). Low: F10.7 65, Ap 0. Moderate: F10.7 140, Ap 15.
# High, long term: F10.7 250, Ap 45.
ECSS_DENSITY = ((300.0, 5.86e-12, 2.69e-11, 5.00e-11), (400.0, 4.63e-13, 4.22e-12, 1.09e-11), (500.0, 5.44e-14, 8.60e-13, 3.04e-12),
                (600.0, 1.14e-14, 2.06e-13, 9.82e-13), (700.0, 4.50e-15, 5.60e-14, 3.47e-13), (800.0, 2.53e-15, 1.85e-14, 1.32e-13))
ECSS_SOURCE = "ECSS-E-ST-10-04C Annex G Table G-4 (JB-2006)"
ACTIVITY = (("quiet Sun", 1), ("moderate Sun", 2), ("active Sun", 3))
EARTH_RADIUS_M = 6378137.0
EARTH_MU = 3.986004418e14
LIFE_CAP_YEARS = 100.0


def ecss_density(altitude_km, column):
    """Density from the ECSS table: straight lines between rows in log(density). Outside 300 to 800 km the end rows' slope is kept."""
    rows = ECSS_DENSITY
    lower = rows[0]
    upper = rows[1]
    for index in range(len(rows) - 1):
        if altitude_km >= rows[index][0]:
            lower = rows[index]
            upper = rows[index + 1]
    share = (altitude_km - lower[0]) / (upper[0] - lower[0])
    return math.exp(math.log(lower[column]) + share * (math.log(upper[column]) - math.log(lower[column])))


def decay_years(altitude_km, mass_kg, area_m2, drag_coefficient, column, end_km=300.0):
    """Years for a circular orbit to decay to end_km: da/dt = -density x (C_D A / m) x sqrt(mu a), in steps of at most 1 km or 10 days."""
    semi_major = EARTH_RADIUS_M + altitude_km * 1000.0
    limit = EARTH_RADIUS_M + end_km * 1000.0
    ballistic = drag_coefficient * area_m2 / mass_kg
    seconds = 0.0
    while semi_major > limit:
        rate = ecss_density((semi_major - EARTH_RADIUS_M) / 1000.0, column) * ballistic * math.sqrt(EARTH_MU * semi_major)
        step = min(10.0 * 86400.0, 1000.0 / max(rate, 1e-30))
        semi_major -= rate * step
        seconds += step
        if seconds > LIFE_CAP_YEARS * 365.25 * 86400.0:
            return None
    return seconds / (365.25 * 86400.0)


def orbit_life_range(analysis):
    """The Builder's orbit life uses one fixed atmosphere. The real one thins about ninefold at 400 km when the Sun is
    quiet. This repeats the same decay sum with the ECSS densities for a quiet, a moderate and an active Sun."""
    life = (analysis.get("calcs") or {}).get("orbit.lifetime") or {}
    inputs = life.get("inputs") or {}
    try:
        altitude_km = float(inputs["h"]["value"])
        mass_kg = float(inputs["m"]["value"])
        area_m2 = float(inputs["A"]["value"])
        drag_coefficient = float(inputs["C_D"]["value"])
    except (KeyError, TypeError, ValueError):
        return None
    if altitude_km <= 300.0:
        return None
    years = [decay_years(altitude_km, mass_kg, area_m2, drag_coefficient, column) for label, column in ACTIVITY]
    mission_years = analysis.get("mission_years")

    def words(value):
        return "over %g years" % LIFE_CAP_YEARS if value is None else ("%.2g years" % value)
    limit_kg = (((analysis.get("calcs") or {}).get("budget.mass") or {}).get("inputs") or {}).get("limit", {}).get("value")
    years_at_limit = None
    if limit_kg and limit_kg > mass_kg:
        years_at_limit = [decay_years(altitude_km, float(limit_kg), area_m2, drag_coefficient, column) for label, column in ACTIVITY]
        table = {"head": ["Solar activity", "At the %.3g kg counted here" % mass_kg, "If built up to the %.3g kg limit" % limit_kg],
                 "rows": [[label, words(value), words(heavy)] for (label, column), value, heavy in zip(ACTIVITY, years, years_at_limit)]}
    else:
        table = {"head": ["Solar activity", "Orbit life"], "rows": [[label, words(value)] for (label, column), value in zip(ACTIVITY, years)]}
    out = {"key": "orbit_life_range", "title": "Orbit life across the solar cycle", "value": years[1], "unit": "years", "table": table,
           "range_years": years, "range_years_at_mass_limit": years_at_limit, "equation": "da/dt = -density(h) x (C_D x A / m) x sqrt(mu x a), down to 300 km",
           "inputs": [{"name": "altitude", "value": altitude_km, "unit": "km", "source": "orbit"}, {"name": "mass", "value": mass_kg, "unit": "kg", "source": "mass budget"},
                      {"name": "mean cross-section", "value": area_m2, "unit": "m2", "source": "the Builder's lifetime analysis"},
                      {"name": "drag coefficient", "value": drag_coefficient, "unit": "", "source": "ASSUMED"}],
           "assumptions": ["density: " + ECSS_SOURCE, "the Sun stays at one activity level for the whole decay; a real mission crosses levels",
                           "the decay stops at 300 km, where the table starts; the rest takes days to weeks", "a mass that is too low makes every life here too short: flown satellites weighed more than V6 designs do (v6/docs/FLOWN.md), so the second column is the likelier one"],
           "checked_by": "V6 estimate, numerical integration"}
    shortest = years[2]
    longest = years[0]
    out["sentence"] = "The orbit lasts about %s with a quiet Sun, %s with a moderate Sun and %s with an active Sun." % (words(longest), words(years[1]), words(shortest))
    if mission_years is None:
        out["status"] = "no_data"
        return out
    if shortest is None or shortest >= mission_years:
        out["status"] = "estimate_ok"
        out["sentence"] += " It outlasts the %.2g-year mission at every level." % mission_years
    elif longest is not None and longest < mission_years:
        out["status"] = "estimate_concern"
        out["sentence"] += " It is shorter than the %.2g-year mission at every level." % mission_years
    else:
        out["status"] = "estimate_ok"
        out["sentence"] += " Whether it outlasts the %.2g-year mission depends on the solar cycle at launch." % mission_years
    return out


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
    out = {"key": "unpublished_power", "title": "Power budget, worst case: parts that publish no power added back as always on", "value": round(average_w + added_w, 2), "unit": "W",
           "table": {"head": ["Part", "Count", "Taken as, each", "From"], "rows": rows},
           "equation": "margin = generation / (need + added load x orbit period) - 1",
           "inputs": [{"name": "average load, published parts only", "value": average_w, "unit": "W", "source": "the Builder's power analysis"},
                      {"name": "added for parts with no published power", "value": added_w, "unit": "W", "source": "catalog medians, always on (ASSUMED)"}],
           "assumptions": ["each added part is on all the time: a worst case, since magnetorquers and sensors run part of the time", "a part's own published peak is used when it is below the median",
                           "a concern only when the worst case uses more energy than the panels make"] +
                          (["still left out, too few published parts of the kind: " + ", ".join(still_unknown)] if still_unknown else []),
           "checked_by": "V6 estimate, closed-form"}
    if not need_wh or generation_wh is None or not period_h:
        out["status"] = "no_data"
        out["sentence"] = "Adding the parts that publish no power raises the average load from %.3g W to %.3g W. The margin cannot be worked out again without the energy figures." % (average_w, average_w + added_w)
        return out
    margin_pct = (generation_wh / (need_wh + added_w * period_h) - 1.0) * 100.0
    out["margin_pct"] = round(margin_pct, 1)
    out["status"] = "estimate_ok" if margin_pct >= 0.0 else "estimate_concern"
    out["sentence"] = ("The power budget leaves out %d part kind(s) that publish no typical power. Added back as if always on (a worst case), at the catalog median or the part's own peak, the average load is %.3g W instead of %.3g W, and the energy margin is %+.0f %% against a %g %% target."
                       % (len(rows), average_w + added_w, average_w, margin_pct, MARGIN_TARGET_PCT))
    return out


def run(analysis):
    results = []
    for check in (battery_cycles(analysis), battery_through_orbits(analysis), peak_power(analysis), unpublished_power(analysis), thermal_cases(analysis), radiation(analysis), orbit_life_range(analysis)):
        if check is not None:
            results.append(check)
    return results


LOOKS_OUT = ("camera", "payload", "star_tracker")
APERTURE_SHARE = 0.5        # ASSUMED: the opening is the middle half of the end face, each way


def view_along_frame(design_variant, payload_points=True):
    """Does each instrument that looks out have a clear line to an end of the frame? payload_points False: the
    mission's own payload points nowhere in particular (a sample chamber, a magnetometer), so it needs no view.

    ASSUMED: it looks along the frame's long axis, through the middle half of its end face. A part of another
    instrument's box inside that column, between the instrument and the end plate, blocks the view that way.
    Returns the check, or None when nothing in the layout looks out."""
    envelope = design_variant["envelope"]
    low_end, high_end = envelope["lo_mm"], envelope["hi_mm"]
    sizes = [high_end[k] - low_end[k] for k in range(3)]
    axis = sizes.index(max(sizes))
    across = [k for k in range(3) if k != axis]
    category = dict((part["part_id"], part.get("category")) for part in design_variant["parts"])
    names = dict((part["part_id"], part.get("name")) for part in design_variant["parts"])
    boxes = [(placed["part_id"], placed["world_min_mm"], placed["world_max_mm"]) for placed in design_variant["variant"].get("placements") or []]
    rows = []
    for part_id, lo, hi in boxes:
        if category.get(part_id) not in LOOKS_OUT or (category.get(part_id) == "payload" and not payload_points):
            continue
        window = []
        for k in across:
            middle = (lo[k] + hi[k]) / 2.0
            half = (hi[k] - lo[k]) * APERTURE_SHARE / 2.0
            window.append((middle - half, middle + half))
        blocked = {}
        for way in ("low", "high"):
            for other_id, other_lo, other_hi in boxes:
                if other_id == part_id:
                    continue
                beyond = other_hi[axis] <= lo[axis] + 1e-6 if way == "low" else other_lo[axis] >= hi[axis] - 1e-6
                overlaps = all(other_lo[k] < window[i][1] and other_hi[k] > window[i][0] for i, k in enumerate(across))
                if beyond and overlaps:
                    blocked.setdefault(way, []).append(names.get(other_id) or other_id)
        clear = [way for way in ("low", "high") if way not in blocked]
        rows.append({"name": names.get(part_id) or part_id, "clear": clear, "blocked": blocked})
    if not rows:
        return None
    shut = [row for row in rows if not row["clear"]]
    axis_name = "xyz"[axis]
    if shut:
        first = shut[0]
        sentence = "%s has no clear view along the frame: %s stands in front of one end and %s in front of the other." % (first["name"].strip(), sorted(set(first["blocked"]["low"]))[0].strip(), sorted(set(first["blocked"]["high"]))[0].strip())
        if len(shut) > 1:
            sentence += " %d more instruments are blocked the same way." % (len(shut) - 1)
    else:
        sentence = "Every instrument that looks out has a clear line to an end of the frame."
    return {"key": "field_of_view", "title": "Instruments can see out", "status": "estimate_concern" if shut else "estimate_ok",
            "sentence": sentence, "equation": "no other part's box crosses the column from the instrument's end face to the end plate",
            "assumptions": ["Each instrument looks along the frame's long axis (%s), through the middle half of its end face. Makers do not publish the aperture's place in the catalog." % axis_name,
                            "Only the packed parts are checked. The end plate needs an opening there, and outside parts (panels, antennas) are not placed.",
                            "A star tracker or a side-looking instrument that looks out through a side wall is not credited."],
            "parts": [{"name": row["name"], "status": "estimate_ok" if row["clear"] else "estimate_concern",
                       "note": ("clear toward " + " and ".join("the −%s end" % axis_name if way == "low" else "the +%s end" % axis_name for way in row["clear"])) if row["clear"] else "blocked both ways"} for row in rows],
            "checked_by": "V6 rule on the layout's boxes"}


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
