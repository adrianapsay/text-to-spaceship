"""generate_part (Phase 5): the sandboxed build123d runner, its checks, and the operation on every transport.

Needs the CAD environment (v4/cad/.venv: `. tools/env.sh && cd v4/cad && uv sync --frozen`); skipped without it.
Each call starts a sandboxed child that imports build123d (2 to 5 s).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CAD = REPO / "v4" / "cad"
EXAMPLES = CAD / "examples"
CAD_PY = CAD / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")

pytestmark = pytest.mark.skipif(not CAD_PY.is_file(), reason="CAD environment v4/cad/.venv is not built")

THIN = "from build123d import *\nthickness = 0.6\nresult = Box(40, 40, thickness)\n"
OPEN_SHELL = "from build123d import *\nb = Box(10, 10, 10)\nresult = Solid(Shell(b.faces()[:5]))\n"
TWO_SOLIDS = "from build123d import *\nresult = Box(10, 10, 10) + Pos(10, 10, 0) * Box(10, 10, 10)\n"
FORBIDDEN = "import os\nfrom build123d import *\nresult = Box(10, 10, 10)\nos.system('true')\n"
SNEAKY = ("from build123d import *\nresult = Box(10, 10, 10)\nx = result.__class__\nf = open('/etc/hosts')\n"
          "g = getattr(result, 'volume')\nexport_stl(result, 'x.stl')\n")
LOOP = "from build123d import *\nwhile True:\n    pass\nresult = Box(1, 1, 1)\n"
RAISES = "from build123d import *\nresult = Box(10, 10, 10)\nraise ValueError('wall too thin: 0.4 mm')\n"
BIG = "from build123d import *\nresult = Box(300, 20, 20)\n"


def runner(script: str, tmp_path: Path, **kw) -> dict:
    req = {"script": script, "out_dir": str(tmp_path / "out"), **kw}
    p = subprocess.run([str(CAD_PY), "-I", "-B", str(CAD / "runner.py"), "--request", "-"], input=json.dumps(req),
                       capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def failed(res: dict) -> set[str]:
    return {f["check"] for f in res["failures"]}


# ============================================================================================ the runner
def test_runner_catches_a_too_thin_wall(tmp_path):
    res = runner(THIN, tmp_path)
    assert not res["valid"] and failed(res) == {"min_wall_mm"}
    f = res["failures"][0]
    assert f["unit"] == "mm" and f["limit"] == 1.0 and abs(f["measured"] - 0.6) < 0.01 and len(f["at_mm"]) == 3
    assert "Thicken" in f["hint"]
    assert res["measurements"]["watertight"] and res["measurements"]["n_solids"] == 1
    assert "ray casting" in res["measurements"]["min_wall"]["method"]
    # review 3: the rejected mesh is kept only as rejected-part.*, so no brief can name it as part.stl
    assert set(res["files"]) == {"rejected_stl", "rejected_step"}
    assert not (tmp_path / "out" / "part.stl").exists() and (tmp_path / "out" / "rejected-part.stl").is_file()
    # the same plate passes with a lower limit: the limit is a parameter
    ok = runner(THIN, tmp_path, min_wall_mm=0.5)
    assert ok["valid"] and set(ok["files"]) == {"stl", "step"}
    assert not (tmp_path / "out" / "rejected-part.stl").exists()   # the earlier run's rejected mesh is cleared


def test_runner_catches_a_non_watertight_part(tmp_path):
    res = runner(OPEN_SHELL, tmp_path)
    assert not res["valid"] and {"valid_solid", "watertight"} <= failed(res)
    w = next(f for f in res["failures"] if f["check"] == "watertight")
    assert w["unit"] == "edges" and w["measured"] > 0 and w["limit"] == 0


def test_runner_catches_two_solids_touching_at_an_edge(tmp_path):
    res = runner(TWO_SOLIDS, tmp_path)
    assert not res["valid"] and "single_solid" in failed(res)
    f = next(f for f in res["failures"] if f["check"] == "single_solid")
    assert f["measured"] == 2 and f["limit"] == 1 and "overlap" in f["hint"]


def test_runner_rejects_forbidden_constructs_before_running(tmp_path):
    res = runner(FORBIDDEN, tmp_path)
    assert not res["valid"] and failed(res) == {"script_allowed"} and res["run"] == {"ran": False}
    assert res["files"] == {} and not (tmp_path / "out" / "part.stl").exists()
    hit = {f["measured"] for f in res["failures"]}
    assert "import os" in hit and ".system" in hit
    sneaky = {f["measured"] for f in runner(SNEAKY, tmp_path)["failures"]}
    assert {".__class__", "open", "getattr", "export_stl"} <= sneaky


def test_runner_time_limit_and_script_errors(tmp_path):
    res = runner(LOOP, tmp_path, timeout_s=6)
    assert not res["valid"] and failed(res) == {"time_limit"} and res["run"]["timed_out"]
    assert res["run"]["wall_s"] < 30
    res = runner(RAISES, tmp_path)
    assert failed(res) == {"script_ran"} and "wall too thin" in res["failures"][0]["measured"]
    assert "line 3" in res["failures"][0]["measured"]


def test_runner_print_volume_and_envelope(tmp_path):
    res = runner(BIG, tmp_path, material="pla", envelope_mm=[100, 100, 100])
    assert failed(res) == {"print_volume", "envelope"}
    pv = next(f for f in res["failures"] if f["check"] == "print_volume")
    assert pv["measured"] == 300 and pv["limit"] == 250 and pv["unit"] == "mm"
    machined = runner(BIG, tmp_path, material="al6061")      # not additive: no print-volume limit
    assert machined["valid"] and not machined["additive"]


def test_runner_sandbox_is_on_where_available(tmp_path):
    res = runner(THIN, tmp_path, min_wall_mm=0.5)
    assert res["sandbox"] == ("sandbox-exec" if sys.platform == "darwin" else "rlimits-only")
    assert res["python"].startswith("3.13")


@pytest.mark.skipif(sys.platform != "darwin", reason="sandbox-exec is macOS only")
def test_sandbox_profile_denies_network_writes_and_home_reads(tmp_path):
    """Run an unrestricted probe (no AST check) under the runner's profile: the sandbox itself must hold."""
    work = tmp_path / "work"
    work.mkdir()
    probe = tmp_path / "probe.py"
    probe.write_text(
        "import os, socket, subprocess, sys\n"
        "def t(name, fn):\n"
        "    try:\n        fn(); print(name, 'ALLOWED')\n"
        "    except Exception:\n        print(name, 'denied')\n"
        "t('network', lambda: socket.create_connection(('1.1.1.1', 80), timeout=3))\n"
        f"t('write_repo', lambda: open({str(CAD / 'probe.txt')!r}, 'w').write('x'))\n"
        f"t('read_repo', lambda: open({str(REPO / 'README.md')!r}).read())\n"
        "t('fork', lambda: subprocess.run(['/bin/echo', 'x'], check=True))\n"
        "t('write_work', lambda: open('ok.txt', 'w').write('x'))\n")
    shutil_probe = work / "probe.py"
    shutil_probe.write_text(probe.read_text())
    prof = subprocess.run([str(CAD_PY), "-c", "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import runner; "
                           "print(runner.sandbox_profile(pathlib.Path(sys.argv[2])))", str(CAD), str(work)],
                          capture_output=True, text=True, check=True).stdout
    out = subprocess.run(["sandbox-exec", "-p", prof, str(CAD_PY), "-I", "-B", str(shutil_probe)], cwd=work,
                         capture_output=True, text=True, timeout=60).stdout
    got = dict(line.split() for line in out.splitlines())
    assert got == {"network": "denied", "write_repo": "denied", "read_repo": "denied", "fork": "denied",
                   "write_work": "ALLOWED"}
    assert not (CAD / "probe.txt").exists()


