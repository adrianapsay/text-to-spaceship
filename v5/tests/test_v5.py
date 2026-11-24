"""Quick checks of V5's own code: the prompt reader, the library conversion and the estimates."""
from t2s_v5 import extra_checks
from t2s_v5 import library
from t2s_v5 import prompt


def answer_of(findings, qid):
    for answer in findings["answers"]:
        if answer["qid"] == qid:
            return answer["value"]
    return None


def test_reader_finds_size_altitude_and_cost():
    findings = prompt.read("A 3U amateur radio relay satellite for a 500 km orbit, as cheap as possible.")
    assert findings["size_u"] == 3
    assert answer_of(findings, "orbit.altitude_km") == 500.0
    assert findings["prefs"]["cost_performance"] == 0.0


def test_reader_finds_a_box_and_limits():
    findings = prompt.read("Fit a GNSS receiver, a radio, a flight computer and a battery into a 300 × 200 × 120 mm drone avionics bay, under 2 kg.")
    assert findings["container"]["inner_mm"] == [300.0, 200.0, 120.0]
    assert findings["limits"]["max_mass_kg"] == 2.0
    kinds = [wanted["kind"] for wanted in findings["wanted_kinds"]]
    assert "gnss" in kinds
    assert "battery" in kinds


def test_reader_counts_two_wheels_and_clearance():
    findings = prompt.read("Pack a battery, a camera and two reaction wheels into a 400 x 300 x 200 mm lab transport case with 5 mm between parts.")
    assert findings["limits"]["min_clearance_mm"] == 5.0
    wheels = [wanted for wanted in findings["wanted_kinds"] if wanted["kind"] == "reaction_wheel"]
    assert wheels[0]["qty"] == 2


def test_reader_says_what_it_cannot_use():
    findings = prompt.read("A 6U satellite with a high-resolution camera that needs pointing better than 0.01 degrees.")
    assert len(findings["not_used"]) == 1
    assert "0.01" in findings["not_used"][0]["what"]


def test_reader_payload_power_and_eclipse():
    findings = prompt.read("A 3U satellite with a 40 W radar payload that runs through eclipse.")
    assert answer_of(findings, "payload.power_w") == 40.0
    assert answer_of(findings, "payload.duty_pct") == 100.0
    assert answer_of(findings, "mission.type") == "science"


def test_library_parts_keep_their_source_and_never_invent_values():
    parts, left_out = library.converted()
    assert len(parts) > 400
    assert len(left_out) > 0
    for part in parts:
        assert part["id"].startswith("lib-")
        assert "L1" in part["sources"]
        assert part["sources"]["L1"]["url"]


def test_library_install_adds_to_the_builder_catalog():
    library.install()
    from t2s.builder import catalog
    ids = [part["id"] for part in catalog.all_parts()] if hasattr(catalog, "all_parts") else [part["id"] for part in catalog._load()]
    assert len(ids) == len(set(ids))
    assert len(ids) > 500


def test_estimates_are_never_a_plain_pass():
    for check in extra_checks.run_container([]):
        assert check["status"] != "pass"
