import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
# t2s_v4 (v4/server), benchmarks (repo root) and t2s (backend/src, read-only) without installing anything
for p in (REPO / "v4" / "server", REPO, REPO / "backend" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

SMALL_BRIEF = {
    "format": "t2s-brief/1", "id": "test-3u-two-boards", "title": "Two small boards in a 3U (V4 test)",
    "category": "simple", "difficulty": 1, "mission_summary": "A 3U test mission with two small catalog boards.",
    "form_factor": "3U",
    "required_parts": [{"catalog_id": "gomspace-nanomind-a3200"}, {"catalog_id": "spacemanic-celeste"},
                       {"catalog_id": "isispace-vhf-uhf-antenna-1u-3u"}],
    "constraints": {"max_mass_kg": 3.0, "com_offset_max_mm": 40.0, "min_clearance_mm": 2.0,
                    "required_subsystems": ["obc", "structure"]},
    "expected": {"feasible": True, "reason": "Two small boards in a 3U."},
}


def pytest_sessionstart(session):
    """No test may write to the real v4/data: its activity.jsonl is the live feed a person may be watching, and a
    test that wrote there showed up as calls nobody made (2026-11-16). Every test session gets a scratch data folder
    by default; fixtures that want their own folder (v4_data, module fixtures) still set T2S_V4_DATA themselves."""
    import os
    import tempfile
    os.environ["T2S_V4_DATA"] = tempfile.mkdtemp(prefix="t2s-v4-tests-")


@pytest.fixture
def small_brief() -> dict:
    return {k: (v.copy() if isinstance(v, dict) else list(v) if isinstance(v, list) else v)
            for k, v in SMALL_BRIEF.items()}


@pytest.fixture
def v4_data(tmp_path, monkeypatch):
    """V4 writes into a temporary folder and runs jobs inline (no process pool)."""
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path / "v4data"))
    monkeypatch.setenv("T2S_V4_WORKERS", "0")
    return tmp_path / "v4data"
