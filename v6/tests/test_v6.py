"""Quick checks of V6's own code: the prompt reader, the library conversion and the estimates."""
from t2s_v6 import extra_checks
from t2s_v6 import library
from t2s_v6 import prompt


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


def test_reader_maps_words_to_builder_fields():
    findings = prompt.read("A 6U satellite that spots wildfires with a thermal infrared camera.")
    assert answer_of(findings, "imaging.bands") == ["tir"]
    findings = prompt.read("Weather monitoring cubesat, 3U, sun-synchronous at 600 km.")
    assert answer_of(findings, "orbit.altitude_km") == 600.0
    assert answer_of(findings, "imaging.subject") == ["weather"]
    findings = prompt.read("A 6U satellite with a 15 W laser communication payload, 3 kg.")
    assert answer_of(findings, "mission.type") == "tech_demo"
    assert answer_of(findings, "payload.power_w") == 15.0
    assert answer_of(findings, "payload.mass_kg") == 3.0


def test_reader_flags_what_it_cannot_design():
    findings = prompt.read("Send a CubeSat to the Moon to take pictures.")
    serious = [unused for unused in findings["not_used"] if unused.get("serious")]
    assert len(serious) == 1
    findings = prompt.read("Design a 16U satellite.")
    assert findings["size_u"] is None
    assert "16U" in findings["not_used"][0]["what"]


def test_reader_names_a_box_from_the_words_around_its_size():
    findings = prompt.read("Rover electronics box 250 x 200 x 100 mm with a battery, a radio and a camera.")
    assert findings["container"]["name"] == "Rover electronics box"
    findings = prompt.read("Fit a GNSS receiver into a 300 x 200 x 120 mm drone avionics bay, under 2 kg.")
    assert findings["container"]["name"] == "Drone avionics bay"


def analysis_with_power(generation_wh, load_w):
    calcs = {"power.energy_need": {"value": 1.0, "T_e_min": 35.0, "T_d_min": 60.0, "inputs": {"P_e": {"value": load_w}}},
             "power.battery": {"value": 40.0}, "power.generation": {"value": generation_wh}, "power.load_avg": {"value": load_w, "items": [{"name": "load", "w_on": load_w, "duty": 1.0}]}}
    return {"calcs": calcs}


def test_battery_estimate_sees_a_shortfall_and_a_surplus():
    short = extra_checks.battery_through_orbits(analysis_with_power(2.0, 10.0))
    assert short["status"] == "estimate_concern"
    plenty = extra_checks.battery_through_orbits(analysis_with_power(40.0, 5.0))
    assert plenty["status"] == "estimate_ok"
    assert min(plenty["series"]) > 70.0


def test_peak_power_rate():
    check = extra_checks.peak_power(analysis_with_power(40.0, 20.0))
    assert check["status"] == "estimate_ok"
    assert abs(check["value"] - 20.0) < 1e-9
    check = extra_checks.peak_power(analysis_with_power(40.0, 60.0))
    assert check["status"] == "estimate_concern"


def test_launch_is_read_from_the_sentence_or_assumed():
    assert prompt.launch_of("A 3U imager on a SpaceX Transporter rideshare")["environment"] == "spacex"
    assert prompt.launch_of("A 3U mission deployed from the ISS")["environment"] == "nanoracks"
    unnamed = prompt.launch_of("A 6U mission that maps farms")
    assert unnamed["environment"] == "gevs"
    assert unnamed["stated"] is False
    assert "ASSUMED" in unnamed["why"]
    assert prompt.launch_of("A mission to watch storms")["stated"] is False


def test_catalog_takes_added_entries_once():
    from t2s.builder import catalog
    library.install()
    before = len(catalog.components())
    again = catalog.add_entries([dict(catalog.components()[0])], "copy.json")
    assert again == []
    assert len(catalog.components()) == before


def test_a_named_part_is_kept_when_the_mission_type_would_drop_it():
    from t2s.builder import catalog
    from t2s_v6 import design
    library.install()
    record, found, analysis, log = design.fix_loop_with_size("A 3U technology demonstration that flies a small wide-angle camera and a star tracker.", None, {})
    kinds = set(catalog.by_id(row["id"])["category"] for row in design.part_rows(analysis) if not row.get("missing"))
    assert "camera" in kinds
    assert "star_tracker" in kinds or "adcs_unit" in kinds
    assert any(entry.get("kept") and "you named" in entry["why"] for entry in log)


