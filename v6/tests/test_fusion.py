"""The Fusion 360 check of a V6 design (t2s_v6.fusion), against a stand-in for Fusion's MCP server.

The stand-in (fake_fusion_mcp.py) measures the package's own STL files, so these tests check that the app's values in
assembly.json describe the geometry Fusion is given. A real Fusion run: python -m t2s_v6.fusion check <design>.
"""
import json
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fake_fusion_mcp import FakeFusion, mesh_properties, read_stl  # noqa: E402
from t2s_v6 import fusion  # noqa: E402
from t2s_v6.fusion_mcp import FusionMcp, FusionUnavailable, fusion_status  # noqa: E402

CLOSED = "http://127.0.0.1:9/mcp"          # nothing listens there


@pytest.fixture
def fake():
    f = FakeFusion()
    yield f
    f.close()


def box_stl(lo, hi) -> bytes:
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
    f = [[0, 3, 2], [0, 1, 3], [4, 7, 5], [4, 6, 7], [0, 5, 1], [0, 4, 5], [2, 7, 6], [2, 3, 7],
         [0, 6, 4], [0, 2, 6], [1, 7, 3], [1, 5, 7]]                  # outward normals
    out = bytearray(b"t2s test".ljust(80, b" ")) + len(f).to_bytes(4, "little")
    for tri in f:
        out += np.zeros(3, "<f4").tobytes() + v[tri].astype("<f4").tobytes() + b"\0\0"
    return bytes(out)


def box_app_values(lo, hi, mass):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    d = hi - lo
    inertia = mass / 12.0 * np.diag([d[1] ** 2 + d[2] ** 2, d[0] ** 2 + d[2] ** 2, d[0] ** 2 + d[1] ** 2]) * 1e-6
    return {"app_volume_mm3": float(np.prod(d)), "app_mass_kg": mass, "density_kg_m3": mass / (np.prod(d) * 1e-9),
            "app_com_world_mm": ((lo + hi) / 2).tolist(), "app_inertia_world_about_com_kgm2": inertia.tolist()}


@pytest.fixture
def design(tmp_path, monkeypatch):
    """A saved design with a two-part package, as build_package would leave it (no V4 packing)."""
    monkeypatch.setattr(fusion, "DESIGNS_FOLDER", tmp_path)
    name = "two-boxes"
    (tmp_path / name).mkdir()
    (tmp_path / name / "design.json").write_text(json.dumps({"name": name, "kind": "cubesat", "run_id": "r1"}))
    boxes = {"radio.0": ([-40, -40, -50], [40, 40, -30], 0.2), "obc.0": ([-40, -40, -20], [40, 40, -5], 0.1)}

    def build(nm):
        folder = fusion.package_dir(nm)
        (folder / "parts_world").mkdir(parents=True, exist_ok=True)
        parts = []
        for pid, (lo, hi, m) in boxes.items():
            fn = f"parts_world/{pid}.stl"
            (folder / fn).write_bytes(box_stl(lo, hi))
            parts.append({"id": pid, "v4_id": pid, "name": pid.split(".")[0].upper(), "file_world": fn,
                          **box_app_values(lo, hi, m)})
        asm = {"format": fusion.PACKAGE_FORMAT, "design": nm, "parts": parts, "hardware": [],
               "layout": {"id": fusion.layout_id(nm, "v1"), "hash": "abc", "run_id": "r1", "variant_id": "v1"},
               "app_results": {"mass_kg": 0.3, "validation": {"min_clearance_mm": 10.0}}}
        (folder / "assembly.json").write_text(json.dumps(asm))
        (folder / fusion.SCRIPT_NAME).mkdir(exist_ok=True)
        src = (fusion.SCRIPT_DIR / f"{fusion.SCRIPT_NAME}.py").read_text(encoding="utf-8")
        (folder / fusion.SCRIPT_NAME / f"{fusion.SCRIPT_NAME}.py").write_text(src, encoding="utf-8")
        return folder, asm

    monkeypatch.setattr(fusion, "build_package", build)
    return name


def test_handshake_and_script_output(fake):
    c = FusionMcp(fake.url)
    assert c.connect()["name"] == "MCP Server Adapter"
    assert c.run_script("print(1)").strip() == "2705.1.30"
    st = fusion_status(fake.url)
    assert st["connected"] and st["fusion_version"] == "2705.1.30"


def test_no_fusion_is_reported_not_raised():
    with pytest.raises(FusionUnavailable):
        FusionMcp(CLOSED).connect(timeout=2)
    st = fusion_status(CLOSED)
    assert not st["connected"] and st["error"]


def test_a_failing_script_raises_with_fusions_message(fake):
    fake.fail_scripts = True
    with pytest.raises(RuntimeError, match="something broke"):
        FusionMcp(fake.url).run_script("print(1)")


def test_the_unattended_script_points_at_the_package_and_shows_no_dialogs(tmp_path):
    src = (fusion.SCRIPT_DIR / f"{fusion.SCRIPT_NAME}.py").read_text(encoding="utf-8")
    out = fusion.unattended_script(src, tmp_path)
    assert f"PACKAGE_DIR = r{str(tmp_path)!r}" in out
    for line, new in fusion.UNATTENDED.items():
        assert line not in out and (new is None or new in out)
    compile(out, "x.py", "exec")
    with pytest.raises(ValueError):
        fusion.unattended_script("def run(context): pass", tmp_path)


