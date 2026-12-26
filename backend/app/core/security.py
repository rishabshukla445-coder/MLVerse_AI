"""Edge security helpers: client IP, key hashing, security headers, body size limit."""

import hashlib
import hmac
import ipaddress
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import Settings, get_settings
from app.core.errors import REQUEST_ID_HEADER, error_response

_DEV_FALLBACK_KEY = "mlverse-dev-only-hash-key"
MULTIPART_OVERHEAD_BYTES = 64 * 1024
_DOC_PATHS = ("/docs", "/redoc")


# --- client identity -------------------------------------------------------------------


def _parse_ip(value: str):
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _in_networks(ip, networks) -> bool:
    return any(ip in net for net in networks)


def _parse_networks(entries: list[str]) -> list:
    nets = []
    for entry in entries:
        try:
            nets.append(ipaddress.ip_network(entry, strict=False))
        except ValueError:
            continue
    return nets


def client_ip(request: Request, settings: Settings | None = None) -> str:
    """Return the client IP.

    The socket peer is used unless it is a trusted proxy. For a trusted peer the
    right-most X-Forwarded-For entry that is not itself a trusted proxy is used.
    A malformed header falls back to the peer.
    """
    settings = settings or get_settings()
    peer = request.client.host if request.client else "unknown"
    networks = _parse_networks(settings.trusted_proxy_list)
    peer_ip = _parse_ip(peer)
    if not networks or peer_ip is None or not _in_networks(peer_ip, networks):
        return peer
    # Render sits behind Cloudflare, which sets True-Client-IP to the visitor's address.
    # It is only read here because the peer is a trusted proxy.
    true_client = _parse_ip(request.headers.get("true-client-ip", ""))
    if true_client is not None and not _in_networks(true_client, networks):
        return str(true_client)
    header = request.headers.get("x-forwarded-for")
    if not header:
        return peer
    entries = [e.strip() for e in header.split(",")]
    for entry in reversed(entries):
        ip = _parse_ip(entry)
        if ip is None:
            return peer  # malformed: do not trust any part of the header
        if not _in_networks(ip, networks):
            return str(ip)
    return peer


def hash_key(value: str, settings: Settings | None = None) -> str:
    """HMAC-SHA256 of value keyed with SECRET_KEY, truncated to 16 hex characters."""
    settings = settings or get_settings()
    key = settings.secret_key
    if not key:
        if settings.app_env == "production":
            raise RuntimeError("SECRET_KEY must be set when APP_ENV=production")
        key = _DEV_FALLBACK_KEY
    return hmac.new(key.encode(), value.encode(), hashlib.sha256).hexdigest()[:16]


# --- security headers --------------------------------------------------------------------


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, settings: Settings | None = None) -> None:
        self.app = app
        self.production = (settings or get_settings()).app_env == "production"

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        path = scope.get("path", "")
        skip_csp = not self.production and path.startswith(_DOC_PATHS)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
                if not skip_csp:
                    headers["Content-Security-Policy"] = (
                        "default-src 'none'; frame-ancestors 'none'"
                    )
                if self.production:
                    headers["Strict-Transport-Security"] = (
                        "max-age=63072000; includeSubDomains"
                    )
            await send(message)

        await self.app(scope, receive, send_wrapper)


# --- body size limit ----------------------------------------------------------------------


class _BodyTooLarge(Exception):
    pass


class BodySizeLimitMiddleware:
    """Pure ASGI limit on request body size, enforced before the app parses the body."""

    def __init__(self, app: ASGIApp, settings: Settings | None = None) -> None:
        self.app = app
        s = settings or get_settings()
        self.default_limit = s.max_body_kb * 1024
        self.upload_limit = s.max_upload_mb * 1024 * 1024 + MULTIPART_OVERHEAD_BYTES

    def _limit_for(self, scope: Scope) -> int:
        if scope.get("method") == "POST" and scope.get("path", "").rstrip("/").endswith(
            "/datasets"
        ):
            return self.upload_limit
        return self.default_limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit_for(scope)
        declared = Headers(scope=scope).get("content-length")
        if declared is not None:
            try:
                too_big = int(declared) > limit
            except ValueError:
                too_big = False
            if too_big:
                await self._reject(scope, receive, send)
                return

        received = 0
        started = False

        async def receive_wrapper() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLarge
            return message

        async def send_wrapper(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
            await send(message)

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except _BodyTooLarge:
            if started:
                raise
            await self._reject(scope, receive, send)

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)
        if not getattr(request.state, "request_id", None):
            request.state.request_id = (
                request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
            )
        response = error_response(
            request, 413, "payload_too_large", "The request body is too large."
        )
        await response(scope, receive, send)
