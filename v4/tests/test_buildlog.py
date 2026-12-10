"""Phase 4 run record (redone 2026-11-15): one static index.html per run, from its t2s-run/1 files (service, CLI, MCP
and REST). The page is a CDFAM-style working record with gripper-style timeline and server-side isometric drawings.

Jobs run inline (T2S_V4_WORKERS=0) and data goes to a temporary folder. The steps.json files here are hand-made in
the tests only (contract t2s-steps/1); no committed run carries one yet.
"""
from __future__ import annotations

import json
import re
import shutil
from html import unescape
from pathlib import Path
from urllib.parse import unquote

import pytest
from t2s_v4 import buildlog as B
from t2s_v4 import buildlog_draw as D
from t2s_v4 import cli
from t2s_v4 import contract as C
from t2s_v4 import service as S
from t2s_v4.runs import RunDir

REPO = Path(__file__).resolve().parents[2]
FIXTURE = "v4/fixtures/run-sample"
SMOOTH = REPO / "docs/agent/evidence/phase4/smooth/run"       # committed run folder (geometry.json, part STLs)


def page_text(html: str) -> str:
    """The visible words of a page (tags and the style and script blocks dropped)."""
    html = re.sub(r"<(style|script)>.*?</\1>", " ", html, flags=re.S)
    return unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)))


def section(html: str, sid: str) -> str:
    """The html of one <section id=...> up to the next section."""
    i = html.index(f'id="{sid}"')
    j = html.find("<section", i + 1)
    return html[i: j if j > 0 else len(html)]


def copy_run(v4_data: Path, name: str, src: Path = SMOOTH) -> Path:
    dst = v4_data / "runs" / name
    shutil.copytree(src, dst)
    return dst


# ============================================================================================ the fixture
def test_fixture_log(v4_data):
    out = S.call("generate_build_log", {"run_id": FIXTURE, "out_dir": str(v4_data / "buildlogs" / "fx")})
    assert "error" not in out, out
    res = C.GenerateBuildLogOut.model_validate(out)
    assert res.run_id == "run-20261115-210410-fixture" and res.events == 70 and res.variants == 6
    assert res.verdict == "certified" and res.steps[0] == "The brief" and res.steps[-1] == "Not checked yet"
    assert res.steps == list(B.SECTION_TITLES)
    assert B.GAP_SIZING in res.gaps
    html = Path(res.path).read_text(encoding="utf-8")
    assert Path(res.path) == (v4_data / "buildlogs" / "fx" / "index.html").resolve() and res.size_bytes == len(html.encode())
    text = page_text(html)
    # honesty: the labels, the status mark with shape and word, the open items, sizing equations said to be missing
    for words in ("Concept-level design, not flight hardware", "Conceptual design only", "not flight-qualified",
                  "Not checked yet", "Launch loads and vibration", "Sample data, hand-placed poses",
                  "V4 does not record sizing equations yet", "Simplified box", "Simplified drawing"):
        assert words in text, words
    assert 'class="st st-ok"><svg' in html and "Certified" in text
    assert "Not certified 7 of 9 checks pass" in text            # never rounded up
    # the CDFAM tabs and sections, in order
    for a, b in zip(["process", "issues", "latest", "parts"], ["The process", "Issue log", "Latest layout", "Parts"]):
        assert f'<a href="#{a}" data-tab="{a}">{b}</a>' in html
        assert f'<div class="pane" data-pane="{a}">' in html     # one tab shown at a time, synced to the URL hash
    # status first: the verdict and its sentence, then the totals, then the tabs; the so-far sentence opens the process
    assert html.index('class="status-line"') < html.index('class="totals') < html.index('class="tabs"') < html.index('class="lede so-far"')
    order = [html.index(f'id="{x}"') for x in ("process", "timeline", "decided", "variants", "steps", "not-checked",
                                               "events", "issues", "latest", "parts")]
    assert order == sorted(order)
    assert '<link rel="icon" href="data:,">' in html
    assert "benchmarks.runner" not in text and " cv " not in text and "BRKGA" not in text
    # sources: vendor links, mass sources, file references with sha256
    run = json.loads((REPO / FIXTURE / "run.json").read_text())
    for p in run["parts"]:
        assert p["mass_source"] in text
        if p.get("source_url"):
            assert f'href="{p["source_url"]}"' in html
    best = run["best_variant_id"]
    assert f"variants.json, entry {best}" in text and "sha256" in text
    # every event has an anchor, and the failure payloads are there as recorded
    for seq in range(1, 71):
        assert f'id="ev-{seq}"' in html
    raw = unescape(html)
    assert '"axis": "-y"' in raw and '"mm": 4.6' in raw
    assert "Moving CubeSpace CubeWheel CW0162 (3) by 4.6 mm along -y would clear the wall." in text


