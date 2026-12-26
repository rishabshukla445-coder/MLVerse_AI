"""Bug condition exploration tests for anti-bot traffic (Property 4).

They encode the EXPECTED behavior and FAIL on unfixed code. `app.services.captcha` is
imported inside a fixture so the missing module shows up as a clear failure. No network
access: a FakeVerifier replaces the provider through `app.dependency_overrides`.

Manual or integration checks against Cloudflare Turnstile can use its official test keys:
site key 1x00000000000000000000AA (always passes), 2x00000000000000000000AB (always blocks),
secret key 1x0000000000000000000000000000000AA (always passes),
2x0000000000000000000000000000000AA (always fails).
"""

import importlib
import string

import httpx
import pytest
from fastapi.testclient import TestClient
from hypothesis import HealthCheck, given
from hypothesis import settings as hsettings
from hypothesis import strategies as st
from sqlalchemy import select

from app.core.config import Settings, get_settings

CHAT = "/api/v1/tutor/chat"
GOOD_PASSWORD = "Sturdy-pass-2024"
SECRET = "unit-test-captcha-secret-SENTINEL"
LOGIN_THRESHOLD = 3
TUTOR_SOFT = 5
AUTH_MAX = 10


class FakeVerifier:
    """Scripts results by token value: `ok*` valid once, `down*` outage, anything else invalid."""

    def __init__(self, result_enum):
        self.R = result_enum
        self.calls: list[str] = []
        self._used: set[str] = set()

    async def verify(self, token, remote_ip=None):
        self.calls.append(token)
        if token.startswith("down"):
            return self.R.PROVIDER_UNAVAILABLE
        if token.startswith("ok") and token not in self._used:
            self._used.add(token)  # providers reject a second use (timeout-or-duplicate)
            return self.R.VALID
        return self.R.INVALID


class Tokens:
    def __init__(self):
        self.n = 0

    def ok(self):
        self.n += 1
        return f"ok-{self.n}"


@pytest.fixture(autouse=True)
def _reset_legacy_limiters():
    from app.api.v1 import auth, tutor

    for mod, name in ((tutor, "_hits"), (auth, "_attempts")):
        getattr(mod, name, {}).clear()
    yield


@pytest.fixture
def captcha_mod():
    # Fails clearly on unfixed code (ModuleNotFoundError). Do not create a stand-in module.
    return importlib.import_module("app.services.captcha")


@pytest.fixture
def fake_groq(monkeypatch):
    class Fake:
        calls = 0

        @property
        def called(self):
            return self.calls > 0

    fake = Fake()

    async def fake_post(self, url, **kwargs):
        fake.calls += 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "Gradient descent explained."}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    return fake


@pytest.fixture
def env(monkeypatch):
    for k, v in {
        "GROQ_API_KEY": "test-groq-key-not-real",
        "SECRET_KEY": "test-secret-key-for-captcha-tests-0123456789",
        "CAPTCHA_ENABLED": "true",
        "CAPTCHA_PROVIDER": "turnstile",
        "CAPTCHA_SITE_KEY": "test-site-key",
        "CAPTCHA_SECRET_KEY": SECRET,
        "CAPTCHA_LOGIN_FAILURE_THRESHOLD": str(LOGIN_THRESHOLD),
        "TUTOR_CAPTCHA_SOFT_THRESHOLD": str(TUTOR_SOFT),
        "AUTH_MAX_FAILURES": str(AUTH_MAX),
        "RATE_AUTH_PER_MIN": "1000",  # keep the per-minute limiter out of the way of these scenarios
    }.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def ctx(env, captcha_mod):
    """App with CAPTCHA enabled and a FakeVerifier installed. Returns (client, verifier, tokens)."""
    from app.main import create_app

    app = create_app()
    verifier = FakeVerifier(captcha_mod.CaptchaResult)
    app.dependency_overrides[captcha_mod.get_verifier] = lambda: verifier
    with TestClient(app) as client:
        yield client, verifier, Tokens()
    get_settings.cache_clear()


def _user_exists(email) -> bool:
    from app.db.session import get_session_factory
    from app.models import User

    with get_session_factory()() as db:
        return db.scalar(select(User).where(User.email == email)) is not None


def _register(client, email, token=None):
    headers = {"X-Captcha-Token": token} if token else {}
    return client.post(
        "/api/v1/auth/register", json={"email": email, "password": GOOD_PASSWORD}, headers=headers
    )


