"""Layout names people can read (Adrian, 2026-11-16: "how would the user know what a v# seed # is"): the server says
what the browser says (v4/frontend/src/model.ts variantName), unique within a run."""
from __future__ import annotations

from t2s_v4 import names as N

RUN = [{"packer": pk, "seed": s, "variant_id": f"{pk.lower()}-s{s}", "budget_evals": 2000, "form_factor": "3U"}
       for pk in ("V4", "V1") for s in (1, 2, 3)]


def test_named_by_packer_kind_and_try():
    assert N.layout_name("V4", 1, "v4-s1", RUN) == "Search layout, try 1 of 3"
    assert N.layout_name("V1", 2, "v1-s2", RUN) == "Builder layout, try 2 of 3"
    assert N.layout_name("V4", 2) == "Search layout, try 2"
    assert N.layout_name("V8", 1, "v8-s1", [{"packer": "V8", "seed": 1, "variant_id": "v8-s1"}]) == \
        "Packer V8 layout, try 1 of 1"


def test_every_name_in_a_run_is_different_and_says_how_it_differs():
    more = RUN + [{"packer": "V4", "seed": s, "variant_id": f"v4-s{s}-r2", "budget_evals": 10000, "form_factor": "3U"}
                  for s in (1, 2, 3)] + [{"packer": "V4", "seed": 1, "variant_id": "v4-s1-6u", "budget_evals": 2000,
                                          "form_factor": "6U"}]
    got = [N.layout_name(p["packer"], p["seed"], p["variant_id"], more) for p in more]
    assert len(set(got)) == len(got)
    assert N.layout_name("V4", 1, "v4-s1", more) == "Search layout, try 1 of 7"
    assert N.layout_name("V4", 1, "v4-s1-r2", more) == "Search layout, try 5 of 7, a longer search, 10,000 evaluations"
    assert N.layout_name("V4", 1, "v4-s1-6u", more) == "Search layout, try 4 of 7, in a 6U"
    assert "(Internally: v4-s1-r2, packer V4, seed 1.)" in N.tip("V4", 1, "v4-s1-r2", more)


def test_your_agents_layouts():
    assert N.layout_name("proposed", None, "p1") == "Your agent's layout"
    assert N.layout_name("proposed", None, "p2") == "Your agent's layout 2"
    assert N.layout_name("V4", 1, "p3") == "Your agent's layout 3"
    assert N.the("Your agent's layout 2", True) == "Your agent's layout 2" and N.the("Search layout, try 1") == \
        "the Search layout, try 1"
    assert "(Internally: p1.)" in N.tip("proposed", None, "p1")


def test_the_internal_name_is_one_step_away():
    assert N.tip("V4", 1, "v4-s1", RUN) == (
        "The search breeds better part orders and polishes the best. Each try starts from a different random point, "
        "so the three tries can end up different. (Internally: packer V4, seed 1.)")
    assert N.parse_id("v4-s1") == ("V4", 1) and N.parse_id("v4-s2-6u") == ("V4", 2) and N.parse_id("p1") is None


def test_summaries_use_the_name(v4_data):
    from t2s_v4.activity import begin_sentence
    assert N.name_in_run("run-none", "v4-s1") == "the Search layout, try 1"
    assert N.name_in_run("run-none", "p1") == "your agent's layout"
    assert begin_sentence("certify_layout", {"run_id": "run-none", "variant_id": "v1-s3"}) == \
        "Checking the Builder layout, try 3 of run run-none."


def test_stored_event_text_reads_with_the_name():
    assert N.plain_text("v4-s1 packed by V4 seed 1: 9 parts placed.", peers=RUN) == \
        "The Search layout, try 1 of 3 packed: 9 parts placed."
    assert N.plain_text("v1-s2 started packing with V1 seed 2.", peers=RUN) == \
        "The Builder layout, try 2 of 3 started packing."
    assert N.plain_text("p1 is certified: all 9 checks pass.", peers=RUN) == "Your agent's layout is certified: all 9 checks pass."
    assert N.plain_text("v1-s2 layout_validated fails. Two problems.", peers=RUN) == \
        "In the Builder layout, try 2 of 3, the layout check fails. Two problems."
    assert N.plain_text("Run finished; the best is V4 seed 2.", peers=RUN) == \
        "Run finished; the best is the Search layout, try 2 of 3."
    assert N.plain_text("No seed here.") == "No seed here."


def test_a_steps_record_stored_before_the_names_reads_with_them():
    from t2s_v4.engine import steps as S
    old = {"search": {"how": S._OLD_PACKER_HOW["V4"] + " An improvement is a layout better than every layout before."}}
    new = S.plain_packers(old)
    assert new["search"]["how"].startswith("The Search packer (internally V4, a BRKGA)")
    assert S.plain_packers(new) == new
