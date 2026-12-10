"""How each check is computed: the method, the software it runs (version as installed, licence, open source or not)
and the reference it follows. One table, used by get_pipeline's `checked_by` and docs/VERIFIERS.md, so a reader can
rerun or audit any check with the same programs.

Versions are read from the installed packages when asked (importlib.metadata), so they say what actually ran here.
"""
from __future__ import annotations

import functools
import shutil
import subprocess

from . import contract as C
from . import paths

# name -> (package for importlib.metadata or None, licence, open source, url)
SOFTWARE: dict[str, tuple[str | None, str, bool, str]] = {
    "NumPy": ("numpy", "BSD-3-Clause", True, "https://numpy.org"),
    "SciPy": ("scipy", "BSD-3-Clause", True, "https://scipy.org"),
    "Qhull (in SciPy)": (None, "Qhull licence (free, open source)", True, "http://www.qhull.org"),
    "ARPACK (in SciPy)": (None, "BSD-3-Clause", True, "https://github.com/opencollab/arpack-ng"),
    "FCL (python-fcl)": ("python-fcl", "BSD-3-Clause", True, "https://github.com/flexible-collision-library/fcl"),
    "Manifold (manifold3d)": ("manifold3d", "Apache-2.0", True, "https://github.com/elalish/manifold"),
    "CalculiX": (None, "GPL-2.0", True, "http://www.calculix.de"),
    "NGSolve": ("ngsolve", "LGPL-2.1", True, "https://ngsolve.org"),
    "Gmsh": ("gmsh", "GPL-2.0-or-later", True, "https://gmsh.info"),
    "CHOLMOD (SuiteSparse, via CVXOPT)": ("cvxopt", "LGPL-2.1+ (CHOLMOD); GPL-3.0 (CVXOPT)", True,
                                          "https://cvxopt.org"),
    "PARDISO (Intel MKL, via pypardiso)": ("pypardiso", "Intel Simplified Software License (MKL, free, closed "
                                           "source); BSD-3-Clause (pypardiso)", False,
                                           "https://github.com/haasad/PyPardiso"),
    "PyTopo3D": ("pytopo3d", "MIT", True, "https://github.com/jihoonkim888/PyTopo3D"),
    "scikit-image": ("scikit-image", "BSD-3-Clause", True, "https://scikit-image.org"),
    "Numba": ("numba", "BSD-2-Clause", True, "https://numba.pydata.org"),
    "OR-Tools CP-SAT": ("ortools", "Apache-2.0", True, "https://developers.google.com/optimization"),
    "pymoo": ("pymoo", "Apache-2.0", True, "https://pymoo.org"),
    "aep8 (AE8/AP8 from IRBEM)": ("aep8", "BSD-3-Clause (wrapper); LGPL-3.0 (IRBEM)", True,
                                  "https://github.com/m4opt/aep8"),
    "SpacePy (SHIELDOSE-2 from IRBEM)": ("spacepy", "PSF-style (SpacePy); LGPL-3.0 (IRBEM)", True,
                                         "https://spacepy.github.io"),
    "Astropy": ("astropy", "BSD-3-Clause", True, "https://www.astropy.org"),
    "Python standard library": (None, "PSF-2.0", True, "https://docs.python.org/3/library/"),
    "Autodesk Fusion": (None, "proprietary (Autodesk)", False, "https://www.autodesk.com/products/fusion-360"),
}


@functools.lru_cache(maxsize=None)
def _version(name: str) -> str | None:
    pkg = SOFTWARE[name][0]
    if name == "CalculiX":
        return _ccx_version()
    if name == "Python standard library":
        import sys
        return sys.version.split()[0]
    if pkg is None:
        return None
    try:
        from importlib.metadata import version
        return version(pkg)
    except Exception:  # noqa: BLE001 - not installed here
        return None


def _ccx_version() -> str | None:
    exe = paths.REPO / "tools" / "ccx" / "bin" / "ccx"
    exe = str(exe) if exe.exists() else shutil.which("ccx")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-v"], capture_output=True, text=True, timeout=10).stdout
    except Exception:  # noqa: BLE001
        return None
    for tok in out.split():
        if tok[:1].isdigit():
            return tok
    return None


def software(name: str) -> C.Software:
    _, lic, oss, url = SOFTWARE[name]
    return C.Software(name=name, version=_version(name), licence=lic, open_source=oss, url=url)


@functools.lru_cache(maxsize=None)
def sparse_solver() -> str:
    """The sparse Cholesky behind the whole-satellite check on this computer (gd.sparse.backend)."""
    try:
        paths.ensure_import_paths()
        from t2s.gd.sparse import backend
        b = backend()
    except Exception:  # noqa: BLE001
        return "CHOLMOD (SuiteSparse, via CVXOPT)"
    return {"pardiso": "PARDISO (Intel MKL, via pypardiso)", "cholmod": "CHOLMOD (SuiteSparse, via CVXOPT)"}.get(
        b, "NGSolve")