# ============================================================================================ the examples
EX = {"pc104_standoff": ("panel_standoff", "al6061", [8.0, 8.0, 16.0]),
      "l_bracket": ("bracket", "alsi10mg", [50.0, 40.0, 40.0]),
      "adapter_plate": ("adapter_plate", "al6061", [96.0, 96.0, 5.0])}


@pytest.mark.parametrize("name", sorted(EX))
def test_examples_pass_and_match_the_committed_stls(name, v4_data):
    from t2s_v4 import service as S
    kind, material, env = EX[name]
    committed = json.loads((EXAMPLES / "out" / "examples.json").read_text())[name]
    out = S.call("generate_part", {"kind": kind, "script": (EXAMPLES / f"{name}.py").read_text(),
                                   "material": material, "envelope_mm": env})
    assert out["valid"], out["failures"]
    assert out["checks_passed"] == out["checks_total"] == 10
    assert out["script_sha256"] == committed["script_sha256"]
    assert out["mass_g"] == pytest.approx(committed["mass_g"], rel=1e-6)
    assert out["bbox_mm"] == pytest.approx(committed["bbox_mm"], abs=1e-3)
    stl = Path(out["files"]["stl"]["path"])
    stl = stl if stl.is_absolute() else REPO / stl
    assert hashlib.sha256(stl.read_bytes()).hexdigest() == committed["stl_sha256"] == hashlib.sha256(
        (EXAMPLES / "out" / f"{name}.stl").read_bytes()).hexdigest()