def _login(client, email, password, token=None):
    headers = {"X-Captcha-Token": token} if token else {}
    return client.post("/api/v1/auth/login", json={"email": email, "password": password}, headers=headers)


def _err_code(res):
    return res.json().get("error", {}).get("code")


def _chat(client, headers=None):
    body = {"messages": [{"role": "user", "content": "Explain gradient descent in machine learning."}]}
    return client.post(CHAT, json=body, headers=headers or {})


# ------------------------------------------------------------------- register


def test_register_without_token_is_challenged_and_creates_no_account(ctx):
    client, verifier, _ = ctx
    res = _register(client, "bot-notoken@example.com")
    assert res.status_code == 428 and _err_code(res) == "captcha_required"
    assert not _user_exists("bot-notoken@example.com")


@pytest.mark.parametrize("token", ["bad-token", "expired-token"])
def test_register_with_invalid_token_is_refused(ctx, token):
    client, _, _ = ctx
    email = f"bot-{token}@example.com"
    res = _register(client, email, token)
    assert res.status_code == 403 and _err_code(res) == "captcha_invalid"
    assert not _user_exists(email)


def test_register_with_reused_token_is_refused(ctx):
    client, _, _ = ctx
    assert _register(client, "reuse-one@example.com", "ok-reuse").status_code == 201
    res = _register(client, "reuse-two@example.com", "ok-reuse")
    assert res.status_code == 403 and _err_code(res) == "captcha_invalid"
    assert not _user_exists("reuse-two@example.com")


def test_register_fails_closed_when_provider_is_down(ctx):
    client, _, _ = ctx
    res = _register(client, "bot-down@example.com", "down-1")
    assert res.status_code == 503 and _err_code(res) == "captcha_unavailable"
    assert "retry-after" in res.headers
    assert not _user_exists("bot-down@example.com")


# ---------------------------------------------------------------------- login


def _seed_user(client, tokens, email):
    assert _register(client, email, tokens.ok()).status_code == 201


def test_login_at_failure_threshold_needs_captcha_before_credential_check(ctx):
    client, verifier, tokens = ctx
    email = "threshold-user@example.com"
    _seed_user(client, tokens, email)
    for i in range(LOGIN_THRESHOLD):
        assert _login(client, email, f"wrong-pass-{i}-xx").status_code == 401
    res = _login(client, email, GOOD_PASSWORD)  # correct password, no token
    assert res.status_code == 428 and _err_code(res) == "captcha_required"
    assert "token" not in res.json().get("data", {})


def test_login_challenge_decision_is_identical_for_unknown_account(ctx):
    client, _, _ = ctx
    email = "ghost-user@example.com"
    for i in range(LOGIN_THRESHOLD):
        assert _login(client, email, f"wrong-pass-{i}-xx").status_code == 401
    res = _login(client, email, GOOD_PASSWORD)
    assert res.status_code == 428 and _err_code(res) == "captcha_required"


def test_lockout_429_takes_precedence_over_captcha(ctx):
    client, _, tokens = ctx
    email = "locked-user@example.com"
    _seed_user(client, tokens, email)
    for i in range(AUTH_MAX):
        _login(client, email, f"wrong-pass-{i}-xx", token=tokens.ok())
    res = _login(client, email, GOOD_PASSWORD)  # no token while locked
    assert res.status_code == 429 and "retry-after" in res.headers


def test_captcha_failures_do_not_advance_lockout_counter(ctx):
    client, _, tokens = ctx
    email = "captcha-fail-user@example.com"
    _seed_user(client, tokens, email)
    for i in range(LOGIN_THRESHOLD):
        _login(client, email, f"wrong-pass-{i}-xx")
    for _ in range(AUTH_MAX + 5):
        assert _login(client, email, GOOD_PASSWORD, token="bad-token").status_code == 403
    res = _login(client, email, GOOD_PASSWORD, token=tokens.ok())
    assert res.status_code == 200


def test_login_fails_closed_when_provider_is_down(ctx):
    client, _, tokens = ctx
    email = "login-down-user@example.com"
    _seed_user(client, tokens, email)
    for i in range(LOGIN_THRESHOLD):
        _login(client, email, f"wrong-pass-{i}-xx")
    res = _login(client, email, GOOD_PASSWORD, token="down-1")
    assert res.status_code == 503 and _err_code(res) == "captcha_unavailable"
    assert "retry-after" in res.headers