def test_page_is_static_and_deterministic(v4_data):
    a = S.call("generate_build_log", {"run_id": FIXTURE, "out_dir": str(v4_data / "buildlogs" / "a")})
    b = S.call("generate_build_log", {"run_id": FIXTURE, "out_dir": str(v4_data / "buildlogs" / "b")})
    assert a["sha256"] == b["sha256"]
    html = Path(a["path"]).read_text(encoding="utf-8")
    assert "<link" not in html.replace('<link rel="icon" href="data:,">', "") and not re.search(r'\bsrc\s*=', html) and "@import" not in html
    # CSS and SVG refer only to the embedded font and the page's own patterns; nothing is fetched
    urls = re.findall(r"url\(([^)]{0,40})", html)
    assert urls and all(u.startswith(("data:font/woff2;base64,", "#t2s-")) for u in urls), set(u[:20] for u in urls)
    assert html.count("data:font/woff2;base64,") == 1
    assert html.count("<script>") == 1 and "fetch(" not in html and "XMLHttpRequest" not in html
    assert "http://" not in html.replace('xmlns="http://www.w3.org/2000/svg"', "")


def test_load_run_reads_both_layouts(v4_data):
    d = B.load_run(REPO / FIXTURE)
    assert d.layout == "fixture" and list(d.variants)[0] == "v1-s1" and len(d.events) == 70
    d = B.load_run(SMOOTH)
    assert d.layout == "run-folder" and len(d.variants) == 6 and d.geometry("v4-s1")["static_boxes"]
    assert d.steps("v4-s1") is None


def test_sentences():
    d = B.load_run(REPO / FIXTURE)
    s = B.Story(d)
    over = C.Failure(check="layout_validated", parts=["dragonfly-aerospace-gecko", "spacemanic-celeste"],
                     measured=-1.0, limit=2.2, unit="mm", level="OVERLAP", hint=C.Hint(direction=[0, 0, 1]))
    assert B.failure_sentence(s, over) == ("Dragonfly Aerospace Gecko and Spacemanic Celeste overlap, settled at "
                                           "level OVERLAP, where 2.2 mm is needed.")
    assert B.hint_sentence(s, over) == "Moving Spacemanic Celeste along (0, 0, 1) would separate them."
    com = C.Failure(check="engineering_violations", parts=[p.part_id for p in d.run.parts if p.role == "packed"],
                    measured=35.9, limit=20.0, unit="mm", hint=C.Hint(axis="-y", mm=15.9))
    assert B.hint_sentence(s, com) == "Shifting the packed parts by 15.9 mm along -y would fix it."
    assert "for the 9 packed parts together" in B.failure_sentence(s, com)
    assert B.safe_url("javascript:alert(1)") is None and B.safe_url("https://x.org/a") == "https://x.org/a"


# ============================================================================================ the committed smooth run
@pytest.fixture
def smooth_log(v4_data):
    copy_run(v4_data, "run-smooth-copy")
    out = S.call("generate_build_log", {"run_id": "run-smooth-copy"})
    assert "error" not in out, out
    return out, Path(out["path"]).read_text(encoding="utf-8")


def test_header_status_and_so_far(smooth_log):
    out, html = smooth_log
    text = page_text(html)
    assert "Certified Search layout, try 1 of 3 passes all 9 checks in 3U, with a smallest gap of at least 2.2 mm" in text  # mark, then sentence
    assert "6 layouts, 3 certified, 12,048 evaluations and 32.4 s from the brief to the last verdict." in text
    assert "no language model drove the run, so no tokens were spent" in text
    # no run-in "Status." or "So far." labels; the status line comes first and the so-far sentence opens the process
    assert "<b>Status.</b>" not in html and "<b>So far.</b>" not in html
    assert html.index('class="status-line"') < html.index('id="process-h"') < html.index('class="lede so-far"')
    # the heading leaves out the brief file's note in brackets
    h1 = html[html.index('<h1 id="title-h"'): html.index("</h1>")]
    assert "(" not in h1
    # the totals strip: verdict, layouts, certified, evaluations, wall time, tokens
    strip = html[html.index('<dl class="totals">'): html.index("</dl>")]
    for k in ("Verdict", "Layouts", "Certified", "Evaluations", "Wall time", "Tokens, rules only"):
        assert f"<dt>{k}</dt>" in strip
    assert ">12,048<" in strip and ">32.4 s<" in strip
    assert "Recorded Nov 15, 2026 07:31 UTC-8".lower() in text.lower()
    assert "3U navigation demo with two printed L-brackets" in text


