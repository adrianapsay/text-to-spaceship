"""Verify a V6 design in Autodesk Fusion 360, through Fusion's own MCP server.

    python -m t2s_v6.fusion status                 # is Fusion reachable?
    python -m t2s_v6.fusion check relay            # package -> Fusion -> comparison, no clicks
    python -m t2s_v6.fusion package relay          # only the package, to run the script by hand in Fusion
    python -m t2s_v6.fusion ingest relay <fusion_result.json>   # after running it by hand
    python -m t2s_v6.fusion open relay             # open the checked assembly (.f3d) in Fusion

What `check` does with a saved design (v6/data/designs/<name>/design.json):
1. V4 writes its Fusion export package of the design's layout (placed meshes, mounts, transforms, V4's results).
2. V6 adds what Fusion's numbers are compared with: each part's volume, centre of mass and inertia from V4's own part
   records, V4's minimum clearance, and the structure and thermal results (stored in the Fusion assembly). It adds the
   Fusion script (fusion_check_t2s/) and unzips everything into v6/data/designs/<name>/fusion/package/.
3. The script runs inside the user's running Fusion 360 through the Fusion MCP server (Preferences > General > API >
   Fusion MCP Server; default http://127.0.0.1:27182/mcp, or T2S_FUSION_MCP_URL). No dialog opens. It imports each
   part, converts it to a faceted solid (the mesh itself), measures it, runs Fusion's interference analysis, measures
   part-to-part distances, writes the app's data as attributes and saves .f3d, STEP and three pictures.
4. The script's fusion_result.json is compared with the app's values (t2s_v6.fusion_compare). The comparison is kept
   in fusion/fusion_check.json and in design.json under "fusion"; build_page_data.py shows it in the Build stage.

Fusion's verdict is about geometry: do Fusion's solids have the app's volumes, centres of mass and inertia, do any
two parts overlap, and are parts at least as far apart as the app says. Fusion does not solve the structure or the
thermal cases here (FUSION_SIMULATION_NOTE). Nothing is uploaded: every file stays on this computer.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

from t2s_v6.fusion_compare import compare
from t2s_v6.fusion_mcp import FusionMcp, FusionUnavailable, fusion_status

HERE = Path(__file__).resolve().parent
DESIGNS_FOLDER = HERE.parents[1] / "data" / "designs"
SCRIPT_NAME = "fusion_check_t2s"
SCRIPT_DIR = HERE / SCRIPT_NAME
PACKAGE_FORMAT = "t2s-v6-fusion-package/1"
SCRIPT_TIMEOUT_S = 1800.0
# constants of the Fusion script set for an unattended run (each line must appear exactly once in the script)
UNATTENDED = {"PACKAGE_DIR = None": None, "INTERACTIVE = True": "INTERACTIVE = False",
              "SEND_TO_APP = True": "SEND_TO_APP = False", "CLOSE_DOCUMENT = False": "CLOSE_DOCUMENT = True"}
STATUS = "Checked in Fusion 360 by the app through the Fusion MCP server: see fusion_check.json."
STEPS = [
    "Automatic: with Fusion 360 running and its MCP server on (Preferences > General > API), run "
    "`python -m t2s_v6.fusion check <design>`.",
    "By hand: in Fusion 360 open Utilities > Add-Ins > Scripts and Add-Ins, add the folder fusion_check_t2s/ of this "
    "package with +, select it and click Run. It writes fusion_result.json next to assembly.json.",
    "Then run `python -m t2s_v6.fusion ingest <design> <path to fusion_result.json>` to compare it with the app.",
]
FUSION_SIMULATION_NOTE = (
    "Fusion 360's own modal and thermal solvers are not run: its Simulation API solves only linear static stress from "
    "a script, has no thermal loads and cannot read results back, and a document's first study must be made in the "
    "Fusion UI. The structure and thermal numbers stored in the Fusion assembly are the app's (V4's whole-satellite "
    "check, V6's thermal estimate). To solve them in Fusion, open the .f3d, Simulation > New Study, and solve there.")
FILE_KINDS = {".f3d": "fusion_archive", ".step": "step", ".png": "image", ".json": "json", ".md": "markdown"}
# characters Fusion refuses in a component name
UNSAFE_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
OPEN_SCRIPT = '''import adsk.core


def run(_context: str):
    app = adsk.core.Application.get()
    im = app.importManager
    doc = im.importToNewDocument(im.createFusionArchiveImportOptions(PATH))
    if doc is not None:
        doc.name = NAME
    print("opened", doc.name if doc else None)
'''


# ================================================================================================ saved design
def design_path(name: str) -> Path:
    return DESIGNS_FOLDER / name / "design.json"


def load_design(name: str) -> dict:
    p = design_path(name)
    if not p.is_file():
        raise FileNotFoundError(f"no saved design {name!r} ({p}); run python -m t2s_v6.design first")
    return json.loads(p.read_text(encoding="utf-8"))


def save_design(out: dict) -> None:
    p = design_path(out["name"])
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    tmp.replace(p)


def best_variant(out: dict) -> str | None:
    """The layout the design kept (the one its page shows)."""
    v = ((out.get("variant") or {}).get("variant") or {}).get("variant_id")
    if v:
        return v
    v = (out.get("run") or {}).get("best_variant_id")
    if v:
        return v
    rows = (out.get("compare") or {}).get("rows") or []
    return rows[0]["variant_id"] if rows else None


def fusion_dir(name: str) -> Path:
    return DESIGNS_FOLDER / name / "fusion"


def package_dir(name: str) -> Path:
    return fusion_dir(name) / "package"


def check_path(name: str) -> Path:
    return fusion_dir(name) / "fusion_check.json"


def layout_id(name: str, variant_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_-]+", "-", f"{name}-{variant_id}").strip("-")


def safe_id(text: str) -> str:
    return UNSAFE_NAME.sub("_", str(text))


# ================================================================================================ app values
def app_mass_properties(run_root: Path, variant_id: str) -> dict:
    """Per placed part: the app's volume, mass, density, and centre of mass and inertia in the world frame (mm, kg,
    kg m^2), from the very part records V4 packed with (t2s_v4.engine.parts.build_records)."""
    import numpy as np
    from t2s.core.rotations import ROTATIONS_F
    from t2s_v4 import contract as C
    from t2s_v4.engine.parts import build_records
    vdir = Path(run_root) / "variants" / variant_id
    parts = [C.RunPart.model_validate(p) for p in json.loads((vdir / "parts.json").read_text(encoding="utf-8"))]
    stl = {p.part_id: (Path(run_root) / "parts" / f"{p.part_id}.stl").read_bytes() for p in parts if p.role == "packed"}
    recs = build_records(parts, stl)
    poses = json.loads((vdir / "geometry.json").read_text(encoding="utf-8"))["poses"]
    out = {}
    for pid, o, t in poses:
        r = recs.get(pid)
        if r is None:
            continue
        R, t = ROTATIONS_F[int(o)], np.asarray(t, float)
        inertia = r.inertia_com_kgm2()
        out[pid] = {
            "app_volume_mm3": r.volume_mm3,
            "app_mass_kg": r.mass_kg,
            "density_kg_m3": r.effective_density,
            "app_com_world_mm": None if r.com_can_mm is None else (R @ r.com_can_mm + t).tolist(),
            "app_inertia_world_about_com_kgm2": None if inertia is None else (R @ inertia @ R.T).tolist(),
        }
    return out


def outward(path: Path) -> bool:
    """Rewind a closed binary STL whose triangles face inward (V4's reserved mount boxes do), so that Fusion's
    mesh-to-solid conversion is given a solid with a positive volume. True when the file was changed."""
    import numpy as np
    data = bytearray(path.read_bytes())
    n = int.from_bytes(data[80:84], "little") if len(data) >= 84 else 0
    if len(data) != 84 + 50 * n or n == 0:
        return False                                  # not binary STL: leave it alone
    rec = np.frombuffer(bytes(data[84:]), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])).copy()
    v = rec["v"].astype(float)
    if np.einsum("ij,ij->i", v[:, 0], np.cross(v[:, 1], v[:, 2])).sum() >= 0:
        return False
    rec["v"] = rec["v"][:, [0, 2, 1]]
    rec["n"] = -rec["n"]
    path.write_bytes(bytes(data[:84]) + rec.tobytes())
    return True


def analyses_of(out: dict, part_ids_by_name: dict) -> dict | None:
    """The app's structure and thermal results, in the shape the Fusion script stores as attributes."""
    an = {}
    st = out.get("structure") or {}
    whole = st.get("whole_satellite") or {}
    if whole:
        an["modal"] = {"engine": "V4 whole-satellite finite elements", "verdict": (st.get("status") or "").upper(),
                       "environment": st.get("environment_name") or st.get("environment"),
                       "f1_hz": whole.get("f1_hz"), "f1_guidance_hz": whole.get("f1_guidance_hz"),
                       "n_modes": whole.get("n_modes"), "eff_mass_captured": whole.get("eff_mass_captured"),
                       "worst_margin": st.get("worst_margin"), "modes": whole.get("modes"),
                       "reason": st.get("problem")}
    th = next((c for c in out.get("extra_checks") or [] if c.get("key") == "thermal_cases"), None)
    if th:
        # V6 keeps the per-part result as a table: [part, works from, result]; value is [coldest, hottest] in deg C
        parts = []
        for name, works_from, result in (th.get("table") or {}).get("rows") or []:
            for pid in part_ids_by_name.get(name, []):
                parts.append({"id": pid, "range_c": works_from, "range_source": "published" if works_from != "not published" else None,
                              "ok": None if result == "no data" else result.startswith("inside")})
        value = th.get("value") if isinstance(th.get("value"), list) and len(th.get("value")) == 2 else [None, None]
        an["thermal"] = {"engine": "V6 thermal estimate (coldest and hottest case)", "verdict": th.get("status"),
                         "cases": {"cold": {"structure_c": value[0]}, "hot": {"structure_c": value[1]}},
                         "assumed": th.get("assumptions"), "failing": th.get("sentence"), "parts": parts}
    return an or None


# ================================================================================================ package
def build_package(name: str) -> tuple[Path, dict]:
    """V4's Fusion export package of the design's layout, completed for the check and unzipped into
    fusion/package/. Returns (folder, assembly)."""
    from t2s_v4 import paths
    from t2s_v4 import service
    from t2s_v4.engine import structure as S
    from t2s_v6 import library
    out = load_design(name)
    vid = best_variant(out)
    if not out.get("run_id") or not vid:
        raise ValueError(f"design {name!r} has no packed layout to check in Fusion")
    library.install()
    library.register_cad([row["id"] for row in out.get("parts") or []])
    pkg = service.call("export_package", {"run_id": out["run_id"], "variant_id": vid})
    if isinstance(pkg, dict) and pkg.get("error"):
        raise RuntimeError("export_package: " + json.dumps(pkg["error"])[:600])
    run_root = paths.runs_dir() / out["run_id"]
    folder = package_dir(name)
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():        # empty it but keep the folder: Windows refuses to remove one that is open
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    with zipfile.ZipFile(pkg["path"]) as z:
        z.extractall(folder)
    asm = json.loads((folder / "assembly.json").read_text(encoding="utf-8"))
    lid = layout_id(name, vid)
    phys = app_mass_properties(run_root, vid)
    by_name = {}
    for p in asm["parts"]:
        p["v4_id"] = p["id"]
        p.update(phys.get(p["id"]) or {})
        if p.get("app_mass_kg") is None:
            p["app_mass_kg"] = p.get("mass_kg")
        p["id"] = safe_id(p["id"])
        by_name.setdefault(p["name"], []).append(p["id"])
    designed = {b.get("pid"): b for b in (out.get("structure") or {}).get("brackets") or []}
    for h in asm["hardware"]:
        h["v4_id"] = h["id"]
        h["id"] = safe_id(h["id"])
        h["app_mass_kg"] = h.get("mass_kg")
        h["process"] = "designed bracket" if h["for_part"] in designed else "reserved box"
        h["material"] = (designed.get(h["for_part"]) or {}).get("material") or "aluminium (assumed)"
        h["rewound"] = outward(folder / h["file_world"])
    metrics = (asm.get("app_results") or {})
    asm.update({
        "format": PACKAGE_FORMAT, "v4_format": asm.get("format"), "status": STATUS, "app_url": None,
        "app_version": "V6", "design": name, "statement": out.get("statement"),
        "layout": {"id": lid, "hash": S.geometry_sha(run_root / "variants" / vid), "stage": "V4 layout",
                   "mode": asm.get("form_factor"), "run_id": out["run_id"], "variant_id": vid},
        "fusion_steps": STEPS,
    })
    asm.pop("deferred_tasks", None)
    asm["app_results"] = dict(metrics, validation={"certified": metrics.get("certified"),
                                                   "min_clearance_mm": metrics.get("min_clearance_mm")})
    analyses = analyses_of(out, by_name)
    if analyses:
        asm["analyses"] = analyses
    (folder / "assembly.json").write_text(json.dumps(asm, indent=1, default=float), encoding="utf-8")
    shutil.copytree(SCRIPT_DIR, folder / SCRIPT_NAME, ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "fusion_draft_note.txt").write_text(
        "fusion_import_t2s.py is V4's earlier draft. The script that is run is fusion_check_t2s/.\n", encoding="utf-8")
    readme = (folder / "README.md").read_text(encoding="utf-8")
    readme = readme.split("## To do in Fusion")[0].rstrip() + "\n\n## Check in Fusion 360\n\n" + "\n".join(
        f"{i + 1}. {x}" for i, x in enumerate(STEPS)) + "\n"
    (folder / "README.md").write_text(readme, encoding="utf-8")
    return folder, asm


def unattended_script(source: str, folder: Path) -> str:
    for line, new in UNATTENDED.items():
        if source.count(line) != 1:
            raise ValueError(f"the Fusion script has no single line {line!r}")
        source = source.replace(line, new if new is not None else f"PACKAGE_DIR = r{str(folder)!r}")
    return source


# ================================================================================================ check
def ingest(name: str, res: dict | str | Path) -> dict:
    """Compare a fusion_result.json with the design's package and keep the comparison (ValueError when the result
    is for another layout or another version of it)."""
    if not isinstance(res, dict):
        res = json.loads(Path(res).read_text(encoding="utf-8"))
    folder = package_dir(name)
    asm_path = folder / "assembly.json"
    if not asm_path.is_file():
        raise FileNotFoundError(f"no Fusion package for {name!r}: run python -m t2s_v6.fusion package {name}")
    asm = json.loads(asm_path.read_text(encoding="utf-8"))
    chk = compare(asm, res)
    if asm.get("analyses"):
        chk["analyses"] = asm["analyses"]
        chk["analyses_written"] = res.get("analyses_written")
        chk["fusion_simulation_note"] = FUSION_SIMULATION_NOTE
    chk.update(design=name, run_id=asm["layout"]["run_id"], variant_id=asm["layout"]["variant_id"],
               checked_at=time.strftime("%Y-%m-%dT%H:%M:%S"), package_dir=str(folder),
               images=res.get("images") or [], files=files_of(name))
    (folder / "fusion_result.json").write_text(json.dumps(res, indent=1), encoding="utf-8")   # kept with the package
    check_path(name).write_text(json.dumps(chk, indent=1, default=float), encoding="utf-8")
    out = load_design(name)
    out["fusion"] = summary_of(chk)
    save_design(out)
    return chk


def summary_of(chk: dict) -> dict:
    """What design.json keeps of a Fusion check (the full table stays in fusion/fusion_check.json)."""
    parts = chk.get("parts") or []
    itf = chk.get("interference") or {}
    return {"verdict": chk["verdict"], "problems": chk["problems"], "fusion_version": (chk.get("fusion") or {}).get("version"),
            "checked_at": chk.get("checked_at"), "variant_id": chk.get("variant_id"), "layout_id": chk["layout_id"],
            "solids": {"converted": sum(1 for p in parts if p.get("converted")), "total": len(parts),
                       "agree": sum(1 for p in parts if p.get("ok"))},
            "worst": {"volume_rel": max((p.get("volume_rel") or 0.0 for p in parts), default=None),
                      "com_mm": max((p.get("com_dist_mm") or 0.0 for p in parts), default=None),
                      "inertia_rel": max((p.get("inertia_rel") or 0.0 for p in parts), default=None)},
            "assembly": chk.get("assembly"), "clearance": chk.get("clearance"),
            "interference": {"done": itf.get("done"), "part_pairs": len(itf.get("part_pairs") or []),
                             "hardware_pairs": len(itf.get("hardware_pairs") or [])},
            "hardware": {"converted": chk.get("hardware_converted"), "total": chk.get("hardware_total")},
            "tolerances": chk.get("tolerances"), "seconds": chk.get("seconds"),
            "files": [f["name"] for f in chk.get("files") or []], "folder": chk.get("package_dir"),
            "parts": [{"name": p["name"], "ok": p.get("ok"), "volume_rel": p.get("volume_rel"),
                       "com_mm": p.get("com_dist_mm"), "inertia_rel": p.get("inertia_rel"), "error": p.get("error")}
                      for p in parts],
            "note": chk.get("fusion_simulation_note")}


def run_check(name: str, mcp: FusionMcp | None = None, step=None) -> dict:
    """Package -> Fusion (MCP) -> comparison, for a saved design. Raises FusionUnavailable when Fusion cannot be
    reached (checked first, before anything is built) and RuntimeError when the script fails inside Fusion."""
    step = step or (lambda _text: None)
    mcp = mcp or FusionMcp()
    step(f"connecting to Fusion 360 at {mcp.url}")
    server = mcp.connect()
    step(f"connected ({server.get('name')}); building the package")
    folder, asm = build_package(name)
    stale = folder / "fusion_result.json"
    if stale.exists():
        stale.unlink()
    src = (folder / SCRIPT_NAME / f"{SCRIPT_NAME}.py").read_text(encoding="utf-8")
    step(f"Fusion 360: {len(asm['parts'])} parts and {len(asm['hardware'])} mounts to solids, mass properties, "
         "interference, distances, .f3d, STEP, pictures")
    output = mcp.run_script(unattended_script(src, folder), timeout=SCRIPT_TIMEOUT_S)
    if not stale.is_file():
        raise RuntimeError(f"the Fusion script wrote no result: {output.strip()[:500]}")
    chk = ingest(name, json.loads(stale.read_text(encoding="utf-8")))
    chk["fusion_output"] = output.strip()[:2000]
    check_path(name).write_text(json.dumps(chk, indent=1, default=float), encoding="utf-8")
    return chk


def files_of(name: str) -> list[dict]:
    folder = package_dir(name)
    if not folder.is_dir():
        return []
    return [{"name": f.name, "kind": FILE_KINDS[f.suffix.lower()], "bytes": f.stat().st_size}
            for f in sorted(folder.iterdir()) if f.is_file() and f.suffix.lower() in FILE_KINDS
            and (f.suffix.lower() != ".json" or f.name.startswith("fusion_"))]


def open_in_fusion(name: str, mcp: FusionMcp | None = None) -> str:
    """Open the design's checked assembly (.f3d, a local file) as a new document in the running Fusion."""
    f3d = next((package_dir(name) / f["name"] for f in files_of(name) if f["kind"] == "fusion_archive"), None)
    if f3d is None:
        raise FileNotFoundError(f"no .f3d for {name!r}: run python -m t2s_v6.fusion check {name} first")
    mcp = mcp or FusionMcp()
    mcp.connect()
    src = OPEN_SCRIPT.replace("(PATH)", f"({str(f3d)!r})").replace("= NAME", f"= {'T2S ' + name + ' (checked)'!r}")
    return mcp.run_script(src, timeout=300).strip()


# ================================================================================================ command line
def report_lines(chk: dict) -> list[str]:
    s = summary_of(chk)
    lines = [f"Fusion 360 check of {chk.get('design')} ({s['layout_id']}): {s['verdict']}"
             + (f"  (Fusion {s['fusion_version']})" if s["fusion_version"] else ""),
             f"  solids: {s['solids']['converted']} of {s['solids']['total']} parts converted, "
             f"{s['solids']['agree']} agree with the app; mounts {s['hardware']['converted']} of {s['hardware']['total']}"]
    w = s["worst"]
    if w["volume_rel"] is not None:
        lines.append(f"  worst part: volume {w['volume_rel']:.3%}, centre of mass {w['com_mm']:.4f} mm, "
                     f"inertia {w['inertia_rel']:.3%}")
    a = s.get("assembly")
    if a:
        lines.append(f"  assembly: {a['mass_kg']:.3f} kg, centre of mass {a['com_dist_mm']:.4f} mm from the app's")
    i = s["interference"]
    lines.append(f"  interference: " + ("not run" if not i["done"] else
                                         f"{i['part_pairs']} part pairs overlap, {i['hardware_pairs']} mount contacts"))
    c = s.get("clearance") or {}
    if c.get("fusion_min_mm") is not None:
        lines.append(f"  closest parts: {c['fusion_min_mm']:.3f} mm in Fusion, app minimum "
                     + ("n/a" if c.get("app_min_mm") is None else f"{c['app_min_mm']:.3f} mm")
                     + ("" if c.get("complete") else f" ({c['pairs_measured']} of {c['pairs_total']} pairs measured)"))
    lines += [f"  problem: {p}" for p in s["problems"]]
    lines.append(f"  files: {s['folder']}")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m t2s_v6.fusion", description=__doc__.split("\n\n")[0])
    ap.add_argument("--url", help="the Fusion MCP server (default T2S_FUSION_MCP_URL or http://127.0.0.1:27182/mcp)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", help="is Fusion 360 reachable through its MCP server?")
    for cmd, text in (("check", "package, run in Fusion, compare"), ("package", "write the package only"),
                      ("open", "open the checked .f3d in Fusion"), ("show", "print the last check")):
        sub.add_parser(cmd, help=text).add_argument("design")
    p = sub.add_parser("ingest", help="compare a fusion_result.json made by running the script by hand")
    p.add_argument("design")
    p.add_argument("result")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "status":
            st = fusion_status(a.url)
            print(json.dumps(st, indent=1))
            return 0 if st["connected"] else 2
        if a.cmd == "package":
            folder, asm = build_package(a.design)
            print(f"package for {a.design}: {folder} ({len(asm['parts'])} parts, {len(asm['hardware'])} mounts)")
            print("\n".join(f"{i + 1}. {x}" for i, x in enumerate(STEPS)))
            return 0
        if a.cmd == "check":
            chk = run_check(a.design, FusionMcp(a.url), step=lambda t: print("..", t, flush=True))
        elif a.cmd == "ingest":
            chk = ingest(a.design, a.result)
        elif a.cmd == "open":
            print(open_in_fusion(a.design, FusionMcp(a.url)))
            return 0
        else:
            chk = json.loads(check_path(a.design).read_text(encoding="utf-8"))
        print("\n".join(report_lines(chk)))
        return 0 if chk["verdict"] == "PASS" else 1
    except FusionUnavailable as exc:
        print(f"Fusion 360 is not reachable: {exc}\nStart Fusion 360 and turn on Preferences > General > API > "
              "Fusion MCP Server, or set T2S_FUSION_MCP_URL.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
