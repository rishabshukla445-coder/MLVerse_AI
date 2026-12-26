"""Signed, client-bound, expiring CAPTCHA verified status.

Token layout: ``b64url(v1.<client_key_hash>.<exp_unix>) "." b64url(HMAC-SHA256(SECRET_KEY, payload))``.
Tokens are stateless; the signature plus expiry is the whole server-side status.
The token is never logged.
"""

import base64
import hashlib
import hmac
import time
from collections.abc import Callable

from starlette.requests import Request

from app.core.config import Settings, get_settings
from app.core.security import _DEV_FALLBACK_KEY, client_ip, hash_key

VERSION = "v1"

Clock = Callable[[], float]


def _signing_key(settings: Settings) -> bytes:
    key = settings.secret_key
    if not key:
        if settings.app_env == "production":
            raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
        key = _DEV_FALLBACK_KEY
    return key.encode()


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _b64d(text: str) -> bytes:
    if not text.isascii():
        raise ValueError("non-ascii")
    # validate=True rejects stray characters instead of silently discarding them
    standard = text.replace("-", "+").replace("_", "/")
    return base64.b64decode(standard + "=" * (-len(standard) % 4), validate=True)


def _sign(payload: bytes, settings: Settings) -> bytes:
    return hmac.new(_signing_key(settings), payload, hashlib.sha256).digest()


def issue(
    client_key_hash: str,
    ttl: int,
    *,
    settings: Settings | None = None,
    now: Clock = time.time,
) -> str:
    """Return a verified-status token for the client key, valid for `ttl` seconds."""
    settings = settings or get_settings()
    exp = int(now()) + int(ttl)
    payload = f"{VERSION}.{client_key_hash}.{exp}".encode()
    return f"{_b64e(payload)}.{_b64e(_sign(payload, settings))}"


def check(
    token: object,
    client_key_hash: str,
    *,
    settings: Settings | None = None,
    now: Clock = time.time,
) -> bool:
    """True only for an authentic, unexpired token bound to `client_key_hash`. Never raises."""
    try:
        if not isinstance(token, str) or not isinstance(client_key_hash, str):
            return False
        settings = settings or get_settings()
        payload_part, sig_part = token.split(".")
        payload = _b64d(payload_part)
        signature = _b64d(sig_part)
        if not hmac.compare_digest(signature, _sign(payload, settings)):
            return False
        version, key_hash, exp = payload.decode().split(".")
        if version != VERSION:
            return False
        if not hmac.compare_digest(key_hash.encode(), client_key_hash.encode()):
            return False
        return int(exp) > now()
    except Exception:  # noqa: BLE001 - any parse or comparison failure means "not verified"
        return False


def client_key(request: Request, settings: Settings | None = None) -> str:
    """Hashed client identity: `user:<id>` for a valid bearer token, else the client IP.

    Matches the dimension the tutor ViolationTracker uses, so rotating X-Client-ID
    does not create a new identity.
    """
    from app.services.ratelimit import _user_id

    settings = settings or get_settings()
    user_id = _user_id(request)
    if user_id is not None:
        return hash_key(f"user:{user_id}", settings)
    return hash_key(client_ip(request, settings), settings)
