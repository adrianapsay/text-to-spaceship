"""Entry point: cd backend && uv run --frozen python ../benchmarks/run.py [--only ID] [--seconds 60] ...

See benchmarks/README.md. The app must be running (./start.sh) for the V3 backend.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for p in (REPO, REPO / "backend" / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from benchmarks.runner import main

if __name__ == "__main__":
    sys.exit(main())
