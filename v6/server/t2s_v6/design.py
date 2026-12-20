"""One V6 design from a sentence: requirements, real parts, checks, layout, structure and the build package.

    python -m t2s_v6.design "Design a CubeSat that takes pictures of Earth" --size 6 --name earth-imager

What runs, in order (all of it existing V3/V4 code, now working on the library's parts):
1. The library is added to the Builder catalog (t2s_v6.library).
2. The Builder reads the sentence (keyword rules), fills what it does not say with documented defaults (marked ASSUMED),
   picks one part per slot from the catalog and runs its engineering checks.
3. The picks become a V4 brief. The library STL of each packed part is registered so the packer uses its shape.
4. V4 packs the parts and its gate checks the layout. The structure check and the Fusion package follow.
5. Everything is written to v6/data/designs/<name>/design.json for the V6 page.

No language model runs in here. Every result is a concept from published data, not flight-qualified.
"""
import os
import re
import sys
import json
import time
import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
# T2S_V6_DESIGNS moves the saved designs (V4's start_design keeps them beside its own data folder). Unset: v6/data/designs.
DESIGNS_FOLDER = os.environ.get("T2S_V6_DESIGNS") or os.path.abspath(os.path.join(HERE, "..", "..", "data", "designs"))
CDS_MASS_LIMIT_KG = {1: 2.0, 1.5: 3.0, 2: 4.0, 3: 6.0, 6: 12.0, 12: 24.0}
FORM_FACTOR = {3: "3U", 6: "6U", 12: "12U"}


def step(text):
    """One line of progress, for the person waiting (the page's server reads these lines)."""
    print("[step] " + text, flush=True)


