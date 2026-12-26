"""Unit tests for app.services.captcha. No network: httpx is driven by a MockTransport."""

import asyncio
import logging

import httpx
import pytest
from hypothesis import HealthCheck, given
from hypothesis import settings as hsettings
from hypothesis import strategies as st
from pydantic import SecretStr

from app.core.config import Settings
from app.services.captcha import (
    VERIFIERS,
    CaptchaResult,
    FakeVerifier,
    NoopVerifier,
    TurnstileVerifier,
    build_verifier,
    verify_token,
)
from app.services.ratelimit import MemoryStore

URL = "https://example.test/siteverify"
SECRET = "super-secret-value"


def run(coro):
    return asyncio.run(coro)


def make(handler, timeout=3.5):
    seen: list[httpx.Request] = []

    def wrapped(request):
        seen.append(request)
        return handler(request)

    verifier = TurnstileVerifier(URL, lambda: SECRET, timeout, httpx.MockTransport(wrapped))
    return verifier, seen


def json_handler(body, status=200):
    return lambda request: httpx.Response(status, json=body)


def test_success_is_valid_and_request_carries_fields():
    verifier, seen = make(json_handler({"success": True}))
    assert run(verifier.verify("tok", "1.2.3.4")) is CaptchaResult.VALID
    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == URL
    form = dict(httpx.QueryParams(request.content.decode()))
    assert form == {"secret": SECRET, "response": "tok", "remoteip": "1.2.3.4"}
    assert request.extensions["timeout"]["read"] == 3.5


@pytest.mark.parametrize(
    "code,expected",
    [
        ("invalid-input-response", CaptchaResult.INVALID),
        ("timeout-or-duplicate", CaptchaResult.INVALID),
        ("missing-input-response", CaptchaResult.INVALID),
        ("internal-error", CaptchaResult.PROVIDER_UNAVAILABLE),
        ("invalid-input-secret", CaptchaResult.PROVIDER_UNAVAILABLE),
    ],
)
def test_error_codes_map(code, expected):
    verifier, _ = make(json_handler({"success": False, "error-codes": [code]}))
    assert run(verifier.verify("tok", "1.2.3.4")) is expected


def test_invalid_input_secret_logged_without_values(caplog):
    verifier, _ = make(json_handler({"success": False, "error-codes": ["invalid-input-secret"]}))
    with caplog.at_level(logging.DEBUG, logger="mlverse"):
        run(verifier.verify("tok-abc", "9.9.9.9"))
    assert any(r.levelno == logging.ERROR for r in caplog.records)
    for value in (SECRET, "tok-abc", "9.9.9.9"):
        assert value not in caplog.text


def test_timeout_connection_error_5xx_and_non_json_are_unavailable():
    def timeout(request):
        raise httpx.ReadTimeout("slow", request=request)

    def refused(request):
        raise httpx.ConnectError("down", request=request)

    for handler in (
        timeout,
        refused,
        lambda r: httpx.Response(500, text="oops"),
        lambda r: httpx.Response(200, text="<html>not json</html>"),
    ):
        verifier, _ = make(handler)
        assert run(verifier.verify("tok", "1.2.3.4")) is CaptchaResult.PROVIDER_UNAVAILABLE


def test_empty_token_is_invalid_without_provider_call():
    verifier, seen = make(json_handler({"success": True}))
    assert run(verifier.verify("", "1.2.3.4")) is CaptchaResult.INVALID
    assert seen == []


def test_registry_resolves_providers_and_rejects_unknown():
    assert set(VERIFIERS) >= {"turnstile", "hcaptcha"}
    on = {"captcha_enabled": True, "captcha_secret_key": SecretStr(SECRET)}
    assert isinstance(build_verifier(Settings(captcha_provider="turnstile", **on)), TurnstileVerifier)
    hc = build_verifier(Settings(captcha_provider="hcaptcha", **on))
    assert isinstance(hc, TurnstileVerifier)
    assert hc._url == "https://hcaptcha.com/siteverify"
    with pytest.raises(ValueError):
        build_verifier(Settings(captcha_provider="nope", **on))


def test_disabled_uses_noop():
    assert isinstance(build_verifier(Settings(captcha_enabled=False)), NoopVerifier)


def test_replay_is_rejected_locally():
    fake, store = FakeVerifier(), MemoryStore()

    def call(token):
        return run(verify_token(fake, store, token, "1.2.3.4", endpoint="register"))

    assert call("ok") is CaptchaResult.VALID
    assert call("ok") is CaptchaResult.INVALID
    assert len(fake.calls) == 1


def test_failed_tokens_are_not_marked_used():
    fake, store = FakeVerifier({"retry": CaptchaResult.PROVIDER_UNAVAILABLE}), MemoryStore()
    for _ in range(2):
        r = run(verify_token(fake, store, "retry", "1.2.3.4", endpoint="login"))
        assert r is CaptchaResult.PROVIDER_UNAVAILABLE
    assert len(fake.calls) == 2


def test_missing_token_is_invalid_without_provider_call():
    fake = FakeVerifier()
    assert run(verify_token(fake, MemoryStore(), None, "1.2.3.4", endpoint="register")) is CaptchaResult.INVALID
    assert fake.calls == []


@hsettings(max_examples=40, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=None)
@given(token=st.text(alphabet=st.characters(blacklist_categories=("Cs",)), min_size=12, max_size=40))
def test_token_never_logged(caplog, token):
    caplog.clear()
    fake = FakeVerifier({token: CaptchaResult.VALID})
    with caplog.at_level(logging.DEBUG):
        run(verify_token(fake, MemoryStore(), token, "7.7.7.7", endpoint="tutor", request_id="rid", client="c"))
    assert token.strip() == "" or token.strip() not in caplog.text
    assert "7.7.7.7" not in caplog.text