def test_timeline_one_axis_numbered_stages_by_actor(smooth_log):
    _, html = smooth_log
    tl = html[html.index('id="timeline"'): html.index('id="decided"')]
    cards = re.findall(r'<li class="ms ms-(\w+)">', tl)
    # brief validated, parts chosen, six variants, run finished, BOM written
    assert len(cards) == 10 and cards[:2] == ["brief", "brief"] and cards.count("certify") == 4
    assert len(re.findall(r'<text class="tl-n"', tl)) == 10            # one numbered circle per stage on the axis
    for lane in ("System", "Proposer", "Packer", "Certifier"):
        assert f'<text class="tl-lane" x="0"' in tl and f">{lane}</text>" in tl
    assert "Agent</text>" not in tl                                       # no agent acted in this run
    assert "quiet" in tl and "url(#t2s-quiet)" in tl                      # the 29 s of packing with no events
    text = page_text(tl)
    assert "Builder layout, try 2 of 3 packed, not certified" in text and "Search layout, try 1 of 3 packed and certified" in text
    assert "Run finished, 3 of 6 certified" in text and "BOM written for v4-s1" in text
    assert "Packer, Builder packer" in text and "System, validate_brief" in text
    assert tl.count('class="dwg thumb"') == 10                            # a drawing per stage


def test_design_space_drawn_with_named_colours(smooth_log):
    _, html = smooth_log
    ds = page_text(html[html.index('id="decided"'): html.index('id="variants"')])
    for words in ("May use", "Must keep", "Must avoid", "ROOM", "93.6 × 93.6 × 334.1", "CENTRE-OF-MASS BOX",
                  "40 × 40 × 140", "CORNER RAILS", "8.5", "HARNESS CHANNEL", "10 × 83",
                  "Read from variants/v1-s2/geometry.json", "never a sketch", "deterministic",
                  "No language model placed a part."):
        assert words in ds, words
    seg = html[html.index('id="decided"'): html.index('id="variants"')]
    assert seg.count('fill="url(#t2s-hatch)" stroke="#c0471a" stroke-width="1.5"') == 5   # 4 rails, harness channel


def test_variants_band_ranks_every_layout(smooth_log):
    _, html = smooth_log
    band = section(html, "variants")
    assert "6 variants · 3 certified" in page_text(band)
    tiles = re.findall(r'<li class="vt" id="v-([^"]+)">', band)
    # certified first; among layouts equal on checks and fill, the better balanced one first
    assert set(tiles[:3]) == {"v4-s1", "v4-s2", "v4-s3"} and set(tiles[3:]) == {"v1-s1", "v1-s2", "v1-s3"}
    assert band.count("st st-ok") == 3 and band.count("6 of 9 checks pass") == 3
    assert band.count("dwg thumb dark") == 6 and "#22a06b" not in band     # dark-section subsystem hexes used
    assert "#8b5cf6" in band                                               # the computer, in its dark-section violet


def test_issue_log_rows(smooth_log):
    _, html = smooth_log
    log = section(html, "issues")
    rows = re.findall(r"<tr><td data-label=\"When\"", log)
    assert len(rows) == 3
    text = page_text(log)
    assert "3 issues are logged from this run's events. 2 open and 1 known limit." in text
    assert "No imported CAD for GomSpace NanoMind A3200, Spacemanic Celeste" in text and "Known limit" in text
    # layout_validated and engineering_violations fail on the same recorded cause, so they share one row
    assert "2 checks fail on one cause (layout check; engineering rules)." in text
    assert "The same in Builder layout, try 2 of 3, Builder layout, try 3 of 3 and Builder layout, try 1 of 3" in text
    assert "Open for the Builder packer. Search layout, try 3 of 3 packs the same parts and passes" in text
    assert "Whose" in text and "Builder packer" in text and "3 layouts not certified." in text
    # the hint says what it fixes: the centre of mass, the row's one cause
    assert "Shifting the packed parts by 19.86 mm along -y would bring the centre of mass inside the CDS box." in text
    assert "Inconclusive" not in text                                      # conclusive=False is a layout failure


