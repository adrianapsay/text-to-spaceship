"""Reads the numbers and wishes a person states in the prompt, by fixed patterns (no language model).

V3's intake reads the mission type, a named region and a few imaging words. This adds the values people usually state:
size, ground resolution, altitude, lifetime, payload mass and power, a box size, a mass limit and a clearance, and
"as cheap as possible". Each finding says which words it came from. Anything stated that no requirement field takes
(a pointing accuracy, for example) is returned as "not used" so the page can say so instead of dropping it silently.
"""
import re

NUMBER = r"(\d+(?:\.\d+)?)"
SIZES_BUILT = (1, 1.5, 2, 3, 6, 12)

# Words that set one of the Builder's own requirement fields: (field, value, pattern, what the page says it read).
# A field V3's intake already filled from the sentence is left alone. A list value adds to a multiple-choice field.
KEYWORDS = (
    ("mission.type", "tech_demo", r"technology demonstrat|tech demo|\btests? (?:a|an|the|its) |demonstrat(?:e|ion) (?:of|a|an|the)|laser comm|optical comm|lasercom", "a technology demonstration"),
    ("mission.type", "communications", r"\bais\b|track(?:s|ing)? ships|ship track|internet of things|\biot\b|connectivity|repeater|beacon|relay", "communications words"),
    ("mission.type", "astronomy", r"astronom|exoplanet|telescope that looks at stars|star brightness", "astronomy words"),
    ("mission.type", "science", r"magnetometer|radiation (?:monitor|sensor|detector)|ionospher|space weather|biology experiment", "a science instrument"),
    ("comms.service", "ais_adsb", r"\bais\b|ships?\b|aircraft|ads-b", "ships or aircraft"),
    ("comms.service", "amateur", r"amateur|ham radio|beacon", "amateur radio"),
    ("comms.service", "store_forward", r"internet of things|\biot\b|remote sensors|store and forward", "data from ground sensors"),
    ("comms.licence", "amateur", r"amateur|ham radio|universit|student|educational", "an amateur or educational mission"),
    ("science.instrument", "magnetometer", r"magnetometer|magnetic field", "a magnetometer"),
    ("science.instrument", "radiation", r"radiation (?:monitor|sensor|detector)|particle detector|dosimeter", "a radiation instrument"),
    ("science.instrument", "ionosphere", r"ionospher|space weather", "space weather"),
    ("science.instrument", "atmosphere", r"upper atmosphere|spectrometer", "an atmosphere instrument"),
    ("techdemo.item", "propulsion", r"propulsion|thruster", "a thruster"),
    ("techdemo.item", "optical_comm", r"laser comm|optical comm|lasercom", "laser communication"),
    ("techdemo.item", "processor", r"\bai processor|edge computing|on-?board ai", "a processor"),
    ("imaging.bands", ["tir"], r"thermal infrared|thermal camera|\btir\b|thermal imag", "thermal infrared"),
    ("imaging.bands", ["hyper"], r"hyperspectral", "hyperspectral"),
    ("imaging.bands", ["nir"], r"near.infrared|\bnir\b", "near-infrared"),
    ("imaging.bands", ["swir"], r"short.wave infrared|\bswir\b", "short-wave infrared"),
    ("imaging.subject", ["land"], r"farm|agricultur|crop|forest", "land and agriculture"),
    ("imaging.subject", ["urban"], r"\bcit(?:y|ies)\b|urban|infrastructure", "cities"),
    ("imaging.subject", ["water"], r"coast|ocean|\blakes?\b|\bsea\b", "coasts and ocean"),
    ("imaging.subject", ["weather"], r"weather|clouds?\b", "clouds and weather"),
    ("orbit.choice", "iss", r"\biss\b|space station", "deployment from the space station"),
    ("orbit.choice", "sso", r"sun.synchronous|\bsso\b", "a sun-synchronous orbit"),
    ("launch.environment", "spacex", r"spacex|falcon|rideshare", "a SpaceX rideshare"),
    ("launch.environment", "nanoracks", r"nanoracks|from the iss|space station", "an ISS deployer"),
    ("comms.band", "x", r"x.band", "X-band"),
    ("comms.band", "s", r"\bs.band", "S-band"),
    ("comms.band", "uhf", r"\buhf\b", "UHF"),
    ("propulsion.need", "maneuver", r"propulsion|thruster|change orbit|orbit raising", "propulsion"),
    ("propulsion.need", "none", r"no propulsion|without propulsion|no thruster", "no propulsion"),
    ("mission.reliability", "redundant", r"fully redundant|redundant throughout", "redundancy"),
    ("data.onboard_processing", True, r"on-?board processing|process(?:es|ing)? (?:the )?(?:data|images) on board", "on-board processing"),
)
# Things the Builder cannot design for. Saying so beats quietly designing an Earth satellite.
UNSUPPORTED = (
    (r"\bmoon\b|lunar|\bmars\b|deep space|interplanetary|asteroid|venus|jupiter", "a destination beyond Earth orbit", "the Builder only designs for low Earth orbit (300 to 1200 km); the design below is for Earth orbit"),
    (r"geostationary|\bgeo\b|\bmeo\b", "an orbit above low Earth orbit", "the Builder only designs for low Earth orbit (300 to 1200 km)"),
    (r"\bcrew|astronaut|human.rated|passengers?", "people on board", "nothing here designs for crew"),
    (r"underwater|under water|subsea|submarine|submersible", "use under water", "pressure, sealing and cooling by water are not modelled; the box is packed and checked as a dry box in room air"),
    (r"rocket|launch vehicle|lander|rover\b(?! electronics)", "a vehicle that is not a satellite or a box of parts", "V6 designs CubeSats and packs parts into a box; it has no model of this vehicle"),
)

