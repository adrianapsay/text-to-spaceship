import json
import os
from pathlib import Path

import pytest

from t2s.parts.build import build_part

DATA = Path(__file__).resolve().parents[2] / "data" / "synthetic"


@pytest.fixture(scope="session")
def manifest():
    return json.loads((DATA / "manifest.json").read_text())


@pytest.fixture(scope="session")
def dataset_parts(manifest):
    parts = {}
    for i, p in enumerate(manifest["parts"]):
        parts[p["name"]] = (p, build_part((DATA / p["file"]).read_bytes(), p["name"], f"p{i:02d}", file=p["file"]))
    return parts


@pytest.fixture(scope="session", autouse=True)
def _fea_run_log_dir(tmp_path_factory):
    """FEA run log (t2s.fea.runlog): solves made by the test suite go to a temporary directory, not the repo's
    fea_runs/ dataset."""
    old = os.environ.get("T2S_FEA_LOG_DIR")
    os.environ["T2S_FEA_LOG_DIR"] = str(tmp_path_factory.mktemp("fea_runs"))
    yield
    if old is None:
        os.environ.pop("T2S_FEA_LOG_DIR", None)
    else:
        os.environ["T2S_FEA_LOG_DIR"] = old
