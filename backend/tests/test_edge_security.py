import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from starlette.requests import Request as StarletteRequest

from app.core.config import Settings
from app.core.security import (
    MULTIPART_OVERHEAD_BYTES,
    BodySizeLimitMiddleware,
    SecurityHeadersMiddleware,
    client_ip,
    hash_key,
)


def _req(peer: str | None, xff: str | None = None) -> StarletteRequest:
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    scope = {
        "type": "http",
        "headers": headers,
        "client": (peer, 1234) if peer else None,
    }
    return StarletteRequest(scope)


def _settings(**kw) -> Settings:
    return Settings(_env_file=None, **kw)


# --- client_ip ---------------------------------------------------------------------------


def test_client_ip_ignores_xff_from_untrusted_peer():
    s = _settings(trusted_proxies="10.0.0.0/8")
    assert client_ip(_req("203.0.113.9", "1.2.3.4"), s) == "203.0.113.9"


def test_client_ip_no_trusted_proxies_uses_peer():
    assert client_ip(_req("203.0.113.9", "1.2.3.4"), _settings()) == "203.0.113.9"


def test_client_ip_uses_rightmost_untrusted_entry_from_trusted_peer():
    s = _settings(trusted_proxies="10.0.0.0/8")
    req = _req("10.0.0.1", "6.6.6.6, 198.51.100.7, 10.0.0.5")
    assert client_ip(req, s) == "198.51.100.7"


def test_client_ip_malformed_header_falls_back_to_peer():
    s = _settings(trusted_proxies="10.0.0.0/8")
    assert client_ip(_req("10.0.0.1", "not-an-ip, 10.0.0.5"), s) == "10.0.0.1"


def test_client_ip_missing_client():
    assert client_ip(_req(None), _settings()) == "unknown"


# --- hash_key ----------------------------------------------------------------------------


def test_hash_key_is_stable_16_hex_and_keyed():
    a = hash_key("x", _settings(secret_key="a" * 40))
    assert a == hash_key("x", _settings(secret_key="a" * 40))
    assert len(a) == 16 and int(a, 16) >= 0
    assert a != hash_key("x", _settings(secret_key="b" * 40))
    assert a != hash_key("y", _settings(secret_key="a" * 40))


def test_hash_key_dev_fallback_only_outside_production():
    assert len(hash_key("x", _settings(app_env="development"))) == 16
    with pytest.raises(RuntimeError):
        hash_key("x", _settings(app_env="production"))


# --- middleware --------------------------------------------------------------------------


def _app(env: str = "test", **kw) -> TestClient:
    s = _settings(app_env=env, **kw)
    app = FastAPI(docs_url="/docs" if env != "production" else None)

    @app.get("/ping")
    def ping():
        return {"ok": True}

    @app.post("/echo")
    async def echo(request: Request):
        return {"n": len(await request.body())}

    @app.post("/api/v1/datasets")
    async def upload(request: Request):
        return {"n": len(await request.body())}

    app.add_middleware(BodySizeLimitMiddleware, settings=s)
    app.add_middleware(SecurityHeadersMiddleware, settings=s)
    return TestClient(app)


def test_security_headers_present_without_hsts_outside_production():
    r = _app("test").get("/ping")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "referrer-policy" in r.headers and "permissions-policy" in r.headers
    assert r.headers["content-security-policy"] == "default-src 'none'; frame-ancestors 'none'"
    assert "strict-transport-security" not in r.headers


def test_hsts_and_csp_in_production():
    r = _app("production", secret_key="k" * 40).get("/ping")
    assert "max-age" in r.headers["strict-transport-security"]
    assert "content-security-policy" in r.headers


def test_csp_skipped_on_docs_outside_production():
    r = _app("test").get("/docs")
    assert r.status_code == 200
    assert "content-security-policy" not in r.headers
    assert r.headers["x-frame-options"] == "DENY"


def test_content_length_over_limit_returns_413_with_request_id():
    c = _app(max_body_kb=1)
    r = c.post("/echo", content=b"x" * 2048, headers={"X-Request-ID": "rid-1"})
    assert r.status_code == 413
    assert r.json()["error"]["code"] == "payload_too_large"
    assert r.headers["x-request-id"] == "rid-1"
    assert r.headers["x-content-type-options"] == "nosniff"


def test_body_within_limit_passes():
    r = _app(max_body_kb=1).post("/echo", content=b"x" * 1000)
    assert r.status_code == 200 and r.json() == {"n": 1000}


def test_chunked_body_over_limit_returns_413():
    def gen():
        for _ in range(5):
            yield b"x" * 512

    r = _app(max_body_kb=1).post("/echo", content=gen())
    assert r.status_code == 413


def test_upload_path_uses_upload_limit():
    c = _app(max_body_kb=1, max_upload_mb=1)
    big = b"x" * (200 * 1024)
    assert c.post("/echo", content=big).status_code == 413
    assert c.post("/api/v1/datasets", content=big).status_code == 200
    too_big = b"x" * (1024 * 1024 + MULTIPART_OVERHEAD_BYTES + 1)
    assert c.post("/api/v1/datasets", content=too_big).status_code == 413


def test_http_exception_headers_pass_through(client):
    from app.main import app

    @app.get("/__retry_test")
    def _retry():
        from fastapi import HTTPException

        raise HTTPException(429, "slow down", headers={"Retry-After": "7"})

    r = client.get("/__retry_test")
    assert r.status_code == 429
    assert r.headers["retry-after"] == "7"


def test_cors_allow_headers_explicit(client):
    r = client.options(
        "/api/v1/lessons",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,x-client-id",
        },
    )
    allowed = r.headers["access-control-allow-headers"].lower()
    assert "authorization" in allowed and "*" not in allowed
