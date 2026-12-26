"""CAPTCHA verification (provider-agnostic, fail closed).

* `CaptchaVerifier`: protocol with `async verify(token, remote_ip) -> CaptchaResult`.
* `TurnstileVerifier`: form POST to the provider's siteverify URL. Also used for hCaptcha, which
  has the same request and response shape and only differs by URL.
* `NoopVerifier` is used only when `CAPTCHA_ENABLED=false`. `FakeVerifier` is for tests.
* `verify_token` adds replay protection (a token is accepted once) and safe logging.

The token, the secret, the client IP and the provider response body are never logged.
"""

import hashlib
import logging
from collections.abc import Callable
from enum import StrEnum
from typing import Protocol

import httpx
from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.security import hash_key
from app.services.ratelimit import RateStore

logger = logging.getLogger("mlverse")

REPLAY_TTL_SECONDS = 300
_REPLAY_PREFIX = "captcha_used:"

_INVALID_CODES = frozenset({"invalid-input-response", "timeout-or-duplicate", "missing-input-response"})
_UNAVAILABLE_CODES = frozenset({"internal-error", "invalid-input-secret"})


class CaptchaResult(StrEnum):
    VALID = "valid"
    INVALID = "invalid"
    PROVIDER_UNAVAILABLE = "provider_unavailable"


class CaptchaVerifier(Protocol):
    async def verify(self, token: str, remote_ip: str) -> CaptchaResult: ...


class TurnstileVerifier:
    """Verifies a token with a Turnstile-compatible siteverify endpoint."""

    def __init__(
        self,
        verify_url: str,
        secret: Callable[[], str],
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._url = verify_url
        self._secret = secret  # read only inside verify(), via get_secret_value()
        self._timeout = timeout
        self._transport = transport

    async def verify(self, token: str, remote_ip: str) -> CaptchaResult:
        if not token:
            return CaptchaResult.INVALID
        data = {"secret": self._secret(), "response": token}
        if remote_ip:
            data["remoteip"] = remote_ip
        try:
            async with httpx.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(self._url, data=data)
        except httpx.HTTPError:
            return CaptchaResult.PROVIDER_UNAVAILABLE
        if response.status_code >= 500:
            return CaptchaResult.PROVIDER_UNAVAILABLE
        try:
            body = response.json()
        except ValueError:
            return CaptchaResult.PROVIDER_UNAVAILABLE
        if not isinstance(body, dict):
            return CaptchaResult.PROVIDER_UNAVAILABLE
        if body.get("success") is True:
            return CaptchaResult.VALID
        raw_codes = body.get("error-codes")
        codes = {c for c in raw_codes if isinstance(c, str)} if isinstance(raw_codes, list) else set()
        if "invalid-input-secret" in codes:
            logger.error("captcha_misconfigured reason=provider_rejected_secret")
        if codes & _UNAVAILABLE_CODES:
            return CaptchaResult.PROVIDER_UNAVAILABLE
        if codes & _INVALID_CODES:
            return CaptchaResult.INVALID
        if response.status_code >= 400 and not codes:
            return CaptchaResult.PROVIDER_UNAVAILABLE
        return CaptchaResult.INVALID


class NoopVerifier:
    """Accepts everything. Used only when `CAPTCHA_ENABLED=false`."""

    async def verify(self, token: str, remote_ip: str) -> CaptchaResult:
        return CaptchaResult.VALID


class FakeVerifier:
    """Test double: scripted results by token value, no network, records its calls.

    Tokens `ok`, `bad` and `down` map to valid, invalid and provider_unavailable.
    Any other token is invalid unless `results` says otherwise.
    """

    DEFAULTS = {
        "ok": CaptchaResult.VALID,
        "bad": CaptchaResult.INVALID,
        "down": CaptchaResult.PROVIDER_UNAVAILABLE,
    }

    def __init__(self, results: dict[str, CaptchaResult] | None = None) -> None:
        self.results = {**self.DEFAULTS, **(results or {})}
        self.calls: list[tuple[str, str]] = []

    async def verify(self, token: str, remote_ip: str) -> CaptchaResult:
        self.calls.append((token, remote_ip))
        return self.results.get(token, CaptchaResult.INVALID)


def _turnstile(settings: Settings) -> CaptchaVerifier:
    return TurnstileVerifier(
        settings.effective_captcha_verify_url,
        settings.captcha_secret_key.get_secret_value,
        settings.captcha_verify_timeout,
    )


VERIFIERS: dict[str, Callable[[Settings], CaptchaVerifier]] = {
    "turnstile": _turnstile,
    "hcaptcha": _turnstile,  # same protocol; the URL comes from effective_captcha_verify_url
}


def build_verifier(settings: Settings) -> CaptchaVerifier:
    if not settings.captcha_enabled:
        return NoopVerifier()
    name = settings.captcha_provider.strip().lower()
    try:
        factory = VERIFIERS[name]
    except KeyError:
        raise ValueError(f"Unknown CAPTCHA_PROVIDER: {name!r}") from None
    return factory(settings)


def get_verifier(settings: Settings = Depends(get_settings)) -> CaptchaVerifier:
    """FastAPI dependency. Tests replace it through `app.dependency_overrides`."""
    return build_verifier(settings)


def _token_key(token: str) -> str:
    return _REPLAY_PREFIX + hashlib.sha256(token.encode("utf-8")).hexdigest()


async def verify_token(
    verifier: CaptchaVerifier,
    store: RateStore,
    token: str | None,
    remote_ip: str,
    *,
    endpoint: str,
    request_id: str = "",
    client: str = "",
    settings: Settings | None = None,
) -> CaptchaResult:
    """Verify a token once. A token already accepted is answered `invalid` without a provider call."""
    token = (token or "").strip()
    if not token:
        result = CaptchaResult.INVALID
    else:
        key = _token_key(token)
        if store.failures(key, REPLAY_TTL_SECONDS) > 0:
            result = CaptchaResult.INVALID
        else:
            result = await verifier.verify(token, remote_ip)
            if result is CaptchaResult.VALID:
                store.fail(key, REPLAY_TTL_SECONDS)  # stores only the hash, expires with the TTL
    logger.info(
        "captcha_verified outcome=%s endpoint=%s request_id=%s client=%s",
        result.value,
        endpoint,
        request_id,
        hash_key(client, settings) if client else "",
    )
    return result
