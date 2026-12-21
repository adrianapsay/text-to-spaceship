"""Scores every part list under runs/<designer>/<sentence id>/parts.json against what flew, as three_designers/score.py
does, plus the count of essentials a list leaves out. NOT the registered experiment: designers B and C here were one
model that had seen the flown data. Needs ../three_designers/key.json and the reference files.
    cd backend && python ../v6/experiments/agent_pilot_flown/score.py
"""
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(V6, "tools"))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "agent_pilot"))


def main():
    import essentials
    import score_flown
    from t2s_v6 import library
    library.install()
    key = json.load(open(os.path.join(os.path.dirname(HERE), "three_designers", "key.json")))
    flown_by_id = {}
    for name in ("flown.json", "flown_set2.json"):
        for flown in json.load(open(os.path.join(V6, "reference", name), encoding="utf-8")):
            flown_by_id[flown["id"]] = flown
    rows = []
    everything = []
    for path in sorted(glob.glob(os.path.join(HERE, "runs", "*", "*", "parts.json"))):
        run = json.load(open(path))
        designer = path.split(os.sep)[-3]
        sentence_id = path.split(os.sep)[-2]
        nothing_flew = flown_by_id[key[sentence_id]["satellite"]]
        try:
            result = score_flown.score_one(nothing_flew, run["required_parts"])
        except Exception as error:      # a list the checks cannot take is a result, not a crash
            rows.append({"designer": designer, "sentence_id": sentence_id, "error": repr(error)})
            continue
        ours = result["v6"]
        rows.append({"designer": designer, "sentence_id": sentence_id, "set": key[sentence_id]["set"], "kinds_of_part": len(run["required_parts"]), "mass_flown_kg": nothing_flew.get("mass_kg"), "mass_ratio": result["compare"]["mass"], "load_ratio": result["compare"]["load"], "battery_ratio": result["compare"]["battery"], "solar_ratio": result["compare"]["solar"], "attitude_flown": nothing_flew.get("attitude"), "attitude_same": result["compare"]["attitude_same"], "propulsion_same": result["compare"]["propulsion_same"], "deployable_same": result["compare"]["deployable_same"], "size_u": ours["size_u"],
                     "mass_kg": ours["mass_kg"], "load_w": ours["load_avg_w"], "battery_wh": ours["battery_wh"], "solar_orbit_avg_w": ours["solar_orbit_avg_w"],
                     "attitude": ours["attitude"], "propulsion": ours["propulsion"], "deployable": ours["solar_deployable"],
                     "essentials_missing": len(essentials.missing(run["required_parts"])), "which_missing": ", ".join(essentials.missing(run["required_parts"])),
                     "failing_checks": len(ours["failing_checks"]), "which_fail": " | ".join(ours["failing_checks"]), "error": ""})
        everything.append({"designer": designer, "sentence_id": sentence_id, "result": result})
    fields = []
    for row in rows:
        for name in row:
            if name not in fields:
                fields.append(name)
    writer = csv.DictWriter(open(os.path.join(HERE, "scores.csv"), "w", newline=""), fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    json.dump(everything, open(os.path.join(HERE, "scores.json"), "w"), indent=1, default=str)
    print("scored", len(rows), "part lists")


if __name__ == "__main__":
    main()
