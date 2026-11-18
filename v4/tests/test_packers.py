"""The packers as data (t2s_v4.packers, list_packers): every number traced to its source, the default's reason marked
as inferred, the same answer over MCP, REST and the CLI, and the other V3 packers packed and certified like V1/V4."""
from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient

from t2s_v4 import contract as C
from t2s_v4 import packers as P
from t2s_v4 import service as S
from t2s_v4.api import app

from test_mcp_tools import mcp_call, tool


def _out() -> dict:
    out = S.call("list_packers", {})
    assert "error" not in out, out
    return out


def test_every_v3_packer_is_listed_and_runs_in_v4_matches_the_contract():
    out = _out()
    ids = [p["id"] for p in out["packers"]]
    assert ids == ["V1", "V2", "V3", "V4", "V5", "V6", "V9", "V5m", "V7", "CPSAT"]
    from t2s.bench.variants import VARIANTS
    assert set(VARIANTS) <= set(ids)                       # nothing of V3's left out
    for p in out["packers"]:
        assert p["runs_in_v4"] is (p["id"] in C.PACKERS)
        assert (p["why_not"] is None) is p["runs_in_v4"], p["id"]
        assert p["default"] is (p["id"] in ("V1", "V4"))
    assert out["default"] == ["V1", "V4"]
    assert "Only the deterministic certifier certifies" in out["certifier"]


def test_numbers_in_the_words_match_the_v3_benchmark_file():
    d = json.loads((P.paths.REPO / P.V3_FILE).read_text(encoding="utf-8"))
    ev = P.v3_evidence()
    for a, r in d["friedman"]["mean_ranks"].items():
        assert ev[a]["mean_rank"] == pytest.approx(r, abs=1e-3)
        assert P.r2(r) in P.TEXT[a]["good"] + P.TEXT[a]["bad"], a
    assert ev["V1"]["wins"] == 4 and ev["V9"]["wins"] == 3 and ev["V3"]["wins"] == 3 and ev["V2"]["wins"] == 0
    assert "4 of 16" in P.TEXT["V1"]["good"] and "3 of 16" in P.TEXT["V9"]["good"]
    assert ev["V1"]["rank_median"] == 9                    # "its median rank ... is 9 of 9"
    assert set(a for a in ev if "i2" in ev[a]) == {"V1", "V4", "V5", "V6"}
    i2 = {a: ev[a]["i2"]["median_g"] for a in ("V1", "V4", "V5", "V6")}
    assert min(i2, key=i2.get) == "V4"                     # "the lowest median score of the four packers run there"
    assert ev["V4"]["i2"]["vs_hybrid"]["verdict"] == "inconclusive"   # "could not tell it apart from the relay"
    assert max(ev, key=lambda a: ev[a]["hypervolume"] or 0) == "V9"
    assert all(e["i2"]["feasible"] == 0 for e in ev.values() if "i2" in e)


def test_the_v4_brief_numbers_come_from_the_results_file():
    d = json.loads((P.paths.REPO / P.V4_FILE).read_text(encoding="utf-8"))
    n = {"V1": [0, 0], "V4": [0, 0]}
    for r in d["records"]:
        for v in (r.get("info") or {}).get("variants") or []:
            pk = v["variant_id"].split("-")[0].upper()
            n[pk][0] += 1
            n[pk][1] += int(bool(v["certified"]))
    ev = P.v4_evidence()
    assert set(ev) == {"V1", "V4"}
    for pk, (tot, cert) in n.items():
        assert (ev[pk]["variants"], ev[pk]["certified"]) == (tot, cert)


def test_the_default_reason_says_it_is_not_written_down():
    r = _out()["default_reason"]
    assert r["written_down"] is False
    assert r["basis"] == "inferred from the evidence, not a recorded decision"
    assert r["reason"].startswith("No recorded reason exists")
    assert "builder and the search" in r["reason"]
    assert any("DEFAULT_PACKERS" in s for s in r["searched"])
    assert "never run in a frame" in r["reason"]           # V9's better mean rank is said, with why it is not used


def test_sources_are_named_and_the_nesting_benchmark_is_only_context():
    out = _out()
    src = {s["id"]: s for s in out["sources"]}
    assert src["v3-benchmark"]["file"] == P.V3_FILE and src["v4-briefs"]["file"] == P.V4_FILE
    assert "p = 0.015" in src["v3-benchmark"]["headline"]
    assert any("never evidence" in c for c in src["nesting-benchmark"]["caveats"])
    for p in out["packers"]:
        for e in p["evidence"]:
            if e["source"] == "nesting-benchmark":
                assert e["sentence"].startswith("Context only, not evidence for the "), p["id"]
                assert e["numbers"]["relative"] not in C.PACKERS


