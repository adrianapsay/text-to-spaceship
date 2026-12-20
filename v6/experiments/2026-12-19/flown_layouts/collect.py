"""Collects the full designs (layout and structure check) of the 21 flown-mission sentences into one table.
Run from the repository root after the designs named flown-s01 to flown-s21 exist in v6/data/designs:
    python v6/experiments/2026-12-19/flown_layouts/collect.py
"""
import csv
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
V6 = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
key = json.load(open(os.path.join(V6, "experiments", "three_designers", "key.json"), encoding="utf-8"))
rows = []
for sentence_id in sorted(key):
    path = os.path.join(V6, "data", "designs", "flown-" + sentence_id, "design.json")
    row = {"sentence_id": sentence_id, "satellite": key[sentence_id]["satellite"], "set": key[sentence_id]["set"], "finished": os.path.exists(path)}
    if not row["finished"]:
        rows.append(row)
        continue
    design = json.load(open(path, encoding="utf-8"))
    compare_rows = (design.get("compare") or {}).get("rows") or []
    winner = compare_rows[0] if compare_rows else {}
    structure = design.get("structure") or {}
    whole = structure.get("whole_satellite") or {}
    brackets = structure.get("brackets") or []
    bolts = structure.get("bolts") or []
    margins = [bolt["ms"] for bolt in bolts if bolt.get("ms") is not None]
    row["size_u"] = ((design.get("brief") or {}).get("frame") or {}).get("size_u")
    row["parts"] = sum(part.get("qty", 1) for part in design.get("parts", []))
    row["layout_found"] = bool(compare_rows)
    row["layouts_certified"] = sum(1 for compare_row in compare_rows if compare_row.get("certified"))
    row["layouts_tried"] = len(compare_rows)
    row["certified"] = winner.get("certified")
    row["checks_passed"] = winner.get("checks_passed")
    row["checks_total"] = winner.get("checks_total")
    row["fill_pct"] = winner.get("fill_pct")
    row["mass_kg"] = winner.get("mass_kg")
    row["com_offset_mm"] = winner.get("com_offset_mm")
    row["structure_status"] = structure.get("status")
    row["f1_hz"] = whole.get("f1_hz")
    row["f1_over_100"] = None if whole.get("f1_hz") is None else whole["f1_hz"] >= 100.0
    row["brackets"] = len(brackets)
    row["brackets_passed"] = sum(1 for bracket in brackets if bracket.get("passed"))
    row["lowest_bolt_margin"] = min(margins) if margins else None
    row["seconds"] = design.get("seconds")
    row["headline"] = (design.get("pipeline") or {}).get("headline")
    rows.append(row)
fields = []
for row in rows:
    for field in row:
        if field not in fields:
            fields.append(field)
writer = csv.DictWriter(open(os.path.join(HERE, "flown_layouts.csv"), "w", newline="", encoding="utf-8"), fieldnames=fields)
writer.writeheader()
writer.writerows(rows)
done = [row for row in rows if row["finished"]]
print("finished", len(done), "of", len(rows))
print("layout found", sum(1 for row in done if row["layout_found"]), "certified", sum(1 for row in done if row["certified"]))
print("structure done", sum(1 for row in done if row["structure_status"] == "done"), "first frequency over 100 Hz", sum(1 for row in done if row["f1_over_100"]))
for row in done:
    print(row["sentence_id"], str(row["satellite"]).ljust(13), row.get("size_u"), row["parts"], row["certified"], row["fill_pct"], None if row["f1_hz"] is None else round(row["f1_hz"]), "%s/%s" % (row["brackets_passed"], row["brackets"]), (row["headline"] or "")[:90])
