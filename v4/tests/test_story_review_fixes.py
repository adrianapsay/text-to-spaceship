"""Story review (2026-11-15) fixes on the server: step notes measure the centre of mass the certifier's way (item 2),
older notes are reconciled where they are read, the record says a tie instead of "best" (item 3), never claims more
than the certifier proved (item 4), and drops V3's status words from sentences people read (item 9)."""
from __future__ import annotations

from types import SimpleNamespace

from t2s_v4 import buildlog as B
from t2s_v4 import contract as C
from t2s_v4.engine import steps


def test_com_excess_is_one_axis_never_a_sum():
    # 5 mm outside along x and 10 mm along y: the certifier reports y, 10 mm (the old notes said 15)
    assert steps.com_excess([25.0, -30.0, 0.0], [20, 20, 70]) == (10.0, "y")
    assert steps.com_excess([1.0, 2.0, 3.0], [20, 20, 70]) is None
    assert steps.com_excess([90.0, 0.0, 0.0], None) is None        # a custom container with no box
    assert steps.com_excess(None, [20, 20, 70]) is None


def _imp(i, out=None, axis=None, measure="certifier"):
    return {"index": i, "evals": 10.0 * i, "cv": 1.0 if out else 0.0, "g": None if out else 1.0, "unplaced": [],
            "unmounted": [], "overflow_mm": 0.0, "com_out_mm": out, "com_out_axis": axis, "com_measure": measure}


def test_notes_name_the_axis_and_the_box():
    assert "the centre of mass 19.9 mm outside the CDS box along y." in steps._improvement_note(_imp(2, 19.86, "y"), 3)
    custom = {**_imp(2, 4.0, "x"), "com_box_name": "the brief's centre-of-mass box"}
    assert "4.0 mm outside the brief's centre-of-mass box along x" in steps._improvement_note(custom, 3)
    legacy = _imp(2, 22.2, None, measure=None)
    assert "22.2 mm outside the CDS box by the search's own estimate, all axes added" in \
        steps._improvement_note(legacy, 3)
    only_search = {**_imp(2), "cv": 0.5}
    assert "The search's own estimate still counts a rule broken" in steps._improvement_note(only_search, 3)


def _legacy_doc():
    notes = ["Improvement 1 of 3, the first layout the search tried. It still has the centre of mass 30.0 mm outside "
             "the CDS box.",
             "Improvement 2 of 3, after 20 evaluations. It still has the centre of mass 25.5 mm outside the CDS box.",
             "Improvement 3 of 3, after 30 evaluations. It still has the centre of mass 22.2 mm outside the CDS box."]
    return {"schema": "t2s-steps/1", "search": {"improvements": [{"index": i + 1, "note": n} for i, n in enumerate(notes)]}}


def test_reconcile_gives_the_last_frame_the_certifiers_number():
    fail = C.Failure(check=C.ENGINEERING_VIOLATIONS, parts=["a"], measured=39.86, limit=20.0, unit="mm",
                     hint=C.Hint(axis="-y", mm=19.86))
    out = steps.reconcile(_legacy_doc(), SimpleNamespace(failures=[fail]))
    notes = [i["note"] for i in out["search"]["improvements"]]
    assert notes[-1].endswith("It still has the centre of mass 19.9 mm outside the CDS box along y.")
    assert "22.2" not in notes[-1]
    assert notes[0].endswith("30.0 mm outside the CDS box by the search's own estimate, all axes added.")
    # a document written since is left as it is
    new = {"search": {"improvements": [{"note": "It still has the centre of mass 3.0 mm outside the CDS box along x."}]}}
    assert steps.reconcile(new, SimpleNamespace(failures=[])) is new


def test_reconcile_drops_a_com_claim_the_certifier_does_not_make():
    out = steps.reconcile(_legacy_doc(), SimpleNamespace(failures=[]))
    last = out["search"]["improvements"][-1]["note"]
    assert last == "Improvement 3 of 3, after 30 evaluations.", last


def test_plain_words_drop_v3_status_words():
    assert B.plain_words("The layout is INFEASIBLE, not VALIDATED, with 1 problem. The centre of mass sits 3 mm.") == \
        "The certifier found 1 problem with this layout. The centre of mass sits 3 mm."
    assert B.plain_words("The certifier proved it (VALIDATED, ENGINEERING-CONSTRAINED).") == "The certifier proved it."
    assert "VALIDATED" not in B.no_dash("x, VALIDATED for a plain box with no CubeSat frame rules.")
    assert B.check_label(C.LAYOUT_VALIDATED) == "Layout check"
    assert "IDEALIZED" not in B.plain_words("Every packed part is an IDEALIZED box of its catalog size (simplified shape).")
    assert B.plain_words("CDS Rev 14.1 (CP-CDS-R14.1), as t2s.core.formfactor") == "CDS Rev 14.1 (CP-CDS-R14.1)"


