"""recommend_packers (t2s_v4.guidance): the agent informs by default, in goals, and asks at most one question, only
when the answer changes the result (docs/agent/live/PACKER-GUIDANCE-BRIEF.md). Every rule has a test here: the
no-ask default, each ask case (thin evidence, time against thoroughness, a failed run that more packing might
help), the goal and asked_already overrides, a failure no packer can fix, evidence always sourced, the default's
missing reason said, plain names only, and an answer small enough for an agent to read at once."""
from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient

from t2s_v4 import contract as C
from t2s_v4 import guidance as G
from t2s_v4 import service as S
from t2s_v4.api import app

from test_mcp_tools import tool

SIMPLE = "benchmarks/briefs/simple-3u-amateur-relay.json"            # 3 packed parts, 3U
NINE = "benchmarks/briefs/tight-fit-3u-wide-swath-imager.json"       # 9 packed parts, 3U
BOX = "benchmarks/briefs/custom-container-uav-avionics-bay.json"     # a custom container
OWN = "benchmarks/briefs/user-parts-6u-hex-sensor-imager.json"       # one user STL part, 6U
LABEL = re.compile(r"\b(V\d+m?|I\d|BRKGA|LAHC|NSGA-II|CP-SAT|Stage [12]|IQR|A12|Holm|[Ss]eeds?)\b")
MAX_CHARS = 5500


def rec(**args) -> dict:
    out = S.call("recommend_packers", args)
    assert "error" not in out, out
    C.RecommendPackersOut.model_validate(out)
    return out


def words(out: dict) -> list[str]:
    """Everything a person or an agent reads as text (ids and numbers stay in their own fields)."""
    t = [out["reason"], out["ask_rule"], *out["caveats"], out["default_reason"] or ""]
    t += [e["says"] for e in out["evidence"]]
    if out["plan"]:
        t += [out["plan"]["time"], *out["plan"]["names"]]
    if out["ask"]:
        t += [out["ask"]["question"], out["ask"]["why"]]
        t += [x for o in out["ask"]["options"] for x in (o["answer"], o["changes"], o["reason"])]
    return t


def check_honest(out: dict) -> None:
    for t in words(out):
        assert not LABEL.search(t), t
        assert not re.search(r"[A-Za-z)]: ", t), t                  # natural sentences, no "Label: explanation"
    for e in out["evidence"]:
        assert e["file"] and e["label"] and e["says"].endswith("."), e
        assert e["numbers"], e                                       # every claim carries its numbers
    assert any("nesting benchmark" in c and "context only" in c for c in out["caveats"])
    assert any("only the certifier certifies" in c for c in out["caveats"])
    assert len(json.dumps(out, indent=2)) < MAX_CHARS, len(json.dumps(out, indent=2))   # as the MCP text reads


# ============================================================================================ inform by default
def test_a_small_cubesat_brief_gets_the_default_pair_and_no_question():
    out = rec(brief=SIMPLE)
    assert out["ask"] is None and out["plan"]["op"] == "start_run"
    assert out["plan"]["packers"] == ["V1", "V4"] and out["plan"]["names"] == ["Builder", "Search"]
    assert out["plan"]["budget_evals"] == 2000 and out["plan"]["layouts"] == 6
    assert out["reason"].startswith("Packing with the Builder and the Search") and "too small to call" in out["reason"]
    assert out["ask_rule"].startswith("No question") and "0.4 %" in out["ask_rule"]
    assert out["features"] == {"packs_in": "3U", "packed_parts": 3, "own_shapes": 0, "covered": True,
                               "not_covered": []}
    check_honest(out)


def test_the_default_is_honest_that_its_reason_is_not_recorded():
    out = rec(brief=SIMPLE)
    assert out["default_reason"].startswith("No recorded decision says why the Builder and the Search")
    assert "inferred" in out["default_reason"]
    frame = next(e for e in out["evidence"] if "CubeSat frame" in e["says"])
    n = frame["numbers"]
    assert n["search_vs_relay"].startswith("inconclusive, A12 0.34")  # a tie is called a tie
    med = n["median_score_lower_is_better"]
    assert set(med) == {"Search", "Relay", "Parallel", "Builder"}
    assert min(med, key=lambda k: float(med[k].split()[0])) == "Search"
    assert all("middle half" in v for v in med.values())              # the spread with every median
    assert n["runs_with_no_broken_rule"] == "0 of 40" and "None of the 40 runs" in frame["says"]


def test_the_time_estimate_names_its_source():
    t = rec(brief=SIMPLE)["plan"]["time"]
    lo, mid, hi = G.default_run_seconds()
    assert t.startswith("This is the default run") and f"{lo:.0f} to {hi:.0f} s" in t and "brief benchmark" in t


