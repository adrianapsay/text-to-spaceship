"""Runs a plain mission sentence for each flown CubeSat in v6/reference/flown.json through V6's reader and part picker,
and compares V6's design with what flew. No layout is packed, so this takes seconds per satellite.
    python v6/tools/score_flown.py <output folder> [reference file, default v6/reference/flown.json]
Writes <output>/flown_score.json and prints a table. Run from backend/ with the V6 environment.

Each flown value has its source in flown.json. A value the source does not state is null and is not scored.
The sentence says what a person asking for that mission would know: the purpose, the size, the orbit, and the payload's
power or mass where the source gives them. It does not name the bus parts.
"""
import os
import sys
import json

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(HERE)


def calc(analysis, key):
    return ((analysis.get("calcs") or {}).get(key) or {}).get("value")


def attitude_of(kinds):
    if "adcs_unit" in kinds or "star_tracker" in kinds:
        return "three_axis_star_tracker"
    if "reaction_wheel" in kinds:
        return "three_axis_wheels"
    if "magnetorquer" in kinds:
        return "magnetic_only"
    return "none"


def ratio(ours, flown):
    if ours is None or flown is None or not flown:
        return None
    return round(ours / flown, 2)


def same(ours, flown):
    """True or False, or None when the source does not state the flown value."""
    if flown is None:
        return None
    return ours == flown


def score_one(flown, parts=None):
    """`parts` is a designer's own list ([{catalog_id, qty, slot}]): those parts are checked and none is swapped. A list
    with no payload gets the app's own payload for the sentence, so every designer carries the same payload."""
    from t2s.builder import catalog
    from t2s_v6 import design
    if parts is None:
        record, found, analysis, fix_log = design.fix_loop_with_size(flown["sentence"], None, {})
    else:
        # the app's placeholder block for a payload it does not carry is left to the app, for every designer alike
        parts = [part for part in parts if not str(part["catalog_id"]).startswith("payload-block-")]
        chosen, overrides, left_out = design.designer_parts(parts)
        if "payload" in chosen and chosen["payload"]["component"] is None:
            del chosen["payload"]
        record, found, analysis = design.builder_design(flown["sentence"], None, {}, overrides=overrides, flown=chosen)
    rows = [row for row in design.part_rows(analysis) if not row.get("missing")]
    kinds = set(row["category"] for row in rows)
    deployable = False
    for row in rows:
        if row["category"] == "solar_panel" and str(catalog.perf(catalog.by_id(row["id"]), "deployable") or "").lower().startswith("y"):
            deployable = True
    period_min = calc(analysis, "orbit.period")
    eclipse_min = calc(analysis, "orbit.eclipse")
    generation_wh = calc(analysis, "power.generation")
    sun_w = None
    orbit_avg_w = None
    if generation_wh is not None and period_min and eclipse_min is not None:
        sun_w = generation_wh / ((period_min - eclipse_min) / 60.0)
        orbit_avg_w = generation_wh / (period_min / 60.0)
    orbit = analysis.get("orbit") or {}
    failing = [check["title"] + ": " + check["detail"] for check in analysis.get("checks") or [] if check["status"] == "incompatible"]
    from t2s_v6 import extra_checks
    added_back = extra_checks.unpublished_power(analysis)
    load_w = calc(analysis, "power.load_avg")
    if added_back is not None:
        load_w = added_back["value"]
    life_range = extra_checks.orbit_life_range(analysis)
    life_years = life_range["range_years"] if life_range else None
    life_heavy = life_range.get("range_years_at_mass_limit") if life_range else None
    ours = {"size_u": analysis["size_u"], "life_years_quiet_moderate_active": life_years, "life_years_builder": calc(analysis, "orbit.lifetime"), "life_years_at_mass_limit": life_heavy, "mass_kg": calc(analysis, "budget.mass"), "altitude_km": orbit.get("altitude_km"),
            "inclination_deg": calc(analysis, "orbit.inclination"), "solar_deployable": deployable, "solar_sun_w": sun_w, "solar_orbit_avg_w": orbit_avg_w,
            "load_avg_w": load_w, "load_published_only_w": calc(analysis, "power.load_avg"), "battery_wh": calc(analysis, "power.battery"),
            "attitude": attitude_of(kinds), "propulsion": "propulsion" in kinds, "failing_checks": failing,
            "payload": [row["name"].strip() for row in rows if row["slot"] == "payload"],
            "parts": ["%d x %s" % (row["qty"], row["name"].strip()) for row in rows]}
    compare = {"mass": ratio(ours["mass_kg"], flown.get("mass_kg")), "battery": ratio(ours["battery_wh"], flown.get("battery_wh")),
               "load": ratio(ours["load_avg_w"], flown.get("load_avg_w")),
               "solar": ratio(ours["solar_sun_w"], flown.get("solar_sun_w")) or ratio(ours["solar_orbit_avg_w"], flown.get("solar_orbit_avg_w")),
               "inclination_off_deg": None if ours["inclination_deg"] is None else round(abs(ours["inclination_deg"] - flown["inclination_deg"]), 1),
               "attitude_same": same(ours["attitude"], flown["attitude"]), "propulsion_same": same(ours["propulsion"], flown["propulsion"]),
               "deployable_same": same(ours["solar_deployable"], flown["solar_deployable"]), "size_same": same(ours["size_u"], flown["size_u"]),
               "life_in_range": None if not life_years or flown.get("life_years") is None else bool((life_years[2] or 0) <= flown["life_years"] <= (life_years[0] or 1e9)),
               "life_in_range_to_mass_limit": None if not life_years or not life_heavy or flown.get("life_years") is None else bool((life_years[2] or 0) <= flown["life_years"] <= (life_heavy[0] or 1e9)),
               "life_builder": ratio(calc(analysis, "orbit.lifetime"), flown.get("life_years")),
               "fails_though_it_flew": bool(failing) and bool(flown.get("worked"))}
    return {"id": flown["id"], "name": flown["name"], "sentence": flown["sentence"], "source": flown["source"], "flown": flown, "v6": ours, "compare": compare,
            "read": found["found"], "not_used": found["not_used"]}