def test_the_words_are_plain_sentences_without_colon_constructions():
    out = _out()
    texts = [out["default_reason"]["reason"], out["certifier"]]
    for p in out["packers"]:
        texts += [p["how"], p["good_at"], p["bad_at"], p["why_not"] or ""]
        texts += [e["sentence"] for e in p["evidence"] if e["source"] != "nesting-benchmark" or True]
    for s in out["sources"]:
        texts += [s["headline"], *s["caveats"]]
    for t in texts:
        assert not re.search(r"[A-Za-z)]: ", t), t
    for p in out["packers"]:
        assert "flight-ready" not in json.dumps(p).lower()


def test_people_and_agents_read_plain_names_not_internal_labels():
    """No V#, I# or algorithm acronyms in the words (Adrian, 2026-11-16: "how would the user know what a v# seed #
    is"); the id and the algorithm stay in their own fields, one step away."""
    from t2s_v4 import names as N
    out = _out()
    label = re.compile(r"\b(V\d+m?|I\d|BRKGA|LAHC|NSGA-II|CP-SAT|Stage [12])\b")
    texts = [out["default_reason"]["reason"], out["certifier"]]
    for p in out["packers"]:
        assert p["name"] == N.kind(p["id"]) and not p["name"].startswith("Packer ")
        assert p["algorithm"] == N.ALGORITHMS[p["id"]]
        texts += [p["how"], p["good_at"], p["bad_at"], p["why_not"] or ""]
        texts += [e["sentence"] for e in p["evidence"] if e["source"] != "nesting-benchmark"]
    for s in out["sources"]:
        texts += [s["label"], s["headline"], *s["caveats"]]
    for t in texts:
        assert not label.search(t), t
    assert len({p["name"] for p in out["packers"]}) == len(out["packers"])


def test_names_py_and_the_frontend_name_the_packers_alike():
    from t2s_v4 import names as N
    ts = (P.paths.REPO / "v4" / "frontend" / "src" / "model.ts").read_text(encoding="utf-8")
    for pk, (name, how) in N.KINDS.items():
        assert f"{pk}: {{ name: '{name}', how: " in ts, pk
        assert how in ts and N.ALGORITHMS[pk] in ts, pk


def test_the_agent_gets_a_bounded_summary_and_one_packer_in_full():
    """Agents choked on a 160k-character answer (2026-11-16); the MCP answer is a summary, as get_steps is."""
    full = json.dumps(_out())
    s = S.call("list_packers", {"detail": "summary"})
    assert "error" not in s, s
    text = json.dumps(s)
    assert len(text) < 9000 < len(full), (len(text), len(full))
    assert [p["id"] for p in s["packers"]] == [p["id"] for p in _out()["packers"]]
    assert s["full"] is None and "packer set to one id" in s["more"]
    assert "inferred from the evidence" in s["default_reason"] and "not shown apart" in s["ties"]
    one = S.call("list_packers", {"packer": "V9"})
    assert one["detail"] == "one" and [p["id"] for p in one["packers"]] == ["V9"]
    assert one["full"]["id"] == "V9" and one["full"]["evidence"]
    assert len(json.dumps(one)) < 12000
    err = S.call("list_packers", {"packer": "V8"})
    assert err["error"]["code"] == "invalid_argument"


def test_unknown_run_and_this_run(v4_data, small_brief):
    err = S.call("list_packers", {"run_id": "run-nope"})
    assert err["error"]["code"] == "unknown_run"
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 200, "packers": ["V1", "V3"]})
    assert "error" not in out, out
    S.wait_job(out["job_id"]) if "job_id" in out else None
    lp = S.call("list_packers", {"run_id": out["run_id"]})
    run = {p["id"]: [e for e in p["evidence"] if e["source"] == "this-run"] for p in lp["packers"]}
    assert len(run["V1"]) == 1 and len(run["V3"]) == 1 and run["V4"] == []
    n = run["V3"][0]["numbers"]
    assert len(n["variants"]) == 3 and {v["variant_id"] for v in n["variants"]} == {"v3-s1", "v3-s2", "v3-s3"}
    assert run["V3"][0]["sentence"].split(" ")[1:4] == ["of", "3", "layouts"]


