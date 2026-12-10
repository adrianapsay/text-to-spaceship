"""Adds each design's Fusion 360 check (t2s_v6.fusion, saved in v6/data/designs/<name>/design.json) to the published
page data in v6/site/designs, without rebuilding the rest of the page, and writes v6/docs/FUSION-CHECKS.md.
    python v6/tools/add_fusion_to_page.py
Run from backend/ with the V6 environment. A check is added only when the checked layout is the one the page shows
(the same part boxes, to 0.1 mm); otherwise the design is listed in the doc as not matching and its page is left alone.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_page_data as B  # noqa: E402

SITE = os.path.abspath(os.path.join(HERE, "..", "site", "designs"))
DOC = os.path.abspath(os.path.join(HERE, "..", "docs", "FUSION-CHECKS.md"))
SUMMARY_KEY = {"estimate_concern": "concern"}


def boxes_of(design):
    placements = ((design.get("variant") or {}).get("variant") or {}).get("placements") or []
    return sorted([round(v, 1) for v in p["world_min_mm"] + p["world_max_mm"]] for p in placements)


def same_layout(design, entry):
    published = sorted(box[:6] for box in ((entry.get("thumb") or {}).get("boxes") or []))
    return bool(published) and published == boxes_of(design)


def patch(data, design):
    """Put the Fusion item in the Build stage of one design's page data; returns the changed summary."""
    build = [stage for stage in data["stages"] if stage["key"] == "build"][0]
    old = [item for item in build["items"] if item["key"] in ("assemble:fusion", "fusion:check")]
    item = B.fusion_item(design, old[0].get("group") if old else "Assemble")
    build["items"] = [it for it in build["items"] if it["key"] not in ("assemble:fusion", "fusion:check")] + [item]
    status, counts, lead = B.stage_line(build["items"])
    cost = [it for it in build["items"] if it["key"] == "budget.cost"]
    if cost and B.RANK[status] <= B.RANK["pass"]:
        lead = cost[0]["sentence"]
    build.update(status=status, counts=counts, lead=lead)
    summary = data["summary"]
    for it, step in [(o, -1) for o in old] + [(item, 1)]:
        key = SUMMARY_KEY.get(it["status"], it["status"])
        if key in summary:
            summary[key] += step
    data["fusion"] = {k: v for k, v in design["fusion"].items() if k != "folder"}
    return summary


def pct(x):
    return "" if x is None else "%.5f %%" % (100.0 * x)


def main():
    index_path = os.path.join(SITE, "index.json")
    index = json.load(open(index_path, encoding="utf-8"))
    rows = []
    for entry in index:
        name = entry["name"]
        path = os.path.join(B.DESIGNS_FOLDER, name, "design.json")
        design = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        chk = design.get("fusion")
        if not chk:
            rows.append((name, entry, None, None))
            continue
        match = same_layout(design, entry)
        if match:
            page_path = os.path.join(SITE, name + ".json")
            data = json.load(open(page_path, encoding="utf-8"))
            entry["summary"] = patch(data, design)
            json.dump(data, open(page_path, "w", encoding="utf-8"), separators=(",", ":"), default=str)
        rows.append((name, entry, chk, match))
        print(name, chk["verdict"], "page updated" if match else "layout differs from the page: not added")
    json.dump(index, open(index_path, "w", encoding="utf-8"), indent=1)
    write_doc(rows)


def write_doc(rows):
    checked = [r for r in rows if r[2]]
    passed = [r for r in checked if r[2]["verdict"] == "PASS"]
    version = checked[0][2].get("fusion_version") if checked else ""
    lines = ["# V6 designs checked in Autodesk Fusion 360", "",
             "Each design on the page was made again from its sentence (`python -m t2s_v6.design \"<sentence>\"`, default "
             "settings) and its layout checked in Fusion 360 %s through Fusion's MCP server (`python -m t2s_v6.fusion check "
             "<name>`). Fusion turns every placed part into a solid, measures it, and runs its own interference analysis and "
             "minimum distances; the app compares those with its own values (volume 0.2 %%, centre of mass 0.05 mm, inertia "
             "1 %%, overlap 0.01 mm^3, clearance 0.05 mm)." % version, "",
             "**%d of %d layouts pass.**" % (len(passed), len(checked)), "",
             "What a pass shows: the app's volumes, centres of mass, inertias and part positions agree with Fusion, no parts "
             "overlap, and the clearances are real. What it does not: the mass itself (Fusion is given the app's mass per part), "
             "that the meshes match the real hardware, or structure and heat (Fusion's simulations cannot be set up from a "
             "script). Concept level, never flight-qualified.", "",
             "\"On the page\": *added* means the rerun packed exactly the layout the page shows (every part box the same to "
             "0.1 mm), so the page now carries the check. *Rerun layout differs* means the packer, which works to a time "
             "limit, found another arrangement of the same parts on the machine that ran the check; that arrangement passed "
             "in Fusion, but the published one was not checked and its page is left as it was.", "",
             "| Design | Fusion | Parts agree | Worst volume off | Worst centre of mass off | Worst inertia off | Overlapping part pairs | Closest parts (Fusion / app) | On the page |",
             "|---|---|---|---|---|---|---|---|---|"]
    for name, entry, chk, match in rows:
        if not chk:
            why = "no layout (the request was refused)" if not (entry.get("summary") or {}).get("layout_checks") else "not checked"
            lines.append("| %s | — | | | | | | | %s |" % (name, why))
            continue
        s, w, i, c = chk["solids"], chk.get("worst") or {}, chk["interference"], chk.get("clearance") or {}
        close = "%s / %s mm" % ("n/a" if c.get("fusion_min_mm") is None else "%.3f" % c["fusion_min_mm"],
                                "n/a" if c.get("app_min_mm") is None else "%.3f" % c["app_min_mm"])
        lines.append("| %s | **%s** | %d of %d | %s | %s | %s | %s | %s | %s |" % (
            name, chk["verdict"], s["agree"], s["total"], pct(w.get("volume_rel")),
            "" if w.get("com_mm") is None else "%.6f mm" % w["com_mm"], pct(w.get("inertia_rel")),
            i.get("part_pairs", "n/a"), close, "added" if match else "rerun layout differs, not added"))
    problems = [(name, p) for name, _, chk, _ in rows if chk for p in chk["problems"]]
    if problems:
        lines += ["", "## Problems", ""] + ["- %s: %s" % (n, p) for n, p in problems]
    lines += ["", "Checked %s. The Fusion files (.f3d, STEP, pictures) stay on the machine that ran the check, in "
              "`v6/data/designs/<name>/fusion/package/`." % (max(r[2]["checked_at"] for r in checked)[:10] if checked else "")]
    open(DOC, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    print("wrote", DOC)


if __name__ == "__main__":
    main()