def test_latest_layout_tags_picker_checks_and_files(smooth_log):
    out, html = smooth_log
    lat = section(html, "latest")
    text = page_text(lat)
    assert ("Search layout, try 1 of 3 is ranked first in this run, and the BOM is for it. It ties with 2 other layouts on verdict, "
            "checks passed and fill, and a tie is ordered by variant id, so being first says nothing more about it. "
            "It passes all 9 checks.") in text
    for words in ("SMALLEST GAP", "≥ 2.2", "CENTRE OF MASS", "21.1", "MM OFF CENTRE", "MASS", "0.565",
                  "KG OF 3 KG", "9 OF 9 CHECKS PASS"):
        assert words in text, words
    assert lat.count('class="pk"') == 5 and 'data-part="spacemanic-celeste"' in lat   # Assembly + 4 parts
    assert lat.count('class="pin"') == 2 and lat.count("<li><span class=\"pin pin-s\">") == 4
    assert lat.count('<tr><td data-label="Result">') == 9
    # files: relative links that resolve to the run folder; proof and certificate because it is certified
    base = Path(out["path"]).parent
    hrefs = re.findall(r'href="([^"#][^"]*)"', lat)
    assert hrefs and all(not h.startswith(("/", "file:", "http")) for h in hrefs)
    for h in hrefs:
        assert (base / unquote(h)).resolve().is_file(), h
    assert any(h.endswith("variants/v4-s1/proof.md") for h in hrefs)
    assert any(h.endswith("variants/v4-s1/certificate.json") for h in hrefs)


def test_parts_table_why_files_and_bom(smooth_log):
    out, html = smooth_log
    parts = section(html, "parts")
    text = page_text(parts)
    for words in ("What it does", "Why it is here", "Named in the brief", "Your STL part", "Added by V3's Builder",
                  "Computer, packed", "Structure, frame, not packed", "catalog S1", "40 × 30 × 30 mm",
                  "real parts you can buy today", "Bill of materials", "Total at catalog masses", "no file"):
        assert words in text, words
    base = Path(out["path"]).parent
    stl = re.findall(r'href="([^"]+\.stl)"', parts)
    # the run folder's meshes for the four packed units, and the brief's own STL file (in the repo, outside V4 data:
    # not linked, because a link may only stay inside one of the two roots)
    assert len(stl) == 4 and all((base / unquote(h)).resolve().is_file() for h in stl)
    assert "STL, simplified box" in text


def test_no_local_paths_in_the_page(smooth_log, v4_data):
    _, html = smooth_log
    assert str(REPO) not in html and str(v4_data) not in html and str(Path.home()) not in html


def test_committed_evidence_pages_link_only_to_files_that_exist():
    """The Phase 4 evidence pages are generated in v4/out/evidence/phase4/<name> and copied to the same depth under
    docs/agent/evidence/phase4/, so every relative link must still resolve there."""
    ev = REPO / "docs/agent/evidence/phase4"
    for name in ("smooth", "fixed", "fixture"):
        html = (ev / name / "index.html").read_text(encoding="utf-8")
        assert '<meta name="generator" content="t2s4 buildlog/2">' in html
        links = [h for h in re.findall(r'href="([^"]+)"', html) if not h.startswith(("#", "https://"))]
        assert links, name
        for h in links:
            assert not h.startswith(("/", "file:", "http:")) and (ev / name / unquote(h)).resolve().is_file(), (name, h)


def test_steps_missing_is_said_plainly(smooth_log):
    out, html = smooth_log
    steps = html[html.index('id="steps"'):]
    assert "was packed before V4 recorded placement steps" in page_text(steps[:2000])
    assert B.GAP_STEPS in out["gaps"]


