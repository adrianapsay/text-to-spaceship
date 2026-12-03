"""Client for the Autodesk Fusion MCP server (Streamable HTTP, local only): lets the app run its Fusion check script
in the user's running Fusion without anyone pressing Run.

Fusion exposes the server when "Fusion MCP Server" is enabled under Preferences > General > API; the address is
shown there (default http://127.0.0.1:27182/mcp; override with the T2S_FUSION_MCP_URL environment variable). The
tool fusion_mcp_execute with featureType "script" runs Python source inside Fusion (entry point run(context)) and
returns what the script printed.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_URL = "http://127.0.0.1:27182/mcp"
PROTOCOL = "2025-06-18"
PING_TIMEOUT_S = 3.0


def mcp_url() -> str:
    return os.environ.get("T2S_FUSION_MCP_URL", DEFAULT_URL)


class FusionUnavailable(RuntimeError):
    """Fusion (or its MCP server) is not reachable."""


class FusionMcp:
    def __init__(self, url: str | None = None):
        self.url = url or mcp_url()
        self.sid: str | None = None
        self.server: dict | None = None

    def _post(self, body: dict, timeout: float):
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
             "MCP-Protocol-Version": PROTOCOL}
        if self.sid:
            h["Mcp-Session-Id"] = self.sid
        req = urllib.request.Request(self.url, data=json.dumps(body).encode("utf-8"), headers=h, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                text = r.read().decode("utf-8", "replace")
                self.sid = r.headers.get("Mcp-Session-Id") or self.sid
        except (urllib.error.URLError, OSError) as exc:
            raise FusionUnavailable(f"Fusion MCP server not reachable at {self.url} ({exc})") from exc
        if not text.strip():
            return None
        if text.lstrip().startswith("{"):
            return json.loads(text)
        msgs = [json.loads(line[5:]) for line in text.splitlines() if line.startswith("data:") and line[5:].strip()]
        return msgs[-1] if msgs else None

    def connect(self, timeout: float = PING_TIMEOUT_S) -> dict:
        """MCP handshake; returns the server info. Raises FusionUnavailable."""
        res = self._post({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                          "params": {"protocolVersion": PROTOCOL, "capabilities": {},
                                     "clientInfo": {"name": "text-to-spaceship", "version": "1"}}}, timeout)
        if not res or "result" not in res:
            raise FusionUnavailable(f"unexpected answer from {self.url}: {res}")
        self.server = res["result"].get("serverInfo") or {}
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout)
        except FusionUnavailable:
            pass
        return self.server

    def run_script(self, source: str, timeout: float = 1800.0, read_only: bool = False) -> str:
        """Runs Python source inside Fusion; returns its printed output. Raises RuntimeError when the script or the
        tool reports a failure, FusionUnavailable when Fusion cannot be reached."""
        if self.sid is None:
            self.connect()
        obj = {"script": source}
        if read_only:
            obj["readOnly"] = True
        res = self._post({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                          "params": {"name": "fusion_mcp_execute",
                                     "arguments": {"featureType": "script", "object": obj}}}, timeout)
        if not res:
            raise RuntimeError("Fusion returned no answer")
        if "error" in res:
            raise RuntimeError(f"Fusion MCP error: {res['error']}")
        text = "\n".join(c.get("text", "") for c in res["result"].get("content", []) if isinstance(c, dict))
        out = text
        try:                                  # the tool wraps the printed output as {"message": ..., "success": ...}
            j = json.loads(text)
            out = j.get("message") or j.get("error") or text
            if j.get("success") is False:
                raise RuntimeError(out)
        except (ValueError, AttributeError):
            pass
        if res["result"].get("isError"):
            raise RuntimeError(out)
        return out


VERSION_SCRIPT = "import adsk.core\n\ndef run(_context: str):\n    print(adsk.core.Application.get().version)\n"


def fusion_status(url: str | None = None) -> dict:
    """{connected, url, fusion_version | error}: a quick handshake plus a read-only version query."""
    c = FusionMcp(url)
    try:
        c.connect()
        ver = c.run_script(VERSION_SCRIPT, timeout=10.0, read_only=True).strip()
        return {"connected": True, "url": c.url, "fusion_version": ver, "server": c.server}
    except (FusionUnavailable, RuntimeError) as exc:
        return {"connected": False, "url": c.url, "error": str(exc)}
