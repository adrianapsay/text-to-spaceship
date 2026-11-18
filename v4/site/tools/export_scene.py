"""Export one V4 run folder as a small scene file for the site's renderer (stdlib only).

    python3 v4/site/tools/export_scene.py <run folder> v4/site/tools/scene/scene.json

It reads only what the run recorded: run.json (envelope), each variant's variant.json (placements, metrics, checks),
geometry.json (rails, harness channel) and the part STLs in parts/. Each part's mesh is placed exactly as the
certifier places it: world = R_orient @ (v - centre of the STL's bounding box) + t. The script checks that result
against the world bounding box the run recorded and stops if they differ by more than 0.01 mm, so a render can never
drift from the recorded layout.
"""
from __future__ import annotations

import json
import struct
import sys
from itertools import permutations, product
from pathlib import Path


def rotations() -> list[list[list[int]]]:
    """The 24 proper axis-aligned rotations in t2s.core.rotations order (identity first, then by flattened tuple)."""
    mats = []
    for perm in permutations(range(3)):
        for signs in product((1, -1), repeat=3):
            m = [[0] * 3 for _ in range(3)]
            for row, (col, s) in enumerate(zip(perm, signs)):
                m[row][col] = s
            det = (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                   + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
            if det == 1:
                mats.append(m)
    ident = [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    mats.sort(key=lambda m: (0 if m == ident else 1, tuple(v for r in m for v in r)))
    assert len(mats) == 24
    return mats


ROT = rotations()


def read_stl(path: Path) -> list[tuple[float, float, float]]:
    """Vertices of a binary or ASCII STL, three per triangle."""
    data = path.read_bytes()
    if data[:5] == b"solid" and b"facet" in data[:512]:
        out = []
        for line in data.decode("ascii", "replace").splitlines():
            parts = line.split()
            if parts and parts[0] == "vertex":
                out.append((float(parts[1]), float(parts[2]), float(parts[3])))
        return out
    n = struct.unpack("<I", data[80:84])[0]
    out = []
    for i in range(n):
        o = 84 + i * 50 + 12
        for j in range(3):
            out.append(struct.unpack("<3f", data[o + 12 * j:o + 12 * j + 12]))
    return out


def bbox(vs):
    return [min(v[i] for v in vs) for i in range(3)], [max(v[i] for v in vs) for i in range(3)]


def place(vs, orient: int, t):
    lo, hi = bbox(vs)
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]
    r = ROT[orient]
    out = []
    for v in vs:
        d = (v[0] - c[0], v[1] - c[1], v[2] - c[2])
        out.append(tuple(r[k][0] * d[0] + r[k][1] * d[1] + r[k][2] * d[2] + t[k] for k in range(3)))
    return out


def point_box(p, lo, hi):
    q = [min(max(p[i], lo[i]), hi[i]) for i in range(3)]
    return sum((p[i] - q[i]) ** 2 for i in range(3)) ** 0.5, q


def closest(a_vs, b_vs, a_box: bool, b_box: bool):
    """Approximate closest points between two placed parts, for drawing the gap line only (the number shown is the
    certifier's). A box side is treated exactly; a mesh side by its vertices."""
    best = (1e18, None, None)
    if b_box:
        lo, hi = bbox(b_vs)
        for p in a_vs:
            d, q = point_box(p, lo, hi)
            if d < best[0]:
                best = (d, p, q)
    elif a_box:
        lo, hi = bbox(a_vs)
        for p in b_vs:
            d, q = point_box(p, lo, hi)
            if d < best[0]:
                best = (d, q, p)
    else:
        for p in a_vs[::3]:
            for q in b_vs[::3]:
                d = sum((p[i] - q[i]) ** 2 for i in range(3)) ** 0.5
                if d < best[0]:
                    best = (d, p, q)
    return best


def r3(v):
    return [round(x, 3) for x in v]


def main(run_dir: Path, out: Path) -> None:
    run = json.loads((run_dir / "run.json").read_text())
    env = run["envelope"]
    scene = {
        "format": "t2s-site-scene/1",
        "run_id": run["run_id"],
        "brief_id": run["brief"]["id"] if isinstance(run.get("brief"), dict) else None,
        "form_factor": env["form_factor"],
        "envelope": {"lo": env["lo_mm"], "hi": env["hi_mm"], "com_box_half": env["com_box_mm"]},
        "container": env.get("container"),
        "best": run.get("best_variant_id"),
        "parts": {},
        "variants": {},
    }
    meshes: dict[str, list] = {}
    for vdir in sorted((run_dir / "variants").iterdir()):
        v = json.loads((vdir / "variant.json").read_text())
        geo = json.loads((vdir / "geometry.json").read_text())
        parts = {p["part_id"]: p for p in json.loads((vdir / "parts.json").read_text())}
        if "inner" not in scene["envelope"]:
            scene["envelope"]["inner"] = geo["inner_mm"]
            statics = geo["static_boxes"]
            statics = list(statics.values()) if isinstance(statics, dict) else list(statics)  # a container has none
            scene["rails"] = [b for b in statics if b["kind"] == "rail"]
            scene["harness"] = [b for b in statics if b["kind"] == "harness"]
        placed = {}
        for pl in v["placements"]:
            pid = pl["part_id"]
            stl = run_dir / "parts" / f"{pid}.stl"
            if pid not in meshes:
                meshes[pid] = read_stl(stl)
            world = place(meshes[pid], pl["orient"], pl["position_mm"])
            lo, hi = bbox(world)
            err = max(max(abs(lo[i] - pl["world_min_mm"][i]), abs(hi[i] - pl["world_max_mm"][i])) for i in range(3))
            if err > 0.01:
                sys.exit(f"{v['variant_id']} {pid}: placed mesh misses the recorded box by {err:.3f} mm")
            placed[pid] = world
            info = parts.get(pid, {})
            if pid not in scene["parts"]:
                lo0, hi0 = bbox(meshes[pid])
                c = [(lo0[i] + hi0[i]) / 2 for i in range(3)]
                scene["parts"][pid] = {
                    "name": info.get("name", pid), "subsystem": info.get("subsystem"), "shape": info.get("shape"),
                    "mass_kg": info.get("mass_kg"), "source": info.get("source"),
                    "tris": [round(x - c[i % 3], 3) for vtx in meshes[pid] for i, x in enumerate(vtx)],
                }
        m = v["metrics"]
        gap = None
        pair = m.get("min_clearance_pair") or []
        if len(pair) == 2 and all(p in placed for p in pair):
            a, b = pair
            box = lambda pid: scene["parts"][pid]["shape"] == "idealized_box"  # noqa: E731
            d, pa, pb = closest(placed[a], placed[b], box(a), box(b))
            gap = {"a": a, "b": b, "pa": r3(pa), "pb": r3(pb), "drawn_mm": round(d, 3)}
        scene["variants"][v["variant_id"]] = {
            "packer": v["packer"], "seed": v["seed"], "certified": v["certified"], "verdict": v["verdict"],
            "checks_passed": v["checks_passed"], "checks_total": v["checks_total"],
            "failed": [c["check"] for c in v["checks"] if not c["passed"]],
            "metrics": m,
            "placements": [{"part_id": p["part_id"], "R": [x for row in ROT[p["orient"]] for x in row],
                            "t": p["position_mm"], "lo": p["world_min_mm"], "hi": p["world_max_mm"]}
                           for p in v["placements"]],
            "gap": gap, "evals_used": v.get("evals_used"),
        }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(scene, separators=(",", ":")))
    print(f"wrote {out} ({out.stat().st_size // 1024} KB, {len(scene['variants'])} variants, {len(scene['parts'])} parts)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(Path(sys.argv[1]), Path(sys.argv[2]))
