"""One round of designer B's loop, for a model that drives the tools from a command line: read the sentence (first
call only), apply the model's changes to the part list, run the app's checks on it, and print what fails.
    python step.py <session folder> "<sentence>" '<json list of changes>' "<the reason, in the model's words>"
A change is {"slot": ..., "catalog_id": ..., "qty": 1} to set a slot, or {"slot": ..., "remove": true}.
Every tool call and answer goes to <session folder>/transcript.jsonl; every round's part list and reason to rounds.jsonl.
The model only chooses the changes. All reading, checking and scoring is the app's fixed code.
"""
import json
import os
import sys
import time


def call(folder, name, arguments):
    from t2s_v4 import service
    started = time.time()
    answer = service.call(name, arguments, via="mcp", reason="agent pilot, designer B")
    with open(os.path.join(folder, "transcript.jsonl"), "a") as log:
        log.write(json.dumps({"tool": name, "arguments": arguments, "seconds": round(time.time() - started, 2), "answer": answer}, default=str) + "\n")
    return answer


def main():
    folder = sys.argv[1]
    sentence = sys.argv[2]
    changes = json.loads(sys.argv[3]) if len(sys.argv) > 3 else []
    reason = sys.argv[4] if len(sys.argv) > 4 else ""
    os.makedirs(folder, exist_ok=True)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "tools"))
    import score_flown
    from t2s_v6 import library
    library.install()
    brief_path = os.path.join(folder, "brief.json")
    if not os.path.exists(brief_path):
        read = call(folder, "read_sentence", {"sentence": sentence})
        json.dump(read["brief"], open(brief_path, "w"), indent=1)
        print("READ:", json.dumps(read["found"])[:700])
        print("NOT USED:", json.dumps(read["not_used"])[:300])
        for part in read["parts"]:
            print("DRAFT %-13s %-45s x%d  %s" % (part["slot"], part["catalog_id"], part["qty"], part["why"][:150]))
        print("DRAFT FAILS:", read["failing_checks"])
    brief = json.load(open(brief_path))
    parts = brief["required_parts"]
    for change in changes:
        parts = [part for part in parts if (part.get("slot") or part.get("subsystem")) != change["slot"]]
        if not change.get("remove"):
            subsystem = change.get("subsystem")
            parts.append({"catalog_id": change["catalog_id"], "qty": change.get("qty", 1), "slot": change["slot"], **({"subsystem": subsystem} if subsystem else {})})
    brief["required_parts"] = parts
    # check_design refuses a list with a part that has no published size, and start_design packs for minutes, so the
    # quick check here is the function start_design itself runs on a designer's parts, with nothing packed
    started = time.time()
    nothing_flew = {"id": "x", "name": "x", "sentence": sentence, "source": None, "inclination_deg": 0.0, "attitude": None, "propulsion": None, "solar_deployable": None, "size_u": None}
    try:
        ours = score_flown.score_one(nothing_flew, parts)["v6"]
    except Exception as error:
        ours = {"error": repr(error), "failing_checks": ["the checks could not take this list: " + repr(error)]}
    lines = ours["failing_checks"]
    figures = {name: ours.get(name) for name in ("size_u", "mass_kg", "load_avg_w", "solar_orbit_avg_w", "battery_wh", "attitude", "life_years_builder", "payload")}
    with open(os.path.join(folder, "transcript.jsonl"), "a") as log:
        log.write(json.dumps({"tool": "check of the part list (the function start_design runs, nothing packed)", "arguments": {"required_parts": parts}, "seconds": round(time.time() - started, 2), "answer": ours}, default=str) + "\n")
    with open(os.path.join(folder, "rounds.jsonl"), "a") as log:
        log.write(json.dumps({"changes": changes, "reason": reason, "failing": lines, "figures": figures, "parts": parts}, default=str) + "\n")
    print("CHECK: %d checks fail." % len(lines), json.dumps(figures, default=str))
    for line in lines:
        print("   FAIL", line[:330])
    if os.environ.get("KEEP", "1") == "1":
        json.dump(brief, open(brief_path, "w"), indent=1)
        json.dump({"required_parts": [{"catalog_id": part["catalog_id"], "qty": part["qty"], "slot": part.get("slot") or part.get("subsystem")} for part in parts]}, open(os.path.join(folder, "parts.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