def slug_of(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "design"


CAMERA_SHARE = 0.5      # ASSUMED


def catalog_size():
    """Parts a design can choose from. The placeholder blocks earlier designs made for their own payloads are not
    counted: they differ from one computer to the next."""
    from t2s.builder import catalog
    return len([entry for entry in catalog.components() if not entry["id"].startswith("payload-block-")])


def builder_design(statement, size_u, preferences, selections=None, overrides=None, flown=None):
    """(design, findings, analysis). `selections` are parts the fix loop chose: {slot: (catalog id, qty)}.
    `overrides` replace requirement values after the sentence is read: used to ask "what if" (see what_would_work).
    `flown` is a whole part list someone else chose (an agent's run), as the Builder's own selections for every slot:
    {slot: {"component": catalog id or None, "qty": n}}. The Builder then checks those parts and adds none."""
    from t2s.builder import engine, questions
    from t2s.builder import recommend
    from t2s.builder.intake import apply_statement
    from t2s.builder.model import new_design
    from t2s_v6 import prompt
    design = new_design("v6", "")
    stated = prompt.read(statement)
    mission_first = [finding for finding in stated["answers"] if finding["qid"] == "mission.type"]
    if mission_first:
        questions.answer(design, "mission.type", mission_first[0]["value"], source="statement")
    design, found = apply_statement(design, statement)
    found = list(found)
    if mission_first:
        # V6's reading of the mission type stands over V3's when they differ (a laser communication payload is a
        # technology demonstration with its own payload, not a radio relay)
        current_type = ((design.get("answers") or {}).get("mission.type") or {}).get("value")
        if current_type != mission_first[0]["value"]:
            questions.answer(design, "mission.type", mission_first[0]["value"], source="statement")
        found = [finding for finding in found if finding.get("qid") != "mission.type"] + [mission_first[0]]
    found = found + [finding for finding in prompt.apply(design, stated) if finding["qid"] != "mission.type"]
    if not found and not stated["size_u"]:
        stated["not_used"].append({"what": "the whole sentence", "serious": True,
                                   "why": "no word in it set a requirement, so every value below is a default. Say what the satellite should do, its size, orbit or payload"})
    type_read = ((design.get("answers") or {}).get("mission.type") or {}).get("source") == "statement"
    if not type_read and not any(unused["what"] == "the whole sentence" for unused in stated["not_used"]):
        stated["not_used"].append({"what": "what the satellite is for", "serious": True,
                                   "why": "no word set the kind of mission, so the payload below is a placeholder block of assumed size. Say what it does or carries: takes pictures, relays messages, carries a 2 kg instrument"})
    lower_statement = statement.lower()
    life_stated = any(finding.get("qid") == "mission.lifetime_years" for finding in found)
    thruster_asked = re.search(r"propulsion|thruster|hold (?:its|the) (?:orbit|altitude)|orbit raising|change orbit|de-?orbit", lower_statement) is not None
    natural_life = not life_stated and not thruster_asked and "mission.lifetime_years" not in (overrides or {})
    if natural_life:
        # No flown reference satellite carried a thruster (v6/docs/FLOWN.md). Without a stated mission length or a
        # request for one, none is added, and the mission is taken to last as long as the orbit does.
        questions.answer(design, "propulsion.need", "none", source="statement")
        found.append({"qid": "propulsion.need", "value": "none", "why": "you did not ask for a thruster and gave no mission length, so none is added"})
    for qid, value in (overrides or {}).items():
        questions.answer(design, qid, value, source="statement")
    payload_by_size(design, found, size_u or stated["size_u"], overrides)
    # You named the size and no pixel size: the camera may take at most half of the satellite. The sharpest catalog
    # cameras are 2U long, and the picker ranks by sharpness, so it put one in a 3U with no room for the rest. A pixel
    # size you state is a requirement and lifts this (some 3U imagers that flew are nearly all telescope); with no size
    # named, the size follows the camera.
    pixel_given = ((design.get("answers") or {}).get("imaging.gsd_m") or {}).get("source") == "statement"
    recommend.CAMERA_SHARE_MAX = CAMERA_SHARE if stated["size_u"] and not pixel_given else None
    questions.accept_defaults(design, False)
    prefs = dict(design.get("prefs") or {})
    merged = dict(stated["prefs"])
    merged.update(preferences)
    for key in recommend.SLIDERS:
        if key in merged:
            prefs[key] = min(1.0, max(0.0, float(merged[key])))
    if "lifetime_years" in merged:
        prefs["lifetime_years"] = float(merged["lifetime_years"])
    design["prefs"] = prefs
    size = size_u or stated["size_u"]
    if size:
        design["size_u"] = size
    for slot, chosen in (selections or {}).items():
        design.setdefault("selections", {})[slot] = {"component": chosen[0], "qty": chosen[1]}
    if flown is not None:
        design["selections"] = dict(flown)
    analysis = engine.analyse(design)
    if natural_life:
        orbit_years = ((analysis.get("calcs") or {}).get("orbit.lifetime") or {}).get("value")
        mission_years = float(analysis.get("mission_years") or 2.0)
        if orbit_years is not None and orbit_years < mission_years:
            taken = max(0.1, int(orbit_years * 100) / 100.0)
            questions.answer(design, "mission.lifetime_years", taken, source="statement")
            found.append({"qid": "mission.lifetime_years", "value": taken,
                          "why": "you gave no mission length, so it is taken as the life of this orbit by the app's drag estimate (ASSUMED). Flown CubeSats have outlasted that estimate: see the flown comparison"})
            analysis = engine.analyse(design)
            short_orbit_is_a_note(analysis, orbit_years)
    pixel_stated = ((design.get("answers") or {}).get("imaging.gsd_m") or {}).get("source") == "statement"
    if not pixel_stated:
        default_pixel_is_a_note(analysis, stated["size_u"])
    return design, {"found": found, "not_used": stated["not_used"], "stated_prefs": stated["prefs"]}, analysis


PAYLOAD_SHARE = 1.0 / 3.0       # ASSUMED: with no payload size given, the payload takes a third of the satellite
PAYLOAD_KG_PER_U = 1.33         # and weighs 1.33 kg per unit, the CubeSat Design Specification's limit up to Rev 13


def payload_by_size(design, found, size_u, overrides):
    """A payload nobody sized, in a satellite whose size is given: a third of the satellite instead of the Builder's
    fixed half unit and 0.5 kg, which leaves a 6U nearly empty. Says so in `found`. Only a mission that flies its own
    instrument has these questions; a camera or a radio payload comes from the catalog."""
    from t2s.builder import questions
    given = set(finding.get("qid") for finding in found) | set((overrides or {}).keys())
    if not size_u or given & {"payload.mass_kg", "payload.volume_u"}:
        return
    volume_u = round(float(size_u) * PAYLOAD_SHARE, 2)
    mass_kg = round(volume_u * PAYLOAD_KG_PER_U, 2)
    try:
        questions.answer(design, "payload.volume_u", volume_u, source="default")
        questions.answer(design, "payload.mass_kg", mass_kg, source="default")
    except ValueError:
        return
    found.append({"qid": "payload.volume_u", "value": volume_u, "why": "you gave no payload size, so it is taken as a third of the %gU (ASSUMED). Say its size to change this" % size_u})
    found.append({"qid": "payload.mass_kg", "value": mass_kg, "why": "you gave no payload mass, so it is taken as 1.33 kg per unit of its volume (ASSUMED)"})


def default_pixel_is_a_note(analysis, size_named):
    """You gave no pixel size, so the one the Builder works to is its own choice: the camera's text says so. When you
    also named the size, a camera that fits it but is coarser than that choice failed a requirement nobody stated,
    and that check becomes a note here."""
    payload = (analysis.get("picks") or {}).get("payload") or {}
    if payload.get("why"):
        payload["why"] = re.sub(r"\(you asked for ([0-9.]+) m\)", r"(you gave no pixel size; the app works to \1 m)", payload["why"])
    if not size_named:
        return
    payload["flags"] = [flag.replace("the closest one is recommended", "the sharpest one that leaves room is recommended. Say a pixel size or a larger satellite to change this")
                        for flag in payload.get("flags") or []]
    for check in analysis.get("checks") or []:
        if check["rule"] == "gsd" and check["status"] == "incompatible":
            check["status"] = "assumptions"
            check["status_text"] = "Compatible with assumptions or modifications"
            check["detail"] = "Coarser than the pixel size the app works to. You gave none, so this is a note, not a failed requirement (ASSUMED)."
            analysis["failures"] = [text for text in analysis.get("failures") or [] if text != "the camera is coarser than the pixel size asked for"]


def short_orbit_is_a_note(analysis, orbit_years):
    """No mission length was asked for and the mission is taken as the orbit's life. The Builder's shortest mission is
    0.1 years, so an orbit estimated to last less than that failed "the orbit lasts the mission", a requirement nobody
    stated. That check becomes a note here (the drag estimate also runs short against flown satellites)."""
    for check in analysis.get("checks") or []:
        if check["rule"] == "lifetime" and check["status"] == "incompatible" and check["title"] == "The orbit lasts the mission":
            check["status"] = "assumptions"
            check["status_text"] = "Compatible with assumptions or modifications"
            check["detail"] = "about %d days by the app's drag estimate. You gave no mission length, so this is a note, not a failed requirement (ASSUMED)" % round(orbit_years * 365.25)
            analysis["failures"] = [text for text in analysis.get("failures") or [] if not text.startswith("the orbit decays before the mission ends")]
            counts = analysis["check_summary"]["counts"]
            counts["incompatible"] = counts["incompatible"] - 1
            counts["assumptions"] = counts.get("assumptions", 0) + 1
            order = ["incompatible", "unknown", "assumptions", "compatible"]
            analysis["check_summary"]["overall"] = [status for status in order if counts.get(status)][0]


# parts the packer left out in an earlier layout round of the design being made (cleared for each design)
COULD_NOT_PLACE = set()
def solar_without_mass(analysis):
    from t2s.builder import catalog
    out = []
    for item in ((analysis.get("picks") or {}).get("solar") or {}).get("items") or []:
        entry = catalog.by_id(item["id"])
        if entry is not None and (entry.get("mass_kg") or {}).get("value") is None:
            out.append(entry)
    return out


def power_status(analysis):
    for check in analysis.get("checks") or []:
        if check["rule"] == "power":
            return check["status"]
    return None


def fix_solar_mass(statement, size_u, preferences, selections, design, findings, analysis, log):
    """A panel with no published mass makes the total mass unknowable. Rule such panels out and let the Builder size
    the panels again. Kept only if every panel then has a mass and the power check is no worse."""
    from t2s.builder import recommend
    missing = solar_without_mass(analysis)
    if not missing:
        return design, findings, analysis, log
    first_names = ", ".join(panel["manufacturer"] + " " + panel["product"] for panel in missing)
    trial_analysis = analysis
    for _ in range(4):
        still_missing = solar_without_mass(trial_analysis)
        if not still_missing:
            break
        for panel in still_missing:
            recommend.SOLAR_AVOID.add(panel["id"])
        trial_design, trial_findings, trial_analysis = builder_design(statement, size_u, preferences, selections)
    new_items = ((trial_analysis.get("picks") or {}).get("solar") or {}).get("items") or []
    new_names = ", ".join("%d x %s" % (int(item["qty"]), item["name"]) for item in new_items) or "no panels"
    worse = count_bad(trial_analysis)[0] > count_bad(analysis)[0] or power_status(trial_analysis) != power_status(analysis)
    if not new_items or solar_without_mass(trial_analysis) or worse:
        recommend.SOLAR_AVOID.clear()
        design, findings, analysis = builder_design(statement, size_u, preferences, selections)
        log.append({"slot": "solar", "tried": new_names, "kept": False,
                    "why": first_names + " does not publish its mass, but the panels that do give too little power for the design margin"})
        return design, findings, analysis, log
    log.append({"slot": "solar", "replaced": first_names, "with": new_names, "kept": True, "why": first_names + " does not publish its mass, so the total mass could not be checked"})
    return trial_design, trial_findings, trial_analysis, log


def slot_of_part(analysis, catalog_id):
    for slot, pick in (analysis.get("picks") or {}).items():
        for item in pick.get("items") or []:
            if item["id"] == catalog_id:
                return slot, int(item["qty"])
    return None, 0


def problems_to_fix(analysis):
    """Checks a different part could fix: (slot, part id, qty, what is wrong)."""
    out = []
    for check in analysis.get("checks") or []:
        wrong = None
        if check["rule"] == "packing_model" and check["status"] != "compatible":
            wrong = "does not fit the frame model"
        if check["rule"] in ("voltage", "data_interface") and check["status"] == "incompatible":
            wrong = "is not compatible: " + check["title"]
        if wrong is None:
            continue
        for catalog_id in check.get("items") or []:
            slot, qty = slot_of_part(analysis, catalog_id)
            if slot is not None and slot not in ("solar", "structure"):
                out.append((slot, catalog_id, qty, wrong))
    from t2s.builder import catalog, recommend
    from t2s.builder.analysis import structure as frame_model
    from t2s_v6 import library
    for slot, pick in (analysis.get("picks") or {}).items():
        if slot not in recommend.SLOT or recommend.SLOT[slot].place != "internal":
            continue
        for item in pick.get("items") or []:
            entry = catalog.by_id(item["id"])
            if entry is None:
                continue
            fit = frame_model.packing_fit(catalog.dims_mm(entry), analysis["size_u"])
            already = [p for p in out if p[1] == item["id"]]
            if fit in ("stage1", "too_big") and not already:
                out.append((slot, item["id"], int(item["qty"]), "does not fit the frame model"))
            if item["id"] in COULD_NOT_PLACE and not already and fit == "stage2":
                out.append((slot, item["id"], int(item["qty"]), "could not be placed by the packer with the other parts"))
                already = True
            if not already and library.daughterboard(entry):
                out.append((slot, item["id"], int(item["qty"]), "is a bare daughterboard: it needs a carrier board to sit in the card stack, and the catalog holds none"))
    return out


def count_bad(analysis):
    statuses = [check["status"] for check in analysis.get("checks") or []]
    return statuses.count("incompatible"), statuses.count("unknown")


# a kind of part the sentence can name, and the Builder slot that holds it
NAMED_KIND_SLOT = {"camera": "payload", "gnss": "gnss", "reaction_wheel": "wheels", "star_tracker": "star_tracker"}


# a word that describes the camera asked for, and the pattern looked for in the sentence and in a catalog entry's own text
NAMED_PART_WORDS = (("hyperspectral", r"hyperspectral|hyper-spectral"), ("multispectral", r"multispectral|multi-spectral"),
                    ("thermal infrared", r"thermal infrared|thermal camera|\btir\b|lwir|long.wave infrared"), ("short-wave infrared", r"short.wave infrared|\bswir\b"))


def named_parts(statement, design, analysis):
    """Parts the sentence names that the Builder left out ("flies a small GPS receiver", "with a star tracker").
    The Builder sizes from the mission type alone, so a technology demonstration gets no camera even when the sentence
    asks for one. Returns ({slot: (catalog id, qty)}, log entries) for the best-ranked part of each such kind."""
    from t2s.builder import catalog, recommend
    from t2s_v6 import library, prompt
    picks = analysis.get("picks") or {}
    kinds_picked = set()
    for pick in picks.values():
        for item in pick.get("items") or []:
            entry = catalog.by_id(item["id"])
            if entry:
                kinds_picked.add(entry["category"])
    selections = {}
    log = []
    for wanted in prompt.read(statement)["wanted_kinds"]:
        kind = wanted["kind"]
        slot = NAMED_KIND_SLOT.get(kind)
        if slot is None or kind in kinds_picked:
            continue
        if kind in ("reaction_wheel", "star_tracker") and "adcs_unit" in kinds_picked:
            continue
        fits, rejected = recommend._split_fit(catalog.by_category(kind), analysis["size_u"])
        described = ""
        for word, pattern in NAMED_PART_WORDS:
            if kind == "camera" and re.search(pattern, statement.lower()):
                matching = [entry for entry in fits if re.search(pattern, json.dumps(entry).lower())]
                if matching:
                    fits = matching
                    described = word + " "
                else:
                    log.append({"slot": slot, "tried": "a " + word + " camera", "kept": False,
                                "why": "no catalog camera described as " + word + " fits a %gU, so the best-ranked camera of any kind is used" % analysis["size_u"]})
                break
        ranked = recommend.rank(fits, recommend.weights(recommend.prefs_of(design)))
        if not ranked:
            log.append({"slot": slot, "tried": "a " + catalog.CATEGORIES[kind].lower(), "kept": False,
                        "why": "you named one, but no catalog part of this kind fits a %gU" % analysis["size_u"]})
            continue
        # the best-ranked part that mounts by itself; a bare daughterboard only when nothing else is ranked
        entry = next((row[1] for row in ranked if not library.daughterboard(row[1])), ranked[0][1])
        selections[slot] = (entry["id"], wanted["qty"])
        log.append({"slot": slot, "replaced": "nothing in this slot", "with": "%d x %s" % (wanted["qty"], recommend.name(entry)), "kept": True,
                    "why": "you named a " + described + catalog.CATEGORIES[kind].lower() + ", and the mission type alone would have left it out"})
    return selections, log


def fix_loop(statement, size_u, preferences, max_rounds=8):
    """Design, then swap a part for the next-ranked one whenever a check says that part cannot work.
    A swap is kept only if it removes the problem without adding an incompatible check. Every swap is logged."""
    from t2s.builder import recommend
    from t2s.builder import catalog
    recommend.SOLAR_AVOID.clear()
    selections = {}
    log = []
    tried = {}
    design, findings, analysis = builder_design(statement, size_u, preferences, selections)
    selections, named_log = named_parts(statement, design, analysis)
    if selections:
        design, findings, analysis = builder_design(statement, size_u, preferences, selections)
        log = log + named_log
    first_alternatives = dict((slot, list(pick.get("alternatives") or [])) for slot, pick in (analysis.get("picks") or {}).items())
    for _ in range(max_rounds):
        problems = problems_to_fix(analysis)
        if not problems:
            break
        open_problems = [problem for problem in problems if problem[1] not in tried.get(problem[0], set())]
        if not open_problems:
            break
        slot, part_id, qty, wrong = open_problems[0]
        tried.setdefault(slot, set())
        # a slot the first design left empty (a second radio that a swap made necessary) has no first list: use its own
        ranked = first_alternatives.get(slot) or list(((analysis.get("picks") or {}).get(slot) or {}).get("alternatives") or [])
        candidates = [alt for alt in ranked if alt.get("score") is not None and alt["id"] not in tried.setdefault(slot, set())]
        old_name = catalog.by_id(part_id)["manufacturer"] + " " + catalog.by_id(part_id)["product"]
        fixed = False
        for alternative in candidates:
            tried[slot].add(alternative["id"])
            trial_selections = dict(selections)
            trial_selections[slot] = (alternative["id"], qty)
            trial_design, trial_findings, trial_analysis = builder_design(statement, size_u, preferences, trial_selections)
            still_wrong = [p for p in problems_to_fix(trial_analysis) if p[0] == slot]
            if still_wrong or count_bad(trial_analysis)[0] > count_bad(analysis)[0]:
                log.append({"slot": slot, "tried": alternative["name"], "kept": False, "why": "it " + (still_wrong[0][3] if still_wrong else "adds an incompatible check")})
                continue
            selections = trial_selections
            design, findings, analysis = trial_design, trial_findings, trial_analysis
            log.append({"slot": slot, "replaced": old_name, "with": alternative["name"], "kept": True, "why": old_name + " " + wrong})
            fixed = True
            break
        if not fixed:
            log.append({"slot": slot, "replaced": old_name, "kept": False, "why": old_name + " " + wrong + "; no other ranked part in the catalog fixes it"})
            tried[slot].add(part_id)
            if all(p[0] in tried and p[1] in tried[p[0]] for p in problems_to_fix(analysis)):
                break
    design, findings, analysis, log = fix_solar_mass(statement, size_u, preferences, selections, design, findings, analysis, log)
    return design, findings, analysis, log


NEXT_SIZE = {1: 2, 1.5: 2, 2: 3, 3: 6, 6: 12}


def fix_loop_with_size(statement, size_u, preferences):
    """The fix loop, and when a part still cannot fit the frame and the person named no size, the next size up."""
    from t2s_v6 import prompt
    stated_size = size_u or prompt.read(statement)["size_u"]
    design, findings, analysis, log = fix_loop(statement, size_u, preferences)
    if stated_size:
        return design, findings, analysis, log
    for _ in range(2):
        unfit = [p for p in problems_to_fix(analysis) if p[3] == "does not fit the frame model"]
        bigger = NEXT_SIZE.get(analysis["size_u"])
        if not unfit or bigger is None:
            break
        log.append({"slot": "size", "replaced": "%gU" % analysis["size_u"], "with": "%gU" % bigger, "kept": True,
                    "why": "a chosen part does not fit the %gU frame model and you named no size" % analysis["size_u"]})
        design, findings, analysis, more = fix_loop(statement, bigger, preferences)
        log = log + more
    return design, findings, analysis, log


def unplaced_before_kept_round(saved):
    """The parts the packer had left out before the layout round whose parts the saved design uses."""
    rounds = saved.get("layout_rounds") or []
    kept = [number for number, layout_round in enumerate(rounds) if layout_round.get("kept")]
    earlier = rounds[:kept[0]] if kept else rounds
    names = set()
    for layout_round in earlier:
        names.update(layout_round["unplaced"])
    return names


def power_margin(analysis):
    return ((analysis.get("calcs") or {}).get("power.margin") or {}).get("value")


STEFAN_BOLTZMANN = 5.670374e-8      # W/m2/K4


def heat_that_would_hold(analysis):
    """A part sits below its working range at the orbit-average temperature. How much more heat inside would hold the
    whole satellite at that part's minimum, by the Builder's own one-temperature balance (e s A T^4 = absorbed + heat).
    An upper bound, and nothing in the design is changed."""
    calcs = analysis.get("calcs") or {}
    nominal = calcs.get("thermal.nominal") or {}
    window = calcs.get("thermal.window") or {}
    now_c = nominal.get("value")
    lowest_c = window.get("lo_c")
    inputs = nominal.get("inputs") or {}
    area = (inputs.get("A") or {}).get("value")
    emissivity = (inputs.get("\u03b5") or {}).get("value")
    loads_w = (inputs.get("Q_int") or {}).get("value")
    if None in (now_c, lowest_c, area, emissivity, loads_w) or now_c >= lowest_c:
        return None
    watts = emissivity * STEFAN_BOLTZMANN * area * ((lowest_c + 273.15) ** 4 - (now_c + 273.15) ** 4)
    return {"about": "thermal", "title": "About %.1f W of heat" % watts,
            "text": "By the same one-temperature balance, %.1f W more heat inside holds the whole satellite at %g °C, the lowest %s works at. The loads average %.1f W now. This is an upper bound: a real design insulates that part and heats only it."
                    % (watts, lowest_c, window.get("lo_by") or "the coldest-limited part", loads_w),
            "not_applied": "Not applied: the app does not design heaters, and none is in the power budget."}


def what_would_work(saved):
    """For a design whose power does not balance: what change would make it balance. Nothing is changed in the design;
    these are answers to "what if", each worked out by running the same Builder analysis again."""
    analysis = saved.get("analysis") or {}
    margin = power_margin(analysis)
    if saved.get("kind") != "cubesat" or not analysis:
        return []
    statement = saved["statement"]
    size = analysis["size_u"]
    out = []
    heat = heat_that_would_hold(analysis)
    if heat:
        out.append(heat)
    rounds = saved.get("layout_rounds") or []
    crowded = [check for check in analysis.get("checks") or [] if check["rule"] in ("volume", "mass", "packing_model", "mechanical") and check["status"] == "incompatible"]
    kept_rounds = [layout_round for layout_round in rounds if layout_round.get("kept")] or rounds[-1:]
    left_out = bool(kept_rounds and kept_rounds[0]["unplaced"])
    if crowded or left_out:
        COULD_NOT_PLACE.clear()
        bigger = NEXT_SIZE.get(size)
        found_size = None
        while bigger is not None and found_size is None:
            trial = fix_loop(statement, bigger, {})[2]
            still = [check for check in trial.get("checks") or [] if check["rule"] in ("volume", "mass", "packing_model", "mechanical") and check["status"] == "incompatible"]
            if not still and not problems_to_fix(trial):
                found_size = (bigger, ((trial.get("calcs") or {}).get("structure.volume") or {}).get("value"))
            bigger = NEXT_SIZE.get(bigger)
        if found_size is not None:
            used = (" The parts then use about %.0f %% of the usable volume." % found_size[1]) if isinstance(found_size[1], (int, float)) else ""
            out.append({"about": "layout", "title": "Use a %gU" % found_size[0], "text": "At %gU the parts the app picks pass the size, volume and mass checks.%s The layout itself has not been packed at that size." % (found_size[0], used)})
        else:
            out.append({"about": "layout", "title": "No size the Builder has fits this", "text": "Up to 12U, a size, volume or mass check still fails for this mission."})
    if margin is None or power_status(analysis) != "incompatible":
        COULD_NOT_PLACE.clear()
        return out
    COULD_NOT_PLACE.clear()
    COULD_NOT_PLACE.update(unplaced_before_kept_round(saved))
    duty = ((saved.get("requirements") or {}).get("payload.duty_pct") or {}).get("value")
    if isinstance(duty, (int, float)) and duty > 1:
        low = 0.0
        high = float(duty)
        for _ in range(9):
            middle = (low + high) / 2.0
            trial = builder_design(statement, size, {}, None, {"payload.duty_pct": round(middle, 2)})[2]
            trial_margin = power_margin(trial)
            if trial_margin is not None and trial_margin >= 20.0:
                low = middle
            else:
                high = middle
        if low >= 1.0:
            out.append({"about": "power", "title": "Run the payload less of the time",
                        "text": "With the same parts, the panels support the payload for about %.0f %% of each orbit with the 20 %% margin, against the %.0f %% asked for." % (low, duty)})
        else:
            out.append({"about": "power", "title": "Running the payload less is not enough",
                        "text": "Even at 1 % of each orbit the power does not balance with these parts."})
    bigger = NEXT_SIZE.get(size)
    best = None
    while bigger is not None:
        trial = fix_loop(statement, bigger, {})[2]
        trial_margin = power_margin(trial)
        if trial_margin is not None and (best is None or trial_margin > best[1]):
            best = (bigger, trial_margin)
        if trial_margin is not None and trial_margin >= 20.0:
            break
        bigger = NEXT_SIZE.get(bigger)
    if best is not None and best[1] >= 20.0:
        out.append({"about": "power", "title": "Use a %gU" % best[0], "text": "A %gU carries more panels: the same mission then has a %+.0f %% energy margin (%+.0f %% now)." % (best[0], best[1], margin)})
    elif best is not None:
        out.append({"about": "power", "title": "A bigger size does not fix it", "text": "The best the catalog's panels reach is %+.0f %% on a %gU (%+.0f %% now)." % (best[1], best[0], margin)})
    else:
        out.append({"about": "power", "title": "No bigger size to try", "text": "%gU is the largest frame the Builder has, and the catalog has no deployable panel for it." % size})
    COULD_NOT_PLACE.clear()
    return out


def container_design(statement, name, preferences, budget_evals, wall_limit_s, packers):
    """A design that is not a satellite: named kinds of parts packed into the box the person gave."""
    from t2s.builder import catalog
    from t2s.builder import recommend
    from t2s_v4.engine.parts import CATEGORY_SUBSYSTEM
    from t2s_v6 import library, prompt, extra_checks
    started_at = time.time()
    library.install()
    stated = prompt.read(statement)
    box = stated["container"]
    inner = sorted(box["inner_mm"])
    weights = recommend.weights(recommend.prefs_of({"prefs": preferences}))
    rows = []
    required_parts = []
    for wanted in stated["wanted_kinds"]:
        candidates = []
        rejected = 0
        for entry in catalog.by_category(wanted["kind"]):
            dims = catalog.dims_mm(entry)
            if recommend.unpublished(entry) or dims is None:
                rejected = rejected + 1
                continue
            fits = all(d <= limit - 6.0 for d, limit in zip(sorted(dims), inner))
            if not fits:
                rejected = rejected + 1
                continue
            candidates.append(entry)
        ranked = recommend.rank(candidates, weights)
        if not ranked:
            rows.append({"slot": wanted["kind"], "slot_label": catalog.CATEGORIES[wanted["kind"]], "missing": True, "why": "no part of this kind with published mass, size and power fits the box"})
            continue
        entry = ranked[0][1]
        why = "Ranked first of %d parts of this kind that fit the box and publish their mass, size and power (%d others left out)." % (len(ranked), rejected)
        pick = {"label": catalog.CATEGORIES[wanted["kind"]], "why": why, "need": "", "flags": [], "items": [{"id": entry["id"], "qty": wanted["qty"]}],
                "alternatives": [{"id": r[1]["id"], "name": recommend.name(r[1]), "score": round(r[0], 3), "reason": "ranked lower"} for r in ranked[1:]]}
        rows = rows + part_rows({"picks": {wanted["kind"]: pick}})
        required_parts.append({"catalog_id": entry["id"], "qty": wanted["qty"], "subsystem": CATEGORY_SUBSYSTEM.get(entry["category"])})
    container = {"inner_mm": box["inner_mm"], "wall_mm": 2.0, "name": box.get("name") or "Box"}
    constraints = dict(stated["limits"])
    brief = {"format": "t2s-brief/1", "id": name, "title": statement[:80], "category": "custom_container", "difficulty": 2, "mission_summary": statement,
             "form_factor": "choose", "container": container, "required_parts": required_parts, "constraints": constraints, "expected": {"feasible": True}}
    out = {"format": "t2s-v6-design/1", "name": name, "statement": statement, "made_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": "container",
           "found_in_statement": {"found": [], "not_used": stated["not_used"], "container": container, "limits": stated["limits"], "wanted_kinds": stated["wanted_kinds"]},
           "fix_log": [], "parts": rows, "brief": brief,
           "library": {"catalog_parts": catalog_size(), "library_parts_added": len(library._installed["entries"]), "left_out": library.skipped()}}
    out["extra_checks"] = extra_checks.run_container(rows, container["inner_mm"])
    out["cad"] = library.register_cad([part["catalog_id"] for part in required_parts])
    run_id, run, compare = run_layout(brief, budget_evals, wall_limit_s, packers)
    if run_id is None:
        out["layout"] = {"status": "not_run", "why": "V4 could not take the brief", "detail": run}
        return save(out, started_at)
    out["run_id"] = run_id
    out["run"] = run
    out["compare"] = compare
    best = run.get("best_variant_id")
    if not best and compare.get("rows"):
        best = compare["rows"][0]["variant_id"]
    if best:
        out["variant"] = call("get_variant", {"run_id": run_id, "variant_id": best})
        try:
            out["package"] = call("export_package", {"run_id": run_id, "variant_id": best})
        except RuntimeError as error:
            out["package"] = {"status": "error", "why": str(error)}
        out["pipeline"] = call("get_pipeline", {"run_id": run_id, "variant_id": best, "detail": "full"})
    return save(out, started_at)


def brief_from_picks(name, statement, analysis, preferences):
    """The Builder's picks as a V4 brief (t2s-brief/1)."""
    from t2s.builder import catalog
    from t2s_v4.engine.parts import CATEGORY_SUBSYSTEM
    from t2s_v6 import library
    size_u = analysis["size_u"]
    required_parts = []
    subsystems = []
    for slot, pick in (analysis.get("picks") or {}).items():
        for item in pick.get("items") or []:
            entry = catalog.by_id(item["id"])
            if entry is None and item.get("placeholder"):
                # the mission's own instrument: packed and drawn as a block, never left out of the layout
                entry = library.payload_part(item)
            if entry is None:
                continue
            subsystem = CATEGORY_SUBSYSTEM.get(entry["category"])
            same = [part for part in required_parts if part["catalog_id"] == entry["id"]]
            if same:
                same[0]["qty"] = same[0]["qty"] + int(item["qty"])
                continue
            if entry["category"] == "payload":
                # V4's payload slot takes a camera or a radio; a block of the user's own instrument is packed as a plain part
                required_parts.append({"catalog_id": entry["id"], "qty": int(item["qty"])})
                continue
            required_parts.append({"catalog_id": entry["id"], "qty": int(item["qty"]), "slot": slot, "subsystem": subsystem})
            if subsystem and subsystem not in subsystems:
                subsystems.append(subsystem)
    brief = {
        "format": "t2s-brief/1", "id": name, "title": statement[:80], "category": "simple", "difficulty": 3,
        "mission_summary": statement, "form_factor": FORM_FACTOR[size_u], "required_parts": required_parts,
        "constraints": {"max_mass_kg": CDS_MASS_LIMIT_KG[size_u], "required_subsystems": subsystems},
        "preferences": dict((key, value) for key, value in preferences.items() if key != "lifetime_years"),
        "expected": {"feasible": True, "reason": "V6 run: the Builder's own picks from the catalog with the library added."},
    }
    return brief


def call(operation, arguments):
    from t2s_v4 import service
    os.environ["T2S_V6_RULES"] = "1"        # the worker processes V4 spawns install the library too (parts.v6_rules)
    os.environ.setdefault("T2S_V4_PRESET", "com_priority")      # the search weighs balance over a short layout
    result = service.call(operation, arguments)
    if isinstance(result, dict) and result.get("error"):
        raise RuntimeError(operation + ": " + json.dumps(result["error"])[:600])
    return result


def run_layout(brief, budget_evals, wall_limit_s, packers):
    """Pack with V4 and return (run id, run record, compare rows)."""
    from t2s_v4 import service
    validation = call("validate_brief", {"brief": brief})
    if not validation.get("ok") or validation.get("unsupported_reason"):
        return None, {"validation": validation}, None
    arguments = {"brief": brief, "budget_evals": budget_evals, "wall_limit_s": float(wall_limit_s)}
    if packers:
        arguments["packers"] = packers
    started = call("start_run", arguments)
    service.wait_job(started["job_id"], timeout=3600)
    run = call("get_run", {"run_id": started["run_id"]})
    compare = call("compare_variants", {"run_id": started["run_id"]})
    return started["run_id"], run, compare


def designer_parts(required_parts):
    """A designer's own part list (a brief's required_parts: [{catalog_id, qty, slot}]) as the Builder's selections.
    Returns (flown, overrides, left_out): every slot the list does not fill stays empty, a second panel kind shares the
    solar slot, and a payload block (library.payload_part) becomes the payload's mass, power and volume."""
    from t2s.builder import catalog, recommend
    flown = dict((slot, {"component": None}) for slot in recommend.SLOT)
    overrides = {}
    left_out = []
    for part in required_parts:
        entry = catalog.by_id(part["catalog_id"])
        slot = part.get("slot")
        if entry is not None and entry["category"] == "payload":
            x, y, z = catalog.dims_mm(entry)
            # the Builder draws its placeholder payload as a 90 x 90 mm block as long as the volume asks, so this
            # volume gives the block back its own length
            overrides = {"payload.mass_kg": catalog.mass_kg(entry), "payload.power_w": catalog.power_w(entry, "typical") or 0.0, "payload.volume_u": x * y * z / 8.1e5}
            del flown["payload"]
            continue
        if entry is None or slot not in recommend.SLOT:
            left_out.append(part["catalog_id"])
            continue
        if flown[slot]["component"] is None:
            flown[slot] = {"component": entry["id"], "qty": int(part.get("qty") or 1)}
        elif slot == "solar":
            flown[slot].setdefault("more", []).append({"component": entry["id"], "qty": int(part.get("qty") or 1)})
        else:
            left_out.append(part["catalog_id"])
    return flown, overrides, left_out


def design(statement, name=None, size_u=None, preferences=None, budget_evals=2000, wall_limit_s=300, packers=None, structure=True, launch=None, parts=None):
    """The whole flow for one sentence. `parts` is a designer's own part list (a brief's required_parts): the app then
    checks, packs and draws those parts and swaps none."""
    from t2s_v6 import library, extra_checks, prompt
    from t2s.builder import catalog
    preferences = preferences or {}
    name = name or slug_of(statement)
    started_at = time.time()
    COULD_NOT_PLACE.clear()
    step("Reading the sentence")
    library.install()
    if prompt_has_box(statement):
        step("A box with stated sizes: picking the named parts and packing them")
        return container_design(statement, name, preferences, budget_evals, wall_limit_s, packers)
    if parts is not None:
        step("Checking the " + str(len(parts)) + " kinds of part the designer chose")
        flown, overrides, left_out = designer_parts(parts)
        design_record, findings, analysis = builder_design(statement, size_u, preferences, overrides=overrides, flown=flown)
        found = findings
        fix_log = [{"slot": "all", "replaced": "the app's own picks", "with": "the designer's part list", "kept": True, "why": "the parts were chosen by the designer, so the app checks them and swaps none"}]
        for catalog_id in left_out:
            fix_log.append({"slot": "all", "tried": catalog_id, "kept": False, "why": "it names no slot the app knows, or its slot was already filled, so the checks leave it out"})
    else:
        step("Choosing parts from " + str(catalog_size()) + " in the catalog")
        design_record, found, analysis, fix_log = fix_loop_with_size(statement, size_u, preferences)
        swaps = len([entry for entry in fix_log if entry.get("kept")])
        step("Chose " + str(len(part_rows(analysis))) + " kinds of part for a %gU" % analysis["size_u"] + ((", after " + str(swaps) + " swaps for failed checks") if swaps else ""))
    out = {"format": "t2s-v6-design/1", "name": name, "statement": statement, "made_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "kind": "cubesat", "found_in_statement": found, "fix_log": fix_log, "analysis": analysis, "requirements": design_record.get("requirements"),
           "answers": design_record.get("answers"),
           "library": {"catalog_parts": catalog_size(), "library_parts_added": len(library._installed["entries"]), "left_out": library.skipped()}}
    out["parts"] = part_rows(analysis)
    out["extra_checks"] = extra_checks.run(analysis)
    if analysis["size_u"] not in FORM_FACTOR:
        out["layout"] = {"status": "not_run", "why": "The packer has 3U, 6U and 12U frames; this design is %gU." % analysis["size_u"]}
        return save(out, started_at)
    if any(unused["what"] == "the whole sentence" for unused in found.get("not_used") or []):
        out["layout"] = {"status": "not_run", "why": "No word in the sentence set a requirement, so every value here is a default and no layout was packed. Say what the satellite should do, its size, orbit or payload."}
        return save(out, started_at)
    layout_rounds = []
    round_states = []
    for layout_round in range(3):
        brief = brief_from_picks(name, statement, analysis, preferences)
        out["brief"] = brief
        packed_ids = [part["catalog_id"] for part in brief["required_parts"]]
        out["cad"] = library.register_cad(packed_ids)
        step("Packing " + str(len(packed_ids)) + " parts into the frame" + (", round " + str(layout_round + 1) if layout_round else ""))
        run_id, run, compare = run_layout(brief, budget_evals, wall_limit_s, packers)
        if run_id is None:
            out["layout"] = {"status": "not_run", "why": "V4 could not take the brief", "detail": run}
            return save(out, started_at)
        rows = compare.get("rows") or []
        top = call("get_variant", {"run_id": run_id, "variant_id": rows[0]["variant_id"]})["variant"] if rows else {}
        unplaced = sorted(set(part_id.split(".")[0] for part_id in top.get("unplaced") or []))
        layout_rounds.append({"run_id": run_id, "certified": bool(rows and rows[0]["certified"]), "unplaced": unplaced})
        step("Compared " + str(len(rows)) + " layouts: " + ("the best passes every layout check" if rows and rows[0]["certified"] else (str(len(unplaced)) + " parts could not be placed" if unplaced else "the best does not pass every layout check")))
        round_states.append({"run_id": run_id, "run": run, "compare": compare, "analysis": analysis, "design_record": design_record, "found": found,
                             "brief": brief, "cad": out["cad"], "unplaced": len(unplaced)})
        if not unplaced or layout_round == 2 or parts is not None:
            break
        before = json.dumps(sorted(packed_ids))
        COULD_NOT_PLACE.update(unplaced)
        design_record, found, analysis, more_log = fix_loop_with_size(statement, analysis["size_u"], preferences)
        fix_log = fix_log + [entry for entry in more_log if entry not in fix_log]
        after = json.dumps(sorted(part["catalog_id"] for part in brief_from_picks(name, statement, analysis, preferences)["required_parts"]))
        if after == before:
            break
        out["analysis"] = analysis
        out["fix_log"] = fix_log
        out["requirements"] = design_record.get("requirements")
        out["answers"] = design_record.get("answers")
        out["parts"] = part_rows(analysis)
        out["extra_checks"] = extra_checks.run(analysis)
    # A later round is a different set of parts, not always a better one. Keep the round that left the fewest parts out
    # (the earliest of equals), so a swap that did not help is not what the person is shown.
    best_round = min(range(len(round_states)), key=lambda number: (round_states[number]["unplaced"], number))
    if best_round != len(round_states) - 1:
        state = round_states[best_round]
        run_id, run, compare, analysis, design_record, found = state["run_id"], state["run"], state["compare"], state["analysis"], state["design_record"], state["found"]
        out["brief"] = state["brief"]
        out["cad"] = state["cad"]
        fix_log = fix_log + [{"slot": "layout", "tried": "the parts of layout round %d" % len(round_states), "kept": False,
                              "why": "it placed no more parts than round %d, so the app went back to round %d" % (best_round + 1, best_round + 1)}]
    out["analysis"] = analysis
    out["found_in_statement"] = found
    out["fix_log"] = fix_log
    out["requirements"] = design_record.get("requirements")
    out["answers"] = design_record.get("answers")
    out["parts"] = part_rows(analysis)
    out["extra_checks"] = extra_checks.run(analysis)
    for number, layout_round in enumerate(layout_rounds):
        layout_round["kept"] = number == best_round
    out["layout_rounds"] = layout_rounds
    out["run_id"] = run_id
    out["run"] = run
    out["compare"] = compare
    best = run.get("best_variant_id")
    if not best and compare.get("rows"):
        best = compare["rows"][0]["variant_id"]
    if best:
        best, seen_log = layout_that_sees_out(run_id, compare, best, design_record.get("requirements"))
        out["fix_log"] = out["fix_log"] + seen_log
        out["variant"] = call("get_variant", {"run_id": run_id, "variant_id": best})
        out["launch"] = prompt.launch_of(statement)
        if launch:
            out["launch"] = {"environment": launch, "stated": True, "why": "set by you"}
        if structure:
            step("Checking the structure under " + out["launch"]["environment"].upper() + " launch levels")
            out["structure"] = structure_check(run_id, best, out["launch"]["environment"])
        step("Writing the build package")
        try:
            out["package"] = call("export_package", {"run_id": run_id, "variant_id": best})
        except RuntimeError as error:
            out["package"] = {"status": "error", "why": str(error)}
    if best:
        out["harness"] = cable_routes(run_id, best)
        add_layout_checks(out)
    out["pipeline"] = pipeline_of(run_id, best, design_record, analysis)
    return save(out, started_at)


def layout_that_sees_out(run_id, compare, best, requirements):
    """(variant id, log). The run's first-ranked layout, unless an instrument in it cannot see out (the view estimate)
    and another certified layout of the same run lets every instrument see: then the best-ranked of those. The search
    does not know about views, so this only chooses among the layouts it already made."""
    from t2s_v6 import extra_checks
    pointing = ((requirements or {}).get("payload.pointing") or {}).get("value")

    def sees(variant_id):
        view = extra_checks.view_along_frame(call("get_variant", {"run_id": run_id, "variant_id": variant_id}), pointing not in (None, "none"))
        return view is None or view["status"] == "estimate_ok"

    if sees(best):
        return best, []
    for row in compare.get("rows") or []:
        if row["certified"] and row["variant_id"] != best and sees(row["variant_id"]):
            return row["variant_id"], [{"slot": "layout", "replaced": "layout " + best, "with": "layout " + row["variant_id"], "kept": True,
                                        "why": "in layout " + best + " an instrument has parts in front of both its ends; " + row["variant_id"] + " is the best-ranked certified layout where each can see out"}]
    return best, []


def add_layout_checks(out):
    """V6's estimates that need the layout, not only the parts: whether each instrument can see out."""
    from t2s_v6 import extra_checks
    pointing = ((out.get("requirements") or {}).get("payload.pointing") or {}).get("value")
    view = extra_checks.view_along_frame(out["variant"], pointing not in (None, "none")) if out.get("variant") else None
    out["extra_checks"] = [check for check in out.get("extra_checks") or [] if check["key"] != "field_of_view"] + ([view] if view else [])


def cable_routes(run_id, variant_id):
    """V4's cable routes for the layout: which parts connect, over what, and the path each cable takes."""
    try:
        return call("route_harness", {"run_id": run_id, "variant_id": variant_id})
    except RuntimeError as error:
        return {"status": "error", "why": str(error)}


def structure_check(run_id, variant_id, environment):
    """V4's whole-satellite structure check under one of its launch levels (gevs, spacex, nanoracks)."""
    result = {"status": "error", "why": "not run"}
    try:
        for _ in range(6):
            result = call("check_structure", {"run_id": run_id, "variant_id": variant_id, "environment": environment, "wait_s": 300.0})
            if result.get("status") in ("done", "failed"):
                break
    except RuntimeError as error:
        result = {"status": "error", "why": str(error)}
    return result


def other_launches(name, environments):
    """Check a saved design's structure under more launch levels. Stored beside the first one as out["structures"]."""
    from t2s_v6 import library, prompt
    path = os.path.join(DESIGNS_FOLDER, name, "design.json")
    out = json.load(open(path, encoding="utf-8"))
    if out["kind"] != "cubesat" or not out.get("run_id") or not out.get("structure"):
        return "no structure check to repeat"
    library.install()
    library.register_cad([row["id"] for row in out["parts"]])
    variant_id = out["structure"]["variant_id"]
    structures = out.get("structures") or {}
    structures[out["structure"]["environment"]] = out["structure"]
    for environment in environments:
        if environment not in structures:
            structures[environment] = structure_check(out["run_id"], variant_id, environment)
    out["structures"] = structures
    if "launch" not in out:
        out["launch"] = prompt.launch_of(out["statement"])
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, default=str)
    return ", ".join("%s: %s" % (key, value.get("status")) for key, value in structures.items())