# Things the sentence asks for that the design goes ahead without. Said on the page, not a warning.
NOT_MODELLED = (
    (r"methane|carbon dioxide|\bco2\b|greenhouse gas|\bno2\b|ozone|gas leaks?", "the gas you named", "measuring a gas needs a spectrometer built for its absorption lines; the catalog cameras are not, so check the chosen instrument against your gas"),
    (r"room temperature|temperature.controlled|keeps? [^.]{0,60}(?:warm|cool|cold)|heated|cooled", "keeping something at a set temperature", "no heater, cooler or thermal control is designed; the thermal check only estimates where the parts settle"),
    (r"inspects?\b|rendezvous|dock(?:s|ing)?\b|formation fl|space debris|approach(?:es)? (?:it|another|the target)", "flying close to another object", "relative navigation and the fuel for it are not modelled"),
    (r"constellation|swarm|fleet", "a constellation", "one satellite is designed; coverage and the number of satellites are not worked out"),
)


# words that name the launch, and the launch levels V4's structure check has for it
LAUNCHES = (
    (r"falcon|spacex|transporter|rideshare|ride share", "spacex"),
    (r"\biss\b|space station|nanoracks|airlock", "nanoracks"),
    (r"\bgevs\b|nasa launch|launch not (?:yet )?(?:chosen|known)", "gevs"),
)
LAUNCH_DEFAULT = "gevs"


def launch_of(text):
    """{"environment", "stated", "why"}: the launch levels to check the structure against."""
    lower = " " + re.sub(r"\s+", " ", text.lower()) + " "
    for pattern, environment in LAUNCHES:
        found = re.search(pattern, lower)
        if found:
            return {"environment": environment, "stated": True, "why": "from the words: " + found.group(0).strip()}
    return {"environment": LAUNCH_DEFAULT, "stated": False,
            "why": "no launch was named, so the general NASA levels (GEVS) are used, the usual choice before a launch is picked. ASSUMED."}


# nouns that stand for the payload in "a 2.5 W spectrometer" or "a 1.25 kg particle detector"
PAYLOAD_WORDS = r"payload|spectrometer|radiometer|radar|instrument|detector|telescope|sensor|imager|receiver|experiment"


