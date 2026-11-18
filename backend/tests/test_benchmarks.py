"""The design-brief benchmark (benchmarks/): brief format and schema, the brief files, the runner's headline with a
fake backend, and the V3 adapter's mapping with a mocked client. No test needs the app running or an API key."""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

import pytest
from pydantic import ValidationError

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from benchmarks import brief as B
from benchmarks.backends import base
from benchmarks.backends.base import BriefTimeout, CheckResult, Outcome
from benchmarks.backends.v3 import V3Backend, plan_slots, slot_categories, unsupported_reason
from benchmarks.runner import run_benchmark, score, summary_markdown

CATALOG_DIR = REPO / "backend" / "src" / "t2s" / "builder" / "catalog" / "data"


def mk(id="b1", feasible=True, **kw) -> B.Brief:
    data = {"id": id, "title": f"Brief {id}", "category": "simple" if feasible else "infeasible", "difficulty": 1,
            "mission_summary": "A 3U CubeSat that relays amateur radio messages.", "form_factor": "3U",
            "expected": {"feasible": feasible, "reason": "" if feasible else "too heavy"}}
    data.update(kw)
    return B.Brief.model_validate(data)


def catalog_ids() -> dict[str, dict]:
    out = {}
    for f in CATALOG_DIR.glob("*.json"):
        d = json.loads(f.read_text())
        rows = d if isinstance(d, list) else d.get("components", [])
        for c in rows:
            out[c["id"]] = c
    return out


# ============================================================================================ format
def test_round_trip_keeps_every_part_kind():
    b = mk(required_parts=[{"catalog_id": "simera-sense-multiscape50", "qty": 1, "slot": "payload"},
                           {"library_id": "gomspace-nanocom-ax100", "qty": 2, "subsystem": "comms"},
                           {"stl_path": "data/synthetic/box.stl", "mass_g": 120.5, "name": "My box"}],
           constraints={"max_mass_kg": 4, "com_offset_max_mm": 20, "min_clearance_mm": 1.0,
                        "required_subsystems": ["comms", "power"]},
           preferences={"cost_performance": 0.2, "lifetime_years": 2, "note": "cheap"})
    again = B.Brief.model_validate_json(b.model_dump_json())
    assert again == b
    kinds = [type(p) for p in again.required_parts]
    assert kinds == [B.CatalogPart, B.LibraryPart, B.UserPart]
    assert again.format == B.FORMAT


@pytest.mark.parametrize("change, why", [
    ({"expected": {"feasible": False, "reason": ""}, "category": "infeasible"}, "reason"),
    ({"category": "infeasible"}, "go together"),
    ({"form_factor": "4U"}, "form_factor"),
    ({"difficulty": 6}, "difficulty"),
    ({"id": "Has Spaces"}, "id"),
    ({"surprise": 1}, "surprise"),
    ({"required_parts": [{"stl_path": "/abs/part.stl", "mass_g": 1, "name": "x"}]}, "repo-relative"),
    ({"required_parts": [{"stl_path": "../out.stl", "mass_g": 1, "name": "x"}]}, "repo-relative"),
    ({"required_parts": [{"stl_path": "a/part.step", "mass_g": 1, "name": "x"}]}, ".stl"),
    ({"required_parts": [{"stl_path": "a/p.stl", "mass_g": 0, "name": "x"}]}, "mass_g"),
    ({"required_parts": [{"catalog_id": "x", "library_id": "y"}]}, "required_parts"),
    ({"constraints": {"required_subsystems": ["teleporter"]}}, "required_subsystems"),
])
def test_invalid_briefs_are_refused(change, why):
    with pytest.raises(ValidationError, match=why):
        mk(**change)


def test_committed_schema_is_current():
    assert B.SCHEMA_PATH.exists(), "run: uv run --frozen python ../benchmarks/brief.py --write-schema"
    assert B.SCHEMA_PATH.read_text(encoding="utf-8") == B.schema_text(), \
        "brief.schema.json is stale; run: uv run --frozen python ../benchmarks/brief.py --write-schema"