def test_the_stand_in_measures_a_box_like_fusion(tmp_path):
    p = tmp_path / "b.stl"
    p.write_bytes(box_stl([0, 0, 0], [10, 20, 30]))
    mp = mesh_properties(read_stl(p))
    assert mp["volume_mm3"] == pytest.approx(6000.0)
    assert mp["com_mm"] == pytest.approx([5, 10, 15])
    assert np.diag(mp["inertia_unit_mm5"]) == pytest.approx(6000.0 / 12 * np.array([1300, 1000, 500]))


def test_check_passes_when_fusion_measures_what_the_app_says(fake, design):
    chk = fusion.run_check(design, FusionMcp(fake.url))
    assert chk["verdict"] == "PASS", chk["problems"]
    assert all(p["ok"] for p in chk["parts"]) and chk["assembly"]["com_dist_mm"] < 1e-3
    saved = json.loads(fusion.design_path(design).read_text())["fusion"]
    assert saved["verdict"] == "PASS" and saved["solids"] == {"converted": 2, "total": 2, "agree": 2}
    assert any(f["kind"] == "fusion_archive" for f in chk["files"])
    assert fusion.check_path(design).is_file()
    assert "PASS" in fusion.report_lines(chk)[0]


def two_piece_part(folder, pid):
    """Make a part's STL two separate boxes (like a battery's cells and frame) and give it the app's values for both."""
    a, b, rho = ([-40, -40, -50], [0, 40, -30]), ([10, -40, -50], [40, 40, -40]), 2.0e-6     # kg/mm^3
    (folder / f"parts_world/{pid}.stl").write_bytes(box_stl(*a)[:84 + 50 * 12] + box_stl(*b)[84:])
    data = bytearray((folder / f"parts_world/{pid}.stl").read_bytes())
    data[80:84] = (24).to_bytes(4, "little")
    (folder / f"parts_world/{pid}.stl").write_bytes(bytes(data))
    pieces = []
    for lo, hi in (a, b):
        v = box_app_values(lo, hi, rho * np.prod(np.subtract(hi, lo)))
        pieces.append((v["app_mass_kg"], np.array(v["app_com_world_mm"]), np.array(v["app_inertia_world_about_com_kgm2"])))
    m = sum(p[0] for p in pieces)
    com = sum(p[0] * p[1] for p in pieces) / m
    inertia = sum(p[2] + p[0] * (np.dot(p[1] - com, p[1] - com) * np.eye(3) - np.outer(p[1] - com, p[1] - com)) * 1e-6
                  for p in pieces)                                        # parallel axis theorem, mm^2 -> m^2
    vol = m / rho
    return {"app_volume_mm3": vol, "app_mass_kg": m, "density_kg_m3": rho * 1e9, "app_com_world_mm": com.tolist(),
            "app_inertia_world_about_com_kgm2": inertia.tolist()}


@pytest.mark.parametrize("script_measures_component", [True, False])
def test_a_part_of_several_pieces_is_measured_whole(fake, design, monkeypatch, script_measures_component):
    """Fusion makes one body per piece of a mesh; the check must measure them all (a real Fusion run found a battery
    and a radio measured by one piece only)."""
    build = fusion.build_package

    def build_two_piece(nm):
        folder, asm = build(nm)
        asm["parts"][0].update(two_piece_part(folder, asm["parts"][0]["id"]))
        (folder / "assembly.json").write_text(json.dumps(asm))
        if not script_measures_component:                # the old script: one body's properties
            p = folder / fusion.SCRIPT_NAME / f"{fusion.SCRIPT_NAME}.py"
            p.write_text(p.read_text(encoding="utf-8").replace("comp.getPhysicalProperties", "body0.getPhysicalProperties"),
                         encoding="utf-8")
        return folder, asm
    monkeypatch.setattr(fusion, "build_package", build_two_piece)
    chk = fusion.run_check(design, FusionMcp(fake.url))
    assert chk["verdict"] == ("PASS" if script_measures_component else "FAIL"), chk["problems"]


def test_a_part_fusion_finds_elsewhere_fails_the_check(fake, design):
    fake.shift_mm = 0.5
    chk = fusion.run_check(design, FusionMcp(fake.url))
    assert chk["verdict"] == "FAIL" and "centre of mass" in chk["problems"][0]


def test_overlapping_parts_fail_the_check(fake, design):
    fake.overlap = True
    chk = fusion.run_check(design, FusionMcp(fake.url))
    assert chk["verdict"] == "FAIL" and any("overlapping" in p for p in chk["problems"])


def test_no_fusion_stops_before_anything_is_built(design):
    with pytest.raises(FusionUnavailable):
        fusion.run_check(design, FusionMcp(CLOSED))
    assert not fusion.package_dir(design).exists()


def test_a_result_for_another_layout_is_refused(fake, design):
    fusion.run_check(design, FusionMcp(fake.url))
    res = json.loads((fusion.package_dir(design) / "fusion_result.json").read_text())
    res["layout"]["id"] = "someone-else"
    with pytest.raises(ValueError, match="someone-else"):
        fusion.ingest(design, res)


def test_ids_are_made_safe_for_fusion_component_names():
    assert fusion.safe_id("mount:radio.0") == "mount_radio.0"
    assert fusion.layout_id("relay", "v-03") == "relay-v-03"