def read(text):
    """{"answers": [...], "size_u", "prefs", "container", "limits", "not_used": [...], "wanted_kinds": [...]}"""
    lower = " " + re.sub(r"\s+", " ", text.lower()) + " "
    answers = []
    not_used = []
    prefs = {}
    limits = {}
    size_u = None
    container = None

    match = re.search(NUMBER + r"\s*u\b", lower)
    if match:
        size_u = float(match.group(1))
        if size_u == int(size_u):
            size_u = int(size_u)
        if size_u not in SIZES_BUILT:
            not_used.append({"what": "a %gU size" % size_u, "serious": True, "why": "the Builder has frames for 1U, 1.5U, 2U, 3U, 6U and 12U only, so it chose the size itself. The design below is not the size you asked for"})
            size_u = None
    for pattern, what, why in UNSUPPORTED:
        if re.search(pattern, lower):
            not_used.append({"what": what, "why": why, "serious": True})

    for pattern, what, why in NOT_MODELLED:
        if re.search(pattern, lower):
            not_used.append({"what": what, "why": why})

    match = re.search(NUMBER + r"\s*m\s+(?:resolution|pixels?|gsd)", lower)
    if match:
        answers.append({"qid": "imaging.gsd_m", "value": float(match.group(1)), "why": "you asked for " + match.group(0).strip()})

    from_station = re.search(r"\biss\b|space station", lower)
    inclined = re.search(r"(?:orbit at|inclination of|inclined at)\s+" + NUMBER + r"\s*(?:degrees?|deg\b|°)|" + NUMBER + r"\s*(?:degrees?|deg|°)\s*(?:inclination|inclined)", lower)
    two_heights = re.search(NUMBER + r"\s*(?:by|x|to)\s*" + NUMBER + r"\s*km", lower)
    match = re.search(NUMBER + r"\s*km\s+(?:orbit|altitude|sun)|(?:at|altitude of)\s+" + NUMBER + r"\s*km", lower)
    altitude = None
    if two_heights:
        altitude = (float(two_heights.group(1)) + float(two_heights.group(2))) / 2.0
        altitude_why = "you gave " + two_heights.group(0).strip() + " (the middle height is used: the Builder only has circular orbits)"
    elif match:
        altitude = float(match.group(1) or match.group(2))
        altitude_why = "you asked for " + match.group(0).strip()
    if inclined:
        answers.append({"qid": "orbit.choice", "value": "custom", "why": "you gave an inclination"})
        answers.append({"qid": "orbit.inclination_deg", "value": float(inclined.group(1) or inclined.group(2)), "why": "you asked for " + inclined.group(0).strip()})
        if altitude is not None:
            answers.append({"qid": "orbit.altitude_km", "value": altitude, "why": altitude_why})
    elif altitude is not None and not from_station:
        answers.append({"qid": "orbit.choice", "value": "sso", "why": "you gave an altitude (a sun-synchronous orbit is ASSUMED)"})
        answers.append({"qid": "orbit.altitude_km", "value": altitude, "why": altitude_why})

    match = re.search(NUMBER + r"\s*(?:-| )?(?:years?|yrs?)\b", lower)
    if match:
        answers.append({"qid": "mission.lifetime_years", "value": float(match.group(1)), "why": "you asked for " + match.group(0).strip()})

    match = re.search(NUMBER + r"\s*w\b[^.,]{0,40}?(?:" + PAYLOAD_WORDS + r")|payload[^.]{0,30}?" + NUMBER + r"\s*w\b", lower)
    if match:
        answers.append({"qid": "payload.power_w", "value": float(match.group(1) or match.group(2)), "why": "you gave the payload power"})
    match = re.search(NUMBER + r"\s*kg\s+(?:[a-z-]+\s+){0,2}(?:" + PAYLOAD_WORDS + r")|payload(?: of| weighing| under|,)?\s+" + NUMBER + r"\s*kg", lower)
    if match:
        answers.append({"qid": "payload.mass_kg", "value": float(match.group(1) or match.group(2)), "why": "you gave the payload mass"})
    match = re.search(r"(?:runs|is on|operates|operating|on for)\s+" + NUMBER + r"\s*%\s+of (?:the|each) (?:time|orbit)", lower)
    if match:
        answers.append({"qid": "payload.duty_pct", "value": float(match.group(1)), "why": "you said it " + match.group(0).strip()})
    arcseconds = re.search(NUMBER + r"\s*(?:arc ?seconds?|arcsec\b)|(a few|several) arc ?seconds", lower)
    arcminutes = re.search(NUMBER + r"\s*(?:arc ?minutes?|arcmin\b)|(a few|several) arc ?minutes", lower)
    if arcseconds or arcminutes:
        asked = arcseconds or arcminutes
        value = float(asked.group(1)) if asked.group(1) else 5.0
        if not arcseconds:
            value = value * 60.0
        answers.append({"qid": "astro.stability_arcsec", "value": value, "why": "you asked for " + asked.group(0).strip()})
        answers.append({"qid": "payload.pointing", "value": "inertial", "why": ("arcsecond" if arcseconds else "arcminute") + " pointing needs star-tracker class attitude control (ASSUMED)"})
    elif re.search(r"point(?:s|ing|ed)? at the sun|sun.pointing|looks at the sun", lower):
        answers.append({"qid": "payload.pointing", "value": "sun", "why": "you said it points at the Sun"})
    elif re.search(r"radar|radiometer|camera|imager|hyperspectral|multispectral|point(?:s|ing|ed)? at the (?:earth|ground)|nadir|looks down", lower):
        answers.append({"qid": "payload.pointing", "value": "nadir", "why": "the instrument looks at the Earth (ASSUMED from the words)"})
    if re.search(r"through (?:the )?eclipse|in eclipse|all the time|continuous", lower):
        answers.append({"qid": "payload.duty_pct", "value": 100.0, "why": "you said it runs through eclipse (always on)"})

    if re.search(r"cheap|low(?:est)? cost|low budget|inexpensive", lower):
        prefs["cost_performance"] = 0.0
        prefs["_why_cost"] = "you asked for the lowest cost"
    if re.search(r"high.resolution|sharpest|best image", lower):
        prefs["imaging"] = 1.0

    match = re.search(NUMBER + r"\s*[x×]\s*" + NUMBER + r"\s*[x×]\s*" + NUMBER + r"\s*(mm|cm)\b", lower)
    if not match and re.search(NUMBER + r"\s*[x×]\s*" + NUMBER + r"\s*[x×]\s*" + NUMBER, lower):
        not_used.append({"what": "a box size not in mm or cm", "serious": True, "why": "box sizes are read as A x B x C mm or cm only, so this was not read as a box. Give the three sizes in mm"})
    if match:
        scale = 10.0 if match.group(4) == "cm" else 1.0
        container = {"inner_mm": [scale * float(match.group(1)), scale * float(match.group(2)), scale * float(match.group(3))]}
        after = re.search(r"(?:mm|cm)\s+(?!with\b|under\b|and\b|that\b|for\b)([a-z ]{3,40}?)(?:,| with| under| and|\.|$)", lower[match.start():])
        before = re.search(r"((?:[a-z]+ ){1,3})$", lower[:match.start()])
        if after:
            container["name"] = after.group(1).strip().capitalize()
        elif before:
            words = [word for word in before.group(1).split() if word not in ("a", "an", "the", "in", "into", "inside", "of")]
            if words:
                container["name"] = " ".join(words).capitalize()
        if not container.get("name"):
            container["name"] = "Box"

    match = re.search(r"under\s+" + NUMBER + r"\s*kg", lower)
    if match:
        limits["max_mass_kg"] = float(match.group(1))
    match = re.search(NUMBER + r"\s*mm\s+between", lower)
    if match:
        limits["min_clearance_mm"] = float(match.group(1))

    match = re.search(r"pointing[^.]*?" + NUMBER + r"\s*(?:degrees?|deg|°)", lower)
    imaging = re.search(r"camera|imag|picture|photo|hyperspectral|multispectral|telescope", lower) is not None
    if match and not imaging and float(match.group(1)) < 1.0:
        # not an imaging mission: a stated accuracy under one degree asks for the fine class of attitude control
        answers[:] = [answer for answer in answers if answer["qid"] != "payload.pointing"]
        answers.append({"qid": "payload.pointing", "value": "inertial", "why": "you asked for pointing within " + match.group(1) + " degrees, which needs star-tracker class attitude control (ASSUMED)"})
        not_used.append({"what": "the exact figure of " + match.group(1) + " degrees", "why": "the Builder has one fine-pointing class (0.1 degrees, ASSUMED). Check the chosen attitude unit's published accuracy against your figure."})
    elif match:
        not_used.append({"what": "pointing better than " + match.group(1) + " degrees", "why": "the Builder derives the pointing need from the image resolution; it has no field for a stated pointing accuracy on an imaging mission. The attitude hardware's published accuracy is still shown."})
    match = re.search(r"within\s+" + NUMBER + r"\s*minutes?", lower)
    if match:
        not_used.append({"what": "alerts within " + match.group(1) + " minutes", "why": "no requirement field takes a delivery time; the daily downlink volume is checked instead."})

    for qid, value, pattern, what in KEYWORDS:
        found = re.search(pattern, lower)
        if found:
            answers.append({"qid": qid, "value": value, "why": "from the words: " + found.group(0).strip() + " (" + what + ")"})
    typed = [answer for answer in answers if answer["qid"] == "mission.type"]
    names_own = re.search(r"radar|instrument|payload", lower) and not re.search(r"picture|image|imaging|camera|photo|relay|radio|communicat", lower)
    # a radar is never a catalog camera, whatever it "images"; and a payload whose mass or power you state is your own
    is_radar = re.search(r"radar|\bsar\b|synthetic aperture", lower) is not None
    sized = any(answer["qid"] in ("payload.mass_kg", "payload.power_w") for answer in answers)
    sized_own = sized and re.search(r"payload|instrument", lower) and not re.search(r"camera|picture|photo|relay|radio|communicat", lower)
    if not typed and (names_own or is_radar or sized_own):
        answers.insert(0, {"qid": "mission.type", "value": "science", "why": "you named your own payload (taken as a science mission: ASSUMED)"})
    elif not typed and re.search(r"pictures?\b|photos?\b|photograph|camera|\bmaps?\b|\bmapping|resolution|\bpixels?\b", lower):
        # every satellite has a radio, so radio words beside a camera do not make it a communications mission
        seen = re.search(r"pictures?\b|photos?\b|photograph|camera|\bmaps?\b|\bmapping|resolution|\bpixels?\b", lower).group(0)
        answers.insert(0, {"qid": "mission.type", "value": "earth_observation", "why": "from the words: " + seen + " (taking pictures of the Earth)"})
    elif not typed and re.search(r"thruster|propulsion", lower) and not re.search(r"imag|radio|relay|communicat", lower):
        answers.insert(0, {"qid": "mission.type", "value": "tech_demo", "why": "the thruster is what the satellite is for (taken as a technology demonstration: ASSUMED)"})

    wanted_kinds = []
    kinds = (("gnss", r"gnss|gps"), ("radio", r"\bradio\b|transceiver"), ("obc", r"flight computer|on-board computer|obc\b"), ("battery", r"batter"),
             ("camera", r"camera"), ("reaction_wheel", r"reaction wheels?"), ("star_tracker", r"star tracker"), ("eps", r"power (?:unit|system)|\beps\b"))
    for kind, pattern in kinds:
        found = re.search(r"(?:(two|three|four|2|3|4)\s+)?(?:" + pattern + ")", lower)
        if found:
            count_word = found.group(1)
            count = {"two": 2, "three": 3, "four": 4}.get(count_word, int(count_word) if count_word and count_word.isdigit() else 1)
            wanted_kinds.append({"kind": kind, "qty": count})
    return {"answers": answers, "size_u": size_u, "prefs": prefs, "container": container, "limits": limits, "not_used": not_used, "wanted_kinds": wanted_kinds, "launch": launch_of(text)}


