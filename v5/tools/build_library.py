"""Copies Daniel's parts library (branch dadmehr_real_parts_database, folder satellite_parts) into v5/library.
    python v5/tools/build_library.py <path to satellite_parts>
Writes v5/library/library.json (one record per part, without the mesh lists) and v5/library/stl/<part id>.stl (the packing envelope).
"""
import os
import sys
import glob
import json
import shutil

source_folder = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
library_folder = os.path.join(here, "..", "library")
stl_folder = os.path.join(library_folder, "stl")
os.makedirs(stl_folder, exist_ok=True)
records = []
copied = 0
for part_json_path in sorted(glob.glob(os.path.join(source_folder, "*", "*", "part.json"))):
    part = json.load(open(part_json_path, encoding="utf-8"))
    part_folder = os.path.dirname(part_json_path)
    geometry = part.get("geometry") or {}
    part["geometry"] = {"measured_bbox_mm": geometry.get("measured_bbox_mm"), "mesh_volume_mm3": geometry.get("mesh_volume_mm3"), "watertight": geometry.get("watertight"), "render_kind": geometry.get("render_kind")}
    part.pop("files", None)
    part.pop("reference_images", None)
    part.pop("image", None)
    part["has_photo"] = os.path.exists(os.path.join(part_folder, "reference_photo.jpg"))
    part["has_datasheet_page"] = len(glob.glob(os.path.join(part_folder, "datasheet*_page1.png"))) > 0
    stl_path = os.path.join(part_folder, "part.stl")
    part["has_stl"] = os.path.exists(stl_path)
    if part["has_stl"]:
        shutil.copy(stl_path, os.path.join(stl_folder, part["id"] + ".stl"))
        copied = copied + 1
    records.append(part)
json.dump(records, open(os.path.join(library_folder, "library.json"), "w", encoding="utf-8"), indent=0)
print(str(len(records)) + " parts, " + str(copied) + " STL files")
