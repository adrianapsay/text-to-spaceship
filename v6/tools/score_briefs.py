"""Runs the mission sentence of each benchmark brief (benchmarks/briefs) through V6's reader and part picker, and
compares the result with what the brief's writer chose by hand. No layout is packed, so this takes seconds per brief.
    python v6/tools/score_briefs.py <output folder>
Writes <output>/briefs_score.json and prints a table. Run from backend/ with the V6 environment.

What it measures: given only the sentence, does V6 arrive at the size and the kinds of parts a person chose?
What it does not measure: whether either choice would fly. The briefs are the team's own, not flown satellites.
"""
import os
import sys
import json
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))


def score_brief(brief):
    from t2s.builder import catalog
    from t2s_v6 import design
    row = {"id": brief["id"], "sentence": brief["mission_summary"], "brief_size": brief.get("form_factor"), "expected_feasible": (brief.get("expected") or {}).get("feasible")}
    if not brief.get("form_factor") or not str(brief["form_factor"]).upper().endswith("U"):
        row["skipped"] = "a box brief: the box is given as numbers, not in the sentence"
        return row
    brief_size = float(str(brief["form_factor"]).upper().replace("U", ""))
    design_record, found, analysis, fix_log = design.fix_loop_with_size(brief["mission_summary"], None, dict(brief.get("preferences") or {}))
    row["v6_size"] = "%gU" % analysis["size_u"]
    row["size_matches"] = analysis["size_u"] == brief_size
    brief_kinds = {}
    brief_ids = set()
    custom_parts = 0
    for part in brief["required_parts"]:
        entry = catalog.by_id(part.get("catalog_id") or "")
        if entry is None:
            custom_parts += 1
            continue
        brief_ids.add(entry["id"])
        brief_kinds[entry["category"]] = brief_kinds.get(entry["category"], 0) + 1
    v6_rows = design.part_rows(analysis)
    v6_kinds = set(part["category"] for part in v6_rows if not part.get("missing"))
    v6_ids = set(part["id"] for part in v6_rows if not part.get("missing"))
    row["brief_kinds"] = sorted(brief_kinds)
    row["kinds_also_in_v6"] = sorted(kind for kind in brief_kinds if kind in v6_kinds)
    row["kinds_missing_in_v6"] = sorted(kind for kind in brief_kinds if kind not in v6_kinds)
    row["same_parts"] = len(brief_ids & v6_ids)
    row["brief_parts"] = len(brief_ids)
    row["brief_custom_parts"] = custom_parts
    row["v6_parts"] = len(v6_ids)
    bad, unknown = design.count_bad(analysis)[0], None
    row["v6_failing_checks"] = bad
    row["v6_swaps"] = len([entry for entry in fix_log if entry.get("kept")])
    return row


def main():
    from t2s_v6 import library
    library.install()
    out_folder = sys.argv[1]
    rows = []
    for path in sorted(glob.glob(os.path.join(REPO, "benchmarks", "briefs", "*.json"))):
        brief = json.load(open(path, encoding="utf-8"))
        try:
            row = score_brief(brief)
        except Exception as error:
            row = {"id": brief["id"], "sentence": brief["mission_summary"], "error": type(error).__name__ + ": " + str(error)[:200]}
        rows.append(row)
        print(json.dumps(row)[:400], flush=True)
    os.makedirs(out_folder, exist_ok=True)
    json.dump(rows, open(os.path.join(out_folder, "briefs_score.json"), "w", encoding="utf-8"), indent=1)
    scored = [row for row in rows if "v6_size" in row]
    print("scored", len(scored), "of", len(rows))
    print("size matches", sum(1 for row in scored if row["size_matches"]))
    print("kinds covered", sum(len(row["kinds_also_in_v6"]) for row in scored), "of", sum(len(row["brief_kinds"]) for row in scored))
    print("same parts", sum(row["same_parts"] for row in scored), "of", sum(row["brief_parts"] for row in scored))


if __name__ == "__main__":
    main()
