"""`require_captcha(...)` dependencies for register, login and the tutor.

Each dependency does nothing when `CAPTCHA_ENABLED=false`. Otherwise it decides on the server
whether this request needs a challenge, and only then reads the token and calls the verifier.

* register: always challenged.
* login: challenged once the existing `ip:<hash>` or `acct:<hash(email)>` failure counters reach
  `CAPTCHA_LOGIN_FAILURE_THRESHOLD`. The decision uses the hashed email whether or not the user
  exists. A lockout (429) is checked first. A CAPTCHA failure never records a password failure.
* tutor: challenged when the `tutor_seen:<client>` counter would exceed
  `TUTOR_CAPTCHA_SOFT_THRESHOLD`, or the client has a recent violation, unless `X-Captcha-Verified`
  is a valid status for this client.

Tokens and secrets are never logged (see `verify_token`). The tutor route calls
`enforce_tutor_captcha` directly so it can run after its own 503, 422 and 429 checks.
"""

from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import Depends, HTTPException, Request

from app.api.v1.captcha import UNAVAILABLE_RETRY_AFTER_SECONDS
from app.core import captcha_status
from app.core.config import Settings, get_settings
from app.core.errors import AppHTTPException, get_request_id
from app.core.security import client_ip, hash_key
from app.services import guardrails
from app.services.captcha import CaptchaResult, CaptchaVerifier, get_verifier, verify_token
from app.services.ratelimit import RateStore, _user_id, get_rate_store

Kind = Literal["register", "login", "tutor"]

TUTOR_SEEN_PREFIX = "tutor_seen:"


# --- token and decision helpers ----------------------------------------------------------


async def _body_json(request: Request) -> dict:
    try:
        data = await request.json()
    except Exception:  # noqa: BLE001 - an unreadable body is handled by normal validation
        return {}
    return data if isinstance(data, dict) else {}


async def _read_token(request: Request, *, allow_body: bool) -> str:
    token = request.headers.get("x-captcha-token", "").strip()
    if token or not allow_body:
        return token
    value = (await _body_json(request)).get("captcha_token")
    return value.strip() if isinstance(value, str) else ""


def login_keys(request: Request, email: str, settings: Settings) -> tuple[str, str]:
    """Same keys the lockout uses: `ip:<hash>` and `acct:<hash(email)>`."""
    return (
        f"ip:{hash_key(client_ip(request, settings), settings)}",
        f"acct:{hash_key(email, settings)}",
    )


def login_needs_captcha(keys: tuple[str, ...], store: RateStore, settings: Settings) -> bool:
    """True at or above the failure threshold, or while a lockout has recently been served."""
    return any(
        store.failures(key, settings.auth_lockout_max_seconds) >= settings.captcha_login_failure_threshold
        for key in keys
    )


def tutor_client_key(request: Request, settings: Settings) -> str:
    return captcha_status.client_key(request, settings)


def tutor_violation_key(request: Request, settings: Settings) -> str:
    user_id = _user_id(request)
    return f"user:{user_id}" if user_id is not None else f"ip:{hash_key(client_ip(request, settings), settings)}"


def tutor_needs_captcha(
    request: Request, store: RateStore, settings: Settings, client: str
) -> bool:
    """True when this request would be above the soft threshold, or a violation is recent."""
    seen = store.failures(TUTOR_SEEN_PREFIX + client, settings.tutor_captcha_window_seconds)
    if seen + 1 > settings.tutor_captcha_soft_threshold:
        return True
    tracker = guardrails.ViolationTracker(store, settings)
    return tracker.count(tutor_violation_key(request, settings)) > 0


def count_tutor_call(store: RateStore, settings: Settings, client: str) -> None:
    store.fail(TUTOR_SEEN_PREFIX + client, settings.tutor_captcha_window_seconds)


# --- enforcement -------------------------------------------------------------------------


async def _verify_or_raise(
    request: Request,
    token: str,
    *,
    endpoint: str,
    client: str,
    settings: Settings,
    store: RateStore,
    verifier: CaptchaVerifier,
) -> None:
    if not token:
        raise AppHTTPException(428, "captcha_required", "Complete the verification challenge to continue.")
    result = await verify_token(
        verifier,
        store,
        token,
        client_ip(request, settings),
        endpoint=endpoint,
        request_id=get_request_id(request),
        client=client,
        settings=settings,
    )
    if result is CaptchaResult.INVALID:
        raise AppHTTPException(403, "captcha_invalid", "Verification failed or expired. Please try again.")
    if result is CaptchaResult.PROVIDER_UNAVAILABLE:
        raise AppHTTPException(
            503,
            "captcha_unavailable",
            "Verification is temporarily unavailable. Please try again shortly.",
            headers={"Retry-After": str(UNAVAILABLE_RETRY_AFTER_SECONDS)},
        )


async def enforce_tutor_captcha(
    request: Request, settings: Settings, store: RateStore, verifier: CaptchaVerifier
) -> None:
    """Challenge a tutor request when needed. Counts the call once it is accepted."""
    if not settings.captcha_enabled:
        return
    client = tutor_client_key(request, settings)
    if tutor_needs_captcha(request, store, settings, client):
        verified = request.headers.get("x-captcha-verified", "").strip()
        if not (verified and captcha_status.check(verified, client, settings=settings)):
            await _verify_or_raise(
                request,
                await _read_token(request, allow_body=False),
                endpoint="tutor",
                client=client,
                settings=settings,
                store=store,
                verifier=verifier,
            )
    count_tutor_call(store, settings, client)


def require_captcha(kind: Kind) -> Callable[..., Awaitable[None]]:
    """Dependency factory for `"register"`, `"login"` and `"tutor"`."""

    async def dependency(
        request: Request,
        settings: Settings = Depends(get_settings),
        store: RateStore = Depends(get_rate_store),
        verifier: CaptchaVerifier = Depends(get_verifier),
    ) -> None:
        if not settings.captcha_enabled:
            return
        if kind == "tutor":
            await enforce_tutor_captcha(request, settings, store, verifier)
            return
        client = captcha_status.client_key(request, settings)
        if kind == "login":
            email = str((await _body_json(request)).get("email") or "").strip().lower()
            keys = login_keys(request, email, settings)
            wait = max((store.locked(k) for k in keys), default=0)
            if wait:  # a lockout always answers before any CAPTCHA decision
                raise HTTPException(
                    status_code=429,
                    detail="Too many failed attempts. Try again later.",
                    headers={"Retry-After": str(wait)},
                )
            if not login_needs_captcha(keys, store, settings):
                return
        await _verify_or_raise(
            request,
            await _read_token(request, allow_body=True),
            endpoint=kind,
            client=client,
            settings=settings,
            store=store,
            verifier=verifier,
        )

    return dependency
