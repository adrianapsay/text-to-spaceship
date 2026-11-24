"""Reads the numbers and wishes a person states in the prompt, by fixed patterns (no language model).

V3's intake reads the mission type, a named region and a few imaging words. This adds the values people usually state:
size, ground resolution, altitude, lifetime, payload mass and power, a box size, a mass limit and a clearance, and
"as cheap as possible". Each finding says which words it came from. Anything stated that no requirement field takes
(a pointing accuracy, for example) is returned as "not used" so the page can say so instead of dropping it silently.
"""
import re

NUMBER = r"(\d+(?:\.\d+)?)"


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

    match = re.search(NUMBER + r"\s*m\s+(?:resolution|pixels?|gsd)", lower)
    if match:
        answers.append({"qid": "imaging.gsd_m", "value": float(match.group(1)), "why": "you asked for " + match.group(0).strip()})

    match = re.search(NUMBER + r"\s*km\s+(?:orbit|altitude)", lower)
    if match:
        answers.append({"qid": "orbit.choice", "value": "sso", "why": "you gave an altitude (a sun-synchronous orbit is ASSUMED)"})
        answers.append({"qid": "orbit.altitude_km", "value": float(match.group(1)), "why": "you asked for " + match.group(0).strip()})

    match = re.search(NUMBER + r"\s*(?:-| )?years?", lower)
    if match:
        answers.append({"qid": "mission.lifetime_years", "value": float(match.group(1)), "why": "you asked for " + match.group(0).strip()})

    match = re.search(NUMBER + r"\s*w\b[^.]*?payload", lower)
    if match:
        answers.append({"qid": "payload.power_w", "value": float(match.group(1)), "why": "you gave the payload power"})
    match = re.search(NUMBER + r"\s*kg\s+payload", lower)
    if match:
        answers.append({"qid": "payload.mass_kg", "value": float(match.group(1)), "why": "you gave the payload mass"})
    if re.search(r"through (?:the )?eclipse|in eclipse|all the time|continuous", lower):
        answers.append({"qid": "payload.duty_pct", "value": 100.0, "why": "you said it runs through eclipse (always on)"})

    if re.search(r"cheap|low(?:est)? cost|low budget|inexpensive", lower):
        prefs["cost_performance"] = 0.0
        prefs["_why_cost"] = "you asked for the lowest cost"
    if re.search(r"high.resolution|sharpest|best image", lower):
        prefs["imaging"] = 1.0

    match = re.search(NUMBER + r"\s*[x×]\s*" + NUMBER + r"\s*[x×]\s*" + NUMBER + r"\s*mm", lower)
    if match:
        container = {"inner_mm": [float(match.group(1)), float(match.group(2)), float(match.group(3))]}
        name = re.search(r"mm\s+([a-z ]{3,40}?)(?:,| with| under|\.|$)", lower[match.start():])
        if name:
            container["name"] = name.group(1).strip().capitalize()

    match = re.search(r"under\s+" + NUMBER + r"\s*kg", lower)
    if match:
        limits["max_mass_kg"] = float(match.group(1))
    match = re.search(NUMBER + r"\s*mm\s+between", lower)
    if match:
        limits["min_clearance_mm"] = float(match.group(1))

    match = re.search(r"pointing[^.]*?" + NUMBER + r"\s*(?:degrees?|deg|°)", lower)
    if match:
        not_used.append({"what": "pointing better than " + match.group(1) + " degrees", "why": "the Builder derives the pointing need from the image resolution; it has no field for a stated pointing accuracy on an imaging mission. The attitude hardware's published accuracy is still shown."})
    match = re.search(r"within\s+" + NUMBER + r"\s*minutes?", lower)
    if match:
        not_used.append({"what": "alerts within " + match.group(1) + " minutes", "why": "no requirement field takes a delivery time; the daily downlink volume is checked instead."})

    if re.search(r"radar|instrument|payload", lower) and not re.search(r"picture|image|camera|photo|relay|radio", lower):
        answers.insert(0, {"qid": "mission.type", "value": "science", "why": "you named your own payload (taken as a science mission: ASSUMED)"})

    wanted_kinds = []
    kinds = (("gnss", r"gnss|gps"), ("radio", r"\bradio\b|transceiver"), ("obc", r"flight computer|on-board computer|obc\b"), ("battery", r"batter"),
             ("camera", r"camera"), ("reaction_wheel", r"reaction wheels?"), ("star_tracker", r"star tracker"), ("eps", r"power (?:unit|system)|\beps\b"))
    for kind, pattern in kinds:
        found = re.search(r"(?:(two|three|four|2|3|4)\s+)?(?:" + pattern + ")", lower)
        if found:
            count_word = found.group(1)
            count = {"two": 2, "three": 3, "four": 4}.get(count_word, int(count_word) if count_word and count_word.isdigit() else 1)
            wanted_kinds.append({"kind": kind, "qty": count})
    return {"answers": answers, "size_u": size_u, "prefs": prefs, "container": container, "limits": limits, "not_used": not_used, "wanted_kinds": wanted_kinds}


def apply(design, findings):
    """Store the findings as answers (source "statement"). Returns the ones the Builder accepted."""
    from t2s.builder import questions
    accepted = []
    for finding in findings["answers"]:
        question = questions.BY_ID.get(finding["qid"])
        if question is None or not question.when(design.get("requirements", {})):
            continue
        try:
            questions.answer(design, finding["qid"], finding["value"], source="statement")
        except ValueError as error:
            finding = dict(finding)
            finding["rejected"] = str(error)
            continue
        accepted.append(finding)
    return accepted