# ============================================================================================ steps.json (t2s-steps/1)
def _steps_doc(v: dict, parts: dict, n_imp: int = 70) -> dict:
    pl = v["placements"]
    frames = []
    for i, p in enumerate(pl):
        pose = dict(p)
        if i == 1:      # this frame carries only orient and position: the record rebuilds the world box
            pose = {"part_id": p["part_id"], "orient": p["orient"], "position_mm": p["position_mm"]}
        frames.append({"part_id": p["part_id"], "pose": pose, "note": f"Frame {i + 1} <script>alert(1)</script>"})
    imps = []
    for i in range(n_imp):
        poses = {}
        for p in pl:
            d = [0.0, 0.0, -float(n_imp - i)]
            poses[p["part_id"]] = {**p, "position_mm": [a + b for a, b in zip(p["position_mm"], d)],
                                   "world_min_mm": [a + b for a, b in zip(p["world_min_mm"], d)],
                                   "world_max_mm": [a + b for a, b in zip(p["world_max_mm"], d)]}
        # contract t2s-steps/1: index is 1-based over every recorded improvement, first 1 and last = recorded
        idx = 1 + round(i * (n_imp + 4) / max(1, n_imp - 1))
        imps.append({"index": idx, "evals": 10 + 25 * i, "score": {"cv": max(0, 2 - i), "g": 5.0 - 0.05 * i},
                     "placed": [p["part_id"] for p in pl], "poses": poses, "note": ""})
    return {"run_id": v["run_id"], "variant_id": v["variant_id"], "schema": "t2s-steps/1", "available": True,
            "reason": None, "packer": "V4", "seed": 1, "budget_evals": 2000,
            "placement": {"order": [p["part_id"] for p in pl], "is_decoder_order": False,
                          "how": "Parts are listed in the order of their recorded keys.", "frames": frames},
            "search": {"evals_total": 2000, "improvements": imps, "recorded": n_imp + 5, "kept": n_imp,
                       "dropped": 5, "how": "An improvement is a layout better than every one before it."}}


def test_steps_drawn_from_a_hand_made_steps_json(v4_data):
    root = copy_run(v4_data, "run-steps")
    v = json.loads((root / "variants/v4-s1/variant.json").read_text())
    parts = {p["part_id"]: p for p in json.loads((root / "run.json").read_text())["parts"]}
    (root / "variants/v4-s1/steps.json").write_text(json.dumps(_steps_doc(v, parts)))
    out = S.call("generate_build_log", {"run_id": "run-steps"})
    assert "error" not in out and B.GAP_STEPS not in out["gaps"]
    html = Path(out["path"]).read_text(encoding="utf-8")
    steps = html[html.index('id="steps"'): html.index('id="issues"')]
    text = page_text(steps)
    assert "The order the parts went in" in text and "The better layouts the search found" in text
    assert "This is a display order; the packer did not record its sequence." in text
    for i in range(1, 5):
        assert f"Placement · part {i} of 4" in text
    assert steps.count('<li class="sheet">') == 4 + 12                    # 4 placement frames, 12 of 70 improvements
    assert "Showing 12 of 70 kept frames, the first, the last and the rest evenly spaced." in text
    assert "The search recorded 75 improvements and kept 70; 5 were dropped to keep the record short." in text
    # sheets name the recorded frame (index of recorded), not the position among the kept ones
    assert "Improvement 1 of 75" in text and "Improvement 75 of 75" in text and "Improvement 70 of 70" not in text
    # the two frames that still break a rule are not plotted: their weighted score does not decide them
    assert '<svg class="chart"' in steps and steps.count("<circle") >= 68
    assert "Drawn here are the first layout, the first that breaks no rule and the last" in text
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    # the frame that carried only orient and position is drawn where the recorded world box says
    assert steps.count('class="part"') >= 1 + 2 + 3 + 4


def test_steps_unavailable_or_unknown_schema(v4_data):
    root = copy_run(v4_data, "run-steps-off")
    (root / "variants/v4-s1/steps.json").write_text(json.dumps(
        {"schema": "t2s-steps/1", "available": False, "reason": "This variant was packed before recording existed."}))
    html = Path(S.call("generate_build_log", {"run_id": "run-steps-off"})["path"]).read_text(encoding="utf-8")
    assert "No step drawings for Search layout, try 1 of 3. This variant was packed before recording existed." in page_text(html)
    (root / "variants/v4-s1/steps.json").write_text(json.dumps({"schema": "t2s-steps/9", "available": True}))
    out = S.call("generate_build_log", {"run_id": "run-steps-off", "out_dir": str(v4_data / "buildlogs" / "x")})
    assert "has schema t2s-steps/9, not t2s-steps/1" in page_text(Path(out["path"]).read_text(encoding="utf-8"))