def test_schema_shape():
    s = B.schema()
    assert s["$schema"].endswith("2020-12/schema")
    for k in ("id", "title", "category", "difficulty", "mission_summary", "form_factor", "expected"):
        assert k in s["required"]
    parts = s["properties"]["required_parts"]["items"]["anyOf"]
    assert {"CatalogPart", "LibraryPart", "UserPart"} == {p["$ref"].split("/")[-1] for p in parts}
    assert s["properties"]["form_factor"]["enum"] == ["1U", "1.5U", "2U", "3U", "6U", "12U", "choose"]


def test_write_schema(tmp_path):
    p = B.write_schema(tmp_path / "s.json")
    assert json.loads(p.read_text())["title"].startswith("T2S design brief")


# ============================================================================================ brief files
BRIEF_FILES = B.brief_paths()


def test_there_are_example_briefs():
    briefs = B.load_all()
    assert any(b.expected.feasible for b in briefs) and any(not b.expected.feasible for b in briefs)


@pytest.mark.parametrize("path", BRIEF_FILES, ids=[p.stem for p in BRIEF_FILES])
def test_brief_file_is_valid(path):
    b = B.load_brief(path)
    assert path.stem == b.id
    known = catalog_ids()
    slots = slot_categories()
    for p in b.required_parts:
        if isinstance(p, B.CatalogPart):
            assert p.catalog_id in known, f"{p.catalog_id} is not in the Builder catalog"
            if p.slot:
                assert p.slot in slots
                assert known[p.catalog_id]["category"] in slots[p.slot]
        elif isinstance(p, B.UserPart):
            assert (REPO / p.stl_path).is_file(), f"{p.stl_path} does not exist"
        elif p.slot:
            assert p.slot in slots
    vocab = {v for k, v in vars(base).items() if k.isupper() and isinstance(v, str)}
    assert set(b.expected.failing_checks) <= vocab


# ============================================================================================ runner
class FakeBackend:
    name = "fake"
    version = "0"
    model = "fake-model"

    def __init__(self, plan: dict):
        self.plan = plan
        self.calls: list[str] = []

    def describe(self) -> dict:
        return {"name": self.name}

    def run_brief(self, brief, deadline):
        self.calls.append(brief.id)
        r = self.plan[brief.id]
        if callable(r):
            return r(deadline)
        return r


def ok_checks(names=("layout_validated", "engineering_violations", "all_parts_placed", "form_factor")) \
        -> list[CheckResult]:
    return [CheckResult(n, True, "ok") for n in names]