# key -> (method, software names, reference)
METHODS: dict[str, tuple[str, tuple[str, ...], str | None]] = {
    "fit": (
        "A ladder of collision tests, cheapest first, from bounding boxes and compound boxes to convex hulls "
        "(Qhull) with a separating plane (Gilbert's minimum-norm point), certified convex pieces, then the exact "
        "meshes (bounding-volume-hierarchy collision and distance, winding-number containment, and a second exact "
        "minimum-gap measurement). Every separating plane is rechecked in float64 over all vertices.",
        ("FCL (python-fcl)", "Manifold (manifold3d)", "Qhull (in SciPy)", "SciPy", "NumPy", "Numba"),
        "Gilbert, SIAM J. Control 4(1), 1966 (minimum-norm point, the separating plane); Jacobson, Kavan and "
        "Sorkine-Hornung, ACM SIGGRAPH 2013 (generalised winding numbers)"),
    "fit_proof": (
        "The fit proof (certificate.json) is rechecked from the STL files alone, identified by SHA-256, by "
        "tools/check_certificate.py, which uses nothing but the Python standard library.",
        ("Python standard library",), None),
    "frame_fit": (
        "Before packing, each part's box (its published size) is tried against the room inside the frame in all six "
        "orientations, that is the inner size less 1.2 mm clearances, with the 8.5 mm corner rails kept clear. A "
        "part that fails cannot be placed by any packer; one that passes still has to fit with the others.",
        ("Python standard library",),
        "CubeSat Design Specification rev. 14.1 (envelope); V3's Stage 2 frame model (ASSUMED walls and rails)"),
    "mass": (
        "Each part as a uniform solid of its catalog mass; the parts' moments are moved to the satellite's centre "
        "of mass (parallel-axis theorem) and the principal moments found by symmetric eigendecomposition, with a "
        "uniform-box hand check beside them.",
        ("NumPy",), "Parallel-axis theorem; CubeSat Design Specification rev. 14.1 (centre-of-mass box)"),
    "builder": (
        "V3's Builder analysis, closed-form engineering equations on the parts' published data, shown with each "
        "item's equation and inputs.",
        ("NumPy",), None),
    "whole_satellite": (
        "Finite elements on a voxel grid of the frame (incompatible-mode bricks), the mounts (trilinear bricks) and "
        "the parts as rigid masses, held at the rail ends. Natural frequencies by shift-invert Lanczos on a sparse "
        "Cholesky factor; random vibration by modal superposition (CQC) with Segalman's 3-sigma von Mises stress; "
        "quasi-static load from the GSFC mass acceleration curve.",
        ("SciPy", "ARPACK (in SciPy)", "NumPy"),
        "NASA GSFC-STD-7000B (GEVS); Segalman et al., Sandia SAND98-0260 (random-vibration von Mises stress)"),
    "bracket": (
        "A bracket solid inside its reserved box (topology optimisation for metal-AM brackets, a rule-based shape for "
        "cradles and clamps), meshed with quadratic tetrahedra and solved in two independent finite-element programs "
        "on the same mesh; the worse result counts. Modes, quasi-static and random-vibration stress (modal "
        "superposition, with a Miles cross-check) and the bolts.",
        ("CalculiX", "NGSolve", "Gmsh", "PyTopo3D", "scikit-image", "NumPy", "SciPy"),
        "NASA GSFC-STD-7000B (GEVS); ECSS-E-HB-32-23A (threaded fasteners, fitting factor 1.15)"),
    "bolts": (
        "A hand calculation. Each part's quasi-static load comes from the GSFC mass acceleration curve at the part's own "
        "mass, shared equally by its screws, against M3 A2-70 tension and shear capacities and bearing and head "
        "pull-through on the 2 mm 6061-T6 wall, with the launch preset's static factors and a fitting factor of "
        "1.15. The equation and inputs are shown with the result.",
        ("NumPy",),
        "ECSS-E-HB-32-23A (threaded fasteners, Table D-2 and §5.5.2); NASA GSFC-STD-7000B Table 2.2-3"),
    "attribution": (
        "The same search re-run with each family of layout rules relaxed in turn, with the same seed and the same "
        "number of evaluations, and the baseline repeated with a second seed, so a difference smaller than that "
        "repeat is noise.",
        ("NumPy",), "Measured sensitivity of this search, not a proof"),
    "radiation": (
        "Total ionizing dose at the centre of an aluminium sphere as thick as the frame's walls, over the mission. "
        "Trapped electrons and protons from AE8 MAX and AP8 MIN averaged over a day of the orbit; solar protons from "
        "the ESP model at 95 % confidence through the storm-time geomagnetic cutoff; dose behind aluminium from "
        "SHIELDOSE-2 with a silicon detector. Each part's published rating is checked against twice the dose.",
        ("aep8 (AE8/AP8 from IRBEM)", "SpacePy (SHIELDOSE-2 from IRBEM)", "Astropy", "SciPy", "NumPy"),
        "ECSS-E-ST-10-04C (space environment: models, ESP, cutoff); NASA PD-ED-1260 (radiation design margin of 2)"),
    "harness": (
        "A cable for each power and data link, routed on a 5 mm grid of the frame's free space by a minimum-cost path "
        "search (Dijkstra) that prefers the harness channel, kept 1 mm from every part, mount and rail, then "
        "straightened at no extra cost. Which parts connect and over what comes from the makers' published supply "
        "voltages and data interfaces; conductor counts follow each interface's definition (ASSUMED).",
        ("scikit-image", "NumPy"), None),
    "v6_estimate": (
        "V6's first estimates (t2s_v6.extra_checks), closed-form equations on the Builder's analysis: the battery's "
        "charge stepped through four orbits on the worst day, every load on at once, the power budget with parts "
        "that publish no power added back, cold and hot cases, and orbit life for a quiet, moderate and active Sun "
        "(circular-orbit decay through the ECSS density table). Each shows its equation, inputs and assumptions; "
        "none counts toward certification.",
        ("Python standard library",),
        "ECSS-E-ST-10-04C (thermospheric densities across the solar cycle)"),
    "fusion": (
        "Prepared for Autodesk Fusion, with the placed meshes and a script that loads them, one component per part. "
        "Nothing has been run in Fusion; its interference and physical-property checks are for a person to run.",
        ("Autodesk Fusion",), None),
}


