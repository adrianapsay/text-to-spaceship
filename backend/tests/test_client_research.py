"""Dadmehr's nesting benchmark and parts library through t2s.client.research and the t2s command, on a small
copy of their file formats (the real folders live on his branches, outside this repository)."""
from __future__ import annotations

import json

import pytest

from t2s.client.cli import main
from t2s.client.core import T2SError
from t2s.client.research import Research

LEADERBOARD = """dataset,k,rank,algorithm,n,score,ci99_low,ci99_high,aspect_ratio,com_offset_pct,min_gap_mm,seconds
cuboids,10,1,grasp_ems,100,0.8165,0.8103,0.8228,2.676,2.98,0.500,5.101
cuboids,10,2,best_of_fast,300,0.8120,0.8050,0.8190,4.595,3.66,0.512,0.189
cuboids,10,3,shelf_packing,300,0.5000,0.4900,0.5100,6.000,4.00,0.500,0.010
cuboids,20,1,best_of_fast,300,0.7900,0.7850,0.7950,4.100,3.10,0.500,0.300
cuboids,20,2,grasp_ems,100,0.7700,0.7650,0.7750,2.700,2.90,0.500,5.000
cuboids,20,3,shelf_packing,300,0.4800,0.4700,0.4900,6.100,4.20,0.500,0.020
real_shapes,10,1,best_of_fast,300,0.4000,0.3950,0.4050,5.000,3.00,0.600,0.500
real_shapes,10,2,grasp_ems,100,0.3900,0.3850,0.3950,3.000,2.80,0.600,5.100
"""
CATALOG = """image,id,category,subcategory,name,vendor,model,status,x_mm,y_mm,z_mm,mass_g,material,source_type,source_url,first_available_year,cost,faces
a.png,wheel_small,adcs,reaction_wheel,Small reaction wheel,WheelCo,RW1,in_production,25,25,15,30,al,datasheet,http://x,2020,,10
b.png,wheel_big,adcs,reaction_wheel,Big reaction wheel,WheelCo,RW9,in_production,50,50,30,250,al,unverified,http://x,2020,,10
c.png,eps_board,power,eps,EPS board PC/104,PowerCo,P1,in_production,90,96,12,90,fr4,datasheet,http://x,2019,,10
"""


@pytest.fixture()
def research(tmp_path):
    bench = tmp_path / "nesting_bench"
    (bench / "results" / "algorithm_cards").mkdir(parents=True)
    (bench / "results" / "leaderboard.csv").write_text(LEADERBOARD, encoding="utf-8")
    (bench / "results" / "order_findings.md").write_text("# Order study findings\n", encoding="utf-8")
    cards = {"grasp_ems": {"family": "search", "what": "Randomized EMS constructions.", "image": "grasp_ems.png"},
             "best_of_fast": {"family": "shape", "what": "Runs the fast packers and keeps the densest."}}
    (bench / "results" / "algorithm_cards" / "cards.json").write_text(json.dumps(cards), encoding="utf-8")
    parts = tmp_path / "satellite_parts"
    parts.mkdir()
    (parts / "catalog.csv").write_text(CATALOG, encoding="utf-8")
    for cat, pid in (("adcs", "wheel_small"), ("adcs", "wheel_big"), ("power", "eps_board")):
        (parts / cat / pid).mkdir(parents=True)
        rec = {"id": pid, "mass_g": 1, "source": {"type": "datasheet"}, "reference_images": ["big"]}
        (parts / cat / pid / "part.json").write_text(json.dumps(rec), encoding="utf-8")
    return Research(bench_dir=bench, parts_dir=parts)


def test_overall_ranks_every_algorithm_by_mean_rank(research):
    r = research.nesting_benchmark()
    assert [o["algorithm"] for o in r["overall"]] == ["best_of_fast", "grasp_ems", "shelf_packing"]
    assert r["overall"][0] == {"algorithm": "best_of_fast", "family": "shape", "mean_rank": 1.33, "wins": 2,
                               "groups": 3, "mean_score": 0.6673}
    assert r["groups_ranked"] == 3 and r["part_counts"] == [10, 20] and "groups" not in r
    assert "not the app's Benchmarks page" in r["about"]


def test_a_group_shows_ties_with_the_leader_from_the_99_percent_intervals(research):
    g = research.nesting_benchmark(dataset="cuboids", k=10)["groups"]
    assert len(g) == 1 and g[0]["algorithms_ranked"] == 3
    rows = g[0]["ranking"]
    assert rows[0]["tied_with_leader"] is False                       # the leader itself
    assert rows[1]["tied_with_leader"] is True                        # 0.8190 reaches the leader's 0.8103
    assert rows[2]["tied_with_leader"] is False
    assert rows[0]["ci99"] == [0.8103, 0.8228]


