"""The Fusion export package of a packed layout (V3 report/build.fusion_package, rebuilt from a V4 run folder).

What a person needs to recheck the layout in Autodesk Fusion: every part's mesh placed in world coordinates (mm) and
in its own frame with the 4 x 4 transform between them, the mounts (a designed bracket's solid, else its reserved box,
labelled), V4's own results to compare with (mass, centre of mass, minimum clearance, the certificate, the structure
check), the fit proof with its standard-library checker, and V3's draft import script. Prepared only: this app makes
no Fusion API call and nothing in the package has been checked in Fusion.
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import paths

paths.ensure_import_paths()

FORMAT = "t2s-fusion-package/1"
STATUS = "Prepared only: no Fusion API call has been made and nothing here has been checked in Fusion."
DEFERRED = [
    "Open Autodesk Fusion and run fusion_import_t2s.py (Utilities > Add-Ins > Scripts). It is a draft that has "
    "never been run: read it first. It loads parts_world/ and mounts/ as mesh bodies, one component per item.",
    "Convert the meshes to solid bodies and run Fusion's interference analysis; compare with assembly.json "
    "(minimum clearance, the certificate's pairs).",
    "Compare Fusion's physical properties (mass, centre of mass, inertia) with assembly.json, using the same masses.",
    "Report what differs to the team; returning a Fusion result to the app is not built yet.",
]


def _safe(s: str) -> str:
    return "".join(c if c.isalnum() or c in "-_." else "_" for c in s)[:80]


def _box_mesh(lo, hi) -> tuple[np.ndarray, np.ndarray]:
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
    f = np.array([[0, 2, 3], [0, 3, 1], [4, 5, 7], [4, 7, 6], [0, 1, 5], [0, 5, 4], [2, 6, 7], [2, 7, 3],
                  [0, 4, 6], [0, 6, 2], [1, 3, 7], [1, 7, 5]], np.int64)
    return v, f


def build(run_root: Path, variant_id: str, layout_name: str, structure: dict | None) -> tuple[bytes, dict]:
    """(zip bytes, summary) for one packed layout."""
    from t2s.collision.geom import to_world
    from t2s.core import formfactor
    from t2s.core.rotations import ROTATIONS_F
    from t2s.geometry.stl_io import stl_bytes
    from t2s.report.build import FUSION_SCRIPT

    from . import contract as C
    from .engine.parts import build_records
    root = Path(run_root)
    vdir = root / "variants" / variant_id
    variant = json.loads((vdir / "variant.json").read_text(encoding="utf-8"))
    ff = variant["form_factor"]
    if ff != "custom":
        formfactor.set_form_factor(ff)
    parts = [C.RunPart.model_validate(p) for p in json.loads((vdir / "parts.json").read_text(encoding="utf-8"))]
    by_id = {p.part_id: p for p in parts}
    stl = {p.part_id: (root / "parts" / f"{p.part_id}.stl").read_bytes() for p in parts if p.role == "packed"}
    recs = build_records(parts, stl)
    g = json.loads((vdir / "geometry.json").read_text(encoding="utf-8"))
    buf = io.BytesIO()
    items, mounts, files = [], [], []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        def put(name: str, data: bytes | str) -> None:
            z.writestr(name, data)
            files.append(name)
        for pid, o, t in g["poses"]:
            r, p = recs[pid], by_id[pid]
            t = np.asarray(t, float)
            base = _safe(pid)
            put(f"parts_world/{base}.stl", stl_bytes(to_world(r.v, int(o), t), r.f, f"t2s {p.name} world mm"))
            put(f"parts_canonical/{base}.stl", stl_bytes(r.v, r.f, f"t2s {p.name} canonical mm"))
            T = np.eye(4)
            T[:3, :3], T[:3, 3] = ROTATIONS_F[int(o)], t
            items.append({"id": pid, "name": p.name, "file_world": f"parts_world/{base}.stl",
                          "file_canonical": f"parts_canonical/{base}.stl", "canonical_to_world_4x4_mm": T.tolist(),
                          "orientation_index": int(o), "translation_mm": t.tolist(), "mass_kg": p.mass_kg,
                          "mass_source": getattr(p, "mass_source", None),
                          "shape": "maker's CAD" if p.shape == "cad" else "simplified box of the catalog size",
                          "stl_sha256": r.sha256})
        designed = {b["pid"]: b for b in (structure or {}).get("brackets") or [] if b.get("mesh_file")}
        sdir = vdir / f"structure-{(structure or {}).get('environment', 'gevs')}"
        for b in g["meta"].get("brackets") or []:
            pid = b["pid"]
            d = designed.get(pid)
            name = f"mount_{_safe(pid)}"
            if d is not None and (sdir / d["mesh_file"]).is_file():
                raw = (sdir / d["mesh_file"]).read_bytes()
                nv, nf = (int(x) for x in np.frombuffer(raw[:8], "<u4"))
                v = np.frombuffer(raw[8:8 + 12 * nv], "<f4").reshape(-1, 3).astype(float)
                f = np.frombuffer(raw[8 + 12 * nv:8 + 12 * nv + 12 * nf], "<u4").reshape(-1, 3).astype(np.int64)
                what = d.get("label") or "designed bracket"
            else:
                lo, hi = b["reserve"][:3], b["reserve"][3:]
                v, f = _box_mesh(lo, hi)
                what = "reserved box (the space kept for this part's mount), not a designed solid"
            put(f"mounts/{name}.stl", stl_bytes(v, f, f"t2s mount {pid}"))
            mounts.append({"id": f"mount:{pid}", "name": name, "for_part": pid, "file_world": f"mounts/{name}.stl",
                           "what": what, "mass_kg": b.get("mass_kg")})
        m = variant.get("metrics") or {}
        ws = (structure or {}).get("whole_satellite") or {}
        asm = {
            "format": FORMAT, "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
            "status": STATUS, "run_id": root.name, "variant_id": variant_id, "layout_name": layout_name,
            "form_factor": ff, "units": "mm",
            "frame": {"origin": f"{ff} envelope centre", "envelope_mm": g.get("envelope_bounds"),
                      "inner_mm": g.get("inner_mm")},
            "parts": items, "hardware": mounts,
            "app_results": {"certified": variant.get("certified"), "verdict": variant.get("verdict"),
                            **{k: m.get(k) for k in ("mass_kg", "com_mm", "min_clearance_mm", "min_clearance_pair",
                                                     "fill_pct")},
                            "first_natural_frequency_hz": ws.get("f1_hz"),
                            "structure_environment": (structure or {}).get("environment_name")},
            "deferred_tasks": DEFERRED,
        }
        put("assembly.json", json.dumps(asm, indent=1, default=float))
        put("fusion_import_t2s.py", FUSION_SCRIPT)
        for fn in ("certificate.json", "proof.md"):
            if (vdir / fn).is_file():
                put(fn, (vdir / fn).read_bytes())
        if (vdir / "certificate.json").is_file():          # the exact files the certificate names, by SHA-256
            for pid in stl:
                put(f"parts/{pid}.stl", stl[pid])
        checker = paths.REPO / "tools" / "check_certificate.py"
        if checker.is_file() and (vdir / "certificate.json").is_file():
            put("check_certificate.py", checker.read_bytes())
        boxes = [p["name"] for p in items if p["shape"] != "maker's CAD"]
        readme = [
            f"# Fusion export package: {layout_name}", "", f"**{STATUS}**", "",
            f"Run {root.name}, layout {variant_id}, {ff}. Units: millimetres; origin at the envelope centre.", "",
            "- `parts_world/`: every part placed in world coordinates. `parts_canonical/`: the same parts in their "
            "own frame; `canonical_to_world_4x4_mm` in `assembly.json` moves one to the other.",
            "- `mounts/`: each part's mount, a designed bracket's solid or else the reserved box the layout keeps "
            "for it (labelled in `assembly.json`).",
            "- `assembly.json`: transforms, masses and the app's own results to compare with.",
            "- `certificate.json`, `proof.md`, `check_certificate.py`: the fit proof; "
            "`python3 check_certificate.py certificate.json .` rechecks it from the original STLs in `parts/` "
            "(named by SHA-256) with the Python standard library alone." if (vdir / "certificate.json").is_file() else "- No fit proof: this layout is not "
            "certified.",
            "- `fusion_import_t2s.py`: a draft Fusion script that has never been run.", "",
        ]
        if boxes:
            readme += [f"Simplified boxes of the catalog size stand in for {len(boxes)} parts without the maker's "
                       "CAD: " + ", ".join(boxes) + ".", ""]
        readme += ["## To do in Fusion", "", *[f"{i + 1}. {x}" for i, x in enumerate(DEFERRED)], ""]
        put("README.md", "\n".join(readme))
    return buf.getvalue(), {"files": files, "parts": len(items), "mounts": len(mounts),
                            "designed_brackets": len(designed), "boxes": len(boxes)}