TITLES = {
    "fit": "Fit, parts apart and inside the frame, clear of rails and harness (the certifier)",
    "fit_proof": "Fit proof, rechecked by anyone",
    "frame_fit": "Each part fits the frame, before packing",
    "mass": "Mass, centre of mass and inertia",
    "builder": "Power, link, thermal, orbit, attitude control and payload (V3's Builder)",
    "whole_satellite": "Whole satellite, natural frequencies and launch stresses",
    "bracket": "Brackets, design and finite-element check",
    "bolts": "Screws holding the parts",
    "attribution": "What limits the layout",
    "harness": "Cable routes through the frame",
    "radiation": "Radiation dose over the mission",
    "v6_estimate": "First estimates of battery charge, all loads on, unpublished power, cold and hot cases and orbit life (V6)",
    "fusion": "Autodesk Fusion package",
}
WHERE = {
    "fit": "Verification › Fit; certify_layout, explain_check",
    "fit_proof": "certificate.json and proof.md beside each certified layout; the Fusion package",
    "frame_fit": "Subsystems › Fits the frame; check_design before packing, get_pipeline after",
    "mass": "Verification › Mass and balance",
    "builder": "Requirements, Subsystems and Verification (power, link, thermal, orbit)",
    "whole_satellite": "Verification › Structure and vibration; check_structure",
    "bracket": "Verification › Structure and vibration and Build › What to make, when a layout needs one",
    "bolts": "Verification › Structure and vibration; check_structure",
    "attribution": "Layout › What limits the layout; attribute_constraints",
    "harness": "Verification › Cables and Build › What to make; route_harness",
    "radiation": "Verification › Radiation (computed with the pipeline, kept beside the run)",
    "v6_estimate": "Verification › Power, Thermal, and Orbit and lifetime; check_power, check_battery, check_thermal, check_orbit_life",
    "fusion": "Build package; export_package",
}


def markdown() -> str:
    """docs/VERIFIERS.md: every check, its method, its software (version as installed here) and its reference."""
    L = ["# How each check is computed", "",
         "Every check in the pipeline names its method, the software it runs and the reference it follows, so anyone "
         "can rerun or audit it. The app gives the same on every item (`checked_by` in get_pipeline over REST and "
         "the CLI, and in check_structure, attribute_constraints, route_harness and export_package). This page is generated by "
         "`t2s4 verifiers` from `v4/server/t2s_v4/verifiers.py`; the versions are those installed where it ran.",
         "", "Open source means anyone can read and run the code. Autodesk Fusion is the one closed program: V4 only "
         "prepares a package for it and runs nothing in it.", ""]
    for key in METHODS:
        v = verifier(key)
        L += [f"## {TITLES.get(key, key)}", "", v.method, "", f"Where: {WHERE.get(key, '')}.", ""]
        L += ["| Software | Version | Licence | Open source |", "|---|---|---|---|"]
        for s in v.software:
            name = f"[{s.name}]({s.url})" if s.url else s.name
            L.append(f"| {name} | {s.version or 'n/a'} | {s.licence} | {'yes' if s.open_source else 'no'} |")
        L += ["", f"Reference: {v.reference}." if v.reference else "", ""]
    return "\n".join(x for x in L if x is not None).replace("\n\n\n", "\n\n") + "\n"


def verifier(key: str) -> C.Verifier:
    method, names, ref = METHODS[key]
    if key == "whole_satellite":
        names = (*names[:2], sparse_solver(), *names[2:])
    return C.Verifier(method=method, software=[software(n) for n in names], reference=ref)