# ---------------------------------------------------------------------- tutor


def _pass_soft_threshold(client, fake_groq):
    for _ in range(TUTOR_SOFT):
        assert _chat(client).status_code == 200
    assert fake_groq.calls == TUTOR_SOFT


def test_tutor_above_soft_threshold_is_challenged_without_model_call(ctx, fake_groq):
    client, _, _ = ctx
    _pass_soft_threshold(client, fake_groq)
    res = _chat(client)
    assert res.status_code == 428 and _err_code(res) == "captcha_required"
    assert fake_groq.calls == TUTOR_SOFT, "model was called for the challenged request"


@pytest.mark.parametrize("kind", ["tampered", "expired", "other_client"])
def test_tutor_rejects_bad_verified_status(ctx, fake_groq, kind):
    client, _, _ = ctx
    from app.core import captcha_status
    from app.core.security import hash_key

    _pass_soft_threshold(client, fake_groq)
    if kind == "tampered":
        value = "v1.tampered.9999999999.AAAA"
    elif kind == "expired":
        value = captcha_status.issue(hash_key("ip:testclient"), -60)
    else:
        value = captcha_status.issue(hash_key("ip:some-other-client"), 600)
    res = _chat(client, headers={"X-Captcha-Verified": value})
    assert res.status_code == 428 and _err_code(res) == "captcha_required"
    assert fake_groq.calls == TUTOR_SOFT


def test_tutor_fails_closed_when_provider_is_down(ctx, fake_groq):
    client, _, _ = ctx
    _pass_soft_threshold(client, fake_groq)
    res = _chat(client, headers={"X-Captcha-Token": "down-1"})
    assert res.status_code == 503 and _err_code(res) == "captcha_unavailable"
    assert "retry-after" in res.headers
    assert fake_groq.calls == TUTOR_SOFT


# ------------------------------------------------------------ endpoints and config


def test_captcha_verify_endpoint_exists_and_issues_verified_status(ctx):
    client, _, tokens = ctx
    res = client.post("/api/v1/captcha/verify", headers={"X-Captcha-Token": tokens.ok()})
    assert res.status_code == 200, f"POST /captcha/verify returned {res.status_code}"


def test_public_config_exposes_only_public_captcha_fields(env):
    from app.main import create_app

    with TestClient(create_app()) as client:
        res = client.get("/api/v1/config/public")
        assert res.status_code == 200, f"GET /config/public returned {res.status_code}"
        data = res.json()["data"]
        assert set(data) == {"captcha_enabled", "captcha_provider", "captcha_site_key"}
        assert SECRET not in res.text


_PROD_OK = dict(
    app_env="production",
    database_url="postgresql://user:pw@db.example.com/mlverse",
    cors_origins="https://app.example.com",
    secret_key="k" * 48,
    captcha_enabled=True,
    captcha_provider="turnstile",
    captcha_site_key="site-key-value",
    captcha_secret_key=SECRET,
    captcha_login_failure_threshold=3,
    auth_max_failures=10,
    rate_limit_backend="database",
)


@pytest.mark.parametrize(
    "override",
    [
        {"captcha_enabled": False},
        {"captcha_secret_key": ""},
        {"captcha_site_key": ""},
        {"captcha_provider": "unknown-provider"},
        {"captcha_login_failure_threshold": 10, "auth_max_failures": 10},
    ],
    ids=["disabled", "no_secret", "no_site_key", "unknown_provider", "threshold_not_below_lockout"],
)
def test_production_startup_requires_captcha_config(override):
    s = Settings(_env_file=None, **{**_PROD_OK, **override})
    with pytest.raises(RuntimeError) as exc:
        s.validate_for_startup()
    assert SECRET not in str(exc.value) and "unknown-provider" not in str(exc.value)


# ------------------------------------------------------------------ log safety


@hsettings(max_examples=15, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(token=st.text(alphabet=string.ascii_letters + string.digits, min_size=16, max_size=40))
def test_logs_never_contain_token_or_secret(ctx, caplog, token):
    client, _, _ = ctx
    caplog.set_level("DEBUG")
    _register(client, "log-safety@example.com", token)
    _register(client, "log-safety-down@example.com", "down-" + token)
    assert token not in caplog.text
    assert SECRET not in caplog.text