def test_start_run_and_generate_variants_take_the_other_packers(v4_data, small_brief):
    from t2s_v4 import names as N
    assert C.StartRunIn.model_validate({"brief": small_brief, "packers": ["V9"]}).packers == ["V9"]
    with pytest.raises(Exception):
        C.GenerateVariantsIn.model_validate({"run_id": "r", "form_factor": "3U", "packers": ["V7"]})
    with pytest.raises(Exception):
        C.StartRunIn.model_validate({"brief": small_brief, "packers": ["CPSAT"]})
    out = S.call("start_run", {"brief": small_brief, "budget_evals": 150, "packers": ["V2"]})
    assert "error" not in out, out
    run = json.loads((v4_data / "runs" / out["run_id"] / "run.json").read_text())
    assert run["packers"] == ["V2"]
    assert sorted(p.name for p in (v4_data / "runs" / out["run_id"] / "variants").iterdir()) == ["v2-s1", "v2-s2",
                                                                                                    "v2-s3"]
    g = S.call("generate_variants", {"run_id": out["run_id"], "form_factor": "3U", "seeds": 1,
                                     "packers": ["V5", "V9"], "budget_evals": 150})
    assert "error" not in g, g
    S.wait_job(g["job_id"])
    run = json.loads((v4_data / "runs" / out["run_id"] / "run.json").read_text())
    assert run["packers"] == ["V2", "V5", "V9"]           # the record lists every packer the run used
    for vid, pk in (("v2-s1", "V2"), ("v5-s1", "V5"), ("v9-s1", "V9")):
        v = S.call("get_variant", {"run_id": out["run_id"], "variant_id": vid})["variant"]
        assert v["packer"] == pk and v["status"] in ("done", "failed", "timed_out"), v
        if v["status"] == "done":
            # the one gate decides, whatever the packer: certified iff every check passed
            assert v["certified"] is (v["checks_passed"] == v["checks_total"] and v["checks_total"] > 0)
            st = S.call("get_steps", {"run_id": out["run_id"], "variant_id": vid})
            assert st["available"] and st["packer"] == pk, st
            assert f"The {N.kind(pk)} packer (internally {pk}" in st["search"]["how"]
            live = v4_data / "runs" / out["run_id"] / "variants" / vid / "steps.live.jsonl"
            assert live.is_file() and live.read_text().strip()


def test_mcp_tool_and_resource_and_rest_and_cli_give_the_same_answer(v4_data, capsys):
    err, out = tool("list_packers", {})
    assert not err and [p["id"] for p in out["packers"]] == [p["id"] for p in _out()["packers"]]
    assert out["detail"] == "summary" and len(json.dumps(out)) < 9000

    async def read(c):
        return (await c.read_resource("t2s-v4://packers")).contents[0].text
    res = json.loads(mcp_call(read))
    assert res["detail"] == "summary" and "No recorded decision" in res["default_reason"]
    with TestClient(app) as c:
        r = c.get("/api/v4/packers", headers={"X-T2S-Client": "browser"})
        assert r.status_code == 200 and r.json()["default"] == ["V1", "V4"]
        assert c.get("/api/v4/packers?run_id=run-nope").status_code == 404
    from t2s_v4 import cli
    assert cli.main(["packers"]) == 0
    text = capsys.readouterr().out
    assert "Trade-off (V9, NSGA-II (multi-objective genetic algorithm)), can run here" in text
    assert "Drop relay (V7, Height-map island hybrid), cannot run here" in text
    assert ("Why the Builder and Search packers run by default (inferred from the evidence, not a recorded "
            "decision).") in text
    assert cli.main(["packers", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["packers"][0]["id"] == "V1"


def test_mcp_instructions_name_the_packers_and_ask_for_a_reason():
    from t2s_v4 import mcp_server as M
    t = M.INSTRUCTIONS
    for pk in ("V1", "V2", "V3", "V4", "V5", "V6", "V9", "V5m", "V7", "CP-SAT"):
        assert pk in t, pk
    for name in ("Builder", "Breeder", "Climber", "Search", "Relay", "Parallel", "Trade-off", "Mixed relay",
                 "Drop relay", "Solver"):
        assert name in t, name
    assert "plain names, never by id" in t
    assert "list_packers" in t and "`reason`" in t and "only the certifier certifies" in t


def test_the_live_feed_says_what_the_agent_read():
    from t2s_v4.activity import _summary
    s = S.call("list_packers", {"detail": "summary"})
    assert _summary("list_packers", {"detail": "summary"}, s) == ("Listed 10 packers and their benchmark evidence; 7 "
                                                                  "of them can run here.")
    one = S.call("list_packers", {"packer": "V9"})
    assert _summary("list_packers", {"packer": "V9"}, one) == "Read the Trade-off packer's benchmark evidence in full."
