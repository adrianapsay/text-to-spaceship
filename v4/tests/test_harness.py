"""route_harness's router (engine/harness.py) on small layouts whose answer is known, and the pipeline's Cables group."""
import numpy as np

from t2s_v4 import contract as C
from t2s_v4.engine.harness import route
from t2s_v4.pipeline import harness_items


def _geo(world, statics=None, lo=(-50, -50, -50), hi=(50, 50, 50)):
    return {"inner_mm": {"lo": list(lo), "hi": list(hi)}, "world": world, "static_boxes": statics or {}}


def _clear(path, box, margin):
    """Every segment of an axis-aligned path keeps `margin` from the box (checked on points 0.5 mm apart)."""
    lo, hi = np.asarray(box[0], float), np.asarray(box[1], float)
    for a, b in zip(path[:-1], path[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float)
        for t in np.linspace(0, 1, int(np.abs(b - a).sum() / 0.5) + 2):
            p = a + t * (b - a)
            d = np.linalg.norm(np.maximum(np.maximum(lo - p, 0), p - hi))
            if d < margin - 1e-6:
                return False
    return True


def test_a_cable_goes_around_a_part_in_its_way():
    a, b = [[-45, -10, -10], [-35, 10, 10]], [[35, -10, -10], [45, 10, 10]]
    wall = [[-5, -45, -45], [5, 45, 45]]           # a slab between them, open only near the walls of the box
    r = route(_geo({"a": a, "b": b, "wall": wall}), [{"id": "x", "from": "a", "to": "b", "kind": "data", "wires": 3}])
    x = r["routes"][0]
    assert x["routed"] and x["problem"] is None
    path = x["path_mm"]
    assert _clear(path[1:-1], wall, 1.0)            # the cube centres keep the clearance from the part in the way
    assert x["length_mm"] > 70 + 2 * 30             # straight through would be 70 mm; it must climb past the slab
    assert np.allclose(np.clip(path[0], *np.asarray(a, float)), path[0])     # it starts on a's surface
    assert np.allclose(np.clip(path[-1], *np.asarray(b, float)), path[-1])   # and ends on b's


def test_cables_prefer_the_channel_and_are_straightened():
    # a slab between the parts leaves two openings of the same length, one through the channel (+y) and one not (-y)
    a, b = [[-45, -10, -10], [-35, 10, 10]], [[35, -10, -10], [45, 10, 10]]
    slab = {"s": {"kind": "rail", "lo": [-5, -38, -50], "hi": [5, 38, 50]}}
    ch = {"h": {"kind": "harness", "lo": [-50, 40, -50], "hi": [50, 50, 50]}}
    r = route(_geo({"a": a, "b": b}, {**slab, **ch}),
              [{"id": "x", "from": "a", "to": "b", "kind": "power", "wires": 2}])
    x = r["routes"][0]
    assert x["routed"] and x["in_channel_mm"] > 0
    assert max(p[1] for p in x["path_mm"]) > 40          # it went round the slab through the channel
    assert len(x["path_mm"]) <= 8                        # a few straight runs, not a staircase
    assert r["channel_wires_max"] == 2 and r["channel_thickness_mm"] == 10.0


def test_a_part_boxed_in_is_reported_not_drawn():
    a = [[-10, -10, -10], [10, 10, 10]]
    cage = {f"c{k}": {"kind": "rail", "lo": lo, "hi": hi} for k, (lo, hi) in enumerate([
        ([-20, -20, -20], [20, 20, -12]), ([-20, -20, 12], [20, 20, 20]), ([-20, -20, -20], [-12, 20, 20]),
        ([12, -20, -20], [20, 20, 20]), ([-20, -20, -20], [20, -12, 20]), ([-20, 12, -20], [20, 20, 20])])}
    b = [[35, 35, 35], [45, 45, 45]]
    r = route(_geo({"a": a, "b": b}, cage), [{"id": "x", "from": "a", "to": "b", "kind": "data", "wires": 3}])
    x = r["routes"][0]
    assert not x["routed"] and x["path_mm"] == [] and x["length_mm"] is None and x["problem"]


def _run():
    return C.RunRecord.model_construct(parts=[])


def test_the_cables_group_says_what_is_routed_and_what_is_not():
    h = {"clear_mm": 1.0, "channel_thickness_mm": 10.0, "channel_wires_max": 5, "assumptions": ["x (ASSUMED)"],
         "not_routed": ["Solar panel: outside the frame, where the layout does not place it"],
         "routes": [{"id": "p", "from": "a", "to": "b", "kind": "power", "interface": "5 V", "wires": 2,
                     "routed": True, "length_mm": 120.0, "in_channel_mm": 80.0, "path_mm": [[0, 0, 0], [1, 0, 0]]},
                    {"id": "d", "from": "a", "to": "c", "kind": "data", "interface": "I2C", "wires": 3,
                     "routed": False, "problem": "no free path between the two parts", "path_mm": []}]}
    items, sentence = harness_items(h, _run())
    by = {i.key: i for i in items}
    assert by["harness:routed"].status == "fail" and by["harness:routed"].value == "1 of 2"
    assert "no free path" in by["harness:routed"].sentence
    assert by["harness:length"].value == 0.12 and by["harness:bundle"].status == "pass"   # 5 data wires, about 2 mm
    assert by["harness:bundle"].value < 10.0 and by["harness:mass"].value > 0
    assert by["harness:outside"].status == "not_checked" and "not routed" in by["harness:outside"].sentence
    assert by["harness:routed"].checked_by is not None and "scikit-image" in {s.name for s in
                                                                            by["harness:routed"].checked_by.software}
    none, _ = harness_items(None, _run())
    assert [i.status for i in none] == ["not_checked"]
