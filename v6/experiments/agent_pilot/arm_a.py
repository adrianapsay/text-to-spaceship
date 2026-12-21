"""Designer A, the fixed picker, on the pilot sentences. Writes runs/A/<sentence id>/parts.json.
    cd backend && python ../v6/experiments/agent_pilot/arm_a.py
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    from t2s_v6 import design, library
    library.install()
    for row in json.load(open(os.path.join(HERE, "sentences.json"))):
        record, found, analysis, fix_log = design.fix_loop_with_size(row["sentence"], None, {})
        parts = [{"catalog_id": part["id"], "qty": part["qty"], "slot": part["slot"]} for part in design.part_rows(analysis)]
        folder = os.path.join(HERE, "runs", "A", row["id"])
        os.makedirs(folder, exist_ok=True)
        json.dump({"required_parts": parts}, open(os.path.join(folder, "parts.json"), "w"), indent=1)
        json.dump({"found": found, "fix_log": fix_log}, open(os.path.join(folder, "what_it_read.json"), "w"), indent=1, default=str)
        print(row["id"], len(parts), "kinds of part", flush=True)


if __name__ == "__main__":
    main()
