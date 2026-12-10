"""The t2s-v4 MCP server on the web, for a claude.ai custom connector (docs/agent/V4V6-MERGE-BRIEF.md, Step 3).

Locally the server speaks stdio and nothing here runs. `python -m t2s_v4.mcp_server --http` serves the same tools over
streamable HTTP at /mcp. With T2S_MCP_ISSUER set, every request needs a bearer token from that OAuth issuer (WorkOS
AuthKit, Clerk or any provider that publishes a JWKS and supports dynamic client registration). claude.ai then signs
the person in through that provider when they add the connector, and their own Claude makes the tool calls.

Environment:
    T2S_MCP_ISSUER      OAuth issuer URL, e.g. https://<tenant>.authkit.app. Unset: no sign-in (only for 127.0.0.1).
    T2S_MCP_PUBLIC_URL  This server's public /mcp URL, e.g. https://t2s-engine.fly.dev/mcp (the token's resource).
    T2S_MCP_JWKS_URL    The issuer's key set; default <issuer>/oauth2/jwks, the AuthKit path.
    T2S_MCP_AUDIENCE    The audience tokens must carry; unset: not checked (set it when the provider sets one).
    T2S_V4_HOSTED=1     Set by --http: turns off generate_part, which runs a caller's Python script.
"""
from __future__ import annotations

import asyncio
import os
from typing import Any


def hosted() -> bool:
    return os.environ.get("T2S_V4_HOSTED") == "1"


class JwksVerifier:
    """Checks a bearer token's signature against the issuer's published keys, and its issuer, expiry and audience."""

    def __init__(self, issuer: str, jwks_url: str, audience: str | None, resource: str | None):
        import jwt
        self._jwt = jwt
        self.issuer = issuer.rstrip("/")
        self.audience = audience
        self.resource = resource
        self._keys = jwt.PyJWKClient(jwks_url, cache_keys=True, lifespan=3600)

    def _decode(self, token: str) -> dict | None:
        jwt = self._jwt
        try:
            key = self._keys.get_signing_key_from_jwt(token).key
            return jwt.decode(token, key, algorithms=["RS256", "ES256"], issuer=[self.issuer, self.issuer + "/"],
                              audience=self.audience, options={"verify_aud": self.audience is not None,
                                                               "require": ["exp", "iss", "sub"]})
        except jwt.PyJWTError:
            return None

    async def verify_token(self, token: str):
        from mcp.server.auth.provider import AccessToken
        claims = await asyncio.to_thread(self._decode, token)
        if claims is None:
            return None
        scope = claims.get("scope") or ""
        return AccessToken(token=token, client_id=str(claims.get("azp") or claims.get("client_id") or claims["sub"]),
                           scopes=scope.split() if isinstance(scope, str) else list(scope),
                           expires_at=int(claims["exp"]), resource=self.resource, subject=str(claims["sub"]),
                           claims={"iss": claims.get("iss")})


def server_auth_kwargs() -> dict[str, Any]:
    """MCPServer's auth arguments from the environment: none unless T2S_MCP_ISSUER is set."""
    issuer = os.environ.get("T2S_MCP_ISSUER", "").strip()
    if not issuer:
        return {}
    from mcp.server.auth.settings import AuthSettings
    public = os.environ.get("T2S_MCP_PUBLIC_URL", "").strip() or None
    jwks = os.environ.get("T2S_MCP_JWKS_URL", "").strip() or issuer.rstrip("/") + "/oauth2/jwks"
    audience = os.environ.get("T2S_MCP_AUDIENCE", "").strip() or None
    return {"auth": AuthSettings(issuer_url=issuer, resource_server_url=public, validate_token_resource=False),
            "token_verifier": JwksVerifier(issuer, jwks, audience, public)}


def http_options(argv: list[str]) -> dict[str, Any] | None:
    """The --http options, or None for stdio. Host and port from --host/--port, else HOST/PORT (as hosts set them)."""
    if "--http" not in argv and os.environ.get("T2S_V4_MCP_HTTP") != "1":
        return None

    def opt(name: str, env: str, default: str) -> str:
        if name in argv and argv.index(name) + 1 < len(argv):
            return argv[argv.index(name) + 1]
        return os.environ.get(env, default)
    host = opt("--host", "HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost", "::1") and not os.environ.get("T2S_MCP_ISSUER"):
        raise SystemExit("Refusing to serve the tools beyond this computer without sign-in: set T2S_MCP_ISSUER "
                         "(see v4/server/t2s_v4/hosted.py), or use --host 127.0.0.1.")
    return {"host": host, "port": int(opt("--port", "PORT", "8770")), "streamable_http_path": "/mcp",
            "stateless_http": True, "json_response": True}
