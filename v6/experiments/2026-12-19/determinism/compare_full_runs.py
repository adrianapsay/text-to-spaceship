"""Compares two full designs of each flown-mission sentence (flown-sXX and flownb-sXX, made under different hash
seeds): parts, winning layout, placements, and the structure check's numbers.
    python v6/experiments/2026-12-19/determinism/compare_full_runs.py
"""
import csv
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))


def signature(path):
    if not os.path.exists(path):
        return None
    design = json.load(open(path, encoding="utf-8"))
    compare_rows = (design.get("compare") or {}).get("rows") or []
    winner = compare_rows[0] if compare_rows else {}
    placements = ((design.get("variant") or {}).get("variant") or {}).get("placements") or []
    structure = design.get("structure") or {}
    whole = structure.get("whole_satellite") or {}
    parts = sorted((part["slot"], part["id"], part["qty"]) for part in design.get("parts", []))
    return {
        "parts": hashlib.md5(json.dumps(parts).encode()).hexdigest()[:8],
        "winner": winner.get("variant_id"),
        "certified": winner.get("certified"),
        "fill_pct": winner.get("fill_pct"),
        "placements": hashlib.md5(json.dumps(placements, sort_keys=True, default=str).encode()).hexdigest()[:8],
        "f1_hz": whole.get("f1_hz"),
        "brackets_passed": sum(1 for bracket in (structure.get("brackets") or []) if bracket.get("passed")),
    }


rows = []
for number in range(1, 22):
    sentence_id = "s%02d" % number
    first = signature(os.path.join(V6, "data", "designs", "flown-" + sentence_id, "design.json"))
    second = signature(os.path.join(V6, "data", "designs", "flownb-" + sentence_id, "design.json"))
    if first is None or second is None:
        continue
    row = {"sentence_id": sentence_id}
    for field in first:
        row[field + "_run1"] = first[field]
        row[field + "_run2"] = second[field]
    row["parts_same"] = first["parts"] == second["parts"]
    row["layout_same"] = first["winner"] == second["winner"] and first["placements"] == second["placements"]
    row["f1_same_to_0.1_hz"] = None if first["f1_hz"] is None or second["f1_hz"] is None else abs(first["f1_hz"] - second["f1_hz"]) < 0.1
    row["f1_difference_hz"] = None if first["f1_hz"] is None or second["f1_hz"] is None else round(second["f1_hz"] - first["f1_hz"], 4)
    rows.append(row)
writer = csv.DictWriter(open(os.path.join(HERE, "full_runs.csv"), "w", newline="", encoding="utf-8"), fieldnames=list(rows[0].keys()))
writer.writeheader()
writer.writerows(rows)
print("compared", len(rows))
print("same parts", sum(1 for row in rows if row["parts_same"]), "same layout", sum(1 for row in rows if row["layout_same"]), "same first frequency", sum(1 for row in rows if row["f1_same_to_0.1_hz"]))
for row in rows:
    if not (row["parts_same"] and row["layout_same"] and row["f1_same_to_0.1_hz"]):
        print("DIFFERS", row)