def test_the_pipeline_shows_an_analysis_it_is_given(tmp_path, monkeypatch):
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path))
    from t2s_v4 import pipeline
    (tmp_path / "runs" / "run-x").mkdir(parents=True)
    assert pipeline.given_analysis("run-x") is None
    pipeline.give_analysis("run-x", {"size_u": 3}, {"checks": []})
    design_record, analysis, notes = pipeline.given_analysis("run-x")
    assert design_record == {"size_u": 3}
    assert analysis == {"checks": []}
    assert notes == []


def test_reader_takes_an_iss_orbit_and_a_stated_inclination():
    station = prompt.read("A 3U CubeSat that takes pictures of Earth, deployed from the ISS at 400 km.")
    assert answer_of(station, "orbit.choice") == "iss"
    inclined = prompt.read("A 3U student CubeSat with a 1.25 kg particle detector, in a 490 by 790 km orbit at 65 degrees.")
    assert answer_of(inclined, "orbit.choice") == "custom"
    assert answer_of(inclined, "orbit.inclination_deg") == 65.0
    assert answer_of(inclined, "orbit.altitude_km") == 640.0
    assert answer_of(inclined, "payload.mass_kg") == 1.25


def test_reader_takes_payload_power_from_the_instrument_and_its_duty():
    findings = prompt.read("A 6U satellite with a 22 W Ka-band rain radar payload of 5.5 kg that runs 25 % of the time.")
    assert answer_of(findings, "payload.power_w") == 22.0
    assert answer_of(findings, "payload.mass_kg") == 5.5
    assert answer_of(findings, "payload.duty_pct") == 25.0
    assert answer_of(prompt.read("A 3U CubeSat with a 2.5 W spectrometer.")["answers"] and prompt.read("A 3U CubeSat with a 2.5 W spectrometer."), "payload.power_w") == 2.5


def test_arcsecond_pointing_asks_for_fine_attitude_control():
    findings = prompt.read("A 3U CubeSat pointing at the Sun to within a few arcseconds.")
    assert answer_of(findings, "payload.pointing") == "inertial"
    findings = prompt.read("A 3U CubeSat pointing at the Sun to within 2 arcminutes.")
    assert answer_of(findings, "payload.pointing") == "inertial"
    assert answer_of(findings, "astro.stability_arcsec") == 120.0
    findings = prompt.read("A 6U satellite with a 15 W laser communication payload, 3 kg, pointing 0.005 deg.")
    assert answer_of(findings, "payload.pointing") == "inertial"
    findings = prompt.read("A 6U satellite with a high-resolution camera that needs pointing better than 0.01 degrees.")
    assert answer_of(findings, "payload.pointing") != "inertial"            # imaging: the need comes from the pixels


def test_no_thruster_unless_asked_and_the_mission_lasts_as_long_as_the_orbit():
    from t2s_v6 import design
    library.install()
    record, found, analysis, log = design.fix_loop_with_size("A 3U CubeSat that takes pictures of Earth, deployed from the ISS at 400 km.", None, {})
    slots = [row["slot"] for row in design.part_rows(analysis) if not row.get("missing")]
    assert "propulsion" not in slots
    assert any(finding["qid"] == "mission.lifetime_years" and "ASSUMED" in finding["why"] for finding in found["found"])
    record, found, analysis, log = design.fix_loop_with_size("A 3U CubeSat with a thruster to hold its orbit at 400 km for 3 years.", None, {})
    assert not any(finding["qid"] == "propulsion.need" and finding["value"] == "none" for finding in found["found"])


def test_parts_with_no_published_power_are_added_back_as_an_estimate():
    from t2s_v6 import design
    library.install()
    record, found, analysis, log = design.fix_loop_with_size("A 6U space telescope that measures the brightness of stars to find exoplanets, with pointing stable to 0.5 arcsecond, deployed from the ISS at 400 km.", None, {})
    check = extra_checks.unpublished_power(analysis)
    assert check is not None
    assert check["status"] in ("estimate_ok", "estimate_concern")
    assert check["value"] > analysis["calcs"]["power.load_avg"]["value"]