def pipeline_of(run_id, variant_id, design_record, analysis):
    """V4's pipeline for the run. V4 would re-read the sentence itself and hold one part per slot, which loses the
    numbers V6 read (a 40 W payload) and a second kind of solar panel. So V4 is handed V6's own analysis instead."""
    from t2s_v4 import pipeline as v4_pipeline
    v4_pipeline.give_analysis(run_id, design_record, analysis)
    pipeline_arguments = {"run_id": run_id, "detail": "full"}
    if variant_id:
        pipeline_arguments["variant_id"] = variant_id
    return call("get_pipeline", pipeline_arguments)


def refresh(name):
    """Rebuild the checks of a saved design from its saved layout (no packing, no structure run)."""
    from t2s_v6 import library, extra_checks
    path = os.path.join(DESIGNS_FOLDER, name, "design.json")
    out = json.load(open(path, encoding="utf-8"))
    if out["kind"] != "cubesat" or not out.get("run_id"):
        return "nothing to refresh"
    library.install()
    COULD_NOT_PLACE.clear()
    COULD_NOT_PLACE.update(unplaced_before_kept_round(out))
    design_record, found, analysis, fix_log = fix_loop_with_size(out["statement"], out["analysis"]["size_u"], {})
    old_parts = sorted(row["id"] for row in out["parts"])
    new_parts = sorted(row["id"] for row in part_rows(analysis))
    if old_parts != new_parts:
        return "the parts differ from the saved layout; run the design again"
    out["analysis"] = analysis
    out["found_in_statement"] = found
    out["requirements"] = design_record.get("requirements")
    out["answers"] = design_record.get("answers")
    out["fix_log"] = out["fix_log"] + [entry for entry in fix_log if entry not in out["fix_log"]]
    out["extra_checks"] = extra_checks.run(analysis)
    best = (out.get("variant") or {}).get("variant", {}).get("variant_id") or out["run"].get("best_variant_id") or out["compare"]["rows"][0]["variant_id"]
    out["harness"] = cable_routes(out["run_id"], best)
    add_layout_checks(out)
    out["pipeline"] = pipeline_of(out["run_id"], best, design_record, analysis)
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, default=str)
    return "refreshed"


