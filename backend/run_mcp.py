"""Start the Text-to-Spaceship MCP server (stdio) for Claude Code / Claude Desktop.

    uv run --directory backend python run_mcp.py

The app itself must be running (./start.sh). T2S_URL overrides its address (default http://127.0.0.1:8768).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from t2s.client.mcp_server import main

if __name__ == "__main__":
    main()