# ============================================================================================ ask: time
def test_more_than_eight_parts_asks_quick_or_thorough():
    out = rec(brief=NINE)
    assert out["plan"] is None and out["features"]["packed_parts"] == 9
    q = out["ask"]
    assert q["question"].startswith("Do you want a quick answer") and "2.5 times as long" in q["question"]
    assert "8.1 %" in q["why"] and "0.4 %" in q["why"]                # the measured gains, 12 parts against 8
    quick, thorough = q["options"]
    assert quick["plan"]["packers"] == ["V1", "V4"] and quick["plan"]["budget_evals"] == 2000
    assert thorough["plan"]["packers"] == ["V4", "V5"] and thorough["plan"]["budget_evals"] == 5000
    assert thorough["plan"]["wall_limit_s"] == G.THOROUGH_WALL_S
    assert any("A longer search paid off" in e["says"] for e in out["evidence"])
    check_honest(out)


def test_the_gains_come_from_the_benchmark_curves():
    g = G.budget_gain()
    assert set(g) == {8, 12, 19} and g[8] < 1 < g[12] < g[19]


def test_a_goal_the_user_named_is_never_asked_again():
    th = rec(brief=NINE, goal="thorough")
    assert th["ask"] is None and th["plan"]["packers"] == ["V4", "V5"] and th["plan"]["budget_evals"] == 5000
    assert th["ask_rule"] == "No question, because the user asked for a thorough search."
    q = rec(brief=NINE, goal="quick")
    assert q["ask"] is None and q["plan"]["packers"] == ["V1", "V4"]
    cmp_ = rec(brief=NINE, goal="compare")
    assert cmp_["ask"] is None and cmp_["plan"]["packers"] == list(C.PACKERS) and cmp_["plan"]["layouts"] == 21
    for o in (th, q, cmp_):
        check_honest(o)


def test_one_question_per_session():
    out = rec(brief=NINE, asked_already=True)
    assert out["ask"] is None and out["plan"]["packers"] == ["V1", "V4"]
    assert "already asked" in out["ask_rule"]


# ============================================================================================ ask: thin evidence
def test_a_custom_box_asks_whether_to_try_more_packers():
    out = rec(brief=BOX)
    assert out["features"]["packs_in"] == "custom" and out["features"]["covered"] is False
    q = out["ask"]
    assert q["question"].startswith("Our benchmarks don't cover a custom box like this. Should I try more packers?")
    more, usual = q["options"]
    assert more["plan"]["packers"] == ["V1", "V4", "V5", "V9"] and usual["plan"]["packers"] == ["V1", "V4"]
    assert any(e["says"].startswith("Without a frame") for e in out["evidence"])   # the free-standing evidence
    check_honest(out)


def test_the_users_own_shapes_ask_too():
    out = rec(brief=OWN)
    assert out["features"]["own_shapes"] == 1 and "shapes like yours" in out["ask"]["question"]
    assert any("6U the evidence is this app's brief benchmark alone" in c for c in out["caveats"])
    check_honest(out)


def test_more_parts_than_the_benchmark_covered_is_thin_evidence():
    f = G._features("12U", [type("P", (), {"category": "camera"})()] * 24)
    assert f.covered is False and "24 packed parts" in f.not_covered[0]
    out = G._for_brief(f, None, False, "x").model_dump(mode="json")
    assert "24 parts" in out["ask"]["question"]                     # thin evidence goes before the time question
    check_honest(out)


def test_thin_evidence_after_a_question_is_a_caveat_not_a_second_question():
    out = rec(brief=BOX, asked_already=True)
    assert out["ask"] is None and out["plan"]["packers"] == ["V1", "V4"]
    assert any("don't cover a custom box" in c and "already asked" in c for c in out["caveats"])


def test_thin_evidence_with_a_goal_is_said_as_a_caveat():
    out = rec(brief=BOX, goal="thorough")
    assert out["ask"] is None and out["plan"]["packers"] == ["V4", "V5", "V9"]
    assert any("thin evidence" in c for c in out["caveats"])


def test_one_part_runs_the_builder_alone():
    f = G._features("3U", [type("P", (), {"category": "camera"})()])
    out = G._for_brief(f, "thorough", False, "x")
    assert out.plan.packers == ["V1"] and out.ask is None and "two parts" in out.reason


# ============================================================================================ after a run
@pytest.fixture
def small_run(v4_data, small_brief):
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 60})
    assert "error" not in out, out
    S.wait_job(out["job_id"])
    return out["run_id"]


def _fail_every_layout(rid: str, check: str, choose: bool = False) -> None:
    from t2s_v4.runs import RunDir
    rd = RunDir(rid)
    for vid in rd.variant_ids():
        v = rd.read_variant(vid)
        checks = [c.model_copy(update={"passed": False, "sentence": "Failed for this test."}) if c.check == check
                  else c for c in v.checks]
        if not any(c.check == check for c in checks):
            checks.append(C.CheckResult(check=check, passed=False, sentence="Failed for this test."))
        n = sum(c.passed for c in checks)
        rd.write_variant(v.model_copy(update={"checks": checks, "checks_passed": n, "checks_total": len(checks),
                                              "certified": False, "verdict": "not_certified"}))
    run = rd.read_run()
    brief = dict(run.brief, form_factor="choose") if choose else run.brief
    rd.update_run(verdict="no_certified_layout", verdict_reason="None of the layouts passed every check.",
                  best_variant_id=None, brief=brief)