def prompt_has_box(statement):
    from t2s_v6 import prompt
    return prompt.read(statement)["container"] is not None


def part_rows(analysis):
    """One row per chosen part: what it is, why it was picked, and how much data stands behind it."""
    from t2s.builder import catalog
    from t2s_v6 import library
    rows = []
    for slot, pick in (analysis.get("picks") or {}).items():
        for item in pick.get("items") or []:
            entry = catalog.by_id(item["id"])
            if entry is None and item.get("placeholder"):
                entry = library.payload_part(item)
            if entry is None:
                continue
            library_info = entry.get("_library")
            price = catalog.price(entry)
            rows.append({
                "slot": slot, "slot_label": pick.get("label"), "id": entry["id"], "qty": int(item["qty"]),
                "name": (entry.get("manufacturer") or "") + " " + (entry.get("product") or ""),
                "category": entry["category"], "from_library": library_info is not None,
                "why": pick.get("why"), "need": pick.get("need"), "flags": pick.get("flags") or [],
                "alternatives": len(pick.get("alternatives") or []),
                "top_alternatives": (pick.get("alternatives") or [])[:5],
                "mass_kg": catalog.mass_kg(entry), "dims_mm": catalog.dims_mm(entry),
                "power_w": {"typical": catalog.power_w(entry, "typical"), "peak": catalog.power_w(entry, "peak")},
                "supply_voltage": catalog.voltage_text(entry), "data_interfaces": catalog.data_interfaces(entry),
                "temp_range_c": catalog.temp_range(entry), "price": price, "datasheet_url": entry.get("datasheet_url"),
                "source_kind": (library_info or {}).get("source_type") or ("ASSUMED block" if entry["category"] == "payload" else "maker page"),
                "has_photo": (library_info or {}).get("has_photo"), "has_datasheet_page": (library_info or {}).get("has_datasheet_page"),
            })
    return rows