def test_pose_box_rebuilds_recorded_world_boxes():
    """The fallback for poses without a world box gives exactly the boxes the certifier recorded."""
    d = B.load_run(SMOOTH)
    s = B.Story(d)
    for v in d.variants.values():
        for p in v.placements:
            lo, hi = B.pose_box(s, p.part_id, {"orient": p.orient, "position_mm": list(p.position_mm)})
            assert lo == pytest.approx(p.world_min_mm, abs=1e-6) and hi == pytest.approx(p.world_max_mm, abs=1e-6)
    assert B.pose_box(s, "nope", {"orient": 0, "position_mm": [0, 0, 0]}) is None
    assert B.pose_box(s, v.placements[0].part_id, {"orient": 99, "position_mm": [0, 0, 0]}) is None


def test_rotations_match_v3():
    from t2s.core.rotations import ROTATIONS
    assert [tuple(tuple(int(x) for x in r) for r in m) for m in ROTATIONS] == D.ROTATIONS


def test_paint_order_and_flip():
    # Upright, as the story draws it: z up, seen from (+x, -y, +z). A box higher up is drawn over a lower one either way;
    # one further along +x is nearer, and the flipped view (turned 180 degrees about z) puts it behind.
    iso = D.Iso([-50, -50, -170], [50, 50, 170])
    hi = D.Box([0, 0, 100], [10, 10, 110], part_id="hi")
    lo = D.Box([0, 0, -110], [10, 10, -100], part_id="lo")
    flipped = D.Iso([-50, -50, -170], [50, 50, 170], flip=True)
    assert [b.part_id for b in D._paint_order(iso, [hi, lo])] == ["lo", "hi"]
    assert [b.part_id for b in D._paint_order(flipped, [hi, lo])] == ["lo", "hi"]
    px = D.Box([30, 0, 0], [40, 10, 10], part_id="px")
    mx = D.Box([-40, 0, 0], [-30, 10, 10], part_id="mx")
    assert [b.part_id for b in D._paint_order(iso, [px, mx])] == ["mx", "px"]
    assert [b.part_id for b in D._paint_order(flipped, [px, mx])] == ["px", "mx"]
    # lying down (the old view): the longest axis runs along u
    lying = D.Iso([-50, -50, -170], [50, 50, 170], upright=False)
    lying_f = D.Iso([-50, -50, -170], [50, 50, 170], flip=True, upright=False)
    assert [b.part_id for b in D._paint_order(lying, [hi, lo])] == ["lo", "hi"]
    assert [b.part_id for b in D._paint_order(lying_f, [hi, lo])] == ["hi", "lo"]
    thin = B._thin(list(range(70)), 12)
    assert len(thin) == 12 and thin[0] == 0 and thin[-1] == 69 and B._thin([1, 2], 12) == [1, 2]


# ============================================================================================ agents, escaping
def test_agent_run_shows_model_and_tokens(v4_data):
    root = copy_run(v4_data, "run-agent")
    lines = (root / "events.jsonl").read_text().splitlines()
    last = json.loads(lines[-1])
    ev = {**last, "seq": last["seq"] + 1, "stage": "fix", "kind": "note", "variant_id": None,
          "actor": {"role": "proposer", "who": "claude-code", "model": "claude-opus-5-5"},
          "summary": "Asked for the run record.", "data": {"text": "Asked for the run record."},
          "evidence": [], "cost": {"tokens": 12345, "usd": 0.5}, "wall_s": 0.0, "supersedes": None}
    (root / "events.jsonl").write_text("\n".join(lines + [json.dumps(ev)]) + "\n")
    html = Path(S.call("generate_build_log", {"run_id": "run-agent"})["path"]).read_text(encoding="utf-8")
    text = page_text(html)
    assert "model claude-opus-5-5" in text and "12,345 tokens recorded (US$0.5)" in text
    assert "Token use" in text and "<dt>Tokens</dt>" in html and ">12,345<" in html
    assert ">Agent</text>" in html                                        # the agent gets its own lane


def test_untrusted_text_is_escaped(v4_data):
    root = copy_run(v4_data, "run-xss")
    run = json.loads((root / "run.json").read_text())
    run["brief"]["title"] = '<img src=x onerror=alert(1)> "quoted" & co'
    run["brief"]["mission_summary"] = "</blockquote><script>alert(2)</script>"
    run["parts"][0]["name"] = "<b>bold</b> board"
    (root / "run.json").write_text(json.dumps(run))
    html = Path(S.call("generate_build_log", {"run_id": "run-xss"})["path"]).read_text(encoding="utf-8")
    assert "<img src=x" not in html and "<script>alert(2)" not in html and "<b>bold</b>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt; &quot;quoted&quot; &amp; co" in html
    assert "&lt;b&gt;bold&lt;/b&gt; board" in html