def test_the_server_opens_a_saved_sentence_without_running_it(tmp_path, monkeypatch):
    import json
    from t2s_v6 import serve
    designs = tmp_path / "designs"
    page = tmp_path / "page"
    (designs / "t9-saved").mkdir(parents=True)
    page.mkdir()
    (designs / "t9-saved" / "design.json").write_text(json.dumps({"statement": "A 3U relay satellite, as cheap as possible."}))
    (page / "t9-saved.json").write_text("{}")
    monkeypatch.setattr(serve, "DESIGNS_FOLDER", str(designs))
    monkeypatch.setattr(serve, "PAGE_DESIGNS", str(page))
    code, answer = serve.start("a 3U relay satellite as cheap as possible")
    assert code == 200
    assert answer == {"state": "done", "name": "t9-saved", "saved": True}


def test_the_server_refuses_an_empty_or_very_long_sentence():
    from t2s_v6 import serve
    assert serve.start("   ")[0] == 400
    assert serve.start("word " * 200)[0] == 400


def test_the_server_runs_one_sentence_at_a_time(tmp_path, monkeypatch):
    import time
    from t2s_v6 import serve
    monkeypatch.setattr(serve, "DESIGNS_FOLDER", str(tmp_path))
    monkeypatch.setattr(serve, "JOBS", {"a": {"id": "a", "sentence": "A 6U weather satellite.", "name": "u-a", "state": "running", "steps": [], "started": time.time(), "error": None, "seconds": None}})
    code, answer = serve.start("A 3U radio satellite.")
    assert code == 409
    assert answer["busy_with"] == "A 6U weather satellite."
    code, answer = serve.start("a 6u weather satellite")
    assert code == 200
    assert answer["job"] == "a"


def test_a_typed_sentence_gets_a_name_that_cannot_clash_with_a_test():
    from t2s_v6 import serve
    name = serve.name_for("Design a satellite that can relay information between satellites")
    assert name.startswith("u-")
    assert name == serve.name_for("design a satellite that can relay information between satellites!")


def test_a_payload_with_no_catalog_part_is_packed_as_a_block(tmp_path, monkeypatch):
    from t2s.builder import catalog
    from t2s_v6 import design, library
    monkeypatch.setattr(design, "DESIGNS_FOLDER", str(tmp_path / "designs"))
    library.install()
    item = {"id": "user-payload", "placeholder": True, "qty": 1, "mass_kg": 0.431, "dims_mm": [91.0, 89.0, 47.0], "power_w": {"typical": 2.5}}
    analysis = {"size_u": 3, "picks": {"payload": {"items": [item]}}}
    brief = design.brief_from_picks("payload-test", "A 3U CubeSat with a 2.5 W spectrometer.", analysis, {})
    packed = brief["required_parts"]
    assert len(packed) == 1
    entry = catalog.by_id(packed[0]["catalog_id"])
    assert entry["category"] == "payload"
    assert entry["mass_kg"]["value"] == 0.431
    assert [entry["dimensions_mm"][axis] for axis in "xyz"] == [91.0, 89.0, 47.0]
    assert "slot" not in packed[0]
    saved = library.saved_payload_parts()
    assert [row["id"] for row in saved] == [entry["id"]]
    again = design.brief_from_picks("payload-test", "A 3U CubeSat with a 2.5 W spectrometer.", analysis, {})
    assert again["required_parts"][0]["catalog_id"] == entry["id"]
    assert len(library.saved_payload_parts()) == 1


def test_a_frame_width_part_gets_a_notched_outline_that_clears_the_rails():
    import io
    import trimesh
    from t2s.builder.analysis import structure
    from t2s_v6 import library
    assert structure.unit_format((100.0, 100.0, 51.6))
    assert structure.unit_format((95.89, 90.17, 5.5))
    assert not structure.unit_format((65.0, 40.0, 6.5))
    assert not structure.unit_format((325.0, 83.0, 7.0))
    mesh = trimesh.load(io.BytesIO(library.unit_format_mesh((100.0, 100.0, 51.6))), file_type="stl")
    assert mesh.is_watertight
    room = 100.0 - 2 * structure.WALL - 2 * structure.C_WALL
    assert max(mesh.extents[0], mesh.extents[1]) < room
    assert abs(mesh.extents[2] - 51.6) < 1e-4
    rail_free = 50.0 - structure.RAIL - structure.C_WALL
    corner = [vertex for vertex in mesh.vertices if abs(vertex[0]) > rail_free and abs(vertex[1]) > rail_free]
    assert corner == []