def save(out, started_at):
    out["seconds"] = round(time.time() - started_at, 1)
    folder = os.path.join(DESIGNS_FOLDER, out["name"])
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "design.json")
    json.dump(out, open(path, "w", encoding="utf-8"), indent=1, default=str)
    out["_path"] = path
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("statement")
    parser.add_argument("--refresh", action="store_true", help="the statement is a saved design's name: rebuild its checks only")
    parser.add_argument("--name")
    parser.add_argument("--size", type=float)
    parser.add_argument("--budget", type=int, default=2000)
    parser.add_argument("--wall", type=float, default=300)
    parser.add_argument("--packers")
    parser.add_argument("--no-structure", action="store_true")
    parser.add_argument("--launch", choices=["gevs", "spacex", "nanoracks"], help="launch levels for the structure check (default: read from the sentence)")
    parser.add_argument("--also-launch", help="with a saved design's name: repeat its structure check under these launch levels, e.g. spacex,nanoracks")
    parser.add_argument("--pref", action="append", default=[], help="slider=value, e.g. cost_performance=0")
    parser.add_argument("--fusion", action="store_true", help="then check the layout in the running Fusion 360 through its MCP server (t2s_v6.fusion)")
    parser.add_argument("--parts", help="a brief file (t2s-brief/1) whose required_parts a designer chose: check, pack and draw those parts and swap none")
    arguments = parser.parse_args()
    if arguments.fusion:
        from t2s_v6.fusion_mcp import fusion_status
        reach = fusion_status()
        if not reach["connected"]:
            print("note: Fusion 360 is not reachable now (" + reach["error"] + "); the design runs, and the Fusion check is tried at the end")
    if arguments.also_launch:
        print(arguments.statement + ": " + other_launches(arguments.statement, arguments.also_launch.split(",")))
        return
    if arguments.refresh:
        print(arguments.statement + ": " + refresh(arguments.statement))
        return
    preferences = {}
    for text in arguments.pref:
        key, value = text.split("=")
        preferences[key] = float(value)
    size_u = arguments.size
    if size_u is not None and size_u == int(size_u):
        size_u = int(size_u)
    packers = arguments.packers.split(",") if arguments.packers else None
    parts = json.load(open(arguments.parts, encoding="utf-8"))["required_parts"] if arguments.parts else None
    out = design(arguments.statement, arguments.name, size_u, preferences, arguments.budget, arguments.wall, packers, not arguments.no_structure, arguments.launch, parts)
    print("saved " + out["_path"] + " in " + str(out["seconds"]) + " s")
    summary = (out.get("compare") or {}).get("summary") or (out.get("layout") or {}).get("why")
    print(summary)
    if arguments.fusion and out.get("variant"):
        from t2s_v6 import fusion
        print("Fusion 360 check:")
        sys.exit(fusion.main(["check", out["name"]]))


if __name__ == "__main__":
    main()
