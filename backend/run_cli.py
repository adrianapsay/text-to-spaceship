"""The t2s command (see ./t2s, t2s.cmd and backend/src/t2s/client/cli.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from t2s.client.cli import main

if __name__ == "__main__":
    sys.exit(main())
