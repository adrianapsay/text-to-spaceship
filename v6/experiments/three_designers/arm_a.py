"""Arm A, the fixed picker: the app chooses the parts for every sentence. One run each (the app gives the same parts
on every run). Writes runs/A/<sentence id>/run1/parts.json in the format the agents also write.
    cd backend && python ../v6/experiments/three_designers/arm_a.py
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
        folder = os.path.join(HERE, "runs", "A", row["id"], "run1")
        os.makedirs(folder, exist_ok=True)
        json.dump({"sentence_id": row["id"], "designer": "A", "run": 1, "required_parts": parts}, open(os.path.join(folder, "parts.json"), "w"), indent=1)
        print(row["id"], len(parts), "kinds of part", flush=True)


if __name__ == "__main__":
    main()
