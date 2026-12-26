"""Wiring of require_captcha into register, login and the tutor (task 3.14). No network."""

import httpx
import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import settings as hsettings
from hypothesis import strategies as st

from app.core.config import Settings, get_settings
from app.services.captcha import CaptchaResult, FakeVerifier, get_verifier
from app.services.ratelimit import MemoryStore

PASSWORD = "Sturdy-pass-2024"
SOFT = 3
CHAT = "/api/v1/tutor/chat"


def _env(monkeypatch, enabled: bool):
    for k, v in {
        "GROQ_API_KEY": "test-groq-key",
        "SECRET_KEY": "test-secret-key-for-wiring-tests-0123456789",
        "CAPTCHA_ENABLED": str(enabled).lower(),
        "CAPTCHA_SECRET_KEY": "wiring-secret",
        "CAPTCHA_LOGIN_FAILURE_THRESHOLD": "2",
        "TUTOR_CAPTCHA_SOFT_THRESHOLD": str(SOFT),
        "RATE_AUTH_PER_MIN": "1000",
        "RATE_TUTOR_PER_MIN": "1000",
    }.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()


def _client(monkeypatch, enabled: bool):
    _env(monkeypatch, enabled)
    from app.main import create_app

    app = create_app()
    verifier = FakeVerifier()
    app.dependency_overrides[get_verifier] = lambda: verifier
    return TestClient(app), verifier


@pytest.fixture
def fake_groq(monkeypatch):
    async def fake_post(self, url, **kwargs):
        return httpx.Response(200, json={"choices": [{"message": {"content": "Gradient descent explained."}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)


def _chat(client, headers=None):
    body = {"messages": [{"role": "user", "content": "Explain gradient descent in machine learning."}]}
    return client.post(CHAT, json=body, headers=headers or {})


def test_disabled_never_calls_verifier(monkeypatch, fake_groq):
    client, verifier = _client(monkeypatch, enabled=False)
    with client:
        res = client.post("/api/v1/auth/register", json={"email": "off@example.com", "password": PASSWORD})
        assert res.status_code == 201
        for _ in range(SOFT + 2):
            assert _chat(client).status_code == 200
    assert verifier.calls == []
    get_settings.cache_clear()


def test_register_accepts_token_from_body(monkeypatch):
    client, _ = _client(monkeypatch, enabled=True)
    from app.services.captcha import FakeVerifier as FV

    with client:
        client.app.dependency_overrides[get_verifier] = lambda v=FV({"body-ok": CaptchaResult.VALID}): v
        res = client.post(
            "/api/v1/auth/register",
            json={"email": "body@example.com", "password": PASSWORD, "captcha_token": "body-ok"},
        )
    assert res.status_code == 201
    get_settings.cache_clear()


def test_login_below_threshold_makes_no_verifier_call(monkeypatch):
    client, verifier = _client(monkeypatch, enabled=True)
    with client:
        assert client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": "nope-nope-1"}).status_code == 401
    assert verifier.calls == []
    get_settings.cache_clear()


def test_tutor_verified_status_bypasses_challenge_and_other_client_does_not(monkeypatch, fake_groq):
    client, verifier = _client(monkeypatch, enabled=True)
    with client:
        for _ in range(SOFT):
            assert _chat(client).status_code == 200
        assert _chat(client).status_code == 428
        verified = client.post("/api/v1/captcha/verify", headers={"X-Captcha-Token": "ok"}).json()["data"]["verified_token"]
        assert _chat(client, {"X-Captcha-Verified": verified}).status_code == 200
        assert _chat(client, {"X-Captcha-Verified": verified}).status_code == 200
        assert _chat(client, {"X-Captcha-Verified": verified + "x"}).status_code == 428
    assert verifier.calls == [("ok", "testclient")] or len(verifier.calls) == 1
    get_settings.cache_clear()


@given(
    failures=st.integers(0, 20),
    threshold=st.integers(1, 10),
)
@hsettings(max_examples=40, deadline=None)
def test_login_decision_matches_counters(failures, threshold):
    from app.api.deps_captcha import login_needs_captcha

    settings = Settings(_env_file=None, captcha_login_failure_threshold=threshold)
    store = MemoryStore()
    for _ in range(failures):
        store.fail("acct:x", settings.auth_lockout_max_seconds)
    assert login_needs_captcha(("ip:y", "acct:x"), store, settings) == (failures >= threshold)
