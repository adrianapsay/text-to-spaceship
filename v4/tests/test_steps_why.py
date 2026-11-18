"""engine.why: plain "why here" facts per placement, from recorded poses only (packing steps brief, 2026-11-16)."""
from __future__ import annotations

import re

import pytest
from t2s_v4 import contract as C
from t2s_v4.engine import why as W


def _frame(pid, lo, hi, orient=0, note=""):
    return {"part_id": pid, "note": note or f"{pid} goes in.",
            "pose": {"part_id": pid, "orient": orient, "position_mm": [(a + b) / 2 for a, b in zip(lo, hi)],
                     "world_min_mm": lo, "world_max_mm": hi}}


def _doc(frames):
    return {"schema": "t2s-steps/1", "available": True, "reason": None, "packer": "V4", "seed": 1, "budget_evals": 300,
            "placement": {"order": [f["part_id"] for f in frames], "is_decoder_order": True, "how": "x",
                          "frames": frames},
            "search": {"evals_total": 0, "improvements": [], "recorded": 0, "kept": 0, "dropped": 0, "how": "x"}}


BAY = {"inner_mm": {"lo": [-150.0, -100.0, -60.0], "hi": [150.0, 100.0, 60.0]},
       "container": {"inner_mm": [300, 200, 120], "part_gap_mm": 3.0, "wall_gap_mm": 1.2}, "meta": {"mounts": {}}}


def test_custom_container_touches_turned_and_length():
    a = _frame("radio", [-148.798, -98.798, -58.798], [-100.0, -50.0, -48.0], orient=5)
    b = _frame("battery", [-96.998, -98.798, -58.798], [0.0, 0.0, -20.0])          # 3.002 mm beside the radio
    c = _frame("gnss", [-148.798, -46.998, -58.798], [-110.0, 0.0, -50.0])         # beside the radio along y
    out = W.explain(_doc([a, b, c]), BAY, {"radio": "GomSpace NanoCom AX100", "battery": "GomSpace NanoPower BPX "
                                           "(battery pack)", "gnss": "SkyFox piNAV"})
    fa, fb, fc = (f["why"] for f in out["placement"]["frames"])
    assert fa["turned"] and not fb["turned"]
    # walls named as the default view shows them (story.ts WALL_WORDS); the axis stays in `side`, the detail
    assert {(t["name"], t["side"]) for t in fa["touches"]} == {("the floor", "-z"), ("the far left wall", "-x"),
                                                                ("the near left wall", "-y")}
    assert fa["sentence"] == ("Rests on the floor, against the far left and near left walls. It sets the used length at "
                              "12.0 of 120.0 mm.")
    # turned is a fact in the detail, never in the sentence (V3 reports a turned pose for nearly every 3U part)
    assert "turned" not in fa["sentence"].lower() and "catalog orientation" not in fa["sentence"]
    assert not any(re.search(r"[+-][xyz]\b", f["why"]["sentence"]) for f in out["placement"]["frames"])
    assert ("the GomSpace NanoCom AX100", "-x") in {(t["name"], t["side"]) for t in fb["touches"]}
    assert "beside the GomSpace NanoCom AX100" in fb["sentence"]
    assert "raises the used length from 12.0 to 40.0 mm" in fb["sentence"]
    assert "fits within the used length, which stays 40.0 mm" in fc["sentence"]
    assert fb["length_before_mm"] == pytest.approx(12.0) and fb["limit_mm"] == pytest.approx(120.0)
    assert fa["bracket"] is None and "bracket" not in fa["sentence"]
    assert out["placement"]["shift"] is None and "bracket" not in out["placement"]["rule"]
    assert "3 mm between parts" in out["placement"]["rule"]
    C.StepPlacement.model_validate(out["placement"])


def test_a_part_further_than_the_gap_does_not_touch():
    a = _frame("a", [-148.798, -98.798, -58.798], [-100.0, -50.0, -48.0])
    b = _frame("b", [-96.0, -98.798, -58.798], [0.0, 0.0, -20.0])                   # 4.0 mm away: not touching
    out = W.explain(_doc([a, b]), BAY, {})
    assert all(t["what"] != "part" for t in out["placement"]["frames"][1]["why"]["touches"])


CUBESAT = {"inner_mm": {"lo": [-48.0, -48.0, -168.25], "hi": [48.0, 48.0, 168.25]}, "container": None,
           "static_boxes": {"rail-x+y": {"kind": "rail", "lo": [-50.0, 41.5, -168.25], "hi": [-41.5, 50.0, 168.25]},
                            "bracket:x": {"kind": "bracket", "lo": [0, 0, 0], "hi": [1, 1, 1]}},
           "pairs": [{"a": "obc", "b": "gnss", "required_mm": 2.2}, {"a": "obc", "b": "rail-x+y", "required_mm": 1.2}],
           "meta": {"com_shift_mm": 48.611, "mounts": {
               "obc": {"ok": True, "how": "direct (M3 fasteners + spacer washers) to the +y wall (3.0 mm)"},
               "gnss": {"ok": True, "how": "machined spacer block to the corner rail -x+y (-x) (9.5 mm)"},
               "cam": {"ok": False, "how": "no wall, end plate or corner rail within 30 mm in front of its mounting "
                                           "side (+x) — not within reach"}}}}