def test_top_keeps_the_named_algorithm_wherever_it_ranks(research):
    g = research.nesting_benchmark(dataset="cuboids", top=1, algorithm="shelf_packing")["groups"]
    assert [[x["algorithm"] for x in grp["ranking"]] for grp in g] == [["grasp_ems", "shelf_packing"],
                                                                      ["best_of_fast", "shelf_packing"]]


def test_one_algorithm_has_its_card_and_one_line_per_group(research):
    r = research.nesting_benchmark(algorithm="grasp_ems")
    assert r["algorithm"]["what"] == "Randomized EMS constructions." and "image" not in r["algorithm"]
    assert r["algorithm"]["overall"]["wins"] == 1 and "overall" not in r
    assert [(g["category"], g["k"], g["rank"], g["leader"]) for g in r["by_group"]] == [
        ("cuboids", 10, 1, "grasp_ems"), ("cuboids", 20, 2, "best_of_fast"), ("real_shapes", 10, 2, "best_of_fast")]
    assert r["by_group"][2]["tied_with_leader"] is True


def test_unknown_names_list_what_exists(research):
    with pytest.raises(T2SError, match="Categories: cuboids, real_shapes"):
        research.nesting_benchmark(dataset="spheres")
    with pytest.raises(T2SError, match="Part counts: 10, 20"):
        research.nesting_benchmark(k=50)
    with pytest.raises(T2SError, match="Algorithms: best_of_fast, grasp_ems, shelf_packing"):
        research.nesting_benchmark(algorithm="magic")
    assert research.nesting_benchmark(order_study=True)["order_study"].startswith("# Order study")


def test_parts_search_by_words_mass_box_and_source(research):
    assert [p["id"] for p in research.search_parts("reaction wheel")["parts"]] == ["wheel_small", "wheel_big"]
    assert [p["id"] for p in research.search_parts("wheel", max_mass_g=100)["parts"]] == ["wheel_small"]
    # 90 x 96 x 12 fits a 12 x 100 x 100 box turned on its side, not a 100 x 100 x 10 one; the 15 mm wheel does not
    assert [p["id"] for p in research.search_parts(fits_within_mm=[12, 100, 100])["parts"]] == ["eps_board"]
    assert [p["id"] for p in research.search_parts(category="power", fits_within_mm=[100, 100, 10])["parts"]] == []
    assert [p["id"] for p in research.search_parts(source_type="unverified")["parts"]] == ["wheel_big"]
    every = research.search_parts()
    assert every["categories"] == {"adcs": 2, "power": 1} and every["matches"] == 3
    capped = research.search_parts(limit=1)
    assert len(capped["parts"]) == 1 and "Showing 1 of 3" in capped["note"]


def test_one_part_is_its_record_without_the_photo_list(research):
    p = research.part("eps_board")
    assert p["id"] == "eps_board" and "reference_images" not in p and p["folder"].endswith("power/eps_board")
    with pytest.raises(T2SError, match="No part 'nope'"):
        research.part("nope")


def test_a_missing_checkout_says_how_to_get_it(tmp_path):
    r = Research(bench_dir=tmp_path / "no_bench", parts_dir=tmp_path / "no_parts")
    with pytest.raises(T2SError, match="git worktree add ../t2s-nesting-bench dadmehr_nesting_benchmarking"):
        r.nesting_benchmark()
    with pytest.raises(T2SError, match="T2S_SATELLITE_PARTS"):
        r.search_parts("wheel")


def test_the_cli_prints_tables_and_the_same_json(research, capsys):
    assert main(["nesting", "--category", "cuboids", "--k", "10"], research=research) == 0
    out = capsys.readouterr().out
    assert "cuboids, k = 10 (3 algorithms)" in out and "best_of_fast" in out and "tied with #1" in out
    assert main(["--json", "library", "search", "wheel", "--max-mass", "100"], research=research) == 0
    assert json.loads(capsys.readouterr().out) == research.search_parts("wheel", max_mass_g=100)
    assert main(["library", "search", "--fits", "12", "100", "100"], research=research) == 0
    assert "1 part(s)" in capsys.readouterr().out
    assert main(["library", "show", "nope"], research=research) == 1
    assert capsys.readouterr().err.startswith("t2s: No part 'nope'")
