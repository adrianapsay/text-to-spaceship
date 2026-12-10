"""The MCP server on the web (t2s_v4/hosted.py): tokens are checked against the issuer's keys, the server refuses
to listen beyond this computer without sign-in, and the REST API answers reads only when hosted."""
from __future__ import annotations

import asyncio
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from t2s_v4 import hosted

ISSUER = "https://t2s-test.authkit.app"


@pytest.fixture(scope="module")
def keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key, key.public_key()


@pytest.fixture
def verifier(keypair, monkeypatch):
    _, public = keypair
    v = hosted.JwksVerifier(ISSUER, ISSUER + "/oauth2/jwks", audience=None, resource="https://engine.test/mcp")

    class Keys:
        def get_signing_key_from_jwt(self, token):
            return type("K", (), {"key": public})()
    monkeypatch.setattr(v, "_keys", Keys())
    return v


def token(keypair, **claims) -> str:
    key, _ = keypair
    body = {"iss": ISSUER, "sub": "user_01", "exp": int(time.time()) + 600, "scope": "openid profile"} | claims
    return jwt.encode(body, key, algorithm="RS256")


def test_a_token_from_the_issuer_is_accepted(verifier, keypair):
    t = asyncio.run(verifier.verify_token(token(keypair, azp="claude")))
    assert t is not None and t.subject == "user_01" and t.client_id == "claude"
    assert t.scopes == ["openid", "profile"] and t.resource == "https://engine.test/mcp"


@pytest.mark.parametrize("claims", [{"iss": "https://someone-else.example"}, {"exp": int(time.time()) - 5}])
def test_a_token_from_elsewhere_or_expired_is_refused(verifier, keypair, claims):
    assert asyncio.run(verifier.verify_token(token(keypair, **claims))) is None


def test_a_token_signed_with_another_key_is_refused(verifier):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode({"iss": ISSUER, "sub": "x", "exp": int(time.time()) + 600}, other, algorithm="RS256")
    assert asyncio.run(verifier.verify_token(forged)) is None


def test_no_sign_in_means_localhost_only(monkeypatch):
    monkeypatch.delenv("T2S_MCP_ISSUER", raising=False)
    monkeypatch.delenv("T2S_V4_MCP_HTTP", raising=False)
    assert hosted.http_options([]) is None                                    # stdio, as before
    assert hosted.http_options(["--http"])["host"] == "127.0.0.1"
    with pytest.raises(SystemExit):
        hosted.http_options(["--http", "--host", "0.0.0.0"])
    monkeypatch.setenv("T2S_MCP_ISSUER", ISSUER)
    o = hosted.http_options(["--http", "--host", "0.0.0.0", "--port", "9000"])
    assert (o["host"], o["port"], o["streamable_http_path"]) == ("0.0.0.0", 9000, "/mcp")


def test_auth_settings_only_with_an_issuer(monkeypatch):
    monkeypatch.delenv("T2S_MCP_ISSUER", raising=False)
    assert hosted.server_auth_kwargs() == {}
    monkeypatch.setenv("T2S_MCP_ISSUER", ISSUER)
    kw = hosted.server_auth_kwargs()
    assert str(kw["auth"].issuer_url).rstrip("/") == ISSUER and isinstance(kw["token_verifier"], hosted.JwksVerifier)


def test_hosted_rest_answers_reads_only(monkeypatch, tmp_path):
    from t2s_v4.api import app
    monkeypatch.setenv("T2S_V4_DATA", str(tmp_path / "v4data"))
    monkeypatch.setenv("T2S_V4_HOSTED", "1")
    c = TestClient(app)
    assert c.get("/api/v4/catalog").status_code == 200
    r = c.post("/api/v4/briefs/validate", json={"brief": {}})
    assert r.status_code == 405 and "read-only" in r.json()["error"]["message"]
    monkeypatch.delenv("T2S_V4_HOSTED")
    assert c.post("/api/v4/briefs/validate", json={"brief": {}}).status_code != 405


def test_generate_part_is_off_when_hosted(monkeypatch):
    from t2s_v4 import service as S
    monkeypatch.setenv("T2S_V4_HOSTED", "1")
    out = S.call("generate_part", {"kind": "bracket", "script": "result = None", "name": "x"})
    assert out["error"]["code"] == "not_applicable" and "hosted" in out["error"]["message"]