def test_boards_and_slices_as_wide_as_the_frame_join_the_stack():
    from t2s.builder import catalog
    from t2s_v6 import library
    library.install()
    by_name = dict((entry["id"], entry) for entry in catalog.components())
    assert library.stack_board("lib-gomspace-nanopower-p31u")            # 92.9 x 89.3 x 15.3 mm: one slot
    assert library.stack_board("lib-adcole-mai-400")                     # 51.6 mm thick: a slice of several slots
    assert not library.stack_board("lib-tendeg-katenna-1m")              # an antenna sits outside
    assert not library.stack_board("lib-gomspace-nanocom-ax100")         # 65 x 40 mm: a small module
    assert not library.stack_board("lib-gomspace-msp-a-1-1")             # a solar panel sits outside
    board = library.unit_format_mesh(catalog.dims_mm(by_name["lib-gomspace-nanopower-p31u"]))
    import io
    import trimesh
    assert trimesh.load(io.BytesIO(board), file_type="stl").extents[2] <= library.STACK_BOARD_MM + 1e-4


def test_with_the_outline_a_frame_width_part_counts_as_placeable():
    from t2s.builder.analysis import structure
    from t2s_v6 import library
    library.install()
    assert structure.packing_fit((100.0, 100.0, 51.6), 3) == "stage2"
    assert structure.packing_fit((95.89, 90.17, 5.5), 3) == "stage2"
    assert structure.packing_fit((120.0, 100.0, 50.0), 3) != "stage2"
    assert structure.packing_fit((100.0, 100.0, 250.0), 3) == "stage2"            # a long instrument as wide as the frame
    assert structure.section_axes((100.0, 100.0, 250.0)) == (0, 1, 2)
    assert structure.section_axes((95.89, 5.5, 90.17)) == (0, 2, 1)


def test_an_unasked_short_orbit_is_a_note_not_a_failure():
    from t2s_v6 import design
    analysis = {"checks": [{"rule": "lifetime", "status": "incompatible", "status_text": "Incompatible", "title": "The orbit lasts the mission", "detail": "about 0.1 years < 0.1"},
                           {"rule": "thermal", "status": "unknown", "status_text": "", "title": "x", "detail": ""}],
                "failures": ["the orbit decays before the mission ends (and no thruster holds it)"],
                "check_summary": {"counts": {"compatible": 3, "incompatible": 1, "unknown": 1}, "overall": "incompatible"}}
    design.short_orbit_is_a_note(analysis, 0.0868)
    assert analysis["checks"][0]["status"] == "assumptions"
    assert "32 days" in analysis["checks"][0]["detail"]
    assert analysis["failures"] == []
    assert analysis["check_summary"] == {"counts": {"compatible": 3, "incompatible": 0, "unknown": 1, "assumptions": 1}, "overall": "unknown"}


def test_a_bare_daughterboard_is_swapped_for_a_board_that_fits_the_card_stack():
    from t2s.builder import catalog
    from t2s_v6 import design, library
    library.install()
    by_name = dict((entry["id"], entry) for entry in catalog.components())
    assert library.daughterboard(by_name["lib-gomspace-nanocom-ax100"])          # 65 x 40 x 6.5 mm, made for a carrier board
    assert not library.daughterboard(by_name["lib-isis-trxvu"])                  # a PC/104 board: it is its own carrier
    assert not library.daughterboard(by_name["lib-aac-trx-u"])                   # 83 x 57 x 16 mm: a radio in its own housing
    sentence = "A 3U CubeSat that measures the Sun's soft X-ray spectrum with a 2.5 W spectrometer, deployed from the ISS at 400 km."
    chosen, findings, analysis, log = design.fix_loop_with_size(sentence, None, {})
    radio = catalog.by_id(analysis["picks"]["radio_ttc"]["items"][0]["id"])
    computer = catalog.by_id(analysis["picks"]["obc"]["items"][0]["id"])
    assert library.stack_board(radio["id"]) and library.stack_board(computer["id"])
    # a second radio that the swap made necessary is checked too, although the first design had none
    for pick in analysis["picks"].values():
        for item in pick["items"]:
            entry = catalog.by_id(item["id"])
            assert entry is None or not library.daughterboard(entry), item["id"]
    assert [entry for entry in log if entry.get("kept") and "daughterboard" in entry["why"]]


