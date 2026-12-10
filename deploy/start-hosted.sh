#!/bin/sh
# Starts the REST API (port 8769, read by the page on Vercel) and the MCP server over HTTP (port 8770, /mcp, the
# claude.ai connector) on the same data folder. The MCP server refuses to listen beyond localhost without
# T2S_MCP_ISSUER (sign-in); see v4/server/t2s_v4/hosted.py.
set -eu
PY=/app/backend/.venv/bin/python
mkdir -p "$T2S_V4_DATA"
T2S_V4_HOST=0.0.0.0 T2S_V4_PORT=8769 "$PY" -m t2s_v4.api &
exec "$PY" -m t2s_v4.mcp_server --http --host 0.0.0.0 --port 8770