def test_check_status_says_does_not_apply():
    na = C.CheckResult(check=C.ENGINEERING_VIOLATIONS, passed=True, sentence="Nothing to measure.", applies=False)
    html = B.check_status(na)
    assert "Does not apply" in html and "Pass" not in html


def test_certifier_sentence_has_no_status_words():
    import inspect
    from t2s_v4.engine import certify
    src = inspect.getsource(certify.assess)
    assert "not VALIDATED" not in src and "(VALIDATED, ENGINEERING-CONSTRAINED)" not in src
    assert "VALIDATED for a plain box" not in src


def test_run_finished_note_says_a_tie_never_the_best(v4_data, small_brief):
    from t2s_v4 import service as S
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 200})
    g = S.call("get_run", {"run_id": out["run_id"], "wait_s": 0})
    note = next(e["summary"] for e in g["events"] if e["kind"] == "note" and "Run finished" in e["summary"])
    assert "the best is" not in note
    if g["verdict"] == "certified":
        rows = S.call("compare_variants", {"run_id": out["run_id"]})["rows"]
        tied = sum(1 for r in rows[1:] if (r["certified"], r["checks_passed"], r["fill_pct"]) ==
                   (rows[0]["certified"], rows[0]["checks_passed"], rows[0]["fill_pct"]))
        from t2s_v4.names import name_in_run
        assert f"{name_in_run(out['run_id'], rows[0]['variant_id'])} ranks first" in note
        assert "seed" not in note
        assert ("tied on fill" in note) == bool(tied)


def test_custom_container_notes_never_name_the_cds_box_or_brackets():
    imp = {**_imp(3), "g": 0.2, "custom": True, "com_box_name": "the brief's centre-of-mass box"}
    note = steps._improvement_note(imp, 8, prev={"cv": 1.0, "g": None})
    assert "inside the brief's centre-of-mass box" in note and "CDS" not in note and "held" not in note
    none = {**imp, "no_com_box": True}
    note = steps._improvement_note(none, 8, prev={"cv": 1.0, "g": None})
    assert note.endswith("Every part is placed, the first such layout shown. Its search score is 0.2 (lower is better).")
    cubesat = steps._improvement_note({**_imp(3), "g": 0.2}, 8, prev={"cv": 1.0, "g": None})
    assert "placed and held and the centre of mass is inside the CDS box" in cubesat


def test_record_checks_table_has_no_status_words(v4_data, small_brief):
    """The latest layout's checks table reads the layout check as Proven clear / Not proven clear, and its source
    without V3's status words (item 9)."""
    import re
    from pathlib import Path
    from t2s_v4 import service as S
    rid = S.call("start_run", {"brief": small_brief, "budget_evals": 200})["run_id"]
    page = Path(S.call("generate_build_log", {"run_id": rid})["path"]).read_text(encoding="utf-8")
    latest = page[page.index('id="latest"'):page.index('data-pane="parts"')]
    # worded from the failure payloads: proven clear, or the real cause (never "Not proven clear" for a layout whose
    # gaps are proven and whose centre of mass fails)
    m = re.search(r'<strong>Layout check</strong>.*?data-label="Measured" class="num">([^<]+)<', latest, re.S)
    assert m and (m.group(1) == "Proven clear" or m.group(1).startswith("Gaps proven clear, but ")
                  or "not placed" in m.group(1) or m.group(1)[:1].isupper()), m and m.group(1)
    assert "Not proven clear" not in latest
    for w in ("INFEASIBLE", "REJECTED", "ENGINEERING-CONSTRAINED", ">VALIDATED<", "the Stage 2 model"):
        assert w not in latest, w


def test_check_ids_read_as_labels():
    """Older run records carry check ids in the verdict reason; the record and the CLI read them as the labels the
    story uses, and a plain word that is also an id ("container") is left alone."""
    assert C.check_ids_to_labels("were layout_validated (6 of 6), engineering_violations (6 of 6).") == \
        "were layout check (6 of 6), engineering rules (6 of 6)."
    assert C.check_ids_to_labels("larger than the custom container's room") == "larger than the custom container's room"
    assert C.check_ids_to_labels("brief constraints.com_offset_max_mm") == "brief constraints.com_offset_max_mm"
