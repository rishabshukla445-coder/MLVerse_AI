"""Unit tests for production fail-fast settings validation (task 3.1)."""

import pytest

from app.core.config import Settings

_PROD_OK = dict(
    app_env="production",
    secret_key="x" * 40,
    database_url="postgresql://user:pw@db.example.com/mlverse",
    cors_origins="https://app.example.com",
    rate_limit_backend="database",
    captcha_enabled=True,
    captcha_provider="turnstile",
    captcha_site_key="site-key-placeholder",
    captcha_secret_key="captcha-secret-placeholder",
    captcha_login_failure_threshold=3,
    auth_max_failures=5,
)


def _settings(**override) -> Settings:
    return Settings(_env_file=None, **{**_PROD_OK, **override})


def test_safe_production_settings_pass():
    _settings().validate_for_startup()


@pytest.mark.parametrize(
    "override",
    [
        {"cors_origins": "*"},
        {"cors_origins": ""},
        {"cors_origins": "https://a.example.com,*"},
        {"secret_key": "short"},
        {"secret_key": "x" * 31},
        {"secret_key": ""},
        {"rate_limit_backend": "memory"},
    ],
)
def test_unsafe_production_settings_raise(override):
    with pytest.raises(RuntimeError):
        _settings(**override).validate_for_startup()


def test_weak_secret_message_does_not_echo_value():
    with pytest.raises(RuntimeError) as exc:
        _settings(secret_key="change-me").validate_for_startup()
    assert "change-me" not in str(exc.value)


@pytest.mark.parametrize("env", ["development", "test"])
def test_non_production_starts_with_defaults(env):
    Settings(_env_file=None, app_env=env, secret_key="").validate_for_startup()


def test_new_setting_defaults():
    s = Settings(_env_file=None)
    assert s.max_body_kb == 256
    assert s.rate_limit_backend == "memory"
    assert s.trusted_proxy_list == []
    assert "X-Client-ID" in s.cors_allow_header_list


# ------------------------------------------------------------------ CAPTCHA (task 3.9)


@pytest.mark.parametrize(
    "override, name",
    [
        ({"captcha_enabled": False}, "CAPTCHA_ENABLED"),
        ({"captcha_secret_key": ""}, "CAPTCHA_SECRET_KEY"),
        ({"captcha_site_key": ""}, "CAPTCHA_SITE_KEY"),
        ({"captcha_provider": "bogus-provider"}, "CAPTCHA_PROVIDER"),
        (
            {"captcha_login_failure_threshold": 5, "auth_max_failures": 5},
            "CAPTCHA_LOGIN_FAILURE_THRESHOLD",
        ),
    ],
)
def test_unsafe_captcha_production_settings_raise_naming_setting(override, name):
    with pytest.raises(RuntimeError) as exc:
        _settings(**override).validate_for_startup()
    msg = str(exc.value)
    assert name in msg
    assert "captcha-secret-placeholder" not in msg and "bogus-provider" not in msg


def test_hcaptcha_provider_is_accepted_in_production():
    _settings(captcha_provider="hcaptcha").validate_for_startup()


@pytest.mark.parametrize("env", ["development", "test"])
def test_dev_and_test_start_without_captcha_keys(env):
    s = Settings(_env_file=None, app_env=env)
    s.validate_for_startup()
    assert s.captcha_enabled is False


def test_captcha_defaults_and_provider_verify_url():
    s = Settings(_env_file=None)
    assert s.captcha_provider == "turnstile"
    assert s.captcha_verify_timeout == 5
    assert s.captcha_login_failure_threshold == 3
    assert s.tutor_captcha_soft_threshold == 15
    assert s.tutor_captcha_window_seconds == 600
    assert s.captcha_verified_ttl == 1800
    assert "turnstile" in s.effective_captcha_verify_url
    assert "hcaptcha" in Settings(_env_file=None, captcha_provider="hcaptcha").effective_captcha_verify_url


def test_captcha_secret_hidden_from_repr():
    s = _settings()
    assert "captcha-secret-placeholder" not in repr(s)
    assert "captcha-secret-placeholder" not in str(s)
    assert s.captcha_secret_key.get_secret_value() == "captcha-secret-placeholder"


def test_env_example_has_captcha_placeholders_only():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / ".env.example").read_text(encoding="utf-8")
    values = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()
    for key in (
        "CAPTCHA_ENABLED", "CAPTCHA_PROVIDER", "CAPTCHA_SITE_KEY", "CAPTCHA_SECRET_KEY",
        "CAPTCHA_VERIFY_URL", "CAPTCHA_VERIFY_TIMEOUT", "CAPTCHA_LOGIN_FAILURE_THRESHOLD",
        "TUTOR_CAPTCHA_SOFT_THRESHOLD", "TUTOR_CAPTCHA_WINDOW_SECONDS", "CAPTCHA_VERIFIED_TTL",
    ):
        assert key in values, key
    assert values["CAPTCHA_SECRET_KEY"] == ""
    assert values["CAPTCHA_SITE_KEY"] == ""
    assert values["CAPTCHA_ENABLED"] == "false"
