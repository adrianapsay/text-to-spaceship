"""Where V4 lives and where it may write.

V4 writes only under v4/data/ (gitignored). Tests and tools point it elsewhere with T2S_V4_DATA. V3's backend/src is
imported read-only; `ensure_import_paths()` puts it (and the repo root, for `benchmarks`) on sys.path, because the
backend project is not installed as a package.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

V4_DIR = Path(__file__).resolve().parents[2]          # v4/
REPO = V4_DIR.parent
BACKEND_SRC = REPO / "backend" / "src"
CATALOG_DATA = BACKEND_SRC / "t2s" / "builder" / "catalog" / "data"


def ensure_import_paths() -> None:
    """t2s (backend/src, read-only), benchmarks (repo root) and t2s_v4 (v4/server) importable in this process and
    in spawned pool workers (multiprocessing passes sys.path on to them)."""
    for p in (V4_DIR / "server", REPO, BACKEND_SRC):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))


def data_dir() -> Path:
    """v4/data, or T2S_V4_DATA when set (tests use a temporary folder)."""
    env = os.environ.get("T2S_V4_DATA")
    return Path(env).resolve() if env else V4_DIR / "data"


def runs_dir() -> Path:
    return data_dir() / "runs"


ensure_import_paths()
