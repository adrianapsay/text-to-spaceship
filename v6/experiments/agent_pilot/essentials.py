"""What a part list must hold to be a satellite at all, counted from its slots. The app's checks do not count this."""

ESSENTIALS = {
    "computer": ["obc"],
    "power board": ["eps"],
    "battery": ["battery"],
    "solar panels": ["solar"],
    "radio": ["radio_ttc", "radio_data"],
    "antenna": ["antenna_ttc", "antenna_data"],
    "attitude control": ["adcs", "wheels", "magnetorquer"],
}


def missing(parts):
    slots = set(part.get("slot") for part in parts)
    names = []
    for name in ESSENTIALS:
        found = False
        for slot in ESSENTIALS[name]:
            if slot in slots:
                found = True
        if not found:
            names.append(name)
    return names
