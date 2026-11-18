"""docs/USE-FROM-YOUR-AGENT.md and tools/setup-v4.sh, the way in for another team's agent: the doc names every MCP
tool and resource there is, its JSON snippets are valid, its user-part example passes the brief schema, the setup
script parses, and a brief error about a part names only the part shape the agent meant, with the fix."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from t2s_v4 import briefs
from t2s_v4 import mcp_server as M
from t2s_v4 import service as S

from benchmarks.brief import UserPart

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "docs" / "USE-FROM-YOUR-AGENT.md"
SETUP = REPO / "tools" / "setup-v4.sh"


def _container_brief(part: dict) -> dict:
    return {"format": "t2s-brief/1", "id": "team-bay", "title": "A team's bay", "category": "custom_container",
            "difficulty": 1, "mission_summary": "Pack a team's own parts into its bay.", "form_factor": "choose",
            "container": {"inner_mm": [300, 200, 120]}, "required_parts": [part],
            "expected": {"feasible": True, "reason": "One small part."}}


def test_doc_lists_every_tool_and_resource():
    text = DOC.read_text(encoding="utf-8")
    table = set(re.findall(r"^\| `([a-z_]+)` \|", text, flags=re.M))
    assert table == set(S.FUNCTIONS), table ^ set(S.FUNCTIONS)
    for uri in ("t2s-v4://brief-schema", "t2s-v4://catalog", "t2s-v4://checks", "t2s-v4://form-factors"):
        assert uri in text
    assert M.SERVER_NAME == "t2s-v4" and '"mcp__t2s-v4"' in text


def test_doc_json_snippets_parse_and_the_mcp_entry_matches_the_bundled_one():
    blocks = re.findall(r"```json\n(.*?)```", DOC.read_text(encoding="utf-8"), flags=re.S)
    parsed = [json.loads(b) for b in blocks]
    entry = next(p for p in parsed if "mcpServers" in p)["mcpServers"]["t2s-v4"]
    bundled = json.loads((REPO / "v4" / "mcp.json").read_text())["mcpServers"]["t2s-v4"]
    assert entry["command"] == bundled["command"] == "bash"
    assert entry["args"] == ["${T2S_HOME}/" + bundled["args"][0]]
    part = next(p for p in parsed if "stl_path" in p)
    UserPart.model_validate(part)
    assert part["stl_path"].startswith("v4/data/user-parts/")


def test_doc_has_no_local_paths():
    text = DOC.read_text(encoding="utf-8") + SETUP.read_text(encoding="utf-8")
    assert not re.search(r"/Users/|/home/[a-z]|C:\\\\Users", text)


def test_user_parts_folder_is_git_ignored():
    ignore = (REPO / "v4" / ".gitignore").read_text().split()
    assert "data/" in ignore


def test_setup_script_parses_and_stays_in_the_repo():
    assert subprocess.run(["bash", "-n", str(SETUP)], capture_output=True).returncode == 0
    text = SETUP.read_text(encoding="utf-8")
    assert ". tools/env.sh" in text and "uv sync --frozen" in text
    assert "sudo" not in text and "--global" not in text and "brew install" not in text
    help_ = subprocess.run(["bash", str(SETUP), "--help"], capture_output=True, text=True)
    assert help_.returncode == 0 and "--with-cad" in help_.stdout


@pytest.mark.parametrize("stl_path", ["/tmp/team/battery.stl", "../team/battery.stl"])
def test_a_user_part_outside_the_repo_gets_one_error_with_the_fix(stl_path):
    out, *_ = briefs.check(_container_brief({"stl_path": stl_path, "mass_g": 300, "name": "Battery"}))
    assert not out.ok
    assert [e.path for e in out.errors] == ["required_parts.0.stl_path"], out.errors
    assert "v4/data/user-parts/" in out.errors[0].message


def test_a_missing_user_part_names_the_folder_to_copy_it_into():
    out, *_ = briefs.check(_container_brief({"stl_path": "v4/data/user-parts/none/x.stl", "mass_g": 3, "name": "X"}))
    assert [e.path for e in out.errors] == ["required_parts.0.stl_path"]
    assert "no file" in out.errors[0].message and "v4/data/user-parts/" in out.errors[0].message


def test_a_catalog_part_error_names_only_the_catalog_shape():
    out, *_ = briefs.check(_container_brief({"catalog_id": "xiphos-q7", "qty": 0}))
    assert [e.path for e in out.errors] == ["required_parts.0.qty"], out.errors


def test_a_part_with_no_shape_key_still_lists_every_shape():
    out, *_ = briefs.check(_container_brief({"catalog": "xiphos-q7"}))
    paths = {e.path.split(".")[2] for e in out.errors}
    assert paths == {"CatalogPart", "LibraryPart", "UserPart"}


def _with_repo_stl(brief: dict) -> dict:
    """The example names the team's own file under v4/data/user-parts/; check it with a committed mesh instead."""
    for p in brief["required_parts"]:
        if "stl_path" in p:
            assert p["stl_path"].startswith("v4/data/user-parts/")
            p["stl_path"] = "data/synthetic/battery_pack.stl"
    return brief


def test_the_doc_brief_example_is_valid_and_packs_in_its_container():
    blocks = re.findall(r"```json\n(.*?)```", DOC.read_text(encoding="utf-8"), flags=re.S)
    brief = next(json.loads(b) for b in blocks if '"format": "t2s-brief/1"' in b)
    out, *_ = briefs.check(_with_repo_stl(brief))
    assert out.ok, out.errors
    assert "custom container" in out.packs_in and "300 x 200 x 120" in out.packs_in


def test_the_server_instructions_carry_a_valid_minimal_brief():
    m = re.search(r"brief-schema\): (\{.*?\})\. For a CubeSat", M.INSTRUCTIONS)
    assert m, "the minimal brief is missing from the server instructions"
    out, *_ = briefs.check(_with_repo_stl(json.loads(m.group(1))))
    assert out.ok, out.errors
    assert "min_clearance_mm" in M.INSTRUCTIONS and "v4/data/user-parts/" in M.INSTRUCTIONS


def _alive(pid: int) -> bool:
    import os
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@pytest.mark.parametrize("how", ["SIGKILL", "SIGTERM"])
def test_pool_workers_end_when_the_server_process_is_stopped(how):
    """An agent's client stops the MCP server at the end of each session. Its pool workers must not outlive it (the
    outsider test found 21 orphaned workers after three sessions)."""
    import os
    import signal
    import sys
    import time
    script = (
        "import os, sys, time\n"
        "from t2s_v4.engine import pool\n"
        "p = pool._pool('custom')\n"
        "pids = sorted({p.submit(os.getpid).result(timeout=60) for _ in range(8)})\n"
        "print(' '.join(map(str, pids)), flush=True)\n"
        "time.sleep(120)\n")
    env = dict(os.environ, T2S_V4_WORKERS="2")
    proc = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True, env=env,
                            cwd=str(REPO / "backend"))
    try:
        pids = [int(x) for x in proc.stdout.readline().split()]
        assert pids and all(_alive(p) for p in pids)
        proc.send_signal(getattr(signal, how))
        proc.wait(timeout=30)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and any(_alive(p) for p in pids):
            time.sleep(0.2)
        left = [p for p in pids if _alive(p)]
        for p in left:
            os.kill(p, signal.SIGKILL)
        assert not left, f"workers {left} outlived their parent"
    finally:
        if proc.poll() is None:
            proc.kill()
