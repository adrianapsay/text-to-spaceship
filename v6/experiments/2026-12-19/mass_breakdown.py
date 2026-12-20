"""Where the mass of each fixed-picker design goes, by subsystem, next to the mass that flew.
    cd backend && python ../v6/experiments/2026-12-19/mass_breakdown.py
Writes mass_breakdown.csv beside this file.
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(HERE))
GROUP = {"payload": "payload", "structure": "structure", "eps": "power", "battery": "power", "solar": "power",
         "adcs": "attitude", "wheels": "attitude", "magnetorquer": "attitude", "star_tracker": "attitude", "sun_sensor": "attitude", "gnss": "attitude",
         "radio_ttc": "radio", "radio_data": "radio", "antenna_ttc": "radio", "antenna_data": "radio", "obc": "computer", "propulsion": "propulsion"}
GROUPS = ["payload", "structure", "power", "attitude", "radio", "computer", "propulsion", "other"]


def main():
    from t2s_v6 import design, library
    library.install()
    key = json.load(open(os.path.join(V6, "experiments", "three_designers", "key.json")))
    flown_by_id = {}
    for name in ("flown.json", "flown_set2.json"):
        for flown in json.load(open(os.path.join(V6, "reference", name), encoding="utf-8")):
            flown_by_id[flown["id"]] = flown
    rows = []
    for sentence in json.load(open(os.path.join(V6, "experiments", "three_designers", "sentences.json"))):
        flown = flown_by_id[key[sentence["id"]]["satellite"]]
        record, found, analysis, fix_log = design.fix_loop_with_size(sentence["sentence"], None, {})
        total = ((analysis.get("calcs") or {}).get("structure.mass") or {}).get("value")
        row = {"sentence_id": sentence["id"], "satellite": flown["id"], "name": flown["name"], "set": key[sentence["id"]]["set"], "size_u": analysis["size_u"],
               "mass_flown_kg": flown.get("mass_kg"), "mass_t2s_kg": total, "payload_is_placeholder": False}
        for group in GROUPS:
            row[group + "_kg"] = 0.0
        for part in design.part_rows(analysis):
            mass = (part.get("mass_kg") or 0.0) * part["qty"]
            row[GROUP.get(part["slot"], "other") + "_kg"] += mass
            if part["slot"] == "payload" and str(part["id"]).startswith("payload-block-"):
                row["payload_is_placeholder"] = True
        listed = sum(row[group + "_kg"] for group in GROUPS)
        row["other_kg"] += max(0.0, (total or listed) - listed)          # harness and anything the total adds beyond the listed parts
        rows.append(row)
        print(row["name"], round(total or 0, 2), {group: round(row[group + "_kg"], 2) for group in GROUPS}, flush=True)
    writer = csv.DictWriter(open(os.path.join(HERE, "mass_breakdown.csv"), "w", newline=""), fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
