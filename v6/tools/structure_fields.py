"""Solve the whole-satellite vibration model of a saved design again and keep the fields behind its numbers:
the mode shapes, the stress in every element of the frame and mounts, and how each part moves.

    python v6/tools/structure_fields.py <V4 data folder> <design name> [...]

The V4 structure check stores only its summary numbers. This runs the same V3 solver on the same layout and the same
bracket shapes, and writes v6/data/designs/<name>/fields.npz for the page to draw. Nothing in the result changes.
"""
import os
import sys
import json
import time
from pathlib import Path

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DESIGNS_FOLDER = os.path.abspath(os.path.join(HERE, "..", "data", "designs"))
MODES_KEPT = 6


def solve_fields(data_folder, name):
    from t2s.gd import frame_eval
    from t2s.gd import environment
    from t2s.gd.layouts import run_frame_check
    from t2s_v4.engine import structure
    from t2s_v6 import library
    library.install()       # the same rules the saved check ran under (the stack, its ribs)
    design = json.load(open(os.path.join(DESIGNS_FOLDER, name, "design.json"), encoding="utf-8"))
    saved = design.get("structure") or {}
    if not saved.get("whole_satellite"):
        return "no structure check to redo"
    run_root = Path(data_folder) / "runs" / saved["run_id"]
    variant_id = saved["variant_id"]
    environment_id = saved["environment"]
    snapshot, names = structure.snapshot(run_root, variant_id, environment_id)
    bracket_folder = run_root / "variants" / variant_id / ("structure-" + environment_id)
    meshes = {}
    materials = {}
    progress_file = bracket_folder / "progress.json"
    if progress_file.is_file():
        designed = json.loads(progress_file.read_text(encoding="utf-8")).get("designs") or {}
        for part_id, bracket in designed.items():
            mesh_file = bracket.get("mesh_file")
            if mesh_file and (bracket_folder / mesh_file).is_file():
                meshes[part_id] = structure.read_mesh(bracket_folder / mesh_file)
                if bracket.get("material"):
                    materials[part_id] = bracket["material"]
    snapshot["bracket_meshes"] = meshes
    snapshot["bracket_materials"] = materials
    caught = {}
    frame_eval.FIELD_SINK = caught.update
    result = run_frame_check(snapshot, None, 2)
    frame_eval.FIELD_SINK = None
    if result.get("error") or not caught:
        return "the solver did not finish: " + str(result.get("error"))
    difference = abs(result["f1_hz"] - saved["whole_satellite"]["f1_hz"])
    if difference > 0.5:
        return "the first frequency differs from the saved check by %.2f Hz; fields not written" % difference
    kept = min(MODES_KEPT, len(caught["modes_hz"]))
    nodes_of_element = caught["element_nodes"]
    shapes = caught["mode_shapes"][:, :kept].reshape(-1, 3, kept)
    element_mode = shapes[nodes_of_element].mean(axis=1)
    static = caught["static_disp"].reshape(-1, 3, 3)
    element_static = static[nodes_of_element].mean(axis=1)
    spectrum = environment.get(environment_id).summary()
    out = {
        "element_lo": caught["element_lo"].astype(np.float32), "element_hi": caught["element_hi"].astype(np.float32),
        "group": caught["group"].astype(np.int8), "allow_yield": caught["allow_yield"].astype(np.float32),
        "vm_static": caught["vm_static"].astype(np.float32), "vm_random_limit": caught["vm_random_limit"].astype(np.float32),
        "vm_random_qual": caught["vm_random_qual"].astype(np.float32),
        "element_mode": element_mode.astype(np.float32), "element_static": element_static.astype(np.float32),
        "modes_hz": caught["modes_hz"], "eff_mass_frac": caught["eff_mass_frac"], "static_g": caught["static_g"],
        "part_ids": np.array([part["pid"] for part in caught["parts"]]),
        "part_com": np.array([part["com"] for part in caught["parts"]]).reshape(-1, 3),
        "part_mode_motion": np.array([part["mode_motion"][:, :kept] for part in caught["parts"]]).reshape(-1, 6, kept),
        "part_static_motion": np.array([part["static_motion"] for part in caught["parts"]]).reshape(-1, 6, 3),
        "spectrum_json": json.dumps({"random_limit": spectrum["random_limit"], "random_qual": spectrum["random_qual"]}),
        "f1_check": np.array([result["f1_hz"], saved["whole_satellite"]["f1_hz"]]),
    }
    np.savez_compressed(os.path.join(DESIGNS_FOLDER, name, "fields.npz"), **out)
    return "%d elements, %d modes kept, first frequency %.1f Hz (saved check %.1f Hz)" % (len(out["group"]), kept, result["f1_hz"], saved["whole_satellite"]["f1_hz"])


def main():
    data_folder = sys.argv[1]
    for name in sys.argv[2:]:
        started = time.time()
        print(name + ": " + solve_fields(data_folder, name) + " in %.0f s" % (time.time() - started), flush=True)


if __name__ == "__main__":
    main()