@pytest.mark.parametrize("name", sorted(EX))
def test_committed_stls_load_as_valid_packer_parts(name):
    """The packer's own loader (V3 t2s.parts.build) independently finds each STL a closed, consistently oriented
    mesh in mm, with the committed volume."""
    from t2s.parts.build import build_part
    r = build_part((EXAMPLES / "out" / f"{name}.stl").read_bytes(), name, name)
    assert r.status == "VALID" and r.topology.watertight and r.topology.components == 1 and r.units == "mm"
    vol = json.loads((EXAMPLES / "out" / "examples.json").read_text())[name]["volume_mm3"]
    assert r.volume_mm3 == pytest.approx(vol, rel=2e-3)


# ============================================================================================ the operation
def test_service_stores_a_reproducible_part(v4_data):
    from t2s_v4 import service as S
    args = {"kind": "bracket", "script": (EXAMPLES / "l_bracket.py").read_text(), "material": "alsi10mg"}
    out = S.call("generate_part", args)
    assert out["valid"] and out["part_id"].startswith("bracket-") and out["sandbox"]
    d = v4_data / "parts" / out["part_id"]
    assert {p.name for p in d.iterdir()} == {"script.py", "part.json", "part.stl", "part.step"}
    assert (d / "script.py").read_text() == args["script"]
    rec = json.loads((d / "part.json").read_text())
    assert rec["format"] == "t2s-generated-part/1" and rec["cad_env"]["build123d"] == "0.13.0"
    assert rec["inputs"]["material"] == "alsi10mg" and rec["script_sha256"] == out["script_sha256"]
    for k, f in out["files"].items():
        p = Path(f["path"])
        assert hashlib.sha256(p.read_bytes() if p.is_absolute() else (REPO / p).read_bytes()).hexdigest() == \
            f["sha256"], k
    # same inputs, same id and the same STL
    again = S.call("generate_part", args)
    assert again["part_id"] == out["part_id"] and again["files"]["stl"]["sha256"] == out["files"]["stl"]["sha256"]
    # tmp data is outside the repo, so no brief user part is offered (stl_path must be repo-relative)
    assert out["user_part"] is None


def test_service_user_part_form_inside_the_repo(monkeypatch):
    """With the data folder inside the repo, a valid part comes back in the brief's user-part form."""
    import shutil

    from benchmarks.brief import UserPart
    from t2s_v4 import service as S
    data = REPO / "v4" / "data" / "test-partgen"
    monkeypatch.setenv("T2S_V4_DATA", str(data))
    try:
        out = S.call("generate_part", {"kind": "panel_standoff", "material": "al6061",
                                       "script": (EXAMPLES / "pc104_standoff.py").read_text()})
        up = UserPart.model_validate(out["user_part"])
        assert (REPO / up.stl_path).is_file() and up.mass_g == out["mass_g"]
    finally:
        shutil.rmtree(data, ignore_errors=True)


def test_service_invalid_part_and_errors(v4_data):
    from t2s_v4 import service as S
    out = S.call("generate_part", {"kind": "bracket", "script": THIN})
    # review 3: a rejected part's mesh is kept for inspection only, never under the name a valid part's files have
    assert not out["valid"] and out["user_part"] is None and "stl" not in out["files"] and "rejected_stl" in out["files"]
    assert out["files"]["rejected_stl"]["path"].endswith("rejected-part.stl")
    assert not (v4_data / "parts" / out["part_id"] / "part.stl").exists()
    assert [f["check"] for f in out["failures"]] == ["min_wall_mm"]
    assert out["failures"][0]["parts"] == [out["part_id"]]
    out = S.call("generate_part", {"kind": "bracket", "script": FORBIDDEN})
    assert not out["valid"] and set(out["files"]) == {"script", "json"}
    err = S.call("generate_part", {"kind": "bracket", "script": THIN, "material": "unobtainium"})
    assert err["error"]["code"] == "invalid_argument" and "pla" in err["error"]["valid_values"]
    err = S.call("generate_part", {"kind": "gearbox", "script": THIN})
    assert err["error"]["code"] == "invalid_argument"
    err = S.call("generate_part", {"kind": "bracket", "script": THIN, "run_id": "run-nope"})
    assert err["error"]["code"] == "unknown_run"


