"""Tests for POST /captcha/verify and GET /config/public. FakeVerifier only, no network."""

import pytest
from fastapi.testclient import TestClient

from app.core import captcha_status
from app.core.config import get_settings
from app.services.captcha import FakeVerifier, get_verifier
from app.services.ratelimit import reset_rate_store

SECRET = "captcha-secret-do-not-leak"
VERIFY = "/api/v1/captcha/verify"
CONFIG = "/api/v1/config/public"
CLIENT = {"X-Client-Id": "test-client-0000000001"}


def _make(monkeypatch, enabled=True, rate="1000"):
    monkeypatch.setenv("CAPTCHA_ENABLED", "true" if enabled else "false")
    monkeypatch.setenv("CAPTCHA_SITE_KEY", "site-key-123")
    monkeypatch.setenv("CAPTCHA_SECRET_KEY", SECRET)
    monkeypatch.setenv("RATE_AUTH_PER_MIN", rate)
    get_settings.cache_clear()
    reset_rate_store()
    from app.main import create_app

    fake = FakeVerifier()
    app = create_app()
    app.dependency_overrides[get_verifier] = lambda: fake
    return app, fake


@pytest.fixture
def env(monkeypatch):
    app, fake = _make(monkeypatch)
    with TestClient(app, headers=CLIENT) as c:
        yield c, fake
    get_settings.cache_clear()
    reset_rate_store()


def test_success_issues_token_bound_to_client_key(env):
    client, fake = env
    r = client.post(VERIFY, headers={"X-Captcha-Token": "ok"})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["expires_in"] == get_settings().captcha_verified_ttl
    assert r.json()["request_id"]
    from app.core.security import hash_key

    ip_key = hash_key("testclient")  # TestClient peer host
    assert captcha_status.check(data["verified_token"], ip_key)
    assert not captcha_status.check(data["verified_token"], hash_key("other"))
    assert len(fake.calls) == 1
    assert SECRET not in r.text


def test_token_from_json_body(env):
    client, _ = env
    r = client.post(VERIFY, json={"token": "ok"})
    assert r.status_code == 200


def test_missing_token_is_428(env):
    client, fake = env
    r = client.post(VERIFY)
    assert r.status_code == 428
    assert r.json()["error"]["code"] == "captcha_required"
    assert r.json()["request_id"]
    assert fake.calls == []


def test_invalid_and_reused_tokens_are_403(env):
    client, _ = env
    r = client.post(VERIFY, headers={"X-Captcha-Token": "bad"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "captcha_invalid"
    assert client.post(VERIFY, headers={"X-Captcha-Token": "ok"}).status_code == 200
    again = client.post(VERIFY, headers={"X-Captcha-Token": "ok"})
    assert again.status_code == 403
    assert again.json()["error"]["code"] == "captcha_invalid"


def test_provider_down_is_503_with_retry_after(env):
    client, _ = env
    r = client.post(VERIFY, headers={"X-Captcha-Token": "down"})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "captcha_unavailable"
    assert int(r.headers["Retry-After"]) >= 1
    assert SECRET not in r.text


def test_disabled_returns_token_without_calling_verifier(monkeypatch):
    app, fake = _make(monkeypatch, enabled=False)
    try:
        with TestClient(app, headers=CLIENT) as c:
            r = c.post(VERIFY)
        assert r.status_code == 200
        assert r.json()["data"]["verified_token"]
        assert fake.calls == []
    finally:
        get_settings.cache_clear()


def test_verify_is_rate_limited(monkeypatch):
    app, _ = _make(monkeypatch, rate="2")
    try:
        with TestClient(app, headers=CLIENT) as c:
            codes = [c.post(VERIFY, headers={"X-Captcha-Token": "bad"}).status_code for _ in range(3)]
        assert codes == [403, 403, 429]
    finally:
        get_settings.cache_clear()
        reset_rate_store()


def test_public_config_returns_exactly_three_fields(env):
    client, _ = env
    r = client.get(CONFIG)
    assert r.status_code == 200
    assert r.json()["data"] == {
        "captcha_enabled": True,
        "captcha_provider": "turnstile",
        "captcha_site_key": "site-key-123",
    }
    assert "max-age" in r.headers["Cache-Control"]
    assert SECRET not in r.text