def apply(design, findings):
    """Store the findings as answers (source "statement"). Returns the ones the Builder accepted. A field V3's intake
    already read from the sentence keeps its value; a value the Builder refuses is added to findings["not_used"]."""
    from t2s.builder import questions
    accepted = []
    set_here = set()
    for finding in findings["answers"]:
        qid = finding["qid"]
        question = questions.BY_ID.get(qid)
        if question is None:
            continue
        existing = (design.get("answers") or {}).get(qid) or {}
        value = finding["value"]
        if isinstance(value, list):
            current = existing.get("value") if existing.get("source") == "statement" else None
            value = sorted(set(list(current or []) + value))
        elif qid in set_here or (existing.get("source") == "statement" and qid != "mission.type"):
            continue
        elif existing.get("source") == "statement":
            continue
        if not question.when(design.get("requirements", {})):
            continue
        try:
            questions.answer(design, qid, value, source="statement")
        except ValueError as error:
            findings["not_used"].append({"what": "%s (%s)" % (finding.get("why") or qid, finding["value"]), "serious": True, "why": "the Builder does not accept this value: " + str(error) + ". The design below uses a default instead"})
            continue
        set_here.add(qid)
        finding = dict(finding)
        finding["value"] = value
        accepted.append(finding)
    return accepted