def median(values):
    values = sorted(values)
    if not values:
        return None
    middle = len(values) // 2
    if len(values) % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / 2.0


def summary_of(results):
    out = {"satellites": len(results)}
    for key in ("mass", "battery", "load", "solar"):
        ratios = [result["compare"][key] for result in results if result["compare"][key] is not None]
        out[key + "_scored"] = len(ratios)
        out[key + "_median_ratio"] = median(ratios)
        out[key + "_within_30_pct"] = sum(1 for value in ratios if 0.7 <= value <= 1.3)
    for key in ("attitude_same", "propulsion_same", "deployable_same", "size_same"):
        out[key] = sum(1 for result in results if result["compare"][key])
        out[key + "_scored"] = sum(1 for result in results if result["compare"][key] is not None)
    scored = [result["compare"]["life_in_range"] for result in results if result["compare"]["life_in_range"] is not None]
    out["life_scored"] = len(scored)
    out["life_in_range"] = sum(1 for value in scored if value)
    out["life_in_range_to_mass_limit"] = sum(1 for result in results if result["compare"]["life_in_range_to_mass_limit"])
    builder = [result["compare"]["life_builder"] for result in results if result["compare"]["life_builder"] is not None]
    out["life_builder_median_ratio"] = median(builder)
    out["fails_though_it_flew"] = sum(1 for result in results if result["compare"]["fails_though_it_flew"])
    off = [result["compare"]["inclination_off_deg"] for result in results if result["compare"]["inclination_off_deg"] is not None]
    out["inclination_within_5_deg"] = sum(1 for value in off if value <= 5)
    return out


def main():
    from t2s_v6 import library
    library.install()
    reference = sys.argv[2] if len(sys.argv) > 2 else os.path.join(V6, "reference", "flown.json")      # a second set: pass its path
    flown_list = json.load(open(reference, encoding="utf-8"))
    results = [score_one(flown) for flown in flown_list]
    summary = summary_of([result for result in results if result["flown"].get("group") != "held_out"])
    held_out = summary_of([result for result in results if result["flown"].get("group") == "held_out"])
    out_folder = sys.argv[1]
    os.makedirs(out_folder, exist_ok=True)
    json.dump({"summary": summary, "held_out": held_out, "results": results}, open(os.path.join(out_folder, "flown_score.json"), "w", encoding="utf-8"), indent=1, default=str)
    for result in results:
        compare = result["compare"]
        print(result["name"].ljust(16), "mass x%s" % compare["mass"], "battery x%s" % compare["battery"], "load x%s" % compare["load"], "solar x%s" % compare["solar"],
              "incl off %s" % compare["inclination_off_deg"], result["v6"]["attitude"], "prop" if result["v6"]["propulsion"] else "no prop", "FAILS %d" % len(result["v6"]["failing_checks"]))
    print(json.dumps(summary))
    print("held out:", json.dumps(held_out))


if __name__ == "__main__":
    main()