def test_a_part_list_someone_else_chose_is_checked_as_given():
    # an agent's run: its parts stand, both panel kinds count, the mission's own payload counts, nothing is added
    from t2s.builder import recommend
    from t2s_v6 import design, library
    library.install()
    sentence = "A 3U CubeSat that measures the Sun's soft X-ray spectrum with a 2.5 W spectrometer, deployed from the ISS at 400 km."
    flown = dict((slot, {"component": None}) for slot in recommend.SLOT if slot != "payload")
    flown["eps"] = {"component": "lib-gomspace-nanopower-p31u", "qty": 1}
    flown["solar"] = {"component": "lib-gomspace-msp-a-1-1", "qty": 4, "more": [{"component": "lib-aac-photon-sd-3u", "qty": 2}]}
    chosen, findings, analysis = design.builder_design(sentence, 3, {}, overrides={"payload.power_w": 3.5}, flown=flown)
    picks = analysis["picks"]
    assert [item["id"] for item in picks["solar"]["items"]] == ["lib-gomspace-msp-a-1-1", "lib-aac-photon-sd-3u"]
    assert picks["payload"]["items"][0]["power_w"]["typical"] == 3.5
    assert picks["obc"]["items"] == [] and picks["battery"]["items"] == []


def test_a_slice_thicker_than_a_slot_pushes_the_next_board_past_itself():
    import numpy
    from t2s.constraints import stage2 as s2
    from t2s.constraints.stage2_model import Stage2Model

    class Record:
        def __init__(self, thick):
            self.tags = ["pcb"]
            self.allowed_orients = [0]
            self.orient_bounds = {0: numpy.array([-45.0, -45.0, -thick / 2.0, 45.0, 45.0, thick / 2.0])}

    model = Stage2Model.__new__(Stage2Model)
    model.inner = (numpy.array([-48.0, -48.0, -168.25]), numpy.array([48.0, 48.0, 168.25]))
    model.wall_gap = 1.2
    model.gap_pp = 2.2
    model.records = {"board": Record(13.0), "unit": Record(50.0), "last": Record(13.0)}
    model.pcb = ["board", "unit", "last"]
    model.flat = {"board": 0, "unit": 0, "last": 0}
    poses, block, span = model.stack_layout(0.0)
    bottoms = [float(t[2] - model.records[pid].orient_bounds[0][5]) for pid, o, t in poses]
    assert round(bottoms[1] - bottoms[0], 3) == s2.PCB_PITCH            # a thin board keeps the 15.24 mm pitch
    assert round(bottoms[2] - bottoms[1], 3) == 52.2                    # the unit's 50 mm and the 2.2 mm part clearance


def test_an_instrument_with_parts_at_both_ends_cannot_see_out():
    from t2s_v6 import extra_checks
    envelope = {"lo_mm": [-50.0, -50.0, -170.0], "hi_mm": [50.0, 50.0, 170.0]}
    parts = [{"part_id": "camera", "category": "camera", "name": "Camera"}, {"part_id": "stack", "category": "obc", "name": "Computer"},
             {"part_id": "wheel", "category": "reaction_wheel", "name": "Wheel"}]

    def layout(wheel_y):
        return {"envelope": envelope, "parts": parts, "variant": {"placements": [
            {"part_id": "camera", "world_min_mm": [-30.0, -30.0, -20.0], "world_max_mm": [30.0, 30.0, 80.0]},
            {"part_id": "stack", "world_min_mm": [-45.0, -45.0, -160.0], "world_max_mm": [45.0, 45.0, -100.0]},
            {"part_id": "wheel", "world_min_mm": [-10.0, wheel_y, 100.0], "world_max_mm": [10.0, wheel_y + 20.0, 130.0]}]}}

    blocked = extra_checks.view_along_frame(layout(-10.0))             # a wheel in front of the lens, the stack behind
    assert blocked["status"] == "estimate_concern" and "Wheel" in blocked["sentence"] and "Computer" in blocked["sentence"]
    clear = extra_checks.view_along_frame(layout(25.0))                # the wheel beside the lens's column
    assert clear["status"] == "estimate_ok" and clear["parts"][0]["note"] == "clear toward the +z end"
    assert extra_checks.view_along_frame({"envelope": envelope, "parts": parts[1:], "variant": {"placements": []}}) is None


