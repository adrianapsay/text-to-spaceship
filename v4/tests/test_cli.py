"""t2s4 commands map onto the service operations (in process, jobs inline)."""
from __future__ import annotations

import json
from pathlib import Path

from t2s_v4 import cli

REPO = Path(__file__).resolve().parents[2]


def test_validate_json(capsys, v4_data):
    rc = cli.main(["validate", str(REPO / "benchmarks" / "briefs" / "simple-3u-amateur-relay.json"), "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["ok"] and len(out["brief_sha256"]) == 64


def test_validate_unsupported_exit_code(capsys, v4_data, tmp_path, small_brief, monkeypatch):
    monkeypatch.setenv("T2S4_CWD", str(tmp_path))      # what v4/t2s4 sets: brief files may live in the caller's folder
    p = tmp_path / "b.json"
    p.write_text(json.dumps(dict(small_brief, form_factor="1U")))
    assert cli.main(["validate", str(p)]) == 3
    assert "cannot run it yet" in capsys.readouterr().out


def test_run_json_then_commands(capsys, v4_data, tmp_path, small_brief, monkeypatch):
    monkeypatch.setenv("T2S4_CWD", str(tmp_path))
    p = tmp_path / "b.json"
    p.write_text(json.dumps(small_brief))
    rc = cli.main(["run", str(p), "--budget", "200", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 0 and out["variants"] == 6 and out["events_written"] > 0
    assert Path(out["events_path"]).is_file()
    assert out["get_run"]["status"] == "done"
    rid = out["get_run"]["run_id"]
    vid = out["compare_variants"]["rows"][0]["variant_id"]
    assert cli.main(["certify", rid, vid]) == 0
    assert "checks pass" in capsys.readouterr().out
    assert cli.main(["explain", rid, vid, "max_mass_kg"]) == 0
    assert "kg" in capsys.readouterr().out
    assert cli.main(["bom", rid, vid, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["kind"] == "bom"
    assert cli.main(["compare", rid]) == 0
    assert cli.main(["get-run", rid, "--since", "3"]) == 0
    assert cli.main(["get-run", "run-missing"]) == 1
    capsys.readouterr()
    assert cli.main(["variant", rid, vid, "--json"]) == 0
    from t2s_v4 import service as S
    assert json.loads(capsys.readouterr().out) == S.call("get_variant", {"run_id": rid, "variant_id": vid})
    assert cli.main(["variant", rid, vid]) == 0
    text = capsys.readouterr().out
    assert "packed parts are placed" in text and "not flight-qualified" in text and "mm" in text
    assert cli.main(["variant", rid, "zz"]) == 1
