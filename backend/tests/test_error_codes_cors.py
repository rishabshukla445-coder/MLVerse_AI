"""Task 3.10: AppHTTPException passthrough and CORS CAPTCHA headers."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

ORIGIN = "http://localhost:3000"


@pytest.fixture(scope="module")
def app_client():
    from app.core.errors import AppHTTPException
    from app.main import create_app

    app = create_app()

    @app.get("/_t/app-error")
    def app_error():
        raise AppHTTPException(
            503, "captcha_unavailable", "Verification unavailable.", {"Retry-After": "7"}
        )

    @app.get("/_t/plain-error")
    def plain_error():
        raise HTTPException(status_code=400, detail="bad")

    # No lifespan: no migrations needed for these routes
    return TestClient(app)


def test_app_http_exception_envelope_and_headers(app_client):
    r = app_client.get("/_t/app-error", headers={"X-Request-ID": "rid-1"})
    assert r.status_code == 503
    assert r.json() == {
        "error": {"code": "captcha_unavailable", "message": "Verification unavailable."},
        "request_id": "rid-1",
    }
    assert r.headers["Retry-After"] == "7"
    assert r.headers["X-Request-ID"] == "rid-1"


def test_plain_http_exception_unchanged(app_client):
    r = app_client.get("/_t/plain-error")
    assert r.status_code == 400
    assert r.json()["error"] == {"code": "http_error", "message": "bad"}
    assert "Retry-After" not in r.headers


def test_404_unchanged(app_client):
    r = app_client.get("/_t/missing")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def _preflight(client, header):
    return client.options(
        "/_t/app-error",
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": header,
        },
    )


def test_cors_preflight_accepts_captcha_headers(app_client):
    r = _preflight(app_client, "X-Captcha-Token, X-Captcha-Verified")
    assert r.status_code == 200
    allowed = r.headers["access-control-allow-headers"].lower()
    assert "x-captcha-token" in allowed
    assert "x-captcha-verified" in allowed


def test_cors_preflight_rejects_unknown_header(app_client):
    r = _preflight(app_client, "X-Evil")
    assert r.status_code == 400


def test_cors_exposes_retry_after_and_request_id(app_client):
    r = app_client.get("/_t/app-error", headers={"Origin": ORIGIN})
    exposed = r.headers["access-control-expose-headers"].lower()
    assert "retry-after" in exposed and "x-request-id" in exposed