def test_service_notes_the_part_in_a_run(v4_data, small_brief):
    from t2s_v4 import service as S
    run = S.call("start_run", {"brief": small_brief, "budget_evals": 200})
    out = S.call("generate_part", {"kind": "bracket", "script": THIN, "min_wall_mm": 0.5, "run_id": run["run_id"]})
    assert out["valid"]
    ev = S.call("get_run", {"run_id": run["run_id"]})["events"][-1]
    assert ev["kind"] == "note" and out["part_id"] in ev["summary"] and "passes every check" in ev["summary"]
    assert {e["sha256"] for e in ev["evidence"]} >= {out["files"]["stl"]["sha256"]}


def test_cli_part_generate(capsys, v4_data, tmp_path):
    from t2s_v4 import cli
    rc = cli.main(["part", "generate", "--kind", "bracket", "--script", str(EXAMPLES / "l_bracket.py"),
                   "--material", "alsi10mg", "--envelope-mm", "50", "40", "40", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["valid"] and out["bbox_mm"] == [40.0, 30.0, 30.0]
    p = tmp_path / "thin.py"
    p.write_text(THIN)
    rc = cli.main(["part", "generate", "--kind", "panel_standoff", "--script", str(p)])
    text = capsys.readouterr().out
    assert rc == 0 and "Not valid" in text and "FAIL min_wall_mm" in text and "not flight-qualified" in text
    assert cli.main(["part", "generate", "--kind", "bracket", "--script", str(p), "--material", "x"]) == 1
    capsys.readouterr()


def test_cli_script_path_is_relative_to_where_t2s4_started(capsys, v4_data, tmp_path, monkeypatch):
    from t2s_v4 import cli
    (tmp_path / "thin.py").write_text(THIN)
    monkeypatch.setenv("T2S4_CWD", str(tmp_path))
    assert cli.main(["part", "generate", "--kind", "bracket", "--script", "thin.py", "--min-wall-mm", "0.5"]) == 0
    assert "Valid part" in capsys.readouterr().out
    assert cli.main(["part", "generate", "--kind", "bracket", "--script", "missing.py"]) == 1
    assert "cannot read the script" in capsys.readouterr().err


def test_mcp_generate_part(v4_data):
    from test_mcp_tools import tool
    err, out = tool("generate_part", {"kind": "bracket", "script": THIN})
    assert not err and not out["valid"] and out["failures"][0]["check"] == "min_wall_mm"
    err, out = tool("generate_part", {"kind": "bracket", "script": THIN, "material": "nope"})
    assert err and out["error"]["code"] == "invalid_argument"
    err, out = tool("generate_part", {"kind": "bracket", "script": THIN, "bogus": 1})
    assert err


def test_mcp_generate_part_is_a_write_tool_with_a_time_limit():
    from t2s_v4 import mcp_server as M
    from test_mcp_tools import mcp_call
    tools = {t.name: t for t in mcp_call(lambda c: c.list_tools()).tools}
    t = tools["generate_part"]
    assert t.annotations.read_only_hint is False and t.annotations.destructive_hint is False
    assert M.TIME_LIMIT_S["generate_part"] > 0 and t.input_schema["additionalProperties"] is False
    assert t.input_schema["properties"]["timeout_s"]["maximum"] == 300


def test_rest_generate_part(v4_data):
    from fastapi.testclient import TestClient
    from t2s_v4.api import app
    with TestClient(app) as c:
        r = c.post("/api/v4/parts", json={"kind": "adapter_plate", "material": "al6061",
                                          "script": (EXAMPLES / "adapter_plate.py").read_text()})
        assert r.status_code == 200 and r.json()["valid"], r.text
        r = c.post("/api/v4/parts", json={"kind": "adapter_plate", "script": THIN, "material": "nope"})
        assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_argument"
        r = c.post("/api/v4/parts", json={"kind": "adapter_plate", "script": THIN, "extra": 1})
        assert r.status_code == 400
