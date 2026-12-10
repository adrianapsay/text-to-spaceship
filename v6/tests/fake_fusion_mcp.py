"""A stand-in for the Fusion 360 MCP server (Streamable HTTP) for tests.

It answers initialize and tools/call the way Fusion does. For the app's check script it does what the script does in
Fusion with a faceted conversion, measured independently of the app: it reads each part's placed STL from the
package (parts_world/), takes the solid to be that mesh, and computes its volume, centre of mass and principal moments
with the divergence theorem. So a wrong transform, volume or inertia in assembly.json makes the check fail here as
it would in Fusion.
"""
from __future__ import annotations

import json
import re
import struct
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np


def read_stl(path: Path) -> np.ndarray:
    """(n, 3, 3) triangles of a binary or ASCII STL, in the file's units."""
    data = Path(path).read_bytes()
    n = struct.unpack("<I", data[80:84])[0] if len(data) >= 84 else 0
    if len(data) == 84 + 50 * n:
        rec = np.frombuffer(data[84:], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
        return rec["v"].astype(float)
    nums = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data)
    return np.asarray(nums, float).reshape(-1, 3, 3)


def mesh_properties(tri: np.ndarray) -> dict:
    """Volume (mm^3), centre of mass (mm) and the unit-density inertia about it (mm^5) of a closed mesh."""
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    vol6 = np.einsum("ij,ij->i", a, np.cross(b, c))           # 6 x signed volume of each tetrahedron (origin, a, b, c)
    if vol6.sum() < 0:                                          # wound inside out: a solid's volume is positive
        vol6 = -vol6
    vol = vol6.sum() / 6.0
    com = (vol6[:, None] * (a + b + c)).sum(axis=0) / (24.0 * vol)
    s = a + b + c
    cov = np.zeros((3, 3))                                      # second moments about the origin, unit density
    for k in range(len(tri)):
        cov += vol6[k] / 120.0 * (np.outer(a[k], a[k]) + np.outer(b[k], b[k]) + np.outer(c[k], c[k]) + np.outer(s[k], s[k]))
    cov -= vol * np.outer(com, com)                             # about the centre of mass
    inertia = np.trace(cov) * np.eye(3) - cov
    return {"volume_mm3": float(vol), "com_mm": com, "inertia_unit_mm5": inertia}


def shells(tri: np.ndarray) -> list[np.ndarray]:
    """The separate closed pieces of a mesh (triangles joined by shared vertices), in file order."""
    _, inv = np.unique(np.round(tri.reshape(-1, 3), 4), axis=0, return_inverse=True)
    inv = inv.reshape(-1, 3)
    parent = list(range(inv.max() + 1))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b, c in inv:
        parent[root(a)] = root(b)
        parent[root(b)] = root(c)
    groups: dict[int, list[int]] = {}
    for k, t in enumerate(inv):
        groups.setdefault(root(t[0]), []).append(k)
    return [tri[ix] for ix in groups.values()]


def result_like(pkg: Path, asm: dict, whole_component: bool = True) -> dict:
    """The fusion_result.json the script would write, measured from the package's own STL files. Fusion's conversion
    makes one body per separate piece of a mesh: a script that measures the whole component gets them all, one that
    measures a single body gets only the last piece (whole_component=False)."""
    bodies = []
    for item, kind in [(p, "part") for p in asm["parts"]] + [(h, "hardware") for h in asm["hardware"]]:
        tri = read_stl(pkg / item["file_world"])
        mp = mesh_properties(tri if whole_component else shells(tri)[-1])
        m = item.get("app_mass_kg") or mp["volume_mm3"] * 2.7e-6          # the script's material gives the app's mass
        principal = np.linalg.eigvalsh(mp["inertia_unit_mm5"]) * (m / mp["volume_mm3"]) * 1e-2     # kg cm^2
        bodies.append({"id": item["id"], "name": item["name"], "kind": kind, "converted": True, "error": None,
                       "volume_cm3": mp["volume_mm3"] / 1000.0, "mass_kg": m, "com_cm": (mp["com_mm"] / 10.0).tolist(),
                       "principal_kgcm2": principal.tolist(), "material": "T2S " + item["id"]})
    out = {"format": "t2s-fusion-result/1", "layout": {"id": asm["layout"]["id"], "hash": asm["layout"].get("hash")},
           "fusion": {"version": "fake 2705", "design_type": "direct", "convert_method": "faceted"},
           "bodies": bodies, "interference": {"done": True, "pairs": [], "hardware_unanalysed": []},
           "min_distance": {"done": True, "complete": True, "pairs_total": 0, "pairs": []},
           "f3d_file": "t2s_assembly_%s.f3d" % asm["layout"]["id"], "step_file": None, "seconds": 0.1}
    an = asm.get("analyses")
    if an:
        out["analyses_written"] = {**({"modal": True} if an.get("modal") else {}),
                                   **({"thermal_parts": len(an["thermal"].get("parts") or [])} if an.get("thermal") else {})}
    return out


class FakeFusion:
    def __init__(self):
        self.scripts: list[str] = []
        self.fail_scripts = False
        self.overlap = False             # report the first two parts as overlapping (a geometry FAIL)
        self.shift_mm = 0.0              # move the first part's measured centre of mass (a wrong transform)
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                method = body.get("method")
                if method == "notifications/initialized":
                    self.send_response(202)
                    self.end_headers()
                    return
                if method == "initialize":
                    out = {"jsonrpc": "2.0", "id": body["id"], "result": {
                        "protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                        "serverInfo": {"name": "MCP Server Adapter", "version": "1.0.0"}}}
                else:
                    src = body["params"]["arguments"]["object"]["script"]
                    fake.scripts.append(src)
                    out = {"jsonrpc": "2.0", "id": body["id"], "result": {"content": [
                        {"type": "text", "text": json.dumps(fake._run(src))}]}}
                data = json.dumps(out).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Mcp-Session-Id", "fake-session")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = "http://127.0.0.1:%d/mcp" % self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _run(self, src: str) -> dict:
        if self.fail_scripts:
            return {"error": "Traceback: something broke in Fusion", "success": False}
        m = re.search(r"^PACKAGE_DIR = r(['\"])(.*)\1$", src, re.M)
        if m is None:                                   # e.g. the version query
            return {"message": "2705.1.30\n", "success": True}
        assert "INTERACTIVE = False" in src and "SEND_TO_APP = False" in src
        pkg = Path(m.group(2))
        asm = json.loads((pkg / "assembly.json").read_text(encoding="utf-8"))
        res = result_like(pkg, asm, whole_component="comp.getPhysicalProperties" in src)
        if self.overlap and len(asm["parts"]) > 1:
            res["interference"]["pairs"] = [{"a": asm["parts"][0]["id"], "b": asm["parts"][1]["id"], "volume_cm3": 0.5}]
        if self.shift_mm:
            res["bodies"][0]["com_cm"][0] += self.shift_mm / 10.0
        (pkg / res["f3d_file"]).write_bytes(b"fake f3d")
        png = "fusion_view_%s_iso.png" % asm["layout"]["id"]
        (pkg / png).write_bytes(b"\x89PNG\r\n\x1a\n")
        res["images"] = [{"view": "iso", "file": png}]
        (pkg / "fusion_result.json").write_text(json.dumps(res), encoding="utf-8")
        return {"message": "Layout %s checked in 0 s." % asm["layout"]["id"], "success": True}

    def close(self):
        self.server.shutdown()
