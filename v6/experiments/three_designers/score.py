"""Scores every part list under runs/<designer>/<sentence id>/run<n>/parts.json against what flew, with one set of
checks for all designers. No layout is packed. Writes scores.csv (one row per run) and scores.json (everything).
    cd backend && python ../v6/experiments/three_designers/score.py
Needs key.json and the two reference files, which the agents must never see.
"""
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(V6, "tools"))


def main():
    import score_flown
    from t2s_v6 import library
    library.install()
    key = json.load(open(os.path.join(HERE, "key.json")))
    flown_by_id = {}
    for name in ("flown.json", "flown_set2.json"):
        for flown in json.load(open(os.path.join(V6, "reference", name), encoding="utf-8")):
            flown_by_id[flown["id"]] = flown
    rows = []
    everything = []
    for path in sorted(glob.glob(os.path.join(HERE, "runs", "*", "*", "run*", "parts.json"))):
        run = json.load(open(path))
        flown = flown_by_id[key[run["sentence_id"]]["satellite"]]
        try:
            result = score_flown.score_one(flown, run["required_parts"])
        except Exception as error:      # a list the checks cannot take is a result, not a crash
            rows.append({"designer": run["designer"], "sentence_id": run["sentence_id"], "run": run["run"], "satellite": flown["id"], "set": key[run["sentence_id"]]["set"], "error": repr(error)})
            continue
        ours, compare = result["v6"], result["compare"]
        rows.append({"designer": run["designer"], "sentence_id": run["sentence_id"], "run": run["run"], "satellite": flown["id"], "set": key[run["sentence_id"]]["set"],
                     "kinds_of_part": len(run["required_parts"]), "size_u": ours["size_u"],
                     "mass_kg": ours["mass_kg"], "mass_flown_kg": flown.get("mass_kg"), "mass_ratio": compare["mass"],
                     "load_w": ours["load_avg_w"], "load_flown_w": flown.get("load_avg_w"), "load_ratio": compare["load"],
                     "battery_wh": ours["battery_wh"], "battery_flown_wh": flown.get("battery_wh"), "battery_ratio": compare["battery"],
                     "solar_ratio": compare["solar"], "attitude": ours["attitude"], "attitude_flown": flown.get("attitude"), "attitude_same": compare["attitude_same"],
                     "propulsion": ours["propulsion"], "propulsion_same": compare["propulsion_same"], "deployable_same": compare["deployable_same"],
                     "failing_checks": len(ours["failing_checks"]), "error": ""})
        everything.append({"designer": run["designer"], "sentence_id": run["sentence_id"], "run": run["run"], "result": result})
    fields = []
    for row in rows:
        for name in row:
            if name not in fields:
                fields.append(name)
    writer = csv.DictWriter(open(os.path.join(HERE, "scores.csv"), "w", newline=""), fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    json.dump(everything, open(os.path.join(HERE, "scores.json"), "w"), indent=1, default=str)
    print("scored", len(rows), "runs")


if __name__ == "__main__":
    main()