def test_a_certified_layout_where_the_instrument_sees_out_is_preferred(monkeypatch):
    from t2s_v6 import design
    envelope = {"lo_mm": [-50.0, -50.0, -170.0], "hi_mm": [50.0, 50.0, 170.0]}
    parts = [{"part_id": "camera", "category": "camera", "name": "Camera"}, {"part_id": "a", "category": "obc", "name": "Computer"}, {"part_id": "b", "category": "eps", "name": "Power board"}]

    def variant(camera_z):
        return {"envelope": envelope, "parts": parts, "variant": {"placements": [
            {"part_id": "camera", "world_min_mm": [-30.0, -30.0, camera_z], "world_max_mm": [30.0, 30.0, camera_z + 60.0]},
            {"part_id": "a", "world_min_mm": [-45.0, -45.0, -160.0], "world_max_mm": [45.0, 45.0, -140.0]},
            {"part_id": "b", "world_min_mm": [-45.0, -45.0, 20.0], "world_max_mm": [45.0, 45.0, 40.0]}]}}

    layouts = {"first": variant(-100.0), "second": variant(80.0), "third": variant(80.0)}      # first: boards at both ends of the camera
    monkeypatch.setattr(design, "call", lambda operation, arguments: layouts[arguments["variant_id"]])
    compare = {"rows": [{"variant_id": "first", "certified": True}, {"variant_id": "second", "certified": False}, {"variant_id": "third", "certified": True}]}
    chosen, log = design.layout_that_sees_out("run", compare, "first", {"payload.pointing": {"value": "nadir"}})
    assert chosen == "third" and log[0]["kept"]              # the uncertified second layout is never taken
    chosen, log = design.layout_that_sees_out("run", compare, "third", {})
    assert chosen == "third" and log == []


def test_a_box_design_runs_from_the_sentence_to_a_saved_layout(tmp_path, monkeypatch):
    # the whole flow, so a change to one branch (the CubeSat's) cannot break the other unnoticed
    from t2s_v6 import design
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path / "v4"))
    monkeypatch.setenv("T2S_V4_WORKERS", "0")
    monkeypatch.setattr(design, "DESIGNS_FOLDER", str(tmp_path / "designs"))
    out = design.design("Rover electronics box 250 x 200 x 100 mm with a battery, a radio and a camera.", name="box-test", budget_evals=200)
    assert out["kind"] == "container" and out["variant"]["variant"]["placements"]
    assert len(out["variant"]["variant"]["placements"]) == 3 and not out["variant"]["variant"]["unplaced"]


def test_reader_says_what_it_goes_ahead_without():
    from t2s_v6 import prompt
    def unused(sentence):
        return [entry["what"] for entry in prompt.read(sentence)["not_used"]]
    assert "the gas you named" in unused("I want a satellite that monitors methane leaks.")
    assert "keeping something at a set temperature" in unused("A 6U biology experiment that keeps a sample chamber at room temperature.")
    assert "flying close to another object" in unused("A 12U satellite that inspects a piece of space debris from 100 m.")
    assert "a constellation" in unused("One satellite of an internet of things constellation.")
    assert unused("A 3U Earth imaging satellite at 500 km that takes pictures from orbit.") == []


def test_camera_for_a_named_size_leaves_room_for_the_rest():
    from t2s_v6 import design, library
    library.install()
    record, found, analysis, log = design.fix_loop_with_size("3u cubesat w/ camera", None, {})
    assert analysis["size_u"] == 3
    assert analysis["calcs"]["structure.volume"]["value"] <= 70.0
    pixel = [check for check in analysis["checks"] if check["rule"] == "gsd"]
    assert pixel and pixel[0]["status"] != "incompatible"
    assert "you asked for" not in analysis["picks"]["payload"]["why"]
    # with no size named, the size follows the camera as before
    record, found, analysis, log = design.fix_loop_with_size("Design a CubeSat that takes pictures of Earth.", None, {})
    assert analysis["size_u"] == 6


def test_mission_type_is_not_read_from_inside_a_word_or_from_the_radio():
    from t2s_v6 import design
    def mission_type(sentence):
        return design.builder_design(sentence, None, {})[0]["answers"]["mission.type"].get("value")
    assert mission_type("A 6U CubeSat with a thruster that raises its orbit from 400 km to 550 km.") == "tech_demo"
    assert mission_type("A small satellite that takes a picture of our town and talks to our amateur radio station on UHF.") == "earth_observation"
    assert mission_type("A 2U CubeSat that tests a new star tracker in a 550 km sun-synchronous orbit.") == "tech_demo"
    assert mission_type("A 3U amateur radio relay satellite for a 500 km orbit.") == "communications"
    assert mission_type("A 3U CubeSat with a star tracker and three reaction wheels.") is None
    assert mission_type("A 6U telescope that watches one star for exoplanets.") == "astronomy"