def test_cubesat_shift_end_plate_rail_and_brackets():
    s = 48.611
    obc = _frame("obc", [-40.298, 37.898, -167.05 + s], [24.702, 44.998, -127.05 + s], orient=2)
    gnss = _frame("gnss", [-30.0, 20.0, -124.85 + s], [10.0, 42.0, -100.0 + s])     # on the obc, 2.2 mm above
    cam = _frame("cam", [20.0, -40.0, -167.05 + s], [40.0, -20.0, -60.0 + s])
    out = W.explain(_doc([obc, gnss, cam]), CUBESAT, {"obc": "GomSpace NanoMind A3200", "gnss": "Spacemanic Celeste"})
    fo, fg, fc = (f["why"] for f in out["placement"]["frames"])
    assert fo["decoded_min_mm"][2] == pytest.approx(-167.05) and fo["decoded_max_mm"][2] == pytest.approx(-127.05)
    assert {(t["what"], t["side"]) for t in fo["touches"]} == {("end_plate", "-z"), ("rail", "-x")}
    assert fo["turned"] and fo["sentence"].startswith("Rests on the bottom end plate, against a corner rail.")
    assert fo["bracket"] == {"ok": True, "to": "the far right wall", "type": "direct (M3 fasteners + spacer washers)",
                             "gap_mm": 3.0, "how": "direct (M3 fasteners + spacer washers) to the far right wall (3.0 mm)",
                             "target": "+y wall"}
    assert fo["sentence"].endswith("of 336.5 mm, and its bracket reaches the far right wall.")
    assert fo["bracket"]["target"] == "+y wall"        # the axis, kept in a structured field only
    assert ("the GomSpace NanoMind A3200", "-z") in {(t["name"], t["side"]) for t in fg["touches"]}
    assert fg["sentence"].startswith("Rests on the GomSpace NanoMind A3200")
    assert fg["bracket"]["to"] == "a corner rail"
    assert fc["bracket"]["ok"] is False and fc["sentence"].endswith("though no bracket can reach it there.")
    assert fc["bracket"]["how"] == ("no wall, end plate or corner rail within 30 mm in front of its mounting side "
                                    "(toward the near right wall) — not within reach")
    sh = out["placement"]["shift"]
    assert sh["mm"] == pytest.approx(s) and sh["moved"] == ["obc", "gnss", "cam"]
    assert "48.6 mm together toward the top end plate" in sh["sentence"] and "where the packer first put it" in sh["sentence"]
    assert "no bracket can reach" in out["placement"]["rule"] and "2.2 mm between parts" in out["placement"]["rule"]
    C.StepPlacement.model_validate(out["placement"])


def test_pc104_stack_boards_do_not_shift():
    stack = _frame("pcb", [-40.0, -40.0, -167.05], [40.0, 40.0, -165.0], note="First of 2. PCB goes in with the "
                   "PC/104 stack (board 1 of 1), from z -167.1 to -165.0 mm.")
    out = W.explain(_doc([stack]), CUBESAT, {})
    w = out["placement"]["frames"][0]["why"]
    assert w["decoded_min_mm"] == stack["pose"]["world_min_mm"] and "PC/104 rods hold it" in w["sentence"]
    assert "but the PC/104 stack boards" in out["placement"]["shift"]["sentence"]
    assert out["placement"]["shift"]["moved"] == []


def test_unchanged_without_frames_geometry_or_when_already_explained():
    d = _doc([])
    assert W.explain(d, BAY, {}) is d
    d = _doc([_frame("a", [-148.798, -98.798, -58.798], [-100.0, -50.0, -48.0])])
    assert W.explain(d, None, {}) is d
    once = W.explain(d, BAY, {})
    assert W.explain(once, BAY, {}) is once


def test_short_name():
    assert W.short_name("Xiphos (Epiq Solutions) Q7 processor card (flight model Q7S)") == "Xiphos Q7 processor card"
    assert W.short_name("XCAM (XCAM Scientific) C3D CubeSat Camera") == "XCAM C3D CubeSat Camera"


def test_frame_notes_name_the_bracket_wall_in_plain_words():
    assert W.plain_note("Fourth of 5. AX100 goes in from z -118.4 to -78.4 mm, fixed to the -x wall.", False) == \
        "Fourth of 5. AX100 goes in from z -118.4 to -78.4 mm, fixed to the far left wall."
    assert W.plain_note("First of 2. X goes in from z 1.0 to 2.0 mm, fixed to the corner rail +x+y (-x).", False) == \
        "First of 2. X goes in from z 1.0 to 2.0 mm, fixed to a corner rail."
    assert W.plain_note("First of 2. X goes in from z 1.0 to 2.0 mm.", False) == "First of 2. X goes in from z 1.0 to 2.0 mm."
    once = W.plain_note("First of 2. X goes in from z 1.0 to 2.0 mm, fixed to the +y wall.", False)
    assert W.plain_note(once, False) == once == "First of 2. X goes in from z 1.0 to 2.0 mm, fixed to the far right wall."
    assert W.WALL_WORDS == {"-y": "near left wall", "+x": "near right wall", "+y": "far right wall", "-x": "far left wall"}


def test_plain_axes_in_mount_lines():
    assert W.plain_axes("machined spacer block to the corner rail -x+y (+y) (9.5 mm)") == \
        "machined spacer block to a corner rail (9.5 mm)"
    assert W.plain_axes("PC/104 rods with spacer tubes to the -z end plate (12.0 mm)") == \
        "PC/104 rods with spacer tubes to the bottom end plate (12.0 mm)"