def write_briefs(folder: Path, briefs: list[B.Brief]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for b in briefs:
        (folder / f"{b.id}.json").write_text(b.model_dump_json(indent=1))


@pytest.fixture()
def bench(tmp_path):
    briefs = [mk("f-cert"), mk("f-fail"), mk("f-unsup"), mk("f-err"),
              mk("i-rej", feasible=False, expected={"feasible": False, "reason": "too heavy",
                                                    "failing_checks": ["max_mass_kg"]}),
              mk("i-wrong", feasible=False)]
    write_briefs(tmp_path / "briefs", briefs)
    plan = {
        "f-cert": Outcome(checks=ok_checks(), iterations=2, tokens=100, cost_usd=0.01),
        "f-fail": Outcome(checks=ok_checks() + [CheckResult("com_offset_max_mm", False, "52 mm vs 40 mm")]),
        "f-unsup": Outcome(unsupported_reason="library parts"),
        "f-err": Outcome(error="app down"),
        "i-rej": Outcome(checks=ok_checks(("form_factor",)) + [CheckResult("max_mass_kg", False, "9 kg vs 6 kg"),
                                                              CheckResult("layout_validated", False, "none")]),
        "i-wrong": Outcome(checks=ok_checks()),
    }
    return tmp_path, plan


def test_headline_counts_only_full_certification(bench):
    tmp, plan = bench
    be = FakeBackend(plan)
    doc = run_benchmark(be, tmp / "out" / "2026-11-15-fake.json", "fake", tmp / "briefs", log=lambda *_: None)
    h = doc["headline"]
    assert (h["feasible_briefs"], h["feasible_certified"], h["feasible_certified_pct"]) == (4, 1, 25.0)
    assert (h["infeasible_briefs"], h["infeasible_correctly_rejected"]) == (2, 1)
    assert h["infeasible_correctly_rejected_pct"] == 50.0
    assert h["infeasible_wrongly_certified"] == 1
    assert (h["unsupported"], h["errors"]) == (1, 1)
    assert h["feasible_certified_pct_of_supported"] == 50.0
    assert h["tokens"] == 100 and h["cost_usd"] == 0.01
    rec = {r["id"]: r for r in doc["records"]}
    assert rec["f-fail"]["constraints_met_share"] == pytest.approx(4 / 5, abs=1e-3)
    assert rec["f-fail"]["failed_checks"] == [{"check": "com_offset_max_mm", "detail": "52 mm vs 40 mm"}]
    assert rec["f-unsup"]["outcome"] == "unsupported" and not rec["f-unsup"]["certified"]
    assert rec["f-err"]["outcome"] == "error" and rec["f-err"]["error"] == "app down"
    assert rec["i-rej"]["correctly_rejected"] and rec["i-rej"]["reason_matches_expected"] is True
    assert rec["i-wrong"]["correctly_rejected"] is False
    for r in doc["records"]:
        for k in ("certified", "failed_checks", "constraints_met_share", "iterations", "wall_time_s", "model",
                  "tokens", "cost_usd", "backend", "error", "unsupported_reason"):
            assert k in r
    md = (tmp / "out" / "2026-11-15-fake.md").read_text()
    assert "25% of feasible briefs ended fully certified" in md
    assert "50% of infeasible briefs were correctly rejected" in md
    assert "not the headline" in md and "infeasible brief(s) were certified" in md
    assert "Rejected for the expected reason: 1 of 1" in md and "| Layout stage |" in md
    assert (h["infeasible_with_expected_reason"], h["infeasible_rejected_for_expected_reason"]) == (1, 1)


def test_missing_required_check_blocks_certification():
    b = mk(constraints={"max_mass_kg": 4.0, "required_subsystems": ["power"]})
    r = score(b, Outcome(checks=ok_checks()), 1.0, FakeBackend({}))
    assert not r["certified"]
    assert {f["check"] for f in r["failed_checks"]} == {"max_mass_kg", "required_subsystems"}
    assert all(f["detail"] == "not checked by the backend" and f["conclusive"] is False for f in r["failed_checks"])


def test_required_checks_include_engineering_and_placement():
    r = score(mk(), Outcome(checks=[CheckResult("layout_validated", True), CheckResult("form_factor", True)]), 1.0,
              FakeBackend({}))
    assert not r["certified"]
    assert {f["check"] for f in r["failed_checks"]} == {"engineering_violations", "all_parts_placed"}


def test_inconclusive_failures_are_not_a_rejection():
    b = mk("i", feasible=False, expected={"feasible": False, "reason": "too big",
                                          "failing_checks": ["layout_validated", "min_clearance_mm"]})
    inconclusive = Outcome(checks=ok_checks(("form_factor", "engineering_violations", "all_parts_placed")) + [
        CheckResult("layout_validated", False, "no validated layout after a 60 s search", conclusive=False),
        CheckResult("min_clearance_mm", False, "cannot verify", conclusive=False)])
    r = score(b, inconclusive, 1.0, FakeBackend({}))
    assert not r["certified"] and r["correctly_rejected"] is False and r["reason_matches_expected"] is False
    # the same brief, with one conclusive "no" that is not the expected reason
    inconclusive.checks.append(CheckResult("builder_checks", False, "volume: 104 % of the usable volume"))
    r = score(b, inconclusive, 1.0, FakeBackend({}))
    assert r["correctly_rejected"] is True and r["reason_matches_expected"] is False
    # missing required checks are inconclusive too: an empty report is never a rejection
    r = score(b, Outcome(checks=[CheckResult("form_factor", True)]), 1.0, FakeBackend({}))
    assert r["correctly_rejected"] is False


def test_no_checks_is_never_certified():
    r = score(mk(form_factor="choose"), Outcome(checks=[]), 1.0, FakeBackend({}))
    assert not r["certified"] and r["failed_checks"][0]["check"] == "layout_validated"


def test_resume_skips_done_and_retries_errors(bench):
    tmp, plan = bench
    out = tmp / "r.json"
    be = FakeBackend(plan)
    run_benchmark(be, out, "fake", tmp / "briefs", only=["f-cert", "f-err"], log=lambda *_: None)
    assert be.calls == ["f-cert", "f-err"]
    be2 = FakeBackend(plan)
    doc = run_benchmark(be2, out, "fake", tmp / "briefs", log=lambda *_: None)
    assert "f-cert" not in be2.calls and "f-err" not in be2.calls and len(doc["records"]) == 6
    be3 = FakeBackend(plan)
    run_benchmark(be3, out, "fake", tmp / "briefs", retry_errors=True, log=lambda *_: None)
    assert be3.calls == ["f-err"]


def test_resume_reruns_changed_briefs_and_sets_aside_orphans(bench):
    tmp, plan = bench
    out = tmp / "s.json"
    run_benchmark(FakeBackend(plan), out, "fake", tmp / "briefs", log=lambda *_: None)
    changed = mk("f-cert", difficulty=3)                     # the brief file changed after it was run
    write_briefs(tmp / "briefs", [changed])
    (tmp / "briefs" / "i-wrong.json").unlink()                # and one brief was deleted
    be = FakeBackend(plan)
    doc = run_benchmark(be, out, "fake", tmp / "briefs", log=lambda *_: None)
    assert be.calls == ["f-cert"]
    assert "i-wrong" not in {r["id"] for r in doc["records"]}
    assert [r["id"] for r in doc["orphaned_records"]] == ["i-wrong"]
    assert [r["id"] for r in doc["superseded_records"]] == ["f-cert"]
    assert doc["headline"]["infeasible_briefs"] == 1 and doc["headline"]["infeasible_wrongly_certified"] == 0
    assert "i-wrong" in out.with_suffix(".md").read_text()


def test_cooperative_timeout_and_hung_backend(tmp_path):
    write_briefs(tmp_path / "briefs", [mk("a"), mk("b"), mk("c")])

    def coop(deadline):
        raise BriefTimeout("per-brief timeout reached before run_layout")

    def hang(deadline):
        time.sleep(3)
        return Outcome(checks=ok_checks())

    be = FakeBackend({"a": coop, "b": hang, "c": Outcome(checks=ok_checks())})
    doc = run_benchmark(be, tmp_path / "t.json", "t", tmp_path / "briefs", timeout_s=0.2, grace_s=0.2,
                        log=lambda *_: None)
    rec = {r["id"]: r for r in doc["records"]}
    assert rec["a"]["outcome"] == "timeout" and "run_layout" in rec["a"]["error"]
    assert rec["b"]["outcome"] == "timeout"
    assert "c" not in rec and "stopped" in doc["stopped_early"]
    assert doc["headline"]["timeouts"] == 2


def test_summary_markdown_without_records():
    md = summary_markdown({"config": "x", "date": "2026-11-15", "records": []})
    assert "n/a of feasible briefs" in md


# ============================================================================================ V3 adapter
SLOTS = {"payload": ("camera", "radio"), "radio_ttc": ("radio",), "antenna_ttc": ("antenna",),
         "radio_data": ("radio",), "antenna_data": ("antenna",), "obc": ("obc",), "battery": ("battery",),
         "eps": ("eps",), "solar": ("solar_panel",), "structure": ("structure",)}
CATS = {"cam-1": "camera", "radio-1": "radio", "radio-2": "radio", "ant-1": "antenna", "obc-1": "obc",
        "bat-1": "battery", "frame-3u": "structure"}


class FakeT2S:
    """Stands in for t2s.client.core.T2S with the same method names and response shapes."""
    url = "http://fake"

    def __init__(self, size="3U", incompatible=(), failures=(), mass=2.0, send_error=None, layout=None,
                 drop=(), mass_missing=(), placeholder=(), unknown=0):
        self.size, self.incompatible, self.failures, self.mass = size, list(incompatible), list(failures), mass
        self.send_error, self.drop = send_error, set(drop)
        self.mass_missing, self.placeholder, self.unknown = list(mass_missing), set(placeholder), unknown
        self.layout_doc = layout if layout is not None else {
            "id": "L1", "status": "VALIDATED", "stage": 2, "algorithm": "hybrid_box", "parts": 5, "current": True,
            "metrics": {"mass_kg": 1.8, "com_error_mm": 12.5, "com_box_ok": True, "space_used": 0.4}}
        self.calls: list[tuple] = []
        self.chosen: dict[str, tuple[str, int]] = {"structure": ("frame-3u", 1), "eps": ("eps-x", 1)}

    def component(self, cid):
        self.calls.append(("component", cid))
        return {"component": {"id": cid, "category": CATS[cid]}}

    def start_design(self, statement, name=None):
        self.calls.append(("start_design", statement, name))
        return {"design_id": "D1"}

    def accept_defaults(self, did):
        self.calls.append(("accept_defaults", did))
        return {}

    def _call(self, method, path, json=None, params=None):
        self.calls.append((method, path, json))
        return {}

    def _get(self, path, **params):
        self.calls.append(("GET", path))
        assert path == "/api/builder/designs/D1/analysis"
        return {"calcs": {"budget.mass": {"id": "budget.mass", "value": self.mass, "missing_items": self.mass_missing}}}

    def choose_part(self, did, slot, cid, qty=1):
        self.calls.append(("choose_part", slot, cid, qty))
        if cid not in self.drop:
            self.chosen[slot] = (cid, qty)
        return {}

    def design(self, did, detail=None):
        if detail == "checks":
            return {"checks": [{"rule": "r", "status": "compatible", "title": "fine"}] +
                    [{"rule": "u", "status": "unknown", "title": "unknown"}] * self.unknown +
                    [{"rule": r, "status": "incompatible", "title": r, "detail": "bad"} for r in self.incompatible]}
        if detail == "calcs":
            return {"calcs": [{"id": "budget.mass", "value": self.mass, "unit": "kg"}]}   # as the client: no extras
        return {"size": self.size, "overall": "compatible", "check_counts": {}, "failures": self.failures,
                "picks": [{"slot": s, "parts": [{"id": c} | ({"qty": q} if q != 1 else {})]}
                          for s, (c, q) in self.chosen.items()]}

    def send(self, did):
        self.calls.append(("send", did))
        if self.send_error:
            raise RuntimeError(self.send_error)
        internal = [{"catalog_id": c, "slot": s, "name": f"Part {c}", "mass_kg": 0.25,
                     "origin": "placeholder" if c in self.placeholder else "bbox"}
                    for s, (c, _) in self.chosen.items() if not s.startswith("antenna")]
        external = [{"catalog_id": c, "name": c} for s, (c, _) in self.chosen.items() if s.startswith("antenna")]
        return {"project": "builder-x", "parts_sent": internal, "not_packed": external}

    def run(self, max_seconds=None, **kw):
        self.calls.append(("run", max_seconds))
        return {"searched_s": max_seconds, "evaluations": 10, "best": {"id": self.layout_doc.get("id")}}

    def layout(self, layout_id=None):
        self.calls.append(("layout", layout_id))
        return self.layout_doc


def v3brief(**kw) -> B.Brief:
    base_kw = {"required_parts": [{"catalog_id": "cam-1", "qty": 1}, {"catalog_id": "radio-1"},
                                  {"catalog_id": "ant-1"}, {"catalog_id": "bat-1", "qty": 2}],
               "constraints": {"max_mass_kg": 4.0, "com_offset_max_mm": 20.0,
                               "required_subsystems": ["payload", "comms", "power", "structure"]},
               "preferences": {"cost_performance": 0.3, "note": "cheap"}}
    base_kw.update(kw)
    return mk("v3", **base_kw)


def run_v3(brief, **fake_kw):
    t = FakeT2S(**fake_kw)
    be = V3Backend(client=t, layout_seconds=7, slots=SLOTS, version="test")
    o = be.run_brief(brief, None)
    return t, o, score(brief, o, 0.5, be)


def test_v3_happy_path_is_certified_and_follows_the_flow():
    t, o, r = run_v3(v3brief())
    assert r["certified"], r["failed_checks"]
    assert r["model"] == "none (deterministic V3 baseline)" and r["tokens"] == 0 and r["cost_usd"] == 0
    assert r["backend"] == {"name": "v3-http", "version": "test"}
    names = [c[0] for c in t.calls if c[0] not in ("component", "GET")]
    assert names[:3] == ["start_design", "accept_defaults", "PATCH"]
    assert names[-4:] == ["send", "PUT", "run", "layout"]
    put = next(c for c in t.calls if c[0] == "PUT")
    assert put[1:] == ("/api/settings", {"stage": 2})          # a sent project starts at Stage 1
    patch = next(c for c in t.calls if c[0] == "PATCH")
    assert patch[1] == "/api/builder/designs/D1/prefs" and patch[2] == {"size_u": 3, "cost_performance": 0.3}
    chose = [c[1:] for c in t.calls if c[0] == "choose_part"]
    assert chose == [("payload", "cam-1", 1), ("radio_ttc", "radio-1", 1), ("antenna_ttc", "ant-1", 1),
                     ("battery", "bat-1", 2)]
    assert ("run", 7.0) in t.calls
    assert {c["check"] for c in r["checks"]} >= {"layout_validated", "engineering_violations", "builder_checks",
                                                 "max_mass_kg", "com_offset_max_mm", "required_subsystems",
                                                 "required_parts", "form_factor", "send_to_layout"}
    assert o.info["layout_id"] == "L1" and o.info["layout_stage"] == 2 and o.info["placeholder_parts"] == []
    assert {c["check"]: c["passed"] for c in r["checks"]}["part_geometry_known"] is True


@pytest.mark.parametrize("fake_kw, failed", [
    ({"mass": 5.2}, {"max_mass_kg"}),
    ({"incompatible": ["volume"]}, {"builder_checks"}),
    ({"failures": ["over the mass limit"]}, {"builder_hard_checks"}),
    ({"size": "6U"}, {"form_factor"}),
    ({"drop": ["bat-1"]}, {"required_parts", "required_parts_sent"}),
    ({"mass": 3.0, "mass_missing": ["ISISPACE Solar Panel"]}, {"max_mass_kg"}),
    ({"placeholder": ["bat-1"]}, {"part_geometry_known"}),
    ({"layout": {"id": "L2", "status": "INFEASIBLE", "stage": 2, "metrics": {"com_error_mm": 3.0}}},
     {"layout_validated"}),
    ({"layout": {"id": "L3", "status": "VALIDATED", "stage": 2, "current": False, "metrics": {"com_error_mm": 3}}},
     {"layout_validated"}),
    ({"layout": {"id": "L4", "status": "VALIDATED", "stage": 2, "metrics": {"com_error_mm": 31.0}}},
     {"com_offset_max_mm"}),
    ({"layout": {"id": "L5", "status": "VALIDATED", "stage": 2, "metrics": {}}}, {"com_offset_max_mm"}),
    ({"layout": {"id": "L6", "status": "VALIDATED", "stage": 2, "metrics": {"com_error_mm": 1},
                 "engineering_violations": ["harness keep-out"]}}, {"engineering_violations"}),
    ({"layout": {"id": "L7", "status": "VALIDATED", "stage": 2, "metrics": {"com_error_mm": 1},
                 "parts_not_placed": [{"name": "Battery", "reason": "WITHHELD"}]}}, {"all_parts_placed"}),
    ({"layout": {"id": "L8", "status": "VALIDATED", "stage": 1, "metrics": {"com_error_mm": 1}}},
     {"layout_validated", "engineering_violations"}),
])
def test_v3_each_failure_blocks_certification(fake_kw, failed):
    _, _, r = run_v3(v3brief(), **fake_kw)
    assert not r["certified"]
    assert {f["check"] for f in r["failed_checks"]} == failed
    assert r["outcome"] == "not_certified"


def test_v3_stage1_layout_never_certifies_and_is_not_a_no():
    stage1 = {"id": "L9", "status": "VALIDATED", "stage": 1, "current": True, "metrics": {"com_error_mm": 1.0}}
    _, o, r = run_v3(v3brief(), layout=stage1)
    failed = {f["check"]: f for f in r["failed_checks"]}
    assert not r["certified"] and set(failed) == {"layout_validated", "engineering_violations"}
    assert "idealized Stage 1" in failed["layout_validated"]["detail"]
    assert failed["engineering_violations"]["detail"] == "not checked: Stage 2 did not run"
    assert all(f["conclusive"] is False for f in failed.values())
    assert o.info["layout_stage"] == 1
    bad = mk("s1", feasible=False, required_parts=[{"catalog_id": "cam-1"}],
             expected={"feasible": False, "reason": "too tight", "failing_checks": ["layout_validated"]})
    _, _, r = run_v3(bad, layout=stage1)
    assert r["correctly_rejected"] is False and r["reason_matches_expected"] is False


def test_v3_mass_with_unpublished_parts():
    _, _, r = run_v3(v3brief(), mass=3.0, mass_missing=["ISISPACE Solar Panel", "Antenna X"])
    f = next(f for f in r["failed_checks"] if f["check"] == "max_mass_kg")
    assert f["detail"].startswith("cannot verify: no published mass for ISISPACE Solar Panel, Antenna X")
    assert f["conclusive"] is False
    _, _, r = run_v3(v3brief(), mass=4.5, mass_missing=["ISISPACE Solar Panel"])   # a lower bound already over
    f = next(f for f in r["failed_checks"] if f["check"] == "max_mass_kg")
    assert "conclusive" not in f and "without ISISPACE Solar Panel" in f["detail"]


def test_v3_placeholder_parts_block_certification():
    _, o, r = run_v3(v3brief(), placeholder=["obc-1", "bat-1"], unknown=3)
    f = next(f for f in r["failed_checks"] if f["check"] == "part_geometry_known")
    assert "20 mm placeholder cube" in f["detail"] and "Part bat-1 (0.25 kg)" in f["detail"]
    assert f["conclusive"] is False and not r["certified"]
    assert o.info["placeholder_parts"] == ["bat-1"]          # obc-1 is not in this design
    assert o.info["builder_unknown_checks"] == 3


def test_v3_send_refused_is_a_rejection_with_reason():
    b = mk("v3i", feasible=False, required_parts=[{"catalog_id": "cam-1"}], constraints={"max_mass_kg": 6.0},
           expected={"feasible": False, "reason": "too big", "failing_checks": ["send_to_layout"]})
    t, _, r = run_v3(b, mass=12.0, send_error="the optimiser cannot place it in a 3U")
    assert not r["certified"] and r["correctly_rejected"] and r["reason_matches_expected"]
    failed = {f["check"]: f["detail"] for f in r["failed_checks"]}
    assert "cannot place" in failed["send_to_layout"] and "max_mass_kg" in failed and "layout_validated" in failed
    assert not any(c[0] == "run" for c in t.calls)


def test_v3_no_layout_found():
    _, _, r = run_v3(v3brief(), layout={"best": None, "note": "No validated layout for the current parts yet."})
    failed = {f["check"] for f in r["failed_checks"]}
    assert {"layout_validated", "engineering_violations", "all_parts_placed", "com_offset_max_mm"} <= failed


@pytest.mark.parametrize("parts, ff, why", [
    ([{"library_id": "lib-1"}], "3U", "library parts"),
    ([{"stl_path": "x/p.stl", "mass_g": 10, "name": "Box"}], "3U", "user STL"),
    ([], "1U", "only 3U, 6U and 12U"),
    ([], "1.5U", "only 3U, 6U and 12U"),
])
def test_v3_unsupported_briefs_never_touch_the_app(parts, ff, why):
    b = mk("u", required_parts=parts, form_factor=ff)
    assert why in unsupported_reason(b)
    t, _, r = run_v3(b)
    assert r["outcome"] == "unsupported" and not r["certified"] and why in r["unsupported_reason"]
    assert t.calls == []


def test_v3_builder_choosing_a_small_size_is_unsupported():
    t, _, r = run_v3(mk("c", form_factor="choose"), size="1.5U")
    assert r["outcome"] == "unsupported" and "1.5U" in r["unsupported_reason"]
    assert not any(c[0] == "send" for c in t.calls)
    patch = [c for c in t.calls if c[0] == "PATCH"]
    assert patch == []                       # "choose" sends no size and this brief has no sliders


def test_plan_slots_rules():
    P = B.CatalogPart
    got, why = plan_slots([(P(catalog_id="r1"), "radio"), (P(catalog_id="r2"), "radio")], SLOTS)
    assert why is None and [s for _, s in got] == ["radio_ttc", "radio_data"]
    got, why = plan_slots([(P(catalog_id="r1", slot="radio_data"), "radio"), (P(catalog_id="r2"), "radio")], SLOTS)
    assert why is None and [s for _, s in got] == ["radio_data", "radio_ttc"]
    _, why = plan_slots([(P(catalog_id="c1", slot="obc"), "camera")], SLOTS)
    assert "takes obc" in why
    _, why = plan_slots([(P(catalog_id="c1", slot="nope"), "camera")], SLOTS)
    assert "no slot" in why
    _, why = plan_slots([(P(catalog_id="o1"), "obc"), (P(catalog_id="o2"), "obc")], SLOTS)
    assert "no free V3 slot for o2" in why


def test_v3_slot_conflict_is_unsupported():
    b = mk("x", required_parts=[{"catalog_id": "cam-1"}, {"catalog_id": "radio-1", "slot": "payload"}])
    t, _, r = run_v3(b)
    assert r["outcome"] == "unsupported" and "payload" in r["unsupported_reason"]
    assert not any(c[0] == "start_design" for c in t.calls)


def test_v3_deadline_raises_brief_timeout():
    be = V3Backend(client=FakeT2S(), slots=SLOTS, version="t")
    with pytest.raises(BriefTimeout):
        be.run_brief(v3brief(), time.monotonic() - 1)


def test_v3_layout_seconds_shortened_by_deadline():
    t = FakeT2S()
    be = V3Backend(client=t, layout_seconds=600, slots=SLOTS, version="t")
    o = be.run_brief(v3brief(), time.monotonic() + 100)
    secs = next(c[1] for c in t.calls if c[0] == "run")
    assert secs <= 70 and o.info["layout_seconds_shortened_to"] == pytest.approx(secs, abs=0.1)


def test_real_slot_table_covers_every_catalog_category():
    slots = slot_categories()
    cats = {c["category"] for c in catalog_ids().values()}
    from benchmarks.backends.v3 import SUBSYSTEM_SLOTS, candidate_slots
    assert all(candidate_slots(c, slots) for c in cats)
    assert {s for group in SUBSYSTEM_SLOTS.values() for s in group} == set(slots)


# ============================================================================================ V3, in-process app
def test_v3_design_phase_against_the_real_api_in_process():
    """The adapter against the real FastAPI app in-process (no server, no packer workers): the Builder steps and
    send run for real; the layout search is stubbed, so layout checks fail as 'no layout'."""
    from fastapi.testclient import TestClient

    from t2s.api.app import create_app
    from t2s.client.core import T2S
    from t2s.service.coordinator import Coordinator
    from t2s.service.project import ProjectStore

    class NoSearch(T2S):
        def run(self, max_seconds=None, **kw):
            return {"searched_s": 0.0, "best": None, "note": "search stubbed in this test"}

    briefs = {b.id: b for b in B.load_all()}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        coord = Coordinator(ProjectStore("start", root=tmp / "projects"), workers=False, auto_start=False)
        coord.use_cpsat = False
        coord.auto_ladder = False
        with TestClient(create_app(coord, builder_root=tmp / "builder")) as client:
            be = V3Backend(client=NoSearch(client=client), layout_seconds=1, version="in-process")
            simple = briefs["simple-3u-amateur-relay"]
            r = score(simple, be.run_brief(simple, None), 0.0, be)
            passed = {c["check"] for c in r["checks"] if c["passed"]}
            assert passed >= {"form_factor", "builder_checks", "builder_hard_checks", "required_parts",
                              "required_subsystems", "max_mass_kg", "send_to_layout", "required_parts_sent"}
            failed = {f["check"]: f for f in r["failed_checks"]}
            assert "layout_validated" in failed and failed["layout_validated"]["conclusive"] is False
            # the Builder's own CR0004 magnetorquer rods have no published size: packed as placeholder cubes
            assert "CR0004" in failed["part_geometry_known"]["detail"]
            assert failed["part_geometry_known"]["conclusive"] is False

            bad = briefs["infeasible-3u-multiscape200"]
            r = score(bad, be.run_brief(bad, None), 0.0, be)
            assert r["correctly_rejected"] and r["reason_matches_expected"]
            failed = {f["check"] for f in r["failed_checks"]}
            assert {"max_mass_kg", "builder_checks", "send_to_layout"} <= failed
            conclusive = {f["check"] for f in r["failed_checks"] if f.get("conclusive", True)}
            assert {"max_mass_kg", "builder_checks", "send_to_layout"} <= conclusive


def test_runner_stops_before_any_brief_when_preflight_fails(bench):
    tmp, plan = bench

    class Down(FakeBackend):
        def preflight(self):
            raise RuntimeError("The app is not running at http://fake")

    be = Down(plan)
    with pytest.raises(SystemExit, match="not ready"):
        run_benchmark(be, tmp / "p.json", "p", tmp / "briefs", log=lambda *_: None)
    assert be.calls == [] and not (tmp / "p.json").exists()