def test_no_kind_of_mission_is_a_warning():
    from t2s_v6 import design
    findings = design.builder_design("A 3U CubeSat in a 500 km orbit.", None, {})[1]
    assert [unused for unused in findings["not_used"] if unused.get("serious") and unused["what"] == "what the satellite is for"]
    findings = design.builder_design("A 3U CubeSat with a camera.", None, {})[1]
    assert not [unused for unused in findings["not_used"] if unused.get("serious")]


def test_a_stated_pixel_size_lifts_the_camera_size_limit():
    from t2s.builder import recommend
    from t2s_v6 import design, library
    library.install()
    design.builder_design("A 3U CubeSat that takes pictures of Earth at 3 m resolution.", None, {})
    assert recommend.CAMERA_SHARE_MAX is None
    design.builder_design("A 3U CubeSat with a camera.", None, {})
    assert recommend.CAMERA_SHARE_MAX == design.CAMERA_SHARE
    design.builder_design("Design a CubeSat that takes pictures of Earth.", None, {})
    assert recommend.CAMERA_SHARE_MAX is None


def test_reader_handles_awkward_wording():
    from t2s_v6 import prompt
    read = prompt.read("A 3U cubesat at 500km SSO with a 5W payload, 2yr life")
    assert {"qid": "mission.lifetime_years", "value": 2.0, "why": "you asked for 2yr"} in read["answers"]
    box = prompt.read("A box 20 x 15 x 10 cm with a camera and a battery.")
    assert box["container"]["inner_mm"] == [200.0, 150.0, 100.0]
    inches = prompt.read("A box 10 x 8 x 6 inches with a camera and a battery.")
    assert inches["container"] is None
    assert [entry for entry in inches["not_used"] if entry.get("serious") and "mm or cm" in entry["what"]]
    big = prompt.read("A 27U satellite with a telescope.")
    assert [entry for entry in big["not_used"] if entry.get("serious") and entry["what"] == "a 27U size"]


def test_heat_that_would_hold_uses_the_builders_own_balance():
    from t2s_v6 import design
    analysis = {"calcs": {"thermal.nominal": {"value": 1.72534, "inputs": {"A": {"value": 0.1562}, "ε": {"value": 0.85}, "Q_int": {"value": 2.357}}},
                          "thermal.window": {"lo_c": 10.0, "lo_by": "Dragonfly Aerospace Mantis"}}}
    heat = design.heat_that_would_hold(analysis)
    assert heat["about"] == "thermal"
    assert 5.0 < float(heat["title"].split()[1]) < 6.0
    analysis["calcs"]["thermal.nominal"]["value"] = 15.0
    assert design.heat_that_would_hold(analysis) is None


def test_maps_at_a_resolution_is_an_imaging_mission():
    from t2s_v6 import design
    record = design.builder_design("A 6U CubeSat that maps forests at 5 m resolution from a 500 km sun-synchronous orbit for 3 years.", None, {})[0]
    assert record["answers"]["mission.type"]["value"] == "earth_observation"
    assert record["answers"]["imaging.gsd_m"]["value"] == 5.0


def test_the_same_sentence_gives_the_same_parts_on_every_run():
    """Python orders a set differently from run to run. The Builder's ranking took its price currency from such an
    order when two currencies tied, so the same sentence could give different wheels on the next run."""
    import os
    import subprocess
    import sys
    code = ("from t2s_v6 import design, library\n"
            "library.install()\n"
            "analysis = design.builder_design('A 3U satellite with a 40 W radar payload that runs through eclipse.', None, {})[2]\n"
            "print(sorted((slot, [item['id'] for item in pick.get('items') or []]) for slot, pick in analysis['picks'].items()))\n")
    seen = set()
    for seed in ("0", "2"):
        environment = dict(os.environ, PYTHONHASHSEED=seed)
        seen.add(subprocess.run([sys.executable, "-c", code], env=environment, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, check=True).stdout)
    assert len(seen) == 1
