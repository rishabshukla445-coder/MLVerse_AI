"""Tests for the signed CAPTCHA verified-status token."""

import base64

import jwt
from hypothesis import given
from hypothesis import settings as hsettings
from hypothesis import strategies as st
from starlette.requests import Request

from app.core import captcha_status as cs
from app.core.config import Settings
from app.core.security import hash_key

S = Settings(secret_key="s" * 40, app_env="development")
OTHER = Settings(secret_key="o" * 40, app_env="development")
NOW = 1_000_000.0

keys = st.text(alphabet="0123456789abcdef", min_size=1, max_size=16)
ttls = st.integers(min_value=1, max_value=86_400)


def _check(token, key, now=NOW):
    return cs.check(token, key, settings=S, now=lambda: now)


def _issue(key, ttl, settings=S):
    return cs.issue(key, ttl, settings=settings, now=lambda: NOW)


@given(keys, ttls)
def test_valid_before_expiry_invalid_after(key, ttl):
    token = _issue(key, ttl)
    assert _check(token, key, NOW + ttl - 1)
    assert not _check(token, key, NOW + ttl)
    assert not _check(token, key, NOW + ttl + 1)


@given(keys, keys, ttls)
def test_other_client_key_rejected(a, b, ttl):
    if a != b:
        assert not _check(_issue(a, ttl), b)


@given(keys, ttls, st.data())
def test_tampering_rejected(key, ttl, data):
    token = _issue(key, ttl)
    i = data.draw(st.integers(0, len(token) - 1))
    flipped = token[:i] + ("A" if token[i] != "A" else "B") + token[i + 1 :]
    assert not _check(flipped, key)
    assert not _check(token[: data.draw(st.integers(0, len(token) - 1))], key)
    assert not _check(token + data.draw(st.text(min_size=1, max_size=8)), key)
    payload, sig = token.split(".")
    assert not _check(f"{sig}.{payload}", key)
    assert not _check(_issue(key, ttl, OTHER), key)


@given(st.one_of(st.binary(), st.text(), st.none(), st.integers()), keys)
@hsettings(max_examples=200)
def test_arbitrary_input_never_raises(token, key):
    assert _check(token, key) is False


def test_forged_unsigned_payload_rejected():
    payload = base64.urlsafe_b64encode(f"v1.abc.{int(NOW) + 100}".encode()).decode()
    assert not _check(f"{payload}.{payload}", "abc")


def test_client_key_user_vs_ip_and_ignores_client_id():
    def req(headers):
        scope = {
            "type": "http",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
            "client": ("203.0.113.9", 1234),
        }
        return Request(scope)

    from app.services.auth import _secret

    ip_key = hash_key("203.0.113.9")
    assert cs.client_key(req({})) == ip_key
    assert cs.client_key(req({"X-Client-ID": "a" * 32})) == ip_key
    bearer = jwt.encode({"sub": "7"}, _secret(), algorithm="HS256")
    assert cs.client_key(req({"Authorization": f"Bearer {bearer}"})) == hash_key("user:7")
    assert cs.client_key(req({"Authorization": "Bearer junk"})) == ip_key