def test_a_certified_run_needs_no_more_packing(small_run):
    run = S.call("get_run", {"run_id": small_run})
    out = rec(run_id=small_run)
    if run["verdict"] == "certified":
        assert out["plan"] is None and out["ask"] is None and "already has a certified layout" in out["reason"]
    assert out["evidence"][0]["source"] == "this-run" and out["evidence"][0]["label"] == "This run"


def test_a_layout_failure_asks_search_more_larger_size_or_stop(small_run):
    _fail_every_layout(small_run, C.ALL_PARTS_PLACED, choose=True)
    out = rec(run_id=small_run)
    q = out["ask"]
    assert out["plan"] is None and q["question"].startswith("No layout passed every check.")
    answers = [o["answer"] for o in q["options"]]
    assert answers == ["Search longer with the best packers", "Try a 6U", "Stop here"]
    more, bigger, stop = q["options"]
    assert more["plan"]["op"] == "generate_variants" and more["plan"]["packers"] == ["V4", "V5"]
    assert more["plan"]["budget_evals"] == 5000 and more["plan"]["form_factor"] == "3U"
    assert bigger["plan"]["form_factor"] == "6U" and stop["plan"] is None
    check_honest(out)
    # the same run once a question was asked: the plan, no second question
    again = rec(run_id=small_run, asked_already=True)
    assert again["ask"] is None and again["plan"]["packers"] == ["V4", "V5"]


def test_no_larger_size_when_the_brief_fixes_it(small_run):
    _fail_every_layout(small_run, C.ALL_PARTS_PLACED)
    assert [o["answer"] for o in rec(run_id=small_run)["ask"]["options"]] == ["Search longer with the best packers",
                                                                            "Stop here"]


def test_a_failure_no_layout_can_fix_gets_no_question_and_no_plan(small_run):
    _fail_every_layout(small_run, C.MAX_MASS)
    out = rec(run_id=small_run)
    assert out["plan"] is None and out["ask"] is None
    assert out["reason"].startswith("No packer can fix this run, because the total mass check fails in every layout")


def test_exactly_one_of_brief_and_run():
    for args in ({}, {"brief": SIMPLE, "run_id": "run-x"}):
        assert S.call("recommend_packers", args)["error"]["code"] == "invalid_argument"
    assert S.call("recommend_packers", {"run_id": "run-nope"})["error"]["code"] == "unknown_run"
    bad = S.call("recommend_packers", {"brief": {"format": "t2s-brief/1"}})
    assert bad["error"]["code"] == "invalid_brief"


# ============================================================================================ three surfaces
def test_mcp_rest_and_cli_give_the_same_answer(v4_data, capsys):
    want = rec(brief=NINE)
    err, out = tool("recommend_packers", {"brief": NINE, "reason": "Choosing packers for the imager."})
    assert not err and out == want
    lines = [json.loads(x) for x in (v4_data / "activity.jsonl").read_text().splitlines()]
    last = [x for x in lines if x["op"] == "recommend_packers"][-1]
    assert last["via"] == "mcp" and last["reason"] == "Choosing packers for the imager."
    assert last["summary"].startswith("Suggested asking the user one question before packing.")
    r = TestClient(app).post("/api/v4/packers/recommend", json={"brief": NINE})
    assert r.status_code == 200 and r.json() == want
    from t2s_v4 import cli
    assert cli.main(["packers", "recommend", NINE, "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == want
    assert cli.main(["packers", "recommend", SIMPLE]) == 0
    text = capsys.readouterr().out
    assert text.startswith("Packing with the Builder and the Search") and "--packers V1,V4 --budget 2000" in text
    assert cli.main(["packers", "recommend"]) == 2


def test_the_mcp_instructions_say_when_to_ask():
    from t2s_v4 import mcp_server as M
    i = M.INSTRUCTIONS
    assert "call recommend_packers" in i and "before start_run" in i
    assert "at most one packing question per design session" in i and "Never invent evidence" in i
    assert "in goals, not algorithm names" in i


@pytest.mark.parametrize("brief", [SIMPLE, NINE, BOX, OWN, "benchmarks/briefs/custom-container-flatsat-lab-case.json",
                                   "benchmarks/briefs/tight-fit-3u-battery-bank-relay.json"])
@pytest.mark.parametrize("goal", [None, "quick", "thorough", "compare"])
def test_what_people_read_has_no_ids_seeds_or_statistics_jargon(brief, goal):
    """A real agent (2026-11-16) passed on "Builder (V1)" and "A12 0.34, Holm p 0.084" to the user. The fields it
    reads aloud (reason, ask, caveats, plain evidence, plan names and time) carry none of them; ids stay in
    plan.packers and the statistics in evidence.numbers, for when the user asks."""
    for asked in (False, True):
        out = rec(brief=brief, goal=goal, asked_already=asked)
        for t in words(out):
            assert not LABEL.search(t), (brief, goal, t)