# ============================================================================================ a real run with a fix
@pytest.fixture
def fixed_run(v4_data, small_brief):
    """A run, then an overlapping proposal (fails) and a second proposal that moves the part away."""
    rid = S.call("start_run", {"brief": small_brief, "budget_evals": 300})["run_id"]
    parts = [{"part_id": "gomspace-nanomind-a3200"}, {"part_id": "spacemanic-celeste"},
             {"part_id": "isispace-vhf-uhf-antenna-1u-3u"}]
    bad = [{"part_id": "gomspace-nanomind-a3200", "orient": 0, "position_mm": [0, 0, 0]},
           {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 2]}]
    good = [bad[0], {"part_id": "spacemanic-celeste", "orient": 0, "position_mm": [0, 0, 40]}]
    assert S.call("propose_layout", {"run_id": rid, "parts": parts, "poses": bad}) == {"variant_id": "p1"}
    assert S.call("propose_layout", {"run_id": rid, "parts": parts, "poses": good}) == {"variant_id": "p2"}
    return rid


def test_log_tells_failure_feedback_and_retry(fixed_run, v4_data):
    out = S.call("generate_build_log", {"run_id": fixed_run})
    assert "error" not in out, out
    assert Path(out["path"]) == (v4_data / "buildlogs" / fixed_run / "index.html").resolve()
    assert out["events"] == RunDir(fixed_run).last_seq() and out["variants"] == 8
    assert B.GAP_PROPOSER in out["gaps"] and B.GAP_AGENT in out["gaps"]
    html = Path(out["path"]).read_text(encoding="utf-8")
    text = page_text(html)
    # the timeline names both proposals in order; the variants band shows the failed ones too
    tl = page_text(html[html.index('class="ms-grid"'): html.index('id="decided"')])
    assert tl.index("Your agent's layout not certified") < tl.index("Your agent's layout 2 not certified")
    band = page_text(section(html, "variants"))
    assert "Your agent's layout p1 Not certified" in band and "Your agent's layout 2 p2 Not certified" in band
    # the issue log: what failed on p1 (the overlap, with its payload), whose, and where it stands: p2 tried again
    # (it moved Spacemanic Celeste) and fails on mounting, so the row stays open
    log_html = section(html, "issues")
    log = page_text(log_html)
    i_over = log.index("GomSpace NanoMind A3200 and Spacemanic Celeste overlap.")
    i_retry = log.index("Your agent's layout 2 tried again and is not certified either. Spacemanic Celeste moved 38 mm along +z.")
    assert i_over < i_retry and "Proposer, through propose_layout" in log
    assert '&quot;level&quot;: &quot;OVERLAP&quot;' in log_html
    assert "Moving Spacemanic Celeste along (0.04, 0.07, 1) would separate them." in log
    assert "2 layouts came through propose_layout; the run files do not record who called it" in text
    assert "The sha256 of brief.json matches the one recorded in run.json." in text
    # the run itself is untouched: the log writes nothing into the run folder
    assert not (RunDir(fixed_run).root / "index.html").exists()


def test_fix_loop_from_the_committed_agent_run(v4_data):
    """The Phase 3 A-cell run: the six packer variants fail, then p1 (proposed through MCP) is certified."""
    copy_run(v4_data, "run-a-cell", REPO / "docs/agent/evidence/phase3/tool-design/A-simple-3u-amateur-relay/runs/"
                                          "run-20261115-063309-ce61")
    html = Path(S.call("generate_build_log", {"run_id": "run-a-cell"})["path"]).read_text(encoding="utf-8")
    log_html = section(html, "issues")
    log = page_text(log_html)
    assert "Fixed by proposal p1, which passes all 8 checks. p1 answers the certifier's feedback on v4-s2." in log
    assert "AAC Clyde Space OPTIMUS-40 moved 12 mm along +x." in log
    assert "The certifier's hint for it was 5.12 mm along +x." in log
    assert "1 fixed, 3 open and 1 known limit." in log and log_html.count("st st-ok") == 1
    assert "Search packer" in log and "3 layouts not certified." in log
    lat = page_text(section(html, "latest"))
    assert "Your agent's layout is ranked first in this run, and the BOM is for it. It passes" in lat and "8 OF 8 CHECKS PASS" in lat
    steps = page_text(html[html.index('id="steps"'): html.index('id="issues"')])
    assert "is a proposed layout. Its poses were given through propose_layout and then checked" in steps


