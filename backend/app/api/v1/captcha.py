"""CAPTCHA endpoints: prove a human (`POST /captcha/verify`) and public client config.

The provider token is read from `X-Captcha-Token` or the JSON body `{"token": ...}`. It is never
logged. On success the response carries a signed, client-bound verified status.
"""

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.core import captcha_status
from app.core.config import Settings, get_settings
from app.core.errors import AppHTTPException, get_request_id
from app.core.security import client_ip
from app.schemas.common import Envelope
from app.services.captcha import CaptchaResult, CaptchaVerifier, get_verifier, verify_token
from app.services.ratelimit import RateStore, get_rate_store, rate_limit

router = APIRouter()

UNAVAILABLE_RETRY_AFTER_SECONDS = 10
PUBLIC_CONFIG_CACHE = "public, max-age=60"


class CaptchaVerifyIn(BaseModel):
    token: str | None = Field(default=None, max_length=4096)


class CaptchaVerifyOut(BaseModel):
    verified_token: str
    expires_in: int


class PublicConfig(BaseModel):
    captcha_enabled: bool
    captcha_provider: str
    captcha_site_key: str


@router.post(
    "/captcha/verify",
    response_model=Envelope[CaptchaVerifyOut],
    tags=["captcha"],
    dependencies=[Depends(rate_limit("captcha_verify"))],
)
async def verify_captcha(
    request: Request,
    payload: CaptchaVerifyIn | None = None,
    settings: Settings = Depends(get_settings),
    verifier: CaptchaVerifier = Depends(get_verifier),
    store: RateStore = Depends(get_rate_store),
):
    """Verify a CAPTCHA token and issue a signed verified status for this client."""
    key = captcha_status.client_key(request, settings)
    if settings.captcha_enabled:
        token = (request.headers.get("x-captcha-token") or (payload.token if payload else None) or "").strip()
        if not token:
            raise AppHTTPException(428, "captcha_required", "Complete the verification challenge to continue.")
        result = await verify_token(
            verifier,
            store,
            token,
            client_ip(request, settings),
            endpoint="captcha_verify",
            request_id=get_request_id(request),
            client=key,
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
    ttl = settings.captcha_verified_ttl
    return Envelope(
        data=CaptchaVerifyOut(
            verified_token=captcha_status.issue(key, ttl, settings=settings), expires_in=ttl
        ),
        request_id=get_request_id(request),
    )


@router.get("/config/public", response_model=Envelope[PublicConfig], tags=["system"])
def public_config(
    request: Request, response: Response, settings: Settings = Depends(get_settings)
):
    """Settings the browser needs. Exposes only the CAPTCHA flag, provider and site key."""
    response.headers["Cache-Control"] = PUBLIC_CONFIG_CACHE
    return Envelope(
        data=PublicConfig(
            captcha_enabled=settings.captcha_enabled,
            captcha_provider=settings.captcha_provider,
            captcha_site_key=settings.captcha_site_key,
        ),
        request_id=get_request_id(request),
    )
