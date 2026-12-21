"""Scores every part list under runs/<designer>/<sentence id>/parts.json with the app's own checks. There is no flown
satellite behind these sentences, so nothing is compared with a real one: the score is what the checks say.
    cd backend && python ../v6/experiments/agent_pilot/score.py
A list with no payload gets the app's own payload for the sentence, the same for every designer.
"""
import csv
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(V6, "tools"))
sys.path.insert(0, HERE)


def main():
    import essentials
    import score_flown
    from t2s_v6 import library
    library.install()
    sentence_of = {}
    for row in json.load(open(os.path.join(HERE, "sentences.json"))):
        sentence_of[row["id"]] = row["sentence"]
    rows = []
    everything = []
    for path in sorted(glob.glob(os.path.join(HERE, "runs", "*", "*", "parts.json"))):
        run = json.load(open(path))
        designer = path.split(os.sep)[-3]
        sentence_id = path.split(os.sep)[-2]
        nothing_flew = {"id": sentence_id, "name": sentence_id, "sentence": sentence_of[sentence_id], "source": None, "inclination_deg": 0.0, "attitude": None, "propulsion": None, "solar_deployable": None, "size_u": None}
        try:
            result = score_flown.score_one(nothing_flew, run["required_parts"])
        except Exception as error:      # a list the checks cannot take is a result, not a crash
            rows.append({"designer": designer, "sentence_id": sentence_id, "error": repr(error)})
            continue
        ours = result["v6"]
        rows.append({"designer": designer, "sentence_id": sentence_id, "kinds_of_part": len(run["required_parts"]), "size_u": ours["size_u"],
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