# ============================================================================================ misuse
def test_errors(v4_data, tmp_path):
    out = S.call("generate_build_log", {"run_id": "run-nope"})
    assert out["error"]["code"] == "unknown_run"
    out = S.call("generate_build_log", {"run_id": "v4/fixtures"})
    assert out["error"]["code"] == "unknown_run"
    out = S.call("generate_build_log", {"run_id": "../../../etc"})
    assert out["error"]["code"] in ("invalid_argument", "unknown_run")
    out = S.call("generate_build_log", {"run_id": FIXTURE, "out_dir": "/etc/t2s-buildlog"})
    assert out["error"]["code"] == "invalid_argument" and "outside the repo" in out["error"]["message"]
    foreign = v4_data / "buildlogs" / "foreign"
    foreign.mkdir(parents=True)
    (foreign / "index.html").write_text("<html>someone else's page</html>")
    out = S.call("generate_build_log", {"run_id": FIXTURE, "out_dir": str(foreign)})
    assert out["error"]["code"] == "invalid_argument" and "not made by the build log" in out["error"]["message"]
    assert (foreign / "index.html").read_text() == "<html>someone else's page</html>"
    out = S.call("generate_build_log", {"run_id": FIXTURE, "bogus": 1})
    assert out["error"]["code"] == "invalid_argument"


def test_old_build_log_page_is_overwritten(v4_data):
    """A page made by the earlier generator (t2s4 buildlog/1) carries the same marker, so it is replaced."""
    out_dir = v4_data / "buildlogs" / "old"
    out_dir.mkdir(parents=True)
    (out_dir / "index.html").write_text('<!doctype html>\n<meta name="generator" content="t2s4 buildlog/1">')
    out = S.call("generate_build_log", {"run_id": FIXTURE, "out_dir": str(out_dir)})
    assert "error" not in out and 't2s4 buildlog/2' in (out_dir / "index.html").read_text()


# ============================================================================================ transports
def test_cli(capsys, v4_data):
    assert cli.main(["buildlog", FIXTURE, "--out", str(v4_data / "buildlogs" / "cli"), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out == S.call("generate_build_log", {"run_id": FIXTURE, "out_dir": str(v4_data / "buildlogs" / "cli")})
    assert cli.main(["buildlog", FIXTURE, "--out", str(v4_data / "buildlogs" / "cli")]) == 0
    printed = capsys.readouterr().out
    assert "Build log of run-20261115-210410-fixture written to" in printed and "sizing equations" in printed
    assert cli.main(["buildlog", "run-missing"]) == 1


def test_mcp(v4_data):
    from test_mcp_tools import mcp_call, tool
    args = {"run_id": FIXTURE, "out_dir": str(v4_data / "buildlogs" / "mcp")}
    err, out = tool("generate_build_log", args)
    assert not err and out == S.call("generate_build_log", args)
    err, out = tool("generate_build_log", {"run_id": "run-nope"})
    assert err and out["error"]["code"] == "unknown_run"
    tools = {t.name: t for t in mcp_call(lambda c: c.list_tools()).tools}
    t = tools["generate_build_log"]
    assert t.annotations.read_only_hint is False and t.annotations.idempotent_hint is True
    assert set(t.input_schema["properties"]) == {"run_id", "out_dir", "reason"}     # reason: activity feed only


def test_rest(v4_data, small_brief):
    from fastapi.testclient import TestClient
    from t2s_v4.api import app
    with TestClient(app) as c:
        rid = c.post("/api/v4/runs", json={"brief": small_brief, "budget_evals": 200}).json()["run_id"]
        r = c.post(f"/api/v4/runs/{rid}/buildlog")
        assert r.status_code == 200 and r.json()["run_id"] == rid and Path(r.json()["path"]).is_file()
        assert r.json() == S.call("generate_build_log", {"run_id": rid})
        r = c.post(f"/api/v4/runs/{rid}/buildlog", json={"out_dir": str(v4_data / "buildlogs" / "rest")})
        assert r.status_code == 200 and r.json()["path"].endswith("rest/index.html")
        r = c.post("/api/v4/call/generate_build_log", json={"run_id": FIXTURE, "out_dir": str(v4_data / "buildlogs" / "f")})
        assert r.status_code == 200 and r.json()["events"] == 70
        r = c.post("/api/v4/runs/run-nope/buildlog")
        assert r.status_code == 404
        r = c.post(f"/api/v4/runs/{rid}/buildlog", json={"out_dir": "/etc/x"})
        assert r.status_code == 400
